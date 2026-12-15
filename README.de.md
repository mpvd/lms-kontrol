# lms-kontrol

Schlanke Fernbedienung für den **[Lyrion Music Server](https://lyrion.org/)** (LMS) auf dem
**KDE-Plasma**-Desktop, ähnlich wie Squeezer unter Android. [English](README.md)

- **Alles durchsuchen, was der Server anbietet:** Bibliothek, Radio, Apps, globale Suche und Plugins wie
  *My Stations* mit der RadioBrowser-Suche. Die Menüs kommen vom Server selbst, neue Plugins laufen ohne
  Änderung an lms-kontrol.
- **Favoriten verwalten:** abspielen, hinzufügen (aus jeder Liste oder den laufenden Sender), umbenennen,
  löschen, per Ziehen sortieren.
- **Weiter/Zurück mit Verstand:** Läuft ein Favorit oder Radiosender, springt „Weiter“ zum nächsten Favoriten;
  läuft ein Album oder eine Playlist, zum nächsten Titel. Plasma blendet den Sendernamen ein.
- **Desktop-Anbindung:** Symbol im Systemabschnitt, MPRIS (Plasma-Medien-Widget, Sperrbildschirm,
  Medientasten), Plasma-Lautstärkeanzeige, Kommandozeile, nur eine Instanz.
- **Lautstärke per Mausrad** (optional): Das Rad regelt den LMS, solange lms-kontrol der aktive Player ist,
  sonst die Systemlautstärke.
- **Der Player als Lautsprecher des Rechners:** Ein Knopf schickt den Ton des Rechners (Browser, Videos, alles)
  an den gewählten Player, mit etwa einer Sekunde Verzögerung.
- Der Player wird einmal gewählt und gespeichert. Server im selben Subnetz werden automatisch gefunden.

<p align="center">
  <img src="docs/screenshots/now-playing.png" alt="Läuft gerade" width="32%">
  <img src="docs/screenshots/favorites.png" alt="Favoriten" width="32%">
  <img src="docs/screenshots/music-folder.png" alt="Ein Ordner der Bibliothek als eigener Reiter" width="32%">
</p>
<p align="center">
  <img src="docs/screenshots/settings.png" alt="Einstellungen" width="49%">
  <img src="docs/screenshots/about.png" alt="Über" width="43%">
</p>

Die Bilder zeigen die englische Oberfläche.

## Voraussetzungen

- KDE Plasma 6 (entwickelt unter Kubuntu mit Plasma 6.6, Qt 6.10, Python 3.14).
- Python ab 3.10 und PyQt6 **aus der Distribution** (Debian/Ubuntu: `sudo apt install python3-pyqt6`).
- LMS ab Version 8, CLI-Port 9090 erreichbar (sonst werden Änderungen von außen nur alle 15 s sichtbar).
- Nur für den Player als Lautsprecher: PipeWire mit seinen Kommandozeilenwerkzeugen (Debian/Ubuntu:
  `pipewire-bin`) und ffmpeg mit MP3-Kodierer (`sudo apt install ffmpeg`). Fehlt etwas, ist der Knopf grau und
  sagt, was fehlt.

## Installation

```sh
git clone https://github.com/mpvd/lms-kontrol.git
cd lms-kontrol
./install.sh                 # Option: --shortcuts (s. u.)
```

Alles landet im Home-Verzeichnis, Root-Rechte sind nicht nötig. Aktualisieren: `git pull` und erneut
`./install.sh`. Entfernen: `./uninstall.sh` (`--purge` löscht auch die Einstellungen).

Beim ersten Start fragt ein Dialog nach Server und Player. Später rollen die Einstellungen von rechts über das
Hauptfenster (Zahnrad-Knopf oder Menü des Symbols, oder `lms-kontrol --setup`). Jede Änderung gilt sofort und wird
gespeichert; <kbd>&gt;|</kbd> oben rechts oder <kbd>Esc</kbd> klappt sie wieder ein; ⓘ daneben öffnet *Über*. Dort steht auch das Verhalten:

| Einstellung | Wirkung |
|---|---|
| Anzeigen in | *Systemabschnitt und Fensterleiste*, *Nur Systemabschnitt* (eine KWin-Fensterregel hält das Fenster aus der Fensterleiste; sie steht in den Systemeinstellungen unter Fensterregeln und verschwindet wieder, wenn du eine andere Wahl triffst) oder *Nur Fensterleiste* (kein Symbol, Schließen beendet das Programm) |
| Fenster schließen: im Systemabschnitt weiterlaufen | sonst beendet der Schließen-Knopf das Programm |
| Beim Start nur im Systemabschnitt | Start ohne Fenster (beim Autostart immer) |
| Beim Anmelden automatisch starten | legt `~/.config/autostart/lms-kontrol.desktop` an bzw. entfernt sie |
| An die Fensterleiste anheften | Starter in Plasmas Fensterleiste (vorher wird die Leisten-Konfiguration gesichert) |
| Lautstärke und Sendername einblenden | Plasma-Bildschirmanzeige |
| Lautstärke-Schritt | je Radraste bzw. `vol +`/`vol -` |
| In der Mediensteuerung von KDE anzeigen | MPRIS an oder aus: Plasma-Medien-Widget, Sperrbildschirm und Medientasten |
| Deckkraft des Fensters | Schieberegler von 50 bis 100 % (undurchsichtig); dieselbe KWin-Fensterregel wie bei *Nur Systemabschnitt*. Als Leiste angedockt bleibt das Fenster undurchsichtig |
| Am Bildschirmrand andocken | *Linker Rand* oder *Rechter Rand*: Unter Wayland wird das Fenster dort zur Leiste (Layer Shell, Paket `layer-shell-qt`): volle Höhe, immer im Vordergrund, und maximierte Fenster enden, wo es beginnt. Es behält seine Breite und hat keine Titelleiste; zum Ändern der Breite abdocken, Größe ziehen, wieder andocken. Ohne Layer Shell (X11) schiebt nur ein KWin-Skript das Fenster an den Rand |
| Reiter | eingebaute Reiter ein- oder ausblenden; mindestens einer bleibt |

## Bedienung

| Wo | Was |
|---|---|
| Symbol im Systemabschnitt | Linksklick: Fenster ein/aus, Mittelklick: Abspielen/Pause, Rechtsklick: Menü mit Favoriten, Player-Wahl, Einstellungen und *Über …* |
| Favoriten | Doppelklick spielt; Ziehen sortiert; Rechtsklick: umbenennen/löschen; <kbd>F2</kbd>, <kbd>Entf</kbd> |
| Home | das Hauptmenü des Servers; Klick öffnet oder spielt; Rechtsklick: jetzt abspielen, als Nächstes, anhängen, zu Favoriten (auch direkt auf RadioBrowser-Suchergebnissen), mehr |
| Meine Musik | direkt deine Bibliothek: Interpreten, Alben, Genres, Ordner, Wiedergabelisten … |
| Eigene Reiter und Startseite | Rechtsklick auf einen Ordner oder eine App (z. B. *My Stations*): *Als eigenen Reiter öffnen* oder *Auf der Startseite anzeigen*. Reiter lassen sich verschieben, umbenennen und entfernen (Rechtsklick auf den Reiter); gespeichert in `~/.config/lms-kontrol/layout.json` |
| Läuft | oben die Warteschlange (mit Covern, Zufall aus/Titel/Alben, Wiederholen aus/Titel/alle; Doppelklick springt, Rechtsklick entfernt); Sleep-Timer neben Zufall und Wiederholen; darunter links Cover und Titelangaben, rechts der Lautstärke-Drehregler mit dem Wert in Digitalziffern (ziehen, klicken oder scrollen; leiser / lautlos / lauter – der Lautlos-Knopf ist grau, solange der Ton an ist, und gedrückt, solange stumm ist, und das Lautstärke-Symbol in der Steuerleiste zeigt es); Sprunglinie mit gespielter und restlicher Zeit |
| Verlinkte Player (Einstellungen) | angehakte Player spielen synchron mit dem gewählten (LMS-Sync); gilt sofort |
| Lautsprecher-Knopf (links neben dem Zahnrad) | Ton dieses Rechners auf dem Player an/aus, siehe unten; dasselbe im Menü des Systemabschnitts |
| Pin-Knopf (rechts neben der Playerauswahl) | immer im Vordergrund (KWin); angedockt ist das Fenster das ohnehin |
| Fenster | <kbd>Leertaste</kbd> Abspielen/Pause, <kbd>Esc</kbd> zurück/verbergen, <kbd>Strg</kbd>+<kbd>Q</kbd> beenden |

Kommandozeile: `lms-kontrol toggle|play|pause|stop|next|prev|status|show`, `lms-kontrol vol +3|-3|40`,
`lms-kontrol speaker on|off|toggle|status`. Läuft das Programm nicht, gehen die Befehle direkt an den Server
(`speaker` braucht das laufende Programm).

## Der Player als Lautsprecher

Der Lautsprecher-Knopf macht den gewählten Player (und die mit ihm verlinkten) zum Lautsprecher dieses Rechners:

- **An:** Es erscheint das Ausgabegerät „LMS: *Player*“ und wird zur Standardausgabe; der Player spielt, was der
  Rechner abspielt. Seine Warteschlange bleibt erhalten (LMS merkt sie sich, wie bei einer Durchsage).
- **Lautstärke:** Der Regler des Geräts (Lautstärke-Applet, Lautstärketasten, Mausrad) *ist* die Lautstärke des
  Players, in beide Richtungen. Er startet mit der Lautstärke, die der Player gerade hat.
- **Aus:** wieder die vorherige Ausgabe; der Player bekommt seine Warteschlange zurück und geht wieder aus, wenn
  er vorher aus war. Es bleibt kein Gerät, kein Prozess und kein offener Port.
- Wählt man im Lautstärke-Applet eine andere Ausgabe, ist die Funktion ebenfalls aus.
- **Jemand am Player** wählt etwas anderes, hält an oder schaltet ihn aus: lms-kontrol pausiert die Player auf
  dem Rechner, schaltet zurück auf die vorherige Ausgabe und meldet es; am Player wird nichts zurückgedreht.
  Ein Klick auf den Knopf holt ihn wieder.
- Ruhezustand des Rechners und Beenden von lms-kontrol schalten aus.

Der Player holt den Ton beim Rechner ab, wie einen Radiosender: Er muss den Rechner über das Netz erreichen
(TCP-Port 9300, belegt → der nächste freie; änderbar mit `speaker_port` in der ini). Eine Firewall auf dem
Rechner muss diesen Port für Server und Player öffnen. Die Adresse enthält ein zufälliges Kennwort je Einschalten.

**Verzögerung:** etwa 0,7–1 s (gemessen mit einer Squeezebox Touch). Musik und Radio stört das nicht;
Systemklänge kommen spät, Videos sind nicht lippensynchron.

## Mausrad und Tasten

Medientasten (Abspielen/Pause, Weiter, Zurück) laufen über MPRIS: Plasma schickt sie an den aktiven Player –
an den LMS, solange er spielt, an Audacious, solange das spielt.

**Lautstärketasten** schickt Plasma immer an die Systemlautstärke. Für ein Rad, das dem aktiven Player folgt:

1. `./install.sh --shortcuts` (oder `lms-kontrol --register-shortcuts`) legt die Tasten F16 und F17 (in KDE angezeigt als *Launch (7)* und *Launch (8)*) auf `media-volume up` / `down`
   (sichtbar und änderbar in Systemeinstellungen → Kurzbefehle → Befehle).
2. Das Rad z. B. mit [input-remapper](https://github.com/sezanzeb/input-remapper) auf **F16** (lauter) und
   **F17** (leiser) legen. Diese Tasten sind auf einem normalen Desktop frei (sie kommen als XF86Launch7/8 an).

`media-volume` fragt lms-kontrol über D-Bus. Aktiv ist lms-kontrol, wenn es spielt und kein anderer Player
später gestartet wurde, oder wenn nichts spielt und der LMS zuletzt gespielt hat. Dann ändert sich die
LMS-Lautstärke mit Plasma-Anzeige. Sonst löst das Skript KDEs eigenes „Lauter/Leiser“ aus – die
Systemlautstärke verhält sich genau wie mit den Tastaturtasten.

## Sprachen

Englisch, Deutsch, Spanisch, Französisch, Italienisch (die letzten drei als Beta, noch nicht von
Muttersprachlern geprüft). Die Sprache folgt dem System; Einstellungsdialog oder `--lang` überschreiben sie.
Menüs, die vom Server kommen (Bibliothek, Radio, Plugins), erscheinen in der Sprache des Servers.

## Einstellungen

`~/.config/lms-kontrol/lms-kontrol.ini` (schreibt der Einrichtungsdialog), siehe
[`config.example.ini`](config.example.ini). Protokoll: `~/.local/state/lms-kontrol/lms-kontrol.log`.

**Server mit Passwort:** Benutzernamen im Dialog eintragen. Das Passwort steht nie in einer Datei;
lms-kontrol liest es mit `secret-tool` (Paket `libsecret-tools`) aus dem Secret Service (KWallet, KeePassXC …):

```sh
secret-tool store --label="lms-kontrol" service lms-kontrol host <server> user <name>
```

## Grenzen

- Die automatische Serversuche (UDP-Broadcast) klappt nur im Subnetz des Servers; sonst Adresse eingeben.
- Favoriten-Ordner werden angezeigt, aber nicht geöffnet (nur oberste Ebene).
- Kein Spulen innerhalb eines Titels.
- Mausrad über dem Symbol im Systemabschnitt: Qt meldet dort keine Radbewegungen.
- Player als Lautsprecher: nur PipeWire (kein reines PulseAudio). WirePlumber merkt sich zuletzt gewählte
  Ausgaben; dort bleibt je Player ein Eintrag `lms_kontrol.<MAC>` stehen (ohne Wirkung, solange das Gerät fehlt).

## Lizenz

[GPL-3.0-or-later](LICENSE). © 2026 mpvd. Unabhängiges Projekt, nicht mit dem Lyrion-Projekt verbunden.
