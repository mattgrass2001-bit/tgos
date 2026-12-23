"""tools/stall.py: it stops the processes of a test run at random and continues them, to find tests that depend on timing.

These tests must not depend on timing themselves. A process counts its own continues (the kernel hands SIGCONT to its handler each time), and a standstill is
checked only as "at least so long", which a busy machine cannot make shorter."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "stall.py"

# Runs for argv[1] seconds, counts how often it was continued and notes the longest time between two of its own clock readings. argv[2]: a file for the result.
# argv[3], if there: seconds for a child of the same kind, whose file is argv[2] + ".child".
COUNTS = """
import signal, subprocess, sys, time
continued = []
signal.signal(signal.SIGCONT, lambda *x: continued.append(1))
child = subprocess.Popen([sys.executable, "-c", open(sys.argv[4]).read(), sys.argv[3], sys.argv[2] + ".child"]) if len(sys.argv) > 3 else None
end, last, longest = time.monotonic() + float(sys.argv[1]), time.monotonic(), 0.0
while (now := time.monotonic()) < end:
    longest, last = max(longest, now - last), now
    time.sleep(0.002)
if child:
    child.wait()
open(sys.argv[2], "w").write(f"{len(continued)} {longest:.3f}")
"""


def stall(*args: str, timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(TOOL), *args], capture_output=True, text=True, timeout=timeout)


def fields(pid: int | str) -> list[bytes]:
    """What /proc/PID/stat says after the program's name: the state, the parent, ... Empty: the process is gone. In bytes: a name need not be text."""
    try:
        return Path(f"/proc/{pid}/stat").read_bytes().rpartition(b")")[2].split()
    except OSError:
        return []


def state(pid: int) -> str | None:
    return fields(pid)[0].decode() if fields(pid) else None


def test_the_exit_code_is_the_command_s_and_the_stalls_are_counted():
    done = stall("--", sys.executable, "-c", "import sys; sys.exit(7)")
    assert done.returncode == 7 and done.stderr.startswith("stall.py: ") and " stalls of 0.05 to 0.3 s, exit code 7" in done.stderr


def test_the_command_is_stopped_for_at_least_the_time_asked_and_continued(tmp_path):
    result = tmp_path / "result"
    done = stall("--stall", "0.2,0.2", "--every", "0.05", "--rest", "0.1", "--seed", "3", "--", sys.executable, "-c", COUNTS, "1.5", str(result))
    continued, longest = result.read_text().split()
    assert done.returncode == 0 and int(continued) >= 1 and float(longest) >= 0.2 - 0.001          # it stood still, and it came to its end
    assert int(done.stderr.split()[1]) >= int(continued)                                            # every continue was one of the tool's stalls


def test_with_not_self_only_the_command_s_descendants_are_stopped(tmp_path):
    result, script = tmp_path / "result", tmp_path / "counts.py"
    script.write_text(COUNTS)
    done = stall("--not-self", "--stall", "0.1,0.1", "--every", "0.05", "--rest", "0", "--", sys.executable, "-c", COUNTS, "1.5", str(result), "1.0", str(script))
    assert done.returncode == 0
    assert int(result.read_text().split()[0]) == 0                                                  # the command itself: never
    assert int((tmp_path / "result.child").read_text().split()[0]) >= 1                             # its child: yes


def test_the_family_of_a_process_is_all_its_descendants_that_run():
    sys.path.insert(0, str(TOOL.parent))
    try:
        import stall as tool
    finally:
        sys.path.pop(0)
    child = subprocess.Popen([sys.executable, "-c", "import subprocess, sys; subprocess.run([sys.executable, '-c', 'import time; print(1, flush=True); time.sleep(60)'])"],
                             stdout=subprocess.PIPE)
    try:
        assert child.stdout.readline() == b"1\n"            # the grandchild runs
        found = tool.family(os.getpid())
        grandchildren = [pid for pid in found if pid != child.pid and fields(pid)[1:2] == [str(child.pid).encode()]]
        assert child.pid in found and len(grandchildren) == 1 and os.getpid() not in found
        os.kill(grandchildren[0], signal.SIGSTOP)           # one that somebody else stopped is left out: the tool would continue it
        deadline = time.monotonic() + 30
        while state(grandchildren[0]) != "T" and time.monotonic() < deadline:
            time.sleep(0.01)
        assert grandchildren[0] not in tool.family(os.getpid()) and child.pid in tool.family(os.getpid())
    finally:
        for pid in tool.family(os.getpid()) + [p for p in locals().get("grandchildren", [])]:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        child.wait()


def children(pid: int) -> list[int]:
    return [int(entry.name) for entry in Path("/proc").iterdir() if entry.name.isdigit() and fields(entry.name)[1:2] == [str(pid).encode()]]


def wait_for(what, seconds: float = 60):
    deadline = time.monotonic() + seconds
    while not (found := what()) and time.monotonic() < deadline:
        time.sleep(0.01)
    return found


LOOP = "import time\nwhile True: time.sleep(0.01)"


def test_a_stopped_command_is_continued_before_the_tool_ends_it():
    """The stalls are 10 s long here, the longest that the tool takes, so the command is stopped soon and stays so. Then the tool gets SIGTERM. A stopped process takes SIGTERM only when it is continued:
    a tool that did not continue it first would wait its 30 s and then kill it."""
    tool = subprocess.Popen([sys.executable, "-I", str(TOOL), "--stall", "10,10", "--every", "0.02", "--rest", "0", "--", sys.executable, "-c", LOOP],
                            stderr=subprocess.PIPE, text=True)
    try:
        [command] = wait_for(lambda: children(tool.pid) or tool.poll() is not None)
        assert wait_for(lambda: state(command) == "T")       # it stands still, for 10 s if nobody continues it
        tool.send_signal(signal.SIGTERM)
        assert tool.wait(20) != 0 and "stall.py: 1 stalls of 10 to 10 s" in tool.stderr.read()
        assert state(command) is None                       # continued, ended by SIGTERM, and waited for
    finally:
        if tool.poll() is None:
            for pid in children(tool.pid):
                os.kill(pid, signal.SIGKILL)
            tool.kill()


def test_no_descendant_stays_stopped_when_the_tool_is_ended(tmp_path):
    """With --not-self the command runs on and tells the test who its child is. The child is stopped for 10 s. Then the tool gets SIGTERM."""
    pids = tmp_path / "pid"
    command = ("import os, subprocess, sys, time\n"
               f"child = subprocess.Popen([sys.executable, '-c', {LOOP!r}])\n"
               f"open({str(pids)!r} + '.new', 'w').write(str(child.pid)); os.replace({str(pids)!r} + '.new', {str(pids)!r})\n"
               "while True: time.sleep(0.01)\n")
    with open(tmp_path / "said", "w") as said:                 # a file and not a pipe: the command's child keeps it open
        tool = subprocess.Popen([sys.executable, "-I", str(TOOL), "--not-self", "--stall", "10,10", "--every", "0.02", "--rest", "0", "--", sys.executable, "-c", command],
                                stderr=said)
    grandchild = None
    try:
        assert wait_for(lambda: pids.exists() or tool.poll() is not None) and pids.exists()
        grandchild = int(pids.read_text())
        assert wait_for(lambda: state(grandchild) == "T")
        tool.send_signal(signal.SIGTERM)
        assert tool.wait(20) != 0 and "stall.py: 1 stalls of 10 to 10 s" in (tmp_path / "said").read_text()
        assert state(grandchild) not in (None, "T", "t")     # it runs on: continued, and not the tool's to end
    finally:
        if tool.poll() is None:
            for pid in children(tool.pid):
                os.kill(pid, signal.SIGKILL)
            tool.kill()
        if grandchild:
            try:
                os.kill(grandchild, signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_a_process_whose_name_is_no_text_does_not_break_the_tool(tmp_path):
    """The tool reads /proc/PID/stat of every process of the machine, and the name in it is bytes: any 15 of them, also a letter cut in the middle. Seen on 2026-12-23:
    one such process somewhere on the machine ended every run under the tool with a UnicodeDecodeError, and the test runs went on without it."""
    name = os.fsencode(tmp_path) + b"/\xc3(x)"                # no UTF-8, and with brackets of its own
    os.symlink(sys.executable, name)
    other = subprocess.Popen([name, "-I", "-c", "import time; print(1, flush=True); time.sleep(60)"], stdout=subprocess.PIPE)
    try:
        assert other.stdout.readline() == b"1\n"
        assert b"(\xc3(x)) " in Path(f"/proc/{other.pid}/stat").read_bytes()          # the name is as it was meant
        done = stall("--every", "0.01", "--stall", "0.01,0.01", "--", sys.executable, "-c", "import time; time.sleep(0.3)")
        assert (done.returncode, "Traceback" in done.stderr) == (0, False) and " stalls of 0.01 to 0.01 s, exit code 0" in done.stderr
        assert fields(other.pid)[1:2] == [str(os.getpid()).encode()] and state(other.pid) not in ("T", "t")          # and it is nobody's but this test's
    finally:
        other.kill()
        other.wait()


def test_a_fault_of_the_tool_ends_the_command_and_leaves_nothing_stopped(monkeypatch):
    """The tool's second look at the processes fails. By then it has stopped the command for 10 s. It must continue it, end it and wait for it before it gives up:
    a command that runs on without the tool is a test run that nobody watches (seen on 2026-12-23: eight of them at once)."""
    sys.path.insert(0, str(TOOL.parent))
    try:
        import stall as tool
    finally:
        sys.path.pop(0)
    family, popen, started, looks = tool.family, subprocess.Popen, [], []

    def start(*args, **more):
        started.append(popen(*args, **more))
        return started[-1]

    def fails_the_second_time(root):
        if looks and state(started[0].pid) != "T":          # until the first stop has arrived: a look that finds nobody to stop
            return []
        looks.append(1)
        if len(looks) > 1:
            raise RuntimeError("a fault of the tool")
        return family(root)
    monkeypatch.setattr(tool, "family", fails_the_second_time)
    monkeypatch.setattr(tool.subprocess, "Popen", start)
    monkeypatch.setattr(tool.signal, "signal", lambda *x: None)          # the tool's handler for SIGTERM is not for the test's own process
    try:
        with pytest.raises(RuntimeError, match="a fault of the tool"):
            tool.main(["--stall", "10,10", "--every", "0.01", "--rest", "0", "--", sys.executable, "-c", LOOP])
        assert len(started) == 1 and len(looks) == 2 and started[0].poll() == -signal.SIGTERM          # continued, ended and waited for
    finally:
        for child in started:
            if child.poll() is None:
                child.kill()
                child.wait()


@pytest.mark.parametrize("args", [["--stall", "0.3", "--", "true"], ["--stall", "0.3,0.1", "--", "true"], ["--every", "0", "--", "true"], ["--"], []])
def test_wrong_options_are_refused(args):
    done = stall(*args)
    assert done.returncode == 2 and "stall.py: error: " in done.stderr
