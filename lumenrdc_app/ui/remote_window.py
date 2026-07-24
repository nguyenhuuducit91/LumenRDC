"""Điều khiển cửa sổ do chính FreeRDP mở (chế độ không nhúng).

Khi bật "Use all my monitors", phiên **không** nhúng được: có ``/parent-window``
là FreeRDP lấy kích thước cửa sổ cha làm màn hình duy nhất và bỏ qua bố cục
nhiều màn hình (xem :func:`lumenrdc_app.ui.embed.should_embed`). Cửa sổ lúc đó là
của FreeRDP, ta không có widget GTK nào cho nó.

Vẫn theo dõi và thu nhỏ được: tìm cửa sổ theo ``_NET_WM_PID`` của tiến trình
con, bọc XID thành ``GdkWindow`` ngoại lai. Nhờ vậy thanh kết nối của ứng dụng
dùng được ở cả hai chế độ, thay vì phải nhường chỗ cho floatbar của FreeRDP.

**Không** đảo được chế độ toàn màn hình từ đây. Đổi ``_NET_WM_STATE`` thì
FreeRDP không nghe vì nó tự giữ trạng thái bên trong, còn gửi Ctrl+Alt+Enter
bằng XTEST thì dưới XWayland phím đi theo focus của compositor chứ không tới
đúng cửa sổ ta chỉ định (đã đo). Vì vậy thanh kết nối ở chế độ này không có nút
toàn màn hình — người dùng dùng Ctrl+Alt+Enter của chính FreeRDP.

Cần ``xprop`` (gói ``x11-utils``) để đọc thuộc tính cửa sổ: PyGObject không
dùng được ``Gdk.property_get`` (introspection không cấp phát nổi tham số ra).
Thiếu ``xprop`` thì :func:`available` trả False và phía gọi quay về floatbar.
"""

from __future__ import annotations

import shutil
import subprocess

from gi.repository import Gdk

_XPROP_TIMEOUT = 5


def available() -> bool:
    """Có đủ công cụ để tìm và điều khiển cửa sổ của FreeRDP không."""
    if shutil.which("xprop") is None:
        return False
    try:
        gi_ok = _x11_window_class() is not None
    except Exception:
        return False
    return gi_ok


def _x11_window_class():
    """GdkX11.X11Window, hoặc None nếu không phải phiên X11."""
    try:
        import gi

        gi.require_version("GdkX11", "3.0")
        from gi.repository import GdkX11
    except (ImportError, ValueError):
        return None
    display = Gdk.Display.get_default()
    if display is None or type(display).__name__ != "X11Display":
        return None
    return GdkX11.X11Window


def _xprop(*args: str) -> str:
    try:
        proc = subprocess.run(
            ["xprop", *args], capture_output=True, text=True, timeout=_XPROP_TIMEOUT
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout if proc.returncode == 0 else ""


def _client_list() -> list[int]:
    out = _xprop("-root", "_NET_CLIENT_LIST")
    if "#" not in out:
        return []
    ids = []
    for part in out.split("#", 1)[1].split(","):
        part = part.strip()
        try:
            ids.append(int(part, 16))
        except ValueError:
            continue
    return ids


def _pid_of(xid: int) -> int | None:
    out = _xprop("-id", hex(xid), "_NET_WM_PID")
    if "=" not in out:
        return None
    try:
        return int(out.rsplit("=", 1)[1].strip())
    except ValueError:
        return None


class RemoteWindow:
    """Cửa sổ của FreeRDP, nhìn qua GdkWindow ngoại lai."""

    def __init__(self, window: Gdk.Window):
        self.window = window
        self.xid = window.get_xid()

    # ------------------------------------------------------------------ tìm

    @classmethod
    def find_for_pid(cls, pid: int) -> "RemoteWindow | None":
        """Cửa sổ đầu tiên thuộc tiến trình ``pid``; None nếu chưa có.

        FreeRDP mở cửa sổ sau khi bắt tay xong, nên phía gọi phải thử lại vài
        lần chứ đừng kết luận ngay từ lần đầu.
        """
        x11_window = _x11_window_class()
        if x11_window is None:
            return None
        display = Gdk.Display.get_default()
        for xid in _client_list():
            if _pid_of(xid) != pid:
                continue
            try:
                window = x11_window.foreign_new_for_display(display, xid)
            except Exception:
                continue
            if window is not None:
                return cls(window)
        return None

    # --------------------------------------------------------------- trạng thái

    @property
    def alive(self) -> bool:
        return self.xid in _client_list()

    def _state(self) -> str:
        return _xprop("-id", hex(self.xid), "_NET_WM_STATE")

    @property
    def is_minimised(self) -> bool:
        return "_NET_WM_STATE_HIDDEN" in self._state()

    def snapshot(self) -> tuple[bool, bool, bool]:
        """(còn sống, đang thu nhỏ, đang toàn màn hình).

        Đọc gộp một lượt: mỗi thuộc tính hỏi riêng là thêm một tiến trình
        ``xprop``, mà hàm này chạy theo chu kỳ suốt phiên.
        """
        if self.xid not in _client_list():
            return False, False, False
        state = self._state()
        return (
            True,
            "_NET_WM_STATE_HIDDEN" in state,
            "_NET_WM_STATE_FULLSCREEN" in state,
        )

    @property
    def rect(self) -> tuple[int, int, int, int]:
        """(x, y, rộng, cao) trên màn hình."""
        _ok, x, y = self.window.get_origin()
        return x, y, self.window.get_width(), self.window.get_height()

    # ------------------------------------------------------------ điều khiển

    def iconify(self) -> None:
        self.window.iconify()
