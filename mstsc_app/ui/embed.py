"""Nhúng phiên FreeRDP vào cửa sổ ứng dụng (Phase 4 — thử nghiệm, opt-in).

Mặc định mstsc-cho-Linux để FreeRDP mở cửa sổ riêng kèm `/floatbar` — đã rất
giống mstsc. Chế độ nhúng dựng thêm một thanh kết nối (connection bar) do ta tự
vẽ và đặt phiên ngay trong cửa sổ app, đúng cảm giác mstsc trên Windows.

**Ràng buộc kỹ thuật:** FreeRDP chỉ nhận `/parent-window:<XID>` khi cả hai chạy
dưới X11, và `Gtk.Socket` cũng chỉ hoạt động dưới X11. Trên phiên Wayland ta ép
`GDK_BACKEND=x11` cho cả tiến trình (qua XWayland) *trước khi* GTK mở màn hình —
xem :func:`force_x11_if_requested`. Nếu vì lý do gì không lấy được XID, phía gọi
phải tự lùi về chế độ cửa sổ rời (:func:`can_embed` trả False).

Bật bằng biến môi trường ``MSTSC_EMBED=1``.
"""

from __future__ import annotations

import os

from gi.repository import Gtk


def wants_embed() -> bool:
    """Người dùng có yêu cầu chế độ nhúng không (MSTSC_EMBED)."""
    value = os.environ.get("MSTSC_EMBED", "").strip().lower()
    return value not in ("", "0", "false", "no")


def force_x11_if_requested() -> None:
    """Ép GDK dùng X11 nếu chế độ nhúng được bật và chưa chọn backend.

    Phải gọi *trước khi* GTK mở display (trước ``Application.run``). Chỉ ép khi
    có ``DISPLAY`` (tức có X server hoặc XWayland); nếu không thì để nguyên, phần
    nhúng sẽ tự vô hiệu qua :func:`can_embed`.
    """
    if not wants_embed():
        return
    if os.environ.get("GDK_BACKEND"):
        return
    if os.environ.get("DISPLAY"):
        os.environ["GDK_BACKEND"] = "x11"


def backend_is_x11() -> bool:
    """Display hiện tại có phải X11 không (Gtk.Socket cần điều này)."""
    try:
        from gi.repository import Gdk

        display = Gdk.Display.get_default()
        return display is not None and type(display).__name__ == "X11Display"
    except Exception:
        return False


def socket_available() -> bool:
    """GTK build này có Gtk.Socket không (thiếu ở một số bản GTK tối giản)."""
    return hasattr(Gtk, "Socket")


def can_embed() -> bool:
    """Có đủ điều kiện để nhúng phiên vào cửa sổ không.

    Tất cả cùng đúng: người dùng bật MSTSC_EMBED, display là X11, và có
    Gtk.Socket. Sai bất kỳ điều nào thì phía gọi lùi về cửa sổ rời.
    """
    return wants_embed() and backend_is_x11() and socket_available()


class SessionView(Gtk.Box):
    """Khung chứa một phiên nhúng: thanh kết nối + ô cắm cửa sổ FreeRDP.

    ``on_disconnect(view)`` được gọi khi người dùng bấm nút ngắt trên thanh kết
    nối. ``xid`` chỉ có sau khi widget được realize; phía gọi nên khởi chạy
    :class:`~mstsc_app.session.Session` trong callback ``on_ready``.
    """

    def __init__(self, title: str, *, on_disconnect=None, on_minimize=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._on_disconnect = on_disconnect
        self._on_minimize = on_minimize

        self.pack_start(self._build_bar(title), False, False, 0)

        self.socket = Gtk.Socket()
        self.socket.set_hexpand(True)
        self.socket.set_vexpand(True)
        self.pack_start(self.socket, True, True, 0)

        # FreeRDP đóng cửa sổ con -> phiên kết thúc.
        self.socket.connect("plug-removed", self._on_plug_removed)

    def _build_bar(self, title: str) -> Gtk.Widget:
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("mstsc-connection-bar")
        bar.set_margin_start(6)
        bar.set_margin_end(6)
        bar.set_margin_top(3)
        bar.set_margin_bottom(3)

        label = Gtk.Label(label=title)
        label.set_xalign(0.0)
        bar.pack_start(label, True, True, 0)

        minimize = Gtk.Button.new_from_icon_name(
            "window-minimize-symbolic", Gtk.IconSize.MENU
        )
        minimize.set_tooltip_text("Thu nhỏ")
        minimize.set_relief(Gtk.ReliefStyle.NONE)
        minimize.connect("clicked", lambda *_: self._minimize())
        bar.pack_end(minimize, False, False, 0)

        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        close.set_tooltip_text("Ngắt kết nối")
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.connect("clicked", lambda *_: self._disconnect())
        bar.pack_end(close, False, False, 0)

        return bar

    @property
    def xid(self) -> int:
        """XID của ô cắm; 0 nếu chưa realize hoặc không phải X11."""
        try:
            return int(self.socket.get_id())
        except Exception:
            return 0

    def _minimize(self) -> None:
        if self._on_minimize is not None:
            self._on_minimize(self)

    def _disconnect(self) -> None:
        if self._on_disconnect is not None:
            self._on_disconnect(self)

    def _on_plug_removed(self, _socket) -> bool:
        # Trả True: giữ Gtk.Socket lại để ta tự dọn thay vì nó tự huỷ.
        if self._on_disconnect is not None:
            self._on_disconnect(self)
        return True


class SessionWindow(Gtk.Window):
    """Cửa sổ chứa một phiên nhúng.

    Tách khỏi cửa sổ chính để phần nhúng thử nghiệm không đụng tới hộp thoại
    kết nối, và để về sau dễ mở nhiều phiên (mỗi phiên một cửa sổ/ tab).
    ``on_disconnect(window)`` gọi khi người dùng bấm ngắt trên thanh kết nối.
    """

    def __init__(self, application, title: str, *, on_disconnect=None):
        super().__init__(title=title)
        if application is not None:
            self.set_application(application)
        self.set_default_size(1024, 768)
        from . import common as c

        c.apply_window_icon(self)
        self.get_style_context().add_class("mstsc")
        self._on_disconnect = on_disconnect

        self.view = SessionView(
            title,
            on_disconnect=lambda _v: self._disconnect(),
            on_minimize=lambda _v: self.iconify(),
        )
        self.add(self.view)
        # Đóng cửa sổ bằng nút của trình quản lý cửa sổ = ngắt phiên. Trả True để
        # không tự huỷ ngay; luồng kết thúc phiên sẽ dọn cửa sổ.
        self.connect("delete-event", lambda *_: (self._disconnect(), True)[1])

    @property
    def xid(self) -> int:
        return self.view.xid

    def _disconnect(self) -> None:
        if self._on_disconnect is not None:
            self._on_disconnect(self)
