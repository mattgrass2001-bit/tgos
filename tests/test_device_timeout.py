"""KI-22, D-160: a disk that the start needs gets 90 s to appear, systemd's own default, instead of Fedora's 45 s.
UNIT: the file that goes into the image is found where systemd looks for it (systemd-analyze cat-config on the image's tree, which prints files and judges no setting; the name of the
setting is in the image's PID 1, systemd 262.2, read once in the unpacked image). No start was run with it: that a slow start then reaches /boot is THEORETICAL."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
CONF = FILES / "usr/lib/systemd/system.conf.d/90-tgos-device-timeout.conf"
JOURNAL = REPO / "evidence/fixes/real-pc/status/11-emergency.txt"


def acting_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line and not line.startswith("#")]


def test_the_file_sets_only_the_wait_for_devices():
    raw = CONF.read_bytes()
    assert raw.isascii() and b"\r" not in raw and b"\\\n" not in raw and not CONF.is_symlink()
    assert acting_lines(raw.decode()) == ["[Manager]", "DefaultDeviceTimeoutSec=90s"]        # services keep Fedora's 45 s


def test_no_other_file_of_the_image_sets_a_timeout_of_pid_1():
    """A later name in system.conf.d would win, and DefaultTimeoutStartSec= would change every service."""
    others = [p for p in FILES.rglob("*.conf") if "system.conf.d" in p.parts and p != CONF]
    assert [p for p in others if re.search(r"(?m)^\s*Default\w*Timeout", p.read_text())] == []


def test_the_recorded_start_would_have_had_time_for_the_disk():
    """The lab VM's journal (VIRTUAL): the wait for /boot began before the hardening unit did and ended 45 s later, 10 s after udev was started. With this file's value the
    same start has at least 45 s more for udev. What udev would have done with them is not known: its own start ran into its limit in that VM."""
    text = JOURNAL.read_text()
    stamp = lambda needle: next(float(re.match(r"\[\s*([\d.]+)\]", line)[1]) for line in text.splitlines() if needle in line)
    began = stamp("Timed out waiting for device") - 45
    udev = stamp("Starting systemd-udevd.service")
    assert "DefaultDeviceTimeoutUSec=45s" in text and began < stamp("Starting tgos-protected-hardening.service")
    seconds = int(re.search(r"(?m)^DefaultDeviceTimeoutSec=(\d+)s$", CONF.read_text())[1])
    assert began + 45 - udev < 11 and began + seconds - udev > 50


needs_analyze = pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze is not installed")


@needs_analyze
def test_systemd_itself_reads_the_file_in_the_images_tree():
    done = subprocess.run(["systemd-analyze", "cat-config", f"--root={FILES}", "systemd/system.conf"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert f"# {CONF}" in done.stdout.splitlines() and "DefaultDeviceTimeoutSec=90s" in acting_lines(done.stdout), done.stdout
