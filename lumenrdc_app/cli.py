"""Command-line argument parsing.

The syntax uses ``/`` with the value right after a colon (``/v:server``) to be
compatible with existing RDP command files. argparse can't express this, so we
split it ourselves. The familiar GNU style on Linux (``--help``, ``--version``)
is also accepted for convenience.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

USAGE = """\
Usage: lumenrdc [<connection file>] [/v:<server[:port]>] [options]

  <connection file>  the .rdp file to open
  /v:<server>        computer to connect to, with a port if not 3389
  /f                 start the session in full screen
  /w:<width>         width of the session window, in pixels
  /h:<height>        height of the session window, in pixels
  /span              span the session across monitors placed side by side
  /multimon          use all monitors for the session
  /admin             connect to the admin session of the server
  /restrictedAdmin   connect in Restricted Admin mode (no password sent)
  /prompt            always ask for credentials
  /public            public mode: do not save passwords or history
  /edit <file>       open an .rdp file for editing without connecting
  /open              start with the "Open a saved connection" dialog
  /?                 show this help
"""


class CliError(ValueError):
    """A bad argument — carries a message to print before exiting."""


@dataclass
class Options:
    path: str | None = None             # .rdp file to open
    server: str | None = None           # /v:
    fullscreen: bool | None = None      # /f
    width: int | None = None            # /w:
    height: int | None = None           # /h:
    span: bool = False                  # /span
    multimon: bool = False              # /multimon
    admin: bool = False                 # /admin
    restricted_admin: bool = False      # /restrictedAdmin
    prompt: bool = False                # /prompt
    public: bool = False                # /public
    edit: bool = False                  # /edit
    open_file: bool = False             # /open — open the file chooser directly
    help: bool = False                  # /? --help
    version: bool = False               # --version

    @property
    def auto_connect(self) -> bool:
        """With a server or a file, connect right away without waiting for Connect."""
        return not self.edit and bool(self.server or self.path)


def _split(arg: str) -> tuple[str, str]:
    """Split ``/v:host`` into ("v", "host")."""
    body = arg[1:]
    name, sep, value = body.partition(":")
    return name.lower(), (value if sep else "")


def parse(argv: list[str]) -> Options:
    opts = Options()
    i = 0
    while i < len(argv):
        arg = argv[i]
        i += 1
        if arg in ("--help", "-h", "-?", "/?"):
            opts.help = True
            continue
        if arg == "--version":
            opts.version = True
            continue
        if arg == "--open":
            opts.open_file = True
            continue
        if not arg.startswith("/"):
            if opts.path is not None:
                raise CliError(f"Only one file can be opened at a time: {arg}")
            opts.path = os.path.abspath(os.path.expanduser(arg))
            continue

        # An absolute path also starts with "/" — tell them apart by whether it
        # points at a file that actually exists.
        if os.path.isfile(arg):
            if opts.path is not None:
                raise CliError(f"Only one file can be opened at a time: {arg}")
            opts.path = os.path.abspath(arg)
            continue

        name, value = _split(arg)
        if name == "v":
            if not value:
                raise CliError("Missing server name after /v:")
            opts.server = value
        elif name == "f":
            opts.fullscreen = True
        elif name == "w":
            opts.width = _positive_int(value, "/w")
        elif name == "h":
            opts.height = _positive_int(value, "/h")
        elif name == "span":
            opts.span = True
        elif name == "multimon":
            opts.multimon = True
        elif name == "admin":
            opts.admin = True
        elif name == "prompt":
            opts.prompt = True
        elif name == "restrictedadmin":
            # /restrictedAdmin: maps to FreeRDP's /restricted-admin if the
            # installed build has that flag (freerdp.build_args probes for it).
            opts.restricted_admin = True
        elif name == "public":
            opts.public = True
        elif name == "open":
            # Used by the dock's "Open a connection file..." desktop action.
            opts.open_file = True
        elif name == "edit":
            opts.edit = True
            if value:
                opts.path = os.path.abspath(os.path.expanduser(value))
            elif i < len(argv):
                opts.path = os.path.abspath(os.path.expanduser(argv[i]))
                i += 1
            else:
                raise CliError("/edit needs an .rdp file")
        else:
            raise CliError(f"Unrecognized option: {arg}")

    if opts.width and not opts.height or opts.height and not opts.width:
        raise CliError("/w and /h must be used together.")
    return opts


def _positive_int(value: str, flag: str) -> int:
    if not value.isdigit() or int(value) <= 0:
        raise CliError(f"{flag} needs a positive number of pixels.")
    return int(value)
