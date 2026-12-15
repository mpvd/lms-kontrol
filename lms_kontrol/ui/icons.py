# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Theme icons with a fallback from Qt's own style, so buttons never end up empty."""

from __future__ import annotations

from PyQt6.QtCore import QSize
from PyQt6.QtGui import QColor, QIcon, QPainter
from PyQt6.QtWidgets import QApplication, QStyle

SP = QStyle.StandardPixmap
FALLBACK = {
    "media-playback-start": SP.SP_MediaPlay,
    "media-playback-pause": SP.SP_MediaPause,
    "media-playback-stop": SP.SP_MediaStop,
    "media-skip-forward": SP.SP_MediaSkipForward,
    "media-skip-backward": SP.SP_MediaSkipBackward,
    "audio-volume-medium": SP.SP_MediaVolume,
    "audio-volume-high": SP.SP_MediaVolume,
    "go-previous": SP.SP_ArrowBack,
    "go-home": SP.SP_DirHomeIcon,
    "go-next": SP.SP_ArrowForward,
    "folder": SP.SP_DirIcon,
    "folder-music": SP.SP_DirIcon,
    "configure": SP.SP_FileDialogDetailedView,
    "system-shutdown": SP.SP_BrowserStop,
    "edit-delete": SP.SP_TrashIcon,
    "view-refresh": SP.SP_BrowserReload,
    "edit-find": SP.SP_FileDialogContentsView,
    "system-search": SP.SP_FileDialogContentsView,
    "list-add": SP.SP_FileDialogNewFolder,
    "application-exit": SP.SP_DialogCloseButton,
    "audio-x-generic": SP.SP_MediaVolume,
    "audio-speakers": SP.SP_MediaVolume,
    "lms-kontrol": SP.SP_MediaVolume,
}


def tinted(base: QIcon, color: QColor, size: int) -> QIcon:
    """The icon in one colour (e.g. the text colour: light on a dark scheme), drawn sharp on HiDPI screens."""
    scale = 2
    picture = base.pixmap(QSize(size * scale, size * scale))
    if picture.isNull():
        return base
    painter = QPainter(picture)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(picture.rect(), color)
    painter.end()
    picture.setDevicePixelRatio(scale)
    result = QIcon(picture)
    faded = QColor(color)
    faded.setAlphaF(0.35)
    disabled = base.pixmap(QSize(size * scale, size * scale))
    painter = QPainter(disabled)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(disabled.rect(), faded)
    painter.end()
    disabled.setDevicePixelRatio(scale)
    result.addPixmap(disabled, QIcon.Mode.Disabled)
    return result


def icon(*names: str) -> QIcon:
    """The first of `names` the icon theme has, else Qt's built-in picture for the first name that has one."""
    for name in names:
        if QIcon.hasThemeIcon(name):
            return QIcon.fromTheme(name)
    for name in names:
        if name in FALLBACK and QApplication.instance():
            return QApplication.style().standardIcon(FALLBACK[name])
    return QIcon()
