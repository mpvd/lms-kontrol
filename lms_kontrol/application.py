# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""The running program: server connection, window, tray, MPRIS and the control interface."""

from __future__ import annotations

import copy
import logging
import signal
import sys

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import APP_NAME, protocol
from . import config as config_module
from .desktop import LOOP_STATUS, Activity, Mpris, Osd, register_control
from .i18n import tr
from .ui.icons import icon
from .layout import Layout
from .model import Favorites, HomeMenu, Player
from .net import Artwork, Events, Rpc
from .speaker import Speaker

log = logging.getLogger(__name__)


class Application:
    def __init__(self, args):
        self.args = args
        self.qt = QApplication(sys.argv[:1])
        self.qt.setApplicationName(APP_NAME)
        self.qt.setDesktopFileName(APP_NAME)
        self.qt.setQuitOnLastWindowClosed(False)
        self.quitting = False
        self.config = config_module.load(args.config)
        self.rpc = Rpc(self.qt)
        self.events = Events(self.qt)
        self.artwork = Artwork(self.rpc, self.qt)
        self.player = Player(self.rpc, self.events, self.qt)
        self.favorites = Favorites(self.rpc, self.events, self.qt)
        self.home_menu = HomeMenu(self.rpc, self.qt)
        self.speaker = Speaker(self, self.qt)
        self.speaker.notice.connect(self.notify)
        self.speaker.changed.connect(self._on_speaker_changed)
        self.layout = Layout()
        self.osd = Osd()
        self.window = None
        self.tray = None
        self._about = None
        self._hiding = False
        self._pending_sync: list[tuple[str, list]] = []
        self.activity = None
        self.mpris = None
        self._track_no = 0
        self._track_key = None
        self._hide_timer = QTimer(self.qt, singleShot=True, interval=300, timeout=self._finish_hide)
        self._dock_timer = QTimer(self.qt, singleShot=True, interval=250, timeout=self._dock)

    # --- start ------------------------------------------------------------------------------------------------------
    def run(self) -> int:
        if not register_control(self, self.qt):
            from .desktop import call_running
            call_running(["show"])
            log.info("Already running; showed the other window")
            return 0
        from .speaker import forget_leftover_default
        forget_leftover_default()
        if not self.config.configured or self.args.setup:
            if not self.open_setup(first=True):
                return 0
        self.activity = Activity(self.qt)
        self.mpris = Mpris(self, self.qt)
        self.mpris.set_enabled(self.config.mpris)
        self.player.changed.connect(self._on_player_changed)
        self.rpc.online_changed.connect(lambda _online: self._update_tray())

        from .ui.window import MainWindow
        self.window = MainWindow(self)
        self.player.players_changed.connect(self._update_tray_menu)
        self.favorites.changed.connect(self._update_tray_menu)
        self._setup_tray()
        self.apply_show_in()
        self.connect_server()
        self.send_sync()                     # links chosen in the dialog of the first start

        hidden = self.config.start_hidden or self.args.hidden or getattr(self.args, "autostart", False)
        self.apply_dock()
        if not (self.tray_enabled() and hidden):
            self.window.show()
            self.dock_later()
        # let Ctrl+C in a terminal end the program cleanly
        signal.signal(signal.SIGINT, lambda *_: self.quit())
        signal.signal(signal.SIGTERM, lambda *_: self.quit())
        self._signal_timer = QTimer(self.qt, interval=500, timeout=lambda: None)
        self._signal_timer.start()
        return self.qt.exec()

    def connect_server(self) -> None:
        cfg = self.config
        password = config_module.password(cfg)
        self.rpc.configure(cfg.base_url, cfg.user, password)
        self.events.start(cfg.host, cfg.cli_port, cfg.user, password)
        self.player.set_player(cfg.player_id)
        self.favorites.reload()
        self.home_menu.load(cfg.player_id)
        if self.window:
            self.window.reset_browsers()

    def open_setup(self, first: bool = False) -> bool:
        """The settings: a page in the main window, or a dialog of their own at the first start (no window yet)."""
        if self.window is not None and not first:
            self.show_window()
            self.window.show_settings(self._settings_changed, self._links_changed)
            return True
        from .ui.setup import SetupDialog
        dialog = SetupDialog(self.config, self.window)
        if not dialog.exec():
            return False
        self.apply_settings(dialog.result_config, first)
        self._pending_sync = dialog.page.sync_commands
        if not first:
            self.send_sync()
        return True

    def open_about(self) -> None:
        """One About window at a time; a second call brings it to the front."""
        from .ui.about import AboutDialog
        if self._about is None:
            self._about = AboutDialog(self)
            self._about.destroyed.connect(lambda *_: setattr(self, "_about", None))
        self._about.show()
        self._about.raise_()
        self._about.activateWindow()

    def _settings_changed(self, page) -> None:
        """A change on the settings page: applied and saved at once. The page writes only the settings that
        changed into a copy, so a player chosen in the window meanwhile is kept."""
        cfg = copy.copy(self.config)
        page.fill_changes(cfg)
        if cfg != self.config:
            self.apply_settings(cfg)

    def _links_changed(self, commands: list) -> None:
        self._pending_sync = list(commands)
        self.send_sync()

    def send_sync(self) -> None:
        """Link or unlink players (LMS sync) as chosen in the settings."""
        commands, self._pending_sync = self._pending_sync, []
        for player_id, command in commands:
            self.rpc.request(player_id, command, lambda _result: self.player.refresh_players())

    def apply_settings(self, cfg: config_module.Config, first: bool = False) -> None:
        old = (self.config.host, self.config.port, self.config.user, self.config.player_id)
        old_window = (self.config.dock, self.config.opacity)
        old_dock = self.config.dock
        self.config = cfg
        config_module.save(self.config)
        if not first:
            if old != (self.config.host, self.config.port, self.config.user, self.config.player_id):
                self.speaker.stop()
                self.connect_server()
            self._setup_tray()
            if self.window:
                self.window.apply_tab_visibility()
            if self.mpris:
                self.mpris.set_enabled(self.config.mpris)
                self.mpris.update()
        self.apply_show_in()
        if self.config.dock != old_dock and self.window:
            visible = self.window.isVisible()
            if self.apply_dock() and visible:
                self.window.show()
        if (self.config.dock, self.config.opacity) != old_window:
            self.dock_later(force=True)
        if not first:
            self._on_speaker_changed()

    def apply_show_in(self) -> None:
        """Tray only and opacity: a KWin rule keeps the window out of the task bar and makes it transparent; with
        tray only a pinned launcher goes too."""
        from . import session
        tray_only = self.config.show_in == "tray" and self.tray_enabled()
        try:
            session.set_window_rule(tray_only, self.config.opacity)
            if tray_only and session.pinning_available() and session.pinned():
                session.set_pinned(False)
        except Exception:                                  # noqa: BLE001 - the desktop is optional, never fatal
            log.exception("Could not apply the task bar setting")

    # --- docking, opacity, always on top ----------------------------------------------------------------------------
    def docked_as_panel(self) -> bool:
        from . import layershell
        return bool(self.window and layershell.docked(self.window))

    def apply_dock(self) -> bool:
        """Under Wayland with LayerShellQt the docked window is a panel that reserves its width (maximised windows
        leave room for it). The window is hidden while this changes; True if it changed (the caller shows it)."""
        from . import layershell
        if not self.window or not layershell.available():
            return False
        changed = layershell.set_dock(self.window, self.config.dock)
        if changed:
            self.window.update_pin()
        return changed

    def set_keep_above(self, on: bool) -> None:
        self.config.keep_above = bool(on)
        config_module.save(self.config)
        self.dock_later(force=True)

    def dock_later(self, force: bool = False) -> None:
        """Let KWin arrange the window once it is mapped: always on top, and (without the panel docking) put it at
        the chosen screen edge. force: also otherwise, e.g. to apply a changed opacity to the open window."""
        if force or self.config.keep_above or (self.config.dock in ("left", "right") and not self.docked_as_panel()):
            self._dock_timer.start()

    def _dock(self) -> None:
        from . import session
        if self.window and self.window.isVisible() and not self.docked_as_panel() and session.docking_available():
            name = session.arrange_window(self.config.dock, self.config.opacity, self.config.keep_above)
            if name:
                QTimer.singleShot(3000, lambda: session.unload_script(name))

    def choose_player(self, player_id: str, name: str) -> None:
        if player_id != self.config.player_id:
            self.speaker.stop()
        self.config.player_id = player_id
        self.config.player_name = name
        config_module.save(self.config)
        self.player.set_player(player_id)
        self.home_menu.load(player_id)
        if self.window:
            self.window.reset_browsers()
        self._update_tray_menu()
        self._on_speaker_changed()

    def tray_enabled(self) -> bool:
        return bool(self.config.tray and QSystemTrayIcon.isSystemTrayAvailable())

    def close_to_tray(self) -> bool:
        return self.tray_enabled() and self.config.close_to_tray

    def quit(self) -> None:
        """With the speaker on, the player first gets its queue back (at most five seconds)."""
        if self.speaker.active and not self.quitting:
            self.quitting = True
            QTimer.singleShot(5000, self._quit_now)
            self.speaker.stop(self._quit_now)
            return
        self._quit_now()

    def _quit_now(self) -> None:
        if getattr(self, "_quit_done", False):
            return
        self._quit_done = True
        self.quitting = True
        self.events.stop()
        if self.window:
            self.window.close()
        if self.tray:
            self.tray.hide()
        self.qt.quit()

    def show_window(self) -> None:
        """Bring the window up. Under Wayland a program never learns that KWin minimised (or restored) it, and it
        cannot un-minimise itself; a window that is mapped but not active is therefore unmapped and shown again,
        which always gives a fresh, normal window."""
        if not self.window:
            return
        self._hide_timer.stop()
        self._hiding = False
        window = self.window
        if window.isVisible() and (window.isMinimized() or not window.isActiveWindow()):
            window.hide()
        window.setWindowState(window.windowState() & ~Qt.WindowState.WindowMinimized)
        window.show()
        window.raise_()
        window.activateWindow()
        self.dock_later()

    def hide_to_tray(self) -> None:
        """Minimise first, then hide: KWin then plays its minimise animation instead of the close effect."""
        if not self.window or not self.window.isVisible():
            return
        if self.docked_as_panel():                      # a panel cannot be minimised
            self.window.hide()
            return
        self._hiding = True
        self.window.showMinimized()
        self._hide_timer.start()

    def _finish_hide(self) -> None:
        # not isMinimized(): under Wayland Qt's own idea of that state is not reliable
        if self.window and self._hiding:
            self._hiding = False
            self.window.hide()
            self.window.setWindowState(self.window.windowState() & ~Qt.WindowState.WindowMinimized)

    def toggle_window(self) -> None:
        """Tray click: an active window goes to the tray, anything else (hidden, minimised, behind others) comes up."""
        window = self.window
        log.debug("tray toggle: visible=%s minimized=%s active=%s recently=%s", window and window.isVisible(),
                  window and window.isMinimized(), window and window.isActiveWindow(),
                  window and window.recently_active())
        if window and window.isVisible() and window.recently_active() and not window.isMinimized():
            self.hide_to_tray()
        else:
            self.show_window()

    # --- own tabs and start page shortcuts ---------------------------------------------------------------------------
    def add_tab(self, spec: dict) -> None:
        self.layout.tabs.append(spec)
        self.layout.save()
        if self.window:
            self.window.add_custom_tab(spec, select=True)

    def save_tabs(self, specs: list[dict]) -> None:
        self.layout.tabs = specs
        self.layout.save()

    def add_home_shortcut(self, spec: dict) -> None:
        if any(entry == spec for entry in self.layout.home):
            return
        self.layout.home.append(spec)
        self.layout.save()
        self.home_menu.changed.emit()

    def remove_home_shortcut(self, index: int) -> None:
        if 0 <= index < len(self.layout.home):
            del self.layout.home[index]
            self.layout.save()
            self.home_menu.changed.emit()

    # --- tray --------------------------------------------------------------------------------------------------------
    def _setup_tray(self) -> None:
        if not self.tray_enabled():
            if self.tray:
                self.tray.hide()
            return
        if self.tray is None:
            self.tray = QSystemTrayIcon(self._icon(), self.qt)
            self.tray.activated.connect(self._on_tray)
            # The menu is built once; only the two submenus change. Rebuilding it while Plasma shows it
            # confuses the D-Bus menu export.
            menu = self._tray_menu = QMenu()
            menu.addAction(icon("window"), tr("Show window"), self.show_window)
            menu.addSeparator()
            menu.addAction(icon("media-playback-start"), tr("Play/Pause"), self.player.toggle)
            menu.addAction(icon("media-skip-forward"), tr("Next"), lambda: self.next(1))
            menu.addAction(icon("media-skip-backward"), tr("Previous"), lambda: self.next(-1))
            self._favorites_menu = menu.addMenu(icon("starred-symbolic", "bookmarks"), tr("Favorites"))
            self._players_menu = menu.addMenu(icon("speaker", "audio-speakers"), tr("Player"))
            self._speaker_action = menu.addAction(self._icon(), "")
            self._speaker_action.setCheckable(True)
            self._speaker_action.triggered.connect(lambda _checked: self.speaker.toggle())
            menu.addSeparator()
            menu.addAction(icon("configure"), tr("Settings…"), self.open_setup)
            menu.addAction(icon("help-about"), tr("About…"), self.open_about)
            menu.addAction(icon("application-exit"), tr("Quit"), self.quit)
            self.tray.setContextMenu(menu)
            self._tray_disabled = None
        self._update_tray_menu()
        self._update_tray()
        self._on_speaker_changed()
        self.tray.show()

    def _icon(self) -> QIcon:
        return icon(APP_NAME, "audio-x-generic")

    def _on_tray(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_window()
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            self.player.toggle()

    def _update_tray(self) -> None:
        if not self.tray:
            return
        main, sub = self.player.headline()
        if self.rpc.online is False:
            tip = tr("Server offline")
        else:
            tip = "\n".join(part for part in (main or tr("Not playing"), sub,
                                              tr("Volume {volume} %", volume=self.player.volume)) if part)
        self.tray.setToolTip(f"{self.config.player_name or APP_NAME}\n{tip}")
        disabled = bool(self.rpc.online is False or (self.player.status and not self.player.connected))
        if disabled != self._tray_disabled:
            self._tray_disabled = disabled
            picture = self._icon()
            if disabled:
                picture = QIcon(picture.pixmap(64, 64, QIcon.Mode.Disabled))
            self.tray.setIcon(picture)

    def _update_tray_menu(self) -> None:
        if not self.tray:
            return
        favorites = self._favorites_menu
        favorites.clear()
        for index, fav in enumerate(self.favorites.items):
            if fav.get("isaudio"):
                favorites.addAction(str(fav.get("name") or "?"), lambda i=index: self.play_favorite(i))
        players = self._players_menu
        players.clear()
        for player in self.player.players:
            action = QAction(str(player.get("name") or "?"), players, checkable=True)
            action.setChecked(player.get("playerid") == self.config.player_id)
            action.triggered.connect(
                lambda _c=False, p=player: self.choose_player(p.get("playerid"), p.get("name", "")))
            players.addAction(action)

    # --- this computer's sound on the player --------------------------------------------------------------------------
    def speaker_text(self) -> tuple[str, str]:
        """Label and tool tip of the speaker button and menu entry; the tool tip says why it is unavailable."""
        label = tr("Sound of this computer on {player}", player=self.config.player_name or "LMS")
        reason = "" if self.speaker.active else self.speaker.unavailable()
        return label, (tr("Not available: {reason}", reason=reason) if reason else label)

    def _on_speaker_changed(self) -> None:
        if self.tray and getattr(self, "_speaker_action", None):
            label, tip = self.speaker_text()
            self._speaker_action.setText(label)
            self._speaker_action.setToolTip(tip)
            self._speaker_action.setChecked(self.speaker.active)
        if self.window:
            self.window.update_speaker()
        self._on_player_changed()

    def notify(self, text: str) -> None:
        """A short message: the tray balloon (a desktop notification), else Plasma's OSD."""
        if self.tray and self.tray.isVisible():
            self.tray.showMessage(self.config.player_name or APP_NAME, text, self._icon(), 8000)
        else:
            self.osd.text(text, "audio-speakers")

    # --- player actions --------------------------------------------------------------------------------------------
    def next(self, direction: int) -> None:
        """Next/previous: favorites while a favorite or radio plays, else tracks."""
        player = self.player
        target = protocol.skip_target(self.favorites.items, player.url, player.station, player.remote,
                                      player.tracks, direction)
        if target is None:
            return
        kind, value = target
        if kind == "favorite":
            self.play_favorite(value)
        else:
            player.skip_track(value)

    def play_favorite(self, index: int) -> None:
        if not (0 <= index < len(self.favorites.items)):
            return
        self.favorites.play(self.config.player_id, index, lambda _r: self.player.refresh())
        if self.config.osd:
            self.osd.text(str(self.favorites.items[index].get("name") or ""), "media-playback-start")

    def set_volume(self, value: int) -> None:
        self.player.set_volume(value)

    def volume_key(self, direction: str) -> bool:
        if direction not in ("up", "down") or not self.player.player_id or not self.activity \
                or not self.activity.lms_is_active():
            return False
        step = self.config.volume_step if direction == "up" else -self.config.volume_step
        volume = self.player.change_volume(step)
        if self.config.osd:
            self.osd.volume(volume, self.config.player_name or "LMS")
        return True

    def add_favorite(self, candidate: dict) -> None:
        self.favorites.add(candidate["url"], candidate["title"], candidate.get("icon"), candidate.get("type"))
        if self.config.osd:
            self.osd.text(tr("Added to favorites: {name}", name=candidate["title"]), "starred-symbolic")

    def add_current_favorite(self) -> None:
        player = self.player
        if not player.url:
            return
        title = player.station or player.title or player.url
        self.add_favorite({"url": player.url, "title": title, "icon": player.track.get("artwork_url"),
                           "type": "audio"})

    def run_command(self, words: list[str]) -> str:
        if not words:
            return "error: no command"
        command, rest = words[0], words[1:]
        player = self.player
        if command == "toggle":
            player.toggle()
        elif command == "play":
            player.play()
        elif command == "pause":
            player.pause()
        elif command == "stop":
            player.stop()
        elif command == "next":
            self.next(1)
        elif command == "prev":
            self.next(-1)
        elif command == "show":
            self.show_window()
        elif command == "quit":
            QTimer.singleShot(0, self.quit)            # answer the D-Bus call first
        elif command == "speaker":
            action = rest[0] if rest else "status"
            if action not in ("on", "off", "toggle", "status"):
                return f"error: speaker {action}: use on, off, toggle or status"
            if action == "status":
                reason = self.speaker.unavailable()
                return self.speaker.state if self.speaker.state != "off" or not reason else f"off ({reason})"
            if action == "toggle" or (action == "on") != self.speaker.active:
                QTimer.singleShot(0, self.speaker.toggle)
        elif command == "volume-key":
            return "handled" if self.volume_key(rest[0] if rest else "") else "not handled"
        elif command == "vol":
            if not rest:
                return str(player.volume)
            value = rest[0]
            try:
                if value[:1] in "+-":
                    volume = player.change_volume(int(value))
                else:
                    player.set_volume(int(value))
                    volume = player.volume
            except ValueError:
                return f"error: invalid volume {value}"
            if self.config.osd:
                self.osd.volume(volume, self.config.player_name or "LMS")
        elif command == "status":
            main, sub = player.headline()
            return " – ".join(part for part in (player.mode, main, sub, f"{player.volume} %") if part)
        else:
            return f"error: unknown command {command}"
        return ""

    # --- MPRIS --------------------------------------------------------------------------------------------------------
    def mpris_identity(self) -> str:
        return f"LMS – {self.config.player_name}" if self.config.player_name else "LMS"

    def mpris_state(self) -> dict:
        player = self.player
        status = self._lms_status()
        main, sub = player.headline()
        key = (player.url, main, player.artist, player.album, player.artwork(300))
        if key != self._track_key:
            self._track_key = key
            self._track_no += 1
        art = self.rpc.url(player.artwork(300))
        artists = [player.artist] if player.artist else ([player.station] if player.station else [])
        metadata = Mpris.metadata(self._track_no, main, artists, player.album or player.station, art,
                                  player.duration, player.url)
        return {"PlaybackStatus": status, "Metadata": metadata, "_meta_key": key, "Volume": player.volume / 100.0,
                "Position": player.elapsed * 1_000_000, "Shuffle": bool(player.shuffle),
                "LoopStatus": LOOP_STATUS.get(player.repeat, "None"), "CanSeek": player.can_seek}

    def _lms_status(self) -> str:
        """While the player plays this computer's sound, the media keys belong to the program that makes it."""
        if self.speaker.active:
            return "Stopped"
        return {"play": "Playing", "pause": "Paused"}.get(self.player.mode, "Stopped")

    def _on_player_changed(self) -> None:
        if self.activity:
            self.activity.set_lms_status(self._lms_status())
        if self.mpris:
            self.mpris.update()
        self._update_tray()
