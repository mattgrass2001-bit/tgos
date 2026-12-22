"""Ask the compositor when it showed each picture of a small window, without using the graphics card for it.

A Wayland client in plain Python: one xdg_toplevel window whose buffers are ordinary shared memory (wl_shm), and wp_presentation, by which the compositor says when
a picture reached the screen. The program that measures so takes no video memory of its own; the compositor's copy of the window does. One CSV row per shown picture:
the time in seconds on the monotonic clock. Pictures that the compositor dropped are counted.

    python3 -m tgosbench.wlframes OUT.csv --seconds 30
"""
from __future__ import annotations

import argparse
import array
import mmap
import os
import select
import socket
import struct
import sys
import time
from pathlib import Path

W, H, BUFFERS = 320, 240, 3


class Gone(RuntimeError):
    """The compositor closed the connection or reported an error."""


def message(obj: int, opcode: int, *args) -> bytes:
    """One request. int -> 32 bits (new ids and objects too), str -> a Wayland string."""
    body = b""
    for a in args:
        if isinstance(a, str):
            raw = a.encode() + b"\0"
            body += struct.pack("=I", len(raw)) + raw + b"\0" * (-len(raw) % 4)
        else:
            body += struct.pack("=I", a & 0xFFFFFFFF)
    return struct.pack("=II", obj, (8 + len(body)) << 16 | opcode) + body


def split(data: bytes) -> tuple[list[tuple[int, int, bytes]], bytes]:
    """Received bytes -> (complete events as (object, opcode, body), the rest)."""
    out = []
    while len(data) >= 8:
        obj, word = struct.unpack_from("=II", data)
        size = word >> 16
        if size < 8:
            raise Gone(f"a message of {size} bytes")
        if len(data) < size:
            break
        out.append((obj, word & 0xFFFF, data[8:size]))
        data = data[size:]
    return out, data


def string(body: bytes, at: int) -> str:
    n = struct.unpack_from("=I", body, at)[0]
    return body[at + 4:at + 3 + n].decode()


class Window:
    def __init__(self):
        display = os.environ.get("WAYLAND_DISPLAY", "wayland-0")
        path = display if display.startswith("/") else os.path.join(os.environ["XDG_RUNTIME_DIR"], display)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(path)
        self.last, self.rest, self.globals = 1, b"", {}
        self.shown: list[float] = []
        self.dropped = 0
        self.clock = None
        self.free, self.feedback, self.frame, self.ready, self.closed = [], {}, None, False, False
        self.registry = self.new()
        self.send(message(1, 1, self.registry))
        self.roundtrip()
        self.compositor = self.bind("wl_compositor", 4)
        self.shm = self.bind("wl_shm", 1)
        self.wm = self.bind("xdg_wm_base", 1)
        self.presentation = self.bind("wp_presentation", 1)
        awake = self.bind("zwp_idle_inhibit_manager_v1", 1) if "zwp_idle_inhibit_manager_v1" in self.globals else None
        self.roundtrip()                                                     # its clock's number comes now
        self.surface, self.xdg, self.top = self.new(), self.new(), self.new()
        self.send(message(self.compositor, 0, self.surface) + message(self.wm, 2, self.xdg, self.surface) + message(self.xdg, 1, self.top)
                  + message(self.top, 2, "TGOS video memory test") + message(self.top, 3, "org.tgos.vramfull") + message(self.surface, 6))
        if awake:                                                            # while the window is in view the screen neither locks nor sleeps; both would look like a standstill
            self.send(message(awake, 1, self.new(), self.surface))
        size = W * H * 4
        fd = os.memfd_create("tgos-wlframes", os.MFD_CLOEXEC)
        os.ftruncate(fd, size * BUFFERS)
        self.pixels = mmap.mmap(fd, size * BUFFERS)
        pool = self.new()
        self.sock.sendmsg([message(self.shm, 0, pool, size * BUFFERS)], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))])
        os.close(fd)
        self.buffers = {}
        for i in range(BUFFERS):
            b = self.new()
            self.send(message(pool, 0, b, i * size, W, H, W * 4, 1))         # XRGB8888
            self.buffers[b] = i
            self.free.append(b)

    def new(self) -> int:
        self.last += 1
        return self.last

    def send(self, data: bytes) -> None:
        try:
            self.sock.sendall(data)
        except OSError as e:
            raise Gone(f"the compositor is gone: {e.strerror}") from e

    def bind(self, name: str, version: int) -> int:
        if name not in self.globals:
            raise Gone(f"the compositor has no {name}")
        number, offered = self.globals[name]
        obj = self.new()
        self.send(message(self.registry, 0, number, name, min(version, offered), obj))
        return obj

    def roundtrip(self) -> None:
        cb = self.new()
        self.send(message(1, 0, cb))
        self.waiting = cb
        while self.waiting:
            self.pump(5)

    def pump(self, timeout: float) -> None:
        if not select.select([self.sock], [], [], max(0.0, timeout))[0]:
            if getattr(self, "waiting", None):
                raise Gone("no answer from the compositor in 5 seconds")
            return
        data = self.sock.recv(65536)
        if not data:
            raise Gone("the compositor closed the connection")
        events, self.rest = split(self.rest + data)
        for obj, op, body in events:
            self.event(obj, op, body)

    def event(self, obj: int, op: int, body: bytes) -> None:
        if obj == 1 and op == 0:
            raise Gone(f"protocol error on object {struct.unpack_from('=I', body)[0]}: {string(body, 8)}")
        elif obj == self.registry and op == 0:
            name = string(body, 4)
            self.globals[name] = (struct.unpack_from("=I", body)[0], struct.unpack_from("=I", body, len(body) - 4)[0])
        elif obj == getattr(self, "waiting", None):
            self.waiting = None
        elif obj == getattr(self, "presentation", None):
            self.clock = struct.unpack("=I", body)[0]
        elif obj == getattr(self, "wm", None):
            self.send(message(self.wm, 3, struct.unpack("=I", body)[0]))      # ping
        elif obj == getattr(self, "xdg", None):
            self.send(message(self.xdg, 4, struct.unpack("=I", body)[0]))     # configure
            self.ready = True
        elif obj == getattr(self, "top", None) and op == 1:
            self.closed = True
        elif obj == self.frame:
            self.frame = None
        elif obj in self.feedback:
            if op == 1:                                                      # presented
                hi, lo, ns = struct.unpack_from("=III", body)
                self.shown.append((hi << 32 | lo) + ns / 1e9)
                del self.feedback[obj]
            elif op == 2:                                                    # discarded
                self.dropped += 1
                del self.feedback[obj]
        elif obj in getattr(self, "buffers", {}):
            self.free.append(obj)

    def draw(self, count: int) -> None:
        b = self.free.pop()
        size, line = W * H * 4, W * 4
        at = self.buffers[b] * size + (count % H) * line
        self.pixels[at:at + line] = struct.pack("=I", 0xFF000000 | count * 2654435761 & 0xFFFFFF) * W
        self.frame, fb = self.new(), self.new()
        self.feedback[fb] = count
        self.send(message(self.surface, 1, b, 0, 0) + message(self.surface, 2, 0, 0, W, H) + message(self.surface, 3, self.frame)
                  + message(self.presentation, 1, self.surface, fb) + message(self.surface, 6))


def record(out: Path, seconds: float) -> dict:
    """Each shown picture is written at once, so whoever started this can see from the file that the picture stands still."""
    w = Window()
    clock = time.CLOCK_MONOTONIC if w.clock is None else w.clock             # KWin says 1, the monotonic one; Weston may say 4 (the raw one)
    ahead = time.clock_gettime(clock) - time.monotonic()
    count = written = 0
    start = time.monotonic()
    with open(out, "w", buffering=1) as f:
        f.write(f"# start={start:.6f}\n")
        try:
            while time.monotonic() < start + seconds and not w.closed:
                if w.ready and w.frame is None and w.free:
                    w.draw(count)
                    count += 1
                w.pump(min(0.1, start + seconds - time.monotonic()))
                for t in w.shown[written:]:
                    f.write(f"{t - ahead:.6f}\n")
                written = len(w.shown)
        finally:
            f.write(f"# end={time.monotonic():.6f} drawn={count} dropped={w.dropped} closed={int(w.closed)}\n")
    return {"drawn": count, "shown": len(w.shown), "dropped": w.dropped}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Record when the compositor showed each picture of a small window.")
    ap.add_argument("out", type=Path)
    ap.add_argument("--seconds", type=float, default=10)
    a = ap.parse_args()
    try:
        print(record(a.out, a.seconds))
    except (Gone, KeyError, OSError) as e:
        sys.exit(f"wlframes: {e}")
