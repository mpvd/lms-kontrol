# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Main window: player choice on top, pages in the middle, control bar at the bottom; or the settings page."""

from __future__ import annotations

import time

from PyQt6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QSettings, QSize, Qt
from PyQt6.QtGui import QKeySequence, QPalette, QShortcut
from PyQt6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMenu, QTabWidget,
                             QToolButton, QVBoxLayout, QWidget)

from ..i18n import tr
from .icons import icon, symbol_icon
from .browser import Browser
from .favorites import FavoritesView
from .nowplaying import ControlBar, NowPlaying


class Central(QWidget):
    """The window's content; the settings page lies over it while it is open and always fills it."""

    def __init__(self, window):
        super().__init__()
        self.main_window = window

    def resizeEvent(self, event):
        super().resizeEvent(event)
        page = self.main_window.settings_page
        if page is not None and not self.main_window.sliding():
            page.setGeometry(self.rect())


class MainWindow(QMainWindow):
    SLIDE_MS = 260
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle("lms-kontrol")
        self.setWindowIcon(icon("lms-kontrol", "audio-x-generic"))

        self.player_box = QComboBox(toolTip=tr("Player"))
        self.player_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.power = QToolButton(icon=icon("system-shutdown"), toolTip=tr("Power"), checkable=True,
                                 iconSize=QSize(28, 28), autoRaise=True)
        self.power.setMinimumSize(40, 40)
        self.state = QLabel()
        self.state.setEnabled(False)
        self.settings_button = QToolButton(icon=icon("configure"), toolTip=tr("Settings…"), autoRaise=True)
        self.speaker_button = QToolButton(checkable=True, autoRaise=True, iconSize=QSize(28, 28))
        self.speaker_button.setMinimumSize(40, 40)
        self.pin = QToolButton(icon=icon("window-pin", "pin"), toolTip=tr("Always on top"), checkable=True,
                               autoRaise=True)
        header = QHBoxLayout()
        header.addWidget(self.power)
        header.addWidget(self.player_box)
        header.addWidget(self.pin)
        header.addStretch()
        header.addWidget(self.state)
        header.addWidget(self.speaker_button)
        header.addWidget(self.settings_button)

        self.tabs = QTabWidget(documentMode=True, movable=True)
        self.tabs.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.tabBar().customContextMenuRequested.connect(self._tab_menu)
        self.tabs.tabBar().tabMoved.connect(lambda *_: self._save_tabs())
        self.favorites = FavoritesView(app)
        self.browser = Browser(app)
        self.my_music = Browser(app, {"title": tr("My Music"), "node": "myMusic"}, builtin=True)
        self.now = NowPlaying(app)
        self.tabs.addTab(self.favorites, icon("starred-symbolic", "bookmarks"),
                         tr("Favorites"))
        self.tabs.addTab(self.browser, icon("go-home", "user-home"), tr("Home"))
        self.tabs.addTab(self.my_music, icon("folder-music", "folder"), tr("My Music"))
        self.tabs.addTab(self.now, icon("media-playback-start"), tr("Now playing"))
        self.builtin = {"favorites": self.favorites, "home": self.browser, "music": self.my_music,
                        "playing": self.now}
        for spec in app.layout.tabs:
            self.add_custom_tab(spec)
        self.bar = ControlBar(app)
        line = QFrame(frameShape=QFrame.Shape.HLine, frameShadow=QFrame.Shadow.Sunken)

        self.main_page = QWidget()
        layout = QVBoxLayout(self.main_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(header)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(line)
        layout.addWidget(self.bar)
        self.settings_page = None
        self._slide = None
        self.central = Central(self)
        QVBoxLayout(self.central).addWidget(self.main_page)
        self.setCentralWidget(self.central)

        self.player_box.activated.connect(self._on_player_chosen)
        self.power.clicked.connect(lambda on: app.player.set_power(on))
        self.pin.clicked.connect(app.set_keep_above)
        self.settings_button.clicked.connect(app.open_setup)
        self.speaker_button.clicked.connect(lambda _checked: app.speaker.toggle())
        app.player.players_changed.connect(self.update_players)
        app.player.changed.connect(self.update_state)
        app.rpc.online_changed.connect(lambda _online: self.update_state())
        self.space = QShortcut(QKeySequence("Space"), self, activated=app.player.toggle,
                               context=Qt.ShortcutContext.WindowShortcut)
        QShortcut(QKeySequence("Ctrl+Q"), self, activated=app.quit)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.escape)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Back), self, activated=self.go_back)

        settings = QSettings("lms-kontrol", "window")
        geometry = settings.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        else:
            self.resize(760, 620)
        self.tabs.setCurrentIndex(int(settings.value("tab", 0) or 0))
        self.apply_tab_visibility()
        self.update_players()
        self.update_state()
        self.update_pin()
        self.update_speaker()

    def update_speaker(self) -> None:
        """Pressed while the player plays this computer's sound; the tool tip says why it is unavailable."""
        speaker = self.app.speaker
        _label, tip = self.app.speaker_text()
        # one colour, so it stands out on any scheme: the text colour, the accent colour while it is on
        role = QPalette.ColorRole.Highlight if speaker.active else QPalette.ColorRole.WindowText
        self.speaker_button.setIcon(symbol_icon(self.palette().color(role), 28))
        self.speaker_button.setChecked(speaker.active)
        self.speaker_button.setToolTip(tip)
        self.speaker_button.setEnabled(speaker.active or not speaker.unavailable())

    def update_pin(self) -> None:
        """Docked as a panel the window is always in front, so the button shows that and cannot be changed."""
        docked = self.app.docked_as_panel()
        self.pin.setEnabled(not docked)
        self.pin.setChecked(docked or self.app.config.keep_above)
        self.pin.setToolTip(tr("Docked: always on top") if docked else tr("Always on top"))

    def apply_tab_visibility(self) -> None:
        hidden = self.app.config.hidden
        for name, widget in self.builtin.items():
            self.tabs.setTabVisible(self.tabs.indexOf(widget), name not in hidden)
        if not self.tabs.isTabVisible(self.tabs.currentIndex()):
            for index in range(self.tabs.count()):
                if self.tabs.isTabVisible(index):
                    self.tabs.setCurrentIndex(index)
                    break

    # --- settings page --------------------------------------------------------------------------------------------
    def show_settings(self, on_change, on_links) -> None:
        """Roll the settings in from the right, over the tabs. Every change takes effect at once:
        on_change(page) applies the changed settings, on_links(commands) links or unlinks players."""
        if self.settings_page is not None:
            return
        from .setup import SetupPage
        page = self.settings_page = SetupPage(self.app.config, self.central, closable=True, instant=True)
        page.setAutoFillBackground(True)
        page.changed.connect(lambda: on_change(page))
        page.links_changed.connect(on_links)
        page.about_requested.connect(self.app.open_about)

        def finished(_ok: bool) -> None:
            page.flush()                        # a change still waiting for its pause
            self.close_settings()
        page.finished.connect(finished)
        self.space.setEnabled(False)            # the space bar belongs to the check boxes now
        width = self.central.width()
        page.setGeometry(width, 0, width, self.central.height())
        page.show()
        page.raise_()
        self._animate(page, QPoint(width, 0), QPoint(0, 0), lambda: self.main_page.setEnabled(False))

    def close_settings(self) -> None:
        """Roll the settings out to the right again."""
        page = self.settings_page
        if page is None:
            return
        self.settings_page = None
        # first finish a slide-in that still runs (it would disable the main page at its end), then roll out
        self._animate(page, page.pos(), QPoint(self.central.width(), 0), page.deleteLater)
        self.space.setEnabled(True)
        self.main_page.setEnabled(True)

    def sliding(self) -> bool:
        return self._slide is not None and self._slide.state() == QPropertyAnimation.State.Running

    def _animate(self, page, start: QPoint, end: QPoint, done) -> None:
        if self._slide is not None and self._slide.state() == QPropertyAnimation.State.Running:
            self._slide.setCurrentTime(self._slide.totalDuration())      # finish it, so its page is cleaned up
        animation = self._slide = QPropertyAnimation(page, b"pos", self)
        animation.setDuration(self.SLIDE_MS)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(start)
        animation.setEndValue(end)
        animation.finished.connect(done)
        animation.start()

    # --- own tabs -------------------------------------------------------------------------------------------------
    def browsers(self) -> list[Browser]:
        return [self.tabs.widget(i) for i in range(self.tabs.count()) if isinstance(self.tabs.widget(i), Browser)]

    def reset_browsers(self) -> None:
        for browser in self.browsers():
            browser.reset()

    def add_custom_tab(self, spec: dict, select: bool = False) -> None:
        browser = Browser(self.app, spec)
        index = self.tabs.addTab(browser, icon("folder-music", "folder"), spec.get("title", "?"))
        self.tabs.setTabToolTip(index, spec.get("title", ""))
        if select:
            self.tabs.setCurrentIndex(index)

    def _custom_specs(self) -> list[dict]:
        return [b.spec for b in self.browsers() if b.spec and not b.builtin]

    def _save_tabs(self) -> None:
        self.app.save_tabs(self._custom_specs())

    def _tab_menu(self, position) -> None:
        index = self.tabs.tabBar().tabAt(position)
        widget = self.tabs.widget(index) if index >= 0 else None
        if not isinstance(widget, Browser) or not widget.spec or widget.builtin:
            return
        menu = QMenu(self)
        rename = menu.addAction(icon("edit-rename"), tr("Rename…"))
        remove = menu.addAction(icon("tab-close", "list-remove"), tr("Remove tab"))
        chosen = menu.exec(self.tabs.tabBar().mapToGlobal(position))
        if chosen is rename:
            name, ok = QInputDialog.getText(self, tr("Rename tab"), tr("New name:"), text=self.tabs.tabText(index))
            if ok and name.strip():
                widget.spec["title"] = name.strip()
                self.tabs.setTabText(index, name.strip())
                self._save_tabs()
        elif chosen is remove:
            self.tabs.removeTab(index)
            widget.deleteLater()
            self._save_tabs()

    def go_back(self) -> None:
        current = self.tabs.currentWidget()
        if isinstance(current, Browser):
            current.go_back()

    def escape(self) -> None:
        if self.settings_page is not None:
            self.settings_page.finished.emit(False)
            return
        current = self.tabs.currentWidget()
        if isinstance(current, Browser) and len(current._stack) > 1:
            current.go_back()
        elif self.app.close_to_tray():
            self.app.hide_to_tray()

    def update_players(self) -> None:
        self.player_box.blockSignals(True)
        self.player_box.clear()
        players = self.app.player.players
        known = False
        for player in players:
            mark = "" if player.get("connected") else "  ✕"
            self.player_box.addItem(f"{player.get('name', '?')}{mark}", player.get("playerid"))
            if player.get("playerid") == self.app.config.player_id:
                self.player_box.setCurrentIndex(self.player_box.count() - 1)
                known = True
        if not known and self.app.config.player_id:
            self.player_box.addItem(self.app.config.player_name or self.app.config.player_id, self.app.config.player_id)
            self.player_box.setCurrentIndex(self.player_box.count() - 1)
        self.player_box.blockSignals(False)

    def _on_player_chosen(self, index: int) -> None:
        player_id = self.player_box.itemData(index)
        if player_id and player_id != self.app.config.player_id:
            self.app.choose_player(player_id, self.player_box.itemText(index).removesuffix("  ✕"))

    def update_state(self) -> None:
        player = self.app.player
        self.power.blockSignals(True)
        self.power.setChecked(player.power)
        self.power.blockSignals(False)
        if self.app.rpc.online is False:
            self.state.setText(tr("Server offline"))
        elif player.status and not player.connected:
            self.state.setText(tr("Player offline"))
        else:
            self.state.setText("")

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self.deactivated_at = time.monotonic()
        elif event.type() == QEvent.Type.PaletteChange and hasattr(self, "speaker_button"):
            self.update_speaker()                          # another colour scheme: tint the speaker anew
        super().changeEvent(event)

    def recently_active(self, within: float = 0.8) -> bool:
        """Active now, or until just now: a click on the panel's tray icon can take the focus first."""
        return self.isActiveWindow() or time.monotonic() - getattr(self, "deactivated_at", -1e9) < within

    def closeEvent(self, event):
        settings = QSettings("lms-kontrol", "window")
        settings.setValue("geometry", self.saveGeometry())
        settings.setValue("tab", self.tabs.currentIndex())
        if self.app.close_to_tray() and not self.app.quitting:
            event.ignore()
            self.app.hide_to_tray()
        else:
            event.accept()
            self.app.quit()
