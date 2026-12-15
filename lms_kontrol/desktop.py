# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop integration over D-Bus: MPRIS (media keys, Plasma media widget), our own control interface for the
command line and the mouse wheel script, the "which player is active" tracker, and Plasma's on-screen display."""

from __future__ import annotations

import logging
import time

from PyQt6.QtCore import QMetaType, QObject, pyqtClassInfo, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import (QDBusAbstractAdaptor, QDBusArgument, QDBusConnection, QDBusInterface, QDBusMessage,
                          QDBusObjectPath, QDBusVariant)

from . import APP_NAME, DBUS_INTERFACE, MPRIS_PATH, MPRIS_SERVICE, protocol

log = logging.getLogger(__name__)

MPRIS_ROOT = "org.mpris.MediaPlayer2"
MPRIS_PLAYER = "org.mpris.MediaPlayer2.Player"
LOOP_STATUS = {0: "None", 1: "Track", 2: "Playlist"}           # LMS "playlist repeat" → MPRIS
LOOP_MODES = {name: mode for mode, name in LOOP_STATUS.items()}


def _string_list(values: list[str]) -> QDBusArgument:
    """A D-Bus 'as' (a plain Python list would become 'av')."""
    argument = QDBusArgument()
    argument.add(list(values), QMetaType.Type.QStringList.value)
    return argument


def _int64(value: int) -> QDBusArgument:
    argument = QDBusArgument()
    argument.add(int(value), QMetaType.Type.LongLong.value)
    return argument


@pyqtClassInfo("D-Bus Interface", MPRIS_ROOT)
class MprisRoot(QDBusAbstractAdaptor):
    def __init__(self, parent, app):
        super().__init__(parent)
        self._app = app

    @pyqtProperty(bool)
    def CanQuit(self):
        return True

    @pyqtProperty(bool)
    def CanRaise(self):
        return True

    @pyqtProperty(bool)
    def HasTrackList(self):
        return False

    @pyqtProperty(str)
    def Identity(self):
        return self._app.mpris_identity()

    @pyqtProperty(str)
    def DesktopEntry(self):
        return APP_NAME

    @pyqtProperty("QStringList")
    def SupportedUriSchemes(self):
        return []

    @pyqtProperty("QStringList")
    def SupportedMimeTypes(self):
        return []

    @pyqtSlot()
    def Raise(self):
        self._app.show_window()

    @pyqtSlot()
    def Quit(self):
        self._app.quit()


@pyqtClassInfo("D-Bus Interface", MPRIS_PLAYER)
class MprisPlayer(QDBusAbstractAdaptor):
    def __init__(self, parent, app):
        super().__init__(parent)
        self._app = app

    @pyqtProperty(str)
    def PlaybackStatus(self):
        return self._app.mpris_state()["PlaybackStatus"]

    @pyqtProperty(str)
    def LoopStatus(self):
        return self._app.mpris_state()["LoopStatus"]

    @LoopStatus.setter
    def LoopStatus(self, value):
        mode = LOOP_MODES.get(str(value))
        if mode is not None:
            self._app.player.set_repeat(mode)

    @pyqtProperty(float)
    def Rate(self):
        return 1.0

    @pyqtProperty(bool)
    def Shuffle(self):
        return self._app.mpris_state()["Shuffle"]

    @Shuffle.setter
    def Shuffle(self, value):
        # MPRIS knows on/off only; "on" keeps LMS's album shuffle if that is already chosen
        player = self._app.player
        if bool(value) != bool(player.shuffle):
            player.set_shuffle(1 if value else 0)

    @pyqtProperty("QVariantMap")
    def Metadata(self):
        return self._app.mpris_state()["Metadata"]

    @pyqtProperty(float)
    def Volume(self):
        return self._app.mpris_state()["Volume"]

    @Volume.setter
    def Volume(self, value):
        self._app.set_volume(round(max(0.0, min(1.0, float(value))) * 100))

    @pyqtProperty("qlonglong")
    def Position(self):
        return int(self._app.mpris_state()["Position"])

    @pyqtProperty(float)
    def MinimumRate(self):
        return 1.0

    @pyqtProperty(float)
    def MaximumRate(self):
        return 1.0

    @pyqtProperty(bool)
    def CanGoNext(self):
        return True

    @pyqtProperty(bool)
    def CanGoPrevious(self):
        return True

    @pyqtProperty(bool)
    def CanPlay(self):
        return True

    @pyqtProperty(bool)
    def CanPause(self):
        return True

    @pyqtProperty(bool)
    def CanSeek(self):
        return self._app.mpris_state()["CanSeek"]

    @pyqtProperty(bool)
    def CanControl(self):
        return True

    @pyqtSlot()
    def Next(self):
        self._app.next(1)

    @pyqtSlot()
    def Previous(self):
        self._app.next(-1)

    @pyqtSlot()
    def Pause(self):
        self._app.player.pause()

    @pyqtSlot()
    def PlayPause(self):
        self._app.player.toggle()

    @pyqtSlot()
    def Stop(self):
        self._app.player.stop()

    @pyqtSlot()
    def Play(self):
        self._app.player.play()

    @pyqtSlot("qlonglong")
    def Seek(self, offset):
        player = self._app.player
        if player.can_seek:
            target = player.elapsed + offset / 1_000_000
            if target > player.duration:
                self._app.next(1)                      # as the MPRIS spec asks: past the end means next track
            else:
                player.seek(max(0.0, target))

    @pyqtSlot(QDBusObjectPath, "qlonglong")
    def SetPosition(self, track, position):
        player = self._app.player
        current = self._app.mpris_state()["Metadata"].get("mpris:trackid")
        if player.can_seek and current is not None and track.path() == current.path() \
                and 0 <= position <= player.duration * 1_000_000:
            player.seek(position / 1_000_000)

    @pyqtSlot(str)
    def OpenUri(self, _uri):
        pass


@pyqtClassInfo("D-Bus Interface", DBUS_INTERFACE)
class ControlAdaptor(QDBusAbstractAdaptor):
    """io.github.mpvd.LmsKontrol – used by `lms-kontrol <command>` and by the media-volume script."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self._app = app

    @pyqtSlot(str, result=bool)
    def VolumeKey(self, direction):
        """Mouse wheel: change the LMS volume if lms-kontrol is the active player. False = not handled."""
        return self._app.volume_key(direction)

    @pyqtSlot(str, result=str)
    def Command(self, line):
        return self._app.run_command(line.split())

    @pyqtSlot()
    def Show(self):
        self._app.show_window()


class Mpris(QObject):
    """Publishes the MPRIS objects and sends PropertiesChanged when something changes."""

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self._app = app
        self._bus = QDBusConnection.sessionBus()
        self._root_object = QObject(self)
        MprisRoot(self._root_object, app)
        MprisPlayer(self._root_object, app)
        self._last: dict = {}
        self.ok = False
        self.set_enabled(True)

    def set_enabled(self, enabled: bool) -> None:
        """Appear in (or leave) the desktop's media controls: Plasma's media widget, lock screen, media keys."""
        if enabled == self.ok:
            return
        if enabled:
            self.ok = (self._bus.registerObject(MPRIS_PATH, self._root_object)
                       and self._bus.registerService(MPRIS_SERVICE))
            if not self.ok:
                log.warning("MPRIS service %s not available (another instance?)", MPRIS_SERVICE)
                self._bus.unregisterObject(MPRIS_PATH)
            self._last = {}
        else:
            self._bus.unregisterService(MPRIS_SERVICE)
            self._bus.unregisterObject(MPRIS_PATH)
            self.ok = False

    def update(self) -> None:
        if not self.ok:
            return
        state = self._app.mpris_state()
        changed = {}
        for key in ("PlaybackStatus", "Volume", "Shuffle", "LoopStatus", "CanSeek"):
            if self._last.get(key) != state[key]:
                changed[key] = state[key]          # PyQt wraps each value in a variant itself
        new_track = self._last.get("_meta_key") != state["_meta_key"]
        if new_track:
            changed["Metadata"] = state["Metadata"]
        # a jump inside the same track (seek bar, another remote): tell Plasma, it extrapolates the position itself
        now = time.monotonic()
        expected = self._last.get("_position")
        if expected is not None and not new_track:
            if self._last.get("PlaybackStatus") == "Playing":
                expected += (now - self._last.get("_when", now)) * 1_000_000
            if abs(state["Position"] - expected) > 2_000_000:
                seeked = QDBusMessage.createSignal(MPRIS_PATH, MPRIS_PLAYER, "Seeked")
                seeked.setArguments([_int64(round(state["Position"]))])
                self._bus.send(seeked)
        self._last = {key: state[key] for key in ("PlaybackStatus", "Volume", "Shuffle", "LoopStatus", "CanSeek")}
        self._last.update({"_meta_key": state["_meta_key"], "_position": state["Position"], "_when": now})
        if changed:
            message = QDBusMessage.createSignal(MPRIS_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged")
            message.setArguments([MPRIS_PLAYER, changed, _string_list([])])
            self._bus.send(message)

    @staticmethod
    def metadata(track_no: int, title: str, artists: list[str], album: str, art_url: str | None,
                 length_s: float, url: str) -> dict:
        meta = {
            "mpris:trackid": QDBusObjectPath(f"/io/github/mpvd/LmsKontrol/track/{max(0, track_no)}"),
            "xesam:title": title,
            "xesam:artist": _string_list([a for a in artists if a]),
            "xesam:album": album,
        }
        if art_url:
            meta["mpris:artUrl"] = art_url
        if length_s > 0:
            meta["mpris:length"] = _int64(round(length_s * 1_000_000))
        if url:
            meta["xesam:url"] = url
        return meta


class Activity(QObject):
    """Which media player counts as "active" – the same idea Plasma uses for the media keys:
    a playing player wins; if several play, the one that started last; if none plays, the one that played last.
    Other players are watched through their MPRIS PlaybackStatus."""

    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._bus = QDBusConnection.sessionBus()
        self._own = self._bus.baseService()
        self._others: dict[str, dict] = {}          # unique bus name → {"status", "since", "last"}
        self.lms_status = "Stopped"
        self.lms_since = 0.0
        self.lms_last = 0.0
        self._bus.connect("", MPRIS_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                          self._on_properties)
        self._bus.connect("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                          "NameOwnerChanged", self._on_owner)
        self._scan()

    def _scan(self) -> None:
        reply = self._bus.interface().registeredServiceNames()
        if not reply.isValid():
            return
        for name in reply.value():
            if not name.startswith("org.mpris.MediaPlayer2.") or name == MPRIS_SERVICE:
                continue
            owner = self._bus.interface().serviceOwner(name)
            if not owner.isValid() or owner.value() == self._own:
                continue
            properties = QDBusInterface(name, MPRIS_PATH, "org.freedesktop.DBus.Properties", self._bus)
            properties.setTimeout(500)
            answer = properties.call("Get", MPRIS_PLAYER, "PlaybackStatus")
            arguments = answer.arguments()
            status = arguments[0] if arguments else "Stopped"
            if isinstance(status, QDBusVariant):
                status = status.variant()
            self._set(owner.value(), str(status), initial=True)

    def _set(self, unique: str, status: str, initial: bool = False) -> None:
        now = 0.0 if initial else time.monotonic()
        entry = self._others.setdefault(unique, {"status": "Stopped", "since": 0.0, "last": 0.0})
        if status == "Playing" and entry["status"] != "Playing":
            entry["since"] = now
        if status == "Playing" or entry["status"] == "Playing":
            entry["last"] = now
        entry["status"] = status
        self.changed.emit()

    @pyqtSlot(QDBusMessage)
    def _on_properties(self, message: QDBusMessage) -> None:
        sender = message.service()
        if not sender or sender == self._own:
            return
        arguments = message.arguments()
        if len(arguments) < 2 or arguments[0] != MPRIS_PLAYER:
            return
        props = arguments[1] or {}
        if "PlaybackStatus" in props:
            status = props["PlaybackStatus"]
            if isinstance(status, QDBusVariant):
                status = status.variant()
            self._set(sender, str(status))

    @pyqtSlot(QDBusMessage)
    def _on_owner(self, message: QDBusMessage) -> None:
        arguments = message.arguments()
        if len(arguments) == 3 and arguments[0].startswith(":") and not arguments[2]:
            if self._others.pop(arguments[0], None) is not None:
                self.changed.emit()

    def set_lms_status(self, status: str) -> None:
        now = time.monotonic()
        if status == "Playing" and self.lms_status != "Playing":
            self.lms_since = now
        if status == "Playing" or self.lms_status == "Playing":
            self.lms_last = now
        self.lms_status = status

    def pause_others(self) -> None:
        """Pause every other media player that plays (before its sound moves to another output)."""
        for unique, entry in self._others.items():
            if entry["status"] == "Playing":
                self._bus.send(QDBusMessage.createMethodCall(unique, MPRIS_PATH, MPRIS_PLAYER, "Pause"))

    def lms_is_active(self) -> bool:
        return protocol.decide_active(self.lms_status, self.lms_since, self.lms_last, list(self._others.values()))


class Osd:
    """Plasma's on-screen display (the volume bubble); quietly does nothing elsewhere."""

    def __init__(self):
        self._bus = QDBusConnection.sessionBus()

    def _call(self, method: str, *arguments) -> None:
        message = QDBusMessage.createMethodCall("org.kde.plasmashell", "/org/kde/osdService",
                                                "org.kde.osdService", method)
        message.setArguments(list(arguments))
        self._bus.send(message)

    def volume(self, percent: int, player_name: str) -> None:
        self._call("mediaPlayerVolumeChanged", int(percent), player_name, APP_NAME)

    def text(self, text: str, icon: str = "media-playback-start") -> None:
        self._call("showText", icon, text)


def register_control(app, parent) -> bool:
    """Claim our bus name. False means another instance has it already."""
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        log.warning("No D-Bus session bus")
        return True
    holder = QObject(parent)
    ControlAdaptor(holder, app)
    from . import DBUS_PATH, DBUS_SERVICE
    if not bus.registerService(DBUS_SERVICE):
        return False
    bus.registerObject(DBUS_PATH, holder)
    return True


def call_running(line: list[str]) -> str | None:
    """Send a command to a running instance. None if there is none."""
    from . import DBUS_PATH, DBUS_SERVICE
    bus = QDBusConnection.sessionBus()
    if not bus.isConnected() or not bus.interface().isServiceRegistered(DBUS_SERVICE).value():
        return None
    interface = QDBusInterface(DBUS_SERVICE, DBUS_PATH, DBUS_INTERFACE, bus)
    interface.setTimeout(5000)
    reply = interface.call("Command", " ".join(line))
    arguments = reply.arguments()
    if reply.type() == QDBusMessage.MessageType.ErrorMessage:
        return f"error: {reply.errorMessage()}"
    return str(arguments[0]) if arguments else ""
