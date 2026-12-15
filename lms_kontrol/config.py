# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings in ~/.config/lms-kontrol/lms-kontrol.ini. No secrets are ever written here."""

from __future__ import annotations

import configparser
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass, fields
from pathlib import Path

log = logging.getLogger(__name__)


def config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "lms-kontrol"


def state_dir() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "lms-kontrol"


@dataclass
class Config:
    host: str = ""
    port: int = 9000
    cli_port: int = 9090
    user: str = ""
    player_id: str = ""
    player_name: str = ""
    show_in: str = "both"          # tray, taskbar or both
    close_to_tray: bool = True
    start_hidden: bool = False
    osd: bool = True
    mpris: bool = True               # show up in the desktop's media controls (MPRIS)
    language: str = "auto"
    hidden_tabs: str = ""            # built-in tabs the user switched off: favorites, home, music, playing
    volume_step: int = 3
    opacity: int = 100               # window opacity in percent (KWin rule); 100 = not transparent
    keep_above: bool = False         # always on top (KWin script); a window docked as a panel is anyway
    dock: str = "off"                # off, left or right: the window sits at that screen edge, full height
    speaker_port: int = 9300         # the player fetches this computer's sound from here (see speaker.py)
    path: Path | None = None

    @property
    def hidden(self) -> set[str]:
        return {name.strip() for name in self.hidden_tabs.split(",") if name.strip() in BUILTIN_TABS}

    @property
    def tray(self) -> bool:
        return self.show_in != "taskbar"

    @property
    def configured(self) -> bool:
        return bool(self.host and self.player_id)

    @property
    def base_url(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host}:{self.port}"


SHOW_IN = ("both", "tray", "taskbar")
DOCK = ("off", "left", "right")
MIN_OPACITY = 50
BUILTIN_TABS = ("favorites", "home", "music", "playing")

# which [section] each setting lives in
_SECTIONS = {
    "host": "server", "port": "server", "cli_port": "server", "user": "server",
    "player_id": "player", "player_name": "player",
    "show_in": "ui", "close_to_tray": "ui", "start_hidden": "ui", "osd": "ui", "mpris": "ui", "language": "ui",
    "hidden_tabs": "ui", "opacity": "ui", "dock": "ui", "keep_above": "ui",
    "volume_step": "control",
    "speaker_port": "speaker",
}


def default_path() -> Path:
    return config_dir() / "lms-kontrol.ini"


def load(path: str | Path | None = None) -> Config:
    path = Path(path) if path else default_path()
    cfg = Config(path=path)
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError) as error:
        log.warning("Ignoring unreadable settings %s: %s", path, error)
        return cfg
    for f in fields(Config):
        if f.name not in _SECTIONS:
            continue
        section = _SECTIONS[f.name]
        if not parser.has_option(section, f.name):
            continue
        default = getattr(cfg, f.name)
        try:
            if isinstance(default, bool):
                value = parser.getboolean(section, f.name)
            elif isinstance(default, int):
                value = int(parser.get(section, f.name).strip())
            else:
                value = parser.get(section, f.name).strip()
        except ValueError:
            log.warning("Ignoring invalid value for %s in %s", f.name, path)
            continue
        setattr(cfg, f.name, value)
    if not parser.has_option("ui", "show_in") and parser.has_option("ui", "tray"):    # settings of 0.1.0
        try:
            cfg.show_in = "both" if parser.getboolean("ui", "tray") else "taskbar"
        except ValueError:
            pass
    if cfg.show_in not in SHOW_IN:
        cfg.show_in = "both"
    cfg.volume_step = max(1, min(cfg.volume_step, 25))
    cfg.opacity = max(MIN_OPACITY, min(cfg.opacity, 100))
    if cfg.dock not in DOCK:
        cfg.dock = "off"
    for name in ("port", "cli_port", "speaker_port"):
        if not 0 < getattr(cfg, name) < 65536:
            setattr(cfg, name, getattr(Config, name))
    return cfg


def save(cfg: Config) -> None:
    parser = configparser.ConfigParser(interpolation=None)
    for f in fields(Config):
        if f.name not in _SECTIONS:
            continue
        section = _SECTIONS[f.name]
        if not parser.has_section(section):
            parser.add_section(section)
        value = getattr(cfg, f.name)
        parser.set(section, f.name, ("true" if value else "false") if isinstance(value, bool) else str(value))
    path = cfg.path or default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with open(temp, "w", encoding="utf-8") as handle:
        handle.write("# lms-kontrol settings (see config.example.ini). Passwords never go here.\n")
        parser.write(handle)
    os.replace(temp, path)


def password(cfg: Config) -> str | None:
    """The LMS password, only if a user is set. It lives in the desktop's Secret Service (KWallet, KeePassXC …)."""
    if not cfg.user or not shutil.which("secret-tool"):
        return None
    try:
        result = subprocess.run(
            ["secret-tool", "lookup", "service", "lms-kontrol", "host", cfg.host, "user", cfg.user],
            capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("Secret Service lookup failed: %s", error)
        return None
    return result.stdout.rstrip("\n") or None
