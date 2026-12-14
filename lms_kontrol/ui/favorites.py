# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Favorites: play, rename, delete, sort by drag and drop, add the current stream."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import (QAbstractItemView, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem,
                             QMenu, QMessageBox, QPushButton, QVBoxLayout, QWidget)

from .. import protocol
from ..i18n import tr
from .icons import icon

ROLE = Qt.ItemDataRole.UserRole
ICON = 40


class FavoritesList(QListWidget):
    """A list whose drops are reported instead of applied: the server decides the order."""

    def __init__(self, on_move, parent=None):
        super().__init__(parent)
        self._on_move = on_move
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def dropEvent(self, event):
        source = self.currentRow()
        target_item = self.itemAt(event.position().toPoint())
        target = self.row(target_item) if target_item else self.count() - 1
        event.ignore()
        if source >= 0 and target >= 0 and source != target:
            self._on_move(source, target)


class FavoritesView(QWidget):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.list = FavoritesList(app.favorites.move)
        self.list.setIconSize(QSize(ICON, ICON))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.add_current = QPushButton(icon("list-add"), tr("Add current stream"))
        hint = QLabel(tr("Drag to sort. Double-click to play."))
        hint.setEnabled(False)
        bottom = QHBoxLayout()
        bottom.addWidget(hint, 1)
        bottom.addWidget(self.add_current)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.addWidget(self.list, 1)
        layout.addLayout(bottom)

        self.list.itemDoubleClicked.connect(lambda item: self.play(self.list.row(item)))
        self.list.itemActivated.connect(lambda item: self.play(self.list.row(item)))
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.add_current.clicked.connect(app.add_current_favorite)
        app.favorites.changed.connect(self.refresh)
        app.player.changed.connect(self._mark_current)
        self.refresh()

    def refresh(self) -> None:
        row = self.list.currentRow()
        self.list.clear()
        for fav in self.app.favorites.items:
            item = QListWidgetItem(str(fav.get("name") or ""))
            item.setData(ROLE, fav)
            if fav.get("hasitems"):
                item.setIcon(icon("folder"))
                item.setToolTip(tr("Folder (open it in the web interface)"))
            else:
                item.setIcon(icon("media-playback-start"))
            path = protocol.artwork_path(fav.get("image"), ICON * 2)
            if path:
                self.app.artwork.get(path, lambda pixmap, w=item: self._set_icon(w, pixmap))
            self.list.addItem(item)
        if 0 <= row < self.list.count():
            self.list.setCurrentRow(row)
        self._mark_current()

    @staticmethod
    def _set_icon(item: QListWidgetItem, pixmap) -> None:
        try:
            item.setIcon(QIcon(pixmap))
        except RuntimeError:
            pass

    def _mark_current(self) -> None:
        url = self.app.player.url.rstrip("/")
        for row in range(self.list.count()):
            item = self.list.item(row)
            fav = item.data(ROLE) or {}
            font = item.font()
            font.setBold(bool(url) and (fav.get("url") or "").rstrip("/") == url)
            item.setFont(font)
        self.add_current.setEnabled(bool(self.app.player.url) and not self.app.favorites.contains_url(url))

    def play(self, row: int) -> None:
        fav = self.app.favorites.items[row] if 0 <= row < len(self.app.favorites.items) else None
        if fav and fav.get("isaudio"):
            self.app.play_favorite(row)

    def _context_menu(self, position) -> None:
        item = self.list.itemAt(position)
        if not item:
            return
        row = self.list.row(item)
        menu = QMenu(self)
        play = QAction(icon("media-playback-start"), tr("Play"), menu)
        play.triggered.connect(lambda: self.play(row))
        rename = QAction(icon("edit-rename"), tr("Rename…"), menu)
        rename.triggered.connect(lambda: self.rename(row))
        delete = QAction(icon("edit-delete"), tr("Delete"), menu)
        delete.triggered.connect(lambda: self.delete(row))
        for action in (play, rename, delete):
            menu.addAction(action)
        menu.exec(self.list.viewport().mapToGlobal(position))

    def rename(self, row: int) -> None:
        name = self.app.favorites.items[row].get("name", "")
        new, ok = QInputDialog.getText(self, tr("Rename favorite"), tr("New name:"), text=name)
        if ok and new.strip() and new.strip() != name:
            self.app.favorites.rename(row, new.strip())

    def delete(self, row: int) -> None:
        name = self.app.favorites.items[row].get("name", "")
        answer = QMessageBox.question(self, tr("Delete favorite"),
                                      tr("Delete “{name}” from the favorites?", name=name))
        if answer == QMessageBox.StandardButton.Yes:
            self.app.favorites.delete(row)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete and self.list.currentRow() >= 0:
            self.delete(self.list.currentRow())
        elif event.key() == Qt.Key.Key_F2 and self.list.currentRow() >= 0:
            self.rename(self.list.currentRow())
        else:
            super().keyPressEvent(event)
