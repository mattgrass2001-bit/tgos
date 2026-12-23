"""lab/long-run.py without a lab: a run in parts counts only the hours in which the VM ran, and a PC that does not go on is never passed over."""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("long_run", REPO / "lab/long-run.py")
lr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lr)


class Pc:
    """The VM and this machine's clock. `lives`: the hours after which QEMU ends by itself."""

    def __init__(self, monkeypatch, tmp):
        self.now, self.ran, self.on, self.stands, self.boot, self.lives, self.arrives, self.asked = 1e6, 0.0, False, False, "one", 1e9, True, []
        self.memory, pc = tmp / "kept/memory.zst", self

        class V(lr.edge.Edge):
            def qmp(self, command, **arguments):
                pc.asked.append(command)
                if command == "migrate":
                    assert pc.stands, "the memory of a VM that runs is not whole"
                    pc.memory.write_text(pc.boot)
                if command == "migrate-incoming":
                    pc.boot = pc.memory.read_text() if pc.arrives else "another"
                if command in ("stop", "cont"):
                    pc.stands = command == "stop"
                return {"return": {"status": "completed" if command == "query-migrate" else "paused" if pc.stands else "running"}}

            def start(self, extra="", wait=True, **env):
                assert not pc.on
                pc.on, pc.stands = True, "-incoming" in extra
                if not extra:
                    pc.boot = f"start at {pc.now}"

            def cut(self):
                pc.on = False

            off, up, console, revert = cut, lambda self: "", lambda self, most=0: "the console", lambda self, snapshot: None
            lab = lambda self, *a, **kw: ""

            def running(self):
                return pc.on and pc.ran < pc.lives

            def restart(self):
                pc.boot = f"restart at {pc.now}"

            def runs(self, name, what):
                return self.r.check(pc.on, what)

            def menu(self):
                return [{"version": "1", "digest": "sha256:1", "booted": True, "staged": False}]

            def ssh(self, command, timeout=900):
                assert pc.on and not pc.stands
                if not self.running():
                    return 255, ""
                return (3, "") if "tgos status" in command else (0, pc.boot if command == lr.edge.BOOT_ID else str(pc.now - 600) if command == "date +%s" else "BUILD_ID=a-build" if "os-release" in command else "")

        def sleep(seconds):
            pc.now += seconds
            if pc.on and not pc.stands:
                pc.ran += seconds / 3600

        monkeypatch.setattr(lr.edge, "Edge", V)
        monkeypatch.setattr(lr.edge, "OUT", tmp / "out")
        monkeypatch.setattr(lr.time, "sleep", sleep)
        monkeypatch.setattr(lr.time, "time", lambda: pc.now)
        monkeypatch.setenv("LAB_CPU", "")
        cpuinfo = tmp / "cpuinfo"
        cpuinfo.write_text("processor : 0\nvendor_id\t: AuthenticAMD\n")
        monkeypatch.setattr(lr, "CPUINFO", cpuinfo)
        self.cpuinfo, self.tmp = cpuinfo, tmp

    def part(self, hours, whole):
        self.on = False                                    # another machine
        return lr.main(["part", str(self.tmp / "kept"), str(hours), str(whole)])

    def said(self):
        return (self.tmp / "out/days-without-a-restart.txt").read_text()


@pytest.fixture
def pc(monkeypatch, tmp_path):
    return Pc(monkeypatch, tmp_path)


def test_three_parts_are_one_run(pc):
    assert pc.part(5.2, 12) == 0 and (pc.tmp / "kept/state.json").exists() and not pc.on
    pc.now += 1200
    assert pc.part(5.2, 12) == 0 and json.loads((pc.tmp / "kept/state.json").read_text())["since"]["hours"] == 10
    assert pc.part(5.2, 12) == 0 and not (pc.tmp / "kept/state.json").exists()
    said = pc.said()
    assert re.findall(r"hour (\d+):", said) == [str(n) for n in range(1, 13)] and pc.ran == 12
    assert said.count("the PC runs sha256:1: BUILD_ID=a-build") == 1
    assert said.count("it is the same start") == 2 and "stood still for 10 minutes" in said and said.rstrip().endswith("failed)") and "RESULT: PASS" in said


def test_a_vm_that_comes_back_as_another_start_fails(pc):
    pc.part(5.2, 7)
    pc.arrives = False
    assert pc.part(5.2, 7) == 1 and "FAILED: it is the same start" in pc.said() and "RESULT: FAIL" in pc.said()


def test_a_pc_that_ends_in_the_middle_ends_the_run(pc):
    pc.lives = 7.5
    assert pc.part(5.2, 168) == 0
    assert pc.part(5.2, 168) == 1 and not (pc.tmp / "kept/state.json").exists()
    assert "FAILED: the PC still runs" in pc.said() and "RESULT: FAIL" in pc.said()


def test_another_makers_processor_leaves_the_state_for_the_next_machine(pc):
    pc.part(5.2, 12)
    pc.cpuinfo.write_text("vendor_id\t: GenuineIntel\n")
    assert pc.part(5.2, 12) == 2 and (pc.tmp / "kept/state.json").exists()


def test_a_disk_that_went_on_is_not_joined_with_the_old_memory(pc, monkeypatch):
    pc.part(5.2, 12)
    monkeypatch.setattr(lr, "go_on", lambda v, file: (_ for _ in ()).throw(lr.edge.Failed("no ssh")))
    with pytest.raises(lr.edge.Failed):
        pc.part(5.2, 12)
    assert not (pc.tmp / "kept/state.json").exists()


@pytest.mark.parametrize("breaks", ["the VM's memory", "the state"])
@pytest.mark.parametrize("fails", [True, False], ids=["a check has failed", "a healthy PC"])
def test_a_failed_check_is_not_lost_with_a_part_that_cannot_be_kept(breaks, fails, pc, monkeypatch):
    """Exit 2 lets the next machine repeat the part from the older state (.github/workflows/lab-long.yml), and the check that failed was forgotten. A healthy PC still goes on there."""
    assert pc.part(2.2, 12) == 0
    if fails:
        look = lr.edge.hour_without_a_restart
        monkeypatch.setattr(lr.edge, "hour_without_a_restart", lambda v, since: (look(v, since), v.r.check(False, "the hour that fails")))
    if breaks == "the state":
        write = Path.write_text

        def half(path, text):
            write(path, text[:20] if path.name == "state.json" else text)
            if path.name == "state.json":
                raise OSError(28, "No space left on device")
        monkeypatch.setattr(Path, "write_text", half)
    else:
        monkeypatch.setattr(lr, "stand_still", lambda v, file: (_ for _ in ()).throw(lr.edge.Failed("query-migrate: status is failed, not completed")))
    try:
        code = pc.part(2.2, 12)
    except (lr.edge.Failed, OSError):
        code = 2                                             # the program's last lines
    assert code == (1 if fails else 2) and ("RESULT: FAIL" in pc.said()) == fails
    assert not (fails and (pc.tmp / "kept/state.json").exists()), "lab/github/run.sh would keep the part, and the run would not end"
    assert not (fails and pc.memory.exists()), "on a full disk the result needs the room of the memory"


def test_a_part_that_cannot_be_kept_is_repeated_when_only_an_earlier_one_has_failed(pc, monkeypatch):
    """The state that the next machine takes knows of that failure. A run of seven days is not ended for it."""
    look = lr.edge.hour_without_a_restart
    with monkeypatch.context() as first:
        first.setattr(lr.edge, "hour_without_a_restart", lambda v, since: (look(v, since), v.r.check(False, "the hour that fails")))
        assert pc.part(2.2, 12) == 0
    monkeypatch.setattr(lr, "stand_still", lambda v, file: (_ for _ in ()).throw(lr.edge.Failed("query-migrate: status is failed, not completed")))
    with pytest.raises(lr.edge.Failed):
        pc.part(2.2, 12)
    assert "RESULT" not in pc.said()


PLAN = re.search(r"python3 -I - <<'EOF' >>\"\$GITHUB_OUTPUT\"\n(.*?)\n +EOF", (REPO / ".github/workflows/lab-long.yml").read_text(), re.S)[1]


@pytest.mark.parametrize("line, parts, said", [("pc 168 5.2", 5 * 34, "pc 5.2 168 60"), ("prompt 12 5", 3, "prompt 5 12 60"), ("pc 0.5 0.25 5", 5 * 3, "pc 0.25 0.5 5"), ("", 0, "")])
def test_the_workflow_has_enough_parts(tmp_path, line, parts, said):
    (tmp_path / "lab/github").mkdir(parents=True)
    (tmp_path / "lab/github/long.txt").write_text(f"# a comment\n{line}\n")
    code = "\n".join(x[10:] for x in PLAN.split("\n"))
    out = dict(x.split("=", 1) for x in subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True, check=True).stdout.splitlines())
    assert json.loads(out["parts"]) == (list(range(1, parts + 4)) if parts else []) and out["line"] == said
