"""Unit tests for --fullscreen and --tearing of bench/tgosbench/wlframes.py (KI-82), against a stand-in compositor in this process. UNIT only: no real compositor, no
screen and no tearing is involved. The stand-in reads every request by the table PROTOCOL below, which tools made from the protocol files (wayland.xml of Wayland 1.22;
xdg-shell.xml, viewporter.xml, tearing-control-v1.xml, presentation-time.xml and idle-inhibit-unstable-v1.xml of wayland-protocols 1.45): a request with a number or with
arguments that the files do not have is a protocol error, as it is for a real compositor. It shows pictures by KWin 6.8.4's rule (src/compositor.cpp): without the VSYNC
flag only when the window is fullscreen and activated and its surface asked for tearing, and the first such picture still at a refresh.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_wlframes_tearing.py
"""
from __future__ import annotations

import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))

import vramfull  # noqa: E402
from tgosbench import wlframes  # noqa: E402

# interface -> (its version in the files, [(request, arguments, the interface of the object it makes)], [(event, arguments)]). A request's place in its list is its number
# on the wire. Arguments: n new object, N new object of any interface (on the wire: the interface's name, a version, the new object), o object, u unsigned, i signed,
# f fixed-point, s string, a array, h file descriptor (beside the message, not in it).
PROTOCOL = {
    'wl_display': (1, [('sync', 'n', 'wl_callback'), ('get_registry', 'n', 'wl_registry')],
        [('error', 'ous'), ('delete_id', 'u')]),
    'wl_registry': (1, [('bind', 'uN', None)],
        [('global', 'usu'), ('global_remove', 'u')]),
    'wl_callback': (1, [],
        [('done', 'u')]),
    'wl_compositor': (6, [('create_surface', 'n', 'wl_surface'), ('create_region', 'n', 'wl_region')],
        []),
    'wl_shm': (1, [('create_pool', 'nhi', 'wl_shm_pool')],
        [('format', 'u')]),
    'wl_shm_pool': (1, [('create_buffer', 'niiiiu', 'wl_buffer'), ('destroy', '', None), ('resize', 'i', None)],
        []),
    'wl_buffer': (1, [('destroy', '', None)],
        [('release', '')]),
    'wl_surface': (6, [('destroy', '', None), ('attach', 'oii', None), ('damage', 'iiii', None), ('frame', 'n', 'wl_callback'), ('set_opaque_region', 'o', None), ('set_input_region', 'o', None), ('commit', '', None), ('set_buffer_transform', 'i', None), ('set_buffer_scale', 'i', None), ('damage_buffer', 'iiii', None), ('offset', 'ii', None)],
        [('enter', 'o'), ('leave', 'o'), ('preferred_buffer_scale', 'i'), ('preferred_buffer_transform', 'u')]),
    'xdg_wm_base': (7, [('destroy', '', None), ('create_positioner', 'n', 'xdg_positioner'), ('get_xdg_surface', 'no', 'xdg_surface'), ('pong', 'u', None)],
        [('ping', 'u')]),
    'xdg_surface': (7, [('destroy', '', None), ('get_toplevel', 'n', 'xdg_toplevel'), ('get_popup', 'noo', 'xdg_popup'), ('set_window_geometry', 'iiii', None), ('ack_configure', 'u', None)],
        [('configure', 'u')]),
    'xdg_toplevel': (7, [('destroy', '', None), ('set_parent', 'o', None), ('set_title', 's', None), ('set_app_id', 's', None), ('show_window_menu', 'ouii', None), ('move', 'ou', None), ('resize', 'ouu', None), ('set_max_size', 'ii', None), ('set_min_size', 'ii', None), ('set_maximized', '', None), ('unset_maximized', '', None), ('set_fullscreen', 'o', None), ('unset_fullscreen', '', None), ('set_minimized', '', None)],
        [('configure', 'iia'), ('close', ''), ('configure_bounds', 'ii'), ('wm_capabilities', 'a')]),
    'wp_viewporter': (1, [('destroy', '', None), ('get_viewport', 'no', 'wp_viewport')],
        []),
    'wp_viewport': (1, [('destroy', '', None), ('set_source', 'ffff', None), ('set_destination', 'ii', None)],
        []),
    'wp_tearing_control_manager_v1': (1, [('destroy', '', None), ('get_tearing_control', 'no', 'wp_tearing_control_v1')],
        []),
    'wp_tearing_control_v1': (1, [('set_presentation_hint', 'u', None), ('destroy', '', None)],
        []),
    'wp_presentation': (2, [('destroy', '', None), ('feedback', 'on', 'wp_presentation_feedback')],
        [('clock_id', 'u')]),
    'wp_presentation_feedback': (2, [],
        [('sync_output', 'o'), ('presented', 'uuuuuuu'), ('discarded', '')]),
    'zwp_idle_inhibit_manager_v1': (1, [('destroy', '', None), ('create_inhibitor', 'no', 'zwp_idle_inhibitor_v1')],
        []),
    'zwp_idle_inhibitor_v1': (1, [('destroy', '', None)],
        []),
}
FILES = {"wayland.xml": "/usr/share/wayland", "xdg-shell.xml": "/usr/share/wayland-protocols/stable/xdg-shell", "viewporter.xml": "/usr/share/wayland-protocols/stable/viewporter",
         "tearing-control-v1.xml": "/usr/share/wayland-protocols/staging/tearing-control", "presentation-time.xml": "/usr/share/wayland-protocols/stable/presentation-time",
         "idle-inhibit-unstable-v1.xml": "/usr/share/wayland-protocols/unstable/idle-inhibit"}
GLOBALS = {"wl_compositor": 6, "wl_shm": 1, "xdg_wm_base": 7, "wp_presentation": 2, "wp_viewporter": 1, "wp_tearing_control_manager_v1": 1, "zwp_idle_inhibit_manager_v1": 1}
FULLSCREEN, ACTIVATED = 2, 4
SHOWN_AT_REFRESH, TORN = 0x7, 0x6       # what KWin gives: hardware clock and hardware completion, and VSYNC (0x1) when the picture waited for the refresh


class Refused(Exception):
    pass


class Compositor(threading.Thread):
    """One screen of `screen` pixels and one client. `later` is a list of (after so many pictures, width, height, states): a configure sent then. Every request is in
    `requests` as (interface, request, arguments), every picture in `pictures`, and what the protocol does not allow in `errors`."""

    def __init__(self, without: tuple = (), activated: bool = True, screen: tuple = (3840, 2160), later: tuple = (), drop_every: int = 0):
        super().__init__(daemon=True)
        self.path = Path(tempfile.mkdtemp(prefix="wl")) / "s"                 # a socket's path must be short
        self.globals = [(n, v) for n, v in GLOBALS.items() if n not in without]
        self.activated, self.screen, self.later, self.drop_every = activated, screen, list(later), drop_every
        self.requests, self.pictures, self.errors, self.bound = [], [], [], {}
        self.objects = {1: "wl_display"}
        self.sent, self.acked, self.serial = {}, None, 100
        self.surface = {"buffer": None, "frame": None, "feedback": [], "damage": [], "destination": None, "hint": 0}          # what the next commit puts in force
        self.now = {"destination": None, "hint": 0}
        self.buffers, self.fullscreen_asked, self.first_commit, self.tearing_ready, self.fds = {}, False, None, False, 0
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(self.path))
        self.server.listen(1)

    # ---------------------------------------------------------------- the wire
    def send(self, obj: int, event: str, *args) -> None:
        names = [name for name, _ in PROTOCOL[self.objects[obj]][2]]
        self.client.sendall(wlframes.message(obj, names.index(event), *args))

    def array(self, obj: int, event: str, width: int, height: int, states: list) -> None:
        """xdg_toplevel.configure: the only event here with an array."""
        body = struct.pack(f"=iiI{len(states)}I", width, height, 4 * len(states), *states)
        self.client.sendall(struct.pack("=II", obj, (8 + len(body)) << 16 | 0) + body)

    def read(self, obj: int, op: int, body: bytes) -> tuple[str, str, tuple]:
        if obj not in self.objects:
            raise Refused(f"object {obj} does not exist")
        interface = self.objects[obj]
        requests = PROTOCOL[interface][1]
        if op >= len(requests):
            raise Refused(f"{interface} has no request {op}")
        name, signature, makes = requests[op]
        at, args = 0, []
        try:
            for letter in signature:
                if letter == "h":
                    continue
                if letter in "sN":
                    n = struct.unpack_from("=I", body, at)[0]
                    args.append(body[at + 4:at + 3 + n].decode())
                    at += 4 + n + (-n % 4)
                    if letter == "s":
                        continue
                    version, new = struct.unpack_from("=II", body, at)
                    args += [version, new]
                    at += 8
                    continue
                args.append(struct.unpack_from("=i" if letter in "if" else "=I", body, at)[0])
                at += 4
                if letter == "n":
                    if args[-1] in self.objects:
                        raise Refused(f"object {args[-1]} exists already")
                    self.objects[args[-1]] = makes
        except struct.error:
            raise Refused(f"{interface}.{name} came with {len(body)} bytes of arguments, too few for '{signature}'") from None
        if at != len(body):
            raise Refused(f"{interface}.{name} came with {len(body)} bytes of arguments, and '{signature}' are {at}")
        return interface, name, tuple(args)

    def run(self):
        self.client, _ = self.server.accept()
        rest = b""
        try:
            while True:
                data, fds, *_ = socket.recv_fds(self.client, 65536, 4)
                for fd in fds:
                    self.fds += 1
                    os.close(fd)
                if not data:
                    return
                events, rest = wlframes.split(rest + data)
                for obj, op, body in events:
                    interface, name, args = self.read(obj, op, body)
                    self.requests.append((interface, name, args))
                    getattr(self, f"{interface}_{name}", lambda *a: None)(obj, *args)
        except Refused as e:
            self.errors.append(str(e))
            try:
                self.send(1, "error", 1, 1, str(e))
                self.client.close()
            except OSError:
                pass
        except OSError:
            return
        except Exception as e:                                                # a fault of this stand-in is a failed test, not a silent thread
            self.errors.append(repr(e))
            self.client.close()

    # ---------------------------------------------------------------- what the requests do
    def wl_display_sync(self, obj, callback):
        self.send(callback, "done", 0)
        del self.objects[callback]
        self.send(1, "delete_id", callback)

    def wl_display_get_registry(self, obj, registry):
        for number, (name, version) in enumerate(self.globals, 1):
            self.send(registry, "global", number, name, version)

    def wl_registry_bind(self, obj, number, interface, version, new):
        if not 1 <= number <= len(self.globals) or self.globals[number - 1][0] != interface:
            raise Refused(f"global {number} is not {interface}")
        if not 1 <= version <= self.globals[number - 1][1]:
            raise Refused(f"{interface} is offered up to version {self.globals[number - 1][1]}, not {version}")
        if new in self.objects:
            raise Refused(f"object {new} exists already")
        self.objects[new], self.bound[interface] = interface, version
        if interface == "wp_presentation":
            self.send(new, "clock_id", time.CLOCK_MONOTONIC)
        if interface == "wl_shm":
            self.send(new, "format", 0)
            self.send(new, "format", 1)

    def wl_shm_create_pool(self, obj, pool, size):
        if self.fds != 1:
            raise Refused("wl_shm.create_pool came without its file")

    def wl_shm_pool_create_buffer(self, obj, buffer, offset, width, height, stride, pixel_format):
        self.buffers[buffer] = (width, height)

    def xdg_wm_base_get_xdg_surface(self, obj, xdg, surface):
        self.xdg = xdg

    def xdg_surface_get_toplevel(self, obj, top):
        self.top = top

    def xdg_toplevel_set_fullscreen(self, obj, output):
        if output:
            raise Refused(f"there is no output {output}")
        self.fullscreen_asked = True

    def xdg_surface_ack_configure(self, obj, serial):
        if serial not in self.sent:
            raise Refused(f"no configure had the serial {serial}")
        self.acked = self.sent[serial]

    def wp_viewport_set_destination(self, obj, width, height):
        if width <= 0 or height <= 0:
            raise Refused("wp_viewport.set_destination: bad size")
        self.surface["destination"] = (width, height)

    def wp_tearing_control_v1_set_presentation_hint(self, obj, hint):
        if hint not in (0, 1):
            raise Refused(f"wp_tearing_control_v1 has no hint {hint}")
        self.surface["hint"] = hint

    def wl_surface_attach(self, obj, buffer, x, y):
        self.surface["buffer"] = buffer

    def wl_surface_damage(self, obj, *rectangle):
        self.surface["damage"].append(rectangle)

    def wl_surface_frame(self, obj, callback):
        self.surface["frame"] = callback

    def wp_presentation_feedback(self, obj, surface, feedback):
        self.surface["feedback"].append(feedback)

    def configure(self, width: int, height: int, states: list) -> None:
        self.serial += 1
        self.sent[self.serial] = (width, height, set(states))
        if self.bound["xdg_wm_base"] >= 4:
            self.send(self.top, "configure_bounds", *self.screen)
        if self.bound["xdg_wm_base"] >= 5:
            self.array(self.top, "wm_capabilities", 0, 0, [])                 # not the right shape for this event, and never sent: the window asks for version 1
        self.array(self.top, "configure", width, height, states)
        self.send(self.xdg, "configure", self.serial)

    def wl_surface_commit(self, obj):
        pending, self.surface = self.surface, {"buffer": None, "frame": None, "feedback": [], "damage": [], "destination": self.surface["destination"], "hint": self.surface["hint"]}
        self.now = {"destination": pending["destination"], "hint": pending["hint"]}
        if self.first_commit is None:                                         # the window's first commit has no picture; the compositor answers with what the window should be
            if pending["buffer"] is not None:
                raise Refused("a picture was attached before the first configure")
            self.first_commit = len(self.requests)
            states = [FULLSCREEN] * self.fullscreen_asked + [ACTIVATED] * self.activated
            self.configure(*(self.screen if self.fullscreen_asked else (0, 0)), states)
            return
        if pending["buffer"] is None:
            return
        if self.acked is None:
            raise Refused("a picture was committed before a configure was acknowledged")
        time.sleep(0.002)
        can_tear = pending["hint"] == 1 and {FULLSCREEN, ACTIVATED} <= self.acked[2]
        flags = TORN if can_tear and self.tearing_ready else SHOWN_AT_REFRESH
        self.tearing_ready = can_tear                                         # KWin takes the cursor off its own plane first, so the first picture still waits
        n = len(self.pictures)
        dropped = bool(self.drop_every) and n % self.drop_every == self.drop_every - 1
        self.pictures.append({"size": pending["destination"] or self.buffers[pending["buffer"]], "buffer": self.buffers[pending["buffer"]], "damage": pending["damage"], "hint": pending["hint"],
                              "flags": None if dropped else flags, "states": self.acked[2]})
        t = time.clock_gettime(time.CLOCK_MONOTONIC)
        for feedback in pending["feedback"]:
            if dropped:
                self.send(feedback, "discarded")
            else:
                self.send(feedback, "presented", 0, int(t), int(t % 1 * 1e9), 4166666, 0, n, flags)
            del self.objects[feedback]
        if pending["frame"]:
            self.send(pending["frame"], "done", 0)
            del self.objects[pending["frame"]]
        self.send(pending["buffer"], "release")
        if n == 3:
            self.send(next(o for o, i in self.objects.items() if i == "xdg_wm_base"), "ping", 99)
        while self.later and self.later[0][0] == n + 1:
            _, width, height, states = self.later.pop(0)
            self.configure(width, height, states)

    # ---------------------------------------------------------------- for the tests
    def asked(self, *names: str, before_first_commit: bool = False) -> list[tuple]:
        """The requests with these names, in order, as (interface.request, arguments)."""
        return [(f"{i}.{r}", a) for i, r, a in (self.requests[:self.first_commit] if before_first_commit else self.requests) if f"{i}.{r}" in names]


def recorded(tmp_path, monkeypatch, seconds: float = 0.4, fullscreen: bool = False, tearing: bool = False, **compositor) -> tuple:
    """Run the window's program against a stand-in compositor: (the compositor, what record() returned, the file's lines)."""
    server = Compositor(**compositor)
    server.start()
    monkeypatch.setenv("WAYLAND_DISPLAY", str(server.path))
    r = wlframes.record(tmp_path / "out.csv", seconds, fullscreen, tearing)
    server.join(5)
    assert server.errors == [] and not server.is_alive()
    return server, r, (tmp_path / "out.csv").read_text().splitlines()


def rows(lines: list[str]) -> list[list[str]]:
    return [x.split(",") for x in lines if not x.startswith("#")]


def test_a_fullscreen_window_asks_before_its_first_commit_and_fills_the_screen_with_its_small_pictures(tmp_path, monkeypatch):
    server, r, lines = recorded(tmp_path, monkeypatch, fullscreen=True, drop_every=7)
    surface = next(a[0] for i, n, a in server.requests if (i, n) == ("wl_compositor", "create_surface"))
    viewport = next(a[0] for i, n, a in server.requests if (i, n) == ("wp_viewporter", "get_viewport"))
    assert server.asked("wp_viewporter.get_viewport", "xdg_toplevel.set_fullscreen", before_first_commit=True) == [("wp_viewporter.get_viewport", (viewport, surface)), ("xdg_toplevel.set_fullscreen", (0,))]
    assert server.asked("wp_viewport.set_destination") == [("wp_viewport.set_destination", (3840, 2160))]         # once: the size did not change
    assert server.bound["wp_viewporter"] == 1 and "wp_tearing_control_manager_v1" not in server.bound and server.acked == (3840, 2160, {FULLSCREEN, ACTIVATED})
    assert len(server.pictures) > 20
    for p in server.pictures:                                                 # from the first picture on: the size it was given, the small buffer, and all of it drawn anew
        assert (p["size"], p["buffer"], p["damage"], p["hint"]) == ((3840, 2160), (320, 240), [(0, 0, 3840, 2160)], 0)
    assert lines[1].startswith("# t=") and lines[1].endswith(" fullscreen=1 activated=1 width=3840 height=2160") and len([x for x in lines if x.startswith("# t=")]) == 1
    assert {kind for _, kind in rows(lines)} == {"7"}                         # each row: the time, then the flags; all with VSYNC, because nobody asked for tearing
    assert lines[-1].endswith(f" drawn={r['drawn']} dropped={r['dropped']} closed=0 tearing=0 fullscreen=1 activated=1 width=3840 height=2160")
    assert r["tearing"] == 0 and r["dropped"] >= 3 and r["shown"] == len(rows(lines)) == sum(p["flags"] is not None for p in server.pictures[:r["shown"] + r["dropped"]])
    shown, head = vramfull.read_shown(tmp_path / "out.csv")                   # the reader of the earlier files reads this one
    assert len(shown) == r["shown"] and shown == sorted(shown) and (head["fullscreen"], head["activated"], head["width"], head["height"], head["tearing"]) == (1, 1, 3840, 2160, 0)
    assert ("xdg_wm_base.pong", (99,)) in server.asked("xdg_wm_base.pong")


def test_tearing_is_asked_for_with_the_first_commit_and_the_torn_pictures_are_told_apart(tmp_path, monkeypatch):
    server, r, lines = recorded(tmp_path, monkeypatch, fullscreen=True, tearing=True)
    surface = next(a[0] for i, n, a in server.requests if (i, n) == ("wl_compositor", "create_surface"))
    hint = next(a[0] for i, n, a in server.requests if (i, n) == ("wp_tearing_control_manager_v1", "get_tearing_control"))
    assert server.asked("wp_tearing_control_manager_v1.get_tearing_control", "wp_tearing_control_v1.set_presentation_hint", before_first_commit=True) == [
        ("wp_tearing_control_manager_v1.get_tearing_control", (hint, surface)), ("wp_tearing_control_v1.set_presentation_hint", (1,))]          # 1 is async
    assert server.asked("xdg_toplevel.set_fullscreen", before_first_commit=True) and server.bound["wp_tearing_control_manager_v1"] == 1
    assert all(p["hint"] == 1 and p["size"] == (3840, 2160) for p in server.pictures)
    kinds = [kind for _, kind in rows(lines)]
    assert kinds[0] == "7" and set(kinds[1:]) == {"6"} and len(kinds) > 20    # the first picture waited for the refresh, as KWin's does; the others came without the VSYNC flag
    assert r["tearing"] == len(kinds) - 1 and lines[-1].endswith(f" tearing={len(kinds) - 1} fullscreen=1 activated=1 width=3840 height=2160")
    pictures, head = vramfull.read_pictures(tmp_path / "out.csv")
    assert [k for _, k in pictures] == [7] + [6] * (len(kinds) - 1) and vramfull.no_tearing(tmp_path / "out.csv", 0) is None


def test_a_new_size_is_taken_and_a_window_that_is_no_longer_the_active_one_is_seen(tmp_path, monkeypatch):
    later = ((8, 2560, 1440, [FULLSCREEN, ACTIVATED]), (16, 2560, 1440, [ACTIVATED, FULLSCREEN]), (24, 2560, 1440, [FULLSCREEN]), (32, 0, 0, [FULLSCREEN]))
    server, r, lines = recorded(tmp_path, monkeypatch, fullscreen=True, tearing=True, later=later)
    assert server.asked("wp_viewport.set_destination") == [("wp_viewport.set_destination", (3840, 2160)), ("wp_viewport.set_destination", (2560, 1440))]          # again only for another size
    sizes = [p["size"] for p in server.pictures]
    assert sizes[:8] == [(3840, 2160)] * 8 and set(sizes[10:]) == {(2560, 1440)} and all(p["damage"] == [(0, 0, *p["size"])] for p in server.pictures)
    assert len(server.asked("xdg_surface.ack_configure")) == 5 and server.acked == (0, 0, {FULLSCREEN})
    states = [x.split(" ", 2)[2] for x in lines if x.startswith("# t=")]
    assert states == ["fullscreen=1 activated=1 width=3840 height=2160", "fullscreen=1 activated=1 width=2560 height=1440", "fullscreen=1 activated=1 width=2560 height=1440",
                      "fullscreen=1 activated=0 width=2560 height=1440", "fullscreen=1 activated=0 width=0 height=0"]
    assert lines[-1].endswith(" fullscreen=1 activated=0 width=0 height=0")   # the caller sees that the window is not the active one, and so is not shown with tearing
    lost = next(i for i, x in enumerate(lines) if x.endswith("activated=0 width=2560 height=1440"))
    after = [kind for _, kind in rows(lines[lost + 3:])]
    assert set(after) == {"7"} and len(after) > 5 and "6" in [kind for _, kind in rows(lines[:lost])]          # with tearing while it was active, at the refresh afterward
    assert r["tearing"] == sum(kind == "6" for _, kind in rows(lines)) == int(lines[-1].split("tearing=")[1].split()[0]) > 10
    assert vramfull.no_tearing(tmp_path / "out.csv", 0) == "no tearing: the test's window is not the active one, and KWin tears only for the active window"


def test_a_window_that_is_not_active_or_not_fullscreen_gets_no_torn_picture_and_the_file_says_which(tmp_path, monkeypatch):
    server, r, lines = recorded(tmp_path, monkeypatch, fullscreen=True, tearing=True, activated=False)
    assert {kind for _, kind in rows(lines)} == {"7"} and all(p["hint"] == 1 for p in server.pictures) and lines[-1].endswith(" tearing=0 fullscreen=1 activated=0 width=3840 height=2160")
    (tmp_path / "small").mkdir()
    server, r, lines = recorded(tmp_path / "small", monkeypatch, tearing=True)
    assert server.asked("wp_tearing_control_v1.set_presentation_hint", before_first_commit=True) and not server.asked("xdg_toplevel.set_fullscreen", "wp_viewporter.get_viewport", "wp_viewport.set_destination")
    assert {kind for _, kind in rows(lines)} == {"7"} and {p["size"] for p in server.pictures} == {(320, 240)} and lines[-1].endswith(" tearing=0 fullscreen=0 activated=1 width=0 height=0")


def test_a_window_without_the_new_options_asks_for_nothing_new(tmp_path, monkeypatch):
    server, r, lines = recorded(tmp_path, monkeypatch)
    assert sorted(server.bound) == ["wl_compositor", "wl_shm", "wp_presentation", "xdg_wm_base", "zwp_idle_inhibit_manager_v1"]
    assert sorted({f"{i}.{n}" for i, n, _ in server.requests}) == sorted([
        "wl_display.sync", "wl_display.get_registry", "wl_registry.bind", "wl_compositor.create_surface", "xdg_wm_base.get_xdg_surface", "xdg_surface.get_toplevel", "xdg_toplevel.set_title",
        "xdg_toplevel.set_app_id", "wl_surface.commit", "zwp_idle_inhibit_manager_v1.create_inhibitor", "wl_shm.create_pool", "wl_shm_pool.create_buffer", "xdg_surface.ack_configure",
        "wl_surface.attach", "wl_surface.damage", "wl_surface.frame", "wp_presentation.feedback", "xdg_wm_base.pong"])
    assert all((p["size"], p["damage"]) == ((320, 240), [(0, 0, 320, 240)]) for p in server.pictures) and len(server.pictures) > 20
    assert lines[0].startswith("# start=") and lines[1].endswith(" fullscreen=0 activated=1 width=0 height=0") and lines[-1].endswith(" tearing=0 fullscreen=0 activated=1 width=0 height=0")
    assert all(len(row) == 2 and float(row[0]) > 0 and row[1] == "7" for row in rows(lines))


def test_a_compositor_that_offers_no_tearing_is_exit_code_3_and_one_without_the_scaler_1(tmp_path, monkeypatch, capsys):
    for options, without, code, words in ((["--tearing"], ("wp_tearing_control_manager_v1",), 3, "the compositor has no wp_tearing_control_manager_v1, so no window can ask it for tearing"),
                                          (["--fullscreen", "--tearing"], ("wp_tearing_control_manager_v1",), 3, "wp_tearing_control_manager_v1"),
                                          (["--fullscreen"], ("wp_viewporter",), 1, "the compositor has no wp_viewporter, and without it the small pictures cannot fill the screen"),
                                          (["--fullscreen"], ("wp_presentation",), 1, "the compositor has no wp_presentation")):
        server = Compositor(without=without)
        server.start()
        monkeypatch.setenv("WAYLAND_DISPLAY", str(server.path))
        assert wlframes.main([str(tmp_path / "out.csv"), "--seconds", "0.3", *options]) == code
        server.join(5)
        assert words in capsys.readouterr().err and not (tmp_path / "out.csv").exists()
        assert server.errors == [] and not server.asked("wl_compositor.create_surface")          # it gave up before it made a window
    server = Compositor(without=("wp_tearing_control_manager_v1",))           # and the exit code is the program's, not only the function's
    server.start()
    r = subprocess.run([sys.executable, "-m", "tgosbench.wlframes", str(tmp_path / "out.csv"), "--seconds", "0.3", "--fullscreen", "--tearing"], capture_output=True, text=True, timeout=30,
                       env={**os.environ, "PYTHONPATH": str(BENCH), "PYTHONDONTWRITEBYTECODE": "1", "WAYLAND_DISPLAY": str(server.path)})
    assert r.returncode == 3 and r.stderr.startswith("wlframes: the compositor has no wp_tearing_control_manager_v1")
    server = Compositor()
    server.start()
    r = subprocess.run([sys.executable, "-m", "tgosbench.wlframes", str(tmp_path / "out.csv"), "--seconds", "0.3", "--fullscreen", "--tearing"], capture_output=True, text=True, timeout=30,
                       env={**os.environ, "PYTHONPATH": str(BENCH), "PYTHONDONTWRITEBYTECODE": "1", "WAYLAND_DISPLAY": str(server.path)})
    assert r.returncode == 0 and "'tearing': " in r.stdout and server.errors == []


def test_the_stand_in_refuses_what_the_protocol_files_do_not_have():
    """The tests above are worth as much as this: a request with another number or other arguments than the files give is an error."""
    for wrong, words in ((wlframes.message(1, 2), "wl_display has no request 2"), (wlframes.message(9, 0), "object 9 does not exist"),
                         (wlframes.message(1, 1, 2, 3), "wl_display.get_registry came with 8 bytes of arguments, and 'n' are 4"),
                         (wlframes.message(1, 1, 2) + wlframes.message(2, 0, 3, "wp_viewporter", 1, 3), "global 3 is not wp_viewporter"),
                         (wlframes.message(1, 1, 2) + wlframes.message(2, 0, 3, "xdg_wm_base", 8, 3), "xdg_wm_base is offered up to version 7, not 8")):
        server = Compositor()
        server.start()
        c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.connect(str(server.path))
        c.sendall(wrong)
        server.join(5)
        events, _ = wlframes.split(c.recv(65536))
        assert server.errors == [words] and events[-1][:2] == (1, 0) and wlframes.string(events[-1][2], 8) == words


def test_the_table_and_the_numbers_are_those_of_the_protocol_files(tmp_path, monkeypatch):
    """Only where the protocol files are installed (the packages libwayland-dev and wayland-protocols); elsewhere the table stands as it was made from them."""
    paths = [Path(folder) / name for name, folder in FILES.items()]
    if not all(p.exists() for p in paths):
        pytest.skip("the protocol files are not on this machine")
    letter = {"new_id": "n", "object": "o", "uint": "u", "int": "i", "fixed": "f", "string": "s", "array": "a", "fd": "h"}
    found, since, numbers = {}, {}, {}
    for path in paths:
        for i in ET.parse(path).getroot().iter("interface"):
            requests = []
            for r in i.findall("request"):
                makes = next((a.get("interface") for a in r.findall("arg") if a.get("type") == "new_id"), None)
                requests.append((r.get("name"), "".join(("n" if a.get("interface") else "N") if a.get("type") == "new_id" else letter[a.get("type")] for a in r.findall("arg")), makes))
                since[i.get("name"), r.get("name")] = int(r.get("since", 1))
            found[i.get("name")] = (int(i.get("version")), requests, [(e.get("name"), "".join(letter[a.get("type")] for a in e.findall("arg"))) for e in i.findall("event")])
            for e in i.findall("enum"):
                numbers |= {(i.get("name"), e.get("name"), x.get("name")): int(x.get("value"), 0) for x in e.findall("entry")}
    assert {name: found[name] for name in PROTOCOL} == PROTOCOL
    assert (numbers["xdg_toplevel", "state", "fullscreen"], numbers["xdg_toplevel", "state", "activated"]) == (FULLSCREEN, ACTIVATED) == (wlframes.FULLSCREEN, wlframes.ACTIVATED)
    assert numbers["wp_presentation_feedback", "kind", "vsync"] == wlframes.VSYNC == vramfull.VSYNC == SHOWN_AT_REFRESH & ~TORN
    assert numbers["wp_tearing_control_v1", "presentation_hint", "async"] == 1 and numbers["wl_shm", "format", "xrgb8888"] == 1
    server, r, lines = recorded(tmp_path, monkeypatch, fullscreen=True, tearing=True)
    for interface, request, _ in server.requests:                             # and the window uses no request that is newer than the version it asked for
        if interface in server.bound:
            assert since[interface, request] <= server.bound[interface], (interface, request)
    assert since["xdg_toplevel", "set_fullscreen"] == 1 == server.bound["xdg_wm_base"]
