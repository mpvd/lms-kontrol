# lms-kontrol

A slim remote control for **[Lyrion Music Server](https://lyrion.org/)** (LMS, formerly Logitech Media Server)
on the **KDE Plasma** desktop, in the spirit of Squeezer on Android.
[Deutsche Anleitung](README.de.md)

- **Browse everything the server offers**: your library, radio, apps, global search, and plugins such as
  *My Stations* with its RadioBrowser search. Menus come from the server itself, so new plugins work without
  changes to lms-kontrol.
- **Manage favorites**: play, add (from any list or the current stream), rename, delete, sort by drag and drop.
- **Smart next/previous**: while a favorite or a radio stream plays, "next" switches to the next favorite;
  while an album or playlist plays, it goes to the next track. Plasma shows the station name.
- **Desktop integration**: tray icon, MPRIS (Plasma media widget, lock screen, media keys), Plasma's volume
  bubble, command line, single instance.
- **Mouse wheel volume** (optional): a wheel or two keys change the LMS volume while lms-kontrol is the active
  media player, and the system volume otherwise.
- **The player as this computer's loudspeaker**: one button sends the computer's sound (browser, videos,
  everything) to the chosen player, about one second late.
- Choose the player once; it is remembered. Servers in the same subnet are found automatically.

<p align="center">
  <img src="docs/screenshots/now-playing.png" alt="Now playing" width="32%">
  <img src="docs/screenshots/favorites.png" alt="Favorites" width="32%">
  <img src="docs/screenshots/music-folder.png" alt="A library folder opened as an own tab" width="32%">
</p>
<p align="center">
  <img src="docs/screenshots/settings.png" alt="Settings" width="49%">
  <img src="docs/screenshots/about.png" alt="About" width="43%">
</p>

## Requirements

- KDE Plasma 6 (developed on Kubuntu with Plasma 6.6, Qt 6.10, Python 3.14). The window and the command line
  run on other desktops too; tray, MPRIS and OSD depend on the desktop.
- Python 3.10 or newer and PyQt6 **from your distribution** (Debian/Ubuntu: `sudo apt install python3-pyqt6`).
- LMS 8 or newer with the CLI port (9090) reachable. JSON-RPC alone works too, but then changes made
  elsewhere show up only every 15 seconds.
- Only for the player as a loudspeaker: PipeWire with its command line tools (Debian/Ubuntu: `pipewire-bin`) and
  ffmpeg with an MP3 encoder (`sudo apt install ffmpeg`). If something is missing, the button is grey and says what.

## Install

```sh
git clone https://github.com/mpvd/lms-kontrol.git
cd lms-kontrol
./install.sh                 # option: --shortcuts (see below)
```

Everything goes into your home directory; no root rights are needed. To update, pull and run `./install.sh`
again. `./uninstall.sh` removes it (`--purge` also removes the settings).

On the first start a dialog asks for the server and the player. Later the settings roll in from the right over the
main window (gear button or tray menu, or `lms-kontrol --setup`). Every change takes effect and is saved at once;
<kbd>&gt;|</kbd> at the top right or <kbd>Esc</kbd> rolls them out again; ⓘ next to it opens *About*.
They also set the behaviour:

| Setting | Effect |
|---|---|
| Show in | *Tray and task bar*, *Tray only* (a KWin window rule keeps the window out of the task bar; it is listed in System Settings → Window Rules and removed again by choosing another option) or *Task bar only* (no tray icon, closing the window quits) |
| Closing the window keeps it running in the tray | otherwise the close button quits the program |
| Start hidden in the tray | start without a window (also always the case when started at login) |
| Start when I log in | writes or removes `~/.config/autostart/lms-kontrol.desktop` |
| Pin to the task bar | adds or removes the launcher in Plasma's task manager (panel settings are backed up first) |
| Show volume bubble and station name | Plasma's on-screen display |
| Volume step | per wheel step or `vol +`/`vol -` |
| Show in the desktop's media controls | MPRIS on or off: Plasma's media widget, lock screen and media keys |
| Window opacity | slider from 50 to 100 % (opaque); the same KWin window rule as *Tray only*. A window docked as a panel stays opaque |
| Dock at the screen edge | *Left edge* or *Right edge*: under Wayland the window becomes a panel there (layer shell, package `layer-shell-qt`): full height, always on top, and maximised windows end where it begins. It keeps the width it had and has no title bar; to change the width, undock, resize, dock again. Without layer shell (X11) a KWin script only moves the window to the edge |
| Tabs | switch the built-in tabs on or off; at least one stays |

## Usage

| Where | What |
|---|---|
| Tray icon | left click: show/hide the window, middle click: play/pause, right click: menu with favorites, player choice, settings and *About…* |
| Favorites tab | double-click plays; drag to sort; right click: rename/delete; <kbd>F2</kbd>, <kbd>Del</kbd> |
| Home tab | the server's home menu; click opens or plays; right click: play now, play next, add to queue, add to favorites (also for station folders, e.g. RadioBrowser results), more |
| My Music tab | your library directly: artists, albums, genres, folders, playlists … |
| Own tabs and start page | right click on a folder or app (e.g. *My Stations*): *Open as own tab* or *Show on start page*. Tabs can be dragged, renamed and removed (right click on the tab); saved in `~/.config/lms-kontrol/layout.json` |
| Now playing tab | queue on top (with covers, shuffle off/songs/albums, repeat off/song/queue; double-click jumps, right click removes); sleep timer next to shuffle and repeat; below it cover and track details on the left, the volume knob with the value in digital figures on the right (drag, click or scroll; quieter / mute / louder – the mute button is grey while the sound is on and pressed while muted, and the volume symbol in the control bar shows it); seek bar with elapsed and remaining time |
| Linked players (settings) | check the players that play in sync with the chosen one (LMS sync); applied at once |
| Speaker button (left of the gear) | this computer's sound on the player on/off, see below; the same in the tray menu |
| Pin button (right of the player choice) | always on top (KWin); a docked window is always on top anyway |
| Window | <kbd>Space</kbd> play/pause, <kbd>Esc</kbd> back/hide, <kbd>Ctrl</kbd>+<kbd>Q</kbd> quit |

### Command line

```
lms-kontrol [toggle|play|pause|stop|next|prev|status|show]
lms-kontrol vol +3 | vol -3 | vol 40
lms-kontrol volume-key up|down        # exit code 1 = not handled (lms-kontrol is not the active player)
lms-kontrol speaker on|off|toggle|status   # needs the running program
lms-kontrol --setup | --hidden | --lang de|en | --version
```

Commands go to the running program. If it does not run, they are sent to the server directly.

## The player as a loudspeaker

The speaker button makes the chosen player (and the players linked to it) the loudspeaker of this computer:

- **On:** an output device "LMS: *player*" appears and becomes the default output; the player plays what the
  computer plays. Its queue is kept (LMS remembers it, as for an announcement).
- **Volume:** the device's slider (volume applet, volume keys, a wheel) *is* the player's volume, both ways. It
  starts at the volume the player has.
- **Off:** the previous output again; the player gets its queue back and is switched off again if it was off.
  No device, no process and no open port remain.
- Choosing another output in the volume applet switches it off as well.
- **Someone at the player** chooses something else, pauses or switches it off: lms-kontrol pauses the media
  players on the computer, goes back to the previous output and says so; nothing is undone at the player. A click
  on the button takes it over again.
- Suspending the computer and quitting lms-kontrol switch it off.

The player fetches the sound from the computer like a radio station, so it must reach the computer over the
network (TCP port 9300, or the next free one; `speaker_port` in the ini). A firewall on the computer must open
this port for the server and the player. The address contains a random token for every switch-on.

**Delay:** about 0.7–1 s (measured with a Squeezebox Touch). Fine for music and radio; system sounds come late
and videos are not lip-synchronous.

## Mouse wheel and keys

Media keys (play/pause, next, previous) work through MPRIS: Plasma sends them to the active player, so they
control LMS while it plays, and for example Audacious while that plays.

Plasma always sends **volume** keys to the system volume. For a wheel that follows the active player:

1. `./install.sh --shortcuts` (or `lms-kontrol --register-shortcuts`) binds the keys F16 and F17 (KDE shows them as *Launch (7)* and *Launch (8)*) to `media-volume up` / `down`
   (visible and changeable in System Settings → Shortcuts → Commands).
2. Map your wheel to **F16** (up) and **F17** (down) with a tool like
   [input-remapper](https://github.com/sezanzeb/input-remapper). These keys are unused on a normal desktop
   (they arrive as XF86Launch7/8).

`media-volume` asks lms-kontrol over D-Bus. lms-kontrol counts as active when it plays and no other player
started later, or when nothing plays and LMS played last. Then it changes the LMS volume and shows Plasma's
volume bubble. Otherwise the script triggers KDE's own "volume up/down", so the system volume behaves exactly
as with the keyboard keys. One D-Bus call, no Python start: fast enough for a wheel.

## Languages

English, Deutsch, Español (Beta), Français (Beta), Italiano (Beta). The language follows the system; the
settings dialog or `--lang` override it. **Beta** means no native speaker has checked it yet – corrections and
new languages are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md). Menus that come from the server (library,
radio, plugins) are shown in the server's language.

## Settings

`~/.config/lms-kontrol/lms-kontrol.ini`, written by the setup dialog; see
[`config.example.ini`](config.example.ini). Log: `~/.local/state/lms-kontrol/lms-kontrol.log`.

**Password-protected server:** enter the user name in the setup dialog. The password is never written to a
file; lms-kontrol reads it from the desktop's Secret Service (KWallet, KeePassXC, GNOME Keyring) with
`secret-tool` (package `libsecret-tools`):

```sh
secret-tool store --label="lms-kontrol" service lms-kontrol host <server> user <name>
```

## Limitations

- Server discovery uses a UDP broadcast and only works in the server's own subnet; elsewhere enter the address.
- Favorites folders are shown but not opened (top level only); use the web interface for them.
- Seeking within a track is not offered.
- Scrolling over the tray icon does nothing: Qt's tray icon does not report wheel events.
- The player as a loudspeaker needs PipeWire (not plain PulseAudio). WirePlumber remembers the outputs chosen
  last; one entry `lms_kontrol.<MAC>` per player stays there (without effect while the device does not exist).

## Development

```sh
python3 -m unittest discover -s tests     # protocol, settings, window (offscreen)
ruff check . lms-kontrol
shellcheck install.sh uninstall.sh extras/media-volume
./lms-kontrol -v                          # run from the checkout, log to the terminal
```

How it works: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## License

[GPL-3.0-or-later](LICENSE). © 2026 mpvd

This is an independent project, not affiliated with the Lyrion project. Squeezebox is a trademark of Logitech.
