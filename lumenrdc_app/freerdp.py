"""Phát hiện binary FreeRDP và dịch :class:`Settings` sang tham số dòng lệnh.

Bảng ánh xạ dưới đây được đối chiếu trực tiếp với bảng tham số của
libfreerdp-client3 (lấy qua ``freerdp_client_print_command_line_help``),
không phải chép từ tài liệu, nên khớp với đúng bản FreeRDP trên máy.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess

from . import settings as S
from . import WM_CLASS, env
from .settings import Settings

# Ưu tiên client X11: chỉ nó hỗ trợ /parent-window (chế độ nhúng) và chạy tốt
# trên Wayland qua XWayland.
BINARY_CANDIDATES = [
    ("xfreerdp3", "x11"),
    ("xfreerdp", "x11"),
    ("sdl-freerdp3", "sdl"),
    ("sdl-freerdp", "sdl"),
    ("wlfreerdp3", "wayland"),
    ("wlfreerdp", "wayland"),
]

INSTALL_HINT = "sudo apt install freerdp-x11"


class FreeRdpNotFound(RuntimeError):
    def __init__(self):
        super().__init__(
            "The FreeRDP program was not found.\n\n"
            f"Install it with:\n    {INSTALL_HINT}"
        )


def find_binary() -> tuple[str, str]:
    """Trả về (đường dẫn, loại client). Ném FreeRdpNotFound nếu không có."""
    override = env("FREERDP") or None
    if override:
        if os.path.isfile(override) and os.access(override, os.X_OK):
            return override, "x11"
        raise FreeRdpNotFound()
    for name, kind in BINARY_CANDIDATES:
        path = shutil.which(name)
        if path:
            return path, kind
    raise FreeRdpNotFound()


def is_available() -> bool:
    try:
        find_binary()
        return True
    except FreeRdpNotFound:
        return False


# --------------------------------------------------------------------------
# Dò khả năng của bản FreeRDP đang cài
# --------------------------------------------------------------------------
#
# Vài kênh chuyển tiếp (camera, restricted-admin...) chỉ có ở một số bản
# FreeRDP. Thay vì đoán, ta đọc bảng trợ giúp của đúng binary trên máy rồi bật
# tính năng theo đó. Nhờ vậy UI hiển thị trung thực: cờ nào bản đang cài không
# có thì vô hiệu hoá kèm giải thích, thay vì cho bấm rồi lặng lẽ không tác dụng.

_help_cache: dict[str, str] = {}


def _help_text(binary: str) -> str:
    """Bảng trợ giúp của binary (đã gộp stdout+stderr), có nhớ đệm."""
    if binary not in _help_cache:
        text = ""
        for flag in ("/help", "--help"):
            try:
                proc = subprocess.run(
                    [binary, flag], capture_output=True, text=True, timeout=10
                )
                text = proc.stdout + proc.stderr
                if text.strip():
                    break
            except (OSError, subprocess.SubprocessError):
                continue
        _help_cache[binary] = text
    return _help_cache[binary]


def supports(flag: str, binary: str | None = None) -> bool:
    """Bản FreeRDP đang cài có cờ ``/<flag>`` không.

    ``flag`` là tên cờ không kèm dấu (ví dụ ``"camera"``). Không có FreeRDP,
    hoặc không đọc được trợ giúp, thì trả về False — phía gọi phải coi tính năng
    là không khả dụng.
    """
    if binary is None:
        try:
            binary, _kind = find_binary()
        except FreeRdpNotFound:
            return False
    text = _help_text(binary)
    if not text:
        return False
    # FreeRDP liệt kê cờ dạng "/camera", một số cờ bật/tắt dạng "camera:...".
    return f"/{flag}" in text or f" {flag}:" in text or f" {flag} " in text


# --------------------------------------------------------------------------
# Ánh xạ giá trị
# --------------------------------------------------------------------------

# FreeRDP không có mức "satellite" riêng; satellite là băng thông khá nhưng độ
# trễ cao nên xếp cùng nhóm WAN.
NETWORK_BY_CONNECTION_TYPE = {
    S.CONN_MODEM: "modem",
    S.CONN_BROADBAND_LOW: "broadband-low",
    S.CONN_SATELLITE: "wan",
    S.CONN_BROADBAND_HIGH: "broadband-high",
    S.CONN_WAN: "wan",
    S.CONN_LAN: "lan",
    S.CONN_AUTODETECT: "auto",
}

# Dùng tên chứ không dùng số: chuỗi trợ giúp của FreeRDP đánh số ngược với
# hằng số AUDIO_MODE_* của đặc tả RDP, còn tên thì không mơ hồ.
AUDIO_MODE_NAME = {
    S.AUDIO_PLAY_LOCAL: "redirect",
    S.AUDIO_PLAY_REMOTE: "server",
    S.AUDIO_PLAY_NONE: "none",
}

# Bảy hiệu ứng của tab Experience -> cờ bật/tắt tương ứng của FreeRDP.
# Phần tử None nghĩa là hiệu ứng đó xử lý riêng (persistent bitmap cache).
EFFECT_FLAGS = [
    "wallpaper",      # Desktop background
    "fonts",          # Font smoothing
    "aero",           # Desktop composition
    "window-drag",    # Show window contents while dragging
    "menu-anims",     # Menu and window animation
    "themes",         # Visual styles
    None,             # Persistent bitmap caching -> /cache:persist
]

# Hệ số phóng đại FreeRDP chấp nhận cho /scale.
ALLOWED_SCALES = (100, 140, 180)


def _scale_for(percent: int) -> int:
    return min(ALLOWED_SCALES, key=lambda s: abs(s - percent))


def _toggle(flag: str, enabled: bool) -> str:
    return f"{'+' if enabled else '-'}{flag}"


def _drive_args(entries: list[str]) -> list[str]:
    """Dịch danh sách ổ trong drivestoredirect sang cờ /drive của FreeRDP."""
    args: list[str] = []
    seen_all = False
    for entry in entries:
        entry = entry.strip().rstrip(";")
        if not entry:
            continue
        if entry == "*":
            # mstsc: mọi ổ hiện có + ổ cắm sau này.
            if not seen_all:
                args.append("+drives")
                args.append("/drive:hotplug,*")
                seen_all = True
            continue
        if entry.lower() in ("dynamicdrives", "dynamic drives"):
            args.append("/drive:hotplug,*")
            continue
        if "=" in entry:
            name, path = entry.split("=", 1)
        else:
            path = entry
            name = os.path.basename(path.rstrip("/")) or "root"
        args.append(f"/drive:{name},{path}")
    return args


def build_args(
    st: Settings,
    *,
    password: str | None = None,
    parent_window: int | None = None,
    floatbar: bool = True,
    window_title: str | None = None,
    cert_fingerprint: str | None = None,
) -> list[str]:
    """Sinh danh sách tham số cho FreeRDP (không gồm tên chương trình).

    ``password`` chỉ nên truyền khi tham số được nạp qua ``/args-from``,
    nếu không mật khẩu sẽ lộ trong danh sách tiến trình.
    """
    a: list[str] = []

    # ------------------------------------------------------------ kết nối
    host = st.host
    port = st.port
    a.append(f"/v:{host}:{port}" if port != 3389 else f"/v:{host}")

    if st.username:
        a.append(f"/u:{st.username}")
    if st.domain:
        a.append(f"/d:{st.domain}")
    if password is not None:
        a.append(f"/p:{password}")

    # ------------------------------------------------------------ hiển thị
    if st.fullscreen:
        a.append("/f")
    else:
        a.append(f"/size:{st.desktopwidth}x{st.desktopheight}")

    if st.use_multimon:
        a.append("/multimon")
        monitors = st.selectedmonitors.strip()
        if monitors:
            a.append(f"/monitors:{monitors}")
    elif st.rdp.get_bool("span monitors"):
        a.append("+span")

    a.append(f"/bpp:{st.session_bpp}")

    # FreeRDP từ chối bật đồng thời hai tuỳ chọn này.
    if st.dynamic_resolution:
        a.append("+dynamic-resolution")
    elif st.smart_sizing:
        a.append("+smart-sizing")

    scale = st.desktopscalefactor
    if scale and scale != 100:
        # /scale chỉ nhận 100|140|180 nên phải làm tròn về nấc gần nhất, còn
        # /scale-desktop nhận 100..500 nên giữ được đúng tỷ lệ người dùng chọn
        # cho ứng dụng desktop (chỗ chữ và biểu tượng nhỏ gây khó chịu nhất).
        a.append(f"/scale:{_scale_for(scale)}")
        a.append(f"/scale-desktop:{max(100, min(500, scale))}")

    if not floatbar:
        # Thanh kết nối do ứng dụng tự vẽ, nằm ở một cửa sổ X11 riêng. FreeRDP
        # mặc định *grab* con chuột, mà đã có grab thì mọi cú bấm đi thẳng vào
        # nó bất kể con trỏ đang nằm trên cửa sổ nào — thanh hiện ra nhưng bấm
        # không ăn. Tắt grab đi thì chuột mới tới được nút.
        #
        # Đánh đổi: ở chế độ toàn màn hình con trỏ không còn bị giữ trong phiên
        # nữa. Với floatbar của chính FreeRDP thì không cần vì nó tự xử lý sự
        # kiện bên trong tiến trình của mình.
        a.append("-grab-mouse")

    if parent_window is not None:
        # Chế độ nhúng: thanh kết nối do ta tự vẽ (ui/embed.py). Không bật
        # floatbar của FreeRDP nữa, nếu không sẽ có hai thanh chồng nhau.
        a.append(f"/parent-window:{parent_window}")
        # Phiên nằm trong cửa sổ của app, mà cửa sổ thì đổi kích thước được:
        # không có một trong hai cờ này thì phóng to cửa sổ chỉ ra thêm viền
        # đen. Tôn trọng lựa chọn của người dùng nếu họ đã tick một cờ.
        if not st.dynamic_resolution and not st.smart_sizing:
            a.append("+dynamic-resolution")
    elif st.display_connection_bar and floatbar:
        sticky = "on" if st.pin_connection_bar else "off"
        # show:always chứ không phải show:fullscreen. Với show:fullscreen, bấm
        # nút restore ở giữa là thanh biến mất cùng chế độ toàn màn hình, và
        # không còn nút nào để quay lại — chỉ còn Ctrl+Alt+Enter.
        a.append(f"/floatbar:sticky:{sticky},default:visible,show:always")

    a.append(f"/t:{window_title or default_window_title(st)}")
    a.append(f"/wm-class:{WM_CLASS}")

    # ------------------------------------------------------ tài nguyên nội bộ
    a.append(f"/audio-mode:{AUDIO_MODE_NAME.get(st.audiomode, 'redirect')}")
    if st.audiomode == S.AUDIO_PLAY_LOCAL:
        a.append("/sound:sys:pulse")
    if st.audiocapturemode == S.AUDIO_RECORD_LOCAL:
        a.append("/microphone:sys:pulse")

    a.append(_toggle("clipboard", st.redirectclipboard))
    # keyboardhook: 0 = tổ hợp phím áp dụng trên máy này -> không giành bàn phím.
    a.append(_toggle("grab-keyboard", st.keyboardhook != S.KBD_LOCAL))

    if st.redirectprinters:
        a.append("/printer")
    if st.redirectsmartcards:
        a.append("/smartcard")
    if st.redirectcomports:
        a.append("/serial")
    # camerastoredirect: chuyển tiếp camera [MS-RDPECAM] chỉ có ở FreeRDP mới.
    # Chỉ phát cờ khi binary thực sự có /camera (dò qua supports()); bản cũ thì
    # khoá vẫn được giữ nguyên trong .rdp để round-trip, còn UI vô hiệu hoá ô
    # tương ứng kèm giải thích.
    if st.camerastoredirect.strip() and supports("camera"):
        a.append("/camera")
    a.extend(_drive_args(st.drives))

    # ------------------------------------------------------------ trải nghiệm
    a.append(f"/network:{NETWORK_BY_CONNECTION_TYPE.get(st.connection_type, 'auto')}")
    for index, flag in enumerate(EFFECT_FLAGS):
        if flag is None:
            continue
        a.append(_toggle(flag, st.get_effect(index)))
    if st.get_effect(6):                      # Persistent bitmap caching
        a.append("/cache:persist")

    a.append(_toggle("compression", st.compression))
    a.append(_toggle("auto-reconnect", st.autoreconnection_enabled))
    if st.videoplaybackmode:
        a.append("+video")

    # ------------------------------------------------------------- bảo mật
    if cert_fingerprint:
        # Chứng chỉ đã được người dùng chấp nhận ở hộp thoại của ta.
        a.append(f"/cert:fingerprint:sha256:{cert_fingerprint}")
    elif st.authentication_level == S.AUTH_CONNECT_NO_WARN:
        a.append("/cert:ignore")
    elif st.authentication_level == S.AUTH_DO_NOT_CONNECT:
        a.append("/cert:deny")

    if not st.enablecredsspsupport:
        a.append("/sec:tls")
    if not st.negotiate_security_layer:
        a.append("-nego")
    if st.administrative_session:
        a.append("/admin")
    # /restrictedAdmin của mstsc: FreeRDP có /restricted-admin tương đương. Chỉ
    # phát khi binary có cờ này (bản cũ không có) để tránh làm hỏng dòng lệnh.
    if st.restricted_admin and supports("restricted-admin"):
        a.append("/restricted-admin")

    # ------------------------------------------------------------- gateway
    if st.gateway_enabled:
        gw = [f"g:{st.gatewayhostname}"]
        if st.gatewayusername:
            gw.append(f"u:{st.gatewayusername}")
        if st.gatewaydomain:
            gw.append(f"d:{st.gatewaydomain}")
        gw.append("type:auto")
        # "detect" = thử nối thẳng trước rồi mới qua gateway, đúng ý cả hai chế
        # độ "chỉ khi cần" lẫn "bỏ qua gateway với địa chỉ nội bộ".
        direct_first = st.gatewayusagemethod in (S.GW_IF_NEEDED, S.GW_BYPASS_LOCAL)
        gw.append("usage-method:" + ("detect" if direct_first else "direct"))
        a.append("/gateway:" + ",".join(gw))

    # ------------------------------------------------- chương trình khởi động
    if st.remoteapplicationmode and st.remoteapplicationprogram:
        app = [f"program:{st.remoteapplicationprogram}"]
        if st.remoteapplicationname:
            app.append(f"name:{st.remoteapplicationname}")
        if st.remoteapplicationcmdline:
            app.append(f"cmd:{st.remoteapplicationcmdline}")
        a.append("/app:" + ",".join(app))
    elif st.alternate_shell:
        a.append(f"/shell:{st.alternate_shell}")
        if st.shell_working_directory:
            a.append(f"/shell-dir:{st.shell_working_directory}")

    return a


def default_window_title(st: Settings) -> str:
    """Tiêu đề cửa sổ phiên, đúng định dạng mstsc dùng."""
    host = st.host or "Remote Desktop"
    return f"{host} - Remote Desktop Connection"


# --------------------------------------------------------------------------
# Mã thoát
# --------------------------------------------------------------------------

# Phiên kết thúc bình thường: mstsc không hiện hộp thoại nào trong các trường
# hợp này, ta cũng vậy. Mã 12 là ERRINFO_LOGOFF_BY_USER — máy chủ báo phiên đã
# được đăng xuất, đây là kết thúc hợp lệ chứ không phải lỗi.
NORMAL_EXIT_CODES = frozenset({0, 2, 11, 12})

# Các mã dưới đây đo trực tiếp trên xfreerdp3 3.30.0 bằng cách tái hiện từng
# tình huống, không chép từ tài liệu. Mã không có trong bảng sẽ hiển thị kèm
# phần cuối của stderr để còn lần được nguyên nhân.
# Sai tài khoản/mật khẩu. Tách thành hằng vì cửa sổ chính bắt riêng mã này để
# hỏi lại thông tin đăng nhập, đúng như mstsc.
EXIT_AUTH_FAILED = 134

# Câu chữ bám theo đúng thông báo mstsc hiện trên Windows cho từng tình huống,
# để người quen mstsc đọc thấy y hệt. Riêng lỗi "không kết nối được" là khối ba
# lý do kinh điển của mstsc.
CANNOT_CONNECT = (
    "Remote Desktop can't connect to the remote computer for one of these "
    "reasons:\n"
    "  1) Remote access to the server is not enabled\n"
    "  2) The remote computer is turned off\n"
    "  3) The remote computer is not available on the network\n\n"
    "Make sure the remote computer is turned on and connected to the network, "
    "and that remote access is enabled."
)

EXIT_CODES = {
    1: "The connection to the remote computer ended.",
    24: "Invalid command line arguments.",
    133: "The remote computer and this computer could not agree on a security "
         "method. Check the Network Level Authentication setting on both sides.",
    EXIT_AUTH_FAILED: "Your credentials did not work. The user name or password "
         "is incorrect.",
    136: "No credentials were supplied for the remote computer.",
    140: "Remote Desktop can't find the computer. Check the computer name and "
         "try again.",
    141: CANNOT_CONNECT,
    143: "The remote computer's certificate could not be validated, or the "
         "secure channel could not be established.",
    147: CANNOT_CONNECT,
}


# Khi rớt mạng, FreeRDP (bật auto-reconnect) in ra stderr những dòng kiểu
# "reconnect attempt 3 of 20" / "Network disconnect, reconnecting". Ta dò các
# dòng này để hiện thông báo kiểu mstsc thay vì để người dùng ngồi nhìn màn
# hình đơ. Câu chữ khác nhau theo phiên bản FreeRDP nên bắt rộng.
_RECONNECT_ATTEMPT = re.compile(r"reconnect.*?(\d+)\s*(?:of|/)\s*(\d+)", re.I)
_RECONNECT_HINT = re.compile(r"\breconnect", re.I)


def reconnect_status(line: str) -> str | None:
    """Nếu dòng stderr là tín hiệu tự kết nối lại, trả về câu để hiện cho người
    dùng (giọng mstsc); không phải thì trả None.

    Bắt hai mức: có kèm "N of M" thì hiện số lần thử, không thì hiện câu chung.
    """
    m = _RECONNECT_ATTEMPT.search(line)
    if m:
        return f"Attempting to reconnect to your session… Attempt {m.group(1)} of {m.group(2)}."
    if _RECONNECT_HINT.search(line):
        return "Attempting to reconnect to your session…"
    return None


def describe_exit(code: int, stderr_tail: str = "") -> str | None:
    """Mô tả lý do phiên kết thúc; trả về None nếu kết thúc bình thường."""
    if code in NORMAL_EXIT_CODES:
        return None
    if code < 0:
        # Popen.wait() trả về -N khi tiến trình bị tín hiệu N kết thúc.
        message = f"FreeRDP was terminated by signal {-code}."
    else:
        message = EXIT_CODES.get(code) or f"FreeRDP exited with code {code}."
    tail = stderr_tail.strip()
    if tail:
        lines = [l for l in tail.splitlines() if l.strip()][-4:]
        if lines:
            message += "\n\n" + "\n".join(lines)
    return message
