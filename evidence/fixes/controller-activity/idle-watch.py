#!/usr/bin/python3 -I
"""Watch KWin's idle state the way PowerDevil and the screen locker do, and print each change with the time (D-057, E-127).

A raw Wayland client (no library): it asks KWin's ext_idle_notifier_v1 for an idle notification after N ms without input and prints
"idled" and "resumed". It opens no input device, changes no setting and sends nothing but its own requests. It makes visible what
org.freedesktop.ScreenSaver.SimulateUserActivity does: KWin restarts every idle detector, so a session that had gone idle is "resumed".
(First written by the independent reviewer of this change, then reduced to a watcher.)
Usage: idle-watch.py [idle timeout in ms, default 3000] [seconds to watch, default 70]
"""
import os
import select
import socket
import struct
import sys
import time

timeout_ms = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 70.0
sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
sock.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ.get("WAYLAND_DISPLAY", "wayland-0")))
buf = b""


def send(obj, op, payload=b""):
    sock.sendall(struct.pack("=II", obj, ((8 + len(payload)) << 16) | op) + payload)


def wstr(text):
    raw = text.encode() + b"\0"
    return struct.pack("=I", len(raw)) + raw + b"\0" * ((4 - len(raw) % 4) % 4)


def events(wait):
    global buf
    out = []
    if select.select([sock], [], [], wait)[0]:
        data = sock.recv(65536)
        if not data:
            raise SystemExit("the compositor closed the connection")
        buf += data
    while len(buf) >= 8:
        obj, size_op = struct.unpack_from("=II", buf)
        size, op = size_op >> 16, size_op & 0xffff
        if len(buf) < size:
            break
        out.append((obj, op, buf[8:size]))
        buf = buf[size:]
    return out


def stamp():
    return time.strftime("%H:%M:%S") + ".%03d" % (int(time.time() * 1000) % 1000)


REGISTRY, CALLBACK, SEAT, NOTIFIER, NOTIFICATION = 2, 3, 4, 5, 6
send(1, 1, struct.pack("=I", REGISTRY))       # wl_display.get_registry
send(1, 0, struct.pack("=I", CALLBACK))       # wl_display.sync
found, done = {}, False
while not done:
    for obj, op, payload in events(2):
        if obj == REGISTRY and op == 0:
            name, length = struct.unpack_from("=II", payload)
            found.setdefault(payload[8:8 + length - 1].decode(), name)
        elif obj == CALLBACK:
            done = True
        elif obj == 1 and op == 0:
            raise SystemExit(f"wayland error {payload!r}")
send(REGISTRY, 0, struct.pack("=I", found["wl_seat"]) + wstr("wl_seat") + struct.pack("=II", 1, SEAT))
send(REGISTRY, 0, struct.pack("=I", found["ext_idle_notifier_v1"]) + wstr("ext_idle_notifier_v1") + struct.pack("=II", 1, NOTIFIER))
send(NOTIFIER, 1, struct.pack("=III", NOTIFICATION, timeout_ms, SEAT))   # get_idle_notification(id, timeout, seat)
print(stamp(), f"watching: idle after {timeout_ms} ms without input", flush=True)
end = time.monotonic() + seconds
while time.monotonic() < end:
    for obj, op, payload in events(0.2):
        if obj == NOTIFICATION:
            print(stamp(), "idled" if op == 0 else "resumed", flush=True)
        elif obj == 1 and op == 0:
            raise SystemExit(f"wayland error {payload!r}")
send(NOTIFICATION, 0)                         # ext_idle_notification_v1.destroy
sock.close()
