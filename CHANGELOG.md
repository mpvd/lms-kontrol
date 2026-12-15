# Changelog

## 0.2.0 – 2026-12-15

- Settings take effect at once: every change is applied and saved as it is made (a slider or quick clicks after a
  short pause), linked players are linked or unlinked at once. Save and Cancel are gone; >| (was ×) or Esc
  rolls the page out again. Only the dialog of the very first start still has Save. More room below the last
  group; docking "Off" reads "Off (window)".
- Fix: docking at the left or right edge from the settings ended lms-kontrol (the window was turned into a
  panel after it had been a normal window, and KWin ended the Wayland connection); it now docks at once.
- About window (ⓘ in the settings, *About…* in the tray menu): version, licence, links to the project and its
  issues, and the versions a bug report needs (distribution, Plasma, Python, Qt/PyQt, LMS) with a copy button.
- install.sh warns on Plasma 5 (e.g. Kubuntu 24.04): lms-kontrol is made for Plasma 6.

- The player as this computer's loudspeaker: a button left of the gear (and a tray menu entry, and
  `lms-kontrol speaker on|off|toggle|status`) makes the chosen player the default output of the desktop.
  PipeWire shows a device "LMS: *player*"; its sound goes as MP3 over HTTP to the player (LMS "playlist preview",
  so the queue is kept and comes back). The device's slider is the player's volume, both ways. Switched off, or
  when someone at the player plays something else, the previous output comes back; nothing is left behind.
  LMS shows lms-kontrol's symbol as the cover, "mpvd" as artist and "lms-kontrol" as album.
  Needs PipeWire's command line tools and ffmpeg with MP3; about 0.7–1 s delay.

- Volume knob: the pointer sits in the lighter band between the ring of dots and the dark middle.

- Volume knob: only the figures of the value, centred, without the faint "8" placeholders.

- Settings: linked players – check the players that play in sync with the chosen one (LMS sync), applied on
  Save. The player lists shrink down to two rows before the page scrolls.
- Fix: the settings could not be saved while the chosen player was not connected (or the server unreachable);
  the player chosen before now stays in the list, marked "not connected".

- Docking under Wayland makes the window a panel (layer shell via LayerShellQt): maximised windows leave room
  for it, as for Plasma's own panels. The KWin script that only moves the window remains the fallback (X11).
- Pin button right of the player choice: always on top.
- Settings roll in from the right and out again, have a × at the top right and a "Save" button; the space bar
  no longer toggles playback while they are open. Opacity is a slider from 50 to 100 %.
- Now playing: sleep timer next to shuffle and repeat; the mute button is grey while the sound is on.
- The decorative speaker symbol next to the player choice is gone.

- Settings open as a page in the main window instead of a window of their own (only the first start still
  uses a dialog).
- Now playing: new arrangement – queue on top (styled like the other tabs: covers, two lines, bold title),
  cover and track details bottom left, volume knob bottom right. The knob shows the volume in seven-segment
  figures; the louder / quieter buttons are 50 % larger; mute is a button that stays pressed while muted, and
  the volume symbol of the control bar follows level and mute.
- Power button left of the player choice.
- Settings: window opacity (KWin window rule) and docking at the left or right screen edge (full height; a
  short KWin script, also used to apply a changed opacity at once).

- Languages: English, German, Spanish, French, Italian (JSON files in `lms_kontrol/locales/`), choice in the
  settings dialog.
- "Add to favorites" also on station folders such as RadioBrowser search results.
- Power button: icon only, larger.
- Fix: MPRIS status changes were sent as a variant inside a variant, so Plasma never saw lms-kontrol playing and
  sent the media keys to another player.
- Own tabs and start page shortcuts for any folder or app (right click in Home).
- Setting "Show in": tray and task bar, tray only (KWin window rule) or task bar only; replaces "tray".
- Now playing: volume knob as in Squeezer (with quieter / mute / louder), shuffle and repeat, seek bar with
  elapsed and remaining time; the queue is shorter.
- Built-in tabs can be switched off in the settings.
- Folder icons for music folders and folders without their own picture (they had a play icon); "My Apps"
  shows its icon.
- The volume shortcut checkbox is gone again (it broke "volume down" once); `--register-shortcuts` checks
  that both shortcuts arrived and retries once.
- CI on a fixed Ubuntu 24.04 image.
- Setting: show in the desktop's media controls (MPRIS) on or off, at once. New command `lms-kontrol quit`
  (uninstall.sh uses it, so it works with MPRIS switched off).
- MPRIS: shuffle, repeat (LoopStatus) and seeking work from Plasma's media controls; jumps send `Seeked`.
- Fix: the volume shortcuts (F16/F17 = "Launch (7)/(8)") were stored but stayed inactive in kglobalaccel, so the
  wheel did nothing. They are now set as present (setShortcut with SetPresent). Run `lms-kontrol --register-shortcuts`
  once.
- Now playing: sleep timer (15–120 min or end of song, time left on the button), track position, year, genre
  and format; the volume knob sits at the bottom of the column; more space below the tab bar.
- Tray click also hides the window when the click on the panel took the focus away from it just before.
- Fix: a click on the tray icon did not bring the window back after KWin had minimised it (Wayland tells a
  program neither about that nor lets it un-minimise itself); the window is now shown afresh.
- CI: shellcheck note SC2015 in uninstall.sh fixed; tests run offscreen.
- "Home" tab with a house icon (was "Browse") and a "My Music" tab for the library, as in Squeezer.
- Hiding to the tray minimises first, so KWin shows its minimise animation instead of the close effect.
- Settings dialog: behaviour group with close to tray, start hidden, autostart at login and pinning to the
  Plasma task bar. `install.sh --autostart` is gone; use the dialog.

## 0.1.0 – 2026-12-14

First version: player choice, now playing with queue, generic browser for all server menus (library, radio,
My Stations / RadioBrowser search, apps, global search), favorites management, smart next/previous,
MPRIS, tray, command line, media-volume script for a mouse wheel.
