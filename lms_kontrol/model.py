# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""The state of the chosen player, its queue and the favorites, kept up to date by CLI events."""

from __future__ import annotations

import logging
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from . import protocol
from .net import Events, Rpc

log = logging.getLogger(__name__)

STATUS_TAGS = "tags:aAlcjKNuxrdoyTIg"
FORMATS = {"flc": "FLAC", "mp3": "MP3", "aac": "AAC", "mp4": "AAC", "alc": "ALAC", "ogg": "Ogg Vorbis",
           "ops": "Opus", "wav": "WAV", "aif": "AIFF", "wma": "WMA", "dsf": "DSD", "dff": "DSD", "ape": "APE",
           "wvp": "WavPack", "mpc": "Musepack"}



class Player(QObject):
    """Status of one player. Commands update the view at once and are confirmed by the server's events."""

    changed = pyqtSignal()
    queue_changed = pyqtSignal()
    players_changed = pyqtSignal()

    def __init__(self, rpc: Rpc, events: Events, parent=None):
        super().__init__(parent)
        self.rpc = rpc
        self.player_id = ""
        self.status: dict = {}
        self.track: dict = {}
        self.queue: list[dict] = []
        self.players: list[dict] = []
        self._status_time = 0.0
        self.want_queue = False
        self._refresh_timer = QTimer(self, singleShot=True, interval=150, timeout=self.refresh)
        self._queue_timer = QTimer(self, singleShot=True, interval=300, timeout=self.refresh_queue)
        self._poll = QTimer(self, interval=15000, timeout=self._on_poll)
        self._poll.start()
        events.notified.connect(self._on_event)
        events.connected_changed.connect(lambda up: up and self.refresh_all())
        rpc.online_changed.connect(lambda up: up and self.refresh_all())

    # --- state ---------------------------------------------------------------------------------------------------
    def set_player(self, player_id: str) -> None:
        self.player_id = player_id
        self.status, self.track, self.queue = {}, {}, []
        self.changed.emit()
        self.refresh_all()

    def refresh_all(self) -> None:
        self.refresh()
        self.refresh_players()
        if self.want_queue:
            self.refresh_queue()

    def refresh(self) -> None:
        if self.player_id:
            pid = self.player_id
            self.rpc.request(pid, ["status", "-", 1, STATUS_TAGS], lambda result: self._on_status(pid, result))

    def refresh_queue(self) -> None:
        if self.player_id:
            pid = self.player_id
            self.rpc.request(pid, ["status", 0, 500, "tags:aAlcjKNuxd"], lambda result: self._on_queue(pid, result))

    def refresh_players(self) -> None:
        self.rpc.request("", ["players", 0, 100], self._on_players)

    def _on_poll(self) -> None:
        self.refresh()
        if not self.players:
            self.refresh_players()

    def _on_status(self, pid: str, result: dict) -> None:
        if pid != self.player_id:
            return
        self.status = result
        loop = result.get("playlist_loop") or []
        self.track = loop[0] if loop else {}
        self._status_time = time.monotonic()
        self.changed.emit()

    def _on_queue(self, pid: str, result: dict) -> None:
        if pid == self.player_id:
            self.queue = result.get("playlist_loop") or []
            self.queue_changed.emit()

    def _on_players(self, result: dict) -> None:
        self.players = result.get("players_loop") or []
        self.players_changed.emit()

    def _on_event(self, player: str, words: list) -> None:
        if not words:
            return
        if words[0] == "client" or player == "":
            QTimer.singleShot(500, self.refresh_players)
        if player and player.lower() == self.player_id.lower():
            self._refresh_timer.start()
            if self.want_queue and words[0] == "playlist":
                self._queue_timer.start()

    # --- read-only properties -----------------------------------------------------------------------------------
    @property
    def connected(self) -> bool:
        return bool(self.status) and bool(self.status.get("player_connected", 1))

    @property
    def mode(self) -> str:
        return self.status.get("mode", "stop")

    @property
    def power(self) -> bool:
        return bool(int(self.status.get("power", 1) or 0))

    @property
    def volume(self) -> int:
        try:
            return abs(int(float(self.status.get("mixer volume", 0))))
        except (TypeError, ValueError):
            return 0

    @property
    def muted(self) -> bool:
        """LMS reports the volume as a negative number while the player is muted."""
        try:
            return float(self.status.get("mixer volume", 0)) < 0
        except (TypeError, ValueError):
            return False

    def _int(self, key: str) -> int:
        try:
            return int(float(self.status.get(key) or 0))
        except (TypeError, ValueError):
            return 0

    @property
    def shuffle(self) -> int:
        """0 off, 1 songs, 2 albums."""
        return self._int("playlist shuffle")

    @property
    def repeat(self) -> int:
        """0 off, 1 this song, 2 whole queue."""
        return self._int("playlist repeat")

    @property
    def can_seek(self) -> bool:
        return self.duration > 0 and bool(self._int("can_seek") or not self.remote)

    @property
    def remote(self) -> bool:
        return bool(int(self.status.get("remote", 0) or 0))

    @property
    def title(self) -> str:
        return str(self.track.get("title") or "")

    @property
    def artist(self) -> str:
        return str(self.track.get("artist") or self.track.get("trackartist") or "")

    @property
    def album(self) -> str:
        return str(self.track.get("album") or "")

    @property
    def station(self) -> str:
        if not self.remote:
            return ""
        return str(self.track.get("remote_title") or self.status.get("current_title") or "")

    @property
    def url(self) -> str:
        return str(self.track.get("url") or "")

    @property
    def duration(self) -> float:
        try:
            return float(self.track.get("duration") or self.status.get("duration") or 0)
        except (TypeError, ValueError):
            return 0.0

    @property
    def elapsed(self) -> float:
        try:
            value = float(self.status.get("time") or 0)
        except (TypeError, ValueError):
            return 0.0
        if self.mode == "play":
            value += time.monotonic() - self._status_time
        return value

    @property
    def index(self) -> int:
        try:
            return int(self.status.get("playlist_cur_index", -1))
        except (TypeError, ValueError):
            return -1

    @property
    def tracks(self) -> int:
        try:
            return int(self.status.get("playlist_tracks", 0))
        except (TypeError, ValueError):
            return 0

    @property
    def name(self) -> str:
        return str(self.status.get("player_name") or "")

    def headline(self) -> tuple[str, str]:
        """Two display lines: what plays, and where it comes from."""
        if self.remote and self.station:
            main = self.title if self.title and self.title != self.station else self.station
            sub = " – ".join(part for part in (self.artist, self.station if main != self.station else "") if part)
            return main, sub
        return self.title, " – ".join(part for part in (self.artist, self.album) if part)

    def track_facts(self) -> tuple[str, str]:
        """Two short lines for the now playing page: position, year, genre / format, sample rate, bit rate."""
        track = self.track
        texts = []
        if not self.remote and self.tracks > 1 and self.index >= 0:
            texts.append(f"{self.index + 1} / {self.tracks}")
        for key in ("year", "genre"):
            value = str(track.get(key) or "").strip()
            if value and value != "0":
                texts.append(value)
        second = []
        kind = str(track.get("type") or "").strip()
        if kind:
            second.append(FORMATS.get(kind.lower(), kind.upper()))
        try:
            rate = float(track.get("samplerate") or 0)
        except (TypeError, ValueError):
            rate = 0
        if rate:
            second.append(f"{rate / 1000:g} kHz")
        size = str(track.get("samplesize") or "").strip()
        if size:
            second.append(f"{size} bit")
        bitrate = str(track.get("bitrate") or "").strip()
        if bitrate and bitrate != "0":
            second.append(bitrate.replace("kbps", " kbit/s"))
        return " · ".join(texts), " · ".join(second)

    def artwork(self, size: int) -> str | None:
        return protocol.status_artwork(self.track, size)

    # --- commands -------------------------------------------------------------------------------------------------
    def command(self, command: list, refresh: bool = True, callback=None) -> None:
        if not self.player_id:
            return

        def done(result):
            if callback:
                callback(result)
            if refresh:
                self._refresh_timer.start()
        self.rpc.request(self.player_id, command, done)

    def toggle(self) -> None:
        if self.mode == "play":
            self.status["mode"] = "pause"
            self.command(["pause", "1"])
        else:
            if not self.power:
                self.command(["power", "1"], refresh=False)
            self.status["mode"] = "play"
            self.command(["play"])
        self.changed.emit()

    def play(self) -> None:
        if self.mode != "play":
            self.toggle()

    def pause(self) -> None:
        if self.mode == "play":
            self.toggle()

    def stop(self) -> None:
        self.command(["stop"])

    def change_volume(self, delta: int) -> int:
        new = max(0, min(100, self.volume + delta))
        self.status["mixer volume"] = new
        self.command(["mixer", "volume", f"{delta:+d}"], refresh=False)
        self.changed.emit()
        return new

    def set_volume(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        self.status["mixer volume"] = value
        self.command(["mixer", "volume", str(value)], refresh=False)
        self.changed.emit()

    def set_muted(self, on: bool) -> None:
        self.status["mixer volume"] = -self.volume if on else self.volume
        self.command(["mixer", "muting", "1" if on else "0"])
        self.changed.emit()

    def set_shuffle(self, mode: int) -> None:
        self.status["playlist shuffle"] = mode % 3
        self.command(["playlist", "shuffle", str(mode % 3)])
        self.changed.emit()

    def set_repeat(self, mode: int) -> None:
        self.status["playlist repeat"] = mode % 3
        self.command(["playlist", "repeat", str(mode % 3)])
        self.changed.emit()

    def seek(self, seconds: float) -> None:
        seconds = max(0.0, min(float(seconds), self.duration or float(seconds)))
        self.status["time"] = seconds
        self._status_time = time.monotonic()
        self.command(["time", f"{seconds:.1f}"])
        self.changed.emit()

    @property
    def sleep_remaining(self) -> float:
        """Seconds until the player goes to sleep, 0 if no sleep timer runs."""
        try:
            value = float(self.status.get("will_sleep_in") or 0)
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, value - (time.monotonic() - self._status_time)) if value else 0.0

    def set_sleep(self, seconds: float) -> None:
        seconds = max(0, int(seconds))
        self.status["will_sleep_in"] = seconds
        self._status_time = time.monotonic()
        self.command(["sleep", str(seconds)])
        self.changed.emit()

    def set_power(self, on: bool) -> None:
        self.status["power"] = 1 if on else 0
        self.command(["power", "1" if on else "0"])
        self.changed.emit()

    def skip_track(self, direction: int) -> None:
        self.command(["playlist", "index", f"{direction:+d}"])

    def jump(self, index: int) -> None:
        self.command(["playlist", "index", str(index)])

    def remove(self, index: int) -> None:
        self.command(["playlist", "delete", str(index)])

    def clear(self) -> None:
        self.command(["playlist", "clear"])


class Favorites(QObject):
    """The server's favorites (top level). Ids change with every list, so commands use the latest ones."""

    changed = pyqtSignal()

    def __init__(self, rpc: Rpc, events: Events, parent=None):
        super().__init__(parent)
        self.rpc = rpc
        self.items: list[dict] = []
        self._reload_timer = QTimer(self, singleShot=True, interval=300, timeout=self.reload)
        events.notified.connect(lambda _p, words: words[:1] == ["favorites"] and self._reload_timer.start())
        events.connected_changed.connect(lambda up: up and self._reload_timer.start())

    def reload(self) -> None:
        self.rpc.request("", ["favorites", "items", 0, 1000, "want_url:1"], self._on_items)

    def _on_items(self, result: dict) -> None:
        self.items = [item for item in (result.get("loop_loop") or []) if isinstance(item, dict)]
        self.changed.emit()

    def _then_reload(self, _result=None) -> None:
        self._reload_timer.start()

    def play(self, player_id: str, index: int, done=None) -> None:
        if 0 <= index < len(self.items) and player_id:
            self.rpc.request(player_id, ["favorites", "playlist", "play", f"item_id:{self.items[index]['id']}"],
                             done)

    def add(self, url: str, title: str, icon: str | None = None, kind: str | None = None) -> None:
        command = ["favorites", "add", f"url:{url}", f"title:{title}"]
        if icon:
            command.append(f"icon:{icon}")
        if kind:
            command.append(f"type:{kind}")
        self.rpc.request("", command, self._then_reload)

    def rename(self, index: int, title: str) -> None:
        if 0 <= index < len(self.items):
            self.rpc.request("", ["favorites", "rename", f"item_id:{self.items[index]['id']}", f"title:{title}"],
                             self._then_reload)

    def delete(self, index: int) -> None:
        if 0 <= index < len(self.items):
            self.rpc.request("", ["favorites", "delete", f"item_id:{self.items[index]['id']}"], self._then_reload)

    def move(self, source: int, target: int) -> None:
        if source == target or not (0 <= source < len(self.items) and 0 <= target < len(self.items)):
            return
        ids = [item["id"] for item in self.items]
        moved = self.items.pop(source)                    # show the new order at once
        self.items.insert(target, moved)
        self.changed.emit()
        self.rpc.request("", ["favorites", "move", f"from_id:{ids[source]}", f"to_id:{ids[target]}"],
                         self._then_reload, lambda _e: self._then_reload())

    def contains_url(self, url: str) -> bool:
        return any((item.get("url") or "").rstrip("/") == url.rstrip("/") for item in self.items if url)


class HomeMenu(QObject):
    """The server's home menu for the chosen player (folders, apps, radio, search …), shared by all browsers."""

    changed = pyqtSignal()

    def __init__(self, rpc: Rpc, parent=None):
        super().__init__(parent)
        self.rpc = rpc
        self.items: list[dict] = []

    def load(self, player_id: str) -> None:
        if player_id:
            self.rpc.request(player_id, ["menu", 0, 1000, "direct:1"], self._on_menu)

    def _on_menu(self, result: dict) -> None:
        self.items = [item for item in (result.get("item_loop") or []) if isinstance(item, dict)]
        self.changed.emit()
