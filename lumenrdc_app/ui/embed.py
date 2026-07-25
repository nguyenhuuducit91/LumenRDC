"""Nhúng phiên FreeRDP vào cửa sổ ứng dụng (Phase 4 — thử nghiệm, opt-in).

Mặc định mstsc-cho-Linux để FreeRDP mở cửa sổ riêng kèm `/floatbar` — đã rất
giống mstsc. Chế độ nhúng dựng thêm một thanh kết nối (connection bar) do ta tự
vẽ và đặt phiên ngay trong cửa sổ app, đúng cảm giác mstsc trên Windows.

**Ràng buộc kỹ thuật:** FreeRDP chỉ nhận `/parent-window:<XID>` khi cả hai chạy
dưới X11, và `Gtk.Socket` cũng chỉ hoạt động dưới X11. Trên phiên Wayland ta ép
`GDK_BACKEND=x11` cho cả tiến trình (qua XWayland) *trước khi* GTK mở màn hình —
xem :func:`force_x11_if_requested`. Nếu vì lý do gì không lấy được XID, phía gọi
phải tự lùi về chế độ cửa sổ rời (:func:`can_embed` trả False).

Bật bằng biến môi trường ``LUMENRDC_EMBED=1``.
"""

from __future__ import annotations

import os

from gi.repository import Gdk, GLib, Gtk, Pango

from .. import backend as _backend

# Tên máy dài thì cắt bớt ở cuối chứ không đẩy các nút ra khỏi thanh.
_ELLIPSIZE_END = Pango.EllipsizeMode.END


# Hai hàm này sống ở lumenrdc_app.backend — module đó không import gi, nên
# __main__ gọi được trước khi GTK mở display. Nhắc lại tên ở đây cho những chỗ
# gọi cũ (và cho test) khỏi phải biết chuyện tách module.
wants_embed = _backend.wants_embed
force_x11_if_requested = _backend.force_x11_if_requested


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
    """Có đủ điều kiện kỹ thuật để nhúng phiên vào cửa sổ không.

    Tất cả cùng đúng: người dùng bật LUMENRDC_EMBED, display là X11, và có
    Gtk.Socket. Sai bất kỳ điều nào thì phía gọi lùi về cửa sổ rời.
    """
    return wants_embed() and backend_is_x11() and socket_available()


def should_embed(settings) -> bool:
    """Có nên nhúng **phiên này** không.

    Ngoài điều kiện kỹ thuật còn một ràng buộc về tính năng: **"Use all my
    monitors" và chế độ nhúng loại trừ nhau.** Khi có ``/parent-window``,
    FreeRDP lấy kích thước cửa sổ cha làm màn hình duy nhất và bỏ qua bố cục
    nhiều màn hình — muốn phiên trải ra mọi màn hình thì phải để FreeRDP tự mở
    cửa sổ của nó. Tính năng thắng phần thẩm mỹ: gặp multimon thì không nhúng,
    đổi lại thanh kết nối là floatbar của FreeRDP.
    """
    return can_embed() and not settings.use_multimon


class ConnectionBar(Gtk.Box):
    """Thanh kết nối ở đỉnh cửa sổ phiên, dựng theo mstsc.

    Bố cục của mstsc: nút ghim bên trái, tên máy ở giữa, rồi thu nhỏ / phóng to
    / đóng bên phải. Nút bấm dùng icon symbolic của theme; nếu theme thiếu icon
    thì lùi về ký tự để thanh không bị trống chỗ.

    Font và màu do ``style.css`` quy định (lớp ``lumen-connection-bar``) nên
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
        allow_fullscreen: bool = True,
    ):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self._on_disconnect = on_disconnect
        self._on_minimize = on_minimize
        self._on_toggle_fullscreen = on_toggle_fullscreen
        self._on_pin_toggled = on_pin_toggled
        self._fullscreen_state = False

        self.get_style_context().add_class("lumen-connection-bar")

        # Ghim bên trái, ba nút cửa sổ bên phải, tên máy ở giữa. Hai bên nằm
        # trong một SizeGroup nên rộng bằng nhau — nếu không, phần giữa lệch về
        # phía ghim và chữ không nằm đúng tâm thanh.
        left = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        right = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        sides = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        sides.add_widget(left)
        sides.add_widget(right)

        self.pin = Gtk.ToggleButton()
        self.pin.add(_bar_icon("view-pin-symbolic", "\N{PUSHPIN}"))
        self.pin.set_active(pinned)
        self.pin.set_relief(Gtk.ReliefStyle.NONE)
        self.pin.set_tooltip_text("Pin the connection bar")
        self.pin.connect("toggled", self._on_pin)
        left.pack_start(self.pin, False, False, 0)
        self.pack_start(left, False, False, 0)

        self.title_label = Gtk.Label(label=title)
        self.title_label.set_ellipsize(_ELLIPSIZE_END)
        self.title_label.set_max_width_chars(60)
        self.title_label.set_xalign(0.5)
        # Tên có thể bị cắt "…" khi thanh hẹp; tooltip cho xem đầy đủ.
        self.title_label.set_tooltip_text(title)
        self.title_label.get_style_context().add_class("lumen-connection-title")
        # Nhấn đúp tên máy = bật/tắt toàn màn hình, đúng như nhấn đúp thanh tiêu
        # đề cửa sổ. Bọc trong EventBox vì Gtk.Label không nhận sự kiện chuột.
        if allow_fullscreen:
            title_box = Gtk.EventBox()
            title_box.add(self.title_label)
            title_box.connect("button-press-event", self._on_title_click)
            self.pack_start(title_box, True, True, 0)
        else:
            self.pack_start(self.title_label, True, True, 0)

        self.pack_end(right, False, False, 0)
        self.close_btn = self._add_button(
            right, "window-close-symbolic", "\N{MULTIPLICATION SIGN}", "Close",
            self._disconnect, style_class="lumen-close",
        )
        # Nút toàn màn hình chỉ có ở chế độ nhúng, nơi cửa sổ phiên là của ta.
        # Khi FreeRDP tự sở hữu cửa sổ (bật "Use all my monitors") thì không
        # cách nào bên ngoài đảo được chế độ toàn màn hình của nó một cách chắc
        # chắn — xem allow_fullscreen bên dưới. Thà không có nút còn hơn có một
        # nút bấm không ăn.
        self.fullscreen_btn = None
        if allow_fullscreen:
            self.fullscreen_btn = self._add_button(
                right, "view-fullscreen-symbolic", "\N{WHITE SQUARE}",
                "Full screen (Ctrl+Alt+Enter)",
                self._toggle_fullscreen,
            )
        self._add_button(
            right, "window-minimize-symbolic", "\N{HORIZONTAL BAR}", "Minimize",
            self._minimize,
        )

    def set_fullscreen_state(self, is_fullscreen: bool) -> None:
        """Đổi icon nút giữa theo trạng thái thật của cửa sổ.

        Trạng thái lấy từ ``window-state-event`` chứ không phải từ một cờ tự
        đếm, nên bấm F11 hay dùng nút của trình quản lý cửa sổ vẫn khớp.
        Chỉ đổi **nội dung** của icon, tuyệt đối không thay widget con của nút.
        Chế độ không nhúng dò trạng thái cửa sổ FreeRDP theo chu kỳ và gọi hàm
        này liên tục; tháo widget con ra rồi lắp lại giữa lúc người dùng đang
        nhấn thì GTK mất luôn cú nhấn đó — nút bấm mãi không ăn.
        """
        if self.fullscreen_btn is None or is_fullscreen == self._fullscreen_state:
            return
        self._fullscreen_state = is_fullscreen
        name = "view-restore-symbolic" if is_fullscreen else "view-fullscreen-symbolic"
        icon = self.fullscreen_btn.get_child()
        if isinstance(icon, Gtk.Image):
            icon.set_from_icon_name(name, Gtk.IconSize.MENU)
        elif isinstance(icon, Gtk.Label):
            icon.set_text("\N{WHITE SQUARE}")
        self.fullscreen_btn.set_tooltip_text(
            "Restore down" if is_fullscreen else "Full screen"
        )

    def _add_button(self, box, icon_name, fallback, tooltip, handler, *,
                    style_class=None):
        btn = Gtk.Button()
        btn.add(_bar_icon(icon_name, fallback))
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_tooltip_text(tooltip)
        if style_class:
            btn.get_style_context().add_class(style_class)
        btn.connect("clicked", lambda *_: handler())
        # pack_end nên nút thêm trước nằm ngoài cùng bên phải.
        box.pack_end(btn, False, False, 0)
        return btn

    def set_title(self, title: str) -> None:
        self.title_label.set_text(title)

    @property
    def pinned(self) -> bool:
        return self.pin.get_active()

    def set_pin_handler(self, handler) -> None:
        """Ai chứa thanh thì tự quyết định làm gì khi bỏ ghim."""
        self._on_pin_toggled = handler

    def _on_pin(self, button) -> None:
        if self._on_pin_toggled is not None:
            self._on_pin_toggled(button.get_active())

    def _minimize(self) -> None:
        if self._on_minimize is not None:
            self._on_minimize()

    def _toggle_fullscreen(self) -> None:
        if self._on_toggle_fullscreen is not None:
            self._on_toggle_fullscreen()

    def _on_title_click(self, _widget, event) -> bool:
        # Chỉ phản ứng với nhấn đúp chuột trái, giống nhấn đúp thanh tiêu đề.
        if event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS and event.button == 1:
            self._toggle_fullscreen()
            return True
        return False

    def _disconnect(self) -> None:
        if self._on_disconnect is not None:
            self._on_disconnect()


def _bar_icon(icon_name: str, fallback: str) -> Gtk.Widget:
    """Icon symbolic của theme, lùi về một ký tự nếu theme không có."""
    theme = Gtk.IconTheme.get_default()
    if theme is not None and theme.has_icon(icon_name):
        return Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
    return Gtk.Label(label=fallback)


class ConnectionBarWindow(Gtk.Window):
    """Thanh kết nối trong một cửa sổ riêng, nổi trên cửa sổ phiên.

    **Vì sao phải là cửa sổ riêng:** FreeRDP cắm cửa sổ X11 của nó vào
    ``Gtk.Socket``, mà cửa sổ X11 con luôn được vẽ *đè lên* mọi widget GTK cùng
    toplevel. Để thanh nằm trong cùng cửa sổ với ô cắm thì khi FreeRDP nở rộng
    (lúc chuyển toàn màn hình, hoặc khi ``+dynamic-resolution`` đổi cỡ) nó phủ
    lên thanh: thanh vẫn thấy nhưng chuột bấm vào lại rơi xuống cửa sổ FreeRDP,
    nên nút chỉ ăn lần đầu. Một toplevel riêng thì không bao giờ bị phủ.

    Đây cũng đúng cách mstsc làm: connection bar của nó là một cửa sổ riêng.

    Bỏ ghim thì thanh trượt lên gần hết, chừa một vạch mỏng; rê chuột vào vạch
    đó là nó trượt xuống lại.
    """

    SLIVER = 3          # số điểm ảnh còn ló ra khi thanh đã thu lên

    def __init__(self, parent: Gtk.Window | None, bar: ConnectionBar, *, anchor=None):
        """``parent`` là cửa sổ phiên nhúng, hoặc None khi bám cửa sổ FreeRDP.

        ``anchor()`` trả về ``(x, y, rộng)`` của vùng cần bám — dùng cho chế độ
        không nhúng, nơi ta không có widget GTK nào cho cửa sổ đó.
        """
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.bar = bar
        self._parent = parent
        self._anchor = anchor

        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        # DOCK chứ không phải UTILITY: mutter ép cửa sổ thường nằm trong vùng
        # làm việc, nên thanh bị đẩy xuống dưới thanh panel (y=32) thay vì sát
        # mép trên, và lúc bỏ ghim cũng không trượt lên âm được. Cửa sổ kiểu
        # dock thì đặt ở đâu cũng được và vẫn nổi trên cửa sổ toàn màn hình.
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_keep_above(True)
        # Không nhận focus: gõ phím vẫn đi thẳng vào phiên từ xa, nhưng nút bấm
        # thì vẫn ăn chuột bình thường.
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        if parent is not None:
            self.set_transient_for(parent)
        from . import common as c

        c.apply_theme_class(self)
        self.get_style_context().add_class("lumen-connection-window")

        # Nền trong suốt để hai góc dưới bo tròn không lòi ra nền xám của cửa
        # sổ. Không có compositor thì bỏ qua, góc chỉ hơi vuông.
        screen = self.get_screen()
        visual = screen.get_rgba_visual() if screen is not None else None
        if visual is not None and screen.is_composited():
            self.set_visual(visual)
            self.set_app_paintable(True)

        self.add(bar)
        bar.set_pin_handler(self._on_pin_toggled)

        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("enter-notify-event", self._on_enter)
        self.connect("leave-notify-event", self._on_leave)

        # Cửa sổ phiên đổi vị trí / kích thước / trạng thái thì thanh bám theo.
        if parent is not None:
            parent.connect("configure-event", lambda *_: (self.reposition(), False)[1])
            parent.connect("window-state-event", self._on_parent_state)
            parent.connect("hide", lambda *_: self.hide())
            parent.connect("destroy", lambda *_: self.destroy())

    # ------------------------------------------------------------------ vị trí

    def _target(self) -> tuple[int, int, int] | None:
        """(x, y, rộng) của vùng thanh phải bám vào."""
        if self._anchor is not None:
            return self._anchor()
        if self._parent is None:
            return None
        gdk_parent = self._parent.get_window()
        if gdk_parent is None:
            return None
        ok, px, py = gdk_parent.get_origin()
        if not ok:
            return None
        return px, py, gdk_parent.get_width()

    def reposition(self) -> None:
        """Đặt thanh vào giữa mép trên của vùng đang bám."""
        target = self._target()
        if target is None or not self.get_visible():
            return
        px, py, pw = target
        width, height = self.get_size()
        x = px + max(0, (pw - width) // 2)
        y = py if self._shown else py - (height - self.SLIVER)
        self.move(x, y)

    @property
    def _shown(self) -> bool:
        """Thanh đang ở vị trí đầy đủ, hay đã thu lên còn một vạch."""
        return self.bar.pinned or self._peeking

    # --------------------------------------------------------------- ghim / ẩn

    _peeking = False

    def _on_pin_toggled(self, _pinned: bool) -> None:
        self._peeking = False
        self.reposition()

    def _on_enter(self, *_args) -> bool:
        if not self.bar.pinned and not self._peeking:
            self._peeking = True
            self.reposition()
        return False

    def _on_leave(self, _widget, event) -> bool:
        # INFERIOR: chuột chỉ nhảy vào widget con, chưa rời khỏi thanh.
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False
        if not self.bar.pinned and self._peeking:
            self._peeking = False
            self.reposition()
        return False

    def _on_parent_state(self, _widget, event) -> bool:
        iconified = bool(event.new_window_state & Gdk.WindowState.ICONIFIED)
        if iconified:
            self.hide()
        else:
            self.show_all()
            self.reposition()
        return False

    def show_bar(self) -> None:
        self.show_all()
        self.reposition()


class SessionView(Gtk.Box):
    """Khung chứa phiên nhúng: chỉ có ô cắm cửa sổ FreeRDP.

    Thanh kết nối **không** nằm ở đây mà trong :class:`ConnectionBarWindow` —
    xem docstring của lớp đó để biết vì sao.

    ``on_disconnect(view)`` được gọi khi người dùng bấm nút ngắt trên thanh kết
    nối. ``xid`` chỉ có sau khi widget được realize; phía gọi nên khởi chạy
    :class:`~lumenrdc_app.session.Session` sau đó.
    """

    def __init__(
        self,
        title: str,
        *,
        on_disconnect=None,
        on_minimize=None,
        on_toggle_fullscreen=None,
        pinned: bool = True,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._on_disconnect = on_disconnect
        self._on_minimize = on_minimize

        self.bar = ConnectionBar(
            title,
            on_disconnect=self._disconnect,
            on_minimize=self._minimize,
            on_toggle_fullscreen=on_toggle_fullscreen,
            pinned=pinned,
        )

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

    def __init__(
        self,
        application,
        title: str,
        *,
        on_disconnect=None,
        fullscreen: bool = False,
        pinned: bool = True,
    ):
        super().__init__(title=title)
        if application is not None:
            self.set_application(application)
        self.set_default_size(1024, 768)
        from . import common as c

        c.apply_window_icon(self)
        c.apply_theme_class(self)
        self._on_disconnect = on_disconnect
        self._fullscreen = False

        self.view = SessionView(
            title,
            on_disconnect=lambda _v: self._disconnect(),
            on_minimize=lambda _v: self.iconify(),
            on_toggle_fullscreen=self.toggle_fullscreen,
            pinned=pinned,
        )
        self.add(self.view)
        # Đóng cửa sổ bằng nút của trình quản lý cửa sổ = ngắt phiên. Trả True để
        # không tự huỷ ngay; luồng kết thúc phiên sẽ dọn cửa sổ.
        self.connect("delete-event", lambda *_: (self._disconnect(), True)[1])
        # Trạng thái toàn màn hình đọc từ chính trình quản lý cửa sổ, không tự
        # đếm: bấm F11, dùng nút của WM hay đổi bằng nút trên thanh đều khớp.
        self.connect("window-state-event", self._on_window_state)
        self.connect("key-press-event", self._on_key_press)

        # Thanh kết nối sống trong cửa sổ riêng nổi bên trên (xem
        # ConnectionBarWindow) để cửa sổ X11 của FreeRDP không phủ mất nó.
        self.bar_window = ConnectionBarWindow(self, self.view.bar)

        if fullscreen:
            self.fullscreen()

    def show_all(self) -> None:
        super().show_all()
        self.bar_window.show_bar()

    @property
    def xid(self) -> int:
        return self.view.xid

    @property
    def is_fullscreen(self) -> bool:
        return self._fullscreen

    def toggle_fullscreen(self) -> None:
        """Nút giữa trên thanh kết nối: phóng to / thu về cửa sổ, như mstsc."""
        if self._fullscreen:
            self.unfullscreen()
        else:
            self.fullscreen()

    def _on_window_state(self, _widget, event) -> bool:
        state = bool(event.new_window_state & Gdk.WindowState.FULLSCREEN)
        if state != self._fullscreen:
            self._fullscreen = state
            self.view.bar.set_fullscreen_state(state)
            # Cửa sổ đổi cỡ thì thanh phải bám theo mép trên mới. Đợi một vòng
            # để trình quản lý cửa sổ kịp đặt vị trí cuối cùng.
            GLib.idle_add(self._reposition_bar)
        return False

    def _reposition_bar(self) -> bool:
        self.bar_window.reposition()
        return False

    def _on_key_press(self, _widget, event) -> bool:
        """F11 và Ctrl+Alt+Break — hai phím quen của mstsc và của Linux.

        Ctrl+Alt+Enter để dành cho FreeRDP: phím đó do tiến trình con bắt.
        """
        ctrl_alt = (
            event.state & Gdk.ModifierType.CONTROL_MASK
            and event.state & Gdk.ModifierType.MOD1_MASK
        )
        if event.keyval == Gdk.KEY_F11 or (ctrl_alt and event.keyval == Gdk.KEY_Break):
            self.toggle_fullscreen()
            return True
        return False

    def _disconnect(self) -> None:
        if self._on_disconnect is not None:
            self._on_disconnect(self)
