# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""KDE global shortcuts for a mouse wheel (or any keys): F16 → media-volume up, F17 → media-volume down.

F16/F17 (sent by tools like input-remapper) arrive as the keysyms XF86Launch7/8, which Qt and KDE call
"Launch (7)" and "Launch (8)" (checked on Plasma 6). They are unused on a normal desktop.
The shortcuts must be set with setShortcut(…, SetPresent): setForeignShortcut stores the key, but kglobalaccel keeps
the action inactive, so the key does nothing while invokeShortcut still works.
The shortcuts are ordinary KDE "command" shortcuts: they show up and can be changed in System Settings → Shortcuts.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QMetaType, Qt
from PyQt6.QtDBus import QDBusArgument, QDBusConnection, QDBusInterface, QDBusMessage

ENTRIES = (
    ("lms-kontrol-volume-up.desktop", "up", Qt.Key.Key_Launch7, "Media volume up (lms-kontrol)"),
    ("lms-kontrol-volume-down.desktop", "down", Qt.Key.Key_Launch8, "Media volume down (lms-kontrol)"),
)


def applications_dir() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications"


def script_path() -> str:
    """media-volume: on the PATH, else next to the package (installed copy, or extras/ in a source checkout)."""
    found = shutil.which("media-volume")
    if found:
        return found
    here = Path(__file__).resolve().parent.parent
    for candidate in (here / "media-volume", here / "extras" / "media-volume"):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return str(Path.home() / ".local" / "bin" / "media-volume")


def available() -> bool:
    """kglobalaccel runs already. Only asks the bus: a plain QDBusInterface would start (activate) the service."""
    bus = QDBusConnection.sessionBus().interface()
    if bus is None:
        return False
    reply = bus.isServiceRegistered("org.kde.kglobalaccel")
    return bool(reply.value()) if reply.isValid() else False


def enabled() -> bool:
    """Our shortcut files exist (the keys themselves can be changed in System Settings → Shortcuts)."""
    return all((applications_dir() / file_name).exists() for file_name, *_ in ENTRIES)


def _strings(values: list[str]) -> QDBusArgument:
    argument = QDBusArgument()
    argument.add(list(values), QMetaType.Type.QStringList.value)
    return argument


SET_PRESENT = 2
NO_AUTOLOAD = 4


def _uint(value: int) -> QDBusArgument:
    argument = QDBusArgument()
    argument.add(int(value), QMetaType.Type.UInt.value)
    return argument


def _ints(values: list[int]) -> QDBusArgument:
    argument = QDBusArgument()
    argument.beginArray(QMetaType(QMetaType.Type.Int.value))
    for value in values:
        argument.add(int(value), QMetaType.Type.Int.value)
    argument.endArray()
    return argument


def _accel() -> QDBusInterface:
    interface = QDBusInterface("org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel",
                               QDBusConnection.sessionBus())
    interface.setTimeout(5000)
    return interface


def _check(reply: QDBusMessage, what: str) -> bool:
    if reply.type() == QDBusMessage.MessageType.ErrorMessage:
        print(f"{what}: {reply.errorMessage()}", file=sys.stderr)
        return False
    return True


def set_enabled(register: bool) -> bool:
    """Register (or remove) the two command shortcuts. Needs a running Qt application object."""
    if not available():
        print("KDE global shortcuts (kglobalaccel) are not running.", file=sys.stderr)
        return False
    accel = _accel()
    ok = True
    directory = applications_dir()
    for file_name, direction, key, label in ENTRIES:
        action_id = [file_name, "_launch", label, label]
        desktop = directory / file_name
        if register:
            directory.mkdir(parents=True, exist_ok=True)
            desktop.write_text(
                "[Desktop Entry]\nType=Application\n"
                f"Name={label}\nExec={script_path()} {direction}\nIcon=audio-volume-high\n"
                "NoDisplay=true\nX-KDE-GlobalAccel-CommandShortcut=true\n", encoding="utf-8")
            ok &= _check(accel.call("doRegister", _strings(action_id)), "register")
            # flags: SetPresent (2) | NoAutoloading (4) - the action is active and gets exactly this key
            flags = _uint(SET_PRESENT | NO_AUTOLOAD)
            ok &= _check(accel.call("setShortcut", _strings(action_id), _ints([key.value]), flags), "set shortcut")
        else:
            ok &= _check(accel.call("unregister", file_name, "_launch"), "unregister")
            desktop.unlink(missing_ok=True)
    if shutil.which("kbuildsycoca6"):
        subprocess.run(["kbuildsycoca6"], capture_output=True, check=False)
    if register and not _all_set(accel):
        # seen once: right after an unregister, one of the two did not arrive; a second round fixes it
        for file_name, _direction, key, label in ENTRIES:
            action_id = _strings([file_name, "_launch", label, label])
            accel.call("doRegister", action_id)
            accel.call("setShortcut", action_id, _ints([key.value]), _uint(SET_PRESENT | NO_AUTOLOAD))
        ok = ok and _all_set(accel)
    return ok


def _all_set(accel: QDBusInterface) -> bool:
    for file_name, _direction, key, label in ENTRIES:
        reply = accel.call("shortcut", _strings([file_name, "_launch", label, label]))
        arguments = reply.arguments()
        if reply.type() == QDBusMessage.MessageType.ErrorMessage or not arguments or key.value not in arguments[0]:
            return False
    return True


def main(register: bool) -> int:
    QCoreApplication(sys.argv[:1])
    if not available():
        print("KDE global shortcuts (kglobalaccel) are not available.", file=sys.stderr)
        return 1
    ok = set_enabled(register)
    done = "set: F16 = Launch (7) → volume up, F17 = Launch (8) → volume down" if register else "removed"
    print(f"KDE shortcuts {done}")
    return 0 if ok else 1
