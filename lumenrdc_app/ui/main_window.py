"""The main window — the connection dialog.

At first it shows only the "Computer" and "User name" fields; pressing "Show
Options" opens the five options tabs plus the About tab. The two modes use
separate widgets, so when switching between them we store the model and reload
it — the model is the single source of truth.
"""

from __future__ import annotations

import os
import sys
import threading

from gi.repository import Gdk, GLib, Gtk

from .. import APP_BRAND, APP_NAME, certs, config, creds, freerdp, profiles
from .. import settings as S
from ..session import Session
from ..settings import Settings, default_rdp_dir
from . import common as c
from . import dialogs
from . import embed
from . import remote_window
from .tabs import (
    AboutTab,
    AdvancedTab,
    DisplayTab,
    ExperienceTab,
    GeneralTab,
    LocalResourcesTab,
)

COLLAPSED_SIZE = (430, -1)
EXPANDED_SIZE = (470, 620)

# mstsc re-asks for the password up to three times before giving up; the first
# attempt counts here, leaving two retries.
MAX_AUTH_ATTEMPTS = 3

# The red line in the credential dialog when the server refuses, verbatim from mstsc.
AUTH_FAILED_MESSAGE = "The credentials did not work. Please try again."

# How often to re-read the state of the window FreeRDP opened for itself. Each
# round is an xprop process and runs for the whole session, so this is deliberately
# slow: it only has to notice a minimise or a full-screen toggle.
REMOTE_POLL_SECONDS = 2

# How long the connection dialog stays up after Connect while waiting for
# FreeRDP's own window to appear, when there is no way to detect it. Long enough
# that a normal handshake finishes first, short enough not to sit over the session.
CONNECTING_FALLBACK_SECONDS = 4

# How long a session status ("Attempting to reconnect…") stays on the connection
# bar after the last line about it. FreeRDP announces that it is retrying but
# never announces that it succeeded, so silence is the only signal there is: once
# the lines stop, the reconnect either worked or the session is gone. Long enough
# to outlast the gap between two retries, short enough that a bar reading
# "reconnecting" is never lying for long.
SESSION_STATUS_LINGER_SECONDS = 10




class MainWindow(Gtk.ApplicationWindow):
    def __init__(
        self,
        application,
        settings: Settings | None = None,
        *,
        public: bool = False,
    ):
        super().__init__(application=application, title=APP_NAME)
        self.settings = settings or Settings.new_default()
        self.session: Session | None = None
        self._session_window = None      # embedded session window (LUMENRDC_EMBED mode)
        self._bar_window = None          # floating connection bar when FreeRDP opens its own window
        self._remote = None              # FreeRDP's window, seen over X11
        # /public mode: don't touch the keyring or the connected-machines history.
        self.public = public
        self._connecting = False
        # Recursion guard: load profile -> load_settings -> refill combo -> emit
        # "changed" -> load profile again.
        self._applying_profile = False
        # Count login attempts for the current connection, and the certificate
        # fingerprint already approved — on a password re-ask, reuse it and skip
        # re-checking the certificate (the user already agreed).
        self._auth_attempts = 0
        self._fingerprint: str | None = None

        self.set_resizable(True)
        self.set_default_size(*COLLAPSED_SIZE)
        c.apply_window_icon(self)
        self._apply_style_classes()

        root = c.vbox(spacing=0)
        self.add(root)

        self.info = Gtk.InfoBar()
        self.info.set_no_show_all(True)
        self.info_label = c.label("")
        self.info.get_content_area().add(self.info_label)
        self.info.connect("response", self._on_info_response)
        self.info.set_show_close_button(True)
        self._update_url: str | None = None      # the update bar's "View" link
        self._update_button = None               # the "View" button, added once
        self._info_timeout: int | None = None    # the running auto-hide countdown
        self._connecting_hide: int | None = None  # deferred hide while a session starts
        self._status_timeout: int | None = None  # countdown to clearing the session status
        root.pack_start(self.info, False, False, 0)

        root.pack_start(self._build_header(), False, False, 0)
        self.simple = _SimplePanel(self)
        root.pack_start(self.simple, False, False, 0)

        self.notebook = Gtk.Notebook()
        self.notebook.set_no_show_all(True)
        c.set_margins(self.notebook, c.SPACING)
        self.tabs = [
            (GeneralTab(self), "_General"),
            (DisplayTab(self), "_Display"),
            (LocalResourcesTab(self), "_Local Resources"),
            (ExperienceTab(self), "E_xperience"),
            (AdvancedTab(self), "_Advanced"),
            (AboutTab(self), "A_bout"),
        ]
        for tab, title in self.tabs:
            label = Gtk.Label()
            label.set_text_with_mnemonic(title)
            self.notebook.append_page(tab, label)
        root.pack_start(self.notebook, True, True, 0)

        root.pack_start(self._build_actions(), False, False, 0)

        self.connect("delete-event", self._on_delete)
        self.connect("key-press-event", self._on_key_press)
        self.simple.load(self.settings)

    # ------------------------------------------------------------------ build UI

    def _apply_style_classes(self) -> None:
        """Tag the window so style.css can recognize it. Only one light palette."""
        c.apply_theme_class(self)

    def _build_header(self) -> Gtk.Widget:
        box = c.hbox(spacing=c.MARGIN, margin=c.MARGIN)
        box.pack_start(c.app_image(48), False, False, 0)
        title = Gtk.Label()
        title.set_markup(
            "<span size='large'>Remote Desktop</span>\n"
            f"<span size='x-large' weight='bold'>{APP_BRAND}</span>"
        )
        title.set_xalign(0.0)
        title.get_style_context().add_class("lumen-title")
        box.pack_start(title, True, True, 0)
        return box

    def _build_actions(self) -> Gtk.Widget:
        box = c.hbox(margin=c.MARGIN)
        self.options_btn = Gtk.ToggleButton()
        self.options_btn.set_label("Show _Options")
        self.options_btn.set_use_underline(True)
        self.options_btn.connect("toggled", self._on_toggle_options)
        box.pack_start(self.options_btn, False, False, 0)

        help_btn = c.button("_Help", self._on_help)
        box.pack_end(help_btn, False, False, 0)

        self.connect_btn = c.button("Co_nnect", lambda *_: self.on_connect())
        self.connect_btn.get_style_context().add_class("suggested-action")
        self.connect_btn.set_can_default(True)
        box.pack_end(self.connect_btn, False, False, 0)
        self.set_default(self.connect_btn)
        return box

    # ------------------------------------------------------------ mode switch

    def _on_toggle_options(self, button) -> None:
        expanded = button.get_active()
        if expanded:
            self.simple.store(self.settings)
            self.load_settings(self.settings)
            self.simple.hide()
            # show_all() does nothing while no_show_all is set, so clear the flag first.
            self.notebook.set_no_show_all(False)
            self.notebook.show_all()
            button.set_label("Hide _Options")
            self.resize(*EXPANDED_SIZE)
        else:
            # Store from the tabs explicitly, mirroring the branch above. Not
            # store_settings(): that dispatches on options_shown, which the toggle
            # has *already* flipped to False by the time this handler runs, so it
            # would read the collapsed panel and throw away everything just typed
            # in the tabs.
            for tab, _title in self.tabs:
                tab.store(self.settings)
            self.simple.load(self.settings)
            self.notebook.hide()
            self.notebook.set_no_show_all(True)
            self.simple.show_all()
            button.set_label("Show _Options")
            self.resize(COLLAPSED_SIZE[0], 1)

    @property
    def options_shown(self) -> bool:
        return self.options_btn.get_active()

    # ----------------------------------------------------------- model <-> UI

    def load_settings(self, st: Settings) -> None:
        """Load the model onto the entire interface."""
        self.settings = st
        for tab, _title in self.tabs:
            tab.load(st)
        self.simple.load(st)
        self._update_title()

    def store_settings(self) -> None:
        """Store what's currently displayed back into the model."""
        if self.options_shown:
            for tab, _title in self.tabs:
                tab.store(self.settings)
        else:
            self.simple.store(self.settings)

    # ------------------------------------------------------- per-machine profiles

    def apply_profile(self, host: str) -> bool:
        """Pick a machine from the drop-down: reload that machine's saved settings.

        Fills in the user name and (if the keyring has it) the password, so after
        picking you just press Connect. With no profile, keep whatever is typed.
        """
        if self._applying_profile or self.public or not host:
            return False
        st = profiles.load(host)
        if st is None:
            return False
        st.password = creds.load(st)
        st.save_credentials = st.password is not None
        self._applying_profile = True
        try:
            self.load_settings(st)
        finally:
            self._applying_profile = False
        return True

    def apply_typed_host(self, host: str) -> bool:
        """Same as :meth:`apply_profile`, for a machine name that was typed.

        Picking a machine from the drop-down restored everything saved for it, but
        typing the identical name restored nothing — so anyone who types faster
        than they scroll silently connected with default settings and no saved
        account. Only fires when the name actually changes, so it can never undo
        edits made after the machine was chosen.
        """
        host = (host or "").strip()
        if not host or self.public or self._applying_profile:
            return False
        if host.lower() == (self.settings.full_address or "").strip().lower():
            return False
        if not profiles.exists(host):
            return False
        return self.apply_profile(host)

    def _visible_host(self) -> str:
        """Whatever is in the Computer field of the panel currently on screen."""
        combo = self.simple.computer
        if self.options_shown:
            for tab, _title in self.tabs:
                candidate = getattr(tab, "computer", None)
                if candidate is not None:
                    combo = candidate
                    break
        return c.host_combo_text(combo)

    # ------------------------------------------------- profile / history management

    def export_profile(self, host: str) -> None:
        """Export a machine's profile to an ordinary .rdp file.

        Load the profile onto the interface before opening the save dialog: the
        user sees exactly what's about to be written, and the resulting file is
        reusable elsewhere.
        """
        if not profiles.exists(host):
            self.notify(f"No saved settings for {host}.")
            return
        if self.apply_profile(host):
            self.on_save_as()

    def forget_profile(self, host: str) -> bool:
        """Delete a machine's profile (with confirmation). Doesn't touch the history."""
        if not dialogs.ask_yes_no(
            self,
            "Delete saved settings",
            f"Delete the settings saved for {host}?\n\n"
            "The computer stays in the list; only the saved display, device "
            "and logon options are removed.",
        ):
            return False
        profiles.delete(host)
        self._refresh_host_lists()
        self.notify(f"Saved settings for {host} were deleted.")
        return True

    def forget_host(self, host: str) -> bool:
        """Remove a machine from the list, along with its profile and password."""
        if not dialogs.ask_yes_no(
            self,
            "Remove from the list",
            f"Remove {host} from the list of computers?\n\n"
            "Saved settings and saved credentials for this computer are "
            "deleted as well.",
        ):
            return False
        config.remove_recent(host)
        st = profiles.load(host)
        if st is not None and not self.public:
            creds.delete(st)
        profiles.delete(host)
        self._refresh_host_lists()
        self.notify(f"{host} was removed from the list.")
        return True

    def _refresh_host_lists(self) -> None:
        """Redraw the Computer field in both modes after the machine list changes."""
        current = self.settings.full_address
        self.simple.refresh_hosts(current)
        for tab, _title in self.tabs:
            refresh = getattr(tab, "refresh_hosts", None)
            if refresh is not None:
                refresh(current)

    def remember_profile(self) -> None:
        """Save the current settings as the profile of the machine being entered."""
        if self.public:
            return
        profiles.save(self.settings)
        st = self.settings
        if st.save_credentials and st.password and creds.is_available():
            creds.save(st, st.password)

    def _update_title(self) -> None:
        path = self.settings.path
        if path:
            self.set_title(f"{os.path.basename(path)} — {APP_NAME}")
        else:
            self.set_title(APP_NAME)

    def notify(self, message: str) -> None:
        """A thin notification bar at the top of the window, auto-hiding after a few seconds."""
        self.info_label.set_text(message)
        self.info.set_message_type(Gtk.MessageType.INFO)
        # The bar is shared with the "new version" banner, whose View button is
        # added once and outlives it. Without hiding it here, an ordinary message
        # like "Saved office.rdp." would come with a View button that opens a
        # download page — a button that has nothing to do with what it sits next to.
        self._hide_update_button()
        self.info.show()
        self.info_label.show()
        self._arm_info_timeout(message)

    def _hide_update_button(self) -> None:
        self._update_url = None
        if self._update_button is not None:
            self._update_button.hide()

    def _arm_info_timeout(self, message: str) -> None:
        """Start the auto-hide countdown, replacing any countdown already running.

        Each notification used to add its own timeout without cancelling the last,
        so a burst of messages left several running and the bar disappeared on the
        first one's schedule rather than the last one's.
        """
        self._cancel_info_timeout()
        self._info_timeout = GLib.timeout_add_seconds(6, self._hide_info, message)

    def _cancel_info_timeout(self) -> None:
        if self._info_timeout is not None:
            GLib.source_remove(self._info_timeout)
            self._info_timeout = None

    def _hide_info(self, message: str) -> bool:
        self._info_timeout = None
        if self.info_label.get_text() == message:
            self.info.hide()
        return False

    # Response id for the "View" button of the new-version bar.
    _RESPONSE_VIEW_UPDATE = 1001

    def _on_info_response(self, bar, response) -> None:
        if response == self._RESPONSE_VIEW_UPDATE and self._update_url:
            try:
                Gtk.show_uri_on_window(self, self._update_url, Gtk.get_current_event_time())
            except Exception:
                pass
        self._cancel_info_timeout()
        bar.hide()

    def show_update_banner(self, version: str, url: str) -> None:
        """A "new version" bar at the top of the window, with a View button that
        opens the download page. Doesn't auto-hide — the user closes it or presses View."""
        self._update_url = url
        if self._update_button is None:
            self._update_button = self.info.add_button(
                "View", self._RESPONSE_VIEW_UPDATE
            )
        # This banner waits for the user; a countdown left over from an earlier
        # notification would pull it away mid-read.
        self._cancel_info_timeout()
        self.info_label.set_text(f"LumenRDC {version} is available.")
        self.info.set_message_type(Gtk.MessageType.INFO)
        self.info.show()
        self.info_label.show()
        self._update_button.show()

    # -------------------------------------------------------------- file .rdp

    def on_open(self) -> None:
        chooser = Gtk.FileChooserDialog(
            title="Open a saved connection",
            transient_for=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        chooser.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        chooser.add_button("_Open", Gtk.ResponseType.OK)
        chooser.set_current_folder(default_rdp_dir())
        chooser.add_filter(_rdp_filter())
        chooser.add_filter(_all_filter())
        if chooser.run() == Gtk.ResponseType.OK:
            path = chooser.get_filename()
            chooser.destroy()
            self.open_path(path)
        else:
            chooser.destroy()

    def open_path(self, path: str) -> bool:
        try:
            st = Settings.load(path)
        except OSError as exc:
            dialogs.show_error(
                self, "Cannot open file", f"{path}\n\n{exc.strerror or exc}"
            )
            return False
        st.password = creds.load(st)
        st.save_credentials = st.password is not None
        self.load_settings(st)
        return True

    def on_save(self) -> None:
        self.store_settings()
        if not self.settings.path:
            self.on_save_as()
            return
        self._write(self.settings.path)

    def on_save_as(self) -> None:
        self.store_settings()
        chooser = Gtk.FileChooserDialog(
            title="Save connection",
            transient_for=self,
            action=Gtk.FileChooserAction.SAVE,
        )
        chooser.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        chooser.add_button("_Save", Gtk.ResponseType.OK)
        chooser.set_do_overwrite_confirmation(True)
        chooser.set_current_folder(
            os.path.dirname(self.settings.path) if self.settings.path
            else default_rdp_dir()
        )
        chooser.set_current_name(
            os.path.basename(self.settings.path) if self.settings.path
            else self.settings.suggested_filename()
        )
        chooser.add_filter(_rdp_filter())
        if chooser.run() == Gtk.ResponseType.OK:
            path = chooser.get_filename()
            if not path.lower().endswith(".rdp"):
                path += ".rdp"
            chooser.destroy()
            self._write(path)
        else:
            chooser.destroy()

    def _write(self, path: str) -> None:
        try:
            self.settings.save(path)
        except OSError as exc:
            dialogs.show_error(
                self, "Cannot save file", f"{path}\n\n{exc.strerror or exc}"
            )
            return
        # Saving a file also saves that machine's profile: next time you pick the
        # machine from the drop-down, the full settings come back, with user name
        # and password.
        self.remember_profile()
        self._update_title()
        self.notify(f"Saved {os.path.basename(path)}.")

    # --------------------------------------------------------------- help

    def _on_help(self, _button) -> None:
        binary_line = "FreeRDP was not found on this computer."
        try:
            binary, kind = freerdp.find_binary()
            binary_line = f"Using {binary} ({kind} client)."
        except freerdp.FreeRdpNotFound:
            binary_line += f" Install it with: {freerdp.INSTALL_HINT}"

        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=APP_NAME,
        )
        dialog.format_secondary_text(
            "Type the name or IP address of the computer you want to control, "
            "then click Connect. Click \"Show Options\" to change the display, "
            "audio, redirected devices and advanced settings; the configuration "
            "can be saved to an .rdp file that other RDP clients can read as "
            "well.\n\n"
            "Picking a computer from the drop-down list restores the settings "
            "and credentials saved for that computer.\n\n"
            "In a session:\n"
            "    Ctrl+Alt+Enter\t Enter or leave full screen\n"
            "    Ctrl+Alt+End\t Send Ctrl+Alt+Del to the remote computer\n\n"
            + binary_line
        )
        dialog.run()
        dialog.destroy()

    # ------------------------------------------------------------- connect

    def on_connect(self) -> None:
        if self._connecting or (self.session and self.session.is_running):
            return
        # Pressing Enter in the Computer field goes straight here without ever
        # firing focus-out, so this is the last chance to notice that the machine
        # typed is one we have settings for. Must run before store_settings(),
        # which overwrites the address we compare against.
        self.apply_typed_host(self._visible_host())
        self.store_settings()
        st = self.settings

        if not st.host:
            dialogs.show_error(
                self,
                "Computer name is missing",
                "Type the name or IP address of the remote computer.",
            )
            return
        if not freerdp.is_available():
            dialogs.show_error(
                self,
                "FreeRDP was not found",
                "This app needs FreeRDP to open a remote session.",
                detail=f"Install it with:\n    {freerdp.INSTALL_HINT}",
            )
            return

        self._connecting = True
        self._auth_attempts = 0
        self.connect_btn.set_sensitive(False)
        self._check_certificate()

    # -- step 1: certificate -------------------------------------------------

    def _check_certificate(self) -> None:
        st = self.settings
        if st.authentication_level == S.AUTH_CONNECT_NO_WARN:
            self._ask_credentials(None)
            return

        progress = _ProgressDialog(
            self,
            f"Verifying the identity of {st.host}...",
            on_cancel=self._reset_connect,
        )
        host, port = st.host, st.port
        result: dict = {}

        def work():
            try:
                result["cert"] = certs.fetch(host, port)
            except certs.CertError as exc:
                result["error"] = str(exc)
            except OSError as exc:                    # unexpected network error
                result["error"] = str(exc)
            GLib.idle_add(done)

        def done():
            # Cancel already put the interface back; the socket just took its time
            # noticing. Drop the answer on the floor rather than reopening dialogs
            # over a user who has moved on.
            if progress.cancelled:
                return False
            progress.close_now()
            self._on_certificate(result.get("cert"), result.get("error"))
            return False

        threading.Thread(target=work, daemon=True).start()
        progress.show_all()

    def _on_certificate(self, cert, error: str | None) -> None:
        st = self.settings
        if cert is None:
            if st.authentication_level == S.AUTH_DO_NOT_CONNECT:
                dialogs.show_error(
                    self,
                    "The remote computer could not be verified",
                    error or "The server certificate could not be retrieved.",
                )
                self._reset_connect()
                return
            # Couldn't fetch the certificate (old server, blocked network...) —
            # let FreeRDP check it as usual.
            self._ask_credentials(None)
            return

        if certs.is_trusted(cert.host, cert.port, cert.fingerprint):
            self._ask_credentials(cert.fingerprint)
            return

        if not cert.problems:
            # Valid certificate matching the name: nothing to warn about.
            self._ask_credentials(cert.fingerprint)
            return

        if st.authentication_level == S.AUTH_DO_NOT_CONNECT:
            dialogs.show_error(
                self,
                "Not connected",
                "The server certificate is not valid and you chose not to "
                "connect in that case.",
                detail="\n".join(cert.problems),
            )
            self._reset_connect()
            return

        ok, remember = dialogs.ask_trust_certificate(self, cert)
        if not ok:
            self._reset_connect()
            return
        if remember:
            certs.trust(cert.host, cert.port, cert.fingerprint)
        self._ask_credentials(cert.fingerprint)

    # -- step 2: credentials -------------------------------------------------

    def _ask_credentials(self, fingerprint: str | None) -> None:
        st = self.settings
        password = st.password or (None if self.public else creds.load(st))
        allow_save = creds.is_available() and not self.public

        if not st.username or not password or st.prompt_for_credentials:
            answer = dialogs.ask_credentials(
                self, st, password=password or "", allow_save=allow_save
            )
            if answer is None:
                self._reset_connect()
                return
            username, domain, password, remember = answer
            st.username = username
            # Always overwrite: a bare user name in the dialog means no domain.
            st.domain = domain
            st.password = password
            st.save_credentials = remember and allow_save
            if not allow_save:
                pass
            elif remember and password:
                creds.save(st, password)
            else:
                creds.delete(st)
        else:
            st.password = password

        self._start_session(fingerprint)

    # -- step 3: run FreeRDP -------------------------------------------------

    def _start_session(self, fingerprint: str | None) -> None:
        st = self.settings
        self._fingerprint = fingerprint
        self._auth_attempts += 1
        if not self.public:
            config.add_recent(st.full_address)
            self._save_default_rdp()
            # Remember this connection's full settings for that machine.
            self.remember_profile()

        # Embedded mode: open the app's own session window, get its XID and pass
        # it to FreeRDP via /parent-window. If the XID can't be obtained, fall
        # back to a separate window.
        parent_xid: int | None = None
        if embed.should_embed(st):
            parent_xid = self._open_embedded_window(st)
        elif embed.wants_embed():
            # If it can't embed, say why plainly rather than leaving the user guessing.
            if st.use_multimon:
                reason = (
                    '"Use all my monitors" is on — an embedded session can only '
                    "use one monitor"
                )
            else:
                reason = (
                    f"backend {'X11' if embed.backend_is_x11() else 'not X11'}, "
                    f"Gtk.Socket {'present' if embed.socket_available() else 'missing'}"
                )
            print(f"lumenrdc: not embedding the session ({reason}).", file=sys.stderr)

        # The connection bar is the app's own in two cases: an embedded session,
        # and a session FreeRDP opens itself but whose window we can control over
        # X11. Both need FreeRDP's mouse grab turned off, otherwise the bar shows
        # but its buttons don't respond — see build_args.
        detached_bar = (
            parent_xid is None
            and st.display_connection_bar
            and remote_window.available()
        )
        own_bar = parent_xid is not None or detached_bar
        if parent_xid is None and st.display_connection_bar and not detached_bar:
            print(
                "lumenrdc: xprop (the x11-utils package) is missing, so using "
                "FreeRDP's floatbar instead of the app's connection bar.",
                file=sys.stderr,
            )

        self.session = Session(
            st,
            password=st.password,
            cert_fingerprint=fingerprint,
            parent_window=parent_xid,
            floatbar=not own_bar,
            on_exit=self._on_session_exit,
            on_status=self._on_session_status,
        )
        try:
            self.session.start()
        except (freerdp.FreeRdpNotFound, OSError) as exc:
            self.session = None
            self._close_embedded_window()
            dialogs.show_error(self, "The remote session could not be started", str(exc))
            self._reset_connect()
            return

        if detached_bar:
            self._attach_detached_bar(st)

        # The window hides while the session runs; keep the app alive with hold()
        # so GTK doesn't consider it finished.
        app = self.get_application()
        if app is not None:
            app.hold()

        if parent_xid is not None:
            # The embedded window is already up with its own spinner — nothing is
            # gained by leaving the dialog on top of it.
            self.hide()
        else:
            # FreeRDP opens its window only once the handshake is done. Hiding at
            # this point leaves the screen empty for those seconds, so stay up and
            # say what's happening until there is something to look at.
            self._await_remote_window(st)

    # -- waiting for FreeRDP's own window (non-embedded) ---------------------

    def _await_remote_window(self, st: Settings) -> None:
        """Keep the dialog up, saying what it is doing, until the session shows up."""
        self.notify(f"Connecting to {st.host}...")
        self._cancel_connecting_hide()
        self._connecting_hide = GLib.timeout_add_seconds(
            CONNECTING_FALLBACK_SECONDS, self._on_connecting_timeout
        )

    def _on_connecting_timeout(self) -> bool:
        # Clear the id first: the source is destroying itself by returning False,
        # so removing it again from _hide_for_session would be removing it twice.
        self._connecting_hide = None
        self._hide_for_session()
        return False

    def _on_remote_window_found(self) -> None:
        """FreeRDP's window is on screen — the dialog has nothing left to say."""
        self._hide_for_session()

    def _hide_for_session(self) -> None:
        self._cancel_connecting_hide()
        # Only if a session is still running: if it failed in the meantime the
        # dialog is back in the user's hands and must not be pulled away.
        if self.session is not None:
            self.hide()

    def _cancel_connecting_hide(self) -> None:
        if self._connecting_hide is not None:
            GLib.source_remove(self._connecting_hide)
            self._connecting_hide = None

    def _open_embedded_window(self, st: Settings) -> int | None:
        """Open the embedded session window and return the socket's XID, or None on failure."""
        app = self.get_application()
        window = embed.SessionWindow(
            app,
            freerdp.default_window_title(st),
            on_disconnect=self._on_embed_disconnect,
            # The Display tab decides: open straight into full screen, and whether
            # the connection bar starts pinned or auto-hides.
            fullscreen=st.fullscreen,
            pinned=st.pin_connection_bar or not st.display_connection_bar,
        )
        window.show_all()
        window.realize()
        window.view.socket.realize()
        xid = window.xid
        if not xid:
            window.destroy()
            return None
        self._session_window = window
        return xid

    # -- connection bar when FreeRDP opens its own window (multimon) ---------

    def _attach_detached_bar(self, st: Settings) -> None:
        """Build a connection bar floating over the window FreeRDP opens.

        That window only appears after the handshake completes, so it must be
        polled repeatedly; once found, the bar follows it and its buttons control
        it over X11.
        """
        bar = embed.ConnectionBar(
            freerdp.default_window_title(st),
            pinned=st.pin_connection_bar,
            on_disconnect=self._on_embed_disconnect_detached,
            on_minimize=self._on_detached_minimize,
            # No full-screen button: the window belongs to FreeRDP, changing
            # _NET_WM_STATE from outside isn't heard (it keeps the state
            # internally), and sending Ctrl+Alt+Enter via XTEST under XWayland
            # delivers the key to the compositor's focus rather than the right
            # window — both measured. FreeRDP's own Ctrl+Alt+Enter shortcut still
            # works, and that's the reliable path.
            allow_fullscreen=False,
        )
        window = embed.ConnectionBarWindow(None, bar, anchor=self._detached_anchor)
        self._bar_window = window
        self._remote = None
        self._remote_tries = 0
        # 500ms while still searching, to find the window quickly; once found,
        # stretch out — the state only changes when the user minimises or goes
        # full screen, and each round costs an xprop process for the whole session.
        GLib.timeout_add(500, self._poll_remote_window)

    def _poll_remote_window(self) -> bool:
        """Find FreeRDP's window, then keep the bar in sync with its state."""
        if self.session is None or self._bar_window is None:
            return False

        if self._remote is None:
            pid = self.session.process.pid if self.session.process else None
            if pid is not None:
                self._remote = remote_window.RemoteWindow.find_for_pid(pid)
            self._remote_tries += 1
            if self._remote is None:
                # ~15 seconds: enough for even a slow handshake, then stop polling.
                return self._remote_tries < 30
            self._bar_window.show_bar()
            self._on_remote_window_found()
            GLib.timeout_add_seconds(REMOTE_POLL_SECONDS, self._poll_remote_window)
            return False

        alive, minimised, fullscreen = self._remote.snapshot()
        if not alive:
            self._bar_window.hide()
            return False
        if minimised:
            self._bar_window.hide()
        else:
            self._bar_window.show_bar()
            self._bar_window.bar.set_fullscreen_state(fullscreen)
        return True

    def _detached_anchor(self):
        """(x, y, width) to place the bar: the top edge of the primary monitor, like mstsc.

        Anchoring to FreeRDP's window means that with multiple monitors the bar
        lands right at the seam between two of them, so pick the primary monitor
        for legibility.
        """
        display = Gdk.Display.get_default()
        monitor = None
        if display is not None:
            monitor = display.get_primary_monitor() or display.get_monitor(0)
        if monitor is None:
            return 0, 0, 1920
        rect = monitor.get_geometry()
        return rect.x, rect.y, rect.width

    def _on_detached_minimize(self) -> None:
        if self._remote is not None:
            self._remote.iconify()
            self._bar_window.hide()

    def _on_embed_disconnect_detached(self) -> None:
        if self.session is not None:
            self.session.stop()

    def _close_embedded_window(self) -> None:
        if self._session_window is not None:
            self._session_window.destroy()
            self._session_window = None
        if self._bar_window is not None:
            self._bar_window.destroy()
            self._bar_window = None
            self._remote = None

    def _on_embed_disconnect(self, _window) -> None:
        # The user pressed disconnect on the embedded window's connection bar.
        if self.session is not None:
            self.session.stop()

    def _on_session_status(self, message: str) -> None:
        # Called from Session's stderr-reading thread — hop to the main thread.
        GLib.idle_add(self._on_session_status_main, message)

    def _on_session_status_main(self, message: str) -> bool:
        """Report what the session is doing (an auto-reconnect, mainly).

        This has to land on the connection bar floating over the session: the
        connection dialog is hidden for the whole session, so a message left only
        in its InfoBar is a message nobody sees until it's already stale.
        """
        for bar in self._session_bars():
            bar.set_status(message)
        self._arm_status_clear()
        self.notify(message)
        return False

    def _arm_status_clear(self) -> None:
        """Put the host name back once the status lines stop coming.

        Without this the bar keeps saying "Attempting to reconnect…" for the rest
        of a session that reconnected successfully seconds ago — there is no
        "reconnected" line from FreeRDP to react to. Each new line pushes the
        deadline back, so a long retry sequence never clears mid-way.
        """
        self._cancel_status_clear()
        self._status_timeout = GLib.timeout_add_seconds(
            SESSION_STATUS_LINGER_SECONDS, self._on_status_linger_done
        )

    def _on_status_linger_done(self) -> bool:
        # Cleared first: returning False destroys the source, so cancelling it
        # again inside _clear_session_status would be removing it twice.
        self._status_timeout = None
        self._clear_session_status()
        return False

    def _cancel_status_clear(self) -> None:
        if self._status_timeout is not None:
            GLib.source_remove(self._status_timeout)
            self._status_timeout = None

    def _session_bars(self) -> list:
        """The connection bars currently drawn over a session, in either mode."""
        bars = []
        if self._session_window is not None:
            bars.append(self._session_window.view.bar)
        if self._bar_window is not None:
            bars.append(self._bar_window.bar)
        return bars

    def _clear_session_status(self) -> None:
        self._cancel_status_clear()
        for bar in self._session_bars():
            bar.set_status(None)

    def _on_session_exit(self, code: int, message: str | None) -> None:
        # Called from Session's background thread. Classify here, while the
        # session (and its stderr) is still at hand: FreeRDP 3 reports a
        # refused Kerberos logon with a generic exit code.
        session = self.session
        bad_password = freerdp.is_bad_password(
            code, session.stderr_tail if session is not None else ""
        )
        GLib.idle_add(self._on_session_exit_main, code, message, bad_password)

    def _on_session_exit_main(
        self, code: int, message: str | None, bad_password: bool = False
    ) -> bool:
        self.session = None
        # A session that ends before its window ever appeared would otherwise be
        # followed by the deferred hide, taking the dialog away just as the user
        # gets it back.
        self._cancel_connecting_hide()
        # The bars are about to be destroyed; a timer still holding a reference
        # to them has nothing left to clear.
        self._cancel_status_clear()
        self._close_embedded_window()
        self._reset_connect()
        app = self.get_application()
        if app is not None:
            app.release()
        self.show()
        self.present()
        # Wrong password: mstsc re-asks immediately rather than showing a generic error screen.
        # A locked account is deliberately not re-asked: more tries keep it locked.
        if bad_password and self._retry_credentials():
            return False
        if message:
            dialogs.show_error(self, "The remote session has ended", message)
        return False

    def _retry_credentials(self) -> bool:
        """Re-ask for account/password after the server refuses.

        True means the session was restarted; False lets the old path report the
        error. When the attempts run out, stop — don't keep asking forever, three
        strikes like mstsc.
        """
        if self._auth_attempts >= MAX_AUTH_ATTEMPTS:
            return False
        st = self.settings
        allow_save = creds.is_available() and not self.public
        answer = dialogs.ask_credentials(
            self, st, password="", error=AUTH_FAILED_MESSAGE, allow_save=allow_save
        )
        if answer is None:
            return False

        username, domain, password, remember = answer
        st.username = username
        st.domain = domain
        st.password = password
        st.save_credentials = remember and allow_save
        if allow_save:
            if remember and password:
                creds.save(st, password)
            else:
                # The old password was wrong: drop it from the keyring, so next
                # time it doesn't auto-fill that same wrong value.
                creds.delete(st)

        self._connecting = True
        self.connect_btn.set_sensitive(False)
        self._start_session(self._fingerprint)
        return True

    def _reset_connect(self) -> None:
        self._connecting = False
        self.connect_btn.set_sensitive(True)

    def _save_default_rdp(self) -> None:
        """Write the last configuration to Default.rdp, like mstsc."""
        if self.settings.path:
            return
        try:
            path = config.default_rdp_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.settings.rdp.dump(path)
            self.settings.rdp.path = None      # still treated as an unnamed connection
        except OSError:
            pass

    # --------------------------------------------------------------- closing

    def _on_key_press(self, _widget, event) -> bool:
        """Esc closes the window like the mstsc dialog; doesn't close while a
        session is running (so _on_delete can ask for confirmation first)."""
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _on_delete(self, _widget, _event) -> bool:
        if self.session and self.session.is_running:
            if not dialogs.ask_yes_no(
                self,
                "A remote session is running",
                "Closing the app will disconnect the running session. Continue?",
            ):
                return True
            self.session.stop()
        return False


class _SimplePanel(Gtk.Box):
    """The body before options are opened: just the computer and user name."""

    def __init__(self, window: MainWindow):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=c.SPACING)
        self.window = window
        c.set_margins(self, c.MARGIN)

        labels = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.computer = c.host_combo()
        entry = self.computer.get_child()
        entry.set_activates_default(True)
        entry.set_placeholder_text("Example: computer.fabrikam.com")
        self.computer.connect("changed", self._on_computer_changed)
        entry.connect("focus-out-event", self._on_computer_focus_out)
        c.attach_host_menu(self.computer, window)
        self.pack_start(c.field_row("_Computer:", self.computer, labels), False, False, 0)

        self.username = Gtk.Entry()
        self.username.set_activates_default(True)
        self.pack_start(
            c.field_row("_User name:", self.username, labels), False, False, 0
        )

        self.hint = c.dim("You will be asked for credentials when you connect.")
        self.pack_start(self.hint, False, False, 0)

    def load(self, st: Settings) -> None:
        c.fill_host_combo(self.computer, st.full_address)
        self.username.set_text(st.display_username)
        if not self.window.public and creds.has_saved(st):
            self.hint.set_markup(
                "<small>Saved credentials will be used to connect.</small>"
            )
        else:
            self.hint.set_markup(
                "<small>You will be asked for credentials when you connect.</small>"
            )

    def refresh_hosts(self, current: str) -> None:
        c.fill_host_combo(self.computer, current)

    def store(self, st: Settings) -> None:
        st.full_address = c.host_combo_text(self.computer)
        st.set_display_username(self.username.get_text())

    def _on_computer_changed(self, combo) -> None:
        """Pick a machine from the list -> refill that machine's saved settings.

        Only reacts when the user picks from the list (``get_active`` != -1);
        typing by hand leaves active at -1, so nothing is touched.
        """
        if combo.get_active() < 0:
            return
        self.window.apply_profile(c.host_combo_text(combo))

    def _on_computer_focus_out(self, *_args) -> bool:
        """Leaving the field with a machine name typed by hand loads its profile.

        Done on focus-out rather than on every keystroke: a name is only complete
        once the user moves on, and reloading mid-word would fight the typing.
        """
        self.window.apply_typed_host(c.host_combo_text(self.computer))
        return False


class _ProgressDialog(Gtk.Dialog):
    """A "working" dialog with a Cancel button, for waiting on a background task.

    ``on_cancel`` runs the moment Cancel is pressed, not when the background work
    finally notices. A TCP connection to an unreachable host takes the full
    timeout to fail, and without this the dialog would vanish while Connect stayed
    greyed out for another ten seconds — pressing Cancel has to give the interface
    straight back.
    """

    def __init__(self, parent, message: str, *, on_cancel=None):
        super().__init__(title=APP_NAME, transient_for=parent, modal=True)
        self.cancelled = False
        self._on_cancel = on_cancel
        self.set_deletable(False)
        self.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        self.connect("response", self._on_response)

        body = c.hbox(spacing=c.MARGIN, margin=c.MARGIN)
        spinner = Gtk.Spinner()
        spinner.start()
        body.pack_start(spinner, False, False, 0)
        body.pack_start(c.label(message, wrap=True), True, True, 0)
        self.get_content_area().add(body)

    def _on_response(self, _dialog, _response) -> None:
        if self.cancelled:
            return
        self.cancelled = True
        self.destroy()
        if self._on_cancel is not None:
            self._on_cancel()

    def close_now(self) -> None:
        self.destroy()


def _rdp_filter() -> Gtk.FileFilter:
    f = Gtk.FileFilter()
    f.set_name("Remote Desktop Connection files (*.rdp)")
    f.add_pattern("*.rdp")
    f.add_pattern("*.RDP")
    return f


def _all_filter() -> Gtk.FileFilter:
    f = Gtk.FileFilter()
    f.set_name("All files")
    f.add_pattern("*")
    return f
