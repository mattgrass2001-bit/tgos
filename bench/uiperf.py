#!/usr/bin/env python3
"""Does the interface answer at once and move without a hitch? Presses keys and buttons as a person does, and reads from KWin's own log when each picture reached the screen.

  uiperf.py run STEPS.json --frames FOLDER [--runs 30] [--limits processor|card] [--input COMMAND] [--out RESULT.json] [--only TEXT]
  uiperf.py judge RAW.json --frames FOLDER [--limits processor|card] [--out RESULT.json]     (the same numbers from a run that was kept)
  uiperf.py compare BEFORE.json AFTER.json                                                    (exit 1 when a step got clearly slower)
  uiperf.py cost [--seconds 60] [--programs plasmashell,kwin_wayland]                         (memory and work of a desktop that nobody touches; as root)
  uiperf.py alone --frames FOLDER [--seconds 30] [--most 20] [--out RESULT.json]               (does the desktop leave a full-screen game alone?)
  uiperf.py hands [--screen 1920x1080]                                                        (the keyboard and mouse that `run` starts; as root)

KWin writes the log when it was started with KWIN_LOG_PERFORMANCE_DATA=1, one file for each screen, into the folder it was started in. `run` belongs to the person's
session; only the keyboard and mouse need root, for /dev/uinput. What a step is and what the numbers mean: docs/interface-performance.md. Standard library only.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import fcntl
import json
import os
import select
import shlex
import statistics
import struct
import subprocess
import sys
import time
from pathlib import Path

MS = 1_000_000                                            # ns
# What a step may take, in ms; the worst of all runs counts. Drawn by the processor a frame takes long, so there it is about hitches that a person sees, not about every frame.
LIMITS = {"processor": {"first_ms": 100, "gap_ms": 100}, "card": {"first_ms": 50, "late_in_100": 1}}
QUIET = 150 * MS                                          # nothing may move so long before a press: a frame of something else would pass for the answer
ENDING = 60 * MS                                          # the last frames of a movement can be apart: it has almost come to rest
EVBIT, KEYBIT, RELBIT, ABSBIT = 0x40045564, 0x40045565, 0x40045566, 0x40045567      # UI_SET_..., what a made device can do


# --- the frames ------------------------------------------------------------------------------------------------------------------------------------------

def flips(folder: Path) -> list[int]:
    """When each picture reached a screen, in ns of CLOCK_MONOTONIC, oldest first."""
    seen = []
    for file in sorted(folder.glob("kwin perf statistics *.csv")):
        with open(file, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                try:
                    at = int(row["pageflip timestamp"])
                except (KeyError, TypeError, ValueError):
                    continue                              # the last line of a log that is still being written
                if at > 0:
                    seen.append(at)
    return sorted(seen)


def refresh(folder: Path) -> int:
    """How long one picture stands on the screen, in ns."""
    for file in sorted(folder.glob("kwin perf statistics *.csv")):
        with open(file, newline="", encoding="utf-8") as f:
            found = [int(r["refresh duration"]) for r in csv.DictReader(f) if (r.get("refresh duration") or "").isdigit()]
        if found:
            return statistics.mode(found)
    return round(1e9 / 60)


def answer(frames: list[int], press: int, moves: int, until: int, one: int) -> dict | None:
    """What followed one press. None when something else was moving at that moment. `moves` is how long the step's movement lasts (ns), `until` when the next thing happens."""
    i = bisect.bisect_right(frames, press)
    if i and press - frames[i - 1] < QUIET:
        return None
    after = frames[i:bisect.bisect_left(frames, until)]
    if not after:
        return {"first": None}
    end = after[0] + moves
    gaps = [b - a for a, b in zip(after, after[1:]) if a < end - ENDING]
    last = next((a for a, b in zip(after, after[1:]) if b - a > 250 * MS), after[-1])
    return {"first": after[0] - press, "gap": max(gaps, default=None), "done": last - press, "frames": sum(a <= end for a in after), "late": sum(g > 2.2 * one for g in gaps)}


def in_ms(values: list) -> list[float] | None:
    there = [v for v in values if v is not None]
    return [round(statistics.median(there) / MS, 1), round(max(there) / MS, 1)] if there else None


def judged(step: dict, runs: list[dict], frames: list[int], one: int, limits: dict) -> dict:
    """One line of the result: the median and the worst of all runs, and whether the worst is within the limit."""
    out = {"step": step["step"]}
    if "rest" in step:
        counts = [bisect.bisect_left(frames, r["until"]) - bisect.bisect_left(frames, r["at"]) for r in runs]
        return out | {"runs": len(counts), "frames": max(counts, default=0), "limit": {"frames": step["frames_at_most"]}, "ok": bool(counts) and max(counts) <= step["frames_at_most"]}
    all_ = [answer(frames, r["at"], step.get("moves", 0) * MS, r["until"], one) for r in runs]
    got = [a for a in all_ if a]
    unanswered = sum(a["first"] is None for a in got)
    got = [a for a in got if a["first"] is not None]
    limit = limits | (step.get("limit", {}) if "gap_ms" in limits else {})       # a step's own limit is for a VM: on a graphics card every step has the same
    out["runs"] = len(got)
    for name, key in (("first_ms", "first"), ("gap_ms", "gap"), ("done_ms", "done")):
        if value := in_ms([a[key] for a in got]):
            out[name] = value
    out |= {"frames": sum(a["frames"] for a in got), "late": sum(a["late"] for a in got)}
    if len(all_) > len(got) + unanswered:
        out["left_out"] = len(all_) - len(got) - unanswered    # something else moved
    if unanswered:
        out["unanswered"] = unanswered
    wrong = [name for name in ("first_ms", "gap_ms") if name in limit and name in out and out[name][1] > limit[name]]
    if "late_in_100" in limit and out["late"] * 100 > limit["late_in_100"] * out["frames"]:
        wrong.append("late")
    if unanswered or len(got) < max(1, len(all_) // 2):
        wrong.append("runs")
    if wrong and got:                                        # the run with the most to explain: when each picture of it came, in ms after the press
        worst = max((r for r, a in zip(runs, all_) if a and a["first"] is not None), key=lambda r: max(answer(frames, r["at"], step.get("moves", 0) * MS, r["until"], one)[k] or 0 for k in ("first", "gap")))
        out["pictures_of_the_worst"] = [round((x - worst["at"]) / MS) for x in frames if worst["at"] < x < worst["until"]]
    return out | {"limit": limit, "ok": not wrong} | ({"over": wrong} if wrong else {})


# --- the hands -------------------------------------------------------------------------------------------------------------------------------------------

class Uinput:
    """A keyboard and a pointer that the kernel hands on like real ones (linux/uinput.h)."""

    def __init__(self, width: int, height: int):
        self.size = width, height
        # without the power key: the system would watch the keyboard for it
        self.keys = self.made(b"TGOS measuring keyboard", [(EVBIT, 1), *((KEYBIT, k) for k in range(1, 128) if k != 116)])
        self.mouse = self.made(b"TGOS measuring pointer", [(EVBIT, 1), (EVBIT, 2), (EVBIT, 3), *((KEYBIT, k) for k in (0x110, 0x111, 0x112)), (RELBIT, 8), (ABSBIT, 0), (ABSBIT, 1)])
        time.sleep(2)                                      # until the desktop has found them

    @staticmethod
    def made(name: bytes, can: list[tuple[int, int]]) -> int:
        fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        for request, value in can:
            fcntl.ioctl(fd, request, value)
        os.write(fd, struct.pack("80sHHHHI", name, 6, 1, 1, 1, 0) + struct.pack("256i", 32767, 32767, *[0] * 254))
        fcntl.ioctl(fd, 0x5501)                            # UI_DEV_CREATE
        return fd

    @staticmethod
    def send(fd: int, *events: tuple[int, int, int]) -> None:
        os.write(fd, b"".join(struct.pack("llHHi", 0, 0, *e) for e in (*events, (0, 0, 0))))

    def key(self, code: int, down: bool) -> None:
        self.send(self.keys, (1, code, int(down)))

    def button(self, down: bool, which: int = 0x110) -> None:
        self.send(self.mouse, (1, which, int(down)))

    def wheel(self, clicks: int) -> None:
        self.send(self.mouse, (2, 8, -clicks))

    def move(self, x: float, y: float) -> None:
        w, h = self.size
        self.send(self.mouse, (3, 0, round(x * 32767 / w)), (3, 1, round(y * 32767 / h)))


def place(words: list[str], size: tuple[int, int]) -> tuple[float, float]:
    """A minus sign counts from the right or from the bottom."""
    return tuple(size[i] + float(x) if x.startswith("-") else float(x) for i, x in enumerate(words))


def act(hands, line: str) -> int:
    """Does what the line says. Gives the moment that counts: that of the word after `!`, or of the first press."""
    words, at, marked, first = line.split(), 0, False, None
    while words:
        word = words.pop(0)
        if word == "!":
            marked = True
            continue
        now = time.monotonic_ns()
        if marked and not at:
            at = now
        if word in ("key", "down", "up"):
            code = int(words.pop(0))
            first = first or now
            if word != "up":
                hands.key(code, True)
            if word == "key":
                time.sleep(0.03)
            if word != "down":
                hands.key(code, False)
        elif word in ("press", "release", "click"):
            first = first or now
            if word != "release":
                hands.button(True)
            if word == "click":
                time.sleep(0.06)
            if word != "press":
                hands.button(False)
        elif word == "right":
            first = first or now
            hands.button(True, 0x111)
            time.sleep(0.06)
            hands.button(False, 0x111)
        elif word == "wheel":
            first = first or now
            hands.wheel(int(words.pop(0)))
        elif word == "move":
            hands.move(*place([words.pop(0), words.pop(0)], hands.size))
        elif word == "sleep":
            time.sleep(float(words.pop(0)))
        else:
            raise ValueError(f"no such word: {word}")
    return at or first or time.monotonic_ns()


def hands(a) -> int:
    device = Uinput(*map(int, a.screen.split("x")))
    print("ready", flush=True)
    for line in sys.stdin:
        print(act(device, line), flush=True)
    return 0


# --- a run ---------------------------------------------------------------------------------------------------------------------------------------------

def order(process, line: str) -> int:
    process.stdin.write(line + "\n")
    process.stdin.flush()
    said = process.stdout.readline().strip()
    if not said.isdigit():
        raise RuntimeError(f"the keyboard and mouse did not do {line!r}: {said or 'they are gone'}")
    return int(said)


def do(process, what: str) -> int:
    """Keys and buttons, or `run COMMAND` in the person's own session. Gives the moment that counts."""
    if what.startswith("run "):
        now = time.monotonic_ns()
        subprocess.run(shlex.split(what[4:]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=True)
        return now
    return order(process, what)


def record(plan: dict, process, runs: int, only: str) -> dict:
    """Every step RUNS times. The first round is not kept: what is opened for the first time is read from the disk."""
    kept = {}
    for step in plan["steps"]:
        if only not in step["step"]:
            continue
        rounds = kept[step["step"]] = []
        for line in step.get("before", []):
            do(process, line)
            time.sleep(1)
        for number in range(step.get("runs", runs) + 1):
            if "ready" in step:
                do(process, step["ready"])
            time.sleep(step.get("quiet", 0.9))
            if "rest" in step:
                at = time.monotonic_ns()
                time.sleep(step["rest"])
            else:
                at = do(process, step["press"])
                time.sleep(max(0.5, step.get("moves", 0) / 1000 + 0.3))
            until = time.monotonic_ns()
            if number or "rest" in step:
                rounds.append({"at": at, "until": until})
            if "back" in step:
                do(process, step["back"])
        for line in step.get("after", []):
            do(process, line)
            time.sleep(1)
        print(f"{step['step']}: done at {time.strftime('%H:%M:%S')}", file=sys.stderr, flush=True)
    return kept


def written(plan: dict, process, folder: Path, end: int) -> list[int]:
    """KWin writes its log in pieces of about seventy frames. So the first step goes on until what was measured is in the file."""
    first = plan["steps"][0]
    for _ in range(60):
        frames = flips(folder)
        if frames and frames[-1] > end:
            return frames
        do(process, first["press"])
        time.sleep(0.4)
        if "back" in first:
            do(process, first["back"])
        time.sleep(0.4)
    raise SystemExit(f"uiperf: KWin's log in {folder} does not reach the end of the measurement. Was KWin started with KWIN_LOG_PERFORMANCE_DATA=1, and in that folder?")


def result(plan: dict, kept: dict, folder: Path, frames: list[int], limits: str) -> dict:
    one = refresh(folder)
    steps = [judged(s, kept[s["step"]], frames, one, LIMITS[limits]) for s in plan["steps"] if s["step"] in kept]
    return {"format": "tgos-uiperf/1", "limits": limits, "refresh_ms": round(one / MS, 2), "ok": all(s["ok"] for s in steps), "steps": steps}


def table(found: dict) -> str:
    def cell(s, name):
        return f"{s[name][0]:.0f} / {s[name][1]:.0f}" if name in s else "-"
    lines = [f"{'step':44} {'first':>11} {'longest gap':>12} {'at rest':>12} {'frames':>7} {'late':>5}  ms, median / worst; one picture stands {found['refresh_ms']} ms"]
    for s in found["steps"]:
        notes = [f"over the limit: {', '.join(s.get('over', ['frames']))}"] if not s["ok"] else []
        notes += [f"{s[k]} {text}" for k, text in (("unanswered", "without an answer"), ("left_out", "left out, something else moved")) if k in s]
        lines.append(f"{s['step']:44} {cell(s, 'first_ms'):>11} {cell(s, 'gap_ms'):>12} {cell(s, 'done_ms'):>12} {s['frames']:>7} {s.get('late', 0):>5}  {'; '.join(notes) or 'ok'}")
    return "\n".join(lines)


def finish(found: dict, out: str | None) -> int:
    print(table(found))
    if out:
        Path(out).write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")
    return 0 if found["ok"] else 1


def run(a) -> int:
    plan, folder = json.loads(Path(a.steps).read_text(encoding="utf-8")), Path(a.frames)
    process = subprocess.Popen(shlex.split(a.input), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        if process.stdout.readline().strip() != "ready":
            raise SystemExit("uiperf: there is no keyboard and mouse. `hands` needs root and /dev/uinput (sudo modprobe uinput)")
        kept = record(plan, process, a.runs, a.only)
        frames = written(plan, process, folder, time.monotonic_ns())
    finally:
        process.stdin.close()
        process.wait(10)
    if a.raw:
        Path(a.raw).write_text(json.dumps({"plan": plan, "kept": kept}) + "\n", encoding="utf-8")
    return finish(result(plan, kept, folder, frames, a.limits), a.out)


def judge(a) -> int:
    raw = json.loads(Path(a.raw).read_text(encoding="utf-8"))
    return finish(result(raw["plan"], raw["kept"], Path(a.frames), flips(Path(a.frames)), a.limits), a.out)


def compare(a) -> int:
    """Half as slow again and 20 ms more, in the median: less than that is within what two runs of the same desktop differ by."""
    before, after = ({s["step"]: s for s in json.loads(Path(p).read_text(encoding="utf-8"))["steps"]} for p in (a.before, a.after))
    slower = 0
    for name in before.keys() & after.keys():
        for key in ("first_ms", "gap_ms"):
            if key in before[name] and key in after[name]:
                was, now = before[name][key][0], after[name][key][0]
                worse = now > was * 1.5 and now > was + 20
                slower += worse
                print(f"{name:44} {key:8} {was:7.1f} -> {now:7.1f}{'   slower' if worse else ''}")
    for name in sorted(before.keys() ^ after.keys()):
        print(f"{name:44} only {'before' if name in before else 'after'}")
    return 1 if slower else 0


# --- what a desktop costs that nobody touches -------------------------------------------------------------------------------------------------------------

def used(pid: int) -> float:
    """Seconds of a processor so far; 0 when the program has ended."""
    try:
        rest = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    except (FileNotFoundError, ProcessLookupError):
        return 0
    return (int(rest[11]) + int(rest[12])) / os.sysconf("SC_CLK_TCK")


def cost(a) -> int:
    pids = {}
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                name = (p / "comm").read_text().strip()
            except OSError:
                continue
            if name in [x[:15] for x in a.programs.split(",")]:
                pids.setdefault(name, []).append(int(p.name))

    def now(pid: int) -> tuple[int, float] | None:
        """Memory in KB and work so far. None for a program that has ended, also while its parent has not heard of it yet: its folder is still there."""
        try:
            return sum(int(line.split()[1]) for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines() if line.startswith("Pss:")), used(pid)
        except (FileNotFoundError, ProcessLookupError):
            return None

    before = {n: {p: x[1] for p in ps if (x := now(p))} for n, ps in pids.items()}
    began = time.monotonic()
    time.sleep(a.seconds)
    took = time.monotonic() - began
    out = {}
    for name, ps in before.items():
        if after := {p: x for p in ps if (x := now(p))}:
            out[name] = {"memory_mb": round(sum(x[0] for x in after.values()) / 1024, 1), "work_percent": round(sum(x[1] - ps[p] for p, x in after.items()) / took * 100, 2)}
    print(json.dumps({"format": "tgos-uiperf-cost/1", "seconds": round(took, 1), "programs": out}))
    return 0 if out else 1


# --- a game -----------------------------------------------------------------------------------------------------------------------------------------------

# KWin calls the glass active for as long as the screen isn't locked, also when there is nothing to draw (blur.cpp, isActive), and it never keeps a game from the shortest way to the screen (blocksDirectScanout).
HARMLESS = {"blur", "contrast"}
# It is a small window at first: only a window in use may start a program with a ring in the bar. Each line that it reads is an order, and it answers when that is done.
WINDOW = """
import sys
import gi
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk
GLib.set_prgname("tgos-uiperf-game")
window = Gtk.Window(title="Game", default_width=500, default_height=300)
wanted = [None]
def seen(*_):
    if window.is_active() and window.is_fullscreen() == wanted[0]:
        wanted[0] = None
        print("done", flush=True)
def order(*_):
    what = sys.stdin.readline().strip()
    if what == "start":
        Gio.DesktopAppInfo.new(sys.argv[1]).launch([], Gdk.Display.get_default().get_app_launch_context())
        print("done", flush=True)
    elif what:
        wanted[0] = what == "whole screen"
        window.fullscreen() if wanted[0] else window.unfullscreen()
        seen()
    return bool(what)
window.connect("notify::is-active", seen)
window.connect("notify::fullscreened", seen)
GLib.io_add_watch(0, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, order)
window.present()
GLib.MainLoop().run()
"""
ENTRY = "[Desktop Entry]\nType=Application\nName=A program without a window\nExec=sleep 45\nIcon=applications-games\nStartupNotify=true\nNoDisplay=true\n"


def alone(a) -> int:
    """A program starts that never shows a window, so its ring turns in the bar for 20 s. A window that draws once goes over the whole screen, as a game does: from then on KWin has nothing to draw, and every picture
    that it makes all the same is one for something that nobody sees."""
    folder = Path(a.frames)
    entry = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications/tgos-uiperf-late.desktop"
    entry.parent.mkdir(parents=True, exist_ok=True)

    def tell(what: str) -> int:
        game.stdin.write(what + "\n")
        game.stdin.flush()
        if not select.select([game.stdout], [], [], 20)[0] or game.stdout.readline().strip() != "done":
            raise SystemExit(f"uiperf: the window did not do {what!r}, so nothing was measured. Is it in front?")
        return time.monotonic_ns()

    def between(at: int, until: int) -> int:
        return bisect.bisect_left(frames, until) - bisect.bisect_left(frames, at)

    game = None
    try:
        entry.write_text(ENTRY, encoding="utf-8")
        subprocess.run(["kbuildsycoca6"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)
        time.sleep(3)
        game = subprocess.Popen([sys.executable, "-I", "-c", WINDOW, entry.name], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        tell("small")
        time.sleep(1.5)
        ring = tell("start") + 500 * MS
        time.sleep(2.5)
        seen = time.monotonic_ns()
        tell("whole screen")
        time.sleep(1.5)                                  # its way onto the screen
        at = time.monotonic_ns()
        said = subprocess.run(["busctl", "--user", "--json=short", "get-property", "org.kde.KWin", "/Effects", "org.kde.kwin.Effects", "activeEffects"], capture_output=True, text=True, timeout=20, check=True).stdout
        time.sleep(a.seconds)
        until = time.monotonic_ns()
        tell("small")
        for _ in range(4):                               # KWin writes its log in pieces, so something has to move until all of it is there
            tell("start")
            time.sleep(5)
            if (frames := flips(folder)) and frames[-1] > until:
                break
        else:
            raise SystemExit(f"uiperf: KWin's log in {folder} does not reach the end of the measurement. Was KWin started with KWIN_LOG_PERFORMANCE_DATA=1, and in that folder?")
    finally:
        if game:
            game.kill()
        entry.unlink(missing_ok=True)
    effects = sorted(set(json.loads(said)["data"]) - HARMLESS)
    found = {"format": "tgos-uiperf-alone/1", "seconds": a.seconds, "ring_in_sight": between(ring, seen), "behind_the_game": between(at, until), "at_most": a.most, "effects": effects}
    if found["behind_the_game"] > a.most:                # when the first of them came, in ms after the start of the count
        found["pictures"] = [round((x - at) / MS) for x in frames if at < x < until][:30]
    found["ok"] = found["ring_in_sight"] >= 30 and found["behind_the_game"] <= a.most and not effects
    print(json.dumps(found))
    if a.out:
        Path(a.out).write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")
    return 0 if found["ok"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("run")
    p.add_argument("steps")
    p.add_argument("--frames", required=True)
    p.add_argument("--runs", type=int, default=30)
    p.add_argument("--limits", choices=LIMITS, default="processor")
    p.add_argument("--input", default=f"sudo -n {shlex.quote(sys.executable)} -I {shlex.quote(os.path.abspath(__file__))} hands")
    p.add_argument("--out")
    p.add_argument("--raw")
    p.add_argument("--only", default="")
    p.set_defaults(do=run)
    p = sub.add_parser("judge")
    p.add_argument("raw")
    p.add_argument("--frames", required=True)
    p.add_argument("--limits", choices=LIMITS, default="processor")
    p.add_argument("--out")
    p.set_defaults(do=judge)
    p = sub.add_parser("compare")
    p.add_argument("before")
    p.add_argument("after")
    p.set_defaults(do=compare)
    p = sub.add_parser("cost")
    p.add_argument("--seconds", type=float, default=60)
    p.add_argument("--programs", default="plasmashell,kwin_wayland")
    p.set_defaults(do=cost)
    p = sub.add_parser("alone")
    p.add_argument("--frames", required=True)
    p.add_argument("--seconds", type=float, default=30)
    p.add_argument("--most", type=int, default=20)       # once, after 20 s, the bar gives up on the program without a window and closes the gap: a quarter of a second. What turns gives 600 in ten seconds
    p.add_argument("--out")
    p.set_defaults(do=alone)
    p = sub.add_parser("hands")
    p.add_argument("--screen", default="1920x1080")
    p.set_defaults(do=hands)
    a = ap.parse_args()
    return a.do(a)


if __name__ == "__main__":
    sys.exit(main())
