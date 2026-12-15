# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Theme icons with a fallback from Qt's own style, so buttons never end up empty."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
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
    "lms-kontrol": SP.SP_MediaVolume,
}


def app_symbol(size: int, color: QColor | None = None, scale: int = 1) -> QPixmap:
    """lms-kontrol's symbol (data/lms-kontrol.svg) drawn by hand, so no SVG module is needed: the blue tile with the
    white speaker, or with `color` only the speaker and its waves in that colour (the holes see-through)."""
    picture = QPixmap(size * scale, size * scale)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if color is None:
        painter.scale(size * scale / 64, size * scale / 64)
        gradient = QLinearGradient(0, 4, 0, 60)
        gradient.setColorAt(0, QColor("#3daee9"))
        gradient.setColorAt(1, QColor("#1d7fb8"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(QRectF(4, 4, 56, 56), 12, 12)
        front, hole = QColor("#fcfcfc"), QColor("#1d7fb8")
    else:
        painter.scale(size * scale / 42, size * scale / 42)      # only the speaker and its waves, centred
        painter.translate(-13, -11)
        front, hole = QColor(color), None
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(front)
    painter.drawRoundedRect(QRectF(15, 16, 20, 32), 4, 4)
    if hole is None:
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    else:
        painter.setBrush(hole)
    painter.drawEllipse(QRectF(19, 32, 12, 12))
    painter.drawEllipse(QRectF(22, 21.5, 6, 6))
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    painter.setBrush(front)
    painter.drawEllipse(QRectF(22.8, 35.8, 4.4, 4.4))
    pen = QPen(front, 3.2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    waves = QPainterPath()
    for centre, radius, angle in ((33.859, 10, 44.43), (34.458, 17, 44.90)):
        box = QRectF(centre - radius, 32 - radius, 2 * radius, 2 * radius)
        waves.arcMoveTo(box, angle)
        waves.arcTo(box, angle, -2 * angle)
    painter.drawPath(waves)
    painter.end()
    picture.setDevicePixelRatio(scale)
    return picture


def symbol_icon(color: QColor, size: int) -> QIcon:
    """The speaker of lms-kontrol's symbol in one colour (e.g. the text colour: light on a dark scheme)."""
    result = QIcon(app_symbol(size, color, scale=2))
    faded = QColor(color)
    faded.setAlphaF(0.35)
    result.addPixmap(app_symbol(size, faded, scale=2), QIcon.Mode.Disabled)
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
