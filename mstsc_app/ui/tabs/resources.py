"""Tab Local Resources: âm thanh, bàn phím, thiết bị chuyển tiếp vào phiên."""

from __future__ import annotations

from gi.repository import Gtk

from ... import settings as S
from ...settings import Settings
from .. import common as c
from ..dialogs import AudioDialog, DevicesDialog

KEYBOARD_CHOICES = [
    (S.KBD_LOCAL, "Trên máy này"),
    (S.KBD_REMOTE, "Trên máy từ xa"),
    (S.KBD_FULLSCREEN_ONLY, "Chỉ khi dùng toàn màn hình"),
]


class LocalResourcesTab(Gtk.Box):
    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=c.SPACING)
        self.host_window = host
        c.set_margins(self, c.MARGIN)

        # ---------------------------------------------------------- Remote audio
        audio = c.vbox()
        audio.pack_start(
            c.label("Cấu hình phát và ghi âm thanh của phiên từ xa.", wrap=True),
            False,
            False,
            0,
        )
        self.audio_summary = c.dim("")
        audio.pack_start(self.audio_summary, False, False, 0)
        audio_btn = c.button("Thiết _lập...", self._on_audio)
        audio_btn.set_halign(Gtk.Align.START)
        audio.pack_start(audio_btn, False, False, 0)
        self.pack_start(c.group("Âm thanh từ xa", audio), False, False, 0)

        # -------------------------------------------------------------- Keyboard
        kbd = c.vbox()
        self.keyboard = c.combo(KEYBOARD_CHOICES)
        kbd.pack_start(
            c.field_row("Áp dụng tổ hợp phím _Windows:", self.keyboard), False, False, 0
        )
        kbd.pack_start(
            c.dim("Ví dụ tổ hợp Alt+Tab sẽ do máy nào xử lý."), False, False, 0
        )
        self.pack_start(c.group("Bàn phím", kbd), False, False, 0)

        # ------------------------------------------- Local devices and resources
        dev = c.vbox()
        dev.pack_start(
            c.label(
                "Chọn thiết bị và tài nguyên bạn muốn dùng trong phiên từ xa.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        self.printers = c.check("Máy _in")
        self.clipboard = c.check("_Clipboard")
        dev.pack_start(self.printers, False, False, 0)
        dev.pack_start(self.clipboard, False, False, 0)
        more_btn = c.button("Th_êm...", self._on_devices)
        more_btn.set_halign(Gtk.Align.START)
        dev.pack_start(more_btn, False, False, 0)
        self.pack_start(c.group("Thiết bị và tài nguyên cục bộ", dev), False, False, 0)

    # --------------------------------------------------------------- nạp / ghi

    def load(self, st: Settings) -> None:
        c.combo_set(self.keyboard, st.keyboardhook)
        self.printers.set_active(st.redirectprinters)
        self.clipboard.set_active(st.redirectclipboard)
        self._refresh_audio_summary(st)

    def store(self, st: Settings) -> None:
        st.keyboardhook = c.combo_get(self.keyboard, S.KBD_FULLSCREEN_ONLY)
        st.redirectprinters = self.printers.get_active()
        st.redirectclipboard = self.clipboard.get_active()

    # ------------------------------------------------------------------ nội bộ

    def _refresh_audio_summary(self, st: Settings) -> None:
        play = {
            S.AUDIO_PLAY_LOCAL: "Phát trên máy này",
            S.AUDIO_PLAY_REMOTE: "Phát trên máy từ xa",
            S.AUDIO_PLAY_NONE: "Không phát",
        }.get(st.audiomode, "Phát trên máy này")
        record = (
            "ghi âm từ máy này"
            if st.audiocapturemode == S.AUDIO_RECORD_LOCAL
            else "không ghi âm"
        )
        self.audio_summary.set_markup(f"<small>{c.escape(f'{play}, {record}.')}</small>")

    def _on_audio(self, _button) -> None:
        st = self.host_window.settings
        if AudioDialog(self.host_window, st).run_and_apply():
            self._refresh_audio_summary(st)

    def _on_devices(self, _button) -> None:
        st = self.host_window.settings
        self.store(st)                  # giữ hai checkbox ở tab khỏi bị ghi đè
        if DevicesDialog(self.host_window, st).run_and_apply():
            self.load(st)
