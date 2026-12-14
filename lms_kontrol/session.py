# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop settings that live outside our own settings file: autostart and the pinned task bar launcher.

Their state is read from the desktop each time, so changes made in System Settings or by right-clicking the
task bar are never overwritten with an old value.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

from . import APP_NAME
from .config import state_dir

log = logging.getLogger(__name__)

LAUNCHER = f"applications:{APP_NAME}.desktop"


# --- autostart -------------------------------------------------------------------------------------------------------

def autostart_file() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / f"{APP_NAME}.desktop"


def program_path() -> str:
    return shutil.which(APP_NAME) or str(Path.home() / ".local" / "bin" / APP_NAME)


def autostart_enabled() -> bool:
    path = autostart_file()
    if not path.exists():
        return False
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    return "Hidden=true" not in text and "X-KDE-autostart-enabled=false" not in text


def set_autostart(enabled: bool) -> None:
    path = autostart_file()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(
        "[Desktop Entry]\nType=Application\nName=lms-kontrol\n"
        "Comment=Remote control for Lyrion Music Server\n"
        f"Exec={program_path()} --autostart\nIcon={APP_NAME}\nTerminal=false\n"
        "X-GNOME-Autostart-enabled=true\n", encoding="utf-8")
    os.replace(temp, path)


# --- task bar (Plasma) -----------------------------------------------------------------------------------------------

_PIN_SCRIPT = """
var report = [];
var all = panels();
for (var i = 0; i < all.length; i++) {
  if (mode == "pin" && all[i].screen < 0) continue;
  var widgets = all[i].widgets();
  for (var j = 0; j < widgets.length; j++) {
    var w = widgets[j];
    if (w.type != "org.kde.plasma.icontasks" && w.type != "org.kde.plasma.taskmanager") continue;
    w.currentConfigGroup = ["General"];
    var list = String(w.readConfig("launchers", "")).split(",").filter(function (x) { return x.length > 0; });
    var present = list.indexOf(entry) >= 0;
    if (mode == "query") { if (present) report.push("pinned"); continue; }
    if (mode == "pin") {
      if (present || list.length == 0) continue;
      list.push(entry);
    } else {
      if (!present) continue;
      list = list.filter(function (x) { return x != entry; });
    }
    // a real list, not a comma separated string: the running panel would read a string as one single entry
    w.writeConfig("launchers", list);
    w.reloadConfig();
    report.push("changed");
  }
}
print(report.join(","));
"""


def _evaluate(mode: str) -> str | None:
    from PyQt6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage
    shell = QDBusInterface("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", QDBusConnection.sessionBus())
    if not shell.isValid():
        return None
    shell.setTimeout(5000)
    reply = shell.call("evaluateScript", f'var mode = "{mode}"; var entry = "{LAUNCHER}";\n{_PIN_SCRIPT}')
    if reply.type() == QDBusMessage.MessageType.ErrorMessage:
        log.warning("Plasma script failed: %s", reply.errorMessage())
        return None
    arguments = reply.arguments()
    return str(arguments[0]) if arguments else ""


def pinning_available() -> bool:
    return _evaluate("query") is not None


def pinned() -> bool:
    return "pinned" in (_evaluate("query") or "")


def set_pinned(pin: bool) -> bool:
    """Pin or unpin the launcher in Plasma's task managers. The panel configuration is backed up first."""
    panel = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / \
        "plasma-org.kde.plasma.desktop-appletsrc"
    if panel.exists():
        try:
            backup = state_dir() / f"panel-before-{'pin' if pin else 'unpin'}-{time.strftime('%Y%m%d-%H%M%S')}"
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(panel, backup)
        except OSError as error:
            log.warning("Panel backup failed, task bar left unchanged: %s", error)
            return False
    return _evaluate("pin" if pin else "unpin") is not None


# --- hidden from the task bar (KWin window rule) ---------------------------------------------------------------------
# Wayland gives a program no way to leave the task bar itself, so "tray only" is a KWin window rule for our app id.
# It is visible and removable in System Settings → Window Management → Window Rules.

RULE = APP_NAME
_RULE_KEYS = {"Description": f"{APP_NAME}: tray only (managed by {APP_NAME})", "wmclass": APP_NAME,
              "wmclassmatch": "1", "skiptaskbar": "true", "skiptaskbarrule": "2"}


def _rules_file() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kwinrulesrc"


def _kconfig(*args: str) -> str | None:
    tool = "kwriteconfig6" if args and args[0] == "write" else "kreadconfig6"
    if not shutil.which(tool):
        return None
    command = [tool, "--file", str(_rules_file()), *args[1:]]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("%s failed: %s", tool, error)
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _rule_list() -> list[str]:
    return [name for name in (_kconfig("read", "--group", "General", "--key", "rules") or "").split(",") if name]


def taskbar_rule_available() -> bool:
    return bool(shutil.which("kreadconfig6") and shutil.which("kwriteconfig6")
                and "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper())


def hidden_from_taskbar() -> bool:
    return RULE in _rule_list() and _kconfig("read", "--group", RULE, "--key", "skiptaskbar") == "true"


def set_hidden_from_taskbar(hide: bool) -> bool:
    """Add or remove our KWin rule; kwinrulesrc is backed up first. Returns True if something changed."""
    if not taskbar_rule_available() or hide == hidden_from_taskbar():
        return False
    path = _rules_file()
    if path.exists():
        try:
            backup = state_dir() / f"kwinrulesrc-before-{'hide' if hide else 'show'}-{time.strftime('%Y%m%d-%H%M%S')}"
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
        except OSError as error:
            log.warning("Window rule backup failed, rules left unchanged: %s", error)
            return False
    rules = [name for name in _rule_list() if name != RULE]
    for key, value in _RULE_KEYS.items():
        _kconfig("write", "--group", RULE, "--key", key, *((value,) if hide else ("--delete",)))
    if hide:
        rules.append(RULE)
    _kconfig("write", "--group", "General", "--key", "rules", ",".join(rules))
    _kconfig("write", "--group", "General", "--key", "count", str(len(rules)))
    _reconfigure_kwin()
    return True


def _reconfigure_kwin() -> None:
    try:
        from PyQt6.QtDBus import QDBusConnection, QDBusMessage
    except ImportError:
        return
    message = QDBusMessage.createMethodCall("org.kde.KWin", "/KWin", "org.kde.KWin", "reconfigure")
    QDBusConnection.sessionBus().send(message)
