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
         "nvme": "devices/pci0000:00/0000:01:00.0/nvme/nvme0", "nvme2": "devices/pci0000:00/0000:03:00.0/nvme/nvme1", "virtual": "devices/virtual/block",
         "slot on usb": "devices/pci0000:00/0000:00:14.0/usb1/1-6/1-6:1.0/rtsx_usb_sdmmc.1.auto/mmc_host/mmc0/mmc0:aaaa/block", "mmc": "devices/pci0000:00/0000:02:00.0/mmc_host/mmc0/mmc0:aaaa/block"}


class PC:
    """A /sys with disks in it, and an /etc/fstab."""

    def __init__(self, folder: Path):
        self.sys, self.etc, self.proc, self.dev = folder / "sys", folder / "etc", folder / "proc", folder / "dev"
        (self.dev / "disk/by-uuid").mkdir(parents=True)
        (self.sys / "class/block").mkdir(parents=True)
        self.etc.mkdir()
        (self.proc / "self").mkdir(parents=True)
        self.fstab()
        self.mounts()

    def fstab(self, text: str = "") -> None:
        (self.etc / "fstab").write_text("# made by anaconda\n\n" + text)

    def mounts(self, *of: str) -> None:
        (self.proc / "self/mounts").write_text("composefs / overlay ro 0 0\n" + "".join(f"{x} /sysroot btrfs ro,subvol=/root 0 0\n" for x in of) + "tmpfs /tmp tmpfs rw 0 0\n")

    def btrfs(self, uuid: str, *names: str) -> None:
        devices = self.sys / "fs/btrfs" / uuid / "devices"
        devices.mkdir(parents=True)
        for name in names:
            (devices / name).symlink_to(self.sys / "class/block" / name)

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
        out = subprocess.run(["bash", HELPER, name], env={"PATH": "/usr/bin:/bin", "SYS": str(self.sys), "ETC": str(self.etc), "PROC": str(self.proc), "DEV": str(self.dev)} | of_udev, capture_output=True, text=True, check=True)
        assert out.stderr == ""
        said = dict(line.split("=", 1) for line in out.stdout.splitlines())
        self.format = said.pop("TGOS_DRIVE_FORMAT", "") == "1"
        return said

    def formats(self, *names: str) -> list[str]:
        """Those of NAMES whose menu has “Format…”."""
        return [name for name in names if (self.ask(name, ID_FS_TYPE="ext4", ID_FS_USAGE="filesystem"), self.format)[1]]

    def on_top(self, name: str, of: str, called: str = "") -> None:
        """An open encrypted partition, or a volume of LVM."""
        self.disk(name, 100 * GB, "virtual")
        (self.sys / "class/block" / of / "holders").mkdir(exist_ok=True)
        (self.sys / "class/block" / of / "holders" / name).symlink_to(self.sys / "class/block" / name)
        (self.sys / "class/block" / name / "dm").mkdir()
        (self.sys / "class/block" / name / "dm/name").write_text((called or name) + "\n")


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


def test_a_card_is_a_card_also_in_a_slot_that_hangs_on_usb_inside(pc):
    pc.disk("mmcblk0", 127865454592, "slot on usb", {1: 127 * GB}, type="SD")
    assert pc.ask("mmcblk0p1", ID_FS_TYPE="exfat", ID_FS_USAGE="filesystem") == {"TGOS_DRIVE": "128 GB SD", "TGOS_DRIVE_EXTERNAL": "1", "UDISKS_NAME": "128 GB SD"}


def test_a_name_that_a_person_gave_stays(pc):
    pc.disk("sda", 1000204886016, parts={1: 128 * 2**20, 2: 1000 * GB}, turns=1)
    said = pc.ask("sda2", ID_FS_TYPE="ntfs", ID_FS_USAGE="filesystem", ID_FS_LABEL="Archive", ID_FS_UUID="AA")
    assert said == {"TGOS_DRIVE": "1 TB HDD"}


def test_two_parts_of_one_disk_are_told_apart_by_their_size(pc):
    pc.disk("sda", 1000204886016, parts={1: 250 * GB, 2: 750 * GB})
    assert pc.ask("sda1", ID_FS_TYPE="ext4")["UDISKS_NAME"] == "250 GB SSD"
    assert pc.ask("sda2", ID_FS_TYPE="ext4")["UDISKS_NAME"] == "750 GB SSD"


def test_a_partition_has_its_own_size(pc):
    pc.disk("sda", 2000398934016, parts={1: 500 * GB}, turns=1)                                   # a smaller disk was copied to this one
    pc.disk("sdb", 500107862016, "usb", {1: 230 * GB, 2: 270 * GB})
    pc.disk("sdc", 62058921984, "usb", {1: 4 * GB})                                               # a stick that was written from an image
    assert pc.ask("sda1", ID_FS_TYPE="ntfs")["UDISKS_NAME"] == "500 GB HDD"
    assert [pc.ask(x, ID_FS_TYPE="ntfs")["UDISKS_NAME"] for x in ("sdb1", "sdb2")] == ["230 GB USB", "270 GB USB"]
    assert pc.ask("sdc1", ID_FS_TYPE="vfat")["UDISKS_NAME"] == "64 GB USB"


def test_a_disk_with_partitions_gives_its_name_to_them(pc):
    """System Monitor calls a disk by this name, and keeps one of two that have the same."""
    pc.disk("sda", 2000398934016, parts={1: 2000 * GB})
    pc.disk("sdb", 31042043904, "usb")
    assert pc.ask("sda", ID_PART_TABLE_TYPE="gpt") == {"TGOS_DRIVE": "2 TB SSD"}
    assert pc.ask("sda") == {"TGOS_DRIVE": "2 TB SSD"}                                            # nothing is on it
    assert pc.ask("sda1", ID_PART_TABLE_TYPE="gpt", ID_FS_USAGE="filesystem")["UDISKS_NAME"] == "2 TB SSD"      # a partition has what its disk has
    assert pc.ask("sdb", ID_FS_USAGE="filesystem")["UDISKS_NAME"] == "32 GB USB"


def test_a_raid_and_a_volume_of_lvm_have_names_too(pc):
    pc.disk("md126", 4 * 10**12, "virtual", {1: 4 * 10**12 - 2**21})
    pc.disk("dm-1", 500 * GB, "virtual", turns=1)
    assert pc.ask("md126p1", ID_FS_USAGE="filesystem") == {"TGOS_DRIVE": "4 TB RAID", "UDISKS_NAME": "4 TB RAID"}
    assert pc.ask("dm-1", ID_FS_USAGE="filesystem") == {"TGOS_DRIVE": "500 GB HDD", "UDISKS_NAME": "500 GB HDD"}


@pytest.mark.parametrize("on,name,words", [("nvme2", "nvme1n1", "2 TB SSD"), ("usb", "sdb", "2 TB USB")])
def test_a_system_on_two_disks_is_one_drive(pc, on, name, words):
    """Both have the system's file system, and the mounts name one. The other was a second, closed drive in Files, with nothing that says what it is."""
    second = f"{name}p1" if name[-1].isdigit() else f"{name}1"
    pc.disk("nvme0n1", 2000398934016, "nvme", {1: 600 * 2**20, 2: 1999 * GB})
    pc.disk(name, 2000398934016, on, {1: 2000 * GB})
    pc.fstab("UUID=R / btrfs subvol=root 0 0\nUUID=R /var btrfs subvol=var 0 0\n")
    pc.btrfs("R", "nvme0n1p2", second)
    of = {"ID_FS_TYPE": "btrfs", "ID_FS_USAGE": "filesystem", "ID_FS_UUID": "R", "ID_FS_LABEL": "tgos_fedora"}
    pc.mounts("/dev/nvme0n1p2")
    assert pc.ask("nvme0n1p2", **of) == {"TGOS_DRIVE": "2 TB SSD", "UDISKS_NAME": "2 TB SSD"}
    said = pc.ask(second, **of)
    assert said.pop("UDISKS_IGNORE") == "1" and said.pop("TGOS_DRIVE_EXTERNAL", on) in ("1", "nvme2") and said == {"TGOS_DRIVE": words}
    pc.mounts(f"/dev/{second}")                                                                   # the kernel names either
    assert pc.ask("nvme0n1p2", **of)["UDISKS_IGNORE"] == "1" and "UDISKS_IGNORE" not in pc.ask(second, **of)
    pc.mounts()                                                                                   # neither is named: better two drives than none
    assert "UDISKS_IGNORE" not in pc.ask("nvme0n1p2", **of) and "UDISKS_IGNORE" not in pc.ask(second, **of)


def test_an_encrypted_system_on_two_disks_is_one_drive(pc):
    pc.disk("nvme0n1", 2000398934016, "nvme", {1: 600 * 2**20, 2: 1999 * GB})
    pc.disk("nvme1n1", 2000398934016, "nvme2", {1: 2000 * GB})
    for part, inside, name in ("nvme0n1p2", "dm-0", "luks-aa"), ("nvme1n1p1", "dm-1", "luks-bb"):
        pc.disk(inside, 1999 * GB, "virtual")
        (pc.sys / "class/block" / inside / "dm").mkdir()
        (pc.sys / "class/block" / inside / "dm/name").write_text(name + "\n")
        (pc.sys / "class/block" / part / "holders" / inside).mkdir(parents=True)
    pc.fstab("UUID=R / btrfs subvol=root 0 0\n")
    pc.btrfs("R", "dm-0", "dm-1")
    pc.mounts("/dev/mapper/luks-aa")
    of = {"ID_FS_TYPE": "crypto_LUKS", "ID_FS_USAGE": "crypto"}
    assert pc.ask("nvme0n1p2", ID_FS_UUID="1", **of) == {"TGOS_DRIVE": "2 TB SSD", "UDISKS_NAME": "2 TB SSD"}
    assert pc.ask("nvme1n1p1", ID_FS_UUID="2", **of) == {"TGOS_DRIVE": "2 TB SSD", "UDISKS_IGNORE": "1"}


def test_other_drives_with_btrfs_stay(pc):
    pc.disk("nvme0n1", 2000398934016, "nvme", {1: 1999 * GB})
    pc.disk("sda", 1000204886016, parts={1: 1000 * GB})
    pc.disk("sdb", 1000204886016, "usb", {1: 1000 * GB})
    pc.fstab("UUID=R / btrfs subvol=root 0 0\nUUID=G /var/mnt/games btrfs defaults 0 0\n")
    pc.btrfs("R", "nvme0n1p1"), pc.btrfs("G", "sda1", "sdb1")
    pc.mounts("/dev/nvme0n1p1", "/dev/sda1")
    of = {"ID_FS_TYPE": "btrfs", "ID_FS_USAGE": "filesystem"}
    assert "UDISKS_IGNORE" not in pc.ask("sdb1", ID_FS_UUID="G", **of)
    assert "UDISKS_IGNORE" not in pc.ask("sdb1", ID_FS_UUID="R", **of)                            # a copy of the system's disk, in a case. It isn't part of what runs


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


DATA = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"


def test_a_drive_that_is_only_named_recovery_is_listed(pc):
    """The base hides FAT and NTFS by names such as RECOVERY. Windows gives that name to the stick that it makes for repairs."""
    pc.disk("sda", 500107862016, "sata", {1: 499 * GB, 2: GB})
    pc.disk("sdb", 31042043904, "usb", {1: 31 * GB}, 1)
    pc.disk("sdc", 1000204886016, "usb", {1: 900 * GB, 2: 100 * GB}, 1)
    pc.disk("sdd", 31042043904, "usb", turns=1)
    of = {"ID_FS_TYPE": "vfat", "ID_FS_USAGE": "filesystem", "ID_FS_LABEL": "RECOVERY", "UDISKS_IGNORE": "1"}
    listed = lambda name, kind, **more: pc.ask(name, **of | {"ID_PART_ENTRY_TYPE": kind} | more).get("UDISKS_IGNORE")
    assert listed("sdb1", "0xc") == listed("sdb1", DATA) == listed("sdd", "") == listed("sdc2", "0x7", ID_FS_TYPE="ntfs", ID_FS_LABEL="Recovery") == "0"
    assert listed("sdb1", "0xc", ID_FS_LABEL="Lenovo_Recovery") == "0"                            # it is all that is on the stick
    assert listed("sdc2", "0x7", ID_FS_LABEL="System_Reserved") is None                           # the disk of an old PC, in a case: beside its files this stays hidden
    assert listed("sda2", "0x7") is None and listed("sda2", DATA) is None                         # built in
    assert listed("sdb1", "de94bba4-06d1-4d40-a16a-bfd50179d6ac") is None and listed("sdb1", "0x27") is None        # a recovery partition by its type
    assert listed("sdb1", "0xc", UDISKS_IGNORE="") is None                                        # nothing hides it


def test_windows_is_called_windows(pc):
    pc.disk("nvme0n1", 1000204886016, "nvme", {1: 100 * 2**20, 2: 16 * 2**20, 3: 600 * GB, 4: 700 * 2**20, 5: 390 * GB})
    pc.disk("sda", 1000204886016, "sata", {1: 16 * 2**20, 2: 1000 * GB}, 1)
    assert pc.ask("nvme0n1p3", ID_FS_TYPE="ntfs")["UDISKS_NAME"] == "Windows"
    assert pc.ask("nvme0n1p3", ID_FS_TYPE="BitLocker")["UDISKS_NAME"] == "Windows"
    assert pc.ask("nvme0n1p5", ID_FS_TYPE="ntfs")["UDISKS_NAME"] == "390 GB SSD"
    assert "UDISKS_NAME" not in pc.ask("nvme0n1p3", ID_FS_TYPE="ntfs", ID_FS_LABEL="C drive")
    assert pc.ask("sda2", ID_FS_TYPE="ntfs")["UDISKS_NAME"] == "1 TB HDD"                         # a disk for files from a Windows PC


def test_nothing_on_a_disk_that_tgos_runs_from_is_offered_to_be_formatted(pc):
    """The second disk of a TGOS on two disks was an ordinary closed drive, which anybody would format."""
    pc.disk("nvme0n1", 2000398934016, "nvme", {1: GB, 2: 2 * GB, 3: 1500 * GB, 4: 400 * GB})
    pc.disk("nvme1n1", 2000398934016, "nvme2", {1: 1500 * GB, 2: 400 * GB})
    pc.disk("sda", 1000204886016, parts={1: 1000 * GB}, turns=1)
    pc.disk("sdb", 31042043904, "usb", {1: 30 * GB})
    everything = "nvme0n1", "nvme0n1p1", "nvme0n1p3", "nvme0n1p4", "nvme1n1", "nvme1n1p1", "nvme1n1p2", "sda", "sda1", "sdb", "sdb1"
    pc.mounts("/dev/nvme0n1p3")
    assert pc.formats(*everything) == [*everything[4:]]
    pc.btrfs("R", "nvme0n1p3", "nvme1n1p1")
    assert pc.formats(*everything) == ["sda", "sda1", "sdb", "sdb1"], "nor what is beside the second half"
    pc.mounts()
    assert pc.formats("nvme1n1p2", "sda1") == ["nvme1n1p2", "sda1"]
    pc.mounts("/dev/sdb1")
    assert pc.formats("sda1", "sdb", "sdb1") == ["sda1"], "TGOS on a USB drive"


def test_a_disk_with_an_encrypted_system_or_only_its_start_is_not_offered_either(pc):
    pc.disk("sda", 500 * GB, parts={1: 100 * GB, 2: 400 * GB})
    pc.disk("sdb", 500 * GB, "usb", {1: GB, 2: 400 * GB})
    pc.on_top("dm-0", "sda2", "luks-1234")
    pc.on_top("dm-1", "dm-0", "fedora-root")
    for source in "/dev/mapper/fedora-root", "/dev/mapper/luks-1234", "/dev/dm-1":
        pc.mounts(source)
        assert pc.formats("sda", "sda1", "sda2", "sdb2") == ["sdb2"], source
    pc.mounts()
    assert pc.formats("sda1", "sdb1", "sdb2") == ["sda1", "sdb1", "sdb2"]
    (pc.dev / "sdb1").write_text("")
    (pc.dev / "disk/by-uuid/B").symlink_to("../../sdb1")
    for word in "UUID=B", '"UUID=B"', "/dev/sdb1":
        pc.fstab(f"{word} /boot ext4 defaults 1 2\n")
        assert pc.formats("sda1", "sdb1", "sdb2") == ["sda1"], "/boot isn't mounted yet when udev looks at the drives at the start"
    pc.fstab("UUID=B /var/mnt/games ext4 defaults 0 0\n")
    assert pc.formats("sdb1") == ["sdb1"], "the window refuses it with the reason"
    (pc.proc / "self/mounts").unlink()
    assert pc.formats("sda1", "sdb1") == [], "not when nobody knows what TGOS runs from"


def test_a_raid_and_a_volume_of_lvm_are_left_to_disks(pc):
    pc.disk("md126", 4000 * GB, "virtual", {1: 3999 * GB})
    pc.disk("dm-3", 100 * GB, "virtual")
    assert pc.formats("md126", "md126p1", "dm-3") == []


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
