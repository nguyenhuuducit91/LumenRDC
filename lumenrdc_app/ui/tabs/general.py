"""The General tab: the computer to connect to, the user name, and the open/save .rdp buttons."""

from __future__ import annotations

from gi.repository import Gtk

from ... import creds, profiles
from ...settings import Settings
from .. import common as c


class GeneralTab(Gtk.Box):
    """``host`` is the main window; it needs on_open / on_save / on_save_as."""

    def __init__(self, host):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=c.SPACING)
        self.host_window = host
        c.set_margins(self, c.MARGIN)

        # ------------------------------------------------------ Logon settings
        logon = c.vbox()
        logon.pack_start(
            c.label("Enter the name of the remote computer.", wrap=True), False, False, 0
        )

        labels = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

        self.computer = c.host_combo()
        self.computer.get_child().set_activates_default(True)
        self.computer.get_child().set_placeholder_text("Example: computer.fabrikam.com")
        self.computer.connect("changed", self._on_computer_changed)
        self.computer.get_child().connect(
            "focus-out-event", self._on_computer_focus_out
        )
        c.attach_host_menu(self.computer, host)
        logon.pack_start(c.field_row("_Computer:", self.computer, labels), False, False, 0)

        self.username = Gtk.Entry()
        self.username.set_activates_default(True)
        logon.pack_start(
            c.field_row("_User name:", self.username, labels), False, False, 0
        )

        self.hint = c.dim(
            "You will be asked for credentials when you connect."
        )
        logon.pack_start(self.hint, False, False, 0)

        self.save_creds = c.check("Allo_w me to save credentials")
        logon.pack_start(self.save_creds, False, False, 0)

        self.forget_creds = c.button(
            "Delete _saved credentials", self._on_forget_credentials
        )
        self.forget_creds.set_halign(Gtk.Align.START)
        self.forget_creds.set_relief(Gtk.ReliefStyle.NONE)
        # Only shown when there's actually something to delete; show_all() must not override it.
        self.forget_creds.set_no_show_all(True)
        logon.pack_start(self.forget_creds, False, False, 0)

        self.pack_start(c.group("Logon settings", logon), False, False, 0)

        # ------------------------------------------------- Connection settings
        conn = c.vbox()
        conn.pack_start(
            c.label(
                "Save the current connection settings to an RDP file or open a "
                "saved connection.",
                wrap=True,
            ),
            False,
            False,
            0,
        )
        buttons = c.hbox()
        buttons.pack_start(c.button("Sa_ve", lambda *_: host.on_save()), False, False, 0)
        buttons.pack_start(
            c.button("Sav_e As...", lambda *_: host.on_save_as()), False, False, 0
        )
        buttons.pack_start(
            c.button("O_pen...", lambda *_: host.on_open()), False, False, 0
        )
        conn.pack_start(buttons, False, False, 0)

        self.pack_start(c.group("Connection settings", conn), False, False, 0)

    # --------------------------------------------------------------- load / store

    def load(self, st: Settings) -> None:
        c.fill_host_combo(self.computer, st.full_address)
        self.username.set_text(st.display_username)
        allowed = creds.is_available() and not self.host_window.public
        # Ask the keyring once and reuse the answer: both the check box and the
        # "Forget" button below depend on it.
        has_saved = self._has_saved(st)
        self.save_creds.set_active(st.save_credentials or has_saved)
        self.save_creds.set_sensitive(allowed)
        if not allowed:
            self.save_creds.set_tooltip_text(
                "Public mode or no keyring available: passwords are not saved."
                if creds.is_available()
                else "This computer has no keyring service (libsecret), so "
                "passwords cannot be saved."
            )
        self._refresh_forget(st, has_saved)

    def refresh_hosts(self, current: str) -> None:
        c.fill_host_combo(self.computer, current)

    def store(self, st: Settings) -> None:
        st.full_address = c.host_combo_text(self.computer)
        st.set_display_username(self.username.get_text())
        st.save_credentials = self.save_creds.get_active()

    # ------------------------------------------------------------------ internal

    def _on_computer_changed(self, combo) -> None:
        """Pick a machine from the list -> reload that machine's saved profile.

        ``get_active() < 0`` means the user is typing by hand, in which case
        don't touch the other tabs.
        """
        if combo.get_active() < 0:
            return
        self.host_window.apply_profile(combo.get_child().get_text().strip())

    def _on_computer_focus_out(self, *_args) -> bool:
        """A machine name typed by hand also restores that machine's settings.

        See ``MainWindow.apply_typed_host``: without this, only the drop-down
        restored a profile and typing the same name got you defaults.
        """
        self.host_window.apply_typed_host(c.host_combo_text(self.computer))
        return False

    def _has_saved(self, st: Settings) -> bool:
        return not self.host_window.public and creds.has_saved(st)

    def _refresh_forget(self, st: Settings, has_saved: bool | None = None) -> None:
        if has_saved is None:
            has_saved = self._has_saved(st)
        self.forget_creds.set_visible(has_saved)

    def _on_forget_credentials(self, _button) -> None:
        st = self.host_window.settings
        self.store(st)
        creds.delete(st)
        st.password = None
        st.save_credentials = False
        self.save_creds.set_active(False)
        self._refresh_forget(st)
        self.host_window.notify("Saved credentials were deleted.")

        # A machine's password and settings usually go together: deleting one
        # and leaving the other is half a job. Ask separately rather than
        # deleting outright, since the profile still holds the resolution /
        # redirected devices the user may want to keep.
        host = st.host
        if host and profiles.exists(host):
            self.host_window.forget_profile(host)
