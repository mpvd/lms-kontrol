# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Talking to LMS with Qt: JSON-RPC requests, the CLI event stream, server discovery and artwork."""

from __future__ import annotations

import base64
import json
import logging
import time
from collections import OrderedDict
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtNetwork import (QAbstractSocket, QHostAddress, QNetworkAccessManager, QNetworkReply,
                             QNetworkRequest, QTcpSocket, QUdpSocket)

from . import protocol

log = logging.getLogger(__name__)


class Rpc(QObject):
    """Asynchronous JSON-RPC (`/jsonrpc.js`). Every request has a timeout; callbacks never raise into Qt."""

    online_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._nam = QNetworkAccessManager(self)
        self.base_url = ""
        self._auth: bytes | None = None
        self.online: bool | None = None

    def configure(self, base_url: str, user: str = "", password: str | None = None) -> None:
        self.base_url = base_url
        self._auth = (b"Basic " + base64.b64encode(f"{user}:{password}".encode())) if user and password else None

    def _set_online(self, online: bool) -> None:
        if online != self.online:
            self.online = online
            log.info("Server %s", "reachable" if online else "unreachable")
            self.online_changed.emit(online)

    def request(self, player: str | None, command: list, callback=None, errback=None, timeout_ms: int = 10000):
        if not self.base_url:
            if errback:
                errback("no server")
            return
        request = QNetworkRequest(QUrl(self.base_url + "/jsonrpc.js"))
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setTransferTimeout(timeout_ms)
        if self._auth:
            request.setRawHeader(b"Authorization", self._auth)
        body = json.dumps({"id": 1, "method": "slim.request", "params": [player or "", command]})
        reply = self._nam.post(request, body.encode())
        reply.finished.connect(lambda: self._finished(reply, command, callback, errback))

    def _finished(self, reply: QNetworkReply, command, callback, errback) -> None:
        reply.deleteLater()
        error = reply.error()
        if error != QNetworkReply.NetworkError.NoError:
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            message = f"HTTP {status}" if status else reply.errorString()
            if not status:
                self._set_online(False)
            log.debug("Request %s failed: %s", command[:3], message)
            if errback:
                self._safe(errback, message)
            return
        self._set_online(True)
        try:
            result = json.loads(bytes(reply.readAll()).decode("utf-8", "replace")).get("result") or {}
        except (ValueError, AttributeError) as problem:
            log.warning("Invalid reply to %s: %s", command[:3], problem)
            if errback:
                self._safe(errback, "invalid reply")
            return
        if callback:
            self._safe(callback, result)

    @staticmethod
    def _safe(function, argument) -> None:
        try:
            function(argument)
        except Exception:                       # a bug in one view must not take the whole program down
            log.exception("Error while handling a server reply")

    def url(self, path: str | None) -> str | None:
        if not path:
            return None
        return path if path.startswith(("http://", "https://")) else self.base_url + path


class Events(QObject):
    """The CLI on port 9090 pushes changes ("subscribe"), so the program does not have to poll.

    Reconnects with a growing pause, and pings the server so a silently dead connection is noticed.
    """

    notified = pyqtSignal(str, list)              # player id ("" for server events), words
    connected_changed = pyqtSignal(bool)

    SUBSCRIBE = "playlist,mixer,pause,play,stop,client,power,favorites,sync,time"
    DELAYS = (1, 2, 5, 10, 20, 30)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._socket = QTcpSocket(self)
        self._socket.connected.connect(self._on_connected)
        self._socket.readyRead.connect(self._on_ready_read)
        self._socket.disconnected.connect(self._on_lost)
        self._socket.errorOccurred.connect(self._on_error)
        self._buffer = b""
        self._host = ""
        self._port = 0
        self._login: tuple[str, str] | None = None
        self._attempt = 0
        self._last_rx = 0.0
        self.connected = False
        self._retry = QTimer(self, singleShot=True, timeout=self._connect)
        self._ping = QTimer(self, interval=30000, timeout=self._on_ping)

    def start(self, host: str, port: int, user: str = "", password: str | None = None) -> None:
        self._host, self._port = host, port
        self._login = (user, password) if user and password else None
        self._attempt = 0
        self._socket.abort()
        self._connect()

    def stop(self) -> None:
        self._retry.stop()
        self._ping.stop()
        self._socket.abort()

    def _connect(self) -> None:
        if not self._host:
            return
        self._buffer = b""
        self._socket.abort()
        self._socket.connectToHost(self._host, self._port)
        QTimer.singleShot(8000, self._check_connect_timeout)

    def _check_connect_timeout(self) -> None:
        if self._socket.state() in (QAbstractSocket.SocketState.ConnectingState,
                                    QAbstractSocket.SocketState.HostLookupState):
            log.debug("CLI connect timed out")
            self._socket.abort()
            self._schedule_retry()

    def _on_connected(self) -> None:
        self._attempt = 0
        self._last_rx = time.monotonic()
        if self._login:
            user, password = self._login
            self._send(f"login {protocol.cli_quote(user)} {protocol.cli_quote(password)}")
        self._send(f"subscribe {self.SUBSCRIBE}")
        self._ping.start()
        self._set_connected(True)

    def _send(self, line: str) -> None:
        self._socket.write((line + "\n").encode("utf-8"))

    def _on_ready_read(self) -> None:
        self._last_rx = time.monotonic()
        self._buffer += bytes(self._socket.readAll())
        if len(self._buffer) > 1_000_000:       # protect against garbage
            self._buffer = b""
            return
        *lines, self._buffer = self._buffer.split(b"\n")
        for raw in lines:
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            player, words = protocol.parse_cli_line(line)
            if words and words[0] in ("subscribe", "version", "login"):
                continue
            self.notified.emit(player, words)

    def _on_ping(self) -> None:
        if time.monotonic() - self._last_rx > 75:
            log.info("CLI connection silent, reconnecting")
            self._socket.abort()
            self._on_lost()
            return
        self._send("version ?")

    def _on_error(self, _error) -> None:
        if self._socket.state() == QAbstractSocket.SocketState.UnconnectedState:
            self._on_lost()

    def _on_lost(self) -> None:
        self._ping.stop()
        self._set_connected(False)
        self._schedule_retry()

    def _schedule_retry(self) -> None:
        if self._retry.isActive() or not self._host:
            return
        delay = self.DELAYS[min(self._attempt, len(self.DELAYS) - 1)]
        self._attempt += 1
        self._retry.start(delay * 1000)

    def _set_connected(self, connected: bool) -> None:
        if connected != self.connected:
            self.connected = connected
            log.info("CLI %s", "connected" if connected else "disconnected")
            self.connected_changed.emit(connected)


@dataclass
class Server:
    host: str
    name: str
    port: int
    version: str = ""

    def label(self) -> str:
        return f"{self.name} ({self.host})" if self.name else self.host


class Discovery(QObject):
    """Find servers with the UDP broadcast that Squeezebox players use. Only works in the server's own subnet."""

    found = pyqtSignal(object)
    finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._socket: QUdpSocket | None = None
        self._seen: set[str] = set()

    def start(self, timeout_ms: int = 2500) -> None:
        self.stop()
        self._seen.clear()
        self._socket = QUdpSocket(self)
        if not self._socket.bind(QHostAddress(QHostAddress.SpecialAddress.AnyIPv4), 0):
            log.warning("Discovery: cannot open a UDP socket")
            self.finished.emit()
            return
        self._socket.readyRead.connect(self._read)
        self._send()
        QTimer.singleShot(700, self._send)      # a second try in case the first packet got lost
        QTimer.singleShot(timeout_ms, self._done)

    def _send(self) -> None:
        if self._socket:
            self._socket.writeDatagram(protocol.DISCOVERY_REQUEST, QHostAddress(QHostAddress.SpecialAddress.Broadcast),
                                       protocol.DISCOVERY_PORT)

    def _read(self) -> None:
        while self._socket and self._socket.hasPendingDatagrams():
            datagram = self._socket.receiveDatagram()
            reply = protocol.parse_discovery_reply(bytes(datagram.data()))
            if reply is None:
                continue
            host = datagram.senderAddress().toString().removeprefix("::ffff:")
            if host in self._seen:
                continue
            self._seen.add(host)
            try:
                port = int(reply.get("JSON") or 9000)
            except ValueError:
                port = 9000
            self.found.emit(Server(host, reply.get("NAME", ""), port, reply.get("VERS", "")))

    def _done(self) -> None:
        self.stop()
        self.finished.emit()

    def stop(self) -> None:
        if self._socket:
            self._socket.close()
            self._socket.deleteLater()
            self._socket = None


class Artwork(QObject):
    """Loads covers and station logos once and keeps the recent ones in memory."""

    def __init__(self, rpc: Rpc, parent=None, limit: int = 600):
        super().__init__(parent)
        self._rpc = rpc
        self._nam = QNetworkAccessManager(self)
        self._cache: OrderedDict[str, QPixmap] = OrderedDict()
        self._waiting: dict[str, list] = {}
        self._limit = limit

    def get(self, path: str | None, callback) -> None:
        """Calls callback(QPixmap) when the picture is there (at once if it is cached). Nothing on failure."""
        url = self._rpc.url(path)
        if not url:
            return
        if url in self._cache:
            self._cache.move_to_end(url)
            callback(self._cache[url])
            return
        if url in self._waiting:
            self._waiting[url].append(callback)
            return
        self._waiting[url] = [callback]
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(15000)
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        reply = self._nam.get(request)
        reply.finished.connect(lambda: self._finished(url, reply))

    def _finished(self, url: str, reply: QNetworkReply) -> None:
        reply.deleteLater()
        callbacks = self._waiting.pop(url, [])
        if reply.error() != QNetworkReply.NetworkError.NoError:
            return
        pixmap = QPixmap()
        if not pixmap.loadFromData(bytes(reply.readAll())):
            return
        self._cache[url] = pixmap
        while len(self._cache) > self._limit:
            self._cache.popitem(last=False)
        for callback in callbacks:
            try:
                callback(pixmap)
            except RuntimeError:                # the widget is gone already
                pass
