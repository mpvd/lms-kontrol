# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds the window without a server (offscreen), so broken widgets show up in CI."""
import copy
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
            # the speaker button sits left of the settings button and says why it cannot be used
            from unittest import mock
            from lms_kontrol import speaker
            self.assertFalse(window.speaker_button.isChecked())
            self.assertTrue(app.speaker.artwork().startswith(b"\x89PNG"))     # the cover LMS shows
            with mock.patch.object(speaker, "missing_tools", return_value=["pw-record"]):
                window.update_speaker()
                self.assertFalse(window.speaker_button.isEnabled())
                self.assertIn("pw-record", window.speaker_button.toolTip())
                app.speaker.start()                          # refused, nothing started
                self.assertEqual(app.speaker.state, "off")
            self.assertEqual(app.run_command(["nonsense"])[:5], "error")
            # the settings are a page of the window; every change takes effect at once, Escape only leaves
            changes, links = [], []
            window.show_settings(changes.append, links.append)
            page = window.settings_page
            self.assertIsNotNone(page)
            self.assertFalse(page.buttons.isVisible())       # no Save / Cancel
            self.assertFalse(window.space.isEnabled())       # space toggles check boxes, not the player
            app.qt.processEvents()
            self.assertEqual(changes, [])                    # opening the page changes nothing
            before = copy.copy(app.config)
            before.player_id = "zz"                          # chosen in the window meanwhile: kept
            page.osd.setChecked(not before.osd)
            page.step.setValue(7)
            self.assertEqual(changes, [])                    # reported after a short pause, as one change
            window.escape()                                  # leaving reports what is still waiting
            app.qt.processEvents()
            self.assertEqual(changes, [page])
            after = copy.copy(before)
            page.fill_changes(after)
            self.assertEqual((after.osd, after.volume_step, after.player_id), (not before.osd, 7, "zz"))
            self.assertEqual(after.dock, before.dock)
            self.assertIsNone(window.settings_page)
            self.assertTrue(window.space.isEnabled())
            self.assertTrue(window.main_page.isEnabled())
            window.close()


@unittest.skipIf(QApplication is None, "PyQt6 not installed")
class SetupPageTest(unittest.TestCase):
    def test_keeps_player_and_links(self):
        import tempfile
        from PyQt6.QtCore import Qt
        with tempfile.TemporaryDirectory() as home:
            os.environ["XDG_CONFIG_HOME"] = home
            os.environ["XDG_STATE_HOME"] = home
            app = QApplication.instance() or QApplication([])
            from lms_kontrol import config
            from lms_kontrol.ui.setup import SetupPage
            page = SetupPage(config.Config(player_id="aa", player_name="Kitchen"))
            # the server is not asked here: the configured player is listed anyway, so Save works
            self.assertEqual(page.players.count(), 1)
            self.assertIsNotNone(page.players.currentItem())
            page._on_players({"players_loop": [{"playerid": "bb", "name": "Bath", "connected": 1},
                                               {"playerid": "cc", "name": "TV", "connected": 1}]})
            self.assertEqual(page.players.count(), 3)            # aa (not connected) stays
            self.assertEqual(page._chosen_id(), "aa")
            page._on_groups({"syncgroups_loop": [{"sync_members": "aa,bb"}]})
            states = {page.linked.item(r).data(Qt.ItemDataRole.UserRole): page.linked.item(r).checkState()
                      for r in range(page.linked.count())}
            self.assertEqual(states, {"bb": Qt.CheckState.Checked, "cc": Qt.CheckState.Unchecked})
            for row in range(page.linked.count()):              # unlink bb, link cc
                item = page.linked.item(row)
                item.setCheckState(Qt.CheckState.Unchecked if item.checkState() == Qt.CheckState.Checked
                                   else Qt.CheckState.Checked)
            self.assertEqual(page._linked_commands(), [("aa", ["sync", "cc"]), ("bb", ["sync", "-"])])
            app.processEvents()

    def test_instant_links(self):
        import tempfile
        from PyQt6.QtCore import Qt
        with tempfile.TemporaryDirectory() as home:
            os.environ["XDG_CONFIG_HOME"] = home
            os.environ["XDG_STATE_HOME"] = home
            app = QApplication.instance() or QApplication([])
            from lms_kontrol import config
            from lms_kontrol.ui.setup import SetupPage
            page = SetupPage(config.Config(player_id="aa", player_name="Kitchen"), instant=True)
            sent, changes = [], []
            page.links_changed.connect(sent.append)
            page.changed.connect(lambda: changes.append(True))
            page._on_players({"players_loop": [{"playerid": "aa", "name": "Kitchen", "connected": 1},
                                               {"playerid": "bb", "name": "Bath", "connected": 1}]})
            page._on_groups({"syncgroups_loop": []})
            page.flush()
            # the list was filled anew, but with the same player: fill_changes leaves the settings as they are
            cfg = config.Config(host="lms.lan", player_id="aa", player_name="Kitchen")
            page.fill_changes(cfg)
            self.assertEqual(cfg.player_id, "aa")
            self.assertEqual(sent, [])                       # filling the list links nothing
            item = page.linked.item(0)
            item.setCheckState(Qt.CheckState.Checked)        # link bb at once
            item.setCheckState(Qt.CheckState.Unchecked)      # and unlink it again
            self.assertEqual(sent, [[("aa", ["sync", "bb"])], [("bb", ["sync", "-"])]])
            app.processEvents()


@unittest.skipIf(QApplication is None, "PyQt6 not installed")
class AboutTest(unittest.TestCase):
    def test_facts(self):
        import types
        app = QApplication.instance() or QApplication([])
        from lms_kontrol import __version__
        from lms_kontrol.ui.about import AboutDialog
        answers = []
        rpc = types.SimpleNamespace(request=lambda player, command, ok, error=None: answers.append((command, ok, error)))
        dialog = AboutDialog(types.SimpleNamespace(rpc=rpc))
        self.assertEqual(answers[0][0], ["version", "?"])
        answers[0][1]({"_version": "9.1.0"})
        text = dialog.text()
        self.assertIn(f"lms-kontrol: {__version__}", text)
        self.assertIn("Server: Lyrion Music Server 9.1.0", text)        # English, for an issue
        self.assertIn("Qt / PyQt: ", text)
        answers[0][2]("refused")
        self.assertIn("Server: not reachable", dialog.text())
        dialog.copy_facts()
        self.assertEqual(app.clipboard().text(), dialog.text())
        dialog.close()
        app.processEvents()


class CliTest(unittest.TestCase):
    def test_unknown_command(self):
        from lms_kontrol.app import main
        self.assertEqual(main(["frobnicate"]), 2)


if __name__ == "__main__":
    unittest.main()
