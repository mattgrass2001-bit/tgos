#!/usr/bin/env python3
"""Do the pictures of a full-screen game reach the screen evenly, does KWin draw them a second time, and what else works on the PC meanwhile?

  sudo screenpace.py watch [--after 15] [--seconds 120] [--hz 240] [--note TEXT] [--out RESULT.json]    a real game on a graphics card of AMD's: only listens, for as long as it is told
  screenpace.py beside [--seconds 120] [--rounds 5] [--pace 0.0166] [--out RESULT.json]           a window that fills the screen (tgosbench/wlframes.py), and what works beside it
  screenpace.py compare BEFORE.json AFTER.json                                                two results of the same kind side by side

`watch` runs as root beside a game that somebody plays. It starts nothing, changes nothing in the game and draws nothing. It switches on trace events of the kernel and switches them off again:
drm_vblank_event_delivered comes for each flip, that is each time the screen took over what KWin gave it, with the number of the refresh; the scheduler's drm_sched_job_queue and drm_sched_job_done
say when KWin gave the card work and when that was done. A picture that KWin hands on as it is costs no work on the card. One that KWin draws again does.
A flip is not always a new picture of the game: a mouse pointer that moves, a message or a window behind the game bring flips of their own. So the game's own frame rate belongs into --note.
Whoever uses the trace already is left alone: then it ends with a message.
`beside` runs in the person's session, as the person. It says nothing about a graphics card, HDR or a variable refresh rate: the window's pictures come from the processor.
docs/game-performance-measurement.md, section 9. Standard library only. Exit codes: 0 measured, 1 could not measure (also when the kernel lost events), 2 wrong use.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

FORMAT = "tgos-screenpace/2"
CGROUP, TRACE = Path("/sys/fs/cgroup"), Path("/sys/kernel/tracing")
EVENTS = "drm/drm_vblank_event_delivered", "gpu_scheduler/drm_sched_job_queue", "gpu_scheduler/drm_sched_job_done"


class Cannot(RuntimeError):
    """It could not be measured, and why."""


def evenness(shown: list[tuple[float, int | None]], hz: float = 0) -> dict:
    """Of the flips, each with its moment in seconds and the number of the refresh it came with (None: not known): how even they are.

    A screen with a fixed rate shows a picture for whole refreshes only. A game with an even 200 pictures a second on a screen with 240 therefore has some that stay for one refresh and some for two: that is even,
    and with any even rate they differ by no more than one refresh from a picture to the next. So `uneven` counts the changes of more than that, and `stops` the pictures that stayed much longer than the ones around them:
    more than twice as long, and by more than one refresh. A screen with a variable rate has no such steps: there a step is one refresh at the highest rate (--hz), or, when that is not told, the shortest time seen."""
    gaps = [1000 * (b[0] - a[0]) for a, b in zip(shown, shown[1:])]
    if len(gaps) < 100:
        raise Cannot(f"only {len(shown)} pictures reached the screen in this time")
    steps = [0 if a[1] is None or b[1] is None else b[1] - a[1] for a, b in zip(shown, shown[1:])]
    ordered, result = sorted(gaps), {"pictures": len(shown), "per_second": round(1000 * len(gaps) / sum(gaps), 1)}
    step = sum(gaps) / sum(steps) if min(steps) > 0 else 0                   # one refresh in ms, if the rate is fixed
    if hz and abs(step * hz - 1000) > 50:                                    # each picture is one refresh, however long: the screen waits for the game
        step = 0
    if step and sum(abs(g - n * step) < step / 4 for g, n in zip(gaps, steps)) >= 0.95 * len(gaps):
        long = [n if abs(g - n * step) < step / 2 else g / step for g, n in zip(gaps, steps)]
        many = Counter(min(n, 9) for n in steps)
        result |= {"refresh_hz": round(1000 / step, 1), "refreshes_each": ", ".join(f"{n}{'+' if n == 9 else ''}: {100 * c / len(steps):.1f}%" for n, c in sorted(many.items()))}
    else:
        step = 1000 / hz if hz else max(at(ordered, 0.01), 0.001)
        long = [g / step for g in gaps]
        result["refresh_hz"] = "varies"
    uneven = sum(abs(b - a) > 1.5 for a, b in zip(long, long[1:]))
    stops = 0
    for n, now in enumerate(long):
        usual = statistics.median(long[max(0, n - 10):n] + long[n + 1:n + 11])
        stops += now > 2 * usual - 0.5 and now > usual + 1.5
    return result | {"median_ms": round(statistics.median(gaps), 2), "p95_ms": at(ordered, 0.95), "p99_ms": at(ordered, 0.99), "p999_ms": at(ordered, 0.999), "worst_ms": at(ordered, 1),
                     "stops": stops, "stops_in_1000": round(1000 * stops / len(gaps), 2), "uneven_in_1000": round(1000 * uneven / len(gaps), 2)}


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


def of_systemd(names: str) -> dict[str, tuple[str, int]]:
    """Of each service and scope with such a name, also one that has ended: which start of it this was, and the processor time of that start in ns. The groups above lose what ended between two looks."""
    found = {}
    for manager in [], ["--user"]:
        said = subprocess.run(["systemctl", *manager, "show", "--all", names, "-p", "Id,InvocationID,CPUUsageNSec"], capture_output=True, text=True)
        if said.returncode:
            raise Cannot(f"systemd does not say what its units used: {said.stderr.strip()}")
        for block in said.stdout.split("\n\n"):
            unit = dict(x.split("=", 1) for x in block.splitlines() if "=" in x)
            if unit.get("Id", "").endswith((".service", ".scope")) and unit.get("CPUUsageNSec", "").isdigit():
                found[unit["Id"]] = unit.get("InvocationID", ""), int(unit["CPUUsageNSec"])
    if not found:
        raise Cannot(f"systemd knows no service with a name like {names}")
    return found


def ours(before: dict[str, tuple[str, int]], after: dict[str, tuple[str, int]], seconds: float) -> dict[str, float]:
    """In per mille of one processor. Of a unit that started again meanwhile only the last start is known; it stands with a mark, because it may have used more."""
    shares = {}
    for unit, (start, ns) in after.items():
        then = before.get(unit, ("", 0))
        if used_ns := ns - (then[1] if then[0] == start else 0):
            shares[unit + ("" if then[0] in ("", start) else " (started again)")] = round(used_ns / seconds / 1e6, 2)
    return shares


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
            units, systemds, counts, begun = used(), of_systemd(a.units), counted(), time.monotonic()
            time.sleep(a.seconds)
            ended, later, units, systemds = time.monotonic(), counted(), (units, used()), (systemds, of_systemd(a.units))
            if window.wait(30):
                raise Cannot("the window ended with an error")
            shown, last = pictures(out)
            if last.get("fullscreen") != 1 or last.get("activated") != 1 or last.get("closed") != 0:
                raise Cannot("the window did not fill the screen until the end")
            rounds.append(evenness([(t, None) for t in shown if begun <= t <= ended], 1 / a.pace if a.pace else 0) | {"dropped": int(last["dropped"])} | {k: later[k] - counts[k] for k in counts}
                          | {"units": worked(*units, ended - begun), "asked": ours(*systemds, ended - begun)})
            print(json.dumps({k: v for k, v in rounds[-1].items() if k != "units"}), flush=True)
    return {"format": FORMAT, "kind": "beside", "seconds": a.seconds, "pace": a.pace, "rounds": rounds}


# --- watch: a real game ------------------------------------------------------------------------------------------------------------------------------------

def clients(proc: Path = Path("/proc")) -> dict[int, str]:
    """The program behind each client of a graphics card."""
    found: dict[int, str] = {}
    for folder in proc.glob("[0-9]*/fdinfo"):
        try:
            name = (folder.parent / "comm").read_text().strip()
            files = list(folder.iterdir())
        except OSError:
            continue
        for file in files:
            try:
                client = re.search(r"^drm-client-id:\s*(\d+)", file.read_text(), re.M)
            except OSError:
                continue
            if client:
                found[int(client[1])] = name
    return found


LINE = re.compile(r"^.*?\s\[\d+\]\s+(?:\S+\s+)?(\d+\.\d+): (\w+): (.*)$")
FLIP, JOB, DONE = re.compile(r"file=(\S+), crtc=(\d+), seq=(\d+)"), re.compile(r"dev=(\S+), fence=(\d+:\d+), ring=(\S+),.*client_id:(\d+)"), re.compile(r"fence=(\d+:\d+)")
ONE_DRAWING = 0.001            # KWin gives the card its work for a picture in pieces, one right after the other; the next picture comes 2 ms later at the earliest (500 Hz)


def read(lines, kwin: set[int]) -> dict:
    """The trace: the flips of each screen; of each piece of KWin's drawing the card, when it was handed over and when it was done; how much work each client gave to a card; the events that the kernel had no room for."""
    screens, waiting, work, given, lost = {}, {}, [], Counter(), 0
    for line in lines:
        if m := re.search(r"\[LOST (\d+) EVENTS\]", line):
            lost += int(m[1])
            continue
        if not (m := LINE.match(line)):
            continue
        t, event, rest = float(m[1]), m[2], m[3]
        if event == "drm_vblank_event_delivered" and (m := FLIP.search(rest)):
            screens.setdefault((m[1], int(m[2])), []).append((t, int(m[3])))
        elif event == "drm_sched_job_queue" and (m := JOB.search(rest)):
            given[int(m[4])] += 1
            if int(m[4]) in kwin and m[3].startswith("gfx"):
                waiting[m[2]] = m[1], t
        elif event == "drm_sched_job_done" and (m := DONE.search(rest)) and m[1] in waiting:
            work.append((*waiting.pop(m[1]), t))
    return {"screens": screens, "work": work, "given": given, "lost": lost}


def drawings(work: list[tuple[str, float, float]]) -> list[tuple[float, float]]:
    """KWin's pieces of work, put together to pictures: when the first piece was handed to the card, and when the last one was done."""
    found: list[list[float]] = []
    last = float("-inf")
    for _, given, done in sorted(work, key=lambda x: x[1]):
        if given - last > ONE_DRAWING:
            found.append([given, done])
        else:
            found[-1][1] = max(found[-1][1], done)
        last = given
    return [(a, b) for a, b in found]


def judged(found: dict, hz: float = 0) -> dict:
    """The screen with the most flips, and KWin's part in them."""
    if not found["screens"]:
        raise Cannot("no picture reached a screen in this time")
    shown = sorted(max(found["screens"].values(), key=len))
    result = evenness(shown, hz)
    screens = sum(len(x) > 0.02 * len(shown) for x in found["screens"].values())
    drawn, cards = drawings(found["work"]), len({card for card, _, _ in found["work"]})
    a_second, share = len(drawn) / (shown[-1][0] - shown[0][0]), len(drawn) / len(shown)
    if found["lost"]:
        says = "cannot tell: events were lost"
    elif screens > 1:
        says = f"cannot tell: {screens} screens changed"
    elif cards > 1:
        says = f"cannot tell: KWin worked on {cards} cards"
    elif a_second < 2:
        says = "no"                                                          # now and then something small, such as a clock
    elif share > 1.1:
        says = "cannot tell: KWin draws more often than the screen changes"  # a recording or a shared screen
    else:
        says = "yes" if share >= 0.9 else "partly"
    result |= {"drawn_by_kwin": says, "kwin_draws_per_second": round(a_second, 1), "lost_events": found["lost"]}
    if len(drawn) >= 10:
        took = sorted(1000 * (b - a) for a, b in drawn)
        result |= {"kwin_median_ms": round(statistics.median(took), 2), "kwin_p99_ms": at(took, 0.99), "kwin_worst_ms": at(took, 1)}
    return result


class Listening:
    """The kernel's trace with these events, and then everything as it was."""

    def __init__(self, trace: Path = TRACE):
        self.trace, self.clock, self.stopped = trace, None, False

    def __enter__(self):
        t = self.trace
        if missing := [e for e in EVENTS if not (t / "events" / e / "enable").exists()]:
            raise Cannot(f"the kernel has no {', '.join(missing)}")
        if (t / "current_tracer").read_text().strip() != "nop" or (t / "set_event").read_text().strip():
            raise Cannot("something else uses the kernel's trace")
        if (t / "tracing_on").read_text().strip() != "1":
            raise Cannot("somebody switched the kernel's trace off")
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
        """It looks twenty times a second and does not wait for the events: that would wake it with each of them, thousands of times a second, beside the game."""
        end, rest = time.monotonic() + seconds, b""
        pipe = os.open(self.trace / "trace_pipe", os.O_RDONLY | os.O_NONBLOCK)
        try:
            while time.monotonic() < end and not self.stopped:
                time.sleep(0.05)
                while True:
                    try:
                        got = os.read(pipe, 1 << 18)
                    except BlockingIOError:
                        break
                    if not got:
                        break
                    *whole, rest = (rest + got).split(b"\n")
                    yield from (x.decode(errors="replace") for x in whole)
        finally:
            os.close(pipe)


def watch(a) -> dict:
    if os.geteuid():
        raise Cannot("the kernel's trace needs root (sudo)")
    kwin = {n for n, name in clients().items() if name.startswith("kwin_wayland")}
    if not kwin:
        raise Cannot("no KWin with a graphics card")
    print(f"screenpace: the recording begins in {a.after:g} seconds and lasts {a.seconds:g}: go to the game", file=sys.stderr, flush=True)
    time.sleep(a.after)
    with Listening() as trace:
        signal.signal(signal.SIGINT, lambda *_: setattr(trace, "stopped", True))    # Ctrl+C: enough recorded
        found = read(trace.lines(a.seconds), kwin)
    names, who = clients(), Counter()
    for client, pieces in found["given"].items():
        who[names.get(client, "a program that has ended")] += pieces
    result = judged(found, a.hz) | {"work_for_the_card": ", ".join(f"{name} {pieces}" for name, pieces in who.most_common(5))}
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
    entries = dict.fromkeys(n for r in results for x in r["rounds"] for n in x if n not in ("units", "asked"))
    lines = []
    for n in entries:
        cells = [middle(r, n) if middle(r, n) is not None else r["rounds"][0].get(n, "-") for r in results]
        if any(len(c) > 13 for c in cells if isinstance(c, str)):
            lines += [f"{n:28}" + "".join(f"\n    {c}" for c in cells)]
        else:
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
    w.add_argument("--after", type=float, default=15, help="begin so many seconds later: time to go to the game")
    w.add_argument("--hz", type=float, default=0, help="the screen's highest rate; needed only with a variable refresh rate")
    w.add_argument("--note", default="", help="which game, its Proton, its own frame rate, HDR, adaptive sync: it stands in the result")
    w.add_argument("--out")
    b = sub.add_parser("beside")
    b.add_argument("--seconds", type=float, default=120)
    b.add_argument("--rounds", type=int, default=5)
    b.add_argument("--pace", type=float, default=0.0, help="at most one picture every so many seconds; 0, the default: as fast as the desktop asks")
    b.add_argument("--units", default="*tgos*", help="ask systemd for the processor time of the services with such names, also of those that end meanwhile")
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
        for ends in signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT:           # so that the trace is switched off then too, also when the terminal is closed
            signal.signal(ends, lambda *_: sys.exit(1))
        result = watch(a) if a.do == "watch" else beside(a)
        if a.out:
            Path(a.out).write_text(json.dumps(result, indent=1) + "\n")
        print(side_by_side(result))
        return 1 if any(r.get("lost_events") for r in result["rounds"]) else 0
    except KeyboardInterrupt:
        print("screenpace: stopped before there was a result", file=sys.stderr)
        return 1
    except (Cannot, OSError, ValueError) as why:
        print(f"screenpace: {why}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
