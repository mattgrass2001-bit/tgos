"""Unit tests for the tools in evidence/fixes/vram-full/tearing/ (KI-82): analyze.py against made-up traces, and trace.sh, debugburst.sh and run-on-pc.sh against
stand-in folders and programs. UNIT only: no kernel is traced here and no card is filled. No real trace existed when this was written, so the traces come from `Kernel`
below, which prints records the way kernel/trace/trace_functions_graph.c and trace_output.c of Linux 7.3.6 do; the functions it copies are named at each step.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_ki82_trace_analyze.py
"""
from __future__ import annotations

import gzip
import json
import lzma
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent.parent / "evidence/fixes/vram-full/tearing"
sys.path.insert(0, str(TOOLS))

import analyze  # noqa: E402

SCANOUT = 33423360
IOCTL, CHECK, PREPARE, PREPARE_FB, PIN, VALIDATE = "drm_mode_atomic_ioctl", "amdgpu_dm_atomic_check", "drm_atomic_helper_prepare_planes", "amdgpu_dm_plane_helper_prepare_fb", "amdgpu_bo_pin", "ttm_bo_validate"
EVICT_ALLOC, EVICT, VRAM_NEW = "ttm_bo_evict_alloc", "ttm_bo_evict", "amdgpu_vram_mgr_new"
MODULE = {IOCTL: "drm", CHECK: "amdgpu", PREPARE: "drm_kms_helper", PREPARE_FB: "amdgpu", PIN: "amdgpu", VALIDATE: "ttm", EVICT_ALLOC: "ttm", EVICT: "ttm", VRAM_NEW: "amdgpu",
          "amdgpu_dm_crtc_mem_type_changed": "amdgpu"}
CALLER = {IOCTL: "drm_ioctl_kernel", CHECK: "drm_atomic_check_only", PREPARE: "drm_atomic_helper_commit", PREPARE_FB: "drm_atomic_helper_prepare_planes", PIN: "amdgpu_dm_plane_helper_prepare_fb",
          VALIDATE: "amdgpu_bo_pin", EVICT_ALLOC: "ttm_bo_alloc_resource", EVICT: "ttm_bo_evict_cb", VRAM_NEW: "ttm_resource_alloc"}
MAIN, COMMIT, GAME = 1200, 1240, 4000
U64 = 1 << 64


def finish(res: int) -> tuple:
    return ("event", f"amdgpu_dm_atomic_check_finish: state=00000000{res & 0xffff:08x} res={res} async_update=0 allow_modeset=0")


def move(bo: str, old: int, new: int, size: int = SCANOUT) -> tuple:
    return ("event", f"amdgpu_bo_move: bo={bo}, from={old}, to={new}, size={size}")


class Kernel:
    """The records that the tracer function_graph and two tracepoints leave in the per-CPU buffers, and their text as the kernel prints the file `trace`."""

    def __init__(self, cpus: int = 32):
        self.cpus, self.records, self.comm = cpus, [], {MAIN: "kwin_wayland", COMMIT: "DP-5", GAME: "python3"}

    def run(self, pid: int, cpu: int, t: int, node: tuple, depth: int = 0) -> tuple[int, int]:
        """A call (function, raw return value, what happens inside, own nanoseconds), an ("event", text), a ("cpu", n): the task goes on there, or a ("sleep", ns).
        Returns the time and the CPU afterwards."""
        if node[0] == "event":
            self.records.append({"ts": t, "cpu": cpu, "pid": pid, "kind": "event", "text": node[1]})
            return t + 150, cpu
        if node[0] == "cpu":
            return t + 20000, node[1]
        if node[0] == "sleep":
            return t + node[1], cpu
        function, ret, inside, own = node
        begin = t
        self.records.append({"ts": t, "cpu": cpu, "pid": pid, "kind": "entry", "function": function, "depth": depth})
        t += 120
        for x in inside:
            t, cpu = self.run(pid, cpu, t, x, depth + 1)
        t += own
        self.records.append({"ts": t, "cpu": cpu, "pid": pid, "kind": "return", "function": function, "depth": depth, "calltime": begin, "rettime": t, "retval": ret % U64})
        return t + 90, cpu

    # ---- the text. Each helper names the kernel function it follows.
    def name(self, function: str, modules: bool) -> str:
        """%ps: a function of a module is followed by its module's name."""
        return f"{function} [{MODULE[function]}]" if modules else function

    def proc(self, pid: int) -> str:
        """print_graph_proc: the name cut to 7 characters, centred in 14."""
        text = f"{self.comm.get(pid, '<...>')[:7]}-{pid}"
        spaces = max(0, 14 - len(text))
        return " " * (spaces // 2) + text + " " * (spaces - spaces // 2)

    @staticmethod
    def duration(ns: int) -> str:
        """print_graph_duration with trace_find_mark and trace_print_graph_duration."""
        mark = next((sym for limit, sym in ((10 ** 9, "$"), (10 ** 8, "@"), (10 ** 7, "*"), (10 ** 6, "#"), (10 ** 5, "!"), (10 ** 4, "+")) if ns > limit), " ")
        usecs, rest = divmod(ns, 1000)
        text = str(usecs)
        length = len(text)
        if length < 7:
            part = f"{rest:03d}"[:min(5, 8 - length) - 1]
            text += "." + part
            length += len(part) + 1
        return f"{mark} {text} us " + " " * max(0, 8 - length) + "|  "

    @staticmethod
    def retval(raw: int, hexadecimal: bool) -> str:
        """print_graph_retval: an error number in decimal, everything else in hexadecimal; all in hexadecimal with funcgraph-retval-hex."""
        err = 0
        if raw and not hexadecimal:
            err = raw - (1 << 32) + U64 if raw & 1 << 31 and raw >> 32 == 0 else raw                  # sign_extend64(retval, 31)
            if err < U64 - 4095:                                                                     # !IS_ERR_VALUE
                err = 0
        return f" ret=0x{raw:x}" if hexadecimal or err == 0 else f" ret={err - U64}"

    def graph(self, retval: bool = True, hexadecimal: bool = False, tail: bool = False, modules: bool = True, lost: dict | None = None) -> str:
        """print_graph_function_flags with the options funcgraph-abstime, -cpu, -proc, -duration and -overhead; the header of print_graph_headers_flags."""
        out = ["# tracer: function_graph\n#\n", "#     TIME        CPU  TASK/PID         DURATION                  FUNCTION CALLS\n", "#      |          |     |    |           |   |                     |   |   |   |\n"]
        width = len(str(self.cpus - 1))
        records = sorted(enumerate(self.records), key=lambda x: (x[1]["ts"], x[1]["cpu"], x[0]))
        per_cpu: dict[int, list[int]] = {}
        for at, (_, r) in enumerate(records):
            per_cpu.setdefault(r["cpu"], []).append(at)
        last_pid, depth_of, entered, used = {}, {}, {}, set()
        for at, (_, r) in enumerate(records):
            if at in used:
                continue
            cpu, pid = r["cpu"], r["pid"]
            if lost and lost.get(at):
                out.append(f"CPU:{cpu} [LOST {lost[at]} EVENTS]\n")
            if last_pid.get(cpu, -1) != pid:                                                         # verif_pid
                before, last_pid[cpu] = last_pid.get(cpu, -1), pid
                if before != -1:
                    out.append(f" ------------------------------------------\n {cpu:{width}d}) {self.proc(before)} => {self.proc(pid)}\n ------------------------------------------\n\n")
            lead = f"{r['ts'] // 10 ** 9:5d}.{r['ts'] % 10 ** 9 // 1000:06d} |   {cpu:{width}d}) {self.proc(pid)} | "       # print_graph_prologue
            blank = "              |  "
            if r["kind"] == "event":                                                                 # print_graph_comment
                depth = depth_of.get(cpu, 0)
                out.append(f"{lead}{blank}{' ' * ((depth + 1) * 2 if depth > 0 else 0)}/* {r['text']} */\n")
                continue
            indent, name = " " * (r["depth"] * 2), self.name(r["function"], modules)
            if r["kind"] == "entry":
                mine = per_cpu[cpu]
                after = mine[mine.index(at) + 1] if mine.index(at) + 1 < len(mine) else None
                nxt = records[after][1] if after is not None else None
                if nxt and nxt["kind"] == "return" and nxt["pid"] == pid and nxt["function"] == r["function"]:            # get_return_for_leaf, print_graph_entry_leaf
                    used.add(after)
                    depth_of[cpu] = r["depth"] - 1
                    out.append(f"{lead}{self.duration(nxt['rettime'] - nxt['calltime'])}{indent}{name}();{' /*' + self.retval(nxt['retval'], hexadecimal) + ' */' if retval else ''}\n")
                else:                                                                                # print_graph_entry_nested
                    depth_of[cpu] = r["depth"]
                    entered[(cpu, r["depth"])] = r["function"]
                    out.append(f"{lead}{blank}{indent}{name}() {{\n")
            else:                                                                                    # print_graph_return
                match = entered.pop((cpu, r["depth"]), None) == r["function"]
                depth_of[cpu] = r["depth"] - 1
                end = f"}} /* {name}{self.retval(r['retval'], hexadecimal)} */" if retval else "}" if match and not tail else f"}} /* {name} */"
                out.append(f"{lead}{self.duration(r['rettime'] - r['calltime'])}{indent}{end}\n")
        return "".join(out)

    def function(self) -> str:
        """The tracer "function": trace_print_context and trace_fn_trace. It has no record of a call's end, the whole name of the task, and no module names."""
        out = ["# tracer: function\n#\n", f"# entries-in-buffer/entries-written: {len(self.records)}/{len(self.records)}   #P:{self.cpus}\n#\n",
               "#                                _-----=> irqs-off/BH-disabled\n", "#                               / _----=> need-resched\n", "#                              | / _---=> hardirq/softirq\n",
               "#                              || / _--=> preempt-depth\n", "#                              ||| / _-=> migrate-disable\n", "#                              |||| /     delay\n",
               "#           TASK-PID     CPU#  |||||  TIMESTAMP  FUNCTION\n", "#              | |         |   |||||     |         |\n"]
        for _, r in sorted(enumerate(self.records), key=lambda x: (x[1]["ts"], x[1]["cpu"], x[0])):
            if r["kind"] != "return":
                text = r["text"] if r["kind"] == "event" else f"{r['function']} <-{CALLER[r['function']]}"
                out.append(f"{self.comm.get(r['pid'], '<...>'):>16s}-{r['pid']:<7d} [{r['cpu']:03d}] ..... {r['ts'] // 10 ** 9:5d}.{r['ts'] % 10 ** 9 // 1000:06d}: {text}\n")
        return "".join(out)


S = 10 ** 9
T0 = 5000 * S
OK, EINVAL, ENOMEM, EBUSY, ENOSPC = 0, -22, -12, -16, -28
AS_INT = 0xffffffea                     # -22 as a function that returns int leaves it in the register on x86-64: the upper half is zero
BO_A, BO_B, BO_C, BLOCK = "00000000a1b2c3d4", "00000000deadbeef", "00000000c0ffee00", "0000000012345678"


def kwins_test() -> tuple:
    return (IOCTL, OK, [(CHECK, OK, [finish(0)], 900)], 400)


def commit(result: int = OK, pin: list | None = None, pin_result: int = OK, own: int = 3000) -> tuple:
    """A commit that passes the check; `pin` is what happens inside ttm_bo_validate."""
    inside = [(VALIDATE, pin_result, pin, 500)] if pin else [(VALIDATE, OK, [], 300)]
    return (IOCTL, result, [(CHECK, OK, [finish(0)], 900), (PREPARE, pin_result, [(PREPARE_FB, pin_result, [(PIN, pin_result, inside, 200)], 200)], 150)], own)


def refused() -> tuple:
    return (IOCTL, AS_INT, [(CHECK, AS_INT, [finish(-22)], 700)], 300)


def scenario() -> Kernel:
    """Ten good frames; the game pushes one of KWin's pictures off the card; the driver's check refuses three commits; the core refuses one before the driver is asked;
    one commit is busy; one pin pushes out three buffers, sleeps, goes on on another CPU and fails; one pin brings a picture back and works."""
    k = Kernel()
    t = T0
    for i in range(10):                                                                              # a frame every 4 ms: the test on CPU 2, the commit on CPU 5
        k.run(MAIN, 2, t + i * 4_000_000, kwins_test())
        k.run(COMMIT, 5, t + i * 4_000_000 + 600_000, commit())
    t += 50_000_000
    k.run(GAME, 7, t, move(BLOCK, 2, 1, 64 << 20))                                                   # the game's own block: another size
    k.run(GAME, 7, t + 1000, move(BO_A, 2, 1))                                                       # KWin's picture leaves the card
    for i, after in enumerate((250_000, 4_250_000, 8_250_000)):                                      # 0.25, 4.25 and 8.25 ms later
        k.run(MAIN, 2, t + 1000 + after - 200_000, kwins_test())                                      # KWin's test is done with the picture before, and passes
        k.run(COMMIT, 5, t + 1000 + after, refused())
    t += 20_000_000
    k.run(COMMIT, 5, t, (IOCTL, -22, [], 800))                                                       # refused by the core: the driver's check is not called. -22 in all 64 bits
    k.run(COMMIT, 5, t + 1_000_000, (IOCTL, EBUSY, [(CHECK, OK, [finish(0)], 900)], 500))            # the commit before is not done yet
    t += 10_000_000
    k.run(GAME, 7, t, move(BO_B, 2, 0))
    hard = [(VRAM_NEW, ENOSPC, [], 400),
            (EVICT_ALLOC, OK, [(EVICT, OK, [move(BLOCK, 2, 1, 64 << 20)], 30_000), ("sleep", 2_000_000), ("cpu", 9), (EVICT, OK, [move(BO_C, 2, 1)], 40_000), (EVICT, EBUSY, [], 900)], 2000),
            (VRAM_NEW, ENOSPC, [], 400), (EVICT_ALLOC, EBUSY, [], 700)]
    k.run(COMMIT, 5, t + 500_000, commit(ENOMEM, hard, ENOMEM, own=200_000))
    k.run(MAIN, 5, t + 1_000_000, kwins_test())                                                       # on the commit thread's CPU while that one sleeps
    t += 30_000_000
    back = [(EVICT_ALLOC, OK, [(EVICT, OK, [move(BLOCK, 2, 1, 64 << 20)], 20_000)], 1500), move(BO_A, 1, 2)]
    k.run(COMMIT, 9, t, commit(OK, back, OK, own=12_000_000))
    k.run(GAME, 7, t + 40_000_000, move(BO_B, 0, -1))                                                # freed
    return k


def summary_of(text: str, tmp_path: Path, **kw) -> dict:
    path = tmp_path / "trace.txt"
    path.write_text(text)
    return analyze.analyze(path, **kw)


def by(rows: list[dict], *keys: str) -> dict:
    return {tuple(r[k] for k in keys): r.get("calls", r.get("events")) for r in rows}


# ------------------------------------------------------------------------------------------------ the generator prints as the kernel does
def test_the_made_up_lines_are_the_kernels():
    """Three lines worked out by hand from the C code, and the layout of Documentation/trace/ftrace.rst (" 0)    sh-4802     |               |  ...")."""
    k = Kernel()
    k.run(COMMIT, 5, T0 + 100_000, (IOCTL, AS_INT, [(CHECK, AS_INT, [], 392)], 0))
    lines = k.graph().splitlines()[4:]
    assert lines == [" 5000.000100 |    5)   DP-5-1240    |               |  drm_mode_atomic_ioctl [drm]() {",
                     " 5000.000100 |    5)   DP-5-1240    |   0.512 us    |    amdgpu_dm_atomic_check [amdgpu](); /* ret=-22 */",
                     " 5000.000100 |    5)   DP-5-1240    |   0.722 us    |  } /* drm_mode_atomic_ioctl [drm] ret=-22 */"]
    bare = [" 5000.000100 |    5)   DP-5-1240    |               |  drm_mode_atomic_ioctl() {", " 5000.000100 |    5)   DP-5-1240    |   0.512 us    |    amdgpu_dm_atomic_check();"]
    assert k.graph(retval=False, modules=False).splitlines()[4:] == bare + [" 5000.000100 |    5)   DP-5-1240    |   0.722 us    |  }"]
    assert k.graph(retval=False, modules=False, tail=True).splitlines()[4:] == bare + [" 5000.000100 |    5)   DP-5-1240    |   0.722 us    |  } /* drm_mode_atomic_ioctl */"]
    assert Kernel.duration(12_345_678) == "* 12345.67 us |  " and Kernel.duration(123_456) == "! 123.456 us  |  " and Kernel.duration(10_000) == "  10.000 us   |  "
    assert [Kernel.retval(v, False) for v in (0, AS_INT, -22 % U64, 0xfffffff4, 1, 0xffff888012345678, 1 << 31)] == [" ret=0x0", " ret=-22", " ret=-22", " ret=-12", " ret=0x1", " ret=0xffff888012345678", " ret=0x80000000"]
    assert Kernel.retval(AS_INT, True) == " ret=0xffffffea" and Kernel.retval(-22 % U64, True) == " ret=0xffffffffffffffea"
    k = Kernel()
    k.run(MAIN, 3, T0, kwins_test())
    text = k.graph()
    assert " 5000.000000 |    3)  kwin_wa-1200  |               |    amdgpu_dm_atomic_check [amdgpu]() {\n" in text                 # an event inside: not a leaf
    assert " |               |      /* amdgpu_dm_atomic_check_finish: state=0000000000000000 res=0 async_update=0 allow_modeset=0 */\n" in text
    assert "    kwin_wayland-1200    [003] .....  5000.000000: drm_mode_atomic_ioctl <-drm_ioctl_kernel\n" in k.function()
    both = scenario().graph()
    assert "\n ------------------------------------------\n  5)   DP-5-1240    =>  kwin_wa-1200 \n ------------------------------------------\n\n" in both      # verif_pid
    assert "   9)   DP-5-1240    | " in both and "|            ttm_bo_evict_alloc [ttm]() {" in both


# ------------------------------------------------------------------------------------------------ the analysis
def test_return_values_are_read_in_every_notation():
    assert [analyze.decode(x) for x in ("0x0", "-22", "0xffffffea", "0xffffffffffffffea", "0xfffffff4", "-512", "0x1")] == [0, -22, -22, -22, -12, -512, 1]
    assert analyze.decode("0xffff888012345678") == 0xffff888012345678 and analyze.decode("0x80000000") == 1 << 31         # a pointer and a large number are not errors


@pytest.mark.parametrize("options", [{}, {"hexadecimal": True}, {"modules": False}])
def test_a_trace_with_return_values(tmp_path, options):
    s = summary_of(scenario().graph(**options), tmp_path)
    assert (s["form"], s["return_values"], s["lines_not_understood"], s["calls_without_end"], s["ends_without_begin"], s["lost_events"]) == ("function_graph", True, 0, 0, 0, {})
    assert s["tasks"] == {"DP-5": [COMMIT], "kwin_wa": [MAIN], "python3": [GAME]}
    a = s["atomic_ioctl"]
    assert a["calls"] == 10 + 10 + 3 + 3 + 1 + 1 + 1 + 1 + 1 == 31
    assert by(a["by_task_and_result"], "task", "driver_check", "prepare_planes", "result") == {
        ("kwin_wa", "0", False, "0"): 14,                       # KWin's tests: all pass, also the three before the refused commits
        ("DP-5", "0", True, "0"): 11,                           # ten frames and the pin that brought the picture back
        ("DP-5", "-22", False, "-22"): 3,                       # refused by the driver's check
        ("DP-5", "not called", False, "-22"): 1,                # refused before it
        ("DP-5", "0", False, "-16"): 1,
        ("DP-5", "0", True, "-12"): 1}
    assert a["by_result"] == {"-12": 1, "-16": 1, "-22": 4, "0": 25}
    assert by(s["atomic_check"]["by_task_and_result"], "task", "result") == {("kwin_wa", "0"): 14, ("DP-5", "0"): 13, ("DP-5", "-22"): 3} and s["atomic_check"]["calls"] == 30
    p = s["prepare_fb"]
    assert (p["calls"], p["by_result"], p["evictions_below_one_call"]) == (12, {"-12": 1, "0": 11}, {"0": 10, "1": 1, "3": 1})
    assert p["most_evictions"]["evictions"] == 3 and p["most_evictions"]["result"] == -12 and p["most_evictions"]["task"] == "DP-5"
    assert p["most_evictions"]["at_s"] == pytest.approx(5000.0805, abs=1e-4) and 2000 < p["most_evictions"]["duration_us"] < 2200       # it slept for 2 ms inside
    d = p["duration_us"]
    assert d["n"] == 12 and d["min"] < 2 and d["median"] < 2 and d["p99"] == d["max"] == p["most_evictions"]["duration_us"]
    f = s["functions"]
    assert (f[EVICT]["calls"], f[EVICT]["below_atomic_ioctl"], f[EVICT]["by_result"]) == (4, 4, {"-16": 1, "0": 3})
    assert f[VRAM_NEW]["by_result"] == {"-28": 2} and f[EVICT_ALLOC]["by_result"] == {"-16": 1, "0": 2} and f[VALIDATE]["by_result"] == {"-12": 1, "0": 11}
    b = s["bo_move"]
    assert (b["size"], b["events"], b["events_of_other_sizes"]) == (SCANOUT, 5, 3)
    assert b["by_placement"] == {"gtt -> vram": 1, "system -> none": 1, "vram -> gtt": 2, "vram -> system": 1}
    assert by(b["by_task_and_placement"], "task", "placement", "inside_prepare_fb") == {("python3", "vram -> gtt", False): 1, ("python3", "vram -> system", False): 1, ("python3", "system -> none", False): 1,
                                                                                       ("DP-5", "vram -> gtt", True): 1, ("DP-5", "gtt -> vram", True): 1}
    assert b["off_the_card"] == 3 and b["off_the_card_without_a_later_refused_check"] == 2          # after the first one came -22; after the two later ones none
    assert b["seconds_to_the_next_refused_check"] == {"n": 1, "min": 0.00025, "median": 0.00025, "p99": 0.00025, "max": 0.00025}
    r = s["refused_checks"]
    assert (r["count"], r["after_a_move_off_the_card"]) == (4, 4)
    assert r["seconds_since_the_last_move_off_the_card"]["min"] == 0.00025 and r["seconds_since_the_last_move_off_the_card"]["max"] == pytest.approx(0.019999, abs=1e-6)
    assert (a["refused_with_a_picture_off_the_card"], a["others_with_a_picture_off_the_card"]) == (4, 7)           # everything after the first move; the last test, pin and commit too
    assert s["check_finish"]["by_result"] == {"-22": 3, "0": 27} and s["check_finish"]["events"] == 30
    assert s["first_s"] == 5000.0 and s["last_s"] == pytest.approx(5000.15, abs=1e-3)


@pytest.mark.parametrize("tail", [False, True])
def test_a_trace_without_return_values_says_what_can_be_derived(tmp_path, tail):
    s = summary_of(scenario().graph(retval=False, tail=tail), tmp_path)
    assert (s["form"], s["return_values"], s["lines_not_understood"], s["calls_without_end"], s["ends_without_begin"]) == ("function_graph", False, 0, 0, 0)
    assert by(s["atomic_ioctl"]["by_task_and_result"], "task", "driver_check", "prepare_planes", "result") == {
        ("kwin_wa", "0", False, "not known"): 14, ("DP-5", "0", True, "passed the check"): 12,          # the pin that failed is among them: its -12 is not in such a trace
        ("DP-5", "-22", False, "check -22"): 3, ("DP-5", "not called", False, "not known"): 1, ("DP-5", "0", False, "not known"): 1}
    assert by(s["atomic_check"]["by_task_and_result"], "task", "result") == {("kwin_wa", "0"): 14, ("DP-5", "0"): 13, ("DP-5", "-22"): 3}             # from the event inside
    p = s["prepare_fb"]
    assert (p["calls"], p["by_result"], p["evictions_below_one_call"]) == (12, {"not known": 12}, {"0": 10, "1": 1, "3": 1})
    assert 2000 < p["duration_us"]["max"] < 2200
    assert s["refused_checks"]["count"] == 3 and s["bo_move"]["off_the_card_without_a_later_refused_check"] == 2
    assert "WITHOUT return values" in analyze.table(s) and "is derived" in analyze.table(s)


def test_the_function_tracer_only_counts(tmp_path):
    s = summary_of(scenario().function(), tmp_path)
    assert (s["tracer"], s["form"], s["return_values"], s["lines_not_understood"]) == ("function", "function", False, 0)
    assert s["tasks"] == {"DP-5": [COMMIT], "kwin_wayland": [MAIN], "python3": [GAME]}                 # the whole name here
    assert {f: d["calls"] for f, d in s["functions"].items()} == {IOCTL: 31, CHECK: 30, PREPARE: 12, PREPARE_FB: 12, PIN: 12, VALIDATE: 12, EVICT_ALLOC: 3, EVICT: 4, VRAM_NEW: 2}
    assert s["prepare_fb"]["calls"] == 12 and s["prepare_fb"]["duration_us"] is None and s["prepare_fb"]["most_evictions"] is None       # no ends, so no durations and no "below"
    assert {d["below_atomic_ioctl"] for d in s["functions"].values()} == {None} and {r["inside_prepare_fb"] for r in s["bo_move"]["by_task_and_placement"]} == {None}
    assert by(s["atomic_ioctl"]["by_task_and_result"], "task", "driver_check", "prepare_planes", "result") == {
        ("kwin_wayland", "0", False, "not known"): 14, ("DP-5", "0", True, "passed the check"): 12, ("DP-5", "-22", False, "check -22"): 3,
        ("DP-5", "not called", False, "not known"): 1, ("DP-5", "0", False, "not known"): 1}
    assert s["check_finish"]["by_result"] == {"-22": 3, "0": 27} and s["bo_move"]["by_placement"]["vram -> gtt"] == 2 and s["refused_checks"]["count"] == 3
    assert 'The tracer "function" records no ends' in analyze.table(s)


def test_moves_of_every_size_on_request(tmp_path):
    s = summary_of(scenario().graph(), tmp_path, bo_size=0)
    assert (s["bo_move"]["events"], s["bo_move"]["events_of_other_sizes"], s["bo_move"]["by_placement"]["vram -> gtt"]) == (8, 0, 5)
    assert "all sizes" in analyze.table(s)


def test_a_trace_with_lost_events_and_a_cut_begin_is_still_read(tmp_path):
    k = scenario()
    lines = k.graph(lost={95: 37}).splitlines(keepends=True)                                          # before the sixth commit, on its CPU
    cut = next(i for i, x in enumerate(lines) if "drm_atomic_helper_prepare_planes" in x)             # the trace begins inside the first commit
    s = summary_of("".join(lines[:4] + lines[cut + 1:]), tmp_path)
    assert s["lost_events"] == {"5": 37} and s["ends_without_begin"] >= 2 and s["lines_not_understood"] == 0
    assert s["atomic_ioctl"]["calls"] < 31 and s["atomic_ioctl"]["by_result"]["-22"] == 4
    assert "EVENTS WERE LOST" in analyze.table(s)
    lost_inside = [i for i, x in enumerate(lines) if "ttm_bo_evict_alloc [ttm]() {" in x][0]          # the buffer wraps while the pin is open: its end is taken for lost
    s = summary_of("".join(lines[:lost_inside + 1] + ["CPU:5 [LOST EVENTS]\n"] + lines[lost_inside + 1:]), tmp_path)
    assert s["lost_events"]["5"] >= 1 and s["calls_without_end"] >= 5 and s["ends_without_begin"] >= 1


def test_a_task_whose_name_the_kernel_forgot_keeps_it(tmp_path):
    k = scenario()
    text = k.graph()
    first, _, rest = text.partition("5000.05")
    assert ")   DP-5-1240    |" in rest
    s = summary_of(first + "5000.05" + rest.replace(")   DP-5-1240    |", ")   <...>-1240   |"), tmp_path)
    assert s["tasks"] == {"DP-5": [COMMIT], "kwin_wa": [MAIN], "python3": [GAME]} and s["atomic_ioctl"]["by_result"]["-22"] == 4


def test_the_tool_reads_packed_files_and_prints_json_and_a_table(tmp_path, capsys):
    text = scenario().graph()
    (tmp_path / "trace.txt").write_text(text)
    with lzma.open(tmp_path / "trace.txt.xz", "wt") as f:
        f.write(text)
    with gzip.open(tmp_path / "trace.txt.gz", "wt") as f:
        f.write(text)
    plain = analyze.analyze(tmp_path / "trace.txt")
    assert analyze.analyze(tmp_path / "trace.txt.xz") == plain == analyze.analyze(tmp_path / "trace.txt.gz")
    assert analyze.main([str(tmp_path / "trace.txt.xz")]) == 0
    out = capsys.readouterr().out
    head, _, table = out.partition("\n}\n")
    assert json.loads(head + "\n}") == plain and table.strip().startswith("trace.txt.xz: function_graph, with return values")
    for words in ("DP-5     -22                 no              -22     3", "DP-5     not called          no              -22     1", "results {'-12': 1, '0': 11}",
                  "ttm_bo_evict calls below one call (number: calls): {'0': 10, '1': 1, '3': 1}", "the most: 3 at 5000.080", "refused checks, tests and commits together (-22): 4; 4 came after a move off the card",
                  "python3  vram -> gtt     no                 1", "DP-5     gtt -> vram     yes                1", "amdgpu_dm_atomic_check_finish: 30 events; results {'-22': 3, '0': 27}"):
        assert words in table, words
    assert analyze.main([str(tmp_path / "trace.txt.gz"), "--json", str(tmp_path / "s.json")]) == 0
    out = capsys.readouterr().out
    assert out.startswith("trace.txt.gz: function_graph") and json.loads((tmp_path / "s.json").read_text()) == plain
    assert analyze.main([str(tmp_path / "none.txt")]) == 2 and "none.txt" in capsys.readouterr().err
    (tmp_path / "empty.txt").write_text("# tracer: nop\n#\n")
    assert analyze.main([str(tmp_path / "empty.txt")]) == 0 and "events only" in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------ trace.sh
@pytest.fixture(autouse=True)
def no_program_of_a_test_stays_behind(tmp_path):
    """A test that fails halfway may leave a stand-in program that never ends by itself. Whatever still names this test's folder in its command line is ended."""
    yield
    for pid in subprocess.run(["pgrep", "-f", f"{tmp_path}/"], capture_output=True, text=True).stdout.split():
        try:
            os.kill(int(pid), signal.SIGKILL)
        except ProcessLookupError:
            pass


MEM_TYPE = "amdgpu_dm_crtc_mem_type_changed"
FUNCTIONS = [IOCTL, CHECK, PREPARE, PREPARE_FB, MEM_TYPE, PIN, VALIDATE, EVICT_ALLOC, EVICT, VRAM_NEW]
ALL = "#### all functions enabled ####\n"
MOVE_FORMAT = """name: amdgpu_bo_move
ID: 1525
format:
\tfield:unsigned short common_type;\toffset:0;\tsize:2;\tsigned:0;
\tfield:unsigned char common_flags;\toffset:2;\tsize:1;\tsigned:0;
\tfield:unsigned char common_preempt_count;\toffset:3;\tsize:1;\tsigned:0;
\tfield:int common_pid;\toffset:4;\tsize:4;\tsigned:1;

\tfield:struct amdgpu_bo * bo;\toffset:8;\tsize:8;\tsigned:0;
\tfield:u64 bo_size;\toffset:16;\tsize:8;\tsigned:0;
\tfield:u32 new_placement;\toffset:24;\tsize:4;\tsigned:0;
\tfield:u32 old_placement;\toffset:28;\tsize:4;\tsigned:0;

print fmt: "bo=%p, from=%d, to=%d, size=%Ld", REC->bo, REC->old_placement, REC->new_placement, REC->bo_size
"""
OPTIONS = {"funcgraph-abstime": 0, "funcgraph-cpu": 1, "funcgraph-proc": 0, "funcgraph-duration": 1, "funcgraph-tail": 0, "funcgraph-retval": 0, "funcgraph-retval-hex": 0,
           "funcgraph-overhead": 1, "sleep-time": 1, "latency-format": 0, "context-info": 1}
THREADS = {1200: "kwin_wayland", 1240: "DP-5", 1250: "kwin_wayla:cs0", 1251: "kwin_wayla:sh0", 1260: "QDBusConnection"}


def write(folder: Path, files: dict) -> None:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)


def shim(folder: Path, name: str, body: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text("#!/bin/sh\n" + body)
    (folder / name).chmod(0o755)


class Stand:
    """Folders and programs that stand in for tracefs, /proc and the kernel's making and removing of a tracing instance. `fresh` is what a new instance holds; a test
    changes it before `trace.sh start`. A file that the kernel refuses to take a value for is a folder here: root can write every file, and no folder."""

    def __init__(self, tmp: Path):
        self.tmp, self.tracefs, self.proc, self.fresh, self.bin = tmp, tmp / "tracing", tmp / "proc", tmp / "fresh", tmp / "bin"
        self.instance = self.tracefs / "instances/tgos-ki82"
        (self.tracefs / "instances").mkdir(parents=True)
        write(self.tracefs, {"available_filter_functions": "".join(f"{f} [{MODULE[f]}]\n" for f in FUNCTIONS) + "ttm_bo_validate_other [ttm]\nschedule\n", "current_tracer": "nop\n",
                             "available_tracers": "function_graph function nop\n", "set_graph_function": ALL, "set_ftrace_filter": ALL, "set_ftrace_pid": "no pid\n", "tracing_on": "1\n",
                             "buffer_size_kb": "1410\n", "trace_clock": "[local] global counter uptime perf mono mono_raw boot tai\n", "max_graph_depth": "0\n", "trace": "# tracer: nop\n",
                             "events/enable": "0\n", "events/amdgpu/amdgpu_bo_move/enable": "0\n", "events/amdgpu/amdgpu_bo_move/filter": "none\n",
                             **{f"options/{k}": f"{v}\n" for k, v in OPTIONS.items()}, **{f"per_cpu/cpu{n}/stats": "entries: 0\n" for n in range(4)}})
        write(self.fresh, {"tracing_on": "1\n", "trace_clock": "[local] global counter uptime perf mono mono_raw boot tai\n", "buffer_size_kb": "1410\n", "current_tracer": "nop\n",
                           "available_tracers": "function_graph function nop\n", "set_ftrace_filter": ALL, "set_ftrace_pid": "no pid\n", "trace": scenario().graph(),
                           "events/enable": "0\n", "events/amdgpu_dm/amdgpu_dm_atomic_check_finish/enable": "0\n", "events/amdgpu_dm/amdgpu_dm_atomic_check_finish/filter": "none\n",
                           "events/amdgpu/amdgpu_bo_move/enable": "0\n", "events/amdgpu/amdgpu_bo_move/filter": "none\n", "events/amdgpu/amdgpu_bo_move/format": MOVE_FORMAT,
                           **{f"events/amdgpu_dm/amdgpu_dm_{x}_atomic_check/{f}": v for x in ("plane", "crtc") for f, v in (("enable", "0\n"), ("filter", "none\n"))},
                           **{f"options/{k}": f"{v}\n" for k, v in OPTIONS.items()},
                           **{f"per_cpu/cpu{n}/stats": f"entries: {100 + n}\noverrun: {n}\ncommit overrun: 0\nbytes: {5000 + n}\noldest event ts:  5000.000000\nnow ts:  5010.000000\n"
                                                         f"dropped events: {2 * n}\nread events: 0\n" for n in range(4)}})
        write(self.proc, {"meminfo": "MemTotal:       32000000 kB\nMemAvailable:   16000000 kB\n", "1200/comm": "kwin_wayland\n", "4000/comm": "python3\n", "4000/task/4000/comm": "python3\n",
                          **{f"1200/task/{tid}/comm": name + "\n" for tid, name in THREADS.items()}})
        mkdir, rmdir = shutil.which("mkdir"), shutil.which("rmdir")
        # The kernel fills a new instance with its files, and removes them with it; an instance that is in use stays.
        shim(self.bin, "mkdir", f'for last; do :; done\ncase "$last" in "$TRACEFS"/instances/*) {mkdir} "$@" && exec cp -r "$FRESH"/. "$last"/ ;; esac\nexec {mkdir} "$@"\n')
        shim(self.bin, "rmdir", f'case "$1" in "$TRACEFS"/instances/*) [ -e "$1/in-use" ] && {{ echo "rmdir: Device or resource busy" >&2; exit 1; }}\n'
                                f'exec {sys.executable} -c "import shutil, sys; shutil.rmtree(sys.argv[1])" "$1" ;; esac\nexec {rmdir} "$@"\n')
        self.env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "TRACEFS": str(self.tracefs), "PROC": str(self.proc), "FRESH": str(self.fresh)}
        self.env.pop("BO_SIZE", None)

    def trace(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(TOOLS / "trace.sh"), *args], env={**self.env, **env}, capture_output=True, text=True, timeout=60)

    def got(self, name: str) -> str:
        return (self.instance / name).read_text().strip()

    def outside(self) -> dict:
        """Every file of the stand-in tracefs that is not the instance's: the global tracer and its settings."""
        return {str(p.relative_to(self.tracefs)): p.read_text() for p in sorted(self.tracefs.rglob("*")) if p.is_file() and self.instance not in p.parents}

    def refuses(self, name: str) -> None:
        (self.fresh / name).unlink()
        (self.fresh / name).mkdir()


@pytest.fixture
def stand(tmp_path):
    return Stand(tmp_path)


def test_trace_start_records_in_an_instance_of_its_own_and_leaves_the_global_tracer_alone(stand):
    before = stand.outside()
    r = stand.trace("start")
    assert r.returncode == 0 and r.stderr == "", r
    assert stand.outside() == before                                          # nothing of the global tracer was written, set_graph_function included
    assert (stand.got("tracing_on"), stand.got("trace_clock"), stand.got("buffer_size_kb"), stand.got("current_tracer")) == ("1", "mono", "16384", "function_graph")
    assert stand.got("set_ftrace_filter").split() == FUNCTIONS                # and not ttm_bo_validate_other, which only begins like one of them
    assert stand.got("set_ftrace_pid").split() == ["1200", "1240", "1260"]    # KWin's own threads; Mesa's, with a colon in the name, are left out
    assert {k: stand.got(f"options/{k}") for k in OPTIONS} == {**{k: str(v) for k, v in OPTIONS.items()}, "funcgraph-abstime": "1", "funcgraph-proc": "1", "funcgraph-tail": "1", "funcgraph-retval": "1"}
    assert stand.got("events/amdgpu_dm/amdgpu_dm_atomic_check_finish/enable") == "1" and stand.got("events/amdgpu/amdgpu_bo_move/enable") == "1"
    assert stand.got("events/amdgpu/amdgpu_bo_move/filter") == "bo_size == 33423360" and stand.got("events/enable") == "0"
    assert stand.got("events/amdgpu_dm/amdgpu_dm_plane_atomic_check/enable") == "1" and stand.got("events/amdgpu_dm/amdgpu_dm_crtc_atomic_check/enable") == "1"
    assert "IS MISSING" not in r.stdout
    for words in ("tracer function_graph, return values: yes, functions: 10 of 10", "threads of kwin_wayland: 3 recorded, 2 of Mesa left out", "(bo_size == 33423360)",
                  "buffer: 16384 KiB for each of 4 CPUs, clock mono"):
        assert words in r.stdout, r.stdout
    assert stand.trace("status").returncode == 0


def test_trace_start_takes_the_buffer_size_the_picture_size_and_the_events_own_name_for_it(stand):
    (stand.fresh / "events/amdgpu/amdgpu_bo_move/format").write_text(MOVE_FORMAT.replace("bo_size", "size_bytes"))
    r = stand.trace("start", "4096", BO_SIZE="8294400")
    assert r.returncode == 0 and stand.got("buffer_size_kb") == "4096" and stand.got("events/amdgpu/amdgpu_bo_move/filter") == "size_bytes == 8294400"
    for args, env in ((("start", "100"), {}), (("start", "16M"), {}), (("start", "300000"), {}), (("start",), {"BO_SIZE": "4k"}), (("begin",), {}), ((), {})):
        r = stand.trace(*args, **env)
        assert r.returncode == 2 and r.stderr.startswith("trace.sh: "), (args, r)
    assert stand.got("buffer_size_kb") == "4096"                              # the refused calls did not touch the instance that runs


def test_trace_start_without_return_values_when_the_kernel_has_no_such_option(stand):
    for name in ("funcgraph-retval", "funcgraph-retval-hex", "funcgraph-tail"):
        (stand.fresh / "options" / name).unlink()
    r = stand.trace("start")
    assert r.returncode == 0 and "tracer function_graph, return values: no" in r.stdout and not (stand.instance / "options/funcgraph-retval").exists()
    assert stand.got("current_tracer") == "function_graph" and stand.got("options/funcgraph-proc") == "1"


def test_trace_start_falls_back_to_the_function_tracer_and_then_to_the_events_alone(stand):
    (stand.fresh / "available_tracers").write_text("function nop\n")
    r = stand.trace("start")
    assert r.returncode == 0 and stand.got("current_tracer") == "function" and stand.got("set_ftrace_filter").split() == FUNCTIONS and stand.got("tracing_on") == "1"
    assert "the tracer function_graph cannot be used in an instance on this kernel" in r.stdout and "FALLBACK: the tracer 'function'" in r.stdout
    assert "tracer function, return values: no" in r.stdout and stand.got("events/amdgpu/amdgpu_bo_move/enable") == "1"
    stand.refuses("current_tracer")                                           # no tracer can be chosen at all
    (stand.fresh / "available_tracers").write_text("function_graph function nop\n")
    r = stand.trace("start")
    assert r.returncode == 0 and "NO FUNCTION TRACER: only the tracepoints are recorded" in r.stdout and "tracer nop" in r.stdout
    assert stand.got("tracing_on") == "1" and stand.got("events/amdgpu_dm/amdgpu_dm_atomic_check_finish/enable") == "1"


def test_trace_start_falls_back_when_function_graph_cannot_show_the_columns_that_the_analysis_reads(stand):
    (stand.fresh / "options/funcgraph-proc").unlink()                         # this kernel's instances have no such option
    r = stand.trace("start")
    assert r.returncode == 0 and stand.got("current_tracer") == "function" and "the option funcgraph-proc is not there" in r.stdout
    assert "cannot show the time, the CPU and the task in an instance" in r.stdout and "FALLBACK: the tracer 'function'" in r.stdout and "tracer function, return values: no" in r.stdout
    stand.refuses("options/funcgraph-abstime")                                # or it does not take one
    (stand.fresh / "options/funcgraph-proc").write_text("0\n")
    r = stand.trace("start")
    assert r.returncode == 0 and stand.got("current_tracer") == "function" and "the option funcgraph-abstime could not be set to 1" in r.stdout


def test_trace_start_takes_a_kernel_that_has_two_functions_of_one_name(stand):
    """The kernel lists every function that a name matches, so it may list more lines than names were written. That is no refusal; fewer lines are one (the next test)."""
    grep = shutil.which("grep")
    shim(stand.bin, "grep", f'[ "$1" = "-vc" ] && {{ echo $(($({grep} "$@") + 1)); exit 0; }}\nexec {grep} "$@"\n')
    r = stand.trace("start")
    assert r.returncode == 0 and stand.got("current_tracer") == "function_graph" and "functions: 10 of 10" in r.stdout, r


def test_trace_start_refuses_when_the_kernel_took_the_write_and_no_function(stand):
    """Then the tracer would record every function of the kernel, in KWin's threads."""
    before = stand.outside()
    (stand.fresh / "set_ftrace_filter").unlink()
    (stand.fresh / "set_ftrace_filter").symlink_to("/dev/null")              # takes every write, and holds nothing afterwards
    r = stand.trace("start")
    assert r.returncode == 4 and "the list of functions was not taken (set_ftrace_filter)" in r.stderr and not stand.instance.exists() and stand.outside() == before


def test_trace_start_records_every_move_when_the_filter_is_refused_and_says_so(stand):
    stand.refuses("events/amdgpu/amdgpu_bo_move/filter")
    r = stand.trace("start")
    assert r.returncode == 0 and "NOT FILTERED: every buffer of every size is recorded" in r.stdout and stand.got("events/amdgpu/amdgpu_bo_move/enable") == "1"
    shutil.rmtree(stand.fresh / "events/amdgpu_dm")
    r = stand.trace("start")
    assert r.returncode == 0 and "amdgpu_dm/amdgpu_dm_atomic_check_finish IS MISSING" in r.stdout
    assert "amdgpu_dm/amdgpu_dm_plane_atomic_check IS MISSING; amdgpu_dm/amdgpu_dm_crtc_atomic_check IS MISSING" in r.stdout and stand.got("tracing_on") == "1"


def test_trace_start_leaves_out_functions_that_this_kernel_cannot_trace(stand):
    have = stand.tracefs / "available_filter_functions"
    have.write_text("".join(x + "\n" for x in have.read_text().splitlines() if x.split()[0] not in (EVICT, VRAM_NEW)))
    r = stand.trace("start")
    assert r.returncode == 0 and f"not traceable on this kernel and left out: {EVICT} {VRAM_NEW}" in r.stdout and "functions: 8 of 10" in r.stdout
    assert stand.got("set_ftrace_filter").split() == [f for f in FUNCTIONS if f not in (EVICT, VRAM_NEW)]
    have.write_text("schedule\n")
    r = stand.trace("start")
    assert r.returncode == 0 and "none of the functions can be traced" in r.stdout and stand.got("current_tracer") == "nop" and stand.got("set_ftrace_filter") == ALL.strip()


@pytest.mark.parametrize("broken, code", [("set_ftrace_filter", 4), ("set_ftrace_pid", 4), ("buffer_size_kb", 4), ("trace_clock", 4), ("tracing_on", 4)])
def test_trace_start_that_fails_halfway_removes_its_instance(stand, broken, code):
    before = stand.outside()
    stand.refuses(broken)
    r = stand.trace("start")
    assert r.returncode == code and r.stderr.startswith("trace.sh: "), r
    assert not stand.instance.exists() and stand.outside() == before and stand.trace("status").returncode == 1


def test_trace_start_refuses_without_the_compositor_and_with_too_large_a_buffer(stand):
    r = stand.trace("start", COMPOSITOR="kwin_x11")
    assert r.returncode == 3 and "no process named kwin_x11 runs" in r.stderr and not stand.instance.exists()
    (stand.proc / "meminfo").write_text("MemAvailable:   262143 kB\n")       # 4 CPUs * 16384 KiB is one KiB more than a quarter of it
    r = stand.trace("start")
    assert r.returncode == 5 and "more than a quarter of the free memory" in r.stderr and not stand.instance.exists()
    (stand.proc / "meminfo").write_text("MemAvailable:   262144 kB\n")
    assert stand.trace("start").returncode == 0
    shutil.rmtree(stand.tracefs / "instances")
    assert stand.trace("start").returncode == 2


def test_trace_start_removes_an_instance_that_an_earlier_run_left(stand):
    assert stand.trace("start", "2048").returncode == 0
    (stand.instance / "left-by-the-earlier-run").write_text("")
    r = stand.trace("start")
    assert r.returncode == 0 and "the instance exists already" in r.stdout and not (stand.instance / "left-by-the-earlier-run").exists() and stand.got("buffer_size_kb") == "16384"
    (stand.instance / "in-use").write_text("")                                # the kernel does not let go of it
    r = stand.trace("start")
    assert r.returncode == 4 and "the old instance could not be removed" in r.stderr


def test_trace_stop_writes_the_trace_and_the_setup_and_removes_the_instance(stand, tmp_path):
    before = stand.outside()
    assert stand.trace("stop", str(tmp_path / "out")).returncode == 1 and not (tmp_path / "out").exists()          # nothing was started
    assert stand.trace("stop").returncode == 2
    assert stand.trace("start").returncode == 0
    r = stand.trace("stop", str(tmp_path / "out"))
    assert r.returncode == 0 and r.stderr == "" and not stand.instance.exists() and stand.outside() == before, r
    assert "all CPUs: entries=406 overrun=6 dropped_events=12" in r.stdout and "the instance is removed" in r.stdout
    assert lzma.open(tmp_path / "out/trace.txt.xz", "rt").read() == scenario().graph()
    setup = (tmp_path / "out/trace-setup.txt").read_text()
    for words in (f"kernel: {os.uname().release}", "instance: instances/tgos-ki82", "tracer: function_graph", "clock: mono", "buffer_size_kb: 16384", "  funcgraph-retval=1", "  funcgraph-abstime=1",
                  "  sleep-time=1", f"  {EVICT_ALLOC}\n", "threads (set_ftrace_pid): 1200 1240 1260", "  1240 DP-5", "  1250 kwin_wayla:cs0",
                  "event amdgpu/amdgpu_bo_move: enable=1 filter=bo_size == 33423360", "event amdgpu_dm/amdgpu_dm_atomic_check_finish: enable=1 filter=none", "event amdgpu_dm/amdgpu_dm_plane_atomic_check: enable=1 filter=none",
                  "  cpu3 entries=103 overrun=3 commit_overrun=0 dropped_events=6 bytes=5003", "all CPUs: entries=406 overrun=6 dropped_events=12"):
        assert words in setup, words
    assert analyze.analyze(tmp_path / "out/trace.txt.xz")["atomic_ioctl"]["by_result"]["-22"] == 4          # what stop wrote is what analyze.py reads
    assert stand.trace("status").returncode == 1


@pytest.mark.skipif(os.getuid() != 0, reason="only root can give a file away")
def test_called_through_sudo_the_tools_give_their_files_to_the_caller_and_nothing_else(stand, tmp_path):
    """sudo names the caller in SUDO_UID and SUDO_GID. A folder that was there before stays whose it was."""
    owner = lambda p: (p.stat().st_uid, p.stat().st_gid)
    (tmp_path / "was-there").mkdir()
    (tmp_path / "was-there/other.txt").write_text("")
    for out in (tmp_path / "was-there", tmp_path / "new/folder"):
        assert stand.trace("start").returncode == 0
        r = stand.trace("stop", str(out), SUDO_UID="12345", SUDO_GID="23456")
        assert r.returncode == 0 and owner(out / "trace.txt.xz") == owner(out / "trace-setup.txt") == (12345, 23456), r
    assert owner(tmp_path / "was-there") == owner(tmp_path / "was-there/other.txt") == owner(tmp_path / "new") == (0, 0) and owner(tmp_path / "new/folder") == (12345, 23456)
    b = Burst(tmp_path)
    b.env |= {"SUDO_UID": "12345", "SUDO_GID": "23456"}
    code, out, err = b.run("0.2")
    assert code == 0 and {owner(p) for p in (b.out, b.out / "atomic-debug.txt.xz", b.out / "atomic-debug-info.txt")} == {(12345, 23456)} and owner(b.debug) == (0, 0)


def test_trace_stop_packs_with_gzip_where_there_is_no_xz(stand, tmp_path):
    rest = tmp_path / "rest"
    rest.mkdir()
    for folder in reversed(os.environ["PATH"].split(":")):
        for program in Path(folder).glob("*") if Path(folder).is_dir() else ():
            if program.name != "xz" and not (rest / program.name).is_symlink():
                (rest / program.name).symlink_to(program.resolve())
    env = {"PATH": f"{stand.bin}:{rest}"}
    assert stand.trace("start", **env).returncode == 0
    r = stand.trace("stop", str(tmp_path / "out"), **env)
    assert r.returncode == 0 and not (tmp_path / "out/trace.txt.xz").exists() and gzip.open(tmp_path / "out/trace.txt.gz", "rt").read() == scenario().graph()


def test_trace_stop_says_so_when_the_instance_stays_or_the_trace_is_lost(stand, tmp_path):
    assert stand.trace("start").returncode == 0
    (stand.instance / "in-use").write_text("")
    r = stand.trace("stop", str(tmp_path / "a"))
    assert r.returncode == 4 and "THE INSTANCE COULD NOT BE REMOVED" in r.stderr and stand.got("tracing_on") == "0" and (tmp_path / "a/trace.txt.xz").exists()
    (stand.instance / "in-use").unlink()
    (stand.instance / "trace").unlink()
    r = stand.trace("stop", str(tmp_path / "b"))
    assert r.returncode == 6 and "THE TRACE COULD NOT BE WRITTEN" in r.stdout and not stand.instance.exists()


# ------------------------------------------------------------------------------------------------ debugburst.sh
class Burst:
    """A file that stands in for /sys/module/drm/parameters/debug, and a dmesg that writes every 20 ms what that file holds: its lines show when the value was set."""

    def __init__(self, tmp: Path, old: str = "0"):
        self.debug, self.out, self.bin = tmp / "debug", tmp / "burst", tmp / "burstbin"
        self.debug.write_text(old + "\n")
        shim(self.bin, "dmesg", '[ "$*" = "--follow-new" ] || { echo "dmesg: unknown option $*" >&2; exit 1; }\n'
                                'while :; do echo "[ 5000.000000] [drm:drm_atomic_check_only] checking $(cat "$DRM_DEBUG_FILE")"; sleep 0.02; done\n')
        self.env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "DRM_DEBUG_FILE": str(self.debug)}

    def start(self, *args: str) -> subprocess.Popen:
        return subprocess.Popen(["bash", str(TOOLS / "debugburst.sh"), str(self.out), *args], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)

    def run(self, *args: str) -> tuple[int, str, str]:
        p = self.start(*args)
        out, err = p.communicate(timeout=30)
        return p.returncode, out, err

    def value(self) -> str:
        return self.debug.read_text().strip()

    def is_set(self) -> bool:
        return self.value() == "0x10"

    def lines(self) -> list[str]:
        return lzma.open(self.out / "atomic-debug.txt.xz", "rt").read().splitlines()


def until(what, seconds: float = 10) -> bool:
    end = time.monotonic() + seconds
    while not what():
        if time.monotonic() > end:
            return False
        time.sleep(0.01)
    return True


def readers(folder: Path) -> list[str]:
    """The stand-in dmesg programs of this folder that still run."""
    return subprocess.run(["pgrep", "-f", f"{folder}/dmesg"], capture_output=True, text=True).stdout.split()


def test_debugburst_sets_the_value_for_the_time_keeps_the_lines_and_puts_the_old_value_back(tmp_path):
    b = Burst(tmp_path, "0x4")
    code, out, err = b.run("0.5")
    assert (code, err) == (0, "") and b.value() == "0x4" and f"{b.debug} is 0x4 again, as before" in out, (out, err)
    lines = b.lines()
    values = [x.split()[-1] for x in lines]
    assert values[0] == "0x4" and values[-1] == "0x4" and 10 <= values.count("0x10") <= 40              # the reader ran before and after; 0.5 s are 25 lines
    assert "".join("s" if v == "0x10" else "-" for v in values).strip("-").count("-") == 0             # one stretch, and the old value on both sides of it
    info = dict(x.split(": ", 1) for x in (b.out / "atomic-debug-info.txt").read_text().splitlines())
    assert info["seconds asked"] == "0.5" and 0.5 <= float(info["seconds with the value set"]) < 0.9 and info["value set"] == "0x10; value before and after: 0x4" and info["put back"] == "yes"
    assert int(info["lines kept"]) == len(lines) and int(info["lines of the atomic category among them (with '[drm:')"]) == len(lines) and f"{len(lines)} lines kept" in out
    assert sorted(p.name for p in b.out.iterdir()) == ["atomic-debug-info.txt", "atomic-debug.txt.xz"] and until(lambda: not readers(b.bin), 3)
    assert not subprocess.run(["pgrep", "-f", f"guard .* {b.debug}"], capture_output=True, text=True).stdout          # the guard was ended, so it writes nothing later


def test_debugburst_default_time_and_its_limits(tmp_path):
    b = Burst(tmp_path)
    for seconds in ("5.01", "6", "60", "0", "-1", "1e3", "abc", "1.5.5", "."):
        code, out, err = b.run(seconds)
        assert code == 2 and err.startswith("debugburst.sh: the time has to be") and b.value() == "0" and not b.out.exists(), (seconds, code, err)
    assert subprocess.run(["bash", str(TOOLS / "debugburst.sh")], env=b.env, capture_output=True).returncode == 2
    code, out, err = b.run()
    assert code == 0 and "seconds asked: 1.5\n" in (b.out / "atomic-debug-info.txt").read_text() and b.value() == "0"


def test_debugburst_changes_nothing_without_a_reader_or_without_the_file(tmp_path):
    b = Burst(tmp_path)
    shim(b.bin, "dmesg", 'echo "dmesg: read kernel buffer failed: Operation not permitted" >&2; exit 1\n')
    code, out, err = b.run("1")
    assert code == 3 and "dmesg --follow-new did not stay: dmesg: read kernel buffer failed" in err and b.value() == "0" and not b.out.exists()
    b.debug.unlink()
    code, out, err = b.run("1")
    assert code == 3 and "cannot be written" in err and not b.debug.exists()
    b.debug.write_text("")
    code, out, err = b.run("1")
    assert code == 3 and "its old value is not known, so nothing is changed" in err and b.debug.read_text() == ""


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_debugburst_puts_the_value_back_at_once_when_it_is_stopped(tmp_path, sig):
    b = Burst(tmp_path, "0x2")
    p = b.start("5")
    assert until(b.is_set)
    naps = lambda: subprocess.run(["pgrep", "-P", str(p.pid), "-x", "sleep"], capture_output=True, text=True).stdout.split()
    assert until(naps) and all(os.readlink(f"/proc/{n}/fd/1") == os.readlink(f"/proc/{n}/fd/2") == "/dev/null" for n in naps())      # one left over holds no pipe open
    began = time.monotonic()
    os.kill(p.pid, sig)
    out, err = p.communicate(timeout=10)
    assert p.returncode == 130 and b.value() == "0x2" and time.monotonic() - began < 2 and "is 0x2 again, as before" in out, (p.returncode, out, err)
    assert until(lambda: not readers(b.bin), 3)                                    # the reader of the kernel's log is ended too


def test_debugburst_killed_outright_still_gets_the_value_back(tmp_path):
    b = Burst(tmp_path, "0x2")
    p = b.start("0.4")
    assert until(b.is_set)
    p.kill()                                                                  # SIGKILL: no trap runs
    p.wait(5)
    assert b.is_set()
    assert until(lambda: b.value() == "0x2", 6)                               # the guard, 3 s after the time
    assert until(lambda: not readers(b.bin), 4)                                    # and the reader ends by itself, 5 s after the time


# ------------------------------------------------------------------------------------------------ run-on-pc.sh
REPO = TOOLS.parent.parent.parent.parent
VRAMFULL_STUB = r'''
import json, os, signal, sys, time
from pathlib import Path
state = Path(os.environ["STATE"])
def log(word):
    with open(state / "calls", "a") as f:
        f.write(f"{time.time():.4f} {word} vramfull {' '.join(sys.argv[1:])}\n")
what, args = sys.argv[1], sys.argv[2:]
if what == "check":
    print(json.dumps({"region": "drm/0000:03:00.0/vram", "capacity": 17095983104, "session.slice dmem.low": 0, "app.slice dmem.low": 0, "vram": 1234567}, indent=1))
    print("Wine or Proton is running." if (state / "check-fails").exists() else "A run could start.")
    sys.exit(int((state / "check-fails").exists()))
if what == "report":
    print(f"report of {Path(args[0]).name}: {len(list(Path(args[0]).glob('*/result.json')))} turn")
    sys.exit(0)
out, seconds = Path(args[args.index("--out") + 1]), float(args[args.index("--seconds") + 1])
stop = []
signal.signal(signal.SIGTERM, lambda *a: stop.append(1))
log("begin")
if (state / "cannot-run").exists():
    print("vramfull: 60% of the card's memory is in use already.", file=sys.stderr)
    log("end")
    sys.exit(2)
(out / "00-A").mkdir(parents=True)
(out / "00-A/load.csv").write_text("# t,mib\n")
print("the turn's files are in /var/home/alice/tgos/out, written by alice on alices-pc; see /home/alice/notes", flush=True)
if (state / "inside-a-word").exists():
    (out / "00-A/notes.txt").write_text("without malice\n")
end = time.monotonic() + (seconds if "--only" in args else float(os.environ["STUB_SECONDS"]))
while time.monotonic() < end and not stop:
    time.sleep(0.02)
(out / "00-A/result.json").write_text(json.dumps({"arm": "A", "stopped": "somebody ended the test" if stop else None, "xwayland_ended": int((state / "xwayland-in-journal").exists())}, indent=1) + "\n")
log("end")
sys.exit(130 if stop else int((state / "void").exists()))
'''
GEM_INFO = "pid     1200 command kwin_wayland:\n\t0x00000001:     33423360 byte VRAM CPU_ACCESS_REQUIRED\npid     1300 command Xwayland:\npid     2000 command alice-game:\npid     2001 command kwin_wayland:\n"


class Desk(Stand):
    """The stand-ins of `Stand` and `Burst`, and a desktop: sudo, loginctl, journalctl, pgrep, the account's and the PC's name, /sys, and a vramfull.py that only writes
    what it was asked. `state` holds what the stand-ins answer, and `calls` what was called, with the time of its begin and end."""

    def __init__(self, tmp: Path):
        super().__init__(tmp)
        burst = Burst(tmp)
        self.debug, self.state, self.sys, self.out, self.calls = burst.debug, tmp / "state", tmp / "sys", tmp / "out", tmp / "state/calls"
        write(self.state, {"sessions": f"     7 {os.getuid()} alice seat0 tty2\n    c3 {os.getuid()} alice - -\n     2 4242 other seat0 tty1\n", "pids-kwin_wayland": "1200\n", "pids-Xwayland": "1300\n",
                           "session-7": "Type=wayland\nClass=user\nActive=yes\nLockedHint=no\n", "session-c3": "Type=tty\nClass=user\nActive=yes\nLockedHint=no\n",
                           "session-2": "Type=wayland\nClass=user\nActive=no\nLockedHint=yes\n", "calls": "",
                           "journal": "kwin_wayland_drm: Atomic commit failed: Invalid argument\nkwin_wayland_drm: Atomic commit failed: Invalid argument\nkwin_wayland_drm: Atomic commit failed: Cannot allocate memory\n"})
        write(self.sys, {"class/drm/card1-DP-5/status": "connected\n", "class/drm/card1-DP-5/dpms": "On\n", "class/drm/card1-HDMI-A-1/status": "disconnected\n", "class/drm/card1-HDMI-A-1/dpms": "Off\n",
                         "kernel/debug/dri/0000:03:00.0/amdgpu_gem_info": GEM_INFO})
        (tmp / "stub.py").write_text(VRAMFULL_STUB)
        (tmp / "run").mkdir()
        shim(self.bin, "sudo", '[ "$1" = "-n" ] || { echo "sudo would ask" >&2; exit 1; }\nshift\n[ -e "$STATE/no-sudo" ] && { echo "sudo: a password is required" >&2; exit 1; }\n'
                               'echo "$(date +%s.%N) begin sudo $*" >>"$STATE/calls"\n"$@"\ncode=$?\necho "$(date +%s.%N) end sudo $*" >>"$STATE/calls"\nexit $code\n')
        shim(self.bin, "loginctl", 'case "$1" in list-sessions) cat "$STATE/sessions" ;; show-session) cat "$STATE/session-$2" ;; *) exit 1 ;; esac\n')
        shim(self.bin, "journalctl", 'cat "$STATE/journal"\n')
        shim(self.bin, "pgrep", 'case "$3" in -x) cat "$STATE/pids-$4" 2>/dev/null || exit 1 ;; -f) cat "$STATE/pids-vramfull" 2>/dev/null || exit 1 ;; *) exit 2 ;; esac\n')
        shim(self.bin, "id", f'[ "$1" = "-un" ] && {{ echo alice; exit 0; }}\nexec {shutil.which("id")} "$@"\n')
        shim(self.bin, "uname", f'[ "$1" = "-n" ] && {{ echo alices-pc; exit 0; }}\nexec {shutil.which("uname")} "$@"\n')
        shutil.copy(burst.bin / "dmesg", self.bin / "dmesg")
        self.env |= {"STATE": str(self.state), "SYS": str(self.sys), "VRAMFULL": f"{sys.executable} {tmp / 'stub.py'}", "DRM_DEBUG_FILE": str(self.debug), "HOME": "/var/home/alice",
                     "XDG_RUNTIME_DIR": str(tmp / "run"), "IDLE_SECONDS": "0.2", "S": "4", "BURST": "0.3", "STUB_SECONDS": "0.3",
                     "PLAN": "heavy", "HEAVY_I_KNOW": "yes"}          # the first plan; the gentle one, which is the default, is tested in test_ki82_gentle_run.py
        for name in ("R", "M", "R2", "TRACE_KIB", "TRACE_BO_SIZE", "GENTLE_ARGS", "VRAMGENTLE", "GEMWATCH_SECONDS", "GEMWATCH_WAIT"):
            self.env.pop(name, None)

    def start(self, *args: str, cwd: Path = REPO, **env: str) -> subprocess.Popen:
        return subprocess.Popen(["bash", str(TOOLS / "run-on-pc.sh"), *(args or (str(self.out),))], cwd=cwd, env={**self.env, **env}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                start_new_session=True)

    def run(self, *args: str, **kw) -> tuple[int, str, str]:
        p = self.start(*args, **kw)
        out, err = p.communicate(timeout=120)
        return p.returncode, out, err

    def called(self, word: str = "begin") -> list[str]:
        """What was called, in order, without the folders: 'sudo trace.sh start 16384', 'vramfull run --tearing ...'."""
        short = lambda x: x.replace(str(self.out), "OUT").replace(f"env BO_SIZE=33423360 bash {TOOLS}/", "").replace(f"python3 -I {TOOLS}/", "").replace(str(self.sys), "SYS")
        return [short(x.split(" ", 2)[2]) for x in self.calls.read_text().splitlines() if x.split(" ", 2)[1] == word]

    def spans(self) -> list[tuple[float, float, str]]:
        """(begin, end, what) of every call."""
        open_, out = {}, []
        for line in self.calls.read_text().splitlines():
            t, word, what = line.split(" ", 2)
            if word == "begin":
                open_[what] = float(t)
            else:
                out.append((open_.pop(what), float(t), what))
        assert not open_, open_
        return sorted(out)

    def summary(self) -> str:
        return (self.out / "SUMMARY.txt").read_text()


@pytest.fixture
def desk(tmp_path):
    return Desk(tmp_path)


GEM = "sudo gemwatch.py dump --debugfs SYS/kernel/debug"                     # root reads the kernel's list of buffers, each card's once
END = ["sudo trace.sh status", GEM, "sudo trace.sh status"]                  # is an instance left? the readings after; and once more at the very end
WHOLE = ["sudo true", "sudo trace.sh start 16384", "sudo trace.sh stop OUT/raw/idle", GEM,
         "sudo trace.sh start 16384", "vramfull run --tearing --runs 3 --seconds 4 --over-mib 512 --out OUT/tearing", "sudo trace.sh stop OUT/raw/tearing",
         "sudo trace.sh start 16384", "vramfull run --runs 2 --seconds 4 --over-mib 512 --out OUT/vsync", "sudo trace.sh stop OUT/raw/vsync",
         "sudo trace.sh start 16384", "vramfull run --tearing --only A --runs 1 --seconds 4 --over-mib 512 --out OUT/debug", "sudo debugburst.sh OUT/raw/debug 0.3", "sudo trace.sh stop OUT/raw/debug",
         *END]


def test_the_whole_experiment_one_thing_after_the_other(desk):
    outside = desk.outside()
    code, out, err = desk.run()
    assert (code, err) == (0, ""), (out, err, (desk.out / "log.txt").read_text())
    assert desk.called() == WHOLE
    spans = desk.spans()
    burst = next(x for x in spans if "debugburst.sh" in x[2])
    debug = next(x for x in spans if "--only A" in x[2])
    # The debug lines were taken in the turn's middle: begun two seconds after the filling began, of four. On a loaded machine they begin later and may end after the turn; the
    # script waits for them before the trace is written (the loop below), so only their begin has to lie inside the turn.
    assert debug[0] + 2 <= burst[0] < debug[1]
    for a, b in zip(spans, spans[1:]):
        assert a[1] <= b[0] or (a, b) == (debug, burst), (a, b)               # nothing else ran beside anything
    assert not desk.instance.exists() and desk.outside() == outside and desk.debug.read_text() == "0\n"
    s = desk.summary()
    for words in ("Settings: R=3 S=4 M=512 R2=2 BURST=0.3 TRACE_KIB=16384 BO_SIZE=33423360", "End: all steps ran", "raw/ is NOT for publication before somebody has looked at it",
                  "KWin: pids before '1200', after '1200'. Xwayland: pids before '1300', after '1300'.", '"commit_failed": 3', '"commit_invalid": 2', '"commit_nomem": 1', '"vram": 1234567',
                  "report of tearing: 1 turn", "report of vsync: 1 turn", "report of debug: 1 turn", "kernel trace of idle: tracer: function_graph; all CPUs: entries=406 overrun=6 dropped_events=12",
                  "kernel trace of debug: tracer: function_graph", "refused checks, tests and commits together (-22): 4; 4 came after a move off the card", "the kernel's atomic debug lines:", "  put back: yes",
                  "publish/: home folders, the account's name and the PC's name were replaced by ~, <user> and <host>; no file has them any more."):
        assert words in s, words
    assert s.count("function_graph, with return values") == 4 and s.count("vramfull.py check") == 2
    before = (desk.out / "raw/before.txt").read_text()
    assert "      2 kwin_wayland\n" in before and "      1 alice-game\n" in before and "2000" not in before and "kwin_wayland: pids 1200\nXwayland: pids 1300\n" in before
    numbered = "the programs with buffers, by number and without names"
    after = (desk.out / "raw/after.txt").read_text()
    assert before.split("\n", 2)[2].split(numbered)[0] == after.split("\n", 2)[2].split(numbered)[0] and numbered in before and numbered in after
    assert "the kernel's debug value (drm.debug): 0\n" in before and "The kernel's debug value (drm.debug) before: 0; after: 0\n" in s
    raw = sorted(str(p.relative_to(desk.out / "raw")) for p in (desk.out / "raw").rglob("*") if p.is_file())
    assert raw == ["after.txt", "before.txt", "debug/atomic-debug-info.txt", "debug/atomic-debug.txt.xz", "debug/trace-setup.txt", "debug/trace.txt.xz",
                   "gem-info-after.txt", "gem-info-before.txt", "idle/trace-setup.txt", "idle/trace.txt.xz", "programs-after.txt", "programs-before.txt", "task-names.txt",
                   "tearing/trace-setup.txt", "tearing/trace.txt.xz", "vsync/trace-setup.txt", "vsync/trace.txt.xz"]
    assert json.loads((desk.out / "analysis/tearing.json").read_text())["atomic_ioctl"]["by_result"]["-22"] == 4
    # What may be published: everything but raw/, with the setups of the traces, and no name in it.
    published = {str(p.relative_to(desk.out / "publish")): p.read_text() for p in (desk.out / "publish").rglob("*") if p.is_file()}
    assert sorted(published) == sorted(["SUMMARY.txt", "log.txt", "debug.log", "tearing.log", "vsync.log", *(f"analysis/{n}.{e}" for n in ("idle", "tearing", "vsync", "debug") for e in ("json", "txt")),
                                        *(f"{n}/{f}" for n in ("tearing", "vsync", "debug") for f in ("00-A/load.csv", "00-A/result.json", "report.txt", "trace-setup.txt")),
                                        "idle/trace-setup.txt", "debug/atomic-debug-info.txt"])
    assert "written by alice on alices-pc" in (desk.out / "tearing.log").read_text()
    assert published["tearing.log"] == "the turn's files are in ~/tgos/out, written by <user> on <host>; see ~/notes\n"
    assert not any("alice" in text for text in published.values()) and published["SUMMARY.txt"].endswith("no file has them any more.\n")
    assert "alice" not in s                                                   # the summary beside raw/ names nobody either: it has no line of a program's output


def test_a_file_with_a_name_inside_a_longer_word_is_not_published(desk):
    (desk.state / "inside-a-word").write_text("")
    code, out, err = desk.run()
    assert code == 0 and (desk.out / "tearing/00-A/notes.txt").exists() and not list((desk.out / "publish").rglob("notes.txt"))
    assert "Held back, because a name was left inside a longer word: debug/00-A/notes.txt, tearing/00-A/notes.txt, vsync/00-A/notes.txt." in desk.summary()
    assert not any("alice" in p.read_text() for p in (desk.out / "publish").rglob("*") if p.is_file())


@pytest.mark.parametrize("broken, code, words", [
    ("check-fails", 10, "vramfull.py check does not pass:"), ("no-sudo", 11, "'sudo -n true' does not work"), ("locked", 12, "the session is locked"), ("other-seat", 12, "not the active one"),
    ("no-session", 12, "no graphical session"), ("screen-off", 12, "no connected screen is on"), ("no-kwin", 12, "kwin_wayland does not run"), ("running", 13, "vramfull.py is running already"),
    ("out-exists", 2, "exists already"), ("elsewhere", 2, "run this from the repository's root"), ("letters", 2, "have to be whole numbers"), ("no-out", 2, "usage:")])
def test_nothing_is_started_when_a_precondition_fails(desk, tmp_path, broken, code, words):
    args, cwd, env = (), REPO, {}
    if broken in ("check-fails", "no-sudo"):
        (desk.state / broken).write_text("")
    elif broken in ("locked", "other-seat"):
        (desk.state / "session-7").write_text("Type=wayland\nClass=user\n" + ("Active=yes\nLockedHint=yes\n" if broken == "locked" else "Active=no\nLockedHint=no\n"))
    elif broken == "no-session":
        (desk.state / "session-7").write_text("Type=tty\nClass=user\nActive=yes\nLockedHint=no\n")
    elif broken == "screen-off":
        (desk.sys / "class/drm/card1-DP-5/dpms").write_text("Off\n")
    elif broken == "no-kwin":
        (desk.state / "pids-kwin_wayland").unlink()
    elif broken == "running":
        (desk.state / "pids-vramfull").write_text("4321\n")
    elif broken == "out-exists":
        desk.out.mkdir()
    elif broken == "elsewhere":
        cwd = tmp_path
    elif broken == "letters":
        env = {"R": "three"}
    else:
        args = ("",)
    r_code, out, err = desk.run(*args, cwd=cwd, **env)
    assert r_code == code and err.startswith("run-on-pc.sh: ") and words in err and out == "", (r_code, out, err)
    assert [x for x in desk.called() if x != "sudo true"] == [] and not desk.instance.exists()
    assert not desk.out.exists() or broken == "out-exists"


def test_a_second_experiment_does_not_start_beside_the_first(desk):
    first = desk.start(STUB_SECONDS="1")
    assert until(lambda: "vramfull run --tearing --runs 3 --seconds 4 --over-mib 512 --out OUT/tearing" in desk.called())
    out = desk.out
    desk.out = out.parent / "second"
    code, _, err = desk.run()
    assert code == 13 and "another run-on-pc.sh is running" in err and not desk.out.exists()
    desk.out = out
    assert first.wait(60) == 0 and desk.called() == WHOLE                     # and the first was not disturbed


def test_without_a_kernel_trace_nothing_is_run(desk):
    shutil.rmtree(desk.proc / "1200")                                         # trace.sh finds no thread of the compositor
    code, out, err = desk.run()
    assert code == 14 and "no kernel trace can be made" in out and "no process named kwin_wayland runs" in (desk.out / "log.txt").read_text()
    assert desk.called() == ["sudo true", "sudo trace.sh start 16384", "sudo trace.sh status"] and not desk.instance.exists()


@pytest.mark.parametrize("gone, words", [("pids-Xwayland", "Xwayland ended, and every X11 program with it"), ("pids-kwin_wayland", "KWin ended or was started again")])
def test_the_experiment_stops_at_once_when_xwayland_or_kwin_is_gone(desk, gone, words):
    p = desk.start(STUB_SECONDS="30")
    assert until(lambda: any(x.startswith("vramfull run --tearing") for x in desk.called()))
    began = time.monotonic()
    if gone == "pids-Xwayland":
        (desk.state / gone).write_text("1999\n")                              # KWin started another one
    else:
        (desk.state / gone).unlink()
    out, err = p.communicate(timeout=60)
    assert p.returncode == 20 and time.monotonic() - began < 8, (p.returncode, out, err)
    assert desk.called() == [*WHOLE[:7], *END]         # vramfull.py was ended, its trace was written, and nothing more was started
    assert json.loads((desk.out / "tearing/00-A/result.json").read_text())["stopped"] == "somebody ended the test"          # vramfull.py ended in its own orderly way
    assert f"End: {words}" in desk.summary() and (desk.out / "raw/tearing/trace.txt.xz").exists() and not desk.instance.exists() and (desk.out / "publish/SUMMARY.txt").exists()


def test_the_experiment_stops_when_kwin_wrote_that_xwayland_ended(desk):
    (desk.state / "xwayland-in-journal").write_text("")                       # the PIDs stay: say, KWin started Xwayland during the turn and it ended in it
    code, out, err = desk.run()
    assert code == 20 and desk.called() == [*WHOLE[:7], *END] and "End: KWin wrote that Xwayland ended" in desk.summary()


def test_later_steps_run_when_a_run_was_void_or_could_not_start(desk):
    (desk.state / "void").write_text("")
    code, out, err = desk.run()
    assert code == 0 and desk.called() == WHOLE and "vramfull.py ended with 1" in (desk.out / "log.txt").read_text()
    shutil.rmtree(desk.out)
    desk.calls.write_text("")
    (desk.state / "cannot-run").write_text("")
    code, out, err = desk.run()
    assert code == 0 and desk.called() == [x for x in WHOLE if "debugburst" not in x], (out, err)
    assert "60% of the card's memory is in use already" in (desk.out / "tearing.log").read_text() and "no debug lines" in (desk.out / "log.txt").read_text()
    assert not (desk.out / "tearing").exists() and (desk.out / "raw/tearing/trace.txt.xz").exists()


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_stopped_experiment_ends_its_run_keeps_its_trace_and_removes_the_instance(desk, sig):
    p = desk.start(STUB_SECONDS="30")
    assert until(lambda: any(x.startswith("vramfull run --tearing") for x in desk.called()))
    time.sleep(0.2)
    os.kill(p.pid, sig)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 130, (p.returncode, out, err)
    assert desk.called() == [*WHOLE[:7], *END] and not desk.instance.exists()
    assert json.loads((desk.out / "tearing/00-A/result.json").read_text())["stopped"] == "somebody ended the test"
    assert "End: somebody ended the experiment" in desk.summary() and (desk.out / "raw/tearing/trace.txt.xz").exists()


def test_an_experiment_stopped_during_the_debug_lines_gets_the_kernels_value_back(desk):
    p = desk.start(BURST="1.5")
    assert until(lambda: desk.debug.read_text() == "0x10\n", 30)
    os.kill(p.pid, signal.SIGTERM)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 130 and desk.debug.read_text() == "0\n" and not desk.instance.exists(), (p.returncode, out, err)
    assert desk.called("end")[-5:-3] == ["sudo debugburst.sh OUT/raw/debug 1.5", "sudo trace.sh stop OUT/raw/debug"]          # the trace was written after the debug lines had ended
    assert until(lambda: not readers(desk.bin), 3)


def test_a_trace_that_cannot_be_written_ends_the_experiment_and_is_kept_elsewhere(desk):
    p = desk.start(STUB_SECONDS="1.5")
    assert until(lambda: any(x.startswith("vramfull run --tearing") for x in desk.called()))
    (desk.out / "raw/tearing").rmdir()
    (desk.out / "raw/tearing").write_text("")                                 # a file where the trace's folder was
    out, err = p.communicate(timeout=60)
    assert p.returncode == 14 and "End: the kernel trace of tearing could not be written" in desk.summary(), (p.returncode, out, err)
    assert desk.called() == [*WHOLE[:7], "sudo trace.sh status", "sudo trace.sh stop OUT/raw/left-over", *END[1:]] and not desk.instance.exists()
    assert (desk.out / "raw/left-over/trace.txt.xz").exists() and "kernel trace of left-over: tracer: function_graph" in desk.summary() and (desk.out / "analysis/left-over.txt").exists()
