"""What a check or an attestation says when time goes by: one that began before a sleep and ends after the next one, one of an earlier start, one for another verifier (KI-414, D-373, D-374).
The real helper, agent, verifier and `tgos` run as processes against a software TPM (tests/softpc.py). Each test shows first that the same thing is good and current when nothing else happens."""
from __future__ import annotations

import fcntl
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import softpc
from test_dashboard_simple import MADE
from test_edge_attestation import VIRTUAL, attest, facts, maker, net, pc, pcs, state, verifier  # noqa: F401  (fixtures)
from tgos.dashboard import helper, model, simple, sources

needs_tpm = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"not installed: {', '.join(softpc.missing_programs())}")
HARMED = {"pid1_capbnd": "000001ffffffffff"}           # what the hardening took from PID 1 at the start is back: PM-2 fails
MODES = {"protected": "tgos-0.1.8-protected", "general": "tgos-0.1.8-general"}


def start(pc, folder, name, *argv):                     # noqa: F811
    """One of the PC's programs, on its own: it keeps the state in which the PC is now, whatever changes afterwards."""
    cmd = pc.command(*argv)
    at = cmd.index("run") + 1
    shutil.copy(cmd[at], folder / f"{name}.json")
    cmd[at] = str(folder / f"{name}.json")
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def finish(process, seconds=60) -> SimpleNamespace:
    out, err = process.communicate(timeout=seconds)
    return SimpleNamespace(returncode=process.returncode, stdout=out, stderr=err)


def until(there, seconds=30) -> None:
    end = time.monotonic() + seconds
    while not there():
        assert time.monotonic() < end, "the program did not get that far"
        time.sleep(0.01)


def somebody_waits_for(lock) -> bool:
    """The kernel's list of locks marks those with an arrow who wait for one."""
    return lock.exists() and any("->" in x and f":{lock.stat().st_ino} " in x for x in Path("/proc/locks").read_text().splitlines())


def eac(signed) -> dict:
    return signed["result"]["verdicts"]["eac_linux_v2_platform_requirements"]


@needs_tpm
@pytest.mark.parametrize("unit", ["status", "attest"])
def test_the_check_that_began_last_stays(pc, tmp_path, unit):      # noqa: F811
    """tgos-status.service and tgos-attest.service both write /run/tgos/status.json. The first check has read everything, and only the TPM's clock is still to come when the PC sleeps. The
    check after the sleep fails. Then the TPM answers the first one."""
    pc.config()                                         # no verifier: tgos-attest.service says so and only checks the PC again
    pc.helper(unit)
    assert pc.snapshot()["verdict"]["state"] == VIRTUAL
    clock, asked, go = pc.base / "tools" / "tpm2_readclock", tmp_path / "asked", tmp_path / "go"
    clock.write_text(clock.read_text().replace("\n", f"\nif mkdir {asked} 2>/dev/null; then while [ ! -e {go} ]; do sleep 0.02; done; fi\n", 1))
    before = start(pc, tmp_path, "before", "helper", unit)
    until(asked.exists)
    pc.runtime = facts(**HARMED)(pc.boot_id)
    after, lock = start(pc, tmp_path, "after", "helper", "status"), pc.run_dir / ".status.json.lock"
    until(lambda: after.poll() is not None or somebody_waits_for(lock))
    go.touch()
    finish(before)
    assert "local verdict not_met" in finish(after).stdout
    snap = pc.snapshot()
    assert (snap["verdict"]["state"], snap["verdict"]["failing"]) == ("not_met", ["PM-2"])
    assert lock.stat().st_mode & 0o777 == 0o600           # flock needs an open file: nobody else may hold root up


@needs_tpm
@pytest.mark.parametrize("held", ["the evidence", "the answer"])
def test_the_attestation_of_the_later_quote_stays(pc, verifier, net, tmp_path, held):  # noqa: F811
    """The PC sleeps while the evidence is on its way to the verifier, or the verifier's answer on its way back: for less than the 30 seconds that the evidence has, or the ten minutes of a result. After the
    sleep a second attestation says not_met. Then the first one succeeds. When the evidence was held up, the verifier judges the older quote last."""
    pc.config(net.url, verifier.key)
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL and eac(pc.latest())["state"] == VIRTUAL
    asked, go = threading.Event(), threading.Event()

    def hold(path, _body):
        if path.endswith("/evidence") and not asked.is_set():
            asked.set()
            go.wait(60)
    setattr(net, "before" if held == "the evidence" else "after", hold)
    argv = ("tgos", "attest", "--verifier", net.url, "--json", "--verifier-key", verifier.key, "--allow-insecure-http")
    before = start(pc, tmp_path, "before", *argv)
    until(asked.is_set)
    pc.runtime = facts(**HARMED)(pc.boot_id)
    second = finish(start(pc, tmp_path, "after", *argv))
    go.set()
    first = finish(before)
    assert state(first) == VIRTUAL and state(second) == "not_met", first.stderr + second.stderr       # who asked gets the own answer either way
    said = json.loads(pc.tgos("status", "--json").stdout)
    assert said["last_attestation_check"]["authenticated"] is True
    assert eac(said["last_attestation"])["state"] == "not_met"
    pc.runtime = facts()(pc.boot_id)                    # normal use afterwards
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL and eac(pc.latest())["state"] == VIRTUAL


@needs_tpm
def test_two_attestations_do_not_save_at_once(pc, verifier, tmp_path):  # noqa: F811
    """The other one has looked at the saved result and is about to write its own, of a later quote."""
    pc.config(verifier.url, verifier.key)
    assert state(attest(pc, verifier.url, verifier.key)) == VIRTUAL
    latest = pc.disk / "var/attestation/latest.json"
    lock, later = latest.with_name("latest.lock"), pc.latest() | {"quoted_at": pc.latest()["quoted_at"] + 3600}
    with lock.open() as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        this = start(pc, tmp_path, "this", "tgos", "attest", "--verifier", verifier.url, "--json", "--verifier-key", verifier.key, "--allow-insecure-http")
        until(lambda: this.poll() is not None or somebody_waits_for(lock))
        assert this.poll() is None
        latest.write_text(json.dumps(later))
    assert state(finish(this)) == VIRTUAL and pc.latest() == later


def test_a_check_from_before_a_sleep_is_old(tmp_path, monkeypatch):
    """However short the sleep was, and also when the check ended after it: systemd keeps a program over a sleep, and what that read before it is no word about now."""
    now = SimpleNamespace(time=1796300000.0, up=5000.0, asleep=0.0)
    monkeypatch.setattr(time, "time", lambda: now.time)
    monkeypatch.setattr(time, "clock_gettime", lambda clock: now.up + (now.asleep if clock == time.CLOCK_BOOTTIME else 0.0))
    monkeypatch.setattr(helper, "read_tpm_clock", lambda: (None, "no TPM in this test"))
    monkeypatch.setattr(helper, "HARDENING_RESULT", tmp_path / "none.json")
    monkeypatch.setattr("tgos.status.collectors.detect_virtualization", lambda: "none")   # the tests may themselves run in a VM
    for name in ("STATUS_SNAPSHOT", "ATTESTATION_LATEST", "ATTEST_RUN", "ATTESTATION_CONF"):
        monkeypatch.setattr(sources, name, tmp_path / name)
    monkeypatch.setattr(sources, "_not_root_only", lambda st: None)                       # the unit tests need not run as root

    def go_on(seconds, asleep=0):
        now.time, now.up, now.asleep = now.time + seconds + asleep, now.up + seconds, now.asleep + asleep

    def check(asleep=0):
        def tgos_status(argv):
            print(json.dumps(MADE["met"]))
            go_on(1, asleep)
            return 0
        monkeypatch.setattr("tgos.cli.main", tgos_status)
        assert helper.main(["--allow-unprivileged", "status", "--output", str(sources.STATUS_SNAPSHOT)]) == 0

    def screen():
        m = model.build_model(sources.gather(read_library=False))
        return m.source.stale_reason, m.verdict.status, simple.old_words(m)
    good, old = ("", "pass", ""), ("The PC has slept since this measurement began.", "warn", "The last security check is from before the PC slept.")
    check()
    assert screen() == good
    go_on(5)
    assert screen() == good
    go_on(1, asleep=60)
    assert screen() == old, "a check that was over before the sleep"
    check()
    assert screen() == good                             # the PC has slept once, and the check is of now
    check(asleep=60)
    assert screen() == old, "a check that the sleep cut in two"
    check()
    assert screen() == good


@needs_tpm
@pytest.mark.parametrize("first, then, snapshot", [("protected", "general", None), ("general", "protected", '{"checks": [')], ids=["none yet", "not readable"])
def test_the_attestation_of_the_start_before_is_not_current_before_the_first_check(pc, verifier, monkeypatch, first, then, snapshot):  # noqa: F811
    """A window that the desktop opens again at the login is there before the first check is done. The id of this start can be read by every program."""
    for name, path in (("STATUS_SNAPSHOT", pc.run_dir / "status.json"), ("ATTEST_RUN", pc.run_dir / "attest-last.json"), ("ATTESTATION_LATEST", pc.disk / "var/attestation/latest.json"),
                       ("ATTESTATION_CONF", pc.disk / "attestation.conf"), ("local_boot_id", lambda: pc.boot_id), ("_not_root_only", lambda st: None)):
        monkeypatch.setattr(sources, name, path)

    def attested() -> tuple[bool, bool]:
        m = model.build_model(sources.gather(read_library=False))
        return m.attestation.current, any(g.attested for g in m.games.items)
    pc.config(verifier.url, verifier.key)
    pc.power_on(MODES[first])
    assert pc.helper("attest").returncode in (0, 1) and attested() == (True, True)
    pc.power_on(MODES[then])
    (pc.run_dir / "status.json").unlink(missing_ok=True)
    if snapshot:
        (pc.run_dir / "status.json").write_text(snapshot)
    assert pc.latest()["boot_id"] != pc.boot_id and attested() == (False, False)
    assert pc.helper("attest").returncode in (0, 1) and attested() == (True, True)


def remote(pc, net, verifier) -> str:                  # noqa: F811
    """What the simple view says about the remote check."""
    m = model.build_model(model.Inputs(status=pc.snapshot(), status_source="helper", attestation=pc.latest(), local_boot_id=pc.boot_id, now=time.time() + pc.time_offset,
                                       config=model.AttestationConfig(present=True, verifier_url=net.url, verifier_public_key=verifier.key),
                                       attest_run=json.loads((pc.run_dir / "attest-last.json").read_text())))
    text, = [x.text for x in simple.build(m).notes if x.title == "The remote check of this PC"]
    return text


@needs_tpm
def test_a_try_that_worked_later_ends_the_words_about_the_failed_one(pc, verifier, net):                # noqa: F811
    """Only the root helper leaves a record of a try. `tgos attest` in a terminal, which is also what the button starts where the units are not installed, leaves the old one."""
    pc.config(net.url, verifier.key)
    net.before = lambda path, body: "cut"
    assert pc.helper("attest").returncode == 1
    assert "The last try did not work" in remote(pc, net, verifier) and "unreachable" in remote(pc, net, verifier)
    net.before = lambda path, body: None
    pc.time_offset = verifier.time_offset = 60
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL
    pc.helper("status")
    assert remote(pc, net, verifier).startswith("MET ON VIRTUAL TPM") and "The last try did not work" not in remote(pc, net, verifier)
    net.before = lambda path, body: "cut"
    for pc.time_offset in (120, -3600):                 # a try that fails after a good one is still told, also when the PC's clock was an hour ahead until then
        assert pc.helper("attest").returncode == 1 and "The last try did not work" in remote(pc, net, verifier)


@needs_tpm
def test_the_uptime_of_an_earlier_start_says_nothing_about_this_one(pc, verifier, net):                # noqa: F811
    """The start before ran for a week, and this one begins in 2020, because the clock's battery is empty: a try that fails is told, and one that works takes the older result's place."""
    pc.config(net.url, verifier.key)
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL
    old = pc.latest()
    (pc.disk / "var/attestation/latest.json").write_text(json.dumps({**old, "quoted_at": old["quoted_at"] + 7 * 86400}))
    pc.power_on()
    net.before, pc.time_offset = (lambda path, body: "cut"), -6 * 365 * 86400
    assert pc.helper("attest").returncode == 1 and "The last try did not work" in remote(pc, net, verifier)
    net.before, pc.time_offset = (lambda path, body: None), 0
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL and pc.latest()["boot_id"] == pc.boot_id


@needs_tpm
def test_a_result_for_another_verifier_does_not_hide_the_one_of_the_configured_verifier(pc, verifier, maker, tmp_path):  # noqa: F811
    """`tgos attest --verifier B --verifier-key KB` for a game that has a verifier of its own, minutes after the PC's own attestation."""
    pc.config(verifier.url, verifier.key)
    assert state(attest(pc, verifier.url, verifier.key)) == VIRTUAL

    def shown() -> tuple[bool, str]:
        said = json.loads(pc.tgos("status", "--json").stdout)
        return said["last_attestation_check"]["current"], said["last_attestation"]["verifier_public_key"]
    assert shown() == (True, verifier.key)
    other = softpc.SoftVerifier(tmp_path / "other", maker).start()
    try:
        done = attest(pc, other.url, other.key)
        assert state(done) == VIRTUAL and json.loads(done.stdout)["verifier_public_key"] == other.key     # who asked has the result
        assert shown() == (True, verifier.key) and "names another verifier" in done.stderr
        pc.config()                                     # a PC without a verifier of its own: the last result is saved, as before
        assert "saved" not in attest(pc, other.url, other.key).stderr and pc.latest()["verifier_public_key"] == other.key
    finally:
        other.kill()
