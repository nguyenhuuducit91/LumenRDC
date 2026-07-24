"""Chọn backend GDK trước khi GTK kịp mở màn hình.

Tách riêng khỏi :mod:`lumenrdc_app.ui.embed` vì một lý do rất cụ thể:
``from gi.repository import Gtk`` **mở display ngay tại lúc import** (bản
override GTK 3 của PyGObject gọi ``Gtk.init_check`` khi nạp module). Đặt
``GDK_BACKEND`` sau import là vô tác dụng — GDK đã chọn xong backend rồi.

Vì vậy module này không được import ``gi`` dưới bất kỳ hình thức nào, để
``__main__`` gọi được nó ở dòng đầu tiên.
"""

from __future__ import annotations

import os

from . import env


def wants_embed() -> bool:
    """Có dùng chế độ nhúng phiên không.

    Mặc định **bật**: chỉ khi nhúng ta mới tự vẽ được thanh kết nối bằng GTK,
    dùng đúng font và màu của phần còn lại trong ứng dụng. Để FreeRDP mở cửa sổ
    riêng thì nó dựng floatbar của nó — không style được từ phía ta.

    Đặt ``LUMENRDC_EMBED=0`` để quay lại chế độ cửa sổ rời. Máy không có X11 hoặc
    thiếu ``Gtk.Socket`` thì :func:`lumenrdc_app.ui.embed.can_embed` tự lùi về chế
    độ đó.
    """
    value = env("EMBED").strip().lower()
    if value == "":
        return True
    return value not in ("0", "false", "no", "off")


def force_x11_if_requested() -> None:
    """Ép GDK dùng X11 khi cần nhúng phiên.

    Phải gọi **trước khi bất kỳ chỗ nào import ``gi.repository.Gtk``**. Chỉ ép
    khi có ``DISPLAY`` (tức có X server hoặc XWayland); không có thì để nguyên
    và phần nhúng tự vô hiệu.

    ``GDK_BACKEND=wayland`` sẵn có trong môi trường **cũng bị đè**. Nhiều phiên
    desktop đặt biến này cho toàn hệ thống, mà ``Gtk.Socket`` thì chỉ chạy dưới
    X11 — tôn trọng nó nghĩa là chế độ nhúng không bao giờ bật được trên
    Wayland, và người dùng lặng lẽ nhận lại floatbar của FreeRDP. Muốn giữ
    Wayland thì đặt ``LUMENRDC_EMBED=0``.
    """
    if not wants_embed():
        return
    if not os.environ.get("DISPLAY"):
        return
    backend = os.environ.get("GDK_BACKEND", "").strip().lower()
    if "x11" in [part.strip() for part in backend.split(",")]:
        return                      # đã chọn X11 rồi, không cần đụng vào
    os.environ["GDK_BACKEND"] = "x11"
