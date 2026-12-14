# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""The control bar (always visible) and the "Now playing" page with cover and queue."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QAction, QPixmap
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QSizePolicy, QSlider,
                             QToolButton, QVBoxLayout, QWidget)

from ..i18n import tr
from .icons import icon

ROLE = Qt.ItemDataRole.UserRole


def _elide(label: QLabel, text: str) -> None:
    label.setToolTip(text)
    label.setText(label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max(50, label.width())))


def _clock(seconds: float) -> str:
    seconds = int(max(0, seconds))
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}" if seconds >= 3600 \
        else f"{seconds // 60}:{seconds % 60:02d}"


class ControlBar(QWidget):
    COVER = 56

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.cover = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.cover.setFixedSize(self.COVER, self.COVER)
        self.line1 = QLabel()
        self.line2 = QLabel()
        self.line2.setEnabled(False)
        font = self.line1.font()
        font.setBold(True)
        self.line1.setFont(font)
        for label in (self.line1, self.line2):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.prev = QToolButton(icon=icon("media-skip-backward"), toolTip=tr("Previous"), autoRaise=True)
        self.play = QToolButton(icon=icon("media-playback-start"), toolTip=tr("Play/Pause"),
                                autoRaise=True, iconSize=QSize(32, 32))
        self.next = QToolButton(icon=icon("media-skip-forward"), toolTip=tr("Next"), autoRaise=True)
        self.volume = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, toolTip=tr("Volume"))
        self.volume.setFixedWidth(120)
        self.volume_label = QLabel(minimumWidth=32)
        texts = QVBoxLayout()
        texts.addStretch()
        texts.addWidget(self.line1)
        texts.addWidget(self.line2)
        texts.addStretch()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.cover)
        layout.addLayout(texts, 1)
        for widget in (self.prev, self.play, self.next):
            layout.addWidget(widget)
        layout.addSpacing(8)
        layout.addWidget(QLabel(pixmap=icon("audio-volume-medium").pixmap(16, 16)))
        layout.addWidget(self.volume)
        layout.addWidget(self.volume_label)

        self._cover_path = None
        self._volume_timer = QTimer(self, singleShot=True, interval=120,
                                    timeout=lambda: app.set_volume(self.volume.value()))
        self.prev.clicked.connect(lambda: app.next(-1))
        self.next.clicked.connect(lambda: app.next(1))
        self.play.clicked.connect(app.player.toggle)
        self.volume.valueChanged.connect(self._on_slider)
        app.player.changed.connect(self.update_view)
        self.update_view()

    def _on_slider(self, value: int) -> None:
        self.volume_label.setText(f"{value}")
        if self.volume.isSliderDown() or self.volume.hasFocus() or self.underMouse():
            self._volume_timer.start()

    def update_view(self) -> None:
        player = self.app.player
        main, sub = player.headline()
        if not self.app.rpc.online:
            main, sub = (tr("Server offline") if self.app.rpc.online is False else tr("Connecting…")), ""
        elif player.status and not player.connected:
            sub = tr("Player offline")
        elif not main:
            main = tr("Not playing")
        _elide(self.line1, main)
        _elide(self.line2, sub)
        playing = player.mode == "play"
        self.play.setIcon(icon("media-playback-pause" if playing else "media-playback-start"))
        if not self.volume.isSliderDown() and not self._volume_timer.isActive():
            self.volume.blockSignals(True)
            self.volume.setValue(player.volume)
            self.volume.blockSignals(False)
            self.volume_label.setText(f"{player.volume}")
        path = player.artwork(self.COVER * 2)
        if path != self._cover_path:
            self._cover_path = path
            self.cover.setPixmap(icon("lms-kontrol", "audio-x-generic")
                                 .pixmap(self.COVER, self.COVER))
            if path:
                self.app.artwork.get(path, lambda pixmap, p=path: self._set_cover(p, pixmap))

    def _set_cover(self, path: str, pixmap: QPixmap) -> None:
        if path == self._cover_path:
            self.cover.setPixmap(pixmap.scaled(self.COVER, self.COVER, Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_view()


class NowPlaying(QWidget):
    COVER = 220

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.cover = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, minimumSize=QSize(self.COVER, self.COVER))
        self.title = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.details = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.time = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.time.setEnabled(False)
        for label in (self.title, self.details):
            label.setTextFormat(Qt.TextFormat.PlainText)
        font = self.title.font()
        font.setPointSizeF(font.pointSizeF() * 1.3)
        font.setBold(True)
        self.title.setFont(font)
        self.queue = QListWidget()
        self.queue.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        queue_label = QLabel(tr("Queue"))
        left = QVBoxLayout()
        left.addWidget(self.cover)
        left.addWidget(self.title)
        left.addWidget(self.details)
        left.addWidget(self.time)
        left.addStretch()
        right = QVBoxLayout()
        right.addWidget(queue_label)
        right.addWidget(self.queue, 1)
        layout = QHBoxLayout(self)
        layout.addLayout(left, 1)
        layout.addLayout(right, 1)

        self._cover_path = None
        self._clock = QTimer(self, interval=1000, timeout=self._tick)
        self._clock.start()
        self.queue.itemActivated.connect(lambda item: app.player.jump(self.queue.row(item)))
        self.queue.customContextMenuRequested.connect(self._queue_menu)
        app.player.changed.connect(self.update_view)
        app.player.queue_changed.connect(self.update_queue)
        self.update_view()

    def showEvent(self, event):
        super().showEvent(event)
        self.app.player.want_queue = True
        self.app.player.refresh_queue()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.app.player.want_queue = False

    def update_view(self) -> None:
        player = self.app.player
        main, sub = player.headline()
        self.title.setText(main or tr("Not playing"))
        self.details.setText(sub)
        self._tick()
        path = player.artwork(self.COVER * 2)
        if path != self._cover_path:
            self._cover_path = path
            self.cover.setPixmap(icon("lms-kontrol", "audio-x-generic")
                                 .pixmap(self.COVER // 2, self.COVER // 2))
            if path:
                self.app.artwork.get(path, lambda pixmap, p=path: self._set_cover(p, pixmap))
        self._mark_queue()

    def _set_cover(self, path: str, pixmap: QPixmap) -> None:
        if path == self._cover_path:
            self.cover.setPixmap(pixmap.scaled(self.COVER, self.COVER, Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))

    def _tick(self) -> None:
        player = self.app.player
        if player.duration > 0:
            self.time.setText(f"{_clock(player.elapsed)} / {_clock(player.duration)}")
        elif player.mode == "play" and player.remote:
            self.time.setText(_clock(player.elapsed))
        else:
            self.time.setText("")

    def update_queue(self) -> None:
        self.queue.clear()
        for number, track in enumerate(self.app.player.queue, 1):
            line = str(track.get("title") or "")
            if track.get("artist"):
                line += f" – {track['artist']}"
            item = QListWidgetItem(f"{number}. {line}")
            item.setData(ROLE, track)
            self.queue.addItem(item)
        self._mark_queue()

    def _mark_queue(self) -> None:
        current = self.app.player.index
        for row in range(self.queue.count()):
            item = self.queue.item(row)
            font = item.font()
            font.setBold(row == current)
            item.setFont(font)
        if 0 <= current < self.queue.count():
            self.queue.scrollToItem(self.queue.item(current))

    def _queue_menu(self, position) -> None:
        item = self.queue.itemAt(position)
        menu = QMenu(self)
        if item:
            row = self.queue.row(item)
            play = QAction(icon("media-playback-start"), tr("Play"), menu)
            play.triggered.connect(lambda: self.app.player.jump(row))
            remove = QAction(icon("list-remove"), tr("Remove from queue"), menu)
            remove.triggered.connect(lambda: self.app.player.remove(row))
            menu.addAction(play)
            menu.addAction(remove)
            menu.addSeparator()
        clear = QAction(icon("edit-clear-all"), tr("Clear queue"), menu)
        clear.triggered.connect(self.app.player.clear)
        menu.addAction(clear)
        menu.exec(self.queue.viewport().mapToGlobal(position))
