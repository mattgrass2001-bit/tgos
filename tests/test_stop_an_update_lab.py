"""lab/stop-an-update.py finds the moment that is meant (KI-285): here with a process that writes a file as ostree does, and with a pipe in place of the kernel's."""
import importlib.util
import json
import os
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


@pytest.mark.parametrize("ours, word", [(True, "=="), (False, "!=")])
def test_the_kernel_is_asked_for_big_files_of_the_right_program_only(stop, ours, word):
    k = stop.Kernel(ours)
    for event in ("fsverity_enable", "fsverity_tree_done"):
        assert {f.name: f.read_text() for f in (stop.here / "events/fsverity" / event).iterdir()} == {"filter": f'data_size >= {100 * MB} && comm {word} "tgos-verity-mig"', "enable": "1"}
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
    monkeypatch.setattr(stop, "busy", lambda: [])
    monkeypatch.setattr(stop, "sh", lambda c: asked.append(c) or "said")
    monkeypatch.setattr(stop, "programs", lambda names: [])
    monkeypatch.setattr(stop, "read_only", lambda: wrong)
    monkeypatch.setattr(stop.time, "sleep", lambda s: None)
    monkeypatch.setattr(stop, "load", lambda kind: [says(*x) for x in lines] and None or (None, lambda: False))
    stop.rounds(1)
    said = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert said == {**dict.fromkeys(("switch", "switched", "written", "ended", "too late"), 0), word: 1, "read-only": wrong and "uupd.service"}
    assert "systemctl stop uupd.service" in asked and "staging-*" in asked[0]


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
def test_a_command_of_the_program_is_one_that_bash_can_read(stop, monkeypatch):
    said = []
    monkeypatch.setattr(stop, "sh", said.append)
    stop.nothing_half_done()
    assert subprocess.run(["bash", "-n", "-c", said[0]]).returncode == 0
