"""Gtk.Application: build the initial Settings from the command line, then open the window."""

from __future__ import annotations

import os

from gi.repository import Gdk, Gio, GLib, Gtk

from .. import APP_ID, APP_NAME, WM_CLASS, config, creds, env
from ..cli import Options
from ..settings import Settings
from . import common, dialogs
from .main_window import MainWindow


class Application(Gtk.Application):
    def __init__(self, options: Options | None = None):
        # NON_UNIQUE: mstsc allows several connection windows open at once.
        super().__init__(
            application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE
        )
        self.options = options or Options()
        self.window: MainWindow | None = None

    def do_activate(self) -> None:
        if self.window is not None:
            self.window.present()
            return

        settings, load_error = _initial_settings(self.options)
        self.window = MainWindow(self, settings, public=self.options.public)
        self.window.load_settings(settings)
        self.window.show_all()
        self.window.notebook.hide()

        if self.options.edit:
            self.window.options_btn.set_active(True)
        if load_error:
            dialogs.show_error(self.window, "Cannot open file", load_error)
        elif self.options.open_file:
            # Desktop action "Open a connection file...": go straight to the file
            # chooser, with the main window behind it.
            GLib.idle_add(self.window.on_open)
        elif self.options.auto_connect:
            GLib.idle_add(self.window.on_connect)

        _warm_freerdp_cache()
        _maybe_check_updates(self.window)

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        GLib.set_application_name(APP_NAME)
        GLib.set_prgname(WM_CLASS)
        _install_css()


def _warm_freerdp_cache() -> None:
    """Probe FreeRDP in the background while the user is still typing a host name.

    Both probes run subprocesses with a 10-second timeout, and without this they
    would run on the main loop at the moment Connect is pressed — the worst
    possible time. See :func:`lumenrdc_app.freerdp.warm_cache`.
    """
    import threading

    from .. import freerdp

    threading.Thread(target=freerdp.warm_cache, daemon=True).start()


def _maybe_check_updates(window) -> None:
    """Check for a new version in a background thread at startup, if the user has
    it on and more than a day has passed. If a new version (not yet announced) is
    found, show a bar at the top of the window.

    Everything runs in the background and swallows errors: the update check must
    never slow down or get in the way of opening the app.
    """
    import threading
    import time

    from .. import config, updates

    if updates.update_disabled() or not config.update_auto_enabled():
        return
    if time.time() - config.update_last_check() < updates.CHECK_INTERVAL:
        return

    def worker():
        result = updates.check()
        GLib.idle_add(_apply_update_result, window, result)

    threading.Thread(target=worker, daemon=True).start()


def _apply_update_result(window, result) -> bool:
    import time

    from .. import config

    config.set_update_last_check(time.time())
    if result.error or not result.available or result.release is None:
        return False
    version = result.release.version
    # Already announced this version, so don't nag on every launch.
    if version == config.update_notified_version():
        return False
    config.set_update_notified_version(version)
    url = result.release.deb_url or result.release.url
    window.show_update_banner(version, url)
    return False


def _install_css() -> None:
    """Load style.css to force Windows 11-like metrics.

    Skipped if LUMENRDC_NATIVE_THEME is set (keep the native GTK look) or if there
    is no screen (headless test runs). The provider uses the APPLICATION level so
    it still sits below the user's hand-written CSS and doesn't touch other apps.
    """
    if env("NATIVE_THEME"):
        return
    screen = Gdk.Screen.get_default()
    if screen is None:
        return
    css_path = os.path.join(os.path.dirname(__file__), "style.css")
    if not os.path.isfile(css_path):
        return
    provider = Gtk.CssProvider()
    try:
        provider.load_from_path(css_path)
    except GLib.Error:
        return
    Gtk.StyleContext.add_provider_for_screen(
        screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )
    _force_light_theme()


def _force_light_theme() -> None:
    """Always use the light look, just like mstsc on Windows.

    style.css only colors the widgets we build; popup combos, trees, scrollbars…
    still take their colors from the GTK theme. On a dark desktop theme our dark
    text lands on their dark background and can't be read — so force GTK to render
    the light variant for *this process only*. Doesn't touch the desktop's global
    setting.
    """
    settings = Gtk.Settings.get_default()
    if settings is None:
        return
    settings.set_property("gtk-application-prefer-dark-theme", False)
    name = settings.get_property("gtk-theme-name") or ""
    if name.endswith("-dark"):
        settings.set_property("gtk-theme-name", name[: -len("-dark")])


def _initial_settings(opts: Options) -> tuple[Settings, str | None]:
    """The initial Settings: the given file, or Default.rdp, or the defaults."""
    error = None
    settings = None

    if opts.path:
        try:
            settings = Settings.load(opts.path)
        except OSError as exc:
            error = f"{opts.path}\n\n{exc.strerror or exc}"

    if settings is None and not opts.path:
        default_path = config.default_rdp_path()
        if os.path.isfile(default_path):
            try:
                settings = Settings.load(default_path)
                # Default.rdp is only a starting value, not an open file: Save
                # must still ask for a name as it would for a new connection.
                settings.rdp.path = None
            except OSError:
                settings = None

    if settings is None:
        settings = Settings.new_default()

    _apply_overrides(settings, opts)

    if not opts.public:
        settings.password = creds.load(settings)
        settings.save_credentials = settings.password is not None
    return settings, error


def _apply_overrides(st: Settings, opts: Options) -> None:
    """Command-line arguments override the values read from the file."""
    if opts.server:
        st.full_address = opts.server
    if opts.width and opts.height:
        st.desktopwidth = opts.width
        st.desktopheight = opts.height
        st.fullscreen = False
    if opts.fullscreen:
        st.fullscreen = True
    if opts.multimon:
        st.use_multimon = True
    if opts.span:
        st.rdp.set_bool("span monitors", True)
    if opts.admin:
        st.administrative_session = True
    if opts.restricted_admin:
        st.restricted_admin = True
    if opts.prompt:
        st.prompt_for_credentials = True
        st.password = None
