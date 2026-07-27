"""The About tab.

Layout: a gradient header strip (logo, name, version, one intro line), then a
"Developer" block of clickable rows, a support block with two QR codes, and a
footer line.

GTK3 CSS has no ``flex``/``text-transform``/``letter-spacing``, so the text is
done with Pango markup while the CSS only handles background color, rounded
corners and padding (see the ``.lumen-about-*`` block in style.css). The content
is taller than the window, so this tab is a ScrolledWindow.
"""

from __future__ import annotations

import os
import threading

from gi.repository import GLib, Gtk

from ... import APP_BRAND, GITHUB_URL, __version__
from ... import config, updates
from ...settings import Settings
from .. import common as c

# Visible strings are in English to match the rest of the interface.
DEVELOPER = "Nguyễn Hữu Đức"
DEVELOPER_ROLE = "Software Developer · VIETIS"
EMAIL = "duc.nguyenhuu@vietis.com.vn"
PHONE = "0964589910"
PHONE_TEXT = "0964 589 910"

TAGLINE = "Remote desktop client for Linux, powered by FreeRDP"

# Strings for the update-check area.
UPDATE_CHECK = "Check for updates"
UPDATE_CHECKING = "Checking…"
UPDATE_UP_TO_DATE = "You're on the latest version."
UPDATE_AUTO = "Check for updates automatically"
UPDATE_DOWNLOAD = "Download"
UPDATE_DOWNLOAD_INSTALL = "Download & install"
UPDATE_DOWNLOADING = "Downloading…"
UPDATE_OPENING = "Opening installer…"
UPDATE_DL_FAILED = "Download failed — opening the release page."
UPDATE_FAILED = "Couldn't check for updates."

DEVELOPER_TITLE = "Developer"
DONATE_TITLE = "♥ Support the developer"
DONATE_TEXT = (
    "If LumenRDC saves you time every day, a small coffee keeps it improving. "
    "Thank you! 🙏"
)
FOOTER = "Made with ♥ in Vietnam"

# Theme icon names, with fallbacks since no theme has them all.
ICON_PERSON = ("avatar-default-symbolic", "system-users-symbolic", "contact-new")
ICON_MAIL = ("mail-unread-symbolic", "mail-send-symbolic", "emblem-mail")
ICON_PHONE = ("call-start-symbolic", "phone-symbolic", "user-available")
ICON_CODE = ("applications-development-symbolic", "text-x-script", "applications-internet")

ASSETS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")

# The two QR codes: label, file name in assets.
DONATE_QR = [("Bank", "qr-bank.png"), ("PayPal", "qr-paypal.png")]

# The two QR codes must fit on one row in the content column, minus margins and the gap.
QR_SIZE = 118

# The content column doesn't stretch endlessly as the window grows: capped at
# 420px and centered. The options window is 470px wide, so it fits by default;
# when enlarged, the extra space splits evenly on both sides instead of stretching
# the contact rows.
CONTENT_MAX_WIDTH = 420

# Padding: PAD_CARD inside the blocks, GAP between the blocks.
PAD_CARD = 14
GAP = 16


def asset(name: str) -> str:
    return os.path.join(ASSETS, name)


def _now() -> float:
    import time

    return time.time()


def _symbolic(names: tuple[str, ...]) -> Gtk.Image:
    """A small leading-row icon, trying each name until the theme has one."""
    theme = Gtk.IconTheme.get_default()
    for name in names:
        if theme is not None and theme.has_icon(name):
            image = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
            image.set_pixel_size(16)
            return image
    image = Gtk.Image.new_from_icon_name("image-missing", Gtk.IconSize.BUTTON)
    image.set_pixel_size(16)
    return image


class AboutTab(Gtk.ScrolledWindow):
    def __init__(self, host):
        super().__init__()
        self.host_window = host
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.get_style_context().add_class("lumen-about")

        # The content column: fixed width, then centered. set_size_request sets
        # the minimum width, halign=CENTER keeps it from growing with the window —
        # together they make CSS's "max-width + centered".
        column = c.vbox(spacing=GAP)
        column.set_size_request(CONTENT_MAX_WIDTH, -1)
        column.set_halign(Gtk.Align.CENTER)
        c.set_margins(column, GAP)

        column.pack_start(self._hero(), False, False, 0)
        column.pack_start(self._updates(), False, False, 0)
        column.pack_start(self._developer(), False, False, 0)
        column.pack_start(self._donate(), False, False, 0)
        column.pack_start(self._footer(), False, False, 0)

        self.add(column)

    # ------------------------------------------------------------------ build UI

    def _hero(self) -> Gtk.Widget:
        # Gtk.Box ignores padding in CSS, and margin sits OUTSIDE the background —
        # putting it straight on the gradient box would jam the text to the edge.
        # So nest: the outer box holds the background, the inner box holds the
        # margin, which becomes padding.
        hero = c.vbox(spacing=c.SPACING)
        c.set_margins(hero, PAD_CARD + 6)
        hero.set_margin_bottom(PAD_CARD + 8)

        frame = c.vbox(spacing=0)
        frame.get_style_context().add_class("lumen-about-hero")
        frame.add(hero)

        logo = c.app_image(56)
        # Without halign the Gtk.Image stretches full width and its rounded white
        # background covers the gradient strip.
        logo.set_halign(Gtk.Align.CENTER)
        logo.get_style_context().add_class("lumen-about-logo")
        hero.pack_start(logo, False, False, 0)

        title = Gtk.Label()
        title.set_markup(
            f"<span size='x-large' weight='bold'>{c.escape(APP_BRAND)}</span>"
        )
        hero.pack_start(title, False, False, 0)

        # The version chip: centered with a horizontal box so the background hugs
        # just the text rather than stretching the whole strip.
        version = Gtk.Label()
        version.set_markup(f"<small><b>v{c.escape(__version__)}</b></small>")
        version.get_style_context().add_class("lumen-about-ver")
        row = c.hbox()
        row.set_halign(Gtk.Align.CENTER)
        row.pack_start(version, False, False, 0)
        hero.pack_start(row, False, False, 0)

        tagline = Gtk.Label()
        tagline.set_markup(f"<small>{c.escape(TAGLINE)}</small>")
        tagline.set_line_wrap(True)
        tagline.set_justify(Gtk.Justification.CENTER)
        tagline.set_max_width_chars(46)
        hero.pack_start(tagline, False, False, 0)
        return frame

    def _updates(self) -> Gtk.Widget:
        """The update-check area: a button, a status line, an auto-check checkbox.

        Pressing the button runs the check in a background thread (don't freeze
        the UI), then hops back to the main thread to update the label. If a new
        version is found it also shows a Download button. A failed check only
        shows a dimmed line, no error dialog.
        """
        self._checking = False
        self._downloading = False
        self._latest_deb_url: str | None = None
        self._latest_page_url: str | None = None

        rows = c.vbox(spacing=6)
        c.set_margins(rows, 8)

        line = c.hbox(spacing=8)
        self._update_btn = Gtk.Button(label=UPDATE_CHECK)
        self._update_btn.connect("clicked", lambda _b: self.check_for_updates())
        line.pack_start(self._update_btn, False, False, 0)

        self._update_status = Gtk.Label(label="")
        self._update_status.set_xalign(0.0)
        self._update_status.set_line_wrap(True)
        self._update_status.get_style_context().add_class("dim-label")
        line.pack_start(self._update_status, True, True, 0)

        self._download_btn = Gtk.Button(label=UPDATE_DOWNLOAD)
        self._download_btn.get_style_context().add_class("suggested-action")
        self._download_btn.set_no_show_all(True)
        self._download_btn.connect("clicked", lambda _b: self._on_download())
        line.pack_end(self._download_btn, False, False, 0)
        rows.pack_start(line, False, False, 0)

        self._auto_check = Gtk.CheckButton(label=UPDATE_AUTO)
        self._auto_check.set_active(config.update_auto_enabled())
        self._auto_check.connect(
            "toggled", lambda b: config.set_update_auto(b.get_active())
        )
        # If the packager disabled it entirely, lock the checkbox to avoid confusion.
        if updates.update_disabled():
            self._auto_check.set_active(False)
            self._auto_check.set_sensitive(False)
            self._update_btn.set_sensitive(False)
        rows.pack_start(self._auto_check, False, False, 0)

        return self._section("Updates", rows)

    def check_for_updates(self) -> None:
        """Run one check; can be called from the button or at startup."""
        if self._checking or updates.update_disabled():
            return
        self._checking = True
        self._update_btn.set_sensitive(False)
        self._download_btn.hide()
        self._update_status.set_text(UPDATE_CHECKING)

        def worker():
            result = updates.check()
            GLib.idle_add(self._on_check_done, result)

        threading.Thread(target=worker, daemon=True).start()

    def _on_check_done(self, result) -> bool:
        self._checking = False
        self._update_btn.set_sensitive(True)
        config.set_update_last_check(_now())

        if result.error:
            self._update_status.set_text(UPDATE_FAILED)
        elif result.available and result.release is not None:
            rel = result.release
            self._latest_deb_url = rel.deb_url
            self._latest_page_url = rel.url
            # With an attached .deb, a download-and-install button; otherwise fall
            # back to opening the release page in the browser so the user can grab
            # the right build themselves.
            self._download_btn.set_label(
                UPDATE_DOWNLOAD_INSTALL if rel.deb_url else UPDATE_DOWNLOAD
            )
            self._update_status.set_markup(
                f"<b>{c.escape('Version ' + rel.version + ' is available')}</b>"
            )
            self._download_btn.show()
            config.set_update_notified_version(rel.version)
        else:
            self._update_status.set_text(f"{UPDATE_UP_TO_DATE} (v{__version__})")
        return False

    # ---------------------------------------------------------------- download & install

    def _cache_dir(self) -> str:
        base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
        return os.path.join(base, "lumenrdc")

    def _on_download(self) -> None:
        """The Download button: with an attached .deb, download it to the cache
        directory and hand it to the system installer; without a .deb, fall back
        to opening the release page in the browser. The download runs in a
        background thread so the UI doesn't freeze."""
        if self._downloading:
            return
        deb_url = self._latest_deb_url
        if not deb_url:
            self._on_open(None, self._latest_page_url or GITHUB_URL)
            return

        self._downloading = True
        self._download_btn.set_sensitive(False)
        self._update_btn.set_sensitive(False)
        self._update_status.set_text(UPDATE_DOWNLOADING)

        from urllib.parse import unquote, urlparse

        name = os.path.basename(unquote(urlparse(deb_url).path)) or "lumenrdc.deb"
        dest = os.path.join(self._cache_dir(), name)

        def worker():
            state = {"pct": -1}

            def progress(done, total):
                # Only hop to the main thread when the percentage ticks to a new
                # number, otherwise every 64KiB block would be an idle_add and clog it.
                if total:
                    pct = int(done * 100 / total)
                    if pct == state["pct"]:
                        return
                    state["pct"] = pct
                GLib.idle_add(self._on_download_progress, done, total)

            try:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                path = updates.download(deb_url, dest, progress=progress)
            except (updates.UpdateError, OSError):
                GLib.idle_add(self._on_download_failed)
                return
            GLib.idle_add(self._on_download_done, path)

        threading.Thread(target=worker, daemon=True).start()

    def _on_download_progress(self, done: int, total: int | None) -> bool:
        if total:
            self._update_status.set_text(f"{UPDATE_DOWNLOADING} {int(done * 100 / total)}%")
        else:
            self._update_status.set_text(f"{UPDATE_DOWNLOADING} {done // 1024} KiB")
        return False

    def _on_download_done(self, path: str) -> bool:
        self._downloading = False
        self._update_btn.set_sensitive(True)
        self._download_btn.set_sensitive(True)
        self._update_status.set_text(UPDATE_OPENING)
        # Hand the .deb to the desktop installer (GNOME Software / gdebi…): it
        # handles the password prompt and runs dpkg. The app never touches root itself.
        self._on_open(None, "file://" + path)
        return False

    def _on_download_failed(self) -> bool:
        self._downloading = False
        self._update_btn.set_sensitive(True)
        self._download_btn.set_sensitive(True)
        self._update_status.set_text(UPDATE_DL_FAILED)
        # A failed download still has a manual path: open the release page in the browser.
        self._on_open(None, self._latest_page_url or GITHUB_URL)
        return False

    def _developer(self) -> Gtk.Widget:
        rows = c.vbox(spacing=2)
        c.set_margins(rows, 8)
        rows.pack_start(self._name_row(), False, False, 0)
        rows.pack_start(
            self._link_row(ICON_MAIL, EMAIL, f"mailto:{EMAIL}"), False, False, 0
        )
        rows.pack_start(
            self._link_row(ICON_PHONE, PHONE_TEXT, f"tel:{PHONE}"), False, False, 0
        )
        rows.pack_start(
            self._link_row(
                ICON_CODE, GITHUB_URL.replace("https://", ""), GITHUB_URL
            ),
            False,
            False,
            0,
        )
        return self._section(DEVELOPER_TITLE, rows)

    def _section(self, title: str, child: Gtk.Widget) -> Gtk.Widget:
        """A small dimmed heading with a rounded card below it — like .about-h3 +
        .about-rows on the web. Not common.group, because Gtk.Frame draws its
        label over the border, which looks broken once the border is rounded."""
        box = c.vbox(spacing=6)
        head = Gtk.Label()
        head.set_markup(f"<small><b>{c.escape(title)}</b></small>")
        head.set_xalign(0.0)
        head.get_style_context().add_class("lumen-about-h3")
        box.pack_start(head, False, False, 0)

        card = c.vbox(spacing=0)
        card.get_style_context().add_class("lumen-about-card")
        card.add(child)
        box.pack_start(card, False, False, 0)
        return box

    def _name_row(self) -> Gtk.Widget:
        row = c.hbox(spacing=10)
        row.get_style_context().add_class("lumen-about-row")
        row.pack_start(_symbolic(ICON_PERSON), False, False, 0)
        text = Gtk.Label()
        text.set_markup(
            f"<b>{c.escape(DEVELOPER)}</b>\n"
            f"<small>{c.escape(DEVELOPER_ROLE)}</small>"
        )
        text.set_xalign(0.0)
        row.pack_start(text, True, True, 0)
        return row

    def _link_row(self, icon_names: tuple[str, ...], text: str, uri: str) -> Gtk.Widget:
        """A clickable row. A flat button instead of Gtk.LinkButton to avoid the
        underline and to align with the other rows."""
        content = c.hbox(spacing=10)
        content.pack_start(_symbolic(icon_names), False, False, 0)
        lbl = Gtk.Label(label=text)
        lbl.set_xalign(0.0)
        lbl.set_ellipsize(3)             # Pango.EllipsizeMode.END
        lbl.get_style_context().add_class("lumen-about-link")
        content.pack_start(lbl, True, True, 0)

        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.add(content)
        btn.set_tooltip_text(uri)
        btn.get_style_context().add_class("lumen-about-row")
        btn.connect("clicked", self._on_open, uri)
        return btn

    def _donate(self) -> Gtk.Widget:
        # Two nested layers for the same reason as _hero: background outside, margin inside.
        box = c.vbox(spacing=10)
        c.set_margins(box, PAD_CARD)

        frame = c.vbox(spacing=0)
        frame.get_style_context().add_class("lumen-about-donate")
        frame.add(box)

        head = Gtk.Label()
        head.set_markup(f"<b>{c.escape(DONATE_TITLE)}</b>")
        head.get_style_context().add_class("lumen-about-donate-head")
        box.pack_start(head, False, False, 0)

        text = Gtk.Label()
        text.set_markup(f"<small>{c.escape(DONATE_TEXT)}</small>")
        text.set_line_wrap(True)
        text.set_justify(Gtk.Justification.CENTER)
        text.set_max_width_chars(42)
        box.pack_start(text, False, False, 0)

        # The two QR codes always sit on one row; any with a missing file is
        # skipped entirely rather than leaving an empty slot.
        qr_row = c.hbox(spacing=PAD_CARD)
        qr_row.set_halign(Gtk.Align.CENTER)
        qr_row.set_margin_top(2)
        for caption, filename in DONATE_QR:
            item = self._qr_item(caption, filename)
            if item is not None:
                qr_row.pack_start(item, False, False, 0)
        if qr_row.get_children():
            box.pack_start(qr_row, False, False, 0)
        return frame

    def _qr_item(self, caption: str, filename: str) -> Gtk.Widget | None:
        path = asset(filename)
        if not os.path.isfile(path):
            return None
        try:
            from gi.repository import GdkPixbuf

            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(path, QR_SIZE, QR_SIZE)
        except Exception:
            return None

        item = c.vbox(spacing=6)
        image = Gtk.Image.new_from_pixbuf(pixbuf)
        image.get_style_context().add_class("lumen-about-qr")
        item.pack_start(image, False, False, 0)
        cap = Gtk.Label()
        cap.set_markup(f"<small><b>{c.escape(caption)}</b></small>")
        cap.get_style_context().add_class("lumen-about-qr-cap")
        item.pack_start(cap, False, False, 0)
        return item

    def _footer(self) -> Gtk.Widget:
        foot = Gtk.Label()
        foot.set_markup(f"<small>{c.escape(FOOTER)}</small>")
        foot.get_style_context().add_class("dim-label")
        foot.set_margin_top(2)
        foot.set_margin_bottom(GAP)
        return foot

    # ------------------------------------------------------------------ internal

    def _on_open(self, _button, uri: str) -> None:
        try:
            Gtk.show_uri_on_window(self.host_window, uri, Gtk.get_current_event_time())
        except Exception:
            # No mailto:/tel: handler is fine, just don't crash the dialog.
            pass

    # --------------------------------------------------------------- load / store

    # This tab is read-only, but main_window iterates over every tab, so it must
    # still have both methods.

    def load(self, st: Settings) -> None:
        pass

    def store(self, st: Settings) -> None:
        pass
