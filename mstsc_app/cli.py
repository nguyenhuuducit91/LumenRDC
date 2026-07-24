"""Phân tích tham số dòng lệnh theo cú pháp của mstsc.exe.

mstsc dùng dấu ``/`` chứ không phải ``-``, và tham số đi liền sau dấu hai
chấm (``/v:server``). argparse không diễn tả được kiểu này nên ta tự tách.
Cú pháp GNU quen thuộc trên Linux (``--help``, ``--version``) cũng được
chấp nhận cho tiện.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

USAGE = """\
Cách dùng: mstsc [<file kết nối>] [/v:<máy chủ[:cổng]>] [tuỳ chọn]

  <file kết nối>   file .rdp cần mở
  /v:<máy chủ>     máy tính cần kết nối, kèm cổng nếu khác 3389
  /f               mở phiên ở chế độ toàn màn hình
  /w:<rộng>        chiều rộng cửa sổ phiên, tính bằng điểm ảnh
  /h:<cao>         chiều cao cửa sổ phiên, tính bằng điểm ảnh
  /span            trải phiên qua nhiều màn hình xếp ngang nhau
  /multimon        dùng toàn bộ màn hình cho phiên
  /admin           kết nối tới phiên quản trị của máy chủ
  /restrictedAdmin kết nối ở chế độ Restricted Admin (không gửi mật khẩu)
  /prompt          luôn hỏi lại thông tin đăng nhập
  /public          chế độ công cộng: không lưu mật khẩu và lịch sử
  /edit <file>     mở file .rdp để chỉnh sửa, không kết nối
  /?               hiện phần trợ giúp này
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
    help: bool = False                  # /? --help
    version: bool = False               # --version

    @property
    def auto_connect(self) -> bool:
        """mstsc kết nối ngay khi được chỉ định máy chủ hoặc file."""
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
        if not arg.startswith("/"):
            if opts.path is not None:
                raise CliError(f"Chỉ mở được một file mỗi lần: {arg}")
            opts.path = os.path.abspath(os.path.expanduser(arg))
            continue

        # Đường dẫn tuyệt đối cũng bắt đầu bằng "/" — phân biệt bằng việc nó
        # trỏ tới một file có thật.
        if os.path.isfile(arg):
            if opts.path is not None:
                raise CliError(f"Chỉ mở được một file mỗi lần: {arg}")
            opts.path = os.path.abspath(arg)
            continue

        name, value = _split(arg)
        if name == "v":
            if not value:
                raise CliError("Thiếu tên máy chủ sau /v:")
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
        elif name == "edit":
            opts.edit = True
            if value:
                opts.path = os.path.abspath(os.path.expanduser(value))
            elif i < len(argv):
                opts.path = os.path.abspath(os.path.expanduser(argv[i]))
                i += 1
            else:
                raise CliError("/edit cần một file .rdp")
        else:
            raise CliError(f"Tham số không nhận ra: {arg}")

    if opts.width and not opts.height or opts.height and not opts.width:
        raise CliError("/w và /h phải đi cùng nhau.")
    return opts


def _positive_int(value: str, flag: str) -> int:
    if not value.isdigit() or int(value) <= 0:
        raise CliError(f"{flag} cần một số điểm ảnh dương.")
    return int(value)
