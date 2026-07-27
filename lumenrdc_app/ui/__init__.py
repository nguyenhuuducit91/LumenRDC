"""The GTK3 interface — the connection dialog and the options tabs.

Each tab is a widget with two methods, ``load(settings)`` and
``store(settings)``: load values onto the widgets and write them back to the
model. The main window calls ``store`` before Connect or Save, so the model is
always an accurate copy of what the user sees.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
