#!/usr/bin/env python3
"""What a kernel trace of trace.sh says about KWin's commits: which ones the kernel refused, where, and after which moves of its pictures (KI-82).

    python3 analyze.py trace.txt.xz [--json summary.json] [--bo-size 33423360] [--gemwatch FILE] [--turns DIR]
                       [--task-names FILE] [--own-threads trace-setup.txt]

--turns DIR is the folder of a run of bench/vramgentle.py: the trace is then also cut into its turns, by the begin and end that each turn's result.json gives on
CLOCK_MONOTONIC (trace.sh records with the clock "mono", which is the same). --gemwatch FILE is what gemwatch.py wrote beside the trace: where the compositor's buffers
lay, several times a second. With it, every check that the driver refused (-22) is set beside the sample before it and the sample after it. See `turns` below for
what that can tell and what it cannot.

A check that ended with -22 is NOT always a refused picture. KWin also only asks (DRM_MODE_ATOMIC_TEST_ONLY), and a refused tearing picture is expected to give two: the real
commit (on the commit thread, and the line "Invalid argument" in the journal) and the next frame's silent test (on the main thread), after which KWin sends without tearing.

With the events amdgpu_dm_plane_atomic_check and amdgpu_dm_crtc_atomic_check in the trace, each refused check has its framebuffer and says whether it was a tearing flip. Where that
picture lay then follows from the exact times of its buffer's moves (amdgpu_bo_move), if the trace shows which buffer it is: a commit of the same framebuffer, in the same turn,
whose pin (prepare_fb) brought that buffer back to the card, or pinned the same address (funcgraph-args) as a pin that did. A refused tearing flip whose picture lay ON the card would refute the explanation of KI-82.

--task-names FILE: the names of other programs do not appear in the output. Every task that is not KWin, Xwayland, the kernel or Python is written as "task N", and FILE gets the
names; it is not for publication. --own-threads is trace.sh's trace-setup.txt, which lists KWin's own threads.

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

With the option funcgraph-args a call has its arguments between the brackets: "amdgpu_bo_pin [amdgpu](bo=0xffff888123456000, domain=0x4) {". Only the pin's are used.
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
IOCTL, CHECK, PREPARE, PREPARE_FB, PIN, EVICT = "drm_mode_atomic_ioctl", "amdgpu_dm_atomic_check", "drm_atomic_helper_prepare_planes", "amdgpu_dm_plane_helper_prepare_fb", "amdgpu_bo_pin", "ttm_bo_evict"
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
FINISH = re.compile(r"\bstate=(\S+) res=(-?\d+)")
PINNED = re.compile(r"\bbo=(0x[0-9a-f]+)")                                                          # amdgpu_bo_pin's argument, with funcgraph-args
PLANE = re.compile(r"plane_id=(\d+) plane_type=(\d+) .*?\bstate=(\S+) .*?fb\(id=(\d+) ")               # \b: not "plane_state="
CRTC = re.compile(r"\bstate=(\S+) .*?async_flip=(\d)")
CURSOR = 2                                                                                        # DRM_PLANE_TYPE_CURSOR
# Tasks whose names say nothing about what somebody runs. function_graph cuts a name to 7 characters.
PUBLIC = re.compile(r"(<\.\.\.>|<idle>|python3(\.\d+)?|kwin_wa(yl.*)?|Xwaylan(d.*)?|kworker.*|swapper.*|migrati.*|ksoftir.*|rcu_.*|irq/.*)")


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


class TaskNames:
    """Gives every other program's task a number, the same one in every trace that is read with the same file."""

    def __init__(self, path: Path, setup: Path | None = None):
        self.path, self.numbers, self.own = path, {}, set()
        if path.exists():
            for line in path.read_text().splitlines():
                if not line.startswith("#") and "\t" in line:
                    number, name = line.split("\t", 1)
                    self.numbers[name] = number
        if setup is not None and setup.exists():                             # "threads (set_ftrace_pid): 1200 1240", and lines "  1240 DP-5" below "threads of kwin_wayland now"
            below = False
            for line in setup.read_text().splitlines():
                if line.startswith("threads (set_ftrace_pid):"):
                    self.own |= {int(x) for x in line.split(":", 1)[1].split() if x.isdigit()}
                elif below and (m := re.match(r"  (\d+) ", line)):
                    self.own.add(int(m[1]))
                else:
                    below = line.startswith("threads of ")

    def public(self, pid: int, name: str) -> str:
        return name if pid in self.own or PUBLIC.fullmatch(name) else self.numbers.setdefault(name, f"task {len(self.numbers) + 1}")

    def save(self) -> None:
        self.path.write_text("# number\tname of the task. NOT FOR PUBLICATION\n" + "".join(f"{number}\t{name}\n" for name, number in self.numbers.items()))


class Trace:
    def __init__(self, bo_size: int = SCANOUT, task_names: TaskNames | None = None):
        self.bo_size, self.task_names = bo_size, task_names
        self.states: dict[str, dict] = {}                                    # the state of a check that has not ended -> its framebuffers, and whether it is a tearing flip
        self.pictures = False                                                # is there any amdgpu_dm_plane_atomic_check in the trace?
        self.flips: list[dict] = []                                          # every check that ended with -22, with its framebuffers
        self.passed: dict[int, tuple] = {}                                   # pid -> the framebuffers of its last check, if that one passed
        self.pins: list[tuple[float, int, str | None, str | None]] = []      # (time, framebuffer, buffer as amdgpu_bo_move names it, its address): a commit pinned it
        self.moved_as: dict[str, str] = {}                                   # a buffer's address (the pin's argument) -> its name in amdgpu_bo_move, which prints a hash of the address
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
        self.finished: list[tuple[float, int, str]] = []                     # (time, result, task) of every amdgpu_dm_atomic_check_finish, for the turns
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
        if self.task_names:
            name = self.task_names.public(pid, name)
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
            call = {"function": m[1], "pid": pid, "t": t, "below": collections.Counter(), "check": None, "off_card": self.off_card(), "bo": None}
            if m[1] == PIN and (bo := PINNED.search(text)):
                call["bo"] = bo[1]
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
            if new == VRAM and inside and (pin := next((c for c in reversed(self.open[pid]) if c["function"] == PIN), None)):
                pin["brought"] = m[1]                                        # what a pin moves TO the card is the buffer it pins; the ones it pushes out go the other way
                if pin["bo"]:
                    self.moved_as[pin["bo"]] = m[1]
            self.moves.append({"t": t, "bo": m[1], "task": self.names[pid], "from": old, "to": new, "in_prepare_fb": inside, "size": int(m[4])})
            if new < 0:
                self.where.pop(m[1], None)
            else:
                self.where[m[1]] = new
        elif name == "amdgpu_dm_atomic_check_finish" and (m := FINISH.search(text)):
            res, state = int(m[2]), self.states.pop(m[1], {})
            fbs = tuple(sorted(set(state.get("fbs", {}).values())))
            self.passed[pid] = fbs if res == 0 else ()
            if res == EINVAL:
                self.flips.append({"t": t, "task": self.names[pid], "tearing": state.get("tearing"), "framebuffers": fbs})
            self.finishes[(self.names[pid], res)] += 1
            self.finished.append((t, res, self.names[pid]))
            if res == EINVAL:
                self.refused_at.append(t)
            for c in self.open[pid]:
                if c["function"] in (IOCTL, CHECK):
                    c["check"] = res
            if pid in self.plain_ioctl and self.plain_ioctl[pid]["check"] is None:
                self.plain_ioctl[pid]["check"] = res

        elif name == "amdgpu_dm_plane_atomic_check" and (m := PLANE.search(text)):
            self.pictures = True
            if int(m[2]) != CURSOR and int(m[4]):
                self.states.setdefault(m[3], {}).setdefault("fbs", {})[m[1]] = int(m[4])
        elif name == "amdgpu_dm_crtc_atomic_check" and (m := CRTC.search(text)):
            state = self.states.setdefault(m[1], {})
            state["tearing"] = bool(state.get("tearing")) or m[2] == "1"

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
        elif f == PIN and ret in (0, None) and any(c["function"] == PREPARE_FB for c in stack) and len(fbs := self.passed.get(call["pid"], ())) == 1:
            self.pins.append((call["t"], fbs[0], call.get("brought"), call["bo"]))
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
                        "off_the_card": len(off), "seconds_to_the_next_refused_check": spread(waits), "off_the_card_without_a_later_refused_check": never},
            "refused_checks": {"count": len(refused), "after_a_move_off_the_card": len(since), "seconds_since_the_last_move_off_the_card": spread(since)},
            "check_finish": {"events": sum(self.finishes.values()), "by_result": _count(str(res) for (_, res), n in self.finishes.items() for _ in range(n)),
                             "by_task_and_result": [{"task": task, "result": str(res), "events": n} for (task, res), n in sorted(self.finishes.items(), key=str)]},
        }


def _count(items) -> dict:
    return dict(sorted(collections.Counter(items).items()))


# ------------------------------------------------------------------------------------------------ the turns of the gentle test, and gemwatch.py's samples
ON_CARD, OFF_CARD = ("VRAM", "VRAM VISIBLE"), ("GTT", "CPU", "NONE")         # amdgpu_gem_info's words; what the driver's check compares is the memory type, and NONE counts as 0 there
CANNOT_TELL = ("Where a refused picture lay is known only for the checks counted as off or on the card in the line \"the refused picture itself\": the trace names a check's framebuffer, "
               "and its buffer only if a commit pinned the same framebuffer in the same turn and some pin in the trace brought that buffer back to the card. A buffer that never left the card "
               "is therefore counted as not known. The lines from gemwatch.py are coarser. It looks every quarter of a second, so a picture can leave the card, be refused "
               "and return between two samples: \"had none\" there does NOT mean that the refused picture lay on the card, and \"at least one\" does not mean that it was the refused one.")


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


def place_of(trace: Trace, bo: str, t: float) -> int:
    """The memory type of this buffer at this time, by the exact times of its moves: where the last move before it went, or where the first one after it came from."""
    mine = [m for m in trace.moves if m["bo"] == bo]
    before = [m for m in mine if m["t"] <= t]
    return before[-1]["to"] if before else mine[0]["from"]


def refused_pictures(trace: Trace, begin: float, end: float) -> dict | None:
    """Each check of a tearing flip that was refused in this time, and where its picture lay. None: the trace does not have the events for that."""
    if not trace.pictures:
        return None
    out = {"checks": 0, "of_tearing_flips": 0, "off_the_card": 0, "ON_THE_CARD": 0, "not_known": 0, "not_known_and_pinned_later_without_a_move": 0, "each": []}
    pins = [(t, fb, brought or trace.moved_as.get(bo)) for t, fb, brought, bo in trace.pins if begin <= t <= end]
    for f in trace.flips:
        if not begin <= f["t"] <= end:
            continue
        out["checks"] += 1
        place, still = None, False
        if len(f["framebuffers"]) == 1:                                       # a framebuffer's number can be given again: the nearest pin after the check counts, else the last one before
            same = [x for x in pins if x[1] == f["framebuffers"][0] and x[2]]
            still = not same and any(t >= f["t"] and fb == f["framebuffers"][0] for t, fb, _ in pins)
            if same:
                bo = next((bo for t, _, bo in same if t >= f["t"]), same[-1][2])
                place = place_of(trace, bo, f["t"])
        if f["tearing"]:
            out["of_tearing_flips"] += 1
            out["not_known" if place is None else "ON_THE_CARD" if place == VRAM else "off_the_card"] += 1
            out["not_known_and_pinned_later_without_a_move"] += still
        out["each"].append({"at_s": f["t"], "task": f["task"], "tearing": f["tearing"], "framebuffers": list(f["framebuffers"]), "picture_lay_in": None if place is None else PLACES.get(place, str(place))})
    return out


def turns(trace: Trace, windows: list[dict], samples: list[tuple[float, dict]] | None, size: int) -> list[dict]:
    """What the trace holds inside each window, and, with gemwatch.py's samples, where the compositor's picture-sized buffers lay around each check of the window.
    `size` is the bytes of a picture; the trace may have counted the moves of that size only, or of every size."""
    name = lambda m: f"{PLACES.get(m['from'], m['from'])} -> {PLACES.get(m['to'], m['to'])}"          # noqa: E731
    at = [t for t, _ in samples] if samples is not None else []
    out = []
    for w in windows:
        inside = lambda t: w["begin_s"] <= t <= w["end_s"]                    # noqa: E731
        checks = [(t, res) for t, res, _ in trace.finished if inside(t)]
        moves = [m for m in trace.moves if inside(m["t"]) and m["size"] == size]
        off = [m["t"] for m in moves if m["from"] == VRAM and m["to"] in (0, 1)]
        refused = [t for t, res in checks if res == EINVAL]
        other = [x for x in trace.others if inside(x[0])] + [(m["t"], m["from"], m["to"], m["size"]) for m in trace.moves if inside(m["t"]) and m["size"] != size]
        results = collections.Counter(str(res) for _, res in checks)
        t = {**w, "check_finish": {"-22": results.pop("-22", 0), "-12": results.pop("-12", 0), **dict(sorted(results.items()))},
             "refused_checks_by_task": _count(task for t, res, task in trace.finished if inside(t) and res == EINVAL),
             "refused_pictures": refused_pictures(trace, w["begin_s"], w["end_s"]),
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
              f"  the refused checks (-22) by task: {r['refused_checks_by_task'] or 'none'} (tests and commits; about two are expected for each \"Invalid argument\" line of KWin)",
              "  the refused picture itself: " + (
                  "NOT KNOWN, the trace has no amdgpu_dm_plane_atomic_check" if (q := r["refused_pictures"]) is None else
                  f"{q['of_tearing_flips']} of {q['checks']} refused checks were tearing flips; their picture lay off the card in {q['off_the_card']}, ON the card in {q['ON_THE_CARD']}, "
                  f"not known in {q['not_known']}" + (f" ({q['not_known_and_pinned_later_without_a_move']} of these were pinned later without a move: they may have lain ON the card, look at them)"
                                                         if q["not_known_and_pinned_later_without_a_move"] else "") + (" -- A REFUSED PICTURE ON THE CARD WOULD REFUTE THE EXPLANATION; look at each of them" if q["ON_THE_CARD"] else "")),
              f"  tests and commits (drm_mode_atomic_ioctl) by result: {r['atomic_ioctl'] or 'none in the trace'}",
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
                     f"{j['none_off_the_card_before']} had none (no counterexample: a picture can leave and return between two samples)" + (f"; {j['checks'] - j['with_a_sample_before']} had no sample before" if j["checks"] != j["with_a_sample_before"] else ""))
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
        L += [f"  off the card (vram -> gtt or system): {b['off_the_card']}; {b['off_the_card_without_a_later_refused_check']} of them had no refused check (-22) after them",
              f"  seconds from such a move to the next refused check: {spread_words(b['seconds_to_the_next_refused_check'], 's')}"]
    r = s["refused_checks"]
    L += ["", f"refused checks, tests and commits together (-22): {r['count']}; {r['after_a_move_off_the_card']} came after a move off the card",
          f"  seconds since the last such move: {spread_words(r['seconds_since_the_last_move_off_the_card'], 's')}"]
    f = s["check_finish"]
    L += ["", f"amdgpu_dm_atomic_check_finish: {f['events']} events; results {f['by_result'] or 'none'}"]
    if f["by_task_and_result"]:
        L += rows(("task", "result", "events"), [(x["task"], x["result"], x["events"]) for x in f["by_task_and_result"]])
    return "\n".join(L) + "\n"


def analyze(path: Path, bo_size: int = SCANOUT, gemwatch: Path | None = None, turns_of: Path | None = None, task_names: TaskNames | None = None) -> dict:
    """The summary. With gemwatch.py's file or a run's folder it has three more keys: "turns", "turns_not_analyzed" and "what_this_cannot_tell"."""
    with open_text(path) as f:
        trace = Trace(bo_size, task_names).read(f)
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
    ap.add_argument("--task-names", type=Path, help="number the tasks of other programs, and keep their names in this file only")
    ap.add_argument("--own-threads", type=Path, help="trace-setup.txt of trace.sh: KWin's threads keep their names")
    a = ap.parse_args(argv)
    try:
        names = TaskNames(a.task_names, a.own_threads) if a.task_names else None
        s = analyze(a.trace, a.bo_size, a.gemwatch, a.turns, names)
        if names:
            names.save()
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
