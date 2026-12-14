# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lms_kontrol.layout import Layout  # noqa: E402

STATIONS = {"title": "My Stations", "action": {"cmd": ["radiostationlist", "items"],
                                               "params": {"menu": "radiostationlist"}}}


class LayoutTest(unittest.TestCase):
    def test_round_trip_and_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layout.json"
            layout = Layout(path)
            self.assertEqual((layout.tabs, layout.home), ([], []))
            layout.tabs.append(STATIONS)
            layout.home.append({"title": "Radio", "node": "radios"})
            layout.save()
            again = Layout(path)
            self.assertEqual(again.tabs, [STATIONS])
            self.assertEqual(again.home, [{"title": "Radio", "node": "radios"}])
            path.write_text(json.dumps({"tabs": [STATIONS, {"title": 3}, {"title": "x", "action": {"cmd": "no"}}],
                                        "home": "nonsense"}), encoding="utf-8")
            broken = Layout(path)
            self.assertEqual((broken.tabs, broken.home), ([STATIONS], []))
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(Layout(path).tabs, [])


if __name__ == "__main__":
    unittest.main()
