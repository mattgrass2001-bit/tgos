#!/usr/bin/env python3
"""The dashboard's real window: how quickly it answers, whether it moves without a stop, and whether every press counts (E-981).

    python3 bench/dashboardperf.py [--runs 3] [--limit 100] [--view simple|advanced] [--only speed|presses|disk] [--src FOLDER]

It opens the window of src/tgos/dashboard (or of another version: --src) with made-up results, uses it, and closes it again, in a new process for each run. It reads and
changes nothing of the PC, runs no command and asks for no password. For each step one line of JSON goes to the output:

    {"step": "simple: open Games", "runs": 3, "first_ms": [median, worst], "gap_ms": [...], "stall_ms": [...], "frames": 14, "late": 1, "limit": {...}, "ok": true}

first_ms  from the press to the first new picture             gap_ms  the longest time between two pictures while something moves
stall_ms  the longest time in which the window did nothing    late    pictures that came later than two refreshes of the screen

The exit code is 1 when a step breaks a limit or a press was lost, and 2 when nothing could be measured. The limits are for drawing without a graphics card. On a slow or busy
machine a plain window with a list, measured in the same run, sets them higher, and its line says so: never compare the numbers of two machines.

It needs GTK 4, libadwaita and a screen: a desktop, or Xvfb with a window manager (`Xvfb :7 & DISPLAY=:7 openbox &`). On X11 the presses are real ones (XTest). On Wayland no program
can press for another one, so the buttons are pressed from inside, and `presses` is left out. tools/base-window.sh runs it with the image's own GTK, without a PC.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LIMIT = 100.0                  # milliseconds, for each of the three numbers
OPEN = 3000.0                  # ... and from the start of the program to the first picture of its page
BUILT = 1.5                    # so much more for a step that makes a page anew: the first look at it, and a new result
SLOWER = 2.5                   # a step may take so many times what a plain window needs on the same machine
KINDS = ("first_ms", "gap_ms", "stall_ms")


# ---- judging, without GTK (bench/tests/test_dashboardperf.py) --------------------------------------------------------------------------------------
def judged(step: str, samples: list[dict], limit: float, plain: float) -> dict:
    """One line of the result: median and worst of each number, and whether each worst keeps its limit."""
    line: dict = {"step": step, "runs": len(samples)}
    most, limits = max(limit, SLOWER * plain) * (BUILT if any(s.get("built") for s in samples) else 1), {}
    for kind in KINDS:
        if values := [s[kind] for s in samples if s.get(kind) is not None]:
            line[kind] = [round(statistics.median(values), 1), round(max(values), 1)]
            limits[kind] = round(max(OPEN, most) if "open the window" in step and kind == "first_ms" else most, 1)
    for kind in ("frames", "late"):
        if any(kind in s for s in samples):
            line[kind] = sum(s.get(kind, 0) for s in samples)
    broken = [k for k, most in limits.items() if line[k][1] > most] + [k for k in ("first_ms",) if any(s.get("answered") is False for s in samples)]
    return line | {"limit": limits, "ok": bool(limits) and not broken}


def table(raw: list[dict], limit: float) -> list[dict]:
    """The lines for what the runs measured: {"step": ..., first_ms: ...} for a number, {"step": ..., "press": True|False} for a press."""
    steps: dict[str, list[dict]] = {}
    for sample in raw:
        steps.setdefault(sample["step"], []).append(sample)
    plain = max((s[k] for s in steps.pop("a plain window", []) for k in KINDS if s.get(k) is not None), default=0.0)
    out = []
    for step, samples in steps.items():
        if "press" in samples[0]:
            out.append({"step": step, "runs": len(samples), "lost": sum(not s["press"] for s in samples), "ok": all(s["press"] for s in samples)})
        else:
            out.append(judged(step, samples, limit, plain))
    if SLOWER * plain > limit:
        out.append({"step": "a plain window", "worst_ms": round(plain, 1), "ok": True, "note": f"slow machine: the limits are {round(SLOWER * plain, 1)} ms instead of {limit:g}"})
    return out


# ---- one run: a window, and a hand that uses it -----------------------------------------------------------------------------------------------------
class Mouse:
    """Real presses on an X11 screen."""
    def __init__(self):
        import ctypes
        self.c, self.x, self.xt = ctypes, ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6")
        ptr, num, long = ctypes.c_void_p, ctypes.c_int, ctypes.c_ulong
        for f, args, res in ((self.x.XOpenDisplay, [ptr], ptr), (self.x.XDefaultRootWindow, [ptr], long), (self.x.XFlush, [ptr], num), (self.x.XKeysymToKeycode, [ptr, long], ctypes.c_ubyte), (self.x.XMoveWindow, [ptr, long, num, num], num),
                             (self.x.XTranslateCoordinates, [ptr, long, long, num, num, ptr, ptr, ptr], num), (self.xt.XTestFakeButtonEvent, [ptr, ctypes.c_uint, num, long], num),
                             (self.xt.XTestFakeMotionEvent, [ptr, num, num, num, long], num), (self.xt.XTestFakeKeyEvent, [ptr, ctypes.c_uint, num, long], num)):
            f.argtypes, f.restype = args, res
        self.d = self.x.XOpenDisplay(None)
        if not self.d:
            raise OSError("no X11 screen")

    def go_to(self, w):
        win = w.get_root()
        _ok, r = w.compute_bounds(win)
        dx, dy = win.get_surface_transform()
        x, y, child = self.c.c_int(), self.c.c_int(), self.c.c_ulong()
        self.x.XTranslateCoordinates(self.d, win.get_surface().get_xid(), self.x.XDefaultRootWindow(self.d), int(r.get_x() + r.get_width() / 2 + dx), int(r.get_y() + r.get_height() / 2 + dy),
                                     self.c.byref(x), self.c.byref(y), self.c.byref(child))
        self.xt.XTestFakeMotionEvent(self.d, -1, x.value, y.value, 0)
        self.x.XFlush(self.d)

    def to_the_corner(self, win):
        """Out of the way of another window."""
        self.x.XMoveWindow(self.d, win.get_surface().get_xid(), 2000, 2000)
        self.x.XFlush(self.d)

    def button(self, down: bool):
        self.xt.XTestFakeButtonEvent(self.d, 1, down, 0)
        self.x.XFlush(self.d)

    def key(self, sym: int, down: bool):
        self.xt.XTestFakeKeyEvent(self.d, self.x.XKeysymToKeycode(self.d, sym), down, 0)
        self.x.XFlush(self.d)


class Run:
    """One window with made-up results. What it measures goes to the output, one line of JSON for each step."""
    def __init__(self, src: str, view: str, started: float):
        home = tempfile.mkdtemp(prefix="dashboardperf-")
        os.environ.update(HOME=home, XDG_CONFIG_HOME=f"{home}/.config", XDG_STATE_HOME=f"{home}/.state", XDG_CACHE_HOME=f"{home}/.cache", GSK_RENDERER=os.environ.get("GSK_RENDERER", "cairo"))
        sys.path.insert(0, src)
        import gi
        for name, version in (("Gtk", "4.0"), ("Adw", "1")):
            gi.require_version(name, version)
        from gi.repository import Adw, Gdk, Gio, GLib, Gtk

        from tgos.dashboard import __main__ as main
        from tgos.dashboard import app, sources
        from tgos.dashboard import updates as upd
        from tgos.dashboard.actions import CommandResult
        self.Adw, self.Gio, self.GLib, self.Gtk, self.app, self.sources, self.main = Adw, Gio, GLib, Gtk, app, sources, main
        self.view, self.started, self.moving, self.window, self.frames, self.beats = view, started, False, None, [], []
        self.age, self.stamp, self.check_takes = 5.0, 0, 0.6
        try:
            self.mouse = Mouse() if "X11" in type(Gdk.Display.get_default()).__name__ else None
        except OSError:
            self.mouse = None
        status = json.loads((REPO / "tests/fixtures/status-dash-fc45-default-noattest.json").read_text())
        updates = {"format": upd.STATUS_FORMAT, "source_error": "", "error": "", "running": "TGOS 0.9.0", "follows": "the tested versions of the desktop image", "loaded": {"version": "TGOS 0.9.1", "same": False, "follows": "x"},
                   "next": None, "updating": False, "skipped_list": "read", "skipped": [], "daily": "Daily update: on.", "back": {"possible": False, "why": "TGOS 0.9.1 is loaded for the next start."}}
        gather = app.gather

        def made_up(*a, **k):
            k.pop("status_override", None)
            if a[:1] == (None,):
                a = ("/nonexistent/status.json", *a[1:])
            k = {x: y for x, y in k.items() if x != "env_run_dir"}
            inp = gather(*a, **k)
            inp.status = {**status, "meta": {"format": "tgos-status-snapshot/1", "generated_at": time.time() - self.age, "boot_id": sources.local_boot_id()}}
            inp.status_source, inp.status_path, inp.status_error, inp.source_notes = "helper", "/run/tgos/status.json", "", []
            return inp

        def command(_win, argv, done):
            def answer():
                if argv != upd.STATUS_COMMAND:
                    self.new_result()
                done(CommandResult(argv, 0, json.dumps(updates) if argv == upd.STATUS_COMMAND else "", ""))
                return False
            GLib.timeout_add(150 if argv == upd.STATUS_COMMAND else int(1000 * self.check_takes), answer)
        app.gather, app.DashboardWindow.run_command = made_up, command
        app.root_files = lambda: (self.stamp, None, None, None)
        app.act.unit_startable = lambda *_a: True

    def new_result(self):
        """Root's check wrote a new result."""
        self.age, self.stamp = 0.0, self.stamp + 1

    # the window, and what happens in it
    def play(self, steps, *argv: str, size: str = "1300x900"):
        """`steps(window)` is a generator: it uses the window, and each `yield` says how many seconds pass before it goes on."""
        prog = self.app.DashboardApp(self.main.parse_args(["--size", size, "--view", self.view, *argv]))
        prog.set_flags(self.Gio.ApplicationFlags.NON_UNIQUE)              # never the window that somebody has open
        self.program, failed = prog, []

        def go_on(gen):
            try:
                wait = next(gen)
            except StopIteration:
                prog.quit()
            except Exception:  # noqa: BLE001 - shown, and the run has failed
                failed.append(True)
                prog.quit()
                raise
            else:
                self.later(wait, go_on, gen)

        def there(*_a):
            self.window = win = prog.win
            clock = win.get_frame_clock()
            clock.connect("after-paint", self.painted)
            self.GLib.timeout_add(5, self.beat, priority=self.GLib.PRIORITY_HIGH)
            go_on(steps(win))
        prog.connect_after("activate", there)
        self.GLib.timeout_add_seconds(110, lambda: (failed.append(True), prog.quit()) and False)
        prog.run([])
        return not failed

    def later(self, seconds: float, then, *a):
        self.GLib.timeout_add(int(1000 * seconds), lambda: (then(*a), False)[1])

    def beat(self) -> bool:
        self.beats.append(time.monotonic())
        return True

    def painted(self, *_a):
        w = self.window
        moves = self.moving or w.stack.get_transition_running() or any(h.get_transition_running() for h in getattr(w, "holders", {}).values())
        self.frames.append((time.monotonic(), moves))

    def step(self, name: str, act, settle: float = 0.45, moves: bool = True, view: bool = True, built: bool = False):
        """Do `act` and say what the window did until it stood still again."""
        self.frames, self.beats = [], [time.monotonic()]
        t0 = time.monotonic()
        act()
        yield settle
        at = [t for t, _m in self.frames]
        gaps = [1000 * (b - a) for (a, m), b in zip(self.frames, at[1:]) if m]
        beats = [*self.beats, time.monotonic()]
        said = {"step": f"{self.view}: {name}" if view else name, "stall_ms": 1000 * max(b - a for a, b in zip(beats, beats[1:]))}
        if built:
            said["built"] = True
        if moves:
            said |= {"first_ms": 1000 * (at[0] - t0) if at else None, "answered": bool(at), "gap_ms": max(gaps, default=0.0), "frames": len(at), "late": sum(g > 2000 / 60 for g in gaps)}
        self.say(said)

    @staticmethod
    def say(line: dict):
        print(json.dumps(line), flush=True)

    # finding things on the screen
    def all(self, w):
        c = w.get_first_child()
        while c:
            yield c
            yield from self.all(c)
            c = c.get_next_sibling()

    def words(self, w) -> str:
        return " ".join(x.get_text() for x in self.all(w) if isinstance(x, self.Gtk.Label))

    def button(self, inside, start: str):
        return next(b for b in self.all(inside) if isinstance(b, self.Gtk.Button) and b.get_mapped() and (b.get_label() or self.words(b)).startswith(start))

    def press(self, w, held: float = 0.03):
        if self.mouse:
            self.mouse.go_to(w)
            self.mouse.button(True)
            self.later(held, self.mouse.button, False)
        else:
            w.emit("clicked")

    def open(self, name: str):
        """A press on the page's name."""
        title = {n: t for n, t, _i in self.app.PAGES}[name]
        if self.mouse:
            self.press(next(w for w in self.all(self.window) if w.get_mapped() and isinstance(w, self.Gtk.Label) and w.get_text() == title))
        else:
            self.window.stack.set_visible_child_name(name)

    # ---- the three kinds of runs ----
    def speed(self, win):
        """Every page twice, the longest one scrolled, a check, and a new result for the page in view."""
        while not self.frames or win.page_content["overview"].get_width() <= 0:
            yield 0.02
        self.say({"step": f"{self.view}: open the window", "first_ms": 1000 * (self.frames[0][0] - self.started)})
        yield 1.0
        names = [n for n, _t, _i in self.app.PAGES if n in (win.shown() if hasattr(win, "shown") else ("overview",))]
        for again in ("the first time", "again"):
            for name in names[1:] + names[:1]:
                yield from self.step(f"open {name.capitalize()} {again}" if name != "overview" else f"back to Overview {again}", lambda name=name: self.open(name), built=again != "again")
        self.open("games")
        yield 1.2
        place = win.pages["games"].get_vadjustment()

        def roll(_w, _clock, turns=[0]):
            turns[0] += 1
            place.set_value(place.get_value() + 24)
            self.moving = turns[0] < 40
            return self.moving
        yield from self.step("scroll Games", lambda: win.add_tick_callback(roll), 1.0)
        place.set_value(0)
        self.open("overview")
        yield 0.5
        yield from self.step("press Check now", lambda: self.press(win.refresh_btn), 0.4)
        yield self.check_takes + 0.4
        for name in ("overview", "games", "updates"):
            self.open(name)
            yield 0.9

            def fresh():
                self.new_result()
                win.reload()
            yield from self.step(f"a new result, with {name.capitalize()} in view", fresh, 0.7, built=True)
        plain = self.plain_window()
        yield 0.6
        for i in range(4):
            yield from self.step("a plain window", lambda i=i: plain.set_visible_child_name("ab"[(i + 1) % 2]), view=False)

    def plain_window(self):
        """What GTK itself needs on this machine: a page with a list fades into another one."""
        Adw, Gtk = self.Adw, self.Gtk
        stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=180)
        for name in "ab":
            g = Adw.PreferencesGroup()
            for i in range(25):
                row = Adw.ActionRow(title=f"Row {i}", subtitle="A line of text below it")
                row.add_prefix(Gtk.Image.new_from_icon_name("view-refresh-symbolic"))
                g.add(row)
            stack.add_named(Gtk.ScrolledWindow(child=Adw.Clamp(child=g)), name)
        w = Adw.Window(application=self.program, content=stack, default_width=1300, default_height=900, title="plain")
        w.present()
        w.get_frame_clock().connect("after-paint", lambda *_a: self.frames.append((time.monotonic(), stack.get_transition_running())))
        return stack

    def disk(self, win):
        """The player's games lie on a disk that doesn't answer (UI-06)."""
        while not self.frames or win.page_content["overview"].get_width() <= 0:
            yield 0.02
        self.say({"step": f"{self.view}: open the window with a disk that sleeps", "first_ms": 1000 * (self.frames[0][0] - self.started)})
        yield from self.step("the first seconds with a disk that sleeps", lambda: None, 3.6, moves=False, built=True)
        if self.view == "simple":                                    # the Advanced view only says it
            self.open("games")
            yield 0.6
            yield from self.step("Try again with a disk that sleeps", lambda: self.press(self.button(win.page_content["games"], "Try again")), 3.6)
        yield from self.step("a check with a disk that sleeps", lambda: self.press(win.refresh_btn), 4.4, built=True)

    def presses(self, win):
        """A press on "Restart now..." has to open its question, whatever the window wants to do at that moment (DB-07)."""
        keys = {"Return": 0xFF0D, "space": 0x20}
        cover = self.Gtk.Window(application=self.program, title="another program", default_width=500, default_height=300)
        cover.set_child(self.Gtk.Label(label="another program"))
        yield 1.0

        def button():
            return self.button(win.page_content["updates"], "Restart now")

        def waited(seconds: float):
            """The window was behind another one for so long."""
            cover.present()
            yield 0.3
            self.mouse.to_the_corner(cover)
            yield 0.3
            for name in ("built_at", "looked_at"):
                if hasattr(win, name):
                    setattr(win, name, time.time() - seconds)
            self.age += seconds

        def counted(name: str):
            yield 0.9
            d = win.get_visible_dialog()
            self.say({"step": f"{self.view}: press {name}", "press": d is not None and d.get_heading() == "Restart the PC?"})
            if d:
                d.force_close()
            yield 1.8                                                # with what waited for the question
        for seconds, what in ((5, "a moment"), (61, "a minute"), (4000, "an hour")):
            yield from waited(seconds)
            self.press(button(), 0.09)
            yield from counted(f"as the first click into a window that waited {what}")
        yield from waited(61)
        self.mouse.go_to(button())
        self.mouse.button(True)
        yield 0.016
        win.present()
        yield 0.1
        self.mouse.button(False)
        yield from counted("a moment before the window comes forward")
        for held in (0.09, 0.8):
            self.mouse.go_to(button())
            self.mouse.button(True)
            self.new_result()
            win.watch()
            self.later(held, self.mouse.button, False)
            yield held
            yield from counted(f"for {held} s while a new result arrives")
        self.press(win.refresh_btn)
        yield self.check_takes - 0.1
        self.press(button(), 0.3)
        yield 0.3
        yield from counted("while a check ends")
        for name, sym in keys.items():
            button().grab_focus()
            yield 0.6
            self.mouse.key(sym, True)
            self.mouse.key(sym, False)
            self.new_result()
            win.watch()
            yield from counted(f"with the key {name} while a new result arrives")
        win.show_page("overview")
        yield 0.8
        [w for w in self.all(win.page_content["overview"]) if w.get_mapped() and w.get_focusable() and w.get_sensitive()][-1].grab_focus()
        yield 0.8                                                    # the page follows the keyboard
        moved, place = [], win.pages["overview"].get_vadjustment()
        there, watching = place.get_value(), place.connect("value-changed", lambda *_: moved.append(place.get_value()))
        self.new_result()
        win.watch()
        yield 1.5
        place.disconnect(watching)
        self.say({"step": f"{self.view}: the page and the keyboard stay where they are when a new result arrives", "press": there > 0 and all(abs(v - there) < 2 for v in moved) and self.on(win, "overview")})

    def on(self, win, page: str) -> bool:
        w = win.get_focus()
        return w is not None and w.is_ancestor(win.page_content[page])


def one_run(kind: str, src: str, view: str, started: float) -> int:
    run = Run(src, view, started)
    argv = ["--no-auto-refresh"] if kind != "presses" else []
    if kind == "disk":
        run.sources._games.read_library = lambda *a, **k: threading.Event().wait(60)
    else:
        argv.append("--no-library")
    if kind == "presses":
        if not run.mouse:
            print("dashboardperf: no real presses on this screen: left out", file=sys.stderr)
            return 0
        argv += ["--page", "updates"]
    ok = run.play(getattr(run, kind), *argv, size="900x700" if kind == "presses" else "1300x900")
    sys.stdout.flush()
    os._exit(0 if ok else 2)                                              # not through GTK's end with a thread that still reads


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--limit", type=float, default=LIMIT, help="milliseconds; 50 with a graphics card (default %(default)g)")
    ap.add_argument("--view", choices=("simple", "advanced"))
    ap.add_argument("--only", choices=("speed", "presses", "disk"))
    ap.add_argument("--src", default=str(REPO / "src"), help="the src folder of another version")
    ap.add_argument("--one", nargs=3, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.one:
        return one_run(a.one[0], a.src, a.one[1], float(a.one[2]))
    raw, failed = [], False
    for view in (a.view,) if a.view else ("simple", "advanced"):
        for kind, runs in (("speed", a.runs), ("presses", 1), ("disk", 1)):
            for _ in range(runs if a.only in (None, kind) else 0):
                p = subprocess.run([sys.executable, __file__, "--src", a.src, "--one", kind, view, str(time.monotonic())], stdout=subprocess.PIPE, text=True, timeout=180)
                failed |= p.returncode != 0
                raw += [json.loads(line) for line in p.stdout.splitlines() if line.startswith('{"step"')]
    lines = table(raw, a.limit)
    for line in lines:
        print(json.dumps(line), flush=True)
    if failed or not lines:
        print("dashboardperf: a run did not come to its end", file=sys.stderr)
        return 2
    return int(not all(x["ok"] for x in lines))


if __name__ == "__main__":
    raise SystemExit(main())
