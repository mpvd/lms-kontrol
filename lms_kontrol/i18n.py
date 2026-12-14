# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tiny translation table: English in the code, German if the desktop speaks German."""

from __future__ import annotations

import locale
import os

GERMAN = {
    "Now playing": "Läuft",
    "Favorites": "Favoriten",
    "Browse": "Durchsuchen",
    "Queue": "Warteschlange",
    "Play": "Abspielen",
    "Pause": "Pause",
    "Play/Pause": "Abspielen/Pause",
    "Next": "Weiter",
    "Previous": "Zurück",
    "Volume": "Lautstärke",
    "Power": "Ein/Aus",
    "Show window": "Fenster anzeigen",
    "Hide window": "Fenster verbergen",
    "Player": "Player",
    "Settings…": "Einstellungen …",
    "Quit": "Beenden",
    "Back": "Zurück",
    "Home": "Start",
    "Search…": "Suchen …",
    "Loading…": "Lädt …",
    "Nothing here.": "Hier ist nichts.",
    "Play now": "Jetzt abspielen",
    "Play next": "Als Nächstes",
    "Add to queue": "An Warteschlange anhängen",
    "Add to favorites": "Zu Favoriten hinzufügen",
    "More…": "Mehr …",
    "Open as own tab": "Als eigenen Reiter öffnen",
    "Show on start page": "Auf der Startseite anzeigen",
    "Remove from start page": "Von der Startseite entfernen",
    "Remove tab": "Reiter entfernen",
    "Rename tab": "Reiter umbenennen",
    "Rename…": "Umbenennen …",
    "Delete": "Löschen",
    "Delete favorite": "Favorit löschen",
    "Delete “{name}” from the favorites?": "„{name}“ aus den Favoriten löschen?",
    "Rename favorite": "Favorit umbenennen",
    "New name:": "Neuer Name:",
    "Add current stream": "Aktuellen Sender hinzufügen",
    "Added to favorites: {name}": "Zu Favoriten hinzugefügt: {name}",
    "Folder (open it in the web interface)": "Ordner (im Web-Interface öffnen)",
    "Drag to sort. Double-click to play.": "Ziehen zum Sortieren, Doppelklick zum Abspielen.",
    "Remove from queue": "Aus Warteschlange entfernen",
    "Clear queue": "Warteschlange leeren",
    "Server": "Server",
    "Search servers": "Server suchen",
    "Searching…": "Suche …",
    "Host or IP address": "Hostname oder IP-Adresse",
    "No server found in this network. Enter its address.": "Kein Server im Netz gefunden – bitte Adresse eingeben.",
    "Load players": "Player laden",
    "Choose the player to control:": "Welcher Player soll gesteuert werden?",
    "No players found.": "Keine Player gefunden.",
    "Cannot reach the server: {error}": "Server nicht erreichbar: {error}",
    "Show icon in system tray": "Symbol im Systemabschnitt der Kontrollleiste zeigen",
    "Start hidden in the tray": "Beim Start nur im Systemabschnitt (ohne Fenster)",
    "Closing the window keeps it running in the tray": "Fenster schließen: im Systemabschnitt weiterlaufen",
    "Start when I log in": "Beim Anmelden automatisch starten",
    "Pin to the task bar": "An die Fensterleiste anheften",
    "Behaviour": "Verhalten",
    "Show volume bubble and station name (Plasma OSD)": "Lautstärke und Sendername einblenden (Plasma-OSD)",
    "Volume step": "Lautstärke-Schritt",
    "User (only if the server has a password)": "Benutzer (nur falls der Server ein Passwort hat)",
    "lms-kontrol – Settings": "lms-kontrol – Einstellungen",
    "Server offline": "Server nicht erreichbar",
    "Player offline": "Player nicht verbunden",
    "Connecting…": "Verbinde …",
    "Not playing": "Keine Wiedergabe",
    "Volume {volume} %": "Lautstärke {volume} %",
    "off": "aus",
    "Library": "Bibliothek",
    "Search": "Suche",
}

_language: str | None = None


def language() -> str:
    global _language
    if _language is None:
        value = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANGUAGE") \
            or os.environ.get("LANG") or (locale.getlocale()[0] or "")
        _language = "de" if value.lower().startswith("de") else "en"
    return _language


def set_language(code: str) -> None:
    global _language
    _language = code


def tr(text: str, **values) -> str:
    if language() == "de":
        text = GERMAN.get(text, text)
    return text.format(**values) if values else text
