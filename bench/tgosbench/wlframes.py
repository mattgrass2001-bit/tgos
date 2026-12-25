"""Ask the compositor when it showed each picture of a small window, without using the graphics card for it.

A Wayland client in plain Python: one xdg_toplevel window whose buffers are ordinary shared memory (wl_shm), and wp_presentation, by which the compositor says when
a picture reached the screen. The program that measures so takes no video memory of its own; the compositor's copy of the window does. One CSV row per shown picture:
the time in seconds on the monotonic clock, then the flags that the compositor gave for it (bit 1 is VSYNC: a picture that was shown with tearing does not have it).
Pictures that the compositor dropped are counted. A line "# t=... fullscreen=. activated=. width=. height=." follows each xdg_toplevel.configure, and the last line
"# end=..." repeats that state and says how many shown pictures had no VSYNC flag (tearing=).

    python3 -m tgosbench.wlframes OUT.csv --seconds 30 [--fullscreen] [--tearing] [--pace SECONDS]

--fullscreen  the window covers the screen. Its pictures stay 320x240 in shared memory, and the compositor scales them (wp_viewporter).
--pace        at most one picture every SECONDS. The window waits for the compositor's frame callback and for this time. 0, the default: as fast as the compositor asks.
--tearing     asks the compositor to show the window's pictures at once and not at the monitor's next refresh (wp_tearing_control_v1). KWin 6.8.4 does so only for the
              active window, and only when that window is fullscreen (src/compositor.cpp). Exit code 3: the compositor does not offer it.

The requests and events that this file writes and reads by number, as their protocol files give them (wayland.xml of Wayland 1.22; xdg-shell.xml, viewporter.xml,
presentation-time.xml and tearing-control-v1.xml of wayland-protocols 1.45). A request's number is its place among the requests of its interface, an event's among the events:

  wl_display                     requests 0 sync(callback), 1 get_registry(registry); events 0 error(object_id, code, message), 1 delete_id
  wl_registry                    request 0 bind(name, interface, version, id); event 0 global(name, interface, version)
  wl_compositor                  request 0 create_surface(id)
  wl_shm                         request 0 create_pool(id, fd, size)
  wl_shm_pool                    request 0 create_buffer(id, offset, width, height, stride, format); format 1 is xrgb8888
  wl_buffer                      event 0 release
  wl_surface                     requests 1 attach(buffer, x, y), 2 damage(x, y, width, height), 3 frame(callback), 6 commit
  xdg_wm_base                    requests 2 get_xdg_surface(id, surface), 3 pong(serial); event 0 ping(serial)
  xdg_surface                    requests 1 get_toplevel(id), 4 ack_configure(serial); event 0 configure(serial)
  xdg_toplevel                   requests 2 set_title(title), 3 set_app_id(app_id), 11 set_fullscreen(output, which may be null);
                                 events 0 configure(width, height, states: an array of 32-bit numbers, 2 fullscreen, 4 activated), 1 close
  wp_viewporter                  request 1 get_viewport(id, surface)
  wp_viewport                    request 2 set_destination(width, height)
  wp_tearing_control_manager_v1  request 1 get_tearing_control(id, surface)
  wp_tearing_control_v1          request 0 set_presentation_hint(hint); hint 0 is vsync, 1 is async
  wp_presentation                request 1 feedback(surface, callback); event 0 clock_id(clk_id)
  wp_presentation_feedback       events 1 presented(tv_sec_hi, tv_sec_lo, tv_nsec, refresh, seq_hi, seq_lo, flags; flag 0x1 is vsync), 2 discarded
  zwp_idle_inhibit_manager_v1    request 1 create_inhibitor(id, surface)

set_fullscreen and the two states are in version 1 of xdg_wm_base, so that is the version asked for; the later events of xdg_toplevel (2 configure_bounds, 3 wm_capabilities)
then never come.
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
VSYNC = 1                               # wp_presentation_feedback.kind: the picture was shown at a refresh of the monitor, so without tearing
FULLSCREEN, ACTIVATED = 2, 4            # xdg_toplevel.state


class Gone(RuntimeError):
    """The compositor closed the connection or reported an error."""


class NoTearing(Gone):
    """The compositor does not offer tearing."""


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
    def __init__(self, fullscreen: bool = False, tearing: bool = False):
        display = os.environ.get("WAYLAND_DISPLAY", "wayland-0")
        path = display if display.startswith("/") else os.path.join(os.environ["XDG_RUNTIME_DIR"], display)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(path)
        self.last, self.rest, self.globals = 1, b"", {}
        self.shown: list[float] = []
        self.dropped = 0
        self.clock = None
        self.kinds: list[int] = []                                           # the flags of each shown picture, beside `shown`
        self.free, self.feedback, self.frame, self.ready, self.closed = [], {}, None, False, False
        self.size, self.viewport, self.told, self.states, self.asked, self.configures = (W, H), None, None, set(), (0, 0), 0
        self.registry = self.new()
        self.send(message(1, 1, self.registry))
        self.roundtrip()
        self.compositor = self.bind("wl_compositor", 4)
        self.shm = self.bind("wl_shm", 1)
        self.wm = self.bind("xdg_wm_base", 1)
        self.presentation = self.bind("wp_presentation", 1)
        awake = self.bind("zwp_idle_inhibit_manager_v1", 1) if "zwp_idle_inhibit_manager_v1" in self.globals else None
        if fullscreen and "wp_viewporter" not in self.globals:
            raise Gone("the compositor has no wp_viewporter, and without it the small pictures cannot fill the screen (--fullscreen)")
        if tearing and "wp_tearing_control_manager_v1" not in self.globals:
            raise NoTearing("the compositor has no wp_tearing_control_manager_v1, so no window can ask it for tearing (--tearing)")
        scaler = self.bind("wp_viewporter", 1) if fullscreen else None
        hints = self.bind("wp_tearing_control_manager_v1", 1) if tearing else None
        self.roundtrip()                                                     # its clock's number comes now
        self.surface, self.xdg, self.top = self.new(), self.new(), self.new()
        self.send(message(self.compositor, 0, self.surface) + message(self.wm, 2, self.xdg, self.surface) + message(self.xdg, 1, self.top)
                  + message(self.top, 2, "TGOS video memory test") + message(self.top, 3, "org.tgos.vramfull"))
        if fullscreen:                                                       # on whichever screen the compositor chooses; the size comes with the configure
            self.viewport = self.new()
            self.send(message(scaler, 1, self.viewport, self.surface) + message(self.top, 11, 0))
        if tearing:                                                          # in force with the first commit, as every state of a surface
            hint = self.new()
            self.send(message(hints, 1, hint, self.surface) + message(hint, 0, 1))
        self.send(message(self.surface, 6))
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
            self.configured()
            self.ready = True
        elif obj == getattr(self, "top", None) and op == 0:                  # what the window should be; in force with the xdg_surface.configure that follows
            width, height, n = struct.unpack_from("=iiI", body)
            self.told = (width, height, set(struct.unpack_from(f"={n // 4}I", body, 12)))
        elif obj == getattr(self, "top", None) and op == 1:
            self.closed = True
        elif obj == self.frame:
            self.frame = None
        elif obj in self.feedback:
            if op == 1:                                                      # presented
                hi, lo, ns = struct.unpack_from("=III", body)
                self.shown.append((hi << 32 | lo) + ns / 1e9)
                self.kinds.append(struct.unpack_from("=I", body, 24)[0])
                del self.feedback[obj]
            elif op == 2:                                                    # discarded
                self.dropped += 1
                del self.feedback[obj]
        elif obj in getattr(self, "buffers", {}):
            self.free.append(obj)

    def configured(self) -> None:
        """The compositor's last word about the window is in force. A fullscreen window takes the size it was given; the next commit carries it."""
        if self.told is None:
            return
        width, height, self.states = self.told
        self.told, self.asked, self.configures = None, (width, height), self.configures + 1
        if self.viewport and width > 0 and height > 0 and (width, height) != self.size:
            self.send(message(self.viewport, 2, width, height))
            self.size = (width, height)

    def state(self) -> str:
        return f"fullscreen={int(FULLSCREEN in self.states)} activated={int(ACTIVATED in self.states)} width={self.asked[0]} height={self.asked[1]}"

    def draw(self, count: int) -> None:
        b = self.free.pop()
        size, line = W * H * 4, W * 4
        at = self.buffers[b] * size + (count % H) * line
        self.pixels[at:at + line] = struct.pack("=I", 0xFF000000 | count * 2654435761 & 0xFFFFFF) * W
        self.frame, fb = self.new(), self.new()
        self.feedback[fb] = count
        self.send(message(self.surface, 1, b, 0, 0) + message(self.surface, 2, 0, 0, *self.size) + message(self.surface, 3, self.frame)
                  + message(self.presentation, 1, self.surface, fb) + message(self.surface, 6))


def record(out: Path, seconds: float, fullscreen: bool = False, tearing: bool = False, pace: float = 0.0) -> dict:
    """Each shown picture is written at once, so whoever started this can see from the file that the picture stands still, and each change of the window's state too.
    It ends when the program that started it is gone: a fullscreen window must not outlive its test.
    With `pace` a picture is drawn only when the compositor asked for one and `pace` seconds have passed since the last one was drawn."""
    w = Window(fullscreen, tearing)
    clock = time.CLOCK_MONOTONIC if w.clock is None else w.clock             # KWin says 1, the monotonic one; Weston may say 4 (the raw one)
    ahead = time.clock_gettime(clock) - time.monotonic()
    count = written = said = 0
    parent = os.getppid()
    start = due = time.monotonic()                                           # due: the earliest time of the next picture; never in the future without --pace
    with open(out, "w", buffering=1) as f:
        f.write(f"# start={start:.6f}\n")
        try:
            while (now := time.monotonic()) < start + seconds and not w.closed and os.getppid() == parent:
                if w.ready and w.frame is None and w.free and now >= due:
                    w.draw(count)
                    count += 1
                    due = now + pace
                wait = min(0.1, start + seconds - time.monotonic())
                if (until := due - time.monotonic()) > 0:                     # only with --pace: wake up when the next picture is due, and not before (no busy loop)
                    wait = min(wait, until)
                w.pump(wait)
                if said != w.configures:
                    said = w.configures
                    f.write(f"# t={time.monotonic():.6f} {w.state()}\n")
                for t, kind in zip(w.shown[written:], w.kinds[written:]):
                    f.write(f"{t - ahead:.6f},{kind}\n")
                written = len(w.shown)
        finally:
            tearing_seen = sum(not kind & VSYNC for kind in w.kinds)
            f.write(f"# end={time.monotonic():.6f} drawn={count} dropped={w.dropped} closed={int(w.closed)} tearing={tearing_seen} {w.state()}\n")
    return {"drawn": count, "shown": len(w.shown), "dropped": w.dropped, "tearing": tearing_seen}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Record when the compositor showed each picture of a small window.")
    ap.add_argument("out", type=Path)
    ap.add_argument("--seconds", type=float, default=10)
    ap.add_argument("--fullscreen", action="store_true", help="the window covers the screen; its small pictures are scaled by the compositor")
    ap.add_argument("--tearing", action="store_true", help="ask the compositor to show the pictures with tearing; exit code 3 if it does not offer that")
    ap.add_argument("--pace", type=float, default=0.0, metavar="SECONDS", help="at most one picture every SECONDS; 0, the default: as fast as the compositor asks")
    a = ap.parse_args(argv)
    if not a.pace >= 0:
        ap.error("--pace must be 0 or more seconds")
    try:
        print(record(a.out, a.seconds, a.fullscreen, a.tearing, a.pace))
    except (Gone, KeyError, OSError) as e:
        print(f"wlframes: {e}", file=sys.stderr)
        return 3 if isinstance(e, NoTearing) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
