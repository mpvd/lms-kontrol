# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""The control bar (always visible) and the "Now playing" page: cover, volume knob, queue and seek bar."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QAction, QPixmap
from PyQt6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QSizePolicy,
                             QSlider, QStyle, QToolButton, QVBoxLayout, QWidget)

from ..i18n import tr
from .dial import VolumeDial
from .icons import icon

ROLE = Qt.ItemDataRole.UserRole


def _elide(label: QLabel, text: str) -> None:
    label.setToolTip(text)
    label.setText(label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max(50, label.width())))


def _clock(seconds: float) -> str:
    seconds = int(max(0, seconds))
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}" if seconds >= 3600 \
        else f"{seconds // 60}:{seconds % 60:02d}"


class SeekSlider(QSlider):
    """A slider that jumps to where it is clicked, instead of moving one page towards it."""

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.maximum() > self.minimum():
            value = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(event.position().x()),
                                                   max(1, self.width()))
            self.setValue(value)
        super().mousePressEvent(event)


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


SHUFFLE = {0: "Shuffle: off", 1: "Shuffle: songs", 2: "Shuffle: albums"}
REPEAT = {0: "Repeat: off", 1: "Repeat: this song", 2: "Repeat: whole queue"}


class NowPlaying(QWidget):
    COVER = 220

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.cover = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, minimumSize=QSize(160, 160))
        self.title = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.details = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.facts = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.format = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        for label in (self.title, self.details, self.facts, self.format):
            label.setTextFormat(Qt.TextFormat.PlainText)
        for label in (self.facts, self.format):
            label.setEnabled(False)

        # sleep timer: a button with a menu, showing the time left while it runs
        self.sleep = QToolButton(icon=icon("chronometer", "player-time", "clock"), autoRaise=True,
                                 toolButtonStyle=Qt.ToolButtonStyle.ToolButtonTextBesideIcon,
                                 popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        self.sleep_menu = QMenu(self)
        self.sleep_menu.aboutToShow.connect(self._fill_sleep_menu)
        self.sleep.setMenu(self.sleep_menu)
        font = self.title.font()
        font.setPointSizeF(font.pointSizeF() * 1.3)
        font.setBold(True)
        self.title.setFont(font)

        # volume: knob, number, quieter / mute / louder (as in Squeezer)
        self.dial = VolumeDial(toolTip=tr("Volume"))
        self.dial_value = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        font = self.dial_value.font()
        font.setPointSizeF(font.pointSizeF() * 1.4)
        font.setBold(True)
        self.dial_value.setFont(font)
        self.quieter = QToolButton(icon=icon("audio-volume-low", "audio-volume-medium"), toolTip=tr("Quieter"),
                                   autoRaise=True, iconSize=QSize(24, 24))
        self.mute = QCheckBox(tr("Mute"))
        self.louder = QToolButton(icon=icon("audio-volume-high"), toolTip=tr("Louder"), autoRaise=True,
                                  iconSize=QSize(24, 24))
        volume_buttons = QHBoxLayout()
        volume_buttons.addStretch()
        volume_buttons.addWidget(self.quieter)
        volume_buttons.addSpacing(12)
        volume_buttons.addWidget(self.mute)
        volume_buttons.addSpacing(12)
        volume_buttons.addWidget(self.louder)
        volume_buttons.addStretch()

        # queue with shuffle and repeat
        self.shuffle = QToolButton(autoRaise=True, toolButtonStyle=Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.repeat = QToolButton(autoRaise=True, toolButtonStyle=Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.queue = QListWidget()
        self.queue.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        queue_header = QHBoxLayout()
        queue_header.addWidget(QLabel(tr("Queue")))
        queue_header.addStretch()
        queue_header.addWidget(self.shuffle)
        queue_header.addWidget(self.repeat)

        # seek bar: elapsed time left, remaining time right
        self.elapsed = QLabel(minimumWidth=48)
        self.remaining = QLabel(minimumWidth=48, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.seek = SeekSlider(Qt.Orientation.Horizontal, minimum=0, maximum=0, toolTip=tr("Jump to"))
        seek_row = QHBoxLayout()
        seek_row.addWidget(self.elapsed)
        seek_row.addWidget(self.seek, 1)
        seek_row.addWidget(self.remaining)

        left = QVBoxLayout()
        left.addWidget(self.cover)
        left.addWidget(self.title)
        left.addWidget(self.details)
        left.addSpacing(6)
        left.addWidget(self.facts)
        left.addWidget(self.format)
        left.addSpacing(6)
        left.addWidget(self.sleep, 0, Qt.AlignmentFlag.AlignHCenter)
        left.addStretch()
        left.addWidget(self.dial, 0, Qt.AlignmentFlag.AlignHCenter)
        left.addWidget(self.dial_value)
        left.addLayout(volume_buttons)
        right = QVBoxLayout()
        right.addLayout(queue_header)
        right.addWidget(self.queue, 1)
        top = QHBoxLayout()
        top.addLayout(left, 1)
        top.addLayout(right, 1)
        layout = QVBoxLayout(self)
        margins = layout.contentsMargins()
        layout.setContentsMargins(margins.left(), 14, margins.right(), margins.bottom())
        layout.addLayout(top, 1)
        layout.addSpacing(6)
        layout.addLayout(seek_row)

        self._cover_path = None
        self._clock = QTimer(self, interval=1000, timeout=self._tick)
        self._clock.start()
        self._volume_timer = QTimer(self, singleShot=True, interval=120,
                                    timeout=lambda: app.set_volume(self.dial.value()))
        self.dial.moved.connect(self._on_dial)
        self.dial.stepped.connect(self._step)
        self.quieter.clicked.connect(lambda: self._step(-1))
        self.louder.clicked.connect(lambda: self._step(1))
        self.mute.clicked.connect(app.player.set_muted)
        self.shuffle.clicked.connect(lambda: app.player.set_shuffle(app.player.shuffle + 1))
        self.repeat.clicked.connect(lambda: app.player.set_repeat(app.player.repeat + 1))
        self.seek.sliderMoved.connect(self._show_times)
        self.seek.sliderReleased.connect(lambda: app.player.seek(self.seek.value()))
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

    # --- volume ---------------------------------------------------------------------------------------------------
    def _on_dial(self, value: int) -> None:
        self.dial_value.setText(str(value))
        self._volume_timer.start()

    def _step(self, steps: int) -> None:
        self._volume_timer.stop()
        volume = self.app.player.change_volume(steps * self.app.config.volume_step)
        self.dial.setValue(volume)
        self.dial_value.setText(str(volume))

    # --- view -----------------------------------------------------------------------------------------------------
    def update_view(self) -> None:
        player = self.app.player
        main, sub = player.headline()
        self.title.setText(main or tr("Not playing"))
        self.details.setText(sub)
        facts, technical = player.track_facts()
        self.facts.setText(facts)
        self.facts.setVisible(bool(facts))
        self.format.setText(technical)
        self.format.setVisible(bool(technical))
        if not self.dial.dragging() and not self._volume_timer.isActive():
            self.dial.setValue(player.volume)
            self.dial_value.setText(str(player.volume))
        self.dial.setMuted(player.muted)
        self.mute.setChecked(player.muted)
        self.shuffle.setIcon(icon("media-playlist-shuffle", "media-random-tracks-amarok"))
        self.shuffle.setText({1: tr("Songs"), 2: tr("Albums")}.get(player.shuffle, ""))
        self.shuffle.setToolTip(tr(SHUFFLE[player.shuffle if player.shuffle in SHUFFLE else 0]))
        repeat_icon = ("media-playlist-repeat-song", "media-repeat-single") if player.repeat == 1 \
            else ("media-playlist-repeat", "media-repeat-all")
        self.repeat.setIcon(icon(*repeat_icon))
        self.repeat.setText({1: tr("Song"), 2: tr("All")}.get(player.repeat, ""))
        self.repeat.setToolTip(tr(REPEAT[player.repeat if player.repeat in REPEAT else 0]))
        for button, on, name in ((self.shuffle, player.shuffle, tr("Shuffle")), (self.repeat, player.repeat,
                                                                                  tr("Repeat"))):
            button.setCheckable(True)
            button.setChecked(bool(on))
            if button.icon().isNull():                 # no icon theme: never an empty button
                button.setText(f"{name} {button.text()}".strip())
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

    def _fill_sleep_menu(self) -> None:
        menu = self.sleep_menu
        menu.clear()
        player = self.app.player
        if player.sleep_remaining:
            menu.addAction(icon("dialog-cancel", "edit-delete"), tr("Sleep timer off"), lambda: player.set_sleep(0))
            menu.addSeparator()
        for minutes in (15, 30, 45, 60, 90, 120):
            menu.addAction(tr("In {minutes} min", minutes=minutes), lambda m=minutes: player.set_sleep(m * 60))
        left = player.duration - player.elapsed
        if player.duration > 0 and left > 1:
            menu.addSeparator()
            menu.addAction(tr("At the end of this song"), lambda s=left: player.set_sleep(s))

    def _update_sleep(self) -> None:
        remaining = self.app.player.sleep_remaining
        if remaining:
            self.sleep.setText(tr("Sleep in {time}", time=_clock(remaining)))
            self.sleep.setToolTip(tr("Sleep timer"))
        else:
            self.sleep.setText(tr("Sleep timer"))
            self.sleep.setToolTip(tr("Switch the player off after a while"))

    def _tick(self) -> None:
        player = self.app.player
        self._update_sleep()
        if self.seek.isSliderDown():
            return
        duration = int(player.duration)
        self.seek.setEnabled(player.can_seek)
        self.seek.setMaximum(max(0, duration))
        self.seek.setValue(min(int(player.elapsed), duration) if duration else 0)
        if duration > 0:
            self._show_times(int(player.elapsed))
        else:
            playing = player.mode == "play" and player.remote
            self.elapsed.setText(_clock(player.elapsed) if playing else "")
            self.remaining.setText("")

    def _show_times(self, position: int) -> None:
        duration = int(self.app.player.duration)
        position = min(position, duration)
        self.elapsed.setText(_clock(position))
        self.remaining.setText("-" + _clock(duration - position))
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
