"""The Local Resources tab: audio, keyboard, devices redirected into the session."""

from __future__ import annotations

from gi.repository import Gtk

from ... import settings as S
from ...settings import Settings
from .. import common as c
from ..dialogs import AudioDialog, DevicesDialog

KEYBOARD_CHOICES = [
    (S.KBD_LOCAL, "On this computer"),
    (S.KBD_REMOTE, "On the remote computer"),
    (S.KBD_FULLSCREEN_ONLY, "Only when using the full screen"),
]


class LocalResourcesTab(Gtk.Box):
    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=c.SPACING)
        self.host_window = host
        c.set_margins(self, c.MARGIN)

        # ---------------------------------------------------------- Remote audio
        audio = c.vbox()
        audio.pack_start(
            c.label("Configure remote audio playback and recording.", wrap=True),
            False,
            False,
            0,
        )
        self.audio_summary = c.dim("")
        audio.pack_start(self.audio_summary, False, False, 0)
        audio_btn = c.button("_Settings...", self._on_audio)
        audio_btn.set_halign(Gtk.Align.START)
        audio.pack_start(audio_btn, False, False, 0)
        self.pack_start(c.group("Remote audio", audio), False, False, 0)

        # -------------------------------------------------------------- Keyboard
        kbd = c.vbox()
        self.keyboard = c.combo(KEYBOARD_CHOICES)
        kbd.pack_start(
            c.field_row("Apply _Windows key combinations:", self.keyboard), False, False, 0
        )
        kbd.pack_start(
            c.dim("For example, which computer handles Alt+Tab."), False, False, 0
        )
        self.pack_start(c.group("Keyboard", kbd), False, False, 0)

        # ------------------------------------------- Local devices and resources
        dev = c.vbox()
        dev.pack_start(
            c.label(
                "Choose the devices and resources that you want to use in your "
                "remote session.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        self.printers = c.check("_Printers")
        self.clipboard = c.check("_Clipboard")
        dev.pack_start(self.printers, False, False, 0)
        dev.pack_start(self.clipboard, False, False, 0)
        more_btn = c.button("_More...", self._on_devices)
        more_btn.set_halign(Gtk.Align.START)
        dev.pack_start(more_btn, False, False, 0)
        self.pack_start(c.group("Local devices and resources", dev), False, False, 0)

    # --------------------------------------------------------------- load / store

    def load(self, st: Settings) -> None:
        c.combo_set(self.keyboard, st.keyboardhook)
        self.printers.set_active(st.redirectprinters)
        self.clipboard.set_active(st.redirectclipboard)
        self._refresh_audio_summary(st)

    def store(self, st: Settings) -> None:
        st.keyboardhook = c.combo_get(self.keyboard, S.KBD_FULLSCREEN_ONLY)
        st.redirectprinters = self.printers.get_active()
        st.redirectclipboard = self.clipboard.get_active()

    # ------------------------------------------------------------------ internal

    def _refresh_audio_summary(self, st: Settings) -> None:
        play = {
            S.AUDIO_PLAY_LOCAL: "Play on this computer",
            S.AUDIO_PLAY_REMOTE: "Play on remote computer",
            S.AUDIO_PLAY_NONE: "Do not play",
        }.get(st.audiomode, "Play on this computer")
        record = (
            "record from this computer"
            if st.audiocapturemode == S.AUDIO_RECORD_LOCAL
            else "do not record"
        )
        self.audio_summary.set_markup(f"<small>{c.escape(f'{play}, {record}.')}</small>")

    def _on_audio(self, _button) -> None:
        st = self.host_window.settings
        if AudioDialog(self.host_window, st).run_and_apply():
            self._refresh_audio_summary(st)

    def _on_devices(self, _button) -> None:
        st = self.host_window.settings
        self.store(st)                  # keep the tab's two checkboxes from being overwritten
        if DevicesDialog(self.host_window, st).run_and_apply():
            self.load(st)
