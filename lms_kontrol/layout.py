# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""The user's own entry points: extra tabs and shortcuts on the start page of the "Home" tab.

An entry point is {"title", "node"} for a folder of the server's home menu (e.g. "radios"), or
{"title", "action", "input"} for anything that opens a list (an app, My Stations, a search …).
Stored in ~/.config/lms-kontrol/layout.json.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .config import config_dir

log = logging.getLogger(__name__)


def _valid(entry) -> bool:
    if not isinstance(entry, dict) or not isinstance(entry.get("title"), str):
        return False
    action = entry.get("action")
    if action is not None:
        return isinstance(action, dict) and isinstance(action.get("cmd"), list) \
            and isinstance(action.get("params", {}), dict)
    return isinstance(entry.get("node"), str)


class Layout:
    def __init__(self, path: Path | None = None):
        self.path = path or config_dir() / "layout.json"
        self.tabs: list[dict] = []
        self.home: list[dict] = []
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as error:
            log.warning("Ignoring unreadable %s: %s", self.path, error)
            return
        if isinstance(data, dict):
            self.tabs = [entry for entry in data.get("tabs") or [] if _valid(entry)]
            self.home = [entry for entry in data.get("home") or [] if _valid(entry)]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_name(self.path.name + ".tmp")
        temp.write_text(json.dumps({"tabs": self.tabs, "home": self.home}, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        os.replace(temp, self.path)
