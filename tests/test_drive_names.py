"""The names of drives and what is left out of the lists (85-tgos-drives.rules, tgos-drive-names, D-590), on made-up /sys and /etc folders."""
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "image/files/usr/libexec/tgos/tgos-drive-names"
RULES = ROOT / "image/files/usr/lib/udev/rules.d/85-tgos-drives.rules"
GB = 10**9
EFI, EFI_OLD = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "0xef"
PATHS = {"usb": "devices/pci0000:00/0000:00:14.0/usb2/2-3/2-3:1.0/host6/target6:0:0/6:0:0:0/block", "sata": "devices/pci0000:00/0000:00:17.0/ata1/host0/target0:0:0/0:0:0:0/block",
         "nvme": "devices/pci0000:00/0000:01:00.0/nvme/nvme0", "mmc": "devices/pci0000:00/0000:02:00.0/mmc_host/mmc0/mmc0:aaaa/block"}


class PC:
    """A /sys with disks in it, and an /etc/fstab."""

    def __init__(self, folder: Path):
        self.sys, self.etc = folder / "sys", folder / "etc"
        (self.sys / "class/block").mkdir(parents=True)
        self.etc.mkdir()
        self.fstab()

    def fstab(self, text: str = "") -> None:
        (self.etc / "fstab").write_text("# made by anaconda\n\n" + text)

    def disk(self, name: str, size: int, on: str = "sata", parts: dict | None = None, turns: int = 0, type: str = "") -> None:
        disk = self.sys / PATHS[on] / name
        (disk / "queue").mkdir(parents=True)
        (disk / "device").mkdir()
        (disk / "size").write_text(f"{size // 512}\n")
        (disk / "queue/rotational").write_text(f"{turns}\n")
        if type:
            (disk / "device/type").write_text(type + "\n")
        (self.sys / "class/block" / name).symlink_to(disk)
        for number, length in (parts or {}).items():
            part = disk / (f"{name}p{number}" if name[-1].isdigit() else f"{name}{number}")
            part.mkdir()
            (part / "size").write_text(f"{length // 512}\n")
            (part / "partition").write_text(f"{number}\n")
            (self.sys / "class/block" / part.name).symlink_to(part)

    def ask(self, name: str, **of_udev: str) -> dict:
        out = subprocess.run(["bash", HELPER, name], env={"PATH": "/usr/bin:/bin", "SYS": str(self.sys), "ETC": str(self.etc)} | of_udev, capture_output=True, text=True, check=True)
        assert out.stderr == ""
        return dict(line.split("=", 1) for line in out.stdout.splitlines())


@pytest.fixture
def pc(tmp_path):
    return PC(tmp_path)


# what drives report, and what is printed on their boxes
@pytest.mark.parametrize("size,on,turns,type,words", [
    (2000398934016, "nvme", 0, "", "2 TB SSD"), (1000204886016, "sata", 1, "", "1 TB HDD"), (500107862016, "sata", 0, "", "500 GB SSD"), (512110190592, "nvme", 0, "", "512 GB SSD"),
    (1024209543168, "nvme", 0, "", "1 TB SSD"), (3840755982336, "nvme", 0, "", "3.8 TB SSD"), (18000207937536, "sata", 1, "", "18 TB HDD"), (120034123776, "sata", 0, "", "120 GB SSD"),
    (31042043904, "usb", 1, "", "32 GB USB"), (15518924800, "usb", 1, "", "16 GB USB"), (61530439680, "usb", 1, "", "64 GB USB"), (250059350016, "usb", 0, "", "250 GB USB"),
    (246960619520, "usb", 1, "", "256 GB USB"), (4000787030016, "usb", 1, "", "4 TB USB"), (127865454592, "mmc", 0, "SD", "128 GB SD"), (62537072640, "mmc", 0, "MMC", "63 GB eMMC"),
    (523239424, "usb", 1, "", "523 MB USB"), (999653638144, "sata", 1, "", "1 TB HDD"), (40 * GB, "sata", 0, "", "40 GB SSD")])
def test_a_drive_has_the_name_that_is_on_its_box(pc, size, on, turns, type, words):
    pc.disk("sda", size, on, {1: size - 2**21}, turns, type) if on != "mmc" else pc.disk("mmcblk0", size, on, {1: size - 2**21}, turns, type)
    said = pc.ask("sda1" if on != "mmc" else "mmcblk0p1", ID_FS_TYPE="exfat", ID_FS_USAGE="filesystem")
    assert said["UDISKS_NAME"] == said["TGOS_DRIVE"] == words
    assert ("TGOS_DRIVE_EXTERNAL" in said) == (on == "usb" or type == "SD")


def test_a_name_that_a_person_gave_stays(pc):
    pc.disk("sda", 1000204886016, parts={1: 128 * 2**20, 2: 1000 * GB}, turns=1)
    said = pc.ask("sda2", ID_FS_TYPE="ntfs", ID_FS_USAGE="filesystem", ID_FS_LABEL="Toshiba", ID_FS_UUID="AA")
    assert said == {"TGOS_DRIVE": "1 TB HDD"}


def test_two_parts_of_one_disk_are_told_apart_by_their_size(pc):
    pc.disk("sda", 1000204886016, parts={1: 250 * GB, 2: 750 * GB})
    assert pc.ask("sda1", ID_FS_TYPE="ext4")["UDISKS_NAME"] == "250 GB SSD"
    assert pc.ask("sda2", ID_FS_TYPE="ext4")["UDISKS_NAME"] == "750 GB SSD"


def test_the_running_system_is_one_drive(pc):
    pc.disk("nvme0n1", 2000398934016, "nvme", {1: 100 * 2**20, 5: 2 * 2**30, 6: 1990 * GB})
    pc.fstab("UUID=R / btrfs subvol=root 0 0\nUUID=B /boot ext4 defaults 1 2\nUUID=E /boot/efi vfat umask=0077 0 2\nUUID=G /var/mnt/games ext4 defaults 0 0\n")
    assert pc.ask("nvme0n1p5", ID_FS_TYPE="ext4", ID_FS_USAGE="filesystem", ID_FS_UUID="B")["UDISKS_IGNORE"] == "1"
    assert pc.ask("nvme0n1p1", ID_FS_TYPE="vfat", ID_FS_USAGE="filesystem", ID_FS_UUID="E")["UDISKS_IGNORE"] == "1"
    big = pc.ask("nvme0n1p6", ID_FS_TYPE="btrfs", ID_FS_USAGE="filesystem", ID_FS_UUID="R", ID_FS_LABEL="tgos_fedora")
    assert big == {"TGOS_DRIVE": "2 TB SSD", "UDISKS_NAME": "2 TB SSD"}
    # a name that is not the installer's stays, and so does every other drive of the list
    assert "UDISKS_NAME" not in pc.ask("nvme0n1p6", ID_FS_UUID="R", ID_FS_LABEL="Main drive")
    assert pc.ask("nvme0n1p6", ID_FS_UUID="G", ID_FS_LABEL="fedora_games") == {"TGOS_DRIVE": "2 TB SSD"}


def test_the_start_partition_of_another_system_is_not_ours(pc):
    pc.disk("sda", 500107862016, parts={1: 2 * 2**30, 2: 490 * GB})
    pc.fstab("UUID=\"B\" /boot ext4 defaults 1 2\n#UUID=OTHER /boot ext4 defaults 1 2\n")
    assert "UDISKS_IGNORE" not in pc.ask("sda1", ID_FS_TYPE="ext4", ID_FS_UUID="OTHER")
    assert "UDISKS_IGNORE" not in pc.ask("sda1", ID_FS_TYPE="ext4")


@pytest.mark.parametrize("kind", [EFI, EFI.upper(), EFI_OLD])
def test_a_stick_with_nothing_but_a_start_partition_is_listed(pc, kind):
    pc.disk("sdb", 31042043904, "usb", {1: 2**30}, 1)
    of = {"ID_FS_TYPE": "vfat", "ID_FS_USAGE": "filesystem", "ID_FS_LABEL": "GPARTED", "ID_PART_ENTRY_TYPE": kind}
    assert pc.ask("sdb1", **of) == {"TGOS_DRIVE": "32 GB USB", "TGOS_DRIVE_EXTERNAL": "1", "UDISKS_IGNORE": "0"}


def test_other_start_partitions_stay_hidden(pc):
    of = {"ID_FS_TYPE": "vfat", "ID_FS_USAGE": "filesystem", "ID_PART_ENTRY_TYPE": EFI}
    pc.disk("sda", 500107862016, "sata", {1: 2**30})                                             # built in
    pc.disk("sdb", 31042043904, "usb", {1: 30 * GB, 2: 32 * 2**20}, 1)                           # beside something that opens
    pc.disk("sdc", 31042043904, "usb", {1: 2**30}, 1)
    assert "UDISKS_IGNORE" not in pc.ask("sda1", **of)
    assert "UDISKS_IGNORE" not in pc.ask("sdb2", **of)
    assert "UDISKS_IGNORE" not in pc.ask("sdc1", **of | {"ID_FS_USAGE": ""})                      # nothing in it to open
    assert "UDISKS_IGNORE" not in pc.ask("sdc1", **of | {"ID_PART_ENTRY_TYPE": "de94bba4-06d1-4d40-a16a-bfd50179d6ac"})      # a recovery partition


def test_windows_is_called_windows(pc):
    pc.disk("nvme0n1", 1000204886016, "nvme", {1: 100 * 2**20, 2: 16 * 2**20, 3: 600 * GB, 4: 700 * 2**20, 5: 390 * GB})
    pc.disk("sda", 1000204886016, "sata", {1: 16 * 2**20, 2: 1000 * GB}, 1)
    assert pc.ask("nvme0n1p3", ID_FS_TYPE="ntfs")["UDISKS_NAME"] == "Windows"
    assert pc.ask("nvme0n1p3", ID_FS_TYPE="BitLocker")["UDISKS_NAME"] == "Windows"
    assert pc.ask("nvme0n1p5", ID_FS_TYPE="ntfs")["UDISKS_NAME"] == "390 GB SSD"
    assert "UDISKS_NAME" not in pc.ask("nvme0n1p3", ID_FS_TYPE="ntfs", ID_FS_LABEL="C drive")
    assert pc.ask("sda2", ID_FS_TYPE="ntfs")["UDISKS_NAME"] == "1 TB HDD"                         # a disk for files from a Windows PC


def test_nothing_is_said_without_a_drive(pc):
    pc.disk("sdd", 0, "usb")                                                                      # a card reader without a card
    assert pc.ask("sdd") == pc.ask("sdx") == {}


def test_the_rule(pc):
    text = RULES.read_text()
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    assert lines[0] == 'ACTION=="remove", GOTO="tgos_drives_end"'
    asked = [line for line in lines if "tgos-drive-names" in line]
    assert asked == ['IMPORT{program}="/usr/libexec/tgos/tgos-drive-names %k"'] and os.access(HELPER, os.X_OK)
    starts = [line for line in lines if "SYSTEMD" in line]           # the icons, by the service of the person who is signed in
    assert starts == ['ENV{TGOS_DRIVE_EXTERNAL}=="1", TAG+="systemd", ENV{SYSTEMD_USER_WANTS}+="tgos-drives.service"'] and lines.index(starts[0]) > lines.index(asked[0])
    assert not re.search(r"\b(RUN|MODE|OWNER|GROUP|TAG|PROGRAM|SYSTEMD_WANTS)\b", "\n".join(x for x in lines if x not in starts))         # words for lists, and nothing else that acts
    assert int(RULES.name.split("-")[0]) > 80


def test_the_helper_opens_no_drive_and_starts_no_program():
    text = "\n".join(line.split(" #")[0] for line in HELPER.read_text().splitlines() if not line.startswith("#"))
    assert "/dev/" not in text.replace("2>/dev/null", "")
    assert not re.search(r"\b(lsblk|blkid|findmnt|mount|udisksctl|udevadm|cat|sed|awk|grep|head)\b", text)
