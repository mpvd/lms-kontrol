# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""A round volume knob: a ring of dots over 270°, lit up to the current value, and a knob with a pointer and the
value in seven-segment digits.

Drag (or click) to set the volume, scroll or use the arrow keys to change it step by step.
"""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QSizePolicy, QWidget

START = 225.0          # degrees (maths orientation) of value 0: bottom left
SWEEP = 270.0          # clockwise to value 100: bottom right
DOTS = 41
DIGITS = 3             # places on the display; unlit places show a faint "8" as on a real LCD

# segments a–g of a seven-segment digit, lit for each figure
SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc",
            "7": "abc", "8": "abcdefg", "9": "abcfgd"}


def angle_for(value: float) -> float:
    return START - SWEEP * max(0.0, min(100.0, value)) / 100.0


def value_at(dx: float, dy: float) -> int:
    """The value for a point relative to the centre (dy grows downwards, as on screen)."""
    degrees = math.degrees(math.atan2(-dy, dx))
    travelled = (START - degrees) % 360.0
    if travelled > SWEEP:                      # the gap at the bottom: snap to the nearer end
        return 0 if travelled > SWEEP + (360.0 - SWEEP) / 2 else 100
    return round(travelled / SWEEP * 100)


def segment_path(width: float, height: float, segments: str) -> QPainterPath:
    """The outline of the given segments (a–g) of one digit in a width × height box at the origin."""
    t = width / 4.6                        # thickness of a segment
    gap = t * 0.12
    half = t / 2
    path = QPainterPath()

    def bar(x1: float, y1: float, x2: float, y2: float) -> None:
        if y1 == y2:                       # horizontal, pointed at both ends
            points = [(x1, y1), (x1 + half, y1 - half), (x2 - half, y1 - half), (x2, y1), (x2 - half, y1 + half),
                      (x1 + half, y1 + half)]
        else:                              # vertical
            points = [(x1, y1), (x1 + half, y1 + half), (x1 + half, y2 - half), (x1, y2), (x1 - half, y2 - half),
                      (x1 - half, y1 + half)]
        path.addPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
        path.closeSubpath()

    left, right, top, middle, bottom = half, width - half, half, height / 2, height - half
    bars = {"a": (left + gap, top, right - gap, top), "b": (right, top + gap, right, middle - gap),
            "c": (right, middle + gap, right, bottom - gap), "d": (left + gap, bottom, right - gap, bottom),
            "e": (left, middle + gap, left, bottom - gap), "f": (left, top + gap, left, middle - gap),
            "g": (left + gap, middle, right - gap, middle)}
    for name in segments:
        bar(*bars[name])
    return path


class VolumeDial(QWidget):
    moved = pyqtSignal(int)          # the user set a value (drag, click, keys)
    stepped = pyqtSignal(int)        # the user asked for a relative change (wheel): +1 or -1 steps

    def __init__(self, parent=None, **properties):
        super().__init__(parent, **properties)
        self._value = 0
        self._muted = False
        self._dragging = False
        self.setFocusPolicy(Qt.FocusPolicy.WheelFocus)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.setMinimumSize(110, 110)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        return QSize(180, 180)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return min(width, 200)

    # --- state ----------------------------------------------------------------------------------------------------
    def value(self) -> int:
        return self._value

    def dragging(self) -> bool:
        return self._dragging

    def setValue(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        if value != self._value:
            self._value = value
            self.update()

    def setMuted(self, muted: bool) -> None:
        if muted != self._muted:
            self._muted = muted
            self.update()

    # --- input ----------------------------------------------------------------------------------------------------
    def _set_from(self, position: QPointF) -> None:
        centre = QRectF(self.rect()).center()
        value = value_at(position.x() - centre.x(), position.y() - centre.y())
        if value != self._value:
            self._value = value
            self.update()
            self.moved.emit(value)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._set_from(event.position())

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._set_from(event.position())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.angleDelta().x()
        if delta:
            self.stepped.emit(1 if delta > 0 else -1)
        event.accept()

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Right, Qt.Key.Key_Plus):
            self.stepped.emit(1)
        elif key in (Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Minus):
            self.stepped.emit(-1)
        else:
            super().keyPressEvent(event)

    # --- painting -------------------------------------------------------------------------------------------------
    def paintEvent(self, _event):
        palette = self.palette()
        side = min(self.width(), self.height())
        centre = QRectF(self.rect()).center()
        outer = side / 2 - 4
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        lit = QColor(palette.highlight().color())
        if self._muted or not self.isEnabled():
            lit = QColor(palette.placeholderText().color())
        dim = QColor(palette.text().color())
        dim.setAlphaF(0.55)
        painter.setPen(Qt.PenStyle.NoPen)
        for number in range(DOTS):
            dot_value = number * 100.0 / (DOTS - 1)
            radians = math.radians(angle_for(dot_value))
            point = QPointF(centre.x() + outer * math.cos(radians), centre.y() - outer * math.sin(radians))
            on = dot_value <= self._value and self._value > 0
            painter.setBrush(lit if on else dim)
            radius = max(1.6, side / 75) * (1.5 if on else 1.0)
            painter.drawEllipse(point, radius, radius)

        ring = outer * 0.82
        base = QColor(palette.window().color())
        painter.setBrush(base.lighter(125) if base.lightness() < 128 else base.darker(108))
        painter.drawEllipse(centre, ring, ring)
        knob = ring * 0.86
        painter.setBrush(base.darker(140) if base.lightness() < 128 else base.lighter(104))
        painter.drawEllipse(centre, knob, knob)
        if self.hasFocus():
            painter.setPen(QPen(palette.highlight().color(), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(centre, ring, ring)

        # pointer: a short line near the knob's rim, so the digits in the middle stay free
        radians = math.radians(angle_for(self._value))
        direction = QPointF(math.cos(radians), -math.sin(radians))
        painter.setPen(QPen(lit, max(3.0, side / 34), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(centre + direction * knob * 0.74, centre + direction * knob * 0.9)

        self._paint_digits(painter, centre, knob, lit, dim)
        painter.end()

    def _paint_digits(self, painter: QPainter, centre: QPointF, knob: float, lit: QColor, dim: QColor) -> None:
        width = knob * 0.3
        height = width * 1.8
        spacing = width * 0.22
        total = DIGITS * width + (DIGITS - 1) * spacing
        text = str(self._value).rjust(DIGITS)[-DIGITS:]
        ghost = QColor(dim)
        ghost.setAlphaF(0.12)
        painter.save()
        painter.translate(centre.x() - total / 2, centre.y() - height / 2)
        painter.shear(-0.08, 0)               # the slight slant of a digital display
        painter.translate(height * 0.04, 0)
        painter.setPen(Qt.PenStyle.NoPen)
        for place, figure in enumerate(text):
            painter.save()
            painter.translate(place * (width + spacing), 0)
            painter.setBrush(ghost)
            painter.drawPath(segment_path(width, height, SEGMENTS["8"]))
            if figure in SEGMENTS:
                painter.setBrush(lit)
                painter.drawPath(segment_path(width, height, SEGMENTS[figure]))
            painter.restore()
        painter.restore()
