#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Installs lms-kontrol for the current user (no root needed). Running it again updates the installation.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: ./install.sh [--shortcuts]
  --shortcuts   bind the keys F16/F17 (e.g. from input-remapper) to media-volume up/down in KDE,
                for a mouse wheel that changes the LMS volume when lms-kontrol plays, else the system volume
USAGE
}

shortcuts=0
for argument in "$@"; do
  case "$argument" in
    --shortcuts) shortcuts=1 ;;
    -h | --help) usage; exit 0 ;;
    *) echo "Unknown option: $argument" >&2; usage >&2; exit 2 ;;
  esac
done

here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
app_dir="$data_home/lms-kontrol"
bin_dir="$HOME/.local/bin"
desktop_file="$data_home/applications/lms-kontrol.desktop"
icon="$data_home/icons/hicolor/scalable/apps/lms-kontrol.svg"
python=/usr/bin/python3   # the system Python: it has to match the system's Qt

# --- requirements (checked by really loading them)
if ! "$python" -I -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
  echo "Missing: Python 3.10 or newer as $python" >&2
  exit 1
fi
if ! "$python" -I -c 'from PyQt6 import QtDBus, QtNetwork, QtWidgets' 2>/dev/null; then
  echo "Missing: PyQt6 with QtWidgets, QtNetwork and QtDBus" >&2
  echo "         (Debian/Ubuntu: sudo apt install python3-pyqt6)" >&2
  exit 1
fi
plasma_version="$(plasmashell --version 2>/dev/null | grep -oE '[0-9]+(\.[0-9]+)*' | head -n1 || true)"
if [ -n "$plasma_version" ] && [ "${plasma_version%%.*}" -lt 6 ]; then
  echo "Note: this is KDE Plasma $plasma_version (e.g. Kubuntu 24.04), but lms-kontrol is made for Plasma 6." >&2
  echo "      Window, tray and command line should work; tray only, opacity, docking and pinning to the" >&2
  echo "      task bar need Plasma 6 and are greyed out or may not work." >&2
fi
if ! command -v busctl >/dev/null; then
  echo "Note: busctl (systemd) is missing, so the media-volume script will only change the system volume." >&2
fi

# --- files
mkdir -p "$app_dir" "$bin_dir" "$(dirname "$desktop_file")"
rm -rf "${app_dir:?}/lms_kontrol"
cp -r "$here/lms_kontrol" "$app_dir/"
find "$app_dir/lms_kontrol" -name '__pycache__' -type d -prune -exec rm -rf {} +
install -m755 "$here/lms-kontrol" "$app_dir/lms-kontrol"
install -m755 "$here/extras/media-volume" "$app_dir/media-volume"
ln -sfn "$app_dir/lms-kontrol" "$bin_dir/lms-kontrol"
ln -sfn "$app_dir/media-volume" "$bin_dir/media-volume"
install -Dm644 "$here/data/lms-kontrol.svg" "$icon"

write_desktop() {   # $1 = file
  cat > "$1.new" <<DESKTOP
[Desktop Entry]
Type=Application
Name=lms-kontrol
GenericName=LMS Remote Control
GenericName[de]=LMS-Fernbedienung
Comment=Control Lyrion Music Server players: browse, radio search, favorites
Comment[de]=Lyrion-Music-Server-Player steuern: durchsuchen, Radiosuche, Favoriten
Exec=$bin_dir/lms-kontrol
Icon=lms-kontrol
Terminal=false
Categories=AudioVideo;Audio;Player;Qt;
Keywords=LMS;Lyrion;Squeezebox;Squeezer;Radio;
StartupNotify=false
SingleMainWindow=true
DESKTOP
  mv "$1.new" "$1"
}
write_desktop "$desktop_file"

# --- let the desktop know
if command -v desktop-file-validate >/dev/null; then desktop-file-validate "$desktop_file" || true; fi
if command -v kbuildsycoca6 >/dev/null; then kbuildsycoca6 >/dev/null 2>&1 || true; fi
if command -v dbus-send >/dev/null; then
  dbus-send --session --type=signal /KIconLoader org.kde.KIconLoader.iconChanged int32:0 2>/dev/null || true
fi

if [ "$shortcuts" = 1 ]; then
  "$bin_dir/lms-kontrol" --register-shortcuts
fi

echo "Installed: $bin_dir/lms-kontrol"
case ":$PATH:" in
  *":$bin_dir:"*) ;;
  *) echo "Note: $bin_dir is not in your PATH; the menu entry works anyway." ;;
esac
echo "Start it from the application menu or with: lms-kontrol (autostart and task bar: in its settings)"
