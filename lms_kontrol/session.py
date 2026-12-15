# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop settings that live outside our own settings file: autostart and the pinned task bar launcher.

Their state is read from the desktop each time, so changes made in System Settings or by right-clicking the
task bar are never overwritten with an old value.
"""

from __future__ import annotations

import itertools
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


# --- our KWin window rule: hidden from the task bar, opacity ----------------------------------------------------------
# Wayland gives a program no way to leave the task bar or to make its window transparent itself, so both are a KWin
# window rule for our app id. It is visible and removable in System Settings → Window Management → Window Rules.

RULE = APP_NAME
_RULE_BASE = {"Description": f"{APP_NAME} (managed by {APP_NAME})", "wmclass": APP_NAME, "wmclassmatch": "1"}
_RULE_OPTIONAL = ("skiptaskbar", "skiptaskbarrule", "opacityactive", "opacityactiverule", "opacityinactive",
                  "opacityinactiverule")
FORCE = "2"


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


def wanted_rule(skip_taskbar: bool, opacity: int) -> dict[str, str]:
    """The keys our rule needs; empty if it needs none (then there is no rule at all)."""
    keys = {}
    if skip_taskbar:
        keys.update(skiptaskbar="true", skiptaskbarrule=FORCE)
    if opacity < 100:
        keys.update(opacityactive=str(opacity), opacityactiverule=FORCE, opacityinactive=str(opacity),
                    opacityinactiverule=FORCE)
    return {**_RULE_BASE, **keys} if keys else {}


def current_rule() -> dict[str, str]:
    if RULE not in _rule_list():
        return {}
    keys = {}
    for key in (*_RULE_BASE, *_RULE_OPTIONAL):
        value = _kconfig("read", "--group", RULE, "--key", key)
        if value:
            keys[key] = value
    return keys


def hidden_from_taskbar() -> bool:
    return current_rule().get("skiptaskbar") == "true"


def set_window_rule(skip_taskbar: bool, opacity: int) -> bool:
    """Write, change or remove our KWin rule; kwinrulesrc is backed up first. Returns True if something changed."""
    if not taskbar_rule_available():
        return False
    wanted = wanted_rule(skip_taskbar, opacity)
    if wanted == current_rule():
        return False
    path = _rules_file()
    if path.exists():
        try:
            backup = state_dir() / f"kwinrulesrc-before-{time.strftime('%Y%m%d-%H%M%S')}"
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
        except OSError as error:
            log.warning("Window rule backup failed, rules left unchanged: %s", error)
            return False
    rules = [name for name in _rule_list() if name != RULE]
    for key in (*_RULE_BASE, *_RULE_OPTIONAL):
        if key not in wanted:
            _kconfig("write", "--group", RULE, "--key", key, "--delete")
    for key, value in wanted.items():
        _kconfig("write", "--group", RULE, "--key", key, value)
    if wanted:
        rules.append(RULE)
    _kconfig("write", "--group", "General", "--key", "rules", ",".join(rules))
    _kconfig("write", "--group", "General", "--key", "count", str(len(rules)))
    _reconfigure_kwin()
    return True


# --- docking at a screen edge, opacity at once (KWin script) ----------------------------------------------------------
# Under Wayland a program cannot place its own window. A small KWin script puts it at the left or right edge of the
# work area (the screen without its panels), full height, keeping the window's width – the fallback where the
# window cannot become a panel (layershell.py). It also sets "keep above" and the opacity
# of the open window: the window rule only acts when a window appears, and KWin keeps the old opacity of an open
# window when the rule goes away.

_DOCK_PLUGIN = f"{APP_NAME}-arrange"
_DOCK_SCRIPT = """
var edge = "%(edge)s";
var all = workspace.windowList();
for (var i = 0; i < all.length; i++) {
  var w = all[i];
  if (w.resourceClass != "%(app)s" || !w.normalWindow) continue;
  w.opacity = %(opacity)s;
  w.keepAbove = %(above)s;
  if ((edge != "left" && edge != "right") || w.minimized) continue;
  var area = workspace.clientArea(KWin.MaximizeArea, w);
  var width = Math.min(w.frameGeometry.width, area.width);
  var x = edge == "left" ? area.x : area.x + area.width - width;
  w.frameGeometry = {x: x, y: area.y, width: width, height: area.height};
}
"""


def _kwin_scripting():
    from PyQt6.QtDBus import QDBusConnection, QDBusInterface
    bus = QDBusConnection.sessionBus()
    scripting = QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", bus)
    return scripting if scripting.isValid() else None


def docking_available() -> bool:
    try:
        from PyQt6.QtDBus import QDBusConnection
    except ImportError:
        return False
    interface = QDBusConnection.sessionBus().interface()
    return bool(interface and interface.isServiceRegistered("org.kde.KWin").value())


_arrange_calls = itertools.count(1)


def arrange_window(edge: str, opacity: int, keep_above: bool = False) -> str | None:
    """Set the opacity (percent) and "keep above" of our window and move it to the left or right screen edge, full
    height (any other edge: it stays where it is). Returns the name of the KWin script, to unload it later, or None.

    Each call loads the script under a new name and starts it with Scripting.start(): KWin numbers scripts by
    the length of its list (so a /Scripting/ScriptN path can belong to an older script) and unloads them only
    later, so a name used just before may still be taken."""
    try:
        from PyQt6.QtDBus import QDBusMessage
        scripting = _kwin_scripting()
    except ImportError:
        return None
    if scripting is None:
        return None
    path = state_dir() / "arrange.js"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_DOCK_SCRIPT % {"app": APP_NAME, "edge": edge if edge in ("left", "right") else "",
                                        "opacity": max(20, min(int(opacity), 100)) / 100,
                                        "above": "true" if keep_above else "false"}, encoding="utf-8")
    except OSError as error:
        log.warning("Cannot write the window script: %s", error)
        return None
    name = f"{_DOCK_PLUGIN}-{os.getpid()}-{next(_arrange_calls)}"
    reply = scripting.call("loadScript", str(path), name)
    if reply.type() == QDBusMessage.MessageType.ErrorMessage or not reply.arguments() \
            or int(reply.arguments()[0]) < 0:
        log.warning("KWin did not load the window script: %s", reply.errorMessage())
        return None
    scripting.call("start")
    return name


def unload_script(name: str) -> None:
    """Unload a script of arrange_window() again (it has done its work once it ran)."""
    try:
        scripting = _kwin_scripting()
    except ImportError:
        return
    if scripting is not None:
        scripting.call("unloadScript", name)


def _reconfigure_kwin() -> None:
    try:
        from PyQt6.QtDBus import QDBusConnection, QDBusMessage
    except ImportError:
        return
    message = QDBusMessage.createMethodCall("org.kde.KWin", "/KWin", "org.kde.KWin", "reconfigure")
    QDBusConnection.sessionBus().send(message)
