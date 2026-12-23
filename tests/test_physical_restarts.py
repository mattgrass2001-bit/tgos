"""lab/suite/physical_restarts.py (docs/physical-validation.md step 6, E-070) with stand-ins for the PC: the changes after its two safety reviews (S1 to S6 and the
second review's points, HANDOFF-restart-tests.md section 3). Nothing here restarts anything, loads a module or asks a TPM. The PC's commands go to a fake `sh`.
A restart that systemd has queued ends the program on the PC: here the fake `systemctl reboot` notes the state at that moment and raises Rebooted."""
from __future__ import annotations

import importlib.util
import json
import os
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SUITE = REPO / "lab" / "suite"
ORDINARY = "BOOT_IMAGE=(hd0,gpt3)/vmlinuz root=UUID=x rw tgos.mode=protected lockdown=integrity intel_iommu=on amd_iommu=force_isolation iommu.strict=1"


class Rebooted(BaseException):
    """systemd has queued the restart: on the PC nothing of the program runs after this."""


class Killed(BaseException):
    """SIGTERM or SIGHUP with the default handler: on the PC it ends the program at once. Here it must not end pytest's whole run (E-179)."""


def killed(n, _f):
    raise Killed(n)


class CtrlC(BaseException):
    """Ctrl+C: Python's own handler raises KeyboardInterrupt, which would end pytest's whole run, so the tests' handler raises this instead."""


def ctrl_c(n, _f):
    raise CtrlC(n)


def load():
    for d in (str(SUITE), str(REPO)):
        if d not in sys.path:
            sys.path.insert(0, d)
    spec = importlib.util.spec_from_file_location("physical_restarts_under_test", SUITE / "physical_restarts.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Fake:
    """The PC as far as the program asks it."""

    def __init__(self, m):
        self.m, self.calls, self.snapshots = m, [], []
        self.version, self.commit, self.virt, self.reboot_rc = "tgos 0.1.8", "c" * 64, "kvm", 0
        self.deployments = None
        self.transaction = None
        self.active: dict[str, str] = {}
        self.target_rc = 0                                      # `systemctl start reboot.target`, which no lock refuses
        self.system, self.at_reboot = "running", None          # `systemctl is-system-running`; what happens while `systemctl reboot` runs (E-179)
        self.grouped: list[list[str]] = []                      # the commands run in a process group of their own
        self.envs: list[tuple[list[str], dict | None]] = []      # each command with the variables it was given

    def sh(self, *cmd, timeout=900, env=None, check=False, group=False):
        cmd = [str(c) for c in cmd]
        self.calls.append(cmd)
        if group:
            self.grouped.append(cmd)
        self.envs.append((cmd, env))
        out, rc = "", 0
        if cmd[0] == "systemd-detect-virt":
            out = (self.virt if cmd[1:] == ["--vm"] else "podman") + "\n"
        elif cmd[:2] == ["systemctl", "is-active"]:
            out = "".join(self.active.get(u, "inactive") + "\n" for u in cmd[2:])
        elif cmd[:3] == ["rpm-ostree", "status", "--json"]:
            out = json.dumps({"deployments": self.deployments or [{"booted": True, "staged": False, "checksum": self.commit}], "transaction": self.transaction})
        elif cmd[:3] == ["tgos", "status", "--json"]:
            out = json.dumps({"verdict": {"state": "met_on_virtual_tpm", "failing": []}, "checks": []})
        elif cmd == ["tgos", "--version"]:
            out = self.version + "\n"
        elif cmd[:2] == ["systemd-inhibit", "--list"]:
            out = "WHO WHAT\nlab-lock shutdown\n"
        elif cmd == ["systemctl", "is-system-running"]:
            return subprocess.CompletedProcess(cmd, 0 if self.system == "running" else 1, self.system + "\n", "")
        elif cmd[:2] == ["systemctl", "reboot"] or (cmd[:2] == ["systemctl", "start"] and cmd[-1] == "reboot.target"):
            if self.at_reboot:
                self.at_reboot()
            if self.reboot_rc and (cmd[1] == "reboot" or self.target_rc):
                return subprocess.CompletedProcess(cmd, self.reboot_rc, "", "Operation inhibited")
            m = self.m
            self.snapshots.append({"unit": m.UNIT.exists(), "state": m.STATE.exists(), "program": m.PROGRAM.exists(),
                                   "nologin": m.NOLOGIN.read_text() if m.NOLOGIN.exists() else None, "calls": list(self.calls),
                                   "saved": json.loads(m.STATE.read_text()) if m.STATE.exists() else None})
        return subprocess.CompletedProcess(cmd, rc, out, "")

    def reboots(self):
        return [c for c in self.calls if c[:2] == ["systemctl", "reboot"]]


class Target:
    def __init__(self, fake):
        self.fake = fake

    def cleanup(self):
        self.fake.calls.append(["cleanup"])
        return ""

    def select_next_boot(self, mode, add, drop):
        self.fake.calls.append(["select", mode, *add, *[f"-{d}" for d in drop]])
        return {}


@pytest.fixture
def pr(tmp_path, monkeypatch):
    m = load()
    fake = Fake(m)
    home = tmp_path / "home"
    monkeypatch.setattr(m, "HOME", home)
    monkeypatch.setattr(m, "STATE", home / "state.json")
    monkeypatch.setattr(m, "RAW", home / "raw")
    monkeypatch.setattr(m, "PROGRAM", home / "program")
    monkeypatch.setattr(m, "UNIT", tmp_path / "tgos-restart-tests.service")
    monkeypatch.setattr(m, "NOLOGIN", tmp_path / "nologin")
    monkeypatch.setattr(m, "CMDLINE", tmp_path / "cmdline", raising=False)     # not in the version before the safety review
    monkeypatch.setattr(m, "PLAN", getattr(m, "ALL_PLAN", m.PLAN))               # the Intel plan, whatever processor runs the tests
    monkeypatch.setattr(m.ph, "sh", fake.sh)
    monkeypatch.setattr(m.ph, "running", lambda pattern: [])
    monkeypatch.setattr(m, "target", lambda: Target(fake))
    monkeypatch.setattr(m, "boot_id", lambda: "boot-now")
    monkeypatch.setattr(m, "FREE", 0, raising=False)                             # the test machine's own /var does not count
    monkeypatch.setenv("SUDO_USER", "root")                                      # each test has it, and what the program sets ends with the test

    def sleep(s):                                                                # only restart() waits; on the PC the shutdown ends it there
        if fake.snapshots:
            raise Rebooted
    monkeypatch.setattr(m.time, "sleep", sleep)
    (tmp_path / "cmdline").write_text(ORDINARY + "\n")
    m.ph.RESULTS[:] = []
    m.fake = fake
    held = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}   # start() changes them for the whole process
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, killed)
    signal.signal(signal.SIGINT, ctrl_c)
    yield m
    for s, h in held.items():
        signal.signal(s, h)


def state(pr, **kw):
    st = {"next": 3, "results": [], "boot": "boot-before", "user": "root", "lab_ca": ["--trust-virtual", "x"], "tgos": "tgos 0.1.8", "commit": "c" * 64,
          "began": time.time() - 600, "fixed_start_check": True, "started": "2026-12-15 12:00 UTC"} | kw
    pr.HOME.mkdir(parents=True, exist_ok=True)
    pr.PROGRAM.mkdir(exist_ok=True)
    pr.save(st)
    pr.UNIT.write_text(pr.SERVICE)
    pr.NOLOGIN.write_text("TGOS tests are running\n")
    return st


def changed(pr, *words, drop=()):
    pr.CMDLINE.write_text(" ".join([w for w in ORDINARY.split() if w not in drop] + list(words)) + "\n")


def summary(pr) -> str:
    return (pr.HOME / "summary.txt").read_text()


def gone_before_the_restart(pr, snap):
    """The state at the moment the restart is queued: the service, its state and its copy are gone, the boot menu is ordinary, and the login stays locked
    until the PC is down."""
    calls = snap["calls"]
    assert not snap["unit"] and not snap["state"] and not snap["program"]
    assert ["cleanup"] in calls and ["systemctl", "disable", pr.UNIT.name] in calls
    assert snap["nologin"] == pr.LEAVING
    assert ["systemctl", "start", "--no-block", "uupd.timer"] not in calls      # left to the next start (second review, L4)


# --- S2: an early end in a changed start restarts once more, into the ordinary start -------------------------------------------------------------------
@pytest.mark.parametrize("words, drop", [(["mitigations=off"], ()), (["iommu=pt"], ()), (["tgos.mode=general"], ("tgos.mode=protected",)),
                                         ([], ("intel_iommu=on",)), (["systemd.mask=tgos-protected-hardening.service"], ())])
def test_the_time_limit_in_a_changed_start_restarts_into_the_ordinary_one(pr, words, drop):
    state(pr, began=time.time() - 4000)
    changed(pr, *words, drop=drop)
    with pytest.raises(Rebooted):
        pr.boot()
    assert pr.fake.reboots() == [["systemctl", "reboot", "--check-inhibitors=no"]]
    gone_before_the_restart(pr, pr.fake.snapshots[0])
    assert "it took too long; this start was a changed one, so the PC restarts once more, into its ordinary start" in summary(pr)


START_THE_TARGET = ["systemctl", "start", "--no-block", "--job-mode=replace-irreversibly", "reboot.target"]


def test_a_lock_that_root_may_not_ignore_does_not_leave_the_pc_in_a_changed_start(pr):
    """Since UPower 1.91.6 polkit refuses `systemctl reboot --check-inhibitors=no` to root while a program holds a lock (KI-286)."""
    pr.fake.reboot_rc = 1
    state(pr, began=time.time() - 4000)
    changed(pr, "mitigations=off")
    with pytest.raises(Rebooted):
        pr.boot()
    assert pr.fake.reboots() == [["systemctl", "reboot", "--check-inhibitors=no"]] and START_THE_TARGET in pr.fake.calls
    gone_before_the_restart(pr, pr.fake.snapshots[0])


def test_a_lock_between_two_starts_does_not_end_the_series(pr, monkeypatch):
    pr.fake.reboot_rc = 1
    state(pr, next=1)
    examined_ok(pr, monkeypatch)
    with pytest.raises(Rebooted):
        pr.boot()
    seen = pr.fake.snapshots[0]
    assert START_THE_TARGET in pr.fake.grouped and seen["unit"] and seen["state"] and seen["nologin"] and seen["saved"]["next"] == 2
    said = [c[-1] for c in pr.fake.calls if c[:2] == ["logger", "-t"]]
    assert any("past every lock" in x and "Operation inhibited" in x and "lab-lock" in x for x in said), "the journal says that a lock was passed, and whose"


def test_the_shutdown_that_ends_the_second_command_counts_as_queued(pr, monkeypatch):
    pr.fake.reboot_rc = pr.fake.target_rc = 1
    pr.fake.at_reboot = lambda: setattr(pr.fake, "system", "stopping" if START_THE_TARGET in pr.fake.calls else "running")
    state(pr, next=1)
    examined_ok(pr, monkeypatch)
    waits = []

    def sleep(_s):                                                                # on the PC the shutdown ends the program here
        waits.append(kept(pr))
        raise Rebooted
    monkeypatch.setattr(pr.time, "sleep", sleep)
    pr.PROGRAM.mkdir(parents=True, exist_ok=True)
    with pytest.raises(Rebooted):
        pr.boot()
    assert waits == [True]


@pytest.mark.parametrize("rc", [1, -15])
def test_a_stop_signal_is_not_answered_with_a_restart(pr, rc):
    """`systemctl stop tgos-restart-tests.service` while the restart is refused: the program ends, and the PC stays on."""
    pr.fake.at_reboot = lambda: signal.raise_signal(signal.SIGTERM)
    pr.fake.reboot_rc = rc
    old = signal.signal(signal.SIGTERM, lambda *_: None)
    try:
        with pytest.raises(RuntimeError, match="did not restart"):
            pr.restart("now", pr.PAST_A_LOCK)
    finally:
        signal.signal(signal.SIGTERM, old)
    assert START_THE_TARGET not in pr.fake.calls


def test_the_first_restart_respects_a_lock(pr, tmp_path, monkeypatch):
    """Somebody is at the PC then, and the lock may be a firmware update's: start() takes everything back and says why."""
    queue(pr, tmp_path, monkeypatch, rc=1)
    with pytest.raises(RuntimeError, match="did not restart"):
        pr.start(start_args(tmp_path))
    assert pr.fake.reboots() == [["systemctl", "reboot"]] and START_THE_TARGET not in pr.fake.calls and not pr.UNIT.exists()


def test_on_an_amd_processor_a_start_without_intel_iommu_is_an_ordinary_one(pr, monkeypatch):
    monkeypatch.setattr(pr, "PLAN", pr.plan_for("vendor_id\t: AuthenticAMD\n"))
    assert [p[0] for p in pr.PLAN] == ["P-01", "N-05", "N-03b", "MITIG", "PM-2", "LAST"]
    assert [p[0] for p in pr.plan_for("vendor_id\t: GenuineIntel\n")] == ["P-01", "N-05", "N-03b", "N-03d", "MITIG", "PM-2", "LAST"]
    state(pr, began=time.time() - 4000)
    changed(pr, drop=("intel_iommu=on",))
    assert pr.boot() == 1 and pr.fake.reboots() == []


def test_a_command_line_that_cannot_be_read_counts_as_a_changed_start(pr):
    """One restart too many is the safe side (S2)."""
    pr.CMDLINE.unlink(missing_ok=True)
    assert pr.changed_start() is True
    pr.CMDLINE.write_text(ORDINARY + "\n")
    assert pr.changed_start() is False


def test_the_time_limit_in_an_ordinary_start_does_not_restart(pr):
    state(pr, began=time.time() - 4000)
    assert pr.boot() == 1
    assert pr.fake.reboots() == [] and not pr.UNIT.exists() and not pr.NOLOGIN.exists()
    assert ["systemctl", "start", "--no-block", "uupd.timer"] in pr.fake.calls
    assert "it took too long" in summary(pr) and "restarts once more" not in summary(pr)


def test_a_broken_state_in_a_changed_start_restarts_into_the_ordinary_one(pr):
    state(pr)
    pr.STATE.write_text('{"next": ')
    changed(pr, "iommu=pt")
    with pytest.raises(Rebooted):
        pr.boot()
    assert pr.fake.reboots() == [["systemctl", "reboot", "--check-inhibitors=no"]]
    gone_before_the_restart(pr, pr.fake.snapshots[0])


def test_a_broken_state_in_an_ordinary_start_frees_the_login(pr):
    state(pr)
    pr.STATE.write_text('{"next": ')
    with pytest.raises(ValueError):
        pr.boot()
    assert pr.fake.reboots() == [] and not pr.UNIT.exists() and not pr.NOLOGIN.exists()


def failing_summary(pr, monkeypatch):
    written = []

    def full(*a, **k):
        written.append(a)
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(pr.ph, "write_summary", full)
    return written


def test_a_full_disk_while_the_summary_is_written_still_restarts_into_the_ordinary_start(pr, monkeypatch):
    state(pr, began=time.time() - 4000)
    changed(pr, "iommu=pt")
    written = failing_summary(pr, monkeypatch)
    with pytest.raises(Rebooted):
        pr.boot()
    assert len(written) == 1 and pr.fake.reboots() == [["systemctl", "reboot", "--check-inhibitors=no"]]
    gone_before_the_restart(pr, pr.fake.snapshots[0])


def examined_ok(pr, monkeypatch):
    monkeypatch.setattr(pr, "machine", lambda st, name: type("P", (), {"start_verifier": lambda s: None, "stop_verifier": lambda s: None})())
    monkeypatch.setattr(pr, "examine", lambda pc, st, plan: pr.ph.add(plan[0], plan[1], "met", [], ["met"]))


@pytest.mark.parametrize("path", ["last start", "power cut after the last start", "another system"])
def test_the_end_of_the_series_runs_once_also_when_the_summary_fails(pr, monkeypatch, path):
    """finish() is not run a second time by boot()'s except branch (`ending`): on each path that ends the series."""
    examined_ok(pr, monkeypatch)
    state(pr, next={"last start": len(pr.PLAN) - 1, "power cut after the last start": len(pr.PLAN), "another system": 2}[path])
    if path == "another system":
        pr.fake.version = "tgos 0.1.9"
    written = failing_summary(pr, monkeypatch)
    with pytest.raises(OSError):
        pr.boot()
    assert len(written) == 1 and not pr.UNIT.exists()


def test_a_restart_that_does_not_happen_is_said_and_frees_the_login(pr):
    state(pr, began=time.time() - 4000)
    changed(pr, "mitigations=off")
    pr.fake.reboot_rc = pr.fake.target_rc = 1                   # systemd itself says no
    assert pr.boot() == 1                                       # restart() raises "did not restart"; leave() says so instead
    assert any(c[:2] == ["logger", "-t"] and "could not restart by itself" in c[-1] for c in pr.fake.calls)
    assert not pr.NOLOGIN.exists() and ["systemctl", "start", "--no-block", "uupd.timer"] in pr.fake.calls
    assert "could not restart by itself" in summary(pr) and "says met" in summary(pr) and "systemd refused it too" in summary(pr)


def test_the_last_start_ends_without_another_restart(pr, monkeypatch):
    state(pr, next=len(pr.PLAN) - 1)
    examined_ok(pr, monkeypatch)
    assert pr.boot() == 0
    assert pr.fake.reboots() == [] and not pr.UNIT.exists() and not pr.NOLOGIN.exists() and "END" not in summary(pr)


def test_between_two_starts_the_service_stays_and_the_login_stays_locked(pr, monkeypatch):
    state(pr, next=1)
    examined_ok(pr, monkeypatch)
    with pytest.raises(Rebooted):
        pr.boot()
    snap = pr.fake.snapshots[0]
    assert snap["unit"] and snap["state"] and snap["nologin"].startswith("TGOS tests are running: start 2 of 7")
    assert ["select", "protected", "iommu=pt"] in snap["calls"] and snap["saved"]["next"] == 2


def test_a_start_whose_test_broke_counts_its_attack_as_failed(pr, monkeypatch):
    state(pr, next=2)                                           # N-03b, with the attack N-09j
    monkeypatch.setattr(pr, "machine", lambda st, name: type("P", (), {"start_verifier": lambda s: None, "stop_verifier": lambda s: None})())

    def broken(pc, st, plan):
        raise ValueError("Expecting value")
    monkeypatch.setattr(pr, "examine", broken)
    with pytest.raises(Rebooted):
        pr.boot()
    got = {r["id"]: r for r in pr.fake.snapshots[0]["saved"]["results"]}
    assert got["N-03b"]["outcome"] == "FAIL" and got["N-09j"]["outcome"] == "FAIL" and "not run" in got["N-09j"]["problems"][0]


# --- S3: an update in the middle ends the series --------------------------------------------------------------------------------------------------
def test_the_unit_is_as_reviewed():
    """The whole unit: its order before the login screen and the update timer and after greenboot's check (E-273: a series that restarts
    before the check passes four times in a row would end in the previous version), the condition on the program's copy (second review, M3), the lock of the login
    before the program starts and after it ends however it ends, and the time limit."""
    m = load()
    assert m.SERVICE == textwrap.dedent("""\
        [Unit]
        Description=TGOS restart tests (lab/suite/physical_restarts.py)
        After=systemd-user-sessions.service tgos-bootentries.service greenboot-healthcheck.service
        Before=display-manager.service uupd.timer
        ConditionPathExists=/var/lib/tgos-restart-tests/program/lab/suite/physical_restarts.py

        [Service]
        Type=exec
        ExecStartPre=/usr/bin/touch /run/nologin
        ExecStartPre=-/usr/bin/systemctl stop uupd.timer
        ExecStart=/usr/bin/python3 -B /var/lib/tgos-restart-tests/program/lab/suite/physical_restarts.py boot
        ExecStopPost=/usr/bin/rm -f /run/nologin
        RuntimeMaxSec=1200

        [Install]
        WantedBy=multi-user.target
        """)


@pytest.mark.parametrize("what", ["version", "commit"])
def test_a_start_of_another_system_ends_the_series(pr, monkeypatch, what):
    state(pr)
    if what == "version":
        pr.fake.version = "tgos 0.1.9"
    else:
        pr.fake.commit = "d" * 64
    examined = []
    monkeypatch.setattr(pr, "machine", lambda st, name: examined.append(name))
    assert pr.boot() == 1
    assert examined == [] and not pr.UNIT.exists()
    assert "the system changed during the series" in summary(pr)


def test_the_running_deployment_is_compared_not_the_first_one(pr):
    st = state(pr)
    pr.fake.deployments = [{"booted": False, "staged": True, "checksum": "e" * 64}, {"booted": True, "checksum": "c" * 64}]
    assert pr.changed_system(st) == ""


def test_what_cannot_be_read_is_not_compared(pr, monkeypatch):
    st = state(pr)
    orig = pr.fake.sh

    def sh(*cmd, **kw):
        if list(cmd[:2]) == ["rpm-ostree", "status"]:
            raise RuntimeError("rpm-ostree: exit 1")
        if list(cmd) == ["tgos", "--version"]:
            assert kw.get("timeout") == 60                       # inside the service's own limit (second review, L7)
            raise subprocess.TimeoutExpired(cmd, 60)
        return orig(*cmd, **kw)
    monkeypatch.setattr(pr.ph, "sh", sh)
    assert pr.changed_system(st) == ""


# --- start(): what it refuses, and S6 ----------------------------------------------------------------------------------------------------------------
def start_args(tmp_path, rehearsal=True):
    ca = tmp_path / "ca"
    ca.mkdir(exist_ok=True)
    for f in ("swtpm-localca-rootca-cert.pem", "issuercert.pem"):
        (ca / f).write_text("lab ca\n")
    return type("A", (), {"rehearsal": str(ca) if rehearsal else None, "yes": True})()


def test_a_real_pc_is_refused_until_the_rehearsal(pr, tmp_path):
    pr.fake.virt = "none"                                       # also a container on a real PC: `systemd-detect-virt --vm` says none there
    with pytest.raises(SystemExit, match="not been rehearsed"):
        pr.start(start_args(tmp_path, rehearsal=False))
    assert pr.REHEARSED is False and not pr.HOME.exists()


@pytest.mark.parametrize("busy", ["uupd-manual.service", "transaction"])
def test_an_update_in_progress_is_refused(pr, tmp_path, monkeypatch, busy):
    monkeypatch.setenv("SUDO_USER", "root")
    if busy == "transaction":
        pr.fake.transaction = ["Upgrade", ":1.42", "/org/projectatomic/rpmostree1/default"]
    else:
        pr.fake.active[busy] = "activating"
    with pytest.raises(SystemExit, match="update is being loaded|changing the system right now"):
        pr.start(start_args(tmp_path))
    assert not pr.HOME.exists() and not pr.UNIT.exists()


def test_little_free_space_in_var_is_refused(pr, tmp_path, monkeypatch):
    monkeypatch.setenv("SUDO_USER", "root")
    monkeypatch.setattr(pr, "FREE", load().FREE)
    assert pr.FREE == 1 << 30
    asked = []
    monkeypatch.setattr(pr.shutil, "disk_usage", lambda p: asked.append(p) or type("U", (), {"free": (1 << 30) - 1})())
    with pytest.raises(SystemExit, match="less than 1 GB is free"):
        pr.start(start_args(tmp_path))
    assert asked == ["/var"] and not pr.HOME.exists() and not pr.UNIT.exists()


# --- S1: a closed terminal or a kill before the first restart ------------------------------------------------------------------------------------
CHILD = textwrap.dedent('''
    import json, os, signal, subprocess, sys, time
    from pathlib import Path
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {{signal.SIGHUP}})     # a runner may start us with it blocked
    sys.path.insert(0, {suite!r}); sys.path.insert(0, {repo!r})
    import importlib.util
    spec = importlib.util.spec_from_file_location("pr", {program!r}); pr = importlib.util.module_from_spec(spec); spec.loader.exec_module(pr)
    tmp, moment = Path(sys.argv[1]), sys.argv[2]
    home = tmp / "home"
    pr.HOME, pr.STATE, pr.RAW, pr.PROGRAM, pr.UNIT, pr.NOLOGIN = home, home / "state.json", home / "raw", home / "program", tmp / "unit.service", tmp / "nologin"
    log = open(tmp / "calls.jsonl", "a")
    def hup():
        os.kill(os.getpid(), signal.SIGHUP); time.sleep(2)
    def sh(*cmd, timeout=900, env=None, check=False):
        cmd = [str(c) for c in cmd]; log.write(json.dumps(cmd) + "\\n"); log.flush()
        out = {{"systemd-detect-virt": "kvm\\n"}}.get(cmd[0], "")
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            out = json.dumps({{"deployments": [{{"booted": True, "checksum": "c"}}]}})
        if cmd[:3] == ["tgos", "status", "--json"]:
            out = json.dumps({{"verdict": {{"state": "met_on_virtual_tpm", "failing": []}}, "checks": []}})
        if cmd[:2] == ["systemctl", "is-active"]:
            out = "inactive\\n" * (len(cmd) - 2)
        hit = {{"b": ["systemctl", "daemon-reload"], "c": ["systemctl", "enable"], "d": ["tgos", "--version"]}}.get(moment)
        if hit and cmd[:2] == hit and not (tmp / "hup").exists():
            (tmp / "hup").touch(); hup()
        return subprocess.CompletedProcess(cmd, 0, out, "")
    class T:
        def cleanup(self): log.write(json.dumps(["cleanup"]) + "\\n"); log.flush()
        def select_next_boot(self, *a): pass
    pr.ph.sh, pr.ph.running, pr.target = sh, lambda p: [], lambda: T()
    pr.machine, pr.FREE = lambda st, name: None, 0
    pr.ph.n08a = lambda pc: hup() if moment == "a" else None
    pr.restart = lambda *a: (_ for _ in ()).throw(AssertionError("restarted"))
    os.environ["SUDO_USER"] = "root"
    ca = tmp / "ca"; ca.mkdir()
    for f in ("swtpm-localca-rootca-cert.pem", "issuercert.pem"):
        (ca / f).write_text("x")
    signal.signal(signal.SIGHUP, signal.SIG_DFL)
    pr.start(type("A", (), {{"rehearsal": str(ca), "yes": True}})())
''')


@pytest.mark.parametrize("moment", ["a", "b", "c", "d"])     # during N-08a; after the unit file is written; after it is enabled; while the copy is made
def test_a_closed_terminal_before_the_first_restart_leaves_nothing_behind(tmp_path, moment):
    child = tmp_path / "child.py"
    child.write_text(CHILD.format(suite=str(SUITE), repo=str(REPO), program=str(SUITE / "physical_restarts.py")))
    work = tmp_path / "w"
    work.mkdir()
    p = subprocess.run([sys.executable, "-B", str(child), str(work), moment], capture_output=True, text=True, timeout=120,
                       stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    calls = [json.loads(x) for x in (work / "calls.jsonl").read_text().splitlines()]
    assert (work / "hup").exists() or moment == "a"
    assert p.returncode != 0 and "restarted" not in p.stderr
    assert not (work / "unit.service").exists(), (p.returncode, p.stderr[-400:])
    assert not (work / "home").exists()
    if moment in ("b", "c"):
        assert ["systemctl", "disable", "unit.service"] in calls
    told = any(c[:3] == ["logger", "-t", "tgos-restart-tests"] and "Restart the PC before you start a game" in c[-1] for c in calls)
    assert told == (moment != "d")                              # the warning about N-08a's traces only once N-08a has begun


@pytest.mark.parametrize("cause", ["signal", "error"])
def test_a_closed_terminal_does_not_stop_the_cleanup(pr, tmp_path, monkeypatch, cause):
    """The cleanup runs with the stop signals ignored, after a signal and after an ordinary error (L3); the warning comes last, and a terminal that is gone (print
    raises) does not stop what comes before it."""
    monkeypatch.setenv("SUDO_USER", "root")

    class Gone:
        def write(self, s):
            raise OSError(5, "Input/output error")

        def flush(self):
            raise OSError(5, "Input/output error")
    monkeypatch.setattr(pr, "machine", lambda st, name: None)
    during_cleanup = {}
    orig = pr.fake.sh

    def sh(*cmd, **kw):
        if list(cmd[:2]) == ["systemctl", "disable"]:
            during_cleanup.update({s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)})
        return orig(*cmd, **kw)
    monkeypatch.setattr(pr.ph, "sh", sh)

    def n08a(pc):
        monkeypatch.setattr(sys, "stdout", Gone())
        if cause == "signal":
            pr.stopped(signal.SIGHUP, None)
        raise RuntimeError("N-08a broke")
    monkeypatch.setattr(pr.ph, "n08a", n08a)
    with pytest.raises(SystemExit if cause == "signal" else RuntimeError):
        pr.start(start_args(tmp_path))
    assert not pr.HOME.exists() and not pr.UNIT.exists()
    assert set(during_cleanup.values()) == {signal.SIG_IGN}
    assert any(c[:2] == ["logger", "-t"] for c in pr.fake.calls)


def test_the_first_stop_signal_makes_the_next_ones_ignored(pr):
    """A second signal between the handler's exit and the except branch would cut the cleanup short (second review, L3)."""
    with pytest.raises(SystemExit, match="stopped by signal"):
        pr.stopped(signal.SIGHUP, None)
    assert {signal.getsignal(s) for s in pr.ph.STOP_SIGNALS} == {signal.SIG_IGN}


def test_a_failure_before_n08a_says_nothing_about_its_traces(pr, tmp_path, monkeypatch):
    monkeypatch.setenv("SUDO_USER", "root")

    def save(st):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(pr, "save", save)
    with pytest.raises(OSError):
        pr.start(start_args(tmp_path))
    assert not pr.HOME.exists() and not any(c[0] == "logger" for c in pr.fake.calls)


def test_the_handlers_go_only_once_the_restart_is_queued(pr, tmp_path, monkeypatch):
    """systemd ends the program with SIGTERM when the PC restarts: by then the handler must be gone, or the except branch would remove the service that the series
    needs at the next start (second review, L2). While `systemctl reboot` runs, a stop signal waits (E-179); after it, Ctrl+C is ignored."""
    seen = queue(pr, tmp_path, monkeypatch)
    with pytest.raises(Rebooted):
        pr.start(start_args(tmp_path))
    assert seen["before"] == {s: pr.stopped for s in (signal.SIGTERM, signal.SIGHUP)}
    assert set(seen["at the reboot command"].values()) == {pr.hold}
    assert seen["while it waits"] == {signal.SIGINT: signal.SIG_IGN, signal.SIGTERM: signal.SIG_DFL, signal.SIGHUP: signal.SIG_DFL}
    assert seen["unit"] and pr.fake.reboots() == [["systemctl", "reboot"]]


# --- E-179: a stop signal while the restart is being queued (the lab rehearsal's lost series) ---------------------------------------------------------
def queue(pr, tmp_path, monkeypatch, sig=None, rc=0, system="running"):
    """start() up to its first restart. While `systemctl reboot` runs, the program gets `sig` (one signal or a list); the command then ends with `rc`, and
    systemd says `system`.
    On the PC a signal with its default handler ends the program; here end_quietly() and the wait raise Rebooted instead."""
    monkeypatch.setenv("SUDO_USER", "root")
    monkeypatch.setattr(pr, "machine", lambda st, name: None)
    seen = {"ended": []}
    sigs = sig if isinstance(sig, list) else [sig] if sig else []

    def n08a(pc):
        seen["before"] = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)}
    monkeypatch.setattr(pr.ph, "n08a", n08a)

    def at_reboot():
        seen["at the reboot command"] = {s: signal.getsignal(s) for s in pr.ph.STOP_SIGNALS}
        for n in sigs:
            if signal.getsignal(n) == signal.SIG_DFL:
                raise Killed(n)                                 # on the PC the program ends here, before the restart is queued
            signal.raise_signal(n)                              # before E-179: stopped() or Ctrl+C's handler, right here
        pr.fake.reboot_rc = rc
        pr.fake.system = system
    pr.fake.at_reboot = at_reboot

    def end_quietly(n):
        seen["ended"].append(n)
        seen["unit"], seen["kept"] = pr.UNIT.exists(), kept(pr)
        raise Rebooted
    monkeypatch.setattr(pr, "end_quietly", end_quietly, raising=False)

    def sleep(_s):
        seen["while it waits"] = {s: signal.getsignal(s) for s in pr.ph.STOP_SIGNALS}
        seen["unit"], seen["kept"] = pr.UNIT.exists(), kept(pr)
        raise Rebooted
    monkeypatch.setattr(pr.time, "sleep", sleep)
    return seen


def kept(pr) -> bool:
    """At the moment the program ends (on the PC nothing of it runs after that; here the except branch runs afterwards): what the next start needs is there,
    the service, the state, the program's copy and the result folder, and nothing has been disabled."""
    return (pr.UNIT.exists() and pr.STATE.exists() and pr.PROGRAM.exists() and pr.HOME.exists()
            and ["systemctl", "disable", pr.UNIT.name] not in pr.fake.calls)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP])
@pytest.mark.parametrize("rc, system", [(0, "running"), (-15, "stopping"), (1, "stopping")])
def test_a_stop_signal_while_the_restart_is_queued_keeps_the_series(pr, tmp_path, monkeypatch, sig, rc, system):
    """The shutdown's SIGTERM (or a closed terminal's SIGHUP) can come before `systemctl reboot` returns, or end it: the restart goes on, so the series must stay.
    The lab rehearsal lost a whole series that way (E-179)."""
    seen = queue(pr, tmp_path, monkeypatch, sig, rc, system)
    with pytest.raises(Rebooted):
        pr.start(start_args(tmp_path))
    assert seen["ended"] == [sig] and seen["unit"]
    assert seen["kept"] is True


@pytest.mark.parametrize("rc, system", [(0, "running"), (-2, "stopping")])
def test_ctrl_c_and_then_the_shutdown_end_the_program_quietly(pr, tmp_path, monkeypatch, rc, system):
    """Two held signals: the Ctrl+C is ignored, the shutdown's SIGTERM still ends the program without the cleanup."""
    seen = queue(pr, tmp_path, monkeypatch, [signal.SIGINT, signal.SIGTERM], rc, system)
    with pytest.raises(Rebooted):
        pr.start(start_args(tmp_path))
    assert seen["ended"] == [signal.SIGTERM] and seen["kept"] is True


def test_systemctl_runs_in_a_process_group_of_its_own(pr, tmp_path, monkeypatch):
    """Ctrl+C and a closed terminal go to the terminal's whole process group: `systemctl` must not get them, or it ends before it can say 0 (E-179)."""
    queue(pr, tmp_path, monkeypatch, rc=1, system="stopping")
    with pytest.raises(Rebooted):
        pr.start(start_args(tmp_path))
    assert pr.fake.grouped == [["systemctl", "reboot"], ["systemctl", "is-system-running"]]


# --- E-220: a full restart, never a soft reboot or a kexec ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("where", ["first restart", "between two starts", "leave"])
def test_every_restart_is_a_full_one(pr, tmp_path, monkeypatch, where):
    """`systemctl reboot` would soft-reboot into /run/nextroot or kexec a loaded kernel (systemd 255 and later): the series needs the firmware and the boot
    menu at every start, so each restart turns both off."""
    if where == "first restart":
        queue(pr, tmp_path, monkeypatch)
        with pytest.raises(Rebooted):
            pr.start(start_args(tmp_path))
    elif where == "between two starts":
        state(pr, next=1)
        examined_ok(pr, monkeypatch)
        with pytest.raises(Rebooted):
            pr.boot()
    else:
        state(pr, began=time.time() - 4000)
        changed(pr, "iommu=pt")
        with pytest.raises(Rebooted):
            pr.boot()
    reboots = [env for cmd, env in pr.fake.envs if cmd[:2] == ["systemctl", "reboot"]]
    assert reboots == [{"SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT": "1", "SYSTEMCTL_SKIP_AUTO_KEXEC": "1"}]


def test_the_variables_reach_systemctl(tmp_path):
    """The real `sh` of lab/suite/physical.py gives the command the variables on top of the program's own environment."""
    ph = load().ph
    code = "import os; print(os.environ.get('SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT'), os.environ.get('SYSTEMCTL_SKIP_AUTO_KEXEC'), 'PATH' in os.environ)"
    m = load()
    assert ph.sh(sys.executable, "-c", code, env=m.FULL_RESTART, group=True, check=True).stdout.split() == ["1", "1", "True"]


def test_sh_can_start_a_command_in_a_process_group_of_its_own():
    """The real `sh` of lab/suite/physical.py, not the stand-in: with group=True the child leads a group of its own, without it the child stays in ours."""
    ph = load().ph
    code = "import os; print(os.getpgid(0) == os.getpid(), os.getpgid(0) == os.getpgid(os.getppid()))"
    assert ph.sh(sys.executable, "-c", code, group=True, check=True).stdout.split() == ["True", "False"]
    assert ph.sh(sys.executable, "-c", code, check=True).stdout.split() == ["False", "True"]


def test_a_system_that_is_stopping_counts_as_a_queued_restart(pr, tmp_path, monkeypatch):
    """`systemctl reboot` did not say 0, perhaps because the shutdown ended it: systemd says it is stopping, so the program waits for its end."""
    seen = queue(pr, tmp_path, monkeypatch, rc=1, system="stopping")
    with pytest.raises(Rebooted):
        pr.start(start_args(tmp_path))
    assert seen["ended"] == [] and seen["while it waits"][signal.SIGTERM] == signal.SIG_DFL
    assert seen["kept"] is True


@pytest.mark.parametrize("rc, system", [(0, "running"), (-2, "stopping"), (1, "stopping")])
def test_ctrl_c_while_the_restart_is_queued_is_ignored(pr, tmp_path, monkeypatch, capsys, rc, system):
    """The restart comes all the same: the series must be there at the next start. `systemctl` runs in its own process group, so Ctrl+C reaches only the
    program; should it still end `systemctl`, systemd's own word decides."""
    seen = queue(pr, tmp_path, monkeypatch, signal.SIGINT, rc, system)
    try:
        pr.start(start_args(tmp_path))
    except CtrlC:
        pytest.fail("Ctrl+C ended the program, and its cleanup ran while the restart went on")
    except Rebooted:
        pass
    assert "Ctrl+C no longer stops the tests" in capsys.readouterr().out
    assert seen["ended"] == [] and "while it waits" in seen
    assert seen["kept"] is True


@pytest.mark.parametrize("sig, rc, raised", [(signal.SIGTERM, 1, SystemExit), (signal.SIGHUP, -1, SystemExit), (signal.SIGINT, -2, CtrlC)])
def test_a_stop_signal_when_no_restart_is_queued_still_runs_the_cleanup(pr, tmp_path, monkeypatch, sig, rc, raised):
    """No restart is coming: the signal does what it did before (safety review S1), only a moment later."""
    seen = queue(pr, tmp_path, monkeypatch, sig, rc, "running")
    with pytest.raises(raised):
        pr.start(start_args(tmp_path))
    assert seen["ended"] == [] and "while it waits" not in seen
    assert not pr.HOME.exists() and not pr.UNIT.exists() and not pr.PROGRAM.exists()


def test_a_signal_held_by_an_earlier_restart_does_not_count(pr, tmp_path, monkeypatch):
    """leave() can call restart() a second time in the same program: only what comes during this call counts."""
    seen = queue(pr, tmp_path, monkeypatch)
    pr.HELD[:] = [signal.SIGTERM]
    with pytest.raises(Rebooted):
        pr.start(start_args(tmp_path))
    assert seen["ended"] == [] and "while it waits" in seen and seen["kept"] is True


def test_a_restart_that_is_not_queued_without_a_signal_runs_the_cleanup(pr, tmp_path, monkeypatch):
    seen = queue(pr, tmp_path, monkeypatch, rc=1, system="running")
    with pytest.raises(RuntimeError, match="did not restart"):
        pr.start(start_args(tmp_path))
    assert "while it waits" not in seen and not pr.HOME.exists() and not pr.UNIT.exists()


def test_a_failing_reboot_command_puts_the_handlers_back(pr, tmp_path, monkeypatch):
    """`systemctl` cannot be run: the handlers of start() are back before its except branch, so a signal there is no longer only held."""
    seen = queue(pr, tmp_path, monkeypatch)

    def at_reboot():
        raise FileNotFoundError(2, "No such file or directory", "systemctl")
    pr.fake.at_reboot = at_reboot
    restored = []
    real = pr.restart

    def restart(*a):
        try:
            real(*a)
        finally:
            restored.append({s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)})
    monkeypatch.setattr(pr, "restart", restart)
    with pytest.raises(FileNotFoundError):
        pr.start(start_args(tmp_path))
    assert restored == [{signal.SIGTERM: pr.stopped, signal.SIGHUP: pr.stopped}]
    assert not pr.HOME.exists() and not pr.UNIT.exists()


def test_between_two_starts_a_stopping_system_does_not_end_the_series(pr, monkeypatch):
    """boot() too: when `systemctl reboot` does not return 0 while systemd stops, finish() would end the series in the middle (E-179)."""
    state(pr, next=1)
    examined_ok(pr, monkeypatch)

    def at_reboot():
        pr.fake.reboot_rc, pr.fake.system = -15, "stopping"
    pr.fake.at_reboot = at_reboot

    seen = {}

    def sleep(_s):                                              # on the PC the shutdown ends the program here, and boot()'s except branch never runs
        seen["unit"], seen["next"], seen["summary"] = pr.UNIT.exists(), json.loads(pr.STATE.read_text())["next"], (pr.HOME / "summary.txt").exists()
        raise Rebooted
    monkeypatch.setattr(pr.time, "sleep", sleep)
    with pytest.raises(Rebooted):
        pr.boot()
    assert seen == {"unit": True, "next": 2, "summary": False}


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP])
def test_ending_quietly_ends_as_the_signal_does_without_any_cleanup(sig):
    """Once the restart is queued, a held stop signal ends the program as if it had no handler: no handler, no except branch, no finally (E-179)."""
    code = textwrap.dedent(f"""
        import importlib.util, signal, sys
        sys.path[:0] = [{str(SUITE)!r}, {str(REPO)!r}]
        spec = importlib.util.spec_from_file_location("m", {str(SUITE / "physical_restarts.py")!r})
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        signal.signal({int(sig)}, lambda n, f: (print("handler", flush=True), sys.exit(3)))
        try:
            m.end_quietly({int(sig)})
        except BaseException:
            print("except", flush=True)
        finally:
            print("finally", flush=True)
    """)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, env=dict(os.environ, PYTHONPATH=str(REPO / "src")))
    assert r.returncode == -sig and r.stdout == "", (r.returncode, r.stdout, r.stderr[-500:])


@pytest.mark.parametrize("out, rc, expected", [("stopping\n", 1, True), ("running\n", 0, False), ("degraded\n", 1, False), ("", 1, False),
                                               (subprocess.TimeoutExpired("systemctl", 30), 0, False), (OSError(2, "gone"), 0, False)])
def test_stopping_reads_only_systemds_own_word(pr, monkeypatch, out, rc, expected):
    def sh(*cmd, **kw):
        assert list(cmd) == ["systemctl", "is-system-running"] and kw.get("timeout")
        if isinstance(out, BaseException):
            raise out
        return subprocess.CompletedProcess(cmd, rc, out, "")
    monkeypatch.setattr(pr.ph, "sh", sh)
    assert pr.stopping() is expected


# --- S4: one more try when an attestation gives no result ------------------------------------------------------------------------------------------
def pc(pr, tmp_path, monkeypatch, outputs):
    p = pr.ph.Pc.__new__(pr.ph.Pc)
    p.raw = tmp_path / "raw"
    p.raw.mkdir()
    p.verifier, p.pubkey = "http://127.0.0.1:1", "key"
    seq = iter(outputs)
    asked = []

    def sh(*cmd, **kw):
        asked.append(cmd)
        x = next(seq)
        if isinstance(x, BaseException):
            raise x
        rc, out, err = x
        return subprocess.CompletedProcess(cmd, rc, out, err)
    monkeypatch.setattr(pr.ph, "sh", sh)
    waits = []
    monkeypatch.setattr(pr.ph.time, "sleep", waits.append)
    return p, asked, waits


def test_an_attestation_without_a_result_is_tried_once_more(pr, tmp_path, monkeypatch):
    p, asked, waits = pc(pr, tmp_path, monkeypatch, [(2, "", "attestation failed: PCR values failed to match quote's digest"), (0, '{"result": 1}', "")])
    assert p.attest("P-01-attestation") == {"result": 1} and len(asked) == 2 and waits == [pr.ph.RETRY_WAIT]
    assert "failed to match" in (p.raw / "P-01-attestation.stderr.txt").read_text()
    assert "exit 2" in p.retried and "failed to match" in p.retried


def test_two_attestations_without_a_result_say_why(pr, tmp_path, monkeypatch):
    p, asked, _ = pc(pr, tmp_path, monkeypatch, [(2, "", "attestation failed: first"), (2, "", "attestation failed: second")])
    with pytest.raises(RuntimeError, match="exit 2.*second.*also on a second try"):
        p.attest("P-01-attestation")


@pytest.mark.parametrize("rc", [0, 1, 2, 3, 5])
def test_a_result_is_never_asked_for_again(pr, tmp_path, monkeypatch, rc):
    p, asked, waits = pc(pr, tmp_path, monkeypatch, [(rc, '{"result": "any"}', "")])
    assert p.attest("N-05-attestation") == {"result": "any"} and len(asked) == 1 and waits == [] and p.retried is None


def test_an_attestation_that_hangs_is_not_tried_again(pr, tmp_path, monkeypatch):
    p, asked, _ = pc(pr, tmp_path, monkeypatch, [subprocess.TimeoutExpired(["tgos"], 900)])
    with pytest.raises(subprocess.TimeoutExpired):
        p.attest("P-01-attestation")
    assert len(asked) == 1


@pytest.mark.parametrize("retried", [None, "tgos attest gave no result (exit 2): attestation failed: PCR values failed to match quote's digest"])
def test_a_second_try_is_published(pr, monkeypatch, retried):
    """examine() writes the first try's reason into the summary's notes, so that a refused attestation is not hidden in the private raw folder (second review, L6)."""
    pr.CMDLINE.write_text(ORDINARY + "\n")
    monkeypatch.setattr(pr, "facts", lambda: {"check_during_the_start": "met_on_virtual_tpm"})
    doc = {"verdict": {"state": "met_on_virtual_tpm", "failing": []}, "checks": []}
    pc = type("P", (), {"status": lambda s: doc, "attest": lambda s, name: doc, "save": lambda s, name, x: None, "retried": retried})()
    pr.examine(pc, state(pr), pr.ALL_PLAN[0])
    got = pr.ph.RESULTS[-1]
    assert got["id"] == "P-01" and got["outcome"] == "PASS", got
    notes = got["observed"].get("notes", [])
    assert notes == ([f"the attestation needed a second try: {retried}"] if retried else [])


@pytest.mark.parametrize("tid, answer, start", [("N-03d", "N-09i/forge-vendor.json", "N-03d"), ("N-03b", "N-09j/forge-handheld.json", "N-03c")])
def test_a_forged_claim_that_did_not_arrive_is_not_counted_as_refused(pr, monkeypatch, tid, answer, start):
    """These starts are refused without an attack too, and IO-1 fails in the honest answer. The answers are those of 0.1.10's security suite (VIRTUAL), where N-09j starts with other words."""
    run = REPO / "evidence/M6/tgos-dev-0.1.10"
    read = lambda name: json.loads((run / name).read_text())
    plan = next(p for p in pr.ALL_PLAN if p[0] == tid)
    pr.CMDLINE.write_text(" ".join([w for w in ORDINARY.split() if w not in plan[4]] + plan[3]) + "\n")
    monkeypatch.setattr(pr, "facts", lambda: {"check_during_the_start": "not_met"})
    honest = read(start + "/remote-attestation.json")
    checks = honest["result"]["checks"]
    unchanged = {"steps": [{"step": "submit evidence", "http_status": 200, "response": honest, "verdict": {"state": "not_met"}, "failing_checks": [c["id"] for c in checks if c["status"] == "fail"]}]}
    assert "IO-1" in unchanged["steps"][0]["failing_checks"]
    for given, want in ((read(answer), "PASS"), (unchanged, "FAIL")):
        pc = type("P", (), {"status": lambda s: read(start + "/local-status.json"), "attest": lambda s, name: honest, "save": lambda s, name, x: None,
                            "tamper": lambda s, scenario, g=given: g, "pubkey": read("run-meta.json")["verifier"]["public_key"]})()
        pr.examine(pc, {**state(pr), "lab_ca": True, "fixed_start_check": True}, plan)
        assert pr.ph.RESULTS[-1]["id"] == plan[6][0] and pr.ph.RESULTS[-1]["outcome"] == want, pr.ph.RESULTS[-1]


# --- the copies of the boot entry sort below the ordinary one -------------------------------------------------------------------------------------
def test_a_copy_of_the_boot_entry_sorts_below_the_ordinary_one():
    load()
    from tests.system.securitysuite import targets

    class Lab:
        def ssh(self, cmd, input=None, timeout=600):
            return 0, "", ""
    t = targets.TgosBootc.__new__(targets.TgosBootc)
    t.lab = Lab()
    base = targets.BlsEntry("/boot/loader/entries/ostree-1.conf", "ostree-1", "TGOS (ostree:0)", "tgos.mode=protected",
                            "title TGOS (ostree:0)\noptions tgos.mode=protected\n")
    copy = t.clone_entry(base, "mitigations-off", ["mitigations=off"])
    names = sorted(["ostree-1.conf", "ostree-2.conf", Path(copy.path).name], reverse=True)   # GRUB's order: by file name, downwards
    assert names[-1] == Path(copy.path).name and copy.path.startswith("/boot/loader/entries/a-")
