# port.py ACTION SECONDS: a program with an app id sends a notice the way of the portal's back end, and says what it hears
import sys
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
name = "org.freedesktop.impl.portal.desktop.plasmanotify"
def heard(*a): print("heard", a[4], a[5].unpack(), flush=True)
bus.signal_subscribe(None, "org.freedesktop.impl.portal.Notification", None, None, None, 0, heard)
act, stays = sys.argv[1], float(sys.argv[2])
what = {"title": GLib.Variant("s", "Portal " + (act or "none")), "body": GLib.Variant("s", "Words"), "priority": GLib.Variant("s", "normal")}
if act: what["default-action"] = GLib.Variant("s", act)
for b in sys.argv[3:]: what.setdefault("buttons", []).append({"label": GLib.Variant("s", b), "action": GLib.Variant("s", b)})
if "buttons" in what: what["buttons"] = GLib.Variant("aa{sv}", what["buttons"])
print(bus.call_sync(name, "/org/freedesktop/portal/desktop", "org.freedesktop.impl.portal.Notification", "AddNotification", GLib.Variant("(ssa{sv})", ("org.kde.kwrite", "n1", what)), None, 0, 5000, None), flush=True)
GLib.timeout_add(int(stays * 1000), lambda: __import__('os')._exit(0))
GLib.MainLoop().run()
