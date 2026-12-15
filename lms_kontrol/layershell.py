# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Docking as a panel (Wayland layer shell): the window sits at a screen edge, full height, and reserves its width,
so maximised windows end where it begins – as with Plasma's own panels.

A normal (xdg) window cannot reserve space under Wayland; a layer-shell surface can. LayerShellQt (KDE, package
layer-shell-qt) turns a QWindow into one, but has no Python binding, so its C++ functions are called with ctypes.
A docked window has no title bar and cannot be moved or resized with the mouse; it keeps the width it had.
Without LayerShellQt (or not under Wayland) available() is False and docking falls back to the KWin script in
session.py, which only moves the window.
"""

from __future__ import annotations

import ctypes
import logging

log = logging.getLogger(__name__)

LIBRARY = "libLayerShellQtInterface.so.6"
ANCHOR_TOP, ANCHOR_BOTTOM, ANCHOR_LEFT, ANCHOR_RIGHT = 1, 2, 4, 8
LAYER_TOP = 2
KEYBOARD_ON_DEMAND = 2

_GET = "_ZN12LayerShellQt6Window3getEP7QWindow"
_SET_ANCHORS = "_ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE"
_SET_EXCLUSIVE_ZONE = "_ZN12LayerShellQt6Window16setExclusiveZoneEi"
_SET_LAYER = "_ZN12LayerShellQt6Window8setLayerENS0_5LayerE"
_SET_KEYBOARD = "_ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE"

_library = None
_docked: dict[int, tuple] = {}         # id(widget) → (edge, LayerShellQt::Window as QObject)


def _lib():
    global _library
    if _library is None:
        try:
            library = ctypes.CDLL(LIBRARY)
            # getattr, not library[name]: only getattr keeps the function object, and with it restype/argtypes
            for name in (_GET, _SET_ANCHORS, _SET_EXCLUSIVE_ZONE, _SET_LAYER, _SET_KEYBOARD):
                getattr(library, name)
            getattr(library, _GET).restype = ctypes.c_void_p
            getattr(library, _GET).argtypes = [ctypes.c_void_p]
            for name in (_SET_ANCHORS, _SET_EXCLUSIVE_ZONE, _SET_LAYER, _SET_KEYBOARD):
                getattr(library, name).restype = None
                getattr(library, name).argtypes = [ctypes.c_void_p, ctypes.c_int]
            _library = library
        except (OSError, AttributeError) as error:
            log.info("No layer shell docking: %s", error)
            _library = False
    return _library or None


def available() -> bool:
    from PyQt6.QtGui import QGuiApplication
    return QGuiApplication.platformName() == "wayland" and _lib() is not None


def docked(widget) -> str | None:
    """The edge the widget is docked at as a panel, or None."""
    entry = _docked.get(id(widget))
    return entry[0] if entry else None


def set_dock(widget, edge: str | None) -> bool:
    """Dock the (top level) widget at "left" or "right", or undock it (None). It is hidden while it changes and
    stays hidden: the caller shows it again. Returns True if something changed."""
    edge = edge if edge in ("left", "right") else None
    if edge == docked(widget) or (edge and not available()):
        return False
    from PyQt6 import sip
    widget.hide()
    entry = _docked.pop(id(widget), None)
    if entry:
        # delete LayerShellQt's object at once (it would turn the next native window into a panel again)
        sip.delete(entry[1])
    if widget.windowHandle() is not None:
        # drop the native window: a surface that was a normal (xdg) window once cannot become a panel – the
        # compositor answers with a protocol error and ends the Wayland connection. winId() or the next show()
        # makes a fresh one.
        widget.destroy()
    if not edge:
        return True
    library = _lib()
    widget.winId()                          # the native window must exist (but not be shown) before docking
    pointer = getattr(library, _GET)(sip.unwrapinstance(widget.windowHandle()))
    if not pointer:
        log.warning("LayerShellQt gave no window; not docked")
        return True
    from PyQt6.QtCore import QObject
    side = ANCHOR_LEFT if edge == "left" else ANCHOR_RIGHT
    getattr(library, _SET_ANCHORS)(pointer, ANCHOR_TOP | ANCHOR_BOTTOM | side)
    getattr(library, _SET_EXCLUSIVE_ZONE)(pointer, max(1, widget.width()))
    getattr(library, _SET_LAYER)(pointer, LAYER_TOP)
    getattr(library, _SET_KEYBOARD)(pointer, KEYBOARD_ON_DEMAND)
    _docked[id(widget)] = (edge, sip.wrapinstance(pointer, QObject))
    return True
