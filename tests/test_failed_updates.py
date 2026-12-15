"""A version that greenboot took back is not loaded again by the daily update (image/files/usr/libexec/tgos/tgos-failed-updates, E-087).

The program runs rpm-ostree and journalctl. Here a stand-in answers for them with deployments shaped like rpm-ostree 2026.3's JSON (the keys
in evidence/M4/0.1.7/helper.txt), and greenboot's lines are those of greenboot 0.16.4 to 0.16.7 (src/main.rs, health_check;
evidence/fixes/failed-updates/greenboot-source.txt).
"""
import importlib.machinery
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SCRIPT = FILES / "usr/libexec/tgos/tgos-failed-updates"
HOOK = FILES / "usr/lib/greenboot/green.d/50-tgos-failed-updates"
DROPINS = [FILES / f"usr/lib/systemd/system/{u}.service.d/20-tgos-failed-updates.conf" for u in ("uupd", "uupd-manual")]

GOOD, BAD, NEXT = "sha256:" + "a" * 64, "sha256:" + "b" * 64, "sha256:" + "c" * 64
REF = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable"
# greenboot's lines in the journal of the start after its way back (src/main.rs): after failed health checks (BootState::PreviousRollback),
# and after GRUB started another version than the loaded one (BootState::GrubFallback, also a choice in the boot menu). The ids are the
# deployment ids that greenboot compares.
BACK = ("INFO  greenboot            > FALLBACK BOOT DETECTED! Default bootc deployment has been rolled back.\n"
        "INFO  greenboot::handler   > System detected as bootc")
GRUB = ("WARN  greenboot            > GRUB kernel fallback detected: expected deployment default-" + "b" * 64 + ".0, booted default-"
        + "a" * 64 + ".0\nINFO  greenboot            > GRUB kernel fallback detected - new deployment failed to boot\n"
        "INFO  greenboot            > Rollback to previous deployment completed successfully")
NORMAL = "INFO  greenboot            > greenboot health-check passed."
JOURNAL_CMD = ["journalctl", "-q", "-b", "0", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager"]


def module():
    """The script as a module, without leaving bytecode next to it (image/files is installed as it is)."""
    sys.dont_write_bytecode, old = True, sys.dont_write_bytecode
    try:
        spec = importlib.util.spec_from_loader("failed_updates", importlib.machinery.SourceFileLoader("failed_updates", str(SCRIPT)))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.dont_write_bytecode = old


def dep(version, digest, booted=False, staged=False, checksum=None):
    keys = ["base-commit-meta", "base-local-replacements", "base-remote-replacements", "base-removals", "id", "initramfs-args",
            "initramfs-etc", "osname", "packages", "pinned", "regenerate-initramfs", "requested-base-local-replacements",
            "requested-base-removals", "requested-local-fileoverride-packages", "requested-local-packages", "requested-packages",
            "serial", "timestamp", "unlocked"]
    d = {k: [] for k in keys} | {"pinned": False, "unlocked": "none", "osname": "default", "serial": 0, "timestamp": 1765000000}
    return d | {"version": version, "container-image-reference": REF, "container-image-reference-digest": digest,
                "booted": booted, "staged": staged, "checksum": checksum or digest[7:]}


class PC:
    """rpm-ostree and journalctl of one PC, as far as the program asks them."""

    def __init__(self, deps, journal=NORMAL):
        self.deps, self.journal, self.calls = deps, journal, []
        self.state, self.working, self.service = "running", None, True   # systemctl is-system-running; an update still loading

    def run(self, cmd, timeout=120):
        self.calls.append(cmd)
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            if not self.service:                            # cannot be started while the PC shuts down
                raise subprocess.CalledProcessError(1, cmd, "", "error: Activation of org.projectatomic.rpmostree1 timed out")
            if self.working and self.working.get("stops_after") == self.working["steps"]:
                self.service = False                        # the service goes away in the middle of the wait
            if self.working:                                # rpm-ostree's service goes on without the updater; it ends a step later
                self.working["steps"] -= 1
                if self.working["steps"] < 0:
                    self.update(*self.working["update"])
                    self.working = None
            return json.dumps({"deployments": self.deps, "transaction": ["Upgrade", ":1.42", "/org/projectatomic/rpmostree1/default"]
                               if self.working else None})
        if cmd[:3] == ["rpm-ostree", "cleanup", "--pending"]:
            self.deps = [d for d in self.deps if d.get("staged") is not True]
            return ""
        if cmd[:3] == ["ostree", "admin", "set-default"] and len(cmd) == 4:
            # ostree's index counts a loaded (staged) deployment too, and it is written anew at shutdown: the program never moves entries then.
            assert not any(d.get("staged") for d in self.deps), "set-default with a loaded update"
            i = int(cmd[3])
            self.deps = [self.deps[i]] + self.deps[:i] + self.deps[i + 1:]
            return ""
        if cmd == JOURNAL_CMD:
            return self.journal
        raise AssertionError(f"unexpected command {cmd}")

    def ask(self, cmd, timeout=10):
        assert cmd == ["systemctl", "is-system-running"] and timeout
        self.calls.append(cmd)
        return self.state + "\n"

    def update(self, digest, version):
        """What the daily update does: it loads the newest image of the address for the next start, unless that already starts."""
        if digest not in {d["container-image-reference-digest"] for d in self.deps if d["booted"] or d.get("staged")}:
            self.deps = [dep(version, digest, staged=True)] + [d for d in self.deps if not d.get("staged")]

    def next_start(self):
        return self.deps[0]["container-image-reference-digest"]


@pytest.fixture
def fu(tmp_path, monkeypatch):
    m = module()
    monkeypatch.setattr(m, "STATE", tmp_path / "var/lib/tgos/failed-updates.json")
    monkeypatch.setattr(m, "BEFORE", tmp_path / "run/tgos")
    m.logged = []
    monkeypatch.setattr(m, "log", lambda prio, msg: m.logged.append((prio, msg)))
    clock = {"now": 1000.0}                                 # the waits at shutdown take no real time
    monkeypatch.setattr(m, "time", type("T", (), {"monotonic": staticmethod(lambda: clock["now"]),
                                                  "sleep": staticmethod(lambda s: clock.__setitem__("now", clock["now"] + s)),
                                                  "time": staticmethod(time.time), "strftime": staticmethod(time.strftime),
                                                  "gmtime": staticmethod(time.gmtime)}))
    m.clock = clock
    return m


def on(fu, pc):
    fu.run, fu.ask = pc.run, pc.ask
    return pc


def listed(fu):
    return [e["digest"] for e in fu.load()]


# --- recording what greenboot took back ---------------------------------------------------------------------------------------------------------------------------------------
def test_a_version_that_greenboot_took_back_is_listed(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    assert fu.main(["x", "record"]) == 0
    assert listed(fu) == [BAD]
    e = fu.load()[0]
    assert e["version"] == "0.1.9" and e["came_back_to"] == "0.1.8" and "FALLBACK BOOT DETECTED" in e["greenboot"]
    assert any(p == 4 and "failed its start-up health check" in msg and "sudo bootc upgrade" in msg for p, msg in fu.logged)
    assert stat.S_IMODE(fu.STATE.stat().st_mode) == 0o644


def test_a_version_grub_did_not_start_is_not_listed(fu):
    """greenboot cannot tell a version GRUB could not start from a choice in the boot menu, and makes both permanent. Neither is noted:
    a person who picked the older version in the menu has not seen the new one fail."""
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=GRUB))
    assert fu.main(["x", "record"]) == 0
    assert listed(fu) == [] and not fu.STATE.exists()
    assert any(p == 6 and "not noted" in msg for p, msg in fu.logged)


def test_an_update_loaded_already_is_not_taken_for_the_failed_version(fu):
    on(fu, PC([dep("0.1.10", NEXT, staged=True), dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_a_normal_start_lists_nothing(fu):
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))
    fu.main(["x", "record"])
    assert listed(fu) == [] and not fu.STATE.exists()


def test_only_this_starts_journal_is_read(fu):
    """greenboot's line from an earlier start must not count again: the program asks for this start (-b 0) and greenboot's unit only,
    and the stand-in answers that exact question and no other."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert [c for c in pc.calls if c[0] == "journalctl"] == [JOURNAL_CMD]


def test_greenboots_line_without_the_deployment_type_counts_too(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal="FALLBACK BOOT DETECTED! Cannot determine the deployment type."))
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_nothing_is_noted_when_the_running_version_does_not_start_next(fu):
    """greenboot's way back makes the running version the next start. If something else starts next, the second choice may well be the
    running version itself, which must never be listed."""
    on(fu, PC([dep("0.1.9", BAD), dep("0.1.8", GOOD, booted=True)], journal=BACK))
    fu.main(["x", "record"])
    assert listed(fu) == []
    assert any(p == 4 and "nothing noted" in msg for p, msg in fu.logged)


def test_the_same_image_with_other_kernel_parameters_is_not_listed(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.8", GOOD, checksum="other")], journal=BACK))
    fu.main(["x", "record"])
    assert listed(fu) == []
    assert any("nothing noted" in msg for _, msg in fu.logged)


def test_a_listed_version_that_starts_healthy_comes_off_the_list(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))        # tried again by hand, and it worked
    fu.main(["x", "record"])
    assert listed(fu) == []
    assert any("started healthy now" in msg for _, msg in fu.logged)


def test_a_version_is_listed_once(fu):
    for _ in range(3):
        on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
        fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_the_list_keeps_the_newest_entries(fu):
    digests = [f"sha256:{i:064x}" for i in range(fu.KEEP + 5)]
    for d in digests:
        on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("x", d)], journal=BACK))
        fu.main(["x", "record"])
    assert listed(fu) == digests[-fu.KEEP:]


# --- the daily update ----------------------------------------------------------------------------------------------------------------------------------------------------------
def daily_update(fu, pc, digest, version, unit="uupd"):
    assert fu.main(["x", "before", unit]) == 0
    pc.update(digest, version)
    return fu.main(["x", "after", unit])


def test_the_daily_update_does_not_load_a_listed_version_again(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    for _day in range(3):                                   # every day the registry still offers the bad version
        assert daily_update(fu, pc, BAD, "0.1.9") == 0
        assert pc.next_start() == GOOD and not any(d.get("staged") for d in pc.deps)
    assert ["rpm-ostree", "cleanup", "--pending"] in pc.calls
    assert any("was removed again" in msg for _, msg in fu.logged)


def test_without_the_list_the_bad_version_starts_next_again(fu):
    """What the PC did before (and does without this program): the update loads the version that greenboot took back."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD


def test_the_next_published_version_is_loaded_as_usual(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    daily_update(fu, pc, NEXT, "0.1.10")
    assert pc.next_start() == NEXT


def test_a_listed_version_loaded_by_hand_before_the_update_stays(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    pc.update(BAD, "0.1.9")                                 # sudo bootc upgrade, to try it once more
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls


def test_a_retry_of_the_update_after_an_error_still_removes_it(fu):
    """uupd.service restarts after a failure; ExecStopPost= runs after every attempt, so the second "before" sees nothing loaded."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    daily_update(fu, pc, BAD, "0.1.9")
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == GOOD


# --- a shutdown while the update runs (D-036, corrected 2026-12-15) ---------------------------------------------------------------------
def shutdown_during_update(fu, pc, digest, version, steps):
    """The daily update has asked rpm-ostree for the version; the PC starts to shut down, which stops uupd and its client. rpm-ostree's
    service goes on and loads the version `steps` questions later; "after" runs in uupd's stop."""
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.state, pc.working = "stopping", {"steps": steps, "update": (digest, version)}
    return fu.main(["x", "after", "uupd"])


def test_a_shutdown_during_the_update_waits_for_rpm_ostree_and_removes_the_listed_version(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert shutdown_during_update(fu, pc, BAD, "0.1.9", steps=5) == 0
    assert pc.working is None and pc.next_start() == GOOD and ["rpm-ostree", "cleanup", "--pending"] in pc.calls
    assert 0 < fu.clock["now"] - 1000 <= fu.SETTLE


def test_without_the_wait_the_listed_version_would_start_once_more(fu):
    """What "after" did before: it asked once, while rpm-ostree was still loading, found nothing and ended."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    fu.stopping = lambda: False                             # as if the program did not know about the shutdown
    shutdown_during_update(fu, pc, BAD, "0.1.9", steps=5)
    while pc.working:                                       # rpm-ostree finishes after "after"; ostree then writes it into the boot menu
        pc.run(["rpm-ostree", "status", "--json"])
    assert pc.next_start() == BAD


def test_without_a_shutdown_it_does_not_wait_for_another_command(fu):
    """Not at a shutdown: uupd waited for its own update itself, and a command that is still at work is someone else's."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.working = {"steps": 5, "update": (NEXT, "0.1.10")}
    assert fu.main(["x", "after", "uupd"]) == 0
    assert fu.clock["now"] == 1000 and pc.working is not None


def test_at_a_shutdown_the_wait_has_an_end(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert shutdown_during_update(fu, pc, BAD, "0.1.9", steps=10 ** 4) == 0
    assert fu.SETTLE <= fu.clock["now"] - 1000 <= fu.SETTLE + 5
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls
    assert any(prio == 4 and "still works" in msg for prio, msg in fu.logged)


def test_at_a_shutdown_without_rpm_ostrees_service_it_says_what_may_happen(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, "0.1.9")                                 # bootc loaded it in uupd's own process, then the shutdown stopped it
    pc.state, pc.service = "stopping", False
    assert fu.main(["x", "after", "uupd"]) == 0
    assert any(prio == 4 and "starts once more, and greenboot takes it back again" in msg for prio, msg in fu.logged)


def test_if_rpm_ostrees_service_goes_away_during_the_wait_it_says_what_may_happen(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.state, pc.working = "stopping", {"steps": 5, "update": (BAD, "0.1.9"), "stops_after": 3}
    assert fu.main(["x", "after", "uupd"]) == 0
    assert any(prio == 4 and "starts once more, and greenboot takes it back again" in msg for prio, msg in fu.logged)
    assert not any(prio == 3 for prio, _ in fu.logged)


def test_without_rpm_ostrees_service_and_no_shutdown_it_is_an_error_as_before(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.service = False
    assert fu.main(["x", "after", "uupd"]) == 1
    assert any(prio == 3 and "CalledProcessError" in msg for prio, msg in fu.logged)


def test_an_unreadable_list_skips_nothing(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.STATE.parent.mkdir(parents=True)
    fu.STATE.write_text("{not json")
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD
    assert any(p == 4 and "cannot be read" in msg for p, msg in fu.logged)


def test_a_removal_that_does_not_work_is_reported(fu, monkeypatch):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    real = pc.run
    monkeypatch.setattr(pc, "run", lambda cmd, timeout=120: "" if cmd[1:2] == ["cleanup"] else real(cmd, timeout))
    fu.run = pc.run
    assert daily_update(fu, pc, BAD, "0.1.9") == 1
    assert any(p == 3 and "could not be removed" in msg for p, msg in fu.logged)


def test_errors_never_stop_a_start_or_an_update(fu):
    def broken(cmd, timeout=120):
        raise subprocess.CalledProcessError(1, cmd)
    fu.run = broken
    for step in (["record"], ["before", "uupd"], ["after", "uupd"]):
        fu.STATE.parent.mkdir(parents=True, exist_ok=True)
        fu.STATE.write_text(json.dumps({"format": fu.FORMAT, "entries": [{"digest": BAD}]}))
        assert fu.main(["x", *step]) == 1
    assert all(p == 3 for p, _ in fu.logged) and len(fu.logged) == 3


@pytest.mark.parametrize("argv", [[], ["bogus"], ["before"], ["after"], ["record", "uupd"], ["before", "../../etc/x"], ["after", "a b"],
                                  ["before", ""], ["before", "u" * 65], ["before", "uupd", "more"], ["back", "now"], ["back-now"],
                                  ["back-now", BAD], ["back-now", "sha256:xyz", "a" * 64], ["back-now", BAD, "a" * 63], ["back-now", BAD, "a" * 64, "more"]])
def test_a_wrong_call_changes_nothing(fu, argv):
    fu.run = lambda cmd, timeout=120: pytest.fail(f"ran {cmd}")
    assert fu.main(["x", *argv]) == 2
    assert not fu.BEFORE.exists() and not fu.STATE.exists()


def test_both_updaters_at_once_keep_their_own_note(fu):
    """The daily update (uupd) and one started in the updater app (uupd-manual) can run at the same time. If they shared one note, the
    second "before" would note the version the first one just loaded, and both would keep it."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, "0.1.9")                                 # the daily update loads it ...
    assert fu.main(["x", "before", "uupd-manual"]) == 0     # ... while the updater app starts another run
    assert fu.main(["x", "after", "uupd-manual"]) == 0      # that run found it loaded already: not its doing
    assert fu.main(["x", "after", "uupd"]) == 0
    assert pc.next_start() == GOOD
    assert sorted(f.name for f in fu.BEFORE.iterdir()) == ["loaded-before-uupd", "loaded-before-uupd-manual"]


def test_the_priority_prefix_is_written_only_into_the_journal_itself(capfd, monkeypatch):
    """Under systemd stdout is the journal (JOURNAL_STREAM names it), and "<4>" sets the priority. Under greenboot, which logs what green.d
    prints once more, it would only stand in the text."""
    m = module()
    st = os.fstat(sys.stdout.fileno())
    monkeypatch.setenv("JOURNAL_STREAM", f"{st.st_dev}:{st.st_ino}")
    m.log(4, "a")
    monkeypatch.setenv("JOURNAL_STREAM", f"{st.st_dev}:{st.st_ino + 1}")
    m.log(4, "b")
    monkeypatch.delenv("JOURNAL_STREAM")
    m.log(4, "c")
    assert capfd.readouterr().out == "<4>a\nb\nc\n"


# --- how the image wires it in -------------------------------------------------------------------------------------------------------------------------------------------------
def test_greenboot_runs_the_hook_and_the_hook_never_fails_the_health_check():
    text = HOOK.read_text()
    assert HOOK.stat().st_mode & 0o111 and text.startswith("#!/usr/bin/bash\n") and not HOOK.name.endswith(".sh")
    assert re.search(r"^/usr/libexec/tgos/tgos-failed-updates record \|\| true$", text, re.M)
    assert SCRIPT.stat().st_mode & 0o111 and SCRIPT.read_text().startswith("#!/usr/bin/python3 -I\n")
    subprocess.run(["bash", "-n", str(HOOK)], check=True)


@pytest.mark.parametrize("dropin", DROPINS, ids=lambda p: p.parent.name)
def test_both_updaters_run_it_before_and_after_and_it_never_fails_them(dropin):
    """ "-" never fails the update; %N gives each updater its own note; After= lets greenboot note a failed version before an update that
    starts right after the start; ExecStopPost= has TimeoutStopSec= to run in, which Bazzite sets to 15 s for every unit."""
    lines = [ln for ln in dropin.read_text().splitlines() if ln and not ln.startswith("#")]
    assert lines == ["[Unit]", "After=greenboot-healthcheck.service", "After=rpm-ostreed.service", "[Service]",
                     "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates before %N",
                     "ExecStopPost=-/usr/libexec/tgos/tgos-failed-updates after %N", "TimeoutStopSec=180"]


def test_the_build_checks_the_script_and_the_greenboot_it_was_read_for():
    build = (REPO / "image/build/build.sh").read_text()
    assert "/usr/libexec/tgos/tgos-failed-updates /usr/bin/tgos; do" in build
    assert "bash -n /usr/lib/greenboot/green.d/50-tgos-failed-updates" in build
    m = re.search(r'gb=\$\(rpm -q --qf \'%\{VERSION\}\' greenboot\)\n\[\[ " ([0-9. ]+) " == \*" \$gb "\* \]\] \|\| \{ echo .* >&2; exit 1; \}', build)
    assert m and m.group(1).split() == ["0.16.4", "0.16.5", "0.16.6", "0.16.7"]



def test_every_file_kept_executable_is_installed_executable():
    """Final review B-1: step 3 of build.sh gave 0755 only below usr/bin and usr/libexec, so the greenboot hook, executable in git,
    was installed 0644 and greenboot never ran it. The mode each file gets comes from build.sh's own case statement, run by bash. A file
    is executable in the checkout exactly when git keeps it as 100755."""
    import subprocess
    build = (REPO / "image/build/build.sh").read_text()
    case = re.search(r'\n  case "\$f" in\n.*?\n  esac\n', build, re.S).group(0)
    # The checkout's own modes, not git: CI runs the tests as root in a container, where git refuses the runner's checkout (dubious ownership).
    root = REPO / "image/files"
    executable = sorted("./" + p.relative_to(root).as_posix() for p in root.rglob("*")
                        if not p.is_symlink() and p.is_file() and p.lstat().st_mode & 0o100)
    assert "./usr/lib/greenboot/green.d/50-tgos-failed-updates" in executable
    script = "for f in \"$@\"; do" + case + '  echo "$mode $f"; done'
    out = subprocess.run(["bash", "-c", script, "-", *executable], capture_output=True, text=True, check=True).stdout.split("\n")
    assert [ln for ln in out if ln and not ln.startswith("0755 ")] == []
    assert '[[ -x /usr/lib/greenboot/green.d/50-tgos-failed-updates ]]' in build

def test_the_words_it_looks_for_are_greenboots():
    """The words of greenboot 0.16.4 to 0.16.7 (evidence/fixes/failed-updates/greenboot-source.txt), and the journal it reads."""
    m = module()
    assert m.CAME_BACK == "FALLBACK BOOT DETECTED!" and m.GRUB_CHOSE == "GRUB kernel fallback detected"
    assert m.CAME_BACK in BACK and m.CAME_BACK not in GRUB and m.GRUB_CHOSE in GRUB and m.GRUB_CHOSE not in BACK
    assert m.JOURNAL == JOURNAL_CMD
    facts = (REPO / "evidence/fixes/failed-updates/greenboot-source.txt").read_text()
    assert facts.rstrip().endswith("all hold") and all(f"v0.16.{i} " in facts for i in (4, 5, 6, 7))


def test_the_build_check_sees_its_one_way_back_and_knows_it():
    """image/build/rollback-check.py stops the build at a command that takes a PC back or over to another image. The drop-ins only remove a
    loaded update. The program itself, since `back` (E-170, D-085), moves an older version that is in the boot menu already to the top,
    with ostree admin set-default: the check must see that (the words are in the file as one command) and let it pass only because it
    is listed as TGOS's own, and the program must do nothing else of that kind (no rollback, rebase, deploy or switch)."""
    rc = importlib.util.spec_from_loader("rollback_check", importlib.machinery.SourceFileLoader("rollback_check", str(REPO / "image/build/rollback-check.py")))
    m = importlib.util.module_from_spec(rc)
    rc.loader.exec_module(m)
    for f in DROPINS:
        assert not m.COMMAND.search(f.read_text()), f
    text = m.joined(SCRIPT.read_text())
    assert {" ".join(x.group(1).split()) for x in m.COMMAND.finditer(text)} == {"ostree admin set-default"}
    assert ("usr/libexec/tgos/tgos-failed-updates", "") in m.KNOWN
    assert not re.search(r"""["'](?:rollback|rebase|deploy|switch)["']""", SCRIPT.read_text())


# --- going back by choice: ujust tgos-updates back (E-170, D-085) ------------------------------------------------------------------------------------------------------------------
OLD, NEW = 1765000000, 1766000000                          # commit times: the previous version and the one that causes trouble


def at(d, ts):
    d["timestamp"] = ts
    return d


def ask(fu, monkeypatch, answer, root=True):
    """Answer the question; as root, `back` runs back-now itself, otherwise it would start pkexec."""
    monkeypatch.setattr("builtins.input", lambda: answer)
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0 if root else 1000)


def restart(pc):
    """A restart: the first entry starts (a loaded update becomes an ordinary one)."""
    deps = [dict(d, staged=False, booted=False) for d in pc.deps]
    deps[0]["booted"] = True
    pc.deps = deps


def test_back_in_the_version_that_causes_trouble_starts_the_previous_one_and_updates_skip_only_that_one(fu, monkeypatch, capsys):
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    out = capsys.readouterr().out
    assert "You run version 0.1.9" in out and "back makes 0.1.8 start from the next restart on" in out and "Go back to 0.1.8? [y/N]" in out
    assert "Restart the computer now" in out and "Your files and settings are not touched" in out
    assert pc.next_start() == GOOD and ["ostree", "admin", "set-default", "1"] in pc.calls
    e = fu.load()[0]
    assert listed(fu) == [BAD] and e["by"] == "user" and e["version"] == "0.1.9" and e["came_back_to"] == "0.1.8"
    restart(pc)
    fu.main(["x", "record"])                                # the healthy start of 0.1.8 does not end the skip
    assert listed(fu) == [BAD]
    for _day in range(2):                                   # the registry still offers 0.1.9
        daily_update(fu, pc, BAD, "0.1.9")
        assert pc.next_start() == GOOD and not any(d.get("staged") for d in pc.deps)
    assert any("left with `ujust tgos-updates back`" in msg and "removed again" in msg for _, msg in fu.logged)
    daily_update(fu, pc, NEXT, "0.1.10")                    # and the next version comes as usual
    assert pc.next_start() == NEXT


def test_without_back_the_daily_update_loads_the_version_again(fu):
    """What a person who only chose the older entry in the boot menu got before (and gets without `back`): greenboot notes nothing, and
    the daily update loads the newer version for the next start again."""
    pc = on(fu, PC([at(dep("0.1.9", BAD), NEW), at(dep("0.1.8", GOOD, booted=True), OLD)], journal=GRUB))
    fu.main(["x", "record"])
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD and listed(fu) == []


def test_back_in_the_older_version_started_from_the_boot_menu_keeps_it_without_a_restart(fu, monkeypatch, capsys):
    pc = on(fu, PC([at(dep("0.1.9", BAD), NEW), at(dep("0.1.8", GOOD, booted=True), OLD)]))
    ask(fu, monkeypatch, "yes")
    assert fu.main(["x", "back"]) == 0
    out = capsys.readouterr().out
    assert "started from the boot menu. The next start would run 0.1.9" in out and "no restart is needed" in out and "Restart the computer" not in out
    assert pc.next_start() == GOOD and listed(fu) == [BAD]
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == GOOD


def test_a_loaded_copy_of_the_version_left_is_removed_first(fu, monkeypatch, capsys):
    """The daily update ran in the older version and loaded the newer one again (rpm-ostree makes a new deployment of it)."""
    pc = on(fu, PC([at(dep("0.1.9", BAD, staged=True, checksum="c" * 64), NEW), at(dep("0.1.9", BAD), NEW), at(dep("0.1.8", GOOD, booted=True), OLD)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert "A copy of 0.1.9 that is loaded for the next start is removed" in capsys.readouterr().out
    calls = [c for c in pc.calls if c[0] != "rpm-ostree" or c[1] != "status"]
    assert calls == [["rpm-ostree", "cleanup", "--pending"], ["ostree", "admin", "set-default", "1"]]
    assert pc.next_start() == GOOD and not any(d.get("staged") for d in pc.deps) and listed(fu) == [BAD]


@pytest.mark.parametrize("deps, says", [
    ([at(dep("0.1.9", BAD, booted=True), NEW)], "no other version in the boot menu"),
    ([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.9", BAD, checksum="d" * 64), OLD)], "no other version in the boot menu"),
    ([at(dep("0.1.9", BAD, checksum="d" * 64), NEW), at(dep("0.1.9", BAD, booted=True), OLD)], "same version, 0.1.9 (ghcr.io/mattgrass2001-bit/tgos:stable, sha256:bbbb"),
    ([at(dep("0.1.10", NEXT, staged=True), NEW + 1), at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)], "An update is loaded for the next start: 0.1.10"),
    ([at(dep("0.1.9", BAD), NEW), at(dep("0.1.8", GOOD, booted=True), NEW)], "cannot be told"),
    ([at(dep("0.1.9", BAD), None), at(dep("0.1.8", GOOD, booted=True), OLD)], "cannot be told"),
    ([at(dep("0.1.9", "", booted=True), NEW), at(dep("0.1.8", GOOD), OLD)], "not a container image with a digest"),
    ([at(dep("0.1.9", BAD), NEW), at(dep("0.1.8", GOOD), OLD)], "no running version"),
])
def test_back_changes_nothing_where_it_cannot_tell_what_to_do(fu, monkeypatch, capsys, deps, says):
    pc = on(fu, PC(deps))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1
    out = capsys.readouterr().out
    assert says in out and "Nothing changed" in out, out
    assert [c for c in pc.calls if c[:3] != ["rpm-ostree", "status", "--json"]] == [] and not fu.STATE.exists()


@pytest.mark.parametrize("answer", ["", "n", "no", "\x04"])
def test_back_asks_first_and_a_no_changes_nothing(fu, monkeypatch, capsys, answer):
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))
    ask(fu, monkeypatch, answer)
    assert fu.main(["x", "back"]) == 1
    assert capsys.readouterr().out.rstrip().endswith("Nothing changed.")
    assert pc.next_start() == BAD and not fu.STATE.exists() and all(c[0] == "rpm-ostree" and c[1] == "status" for c in pc.calls)


def test_a_closed_input_counts_as_no(fu, monkeypatch, capsys):
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)

    def closed():
        raise EOFError
    monkeypatch.setattr("builtins.input", closed)
    assert fu.main(["x", "back"]) == 1 and pc.next_start() == BAD and not fu.STATE.exists()


def test_back_as_a_person_runs_the_root_part_through_pkexec_with_both_versions(fu, monkeypatch, capsys):
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))
    ask(fu, monkeypatch, "y", root=False)
    seen = []

    def pkexec(cmd, env=None, check=False):
        seen.append((cmd, env.get("SHELL")))
        monkeypatch.setattr(fu.os, "geteuid", lambda: 0)   # what pkexec does after the password
        return subprocess.CompletedProcess(cmd, fu.main(cmd[1:]))
    monkeypatch.setattr(fu.subprocess, "run", pkexec)
    assert fu.main(["x", "back"]) == 0
    assert seen == [(["pkexec", "/usr/libexec/tgos/tgos-failed-updates", "back-now", BAD, "a" * 64], "/usr/bin/bash")]
    assert pc.next_start() == GOOD and listed(fu) == [BAD]


@pytest.mark.parametrize("rc", [126, 127])
def test_a_closed_password_window_is_said_plainly(fu, monkeypatch, capsys, rc):
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))
    ask(fu, monkeypatch, "y", root=False)
    monkeypatch.setattr(fu.subprocess, "run", lambda cmd, env=None, check=False: subprocess.CompletedProcess(cmd, rc))
    assert fu.main(["x", "back"]) == rc
    assert "Nothing changed: the password window was closed" in capsys.readouterr().out and pc.next_start() == BAD


def test_the_root_part_needs_root_and_the_same_versions_as_the_question(fu, monkeypatch, capsys):
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))
    monkeypatch.setattr(fu.os, "geteuid", lambda: 1000)
    assert fu.main(["x", "back-now", BAD, "a" * 64]) == 2 and pc.calls == []
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    for args in ([NEXT, "a" * 64], [BAD, "c" * 64], [GOOD, "b" * 64]):     # another version left, or another one to start
        assert fu.main(["x", "back-now", *args]) == 1
        assert "changed since the question" in capsys.readouterr().out
    assert pc.next_start() == BAD and not fu.STATE.exists()
    assert fu.main(["x", "back-now", BAD, "a" * 64]) == 0 and pc.next_start() == GOOD


def test_a_set_default_that_does_not_take_is_not_called_done(fu, monkeypatch, capsys):
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))
    real = pc.run
    fu.run = lambda cmd, timeout=120: "" if cmd[0] == "ostree" else real(cmd, timeout)
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1
    out = capsys.readouterr().out
    assert "could not be made the next start" in out and "Done" not in out and not fu.STATE.exists()


def test_the_entry_points_at_the_right_deployment_among_several(fu, monkeypatch):
    """The running version with other kernel parameters in between: the previous VERSION starts, not the same image again."""
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.9", BAD, checksum="d" * 64), NEW), at(dep("0.1.8", GOOD), OLD)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert ["ostree", "admin", "set-default", "2"] in pc.calls and pc.next_start() == GOOD


def test_back_again_before_the_restart_says_it_is_done(fu, monkeypatch, capsys):
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))
    ask(fu, monkeypatch, "y")
    fu.main(["x", "back"])
    capsys.readouterr()
    pc.calls.clear()
    ask(fu, monkeypatch, "")                                # no question is asked now
    assert fu.main(["x", "back"]) == 0
    assert "Already done: 0.1.8" in capsys.readouterr().out and all(c[1] == "status" for c in pc.calls)


def test_a_version_rolled_back_by_hand_is_noted_without_moving_anything(fu, monkeypatch, capsys):
    """`sudo bootc rollback` in the new version: the older one starts next already. back only adds the skip."""
    pc = on(fu, PC([at(dep("0.1.8", GOOD), OLD), at(dep("0.1.9", BAD, booted=True), NEW)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert "The next start runs 0.1.8" in capsys.readouterr().out
    assert listed(fu) == [BAD] and not any(c[0] == "ostree" for c in pc.calls) and pc.next_start() == GOOD


def test_a_version_left_by_choice_stays_skipped_when_started_once_from_the_boot_menu(fu, monkeypatch):
    pc = on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))
    ask(fu, monkeypatch, "y")
    fu.main(["x", "back"])
    on(fu, PC([at(dep("0.1.8", GOOD), OLD), at(dep("0.1.9", BAD, booted=True), NEW)]))    # chosen once in the boot menu
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]
    assert any(p == 6 and "started from the boot menu; updates still skip it" in msg for p, msg in fu.logged)
    on(fu, PC([at(dep("0.1.9", BAD, booted=True), NEW), at(dep("0.1.8", GOOD), OLD)]))    # loaded again by hand, and it starts as the next start
    fu.main(["x", "record"])
    assert listed(fu) == []


def test_a_version_greenboot_noted_becomes_the_persons_choice(fu, monkeypatch):
    pc = on(fu, PC([at(dep("0.1.8", GOOD, booted=True), OLD), at(dep("0.1.9", BAD), NEW)], journal=BACK))
    fu.main(["x", "record"])
    pc.deps = [at(dep("0.1.9", BAD), NEW), at(dep("0.1.8", GOOD, booted=True), OLD)]      # loaded again by hand, then the older one from the menu
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert [(e["digest"], e["by"]) for e in fu.load()] == [(BAD, "user")] and "FALLBACK" in fu.load()[0]["greenboot"]


def test_a_person_who_cannot_read_the_list_is_still_asked_and_sees_no_journal_words(fu, monkeypatch, capsys):
    """/var/lib/tgos is 0700 once `tgos attest` made it. The person's part then cannot tell that the version is listed already; root's part
    reads the list itself."""
    pc = on(fu, PC([at(dep("0.1.8", GOOD), OLD), at(dep("0.1.9", BAD, booted=True), NEW)]))
    fu.save([{"digest": BAD, "by": "user", "failed_at": "2026-12-15T10:00:00Z"}])
    real = fu.STATE.read_text
    as_person = {"on": True}

    class Locked(type(fu.STATE)):
        def read_text(self, *a, **k):
            if as_person["on"]:
                raise PermissionError(13, "Permission denied", str(self))
            return real(*a, **k)
    monkeypatch.setattr(fu, "STATE", Locked(fu.STATE))
    ask(fu, monkeypatch, "y", root=False)

    def pkexec(cmd, env=None, check=False):
        as_person["on"] = False
        monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
        return subprocess.CompletedProcess(cmd, fu.main(cmd[1:]))
    monkeypatch.setattr(fu.subprocess, "run", pkexec)
    assert fu.main(["x", "back"]) == 0
    out = capsys.readouterr().out
    assert "Go back to 0.1.8? [y/N]" in out and "cannot be read" not in out and fu.logged == []
    assert listed(fu) == [BAD] and pc.next_start() == GOOD
