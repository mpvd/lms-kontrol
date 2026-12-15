# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Setup: find the server, choose the player, a few options. Everything is stored, so it is asked only once.

SetupPage is shown inside the main window; SetupDialog wraps it for the very first start, before there is a window.
"""

from __future__ import annotations

import copy

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGroupBox,
                             QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                             QScrollArea, QSlider, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from .. import config as config_module
from .. import i18n, session
from ..i18n import tr
from .icons import icon
from ..net import Discovery, Rpc

ROLE = Qt.ItemDataRole.UserRole


class CompactList(QListWidget):
    """A list that asks for two rows only: in the scrolling settings page it shrinks to that before the page
    scrolls, and grows with the space there is."""

    def sizeHint(self):
        hint = super().sizeHint()
        hint.setHeight(self.minimumHeight())
        return hint


class SetupPage(QWidget):
    finished = pyqtSignal(bool)          # True: OK (result_config holds the new settings), False: cancelled

    def __init__(self, cfg: config_module.Config, parent=None, closable: bool = False):
        """closable: a small × at the top right, which leaves the page like Cancel."""
        super().__init__(parent)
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

        self.players = CompactList()
        self.load = QPushButton(icon("view-refresh"), tr("Load players"))
        player_box = QGroupBox(tr("Player"))
        player_layout = QVBoxLayout(player_box)
        player_layout.addWidget(QLabel(tr("Choose the player to control:")))
        player_layout.addWidget(self.players, 1)
        player_layout.addWidget(self.load, 0, Qt.AlignmentFlag.AlignRight)

        # linked players: LMS "sync", the checked players play in step with the chosen one
        self.linked = CompactList()
        self.linked_hint = QLabel(wordWrap=True)
        self.linked_hint.setEnabled(False)
        linked_box = QGroupBox(tr("Linked players"))
        linked_layout = QVBoxLayout(linked_box)
        linked_layout.addWidget(QLabel(tr("Checked players play in sync with the chosen player:"), wordWrap=True))
        linked_layout.addWidget(self.linked, 1)
        linked_layout.addWidget(self.linked_hint)
        self.sync_commands: list[tuple[str, list]] = []      # filled on Save: (player, command) for the server
        self._found: list[dict] = []
        self._groups: list[set[str]] = []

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
        self.opacity = QSlider(Qt.Orientation.Horizontal, minimum=config_module.MIN_OPACITY, maximum=100,
                               singleStep=5, pageStep=10, value=cfg.opacity,
                               toolTip=tr("100 % is not transparent. Needs KDE Plasma (KWin window rule); "
                                          "a window docked as a panel stays opaque."))
        self.opacity_value = QLabel(minimumWidth=44)
        self.opacity.valueChanged.connect(lambda value: self.opacity_value.setText(f"{value} %"))
        self.opacity_value.setText(f"{self.opacity.value()} %")
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(self.opacity, 1)
        opacity_row.addWidget(self.opacity_value)
        self.dock = QComboBox(toolTip=tr("The window becomes a panel at that edge: full height, and maximised "
                                         "windows leave room for it."))
        for name, label, picture in (("off", tr("Off"), "window"), ("left", tr("Left edge"), "go-first"),
                                     ("right", tr("Right edge"), "go-last")):
            self.dock.addItem(icon(picture), label, name)
        self.dock.setCurrentIndex(max(0, self.dock.findData(cfg.dock)))
        if not session.taskbar_rule_available():
            self.opacity.setEnabled(False)
            self.opacity_value.setEnabled(False)
        if not session.docking_available():
            self.dock.setEnabled(False)
            self.dock.setToolTip(tr("Needs KDE Plasma (KWin)"))
        self.mpris = QCheckBox(tr("Show in the desktop's media controls (MPRIS)"),
                               checked=cfg.mpris,
                               toolTip=tr("Uses MPRIS. Switched off, the media keys and Plasma's media widget "
                                          "no longer control lms-kontrol."))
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
        options.addRow(tr("Window opacity"), opacity_row)
        options.addRow(tr("Dock at the screen edge"), self.dock)
        options.addRow(tr("Volume step"), self.step)
        options.addRow(tr("Language"), self.language)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Save"))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setIcon(icon("document-save"))
        title = QLabel(tr("Settings"))
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        title_row = QHBoxLayout()
        title_row.addWidget(title, 1)
        if closable:
            close = QToolButton(icon=icon("window-close", "dialog-close"), toolTip=tr("Close"), autoRaise=True)
            close.clicked.connect(lambda: self.finished.emit(False))
            title_row.addWidget(close)
        for view in (self.players, self.linked):          # may shrink to two rows before the page scrolls
            view.setMinimumHeight(2 * (max(view.fontMetrics().height(), 16) + 8) + 2 * view.frameWidth())
        content = QWidget()
        form = QVBoxLayout(content)
        form.setContentsMargins(0, 0, 4, 0)
        form.addWidget(server_box)
        form.addWidget(player_box, 2)
        form.addWidget(linked_box, 1)
        form.addWidget(behaviour)
        form.addWidget(tabs_box)
        scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        layout = QVBoxLayout(self)
        # over the main window the page covers its whole content, so it brings its own margins
        layout.setContentsMargins(*((14, 10, 8, 8) if closable else (0, 10, 0, 0)))
        layout.addLayout(title_row)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.buttons)

        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(lambda: self.finished.emit(False))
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
        self.players.itemSelectionChanged.connect(self._fill_linked)

        self._keep_configured_player()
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

    def _keep_configured_player(self) -> None:
        """The player chosen before stays in the list even when the server does not report it (switched off,
        not connected, server unreachable), so the other settings can still be saved."""
        cfg = self.result_config
        if not cfg.player_id or any((self.players.item(row).data(ROLE) or {}).get("playerid") == cfg.player_id
                                    for row in range(self.players.count())):
            return
        item = QListWidgetItem(icon("network-disconnect", "audio-speakers"),
                               tr("{name}  (not connected)", name=cfg.player_name or cfg.player_id))
        item.setData(ROLE, {"playerid": cfg.player_id, "name": cfg.player_name})
        self.players.insertItem(0, item)
        if self.players.currentRow() < 0:
            self.players.setCurrentItem(item)

    def _on_players(self, result: dict) -> None:
        self.players.clear()
        self._found = [player for player in result.get("players_loop") or [] if isinstance(player, dict)]
        for player in self._found:
            item = QListWidgetItem(icon("speaker" if player.get("connected") else "network-disconnect",
                                                   "audio-speakers"),
                                   f"{player.get('name', '?')}  ({player.get('modelname') or player.get('model', '')})")
            item.setData(ROLE, player)
            self.players.addItem(item)
            if player.get("playerid") == self.result_config.player_id:
                self.players.setCurrentItem(item)
        self._keep_configured_player()
        if self.players.currentRow() < 0 and self.players.count():
            self.players.setCurrentRow(0)
        self.hint.setText("" if self._found else tr("No players found."))
        self._update_ok()
        self._rpc.request("", ["syncgroups", "?"], self._on_groups)

    # --- linked players (sync) -------------------------------------------------------------------------------------
    def _on_groups(self, result: dict) -> None:
        self._groups = [{member for member in str(group.get("sync_members") or "").split(",") if member}
                        for group in result.get("syncgroups_loop") or [] if isinstance(group, dict)]
        self._fill_linked()

    def _chosen_id(self) -> str:
        item = self.players.currentItem()
        return (item.data(ROLE) or {}).get("playerid", "") if item else ""

    def _partners(self, player_id: str) -> set[str]:
        for group in self._groups:
            if player_id in group:
                return group - {player_id}
        return set()

    def _fill_linked(self) -> None:
        self.linked.clear()
        chosen = self._chosen_id()
        partners = self._partners(chosen)
        for player in self._found:
            player_id = player.get("playerid", "")
            if not player_id or player_id == chosen:
                continue
            item = QListWidgetItem(icon("speaker", "audio-speakers"), str(player.get("name") or player_id))
            item.setData(ROLE, player_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if player_id in partners else Qt.CheckState.Unchecked)
            self.linked.addItem(item)
        self.linked_hint.setText("" if self.linked.count() else tr("No other player is connected."))

    def _linked_commands(self) -> list[tuple[str, list]]:
        """Server commands that turn the current links into the checked ones."""
        chosen = self._chosen_id()
        if not chosen:
            return []
        before = self._partners(chosen)
        wanted = {self.linked.item(row).data(ROLE) for row in range(self.linked.count())
                  if self.linked.item(row).checkState() == Qt.CheckState.Checked}
        shown = {self.linked.item(row).data(ROLE) for row in range(self.linked.count())}
        commands = [(chosen, ["sync", player_id]) for player_id in sorted(wanted - before)]
        commands += [(player_id, ["sync", "-"]) for player_id in sorted((before - wanted) & shown)]
        return commands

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
        cfg.opacity = self.opacity.value()
        cfg.dock = self.dock.currentData()
        self.sync_commands = self._linked_commands()
        language = self.language.currentData()
        if language != cfg.language:
            cfg.language = language
            QMessageBox.information(self, tr("Language"), tr("The new language is used after restarting lms-kontrol."))
        self.finished.emit(True)


class SetupDialog(QDialog):
    """The settings page in a window of its own: only for the first start, when there is no main window yet."""

    def __init__(self, cfg: config_module.Config, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("lms-kontrol – Settings"))
        self.setWindowIcon(icon("lms-kontrol", "audio-x-generic"))
        self.page = SetupPage(cfg, self)
        layout = QVBoxLayout(self)
        layout.addWidget(self.page)
        self.resize(600, 820)
        self.page.finished.connect(lambda ok: self.accept() if ok else self.reject())

    @property
    def result_config(self) -> config_module.Config:
        return self.page.result_config
