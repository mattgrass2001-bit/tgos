# a full-screen window that draws once: full.py TITLE [MONITOR]
import sys, gi
gi.require_version("Gtk","3.0"); from gi.repository import Gtk, Gdk
from gi.repository import GLib
GLib.set_prgname(sys.argv[1]); w=Gtk.Window(title=sys.argv[1])
w.fullscreen_on_monitor(Gdk.Screen.get_default(), int(sys.argv[2])) if len(sys.argv) > 2 else w.fullscreen()
w.show_all(); Gtk.main()
