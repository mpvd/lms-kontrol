# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Setup: find the server, choose the player, a few options. Everything is stored, so it is asked only once."""

from __future__ import annotations

import copy

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
                             QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSpinBox,
                             QVBoxLayout)

from .. import config as config_module
from .. import i18n, session, shortcuts
from ..i18n import tr
from .icons import icon
from ..net import Discovery, Rpc

ROLE = Qt.ItemDataRole.UserRole


class SetupDialog(QDialog):
    def __init__(self, cfg: config_module.Config, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("lms-kontrol – Settings"))
        self.setWindowIcon(icon("lms-kontrol", "audio-x-generic"))
        self.result_config = copy.copy(cfg)
        self._rpc = Rpc(self)
        self._discovery = Discovery(self)

        self.servers = QComboBox(editable=True)
        self.servers.lineEdit().setPlaceholderText(tr("Host or IP address"))
        self.port = QSpinBox(minimum=1, maximum=65535, value=cfg.port)
        self.search = QPushButton(icon("edit-find"), tr("Search servers"))
        self.user = QLineEdit(cfg.user, placeholderText="")
        self.hint = QLabel(wordWrap=True)
        self.hint.setEnabled(False)
        server_row = QHBoxLayout()
        server_row.addWidget(self.servers, 1)
        server_row.addWidget(self.port)
        server_row.addWidget(self.search)
        server_box = QGroupBox(tr("Server"))
        server_form = QFormLayout(server_box)
        server_form.addRow(server_row)
        server_form.addRow(tr("User (only if the server has a password)"), self.user)
        server_form.addRow(self.hint)

        self.players = QListWidget()
        self.load = QPushButton(icon("view-refresh"), tr("Load players"))
        player_box = QGroupBox(tr("Player"))
        player_layout = QVBoxLayout(player_box)
        player_layout.addWidget(QLabel(tr("Choose the player to control:")))
        player_layout.addWidget(self.players)
        player_layout.addWidget(self.load, 0, Qt.AlignmentFlag.AlignRight)

        self.show_in = QComboBox()
        self.show_in.addItem(icon("preferences-desktop-notification", "computer"), tr("Tray and task bar"), "both")
        self.show_in.addItem(icon("preferences-desktop-notification", "computer"), tr("Tray only"), "tray")
        self.show_in.addItem(icon("preferences-desktop-notification", "computer"), tr("Task bar only"), "taskbar")
        if not session.taskbar_rule_available():
            self.show_in.model().item(1).setEnabled(False)
            self.show_in.setItemData(1, tr("Needs KDE Plasma (KWin window rule)"), Qt.ItemDataRole.ToolTipRole)
        self.show_in.setCurrentIndex(max(0, self.show_in.findData(cfg.show_in)))
        self.close_to_tray = QCheckBox(tr("Closing the window keeps it running in the tray"),
                                       checked=cfg.close_to_tray)
        self.hidden = QCheckBox(tr("Start hidden in the tray"), checked=cfg.start_hidden)
        self.autostart = QCheckBox(tr("Start when I log in"), checked=session.autostart_enabled())
        self.pin = QCheckBox(tr("Pin to the task bar"))
        self._pinned_before = None
        if session.pinning_available():
            self._pinned_before = session.pinned()
            self.pin.setChecked(self._pinned_before)
        else:
            self.pin.setEnabled(False)
        self.osd = QCheckBox(tr("Show volume bubble and station name (Plasma OSD)"), checked=cfg.osd)
        self.step = QSpinBox(minimum=1, maximum=25, value=cfg.volume_step, suffix=" %")
        self.language = QComboBox()
        self.language.addItem(tr("Automatic (system language)"), "auto")
        for code, name in i18n.available().items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(max(0, self.language.findData(cfg.language)))
        self.mpris = QCheckBox(tr("Show in the desktop's media controls (media widget, lock screen, media keys)"),
                               checked=cfg.mpris,
                               toolTip=tr("Uses MPRIS. Switched off, the media keys and Plasma's media widget "
                                          "no longer control lms-kontrol."))
        self.volume_keys = QCheckBox(tr("Mouse wheel / extra keys control the LMS volume (KDE shortcuts)"),
                                     toolTip=tr("Keys F16 and F17 (e.g. from input-remapper) run "
                                                "media-volume: LMS volume while lms-kontrol is the active player, "
                                                "else the system volume."))
        self._volume_keys_before = None
        if shortcuts.available():
            self._volume_keys_before = shortcuts.enabled()
            self.volume_keys.setChecked(self._volume_keys_before)
        else:
            self.volume_keys.setEnabled(False)
        self.tab_boxes = {}
        tabs_box = QGroupBox(tr("Tabs"))
        tabs_layout = QHBoxLayout(tabs_box)
        for name, label in (("favorites", tr("Favorites")), ("home", tr("Home")), ("music", tr("My Music")),
                            ("playing", tr("Now playing"))):
            box = QCheckBox(label, checked=name not in cfg.hidden)
            box.toggled.connect(self._keep_one_tab)
            self.tab_boxes[name] = box
            tabs_layout.addWidget(box)
        tabs_layout.addStretch()
        behaviour = QGroupBox(tr("Behaviour"))
        options = QFormLayout(behaviour)
        options.addRow(tr("Show in"), self.show_in)
        options.addRow(self.close_to_tray)
        options.addRow(self.hidden)
        options.addRow(self.autostart)
        options.addRow(self.pin)
        options.addRow(self.osd)
        options.addRow(self.mpris)
        options.addRow(self.volume_keys)
        options.addRow(tr("Volume step"), self.step)
        options.addRow(tr("Language"), self.language)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        layout = QVBoxLayout(self)
        layout.addWidget(server_box)
        layout.addWidget(player_box, 1)
        layout.addWidget(behaviour)
        layout.addWidget(tabs_box)
        layout.addWidget(self.buttons)
        self.resize(600, 820)

        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)
        self.search.clicked.connect(self._discover)
        self.load.clicked.connect(self._load_players)
        self.servers.activated.connect(self._on_server_chosen)
        self.servers.lineEdit().editingFinished.connect(self._load_players)
        self._keep_one_tab()
        self.show_in.currentIndexChanged.connect(self._update_show_in)
        self._update_show_in()
        self._discovery.found.connect(self._on_found)
        self._discovery.finished.connect(self._on_discovery_done)
        self.players.itemDoubleClicked.connect(lambda _item: self._accept())
        self.players.itemSelectionChanged.connect(self._update_ok)

        if cfg.host:
            self.servers.setEditText(cfg.host)
            self._load_players()
        else:
            self._discover()
        self._update_ok()

    # --- server ----------------------------------------------------------------------------------------------------
    def _host(self) -> str:
        index = self.servers.currentIndex()
        server = self.servers.itemData(index) if index >= 0 else None
        text = self.servers.currentText().strip()
        if server is not None and self.servers.itemText(index) == text:
            return server.host
        return text

    def _discover(self) -> None:
        self.search.setEnabled(False)
        self.hint.setText(tr("Searching…"))
        self._discovery.start()

    def _on_found(self, server) -> None:
        if self.servers.findText(server.label()) < 0:
            self.servers.addItem(icon("network-server"), server.label(), server)
        if not self.result_config.host and self.servers.count() == 1:
            self.servers.setCurrentIndex(0)
            self.port.setValue(server.port)
            self._load_players()

    def _on_discovery_done(self) -> None:
        self.search.setEnabled(True)
        self.hint.setText("" if self.servers.count() else tr("No server found in this network. Enter its address."))

    def _on_server_chosen(self, index: int) -> None:
        server = self.servers.itemData(index)
        if server is not None:
            self.port.setValue(server.port)
        self._load_players()

    # --- players ---------------------------------------------------------------------------------------------------
    def _load_players(self) -> None:
        host = self._host()
        if not host:
            return
        probe = config_module.Config(host=host, port=self.port.value(), user=self.user.text().strip())
        self._rpc.configure(probe.base_url, probe.user, config_module.password(probe))
        self.hint.setText(tr("Loading…"))
        self._rpc.request("", ["players", 0, 100], self._on_players,
                          lambda error: self.hint.setText(tr("Cannot reach the server: {error}", error=error)))

    def _on_players(self, result: dict) -> None:
        self.players.clear()
        for player in result.get("players_loop") or []:
            item = QListWidgetItem(icon("speaker" if player.get("connected") else "network-disconnect",
                                                   "audio-speakers"),
                                   f"{player.get('name', '?')}  ({player.get('modelname') or player.get('model', '')})")
            item.setData(ROLE, player)
            self.players.addItem(item)
            if player.get("playerid") == self.result_config.player_id:
                self.players.setCurrentItem(item)
        if self.players.currentRow() < 0 and self.players.count():
            self.players.setCurrentRow(0)
        self.hint.setText("" if self.players.count() else tr("No players found."))
        self._update_ok()

    def _update_ok(self) -> None:
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(self.players.currentItem() is not None)

    def _keep_one_tab(self) -> None:
        """At least one built-in tab stays: the last checked box cannot be switched off."""
        checked = [box for box in self.tab_boxes.values() if box.isChecked()]
        for box in self.tab_boxes.values():
            box.setEnabled(not (len(checked) == 1 and box is checked[0]))

    def _update_show_in(self) -> None:
        mode = self.show_in.currentData()
        self.hidden.setEnabled(mode != "taskbar")
        self.close_to_tray.setEnabled(mode != "taskbar")
        self.pin.setEnabled(self._pinned_before is not None and mode != "tray")

    def _accept(self) -> None:
        item = self.players.currentItem()
        if item is None:
            return
        player = item.data(ROLE)
        cfg = self.result_config
        cfg.host = self._host()
        cfg.port = self.port.value()
        cfg.user = self.user.text().strip()
        cfg.player_id = player.get("playerid", "")
        cfg.player_name = player.get("name", "")
        cfg.show_in = self.show_in.currentData()
        cfg.hidden_tabs = ",".join(name for name, box in self.tab_boxes.items() if not box.isChecked())
        if self._volume_keys_before is not None and self.volume_keys.isChecked() != self._volume_keys_before:
            if not shortcuts.set_enabled(self.volume_keys.isChecked()):
                QMessageBox.warning(self, tr("lms-kontrol – Settings"), tr("The KDE shortcuts could not be changed."))
        cfg.close_to_tray = self.close_to_tray.isChecked()
        cfg.start_hidden = self.hidden.isChecked()
        if self.autostart.isChecked() != session.autostart_enabled():
            session.set_autostart(self.autostart.isChecked())
        if self._pinned_before is not None and self.pin.isChecked() != self._pinned_before \
                and not (cfg.show_in == "tray" and self.pin.isChecked()):
            session.set_pinned(self.pin.isChecked())
        cfg.osd = self.osd.isChecked()
        cfg.mpris = self.mpris.isChecked()
        cfg.volume_step = self.step.value()
        language = self.language.currentData()
        if language != cfg.language:
            cfg.language = language
            QMessageBox.information(self, tr("Language"), tr("The new language is used after restarting lms-kontrol."))
        self.accept()
