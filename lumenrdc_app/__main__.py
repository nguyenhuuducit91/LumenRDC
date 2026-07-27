"""Entry point: ``python3 -m lumenrdc_app [file.rdp] [/v:server] ...``"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    from .cli import USAGE, CliError, parse

    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        options = parse(argv)
    except CliError as exc:
        print(f"lumenrdc: {exc}\n", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    if options.help:
        print(USAGE)
        return 0
    if options.version:
        from . import APP_BRAND, __version__

        print(f"{APP_BRAND} {__version__}")
        return 0

    # MUST come before any gi import: "from gi.repository import Gtk" opens the
    # display at import time, so setting GDK_BACKEND after that is too late. The
    # backend module deliberately avoids touching gi so it can be called here.
    from . import backend

    backend.force_x11_if_requested()

    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401
    except (ImportError, ValueError):
        print(
            "lumenrdc: GTK 3 for Python is missing.\n"
            "Install it with:\n    sudo apt install python3-gi gir1.2-gtk-3.0",
            file=sys.stderr,
        )
        return 1

    from .ui.app import Application

    # Gtk.Application parses argv GNU-style and would choke on the "/v:..."
    # syntax, so we've already parsed the arguments and pass it nothing.
    return Application(options).run([])


if __name__ == "__main__":
    raise SystemExit(main())
