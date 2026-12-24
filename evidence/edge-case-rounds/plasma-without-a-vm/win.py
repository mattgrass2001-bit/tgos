# Wayland GTK3 window: win.py TITLE W H [fullscreen MONITOR]
import sys, gi, os
gi.require_version("Gtk","3.0"); from gi.repository import Gtk, Gdk, GLib
t=sys.argv[1]; GLib.set_prgname(t); w=Gtk.Window(title=t); w.set_default_size(int(sys.argv[2]),int(sys.argv[3])); w.add(Gtk.Entry()); w.connect("destroy",Gtk.main_quit); w.show_all()
if "fullscreen" in sys.argv: w.fullscreen_on_monitor(Gdk.Screen.get_default(), int(sys.argv[5]))
Gtk.main()
