# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
import ast
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lms_kontrol import i18n  # noqa: E402


def used_texts() -> set[str]:
    texts = set()
    for path in (ROOT / "lms_kontrol").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args \
                    and isinstance(node.args[0], ast.Constant):
                texts.add(node.args[0].value)
    return texts


class Translations(unittest.TestCase):
    def test_languages(self):
        self.assertTrue({"en", "de", "es", "fr", "it"} <= set(i18n.available()))

    def test_every_text_everywhere(self):
        english = json.loads((i18n.LOCALES / "en.json").read_text(encoding="utf-8"))
        self.assertEqual(used_texts() - set(english), set(), "texts missing in en.json")
        for path in i18n.LOCALES.glob("*.json"):
            table = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(set(table), set(english), path.name)
            for key, value in table.items():
                self.assertEqual(set(re.findall(r"{\w+}", key)), set(re.findall(r"{\w+}", value)),
                                 f"{path.name}: placeholders of {key!r}")

    def test_switch(self):
        i18n.set_language("fr")
        self.assertEqual(i18n.tr("Favorites"), "Favoris")
        i18n.set_language("xx")
        self.assertEqual(i18n.tr("Favorites"), "Favorites")
        i18n.set_language("de")
        self.assertEqual(i18n.tr("Volume {volume} %", volume=5), "Lautstärke 5 %")


if __name__ == "__main__":
    unittest.main()
