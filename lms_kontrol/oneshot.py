# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Commands when the program is not running: talk to the server directly (no Qt event loop)."""

from __future__ import annotations

import base64
import json
import sys
import urllib.error
import urllib.request

from . import config as config_module
from . import protocol


class Server:
    def __init__(self, cfg: config_module.Config):
        self.cfg = cfg
        password = config_module.password(cfg)
        self.auth = ("Basic " + base64.b64encode(f"{cfg.user}:{password}".encode()).decode()) \
            if cfg.user and password else None

    def __call__(self, player: str, command: list) -> dict:
        request = urllib.request.Request(
            self.cfg.base_url + "/jsonrpc.js",
            data=json.dumps({"id": 1, "method": "slim.request", "params": [player, command]}).encode(),
            headers={"Content-Type": "application/json", **({"Authorization": self.auth} if self.auth else {})},
        )
        with urllib.request.urlopen(request, timeout=8) as reply:
            return json.load(reply).get("result") or {}


def run(cfg: config_module.Config, words: list[str]) -> int:
    if not cfg.configured:
        print("Not set up yet: start lms-kontrol once without a command.", file=sys.stderr)
        return 1
    server = Server(cfg)
    pid = cfg.player_id
    command, rest = words[0], words[1:]
    try:
        status = server(pid, ["status", "-", 1, "tags:alKNux"])
        track = (status.get("playlist_loop") or [{}])[0]
        if command == "toggle":
            server(pid, ["pause", "1"] if status.get("mode") == "play" else ["play"])
        elif command == "play":
            server(pid, ["play"])
        elif command == "pause":
            server(pid, ["pause", "1"])
        elif command == "stop":
            server(pid, ["stop"])
        elif command in ("next", "prev"):
            favorites = server("", ["favorites", "items", 0, 1000, "want_url:1"]).get("loop_loop") or []
            remote = bool(int(status.get("remote", 0) or 0))
            target = protocol.skip_target(favorites, track.get("url"),
                                          track.get("remote_title") or status.get("current_title"), remote,
                                          int(status.get("playlist_tracks", 0) or 0),
                                          1 if command == "next" else -1)
            if target and target[0] == "favorite":
                server(pid, ["favorites", "playlist", "play", f"item_id:{favorites[target[1]]['id']}"])
            elif target:
                server(pid, ["playlist", "index", f"{target[1]:+d}"])
        elif command == "vol":
            if not rest:
                print(abs(int(float(status.get("mixer volume", 0)))))
            else:
                int(rest[0])                    # validate
                server(pid, ["mixer", "volume", rest[0]])
        elif command == "status":
            title = track.get("title") or ""
            station = track.get("remote_title") or ""
            print(" – ".join(p for p in (status.get("mode", ""), title, station,
                                         f"{abs(int(float(status.get('mixer volume', 0))))} %") if p))
        else:
            return 1
    except ValueError:
        print(f"Invalid value: {' '.join(rest)}", file=sys.stderr)
        return 2
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as error:
        print(f"Cannot reach the server: {error}", file=sys.stderr)
        return 1
    return 0
