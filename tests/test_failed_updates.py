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
                                  ["before", ""], ["before", "u" * 65], ["before", "uupd", "more"]])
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


def test_nothing_in_it_looks_like_a_rollback_to_the_build_check():
    """image/build/rollback-check.py stops the build at a command that takes a PC back or over to another image; this program removes
    only a loaded update."""
    rc = importlib.util.spec_from_loader("rollback_check", importlib.machinery.SourceFileLoader("rollback_check", str(REPO / "image/build/rollback-check.py")))
    m = importlib.util.module_from_spec(rc)
    rc.loader.exec_module(m)
    for f in [SCRIPT, *DROPINS]:
        assert not m.COMMAND.search(f.read_text()), f
