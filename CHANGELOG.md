# Changelog

## Unreleased

- Languages: English, German, Spanish, French, Italian (JSON files in `lms_kontrol/locales/`), choice in the
  settings dialog.
- "Add to favorites" also on station folders such as RadioBrowser search results.
- Power button: icon only, larger.
- Fix: MPRIS status changes were sent as a variant inside a variant, so Plasma never saw lms-kontrol playing and
  sent the media keys to another player.
- Own tabs and start page shortcuts for any folder or app (right click in Home).
- Setting "Show in": tray and task bar, tray only (KWin window rule) or task bar only; replaces "tray".
- "Home" tab with a house icon (was "Browse") and a "My Music" tab for the library, as in Squeezer.
- Hiding to the tray minimises first, so KWin shows its minimise animation instead of the close effect.
- Settings dialog: behaviour group with close to tray, start hidden, autostart at login and pinning to the
  Plasma task bar. `install.sh --autostart` is gone; use the dialog.

## 0.1.0 – 2026-12-14

First version: player choice, now playing with queue, generic browser for all server menus (library, radio,
My Stations / RadioBrowser search, apps, global search), favorites management, smart next/previous,
MPRIS, tray, command line, media-volume script for a mouse wheel.
