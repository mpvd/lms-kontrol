# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""KDE global shortcuts for a mouse wheel (or any keys): Launch7 → media-volume up, Launch8 → media-volume down.

These keys (XF86Launch7/8, sent as F16/F17 by tools like input-remapper) are unused on a normal desktop.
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
    found = shutil.which("media-volume")
    return found or str(Path.home() / ".local" / "bin" / "media-volume")


def _strings(values: list[str]) -> QDBusArgument:
    argument = QDBusArgument()
    argument.add(list(values), QMetaType.Type.QStringList.value)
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


def main(register: bool) -> int:
    QCoreApplication(sys.argv[:1])
    accel = _accel()
    if not accel.isValid():
        print("KDE global shortcuts (kglobalaccel) are not available.", file=sys.stderr)
        return 1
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
            ok &= _check(accel.call("setForeignShortcut", _strings(action_id), _ints([key.value])), "set shortcut")
        else:
            ok &= _check(accel.call("unregister", file_name, "_launch"), "unregister")
            desktop.unlink(missing_ok=True)
    if shutil.which("kbuildsycoca6"):
        subprocess.run(["kbuildsycoca6"], capture_output=True, check=False)
    print("KDE shortcuts " + ("set: Launch (7) → volume up, Launch (8) → volume down" if register else "removed"))
    return 0 if ok else 1
