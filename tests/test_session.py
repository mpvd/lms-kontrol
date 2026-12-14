# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
import os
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


if __name__ == "__main__":
    unittest.main()
