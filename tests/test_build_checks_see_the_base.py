"""The build checks of image/build/ stop the build when the base brings something that nobody at TGOS has read. So "nothing found" must not also be the answer when a check finds nothing to read (E-734):
on a folder with TGOS's own files alone, polkit-, rollback- and udev-check.py wrote that everything of the base was read, and ended with 0. After a base that moves its folders they would have done the same.
sysctl-check.py is left out: what it says is about TGOS's own files alone."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CHECKS = ["dbus", "modules", "polkit", "rollback", "sockets", "udev"]


@pytest.fixture(scope="module")
def without_the_base(tmp_path_factory):
    root = tmp_path_factory.mktemp("image") / "root"
    shutil.copytree(REPO / "image/files", root, symlinks=True)
    return root


def run(which, root):
    r = subprocess.run([sys.executable, "-B", str(REPO / f"image/build/{which}-check.py"), "--root", str(root)], capture_output=True, text=True, timeout=120)
    assert "Traceback" not in r.stderr, r.stderr[-800:]
    return r


@pytest.mark.parametrize("which", CHECKS)
def test_a_tree_without_any_file_of_the_base_does_not_pass(without_the_base, which):
    r = run(which, without_the_base)
    assert r.returncode == 1 and r.stderr.strip(), f"{which}-check.py read nothing of the base and says: {r.stdout.strip()[:300]}"


@pytest.mark.parametrize("which, files", [
    ("polkit", ["usr/share/polkit-1/rules.d/50-default.rules", "usr/share/polkit-1/actions/org.freedesktop.policykit.policy"]),
    ("rollback", ["usr/share/ublue-os/just/40-nvidia.just"]),
    ("udev", ["usr/lib/udev/rules.d/99-systemd.rules"])])
def test_control_with_files_of_the_base_it_passes_and_without_any_one_of_them_it_does_not(without_the_base, tmp_path, which, files):
    root = tmp_path / "root"
    shutil.copytree(without_the_base, root, symlinks=True)
    for f in files:
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        (root / f).write_text("<policyconfig/>" if f.endswith(".policy") else "")
    r = run(which, root)
    assert r.returncode == 0 and not r.stderr, r.stderr
    for f in files:
        text = (root / f).read_text()
        (root / f).unlink()
        r = run(which, root)
        assert r.returncode == 1 and len(r.stderr.splitlines()) == 1 and "the base" in r.stderr, r.stderr
        (root / f).write_text(text)
