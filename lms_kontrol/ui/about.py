# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""About lms-kontrol: version, licence, links, and the versions a bug report needs (with a copy button).

A window of its own without a parent: the main window may be hidden or docked as a panel (layer shell), and a
panel cannot be the parent of a normal window.
"""

from __future__ import annotations

import platform

from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR, QProcess, Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout)

from .. import __version__
from ..i18n import tr
from .icons import icon

HOMEPAGE = "https://github.com/mpvd/lms-kontrol"
ISSUES = HOMEPAGE + "/issues"
LICENSE_URL = "https://www.gnu.org/licenses/gpl-3.0.html"
COPYRIGHT = "© 2026 mpvd"


def distribution() -> str:
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME", "")
    except OSError:
        return ""


class AboutDialog(QDialog):
    def __init__(self, app=None):
        super().__init__(None)
        self.app = app
        self.setWindowTitle(tr("About lms-kontrol"))
        self.setWindowIcon(icon("lms-kontrol", "audio-x-generic"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        picture = QLabel()
        picture.setPixmap(icon("lms-kontrol", "audio-x-generic").pixmap(64, 64))
        picture.setAlignment(Qt.AlignmentFlag.AlignTop)
        name = QLabel(f"<span style='font-size:x-large; font-weight:bold'>lms-kontrol</span><br>"
                      f"{tr('Version {version}', version=__version__)}")
        description = QLabel(tr("A slim remote control for Lyrion Music Server on the KDE Plasma desktop."),
                             wordWrap=True)
        links = QLabel(f"<a href='{HOMEPAGE}'>{tr('Homepage')}</a> · <a href='{ISSUES}'>{tr('Report a problem')}</a>",
                       openExternalLinks=True)
        head_text = QVBoxLayout()
        head_text.addWidget(name)
        head_text.addWidget(description)
        head_text.addWidget(links)
        head = QHBoxLayout()
        head.addWidget(picture)
        head.addSpacing(12)
        head.addLayout(head_text, 1)

        license_box = QGroupBox(tr("License"))
        license_layout = QVBoxLayout(license_box)
        for text in (COPYRIGHT,
                     f"<a href='{LICENSE_URL}'>{tr('GNU General Public License, version 3 or later')}</a>",
                     tr("This program comes with absolutely no warranty. It is free software: you may "
                        "redistribute and change it under the terms of this license."),
                     tr("An independent project, not affiliated with the Lyrion project. Squeezebox is a "
                        "trademark of Logitech.")):
            label = QLabel(text, wordWrap=True, openExternalLinks=True)
            license_layout.addWidget(label)

        self.facts = {
            "lms-kontrol": __version__,
            "Distribution": distribution() or "–",
            "KDE Plasma": "…",
            "Python": platform.python_version(),
            "Qt / PyQt": f"{QT_VERSION_STR} / {PYQT_VERSION_STR}",
            "Server": "…" if app is not None else "–",
        }
        # the copied text stays English (for an issue); the window shows these two names translated
        shown = {"Distribution": tr("Distribution"), "Server": tr("Server")}
        self._labels = {}
        system_box = QGroupBox(tr("System"))
        system_form = QFormLayout(system_box)
        for key, value in self.facts.items():
            label = self._labels[key] = QLabel(value,
                                               textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse)
            system_form.addRow(shown.get(key, key), label)
        copy = QPushButton(icon("edit-copy"), tr("Copy for a bug report"))
        copy.clicked.connect(self.copy_facts)
        system_form.addRow(copy)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Close"))
        buttons.rejected.connect(self.close)
        layout = QVBoxLayout(self)
        layout.addLayout(head)
        layout.addSpacing(8)
        layout.addWidget(license_box)
        layout.addWidget(system_box)
        layout.addWidget(buttons)
        self.resize(480, self.sizeHint().height())

        self._ask_plasma()
        self._ask_server()

    def _set(self, key: str, value: str, shown: str = "") -> None:
        """value goes into the copied (English) text, shown – if given – into the window."""
        self.facts[key] = value or "–"
        self._labels[key].setText(shown or self.facts[key])

    def _ask_plasma(self) -> None:
        """plasmashell --version, without blocking the window."""
        process = QProcess(self)

        def done(*_args) -> None:
            words = bytes(process.readAllStandardOutput()).decode(errors="replace").split()
            self._set("KDE Plasma", words[-1] if process.exitCode() == 0 and words else "")
        process.finished.connect(done)
        process.errorOccurred.connect(lambda *_: self._set("KDE Plasma", ""))
        process.start("plasmashell", ["--version"])

    def _ask_server(self) -> None:
        if self.app is None:
            return
        self.app.rpc.request("", ["version", "?"],
                             lambda result: self._set("Server", f"Lyrion Music Server {result['_version']}"
                                                      if result.get("_version") else ""),
                             lambda _error: self._set("Server", "not reachable", tr("not reachable")))

    def text(self) -> str:
        return "\n".join(f"{key}: {value}" for key, value in self.facts.items())

    def copy_facts(self) -> None:
        QGuiApplication.clipboard().setText(self.text())
