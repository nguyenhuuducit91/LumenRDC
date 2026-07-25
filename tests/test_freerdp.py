"""Kiểm chứng 2: bảng ánh xạ setting .rdp -> tham số FreeRDP.

Hai lớp kiểm tra:

  * :class:`MappingTest` — mỗi setting sinh ra đúng chuỗi cờ mong đợi.
  * :class:`SyntaxTest`  — đưa argv sinh ra cho chính binary FreeRDP trên máy
    phân tích, để bắt những cờ đúng ý nhưng sai cú pháp. Bỏ qua nếu máy chưa
    cài FreeRDP.
"""

from __future__ import annotations

import contextlib
import subprocess
import unittest
from unittest import mock

from lumenrdc_app import freerdp
from lumenrdc_app import settings as S
from lumenrdc_app.settings import Settings


def _settings(**changes) -> Settings:
    """Cấu hình mặc định sau khi đổi vài thuộc tính."""
    st = Settings.new_default()
    st.full_address = "pc.fabrikam.com"
    for name, value in changes.items():
        setattr(st, name, value)
    return st


def build(**changes) -> list[str]:
    """argv sinh ra từ cấu hình mặc định sau khi đổi vài thuộc tính."""
    return freerdp.build_args(_settings(**changes))


@contextlib.contextmanager
def _capabilities(*, camera: bool = False, restricted_admin: bool = False):
    """Giả lập freerdp.supports() để test không phụ thuộc binary trên máy."""
    enabled = set()
    if camera:
        enabled.add("camera")
    if restricted_admin:
        enabled.add("restricted-admin")
    with mock.patch.object(freerdp, "supports", lambda flag, binary=None: flag in enabled):
        yield


class MappingTest(unittest.TestCase):

    # ------------------------------------------------------------- kết nối
    def test_host_and_port(self):
        self.assertIn("/v:pc.fabrikam.com", build())
        self.assertIn("/v:pc.fabrikam.com:3390", build(full_address="pc.fabrikam.com:3390"))

    def test_user_and_domain(self):
        args = build(username="jdoe", domain="CONTOSO")
        self.assertIn("/u:jdoe", args)
        self.assertIn("/d:CONTOSO", args)

    def test_password_is_opt_in(self):
        """Mật khẩu chỉ có mặt khi gọi hàm xin nó (lúc đó argv đi qua stdin)."""
        st = Settings.new_default()
        st.full_address = "pc"
        self.assertNotIn("/p:hunter2", freerdp.build_args(st))
        self.assertIn("/p:hunter2", freerdp.build_args(st, password="hunter2"))

    # ------------------------------------------------------------ hiển thị
    def test_screen_mode(self):
        self.assertIn("/f", build(screen_mode_id=S.SCREEN_MODE_FULLSCREEN))
        args = build(screen_mode_id=S.SCREEN_MODE_WINDOWED,
                     desktopwidth=1280, desktopheight=800)
        self.assertNotIn("/f", args)
        self.assertIn("/size:1280x800", args)

    def test_multimon(self):
        args = build(use_multimon=True, selectedmonitors="0,1")
        self.assertIn("/multimon", args)
        self.assertIn("/monitors:0,1", args)

    def test_span_monitors(self):
        # /multimon thắng +span (xem build_args), nên phải tắt multimon mặc
        # định đi mới thấy được cờ span.
        st = Settings.new_default()
        st.full_address = "pc"
        st.use_multimon = False
        st.rdp.set_bool("span monitors", True)
        self.assertIn("+span", freerdp.build_args(st))

    def test_color_depth(self):
        self.assertIn("/bpp:16", build(session_bpp=16))

    def test_smart_sizing_and_dynamic_resolution_are_exclusive(self):
        # FreeRDP từ chối chạy khi bật cả hai; dynamic resolution thắng.
        args = build(smart_sizing=True, dynamic_resolution=True)
        self.assertIn("+dynamic-resolution", args)
        self.assertNotIn("+smart-sizing", args)
        self.assertIn("+smart-sizing", build(smart_sizing=True))

    def test_desktop_scale_factor(self):
        """Tỷ lệ DPI: /scale làm tròn về nấc hợp lệ, /scale-desktop giữ đúng."""
        self.assertFalse([a for a in build() if "scale" in a])          # 100% -> không phát
        self.assertFalse([a for a in build(desktopscalefactor=100) if "scale" in a])

        args = build(desktopscalefactor=150)
        self.assertIn("/scale-desktop:150", args)                        # giữ nguyên 150
        self.assertIn("/scale:140", args)                                # làm tròn tới nấc gần nhất

        args = build(desktopscalefactor=200)
        self.assertIn("/scale-desktop:200", args)
        self.assertIn("/scale:180", args)

        # /scale-desktop chỉ nhận 100..500 nên phải kẹp lại.
        self.assertIn("/scale-desktop:500", build(desktopscalefactor=900))

    def test_connection_bar(self):
        # show:always chứ không phải show:fullscreen — xem build_args: với
        # show:fullscreen, bấm nút restore là mất luôn đường quay lại.
        self.assertIn(
            "/floatbar:sticky:on,default:visible,show:always",
            build(display_connection_bar=True, pin_connection_bar=True),
        )
        self.assertIn(
            "/floatbar:sticky:off,default:visible,show:always",
            build(display_connection_bar=True, pin_connection_bar=False),
        )
        self.assertFalse(
            [a for a in build(display_connection_bar=False) if a.startswith("/floatbar")]
        )

    def test_mouse_grab_is_released_when_the_app_draws_its_own_bar(self):
        """FreeRDP grab chuột mặc định -> cú bấm không tới được thanh của ta."""
        own = freerdp.build_args(_settings(), floatbar=False)
        self.assertIn("-grab-mouse", own)

        # Dùng floatbar của FreeRDP thì nó tự xử lý sự kiện, giữ grab như cũ.
        theirs = freerdp.build_args(_settings())
        self.assertNotIn("-grab-mouse", theirs)

    def test_floatbar_is_dropped_when_the_app_draws_its_own_bar(self):
        """Chế độ multimon: thanh là của ta, không được có hai thanh."""
        args = freerdp.build_args(
            _settings(display_connection_bar=True, use_multimon=True), floatbar=False
        )
        self.assertIn("/multimon", args)
        self.assertFalse([a for a in args if a.startswith("/floatbar")])

    def test_embedded_session_has_no_freerdp_floatbar(self):
        """Nhúng thì thanh kết nối là của ta; hai thanh chồng nhau là sai."""
        args = freerdp.build_args(
            _settings(display_connection_bar=True), parent_window=1234
        )
        self.assertIn("/parent-window:1234", args)
        self.assertFalse([a for a in args if a.startswith("/floatbar")])

    def test_embedded_session_follows_the_window_size(self):
        args = freerdp.build_args(_settings(), parent_window=1234)
        self.assertIn("+dynamic-resolution", args)

    def test_embedding_does_not_override_an_explicit_choice(self):
        args = freerdp.build_args(_settings(smart_sizing=True), parent_window=1234)
        self.assertIn("+smart-sizing", args)
        self.assertNotIn("+dynamic-resolution", args)

    def test_window_title(self):
        self.assertIn("/t:pc.fabrikam.com - Remote Desktop Connection", build())

    def test_parent_window(self):
        st = Settings.new_default()
        st.full_address = "pc"
        self.assertIn("/parent-window:12345",
                      freerdp.build_args(st, parent_window=12345))

    # ---------------------------------------------------- tài nguyên nội bộ
    def test_audio_playback(self):
        args = build(audiomode=S.AUDIO_PLAY_LOCAL)
        self.assertIn("/audio-mode:redirect", args)
        self.assertIn("/sound:sys:pulse", args)

        args = build(audiomode=S.AUDIO_PLAY_REMOTE)
        self.assertIn("/audio-mode:server", args)
        self.assertNotIn("/sound:sys:pulse", args)

        self.assertIn("/audio-mode:none", build(audiomode=S.AUDIO_PLAY_NONE))

    def test_audio_capture(self):
        self.assertIn("/microphone:sys:pulse",
                      build(audiocapturemode=S.AUDIO_RECORD_LOCAL))
        self.assertNotIn("/microphone:sys:pulse",
                         build(audiocapturemode=S.AUDIO_RECORD_NONE))

    def test_clipboard(self):
        self.assertIn("+clipboard", build(redirectclipboard=True))
        self.assertIn("-clipboard", build(redirectclipboard=False))

    def test_keyboard_hook(self):
        # "trên máy này" = không giành bàn phím.
        self.assertIn("-grab-keyboard", build(keyboardhook=S.KBD_LOCAL))
        self.assertIn("+grab-keyboard", build(keyboardhook=S.KBD_REMOTE))
        self.assertIn("+grab-keyboard", build(keyboardhook=S.KBD_FULLSCREEN_ONLY))

    def test_device_redirection(self):
        args = build(redirectprinters=True, redirectsmartcards=True,
                     redirectcomports=True)
        for flag in ("/printer", "/smartcard", "/serial"):
            self.assertIn(flag, args)
        self.assertNotIn("/printer", build(redirectprinters=False))

    def test_camera_only_when_binary_supports_it(self):
        """Camera chỉ sinh cờ khi FreeRDP có /camera; khoá luôn được giữ."""
        st = Settings.new_default()
        st.full_address = "pc"
        st.camerastoredirect = "*"

        with _capabilities(camera=False):
            self.assertFalse([a for a in freerdp.build_args(st) if "camera" in a])
        with _capabilities(camera=True):
            self.assertIn("/camera", freerdp.build_args(st))
        # Round-trip: dù có phát cờ hay không, khoá trong .rdp vẫn nguyên vẹn.
        self.assertEqual(st.rdp.get_str("camerastoredirect"), "*")

    def test_camera_off_never_emits(self):
        with _capabilities(camera=True):
            self.assertFalse([a for a in build() if "camera" in a])

    def test_restricted_admin_only_when_supported(self):
        st = Settings.new_default()
        st.full_address = "pc"
        st.restricted_admin = True
        with _capabilities():                        # cờ không có trong help
            self.assertNotIn("/restricted-admin", freerdp.build_args(st))
        with _capabilities(restricted_admin=True):
            self.assertIn("/restricted-admin", freerdp.build_args(st))

    def test_remote_app(self):
        # Bật RemoteApp -> /app:program:...,name:...,cmd:... đúng cú pháp FreeRDP.
        args = build(
            remoteapplicationmode=True,
            remoteapplicationprogram="||wordpad",
            remoteapplicationname="WordPad",
            remoteapplicationcmdline="C:\\doc.txt",
        )
        app = [a for a in args if a.startswith("/app:")]
        self.assertEqual(len(app), 1)
        self.assertIn("program:||wordpad", app[0])
        self.assertIn("name:WordPad", app[0])
        self.assertIn("cmd:C:\\doc.txt", app[0])
        # RemoteApp thì không đồng thời phát /shell.
        self.assertFalse([a for a in args if a.startswith("/shell")])

    def test_alternate_shell_without_remote_app(self):
        args = build(alternate_shell="notepad.exe")
        self.assertIn("/shell:notepad.exe", args)
        self.assertFalse([a for a in args if a.startswith("/app:")])

    def test_remote_app_needs_a_program(self):
        # Bật cờ mà chưa có program thì không phát /app rỗng.
        args = build(remoteapplicationmode=True)
        self.assertFalse([a for a in args if a.startswith("/app:")])

    def test_drive_redirection(self):
        args = build(drivestoredirect="*")
        self.assertIn("+drives", args)
        self.assertIn("/drive:hotplug,*", args)

        args = build(drivestoredirect="home=/home/jdoe;data=/mnt/data;")
        self.assertIn("/drive:home,/home/jdoe", args)
        self.assertIn("/drive:data,/mnt/data", args)
        self.assertNotIn("+drives", args)

        self.assertFalse([a for a in build() if a.startswith("/drive")])

    # ----------------------------------------------------------- trải nghiệm
    def test_connection_speed(self):
        for conn_type, expected in [
            (S.CONN_MODEM, "modem"),
            (S.CONN_BROADBAND_LOW, "broadband-low"),
            (S.CONN_BROADBAND_HIGH, "broadband-high"),
            (S.CONN_WAN, "wan"),
            (S.CONN_LAN, "lan"),
            (S.CONN_AUTODETECT, "auto"),
        ]:
            self.assertIn(f"/network:{expected}", build(connection_type=conn_type))

    def test_experience_effects(self):
        st = Settings.new_default()
        st.full_address = "pc"
        for i in range(len(S.EXPERIENCE_EFFECTS)):
            st.set_effect(i, True)
        args = freerdp.build_args(st)
        for flag in ("+wallpaper", "+fonts", "+aero", "+window-drag",
                     "+menu-anims", "+themes"):
            self.assertIn(flag, args)
        self.assertIn("/cache:persist", args)

        for i in range(len(S.EXPERIENCE_EFFECTS)):
            st.set_effect(i, False)
        args = freerdp.build_args(st)
        for flag in ("-wallpaper", "-fonts", "-aero", "-window-drag",
                     "-menu-anims", "-themes"):
            self.assertIn(flag, args)
        self.assertNotIn("/cache:persist", args)

    def test_compression_and_reconnect(self):
        self.assertIn("+compression", build(compression=True))
        self.assertIn("-compression", build(compression=False))
        self.assertIn("+auto-reconnect", build(autoreconnection_enabled=True))
        self.assertIn("-auto-reconnect", build(autoreconnection_enabled=False))

    # -------------------------------------------------------------- bảo mật
    def test_authentication_level(self):
        self.assertIn("/cert:ignore",
                      build(authentication_level=S.AUTH_CONNECT_NO_WARN))
        self.assertIn("/cert:deny",
                      build(authentication_level=S.AUTH_DO_NOT_CONNECT))
        self.assertFalse(
            [a for a in build(authentication_level=S.AUTH_WARN)
             if a.startswith("/cert")]
        )

    def test_accepted_fingerprint_overrides_level(self):
        st = Settings.new_default()
        st.full_address = "pc"
        st.authentication_level = S.AUTH_CONNECT_NO_WARN
        args = freerdp.build_args(st, cert_fingerprint="ab:cd")
        self.assertIn("/cert:fingerprint:sha256:ab:cd", args)
        self.assertNotIn("/cert:ignore", args)

    def test_credssp_and_nego(self):
        self.assertIn("/sec:tls", build(enablecredsspsupport=False))
        self.assertNotIn("/sec:tls", build(enablecredsspsupport=True))
        self.assertIn("-nego", build(negotiate_security_layer=False))

    def test_admin_session(self):
        self.assertIn("/admin", build(administrative_session=True))
        self.assertNotIn("/admin", build(administrative_session=False))

    # ------------------------------------------------------------- gateway
    def test_gateway(self):
        args = build(gatewayhostname="gw.fabrikam.com",
                     gatewayusagemethod=S.GW_ALWAYS,
                     gatewayusername="jdoe", gatewaydomain="CONTOSO")
        gw = [a for a in args if a.startswith("/gateway:")]
        self.assertEqual(len(gw), 1)
        self.assertIn("g:gw.fabrikam.com", gw[0])
        self.assertIn("u:jdoe", gw[0])
        self.assertIn("d:CONTOSO", gw[0])
        self.assertIn("usage-method:direct", gw[0])

        args = build(gatewayhostname="gw.fabrikam.com",
                     gatewayusagemethod=S.GW_BYPASS_LOCAL)
        gw = [a for a in args if a.startswith("/gateway:")]
        self.assertIn("usage-method:detect", gw[0])

    def test_gateway_needs_a_hostname(self):
        self.assertFalse(
            [a for a in build(gatewayusagemethod=S.GW_ALWAYS)
             if a.startswith("/gateway")]
        )

    # ------------------------------------------- chương trình khởi động
    def test_alternate_shell(self):
        args = build(alternate_shell="notepad.exe",
                     shell_working_directory="C:\\Temp")
        self.assertIn("/shell:notepad.exe", args)
        self.assertIn("/shell-dir:C:\\Temp", args)

    def test_remoteapp_wins_over_shell(self):
        args = build(remoteapplicationmode=True,
                     remoteapplicationprogram="||wordpad",
                     remoteapplicationname="WordPad",
                     remoteapplicationcmdline="/x",
                     alternate_shell="notepad.exe")
        app = [a for a in args if a.startswith("/app:")]
        self.assertEqual(len(app), 1)
        self.assertIn("program:||wordpad", app[0])
        self.assertIn("name:WordPad", app[0])
        self.assertIn("cmd:/x", app[0])
        self.assertFalse([a for a in args if a.startswith("/shell")])


class SupportsTest(unittest.TestCase):
    """freerdp.supports() đọc bảng trợ giúp của binary để biết cờ nào có."""

    HELP = (
        "  /camera:[device:<dev>]    Redirect camera devices\n"
        "  /admin                    Admin (console) session\n"
        "  /restricted-admin         Restricted admin mode\n"
    )

    def setUp(self):
        freerdp._help_cache.clear()
        self.addCleanup(freerdp._help_cache.clear)

    def test_reads_flags_from_help(self):
        freerdp._help_cache["/fake/xfreerdp3"] = self.HELP
        self.assertTrue(freerdp.supports("camera", "/fake/xfreerdp3"))
        self.assertTrue(freerdp.supports("restricted-admin", "/fake/xfreerdp3"))
        self.assertFalse(freerdp.supports("teleport", "/fake/xfreerdp3"))

    def test_empty_help_means_unsupported(self):
        freerdp._help_cache["/fake/xfreerdp3"] = ""
        self.assertFalse(freerdp.supports("camera", "/fake/xfreerdp3"))

    def test_no_binary_means_unsupported(self):
        with mock.patch.object(freerdp, "find_binary", side_effect=freerdp.FreeRdpNotFound):
            self.assertFalse(freerdp.supports("camera"))


@unittest.skipUnless(freerdp.is_available(), "chưa cài FreeRDP")
class SyntaxTest(unittest.TestCase):
    """Đưa argv cho chính FreeRDP phân tích để bắt cờ sai cú pháp.

    Đo trên xfreerdp3 3.30: mã 22 = giá trị không hợp lệ, 23 = cờ không tồn
    tại. Mọi mã khác nghĩa là bộ phân tích đã nhận argv (rồi mới thất bại ở
    bước kết nối tới cổng chết 127.0.0.1:1, đúng như mong đợi).
    """

    BAD_COMMAND_LINE = (22, 23)

    def check(self, st: Settings, **kwargs):
        binary, _kind = freerdp.find_binary()
        st.full_address = "127.0.0.1:1"
        args = freerdp.build_args(st, **kwargs)
        proc = subprocess.run(
            [binary, *args],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            text=True, timeout=30,
        )
        self.assertNotIn(
            proc.returncode, self.BAD_COMMAND_LINE,
            f"FreeRDP từ chối argv:\n{' '.join(args)}\n\n{proc.stderr[-800:]}",
        )

    def test_defaults(self):
        self.check(Settings.new_default())

    def test_windowed_with_everything_on(self):
        st = Settings.new_default()
        st.screen_mode_id = S.SCREEN_MODE_WINDOWED
        st.desktopwidth, st.desktopheight = 1280, 800
        st.session_bpp = 24
        st.username, st.domain = "jdoe", "CONTOSO"
        st.smart_sizing = True
        st.audiomode = S.AUDIO_PLAY_LOCAL
        st.audiocapturemode = S.AUDIO_RECORD_LOCAL
        st.redirectclipboard = True
        st.redirectprinters = True
        st.redirectsmartcards = True
        st.redirectcomports = True
        st.drivestoredirect = "*"
        for i in range(len(S.EXPERIENCE_EFFECTS)):
            st.set_effect(i, True)
        self.check(st)

    def test_named_drives_and_scale(self):
        st = Settings.new_default()
        st.drivestoredirect = "home=/home;data=/mnt/data;"
        st.desktopscalefactor = 140
        st.dynamic_resolution = True
        self.check(st)

    def test_every_connection_speed(self):
        for conn_type, _label in S.CONNECTION_TYPE_LABELS:
            st = Settings.new_default()
            st.connection_type = conn_type
            with self.subTest(connection_type=conn_type):
                self.check(st)

    def test_security_variants(self):
        for level in (S.AUTH_CONNECT_NO_WARN, S.AUTH_WARN, S.AUTH_DO_NOT_CONNECT):
            st = Settings.new_default()
            st.authentication_level = level
            st.enablecredsspsupport = level != S.AUTH_CONNECT_NO_WARN
            with self.subTest(level=level):
                self.check(st)

    def test_fingerprint_and_multimon(self):
        st = Settings.new_default()
        st.use_multimon = True
        self.check(st, cert_fingerprint="a" * 64)

    def test_gateway_and_remoteapp(self):
        st = Settings.new_default()
        st.gatewayhostname = "gw.example.com"
        st.gatewayusagemethod = S.GW_ALWAYS
        st.gatewayusername = "jdoe"
        st.remoteapplicationmode = True
        st.remoteapplicationprogram = "||wordpad"
        st.remoteapplicationname = "WordPad"
        self.check(st)

    def test_admin_and_shell(self):
        st = Settings.new_default()
        st.administrative_session = True
        st.alternate_shell = "cmd.exe"
        st.shell_working_directory = "C:\\Temp"
        st.keyboardhook = S.KBD_LOCAL
        st.display_connection_bar = False
        self.check(st)


if __name__ == "__main__":
    unittest.main()
