"""Unit tests for the gentle plan of the KI-82 tearing test (evidence/fixes/vram-full/tearing/): gemwatch.py against a stand-in debugfs, what trace.sh and analyze.py
got for it, and run-on-pc.sh with PLAN=gentle against stand-ins for sudo, systemctl and bench/vramgentle.py. UNIT only: no card, no kernel, no KWin. The stand-ins
of the first plan are reused from test_ki82_trace_analyze.py.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_ki82_gentle_run.py
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ki82_trace_analyze as base  # noqa: E402

TOOLS = base.TOOLS
sys.path.insert(0, str(TOOLS))
import analyze  # noqa: E402
import gemwatch  # noqa: E402

PICTURE = 33423360
DANGEROUS = ("amdgpu_gpu_recover", "amdgpu_evict_vram", "amdgpu_evict_gtt", "amdgpu_test_ib", "amdgpu_benchmark")          # they act when they are read
# As amdgpu_debugfs_gem_info_show() and amdgpu_bo_print_info() of Linux 7.3.6 print it. The first fence follows a tab on the buffer's own line (dma_resv_describe),
# further ones have lines of their own, and an empty line follows them. KWin has two open files here.
LIST = ("pid     1200 command kwin_wayland:\n"
        "\t\t0x00000001:     33423360 byte VRAM VISIBLE pin count 1 exported as ino:4711 CPU_ACCESS_REQUIRED VRAM_CLEARED VRAM_CONTIGUOUS\n"
        "\t\t0x00000002:     33423360 byte VRAM NO_CPU_ACCESS VRAM_CLEARED\twrite fence:12:345 gfx_0.0.0 amdgpu unsignalled\n\tread fence:13:7   signalled\n\n"
        "\t\t0x00000003:     33423360 byte GTT VRAM_CLEARED VRAM_CONTIGUOUS\n"
        "\t\t0x00000004:        16384 byte VRAM VISIBLE pin count 1 CPU_ACCESS_REQUIRED\n"
        "\t\t0x00000005:       524288 byte GTT CPU_GTT_USWC\n"
        "\t\t0x00000006:       262144 byte GTT\n"
        "\t\t0x00000007:     11010048 byte NONE NO_CPU_ACCESS\n"
        "pid     1300 command Xwayland:\n"
        "\t\t0x00000001:     33423360 byte GTT imported from ino:4711\n"
        "pid     2000 command alice-game:\n"
        "\t\t0x00000001:     67108864 byte VRAM NO_CPU_ACCESS\n"
        "\t\t0x00000002:      1048576 byte UNKNOWN\n"
        "pid     1200 command kwin_wayland:\n"
        "\t\t0x00000001:     64880640 byte VRAM exported as ino:99 VRAM_CLEARED\n"
        "pid     2100 command idle-client:\n")


@pytest.fixture(autouse=True)
def no_program_of_a_test_stays_behind(tmp_path):
    yield
    for pid in subprocess.run(["pgrep", "-f", f"{tmp_path}/"], capture_output=True, text=True).stdout.split():
        try:
            os.kill(int(pid), signal.SIGKILL)
        except ProcessLookupError:
            pass


def debugfs(tmp: Path, text: str = LIST) -> Path:
    """A folder like /sys/kernel/debug: the card's folder, the links to it under the numbers of its two device files, a folder of an open file, and the files that
    must never be opened."""
    root = tmp / "debug"
    card = root / "dri/0000:03:00.0"
    base.write(card, {"amdgpu_gem_info": text, **{name: "reading this would have acted\n" for name in DANGEROUS}})
    base.write(root, {"ttm/tt_shrink": "x\n", "ttm/page_pool_shrink": "x\n", "dri/client-7/proc_info": "x\n"})
    for link in ("1", "129"):
        (root / "dri" / link).symlink_to("0000:03:00.0")
    (root / "dri/client-7/device").symlink_to("../0000:03:00.0")
    return root


def watch(tmp: Path, *args: str, pid: int = 1200, **kw) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-I", str(TOOLS / "gemwatch.py"), "--pid", str(pid), "--out", str(tmp / "watch.csv"), "--stop-file", str(tmp / "stop"),
                             "--debugfs", str(tmp / "debug"), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw)


def rows(path: Path) -> list[list[str]]:
    return [x.split(",", 5) for x in path.read_text().splitlines() if not x.startswith("#")]


# ------------------------------------------------------------------------------------------------ gemwatch.py
def test_the_list_is_read_as_the_kernel_prints_it():
    kwin, xwayland, game, kwin2, idle = gemwatch.parse(LIST)
    assert (kwin["pid"], kwin["command"], len(kwin["buffers"])) == (1200, "kwin_wayland", 7) and (kwin2["pid"], len(kwin2["buffers"])) == (1200, 1) and idle["buffers"] == []
    b = kwin["buffers"]
    assert b[0] == {"handle": 1, "bytes": PICTURE, "placement": "VRAM VISIBLE", "pin_count": 1, "flags": ["exported", "CPU_ACCESS_REQUIRED", "VRAM_CLEARED", "VRAM_CONTIGUOUS"]}
    assert b[1] == {"handle": 2, "bytes": PICTURE, "placement": "VRAM", "pin_count": 0, "flags": ["NO_CPU_ACCESS", "VRAM_CLEARED"]}          # the fences are not flags
    assert (b[2]["placement"], b[3]["pin_count"], b[5]["flags"], b[6]["placement"]) == ("GTT", 1, [], "NONE")
    assert xwayland["buffers"][0]["flags"] == ["imported"] and game["buffers"][1]["placement"] == "UNKNOWN"
    assert gemwatch.parse("\t\t0x00000001:  4096 byte VRAM\n") == []                                   # a buffer before any section belongs to nobody


def test_the_watch_writes_the_buffers_of_one_process_and_ends_at_its_stop_file(tmp_path):
    debugfs(tmp_path)
    p = watch(tmp_path, "--interval", "0.05")
    assert base.until(lambda: (tmp_path / "watch.csv").exists() and len([r for r in rows(tmp_path / "watch.csv") if r[1] == "sample"]) >= 3)
    (tmp_path / "stop").write_text("")
    out, err = p.communicate(timeout=10)
    assert (p.returncode, out, err) == (0, "", "")
    text = (tmp_path / "watch.csv").read_text()
    lines = text.splitlines()
    assert lines[0].startswith(f"# gemwatch.py, process {p.pid}: the buffers of pid 1200 in amdgpu_gem_info, every 0.05 s") and lines[1].startswith("# t_monotonic,handle,bytes,placement,pin_count,flags")
    assert lines[-1].startswith("# end: the stop file is there; ") and " samples in " in lines[-1]
    got = rows(tmp_path / "watch.csv")
    first = [r for r in got if r[0] == got[0][0]]
    assert [r[1:] for r in first] == [
        ["0:0x00000001", str(PICTURE), "VRAM VISIBLE", "1", "exported+CPU_ACCESS_REQUIRED+VRAM_CLEARED+VRAM_CONTIGUOUS"],
        ["0:0x00000002", str(PICTURE), "VRAM", "0", "NO_CPU_ACCESS+VRAM_CLEARED"],
        ["0:0x00000003", str(PICTURE), "GTT", "0", "VRAM_CLEARED+VRAM_CONTIGUOUS"],
        ["0:0x00000007", "11010048", "NONE", "0", "NO_CPU_ACCESS"],
        ["1:0x00000001", "64880640", "VRAM", "0", "exported+VRAM_CLEARED"],                           # the second open file of the same process has its own numbers
        ["smaller", "786432", "GTT", "0", "count=2"], ["smaller", "16384", "VRAM VISIBLE", "1", "count=1"],
        first[-1][1:]]
    assert first[-1][1:5] == ["sample", str(3 * PICTURE + 16384 + 524288 + 262144 + 11010048 + 64880640), "all", "2"] and first[-1][5].startswith("count=8+sections=2+read_ms=")
    assert "alice" not in text and "kwin" not in text and "Xwayland" not in text and "67108864" not in text          # no name of any program, and nothing of another one
    now = time.monotonic()
    assert all(now - 30 < float(r[0]) <= now for r in got)                                              # CLOCK_MONOTONIC, the clock of the trace
    samples = sorted({float(r[0]) for r in got})
    assert all(b - a >= 0.045 for a, b in zip(samples, samples[1:]))


def test_the_watch_takes_one_sample_even_when_its_stop_file_is_there_first(tmp_path):
    """The watch beside the idle desktop lasts a moment. On a busy PC Python starts after it is over; without a sample run-on-pc.sh said that the list could not be read (exit code 15)."""
    debugfs(tmp_path)
    (tmp_path / "stop").write_text("")
    p = watch(tmp_path)
    assert p.wait(10) == 0 and len([r for r in rows(tmp_path / "watch.csv") if r[1] == "sample"]) == 1
    assert (tmp_path / "watch.csv").read_text().splitlines()[-1].startswith("# end: the stop file is there; 1 samples in ")


def test_the_watch_takes_the_size_limit_and_ends_after_its_time_or_at_a_signal(tmp_path):
    debugfs(tmp_path)
    began = time.monotonic()
    p = watch(tmp_path, "--interval", "0.05", "--seconds", "0.4", "--min-bytes", "0")
    assert p.wait(10) == 0 and 0.35 < time.monotonic() - began < 3
    assert (tmp_path / "watch.csv").read_text().splitlines()[-1].startswith("# end: 0.4 s are over; ") and not [r for r in rows(tmp_path / "watch.csv") if r[1] == "smaller"]
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        (tmp_path / "watch.csv").unlink()                                     # the file of the watch before; this one has to have written its own
        p = watch(tmp_path, "--interval", "0.05")
        assert base.until(lambda: (tmp_path / "watch.csv").exists() and ",sample," in (tmp_path / "watch.csv").read_text())
        p.send_signal(sig)
        assert p.wait(10) == 0 and (tmp_path / "watch.csv").read_text().splitlines()[-1].startswith(f"# end: signal {sig.name}; ")


def test_the_watch_refuses_a_short_interval_a_long_time_and_a_process_without_buffers_in_the_list(tmp_path):
    debugfs(tmp_path)
    for args in (("--interval", "0.01"), ("--seconds", "100000"), ("--seconds", "0"), ("--min-bytes", "-1")):
        p = watch(tmp_path, *args)
        assert p.wait(10) == 2 and "gemwatch: give --interval 0.05 to 60" in p.stderr.read() and not (tmp_path / "watch.csv").exists(), args
    p = watch(tmp_path, pid=4242)
    assert p.wait(10) == 3 and "has a section for pid 4242" in p.stderr.read()
    assert (tmp_path / "watch.csv").read_text().splitlines()[-1] == f"# end: no amdgpu_gem_info below {tmp_path}/debug/dri has a section for pid 4242; 0 samples"
    p = watch(tmp_path, "--debugfs", str(tmp_path / "nowhere"))
    assert p.wait(10) == 3


OPENED: list = []
LISTENING: list = []
sys.addaudithook(lambda event, args: OPENED.append(args) if LISTENING and event == "open" else None)          # a hook cannot be taken away again, so it listens on request only


def test_the_watch_opens_no_file_of_debugfs_but_the_list_and_each_list_once(tmp_path):
    """The folder beside the list has files that reset the card or throw every program's memory off it when they are read. Every open() of the program is looked at here."""
    root = debugfs(tmp_path)
    handlers = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    LISTENING.append(1)
    try:
        code = gemwatch.main(["--pid", "1200", "--out", str(tmp_path / "watch.csv"), "--stop-file", str(tmp_path / "stop"), "--debugfs", str(root), "--interval", "0.05", "--seconds", "0.3"])
        assert gemwatch.main(["dump", "--debugfs", str(root)]) == 0
    finally:
        LISTENING.clear()
        for s, h in handlers.items():
            signal.signal(s, h)
    below = [(os.path.realpath(os.fsdecode(a[0])), a[2]) for a in OPENED if isinstance(a[0], (str, bytes)) and os.path.realpath(os.fsdecode(a[0])).startswith(str(root))]
    OPENED.clear()
    samples = len([r for r in rows(tmp_path / "watch.csv") if r[1] == "sample"])
    assert code == 0 and samples >= 3
    assert {path for path, _ in below} == {str(root / "dri/0000:03:00.0/amdgpu_gem_info")}             # and none of the others, by any of its three paths
    assert all(flags & os.O_ACCMODE == os.O_RDONLY for _, flags in below)                               # for reading only
    assert len(below) == 1 + samples + 1                                                               # once to choose it, once for each sample, once for the dump: not once for each link
    with pytest.raises(ValueError):
        gemwatch.read_list(str(root / "dri/0000:03:00.0/amdgpu_evict_vram"))
    assert [gemwatch.LIST] == sorted({os.path.basename(p) for p in gemwatch.lists(str(root))}) and len(gemwatch.lists(str(root))) == 1
    assert not any(word in (TOOLS / "gemwatch.py").read_text().split('"""', 2)[2] for word in (*DANGEROUS, "tt_shrink", "page_pool_shrink"))          # named in its first comment only


def proc(tmp: Path, processes: dict) -> Path:
    """/proc with a stat file for each process: its name and, as field 22, its start time."""
    for pid, (name, start) in processes.items():
        base.write(tmp / "proc", {f"{pid}/stat": f"{pid} ({name}) S 1 {pid} {pid} 0 -1 4194560 " + " ".join(["0"] * 12) + f" {start} 1000000 100\n", f"{pid}/comm": name + "\n"})
    return tmp / "proc"


def programs(tmp: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(TOOLS / "gemwatch.py"), "programs", *args, "--proc", str(tmp / "proc")], capture_output=True, text=True, timeout=30)


def test_the_programs_of_a_list_are_numbered_without_their_names_and_looked_for_again_afterwards(tmp_path):
    proc(tmp_path, {1200: ("kwin_wayland", 5001), 1300: ("Xwayland", 5002), 2000: ("alice game (x)", 5003), 2100: ("idle-client", 5004)})
    (tmp_path / "list.txt").write_text("== list 0\n" + LIST)
    r = programs(tmp_path, str(tmp_path / "list.txt"), str(tmp_path / "before.tsv"))
    assert r.returncode == 0 and r.stdout.splitlines() == [
        "program 1: 8 buffers, 125 MiB on the card, 43 MiB elsewhere", "program 2: 1 buffer, 0 MiB on the card, 31 MiB elsewhere", "program 3: 2 buffers, 64 MiB on the card, 1 MiB elsewhere",
        "3 programs hold buffers of the card's driver; 2 of them hold memory on the card."]            # the open file without a buffer is no program here
    assert "alice" not in r.stdout and "kwin" not in r.stdout and "2000" not in r.stdout
    names = (tmp_path / "before.tsv").read_text().splitlines()
    assert names[0].startswith("# number\tpid\tstart\tname") and "NOT FOR PUBLICATION" in names[0] and names[3].split("\t")[:4] == ["3", "2000", "5003", "alice game (x)"]
    same = programs(tmp_path, str(tmp_path / "list.txt"), str(tmp_path / "after.tsv"), "--compare", str(tmp_path / "before.tsv"))
    assert same.stdout.splitlines() == ["program 1: pid-unchanged yes", "program 2: pid-unchanged yes", "program 3: pid-unchanged yes",
                                        "All 3 programs that held buffers before the test still ran afterwards with the same process id.", "0 programs hold buffers now that held none before."]
    proc(tmp_path, {1300: ("Xwayland", 9999), 2200: ("new-one", 9000)})                                 # the id was given to another process: another start time
    (tmp_path / "proc/2000/stat").unlink()                                                              # and this one is gone
    (tmp_path / "list.txt").write_text(LIST.replace("pid     2000 command alice-game:", "pid     2200 command new-one:"))
    r = programs(tmp_path, str(tmp_path / "list.txt"), str(tmp_path / "after.tsv"), "--compare", str(tmp_path / "before.tsv"))
    assert r.stdout.splitlines() == ["program 1: pid-unchanged yes", "program 2: pid-unchanged no", "program 3: pid-unchanged no",
                                     "2 OF THE 3 PROGRAMS THAT HELD BUFFERS BEFORE THE TEST DO NOT RUN ANY MORE WITH THE SAME PROCESS ID: program 2, program 3.",
                                     "1 programs hold buffers now that held none before."]
    assert "alice" not in r.stdout and "Xwayland" not in r.stdout
    assert programs(tmp_path, str(tmp_path / "none.txt"), str(tmp_path / "x.tsv")).returncode == 2


# ------------------------------------------------------------------------------------------------ trace.sh
@pytest.fixture
def stand(tmp_path):
    return base.Stand(tmp_path)


def test_trace_with_bo_size_0_records_every_move_and_says_so(stand, tmp_path):
    before = stand.outside()
    r = stand.trace("start", BO_SIZE="0")
    assert r.returncode == 0 and r.stderr == "" and stand.got("events/amdgpu/amdgpu_bo_move/filter") == "none" and stand.got("events/amdgpu/amdgpu_bo_move/enable") == "1", r
    assert "amdgpu/amdgpu_bo_move (no filter, as asked with BO_SIZE=0: every buffer of every size is recorded)" in r.stdout and stand.outside() == before
    assert stand.trace("stop", str(tmp_path / "out"), BO_SIZE="0").returncode == 0
    setup = (tmp_path / "out/trace-setup.txt").read_text()
    assert "event amdgpu/amdgpu_bo_move: enable=1 filter=none\nmoves of buffers: every amdgpu_bo_move was recorded, of every size and of every program (the event has no filter)\n" in setup
    assert stand.trace("start").returncode == 0 and stand.got("events/amdgpu/amdgpu_bo_move/filter") == "bo_size == 33423360"          # any other value filters as before
    assert stand.trace("stop", str(tmp_path / "out2")).returncode == 0
    assert "filter=bo_size == 33423360\nmoves of buffers: only those that pass the event's filter were recorded\n" in (tmp_path / "out2/trace-setup.txt").read_text()


def test_trace_with_bo_size_0_says_so_when_a_filter_stays(stand):
    (stand.fresh / "events/amdgpu/amdgpu_bo_move/filter").write_text("bo_size == 1\n")                 # say, an instance that was not new
    (stand.fresh / "events/amdgpu/amdgpu_bo_move/filter").chmod(0o444)
    if os.getuid() == 0:                                                                              # root writes every file; a folder in its place takes no write
        stand.refuses("events/amdgpu/amdgpu_bo_move/filter")
        r = stand.trace("start", BO_SIZE="0")
        assert r.returncode == 0 and "BO_SIZE=0 ASKED FOR NO FILTER, BUT THE EVENT HAS ONE" in r.stdout
    else:
        r = stand.trace("start", BO_SIZE="0")
        assert r.returncode == 0 and "BO_SIZE=0 ASKED FOR NO FILTER, BUT THE EVENT HAS ONE: bo_size == 1" in r.stdout


def test_trace_switches_the_calls_arguments_on_where_the_kernel_has_them(stand, tmp_path):
    r = stand.trace("start")                                                                          # this stand-in kernel has no funcgraph-args
    assert r.returncode == 0 and "arguments of the calls: no (this kernel has no funcgraph-args)" in r.stdout
    (stand.fresh / "options/funcgraph-args").write_text("0\n")
    before = stand.outside()
    r = stand.trace("start")
    assert r.returncode == 0 and stand.got("options/funcgraph-args") == "1" and "arguments of the calls: yes (funcgraph-args)" in r.stdout and stand.outside() == before
    assert stand.got("set_ftrace_pid").split() == ["1200", "1240", "1260"] and stand.got("current_tracer") == "function_graph"
    assert stand.trace("stop", str(tmp_path / "out")).returncode == 0 and "  funcgraph-args=1\n" in (tmp_path / "out/trace-setup.txt").read_text()
    r = stand.trace("start", FUNC_ARGS="no")
    assert r.returncode == 0 and stand.got("options/funcgraph-args") == "0" and "arguments of the calls: no (FUNC_ARGS=no)" in r.stdout
    stand.refuses("options/funcgraph-args")
    r = stand.trace("start")
    assert r.returncode == 0 and "arguments of the calls: no (funcgraph-args could not be set)" in r.stdout and stand.got("tracing_on") == "1"
    (stand.fresh / "available_tracers").write_text("function nop\n")                                   # the tracer "function" has no such option, and the line is left out
    assert "arguments of the calls" not in stand.trace("start").stdout


# ------------------------------------------------------------------------------------------------ analyze.py
ARGUMENTS = {base.IOCTL: "dev=0xffff888105a2c000, data=0xffffc9000f1a7d28, file_priv=0xffff88811b3e4a00", base.CHECK: "dev=0xffff888105a2c000, state=0xffff88820d1e2000",
             base.PIN: "bo=0xffff8881a2b3c400, domain=0x4", base.VALIDATE: "bo=0xffff8881a2b3c400, placement=0xffffc9000f1a7b10, ctx=0xffffc9000f1a7b40",
             base.EVICT: "bo=0xffff8881a2b3c400, ctx=(struct ttm_operation_ctx)[0x1:0x0], ret=-22", base.VRAM_NEW: "man=0xffff888105a2d1c8, tbo=0xffff8881a2b3c400, place=2 [TTM_PL_VRAM], res=0xffffc9000f1a79b8"}


def with_arguments(text: str) -> str:
    """The same trace as the option funcgraph-args prints it (print_function_args in kernel/trace/trace_output.c): the arguments between the parentheses, pointers and
    unsigned numbers in hexadecimal, an enum with its name in square brackets, a structure as "(type)[0x..:0x..]". One argument here is even named "ret"."""
    out = []
    for line in text.splitlines(keepends=True):
        for function, arguments in ARGUMENTS.items():
            for module in ("", f" [{base.MODULE[function]}]"):
                if f"  {function}{module}()" in line and "} /*" not in line:
                    line = line.replace(f"{function}{module}()", f"{function}{module}({arguments})")
        out.append(line)
    return "".join(out)


def test_a_trace_with_the_calls_arguments_is_read_like_one_without(tmp_path):
    for options in ({}, {"hexadecimal": True}, {"retval": False}, {"modules": False}):
        text = base.scenario().graph(**options)
        argued = with_arguments(text)
        assert argued != text
        if not options:
            assert "  amdgpu_bo_pin [amdgpu](bo=0xffff8881a2b3c400, domain=0x4) {\n" in argued
            assert " ttm_bo_evict [ttm](bo=0xffff8881a2b3c400, ctx=(struct ttm_operation_ctx)[0x1:0x0], ret=-22); /* ret=-16 */\n" in argued
        plain = base.summary_of(text, tmp_path)
        assert base.summary_of(argued, tmp_path) == plain and plain["lines_not_understood"] == 0, options
    s = base.summary_of(with_arguments(base.scenario().graph(retval=False)), tmp_path)
    assert s["return_values"] is False and s["functions"][base.EVICT]["by_result"] == {"not known": 4}          # the argument named "ret" was not taken for a result


def turn(folder: Path, name: str, begin: float, end: float, **more) -> None:
    mode, arm = name[3:-2], name[-1]
    base.write(folder, {f"{name}/result.json": json.dumps({"mode": mode, "arm": arm, "alarm": None, "first_sign": None, "counts": {"commit_invalid": 3, "commit_nomem": 0, "pin_failed": 0},
                                                            "times": {"turn": {"begin_monotonic": begin, "end_monotonic": end}}, **more}, indent=1)})


A, B, C, OLD = "0:0x00000001", "0:0x00000002", "0:0x00000003", "0:0x00000009"


def samples(path: Path, old: bool = False) -> None:
    """gemwatch.py's file beside the trace of base.scenario(): the picture A is pushed off the card at 5000.050001 and comes back at about 5000.11; B is on the screen
    from 5000.04 on. With `old`, one more picture-sized buffer has been off the card since before the test."""
    def sample(t: float, **where) -> str:
        lines = [f"{t:.6f},{h},{PICTURE},{place},{pin},VRAM_CLEARED" for h, (place, pin) in where.items()]
        lines += [f"{t:.6f},1:0x00000001,64880640,GTT,0,exported", f"{t:.6f},smaller,786432,GTT,0,count=2", f"{t:.6f},sample,1,all,1,count={len(where) + 3}+sections=2+read_ms=0.5"]
        return "\n".join(lines) + "\n"
    rest = {OLD: ("GTT", 0)} if old else {}
    path.write_text("# gemwatch.py, process 77: the buffers of pid 1200\n# t_monotonic,handle,bytes,placement,pin_count,flags\n"
                    + sample(5000.0, **{A: ("VRAM VISIBLE", 1), B: ("VRAM", 0), C: ("VRAM", 0)}, **rest) + sample(5000.04, **{A: ("VRAM", 0), B: ("VRAM VISIBLE", 1), C: ("VRAM", 0)}, **rest)
                    + sample(5000.0502, **{A: ("GTT", 0), B: ("VRAM VISIBLE", 1), C: ("VRAM", 0)}, **rest) + sample(5000.06, **{A: ("GTT", 0), B: ("VRAM VISIBLE", 1), C: ("VRAM", 0)}, **rest)
                    + sample(5000.12, **{A: ("VRAM VISIBLE", 1), B: ("VRAM", 0), C: ("GTT", 0)}, **rest)
                    + f"5000.130000,{A},{PICTURE},VRAM,0,\n# end: the stop file is there; 5 samples in 0.130 s; 0 readings failed\n")          # a sample that was cut off: left out


def gentle_summary(tmp_path: Path, old: bool = False, **kw) -> dict:
    (tmp_path / "trace.txt").write_text(base.scenario().graph())
    samples(tmp_path / "gemwatch.csv", old)
    turn(tmp_path / "run", "00-tearing-A", 5000.0, 5000.069, first_sign={"kind": "commit_failed", "monotonic": 5000.051, "asked_mib": 15000})
    turn(tmp_path / "run", "01-tearing-B", 5000.069, 5000.2)
    (tmp_path / "run/02-vsync-A").mkdir()                                                               # cut off
    base.write(tmp_path / "run", {"03-vsync-B/result.json": "{}", "setup.json": "{}"})
    return analyze.analyze(tmp_path / "trace.txt", gemwatch=tmp_path / "gemwatch.csv", turns_of=tmp_path / "run", **kw)


def test_the_trace_is_cut_into_the_turns_and_each_refused_check_is_set_beside_the_samples_around_it(tmp_path):
    s = gentle_summary(tmp_path)
    plain = analyze.analyze(tmp_path / "trace.txt")
    assert {k: v for k, v in s.items() if k not in ("turns", "turns_not_analyzed", "what_this_cannot_tell")} == plain          # what was there before is as before
    assert s["turns_not_analyzed"] == ["02-vsync-A has no result.json: the turn was cut off", "03-vsync-B: its result.json does not give times.turn.begin_monotonic and end_monotonic"]
    a, b = s["turns"]
    assert (a["turn"], a["mode"], a["arm"], a["begin_s"], a["end_s"], a["alarm"]) == ("00-tearing-A", "tearing", "A", 5000.0, 5000.069, None)
    assert a["first_sign"] == {"kind": "commit_failed", "at_s": 5000.051, "asked_mib": 15000} and a["counted_in_the_journal"]["commit_invalid"] == 3
    assert a["check_finish"] == {"-22": 3, "-12": 0, "0": 23} and a["atomic_ioctl"] == {"-22": 3, "0": 23}
    assert a["picture_moves"] == {"off_the_card": 1, "back_to_the_card": 0, "by_task_and_placement": [{"task": "python3", "placement": "vram -> gtt", "events": 1}]}
    assert a["moves_of_other_sizes"] == {"events": 1, "off_the_card": 1, "bytes_off_the_card": 64 << 20}
    assert (a["first_move_off_the_card_s"], a["first_refused_check_s"], a["seconds_from_the_first_move_off_the_card_to_the_first_refused_check"]) == (5000.050001, 5000.050251, 0.00025)
    g = a["gemwatch"]
    assert (g["samples"], g["picture_sized_at_the_first_sample"], g["seen_pinned"]) == (4, {"VRAM": 2, "VRAM VISIBLE": 1}, 2)
    r = g["refused"]
    assert (r["checks"], r["with_a_sample_before"], r["off_the_card_before"], r["none_off_the_card_before"]) == (3, 3, 3, 0)
    assert (r["shown_in_this_turn_and_off_the_card_before"], r["on_the_card_at_the_turns_first_sample_and_off_it_before"]) == (3, 3)
    assert r["samples_before"] == [{"sample": "pinned 1 VRAM VISIBLE; shown earlier in this turn: 1 GTT; others: 1 VRAM", "checks": 3}]          # all three after the sample of 5000.0502
    assert r["samples_after"] == [{"sample": "pinned 1 VRAM VISIBLE; shown earlier in this turn: 1 GTT; others: 1 VRAM", "checks": 3}]           # the sample of 5000.06
    p = g["passed"]
    assert (p["checks"], p["off_the_card_before"], p["none_off_the_card_before"]) == (23, 2, 21)        # KWin's own tests just before the second and third refused commit
    assert b["check_finish"] == {"-22": 0, "-12": 0, "0": 4} and b["atomic_ioctl"] == {"-12": 1, "-16": 1, "-22": 1, "0": 2}                   # the -12 is a commit's result, not a check's
    assert b["picture_moves"]["off_the_card"] == 2 and b["picture_moves"]["back_to_the_card"] == 1 and b["first_refused_check_s"] is None
    assert {"task": "DP-5", "placement": "gtt -> vram", "events": 1} in b["picture_moves"]["by_task_and_placement"]
    assert b["gemwatch"]["samples"] == 1 and b["gemwatch"]["refused"]["checks"] == 0 and b["gemwatch"]["picture_sized_at_the_first_sample"] == {"GTT": 1, "VRAM": 1, "VRAM VISIBLE": 1}
    assert s["what_this_cannot_tell"].startswith("Where a refused picture lay is known only for the checks counted")
    text = analyze.turns_table(s["turns"], s["turns_not_analyzed"], PICTURE)
    for words in ("00-tearing-A: 5000.000 to 5000.069 s; first sign: commit_failed at 5000.051 s; alarm: none", "3 ended with -22 (EINVAL), 0 with -12 (ENOMEM); 0: 23",
                  "moves of picture-sized buffers (33423360 bytes): 1 off the card, 0 back to it", "    python3: vram -> gtt, 1", "off the card: 1 (64 MiB)", "0.00025 s between them",
                  "refused checks (-22): 3 of 3 had at least one picture-sized buffer off the card (GTT, CPU or NONE) in the sample before; 0 had none",
                  "checks that passed (0): 2 of 23 had at least one", "    the sample before, 3 checks: pinned 1 VRAM VISIBLE; shown earlier in this turn: 1 GTT; others: 1 VRAM",
                  "NOT ANALYZED: 02-vsync-A has no result.json", "Where a refused picture lay is known only for the checks counted"):
        assert words in text, words
    assert "NOTE: picture-sized buffers were off the card at this turn's first sample already" in text.split("01-tearing-B")[1] and "NOTE" not in text.split("01-tearing-B")[0]


def test_buffers_that_were_off_the_card_before_the_turn_are_told_apart(tmp_path):
    """On the development PC 33 of KWin's picture-sized buffers lay in GTT before any test. "At least one off the card" is then true for every check."""
    a = gentle_summary(tmp_path, old=True)["turns"][0]
    r, p = a["gemwatch"]["refused"], a["gemwatch"]["passed"]
    assert (r["off_the_card_before"], r["shown_in_this_turn_and_off_the_card_before"], r["on_the_card_at_the_turns_first_sample_and_off_it_before"]) == (3, 3, 3)
    assert (p["off_the_card_before"], p["shown_in_this_turn_and_off_the_card_before"], p["on_the_card_at_the_turns_first_sample_and_off_it_before"]) == (23, 2, 2)
    assert r["samples_before"][0]["sample"] == "pinned 1 VRAM VISIBLE; shown earlier in this turn: 1 GTT; others: 1 GTT, 1 VRAM"
    assert "NOTE: picture-sized buffers were off the card at this turn's first sample already" in analyze.turns_table([a], [], PICTURE)


def test_the_tool_takes_the_two_new_files_and_leaves_its_old_output_alone(tmp_path, capsys):
    gentle_summary(tmp_path)
    assert analyze.main([str(tmp_path / "trace.txt"), "--json", str(tmp_path / "old.json")]) == 0
    old = capsys.readouterr().out
    assert "per turn" not in old and "turns" not in json.loads((tmp_path / "old.json").read_text())
    assert analyze.main([str(tmp_path / "trace.txt"), "--json", str(tmp_path / "new.json"), "--gemwatch", str(tmp_path / "gemwatch.csv"), "--turns", str(tmp_path / "run")]) == 0
    new = capsys.readouterr().out
    assert new.startswith(old) and "======== per turn" in new[len(old):] and len(json.loads((tmp_path / "new.json").read_text())["turns"]) == 2
    assert analyze.main([str(tmp_path / "trace.txt"), "--json", str(tmp_path / "idle.json"), "--gemwatch", str(tmp_path / "gemwatch.csv")]) == 0          # no run beside it: one window
    whole = json.loads((tmp_path / "idle.json").read_text())["turns"]
    assert [t["turn"] for t in whole] == ["the whole trace"] and whole[0]["check_finish"]["-22"] == 3 and "the whole trace: 5000.000" in capsys.readouterr().out
    assert analyze.main([str(tmp_path / "trace.txt"), "--bo-size", "0", "--gemwatch", str(tmp_path / "gemwatch.csv"), "--turns", str(tmp_path / "run")]) == 0
    assert "(33423360 bytes)" in capsys.readouterr().out                                               # the join is about pictures also when moves of every size are counted
    assert analyze.main([str(tmp_path / "trace.txt"), "--gemwatch", str(tmp_path / "none.csv")]) == 2


def checked(state: int, fb: int, tearing: bool, res: int) -> tuple:
    """The driver's check of one commit with its three kinds of events, as amdgpu_dm_trace.h of Linux 7.3.6 prints them: the picture's plane, a cursor's plane, the screen, the result."""
    plane = (f"amdgpu_dm_plane_atomic_check: plane_id={{0}} plane_type={{1}} plane_state=00000000aaaa{{0:04x}} state=00000000bbbb{state:04x} crtc_id=80 fb(id={{2}} fmt=XR30 planes=1 mod=144115188352748549) "
             "fence=0000000000000000 crtc_x=0 crtc_y=0 crtc_w=3840 crtc_h=2160 src_x=0 src_y=0 src_w=3840 src_h=2160 alpha=65535 pixel_blend_mode=0 rotation=1 zpos=0 normalized_zpos=0 "
             "color_encoding=0 color_range=0 visible=1")
    crtc = (f"amdgpu_dm_crtc_atomic_check: crtc_id=80 crtc_state=00000000cccc{state:04x} state=00000000bbbb{state:04x} commit=0000000000000000 changed(planes=1 mode=0 active=0 conn=0 zpos=0 color_mgmt=0) "
            f"state(enable=1 active=1 async_flip={int(tearing)} vrr_enabled=0 self_refresh_active=0 no_vblank=0) mask(plane=1 conn=1 enc=1)")
    end = f"amdgpu_dm_atomic_check_finish: state=00000000bbbb{state:04x} res={res} async_update=0 allow_modeset=0"
    return (base.CHECK, res % (1 << 32), [("event", x) for x in (crtc, plane.format(50, 1, fb), plane.format(60, 2, 999), end)], 900)


def picture_trace(events: bool = True, addresses: bool = True) -> str:
    """Six refused checks of tearing flips in one turn, with everything that can be known about where their pictures lay."""
    k, ms, t = base.Kernel(), 1_000_000, base.T0
    states = iter(range(1, 100))
    X, Y, Z = "0xffff8881aaaa0000", "0xffff8881bbbb0000", "0xffff8881cccc0000"
    pinned = []

    def refuse(at: int, fb: int, pid: int = base.COMMIT) -> None:
        k.run(pid, 5 if pid == base.COMMIT else 2, at, (base.IOCTL, base.AS_INT, [checked(next(states), fb, True, -22)], 300))

    def show(at: int, fb: int, address: str, *inside: tuple) -> None:
        pinned.append(address)
        k.run(base.COMMIT, 5, at, (base.IOCTL, 0, [checked(next(states), fb, False, 0), (base.PREPARE, 0, [(base.PREPARE_FB, 0, [(base.PIN, 0, [(base.VALIDATE, 0, [*inside], 300)], 200)], 200)], 100)], 900))

    k.run(base.GAME, 7, t + 10 * ms, base.move(base.BO_A, 2, 1))
    refuse(t + 10 * ms + 250_000, 70)                                         # 1: a quarter of a millisecond after its picture left, which gemwatch.py's samples cannot see
    refuse(t + 12 * ms, 70, base.MAIN)                                        # 2: KWin's silent test of the next frame, on the other thread
    show(t + 14 * ms, 70, X, base.move(base.BO_B, 2, 1), base.move(base.BO_A, 1, 2))          # its pin pushes another picture out and brings this one back
    refuse(t + 20 * ms, 70)                                                   # 3: this one lay ON the card
    show(t + 22 * ms, 70, X)
    refuse(t + 24 * ms, 71)                                                   # 4: the same buffer under another number: only the pin's address says so. On the card too
    show(t + 26 * ms, 71, X)
    refuse(t + 30 * ms, 72)                                                   # 5: pinned later, and no move of its buffer was ever seen
    show(t + 32 * ms, 72, Y)
    refuse(t + 40 * ms, 73)                                                   # 6: never seen again in this turn; the next turn's commit does not count for it
    show(t + 200 * ms, 73, Z, base.move(base.BO_C, 1, 2))
    text = k.graph()
    if addresses:
        for address in pinned:
            text = text.replace("amdgpu_bo_pin [amdgpu]()", f"amdgpu_bo_pin [amdgpu](bo={address}, domain=0x4)", 1)
    return text if events else "".join(x for x in text.splitlines(keepends=True) if "plane_atomic_check:" not in x and "crtc_atomic_check:" not in x)


def refused_ones(tmp_path: Path, text: str) -> tuple[dict, str]:
    (tmp_path / "trace.txt").write_text(text)
    if not (tmp_path / "run").exists():
        turn(tmp_path / "run", "00-tearing-A", 5000.0, 5000.1)
    s = analyze.analyze(tmp_path / "trace.txt", turns_of=tmp_path / "run")
    assert s["lines_not_understood"] == 0
    return s["turns"][0], analyze.turns_table(s["turns"], s["turns_not_analyzed"], PICTURE)


def test_each_refused_check_is_tied_to_its_picture_and_to_where_that_lay(tmp_path):
    t, text = refused_ones(tmp_path, picture_trace())
    q = t["refused_pictures"]
    assert [(x["framebuffers"], x["tearing"], x["picture_lay_in"], x["task"]) for x in q["each"]] == [
        ([70], True, "gtt", "DP-5"), ([70], True, "gtt", "kwin_wa"), ([70], True, "vram", "DP-5"), ([71], True, "vram", "DP-5"), ([72], True, None, "DP-5"), ([73], True, None, "DP-5")]
    assert {k: v for k, v in q.items() if k != "each"} == {"checks": 6, "of_tearing_flips": 6, "off_the_card": 2, "ON_THE_CARD": 2, "not_known": 2, "not_known_and_pinned_later_without_a_move": 1}
    assert t["refused_checks_by_task"] == {"DP-5": 5, "kwin_wa": 1}
    for words in ("6 of 6 refused checks were tearing flips; their picture lay off the card in 2, ON the card in 2, not known in 2 (1 of these were pinned later without a move",
                  "A REFUSED PICTURE ON THE CARD WOULD REFUTE THE EXPLANATION", "the refused checks (-22) by task: {'DP-5': 5, 'kwin_wa': 1} (tests and commits;"):
        assert words in text, words


def test_what_the_trace_cannot_say_about_a_refused_picture_is_not_guessed(tmp_path):
    q = refused_ones(tmp_path, picture_trace(addresses=False))[0]["refused_pictures"]          # without funcgraph-args the fourth one's buffer is not known
    assert (q["off_the_card"], q["ON_THE_CARD"], q["not_known"], q["not_known_and_pinned_later_without_a_move"]) == (2, 1, 3, 2)
    t, text = refused_ones(tmp_path, picture_trace(events=False))
    assert t["refused_pictures"] is None and t["check_finish"]["-22"] == 6 and "the refused picture itself: NOT KNOWN, the trace has no amdgpu_dm_plane_atomic_check" in text


def test_the_names_of_other_programs_go_into_their_own_file_only(tmp_path, capsys):
    k = base.scenario()
    k.comm[base.GAME] = "SecretGame.exe"
    k.comm[4100] = "OtherSecret"
    k.run(4100, 8, base.T0 + 60_000_000, base.move(base.BLOCK, 2, 1, 64 << 20))                         # it moved a buffer of another size only
    (tmp_path / "trace.txt").write_text(k.graph())
    turn(tmp_path / "run", "00-tearing-A", 5000.0, 5000.2)
    (tmp_path / "setup.txt").write_text("threads (set_ftrace_pid): 1200\nthreads of kwin_wayland now (tid name):\n  1240 DP-5\nevent x: enable=1\n  4000 no thread of KWin\n")
    names = tmp_path / "task-names.txt"
    for n in range(2):                                                        # the second trace gets the same numbers, although the other program comes first in it
        if n:
            k.run(4100, 8, base.T0, base.move(base.BLOCK, 2, 1, 64 << 20))
            (tmp_path / "trace.txt").write_text(k.graph())
        assert analyze.main([str(tmp_path / "trace.txt"), "--json", str(tmp_path / f"{n}.json"), "--turns", str(tmp_path / "run"), "--task-names", str(names), "--own-threads", str(tmp_path / "setup.txt")]) == 0
        out = capsys.readouterr().out + (tmp_path / f"{n}.json").read_text()
        assert "Secret" not in out and "task 1" in out and "task 2" in out and "DP-5" in out and "kwin_wa" in out
        assert names.read_text().splitlines()[1:] == ["task 1\tSecretG", "task 2\tOtherSe"]


# ------------------------------------------------------------------------------------------------ run-on-pc.sh, PLAN=gentle
GENTLE_STUB = r'''
import json, os, shlex, signal, subprocess, sys, time
from pathlib import Path
state = Path(os.environ["STATE"])
def log(word):
    with open(state / "calls", "a") as f:
        f.write(f"{time.time():.4f} {word} vramgentle {' '.join(sys.argv[1:])}\n")
what, args = sys.argv[1], sys.argv[2:]
if "--check-options" in args:                             # nothing is started: not a call that counts
    if "--wrong" in args or "--after-sign-mib" in args and int(args[args.index("--after-sign-mib") + 1]) > 192:
        print("vramgentle: these options do not go together", file=sys.stderr)
        sys.exit(1)
    sys.exit(0)
if what == "report":
    print(f"gentle report of {Path(args[0]).name}: {len(list(Path(args[0]).glob('*/result.json')))} turns")
    sys.exit(0)
if what == "cap":
    log("begin"); log("end")
    if (state / "cap").exists():
        print((state / "cap").read_text().strip())
        sys.exit(0)
    sys.exit(1)
option = lambda name, default=None: args[len(args) - args[::-1].index(name)] if name in args else default          # the last one counts, as for the real one
out, plan, hook = Path(option("--out")), option("--plan", "tearing:A,tearing:B,tearing:A,tearing:B,vsync:A,vsync:B").split(","), option("--at-first-sign")
stop = []
signal.signal(signal.SIGTERM, lambda *a: stop.append(1))
log("begin")
if (state / "cannot-run").exists():
    print("vramgentle: the kernel's video-memory accounting was not switched on for the test's cgroup", file=sys.stderr)
    log("end")
    sys.exit(2)
out.mkdir(parents=True)                                   # as the real one: it fails if the folder is there
print("the run's files are in /var/home/alice/tgos/out, written by alice on alices-pc", flush=True)
code = 0
for n, turn in enumerate(plan):
    mode, arm = turn.split(":")
    folder = out / f"{n:02d}-{mode}-{arm}"
    folder.mkdir()
    begin, child = time.monotonic(), None
    if hook:                                              # as the real one: split like a shell does, a session of its own, not waited for
        child = subprocess.Popen(shlex.split(hook), stdin=subprocess.DEVNULL, stdout=open(folder / "at-first-sign.log", "wb"), stderr=subprocess.STDOUT, start_new_session=True)
    end = time.monotonic() + float(os.environ["STUB_SECONDS"])
    while time.monotonic() < end and not stop:
        time.sleep(0.02)
    if child and not stop:
        child.wait(10)
    if (state / f"cut-off-in-{n}").exists():
        sys.exit(1)
    alarm = (state / f"alarm-in-{n}").read_text().strip() if (state / f"alarm-in-{n}").exists() else None
    (folder / "result.json").write_text(json.dumps({"mode": mode, "arm": arm, "alarm": alarm, "stopped": "somebody ended the test" if stop else None,
        "first_sign": {"kind": "commit_failed", "monotonic": begin + 0.1, "asked_mib": 15000} if arm == "A" and mode == "tearing" else None,
        "counts": {"commit_invalid": 3}, "times": {"turn": {"begin_monotonic": round(begin, 3), "end_monotonic": round(time.monotonic(), 3)}}}, indent=1) + "\n")
    if alarm or stop:
        code = 3 if alarm else 130
        break
log("end")
sys.exit(code)
'''
# sudo as in the first plan's tests, and like the real one it hands SIGTERM on to its program. With the file "gemwatch-deaf" the watch gets a stop file that never
# comes; with "gemwatch-stubborn" a program takes the watch's place that ends at SIGKILL only.
STUBBORN = r'''
import os, signal, sys, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
with open(sys.argv[sys.argv.index("--out") + 1], "w") as f:
    f.write(f"# gemwatch.py, process {os.getpid()}: a stand-in that does not listen\n1.0,sample,0,all,0,count=0+sections=0+read_ms=0\n")
time.sleep(60)
'''
SUDO = r'''[ "$1" = "-n" ] || { echo "sudo would ask" >&2; exit 1; }
shift
[ -e "$STATE/no-sudo" ] && { echo "sudo: a password is required" >&2; exit 1; }
echo "$(date +%s.%N) begin sudo $*" >>"$STATE/calls"
if [ -e "$STATE/gemwatch-deaf" ]; then
    set -- $(printf '%s\n' "$@" | sed 's#/gemwatch-\([a-z]*\)\.stop$#/never-\1.stop#')
fi
if [ -e "$STATE/gemwatch-stubborn" ]; then
    case "$*" in *--stop-file*) set -- python3 "$STATE/stubborn/gemwatch.py" "$@" ;; esac
fi
"$@" &
child=$!
trap 'kill -TERM $child 2>/dev/null' TERM
wait $child
code=$?
while kill -0 $child 2>/dev/null; do wait $child; code=$?; done
echo "$(date +%s.%N) end sudo $*" >>"$STATE/calls"
exit $code
'''
SYSTEMCTL = r'''[ "$1" = "--user" ] || exit 9
case "$2" in
is-active) [ -e "$STATE/slice-active" ] ;;
stop) echo "$*" >>"$STATE/systemctl"; [ -e "$STATE/slice-stays" ] && exit 1; rm -f "$STATE/slice-active" ;;
*) exit 9 ;;
esac
'''
WATCH = "sudo gemwatch.py --pid 1200 --out OUT/gemwatch/{0}.csv --stop-file OUT/raw/gemwatch-{0}.stop --seconds {1} --debugfs SYS/kernel/debug"
HOOK = "sudo -n env BO_SIZE=0 bash 'TOOLS/debugburst.sh' 'OUT/raw/debug' 0.3"
START, STATUS = "sudo trace.sh start 16384", "sudo trace.sh status"
MAIN = ["sudo true", "sudo true", START, "sudo trace.sh stop OUT/raw/idle", base.GEM, START, "vramgentle run --out OUT/main", "sudo trace.sh stop OUT/raw/main"]
THROUGH = [START, "vramgentle run --plan tearing:A,tearing:B --after-sign-mib 96 --out OUT/through", "sudo trace.sh stop OUT/raw/through"]
DEBUG = ["vramgentle cap OUT/main", START, f"vramgentle run --plan tearing:A --cap-mib 15064 --at-first-sign {HOOK} --out OUT/debug", "sudo debugburst.sh OUT/raw/debug 0.3",
         "sudo trace.sh stop OUT/raw/debug"]
END = [STATUS, base.GEM, STATUS]


class GentleDesk(base.Desk):
    """The desktop of the first plan's tests with the default plan: a vramgentle.py that writes what the real one writes, a debugfs with the card's folder and the
    links to it, /proc with the processes that the list names, and systemctl."""

    def __init__(self, tmp: Path):
        super().__init__(tmp)
        (tmp / "gentle.py").write_text(GENTLE_STUB)
        base.shim(self.bin, "sudo", SUDO)
        base.shim(self.bin, "systemctl", SYSTEMCTL)
        base.shim(self.bin, "journalctl", 'case "$*" in *--output=json*) cat "$STATE/journal.json" 2>/dev/null; exit 0 ;; *) cat "$STATE/journal" ;; esac\n')
        (self.sys / "kernel/debug/dri/0000:03:00.0/amdgpu_gem_info").write_text(LIST)
        for link in ("1", "129"):
            (self.sys / "kernel/debug/dri" / link).symlink_to("0000:03:00.0")
        proc(tmp, {1200: ("kwin_wayland", 5001), 1300: ("Xwayland", 5002), 2000: ("alice-game", 5003)})
        (self.state / "cap").write_text("15064\n")
        for name in ("PLAN", "HEAVY_I_KNOW", "S"):
            self.env.pop(name)
        self.env |= {"VRAMGENTLE": f"{sys.executable} {tmp / 'gentle.py'}", "STUB_SECONDS": "0.15", "GEMWATCH_WAIT": "2"}

    def called(self, word: str = "begin") -> list[str]:
        short = lambda x: x.replace(f"env BO_SIZE=0 bash {TOOLS}/", "").replace(str(TOOLS), "TOOLS").replace("python3 -I TOOLS/", "")          # noqa: E731
        return [short(x) for x in super().called(word)]

    def steps(self) -> list[str]:
        """What was called, without the watches: they are started beside the runs, so their place among the others is not fixed."""
        return [x for x in self.called() if "--stop-file" not in x]

    def watches(self) -> list[str]:
        return [x for x in self.called() if "--stop-file" in x]

    def nothing_left(self) -> bool:
        return (not self.instance.exists() and self.debug.read_text() == "0\n" and not subprocess.run(["pgrep", "-f", f"{TOOLS}/gemwatch.py --pid .*{self.out}/"], capture_output=True).stdout          # this desk's own; other tests run beside it
                and not list((self.out / "raw").glob("*.stop")))


@pytest.fixture
def desk(tmp_path):
    return GentleDesk(tmp_path)


def test_the_heavy_plan_is_refused_unless_it_is_asked_for_twice(desk):
    for env in ({"PLAN": "heavy"}, {"PLAN": "heavy", "HEAVY_I_KNOW": "no"}, {"PLAN": "heavy", "HEAVY_I_KNOW": ""}):
        code, out, err = desk.run(**env)
        assert code == 2 and out == "" and "PLAN=heavy is refused unless HEAVY_I_KNOW=yes is set too, because on 2026-12-22 its load disturbed other programs" in err, (env, err)
        assert desk.called() == [] and not desk.out.exists() and not desk.instance.exists()
    code, out, err = desk.run(PLAN="fast")
    assert code == 2 and "PLAN is gentle or heavy, not 'fast'" in err and desk.called() == []


def test_the_gentle_plan_one_thing_after_the_other(desk):
    outside = desk.outside()
    code, out, err = desk.run()
    assert (code, err) == (0, ""), (out, err, (desk.out / "log.txt").read_text())
    assert desk.steps() == [*MAIN, *THROUGH, *DEBUG, *END]
    assert desk.watches() == [WATCH.format("idle", 60), WATCH.format("main", 900), WATCH.format("through", 900), WATCH.format("debug", 900)]
    spans = desk.spans()
    span = lambda words: next(x for x in spans if words in x[2])               # noqa: E731
    for name in ("main", "through", "debug"):                                 # the trace and the watch run from before the run to after it; the watch is stopped first
        start = max(x for x in spans if x[2].endswith("trace.sh start 16384") and x[0] < span(f"--out {desk.out}/{name}")[0])
        run, watch_, stop = span(f"--out {desk.out}/{name}"), span(f"gemwatch/{name}.csv"), span(f"trace.sh stop {desk.out}/raw/{name}")
        assert start[1] <= watch_[0] <= run[0] + 0.5 and run[1] <= watch_[1] <= stop[0], name
    burst, debug = span("debugburst.sh"), span(f"--out {desk.out}/debug")
    assert debug[0] <= burst[0] and burst[1] <= span(f"trace.sh stop {desk.out}/raw/debug")[0]          # the debug lines were taken inside the debug turn, and were done before the trace was read
    assert desk.nothing_left() and desk.outside() == outside
    for name, lines in (("idle", 1), ("main", 6 * 0.15 * 2), ("through", 1), ("debug", 1)):
        text = (desk.out / f"gemwatch/{name}.csv").read_text()
        assert text.splitlines()[-1].startswith("# end: the stop file is there; ") and len([r for r in rows(desk.out / f"gemwatch/{name}.csv") if r[1] == "sample"]) >= lines, name
    assert sorted(p.name for p in (desk.out / "main").iterdir()) == ["00-tearing-A", "01-tearing-B", "02-tearing-A", "03-tearing-B", "04-vsync-A", "05-vsync-B", "report.txt"]
    assert sorted(p.name for p in (desk.out / "through").iterdir()) == ["00-tearing-A", "01-tearing-B", "report.txt"]
    assert (desk.out / "debug/00-tearing-A/at-first-sign.log").read_text().count("lines kept in") == 1
    s = desk.summary()
    for words in ("KI-82 with tearing, the gentle test: vramgentle.py", "Settings: PLAN=gentle GENTLE_ARGS='' BURST=0.3 TRACE_KIB=16384 BO_SIZE=33423360 TRACE_BO_SIZE=0 THROUGH_MIB=96", "End: all steps ran",
                  "The balloon's slice: tgosvramtest.slice was not there when the programs of the test had ended", "The kernel's debug value (drm.debug) before: 0; after: 0",
                  "  program 1: 8 buffers, 125 MiB on the card, 43 MiB elsewhere", "  program 3: pid-unchanged yes",
                  "  All 3 programs that held buffers before the test still ran afterwards with the same process id.",
                  "vramgentle.py report main:\ngentle report of main: 6 turns", "gentle report of through: 2 turns", "gentle report of debug: 1 turns", "kernel trace of main: tracer: function_graph",
                  "the compositor's buffers during main (gemwatch/main.csv): # end: the stop file is there", "======== per turn", "00-tearing-A: ", "05-vsync-B: ",
                  "Where a refused picture lay is known only for the checks counted", "the kernel's atomic debug lines:", "  put back: yes",
                  "publish/: home folders, the account's name and the PC's name were replaced"):
        assert words in s, words
    assert "The debug turn was not run" not in s and "alice" not in s
    setup = (desk.out / "raw/main/trace-setup.txt").read_text()
    assert "moves of buffers: every amdgpu_bo_move was recorded" in setup                             # the gentle plan's trace has no filter
    before = (desk.out / "raw/before.txt").read_text()
    assert "      2 kwin_wayland\n" in before                                                           # each list once, not once for each of the links to it
    assert "      1 alice-game\n" in before and "3\t2000\t5003\talice-game\t2\t" in (desk.out / "raw/programs-before.txt").read_text()
    assert (desk.out / "raw/gem-info-before.txt").read_text() == "== list 0\n" + LIST
    published = {str(p.relative_to(desk.out / "publish")): p.read_text() for p in (desk.out / "publish").rglob("*") if p.is_file()}
    assert not any("alice" in text for text in published.values()) and not [n for n in published if "gem-info" in n or "programs-" in n or n.startswith("raw")]
    assert {"SUMMARY.txt", "gemwatch/main.csv", "gemwatch/debug.csv", "gemwatch/idle.csv", "main/00-tearing-A/result.json", "main/report.txt", "analysis/main.txt", "main/trace-setup.txt",
            "debug/atomic-debug-info.txt", "debug/00-tearing-A/at-first-sign.log", "main.log"} <= set(published)
    assert published["main.log"] == "the run's files are in ~/tgos/out, written by <user> on <host>\n"


def test_an_alarm_in_a_turn_ends_everything_but_the_readings_and_the_summary(desk):
    (desk.state / "alarm-in-2").write_text("the journal has a line of the kind dumped_core")
    code, out, err = desk.run()
    assert code == 21, (code, out, err)
    assert desk.steps() == [*MAIN, *END] and desk.watches() == [WATCH.format("idle", 60), WATCH.format("main", 900)]          # no cap, no debug turn, no debug lines
    assert "End: the gentle test raised an alarm in main (02-tearing-A: the journal has a line of the kind dumped_core)" in desk.summary()
    assert desk.nothing_left() and (desk.out / "publish/SUMMARY.txt").exists() and (desk.out / "analysis/main.txt").exists() and (desk.out / "raw/after.txt").exists()


def test_a_result_that_cannot_be_read_counts_as_an_alarm(desk):
    """An answer that is missing is no good news: the run's exit code is 0 here, as it would be if the file were damaged afterward."""
    p = desk.start()
    assert base.until(lambda: (desk.out / "main/01-tearing-B/result.json").exists(), 30)
    (desk.out / "main/00-tearing-A/result.json").write_text('{"alarm": nul')
    assert p.wait(60) == 21 and desk.steps() == [*MAIN, *END]
    assert "raised an alarm in main (00-tearing-A: its result.json cannot be read)" in desk.summary()


def test_without_a_sign_in_main_the_debug_turn_is_not_run_and_the_summary_says_so(desk):
    (desk.state / "cap").unlink()
    code, out, err = desk.run()
    assert code == 0 and desk.steps() == [*MAIN, *THROUGH, "vramgentle cap OUT/main", *END]
    words = "no tearing:A turn of main saw a sign, so there is no level to stop the balloon at"
    assert f"The debug turn was not run: {words}" in desk.summary() and f"the debug turn is not run: {words}" in (desk.out / "log.txt").read_text() and "End: all steps ran" in desk.summary()
    (desk.state / "cap").write_text("about 15000\n")
    desk.out = desk.out.parent / "second"
    code, out, err = desk.run()
    assert code == 0 and "The debug turn was not run: 'vramgentle.py cap' printed 'about 15000' and not a number of MiB" in desk.summary() and not (desk.out / "debug").exists()


@pytest.mark.parametrize("why, code, words", [("cannot-run", 22, "vramgentle.py did not run main to its end (exit code 2; see main.log)"),
                                              ("cut-off-in-3", 22, "vramgentle.py did not run main to its end (exit code 1; see main.log)")])
def test_a_run_that_did_not_come_to_its_end_is_not_followed_by_the_debug_turn(desk, why, code, words):
    (desk.state / why).write_text("")
    r_code, out, err = desk.run()
    assert r_code == code and desk.steps() == [*MAIN, *END] and f"End: {words}" in desk.summary() and desk.nothing_left()


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_a_stopped_gentle_experiment_ends_its_run_its_watch_and_its_trace(desk, sig):
    (desk.state / "slice-active").write_text("")                              # the balloon's slice outlives the run that was cut short
    p = desk.start(STUB_SECONDS="30")
    assert base.until(lambda: "vramgentle run --out OUT/main" in desk.called() and (desk.out / "gemwatch/main.csv").exists(), 30)
    time.sleep(0.3)
    os.kill(p.pid, sig)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 130, (p.returncode, out, err)
    assert desk.steps() == [*MAIN, *END] and desk.nothing_left()
    assert json.loads((desk.out / "main/00-tearing-A/result.json").read_text())["stopped"] == "somebody ended the test"          # vramgentle.py ended in its own orderly way
    assert (desk.out / "gemwatch/main.csv").read_text().splitlines()[-1].startswith("# end: the stop file is there") and (desk.out / "raw/main/trace.txt.xz").exists()
    assert (desk.state / "systemctl").read_text() == "--user stop tgosvramtest.slice\n" and not (desk.state / "slice-active").exists()
    s = desk.summary()
    assert "End: somebody ended the experiment" in s and "The balloon's slice: the slice tgosvramtest.slice was still there after the test; it was stopped" in s


def test_the_gentle_experiment_stops_at_once_when_kwin_is_gone(desk):
    p = desk.start(STUB_SECONDS="30")
    assert base.until(lambda: "vramgentle run --out OUT/main" in desk.called(), 30)
    began = time.monotonic()
    (desk.state / "pids-kwin_wayland").write_text("1999\n")
    out, err = p.communicate(timeout=60)
    assert p.returncode == 20 and time.monotonic() - began < 8, (p.returncode, out, err)
    assert desk.steps() == [*MAIN, *END] and desk.nothing_left() and "End: KWin ended or was started again" in desk.summary()
    assert "STOPPED: KWin ended or was started again; vramgentle.py is asked to end" in (desk.out / "log.txt").read_text()


def test_a_slice_that_is_still_there_at_the_end_is_stopped_and_named(desk):
    (desk.state / "slice-active").write_text("")
    code, out, err = desk.run()
    assert code == 0 and (desk.state / "systemctl").read_text() == "--user stop tgosvramtest.slice\n"
    assert "the slice tgosvramtest.slice was still there after the test; it was stopped" in out and "it was stopped" in desk.summary()
    (desk.state / "slice-active").write_text("")
    (desk.state / "slice-stays").write_text("")
    desk.out = desk.out.parent / "second"
    code, out, err = desk.run()
    assert code == 0 and "THE SLICE tgosvramtest.slice WAS STILL THERE AND COULD NOT BE STOPPED (see log.txt); try: systemctl --user stop tgosvramtest.slice" in desk.summary()


def test_a_watch_that_does_not_end_at_its_stop_file_is_ended_through_sudo(desk):
    (desk.state / "gemwatch-deaf").write_text("")
    code, out, err = desk.run(GEMWATCH_WAIT="1")
    assert code == 0, (out, err)
    assert out.count("gemwatch.py did not end at its stop file within 1 s; it is ended through sudo") == 4 and desk.nothing_left()
    assert (desk.out / "gemwatch/main.csv").read_text().splitlines()[-1].startswith("# end: signal SIGTERM; ")
    assert len([x for x in desk.called() if x.startswith("sudo kill -TERM ")]) == 4 and not [x for x in desk.called() if "kill -KILL" in x]


def test_a_watch_that_does_not_end_at_a_signal_either_is_killed_by_its_own_number(desk):
    base.write(desk.state, {"gemwatch-stubborn": "", "stubborn/gemwatch.py": STUBBORN})
    (desk.state / "cap").unlink()                                             # two watches are enough: the idle second and main
    code, out, err = desk.run(GEMWATCH_WAIT="1", THROUGH_MIB="0")
    assert code == 0, (out, err)
    assert out.count("gemwatch.py did not end at its stop file within 1 s; it is ended through sudo") == 2 and "COULD NOT BE ENDED" not in out
    kills = [x for x in desk.called() if x.startswith("sudo kill ")]
    assert [x.split()[2] for x in kills[:2]] == ["-TERM", "-KILL"] and len([x for x in kills if "-KILL" in x]) >= 2
    assert not subprocess.run(["pgrep", "-f", "stubborn/gemwatch.py"], capture_output=True).stdout and desk.nothing_left()


def test_nothing_is_run_when_the_compositors_buffers_cannot_be_read(desk):
    (desk.sys / "kernel/debug/dri/0000:03:00.0/amdgpu_gem_info").write_text(LIST.replace("pid     1200 ", "pid     1201 "))
    code, out, err = desk.run()
    assert code == 15 and "the list of the compositor's buffers could not be read" in out
    assert desk.steps() == ["sudo true", "sudo true", START, "sudo trace.sh stop OUT/raw/idle", STATUS] and desk.nothing_left() and not (desk.out / "main").exists()


@pytest.mark.parametrize("env, words", [({"BURST": "5.5"}, "BURST has to be more than 0 and at most 5 seconds"), ({"BURST": "3s"}, "BURST has to be a number of seconds"),
                                        ({"TRACE_BO_SIZE": "all"}, "have to be whole numbers"), ({"GEMWATCH_SECONDS": "1e3"}, "have to be whole numbers"),
                                        ({"THROUGH_MIB": "64.5"}, "have to be whole numbers"), ({"THROUGH_MIB": "257"}, "THROUGH_MIB=257 is not possible with these options (at most 192 with the driver's --hold 4): vramgentle: "),
                                        ({"THROUGH_MIB": "256"}, "THROUGH_MIB=256 is not possible with these options"), ({"GENTLE_ARGS": "--wrong"}, "vramgentle.py does not take GENTLE_ARGS='--wrong'")])
def test_wrong_settings_of_the_gentle_plan_are_refused_before_anything_starts(desk, env, words):
    code, out, err = desk.run(**env)
    assert code == 2 and words in err and [x for x in desk.called() if x != "sudo true"] == [] and not desk.out.exists()


@pytest.mark.parametrize("through, code", [("192", 0), ("193", 1), ("256", 1)])
def test_the_real_driver_says_which_through_mib_its_time_allows(tmp_path, through, code):
    r = subprocess.run([sys.executable, "bench/vramgentle.py", "run", "--check-options", "--after-sign-mib", through, "--out", str(tmp_path / "x")], cwd=base.REPO, capture_output=True, text=True, timeout=60)
    assert r.returncode == code and not (tmp_path / "x").exists() and (code == 0 or "--after-sign-mib" in r.stderr), r


HARM = json.dumps({"_COMM": "systemd-coredum", "MESSAGE_ID": "fc2e22bc6ee647b6b90729ab34a250b1", "MESSAGE": "Process 4000 (SecretGame) of user 1000 dumped core."})


def test_harm_between_two_runs_ends_everything(desk):
    """vramgentle.py looks at the journal while it runs. A program that dies between two runs is seen by this script."""
    p = desk.start()
    assert base.until(lambda: any(x.startswith("vramgentle run --out") for x in desk.called()), 30)
    (desk.state / "journal.json").write_text(HARM + "\n")
    out, err = p.communicate(timeout=60)
    assert p.returncode == 21 and desk.steps() == [*MAIN, *END] and desk.nothing_left(), (p.returncode, out, err)
    assert "End: harm since the experiment began: the journal has a line of the kind dumped_core" in desk.summary() and "Secret" not in desk.summary()


def test_harm_after_the_last_run_is_an_alarm_too(desk):
    p = desk.start()
    assert base.until(lambda: any("--at-first-sign" in x for x in desk.called()), 60)
    (desk.state / "journal.json").write_text(HARM + "\n")
    assert p.wait(60) == 21 and desk.steps() == [*MAIN, *THROUGH, *DEBUG, *END] and "End: harm since the experiment began" in desk.summary()


def test_ctrl_z_does_not_stop_the_script_with_the_card_full(desk):
    p = subprocess.Popen(["bash", str(TOOLS / "run-on-pc.sh"), str(desk.out)], cwd=base.REPO, env=desk.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         process_group=0)                                     # a group of its own in this session: the kernel does not stop a group that has no parent in its session
    assert base.until(lambda: any(x.startswith("vramgentle run --out") for x in desk.called()), 30)
    os.killpg(p.pid, signal.SIGTSTP)                                          # as the terminal does: the whole group
    try:
        code = p.wait(60)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        code = "it was stopped"
    assert code == 0 and desk.steps() == [*MAIN, *THROUGH, *DEBUG, *END]


def test_no_name_of_a_program_or_of_the_account_is_published(desk):
    """The trace's tasks are numbered; the names are in raw/ only. A home folder in the balloon's log is replaced; the number of an account may stay."""
    k = base.scenario()
    k.comm[base.GAME] = "SecretGame.exe"
    (desk.fresh / "trace").write_text(k.graph())
    p = desk.start()
    assert base.until(lambda: (desk.out / "main/00-tearing-A").exists(), 30)
    (desk.out / "main/00-tearing-A/balloon.csv").write_text("# charge is read from /sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/tgosvramtest.slice/dmem.current\n# started in /var/home/alice/tgos\n")
    assert p.wait(60) == 0
    published = {str(f.relative_to(desk.out / "publish")): f.read_text() for f in (desk.out / "publish").rglob("*") if f.is_file()}
    assert not [n for n, text in published.items() if "SecretG" in text or "alice" in text]
    assert "task 1" in published["analysis/main.txt"] and "task 1" in published["analysis/main.json"]
    assert "task 1\tSecretG" in (desk.out / "raw/task-names.txt").read_text() and not [n for n in published if "task-names" in n]
    assert published["main/00-tearing-A/balloon.csv"].startswith("# charge is read from /sys/fs/cgroup/user.slice/user-1000.slice/") and published["main/00-tearing-A/balloon.csv"].endswith("# started in ~/tgos\n")


FIXED_NAMES = ("charge: /user@1000.service/tgosvramtest.slice/tgos-ki82-balloon.scope/dmem.current\nunits tgos-ki82 tgos-vramgentle-window.scope\n"
               "python3 -m tgosbench.vramballoon\nin /var/tmp/tgos-ki82-freeze/x and evidence/fixes/vram-full/tearing/trace.sh\n")


@pytest.mark.parametrize("host, more, kept", [
    ("vramtest", "", True), ("bench", "", True), ("gosv", "", True),          # wholly inside a fixed name
    ("vramtest", "myvramtest2\n", False),                                    # and once more somewhere else
    ("vramtest", "xtgosvramtest.slice\n", False), ("bench", "tgosbenchmark\n", False),          # a longer word that only has a fixed name in it
    ("ki82-freeze", "", False), ("e-tgos", "the-tgos-ki82\n", False)])          # partly outside of one
def test_a_name_inside_the_tests_own_fixed_names_holds_no_file_back(desk, host, more, kept):
    base.shim(desk.bin, "uname", f'[ "$1" = "-n" ] && {{ echo {host}; exit 0; }}\nexec {base.shutil.which("uname")} "$@"\n')
    p = desk.start(THROUGH_MIB="0")
    assert base.until(lambda: (desk.out / "main/00-tearing-A").exists(), 30)
    (desk.out / "main/00-tearing-A/notes.txt").write_text(FIXED_NAMES + more)
    out, err = p.communicate(timeout=120)
    assert p.returncode == 0, (out, err)
    note, published = desk.summary().splitlines()[-1], desk.out / "publish/main/00-tearing-A/notes.txt"
    assert note.startswith("publish/: ") and published.exists() is kept and ("main/00-tearing-A/notes.txt" in note) is not kept, note
    assert not kept or published.read_text() == FIXED_NAMES and f" {host}" not in note


def test_the_real_driver_s_limit_is_what_the_script_says(desk):
    """The script has no limit of its own: with a shorter hold the driver takes more than 192, and the script does too."""
    (desk.state / "session-7").write_text("Type=wayland\nClass=user\nActive=yes\nLockedHint=yes\n")          # so nothing is started, whatever the options
    real = f"{sys.executable} bench/vramgentle.py"
    for env, code, words in (({"THROUGH_MIB": "192"}, 12, "the session is locked"), ({"THROUGH_MIB": "193"}, 2, "THROUGH_MIB=193 is not possible with these options (at most 192 with the driver's --hold 4): "),
                             ({"THROUGH_MIB": "257"}, 2, "THROUGH_MIB=257 is not possible with these options (at most 192 with the driver's --hold 4): "),
                             ({"THROUGH_MIB": "256", "GENTLE_ARGS": "--hold 3"}, 12, "the session is locked")):
        got, out, err = desk.run(VRAMGENTLE=real, **env)
        assert got == code and words in err and not desk.out.exists(), (env, got, err)


def test_the_summary_counts_the_ring_buffers_without_a_place(desk):
    p = desk.start()
    assert base.until(lambda: any(x.startswith("vramgentle run --out") for x in desk.called()), 30)
    (desk.sys / "kernel/debug/dri/0000:03:00.0/amdgpu_gem_info").write_text(LIST.replace("\t\t0x00000002:      1048576 byte UNKNOWN\n", "\t\t0x00000002:     11010048 byte NONE NO_CPU_ACCESS\n\t\t0x00000003:     11010048 byte VRAM\n"))
    assert p.wait(60) == 0 and "that have no place: before 1, after 2." in desk.summary()


def test_the_gentle_plan_does_not_start_beside_another_run_or_without_root(desk):
    (desk.state / "pids-vramfull").write_text("4321\n")
    code, out, err = desk.run()
    assert code == 13 and "is running already" in err and desk.called() == []
    (desk.state / "pids-vramfull").unlink()
    (desk.state / "no-sudo").write_text("")
    code, out, err = desk.run()
    assert code == 11 and desk.called() == [] and not desk.out.exists()


def test_more_arguments_reach_every_run_and_the_scripts_own_come_last(desk):
    code, out, err = desk.run(GENTLE_ARGS="--hold 6 --plan vsync:A,tearing:A")
    assert code == 0 and "vramgentle run --hold 6 --plan vsync:A,tearing:A --out OUT/main" in desk.steps()
    assert "vramgentle run --hold 6 --plan vsync:A,tearing:A --plan tearing:A,tearing:B --after-sign-mib 96 --out OUT/through" in desk.steps()
    assert f"vramgentle run --hold 6 --plan vsync:A,tearing:A --plan tearing:A --cap-mib 15064 --at-first-sign {HOOK} --out OUT/debug" in desk.steps()
    assert sorted(p.name for p in (desk.out / "main").iterdir() if p.is_dir()) == ["00-vsync-A", "01-tearing-A"]


def test_a_program_that_is_gone_after_the_test_is_named_by_its_number_only(desk):
    p = desk.start()
    assert base.until(lambda: "vramgentle run --out OUT/main" in desk.called(), 30)
    (desk.proc / "2000/stat").unlink()
    assert p.wait(60) == 0
    s = desk.summary()
    assert "  program 3: pid-unchanged no\n" in s and "  1 OF THE 3 PROGRAMS THAT HELD BUFFERS BEFORE THE TEST DO NOT RUN ANY MORE WITH THE SAME PROCESS ID: program 3." in s and "alice" not in s
    assert "alice-game" in (desk.out / "raw/programs-before.txt").read_text() and not any("alice" in f.read_text() for f in (desk.out / "publish").rglob("*") if f.is_file())


def test_the_run_with_pressure_that_goes_on_comes_between_main_and_debug_and_only_after_a_whole_main(desk):
    code, out, err = desk.run(THROUGH_MIB="64")
    assert code == 0 and desk.steps() == [*MAIN, START, "vramgentle run --plan tearing:A,tearing:B --after-sign-mib 64 --out OUT/through", "sudo trace.sh stop OUT/raw/through", *DEBUG, *END]
    assert "THROUGH_MIB=64" in desk.summary() and (desk.out / "analysis/through.txt").exists() and (desk.out / "publish/through/00-tearing-A/result.json").exists()
    desk.out = desk.out.parent / "second"                                     # 0: the run is left out, and the debug turn still comes
    (desk.state / "calls").unlink()
    code, out, err = desk.run(THROUGH_MIB="0")
    assert code == 0 and desk.steps() == [*MAIN, *DEBUG, *END] and not (desk.out / "through").exists()
    desk.out = desk.out.parent / "third"                                      # an alarm in main: neither of the two
    (desk.state / "calls").unlink()
    (desk.state / "alarm-in-5").write_text("the journal has a line of the kind dumped_core")
    code, out, err = desk.run()
    assert code == 21 and desk.steps() == [*MAIN, *END] and not (desk.out / "through").exists()


def test_an_alarm_in_the_run_with_pressure_that_goes_on_ends_everything_before_the_debug_turn(desk):
    p = desk.start()
    assert base.until(lambda: (desk.out / "main/05-vsync-B/result.json").exists(), 30)
    (desk.state / "alarm-in-1").write_text("the journal has a line of the kind refused_submission")          # main's turn 1 is over: this is turn 1 of through
    assert p.wait(60) == 21, (desk.out / "log.txt").read_text()
    assert desk.steps() == [*MAIN, *THROUGH, *END] and desk.nothing_left()
    assert "End: the gentle test raised an alarm in through (01-tearing-B: the journal has a line of the kind refused_submission)" in desk.summary()
