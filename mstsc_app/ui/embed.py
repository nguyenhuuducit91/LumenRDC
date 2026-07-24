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

from gi.repository import Gtk, Pango

# Tên máy dài thì cắt bớt ở cuối chứ không đẩy các nút ra khỏi thanh.
_ELLIPSIZE_END = Pango.EllipsizeMode.END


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


class ConnectionBar(Gtk.Box):
    """Thanh kết nối ở đỉnh cửa sổ phiên, dựng theo mstsc.

    Bố cục của mstsc: nút ghim bên trái, tên máy ở giữa, rồi thu nhỏ / phóng to
    / đóng bên phải. Nút bấm dùng icon symbolic của theme; nếu theme thiếu icon
    thì lùi về ký tự để thanh không bị trống chỗ.

    Font và màu do ``style.css`` quy định (lớp ``mstsc-connection-bar``) nên
    thanh dùng đúng bộ chữ với phần còn lại của ứng dụng.
    """

    def __init__(
        self,
        title: str,
        *,
        on_disconnect=None,
        on_minimize=None,
        on_toggle_fullscreen=None,
        pinned: bool = True,
        on_pin_toggled=None,
    ):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self._on_disconnect = on_disconnect
        self._on_minimize = on_minimize
        self._on_toggle_fullscreen = on_toggle_fullscreen
        self._on_pin_toggled = on_pin_toggled

        self.get_style_context().add_class("mstsc-connection-bar")

        self.pin = Gtk.ToggleButton()
        self.pin.add(_bar_icon("view-pin-symbolic", "\N{PUSHPIN}"))
        self.pin.set_active(pinned)
        self.pin.set_relief(Gtk.ReliefStyle.NONE)
        self.pin.set_tooltip_text("Pin the connection bar")
        self.pin.connect("toggled", self._on_pin)
        self.pack_start(self.pin, False, False, 0)

        self.title_label = Gtk.Label(label=title)
        self.title_label.set_ellipsize(_ELLIPSIZE_END)
        self.title_label.get_style_context().add_class("mstsc-connection-title")
        self.pack_start(self.title_label, True, True, 0)

        self._add_button(
            "window-close-symbolic", "\N{MULTIPLICATION SIGN}", "Close", self._disconnect,
            style_class="mstsc-close",
        )
        self._add_button(
            "view-fullscreen-symbolic", "\N{WHITE SQUARE}", "Restore", self._toggle_fullscreen
        )
        self._add_button(
            "window-minimize-symbolic", "\N{HORIZONTAL BAR}", "Minimize", self._minimize
        )

    def _add_button(self, icon_name, fallback, tooltip, handler, *, style_class=None):
        btn = Gtk.Button()
        btn.add(_bar_icon(icon_name, fallback))
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_tooltip_text(tooltip)
        if style_class:
            btn.get_style_context().add_class(style_class)
        btn.connect("clicked", lambda *_: handler())
        # pack_end nên nút thêm trước nằm ngoài cùng bên phải.
        self.pack_end(btn, False, False, 0)
        return btn

    def set_title(self, title: str) -> None:
        self.title_label.set_text(title)

    @property
    def pinned(self) -> bool:
        return self.pin.get_active()

    def _on_pin(self, button) -> None:
        if self._on_pin_toggled is not None:
            self._on_pin_toggled(button.get_active())

    def _minimize(self) -> None:
        if self._on_minimize is not None:
            self._on_minimize()

    def _toggle_fullscreen(self) -> None:
        if self._on_toggle_fullscreen is not None:
            self._on_toggle_fullscreen()

    def _disconnect(self) -> None:
        if self._on_disconnect is not None:
            self._on_disconnect()


def _bar_icon(icon_name: str, fallback: str) -> Gtk.Widget:
    """Icon symbolic của theme, lùi về một ký tự nếu theme không có."""
    theme = Gtk.IconTheme.get_default()
    if theme is not None and theme.has_icon(icon_name):
        return Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
    return Gtk.Label(label=fallback)


class SessionView(Gtk.Box):
    """Khung chứa một phiên nhúng: thanh kết nối + ô cắm cửa sổ FreeRDP.

    ``on_disconnect(view)`` được gọi khi người dùng bấm nút ngắt trên thanh kết
    nối. ``xid`` chỉ có sau khi widget được realize; phía gọi nên khởi chạy
    :class:`~mstsc_app.session.Session` trong callback ``on_ready``.
    """

    def __init__(
        self,
        title: str,
        *,
        on_disconnect=None,
        on_minimize=None,
        on_toggle_fullscreen=None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._on_disconnect = on_disconnect
        self._on_minimize = on_minimize

        self.bar = ConnectionBar(
            title,
            on_disconnect=self._disconnect,
            on_minimize=self._minimize,
            on_toggle_fullscreen=on_toggle_fullscreen,
        )
        self.pack_start(self.bar, False, False, 0)

        self.socket = Gtk.Socket()
        self.socket.set_hexpand(True)
        self.socket.set_vexpand(True)
        self.pack_start(self.socket, True, True, 0)

        # FreeRDP đóng cửa sổ con -> phiên kết thúc.
        self.socket.connect("plug-removed", self._on_plug_removed)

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
        if os.environ.get("MSTSC_DARK"):
            self.get_style_context().add_class("dark")
        self._on_disconnect = on_disconnect
        self._fullscreen = False

        self.view = SessionView(
            title,
            on_disconnect=lambda _v: self._disconnect(),
            on_minimize=lambda _v: self.iconify(),
            on_toggle_fullscreen=self._toggle_fullscreen,
        )
        self.add(self.view)
        # Đóng cửa sổ bằng nút của trình quản lý cửa sổ = ngắt phiên. Trả True để
        # không tự huỷ ngay; luồng kết thúc phiên sẽ dọn cửa sổ.
        self.connect("delete-event", lambda *_: (self._disconnect(), True)[1])

    @property
    def xid(self) -> int:
        return self.view.xid

    def _toggle_fullscreen(self) -> None:
        """Nút giữa trên thanh kết nối: phóng to / thu về cửa sổ, như mstsc."""
        self._fullscreen = not self._fullscreen
        if self._fullscreen:
            self.fullscreen()
        else:
            self.unfullscreen()

    def _disconnect(self) -> None:
        if self._on_disconnect is not None:
            self._on_disconnect(self)
