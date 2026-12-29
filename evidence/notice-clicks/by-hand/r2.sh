. /run/kit/r-lib.sh
one() { python3 - $1 <<'P' &
import sys
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
bus.signal_subscribe(None, "org.freedesktop.Notifications", None, None, None, 0, lambda *a: print("   heard", a[4], a[5].unpack(), flush=True))
d = ["default", "Open"] if sys.argv[1] == "own" else []
bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify", GLib.Variant("(susssasa{sv}i)", ("Chat", 0, "internet-chat", "Mara " + sys.argv[1], "Are you on tonight?", [*d, "inline-reply", "Reply"], {"desktop-entry": GLib.Variant("s", "org.kde.kwrite")}, 0)), None, 0, 5000, None)
GLib.timeout_add(20000, exit)
GLib.MainLoop().run()
P
sleep 1.5; }
reply() { python3 -W ignore /run/kit/reader.py Reply >/dev/null; sleep 1; click key 35 key 23; sleep .6; }
for k in none own; do one $k; reply; press 2; click key 35; sleep .5; state "$k: title pressed while hi is typed, then h"; cards; picture /run/out/r2-$k; click key 28; sleep 1.5; cards "after Enter"; done
one own; click 1830 1046; sleep 1.5; reply; picture /run/out/r2-list0; click ${LISTAT:-1700 640}; sleep 1.5; click key 35; sleep .5; state "in the list"; picture /run/out/r2-list; click key 28; sleep 1
