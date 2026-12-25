"""window.py TITLE [full] [MONITOR]: a window that stays"""
import sys, gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk
title, full, mon = sys.argv[1], "full" in sys.argv, int(sys.argv[-1]) if sys.argv[-1].isdigit() else 0
def go(app):
    w = Gtk.ApplicationWindow(application=app, title=title, default_width=400, default_height=300); w.set_child(Gtk.Label(label=title))
    m = Gdk.Display.get_default().get_monitors().get_item(mon)
    w.fullscreen_on_monitor(m) if full else None
    w.present()
app = Gtk.Application(application_id="t.w" + title, flags=Gio.ApplicationFlags.NON_UNIQUE); app.connect("activate", go); app.run([])
