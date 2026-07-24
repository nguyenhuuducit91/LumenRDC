"""Điểm khởi động: ``python3 -m mstsc_app [file.rdp] [/v:server] ...``"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    from .cli import USAGE, CliError, parse

    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        options = parse(argv)
    except CliError as exc:
        print(f"mstsc: {exc}\n", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    if options.help:
        print(USAGE)
        return 0
    if options.version:
        from . import __version__

        print(f"mstsc {__version__}")
        return 0

    # PHẢI đứng trước mọi import gi: "from gi.repository import Gtk" mở display
    # ngay lúc import, đặt GDK_BACKEND sau đó là quá muộn. Module backend cố
    # tình không đụng tới gi để gọi được ở đây.
    from . import backend

    backend.force_x11_if_requested()

    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401
    except (ImportError, ValueError):
        print(
            "mstsc: GTK 3 for Python is missing.\n"
            "Install it with:\n    sudo apt install python3-gi gir1.2-gtk-3.0",
            file=sys.stderr,
        )
        return 1

    from .ui.app import Application

    # Gtk.Application tự phân tích argv theo kiểu GNU và sẽ báo lỗi với cú
    # pháp "/v:..." của mstsc, nên ta đã tách tham số xong và không đưa gì cho nó.
    return Application(options).run([])


if __name__ == "__main__":
    raise SystemExit(main())
