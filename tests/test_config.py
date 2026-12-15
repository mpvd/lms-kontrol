# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lms_kontrol import config  # noqa: E402


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "sub" / "lms-kontrol.ini"

    def tearDown(self):
        self.dir.cleanup()

    def test_defaults_without_file(self):
        cfg = config.load(self.path)
        self.assertFalse(cfg.configured)
        self.assertEqual(cfg.port, 9000)
        self.assertTrue(cfg.tray)

    def test_round_trip(self):
        cfg = config.load(self.path)
        cfg.host, cfg.player_id, cfg.player_name, cfg.show_in, cfg.volume_step = "lms.lan", "aa:bb", "Küche", "tray", 5
        config.save(cfg)
        again = config.load(self.path)
        self.assertEqual((again.host, again.player_id, again.player_name, again.show_in, again.volume_step),
                         ("lms.lan", "aa:bb", "Küche", "tray", 5))
        self.assertTrue(again.configured)
        self.assertEqual(again.base_url, "http://lms.lan:9000")
        self.assertNotIn("password", self.path.read_text(encoding="utf-8").split("\n", 1)[1])

    def test_window_options(self):
        cfg = config.load(self.path)
        self.assertEqual((cfg.opacity, cfg.dock, cfg.keep_above), (100, "off", False))
        cfg.opacity, cfg.dock, cfg.keep_above = 85, "right", True
        config.save(cfg)
        again = config.load(self.path)
        self.assertEqual((again.opacity, again.dock, again.keep_above), (85, "right", True))
        self.path.write_text("[ui]\nopacity = 3\ndock = top\n", encoding="utf-8")
        bad = config.load(self.path)
        self.assertEqual((bad.opacity, bad.dock), (50, "off"))

    def test_bad_values_fall_back(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("[server]\nport = abc\ncli_port = 99999\n[control]\nvolume_step = 500\n"
                             "[ui]\ntray = maybe\n", encoding="utf-8")
        cfg = config.load(self.path)
        self.assertEqual((cfg.port, cfg.cli_port, cfg.volume_step, cfg.show_in), (9000, 9090, 25, "both"))

    def test_old_tray_setting(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("[ui]\ntray = false\n", encoding="utf-8")
        self.assertEqual(config.load(self.path).show_in, "taskbar")
        self.path.write_text("[ui]\nshow_in = nonsense\n", encoding="utf-8")
        self.assertEqual(config.load(self.path).show_in, "both")

    def test_broken_file(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b"\xff\xfe not ini at all [")
        self.assertFalse(config.load(self.path).configured)

    def test_ipv6_url(self):
        self.assertEqual(config.Config(host="fd00::1").base_url, "http://[fd00::1]:9000")


if __name__ == "__main__":
    unittest.main()
