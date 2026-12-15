# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""The player as a loudspeaker of this computer.

While it is switched on, PipeWire shows an output device "LMS: <player>" and uses it as the default output.
What is played there reaches lms-kontrol (pw-record acts as the device), is encoded to MP3 by ffmpeg and offered
as an HTTP stream; the player fetches it like a radio station ("playlist preview", so LMS keeps the queue). The
device's volume slider is the player's volume. Switched off, nothing is left: no device, no process, no port.
"""

from __future__ import annotations

import array
import json
import logging
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import time
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QSocketNotifier, Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusConnection, QDBusMessage
from PyQt6.QtNetwork import QAbstractSocket, QHostAddress, QTcpServer

from .i18n import tr

log = logging.getLogger(__name__)

RATE = 44100
CHANNELS = 2
FRAME = 4 * CHANNELS                   # float32 samples
TICK_MS = 20
MAX_BACKLOG = RATE * FRAME // 5        # captured sound waiting for the clock: at most 0.2 s, older is dropped
MAX_UNSENT = 64 * 1024                 # a client this far behind (≈1.6 s of MP3) is dropped: no creeping delay
CONNECT_TIMEOUT_MS = 15000
DEFAULT_PORT = 9300
PORT_TRIES = 10
TOOLS = ("pw-record", "pw-dump", "pw-cli", "pw-metadata", "ffmpeg")
FFMPEG_ENCODE = ["-hide_banner", "-loglevel", "error", "-fflags", "nobuffer", "-probesize", "32", "-analyzeduration",
                 "0", "-f", "f32le", "-ar", str(RATE), "-ac", str(CHANNELS), "-i", "pipe:0", "-c:a", "libmp3lame",
                 "-b:a", "320k", "-f", "mp3", "-flush_packets", "1", "pipe:1"]
# A low declared bitrate makes LMS start the player after a small amount of data (it waits for bitrate × bufferSecs).
# Measured with a Squeezebox Touch: 0.7 s from this computer to the loudspeaker, 0.9 s without the header.
HTTP_HEADER = ("HTTP/1.0 200 OK\r\nContent-Type: audio/mpeg\r\nicy-br: 32\r\nicy-name: {name}\r\n{metaint}"
               "Cache-Control: no-cache\r\nConnection: close\r\n\r\n")
# Shoutcast metadata, as radio stations send it: the title, and in StreamUrl a picture that LMS shows as the cover
ICY_METAINT = 8192
ARTWORK_SIZE = 300
# What LMS shows besides the title. A stream has no fields for them, so the player is sent a one-entry M3U
# playlist that carries them: LMS reads artist and album only from "#EXTINF:secs,<artist> - <album> - <title>"
# (its XSPF reader keeps just the title).
ARTIST = "mpvd"
ALBUM = "lms-kontrol"
# the player shows the stream's address while it plays, the playlist's when it stopped
OWN_URL = re.compile(r"^http://([^/:]+|\[[^\]]+\]):\d+/lms-kontrol/[0-9a-f]+\.(?:mp3|m3u)$")
CONFIGURED_SINK = "default.configured.audio.sink"


# --- logic without Qt (unit tested) -----------------------------------------------------------------------------------
def missing_tools() -> list[str]:
    return [name for name in TOOLS if not shutil.which(name)]


_mp3_ok: bool | None = None


def ffmpeg_has_mp3() -> bool:
    """ffmpeg can be built without LAME (the MP3 encoder); asked once."""
    global _mp3_ok
    if _mp3_ok is None:
        try:
            result = subprocess.run(["ffmpeg", "-hide_banner", "-h", "encoder=libmp3lame"], capture_output=True,
                                    text=True, timeout=10, check=False)
            _mp3_ok = "libmp3lame" in result.stdout and "Unknown encoder" not in result.stdout
        except (OSError, subprocess.SubprocessError):
            _mp3_ok = False
    return _mp3_ok


def local_address(host: str, port: int) -> str | None:
    """The address of this computer that the server sees: the source address of the route to it. Sends nothing."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_DGRAM)
    except (OSError, UnicodeError):
        return None
    for family, kind, proto, _name, address in infos:
        try:
            with socket.socket(family, kind, proto) as probe:
                probe.connect(address)
                return probe.getsockname()[0]
        except OSError:
            continue
    return None


def stream_url(address: str, port: int, token: str) -> str:
    host = f"[{address}]" if ":" in address else address
    return f"http://{host}:{port}/lms-kontrol/{token}.mp3"


def is_own_stream(url: str, address: str | None) -> bool:
    """A stream of lms-kontrol on this computer (left over after a crash), not one of another computer."""
    match = OWN_URL.match(url or "")
    return bool(match and address and match.group(1).strip("[]") == address)


def configured_sink(pw_metadata_output: str) -> str | None:
    """The output the user chose, from the output of "pw-metadata 0 default.configured.audio.sink"."""
    for line in pw_metadata_output.splitlines():
        found = re.search(r"key:'" + re.escape(CONFIGURED_SINK) + r"' value:'(.*)' type:", line)
        if found:
            try:
                value = json.loads(found.group(1))
            except ValueError:
                return None
            return value.get("name") if isinstance(value, dict) else None
    return None


def node_name(player_id: str) -> str:
    return "lms_kontrol." + re.sub(r"[^0-9A-Za-z]", "", player_id).lower()


def percent_of(volumes: list[float]) -> int:
    """PipeWire keeps linear factors; the sliders of Plasma, pactl and wpctl show their cube root."""
    return max(0, min(100, round(linear_mean(volumes) ** (1 / 3) * 100)))


def linear_mean(volumes: list[float] | None) -> float:
    return max(0.0, sum(volumes) / len(volumes)) if volumes else 1.0


def linear_of(percent: int) -> float:
    return (max(0, min(100, percent)) / 100) ** 3


def undo_gain(data: bytes, linear: float) -> bytes:
    """PipeWire has already applied the device's volume to the sound; the player applies it again as its own
    volume, so it is taken out here (float samples lose nothing by it)."""
    if linear >= 0.999 or not data:
        return data
    if linear <= 1e-6:
        return bytes(len(data))
    samples = array.array("f")
    samples.frombytes(data[:len(data) // 4 * 4])
    factor = 1.0 / linear
    return array.array("f", [value * factor for value in samples]).tobytes()


class JsonStream:
    """Splits the output of `pw-dump --monitor` (one JSON array after the other) into the arrays."""

    def __init__(self):
        self._text = ""
        self._decoder = json.JSONDecoder()

    def feed(self, text: str) -> list:
        self._text += text
        found, position = [], 0
        while True:
            while position < len(self._text) and self._text[position].isspace():
                position += 1
            if position >= len(self._text):
                break
            try:
                value, position = self._decoder.raw_decode(self._text, position)
            except ValueError:
                break                                     # incomplete: wait for more
            found.append(value)
        self._text = self._text[position:]
        return found


def request_path(data: bytes) -> str | None:
    """The path of a complete HTTP GET request, '' for anything else, None while the request is incomplete."""
    if b"\r\n\r\n" not in data and b"\n\n" not in data:
        return None
    line = data.split(b"\n", 1)[0].decode("latin-1").strip().split()
    if len(line) >= 2 and line[0] == "GET":
        return line[1]
    return ""


def request_header(data: bytes, name: str) -> str:
    """The value of one header of an HTTP request ('' if absent); names are case-insensitive."""
    for line in data.split(b"\n")[1:]:
        key, _, value = line.decode("latin-1").partition(":")
        if key.strip().lower() == name.lower():
            return value.strip()
    return ""


def icy_block(title: str, artwork_url: str) -> bytes:
    """One Shoutcast metadata block: a length byte (×16), then the text padded with zeros."""
    title = title.replace("'", "\u2019")
    text = f"StreamTitle='{title}';StreamUrl='{artwork_url}';".encode("utf-8")[:255 * 16]
    blocks = (len(text) + 15) // 16
    return bytes([blocks]) + text.ljust(blocks * 16, b"\0")


def with_metadata(data: bytes, position: int, block: bytes) -> tuple[bytes, int, bool]:
    """Insert metadata into the MP3 after every ICY_METAINT bytes of sound. `position` counts the sound bytes since
    the last block; `block` is what to insert next (b"\0" = nothing new). Returns the data, the new position and
    whether `block` was used."""
    out, used = bytearray(), False
    while data:
        take = data[:ICY_METAINT - position]
        out += take
        position += len(take)
        data = data[len(take):]
        if position == ICY_METAINT:
            out += block
            block, used, position = b"\0", True, 0
    return bytes(out), position, used


def m3u(location: str, title: str, artist: str, album: str) -> bytes:
    """A playlist with just the stream, carrying what LMS shows: title, artist and album."""
    def field(text: str) -> str:
        return " ".join(re.sub(r"[<>]", " ", text).split())
    return (f"#EXTM3U\n#EXTINF:-1,<{field(artist)}> - <{field(album)}> - <{field(title)}>\n"
            f"{location}\n").encode("utf-8")


def left_by_others(url: str, mode: str, power: bool, own_url: str) -> bool:
    """The player no longer plays our stream: someone chose something else, stopped, paused or switched it off."""
    return url != own_url or mode != "play" or not power


@dataclass
class Snapshot:
    """What PipeWire reports about our device and the default output."""
    node_id: int | None = None
    volumes: list | None = None
    mute: bool = False
    configured: str | None = None          # default.configured.audio.sink: the user's choice (may be absent)
    metadata_seen: bool = False


def apply_dump(snapshot: Snapshot, objects: list, name: str) -> tuple[bool, bool]:
    """Fold one `pw-dump` array into the snapshot. Returns (node removed, default output changed)."""
    removed = default_changed = False
    for entry in objects:
        if not isinstance(entry, dict):
            continue
        info = entry.get("info")
        kind = entry.get("type", "")
        if kind.endswith(":Metadata"):                    # metadata objects carry "info": null
            if (entry.get("props") or {}).get("metadata.name") != "default":
                continue
            # the first dump lists every key, later ones only the changed keys (a removed key has no value)
            configured, present = snapshot.configured, not snapshot.metadata_seen
            for item in entry.get("metadata") or []:
                if item.get("subject") == 0 and item.get("key") == CONFIGURED_SINK:
                    value = item.get("value")
                    configured, present = (value.get("name") if isinstance(value, dict) else None), True
            if not present:
                continue
            if not snapshot.metadata_seen or configured != snapshot.configured:
                default_changed = snapshot.metadata_seen
                snapshot.configured = configured
                snapshot.metadata_seen = True
            continue
        if info is None:                                  # removed objects come as {"id": …, "info": null}
            if entry.get("id") == snapshot.node_id and snapshot.node_id is not None:
                snapshot.node_id = None
                removed = True
            continue
        if kind.endswith(":Node") and (info.get("props") or {}).get("node.name") == name:
            snapshot.node_id = entry.get("id")
            for props in (info.get("params") or {}).get("Props") or []:
                # empty while the device is still being set up: that is not a volume
                if isinstance(props, dict) and props.get("channelVolumes"):
                    snapshot.volumes = list(props["channelVolumes"])
                    snapshot.mute = bool(props.get("mute"))
    return removed, default_changed


# --- processes --------------------------------------------------------------------------------------------------------
def _spawn(command: list[str], stdin: bool = False) -> subprocess.Popen:
    """Start a helper that dies with lms-kontrol even if lms-kontrol crashes (setpriv --pdeathsig, util-linux)."""
    if shutil.which("setpriv"):
        command = ["setpriv", "--pdeathsig", "TERM", "--", *command]
    process = subprocess.Popen(command, stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True)
    os.set_blocking(process.stdout.fileno(), False)
    if stdin:
        os.set_blocking(process.stdin.fileno(), False)
    return process


def _end(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _run(command: list[str]) -> None:
    try:
        subprocess.run(command, capture_output=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("%s failed: %s", command[0], error)


def forget_leftover_default() -> None:
    """After a crash with the speaker on, PipeWire still names our vanished device as the chosen output; forget
    it, so WirePlumber goes back to its list of earlier choices. Only for the one running instance."""
    if not shutil.which("pw-metadata"):
        return
    try:
        output = subprocess.run(["pw-metadata", "0", CONFIGURED_SINK], capture_output=True, text=True, timeout=5,
                                check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return
    name = configured_sink(output)
    if name and name.startswith("lms_kontrol."):
        log.info("Speaker: forgetting %s as default output, left over from an earlier run", name)
        _run(["pw-metadata", "-d", "0", CONFIGURED_SINK])


class _Reader(QObject):
    """Reads a helper's stdout without blocking (QSocketNotifier on the pipe)."""

    def __init__(self, process: subprocess.Popen, on_data, on_end, parent=None):
        super().__init__(parent)
        self.process = process
        self._on_data, self._on_end = on_data, on_end
        self._notifier = QSocketNotifier(process.stdout.fileno(), QSocketNotifier.Type.Read, self)
        self._notifier.activated.connect(self._read)

    def _read(self) -> None:
        try:
            data = os.read(self.process.stdout.fileno(), 65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if data:
            self._on_data(data)
        else:
            self.close()
            self._on_end()

    def close(self) -> None:
        self._notifier.setEnabled(False)


class _Client(QObject):
    """One HTTP connection: the request, then MP3 from its own ffmpeg (each client gets a stream from its start)."""

    def __init__(self, server: "Speaker", socket_):
        super().__init__(server)
        self.server = server
        self.socket = socket_
        self.request = b""
        self.encoder: subprocess.Popen | None = None
        self.reader: _Reader | None = None
        self.icy = False                       # the client asked for metadata (Icy-MetaData: 1)
        self.icy_position = 0
        self.icy_sent = ""                     # the title last sent
        self.peer = socket_.peerAddress().toString()
        self._closed = False
        socket_.setParent(self)
        socket_.readyRead.connect(self._on_request)
        socket_.disconnected.connect(self.close)

    def _on_request(self) -> None:
        if self.encoder:
            self.socket.readAll()
            return
        self.request += bytes(self.socket.readAll())
        path = request_path(self.request)
        if path is None and len(self.request) < 8192:
            return
        if path == self.server.playlist_path:
            body = m3u(self.server.url, self.server.title, ARTIST, ALBUM)
            self.socket.write(b"HTTP/1.0 200 OK\r\nContent-Type: audio/x-mpegurl\r\nContent-Length: %d\r\n"
                              b"Connection: close\r\n\r\n" % len(body) + body)
            self.socket.disconnectFromHost()
            return
        if path == self.server.artwork_path:
            picture = self.server.artwork()
            self.socket.write(b"HTTP/1.0 200 OK\r\nContent-Type: image/png\r\nContent-Length: %d\r\n"
                              b"Connection: close\r\n\r\n" % len(picture) + picture)
            self.socket.disconnectFromHost()
            return
        if path != self.server.path:
            log.info("Speaker: refused %s from %s", (path or "?")[:40], self.peer)
            self.socket.write(b"HTTP/1.0 404 Not Found\r\nConnection: close\r\n\r\n")
            self.socket.disconnectFromHost()
            return
        self.icy = request_header(self.request, "Icy-MetaData") == "1"
        log.info("Speaker: stream to %s%s", self.peer, " with metadata" if self.icy else "")
        metaint = f"icy-metaint: {ICY_METAINT}\r\n" if self.icy else ""
        self.socket.write(HTTP_HEADER.format(name=self.server.title, metaint=metaint).encode("utf-8", "replace"))
        try:
            self.encoder = _spawn(["ffmpeg", *FFMPEG_ENCODE], stdin=True)
        except OSError as error:
            log.warning("Speaker: ffmpeg did not start: %s", error)
            self.close()
            return
        self.reader = _Reader(self.encoder, self._on_mp3, self.close, self)
        self.server.client_streaming(self)

    def feed(self, pcm: bytes) -> None:
        if not self.encoder:
            return
        try:
            os.write(self.encoder.stdin.fileno(), pcm)
        except BlockingIOError:
            pass                                          # encoder behind: drop this bit rather than wait
        except OSError:
            self.close()

    def _on_mp3(self, data: bytes) -> None:
        if self.icy:
            title = self.server.title
            block = icy_block(title, self.server.artwork_url) if title != self.icy_sent else b"\0"
            data, self.icy_position, used = with_metadata(data, self.icy_position, block)
            if used:
                self.icy_sent = title
        self.socket.write(data)
        if self.socket.bytesToWrite() > MAX_UNSENT:
            log.info("Speaker: %s falls behind, dropped", self.peer)
            self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.reader:
            self.reader.close()
        _end(self.encoder)
        self.encoder = None
        if self.socket.state() != QAbstractSocket.SocketState.UnconnectedState:
            self.socket.disconnectFromHost()
        self.server.client_gone(self)


# --- the switch -------------------------------------------------------------------------------------------------------
class Speaker(QObject):
    """On/off of "this computer's sound on the player". All PipeWire work goes through its command line tools."""

    changed = pyqtSignal()
    notice = pyqtSignal(str)

    OFF, STARTING, ON, STOPPING = "off", "starting", "on", "stopping"

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.state = self.OFF
        self.player_id = ""
        self.player_name = ""
        self.address: str | None = None
        self.url = ""
        self.path = ""
        self.artwork_path = ""
        self.artwork_url = ""
        self.playlist_path = ""
        self.playlist_url = ""
        self._artwork: bytes | None = None
        self.title = ""
        self.port = 0
        self._name = ""
        self._server: QTcpServer | None = None
        self._clients: list[_Client] = []
        self._record: subprocess.Popen | None = None
        self._record_reader: _Reader | None = None
        self._monitor: subprocess.Popen | None = None
        self._monitor_reader: _Reader | None = None
        self._json = JsonStream()
        self._pw = Snapshot()
        self._captured = bytearray()
        self._clock_start = 0.0
        self._frames_sent = 0
        self._playing_seen = False
        self._preview_sent = False
        self._was_power = True
        self._previous_default: str | None = None
        self._our_default_set = False
        self._ready = False
        self._slider_live = False          # PipeWire has confirmed our start value: the slider now moves the player
        self._target: tuple[int, bool] | None = None
        self._last_set = 0.0
        self._after_stop = []
        self._leftover_checked = False
        self._clock = QTimer(self, interval=TICK_MS, timeout=self._tick)
        self._clock.setTimerType(Qt.TimerType.PreciseTimer)
        self._connect_timer = QTimer(self, singleShot=True, interval=CONNECT_TIMEOUT_MS, timeout=self._not_fetched)
        self._node_timer = QTimer(self, singleShot=True, interval=5000, timeout=self._no_device)
        app.player.changed.connect(self._on_player)
        bus = QDBusConnection.systemBus()
        if bus.isConnected():
            bus.connect("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager",
                        "PrepareForSleep", self._on_sleep)

    # --- availability ------------------------------------------------------------------------------------------------
    def unavailable(self) -> str:
        """Why it cannot be switched on; '' if it can."""
        missing = missing_tools()
        if missing:
            return tr("missing programs: {names}", names=", ".join(missing))
        if not ffmpeg_has_mp3():
            return tr("ffmpeg cannot encode MP3")
        if not self.app.config.player_id:
            return tr("no player chosen")
        return ""

    @property
    def active(self) -> bool:
        return self.state in (self.STARTING, self.ON)

    # --- switching ---------------------------------------------------------------------------------------------------
    def toggle(self) -> None:
        if self.active:
            self.stop()
        else:
            self.start()

    def start(self) -> None:
        if self.state != self.OFF:
            return
        reason = self.unavailable()
        if reason:
            self.notice.emit(tr("Not available: {reason}", reason=reason))
            return
        cfg = self.app.config
        self.address = local_address(cfg.host, cfg.port)
        if not self.address:
            self.notice.emit(tr("Not available: {reason}", reason=tr("the server cannot be reached")))
            return
        self.player_id, self.player_name = cfg.player_id, cfg.player_name or cfg.player_id
        self._name = node_name(self.player_id)
        self.title = tr("Sound of {host}", host=socket.gethostname())
        self._server = QTcpServer(self)
        self._server.newConnection.connect(self._on_connection)
        for port in range(cfg.speaker_port, cfg.speaker_port + PORT_TRIES):
            if self._server.listen(QHostAddress(self.address), port):
                self.port = port
                break
        else:
            self._server = None
            self.notice.emit(tr("Not available: {reason}",
                                reason=tr("no free port from {port}", port=cfg.speaker_port)))
            return
        token = secrets.token_hex(8)
        self.path = f"/lms-kontrol/{token}.mp3"
        self.url = stream_url(self.address, self.port, token)
        self.artwork_path = self.path[:-4] + ".png"
        self.artwork_url = self.url[:-4] + ".png"
        self.playlist_path = self.path[:-4] + ".m3u"
        self.playlist_url = self.url[:-4] + ".m3u"
        self._pw = Snapshot()
        self._json = JsonStream()
        self._captured.clear()
        self._playing_seen = self._our_default_set = self._ready = self._preview_sent = False
        self._slider_live, self._target = False, None
        self._was_power = self.app.player.power
        self.state = self.STARTING
        self.changed.emit()
        log.info("Speaker: starting for %s on port %s", self.player_name, self.port)
        description = f"LMS: {self.player_name}".replace('"', "'")
        try:
            # state.restore-props=false: WirePlumber would otherwise remember the volume in its state file
            self._record = _spawn(["pw-record", "--raw", "--rate", str(RATE), "--channels", str(CHANNELS), "--format",
                                   "f32", "--latency", f"{TICK_MS}ms", "-P",
                                   f'{{ media.class=Audio/Sink node.name={self._name} node.description="{description}" '
                                   f'media.role=LmsKontrol state.restore-props=false }}', "-"])
            self._monitor = _spawn(["pw-dump", "--monitor", "--no-colors"])
        except OSError as error:
            log.warning("Speaker: PipeWire tools did not start: %s", error)
            self._fail(tr("The sound device could not be created"))
            return
        self._record_reader = _Reader(self._record, self._on_pcm, self._on_record_end, self)
        self._monitor_reader = _Reader(self._monitor, self._on_dump, lambda: None, self)
        self._node_timer.start()

    def stop(self, done=None) -> None:
        """Switched off here: the previous output again, the player gets its queue back and is switched off again
        if it was off. done() runs when the player has been told (or at once if it is off already)."""
        if done:
            self._after_stop.append(done)
        if self.state in (self.OFF, self.STOPPING):
            if self.state == self.OFF:
                self._run_after_stop()
            return
        log.info("Speaker: switched off")
        self.state = self.STOPPING
        self._restore_default()
        # the stream stays until the player has its queue back: a player whose stream breaks off first keeps LMS
        # busy, and its answer could come too late when lms-kontrol quits
        if self._preview_sent:
            self._release_player(self._finished)
        else:
            self._finished()

    def _finished(self) -> None:
        self._teardown()
        self.state = self.OFF
        self.changed.emit()
        self.app.player.refresh()
        self._run_after_stop()

    def _run_after_stop(self) -> None:
        callbacks, self._after_stop = self._after_stop, []
        for callback in callbacks:
            callback()

    def _leave(self, message: str, pause_others: bool = False) -> None:
        """Ended from outside (someone at the player, another output, an error): the sound comes back here, the
        player is left as it is."""
        if self.state not in (self.STARTING, self.ON):
            return
        log.info("Speaker: ended – %s", message)
        if pause_others and self.app.activity:
            self.app.activity.pause_others()
        self.state = self.STOPPING
        self._restore_default()
        self._teardown()
        self.state = self.OFF
        self.changed.emit()
        self.notice.emit(message)

    def _fail(self, message: str) -> None:
        """Could not be switched on: give the player back what it had, if it was told already."""
        told = self._preview_sent
        self._leave(message)
        if told:
            self._release_player()

    def _teardown(self) -> None:
        self._clock.stop()
        self._connect_timer.stop()
        self._node_timer.stop()
        for client in list(self._clients):
            client.close()
        self._clients.clear()
        if self._server:
            self._server.close()
            self._server.deleteLater()
            self._server = None
        for reader in (self._record_reader, self._monitor_reader):
            if reader:
                reader.close()
        _end(self._record)
        _end(self._monitor)
        self._record = self._monitor = None
        self._record_reader = self._monitor_reader = None
        self._captured.clear()

    # --- default output ----------------------------------------------------------------------------------------------
    def _make_default(self) -> None:
        self._previous_default = self._pw.configured
        self._our_default_set = True
        _run(["pw-metadata", "0", CONFIGURED_SINK, json.dumps({"name": self._name}),
              "Spa:String:JSON"])

    def _restore_default(self) -> None:
        """Back to what the user had chosen before (even a Bluetooth device that is away right now)."""
        if not self._our_default_set:
            return
        self._our_default_set = False
        if self._pw.configured not in (None, self._name, self._previous_default):
            return                                  # the user has chosen another output meanwhile
        if self._previous_default:
            _run(["pw-metadata", "0", CONFIGURED_SINK, json.dumps({"name": self._previous_default}),
                  "Spa:String:JSON"])
        else:
            _run(["pw-metadata", "-d", "0", CONFIGURED_SINK])

    # --- PipeWire events ---------------------------------------------------------------------------------------------
    def _on_dump(self, data: bytes) -> None:
        for objects in self._json.feed(data.decode("utf-8", "replace")):
            if not isinstance(objects, list):
                continue
            had_node = self._pw.node_id is not None
            removed, default_changed = apply_dump(self._pw, objects, self._name)
            if self.state not in (self.STARTING, self.ON):
                return
            if removed:
                self._fail(tr("The sound device could not be created"))
                return
            if not had_node and self._pw.node_id is not None and self._pw.metadata_seen:
                self._device_ready()
            elif default_changed and self._our_default_set and self._pw.configured != self._name:
                told = self._preview_sent
                self._leave(tr("Another output was chosen; {player} is free again", player=self.player_name))
                if told:
                    self._release_player()
                return
            if self._ready and self._pw.volumes:
                self._slider_report()

    def _device_ready(self) -> None:
        self._node_timer.stop()
        player = self.app.player
        # the slider starts at the player's volume, so nothing gets louder by switching on
        self._ready = True
        self._set_slider(player.volume, player.muted)
        self._make_default()
        self._clock_start, self._frames_sent = time.monotonic(), 0
        self._clock.start()
        self._preview_sent = True
        self.app.rpc.request(self.player_id, ["playlist", "preview", f"url:{self.playlist_url}", f"title:{self.title}"],
                             lambda _r: self.app.player.refresh(),
                             lambda _e: self._fail(tr("Not available: {reason}",
                                                      reason=tr("the server cannot be reached"))))
        self._connect_timer.start()

    def _no_device(self) -> None:
        if self.state == self.STARTING and not self._ready:
            self._fail(tr("The sound device could not be created"))

    def _on_record_end(self) -> None:
        if self.state in (self.STARTING, self.ON):
            self._fail(tr("The sound device could not be created"))

    def _set_slider(self, percent: int, mute: bool) -> None:
        """Move the device's slider (the player's volume changed). Until PipeWire reports the value back, the slider
        is not taken as the user's: a new device resets its volume once its format is settled."""
        self._target = (percent, mute)
        self._slider_live = False                      # older reports may still be on their way
        if self._pw.node_id is None:
            return
        self._last_set = time.monotonic()
        volumes = ", ".join(f"{linear_of(percent):.6f}" for _ in range(CHANNELS))
        _run(["pw-cli", "set-param", str(self._pw.node_id), "Props",
              f"{{ channelVolumes: [ {volumes} ], mute: {'true' if mute else 'false'} }}"])

    def _slider_report(self) -> None:
        """PipeWire reported the device's volume: confirmation of ours, or the user moved the slider (Plasma, keys,
        a wheel) – then it is the player's volume."""
        reported = (percent_of(self._pw.volumes), self._pw.mute)
        if self._target is None or reported == self._target:
            self._slider_live = self._target is not None
            return
        if not self._slider_live:
            if time.monotonic() - self._last_set > 0.3:
                self._set_slider(*self._target)
            return
        log.debug("Speaker: slider %s %% %s (was %s)", reported[0], "muted" if reported[1] else "", self._target)
        self._target = reported
        player = self.app.player
        if reported[0] != player.volume:
            player.set_volume(reported[0])
        if reported[1] != player.muted:
            player.set_muted(reported[1])

    # --- the player ---------------------------------------------------------------------------------------------------
    def _on_player(self) -> None:
        player = self.app.player
        if not self._leftover_checked and player.status and self.state == self.OFF:
            self._leftover_checked = True
            address = local_address(self.app.config.host, self.app.config.port)
            if is_own_stream(player.url, address):
                log.info("Speaker: the player still plays a stream of an earlier run; giving it its queue back")
                self.app.rpc.request(player.player_id, ["playlist", "preview", "cmd:stop"])
        if self.state not in (self.STARTING, self.ON) or player.player_id != self.player_id:
            return
        playing = player.url == self.url and player.mode == "play"
        if not self._playing_seen:
            if playing:
                self._playing_seen = True
                self._connect_timer.stop()
                self.state = self.ON
                self.changed.emit()
            return
        if left_by_others(player.url, player.mode, player.power, self.url):
            self._leave(tr("{player} is being used there; the sound stays on this computer",
                           player=self.player_name), pause_others=True)
            return
        if self._ready and (player.volume, player.muted) != self._target:
            self._set_slider(player.volume, player.muted)

    def _release_player(self, done=None) -> None:
        """The player gets its queue back ("preview cmd:stop") and is switched off again if it was off."""
        self._preview_sent = False
        player_id, was_power = self.player_id, self._was_power
        finish = done or (lambda: None)

        def restored(_result=None):
            if was_power:
                finish()
            else:
                self.app.rpc.request(player_id, ["power", "0"], lambda _r: finish(), lambda _e: finish())
        self.app.rpc.request(player_id, ["playlist", "preview", "cmd:stop"], restored, lambda _e: finish())

    def _not_fetched(self) -> None:
        if self.state == self.STARTING:
            self._fail(tr("{player} did not fetch the sound – network or firewall?", player=self.player_name))

    @pyqtSlot(QDBusMessage)
    def _on_sleep(self, message: QDBusMessage) -> None:
        arguments = message.arguments()
        if arguments and arguments[0] and self.active:
            log.info("Speaker: the computer goes to sleep")
            self.stop()

    # --- sound --------------------------------------------------------------------------------------------------------
    def _on_pcm(self, data: bytes) -> None:
        self._captured.extend(data)
        if len(self._captured) > MAX_BACKLOG:
            del self._captured[:len(self._captured) - MAX_BACKLOG]

    def _tick(self) -> None:
        """A steady stream at real time: what was captured, silence where nothing plays (PipeWire then sends
        nothing at all), so the player never runs dry."""
        due = int((time.monotonic() - self._clock_start) * RATE)
        frames = due - self._frames_sent
        if frames <= 0:
            return
        self._frames_sent = due
        size = frames * FRAME
        take = bytes(self._captured[:size])
        del self._captured[:size]
        pcm = undo_gain(take, 0.0 if self._pw.mute else linear_mean(self._pw.volumes))
        pcm += bytes(size - len(pcm))
        for client in self._clients:
            client.feed(pcm)

    def artwork(self) -> bytes:
        """lms-kontrol's symbol as PNG: the cover LMS shows for this stream."""
        if self._artwork is None:
            from PyQt6.QtCore import QBuffer, QIODevice
            from .ui.icons import app_symbol
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            app_symbol(ARTWORK_SIZE).save(buffer, "PNG")
            self._artwork = bytes(buffer.data())
        return self._artwork

    # --- HTTP --------------------------------------------------------------------------------------------------------
    def _on_connection(self) -> None:
        while self._server and self._server.hasPendingConnections():
            _Client(self, self._server.nextPendingConnection())

    def client_streaming(self, client: _Client) -> None:
        self._clients.append(client)

    def client_gone(self, client: _Client) -> None:
        if client in self._clients:
            self._clients.remove(client)
        client.deleteLater()
