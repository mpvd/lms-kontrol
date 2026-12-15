# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds the window without a server (offscreen), so broken widgets show up in CI."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtWidgets import QApplication
except ImportError:                                     # pragma: no cover
    QApplication = None


@unittest.skipIf(QApplication is None, "PyQt6 not installed")
class WindowTest(unittest.TestCase):
    def test_window_without_server(self):
        import tempfile
        import types
        with tempfile.TemporaryDirectory() as home:
            os.environ["XDG_CONFIG_HOME"] = home
            os.environ["XDG_STATE_HOME"] = home
            from lms_kontrol.application import Application
            from lms_kontrol.ui.window import MainWindow
            app = Application(types.SimpleNamespace(config=None, setup=False, hidden=False))
            window = MainWindow(app)
            for index in range(window.tabs.count()):
                window.tabs.setCurrentIndex(index)
                app.qt.processEvents()
            self.assertEqual(window.tabs.count(), 4)
            self.assertEqual(window._custom_specs(), [])     # the built-in My Music tab is never saved
            state = app.mpris_state()
            self.assertEqual(state["PlaybackStatus"], "Stopped")
            self.assertEqual(app.run_command(["nonsense"])[:5], "error")
            # the settings are a page of the window; Escape leaves them without saving
            results = []
            window.show_settings(results.append)
            page = window.settings_page
            self.assertIsNotNone(page)
            self.assertFalse(window.space.isEnabled())       # space toggles check boxes, not the player
            window.escape()
            app.qt.processEvents()
            self.assertEqual(results, [None])
            self.assertIsNone(window.settings_page)
            self.assertTrue(window.space.isEnabled())
            self.assertTrue(window.main_page.isEnabled())
            window.close()


class CliTest(unittest.TestCase):
    def test_unknown_command(self):
        from lms_kontrol.app import main
        self.assertEqual(main(["frobnicate"]), 2)


if __name__ == "__main__":
    unittest.main()
