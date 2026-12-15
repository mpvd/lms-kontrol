# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lms_kontrol import session  # noqa: E402


class AutostartTest(unittest.TestCase):
    def test_toggle(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": home}):
            self.assertFalse(session.autostart_enabled())
            session.set_autostart(True)
            self.assertTrue(session.autostart_enabled())
            text = session.autostart_file().read_text(encoding="utf-8")
            self.assertIn("--autostart", text)
            self.assertTrue(str(session.autostart_file()).startswith(home))
            session.set_autostart(False)
            self.assertFalse(session.autostart_file().exists())
            session.set_autostart(False)                  # twice is fine

    def test_disabled_in_system_settings(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": home}):
            session.set_autostart(True)
            path = session.autostart_file()
            path.write_text(path.read_text(encoding="utf-8") + "Hidden=true\n", encoding="utf-8")
            self.assertFalse(session.autostart_enabled())


@unittest.skipUnless(shutil.which("kreadconfig6") and shutil.which("kwriteconfig6"), "needs KDE config tools")
class TaskbarRuleTest(unittest.TestCase):
    def test_add_and_remove_keeps_other_rules(self):
        with tempfile.TemporaryDirectory() as home, \
                mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": home, "XDG_STATE_HOME": home,
                                             "XDG_CURRENT_DESKTOP": "KDE"}), \
                mock.patch.object(session, "_reconfigure_kwin"):
            rules = Path(home) / "kwinrulesrc"
            rules.write_text("[1]\nDescription=other\nwmclass=Other\n\n[General]\ncount=1\nrules=1\n",
                             encoding="utf-8")
            self.assertFalse(session.hidden_from_taskbar())
            self.assertTrue(session.set_window_rule(True, 100))
            self.assertTrue(session.hidden_from_taskbar())
            self.assertEqual(session._rule_list(), ["1", "lms-kontrol"])
            self.assertFalse(session.set_window_rule(True, 100))       # nothing to do
            self.assertTrue(session.set_window_rule(True, 80))         # opacity added to the same rule
            self.assertEqual(session.current_rule()["opacityinactive"], "80")
            self.assertTrue(session.set_window_rule(False, 80))        # only the opacity stays
            self.assertFalse(session.hidden_from_taskbar())
            self.assertEqual(session.current_rule()["opacityactive"], "80")
            self.assertEqual(session._rule_list(), ["1", "lms-kontrol"])
            self.assertTrue(session.set_window_rule(False, 100))       # nothing left: the rule goes
            self.assertEqual(session._rule_list(), ["1"])
            text = rules.read_text(encoding="utf-8")
            self.assertIn("wmclass=Other", text)
            self.assertNotIn("skiptaskbar", text)
            self.assertNotIn("opacity", text)
            backups = os.listdir(Path(home) / "lms-kontrol")
            self.assertTrue(any(name.startswith("kwinrulesrc-before") for name in backups))


if __name__ == "__main__":
    unittest.main()
