"""Root helper (tgos.dashboard.helper) and privileged-action logic (tgos.dashboard.actions); no root, no TPM needed."""
from __future__ import annotations

import argparse
import contextlib
import functools
import io
import json
import os
import re
import stat
import subprocess
import threading
import time
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from tgos.dashboard import actions as act
from tgos.dashboard import helper
from tgos.dashboard.actions import CommandResult
from tgos.status.collectors import MAX_RAWIO_HOLDERS as PM2_LIST          # as shipped: the boot fixture lifts it

FIX = Path(__file__).parent / "fixtures"

READCLOCK = """time: 3112806
clock_info:
  clock: 3112806
  reset_count: 7
  restart_count: 0
  safe: yes
"""


def test_parse_readclock():
    assert helper.parse_readclock(READCLOCK) == ({"reset_count": 7, "restart_count": 0}, "")
    assert helper.parse_readclock("garbage")[0] is None


def test_run_tgos_status_captures_exactly_what_the_cli_prints(monkeypatch):
    from tgos import cli
    real = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())

    def fake_main(argv):
        assert argv == ["status", "--json"]
        print(json.dumps(real, indent=2))
        return 0
    monkeypatch.setattr(cli, "main", fake_main)
    assert helper.run_tgos_status() == (real, 0)


def test_snapshot_adds_meta_and_keeps_status_verbatim():
    real = json.loads((FIX / "status-fc45-generic-general.json").read_text())
    snap = helper.build_snapshot(runner=lambda: (json.loads(json.dumps(real)), 1),
                                 meta_fn=lambda rc, err: {"status_exit_code": rc, "error": err})
    assert {k: v for k, v in snap.items() if k != "meta"} == real
    assert {k: v for k, v in snap["meta"].items() if k not in ("generated_at", "slept")} == {"status_exit_code": 1, "error": ""}


def test_snapshot_on_collector_failure_is_an_error_not_a_status():
    def boom():
        raise RuntimeError("event log truncated")
    snap = helper.build_snapshot(runner=boom, meta_fn=lambda rc, err: {"error": err})
    assert snap["checks"] == [] and snap["verdict"] is None
    assert "RuntimeError: event log truncated" in snap["meta"]["error"]


def test_collect_meta_fields(monkeypatch):
    monkeypatch.setattr(helper, "read_tpm_clock", lambda: ({"reset_count": 3, "restart_count": 0}, ""))
    m = helper.collect_meta(0)
    assert m["format"] == "tgos-status-snapshot/1" and m["status_exit_code"] == 0
    assert m["tpm_clock"] == {"reset_count": 3, "restart_count": 0}
    assert m["euid"] == os.geteuid() and m["kernel_release"] == os.uname().release
    assert "tgos status --json" in m["generator"]["source"]
    assert m["last_protected_start_not_recorded"] is False
    from tgos import mode
    monkeypatch.setattr(mode, "not_recorded", lambda: True)
    assert helper.collect_meta(0)["last_protected_start_not_recorded"] is True


def test_write_atomic_world_readable(tmp_path):
    out = tmp_path / "run" / "status.json"
    helper.write_atomic(out, {"a": 1})
    assert json.loads(out.read_text()) == {"a": 1}
    assert stat.S_IMODE(out.stat().st_mode) == 0o644
    assert [p.name for p in out.parent.iterdir()] == ["status.json"]          # no temp files left behind


def test_helper_refuses_unprivileged_runs(monkeypatch):
    monkeypatch.setattr(helper.os, "geteuid", lambda: 1000)
    with pytest.raises(SystemExit) as exc:
        helper.main(["status", "--output", "/nonexistent/x.json"])
    assert "must run as root" in str(exc.value)


def _attest_args(tmp_path, conf_text):
    conf = tmp_path / "attestation.conf"
    if conf_text is not None:
        conf.write_text(conf_text)
    return argparse.Namespace(allow_unprivileged=True, config=str(conf), output=str(tmp_path / "status.json"),
                              run_record=str(tmp_path / "attest-last.json"))


def test_attest_without_verifier_records_error(tmp_path, monkeypatch):
    monkeypatch.setattr(helper, "build_snapshot", lambda: {"checks": [], "meta": {}})
    args = _attest_args(tmp_path, None)
    with contextlib.redirect_stdout(io.StringIO()):
        assert helper.cmd_attest(args) == 3
    rec = json.loads(Path(args.run_record).read_text())
    assert rec["ok"] is False and "VERIFIER_URL" in rec["error"]
    assert Path(args.output).exists()                                       # snapshot refreshed anyway


def test_attest_unreachable_verifier_records_error(tmp_path, monkeypatch):
    import tgos.agent.agent as agent
    monkeypatch.setattr(helper, "build_snapshot", lambda: {"checks": [], "meta": {}})

    def refuse(url, **kw):
        assert url == "http://127.0.0.1:9"
        raise urllib.error.URLError("connection refused")
    monkeypatch.setattr(agent, "attest", refuse)
    args = _attest_args(tmp_path, "VERIFIER_URL=http://127.0.0.1:9\n")
    with contextlib.redirect_stdout(io.StringIO()):
        assert helper.cmd_attest(args) == 1
    rec = json.loads(Path(args.run_record).read_text())
    assert rec["ok"] is False and "verifier unreachable" in rec["error"] and rec["verifier_url"] == "http://127.0.0.1:9"


def test_attest_success_records_state(tmp_path, monkeypatch):
    import tgos.agent.agent as agent
    signed = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())["last_attestation"]
    key = signed["verifier_public_key"]
    monkeypatch.setattr(helper, "build_snapshot", lambda: {"checks": [], "meta": {}})
    seen = {}

    def fake_attest(url, **kw):
        seen.update(kw)       # the helper hands the pin and the http allowance from ITS config file to the agent
        return dict(signed, agent_check="authenticated" if kw.get("pinned_key") == key else "unauthenticated")
    monkeypatch.setattr(agent, "attest", fake_attest)
    args = _attest_args(tmp_path, f"VERIFIER_URL=http://10.0.2.2:8080\nVERIFIER_PUBLIC_KEY={key}\nALLOW_INSECURE_HTTP=yes\n")
    with contextlib.redirect_stdout(io.StringIO()):
        assert helper.cmd_attest(args) == 0
    rec = json.loads(Path(args.run_record).read_text())
    assert rec["ok"] is True and rec["authenticated"] is True and rec["state"] == "met_on_virtual_tpm"
    assert seen == {"pinned_key": key, "allow_insecure_http": True}
    # no pinned key: the result is NOT authenticated, so the run is not a success (exit 5) - review verifier-4/agent-7
    args = _attest_args(tmp_path, "VERIFIER_URL=http://10.0.2.2:8080\nALLOW_INSECURE_HTTP=yes\n")
    with contextlib.redirect_stdout(io.StringIO()):
        assert helper.cmd_attest(args) == 5
    rec = json.loads(Path(args.run_record).read_text())
    assert rec["ok"] is False and rec["authenticated"] is False and "NOT authenticated" in rec["error"]


# --- the wait for processes from before the capability drop (DEVELOPMENT.md E-064) ------------------------------------
# On the first real PC the check of the start began 0.18 s before plymouthd had ended, and PM-2 rightly counted it. Here real
# processes stand in for plymouthd, the helper's real `status` command runs, and the snapshot only notes whether they are
# still there. Every "does not wait" below has its control: the same process with a good record IS waited for.
BOOT_ID_FILE = Path("/proc/sys/kernel/random/boot_id")


@pytest.fixture
def splash():
    """Starts a real process in plymouthd's place. It ends after `seconds`; its parent collects it `zombie` seconds later."""
    started = []

    def start(seconds: float, zombie: float = 0.0) -> subprocess.Popen:
        p = subprocess.Popen(["sleep", str(seconds)])

        def collect():
            os.waitid(os.P_PID, p.pid, os.WEXITED | os.WNOWAIT)         # it has ended and is a zombie from now on
            time.sleep(zombie)
            p.wait()
        t = threading.Thread(target=collect)
        t.start()
        started.append((p, t))
        return p
    yield start
    for p, t in started:
        with contextlib.suppress(ProcessLookupError):
            os.kill(p.pid, 9) if p.returncode is None else None
        t.join()


@pytest.fixture
def boot(tmp_path, monkeypatch, capsys):
    """A protected start of this PC, 12 s ago. PM-2's real scan runs on the real processes, but CAP_CHOWN (bit 0) stands in for
    CAP_SYS_RAWIO: the lab may itself run on a protected TGOS, where no new process can have that one. `state` is what
    `systemctl is-system-running` says; None: the helper must not need to ask.

    Whether and how long the helper waited is told by its own pauses (`slept`, each `WAIT_STEP`), not by the time a run took:
    a busy machine can stall any run for seconds (a CI run took 4.4 s for an empty file, without a single pause), and a stall
    makes the pauses fewer, never more. Times are only checked from below, or against the 30 s that a process which stays
    lives. Still timed: the short processes end 0.2 to 1 s after they start, so a stall of that length BEFORE the helper's first
    look finds them gone and fails the tests that expect a wait (review of E-131)."""
    from tgos.status import collectors
    has_cap, readlink, clock = collectors._has_cap, os.readlink, time.clock_gettime
    monkeypatch.setattr(collectors, "_has_cap", lambda mask: has_cap(mask, 0))
    monkeypatch.setattr(collectors, "MAX_RAWIO_HOLDERS", 10 ** 6)                       # every process has CAP_CHOWN
    monkeypatch.setattr(collectors.os, "readlink",                                      # unreadable for a normal user
                        lambda p, **kw: readlink("/proc/self/ns/user" if str(p) == "/proc/1/ns/user" else p, **kw))
    path = tmp_path / "protected-hardening.json"
    monkeypatch.setattr(helper, "HARDENING_RESULT", path, raising=False)                # raising: the old helper has none
    monkeypatch.setattr(helper, "WAIT_LIMIT", 5.0, raising=False)
    env = SimpleNamespace(uptime=12.0, state=None, limit=lambda s: monkeypatch.setattr(helper, "WAIT_LIMIT", s, raising=False),
                          slept=0)

    def sleep(seconds):
        env.slept += 1
        time.sleep(seconds)
    # Only the helper's own view of time changes; the time module of the test and of its threads stays as it is.
    monkeypatch.setattr(helper, "time", SimpleNamespace(
        time=time.time, monotonic=time.monotonic, sleep=sleep, CLOCK_BOOTTIME=time.CLOCK_BOOTTIME,
        clock_gettime=lambda c: env.uptime if c == time.CLOCK_BOOTTIME else clock(c)))

    def systemctl(cmd, **kw):
        assert cmd == ["systemctl", "is-system-running"] and env.state is not None and kw.get("timeout")
        return SimpleNamespace(stdout=env.state + "\n", returncode=0 if env.state == "running" else 1)
    monkeypatch.setattr(helper.subprocess, "run", systemctl)

    def record(*processes, **changes) -> dict:
        """What tgos-protected-hardening wrote about them 8 s ago."""
        holders = [{"pid": p.pid, "comm": "plymouthd",
                    "starttime": collectors._starttime(Path(f"/proc/{p.pid}/stat").read_text())} for p in processes]
        return {"schema": "tgos-protected-hardening/2", "time": int(time.time()) - 8, "result": "ok",
                "boot_id": BOOT_ID_FILE.read_text().strip(), "rawio_holders": holders} | changes

    def check(process, doc) -> SimpleNamespace:
        """`status` with this result file (dict: as JSON; text: as it is; None: no file)."""
        path.unlink(missing_ok=True)
        if doc is not None:
            path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
        out = SimpleNamespace()
        env.slept = 0

        def snapshot():
            out.there = Path(f"/proc/{process.pid}").exists()
            return {"checks": [], "verdict": {"state": "met"}, "meta": {}}
        monkeypatch.setattr(helper, "build_snapshot", snapshot)
        began = time.monotonic()
        out.rc = helper.main(["--allow-unprivileged", "status", "--output", str(tmp_path / "status.json")])
        out.took = time.monotonic() - began
        out.slept = env.slept
        out.said = capsys.readouterr().out.splitlines()
        assert out.said.pop().endswith("EAC v2 local verdict met")                      # the snapshot's own line, as before
        return out
    env.record, env.check, env.collectors = record, check, collectors
    return env


def test_the_snapshot_waits_for_a_process_from_before_the_drop(splash, boot):
    p = splash(0.7)
    r = boot.check(p, boot.record(p))
    assert not r.there, "the snapshot was taken while the process was still there: PM-2 would count it"
    assert r.rc == 0 and r.took > 0.4 and 0 < r.slept * helper.WAIT_STEP < 3     # it stopped when the process ended, not at 5 s
    assert len(r.said) == 1 and f"{p.pid}:plymouthd" in r.said[0] and "gave up" not in r.said[0]
    assert re.match(r"waited \d+\.\d\d s for the end of ", r.said[0]), r.said


def test_the_snapshot_waits_until_a_zombie_is_collected(splash, boot):
    """A process that has ended stays in /proc until its parent collects it, with its capabilities in its status file. PM-2's
    scan counts it, so the helper has to wait for that moment, not for the end of the process."""
    p = splash(0, zombie=1.0)
    doc = boot.record(p)
    while ") Z " not in (text := Path(f"/proc/{p.pid}/stat").read_text()):
        time.sleep(0.01)
    assert p.pid in [h["pid"] for h in boot.collectors.rawio_holders()[0]], text
    r = boot.check(p, doc)
    assert not r.there and r.took > 0.5 and 0 < r.slept * helper.WAIT_STEP < 3 and f"{p.pid}:plymouthd" in r.said[0]


def test_a_process_that_stays_is_left_to_pm2(splash, boot):
    """The wait ends, the journal says so, and the snapshot is taken with the process still there: PM-2 fails as before."""
    boot.limit(0.5)
    stays, ends = splash(30), splash(0.2)
    r = boot.check(stays, boot.record(stays, ends))
    assert r.there and r.rc == 0 and 0.45 < r.took < 25 and r.slept > 0      # gave up at the limit, long before the 30 s
    assert len(r.said) == 1 and re.match(r"waited \d+\.\d\d s ", r.said[0]), r.said
    both, _, left = r.said[0].partition("; gave up, still there: ")
    assert f"{stays.pid}:plymouthd" in both and f"{ends.pid}:plymouthd" in both
    assert left == f"{stays.pid}:plymouthd (PM-2 counts them)"


def waits(boot, process, doc) -> bool:
    r = boot.check(process, doc)
    assert r.there and r.rc == 0 and (r.slept > 0) == bool(r.said), (r, doc)
    assert not r.said or r.took > 0.25, (r, doc)                     # a wait lasts until the limit (0.3 s): the process stays
    return bool(r.said)


def test_it_waits_only_for_the_recorded_process_of_this_start(splash, boot):
    boot.limit(0.3)
    p = splash(30)
    good = boot.record(p)
    start = good["rawio_holders"][0]["starttime"]
    holder = lambda **kw: [good["rawio_holders"][0] | kw]  # noqa: E731
    assert waits(boot, p, good)
    assert not waits(boot, p, good | {"rawio_holders": holder(starttime=start - 1)})    # the pid is in use again
    assert not waits(boot, p, good | {"rawio_holders": holder(starttime=None)})         # it ended while it was recorded
    assert not waits(boot, p, good | {"boot_id": "6f2b6d7e-0e7d-4c2f-9d3a-5a1f0c9b8e21"})          # another start
    assert not waits(boot, p, good | {"result": "degraded"})                            # PM-2 fails in any case
    assert not waits(boot, p, None)                                                     # no file: General mode, or masked


def test_junk_in_the_result_file_neither_raises_nor_waits(splash, boot):
    boot.limit(0.3)
    p = splash(30)
    good = boot.record(p)
    h = good["rawio_holders"][0]
    assert waits(boot, p, good)
    for doc in ("", "{", "[]", "null", "7", '"text"', "\x00\xff", "[" * 60000, '{"a":' * 9000 + "1" + "}" * 9000,
                '{"boot_id": ' + "9" * 5000 + "}", " " * 70000 + json.dumps(good), {}, {"rawio_holders": [h]},
                good | {"boot_id": None}, good | {"boot_id": [good["boot_id"]]}, good | {"result": ["ok"]},
                good | {"rawio_holders": None}, good | {"rawio_holders": {"pid": h["pid"]}}, good | {"rawio_holders": "x"},
                good | {"rawio_holders": [None, 7, "x", [h], [], {}, {"pid": h["pid"]}, {"starttime": h["starttime"]}]},
                *(good | {"rawio_holders": [h | {"pid": pid}]}
                  for pid in (None, True, 0, -1, -h["pid"], str(h["pid"]), float(h["pid"]), [h["pid"]], {}, 10 ** 400, "../self")),
                *(good | {"rawio_holders": [h | {"starttime": t}]}
                  for t in (True, -1, str(h["starttime"]), float(h["starttime"]), [h["starttime"]], 10 ** 400))):
        assert not waits(boot, p, doc), doc
    # a good record among junk still counts, and a name from the file can neither add a line to the journal nor break it
    r = boot.check(p, good | {"rawio_holders": [None, h | {"pid": "1"}, h | {"comm": "a\nforged: b\ud800\x1b[2J" + "x" * 99}]})
    assert len(r.said) == 1 and f"{p.pid}:a?forged: b??[2J; gave up" in r.said[0], r.said
    assert waits(boot, p, good | {"rawio_holders": [{k: v for k, v in h.items() if k != "comm"}]})


def test_it_waits_only_during_the_start(splash, boot):
    """A check that somebody starts later must not take 15 s more. But a start can take longer than three minutes, with a slow
    disk or when the passphrase of an encrypted one is typed late: then systemd still says that it is starting."""
    boot.limit(0.3)
    p = splash(30)
    boot.uptime = 179.0
    assert waits(boot, p, boot.record(p))
    boot.uptime = 181.0
    for state in ("running", "degraded", "maintenance", "stopping", "offline", "unknown", ""):
        boot.state = state
        assert not waits(boot, p, boot.record(p)), state
    for state in ("initializing", "starting"):
        boot.state = state
        assert waits(boot, p, boot.record(p)), state
    boot.state = None                       # every later check of an honest PC: all have ended, so nobody needs to ask
    ended = splash(0.1)
    doc = boot.record(ended)
    while Path(f"/proc/{ended.pid}").exists():
        time.sleep(0.01)
    assert boot.check(ended, doc).said == []


def test_a_process_that_gave_the_capability_up_is_not_waited_for(splash, boot, monkeypatch):
    """A service that PID 1 was just starting at the drop is recorded with PID 1's capabilities and then sets its own, smaller
    ones. PM-2 does not count it, so there is nothing to wait for, however long it runs."""
    boot.limit(0.3)
    p = splash(30)
    assert waits(boot, p, boot.record(p))
    monkeypatch.setattr(boot.collectors, "_has_cap", lambda mask: False)
    assert not waits(boot, p, boot.record(p))
    monkeypatch.setattr(boot.collectors, "rawio_holders", lambda **kw: (None, 0, "cannot list /proc"))  # PM-2 fails with this
    assert not waits(boot, p, boot.record(p))


def test_it_waits_for_recorded_processes_after_the_first_64(splash, boot, monkeypatch, tmp_path):
    """PM-2's list holds 64 processes at most, by pid. The helper waited only for the recorded ones in it: when those had
    ended, it stopped, while recorded processes with higher pids still ran (status tester F3, 70 processes). Here, too,
    70 are recorded; the 64 with the lowest pids end after 0.3 s, the other 6 after 1 s. The scan sees only them (a /proc
    with nothing else), so that the other processes of this machine cannot fill the list."""
    procs = sorted((splash(30) for _ in range(PM2_LIST + 6)), key=lambda p: p.pid)
    proc = tmp_path / "root" / "proc"
    (proc / "1" / "ns").mkdir(parents=True)                 # PID 1's user namespace, and no stat: not a holder itself
    os.symlink(os.readlink("/proc/self/ns/user"), proc / "1" / "ns" / "user")
    for p in procs:
        os.symlink(f"/proc/{p.pid}", proc / str(p.pid))
    scan = boot.collectors.rawio_holders
    monkeypatch.setattr(boot.collectors, "rawio_holders", functools.partial(scan, str(tmp_path / "root")))
    monkeypatch.setattr(boot.collectors, "MAX_RAWIO_HOLDERS", PM2_LIST)
    assert [h["pid"] for h in boot.collectors.rawio_holders()[0]] == [p.pid for p in procs[:PM2_LIST]]
    doc = boot.record(*procs)
    timers = [threading.Timer(0.3, lambda: [p.kill() for p in procs[:PM2_LIST]]),
              threading.Timer(1.0, lambda: [p.kill() for p in procs[PM2_LIST:]])]
    for t in timers:
        t.start()
    r = boot.check(procs[-1], doc)
    for t in timers:
        t.join()
    assert not r.there, "the snapshot was taken while recorded processes after the first 64 were still there"
    assert r.rc == 0 and r.took > 0.9 and r.slept * helper.WAIT_STEP < 3, r                    # not until the 5 s limit
    assert len(r.said) == 1 and "gave up" not in r.said[0], r
    assert r.said[0].endswith(f"{procs[PM2_LIST - 1].pid}:plymouthd and 6 more"), r.said    # the journal line stays short


def test_a_fault_in_the_wait_does_not_cost_the_snapshot(splash, boot, monkeypatch):
    p = splash(30)

    def broken(*args, **kw):
        raise RuntimeError("broken")
    said = ["did not wait for processes from before the capability drop: RuntimeError('broken')"]
    with monkeypatch.context() as m:                                                    # systemctl does not answer
        m.setattr(helper.subprocess, "run", broken)
        boot.uptime = 4000.0
        r = boot.check(p, boot.record(p))
        assert r.rc == 0 and r.said == said
    monkeypatch.setattr(boot.collectors, "rawio_holders", broken)
    r = boot.check(p, boot.record(p))
    assert r.rc == 0 and r.said == said
    assert boot.check(p, None).said == []                                               # nothing recorded: nobody looks


# --- actions -------------------------------------------------------------------------------------------------------
def test_command_plans():
    # the units through the trigger (polkit action org.tgos.dashboard.trigger; D-073), pkexec by its absolute path (KI-99)
    trigger = ["/usr/bin/pkexec", "/usr/libexec/tgos/tgos-dashboard-trigger"]
    assert act.refresh_command("/usr/bin/tgos", True) == trigger + ["status"]
    assert act.refresh_command("/usr/bin/tgos", False) == ["/usr/bin/pkexec", "/usr/bin/tgos", "status", "--json"]
    assert act.attest_command("/usr/bin/tgos", True, None) == trigger + ["attest"]
    assert act.attest_command("/usr/bin/tgos", False, None) is None
    assert act.attest_command("/usr/bin/tgos", False, "http://v") == \
        ["/usr/bin/pkexec", "/usr/bin/tgos", "attest", "--verifier", "http://v", "--json"]
    assert act.mode_command("/usr/bin/tgos", "general") == ["/usr/bin/pkexec", "/usr/bin/tgos", "mode", "general", "--reboot"]
    # the image's dedicated pkexec helper (polkit action org.tgos.mode.switch) is preferred when installed
    assert act.mode_command("/usr/bin/tgos", "protected", act.MODE_HELPER) == \
        ["/usr/bin/pkexec", "/usr/libexec/tgos/tgos-mode", "protected", "--reboot"]
    with pytest.raises(ValueError):
        act.mode_command("/usr/bin/tgos", "fastboot")


def test_unit_installed(tmp_path):
    (tmp_path / "tgos-status.service").write_text("[Unit]\n")
    assert act.unit_installed("tgos-status.service", dirs=(str(tmp_path),))
    assert not act.unit_installed("tgos-attest.service", dirs=(str(tmp_path),))


def test_interpret_refresh():
    trigger = ["/usr/bin/pkexec", "/usr/libexec/tgos/tgos-dashboard-trigger", "status"]
    ok = act.interpret_refresh(CommandResult(trigger, 0))
    assert ok.ok and ok.reload_snapshot
    denied = act.interpret_refresh(CommandResult(trigger, 127, "", "Error executing command as another user: Not authorized"))
    assert not denied.ok and "polkit" in denied.message
    real = (FIX / "status-fc45-generic-general.json").read_text()
    out = act.interpret_refresh(CommandResult(["/usr/bin/pkexec", "/usr/bin/tgos", "status", "--json"], 1, real))
    assert out.ok and out.status["verdict"]["state"] == "not_met"          # exit 1 = verdict not met, still data
    assert "cancelled" in act.interpret_refresh(CommandResult(["/usr/bin/pkexec", "x"], 126)).message
    assert "Not authorized" in act.interpret_refresh(CommandResult(["/usr/bin/pkexec", "x"], 127)).message
    missing = act.interpret_refresh(CommandResult(["/usr/bin/pkexec", "x"], None, spawn_error="No such file or directory"))
    assert not missing.ok and "sudo x" in missing.message
    assert not act.interpret_refresh(CommandResult(["/usr/bin/pkexec", "x"], 1, "Traceback...")).ok


def _argparse_invalid_choice_stderr() -> str:
    """The error this Python's argparse prints for an unregistered sub-command (generated, not executed)."""
    p = argparse.ArgumentParser(prog="tgos")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("status", "attest", "verifier", "verify-result"):
        sub.add_parser(name)
    err = io.StringIO()
    with contextlib.redirect_stderr(err), pytest.raises(SystemExit):
        p.parse_args(["mode", "protected", "--reboot"])
    return err.getvalue()


def test_interpret_mode_switch():
    argv = act.mode_command("/usr/bin/tgos", "protected")
    no_mode = act.interpret_mode("protected", CommandResult(argv, 2, "", _argparse_invalid_choice_stderr()))
    assert not no_mode.ok and "no `tgos mode` command" in no_mode.message and "boot menu" in no_mode.message
    assert act.interpret_mode("protected", CommandResult(argv, 0)).ok
    assert "cancelled" in act.interpret_mode("general", CommandResult(argv, 126)).message
    fail = act.interpret_mode("general", CommandResult(argv, 1, "", "error: no General mode entry available\n"))
    assert not fail.ok and "no General mode entry" in fail.message and "Nothing was restarted" in fail.message
    assert "pkexec" in act.interpret_mode("general", CommandResult(argv, None, spawn_error="not found")).message
    # real pkexec stderr on dash-fc45 without a terminal or agent (evidence/dashboard/vm-session/pkexec-pkcheck-followup.txt)
    no_agent = ("Error creating textual authentication agent: Error opening current controlling terminal for the "
                "process (`/dev/tty'): No such device or address")
    out = act.interpret_mode("protected", CommandResult(argv, 127, "", no_agent))
    assert not out.ok and "No polkit authentication agent" in out.message and "Nothing was changed" in out.message


def test_interpret_attest():
    unit = ["/usr/bin/pkexec", "/usr/libexec/tgos/tgos-dashboard-trigger", "attest"]
    assert act.interpret_attest(CommandResult(unit, 0), {"ok": True, "state": "met_on_virtual_tpm"}).message == \
        "Attestation completed: met_on_virtual_tpm."
    bad = act.interpret_attest(CommandResult(unit, 1, "", "Job failed"), {"ok": False, "error": "verifier unreachable: refused"})
    assert not bad.ok and "verifier unreachable" in bad.message
    doc = json.loads((FIX / "status-dash-fc45-default-attested.json").read_text())["last_attestation"]
    out = act.interpret_attest(CommandResult(["pkexec", "/usr/bin/tgos", "attest"], 1,
                                             json.dumps(dict(doc, agent_check="authenticated"))))
    assert out.ok and "not_met" in out.message
    # `tgos attest` without a pinned key exits 5: the result is not an attestation the dashboard may report
    unauth = act.interpret_attest(CommandResult(["pkexec", "/usr/bin/tgos", "attest"], 5,
                                                json.dumps(dict(doc, agent_check="unauthenticated"))))
    assert not unauth.ok and "NOT authenticated" in unauth.message
    assert not act.interpret_attest(CommandResult(["pkexec", "/usr/bin/tgos", "attest"], 1, json.dumps(doc))).ok
    err = act.interpret_attest(CommandResult(["pkexec", "/usr/bin/tgos", "attest"], 2, '{"error": "EK certificate required"}'))
    assert not err.ok and "EK certificate required" in err.message
