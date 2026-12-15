# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lms_kontrol.ui.dial import SEGMENTS, angle_for, value_at  # noqa: E402


class DialTest(unittest.TestCase):
    def test_positions(self):
        self.assertEqual(value_at(-1, 1), 0)          # bottom left
        self.assertEqual(value_at(0, -1), 50)         # top
        self.assertEqual(value_at(1, 1), 100)         # bottom right
        self.assertEqual(value_at(-1, 0), 17)         # left
        self.assertEqual(value_at(-0.1, 1), 0)        # gap at the bottom, left half
        self.assertEqual(value_at(0.1, 1), 100)       # gap at the bottom, right half

    def test_angles(self):
        self.assertEqual(angle_for(0), 225)
        self.assertEqual(angle_for(100), -45)
        self.assertEqual(angle_for(150), -45)

    def test_digits(self):
        self.assertEqual(set(SEGMENTS), set("0123456789"))
        self.assertEqual(SEGMENTS["8"], "abcdefg")
        self.assertTrue(all(set(lit) <= set("abcdefg") for lit in SEGMENTS.values()))


if __name__ == "__main__":
    unittest.main()
