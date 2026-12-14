# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Translations: one JSON file per language in locales/ (English texts as keys). See CONTRIBUTING.md.

The texts of the server's own menus (library, radio, plugins) come from LMS in the server's language.
"""

from __future__ import annotations

import json
import locale
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

LOCALES = Path(__file__).resolve().parent / "locales"

_language: str | None = None
_table: dict[str, str] = {}


def available() -> dict[str, str]:
    """Language code → name of the language in that language."""
    result = {}
    for path in sorted(LOCALES.glob("*.json")):
        try:
            result[path.stem] = json.loads(path.read_text(encoding="utf-8")).get("_name", path.stem)
        except (OSError, ValueError):
            continue
    return result


def system_language() -> str:
    value = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANGUAGE") \
        or os.environ.get("LANG") or (locale.getlocale()[0] or "")
    codes = available()
    for part in value.split(":"):
        code = part.split(".")[0].split("@")[0]
        for candidate in (code, code.split("_")[0]):
            if candidate in codes:
                return candidate
    return "en"


def set_language(code: str | None) -> None:
    """code: a language code, or "auto"/None for the system language. Unknown codes fall back to English."""
    global _language, _table
    if not code or code == "auto":
        code = system_language()
    if code not in available():
        log.warning("Unknown language %s, using English", code)
        code = "en"
    _language = code
    try:
        data = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        log.warning("Cannot read translation %s: %s", code, error)
        data = {}
    _table = {key: value for key, value in data.items() if not key.startswith("_") and isinstance(value, str)}


def language() -> str:
    if _language is None:
        set_language(None)
    return _language


def tr(text: str, **values) -> str:
    language()
    text = _table.get(text) or text
    return text.format(**values) if values else text
