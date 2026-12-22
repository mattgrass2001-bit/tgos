"""D-231: which programs of the image run with more rights than the person who starts them.

Bazzite 45.20261221 brought two new setuid-root programs, and no check of the build saw them. One hands any USB device to the program that
asks (KI-83). image/build/root-programs.py takes the bit from both and stops the build at any other one that is not in its list. It ran on
the unpacked bases of 0.1.9 and 0.1.10 too (E-500).
"""
from __future__ import annotations

import errno
import importlib.util
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "image/build/root-programs.py"
BUILD = ROOT / "image/build/build.sh"

spec = importlib.util.spec_from_file_location("root_programs", PROGRAM)
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)


def program(root: Path, name: str, mode: int) -> Path:
    f = root / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("#!/bin/sh\n")
    f.chmod(mode)
    return f


@pytest.fixture
def image(tmp_path):
    """The programs that the desktop base of 0.1.10 has, with their modes (E-500, diff of both bases)."""
    for name, (bits, _, _, _) in rp.READ.items():
        program(tmp_path, name, bits | 0o755)
    for name in rp.TAKEN:
        program(tmp_path, name, 0o4755)
    program(tmp_path, "usr/bin/bash", 0o755)
    return tmp_path


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", "-B", str(PROGRAM), "--root", str(root)], capture_output=True, text=True)


def test_the_two_new_programs_lose_the_bit_and_the_rest_stays(image):
    assert set(rp.TAKEN) == {"usr/libexec/spice-gtk-x86_64/spice-client-glib-usb-acl-helper", "usr/bin/ksu"}
    done = run(image)
    assert done.returncode == 0, done.stderr
    for name in rp.TAKEN:
        assert (image / name).stat().st_mode & 0o7777 == 0o755 and f"/{name} no longer runs as root" in done.stdout
    assert (image / "usr/bin/sudo").stat().st_mode & 0o4000 and (image / "usr/bin/lockdev").stat().st_mode & 0o2000


def test_a_base_without_them_is_no_fault(image):
    for name in rp.TAKEN:
        (image / name).unlink()
    assert run(image).returncode == 0


@pytest.mark.parametrize("name, mode, said", [
    ("usr/libexec/new-helper", 0o4755, "setuid"),
    ("usr/libexec/new-helper", 0o2755, "setgid"),
    ("usr/libexec/new-helper", 0o4700, "setuid"),                    # only root may start it today: still to be read
    ("etc/new-helper", 0o4644, "setuid"),                            # not executable today
    ("opt/app/chrome-sandbox", 0o4755, "setuid"),
    ("usr/bin/lockdev", 0o4755, "setuid; the list says setgid"),     # another right than the one that was read
    ("usr/bin/sudo", 0o6111, "setuid and setgid; the list says setuid"),
])
def test_any_other_one_stops_the_build(image, name, mode, said):
    (image / name).unlink(missing_ok=True)
    program(image, name, mode)
    done = run(image)
    assert done.returncode == 1 and f"/{name} has {said}" in done.stderr and "D-231" in done.stderr


def test_links_and_folders_are_no_programs(image):
    (image / "usr/bin/again").symlink_to("sudo")
    (image / "usr/share/shared").mkdir(parents=True)
    (image / "usr/share/shared").chmod(0o2775)
    program(image, "proc/1/su", 0o4755)
    program(image, "var/tmp/su", 0o4755)
    assert run(image).returncode == 0


def test_a_link_in_place_of_a_taken_program_is_not_followed(image):
    helper = image / "usr/bin/ksu"
    helper.unlink()
    helper.symlink_to("sudo")
    assert run(image).returncode == 0 and (image / "usr/bin/sudo").stat().st_mode & 0o4000


CAP_SYS_NICE, CAP_PERFMON, CAP_SYS_ADMIN = 23, 38, 21


def raw(permitted: int, inheritable: int = 0, effective: bool = True, revision: int = 2) -> bytes:
    """security.capability as the kernel stores it (struct vfs_cap_data, include/uapi/linux/capability.h)."""
    words = [revision << 24 | effective, permitted & 0xffffffff, inheritable & 0xffffffff, permitted >> 32, inheritable >> 32]
    return struct.pack(f"<{len(words) + (revision == 3)}I", *words, *([0] if revision == 3 else []))


def test_capabilities_are_read_as_the_kernel_stores_them(monkeypatch, tmp_path):
    stored = {}

    def getxattr(path, name, *, follow_symlinks=True):
        assert name == "security.capability" and not follow_symlinks
        if Path(path).name in stored:
            return stored[Path(path).name]
        raise OSError(errno.ENODATA, "No data available")

    monkeypatch.setattr(os, "getxattr", getxattr)
    stored["kwin_wayland"] = raw(1 << CAP_SYS_NICE)
    stored["gamescope"] = raw(1 << CAP_SYS_NICE, 1 << CAP_SYS_NICE)
    stored["ksystemstats_intel_helper"] = raw(1 << CAP_PERFMON)
    stored["arping"] = raw(1 << 13, effective=False)
    for name in ("usr/bin/kwin_wayland", "usr/bin/gamescope", "usr/libexec/ksystemstats_intel_helper", "usr/bin/arping"):
        program(tmp_path, name, 0o755)
        assert rp.READ[name][:2] == (0, rp.capabilities(tmp_path / name)), name
    program(tmp_path, "usr/bin/new", 0o755)
    assert "usr/bin/new" not in rp.privileged(tmp_path)
    stored["new"] = raw(1 << CAP_SYS_ADMIN, revision=3)
    assert rp.privileged(tmp_path)["usr/bin/new"] == (0, f"p={1 << CAP_SYS_ADMIN:x} i=0 e")
    monkeypatch.setattr(sys, "argv", ["root-programs.py", "--root", str(tmp_path)])
    assert rp.main() == 1
    stored["new"] = b"\x01"
    assert "does not know (01)" in rp.privileged(tmp_path)["usr/bin/new"][1] and rp.main() == 1
    del stored["new"]
    assert rp.main() == 0
    stored["arping"] = raw(1 << 13)                                    # in force at once, which is not what the list says
    assert rp.main() == 1


def test_the_build_runs_it_after_everything_that_installs_a_program():
    build = BUILD.read_text()
    assert build.index("# --- 3. ") < build.index('bash "$inst" /') < build.index('\npython3 "$CTX/image/build/root-programs.py"\n') < build.index("# --- 7c. ")
