#!/usr/bin/env python3
"""What a kernel trace of trace.sh says about KWin's commits: which ones the kernel refused, where, and after which moves of its pictures (KI-82).

    python3 analyze.py trace.txt.xz [--json summary.json] [--bo-size 33423360] [--gemwatch FILE] [--turns DIR]

--turns DIR is the folder of a run of bench/vramgentle.py: the trace is then also cut into its turns, by the begin and end that each turn's result.json gives on
CLOCK_MONOTONIC (trace.sh records with the clock "mono", which is the same). --gemwatch FILE is what gemwatch.py wrote beside the trace: where the compositor's buffers
lay, several times a second. With it, every check that the driver refused (-22) is set beside the sample before it and the sample after it. See `turns` below for
what that can tell and what it cannot.

It prints a summary as JSON and then as a short table; with --json the JSON goes into that file and only the table is printed. It reads the file `trace` of a tracing
instance as text, plain or packed with xz or gzip, in the three forms that trace.sh can leave:

- function_graph with the option funcgraph-retval: every call with its return value. This is the form that answers the questions.
- function_graph without it: a call has no result. Then the result of the driver's check is taken from the event amdgpu_dm_atomic_check_finish inside the call, and a
  call that contains drm_atomic_helper_prepare_planes was a commit that had passed the check; more cannot be said.
- the tracer "function": calls can only be counted, and the results of the checks come from the events alone.

The form of the lines is that of Linux 7.3.6, kernel/trace/trace_functions_graph.c and trace_output.c:

    TIME |  CPU)  TASK-PID  |  DURATION |  function() {                    a call that contains other recorded calls or events, or was interrupted by another task
    TIME |  CPU)  TASK-PID  |  DURATION |  function(); /* ret=-22 */       a call without them ("leaf"); the comment only with funcgraph-retval
    TIME |  CPU)  TASK-PID  |  DURATION |  } /* function ret=0x0 */        its end; without funcgraph-retval only "}", or "} /* function */" with funcgraph-tail
    TIME |  CPU)  TASK-PID  |           |  /* event: text */               a tracepoint

With the option funcgraph-args a call has its arguments between the brackets: "amdgpu_bo_pin [amdgpu](bo=0xffff888123456000, domain=0x4) {". They are not used here.
A return value is looked for behind the brackets only, so an argument that is named "ret" is not taken for one.

A function of a module is written "name [module]". The task's name is cut to 7 characters there. A return value that is a negative error number is written in decimal
("ret=-22"), every other one in hexadecimal ("ret=0x0"); with funcgraph-retval-hex all are hexadecimal, and "ret=0xffffffea" is then read as -22. Lines of several CPUs and
tasks are mixed, and a task can enter a call on one CPU and leave it on another, so the open calls are kept per task. The memory types are those of
include/drm/ttm/ttm_placement.h: 0 system memory (TTM_PL_SYSTEM), 1 GTT (TTM_PL_TT), 2 the card's own memory (TTM_PL_VRAM); -1 is none.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import gzip
import json
import lzma
import re
import sys
from pathlib import Path

SCANOUT = 33423360                      # bytes of one of KWin's pictures on the development PC: 3840 x 2176 x 4
IOCTL, CHECK, PREPARE, PREPARE_FB, EVICT = "drm_mode_atomic_ioctl", "amdgpu_dm_atomic_check", "drm_atomic_helper_prepare_planes", "amdgpu_dm_plane_helper_prepare_fb", "ttm_bo_evict"
VRAM = 2
EINVAL = -22
PLACES = {-1: "none", 0: "system", 1: "gtt", 2: "vram"}

GRAPH = re.compile(r"^\s*(\d+\.\d+) \|\s+(\d+)\)\s+(.*?)-(\d+)\s+\|\s(.*)$")                     # time, CPU, task, pid, the rest
PLAIN = re.compile(r"^\s*(.+)-(\d+)\s+(?:\(\s*[-\d]+\)\s+)?\[(\d+)\]\s+(?:\S+\s+)?(\d+\.\d+): (.*)$")  # task, pid, CPU, time, the rest
SWITCH = re.compile(r"^\s*\d+\)\s.*=>")                                                          # "3)  kwin_wa-1234  =>   DP-5-1240" between two rows of dashes
LOST = re.compile(r"^CPU:(\d+) \[LOST (?:(\d+) )?EVENTS\]")
NAME = re.compile(r"^([A-Za-z_][\w.]*)")
EXIT = re.compile(r"^\}(?: /\* ([A-Za-z_][\w.]*)?)?")
EVENT = re.compile(r"^(?:/\* )?(\w+): (.*?)(?: \*/)?$")
RET = re.compile(r"\bret=(0x[0-9a-fA-F]+|-?\d+)")
ARGUMENTS = re.compile(r"\(.*\)")                                                                 # from the first bracket to the last: a call's arguments, whatever they hold
DURATION = re.compile(r"([\d.]+) us")
MOVE = re.compile(r"bo=(\S+), from=(-?\d+), to=(-?\d+), size=(\d+)")
FINISH = re.compile(r"res=(-?\d+)")


def decode(text: str) -> int:
    """A return value as the kernel printed it. Hexadecimal values that are an error number as a 32-bit or 64-bit integer become that negative number, as the kernel
    itself does for its decimal form (print_graph_retval)."""
    if not text.startswith("0x"):
        return int(text)
    v = int(text, 16)
    signed = v - (1 << 64) if v >> 63 else v - (1 << 32) if v >> 32 == 0 and v & 1 << 31 else v
    return signed if -4095 <= signed < 0 else v


def open_text(path: Path):
    with open(path, "rb") as f:
        magic = f.read(6)
    if magic.startswith(b"\xfd7zXZ"):
        return lzma.open(path, "rt", errors="replace")
    if magic.startswith(b"\x1f\x8b"):
        return gzip.open(path, "rt", errors="replace")
    return open(path, errors="replace")


def spread(values: list[float]) -> dict | None:
    """min, median, the 99th hundredth (nearest rank) and max."""
    if not values:
        return None
    v = sorted(values)
    return {"n": len(v), "min": v[0], "median": v[(len(v) - 1) // 2] if len(v) % 2 else round((v[len(v) // 2 - 1] + v[len(v) // 2]) / 2, 6),
            "p99": v[max(0, -(-99 * len(v) // 100) - 1)], "max": v[-1]}


class Trace:
    def __init__(self, bo_size: int = SCANOUT):
        self.bo_size = bo_size
        self.tracer, self.retval, self.lines, self.unread, self.first, self.last = None, False, 0, 0, None, None
        self.names: dict[int, str] = {}                                      # pid -> the task's name, the last one that was not "<...>"
        self.open: dict[int, list[dict]] = collections.defaultdict(list)     # pid -> its calls that have not ended, outermost first
        self.cpu_of: dict[int, int] = {}
        self.lost: collections.Counter = collections.Counter()
        self.cut = self.ends_without_begin = 0                               # calls whose end is not in the trace; ends whose begin is not
        self.calls: collections.Counter = collections.Counter()              # function -> calls, in any form of trace
        self.by_function: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)      # function -> (under the ioctl?, result) -> calls
        self.ioctls: list[dict] = []
        self.checks: collections.Counter = collections.Counter()             # (task, result) -> calls
        self.prepares: list[dict] = []
        self.moves: list[dict] = []
        self.other_sizes = 0
        self.where: dict[str, int] = {}                                      # picture-sized buffer -> the memory type it was last moved to
        self.finishes: collections.Counter = collections.Counter()           # (task, result) -> events
        self.finished: list[tuple[float, int]] = []                          # (time, result) of every amdgpu_dm_atomic_check_finish, for the turns
        self.others: list[tuple[float, int, int, int]] = []                  # (time, from, to, bytes) of the moves of buffers of other sizes, for the turns
        self.refused_at: list[float] = []                                    # times of checks that ended with -22, from the events (for a trace without calls)
        self.plain_ioctl: dict[int, dict] = {}                               # tracer "function": pid -> its last ioctl, which the lines that follow complete

    # -------------------------------------------------------------------------------------------- reading
    def read(self, lines) -> "Trace":
        for line in lines:
            line = line.rstrip("\n")
            self.lines += 1
            if not line.strip() or line.lstrip().startswith("---") or SWITCH.match(line):
                continue
            if line.startswith("#"):
                if line.startswith("# tracer:"):
                    self.tracer = line.split(":", 1)[1].strip()
                continue
            if m := LOST.match(line):
                self.lose(int(m[1]), int(m[2] or 0))
            elif m := GRAPH.match(line):
                duration, bar, text = m[5].partition("|")
                if not bar:
                    duration, text = "", m[5]
                self.graph(float(m[1]), int(m[2]), self.task(int(m[4]), m[3]), duration, text.strip())
            elif m := PLAIN.match(line):
                self.plain(float(m[4]), int(m[3]), self.task(int(m[2]), m[1]), m[5].strip())
            else:
                self.unread += 1
        for stack in self.open.values():
            self.cut += len(stack)
        self.open.clear()
        return self

    def task(self, pid: int, name: str) -> int:
        name = name.strip()
        if name != "<...>" or pid not in self.names:
            self.names[pid] = name
        return pid

    def seen(self, t: float, cpu: int, pid: int) -> None:
        self.first = t if self.first is None else min(self.first, t)
        self.last = t if self.last is None else max(self.last, t)
        self.cpu_of[pid] = cpu

    def lose(self, cpu: int, events: int) -> None:
        """The buffer of this CPU was full and its oldest part is gone. Calls of the tasks last seen there may have lost their end."""
        self.lost[cpu] += events or 1
        for pid, at in self.cpu_of.items():
            if at == cpu and self.open.get(pid):
                self.cut += len(self.open[pid])
                self.open[pid] = []

    def graph(self, t: float, cpu: int, pid: int, duration: str, text: str) -> None:
        self.seen(t, cpu, pid)
        took = float(m[1]) if (m := DURATION.search(duration)) else None
        call = not text.startswith(("/*", "}"))
        ret = decode(m[1]) if (m := RET.search(ARGUMENTS.sub("()", text, count=1) if call else text)) else None
        self.retval |= ret is not None
        stack = self.open[pid]
        if "==========" in text:                                             # the begin or end of an interrupt
            return
        if text.startswith("/*"):
            if m := EVENT.match(text):
                self.event(t, pid, m[1], m[2])
        elif text.startswith("}"):
            name = EXIT.match(text)[1]
            if name and not any(c["function"] == name for c in stack):
                self.ends_without_begin += 1
                return
            if not stack:
                self.ends_without_begin += 1
                return
            while name and stack[-1]["function"] != name:                    # the ends of the calls inside it are not in the trace
                stack.pop()
                self.cut += 1
            self.end(stack.pop(), stack, t, took, ret)
        elif (m := NAME.match(text)) and ("(" in text):
            call = {"function": m[1], "pid": pid, "t": t, "below": collections.Counter(), "check": None, "off_card": self.off_card()}
            text = ARGUMENTS.sub("()", text, count=1)                        # with funcgraph-args the brackets hold the arguments, and those may hold anything
            if text.rstrip().endswith("{") or " { /*" in text:
                stack.append(call)
            else:                                                            # a leaf: begin and end in one line
                self.end(call, stack, t + (took or 0) / 1e6, took, ret)
        else:
            self.unread += 1

    def plain(self, t: float, cpu: int, pid: int, text: str) -> None:
        self.seen(t, cpu, pid)
        if m := EVENT.match(text):
            self.event(t, pid, m[1], m[2])
        elif m := NAME.match(text):                                          # "function <-caller": a call began; nothing says when or how it ended
            self.calls[m[1]] += 1
            if m[1] == IOCTL:
                self.plain_ioctl[pid] = {"t": t, "end": None, "task": self.names[pid], "checked": False, "prepared": False, "ret": None, "check": None, "off_card": self.off_card()}
                self.ioctls.append(self.plain_ioctl[pid])
            elif pid in self.plain_ioctl and m[1] in (CHECK, PREPARE):
                self.plain_ioctl[pid]["checked" if m[1] == CHECK else "prepared"] = True
        else:
            self.unread += 1

    def off_card(self) -> int:
        return sum(place != VRAM for place in self.where.values())

    def event(self, t: float, pid: int, name: str, text: str) -> None:
        if name == "amdgpu_bo_move" and (m := MOVE.search(text)):
            if self.bo_size and int(m[4]) != self.bo_size:
                self.other_sizes += 1
                self.others.append((t, int(m[2]), int(m[3]), int(m[4])))
                return
            old, new = int(m[2]), int(m[3])
            inside = None if pid in self.plain_ioctl or self.tracer == "function" else any(c["function"] == PREPARE_FB for c in self.open[pid])       # not known without the calls' ends
            self.moves.append({"t": t, "task": self.names[pid], "from": old, "to": new, "in_prepare_fb": inside, "size": int(m[4])})
            if new < 0:
                self.where.pop(m[1], None)
            else:
                self.where[m[1]] = new
        elif name == "amdgpu_dm_atomic_check_finish" and (m := FINISH.search(text)):
            res = int(m[1])
            self.finishes[(self.names[pid], res)] += 1
            self.finished.append((t, res))
            if res == EINVAL:
                self.refused_at.append(t)
            for c in self.open[pid]:
                if c["function"] in (IOCTL, CHECK):
                    c["check"] = res
            if pid in self.plain_ioctl and self.plain_ioctl[pid]["check"] is None:
                self.plain_ioctl[pid]["check"] = res

    def end(self, call: dict, stack: list[dict], t: float, took: float | None, ret: int | None) -> None:
        f, task = call["function"], self.names[call["pid"]]
        took = round((t - call["t"]) * 1e6, 3) if took is None else took
        self.calls[f] += 1
        for outer in stack:
            outer["below"][f] += 1
        under = any(c["function"] == IOCTL for c in stack)
        result = ret if ret is not None else call["check"] if f == CHECK else None
        self.by_function[f][(under, result)] += 1
        if f == IOCTL:
            self.ioctls.append({"t": call["t"], "end": t, "task": task, "checked": call["below"][CHECK] > 0, "prepared": call["below"][PREPARE] > 0, "ret": ret, "check": call["check"],
                                "off_card": call["off_card"]})
        elif f == CHECK:
            self.checks[(task, result)] += 1
        elif f == PREPARE_FB:
            self.prepares.append({"t": call["t"], "task": task, "ret": ret, "us": took, "evictions": call["below"][EVICT]})

    # -------------------------------------------------------------------------------------------- the summary
    def summary(self) -> dict:
        graph = self.tracer == "function_graph" or (self.tracer is None and bool(self.by_function))
        for i in self.ioctls:                                                # what a commit ended with: its return value, or what can be derived without one
            i["result"] = str(i["ret"]) if i["ret"] is not None else f"check {i['check']}" if i["check"] else "passed the check" if i["prepared"] else "not known"
            i["driver_check"] = "not called" if not i["checked"] else "called" if i["check"] is None else str(i["check"])
            i["refused"] = i["ret"] == EINVAL or i["ret"] is None and i["check"] == EINVAL
        ioctls = collections.Counter((i["task"], i["driver_check"], i["prepared"], i["result"]) for i in self.ioctls)
        refused = sorted(i["t"] for i in self.ioctls if i["refused"]) if self.ioctls else sorted(self.refused_at)
        off = [m for m in self.moves if m["from"] == VRAM and m["to"] in (0, 1)]
        waits, never = [], 0
        for m in off:
            at = bisect.bisect_left(refused, m["t"])
            if at < len(refused):
                waits.append(round(refused[at] - m["t"], 6))
            else:
                never += 1
        off_times = [m["t"] for m in off]
        since = [round(t - off_times[bisect.bisect_right(off_times, t) - 1], 6) for t in refused if bisect.bisect_right(off_times, t)]
        evictions = collections.Counter(p["evictions"] for p in self.prepares)
        worst = max(self.prepares, key=lambda p: p["evictions"], default=None)
        return {
            "tracer": self.tracer, "form": "function_graph" if graph else "function" if self.calls else "events only", "return_values": self.retval,
            "lines": self.lines, "lines_not_understood": self.unread, "first_s": self.first, "last_s": self.last,
            "lost_events": {str(cpu): n for cpu, n in sorted(self.lost.items())}, "calls_without_end": self.cut, "ends_without_begin": self.ends_without_begin,
            "tasks": {name: sorted(pid for pid, n in self.names.items() if n == name) for name in sorted(set(self.names.values()))},
            "atomic_ioctl": {"calls": len(self.ioctls),
                             "by_task_and_result": [{"task": task, "driver_check": check, "prepare_planes": prepared, "result": result, "calls": n}
                                                    for (task, check, prepared, result), n in sorted(ioctls.items(), key=str)],
                             "by_result": dict(sorted(collections.Counter(i["result"] for i in self.ioctls).items())),
                             "refused_with_a_picture_off_the_card": sum(i["off_card"] > 0 for i in self.ioctls if i["refused"]),
                             "others_with_a_picture_off_the_card": sum(i["off_card"] > 0 for i in self.ioctls if not i["refused"])},
            "atomic_check": {"calls": self.calls[CHECK], "by_task_and_result": [{"task": task, "result": "not known" if result is None else str(result), "calls": n}
                                                                              for (task, result), n in sorted(self.checks.items(), key=str)]},
            "prepare_fb": {"calls": self.calls[PREPARE_FB], "by_result": dict(sorted(collections.Counter("not known" if p["ret"] is None else str(p["ret"]) for p in self.prepares).items())),
                           "duration_us": spread([p["us"] for p in self.prepares if p["us"] is not None]),
                           "evictions_below_one_call": {str(k): n for k, n in sorted(evictions.items())},
                           "most_evictions": {"evictions": worst["evictions"], "at_s": worst["t"], "result": worst["ret"], "duration_us": worst["us"], "task": worst["task"]} if worst else None},
            "functions": {f: {"calls": self.calls[f], "below_atomic_ioctl": sum(n for (under, _), n in self.by_function[f].items() if under) if graph else None,
                              "by_result": _by_result(self.by_function[f])} for f in sorted(self.calls)},
            "bo_move": {"size": self.bo_size, "events": len(self.moves), "events_of_other_sizes": self.other_sizes,
                        "by_placement": _count(f"{PLACES.get(m['from'], m['from'])} -> {PLACES.get(m['to'], m['to'])}" for m in self.moves),
                        "by_task_and_placement": [{"task": task, "placement": place, "events": n, "inside_prepare_fb": inside}
                                                  for (task, place, inside), n in sorted(collections.Counter(
                                                      (m["task"], f"{PLACES.get(m['from'], m['from'])} -> {PLACES.get(m['to'], m['to'])}", m["in_prepare_fb"]) for m in self.moves).items(), key=str)],
                        "off_the_card": len(off), "seconds_to_the_next_refused_commit": spread(waits), "off_the_card_without_a_later_refused_commit": never},
            "refused_commits": {"count": len(refused), "after_a_move_off_the_card": len(since), "seconds_since_the_last_move_off_the_card": spread(since)},
            "check_finish": {"events": sum(self.finishes.values()), "by_result": _count(str(res) for (_, res), n in self.finishes.items() for _ in range(n)),
                             "by_task_and_result": [{"task": task, "result": str(res), "events": n} for (task, res), n in sorted(self.finishes.items(), key=str)]},
        }


def _count(items) -> dict:
    return dict(sorted(collections.Counter(items).items()))


# ------------------------------------------------------------------------------------------------ the turns of the gentle test, and gemwatch.py's samples
ON_CARD, OFF_CARD = ("VRAM", "VRAM VISIBLE"), ("GTT", "CPU", "NONE")         # amdgpu_gem_info's words; what the driver's check compares is the memory type, and NONE counts as 0 there
CANNOT_TELL = ("The trace does not show WHICH buffer a commit flipped to: the check's event names the commit's state and its result only. gemwatch.py looks every quarter of a "
               "second, so the sample before a check is up to that old, and a buffer can move between the sample and the check. What is set side by side here is "
               "\"the driver refused\" and \"where the compositor's picture-sized buffers lay shortly before and after\"; that fits the claim or does not, and proves no cause.")


def read_gemwatch(path: Path, bo_size: int) -> list[tuple[float, dict]]:
    """The samples of gemwatch.py as (time, {handle: (placement, pin count)}), for the buffers of bo_size bytes only. A sample ends with its "sample" line, so one
    that was cut off in the middle is left out."""
    samples, now = [], {}
    with open_text(path) as f:
        for line in f:
            part = line.rstrip("\n").split(",", 5)
            if line.startswith("#") or len(part) < 5:
                continue
            try:
                t, size, pin = float(part[0]), int(part[2]), int(part[4])
            except ValueError:
                continue
            if part[1] == "sample":
                samples.append((t, now))
                now = {}
            elif part[1] != "smaller" and size == bo_size:
                now[part[1]] = (part[3], pin)
    return samples


def read_turns(folder: Path) -> tuple[list[dict], list[str]]:
    """The turns of a run of vramgentle.py that say when they began and ended, and what is wrong with the others."""
    out, notes = [], []
    for d in sorted(x for x in folder.iterdir() if x.is_dir()):
        try:
            r = json.loads((d / "result.json").read_text())
            span = r["times"]["turn"]
            begin, end = float(span["begin_monotonic"]), float(span["end_monotonic"])
        except FileNotFoundError:
            notes.append(f"{d.name} has no result.json: the turn was cut off")
            continue
        except (OSError, ValueError, KeyError, TypeError):
            notes.append(f"{d.name}: its result.json does not give times.turn.begin_monotonic and end_monotonic")
            continue
        sign = r.get("first_sign") if isinstance(r.get("first_sign"), dict) else None
        out.append({"turn": d.name, "mode": r.get("mode"), "arm": r.get("arm"), "begin_s": begin, "end_s": end, "alarm": r.get("alarm"),
                    "first_sign": {"kind": sign.get("kind"), "at_s": sign.get("monotonic"), "asked_mib": sign.get("asked_mib")} if sign else None,
                    "counted_in_the_journal": {k: (r.get("counts") or {}).get(k) for k in ("commit_invalid", "commit_nomem", "pin_failed")}})
    return out, notes


def _places(buffers: list[tuple[str, int]]) -> str:
    return ", ".join(f"{n} {place}" for place, n in sorted(collections.Counter(place for place, _ in buffers).items())) or "none"


def _joined(times: list[float], samples: list[tuple[float, dict]], first: int, last: int) -> dict:
    """Checks at these times, each beside the sample before it and the sample after it. `first` and `last` are the turn's first sample and the one behind its last."""
    at = [t for t, _ in samples]
    start = samples[first][1] if first < last else {}
    shown: set = set()                                                       # the buffers seen pinned in this turn so far: they were on the screen
    seen_at = []
    for i in range(first, last):
        shown |= {h for h, (_, pin) in samples[i][1].items() if pin}
        seen_at.append(set(shown))
    out = {"checks": len(times), "with_a_sample_before": 0, "off_the_card_before": 0, "none_off_the_card_before": 0, "shown_in_this_turn_and_off_the_card_before": 0,
           "on_the_card_at_the_turns_first_sample_and_off_it_before": 0, "samples_before": collections.Counter(), "samples_after": collections.Counter()}

    def words(i: int) -> str:
        was_shown = seen_at[i - first] if first <= i < last else set()
        b = samples[i][1]
        return (f"pinned {_places([v for v in b.values() if v[1]])}; shown earlier in this turn: {_places([v for h, v in b.items() if not v[1] and h in was_shown])}; "
                f"others: {_places([v for h, v in b.items() if not v[1] and h not in was_shown])}")

    for t in times:
        i = bisect.bisect_right(at, t) - 1
        if i + 1 < len(samples):
            out["samples_after"][words(i + 1)] += 1
        if i < 0:
            continue
        b = samples[i][1]
        off = {h for h, (place, _) in b.items() if place in OFF_CARD}
        was_shown = seen_at[i - first] if first <= i < last else set()
        out["with_a_sample_before"] += 1
        out["off_the_card_before" if off else "none_off_the_card_before"] += 1
        out["shown_in_this_turn_and_off_the_card_before"] += bool(off & was_shown)
        out["on_the_card_at_the_turns_first_sample_and_off_it_before"] += any(start.get(h, ("",))[0] in ON_CARD for h in off)
        out["samples_before"][words(i)] += 1
    for key in ("samples_before", "samples_after"):
        out[key] = [{"sample": text, "checks": n} for text, n in out[key].most_common()]
    return out


def turns(trace: Trace, windows: list[dict], samples: list[tuple[float, dict]] | None, size: int) -> list[dict]:
    """What the trace holds inside each window, and, with gemwatch.py's samples, where the compositor's picture-sized buffers lay around each check of the window.
    `size` is the bytes of a picture; the trace may have counted the moves of that size only, or of every size."""
    name = lambda m: f"{PLACES.get(m['from'], m['from'])} -> {PLACES.get(m['to'], m['to'])}"          # noqa: E731
    at = [t for t, _ in samples] if samples is not None else []
    out = []
    for w in windows:
        inside = lambda t: w["begin_s"] <= t <= w["end_s"]                    # noqa: E731
        checks = [(t, res) for t, res in trace.finished if inside(t)]
        moves = [m for m in trace.moves if inside(m["t"]) and m["size"] == size]
        off = [m["t"] for m in moves if m["from"] == VRAM and m["to"] in (0, 1)]
        refused = [t for t, res in checks if res == EINVAL]
        other = [x for x in trace.others if inside(x[0])] + [(m["t"], m["from"], m["to"], m["size"]) for m in trace.moves if inside(m["t"]) and m["size"] != size]
        results = collections.Counter(str(res) for _, res in checks)
        t = {**w, "check_finish": {"-22": results.pop("-22", 0), "-12": results.pop("-12", 0), **dict(sorted(results.items()))},
             "atomic_ioctl": _count(i["result"] for i in trace.ioctls if inside(i["t"])),
             "picture_moves": {"off_the_card": len(off), "back_to_the_card": sum(m["to"] == VRAM and m["from"] in (0, 1) for m in moves),
                               "by_task_and_placement": [{"task": task, "placement": place, "events": n} for (task, place), n in sorted(collections.Counter((m["task"], name(m)) for m in moves).items())]},
             "moves_of_other_sizes": {"events": len(other), "off_the_card": sum(old == VRAM and new in (0, 1) for _, old, new, _ in other),
                                      "bytes_off_the_card": sum(size for _, old, new, size in other if old == VRAM and new in (0, 1))},
             "first_move_off_the_card_s": off[0] if off else None, "first_refused_check_s": refused[0] if refused else None,
             "seconds_from_the_first_move_off_the_card_to_the_first_refused_check": round(refused[0] - off[0], 6) if off and refused else None,
             "gemwatch": None}
        if samples is not None:
            first, last = bisect.bisect_left(at, w["begin_s"]), bisect.bisect_right(at, w["end_s"])
            pinned = set()
            for _, b in samples[first:last]:
                pinned |= {h for h, (_, pin) in b.items() if pin}
            t["gemwatch"] = {"samples": last - first, "picture_sized_at_the_first_sample": _count(place for place, _ in samples[first][1].values()) if first < last else {},
                             "seen_pinned": len(pinned), "refused": _joined(refused, samples, first, last), "passed": _joined([x for x, res in checks if res == 0], samples, first, last)}
        out.append(t)
    return out


def turns_table(rows: list[dict], notes: list[str], bo_size: int) -> str:
    L = ["", "======== per turn (each turn's begin and end are its result.json's, on CLOCK_MONOTONIC, the clock of the trace)"]
    for r in rows:
        sign = r.get("first_sign")
        head = f"{r['turn']}: {r['begin_s']:.3f} to {r['end_s']:.3f} s"
        if "mode" in r:
            head += f"; first sign: {sign['kind'] + ' at ' + str(sign['at_s']) + ' s' if sign else 'none'}; alarm: {r.get('alarm') or 'none'}"
        c, p, o = r["check_finish"], r["picture_moves"], r["moves_of_other_sizes"]
        rest = ", ".join(f"{k}: {v}" for k, v in c.items() if k not in ("-22", "-12"))
        L += ["", head, f"  checks of the driver (amdgpu_dm_atomic_check_finish): {c['-22']} ended with -22 (EINVAL), {c['-12']} with -12 (ENOMEM)" + (f"; {rest}" if rest else ""),
              f"  commits (drm_mode_atomic_ioctl) by result: {r['atomic_ioctl'] or 'none in the trace'}",
              f"  moves of picture-sized buffers ({bo_size} bytes): {p['off_the_card']} off the card, {p['back_to_the_card']} back to it"]
        L += [f"    {x['task']}: {x['placement']}, {x['events']}" for x in p["by_task_and_placement"]]
        L.append(f"  moves of buffers of other sizes: {o['events']}; off the card: {o['off_the_card']} ({o['bytes_off_the_card'] >> 20} MiB)")
        if r["first_move_off_the_card_s"] is None or r["first_refused_check_s"] is None:
            L.append(f"  first move of a picture-sized buffer off the card: {r['first_move_off_the_card_s'] or 'none'}; first refused check: {r['first_refused_check_s'] or 'none'}")
        else:
            L.append(f"  first move of a picture-sized buffer off the card at {r['first_move_off_the_card_s']:.6f} s, first refused check at {r['first_refused_check_s']:.6f} s: "
                     f"{r['seconds_from_the_first_move_off_the_card_to_the_first_refused_check']} s between them")
        g = r["gemwatch"]
        if g is None:
            continue
        L.append(f"  the compositor's picture-sized buffers (gemwatch.py, {g['samples']} samples in this turn): at the first sample {g['picture_sized_at_the_first_sample'] or 'none'}; "
                 f"{g['seen_pinned']} were seen pinned (on the screen) in this turn")
        for key, what in (("refused", "refused checks (-22)"), ("passed", "checks that passed (0)")):
            j = g[key]
            L.append(f"  {what}: {j['off_the_card_before']} of {j['checks']} had at least one picture-sized buffer off the card (GTT, CPU or NONE) in the sample before; "
                     f"{j['none_off_the_card_before']} had none" + (f"; {j['checks'] - j['with_a_sample_before']} had no sample before" if j["checks"] != j["with_a_sample_before"] else ""))
            if j["checks"]:
                L.append(f"    {j['shown_in_this_turn_and_off_the_card_before']} had one off the card that was pinned earlier in this turn; "
                         f"{j['on_the_card_at_the_turns_first_sample_and_off_it_before']} had one off the card that was on it at the turn's first sample")
                L += [f"    the sample before, {x['checks']} checks: {x['sample']}" for x in j["samples_before"][:4]]
                L += [f"    the sample after, {x['checks']} checks: {x['sample']}" for x in j["samples_after"][:4]]
        if any(place in OFF_CARD for place in g["picture_sized_at_the_first_sample"]):
            L.append("    NOTE: picture-sized buffers were off the card at this turn's first sample already. \"At least one off the card\" is then true for every check and says nothing; "
                     "look at the two narrower counts.")
    L += ["", *(f"NOT ANALYZED: {n}" for n in notes), CANNOT_TELL]
    return "\n".join(L) + "\n"


def _by_result(counter: collections.Counter) -> dict:
    out: collections.Counter = collections.Counter()
    for (_, result), n in counter.items():
        out["not known" if result is None else str(result)] += n
    return dict(sorted(out.items()))


def table(s: dict, name: str = "") -> str:
    """The summary for a reader."""
    def rows(head: tuple, body: list[tuple]) -> list[str]:
        width = [max(len(str(r[i])) for r in [head, *body]) for i in range(len(head))]
        return ["  " + "  ".join(str(c).ljust(w) for c, w in zip(r, width)).rstrip() for r in [head, *body]]

    def spread_words(d: dict | None, unit: str) -> str:
        return "none" if not d else f"{d['n']} values, min {d['min']} median {d['median']} p99 {d['p99']} max {d['max']} {unit}"

    seconds = "" if s["first_s"] is None else f", {s['first_s']:.6f} to {s['last_s']:.6f} s ({s['last_s'] - s['first_s']:.3f} s)"
    L = [f"{name + ': ' if name else ''}{s['form']}, {'with' if s['return_values'] else 'WITHOUT'} return values, {s['lines']} lines{seconds}",
         f"lost events per CPU: {s['lost_events'] or 'none'}; lines not understood: {s['lines_not_understood']}; calls without their end: {s['calls_without_end']}; ends without their begin: {s['ends_without_begin']}"]
    if s["lost_events"]:
        L.append("EVENTS WERE LOST: the counts below are of what is left in the trace, not of what happened.")
    if s["form"] == "function":
        L.append('The tracer "function" records no ends and no return values. Calls are only counted. A check, its event and a prepare_planes are taken to belong to the ioctl that the '
                 "same task called last, and a commit's result is derived from them.")
    elif not s["return_values"] and s["atomic_ioctl"]["calls"]:
        L.append("Without return values a commit's result is derived: 'check N' from the event inside it, 'passed the check' if drm_atomic_helper_prepare_planes was called.")
    a = s["atomic_ioctl"]
    L += ["", f"drm_mode_atomic_ioctl: {a['calls']} calls"]
    if a["calls"]:
        L += rows(("task", "the driver's check", "prepare_planes", "result", "calls"),
                  [(r["task"], r["driver_check"], "yes" if r["prepare_planes"] else "no", r["result"], r["calls"]) for r in a["by_task_and_result"]])
        L.append(f"  with a picture-sized buffer known to be off the card when the call began: {a['refused_with_a_picture_off_the_card']} of the refused ones (-22), {a['others_with_a_picture_off_the_card']} of the others")
    c = s["atomic_check"]
    L += ["", f"amdgpu_dm_atomic_check: {c['calls']} calls"]
    if c["by_task_and_result"]:
        L += rows(("task", "result", "calls"), [(r["task"], r["result"], r["calls"]) for r in c["by_task_and_result"]])
    p = s["prepare_fb"]
    L += ["", f"amdgpu_dm_plane_helper_prepare_fb: {p['calls']} calls; results {p['by_result'] or 'none'}"]
    if w := p["most_evictions"]:
        L += [f"  duration: {spread_words(p['duration_us'], 'us')}", f"  ttm_bo_evict calls below one call (number: calls): {p['evictions_below_one_call']}",
              f"  the most: {w['evictions']} at {w['at_s']:.6f} s by {w['task']}, result {w['result']}, {w['duration_us']} us"]
    yes_no = {True: "yes", False: "no", None: "?"}
    others = [(f, d["calls"], "?" if d["below_atomic_ioctl"] is None else d["below_atomic_ioctl"], d["by_result"] or "?") for f, d in s["functions"].items() if f not in (IOCTL, CHECK, PREPARE_FB)]
    if others:
        L += ["", "the other functions:"] + rows(("function", "calls", "below the ioctl", "results"), others)
    b = s["bo_move"]
    L += ["", f"amdgpu_bo_move of buffers of {b['size']} bytes: {b['events']} events ({b['events_of_other_sizes']} of other sizes left out)" if b["size"] else f"amdgpu_bo_move, all sizes: {b['events']} events"]
    if b["events"]:
        L += rows(("task", "from -> to", "inside prepare_fb", "events"), [(r["task"], r["placement"], yes_no[r["inside_prepare_fb"]], r["events"]) for r in b["by_task_and_placement"]])
        L += [f"  off the card (vram -> gtt or system): {b['off_the_card']}; {b['off_the_card_without_a_later_refused_commit']} of them had no refused commit (-22) after them",
              f"  seconds from such a move to the next refused commit: {spread_words(b['seconds_to_the_next_refused_commit'], 's')}"]
    r = s["refused_commits"]
    L += ["", f"refused commits (-22): {r['count']}; {r['after_a_move_off_the_card']} came after a move off the card",
          f"  seconds since the last such move: {spread_words(r['seconds_since_the_last_move_off_the_card'], 's')}"]
    f = s["check_finish"]
    L += ["", f"amdgpu_dm_atomic_check_finish: {f['events']} events; results {f['by_result'] or 'none'}"]
    if f["by_task_and_result"]:
        L += rows(("task", "result", "events"), [(x["task"], x["result"], x["events"]) for x in f["by_task_and_result"]])
    return "\n".join(L) + "\n"


def analyze(path: Path, bo_size: int = SCANOUT, gemwatch: Path | None = None, turns_of: Path | None = None) -> dict:
    """The summary. With gemwatch.py's file or a run's folder it has three more keys: "turns", "turns_not_analyzed" and "what_this_cannot_tell"."""
    with open_text(path) as f:
        trace = Trace(bo_size).read(f)
    s = trace.summary()
    if gemwatch is None and turns_of is None:
        return s
    size = bo_size or SCANOUT                                                # the join is about pictures, also when moves of every size are counted
    windows, notes = read_turns(turns_of) if turns_of is not None else ([], [])
    if turns_of is None and trace.first is not None:
        windows = [{"turn": "the whole trace", "begin_s": trace.first, "end_s": trace.last}]
    samples = read_gemwatch(gemwatch, size) if gemwatch is not None else None
    return {**s, "turns": turns(trace, windows, samples, size), "turns_not_analyzed": notes, "what_this_cannot_tell": CANNOT_TELL}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Summarize a kernel trace of KWin's commits that trace.sh recorded.")
    ap.add_argument("trace", type=Path, help="trace.txt, trace.txt.xz or trace.txt.gz")
    ap.add_argument("--json", type=Path, help="write the JSON summary into this file and print only the table")
    ap.add_argument("--bo-size", type=int, default=SCANOUT, help="count only moves of buffers of this many bytes; 0: of every size")
    ap.add_argument("--gemwatch", type=Path, help="the file that gemwatch.py wrote while the trace was recorded")
    ap.add_argument("--turns", type=Path, help="the folder of the run of vramgentle.py that the trace was recorded beside")
    a = ap.parse_args(argv)
    try:
        s = analyze(a.trace, a.bo_size, a.gemwatch, a.turns)
    except (OSError, EOFError, lzma.LZMAError) as e:
        print(f"analyze: {a.trace.name}: {e}", file=sys.stderr)
        return 2
    text = json.dumps(s, indent=1) + "\n"
    if a.json:
        a.json.write_text(text)
    else:
        print(text)
    print(table(s, a.trace.name), end="")
    if "turns" in s:
        print(turns_table(s["turns"], s["turns_not_analyzed"], a.bo_size or SCANOUT), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
