"""An ordinary user refreshes the status of the PC while an update is loaded for the next start (docs/security-invariants.md INV-18, docs/decisions.md D-073).

The real trigger, the real tgos-status.service with its whole sandbox and the real root helper run under a systemd of their own (private_systemd.py). Beside them lie the files that a
loaded update, GRUB and a planned restart leave, ostree's service that writes the update into the boot menu at the shutdown, and rpm-ostree's service, which nothing may start. pkexec is not in it: who may run
the trigger is asked in tests/test_audit2_dashboard.py. Nothing of ostree itself is real here: an update of a whole system needs a VM. It needs root and a cgroup2 mount: it is run by hand, see ../README.md."""
from __future__ import annotations

import hashlib
import json
import os
import signal

import pytest

import private_systemd as own

needs_systemd = pytest.mark.skipif(bool(own.missing()), reason=own.missing() or "-")
TRIGGER = ("/usr/libexec/tgos/tgos-dashboard-trigger", "status")
STATUS = "tgos-status.service"


@pytest.fixture
def pc(tmp_path):
    p = own.PrivatePC(tmp_path / "pc")
    try:
        yield p.start()
    finally:
        p.stop()


def update(pc) -> dict:
    """What decides the next start, as it is on this PC now. Read from the files and from systemd, never from what a program said."""
    files = {}
    for name in (own.STAGED, own.GRUBENV, own.SCHEDULED, "/etc/passwd", "/etc/group", "/etc/shadow"):
        st = pc.path(name).stat()
        files[name] = (hashlib.sha256(pc.path(name).read_bytes()).hexdigest(), st.st_ino, st.st_mtime_ns, st.st_mode, st.st_uid)
    finalize, daemon = pc.unit("ostree-finalize-staged.service"), pc.unit("rpm-ostreed.service")
    return {"files": files, "beside them": sorted(os.listdir(pc.path("/run/ostree"))) + sorted(os.listdir(pc.path("/boot/grub2"))),
            "written at the shutdown by": (finalize["ActiveState"], finalize["InvocationID"], (pc.base / "finalized").exists()),
            "rpm-ostree's service": (daemon["ActiveState"], daemon["InvocationID"])}


def snapshot(pc) -> tuple[int, bytes]:
    p = pc.path("/run/tgos/status.json")
    raw = p.read_bytes()
    assert {"checks", "verdict", "meta"} <= set(json.loads(raw)) and json.loads(raw)["meta"]["error"] == ""        # whole, and a real result
    return p.stat().st_ino, raw


@needs_systemd
def test_a_refresh_leaves_a_loaded_update_alone_also_when_it_is_cancelled_or_stopped(pc):
    """The player presses Refresh while an update waits for the restart. It is measured, and what starts next stays what it was: after an ordinary refresh, after one whose window was closed
    in the middle, after one that systemd stopped in the middle, and after a restart of the service."""
    loaded, first = update(pc), snapshot(pc)
    assert loaded["written at the shutdown by"][0] == "active" and loaded["rpm-ostree's service"] == ("inactive", "")
    files = sorted(os.listdir(pc.path("/run/tgos")))                              # what the check of the start leaves there

    done = pc.run(*TRIGGER)                                                       # the ordinary refresh
    second = snapshot(pc)
    assert done.returncode == 0 and second[0] != first[0], done.stderr
    assert update(pc) == loaded and pc.jobs() == ""

    (pc.base / "hold").touch()                                                    # cancelled: whoever asked for it is gone in the middle
    asked = pc.begin(*TRIGGER)
    pc.in_the_middle()
    assert snapshot(pc) == second and update(pc) == loaded                        # during the check: the old result, whole
    assert [j.split()[1] for j in pc.jobs().splitlines()] == [STATUS]             # and no other job of the system
    os.killpg(asked.pid, signal.SIGKILL)
    asked.wait()
    assert pc.unit(STATUS)["ActiveState"] == "activating"                         # the check is systemd's, and goes on
    (pc.base / "hold").unlink()
    assert pc.ended(STATUS)["Result"] == "success"
    third = snapshot(pc)
    assert third[0] != second[0] and update(pc) == loaded and pc.jobs() == ""

    (pc.base / "hold").touch()                                                    # stopped in the middle
    asked = pc.begin(*TRIGGER)
    pc.in_the_middle()
    assert pc.run("systemctl", "stop", STATUS).returncode == 0
    assert asked.wait(timeout=20) != 0                                            # it is not told as a success
    (pc.base / "hold").unlink()
    assert snapshot(pc) == third and sorted(os.listdir(pc.path("/run/tgos"))) == files       # no half-written file
    assert update(pc) == loaded and pc.jobs() == ""

    assert pc.run("systemctl", "restart", STATUS).returncode == 0                 # the service starts again
    fourth = snapshot(pc)
    assert fourth[0] != third[0] and update(pc) == loaded

    assert pc.run(*TRIGGER).returncode == 0 and snapshot(pc)[0] != fourth[0]      # and the ordinary refresh works as before
    assert update(pc) == loaded and pc.path("/run/tgos/status.json").stat().st_mode & 0o777 == 0o644

    pc.run("rpm-ostree", "status")                                                # this test would have seen it: rpm-ostree's service, and the end of the update's writer
    assert update(pc)["rpm-ostree's service"][0] == "active"
    pc.run("systemctl", "stop", "ostree-finalize-staged.service")
    assert update(pc)["written at the shutdown by"][::2] == ("inactive", True)


@needs_systemd
def test_even_a_check_that_went_wrong_could_not_write_grubs_memory(pc):
    """The sandbox of the unit itself. In place of the helper runs a program of root that tries to write what GRUB reads at the next start, the groups of the users, and the snapshot. Only the last is possible.
    (/run, where the loaded update lies, is another matter, and its repair is on its way.)"""
    loaded = update(pc)
    pc.instead(STATUS, f"for f in {own.GRUBENV} /boot/grub2/new /etc/group /etc/tgos-new /usr/new /var/new /run/tgos/snapshot; do (echo x >$f) 2>/dev/null && echo $f >>/run/tgos/written; done; true\n")
    assert pc.run(*TRIGGER).returncode == 0
    assert pc.path("/run/tgos/written").read_text().split() == ["/run/tgos/snapshot"]
    assert update(pc) == loaded
    pc.instead(STATUS, "")
    before = snapshot(pc)
    assert pc.run(*TRIGGER).returncode == 0 and snapshot(pc)[0] != before[0] and update(pc) == loaded


@needs_systemd
@pytest.mark.parametrize("order", [("start", "--job-mode=replace-irreversibly", "reboot.target"), ("isolate", "reboot.target")], ids=["systemctl reboot", "isolate"])
def test_a_refresh_never_calls_off_a_restart_that_has_begun(pc, order):
    """The administrator restarts into the update, and the player presses Refresh while the update is still being written into the boot menu. The restart goes on, and the refresh is refused.
    (`isolate` is the case where systemd itself would let a newer job win. D-073 chose the job mode `fail` for it, from systemd's documentation alone.)"""
    before = snapshot(pc)
    (pc.base / "hold-stop").touch()
    assert pc.run("systemctl", "--no-block", *order).returncode == 0
    jobs = {tuple(j.split()[1:3]) for j in pc.jobs().splitlines()}
    assert ("ostree-finalize-staged.service", "stop") in jobs and ("reboot.target", "start") in jobs
    refused = pc.run(*TRIGGER)
    assert {tuple(j.split()[1:3]) for j in pc.jobs().splitlines()} == jobs
    assert refused.returncode != 0 and snapshot(pc) == before and not (pc.base / "finalized").exists()
    (pc.base / "hold-stop").unlink()
    assert pc.proc.wait(timeout=30) is not None                                   # this PC went down
    assert (pc.base / "finalized").read_text() == "finalized\n"                    # after the update was written
