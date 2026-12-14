# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure helpers for the LMS protocols (no Qt): discovery replies, CLI lines, menu actions, artwork, smart skip.

The menu part implements the generic "Jive" menu format that LMS sends to Squeezebox Touch, Squeezer and others:
every plugin (My Stations, TuneIn, YouTube, the library …) describes its own menus, so a client needs no
plugin-specific code.
"""

from __future__ import annotations

import re
from urllib.parse import quote, unquote

# --- discovery (UDP port 3483) ----------------------------------------------------------------------------------

DISCOVERY_PORT = 3483
DISCOVERY_REQUEST = b"eIPAD\0NAME\0JSON\0VERS\0UUID\0"


def parse_discovery_reply(data: bytes) -> dict | None:
    """Decode a reply like b'ENAME\\x05MyLMSJSON\\x049000'. Returns None for anything else."""
    if not data or data[:1] != b"E":
        return None
    fields = {}
    i = 1
    while i + 5 <= len(data):
        tag = data[i:i + 4].decode("ascii", "replace")
        length = data[i + 4]
        value = data[i + 5:i + 5 + length]
        if len(value) < length:
            break
        fields[tag] = value.decode("utf-8", "replace")
        i += 5 + length
    return fields


# --- CLI (TCP port 9090) ----------------------------------------------------------------------------------------

_MAC = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$", re.IGNORECASE)


def parse_cli_line(line: str) -> tuple[str, list[str]]:
    """Split a CLI notification into (player id or "", words). Words are URL-decoded."""
    words = [unquote(word) for word in line.strip().split(" ") if word != ""]
    if words and (_MAC.match(words[0]) or re.match(r"^\d{1,3}(\.\d{1,3}){3}$", words[0])):
        return words[0], words[1:]
    return "", words


def cli_quote(word: str) -> str:
    return quote(str(word), safe="")


# --- menus -------------------------------------------------------------------------------------------------------

INPUT_TOKENS = ("__TAGGEDINPUT__", "__INPUT__")
# nextWindow values after which an action is a command, not a list to show
COMMAND_WINDOWS = {"nowPlaying", "playlist", "parent", "grandparent", "refresh", "refreshOrigin", "home",
                   "parentNoRefresh", "myMusic"}


def resolve_action(item: dict, base: dict | None, name: str) -> dict | None:
    """Find action `name` of a menu item: its own, or the list's base action filled with the item's parameters."""
    own = (item.get("actions") or {}).get(name)
    if own is not None:
        if not isinstance(own, dict):           # e.g. "__disabled__"
            return None
        action = own
        params = dict(own.get("params") or {})
    else:
        action = ((base or {}).get("actions") or {}).get(name)
        if not isinstance(action, dict):
            return None
        params = dict(action.get("params") or {})
        items_params = action.get("itemsParams")
        if items_params:
            extra = item.get(items_params)
            if not isinstance(extra, dict):     # like Jive: without the item's parameters there is no action
                return None
            params.update(extra)
    if not action.get("cmd"):
        return None
    return {
        "cmd": [str(part) for part in action["cmd"]],
        "params": params,
        "nextWindow": item.get("nextWindow") or action.get("nextWindow"),
        "context": bool((action.get("window") or {}).get("isContextMenu")),
    }


def click_action(item: dict, base: dict | None) -> dict | None:
    """What a click on the item does."""
    go_action = item.get("goAction")
    if go_action:
        action = resolve_action(item, base, go_action)
        if action:
            return action
    for name in ("go", "do"):
        action = resolve_action(item, base, name)
        if action:
            return action
    if item.get("type") == "audio":
        return resolve_action(item, base, "play")
    return None


def needs_input(item: dict) -> bool:
    if item.get("input"):
        return True
    action = (item.get("actions") or {}).get("go")
    params = (action or {}).get("params") if isinstance(action, dict) else None
    return bool(params) and any(str(v) in INPUT_TOKENS for v in params.values())


def is_listing(action: dict) -> bool:
    """True if the action opens a list (so it gets paging), False if it is a command like "play"."""
    window = action.get("nextWindow")
    return not (window and window in COMMAND_WINDOWS)


def build_command(action: dict, start: int | None = None, quantity: int | None = None,
                  text: str | None = None) -> list:
    """Turn a resolved action into the LMS command list, e.g. ['browselibrary', 'items', 0, 100, 'mode:albums']."""
    command: list = list(action["cmd"])
    if start is not None:
        command += [start, quantity if quantity is not None else 100]
    for key, value in action["params"].items():
        if value is None:
            continue
        value = str(value)
        if value in INPUT_TOKENS:
            if text is None:
                continue
            value = text
        command.append(f"{key}:{value}")
    return command


def favorite_candidate(item: dict) -> dict | None:
    """URL/title/icon of an item that can become a favorite, or None."""
    preset = item.get("presetParams")
    if isinstance(preset, dict) and preset.get("favorites_url"):
        return {"url": preset["favorites_url"], "title": preset.get("favorites_title") or first_line(item),
                "icon": preset.get("icon"), "type": preset.get("favorites_type")}
    more = (item.get("actions") or {}).get("more")
    params = more.get("params") if isinstance(more, dict) else None
    if isinstance(params, dict) and params.get("url") and str(params["url"]).startswith(("http", "https")):
        return {"url": params["url"], "title": params.get("title") or first_line(item),
                "icon": item.get("icon"), "type": "audio"}
    return None


def first_line(item: dict) -> str:
    return str(item.get("text") or item.get("name") or "").split("\n", 1)[0]


# --- artwork -----------------------------------------------------------------------------------------------------

def artwork_path(icon: str | None, size: int) -> str | None:
    """Server path (or absolute URL) for an icon value from a menu item or a status reply."""
    if not icon:
        return None
    icon = str(icon)
    spec = f"_{size}x{size}_o"
    if icon.startswith(("http://", "https://")):
        return "/imageproxy/" + quote(icon, safe="") + f"/image{spec}"
    if icon.startswith("/imageproxy/"):
        return re.sub(r"/image(_[^/.]*)?(\.\w+)?$", f"/image{spec}", icon)
    if re.fullmatch(r"-?[0-9a-fA-F]+", icon):                       # a cover id
        return f"/music/{icon}/cover{spec}"
    path = icon if icon.startswith("/") else "/" + icon
    if re.search(r"/cover(\.\w+)?$", path):
        return re.sub(r"/cover(\.\w+)?$", f"/cover{spec}", path)
    return path


def status_artwork(track: dict, size: int) -> str | None:
    if track.get("artwork_url"):
        return artwork_path(track["artwork_url"], size)
    if track.get("coverid"):
        return artwork_path(str(track["coverid"]), size)
    return None


# --- smart skip ---------------------------------------------------------------------------------------------------

def _norm(url: str | None) -> str:
    return (url or "").strip().rstrip("/").lower()


def skip_target(favorites: list[dict], url: str | None, station: str | None, remote: bool,
                tracks: int, direction: int) -> tuple[str, object] | None:
    """Decide what "next"/"previous" means right now.

    A favorite (or any single radio stream) is playing → the next/previous playable favorite, wrapping around.
    Anything else (an album, a playlist) → the next/previous track. Returns ("favorite", index) or ("track", ±1).
    """
    playable = [i for i, fav in enumerate(favorites) if fav.get("isaudio") and fav.get("url")]
    current = None
    for i in playable:
        if url and _norm(favorites[i]["url"]) == _norm(url):
            current = i
            break
    if current is None and station:
        for i in playable:
            if favorites[i].get("name", "").strip().lower() == station.strip().lower():
                current = i
                break
    radio = current is not None or (remote and tracks <= 1)
    if not radio:
        return ("track", direction)
    if not playable:
        return ("track", direction) if tracks > 1 else None
    if current is None:
        return ("favorite", playable[0] if direction > 0 else playable[-1])
    position = playable.index(current)
    return ("favorite", playable[(position + direction) % len(playable)])


# --- which media player is "active" ----------------------------------------------------------------------------

def decide_active(lms_status: str, lms_since: float, lms_last: float, others: list[dict]) -> bool:
    """True if LMS is the active player: it plays and nothing else started later, or nothing plays and LMS
    played last. `others` holds {"status", "since", "last"} of the other MPRIS players."""
    playing = [o for o in others if o["status"] == "Playing"]
    if lms_status == "Playing":
        return not playing or lms_since >= max(o["since"] for o in playing)
    if playing:
        return False
    return lms_last > 0 and lms_last >= max((o["last"] for o in others), default=0.0)
