"""Secondary dialogs: audio, devices, gateway, credentials, certificate.

Each config dialog follows the ``run_and_apply()`` pattern: show, wait for the
user, write straight into :class:`~lumenrdc_app.settings.Settings` if OK is
pressed, return True/False. Dialogs that ask for information have their own
``ask_*`` function that returns the data.
"""

from __future__ import annotations

import os

from gi.repository import Gtk

from .. import freerdp
from .. import settings as S
from ..certs import ServerCert
from ..settings import Settings
from . import common as c


class _SettingsDialog(Gtk.Dialog):
    """A dialog that edits a Settings directly, with OK / Cancel buttons."""

    def __init__(self, parent, title: str, settings: Settings):
        super().__init__(title=title, transient_for=parent, modal=True)
        self.settings = settings
        self.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        self.add_button("_OK", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.body = c.vbox(margin=c.MARGIN)
        self.get_content_area().add(self.body)

    def apply(self) -> None:                     # pragma: no cover - subclass handles it
        raise NotImplementedError

    def run_and_apply(self) -> bool:
        self.show_all()
        ok = self.run() == Gtk.ResponseType.OK
        if ok:
            self.apply()
        self.destroy()
        return ok


# --------------------------------------------------------------------------
# Audio
# --------------------------------------------------------------------------


class AudioDialog(_SettingsDialog):
    """Corresponds to the Settings... button in the "Remote audio" group."""

    PLAYBACK = [
        (S.AUDIO_PLAY_LOCAL, "Play on this computer"),
        (S.AUDIO_PLAY_REMOTE, "Play on remote computer"),
        (S.AUDIO_PLAY_NONE, "Do not play"),
    ]
    RECORDING = [
        (S.AUDIO_RECORD_NONE, "Do not record"),
        (S.AUDIO_RECORD_LOCAL, "Record from this computer"),
    ]

    def __init__(self, parent, settings: Settings):
        super().__init__(parent, "Remote audio", settings)

        self._play = _RadioGroup(self.PLAYBACK, settings.audiomode)
        self.body.pack_start(c.group("Remote audio playback", self._play), False, False, 0)

        self._record = _RadioGroup(self.RECORDING, settings.audiocapturemode)
        self.body.pack_start(c.group("Remote audio recording", self._record), False, False, 0)

    def apply(self) -> None:
        self.settings.audiomode = self._play.value
        self.settings.audiocapturemode = self._record.value


class _RadioGroup(Gtk.Box):
    """A column of radio buttons; the value is read via the ``value`` attribute."""

    def __init__(self, choices: list[tuple[int, str]], current: int):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._buttons: list[tuple[int, Gtk.RadioButton]] = []
        first = None
        for value, text in choices:
            btn = Gtk.RadioButton.new_with_label_from_widget(first, text)
            if first is None:
                first = btn
            btn.set_active(value == current)
            self._buttons.append((value, btn))
            self.pack_start(btn, False, False, 0)
        if not any(btn.get_active() for _v, btn in self._buttons) and self._buttons:
            self._buttons[0][1].set_active(True)

    @property
    def value(self) -> int:
        for value, btn in self._buttons:
            if btn.get_active():
                return value
        return self._buttons[0][0] if self._buttons else 0


# --------------------------------------------------------------------------
# Local devices
# --------------------------------------------------------------------------

# Candidate drives to suggest: the home directory and common mount points.
def _candidate_drives() -> list[tuple[str, str]]:
    """A list of (display name, path) to tick in the dialog."""
    home = os.path.expanduser("~")
    out = [(os.path.basename(home) or "home", home)]
    user = os.environ.get("USER", "")
    for base in (f"/media/{user}", "/media", "/mnt", "/run/media/" + user):
        try:
            entries = sorted(os.listdir(base))
        except OSError:
            continue
        for name in entries:
            path = os.path.join(base, name)
            if os.path.ismount(path) or (
                os.path.isdir(path) and base.startswith(("/media", "/run/media"))
            ):
                out.append((name, path))
    # Drop duplicate paths, keeping order.
    seen, unique = set(), []
    for name, path in out:
        if path not in seen:
            seen.add(path)
            unique.append((name, path))
    return unique


class DevicesDialog(_SettingsDialog):
    """Corresponds to the "More..." button of the "Local devices and resources" group.

    Directories are forwarded as drives in the session; FreeRDP receives them via
    the ``/drive:<name>,<path>`` flag.
    """

    DYNAMIC = "DynamicDrives"

    def __init__(self, parent, settings: Settings):
        super().__init__(parent, "Local devices and resources", settings)
        self.set_default_size(420, 460)

        self.smartcards = c.check("S_mart cards")
        self.ports = c.check("_Ports")
        self.cameras = c.check("Cam_eras")
        self.body.pack_start(self.smartcards, False, False, 0)
        self.body.pack_start(self.ports, False, False, 0)
        self.body.pack_start(self.cameras, False, False, 0)

        self.smartcards.set_active(settings.redirectsmartcards)
        self.ports.set_active(settings.redirectcomports)
        self.cameras.set_active(settings.camerastoredirect.strip() == "*")

        # Camera redirection exists only in newer FreeRDP. If the installed build
        # doesn't support it, still keep the value in the .rdp (round-trip) but
        # disable the checkbox, with an explanation, so it isn't clickable and
        # silently ineffective.
        if not freerdp.supports("camera"):
            self.cameras.set_sensitive(False)
            self.cameras.set_tooltip_text(
                "The installed FreeRDP does not support camera redirection yet. "
                "The value is still kept in the .rdp file when you save."
            )

        # ------------------------------------------------------------ drives
        drives = c.vbox()
        self.all_drives = c.check("Drives that I plug in _later")
        self.all_drives.connect("toggled", self._on_all_drives)
        drives.pack_start(self.all_drives, False, False, 0)

        self.store = Gtk.ListStore(bool, str, str)   # selected?, name, path
        view = Gtk.TreeView(model=self.store)
        view.set_headers_visible(False)
        toggle = Gtk.CellRendererToggle()
        toggle.connect("toggled", self._on_row_toggled)
        view.append_column(Gtk.TreeViewColumn("", toggle, active=0))
        view.append_column(Gtk.TreeViewColumn("", Gtk.CellRendererText(), text=1))
        path_cell = Gtk.CellRendererText()
        path_cell.set_property("ellipsize", 3)       # PANGO_ELLIPSIZE_END
        view.append_column(Gtk.TreeViewColumn("", path_cell, text=2))
        self.view = view

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(180)
        scroll.add(view)
        drives.pack_start(scroll, True, True, 0)

        add_btn = c.button("Add _folder...", self._on_add_folder)
        add_btn.set_halign(Gtk.Align.START)
        drives.pack_start(add_btn, False, False, 0)

        self.body.pack_start(c.group("Drives and folders", drives), True, True, 0)
        self._fill_drives()

    # ------------------------------------------------------------------ drives

    def _fill_drives(self) -> None:
        selected = self.settings.drives
        star = "*" in selected
        self.all_drives.set_active(star)

        chosen_paths = {}
        for entry in selected:
            if entry in ("*", self.DYNAMIC):
                continue
            if "=" in entry:
                name, path = entry.split("=", 1)
            else:
                name, path = os.path.basename(entry.rstrip("/")) or entry, entry
            chosen_paths[path] = name

        rows = list(_candidate_drives())
        for path, name in chosen_paths.items():
            if all(path != p for _n, p in rows):
                rows.append((name, path))
        for name, path in rows:
            self.store.append([path in chosen_paths, name, path])
        self.view.set_sensitive(not star)

    def _on_all_drives(self, btn) -> None:
        self.view.set_sensitive(not btn.get_active())

    def _on_row_toggled(self, _cell, path) -> None:
        self.store[path][0] = not self.store[path][0]

    def _on_add_folder(self, _button) -> None:
        chooser = Gtk.FileChooserDialog(
            title="Choose a folder to redirect",
            transient_for=self,
            action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        chooser.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        chooser.add_button("_Select", Gtk.ResponseType.OK)
        if chooser.run() == Gtk.ResponseType.OK:
            path = chooser.get_filename()
            if path and all(path != row[2] for row in self.store):
                self.store.append([True, os.path.basename(path) or "root", path])
        chooser.destroy()

    def apply(self) -> None:
        st = self.settings
        st.redirectsmartcards = self.smartcards.get_active()
        st.redirectcomports = self.ports.get_active()
        st.camerastoredirect = "*" if self.cameras.get_active() else ""
        if self.all_drives.get_active():
            st.drives = ["*"]
            return
        entries = []
        for chosen, name, path in self.store:
            if chosen:
                entries.append(f"{name}={path}")
        st.drives = entries


# --------------------------------------------------------------------------
# RD Gateway
# --------------------------------------------------------------------------


class GatewayDialog(_SettingsDialog):
    USAGE = [
        (S.GW_DEFAULT, "Automatically detect RD Gateway server settings"),
        (S.GW_ALWAYS, "Use these RD Gateway server settings"),
        (S.GW_IF_NEEDED, "Use RD Gateway server only if the direct connection fails"),
        (S.GW_DISABLED, "Do not use an RD Gateway server"),
    ]

    # gatewaycredentialssource — text taken verbatim from mstsc.
    CRED_SOURCE = [
        (S.GW_CRED_NTLM, "Ask for password (NTLM)"),
        (S.GW_CRED_SMARTCARD, "Smart card"),
        (S.GW_CRED_ANY, "Allow me to select later"),
    ]

    def __init__(self, parent, settings: Settings):
        super().__init__(parent, "RD Gateway Server Settings", settings)
        self.set_default_size(440, -1)

        conn = c.vbox()
        current = settings.gatewayusagemethod
        # Bypass-local is a variant of "always use", so the radio stays on that item.
        radio_value = S.GW_ALWAYS if current == S.GW_BYPASS_LOCAL else current
        self._usage = _RadioGroup(self.USAGE, radio_value)
        conn.pack_start(self._usage, False, False, 0)

        self.hostname = Gtk.Entry()
        self.hostname.set_text(settings.gatewayhostname)
        self.hostname.set_activates_default(True)
        row = c.field_row("_Server name:", self.hostname)
        row.set_margin_start(c.INDENT + c.SPACING)
        conn.pack_start(row, False, False, 0)

        self.bypass = c.check("_Bypass RD Gateway server for local addresses")
        self.bypass.set_margin_start(c.INDENT + c.SPACING)
        self.bypass.set_active(current == S.GW_BYPASS_LOCAL)
        conn.pack_start(self.bypass, False, False, 0)

        self.body.pack_start(c.group("Connection settings", conn), False, False, 0)

        logon = c.vbox()
        labels = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.username = Gtk.Entry()
        self.username.set_text(settings.gatewayusername)
        self.domain = Gtk.Entry()
        self.domain.set_text(settings.gatewaydomain)
        logon.pack_start(
            c.field_row("_User name:", self.username, labels), False, False, 0
        )
        logon.pack_start(c.field_row("_Domain:", self.domain, labels), False, False, 0)
        # Logon method: mstsc lets you choose between password and smart card.
        # FreeRDP can only do the password path, but the key must still round-trip
        # correctly so a .rdp file carried to Windows keeps the setting.
        self.cred_source = c.combo(self.CRED_SOURCE)
        c.combo_set(self.cred_source, settings.gatewaycredentialssource)
        logon.pack_start(
            c.field_row("Logon _method:", self.cred_source, labels), False, False, 0
        )

        self.same_creds = c.check(
            "Use my RD _Gateway credentials for the remote computer"
        )
        self.same_creds.set_active(settings.promptcredentialonce)
        logon.pack_start(self.same_creds, False, False, 0)
        logon.pack_start(
            c.dim("Leave the user name empty to use the same account as the session."),
            False,
            False,
            0,
        )
        self.body.pack_start(c.group("Logon settings", logon), False, False, 0)

    def apply(self) -> None:
        st = self.settings
        usage = self._usage.value
        if usage == S.GW_ALWAYS and self.bypass.get_active():
            usage = S.GW_BYPASS_LOCAL
        st.gatewayusagemethod = usage
        st.gatewayhostname = self.hostname.get_text().strip()
        st.gatewayusername = self.username.get_text().strip()
        st.gatewaydomain = self.domain.get_text().strip()
        st.gatewaycredentialssource = c.combo_get(self.cred_source, S.GW_CRED_ANY)
        st.promptcredentialonce = self.same_creds.get_active()


# --------------------------------------------------------------------------
# Credentials
# --------------------------------------------------------------------------


def split_user_domain(raw: str) -> tuple[str, str]:
    """Split the user-name field into (user, domain).

    Accepts both Windows forms: ``DOMAIN\\user`` and ``user@domain`` (UPN).
    Checks ``\\`` first; only then ``@``, so ``user@corp.example.com`` isn't split
    wrongly when a ``\\`` also appears somewhere.
    """
    raw = raw.strip()
    if "\\" in raw:
        domain, user = raw.split("\\", 1)
        return user.strip(), domain.strip()
    if "@" in raw:
        user, domain = raw.split("@", 1)
        return user.strip(), domain.strip()
    return raw, ""


def ask_credentials(
    parent,
    st: Settings,
    *,
    password: str = "",
    error: str | None = None,
    allow_save: bool = True,
) -> tuple[str, str, str, bool] | None:
    """Ask for credentials.

    Returns (username, domain, password, remember) or None if the user cancels.
    """
    dialog = Gtk.Dialog(
        title="Windows Security", transient_for=parent, modal=True
    )
    dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
    dialog.add_button("_OK", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    dialog.set_default_size(400, -1)

    body = c.vbox(margin=c.MARGIN)
    header = c.hbox(spacing=c.MARGIN)
    header.pack_start(c.icon("dialog-password"), False, False, 0)
    header.pack_start(
        c.label(
            f"Enter your credentials to connect to {st.host}.", wrap=True
        ),
        True,
        True,
        0,
    )
    body.pack_start(header, False, False, 0)

    if error:
        warn = Gtk.Label()
        warn.set_markup(f"<span foreground='#c01c28'>{c.escape(error)}</span>")
        warn.set_xalign(0.0)
        warn.set_line_wrap(True)
        body.pack_start(warn, False, False, 0)

    labels = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
    user_entry = Gtk.Entry()
    user_entry.set_text(st.display_username)
    user_entry.set_activates_default(True)
    pass_entry = Gtk.Entry()
    pass_entry.set_visibility(False)
    pass_entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
    pass_entry.set_text(password or "")
    pass_entry.set_activates_default(True)

    # An eye button to show/hide the password, placed inside the entry itself
    # like mstsc and modern login boxes. Clicking toggles it and swaps the icon.
    pass_entry.set_icon_from_icon_name(
        Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic"
    )
    pass_entry.set_icon_tooltip_text(
        Gtk.EntryIconPosition.SECONDARY, "Show the password"
    )

    def toggle_password(entry, _pos, _event):
        shown = not entry.get_visibility()
        entry.set_visibility(shown)
        entry.set_icon_from_icon_name(
            Gtk.EntryIconPosition.SECONDARY,
            "view-conceal-symbolic" if shown else "view-reveal-symbolic",
        )
        entry.set_icon_tooltip_text(
            Gtk.EntryIconPosition.SECONDARY,
            "Hide the password" if shown else "Show the password",
        )

    pass_entry.connect("icon-press", toggle_password)
    body.pack_start(c.field_row("_User name:", user_entry, labels), False, False, 0)
    body.pack_start(c.field_row("_Password:", pass_entry, labels), False, False, 0)

    remember = c.check("_Remember me")
    remember.set_active(st.save_credentials)
    remember.set_sensitive(allow_save)
    body.pack_start(remember, False, False, 0)

    # "Use a different account": mstsc lets you switch accounts on the spot
    # rather than forcing you back to the General tab. Here it means clearing both
    # fields and putting the cursor in the user-name field; untick Remember me
    # because the saved password belongs to the old account, not the one about to
    # be typed.
    def use_other_account(_button):
        user_entry.set_text("")
        pass_entry.set_text("")
        remember.set_active(False)
        user_entry.grab_focus()

    other = c.button("Use a _different account", use_other_account)
    other.set_relief(Gtk.ReliefStyle.NONE)
    other.set_halign(Gtk.Align.START)
    body.pack_start(other, False, False, 0)

    dialog.get_content_area().add(body)
    dialog.show_all()
    # With an account already filled but no password, jump straight to the password field.
    other.set_visible(bool(st.display_username))
    if st.display_username and not (password or ""):
        pass_entry.grab_focus()
    response = dialog.run()
    result = None
    if response == Gtk.ResponseType.OK:
        raw_user, domain = split_user_domain(user_entry.get_text())
        result = (raw_user, domain, pass_entry.get_text(), remember.get_active())
    dialog.destroy()
    return result


# --------------------------------------------------------------------------
# Certificate warning
# --------------------------------------------------------------------------


def ask_trust_certificate(parent, cert: ServerCert) -> tuple[bool, bool]:
    """Ask whether to connect despite a suspicious certificate.

    Returns (agree to connect, remember this computer).
    """
    dialog = Gtk.Dialog(
        title="Remote Desktop Connection",
        transient_for=parent,
        modal=True,
    )
    dialog.add_button("Do _not connect", Gtk.ResponseType.CANCEL)
    dialog.add_button("Co_nnect", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    dialog.set_default_size(460, -1)

    body = c.vbox(margin=c.MARGIN)
    header = c.hbox(spacing=c.MARGIN)
    header.pack_start(
        Gtk.Image.new_from_icon_name("dialog-warning", Gtk.IconSize.DIALOG),
        False,
        False,
        0,
    )
    header.pack_start(
        c.label(
            "The identity of the remote computer cannot be verified. Do you "
            "want to connect anyway?",
            wrap=True,
        ),
        True,
        True,
        0,
    )
    body.pack_start(header, False, False, 0)

    problems = cert.problems
    if problems:
        text = "\n".join(f"• {p}" for p in problems)
        body.pack_start(c.label(text, wrap=True), False, False, 0)

    grid = Gtk.Grid(column_spacing=c.MARGIN, row_spacing=4)
    rows = [
        ("Server:", f"{cert.host}:{cert.port}"),
        ("Certificate issued to:", cert.subject or "(unknown)"),
        ("Issued by:", cert.issuer or "(unknown)"),
        ("Valid:", f"{cert.not_before} – {cert.not_after}".strip(" –")),
        ("SHA-256 thumbprint:", cert.fingerprint_display),
    ]
    for i, (name, value) in enumerate(rows):
        key = c.label(name)
        key.set_yalign(0.0)
        val = c.label(value, wrap=True)
        val.set_selectable(True)
        grid.attach(key, 0, i, 1, 1)
        grid.attach(val, 1, i, 1, 1)

    expander = Gtk.Expander(label="View certificate")
    c.set_margins(grid, c.SPACING)
    expander.add(grid)
    body.pack_start(expander, False, False, 0)

    remember = c.check("_Don't ask me again for connections to this computer")
    body.pack_start(remember, False, False, 0)

    dialog.get_content_area().add(body)
    dialog.show_all()
    ok = dialog.run() == Gtk.ResponseType.OK
    trust_forever = ok and remember.get_active()
    dialog.destroy()
    return ok, trust_forever


# --------------------------------------------------------------------------
# Notifications
# --------------------------------------------------------------------------


def show_error(parent, title: str, message: str, detail: str | None = None) -> None:
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.OK,
        text=title,
    )
    dialog.format_secondary_text(message)
    if detail:
        expander = Gtk.Expander(label="Details")
        view = Gtk.TextView()
        view.set_editable(False)
        view.set_monospace(True)
        view.get_buffer().set_text(detail)
        scroll = Gtk.ScrolledWindow()
        scroll.set_min_content_height(140)
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(view)
        expander.add(scroll)
        c.set_margins(expander, c.SPACING)
        dialog.get_content_area().add(expander)
        dialog.show_all()
    dialog.run()
    dialog.destroy()


def ask_yes_no(parent, title: str, message: str) -> bool:
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        message_type=Gtk.MessageType.QUESTION,
        buttons=Gtk.ButtonsType.YES_NO,
        text=title,
    )
    dialog.format_secondary_text(message)
    answer = dialog.run() == Gtk.ResponseType.YES
    dialog.destroy()
    return answer
