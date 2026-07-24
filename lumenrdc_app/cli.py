"""Phân tích tham số dòng lệnh.

Cú pháp dùng dấu ``/`` với giá trị đi liền sau dấu hai chấm (``/v:server``) để
tương thích với các file lệnh RDP có sẵn. argparse không diễn tả được kiểu này
nên ta tự tách. Cú pháp GNU quen thuộc trên Linux (``--help``, ``--version``)
cũng được chấp nhận cho tiện.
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
    """Tham số sai — kèm thông báo để in ra rồi thoát."""


@dataclass
class Options:
    path: str | None = None             # file .rdp cần mở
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
    open_file: bool = False             # /open — mở thẳng hộp thoại chọn file
    help: bool = False                  # /? --help
    version: bool = False               # --version

    @property
    def auto_connect(self) -> bool:
        """Có máy chủ hoặc file thì kết nối ngay, không chờ bấm Connect."""
        return not self.edit and bool(self.server or self.path)


def _split(arg: str) -> tuple[str, str]:
    """Tách ``/v:host`` thành ("v", "host")."""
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

        # Đường dẫn tuyệt đối cũng bắt đầu bằng "/" — phân biệt bằng việc nó
        # trỏ tới một file có thật.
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
            # /restrictedAdmin: nối sang /restricted-admin của FreeRDP nếu bản
            # đang cài có cờ này (freerdp.build_args tự dò).
            opts.restricted_admin = True
        elif name == "public":
            opts.public = True
        elif name == "open":
            # Dùng cho desktop action "Open a connection file..." trên dock.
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
