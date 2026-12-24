"""The notice about a copy of the system's disk (KI-231, D-195): image/files/usr/libexec/tgos/tgos-twin-disk, with made-up disks. No disk of this machine is read."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
HELPER = REPO / "image/files/usr/libexec/tgos/tgos-twin-disk"
BOOT, ROOT = "11111111-2222-3333-4444-555555555555", "66666666-7777-8888-9999-000000000000"
ONE = f"  disk\n1A2B-3C4D nvme0n1 part\n{BOOT} nvme0n1 part\n{ROOT} nvme0n1 part\n"      # `lsblk -rno UUID,PKNAME,TYPE`

LSBLK = """case "$*" in
  "-rno UUID,PKNAME,TYPE") cat <<'EOF'
%sEOF
  ;;
  "-bdno SIZE,MODEL /dev/nvme0n1") echo "2000398934016 EXAMPLE NVME";;
  "-bdno SIZE,MODEL /dev/sda") echo "500107862016 EXAMPLE <b>HDD</b>";;
esac"""


@pytest.mark.parametrize("disks, boot, told", [
    (ONE, BOOT, None),
    (ONE + f"1A2B-3C4D sda part\n{BOOT} sda part\n{ROOT} sda part\n", BOOT, "They're /dev/nvme0n1 (EXAMPLE NVME, 2.0TB) and /dev/sda (EXAMPLE bHDDb, 500GB)."),
    (ONE + f"{BOOT} sdb part\n{BOOT} sda part\n", BOOT, "They're /dev/nvme0n1 (EXAMPLE NVME, 2.0TB) and /dev/sda (EXAMPLE bHDDb, 500GB) and 1 more."),
    (ONE + f"{BOOT} sdb part\n", BOOT, "They're /dev/nvme0n1 (EXAMPLE NVME, 2.0TB) and /dev/sdb."),                   # a disk that says nothing about itself
    (ONE + f"{ROOT} sda part\n", BOOT, None),                       # a btrfs on two disks: both rightly have its UUID
    (ONE + f"{BOOT} nvme0n1 part\n", BOOT, None),                   # two partitions of one disk
    (ONE + f"{BOOT}  disk\n", BOOT, None),                     # a device of its own, without a disk below it
    (f"  disk\nr-a-i-d sda part\n{BOOT} sda1 raid1\n  disk\nr-a-i-d sdb part\n{BOOT} sdb1 raid1\n", BOOT, None),       # one RAID, which lsblk names below each of its disks
    (ONE + f"{BOOT} sda part\n", "", None)], ids=["one-disk", "a-copy", "two-copies", "a-copy-without-a-model", "btrfs-on-two-disks", "same-disk", "no-parent", "raid", "boot-is-not-mounted"])
def test_a_copy_of_the_system_s_disk_is_told(disks, boot, told, tmp_path):
    """With the model and the size, which stand on the disk too: nobody finds "sda" inside a PC (E-760)."""
    (tmp_path / "bin").mkdir()
    for name, text in {"findmnt": f"[ -n '{boot}' ] && echo '{boot}'", "lsblk": LSBLK % disks, "notify-send": 'printf "%s\\n" "$@" >"$LOG"'}.items():
        (tmp_path / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    log = tmp_path / "log"
    r = subprocess.run([HELPER], capture_output=True, text=True, env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin", "LOG": str(log)})
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert log.exists() is bool(told)
    if told:
        *how, title, body = log.read_text().splitlines()
        assert title == "Two disks hold the same TGOS" and body.endswith(" Shut down and unplug the disk that you don't want to use. " + told) and "--urgency=critical" in how


def test_the_build_links_the_unit():
    unit = "tgos-twin-disk.service"
    assert f"ln -sfn ../{unit} /usr/lib/systemd/user/graphical-session.target.wants/{unit}" in (REPO / "image/build/build.sh").read_text()
    assert "\nExecStart=/usr/libexec/tgos/tgos-twin-disk\n" in (REPO / f"image/files/usr/lib/systemd/user/{unit}").read_text()
