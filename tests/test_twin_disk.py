"""The notice about a copy of the system's disk (KI-231, D-195): image/files/usr/libexec/tgos/tgos-twin-disk, with made-up disks. No disk of this machine is read."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
HELPER = REPO / "image/files/usr/libexec/tgos/tgos-twin-disk"
BOOT, ROOT = "11111111-2222-3333-4444-555555555555", "66666666-7777-8888-9999-000000000000"
ONE = f"\n1A2B-3C4D nvme0n1\n{BOOT} nvme0n1\n{ROOT} nvme0n1\n"


@pytest.mark.parametrize("disks, boot, told", [
    (ONE, BOOT, None),
    (ONE + f"1A2B-3C4D sda\n{BOOT} sda\n{ROOT} sda\n", BOOT, "/dev/nvme0n1 and /dev/sda are copies"),
    (ONE + f"{BOOT} sdb\n{BOOT} sda\n", BOOT, "/dev/nvme0n1 and /dev/sda and /dev/sdb are copies"),
    (ONE + f"{ROOT} sda\n", BOOT, None),                       # a btrfs on two disks: both rightly have its UUID
    (ONE + f"{BOOT} nvme0n1\n", BOOT, None),                   # two partitions of one disk
    (ONE + f"{BOOT} \n", BOOT, None),                          # a device of its own, without a disk below it
    (ONE + f"{BOOT} sda\n", "", None)], ids=["one-disk", "a-copy", "two-copies", "btrfs-on-two-disks", "same-disk", "no-parent", "boot-is-not-mounted"])
def test_a_copy_of_the_system_s_disk_is_told(disks, boot, told, tmp_path):
    (tmp_path / "bin").mkdir()
    for name, text in {"findmnt": f"[ -n '{boot}' ] && echo '{boot}'", "lsblk": f"cat <<'EOF'\n{disks}EOF", "notify-send": 'printf "%s\\n" "$@" >"$LOG"'}.items():
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    log = tmp_path / "log"
    r = subprocess.run([HELPER], capture_output=True, text=True, env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin", "LOG": str(log)})
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert log.exists() is bool(told)
    if told:
        *_, title, body = log.read_text().splitlines()
        assert title == "Two disks hold the same TGOS" and body.startswith(told)


def test_the_build_links_the_unit():
    unit = "tgos-twin-disk.service"
    assert f"ln -sfn ../{unit} /usr/lib/systemd/user/graphical-session.target.wants/{unit}" in (REPO / "image/build/build.sh").read_text()
    assert "\nExecStart=/usr/libexec/tgos/tgos-twin-disk\n" in (REPO / f"image/files/usr/lib/systemd/user/{unit}").read_text()
