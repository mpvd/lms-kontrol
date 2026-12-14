# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generic browser for the server's menus (library, radio, My Stations, apps, search …)."""

from __future__ import annotations

import itertools
import logging
from dataclasses import dataclass, field

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QToolButton,
                             QVBoxLayout, QWidget)

from .. import protocol
from ..i18n import tr
from .icons import icon

log = logging.getLogger(__name__)

PAGE = 100
ICON = 40
ROLE = Qt.ItemDataRole.UserRole
# home menu entries that are not for browsing (they have their own place or belong to the player's settings)
HIDDEN_IDS = {"favorites", "playerpower", "settings", "radio", "extras"}
HIDDEN_NODES = {"settings", "advancedSettings", "settingsAudio", "settingsBrightness", "screenSettings"}


@dataclass
class Level:
    title: str
    items: list = field(default_factory=list)
    base: dict | None = None
    action: dict | None = None          # None: a static level from the home menu
    count: int = 0
    text: str | None = None             # search text for input levels
    input: dict | None = None
    loading: bool = False
    scroll: int = 0
    serial: int = 0


class Browser(QWidget):
    message = pyqtSignal(str)

    def __init__(self, app, spec: dict | None = None, parent=None, builtin: bool = False):
        """spec None: the server's home menu. Otherwise an entry point (see layout.py) as root.

        builtin: a fixed tab of the window (e.g. My Music), never saved in the layout."""
        super().__init__(parent)
        self.app = app
        self.spec = spec
        self.builtin = builtin
        self._serial = itertools.count(1)
        self._stack: list[Level] = []

        self.back = QToolButton(icon=icon("go-previous"), toolTip=tr("Back"), autoRaise=True)
        self.home = QToolButton(icon=icon("go-home"), toolTip=tr("Home"), autoRaise=True)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.search = QLineEdit(clearButtonEnabled=True)
        self.list = QListWidget(iconSize=QSize(ICON, ICON), uniformItemSizes=False, wordWrap=True)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.status = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.status.setEnabled(False)

        top = QHBoxLayout()
        top.addWidget(self.back)
        top.addWidget(self.home)
        top.addWidget(self.title, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.search)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.status)

        self.back.clicked.connect(self.go_back)
        self.home.clicked.connect(self.go_home)
        self.search.returnPressed.connect(self._on_search)
        self.list.itemActivated.connect(self._on_activated)
        self.list.customContextMenuRequested.connect(self._on_context_menu)
        self.list.verticalScrollBar().valueChanged.connect(self._maybe_more)
        app.home_menu.changed.connect(self._on_home)
        self.reset()

    # --- root level ------------------------------------------------------------------------------------------------
    @property
    def _home(self) -> list[dict]:
        return self.app.home_menu.items

    def reset(self) -> None:
        """Start again at the root (after a player change or a changed layout)."""
        spec = self.spec
        if spec and spec.get("action"):
            root = Level(spec.get("title", ""), action=spec["action"], input=spec.get("input"))
            self._stack = [root]
            self._show_level()
            if not root.input:
                self._load(root)
        else:
            self._stack = [Level(spec.get("title", "") if spec else tr("Home"), self._root_items())]
            self._show_level()

    def _root_items(self) -> list[dict]:
        if self.spec:
            return self._children(self.spec.get("node", ""))
        shortcuts = [{"text": entry.get("title", ""), "_shortcut": entry, "_index": index,
                      "icon": entry.get("icon")}
                     for index, entry in enumerate(self.app.layout.home)]
        return shortcuts + self._children("home")

    def _on_home(self) -> None:
        if self.spec and self.spec.get("action"):
            return
        root = Level(self._stack[0].title if self._stack else tr("Home"), self._root_items())
        if len(self._stack) <= 1:
            self._stack = [root]
            self._show_level()
        else:
            self._stack[0] = root           # shown again when the user goes back

    def _children(self, node: str) -> list[dict]:
        children = [item for item in self._home
                    if item.get("node") == node and item.get("id") not in HIDDEN_IDS
                    and item.get("id") not in HIDDEN_NODES and not str(item.get("id", "")).startswith("settings")
                    and (item.get("actions") or item.get("isANode") or self._has_children(item.get("id")))]

        def weight(item):
            try:
                return float(item.get("weight", 100))
            except (TypeError, ValueError):
                return 100.0
        return sorted(children, key=lambda item: (weight(item), str(item.get("text", "")).lower()))

    def _has_children(self, node_id) -> bool:
        return bool(node_id) and any(item.get("node") == node_id for item in self._home)

    # --- navigation -----------------------------------------------------------------------------------------------
    @property
    def level(self) -> Level | None:
        return self._stack[-1] if self._stack else None

    def go_back(self) -> None:
        if len(self._stack) > 1:
            self._stack.pop()
            self._show_level()

    def go_home(self) -> None:
        del self._stack[1:]
        self._show_level()

    def open_spec(self, spec: dict) -> None:
        if self.level:
            self.level.scroll = self.list.verticalScrollBar().value()
        if spec.get("action"):
            self.open_action(spec.get("title", ""), spec["action"], spec.get("input"))
        else:
            self._stack.append(Level(spec.get("title", ""), self._children(spec.get("node", ""))))
            self._show_level()

    def spec_for(self, item: dict) -> dict | None:
        """A saved entry point for an item that opens a list, or None (for tracks, stations …)."""
        if item.get("_shortcut"):
            return dict(item["_shortcut"])
        title = protocol.first_line(item)
        picture = item.get("icon") or item.get("icon-id")
        if self.level and self.level.action is None and (item.get("isANode") or self._has_children(item.get("id"))):
            return {"title": title, "node": item.get("id"), "icon": picture}
        action = protocol.click_action(item, self.level.base if self.level else None)
        if not action:
            return None
        if protocol.needs_input(item):
            spec = item.get("input") if isinstance(item.get("input"), dict) else {}
            return {"title": title, "action": action, "input": {"title": spec.get("title") or title},
                    "icon": picture}
        if protocol.is_listing(action) and item.get("type") not in ("audio",):
            return {"title": title, "action": action, "icon": picture}
        return None

    def open_action(self, title: str, action: dict, input_spec: dict | None = None) -> None:
        if self.level:
            self.level.scroll = self.list.verticalScrollBar().value()
        level = Level(title, action=action, input=input_spec)
        self._stack.append(level)
        self._show_level()
        if not input_spec:
            self._load(level)

    def _show_level(self) -> None:
        level = self.level
        self.back.setEnabled(len(self._stack) > 1)
        self.home.setEnabled(len(self._stack) > 1)
        self.title.setText(level.title if level else tr("Home"))
        searching = bool(level and level.input)
        self.search.setVisible(searching)
        if searching:
            self.search.setPlaceholderText(str(level.input.get("title") or tr("Search…")))
            self.search.setText(level.text or "")
            self.search.setFocus()
        self._render()
        if level:
            self.list.verticalScrollBar().setValue(level.scroll)

    def _render(self) -> None:
        self.list.clear()
        level = self.level
        if not level:
            self.status.setText(tr("Loading…"))
            return
        for item in level.items:
            self.list.addItem(self._make_item(item))
        if level.loading:
            self.status.setText(tr("Loading…"))
        elif not level.items and (level.action or not level.input) and not (level.input and level.text is None):
            self.status.setText(tr("Nothing here."))
        else:
            self.status.setText("")

    def _make_item(self, item: dict) -> QListWidgetItem:
        text = str(item.get("text") or item.get("name") or "")
        widget_item = QListWidgetItem(text)
        widget_item.setData(ROLE, item)
        action = protocol.click_action(item, self.level.base if self.level else None)
        browsable = item.get("_shortcut") or item.get("isANode") or self._has_children(item.get("id")) \
            or item.get("hasitems") \
            or item.get("type") in ("link", "directory", "search") or protocol.needs_input(item)
        if not action and not browsable:
            widget_item.setFlags(widget_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        if item.get("type") == "audio" or item.get("goAction") == "play":
            fallback = "media-playback-start"
        elif protocol.needs_input(item):
            fallback = "system-search"
        elif browsable or (action and protocol.is_listing(action)):
            fallback = "folder"            # also music folders and albums: type "playlist", but a click opens them
        elif item.get("type") == "playlist":
            fallback = "media-playback-start"
        else:
            fallback = ""
        if fallback:
            widget_item.setIcon(icon(fallback))
        window = item.get("window") if isinstance(item.get("window"), dict) else {}
        picture = item.get("icon") or item.get("icon-id") or item.get("image") or window.get("icon-id")
        path = protocol.artwork_path(picture, ICON * 2) if picture else None
        if path:
            self.app.artwork.get(path, lambda pixmap, w=widget_item: self._set_icon(w, pixmap))
        return widget_item

    def _set_icon(self, widget_item: QListWidgetItem, pixmap) -> None:
        try:
            widget_item.setIcon(QIcon(pixmap))
        except RuntimeError:
            pass

    # --- loading --------------------------------------------------------------------------------------------------
    def _load(self, level: Level, start: int = 0) -> None:
        if level.loading or not level.action:
            return
        level.loading = True
        level.serial = next(self._serial)
        serial = level.serial
        command = protocol.build_command(level.action, start, PAGE, level.text)
        player = self.app.player.player_id
        if level is self.level:
            self.status.setText(tr("Loading…"))
        self.app.rpc.request(player, command, lambda result: self._on_loaded(level, serial, start, result),
                             lambda error: self._on_failed(level, serial, error))

    def _on_loaded(self, level: Level, serial: int, start: int, result: dict) -> None:
        if serial != level.serial:
            return
        level.loading = False
        if start == 0:
            level.items = []
            level.base = result.get("base") or level.base
            if result.get("title") and level.input is None:
                level.title = str(result["title"])
        new = [item for item in (result.get("item_loop") or []) if isinstance(item, dict)]
        level.items.extend(new)
        try:
            level.count = int(result.get("count", len(level.items)))
        except (TypeError, ValueError):
            level.count = len(level.items)
        if level is not self.level:
            return
        if start == 0:
            self.title.setText(level.title)
            self._render()
        else:
            for item in new:
                self.list.addItem(self._make_item(item))
            self.status.setText("")

    def _on_failed(self, level: Level, serial: int, error: str) -> None:
        if serial == level.serial:
            level.loading = False
            if level is self.level:
                self.status.setText(tr("Cannot reach the server: {error}", error=error))

    def _maybe_more(self, value: int) -> None:
        level = self.level
        bar = self.list.verticalScrollBar()
        if level and level.action and not level.loading and len(level.items) < level.count \
                and value >= bar.maximum() - bar.pageStep():
            self._load(level, len(level.items))

    def _on_search(self) -> None:
        level = self.level
        if level and level.input:
            level.text = self.search.text().strip()
            if level.text:
                self._load(level)

    # --- actions --------------------------------------------------------------------------------------------------
    def _on_activated(self, widget_item: QListWidgetItem) -> None:
        item = widget_item.data(ROLE)
        if isinstance(item, dict):
            self.activate(item)

    def activate(self, item: dict) -> None:
        if item.get("_shortcut"):
            self.open_spec(item["_shortcut"])
            return
        title = protocol.first_line(item)
        node_id = item.get("id")
        if self.level and self.level.action is None and (item.get("isANode") or self._has_children(node_id)):
            if self.level:
                self.level.scroll = self.list.verticalScrollBar().value()
            self._stack.append(Level(title, self._children(node_id)))
            self._show_level()
            return
        base = self.level.base if self.level else None
        action = protocol.click_action(item, base)
        if not action:
            return
        if protocol.needs_input(item):
            spec = item.get("input") if isinstance(item.get("input"), dict) else {}
            self.open_action(title, action, {"title": spec.get("title") or title})
            return
        self.run(action, title)

    def run(self, action: dict, title: str) -> None:
        if protocol.is_listing(action):
            self.open_action(title, action)
            return
        command = protocol.build_command(action)
        self.app.player.command(command, callback=lambda _r: self._after(action.get("nextWindow")))

    def _after(self, window) -> None:
        if window in ("parent", "parentNoRefresh"):
            self.go_back()
        elif window == "grandparent":
            self.go_back()
            self.go_back()
        elif window in ("refresh", "refreshOrigin") and self.level and self.level.action:
            self._load(self.level)
        elif window == "home":
            self.go_home()

    def _favorite_from_folder(self, action: dict, title: str) -> None:
        def found(result: dict) -> None:
            for child in result.get("item_loop") or []:
                candidate = protocol.favorite_candidate(child) if isinstance(child, dict) else None
                if candidate:
                    candidate["title"] = title or candidate["title"]
                    self.app.add_favorite(candidate)
                    return
            self.app.osd.text(tr("No stream found to save."), "dialog-warning")
        self.app.rpc.request(self.app.player.player_id, protocol.build_command(action, 0, 20), found)

    def _on_context_menu(self, position) -> None:
        widget_item = self.list.itemAt(position)
        item = widget_item.data(ROLE) if widget_item else None
        if not isinstance(item, dict):
            return
        base = self.level.base if self.level else None
        menu = QMenu(self)
        title = protocol.first_line(item)
        for name, label, icon_name in (("play", tr("Play now"), "media-playback-start"),
                                  ("add-hold", tr("Play next"), "go-next"),
                                  ("add", tr("Add to queue"), "list-add")):
            action = protocol.resolve_action(item, base, name)
            if action and not protocol.needs_input(item):
                entry = QAction(icon(icon_name), label, menu)
                entry.triggered.connect(lambda _c=False, a=action: self.app.player.command(protocol.build_command(a)))
                menu.addAction(entry)
        candidate = protocol.favorite_candidate(item)
        go = protocol.click_action(item, base)
        if candidate:
            entry = QAction(icon("starred-symbolic", "bookmarks"), tr("Add to favorites"), menu)
            entry.triggered.connect(lambda _c=False, c=candidate: self.app.add_favorite(c))
            menu.addAction(entry)
        elif item.get("type") == "directory" and go and protocol.is_listing(go):
            # e.g. a RadioBrowser search result: the stream itself is one level down
            entry = QAction(icon("starred-symbolic", "bookmarks"), tr("Add to favorites"), menu)
            entry.triggered.connect(lambda _c=False, a=go, t=title: self._favorite_from_folder(a, t))
            menu.addAction(entry)
        spec = self.spec_for(item)
        if item.get("_shortcut"):
            menu.addSeparator()
            entry = QAction(icon("list-remove"), tr("Remove from start page"), menu)
            entry.triggered.connect(lambda _c=False, i=item["_index"]: self.app.remove_home_shortcut(i))
            menu.addAction(entry)
        elif spec:
            menu.addSeparator()
            entry = QAction(icon("tab-new"), tr("Open as own tab"), menu)
            entry.triggered.connect(lambda _c=False, sp=spec: self.app.add_tab(sp))
            menu.addAction(entry)
            entry = QAction(icon("go-home"), tr("Show on start page"), menu)
            entry.triggered.connect(lambda _c=False, sp=spec: self.app.add_home_shortcut(sp))
            menu.addAction(entry)
        more = protocol.resolve_action(item, base, "more")
        if more:
            menu.addSeparator()
            entry = QAction(icon("view-more-symbolic"), tr("More…"), menu)
            entry.triggered.connect(lambda _c=False, a=more: self.open_action(title, a))
            menu.addAction(entry)
        if not menu.isEmpty():
            menu.exec(self.list.viewport().mapToGlobal(position))
