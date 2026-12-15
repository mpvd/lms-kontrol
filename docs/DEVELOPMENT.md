# Development notes

## Layout

| File | Purpose |
|---|---|
| `lms_kontrol/protocol.py` | Qt-free logic: discovery replies, CLI lines, menu actions, artwork paths, smart skip, "active player" rule. Fully unit tested. |
| `lms_kontrol/net.py` | JSON-RPC (`QNetworkAccessManager`), CLI event stream (`QTcpSocket`, reconnect + ping), UDP discovery, artwork cache |
| `lms_kontrol/model.py` | `Player` (status, queue, commands) and `Favorites` |
| `lms_kontrol/desktop.py` | MPRIS adaptors, control interface `io.github.mpvd.LmsKontrol`, `Activity` (watches other MPRIS players), Plasma OSD |
| `lms_kontrol/application.py` | wiring, tray, smart skip, `volume_key`, command handling |
| `lms_kontrol/app.py` | argument parsing; quick command path without widgets |
| `lms_kontrol/oneshot.py` | commands when no instance runs (plain `urllib`) |
| `lms_kontrol/layershell.py` | docking as a panel: LayerShellQt's C++ API through ctypes |
| `lms_kontrol/speaker.py` | the player as loudspeaker: PipeWire device (pw-record), MP3 stream (ffmpeg, `QTcpServer`), default output, volume coupling, "playlist preview" |
| `lms_kontrol/shortcuts.py` | registers the KDE command shortcuts for `media-volume` |
| `lms_kontrol/ui/` | widgets |
| `extras/media-volume` | the wheel script (bash + `busctl`) |

## The menu protocol

LMS describes menus in the "Jive" format used by Squeezebox Touch, Squeezer and the Material skin. The home menu
comes from `menu 0 1000 direct:1`; entries have a `node` (where they appear) and `id`. Clicking an entry whose
`id` is the `node` of other entries opens those, otherwise its action runs.

A list reply has `item_loop` and optionally `base.actions`. An item's action is either its own
(`item.actions.go`) or the base action with the item's parameters merged in (`base.actions.go.itemsParams`
names the item field, e.g. `params` or `commonParams`). `goAction` redirects a click (favorites: `play`).
Actions whose `nextWindow` is `nowPlaying`, `parent`, `refresh` … are commands; others open a list and get
`<start> <quantity>` appended. Search inputs carry `__TAGGEDINPUT__` or `__INPUT__` as a parameter value.

## Pitfalls met while writing it

- A Qt signal named `event` on a `QObject` subclass shadows `QObject.event()` – Qt then fails with
  "native Qt signal is not callable" whenever an event arrives.
- Values in a `PropertiesChanged` dict must be plain Python values: PyQt wraps each in a variant itself, and a
  `QDBusVariant` on top becomes a variant inside a variant, which Plasma silently ignores.
- Hiding a window makes KWin play its close effect (e.g. "fall apart"); minimise first, hide afterwards.
- PyQt turns Python lists into D-Bus `av`. MPRIS needs `as` (`xesam:artist`, `PropertiesChanged`) and KGlobalAccel
  needs `as`/`ai`: build them with `QDBusArgument`.
- Rebuilding a tray context menu (incl. its submenus) while Plasma shows it makes the D-Bus menu export complain;
  build it once and only refill the submenus.
- `QSystemTrayIcon` does not report wheel events under Plasma (StatusNotifierItem `Scroll` is ignored by Qt), and
  a StatusNotifierItem gets no hover event at all: Plasma only shows its text tool tip.
- Wayland has no "skip task bar" for normal clients. *Tray only* therefore writes a KWin rule `[lms-kontrol]` into
  `kwinrulesrc` (via `kwriteconfig6`, backup in the state dir) and calls `org.kde.KWin.reconfigure`.
- Plasma's volume keys never reach MPRIS players, hence the `media-volume` script.
  `invokeShortcut increase_volume` on `/component/kmix` behaves exactly like the key (OSD, step, limit).
- Favorites ids (`a1b2c3d4.5`) carry a hash of the list; use ids from the latest listing only.
- Never test the KDE shortcut code with a plain `QDBusInterface("org.kde.kglobalaccel", …)` under
  `dbus-run-session`: it D-Bus-activates a second kglobalaccel on the private bus, which shares the real
  `kglobalshortcutsrc`. `shortcuts.available()` therefore only asks whether the service is already registered.
- KDE command shortcuts: `setForeignShortcut` stores the key but leaves the action inactive (`Component.isActive`
  is false), so pressing the key does nothing although `invokeShortcut` works. Use `setShortcut` with the flags
  SetPresent | NoAutoloading. F16/F17 are XF86Launch7/8, which Qt calls Key_Launch7/8 ("Launch (7)/(8)").
- KWin scripts over D-Bus (`/Scripting` `loadScript`): the id KWin returns is the length of its script list, so
  `/Scripting/Script<id>` can belong to an older script that is still loaded, and `unloadScript` only takes
  effect later (a name just unloaded is still "loaded"). `session.arrange_window` therefore loads each run under
  a new name, starts it with `Scripting.start()` and unloads it a few seconds later.
- A force rule for the opacity only acts when a window appears, and KWin keeps the opacity of an open window
  when the rule is removed; the arrange script sets `window.opacity` directly as well.
- Layer shell from Python: `LayerShellQt::Window::get(QWindow*)` must run after `winId()` (the native window
  exists) and before the window is shown, on a native window that never was a normal one: a surface that was
  shown as an xdg window cannot take the layer-shell role ("wl_surface already has a role"), and KWin ends the
  whole Wayland connection, which quits the program. `set_dock` therefore `destroy()`s it first. To undock, delete that object at once (`sip.delete`, else it turns the
  next native window into a panel again) and `destroy()` the native window; the next `show()` makes a normal one.
  KWin rules and scripts do not see layer-shell windows (no opacity, not in `workspace.windowList()`).

## The player as a loudspeaker

How it works: `pw-record` with `media.class=Audio/Sink` *is* the output device (no module, so it vanishes with the
process; helpers run under `setpriv --pdeathsig` and die with lms-kontrol even after a crash). A 20 ms clock sends
what was captured, or silence (a device nobody plays to is suspended and delivers nothing), to one ffmpeg per HTTP
client. LMS first probes the URL, then the player fetches it itself. `pw-dump --monitor` reports the device's
volume and the default output; `pw-cli set-param … Props` and `pw-metadata` change them.

Pitfalls met while writing it:

- Measured with a Squeezebox Touch (LMS 9.1): MP3 starts after 0.9 s and lags 0.7–0.9 s; WAV/PCM lags 5.8 s; FLAC
  never starts (LMS's probe of a live FLAC stream hangs). A header `icy-br: 32` lowers the start threshold (LMS
  waits for bitrate × `bufferSecs`) without changing a server setting.
- ffmpeg buffers its input for about 1.6 s unless started with `-fflags nobuffer -probesize 32 -analyzeduration 0`.
- WirePlumber stores the volume of every stream under `media.role` (pw-record's default role `Music` is shared with
  other programs) in `~/.local/state/wireplumber/stream-properties`. `state.restore-props=false` stores nothing,
  but the device then starts without channel volumes (shown as 0 %), and `wpctl set-volume` does nothing until
  `pw-cli set-param <id> Props '{ channelVolumes: [...] }'` has set them.
- A new device resets its channel volumes once its format is settled; a report of 100 % right after start is not
  the user's slider. The slider is only coupled to the player after PipeWire reported the value lms-kontrol set,
  and again after every value lms-kontrol sets (older reports are still on their way).
- The device's volume is always applied to the sound (`channelmix.disable`, `monitor.channel-volumes` do not
  help), so with the slider coupled to the player the gain is divided out again (float samples, nothing lost).
- `pw-dump --monitor` sends the full metadata once, later only the changed keys; metadata objects carry
  `"info": null` like removed objects.
- Setting `default.configured.audio.sink` pushes the device into WirePlumber's list of earlier choices
  (`default-nodes`); one entry per player stays there. The previous value is put back with `pw-metadata`, even
  for a device that is away (a Bluetooth headset), so WirePlumber's own choice works as before.
- A `module-null-sink` with a monitor was tried first: it stays behind after a crash, and its monitor delivered
  garbage while idle.
- What LMS shows for a stream: the title and a cover come from Shoutcast metadata (`StreamTitle`, and `StreamUrl`
  ending in `.png`). Artist and album only come from a playlist: the player is sent a one-entry M3U whose
  `#EXTINF:-1,<artist> - <album> - <title>` LMS stores with the track. Its XSPF reader keeps just the title, and a
  `StreamTitle` with exactly one " - " would be split into artist and title.
- Switching off gives the player its queue back (`playlist preview cmd:stop`) before the stream ends: a player
  whose stream breaks off first keeps LMS busy, and on quit the answer came after lms-kontrol had gone.
- After a crash: the helpers die with lms-kontrol (`--pdeathsig`), so the device vanishes, but PipeWire still
  names it as the chosen output, and the player still has the stream (or, once stopped, the M3U) queued. At the
  next start the running instance forgets a `lms_kontrol.*` choice (WirePlumber falls back to its list of earlier
  choices) and gives the player its queue back.
