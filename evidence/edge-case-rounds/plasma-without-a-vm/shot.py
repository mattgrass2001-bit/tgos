# Takes a picture of all screens through KWin: shot.py NAME writes NAME.png
import sys, os, threading, gc
from gi.repository import Gio, GLib
from PIL import Image
bus = Gio.bus_get_sync(Gio.BusType.SESSION); r, w = os.pipe(); fds = Gio.UnixFDList.new(); i = fds.append(w); os.close(w); buf = bytearray()
def rd():
    while (b := os.read(r, 1 << 20)): buf.extend(b)
t = threading.Thread(target=rd, daemon=True); t.start()
res, _ = bus.call_with_unix_fd_list_sync("org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2", "CaptureWorkspace", GLib.Variant("(a{sv}h)", ({"native-resolution": GLib.Variant("b", True)}, i)), GLib.VariantType("(a{sv})"), 0, 8000, fds, None)
d = res.unpack()[0]; del fds; gc.collect(); t.join(5)
Image.frombytes("RGBA", (d["width"], d["height"]), bytes(buf), "raw", "BGRA", d["stride"]).convert("RGB").save(sys.argv[1] + ".png")
