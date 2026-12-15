# SPDX-FileCopyrightText: 2026 mpvd
# SPDX-License-Identifier: GPL-3.0-or-later
"""Program start, tray icon, and the glue between server, window and desktop."""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import signal
import sys

from . import APP_NAME, __version__
from . import config as config_module

log = logging.getLogger("lms_kontrol")

COMMANDS = ("toggle", "play", "pause", "stop", "next", "prev", "vol", "volume-key", "show", "status", "speaker",
            "quit")
COMMAND_HELP = """commands (sent to the running program, or done directly if it does not run):
  toggle | play | pause | stop     playback
  next | prev                      next/previous favorite while a favorite or radio plays, else track
  vol +3 | vol -3 | vol 40         change or set the volume
  volume-key up|down               mouse wheel: LMS volume if lms-kontrol is the active player
                                   (exit code 1 = not handled, so the caller changes the system volume)
  show                             show the window
  status                           print what plays
  speaker on|off|toggle|status     this computer's sound on the player (needs the running program)
  quit                             end the running program
"""


def setup_logging(verbose: bool) -> None:
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    stream = logging.StreamHandler()
    stream.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    stream.setLevel(logging.DEBUG if verbose else logging.WARNING)
    root.addHandler(stream)
    try:
        directory = config_module.state_dir()
        directory.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(directory / "lms-kontrol.log", maxBytes=256_000,
                                                       backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    except OSError:
        pass


def parse_args(argv):
    parser = argparse.ArgumentParser(prog=APP_NAME, description="Remote control for Lyrion Music Server (LMS).",
                                     epilog=COMMAND_HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="*", metavar="COMMAND", help="optional command, see below")
    parser.add_argument("--setup", action="store_true", help="choose server and player again")
    parser.add_argument("--hidden", action="store_true", help="start in the tray without showing the window")
    parser.add_argument("--autostart", action="store_true", help=argparse.SUPPRESS)  # login: like --hidden
    parser.add_argument("--config", metavar="FILE", help="other settings file")
    parser.add_argument("--lang", metavar="CODE", help="language of the interface: en, de, es, fr, it")
    parser.add_argument("--register-shortcuts", action="store_true",
                        help="bind the media-volume script to F16/F17 in KDE (for a mouse wheel)")
    parser.add_argument("--unregister-shortcuts", action="store_true", help="remove those KDE shortcuts again")
    parser.add_argument("--unpin", action="store_true", help=argparse.SUPPRESS)          # used by uninstall.sh
    parser.add_argument("-v", "--verbose", action="store_true", help="more log output")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    from . import i18n
    i18n.set_language(args.lang or config_module.load(args.config).language)
    if args.command and args.command[0] not in COMMANDS:
        print(f"Unknown command: {args.command[0]}\n\n{COMMAND_HELP}", file=sys.stderr)
        return 2

    if args.register_shortcuts or args.unregister_shortcuts:
        from . import shortcuts
        return shortcuts.main(register=args.register_shortcuts)

    if args.unpin:
        from PyQt6.QtCore import QCoreApplication
        QCoreApplication(sys.argv[:1])
        from . import session
        if session.pinned():
            session.set_pinned(False)
        return 0

    if args.command:
        # Quick path: no Qt widgets. Ask a running instance first, otherwise talk to the server directly.
        from PyQt6.QtCore import QCoreApplication
        QCoreApplication(sys.argv[:1])
        from .desktop import call_running
        answer = call_running(args.command)
        if answer is not None:
            if answer.startswith("error"):
                print(answer, file=sys.stderr)
                return 1
            if answer == "not handled":
                return 1
            if answer:
                print(answer)
            return 0
        if args.command[0] in ("volume-key", "show", "speaker"):
            if args.command[0] == "speaker":
                print("lms-kontrol does not run", file=sys.stderr)
            return 1
        if args.command[0] == "quit":
            return 0                                   # nothing runs, nothing to end
        from .oneshot import run
        return run(config_module.load(args.config), args.command)

    setup_logging(args.verbose)
    from .application import Application
    return Application(args).run()


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    sys.exit(main())

