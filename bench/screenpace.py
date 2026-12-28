#!/usr/bin/env python3
"""Do the pictures of a full-screen game reach the screen evenly, does KWin draw them a second time, and what else works on the PC meanwhile?

  sudo screenpace.py watch [--seconds 120] [--note TEXT] [--out RESULT.json]           a real game on a graphics card of AMD's: only listens, for as long as it is told
  screenpace.py beside [--seconds 120] [--rounds 5] [--pace 0.0166] [--out RESULT.json]    a window that fills the screen (tgosbench/wlframes.py), and what works beside it
  screenpace.py compare BEFORE.json AFTER.json                                         two results of the same kind side by side

`watch` runs as root beside a game that somebody plays. It starts nothing, changes nothing in the game and draws nothing. It switches on trace events of the kernel and switches them off again:
drm_vblank_event_delivered comes for each picture that reached the screen, and the scheduler's drm_sched_job_queue and drm_sched_job_done say how long KWin's work waited for the card and ran.
A picture that KWin hands on as it is costs no work on the card. One that KWin draws again does. Whoever uses the trace already is left alone: then it ends with a message. A moving mouse pointer
brings pictures of its own; in a game that hides the pointer there are none.
`beside` runs in the person's session, as the person. It says nothing about a graphics card, HDR or a variable refresh rate: the window's pictures come from the processor.
docs/game-performance-measurement.md, section 9. Standard library only. Exit codes: 0 measured, 1 could not measure, 2 wrong use.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import select
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FORMAT = "tgos-screenpace/1"
CGROUP, TRACE = Path("/sys/fs/cgroup"), Path("/sys/kernel/tracing")
EVENTS = "drm/drm_vblank_event_delivered", "gpu_scheduler/drm_sched_job_queue", "gpu_scheduler/drm_sched_job_done"


class Cannot(RuntimeError):
    """It could not be measured, and why."""


def evenness(shown: list[float]) -> dict:
    """Of the moments in seconds at which pictures reached the screen: the times between them in ms. A stop is a time of more than twice the usual one."""
    gaps = sorted(1000 * (b - a) for a, b in zip(shown, shown[1:]))
    if len(gaps) < 10:
        return {"pictures": len(shown)}
    usual = statistics.median(gaps)
    stops = sum(g > 2 * usual for g in gaps)
    return {"pictures": len(shown), "per_second": round(1000 * len(gaps) / sum(gaps), 1), "median_ms": round(usual, 2), "p95_ms": at(gaps, 0.95), "p99_ms": at(gaps, 0.99),
            "p999_ms": at(gaps, 0.999), "worst_ms": at(gaps, 1), "stops": stops, "stops_in_1000": round(1000 * stops / len(gaps), 2)}


def at(values: list[float], share: float) -> float:
    """Of sorted values the one below which this share of them lies."""
    return round(values[min(len(values) - 1, int(share * len(values)))], 2)


# --- beside: a window that fills the screen, and what else works -------------------------------------------------------------------------------------------

def used(root: Path = CGROUP) -> dict[str, int]:
    """The processor time of each control group so far in microseconds, with that of the groups in it."""
    found = {}
    for file in root.rglob("cpu.stat"):
        try:
            found["/" + "/".join(file.parent.relative_to(root).parts)] = int(file.read_text().split(None, 2)[1])
        except (OSError, ValueError, IndexError):
            continue                                                         # ended meanwhile
    return found


def worked(before: dict[str, int], after: dict[str, int], seconds: float) -> dict[str, float]:
    """What each group itself used between the two, in per mille of one processor. What was used in a group that ended since is only in the group above it, and stands there."""
    own = {name: total - before.get(name, 0) for name, total in after.items()}
    for name in after:
        above = name.rpartition("/")[0] or "/"
        if name != "/" and above in own:
            own[above] -= after[name] - before.get(name, 0)
    units: dict[str, float] = {}
    for name, us in own.items():                                             # numbers in names differ at each start
        short = re.sub(r"\d+", "N", name.rpartition("/")[2] or "/")
        units[short] = units.get(short, 0) + us / seconds / 1000
    return {name: round(share, 2) for name, share in sorted(units.items(), key=lambda x: -x[1]) if share >= 0.01}


def counted() -> dict[str, int]:
    """Programs started, switches between programs, and how long something had to wait for a processor (microseconds), all since the start of the PC."""
    stat = dict(line.split(None, 1) for line in Path("/proc/stat").read_text().splitlines())
    pressure = Path("/proc/pressure/cpu")
    return {"programs_started": int(stat["processes"]), "switches": int(stat["ctxt"]), "waited_us": int(pressure.read_text().split("total=")[1].split()[0]) if pressure.exists() else 0}


def pictures(file: Path) -> tuple[list[float], dict[str, float]]:
    """The moments in the file of tgosbench/wlframes.py, and its last line."""
    lines = file.read_text().splitlines()
    return [float(x.split(",")[0]) for x in lines if x and x[0] != "#"], {k: float(v) for k, _, v in (w.partition("=") for w in lines[-1].split()[1:])} if lines else {}


def beside(a) -> dict:
    rounds = []
    with tempfile.TemporaryDirectory(prefix="screenpace-") as folder:
        for n in range(a.rounds):
            out = Path(folder) / f"{n}.csv"
            window = subprocess.Popen([sys.executable, "-m", "tgosbench.wlframes", str(out), "--seconds", str(a.seconds + 6), "--fullscreen", "--pace", str(a.pace)],
                                      cwd=Path(__file__).resolve().parent, stdout=subprocess.DEVNULL)
            time.sleep(4)                                                    # the desktop's own movement when a window fills the screen
            units, counts, begun = used(), counted(), time.monotonic()
            time.sleep(a.seconds)
            ended, later, units = time.monotonic(), counted(), (units, used())
            if window.wait(30):
                raise Cannot("the window ended with an error")
            shown, last = pictures(out)
            if last.get("fullscreen") != 1:
                raise Cannot("the window did not fill the screen")
            rounds.append(evenness([t for t in shown if begun <= t <= ended]) | {"dropped": int(last["dropped"])} | {k: later[k] - counts[k] for k in counts}
                          | {"units": worked(*units, ended - begun)})
            print(json.dumps({k: v for k, v in rounds[-1].items() if k != "units"}), flush=True)
    return {"format": FORMAT, "kind": "beside", "seconds": a.seconds, "pace": a.pace, "rounds": rounds}


# --- watch: a real game ------------------------------------------------------------------------------------------------------------------------------------

def clients(proc: Path = Path("/proc")) -> dict[int, dict]:
    """Each client of a graphics card: the program's name, the card, and how much of the card's time it has used in ns."""
    found: dict[int, dict] = {}
    for folder in proc.glob("[0-9]*/fdinfo"):
        try:
            name = (folder.parent / "comm").read_text().strip()
            files = list(folder.iterdir())
        except OSError:
            continue
        for file in files:
            try:
                text = file.read_text()
            except OSError:
                continue
            if "drm-client-id:" not in text:
                continue
            say = {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in text.splitlines())}
            busy = sum(int(v.split()[0]) for k, v in say.items() if re.fullmatch(r"drm-engine-(gfx|compute|dma)", k))
            found[int(say["drm-client-id"])] = {"program": name, "card": say.get("drm-pdev", ""), "busy": busy}
    return found


LINE = re.compile(r"^.*?\s\[\d+\]\s+(?:\S+\s+)?(\d+\.\d+): (\w+): (.*)$")


def read(lines, kwin: set[int]) -> dict:
    """The trace: when pictures reached each screen, and of each piece of KWin's work when it was handed to the card and when it was done. LOST: events that the kernel had no room for."""
    screens, waiting, work, lost = {}, {}, [], 0
    for line in lines:
        if m := re.search(r"\[LOST (\d+) EVENTS\]", line):
            lost += int(m[1])
            continue
        if not (m := LINE.match(line)):
            continue
        t, event, rest = float(m[1]), m[2], m[3]
        if event == "drm_vblank_event_delivered":
            screens.setdefault(int(re.search(r"crtc=(\d+)", rest)[1]), []).append(t)
        elif event == "drm_sched_job_queue":
            who = re.search(r"client_id:(\d+)", rest)
            if who and int(who[1]) in kwin and "ring=gfx" in rest:
                waiting[re.search(r"fence=(\d+:\d+)", rest)[1]] = t
        elif event == "drm_sched_job_done" and (begun := waiting.pop(re.search(r"fence=(\d+:\d+)", rest)[1], None)) is not None:
            work.append((begun, t))
    return {"screens": screens, "work": work, "lost": lost}


def judged(found: dict) -> dict:
    """The screen with the most pictures, and KWin's part in them."""
    if not found["screens"]:
        raise Cannot("no picture reached a screen in this time")
    shown = sorted(max(found["screens"].values(), key=len))
    took = sorted(1000 * (b - a) for a, b in found["work"])
    share = len(took) / len(shown)                                           # fewer than one piece of work for ten pictures: KWin hands them on as they are
    result = evenness(shown) | {"lost_events": found["lost"], "kwins_work_per_picture": round(share, 2), "drawn_by_kwin": "yes" if share >= 0.9 else "no" if share <= 0.1 else "partly"}
    if len(took) >= 10:
        result |= {"kwin_median_ms": round(statistics.median(took), 2), "kwin_p99_ms": at(took, 0.99), "kwin_worst_ms": at(took, 1)}
    return result


class Listening:
    """The kernel's trace with these events, and then everything as it was."""

    def __init__(self, trace: Path = TRACE):
        self.trace, self.clock = trace, None

    def __enter__(self):
        t = self.trace
        if missing := [e for e in EVENTS if not (t / "events" / e / "enable").exists()]:
            raise Cannot(f"the kernel has no {', '.join(missing)}")
        if (t / "current_tracer").read_text().strip() != "nop" or (t / "set_event").read_text().strip():
            raise Cannot("something else uses the kernel's trace")
        self.clock = re.search(r"\[(\S+)\]", (t / "trace_clock").read_text())[1]
        try:
            (t / "trace_clock").write_text("mono")                           # this also empties the buffer
            for e in EVENTS:
                (t / "events" / e / "enable").write_text("1")
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        for e in EVENTS:
            (self.trace / "events" / e / "enable").write_text("0")
        (self.trace / "trace_clock").write_text(self.clock)

    def lines(self, seconds: float):
        end, rest = time.monotonic() + seconds, b""
        pipe = os.open(self.trace / "trace_pipe", os.O_RDONLY | os.O_NONBLOCK)
        try:
            while (left := end - time.monotonic()) > 0:
                select.select([pipe], [], [], min(left, 0.2))
                try:
                    got = os.read(pipe, 1 << 18)
                except BlockingIOError:
                    got = b""
                if not got:
                    time.sleep(0.02)
                    continue
                *whole, rest = (rest + got).split(b"\n")
                yield from (x.decode(errors="replace") for x in whole)
        finally:
            os.close(pipe)


def shares(before: dict[int, dict], after: dict[int, dict], seconds: float) -> dict:
    """How much of the cards' time KWin, the busiest other program and all the rest used. Only the busiest one is named: it is the game."""
    busy: dict[str, float] = {}
    for n, c in after.items():
        used_ns = c["busy"] - before.get(n, {"busy": c["busy"]})["busy"]
        busy[c["program"]] = busy.get(c["program"], 0) + used_ns / seconds / 1e7
    others = sorted((share, name) for name, share in busy.items() if not name.startswith("kwin_wayland") and share > 0)
    result = {"card_percent_kwin": round(sum(s for n, s in busy.items() if n.startswith("kwin_wayland")), 1)}
    if others:
        result |= {"busiest": others[-1][1], "card_percent_busiest": round(others[-1][0], 1), "card_percent_rest": round(sum(s for s, _ in others[:-1]), 1)}
    return result


def watch(a) -> dict:
    if os.geteuid():
        raise Cannot("the kernel's trace needs root (sudo)")
    before, begun = clients(), time.monotonic()
    kwin = {n for n, c in before.items() if c["program"].startswith("kwin_wayland")}
    if not kwin:
        raise Cannot("no KWin with a graphics card")
    with Listening() as trace:
        found = read(trace.lines(a.seconds), kwin)
    result = judged(found) | shares(before, clients(), time.monotonic() - begun)
    return {"format": FORMAT, "kind": "watch", "seconds": a.seconds, "note": a.note, "kernel": os.uname().release, "rounds": [result]}


# --- what comes out ----------------------------------------------------------------------------------------------------------------------------------------

def middle(result: dict, name: str) -> float | None:
    values = [r[name] for r in result["rounds"] if isinstance(r.get(name), (int, float))]
    return statistics.median(values) if values else None


def by_unit(result: dict) -> dict[str, float]:
    """The median over the rounds. A unit that did not work in a round has 0 there."""
    names = dict.fromkeys(n for r in result["rounds"] for n in r.get("units", {}))
    return {n: statistics.median(r.get("units", {}).get(n, 0.0) for r in result["rounds"]) for n in names}


def side_by_side(*results: dict) -> str:
    entries = dict.fromkeys(n for r in results for x in r["rounds"] for n in x if n != "units")
    lines = []
    for n in entries:
        cells = [middle(r, n) if middle(r, n) is not None else r["rounds"][0].get(n, "-") for r in results]
        lines.append(f"{n:28}" + "".join(f"{c:14.2f}" if isinstance(c, (int, float)) else f"{c:>14}" for c in cells))
    units = [by_unit(r) for r in results]
    most = lambda n: max(u.get(n, 0) for u in units) - (min(u.get(n, 0) for u in units) if len(units) > 1 else 0)
    if rows := sorted({n for u in units for n in u}, key=most, reverse=True)[:30]:
        lines += ["", "per mille of one processor, the median of the rounds:"] + [f"{n[:46]:46}" + "".join(f"{u.get(n, 0):12.2f}" for u in units) for n in rows]
    return "\n".join(lines)


def result_of(path: str) -> dict:
    r = json.loads(Path(path).read_text())
    if not isinstance(r, dict) or r.get("format") != FORMAT:
        raise Cannot(f"{path} is no result of this program")
    return r


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="do", required=True)
    w = sub.add_parser("watch")
    w.add_argument("--seconds", type=float, default=120)
    w.add_argument("--note", default="", help="which game and which settings: it stands in the result")
    w.add_argument("--out")
    b = sub.add_parser("beside")
    b.add_argument("--seconds", type=float, default=120)
    b.add_argument("--rounds", type=int, default=5)
    b.add_argument("--pace", type=float, default=0.0, help="at most one picture every so many seconds; 0, the default: as fast as the desktop asks")
    b.add_argument("--out")
    c = sub.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    a = p.parse_args(argv)
    try:
        if a.do == "compare":
            one, two = result_of(a.before), result_of(a.after)
            if one["kind"] != two["kind"]:
                raise Cannot("these are results of different kinds")
            print(f"{'':28}{'before':>14}{'after':>14}\n{side_by_side(one, two)}")
            return 0
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))                # so that the trace is switched off then too
        result = watch(a) if a.do == "watch" else beside(a)
        if a.out:
            Path(a.out).write_text(json.dumps(result, indent=1) + "\n")
        print(side_by_side(result))
        return 0
    except (Cannot, OSError, ValueError) as why:
        print(f"screenpace: {why}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
