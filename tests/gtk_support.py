"""Shared scaffolding for the tests that build real widgets.

Most of the suite is pure logic and needs no display. The tests for the
connection dialog's *behaviour* — what the notification bar shows, when Connect
becomes clickable again — cannot be written that way: the behaviour is the
widgets. Those tests live behind :func:`gtk_or_skip`, so a headless machine
(a CI container without Xvfb) skips them instead of failing.

:func:`isolated_config` keeps a test from reading or writing the real
``~/.config/lumenrdc``, and :func:`fake_keyring` keeps it off the user's real
keyring — a test that popped up a keyring unlock prompt would be worse than no
test at all.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import unittest
from unittest import mock


def gtk_or_skip():
    """Return Gtk if a display can be opened, otherwise tell unittest to skip."""
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
    except (ImportError, ValueError) as exc:  # pragma: no cover - machine lacks GTK
        raise unittest.SkipTest(f"no GTK: {exc}") from None
    if not Gtk.init_check()[0]:
        raise unittest.SkipTest("can't open a display (running headless)")
    return Gtk


@contextlib.contextmanager
def isolated_config():
    """Point the config directory at an empty temporary one for the duration."""
    from lumenrdc_app import profiles

    with tempfile.TemporaryDirectory() as tmp:
        old = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = tmp
        profiles.invalidate()
        try:
            yield tmp
        finally:
            if old is None:
                os.environ.pop("XDG_CONFIG_HOME", None)
            else:
                os.environ["XDG_CONFIG_HOME"] = old
            profiles.invalidate()


class FakeKeyring:
    """A keyring that lives in a dict, counting the lookups it is asked for.

    The count is the point for the performance tests: the interface used to ask
    the real keyring several times per settings reload, and each of those is a
    blocking call on the main loop.
    """

    def __init__(self, available: bool = True):
        self.store: dict[tuple[str, str, str], str] = {}
        self.lookups = 0
        self.available = available

    def key(self, st) -> tuple[str, str, str]:
        return st.host.lower(), st.username.lower(), st.domain.lower()

    # -- the subset of lumenrdc_app.creds the interface uses ----------------

    def is_available(self) -> bool:
        return self.available

    def load(self, st):
        self.lookups += 1
        return self.store.get(self.key(st))

    def has_saved(self, st) -> bool:
        return self.load(st) is not None

    def save(self, st, password) -> bool:
        self.store[self.key(st)] = password
        return True

    def delete(self, st) -> bool:
        return self.store.pop(self.key(st), None) is not None

    def invalidate(self, st=None) -> None:
        """No cache to drop — present so the stand-in matches the real module."""


@contextlib.contextmanager
def fake_keyring(*modules, available: bool = True):
    """Replace ``creds`` with a :class:`FakeKeyring` in each given module."""
    keyring = FakeKeyring(available=available)
    with contextlib.ExitStack() as stack:
        for module in modules:
            stack.enter_context(mock.patch.object(module, "creds", keyring))
        yield keyring
