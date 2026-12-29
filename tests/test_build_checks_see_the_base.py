"""The build checks of image/build/ stop the build when the base brings something that nobody at TGOS has read. So "nothing found" must not also be the answer when a check finds nothing to read (E-734):
on a folder with TGOS's own files alone, polkit-, rollback- and udev-check.py wrote that everything of the base was read, sysctl-check.py that no file of the base comes after TGOS's, and all four ended with 0.
After a base that moves its folders they would have done the same."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
# each check, and what it says when nothing of the base is there: the reason counts, not only the number
CHECKS = {"dbus": "/usr/share/dbus-1/system.conf is missing", "kernel": "no kernel in /usr/lib/modules", "modules": "no kernel with a modules.dep", "polkit": "where does the base keep them now?", "rollback": "where does the base keep them now?",
          "sockets": "systemd-importd.socket is not there anymore", "sysctl": "where does the base keep them now?", "udev": "where does the base keep its udev rules now?"}


@pytest.fixture(scope="module")
def without_the_base(tmp_path_factory):
    root = tmp_path_factory.mktemp("image") / "root"
    shutil.copytree(REPO / "image/files", root, symlinks=True)
    for f in root.rglob("*"):
        if f.is_file() and not f.is_symlink():
            f.chmod(0o644)                                                      # as build.sh installs them, whatever the umask of this checkout was: polkit-check.py looks
    return root


def run(which, root):
    r = subprocess.run([sys.executable, "-B", str(REPO / f"image/build/{which}-check.py"), "--root", str(root)], capture_output=True, text=True, timeout=120)
    assert "Traceback" not in r.stderr, r.stderr[-800:]
    return r


@pytest.mark.parametrize("which", CHECKS)
def test_a_tree_without_any_file_of_the_base_does_not_pass(without_the_base, which):
    r = run(which, without_the_base)
    assert r.returncode == 1 and CHECKS[which] in r.stderr and not r.stdout, f"{which}-check.py read nothing of the base and says: {(r.stdout + r.stderr).strip()[:300]}"


@pytest.mark.parametrize("which, files", [
    ("polkit", ["usr/share/polkit-1/rules.d/50-default.rules", "usr/share/polkit-1/actions/org.freedesktop.policykit.policy"]),
    ("rollback", ["usr/share/ublue-os/just/40-nvidia.just"]),
    ("sysctl", ["usr/lib/sysctl.d/50-default.conf"]),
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
