import json, os, subprocess, sys, time
sys.path[:0] = ["/t", "/repo/src"]
import gi
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
def call(name, path, iface, member, sig=None, *args):
    return bus.call_sync(name, path, iface, member, GLib.Variant(sig, args) if sig else None, None, 0, 10000, None).unpack()
def ids(): return list(dict.fromkeys(m[0].partition("_")[2] for m in call("org.kde.KWin", "/WindowsRunner", "org.kde.krunner1", "Match", "(s)", "")[0] if "{" in m[0]))
def info(u): return call("org.kde.KWin", "/KWin", "org.kde.KWin", "getWindowInfo", "(s)", u)[0]
def windows(): return {i["caption"]: (u, i) for u in ids() if (i := info(u))}
def focus(title): call("org.kde.KWin", "/WindowsRunner", "org.kde.krunner1", "Run", "(ss)", "0_" + windows()[title][0], ""); time.sleep(.7)
def inhibited(): return call("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.DBus.Properties", "Get", "(ss)", "org.freedesktop.Notifications", "Inhibited")[0]
def start(*a): p = subprocess.Popen(["python3", "/t/window.py", *a], stderr=subprocess.DEVNULL, env={**os.environ, "GDK_BACKEND": os.environ.get("GAME_ON", "wayland") if a[0] == "game" else "wayland"}); return p
def js(code):
    """a script of the test's own in KWin; what it says, by its log"""
    open("/tmp/s.js", "w").write(code.replace("SAY(", 'console.log("STACK" + '))
    n = call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript", "(ss)", "/tmp/s.js", "stack")[0]
    call("org.kde.KWin", f"/Scripting/Script{n}", "org.kde.kwin.Script", "run"); time.sleep(.3)
    call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript", "(s)", "stack")
    return open("/out/kwin.log", errors="replace").read().rpartition("STACK")[2].partition("\n")[0]
def stack(): return [x for x in js('SAY(workspace.stackingOrder.map(w => [w.resourceClass, w.caption, w.layer, w.output ? w.output.name : "", w.fullScreen, w.notification || w.criticalNotification, w.x, w.y, w.width, w.height, !w.minimized && (!w.desktops.length || w.desktops.includes(workspace.currentDesktop))].join("|")).join("##"))').split("##")]
def to_screen(title, n): js(f'for (const w of workspace.windowList()) if (w.caption == "{title}") workspace.sendClientToScreen(w, workspace.screens[{n}])')
def notices(): return [x for x in stack() if x.split("|")[5] == "true"]
def shot(screen, to):
    import tempfile
    r, w = os.pipe()
    fds = Gio.UnixFDList.new_from_array([w]); 
    out = bus.call_with_unix_fd_list_sync("org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2", "CaptureScreen", GLib.Variant("(sa{sv}h)", (screen, {}, 0)), None, 0, 10000, fds, None)
    m = out[0].unpack()[0]; n = m["stride"] * m["height"]; d = b""
    while len(d) < n and (x := os.read(r, 1 << 20)): d += x
    open(to + ".raw", "wb").write(d); json.dump({k: v for k, v in m.items() if isinstance(v, (int, str))}, open(to + ".json", "w"))
