"""lab/stop-an-update.py finds the moment that is meant (KI-285): here with a process that writes a file as ostree does, and with a pipe in place of the kernel's."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("stop_an_update", Path(__file__).resolve().parents[1] / "lab/stop-an-update.py")
MB = 1 << 20
# As ostree does it: a file without a name gets its full length first, then the data piece by piece, then it is worked on for a while, and closed.
OSTREE = """
import os, sys, time
folder, size, pause, after, then = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
fd = os.open(folder, os.O_TMPFILE | os.O_WRONLY)
os.truncate(fd, size)
print("begun", flush=True)
for n in range(16):
    os.lseek(fd, size // 16, os.SEEK_CUR)
    time.sleep(pause)
print("written", flush=True)
time.sleep(after)
os.close(fd)
time.sleep(then)
"""


@pytest.fixture
def stop(tmp_path, monkeypatch):
    m = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(m)
    here = tmp_path / "tracing/instances/lab-stop"
    for event in ("fsverity_enable", "fsverity_tree_done"):
        (here / "events/fsverity" / event).mkdir(parents=True)
    os.mkfifo(here / "trace_pipe")
    monkeypatch.setattr(m, "TRACING", str(tmp_path / "tracing"))
    real = m.programs                                              # other tests run at the same time, and have an "ostree" of their own
    monkeypatch.setattr(m, "programs", lambda names: [p for p in real(names) if f"PPid:\t{os.getpid()}\n" in Path(f"/proc/{p}/status").read_text()])
    m.here = here
    return m


@pytest.fixture
def says(stop):
    """The kernel's own lines, in the form of TP_printk() in include/trace/events/fsverity.h of Linux 7.3.9."""
    keep = []

    def line(what, ino, end="\n"):
        if not keep:
            keep.append(os.open(stop.here / "trace_pipe", os.O_WRONLY))
        rest = " root_hash 00aa digest sha256:00" if what == "tree_done" else ""
        os.write(keep[0], f"           <...>-2041    [001] .....   317.123456: fsverity_{what}: ino {ino} data_size 1073741824 tree_size 8454144 merkle_block 4096 levels 3{rest}{end}".encode())
    yield line
    for fd in keep:
        os.close(fd)


def ostree(folder, size=1 << 30, pause=0.02, after=0.0, then=0.0):
    (folder / "repo/tmp").mkdir(parents=True, exist_ok=True)
    program = folder / "ostree"
    program.write_text(OSTREE)
    p = subprocess.Popen([sys.executable, "-I", program, folder / "repo/tmp", *map(str, (size, pause, after, then))], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline() == "begun\n"
    return p


@pytest.mark.parametrize("ours, word, least", [(True, "==", 1024), (False, "!=", 100)])
def test_the_kernel_is_asked_for_big_files_of_the_right_program_only(stop, ours, word, least):
    """TGOS's program was stopped at a file of the base that is larger than 100 MB and had fs-verity before: the kernel says "enable" before it finds that out."""
    k = stop.Kernel(ours)
    for event in ("fsverity_enable", "fsverity_tree_done"):
        assert {f.name: f.read_text() for f in (stop.here / "events/fsverity" / event).iterdir()} == {"filter": f'data_size >= {least * MB} && comm {word} "tgos-verity-mig"', "enable": "1"}
    k.look()
    assert k.asked == k.finished == set()
    k.close()


def test_a_file_that_has_its_full_length_is_not_written_yet(stop, tmp_path):
    """ostree gives a file its length before the first byte: the program took that for the end, and stopped every update seconds too early."""
    k, p = stop.Kernel(False), ostree(tmp_path, pause=0.05, after=5)
    began = time.time()
    assert stop.moment(k, lambda: p.poll() is None, 20) == "written"
    assert time.time() - began > 0.05 * 15
    assert p.poll() is None                                        # and it is stopped while the file is worked on, a second later at most
    p.kill()
    assert p.stdout.read() == "written\n"
    k.close()


def test_a_file_that_is_closed_at_once_counts_too(stop, tmp_path):
    k, p = stop.Kernel(False), ostree(tmp_path, then=5)
    began = time.time()
    assert stop.moment(k, lambda: p.poll() is None, 20) == "written" and time.time() - began < 3
    p.kill()
    k.close()


def test_a_file_below_the_size_is_not_the_big_one(stop, tmp_path):
    k, p = stop.Kernel(False), ostree(tmp_path, size=300 * MB, after=0.2)
    assert stop.moment(k, lambda: p.poll() is None, 20) == "ended"
    k.close()


def test_a_file_that_is_only_read_is_not_written(stop, tmp_path):
    """An update whose layer was loaded a moment before the last stop only reads the big file, for its digest. Such rounds counted as stops at the right moment."""
    objects = tmp_path / "repo/objects"
    objects.mkdir(parents=True)
    with open(objects / "aa.file", "wb") as f:
        f.truncate(1 << 30)
    program = tmp_path / "ostree"
    program.write_text("import os, sys, time\nfd = os.open(sys.argv[1], os.O_RDONLY)\nos.lseek(fd, 0, os.SEEK_END)\nprint('begun', flush=True)\ntime.sleep(1)\n")
    k, p = stop.Kernel(False), subprocess.Popen([sys.executable, "-I", program, objects / "aa.file"], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline() == "begun\n"
    assert stop.moment(k, lambda: p.poll() is None, 20) == "ended"
    k.close()


def test_the_kernels_word_comes_first(stop, says, tmp_path):
    k, p = stop.Kernel(False), ostree(tmp_path, pause=0.3, after=5)
    says("enable", 8, end="")                                      # half a line is no line
    k.look()
    assert not k.asked
    says("tree_done", 9)                                           # the rest of that line
    assert stop.moment(k, lambda: True, 20) == "switch" and k.asked == {"8"} and not k.finished
    p.kill()
    k.close()


def test_nothing_comes(stop):
    k = stop.Kernel(True)
    assert stop.moment(k, lambda: True, 0.1, ours=True) == "too late"
    k.close()


@pytest.mark.parametrize("lines, word", [([("enable", 8)], "switch"), ([("enable", 8), ("tree_done", 8)], "switched"), ([("enable", 8), ("tree_done", 9)], "switch"),
                                         ([("enable", 8), ("tree_done", 8), ("enable", 9)], "switch"), ([], "ended")], ids=str)
@pytest.mark.parametrize("wrong", ["", "Read-only file system"])
def test_a_round_says_whether_the_kernel_was_stopped_in_the_middle(lines, word, wrong, stop, says, monkeypatch, capsys):
    """What it says of the file AFTER the stop decides: the kernel may have been quicker."""
    asked = []
    monkeypatch.setattr(stop, "nothing_is_there_yet", lambda: asked.append("nothing is there yet"))
    monkeypatch.setattr(stop, "busy", lambda: [])
    monkeypatch.setattr(stop, "sh", lambda c: asked.append(c) or "said")
    monkeypatch.setattr(stop, "programs", lambda names: [])
    monkeypatch.setattr(stop, "read_only", lambda: wrong)
    monkeypatch.setattr(stop.time, "sleep", lambda s: None)
    monkeypatch.setattr(stop, "load", lambda kind: [says(*x) for x in lines] and None or (None, lambda: False))
    stop.rounds(1)
    said = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert said == {**dict.fromkeys(("switch", "switched", "written", "ended", "too late"), 0), word: 1, "read-only": wrong and "uupd.service"}
    assert "systemctl stop uupd.service" in asked and asked[0] == "nothing is there yet"


@pytest.mark.parametrize("before, after, when, finished", [("", "tree_done", "switch", True), ("", "", "switch", False), ("tree_done", "", "switched", True)])
def test_the_stop_of_our_own_program(before, after, when, finished, stop, says, monkeypatch, capsys):
    monkeypatch.setattr(stop, "read_only", lambda: "")
    kernel = stop.Kernel
    monkeypatch.setattr(stop, "Kernel", lambda ours: (kernel(ours), says("enable", 8), before and says(before, 8))[0])
    monkeypatch.setattr(stop, "sh", lambda c: after and says(after, 8))
    stop.main("walk")
    said = json.loads(capsys.readouterr().out)
    assert (said["when"], said["finished"], said["read-only"]) == (when, finished, "")


def test_who_reads_the_kernels_count(stop, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(stop, "COUNT", str(tmp_path))
    stop.main("listen")
    assert (tmp_path / "trigger").read_text() == "hist:keys=common_pid.execname"
    (tmp_path / "hist").write_text("""# event histogram
#
# trigger info: hist:keys=common_pid.execname:vals=hitcount:sort=hitcount:size=2048 [active]
#

{ common_pid: ostree          [      2041] } hitcount:         12
{ common_pid: tgos-verity-mig [      2207] } hitcount:       4031
{ common_pid: ostree          [      2044] } hitcount:          3

Totals:
    Hits: 4046
    Entries: 3
    Dropped: 0
""")
    stop.main("who")
    assert capsys.readouterr().out.splitlines() == ["it counts", '{"ostree": 15, "tgos-verity-mig": 4031}']


@pytest.mark.skipif(not shutil.which("unshare"), reason="util-linux is not here")
def test_a_command_of_the_program_is_one_that_bash_can_read(stop, monkeypatch, tmp_path):
    said = []
    (tmp_path / "layers").write_text("")
    monkeypatch.setattr(stop, "LAYERS", str(tmp_path / "layers"))
    monkeypatch.setattr(stop, "sh", lambda c: said.append(c) or ("ostree/container/blob/sha256_3A_aa" if "--list" in c else ""))
    stop.nothing_is_there_yet()
    assert len(said) == 3 and all(subprocess.run(["bash", "-n", "-c", c]).returncode == 0 for c in said)
    inner = re.search(r"sh -c '(.*)'$", said[1])[1]
    assert subprocess.run(["sh", "-n", "-c", inner]).returncode == 0


def test_an_update_that_waits_for_another_unit_goes_on(stop, tmp_path, monkeypatch):
    """uupd.service is "inactive" until the unit before it is through. 20 rounds ended at once for that reason, and looked like updates that had nothing to do."""
    (tmp_path / "systemctl").write_text("#!/bin/sh\n[ $1 = start ] && exec sleep 0.6\n[ $1 = show ] && echo inactive\nexit 0\n")
    (tmp_path / "systemctl").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    p, goes_on = stop.load("uupd.service")
    assert p is None and goes_on()
    time.sleep(1.5)
    assert not goes_on()


def test_what_a_stopped_update_left_goes(stop, tmp_path, monkeypatch):
    """The half-done files, and also a layer that was finished: the next update has to write the big file again."""
    here, asked, left = tmp_path / "layers", [], []
    here.write_text("ostree/container/blob/base ostree/container/image/old")
    monkeypatch.setattr(stop, "LAYERS", str(here))
    monkeypatch.setattr(stop, "sh", lambda c: asked.append(c) or ("ostree/container/blob/base\nostree/container/blob/new\nostree/container/image/old" if "--list" in c else
                                                                  "".join(left) if c.startswith("find") else ""))
    stop.nothing_is_there_yet()
    did = next(c for c in asked if c.startswith("unshare"))
    assert did.count("--delete") == 1 and "--delete ostree/container/blob/new;" in did and "staging-*" in did and '/objects -name "*.file" -size 1024M -delete' in did
    left.append("/sysroot/ostree/repo/objects/aa/bb.file")
    with pytest.raises(SystemExit, match="aa/bb.file"):
        stop.nothing_is_there_yet()


@pytest.mark.parametrize("late", [True, False])
def test_a_restart_is_looked_at_until_the_end(late, stop, says, tmp_path, monkeypatch, capsys):
    """An updater may ask for the switch between the word and its end: the console says so, because the connection may be gone by then."""
    said, console, real = [], tmp_path / "kmsg", open
    monkeypatch.setattr(stop, "nothing_is_there_yet", lambda: None)
    monkeypatch.setattr(stop, "busy", lambda: [])
    monkeypatch.setattr(stop, "load", lambda kind: (None, lambda: True))
    monkeypatch.setattr(stop, "moment", lambda *a: "written")
    monkeypatch.setattr(stop, "JUST_BEFORE", str(tmp_path / "before"))
    monkeypatch.setattr(stop, "open", lambda f, *a: real(console if f == "/dev/kmsg" else f, *a), raising=False)
    monkeypatch.setattr(stop, "sh", lambda c: said.append(c) or (late and says("enable", 8)))

    class Ended(Exception):
        pass

    def sleep(s, looks=[]):                                        # systemd ends the program with the last look
        looks.append(s)
        if len(looks) > 3:
            raise Ended
    monkeypatch.setattr(stop.time, "sleep", sleep)
    try:
        stop.main("restart", "kept-1")
    except Ended:
        assert not late
    assert said == ["systemctl reboot"] and (tmp_path / "before").read_text() == "kept-1"
    assert capsys.readouterr().out.split() == ["written"] + ["switch"] * late and console.exists() == late


USAGE = """Overall:
    Device unallocated:\t\t           1048576
    Global reserve:\t\t          10485760\t(used: 0)

Data,single: Size:42394976256, Used:14126419968 (33.32%)
   /dev/vda3\t42394976256

Metadata,DUP: Size:1610612736, Used:%d (59.82%%)
   /dev/vda3\t3221225472
"""


def test_the_metadata_is_filled_until_little_is_left(stop, tmp_path, monkeypatch, capsys):
    """Room of 600 MB and more was left before, and the kernel never has to wait for room then: no stop could do harm, on no version."""
    used = [963493888]

    def sh(c):
        if c.startswith("btrfs filesystem usage"):
            return USAGE.replace("33.32%", "33.32%%") % used[0]
        return "ostree/container/blob/base"
    monkeypatch.setattr(stop, "sh", sh)
    monkeypatch.setattr(stop, "LAYERS", str(tmp_path / "layers"))
    monkeypatch.setattr(stop, "FILL", str(tmp_path / "fill"))
    monkeypatch.setattr(stop.os, "sync", lambda: used.__setitem__(0, 963493888 + (len(list((tmp_path / "fill").glob("small-*"))) * 200 << 20)))
    monkeypatch.setattr(stop.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1))
    stop.tight()
    assert stop.room() <= stop.LEFT and "room for metadata: 607 MB, then 7 MB" in capsys.readouterr().out
    assert (tmp_path / "layers").read_text() == "ostree/container/blob/base"
