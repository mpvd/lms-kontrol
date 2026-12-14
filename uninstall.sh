#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Removes lms-kontrol. Your settings in ~/.config/lms-kontrol stay unless you pass --purge.
set -euo pipefail

purge=0
[ "${1:-}" = "--purge" ] && purge=1

data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"

if [ -x "$HOME/.local/bin/lms-kontrol" ]; then
  "$HOME/.local/bin/lms-kontrol" --unregister-shortcuts >/dev/null 2>&1 || true
  "$HOME/.local/bin/lms-kontrol" --unpin >/dev/null 2>&1 || true
fi
# ask a running instance to quit (MPRIS Quit)
busctl --user --timeout=3 call org.mpris.MediaPlayer2.lms_kontrol /org/mpris/MediaPlayer2 \
  org.mpris.MediaPlayer2 Quit >/dev/null 2>&1 || true
rm -f "$HOME/.local/bin/lms-kontrol" "$HOME/.local/bin/media-volume" \
  "$data_home/applications/lms-kontrol.desktop" "$config_home/autostart/lms-kontrol.desktop" \
  "$data_home/icons/hicolor/scalable/apps/lms-kontrol.svg"
rm -rf "${data_home:?}/lms-kontrol"
if [ "$purge" = 1 ]; then
  rm -rf "${config_home:?}/lms-kontrol" "${state_home:?}/lms-kontrol"
fi
if command -v kbuildsycoca6 >/dev/null; then kbuildsycoca6 >/dev/null 2>&1 || true; fi
if [ "$purge" = 1 ]; then
  echo "lms-kontrol removed. Settings deleted too."
else
  echo "lms-kontrol removed. Settings kept in $config_home/lms-kontrol (--purge removes them)."
fi
