"""A version that greenboot took back is not loaded again by the daily update (image/files/usr/libexec/tgos/tgos-failed-updates, E-081).

The program runs rpm-ostree and journalctl. Here a stand-in answers for them with deployments shaped like rpm-ostree 2026.3's JSON (the keys
in evidence/M4/0.1.7/helper.txt), and greenboot's lines are those of greenboot 0.16.4 to 0.16.7 (src/main.rs, generate_motd_message and
detect_grub_fallback).
"""
import importlib.machinery
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SCRIPT = FILES / "usr/libexec/tgos/tgos-failed-updates"
HOOK = FILES / "usr/lib/greenboot/green.d/50-tgos-failed-updates"
DROPINS = [FILES / f"usr/lib/systemd/system/{u}.service.d/20-tgos-failed-updates.conf" for u in ("uupd", "uupd-manual")]

GOOD, BAD, NEXT = "sha256:" + "a" * 64, "sha256:" + "b" * 64, "sha256:" + "c" * 64
REF = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable"
# greenboot's message of the day: handle_motd writes generate_motd_message(...) and a full stop
MOTD_BACK = "FALLBACK BOOT DETECTED! Default bootc deployment has been rolled back.\nGreenboot healthcheck is in progress."
MOTD_NORMAL = "Greenboot healthcheck is in progress."
MOTD_STALE = "FALLBACK BOOT DETECTED! Default bootc deployment has been rolled back.\nGreenboot healthcheck passed - status is GREEN."
JOURNAL_GRUB = "GRUB kernel fallback detected: expected deployment default-1, booted default-0"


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

    def __init__(self, deps, journal=""):
        self.deps, self.journal, self.calls = deps, journal, []

    def run(self, cmd, timeout=120):
        self.calls.append(cmd)
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            return json.dumps({"deployments": self.deps})
        if cmd[:3] == ["rpm-ostree", "cleanup", "--pending"]:
            self.deps = [d for d in self.deps if d.get("staged") is not True]
            return ""
        if cmd[0] == "journalctl":
            return self.journal
        raise AssertionError(f"unexpected command {cmd}")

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
    monkeypatch.setattr(m, "BEFORE", tmp_path / "run/tgos/loaded-before-update")
    monkeypatch.setattr(m, "MOTD", tmp_path / "etc/motd.d/boot-status")
    m.MOTD.parent.mkdir(parents=True)
    m.logged = []
    monkeypatch.setattr(m, "log", lambda prio, msg: m.logged.append((prio, msg)))
    return m


def on(fu, pc, motd=None):
    fu.run = pc.run
    if motd is not None:
        fu.MOTD.write_text(motd + ".")
    return pc


def listed(fu):
    return [e["digest"] for e in fu.load()]


# --- recording what greenboot took back ---------------------------------------------------------------------------------------------------------------------------------------
def test_a_version_that_greenboot_took_back_is_listed(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_BACK)
    assert fu.main(["x", "record"]) == 0
    assert listed(fu) == [BAD]
    e = fu.load()[0]
    assert e["version"] == "0.1.9" and e["came_back_to"] == "0.1.8" and "FALLBACK BOOT DETECTED" in e["greenboot"]
    assert any(p == 4 and "failed its start-up health check" in msg and "sudo bootc upgrade" in msg for p, msg in fu.logged)
    assert stat.S_IMODE(fu.STATE.stat().st_mode) == 0o644


def test_a_grub_fallback_whose_order_greenboot_could_not_change_lists_the_next_start(fu):
    on(fu, PC([dep("0.1.9", BAD), dep("0.1.8", GOOD, booted=True)], journal=JOURNAL_GRUB), MOTD_NORMAL)
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_an_update_loaded_already_is_not_taken_for_the_failed_version(fu):
    on(fu, PC([dep("0.1.10", NEXT, staged=True), dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_BACK)
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_a_normal_start_lists_nothing(fu):
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]), MOTD_NORMAL)
    fu.main(["x", "record"])
    assert listed(fu) == [] and not fu.STATE.exists()


def test_a_message_of_the_day_from_an_earlier_start_does_not_count(fu):
    """The file stays in /etc from start to start. At the end of a run greenboot writes "passed" or "failed" into it, so a file that does
    not say "in progress" was not written in this run."""
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.7", NEXT)]), MOTD_STALE)
    fu.main(["x", "record"])
    assert listed(fu) == []


def test_the_journal_alone_is_enough(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal="FALLBACK BOOT DETECTED! Default bootc deployment has been rolled back."))
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_the_same_image_with_other_kernel_parameters_is_not_listed(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.8", GOOD, checksum="other")]), MOTD_BACK)
    fu.main(["x", "record"])
    assert listed(fu) == []
    assert any("nothing noted" in msg for _, msg in fu.logged)


def test_a_listed_version_that_starts_healthy_comes_off_the_list(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_BACK)
    fu.main(["x", "record"])
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]), MOTD_NORMAL)        # tried again by hand, and it worked
    fu.main(["x", "record"])
    assert listed(fu) == []
    assert any("started healthy now" in msg for _, msg in fu.logged)


def test_a_version_is_listed_once(fu):
    for _ in range(3):
        on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_BACK)
        fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_the_list_keeps_the_newest_entries(fu):
    digests = [f"sha256:{i:064x}" for i in range(fu.KEEP + 5)]
    for d in digests:
        on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("x", d)]), MOTD_BACK)
        fu.main(["x", "record"])
    assert listed(fu) == digests[-fu.KEEP:]


# --- the daily update ----------------------------------------------------------------------------------------------------------------------------------------------------------
def daily_update(fu, pc, digest, version):
    fu.main(["x", "before"])
    pc.update(digest, version)
    return fu.main(["x", "after"])


def test_the_daily_update_does_not_load_a_listed_version_again(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_BACK)
    fu.main(["x", "record"])
    for _day in range(3):                                   # every day the registry still offers the bad version
        assert daily_update(fu, pc, BAD, "0.1.9") == 0
        assert pc.next_start() == GOOD and not any(d.get("staged") for d in pc.deps)
    assert ["rpm-ostree", "cleanup", "--pending"] in pc.calls
    assert any("was removed again" in msg for _, msg in fu.logged)


def test_without_the_list_the_bad_version_starts_next_again(fu):
    """What the PC did before (and does without this program): the update loads the version that greenboot took back."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_NORMAL)
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD


def test_the_next_published_version_is_loaded_as_usual(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_BACK)
    fu.main(["x", "record"])
    daily_update(fu, pc, NEXT, "0.1.10")
    assert pc.next_start() == NEXT


def test_a_listed_version_loaded_by_hand_before_the_update_stays(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_BACK)
    fu.main(["x", "record"])
    pc.update(BAD, "0.1.9")                                 # sudo bootc upgrade, to try it once more
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls


def test_a_retry_of_the_update_after_an_error_still_removes_it(fu):
    """uupd.service restarts after a failure; ExecStopPost= runs after every attempt, so the second "before" sees nothing loaded."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_BACK)
    fu.main(["x", "record"])
    daily_update(fu, pc, BAD, "0.1.9")
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == GOOD


def test_an_unreadable_list_skips_nothing(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.STATE.parent.mkdir(parents=True)
    fu.STATE.write_text("{not json")
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD
    assert any(p == 4 and "cannot be read" in msg for p, msg in fu.logged)


def test_a_removal_that_does_not_work_is_reported(fu, monkeypatch):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]), MOTD_BACK)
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
    for step in ("record", "before", "after"):
        fu.STATE.parent.mkdir(parents=True, exist_ok=True)
        fu.STATE.write_text(json.dumps({"format": fu.FORMAT, "entries": [{"digest": BAD}]}))
        assert fu.main(["x", step]) == 1
    assert fu.main(["x"]) == 2 and fu.main(["x", "bogus"]) == 2


# --- how the image wires it in -------------------------------------------------------------------------------------------------------------------------------------------------
def test_greenboot_runs_the_hook_and_the_hook_never_fails_the_health_check():
    text = HOOK.read_text()
    assert HOOK.stat().st_mode & 0o111 and text.startswith("#!/usr/bin/bash\n") and not HOOK.name.endswith(".sh")
    assert re.search(r"^/usr/libexec/tgos/tgos-failed-updates record \|\| true$", text, re.M)
    assert SCRIPT.stat().st_mode & 0o111 and SCRIPT.read_text().startswith("#!/usr/bin/python3 -I\n")
    subprocess.run(["bash", "-n", str(HOOK)], check=True)


@pytest.mark.parametrize("dropin", DROPINS, ids=lambda p: p.parent.name)
def test_both_updaters_run_it_before_and_after_and_it_never_fails_them(dropin):
    lines = [ln for ln in dropin.read_text().splitlines() if ln and not ln.startswith("#")]
    assert lines == ["[Service]", "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates before",
                     "ExecStopPost=-/usr/libexec/tgos/tgos-failed-updates after"]


def test_the_build_checks_the_script_and_the_greenboot_it_was_read_for():
    build = (REPO / "image/build/build.sh").read_text()
    assert "/usr/libexec/tgos/tgos-failed-updates /usr/bin/tgos; do" in build
    assert "bash -n /usr/lib/greenboot/green.d/50-tgos-failed-updates" in build
    m = re.search(r'gb=\$\(rpm -q --qf \'%\{VERSION\}\' greenboot\)\n\[\[ " ([0-9. ]+) " == \*" \$gb "\* \]\] \|\| \{ echo .* >&2; exit 1; \}', build)
    assert m and m.group(1).split() == ["0.16.4", "0.16.5", "0.16.6", "0.16.7"]


def test_the_words_it_looks_for_are_greenboots():
    m = module()
    assert m.CAME_BACK == ("FALLBACK BOOT DETECTED", "GRUB kernel fallback detected")
    assert m.IN_PROGRESS == "Greenboot healthcheck is in progress"
    assert all(any(w in s for s in (MOTD_BACK, JOURNAL_GRUB)) for w in m.CAME_BACK) and m.IN_PROGRESS in MOTD_BACK


def test_nothing_in_it_looks_like_a_rollback_to_the_build_check():
    """image/build/rollback-check.py stops the build at a command that takes a PC back or over to another image; this program removes
    only a loaded update."""
    rc = importlib.util.spec_from_loader("rollback_check", importlib.machinery.SourceFileLoader("rollback_check", str(REPO / "image/build/rollback-check.py")))
    m = importlib.util.module_from_spec(rc)
    rc.loader.exec_module(m)
    for f in [SCRIPT, *DROPINS]:
        assert not m.COMMAND.search(f.read_text()), f
