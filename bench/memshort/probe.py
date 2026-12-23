"""How long the desktop takes to answer: asks KWin and plasmashell ten times a second over D-Bus, both on the thread that draws. Its own memory is locked, so that only theirs counts.

  probe.py SECONDS      output: "late NAME AT_MS TOOK_MS" for each answer that took longer than 100 ms, and one line of JSON for each of the two. SIGTERM ends it early.
"""
import ctypes
import json
import signal
import sys
import threading
import time

import dbus

ASK = {"kwin": ("org.kde.KWin", "/KWin", "org.kde.KWin", "currentDesktop"), "plasmashell": ("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "editMode")}
stop = threading.Event()
signal.signal(signal.SIGTERM, lambda *_: stop.set())


def ask(name: str, out: dict) -> None:
    bus = dbus.SessionBus(private=True)
    where, path, interface, member = ASK[name]
    o = bus.get_object(where, path, introspect=False)
    t0 = time.monotonic()
    while not stop.is_set() and time.monotonic() - t0 < float(sys.argv[1]):
        a = time.monotonic()
        try:
            if name == "kwin":
                o.get_dbus_method(member, interface)(timeout=600)
            else:
                o.Get(interface, member, dbus_interface="org.freedesktop.DBus.Properties", timeout=600)
            took = time.monotonic() - a
            out[name].append((a - t0, took))
        except dbus.DBusException as e:
            out.setdefault("errors", []).append(f"{name} at {a - t0:.1f}: {e.get_dbus_name()}")
            stop.wait(1)
        stop.wait(0.1)


got: dict = {name: [] for name in ASK}
threads = [threading.Thread(target=ask, args=(name, got)) for name in ASK]
for t in threads:
    t.start()
time.sleep(1)
if ctypes.CDLL(None, use_errno=True).mlockall(3):
    print("probe: the memory could not be locked:", ctypes.get_errno())
print("probe ready", flush=True)
for t in threads:
    t.join()
for name in ASK:
    for at, took in got[name]:
        if took > 0.1:
            print(f"late {name} {at * 1000:.0f} {took * 1000:.0f}")
    longest = max(got[name], key=lambda x: x[1], default=(0, 0))
    print(json.dumps({"name": name, "asked": len(got[name]), "longest_ms": round(longest[1] * 1000), "longest_at_s": round(longest[0], 1),
                      "lost_s": round(sum(max(0, took - 0.05) for _, took in got[name]), 2), "errors": [e for e in got.get("errors", []) if e.startswith(name)][:3]}))
