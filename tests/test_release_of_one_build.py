"""A release records for signing only a build that passed every stage itself, unit tests included (lab/release-all.sh, UNIT).

The scripts run whole in a lab of stand-ins (fake_release_lab.py). lab/release_judge.py's own cases are in test_release_judge.py."""
from __future__ import annotations

from pathlib import Path

from fake_release_lab import OLD, VER, FakeLab, digests

REPO = Path(__file__).resolve().parents[1]
FROM = ("--from", f"m6-protected-{OLD}")


def test_a_suite_that_passed_on_another_vm_with_another_build_does_not_count(tmp_path):
    """The security suite fails on build B, and then passes on a second VM, whose snapshot of the same version number still holds build A."""
    lab = FakeLab(REPO, tmp_path)
    assert lab.script("release-build.sh", build="A").returncode == 0
    snapshot = f"m6-protected-{VER}"
    lab.say("runs-tgos-second", f"tgos {(lab.root / 'world/storage-tgos').read_text()}")
    assert lab.script("vm-snapshot.sh", "tgos-second", "create", snapshot).returncode == 0
    assert lab.script("release-all.sh", *FROM, build="B", breaks="suite").returncode != 0
    assert lab.judged_stages()[1] == dict.fromkeys(("update", "fallback", "runtime", "leave", "nvidia", "nvidia-update"), True) | {"suite": False}

    assert lab.script("release-test.sh", VER, "--vm", "tgos-second", "--stages", "suite").returncode == 0
    assert (lab.root / "world/runs-tgos-second").read_text() != (lab.root / f"world/snap-tgos-dev-{snapshot}").read_text()
    lab.script("release-all.sh", "--start-at", "2", "--stages", "runtime")                       # step 2 is judged anew after every part of it
    assert not lab.judged_stages()[1]["suite"] and lab.recorded() == {}

    r = lab.script("release-all.sh", "--start-at", "2", "--stages", "suite")                       # the control: it passes on B's own VM
    assert r.returncode == 0 and lab.recorded() == digests("B"), r.stdout[-1500:] + r.stderr[-1500:]


def test_a_build_without_unit_tests_is_not_continued(tmp_path):
    """lab/release-build.sh --skip-tests is for trying a build out. Its record has no line about the unit tests."""
    lab = FakeLab(REPO, tmp_path)
    assert lab.script("release-build.sh", build="A").returncode == 0
    record = lab.m4 / "release.txt"
    whole = record.read_text()

    def continued() -> str:
        return lab.script("release-all.sh", "--start-at", "2", "--stages", "suite").stderr
    assert "unit tests" not in continued() and (lab.m5 / "summary.txt").exists()                   # the control: step 2 begins
    (lab.m5 / "summary.txt").unlink()
    for line in ("", "unit tests:  1 failed, 11333 passed in 1248.24s\n"):
        record.write_text("".join(line if ln.startswith("unit tests:") else ln for ln in whole.splitlines(True)))
        assert "step 1 did not run the unit tests, or they failed" in continued() and not (lab.m5 / "summary.txt").exists()
