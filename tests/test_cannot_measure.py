"""KI-535, D-460: a Protected Gaming Mode start that cannot be measured ends with a restart, and tgos-cannot-measure leads the PC out of the round.

The script is run as it is, with its fixed paths pointed into a folder of the test and stand-ins for mount, umount, plymouth, timeout and sleep. GRUB's
menu and environment are written by TGOS's own code (bootentries.py, mode.py), and what the script leaves is read by it, so the two cannot drift apart.
What systemd makes of the units, and the real disk, screen and GRUB, are the lab's: evidence/no-security-chip/."""
from __future__ import annotations

import errno
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from test_bootentries import CSUM0, CSUM1, system  # noqa: F401  (fixture)
from tgos import bootentries as be
from tgos import mode as md

REPO = Path(__file__).resolve().parents[1]
PIN = REPO / "image/files/usr/lib/dracut/modules.d/99tgos-pin"
SCRIPT = PIN / "tgos-cannot-measure.sh"
UUID = "3f0c9a52-6c1e-4a57-9d0e-5a3a2f0b7c11"
OSTREE = "ostree=/ostree/boot.1/default/{}/0"
A, B, C = "a" * 64, "b" * 64, "c" * 64
A_MINUTE = {"menu_show_once_timeout": "60"}                            # the base's 14_menu_show_once: the next menu stands that long, for once
SYSTEM, LOCKED = "7be1d5de-0f7c-4a5e-8a35-1f2a77c0d9e4", "c2a4b8f0-3a57-4d5e-9a6c-0b6d0f3e1a27"
OTHER_LOCKED = "5d0e6f3a-88c1-4b7e-b1a9-2f4c9e7d6b50"
SILENT = "The BIOS says this PC has a security chip (TPM), but it isn't answering."
REFUSED = "This PC's security chip (TPM) didn't record this start."


def entry(n: int, of: str) -> be.GeneralEntry:
    return be.GeneralEntry(f"{be.ENTRY_ID_PREFIX}{n}", f"TGOS 0.9 (ostree:{n}) - General (developer) mode", f"ostree-{n}.conf", f"/ostree/default-{of}/vmlinuz",
                           [f"/ostree/default-{of}/initramfs.img"], f"root=UUID=x rw {OSTREE.format(of)} tgos.mode=general", ["lockdown=integrity"], n)


class PC:
    """The initrd's view of a PC whose protected start has just failed."""

    def __init__(self, tmp_path: Path):
        self.root = tmp_path
        self.boot = tmp_path / "boot"
        (self.boot / "grub2").mkdir(parents=True)
        self.env = self.boot / "grub2/grubenv"
        self.env.write_bytes(md.render_grubenv({"boot_success": "0", "saved_entry": "0"}))
        self.menu = self.boot / "grub2/custom.cfg"
        self.menu.write_text("# a line of somebody's own\n" + be.render_block([entry(0, A), entry(1, B)]))
        (self.boot / "loader.0/entries").mkdir(parents=True)
        (self.boot / "loader").symlink_to("loader.0")
        for n, of in ((2, A), (1, B)):
            (self.boot / f"loader.0/entries/ostree-{n}.conf").write_text(f"title TGOS {n}\nversion {n}\noptions root=UUID={SYSTEM} rw {OSTREE.format(of)} tgos.mode=protected\nlinux /vmlinuz\n")
        self.cmdline = f"BOOT_IMAGE=(hd0,gpt2)/vmlinuz root=UUID=x rw boot=UUID={UUID} {OSTREE.format(A)} tgos.mode=protected"
        self.fstab: str | None = None
        self.table, self.chip = True, False
        self.disks = tmp_path / "by-uuid"
        self.disks.mkdir()
        (self.disks / UUID).write_text("")
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        self.calls = tmp_path / "calls"
        self.shell: list[str] = []                                       # bash's options
        self.nodes, self.block = tmp_path / "dev", tmp_path / "block"
        self.nodes.mkdir()
        self.block.mkdir()
        self.at = tmp_path / "run/tgos-boot"                              # the folder that the script mounts it on. The initramfs does not bring it
        self.stand_in("mount", f'[ -d "${{!#}}" ] && rmdir "${{!#}}" && ln -s {self.boot} "${{!#}}"')
        self.stand_in("umount", '[ -L "$1" ] && rm "$1" && mkdir "$1"')
        self.stand_in("blockdev")
        self.stand_in("sleep")
        self.stand_in("plymouth")
        self.stand_in("timeout", 'shift 3; exec "$@"')

    def stand_in(self, name: str, then: str = "exit 0"):
        (self.bin / name).write_text(f'#!/bin/bash\n{{ printf "{name}"; printf " %q" "$@"; echo; }} >> {self.calls}\n{then}\n')
        (self.bin / name).chmod(0o755)

    def partition(self, disk: str, name: str, number: int, uuid: str = "") -> Path:
        """A partition as Linux shows it: the disk's folder among the devices, a link to it in /sys/class/block, its node, and udev's link by UUID."""
        there = self.root / "devices" / disk / name
        there.mkdir(parents=True)
        (there / "partition").write_text(f"{number}\n")
        (self.block / name).symlink_to(there)
        node = self.nodes / name
        node.write_text("")
        if uuid:
            (self.disks / uuid).unlink(missing_ok=True)
            (self.disks / uuid).symlink_to(node)
        return node

    def run(self, result: str | None = "exit-code", status: str = "1") -> str:
        """Run it as systemd does after the unit has ended this way; what it left in GRUB's environment as the next start's entry, or ""."""
        text = SCRIPT.read_text()
        chips = self.root / "tpmrm"
        if self.chip:
            (chips / "tpmrm0").mkdir(parents=True, exist_ok=True)
        table = self.root / "TPM2"
        if self.table:
            table.write_bytes(b"TPM2")
        (self.root / "cmdline").write_text(self.cmdline + "\n")
        if self.fstab is not None:
            (self.root / "fstab").write_text(self.fstab)
        for name, new in (("TPM2_TABLE", table), ("CHIPS", chips), ("CMDLINE", self.root / "cmdline"), ("FSTAB", self.root / "fstab"), ("DEVICES", self.disks),
                          ("PARTITIONS", self.block), ("NODES", self.nodes), ("BOOT", self.at), ("SCREEN", self.root / "screen")):
            text, n = re.subn(rf"^{name}=\S+", f"{name}={new}", text, flags=re.M)
            assert n == 1, name
        assert text.count('[ -b "$device" ]') == 1 and text.count("> /dev/kmsg") == 1
        text = text.replace('[ -b "$device" ]', '[ -e "$device" ]').replace("> /dev/kmsg", f">> {self.root / 'kmsg'}")
        copy = self.root / "tgos-cannot-measure"
        copy.write_text(text)
        env = {"PATH": f"{self.bin}:{os.environ['PATH']}"}
        if result is not None:
            env |= {"SERVICE_RESULT": result, "EXIT_CODE": "exited", "EXIT_STATUS": status}
        r = subprocess.run(["bash", *self.shell, str(copy)], capture_output=True, text=True, env=env, timeout=60)
        assert r.returncode == 0 and r.stderr == "", (r.returncode, r.stdout, r.stderr)
        return md.read_grubenv(self.env).get("next_entry", "")

    def read(self, name: str) -> str:
        return (self.root / name).read_text() if (self.root / name).exists() else ""


@pytest.fixture
def pc(tmp_path) -> PC:
    return PC(tmp_path)


# --- the way into General mode ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("of, chosen", [(A, "tgos-general-0"), (B, "tgos-general-1")])
def test_without_an_answer_the_next_start_is_general_mode_of_the_same_version(pc, of, chosen):
    """The second one is the previous version, which GRUB starts when an update's count has ended: its own General mode, not the update's."""
    pc.cmdline = pc.cmdline.replace(OSTREE.format(A), OSTREE.format(of))
    before = md.read_grubenv(pc.env)
    assert pc.run() == chosen
    assert md.read_grubenv(pc.env) == {**before, "tgos_start_measured": "silent", "next_entry": chosen}
    data = pc.env.read_bytes()
    assert data == md.render_grubenv({**before, "tgos_start_measured": "silent", "next_entry": chosen}) and len(data) == 1024


def test_it_is_written_in_place(pc):
    """GRUB writes the same blocks of the disk later (save_env), and no moment may leave another size: no new file, no truncation."""
    inode = pc.env.stat().st_ino
    pc.run()
    assert pc.env.stat().st_ino == inode


@pytest.mark.parametrize("menu", ["as it is", "of the other folder"])
def test_a_whole_file_is_never_emptied_before_it_is_written(pc, menu):
    """A power loss in between would leave GRUB no environment, or no menu of General mode. With -C bash refuses to empty a file that is there (`>`), and writes over it as before
    (`1<>`). The control: a damaged environment is written as a new one, and that is refused."""
    pc.shell = ["-C"]
    if menu != "as it is":                                              # a power loss between ostree's menu and TGOS's (general_entry)
        pc.menu.write_text(pc.menu.read_text().replace("/ostree/boot.1/", "/ostree/boot.0/"))
    before = pc.menu.read_text()
    assert pc.run() == "tgos-general-0"
    assert (pc.menu.read_text() == before) == (menu == "as it is") and len(pc.menu.read_text()) == len(before)
    pc.env.write_bytes(b"\0" * 1024)
    assert pc.run() == ""
    pc.shell = []
    assert pc.run() == "tgos-general-0"


@pytest.mark.parametrize("result, status", [("signal", "KILL"), ("signal", "SEGV"), ("core-dump", "ABRT"), ("timeout", "TERM"), ("watchdog", "ABRT"), ("oom-kill", "KILL"),
                                            ("resources", ""), ("exit-code", "0"), ("exit-code", "203")])
def test_every_way_to_fail_ends_the_same(pc, result, status):
    """systemd restarts the PC after each of them (FailureAction=), so each needs the way out: a program that hung or was killed, one that could not be started, and
    `exit-code` with 0, where the program ended well and a later line of the unit did not. Only 3 is somebody else's (INIT_MISSING), and a signal has no number there."""
    assert pc.run(result, status) == "tgos-general-0"
    assert "The PC restarts in 30 seconds." in pc.read("screen")


def test_the_disk_with_boot_is_mounted_for_the_moment_only(pc):
    pc.run()
    calls = pc.read("calls").splitlines()
    assert calls[0] == f"mount -o nosuid\\,nodev\\,noexec {pc.disks / UUID} {pc.at}" and calls[1] == f"umount {pc.at}", calls


@pytest.mark.parametrize("fstab, found", [
    (f"# /boot was on another disk\nUUID={UUID} /boot ext4 defaults 1 2\nUUID=1 /home btrfs x 0 0\n", True),
    (f"UUID={UUID}\t/boot\text4\tdefaults\t1\t2\n# /boot is above\n", True),
    ("UUID=1-2 / btrfs x 0 0\n", False), ("LABEL=boot /boot ext4 defaults 1 2\n", False), ("UUID=../../x /boot ext4 defaults 1 2\n", False), ("", False), (None, False)])
def test_an_installation_without_the_kernels_word_is_found_in_its_fstab(pc, fstab, found):
    """What the installer writes; `bootc install` writes boot= on the kernel's command line instead."""
    pc.cmdline = pc.cmdline.replace(f"boot=UUID={UUID} ", "")
    pc.fstab = fstab
    assert pc.run() == ("tgos-general-0" if found else "")
    assert ("choose General mode in the boot menu" in pc.read("screen")) is not found


def test_a_disk_that_comes_late_is_waited_for_and_one_that_never_comes_is_not_for_long(pc):
    (pc.disks / UUID).unlink()
    assert pc.run() == ""
    waits = [c for c in pc.read("calls").splitlines() if c == "sleep 1"]
    assert len(waits) == 30 + 30                                      # an internal disk on a slow PC took more than ten (E-901)
    pc.stand_in("sleep", f"touch {pc.disks / UUID}")
    assert pc.run() == "tgos-general-0"


def installed_from_the_iso(pc: PC, locked: bool = False) -> Path:
    """The kernel's line that TGOS's installer leaves (evidence/**/tgos-iso-install.txt), in the start of a PC with two disks. Nothing names /boot."""
    for name, number in (("sda1", 1), ("sda2", 2), ("sda3", 3)):
        pc.partition("sda", name, number)
    pc.partition("nvme0n1", "nvme0n1p1", 1)
    boot = pc.partition("nvme0n1", "nvme0n1p2", 2, UUID)
    pc.partition("nvme0n1", "nvme0n1p3", 3, LOCKED if locked else SYSTEM)
    options = (f"{OSTREE.format(A)} lockdown=integrity tgos.mode=protected rhgb quiet root=UUID={SYSTEM} "
               + (f"rd.luks.uuid=luks-{LOCKED} " if locked else "") + "vconsole.keymap=us rootflags=subvol=root rw")
    pc.cmdline = f"BOOT_IMAGE=(hd1,gpt2)/boot/ostree/default-{A}/vmlinuz-7.3.9 {options}"
    for n, of in ((2, A), (1, B)):                                      # ostree= is the first word there: the first repair wanted a space before it, and did nothing on such a PC
        (pc.boot / f"loader.0/entries/ostree-{n}.conf").write_text(f"title TGOS {n}\nversion {n}\noptions {options.replace(A, of)}\nlinux /vmlinuz\n")
    return boot


@pytest.mark.parametrize("place", ["first", "in the middle", "last"])
@pytest.mark.parametrize("known", [True, False])
def test_the_word_of_the_version_stands_anywhere_in_the_menu(pc, place, known):
    """Whether /boot is found by its menu, and whether the version before is found in it."""
    installed_from_the_iso(pc)
    for f, of in (("ostree-2.conf", A), ("ostree-1.conf", B)):
        words = [f"root=UUID={SYSTEM}", "tgos.mode=protected", "rw"]
        words.insert({"first": 0, "last": 3}.get(place, 1), OSTREE.format(of))
        (pc.boot / f"loader.0/entries/{f}").write_text(f"title TGOS\nversion {f[7]}\noptions {' '.join(words)}\n")
    pc.env.write_bytes(md.render_grubenv({"tgos_start_measured": B if known else "", "boot_counter": "3", "boot_success": "0", "tgos_counted": f"sha256:{A}"}))
    assert pc.run() == ("" if known else "tgos-general-0")
    assert ("TGOS tries this version again" in pc.read("screen")) is known


@pytest.mark.parametrize("locked", [False, True])
def test_the_barrier_fails_before_the_system_is_mounted_and_boot_is_found_beside_it(pc, locked):
    """Review of D-460: a chip that refuses stops the start at systemd's barrier, where an installation from the ISO has neither boot= nor an fstab yet. GRUB's word for the
    partition and the disk with the system name it, also when that disk is still encrypted. It is looked at without a write first, and no other partition is."""
    pc.chip = True
    boot = installed_from_the_iso(pc, locked)
    assert pc.run() == "tgos-general-0" and "TGOS starts in General mode instead" in pc.read("screen")
    done = [c for c in pc.read("calls").splitlines() if c.startswith(("mount", "umount", "blockdev"))]
    assert done == [f"blockdev --setro {boot}", f"mount -t ext4 -o ro\\,noload\\,nosuid\\,nodev\\,noexec {boot} {pc.at}", f"umount {pc.at}", f"blockdev --setrw {boot}",
                    f"mount -o nosuid\\,nodev\\,noexec {boot} {pc.at}", f"umount {pc.at}"]


@pytest.mark.parametrize("line", ["LABEL=boot /boot ext4 defaults 1 2\n", "UUID=0000-0000 /boot ext4 defaults 1 2\n"])
def test_a_boot_that_the_system_names_in_a_way_that_leads_nowhere_is_found_beside_it(pc, line):
    """The attack on D-460: GRUB's own word was not looked at anymore when /etc/fstab had a line for /boot."""
    installed_from_the_iso(pc)
    pc.fstab = line
    assert pc.run() == "tgos-general-0"


def test_every_encrypted_disk_is_looked_at_and_only_the_one_with_boot_is_written_to(pc):
    """Second review of D-460: the data disk of a PC can be encrypted too, and its word can stand first. A partition with the same number is there as well, of another system."""
    boot = installed_from_the_iso(pc, locked=True)
    other = pc.partition("sdb", "sdb2", 2)
    pc.partition("sdb", "sdb4", 4, OTHER_LOCKED)
    pc.cmdline = pc.cmdline.replace("rd.luks.uuid=", f"rd.luks.uuid=luks-{OTHER_LOCKED} rd.luks.uuid=", 1)
    menu = pc.boot / "loader.0/entries"
    shown = pc.root / "entries"
    pc.stand_in("mount", f'case "$*" in *{other}*) mv {menu} {shown} ;; *) [ ! -d {shown} ] || mv {shown} {menu} ;; esac; rmdir "${{!#}}" && ln -s {pc.boot} "${{!#}}"')           # what lies on each of the two
    assert pc.run() == "tgos-general-0"
    done = [c for c in pc.read("calls").splitlines() if c.startswith(("mount", "umount", "blockdev"))]
    assert done[:4] == [f"blockdev --setro {other}", f"mount -t ext4 -o ro\\,noload\\,nosuid\\,nodev\\,noexec {other} {pc.at}", f"umount {pc.at}", f"blockdev --setrw {other}"]
    assert not [c for c in done[4:] if str(other) in c] and done[-2] == f"mount -o nosuid\\,nodev\\,noexec {boot} {pc.at}"


def test_the_system_is_looked_for_on_its_own_disk_too_where_another_one_is_encrypted(pc):
    """Third review of D-460: only the data disk is encrypted, and its word on the kernel's line hid the system's own disk."""
    boot = installed_from_the_iso(pc)
    pc.partition("sdb", "sdb1", 1, OTHER_LOCKED)
    pc.cmdline += f" rd.luks.uuid=luks-{OTHER_LOCKED}"
    assert pc.run() == "tgos-general-0" and f"mount -o nosuid\\,nodev\\,noexec {boot} {pc.at}" in pc.read("calls")


def test_all_disks_together_are_waited_for_no_longer_than_one(pc):
    installed_from_the_iso(pc, locked=True)
    for u in (LOCKED, OTHER_LOCKED):
        (pc.disks / u).unlink(missing_ok=True)
    pc.cmdline = pc.cmdline.replace("rd.luks.uuid=", f"rd.luks.uuid=luks-{OTHER_LOCKED} rd.luks.uuid=", 1)
    assert pc.run() == "" and pc.read("calls").splitlines().count("sleep 1") == 30 + 30


def test_its_own_boot_is_known_by_its_menu_also_where_general_mode_is_not_in_it(pc):
    """Second review of D-460: at the very first start after an installation from the ISO, no General mode entry is written yet. The message sent the player to one."""
    installed_from_the_iso(pc)
    pc.menu.unlink()
    before = md.read_grubenv(pc.env)
    assert pc.run() == "" and md.read_grubenv(pc.env) == before | A_MINUTE and "Then choose another entry in the boot menu." in pc.read("screen")


@pytest.mark.parametrize("program", ["blockdev", "umount"])
def test_a_partition_that_cannot_be_made_read_only_first_is_left_alone(pc, program):
    installed_from_the_iso(pc)
    pc.stand_in(program, "exit 1")
    before = pc.env.read_bytes()
    assert pc.run() == "" and pc.env.read_bytes() == before
    calls = [c for c in pc.read("calls").splitlines() if c.startswith("mount ")]
    assert not [c for c in calls if "ro\\,noload" not in c] and len(calls) == (program == "umount")


@pytest.mark.parametrize("what", ["another system's partition", "the same version of another PC", "a longer word", "a title that says it", "no such partition", "GRUB says nothing", "a disk without partitions", "the system never comes", "not an ext4 file system"])
def test_a_partition_that_is_not_tgos_own_boot_is_never_written_to(pc, what):
    installed_from_the_iso(pc)
    if what == "another system's partition":                            # another TGOS or Bazzite, whose /boot has the same number
        for f in (*(pc.boot / "loader.0/entries").iterdir(), pc.menu):
            f.write_text(f.read_text().replace(A, "c" * 64))
    elif what == "the same version of another PC":                      # ostree= is the same on each
        for f in (pc.boot / "loader.0/entries").iterdir():
            f.write_text(f.read_text().replace(SYSTEM, LOCKED))
    elif what == "a longer word":
        (f := pc.boot / "loader.0/entries/ostree-2.conf").write_text(f.read_text().replace(f"{A}/0 ", f"{A}/01 "))
    elif what == "a title that says it":
        (f := pc.boot / "loader.0/entries/ostree-2.conf").write_text(f"title options {OSTREE.format(A)}\n")
    elif what == "no such partition":
        pc.cmdline = pc.cmdline.replace("gpt2", "gpt7")
    elif what == "GRUB says nothing":
        pc.cmdline = pc.cmdline.split(" ", 1)[1]
    elif what == "a disk without partitions":
        (pc.block / "nvme0n1p3").unlink()
    elif what == "the system never comes":
        (pc.disks / SYSTEM).unlink()
    else:
        pc.stand_in("mount", "exit 32")
    before = pc.env.read_bytes()
    pc.run()
    assert pc.env.read_bytes() == before and "Then choose General mode in the boot menu." in pc.read("screen")
    assert not [c for c in pc.read("calls").splitlines() if c.startswith("mount ") and "ro\\,noload" not in c]


# --- what it leaves alone ---------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("result, status", [("success", "0"), (None, "")])
def test_after_a_success_it_does_nothing(pc, result, status):
    """systemd runs ExecStopPost= after a good start too, at the switch to the system."""
    before = pc.env.read_bytes()
    pc.run(result, status)
    assert pc.env.read_bytes() == before and not pc.read("calls") + pc.read("screen") + pc.read("kmsg")


def test_a_system_whose_init_does_not_open_is_left_to_grubs_count(pc):
    """KI-152: General mode would run the same broken system. The status is the one that tgos-measure-deployment ends with."""
    assert pc.run(status="3") == "" and not pc.read("calls")
    assert "        exit 3  " in (PIN / "tgos-measure-deployment.sh").read_text() and "\nINIT_MISSING=3 " in SCRIPT.read_text()


@pytest.mark.parametrize("chip", [False, True])
@pytest.mark.parametrize("name", [f"sha256:{A}", "unnamed", f"running:sha256:{A}"])
@pytest.mark.parametrize("count", ["3", "1", "0"])                    # GRUB takes one off before the start; at 0 it begins the next one with the version before
def test_a_version_that_never_recorded_a_start_waits_for_the_end_of_grubs_count(pc, count, name, chip):
    """An update whose kernel has no driver for this chip looks like a chip that gives no answer. The version is the reason then, and at the end of the count GRUB starts
    the previous one, where Protected Gaming Mode works (D-112; review of D-460). Each of these starts says so, for ten seconds. Third review: its first start can have been a General one,
    which passes greenboot's check, so the count of a version that runs ("running:") is no proof that this one can record a start."""
    pc.chip = chip
    before = {"boot_counter": count, "tgos_start_measured": B, "boot_success": "0", "tgos_counted": name}
    pc.env.write_bytes(md.render_grubenv(before))
    assert pc.run() == "" and md.read_grubenv(pc.env) == {**before, "tgos_count_seen": f"{A}:{count}"}
    then = "TGOS goes back to the version that worked before." if count == "0" else "TGOS tries this version again. If that doesn't help, it goes back by itself."
    assert pc.read("screen") == f"\n{REFUSED if chip else SILENT}\n{then}\nThe PC restarts in 10 seconds.\n"
    assert pc.read("calls").splitlines().count("sleep 1") == 10


@pytest.mark.parametrize("chip", [False, True])
@pytest.mark.parametrize("measured", [None, "refused", "silent", "again:", "again", "", "c" * 64, B[:63], f"again:{'c' * 64}"])
def test_an_update_is_not_left_to_the_count_where_the_version_before_recorded_no_start(pc, chip, measured):
    """Second review of D-460. The count ends in the version before. If that is 0.1.10, it restarts without end on a PC with a silent chip: this update is the way out. And a chip
    that refuses in every version would throw out every update. Third review: the word outlived the version that wrote it (c...), which `tgos-updates back` to 0.1.10 had taken out of the menu."""
    pc.chip = chip
    env = {"boot_counter": "3", "boot_success": "0", "tgos_counted": f"sha256:{B}"} | ({"tgos_start_measured": measured} if measured is not None else {})
    pc.env.write_bytes(md.render_grubenv(env))
    assert pc.run() == "tgos-general-0" and md.read_grubenv(pc.env) == {**env, "boot_counter": "4", "tgos_start_measured": "refused" if chip else "silent", "next_entry": "tgos-general-0"}


@pytest.mark.parametrize("count, then", [("0", "1"), ("3", "4"), ("-1", "-1"), ("3x", "3x"), ("", "")])
def test_a_start_that_ends_for_the_chip_is_not_counted_against_the_version(pc, count, then):
    """Third review of D-460: with a chip that refuses every time, each session took two starts off GRUB's count, so two sessions that were cut before the check ended in the version before, which can be 0.1.10."""
    pc.env.write_bytes(md.render_grubenv({"boot_counter": count, "boot_success": "0"}))
    assert pc.run() == "tgos-general-0" and md.read_grubenv(pc.env)["boot_counter"] == then


def test_an_update_that_never_reached_the_menu_is_not_waited_for(pc):
    """The count starts just before ostree writes the update's entry. After a power loss in between, the one version there is would be counted, and the end of the count is GRUB's second
    entry, the firmware's settings, at every start from then on (D-176)."""
    (pc.boot / "loader/entries/ostree-1.conf").unlink()
    pc.env.write_bytes(md.render_grubenv({"tgos_start_measured": B, "boot_counter": "3", "boot_success": "0", "tgos_counted": f"sha256:{B}"}))
    assert pc.run() == "tgos-general-0"


@pytest.mark.parametrize("numbers, waits", [((2, 1), True), ((10, 9), True), ((3, 1, 2), False), ((3, 2, 1), True), ((3, None, 1), False)])
def test_the_count_ends_in_the_second_entry_of_the_menu(pc, numbers, waits):
    """GRUB sorts by the number that ostree gives each version, not by the name of its file. A version that was kept (`ostree admin pin`) is a third entry."""
    folder = pc.boot / "loader.0/entries"
    for old in folder.iterdir():
        old.unlink()
    for name, of, number in zip("xzy", (A, B, "d" * 64), numbers):
        (folder / f"{name}.conf").write_text(f"title TGOS\n{f'version {number}' if number else 'version 7.2-x'}\noptions root=UUID=x rw {OSTREE.format(of)} tgos.mode=protected\n")
    pc.env.write_bytes(md.render_grubenv({"tgos_start_measured": B, "boot_counter": "3", "boot_success": "0", "tgos_counted": f"sha256:{A}"}))
    assert pc.run() == ("" if waits else "tgos-general-0")


def test_the_version_before_does_not_wait_for_a_count_that_ends_in_itself(pc):
    """Its own start is the second entry of the menu, chosen there by hand: the update has recorded one, and GRUB's count would lead back here."""
    pc.cmdline = pc.cmdline.replace(OSTREE.format(A), OSTREE.format(B))
    pc.env.write_bytes(md.render_grubenv({"tgos_start_measured": A, "boot_counter": "-1", "boot_success": "0", "tgos_counted": f"sha256:{A}"}))
    assert pc.run() == "tgos-general-1"


@pytest.mark.parametrize("chip", [False, True])
@pytest.mark.parametrize("env, going, then", [({}, "", None), ({"boot_counter": "2", "tgos_counted": f"running:sha256:{A}"}, "2", "3"), ({"boot_counter": "0", "tgos_counted": f"running:sha256:{A}"}, "0", "1"),
                                              ({"boot_counter": "2"}, "", "3")])
@pytest.mark.parametrize("of", [B, C])
@pytest.mark.parametrize("measured", [A, B, C, f"{A},{B}", f"again:{A}", f"again:{A},{C}"])
def test_a_version_that_was_picked_by_hand_gives_way_to_the_first_one_of_the_menu(pc, chip, env, going, then, of, measured):
    """GRUB starts the first entry next, by itself. General mode of the version that could not be measured would have made it the first one. The count is as it was before that start, which said
    nothing of the version that it counts (D-430). Fifth review of D-460: a picked third line said "TGOS tries this version again". A second time in a row it is General mode of the picked one: nothing goes round."""
    three_lines(pc)
    pc.chip, pc.cmdline = chip, pc.cmdline.replace(OSTREE.format(A), OSTREE.format(of))
    pc.env.write_bytes(md.render_grubenv(before := {"tgos_start_measured": measured, "boot_success": "0", **env}))
    after = before | {"tgos_count_seen": f"{of}:{going}"} | ({"boot_counter": then} if then else {})
    assert pc.run() == "" and md.read_grubenv(pc.env) == after
    assert pc.read("screen") == f"\n{REFUSED if chip else SILENT}\nTGOS goes back to the version that it normally starts.\nThe PC restarts in 10 seconds.\n"
    pc.env.write_bytes(md.render_grubenv(after | env))                   # GRUB takes one off again
    assert pc.run() == f"tgos-general-{1 if of == B else 2}" and md.read_grubenv(pc.env).get("boot_counter") == then


def three_lines(pc):
    """A third version in the menu, below the two others: `ostree admin pin`."""
    folder = pc.boot / "loader.0/entries"
    texts = [(folder / f"ostree-{n}.conf").read_text() for n in (2, 1)]
    for n, text in zip((3, 2, 1), (*texts, texts[1].replace(B, C))):
        (folder / f"ostree-{n}.conf").write_text(re.sub("^version .*", f"version {n}", text, flags=re.M))
    more = be.blocks_entries(pc.menu.read_text())
    assert [g["id"] for g in more] == ["tgos-general-0", "tgos-general-1"]
    text = pc.menu.read_text()
    second = text[text.index("menuentry", text.index("tgos-general-0")):text.rindex("}") + 2]
    pc.menu.write_text(text.replace(second, second + second.replace(B, C).replace("tgos-general-1", "tgos-general-2")))


@pytest.mark.parametrize("measured, waits", [(f"{B},{C}", True), (f"{C},{B}", True), (f"again:{C},{B}", True), (C, False), (f"{A},{B}", False), (f"{B},", True), (f"{B},{A}", False)])
def test_every_version_that_recorded_a_start_counts(pc, measured, waits):
    """The attack on D-460: only the last one was noted. An older version that was started once by hand took the place of the newer one, which then counted as one that never recorded a start: with a chip that failed right
    after that, the PC left it for the older one."""
    three_lines(pc)
    pc.env.write_bytes(md.render_grubenv({"tgos_start_measured": measured, "boot_counter": "2", "boot_success": "0", "tgos_counted": f"sha256:{A}"}))
    pc.run()
    assert ("TGOS tries this version again" in pc.read("screen")) is waits
    assert ("TGOS tries one more time" in pc.read("screen")) is (A in measured)
    assert md.read_grubenv(pc.env)["tgos_start_measured"] == (measured if waits else f"again:{measured}" if A in measured else "silent")


@pytest.mark.parametrize("chip", [False, True])
@pytest.mark.parametrize("name, measured", [(f"running:sha256:{A}", "refused"), ("", B), (None, B), (f"running:sha256:{A}", f"again:{A}")])
@pytest.mark.parametrize("order", [1, -1])
def test_no_other_count_is_waited_for(pc, chip, name, measured, order):
    """TGOS counts each start of a version that works, too (D-135, D-176). The chip is the reason then, and the previous version may have no way out of its own: 0.1.10 restarts
    without end. A count without a name is greenboot's, after a check that failed; on a PC with one version its end is the firmware's settings (KI-227)."""
    pc.chip = chip
    env = {"boot_counter": "3", "boot_success": "0", "tgos_start_measured": measured} | ({"tgos_counted": name} if name is not None else {})
    pc.env.write_bytes(md.render_grubenv(dict(list(env.items())[::order])))
    assert pc.run() == "tgos-general-0" and md.read_grubenv(pc.env) == {**env, "boot_counter": "4", "tgos_start_measured": "refused" if chip else "silent", "next_entry": "tgos-general-0"}


@pytest.mark.parametrize("env", [{}, {"boot_counter": "-1"}, {"boot_counter": "-2"}, {"boot_counter": "-1", "tgos_counted": f"sha256:{A}", "tgos_start_measured": "silent"}, {"tgos_start_measured": B},
                                 {"next_entry": "", "tgos_start_measured": "refused"}])
def test_a_chip_that_refuses_ends_in_general_mode_when_nothing_leads_elsewhere(pc, env):
    pc.chip = True
    pc.env.write_bytes(md.render_grubenv({**env, "boot_success": "0"}))
    assert pc.run() == "tgos-general-0" and pc.read("screen").strip().startswith(REFUSED)
    assert pc.env.read_bytes().count(b"next_entry=") == pc.env.read_bytes().count(b"tgos_start_measured=") == 1          # GRUB leaves an empty one after each chosen start


# --- one more try ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("chip", [False, True])
@pytest.mark.parametrize("counting", [{}, {"boot_counter": "2", "tgos_counted": f"running:sha256:{A}"}, {"boot_counter": "-1"}])
def test_a_version_that_recorded_its_last_start_tries_once_more(pc, chip, counting):
    """The attack on D-460: one measurement that failed put a sound PC into General mode, where a plain restart had always tried again. The first one only says so, for ten seconds; the second one in a row ends in
    General mode, so there is no round."""
    pc.chip = chip
    env = {"boot_success": "0", "next_entry": "", **counting}
    pc.env.write_bytes(md.render_grubenv({**env, "tgos_start_measured": A}))
    after = {k: "3" if v == "2" else v for k, v in env.items() if k != "next_entry"}
    assert pc.run() == "" and md.read_grubenv(pc.env) == after | {"tgos_start_measured": f"again:{A}"}
    assert pc.read("screen") == f"\n{REFUSED if chip else SILENT}\nTGOS tries one more time.\nThe PC restarts in 10 seconds.\n"
    assert pc.run() == "tgos-general-0" and md.read_grubenv(pc.env)["tgos_start_measured"] == ("refused" if chip else "silent")


@pytest.mark.parametrize("measured, count", [(A, "0"), ("silent", "-1"), (f"again:{A}", "2")])
def test_no_second_try_where_grub_would_start_another_version_or_there_was_one(pc, measured, count):
    pc.env.write_bytes(md.render_grubenv({"boot_success": "0", "boot_counter": count, "tgos_counted": f"running:sha256:{A}", "tgos_start_measured": measured}))
    assert pc.run() == "tgos-general-0"


# --- a power loss while the boot menu was written ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("of, chosen", [(A, "tgos-general-0"), (B, "tgos-general-1")])
@pytest.mark.parametrize("now, then", [("1", "0"), ("0", "1")])
def test_an_entry_of_the_menu_before_gets_the_name_that_ostrees_folder_has_now(pc, of, chosen, now, then):
    """Third review of D-460: ostree gives its folder the other of two names with each writing of the menu, and TGOS writes its entries right after it. After a power loss in between every one of them led nowhere,
    so a PC whose chip gives no answer restarted without end. One digit is written, in place."""
    word = OSTREE.format(of).replace("boot.1", f"boot.{now}")
    pc.cmdline = pc.cmdline.replace(OSTREE.format(A), word)
    pc.menu.write_text(pc.menu.read_text().replace("/ostree/boot.1/", f"/ostree/boot.{then}/") + "# more, without an end of line")
    before, inode = pc.menu.read_bytes(), pc.menu.stat().st_ino
    assert pc.run() == chosen
    after = pc.menu.read_bytes()
    assert len(after) == len(before) and [(a, b) for a, b in zip(before, after) if a != b] == [(ord(then), ord(now))] and pc.menu.stat().st_ino == inode
    held = {g["id"]: g for g in be.blocks_entries(after.decode())}
    assert word.encode() in after and chosen in held
    assert after.decode().split(f"--id {chosen} ")[1].split("\n}")[0].count(word) == 1                # in the entry that is chosen


@pytest.mark.parametrize("what", ["a zero byte", "a link", "another folder of the same version", "no folder"])
def test_a_menu_that_is_not_as_tgos_wrote_it_stays_as_it_is(pc, what):
    text = pc.menu.read_text().replace("/ostree/boot.1/", "/ostree/boot.0/")
    if what == "another folder of the same version":
        text = text.replace(f"{A}/0", f"{A}/1")
    pc.menu.write_text(text + ("\0" if what == "a zero byte" else ""))
    if what == "a link":
        pc.menu.rename(pc.boot / "elsewhere")
        pc.menu.symlink_to(pc.boot / "elsewhere")
    elif what == "no folder":
        pc.cmdline = pc.cmdline.replace("/ostree/boot.1/", "/elsewhere/")
        for f in (pc.boot / "loader.0/entries").iterdir():
            f.write_text(f.read_text().replace("/ostree/boot.1/", "/elsewhere/"))
    before = pc.menu.read_bytes()
    assert pc.run() == "" and pc.menu.read_bytes() == before and "choose another entry" in pc.read("screen")


# --- when it cannot be written ----------------------------------------------------------------------------------------------------------
def spoil(pc: PC, how: str):
    text = pc.menu.read_text()
    if how == "no entry":
        pc.menu.unlink()
    elif how == "another version's entry":
        pc.menu.write_text(text.replace(A, "c" * 64))
    elif how == "a longer word":
        pc.menu.write_text(text.replace(f"{A}/0 ", f"{A}/01 "))
    elif how == "a strange id":
        pc.menu.write_text(text.replace("tgos-general-0", "tgos-general-0;x"))
    elif how == "no environment":
        pc.env.unlink()
    elif how == "a link":
        pc.env.rename(pc.boot / "elsewhere")
        pc.env.symlink_to(pc.boot / "elsewhere")
    elif how == "full":
        pc.env.write_bytes(md.render_grubenv({"x": "y" * 960}))
    elif how == "no mount":
        pc.stand_in("mount", "exit 32")
    elif how == "no umount":
        pc.stand_in("umount", "exit 32")


@pytest.mark.parametrize("how", ["no entry", "another version's entry", "a longer word", "a strange id", "no environment", "a link", "full", "no mount", "no umount"])
def test_what_cannot_be_chosen_is_asked_for(pc, how):
    spoil(pc, how)
    before = pc.env.read_bytes() if pc.env.exists() else None
    pc.run()
    none = how in ("no entry", "another version's entry", "a longer word", "a strange id")                                               # the menu has none for this version
    if none:
        assert pc.env.read_bytes() == md.render_grubenv(dict(line.split("=", 1) for line in before.decode().splitlines() if "=" in line and line[0] != "#") | A_MINUTE)
    elif how != "no umount":                                           # there nobody knows whether it reached the disk
        assert (pc.env.read_bytes() if pc.env.exists() else None) == before
    other = "another entry" if none else "General mode"
    assert pc.read("screen") == f"\n{SILENT}\nProtected Gaming Mode can't start without it.\nThe PC restarts in 30 seconds. Then choose {other} in the boot menu.\n"


@pytest.mark.parametrize("env", [{}, {"next_entry": "windows", "saved_entry": "1"}, {"boot_counter": "2", "boot_success": "0", "tgos_counted": f"sha256:{A}", "tgos_start_measured": f"again:{A}", "tgos_count_seen": f"{A}:3", "tgos_left": "x"},
                                 {"menu_show_once_timeout": "5", "boot_success": "1"}], ids=["nothing in it", "another system is chosen", "in a count", "a shorter time"])
def test_a_menu_without_general_mode_stands_for_a_minute(pc, env):
    """The attack on the joined state: TGOS in General mode with a chip that fails, `bootc switch` to Bazzite, and `bootc rollback`. TGOS had taken its General entry out of the menu when the PC went down into Bazzite. So every start
    ended here, wrote nothing, and the menu with the other system stood for one second. Everything that was in the environment stays."""
    pc.menu.unlink()
    pc.env.write_bytes(md.render_grubenv(env))
    for _ in range(3):
        assert pc.run() == env.get("next_entry", "") and "choose another entry in the boot menu" in pc.read("screen")
        assert md.read_grubenv(pc.env) == env | A_MINUTE and pc.env.stat().st_size == 1024
        pc.env.write_bytes(md.render_grubenv(env))                     # GRUB takes the word away


@pytest.mark.parametrize("damage, stays", [(lambda b: b"", False), (lambda b: bytes(1024), False), (lambda b: b[:900], True), (lambda b: b[:30], False), (lambda b: b"x" + b[1:], False), (lambda b: b"\xff" * 5000, False),
                                           (lambda b: b + b"#" * 1024, True)], ids=["empty", "zeroes", "cut in the filler", "cut in a line", "another first line", "too long and no text", "two blocks"])
def test_a_damaged_environment_is_made_whole(pc, damage, stays):
    """The attack on D-460: a power loss can damage it, GRUB then reads nothing from it, and nothing was chosen, at every start again. `tgos mode` makes it whole too, but no system runs here (E-760)."""
    pc.env.write_bytes(damage(md.render_grubenv({"boot_success": "0", "saved_entry": "0"})))
    inode, kept = pc.env.stat().st_ino, {"boot_success": "0", "saved_entry": "0"} if stays else {}
    assert pc.run() == "tgos-general-0"
    env = md.read_grubenv(pc.env)
    assert {k: v for k, v in env.items() if k in ("boot_success", "saved_entry")} == kept and env["tgos_start_measured"] == "silent"
    data = pc.env.read_bytes()
    assert len(data) in (1024, 2048) and data.startswith(md.SIGNATURE) and pc.env.stat().st_ino == inode
    pc.env.write_bytes(damage(md.render_grubenv({"boot_success": "0", "saved_entry": "0"})))
    pc.menu.unlink()                                                      # no General mode to choose: the menu still stands for a minute
    pc.run()
    assert md.read_grubenv(pc.env) == kept | A_MINUTE and pc.env.read_bytes().startswith(md.SIGNATURE)


@pytest.mark.parametrize("chip", [False, True])
@pytest.mark.parametrize("seen, count, waits", [(f"{A}:3", "3", False), (f"{A}:3", "2", True), (f"{B}:3", "3", True), ("3", "3", True), (f"{A}:0", "0", False), (f"{A}:1", "0", True)])
def test_a_grub_that_does_not_count_is_not_waited_for(pc, chip, seen, count, waits):
    """The attack on D-460: an old boot menu without greenboot's lines, or a GRUB that cannot write, leaves the number as it is. "TGOS tries this version again" came at every start, and neither the version before nor
    General mode ever did."""
    pc.chip = chip
    pc.env.write_bytes(md.render_grubenv({"tgos_start_measured": B, "boot_counter": count, "boot_success": "0", "tgos_counted": f"sha256:{A}", "tgos_count_seen": seen}))
    assert pc.run() == ("" if waits else "tgos-general-0")
    env = md.read_grubenv(pc.env)
    assert env.get("tgos_count_seen") == (f"{A}:{count}" if waits else None) and env["tgos_start_measured"] == (B if waits else "refused" if chip else "silent")


@pytest.mark.parametrize("count", ["1", "9", "10", "12", "99", "100"])
@pytest.mark.parametrize("recorded", [B, None])
def test_a_long_count_is_a_count_too(pc, count, recorded):
    """Fourth review of D-460: greenboot's setting can be 99 (GREENBOOT_MAX_BOOT_ATTEMPTS), and the count begins with one more. From ten on it was none for the program, so an update that cannot use the chip
    stayed in General mode for good."""
    pc.env.write_bytes(md.render_grubenv({"tgos_start_measured": recorded or "silent", "boot_counter": count, "boot_success": "0", "tgos_counted": f"sha256:{A}"}))
    assert pc.run() == ("" if recorded else "tgos-general-0")
    env = md.read_grubenv(pc.env)
    assert env["boot_counter"] == (count if recorded else str(int(count) + 1)) and env["tgos_start_measured"] == (recorded or "silent")
    assert ("TGOS tries this version again" in pc.read("screen")) == bool(recorded)


@pytest.mark.parametrize("made_by", ["grub2-mkconfig", "bootupd", None])
@pytest.mark.parametrize("counted", [f"sha256:{A}", f"running:sha256:{A}", None])
def test_a_count_that_has_ended_does_not_go_before_the_choice(pc, made_by, counted):
    """The attack on D-460: `ujust regenerate-grub`, and an old Bazzite's updates, make the boot menu with grub2-mkconfig. It reads the chosen entry first and lets the end of the count go over it (00_header, 08_fallback_counting).
    So the count gets one more start there, and what it ended for is noted as tgos-failed-updates notes it. In bootupd's menu the choice is read last, and the count stays as it is."""
    pc.cmdline = pc.cmdline.replace(OSTREE.format(A), OSTREE.format(B))
    if made_by:
        (pc.boot / "grub2/grub.cfg").write_text("### BEGIN /etc/grub.d/00_header ###\nset pager=1\n" if made_by == "grub2-mkconfig" else "# bootupd's\nsource $prefix/custom.cfg\n")
    env = {"boot_counter": "-1", "boot_success": "0"} | ({"tgos_counted": counted} if counted else {})
    pc.env.write_bytes(md.render_grubenv({**env, "tgos_start_measured": f"again:{B}", "tgos_left": "older"}))
    assert pc.run() == "tgos-general-1"
    after = md.read_grubenv(pc.env)
    if made_by == "grub2-mkconfig":
        assert after["boot_counter"] == "1" and after["tgos_left"] == (f"ended:{counted}" if counted else "older")
    else:
        assert after["boot_counter"] == "-1" and after["tgos_left"] == "older"


@pytest.mark.parametrize("room", [0, 1])
def test_the_longest_text_that_fits_is_written_and_one_letter_more_is_not(pc, room):
    line = len("tgos_start_measured=silent\nnext_entry=tgos-general-0\n")
    pc.env.write_bytes(md.render_grubenv({"x": "y" * (1024 - len(md.SIGNATURE) - len("x=\n") - line + room)}))
    assert pc.run() == ("" if room else "tgos-general-0")
    assert len(pc.env.read_bytes()) == 1024


# --- what it says -----------------------------------------------------------------------------------------------------------------------
def test_it_says_why_for_thirty_seconds(pc):
    pc.run()
    text = f"{SILENT}\nProtected Gaming Mode needs it, so TGOS starts in General mode instead.\nThe PC restarts in 30 seconds."
    assert pc.read("screen") == f"\n{text}\n"
    assert pc.read("kmsg") == f"<3>tgos-cannot-measure: {' '.join(text.splitlines())}\n"
    calls = pc.read("calls").splitlines()
    assert calls.count("sleep 1") == 30
    assert len([c for c in calls if c.startswith("plymouth display-message ") and "--text=" in c]) == 1          # once: the picture keeps it
    assert max(map(len, text.splitlines())) <= 80


def test_a_start_picture_that_comes_late_shows_it_too_and_none_does_no_harm(pc):
    pc.stand_in("plymouth", f"[ $(grep -c ^sleep {pc.calls}) -ge 4 ]")
    pc.run()
    calls = pc.read("calls").splitlines()
    said = [i for i, c in enumerate(calls) if c.startswith("plymouth display-message")]
    assert len(said) == 1 and calls[:said[0]].count("sleep 1") == 4
    pc.calls.unlink()
    pc.stand_in("plymouth", "exit 1")
    pc.run()
    assert "display-message" not in pc.read("calls") and pc.read("calls").count("sleep 1") == 30


def test_a_start_picture_that_hangs_does_not_hold_the_restart_up(pc):
    """Second review of D-460: five seconds for each try, thirty times, went over systemd's 90, and General mode's text stood there for as long. The wait is taken off the thirty."""
    pc.stand_in("timeout", "exit 137")                                   # what coreutils' timeout -s KILL says about a program that it had to end
    assert pc.run() == "tgos-general-0"
    calls = pc.read("calls").splitlines()
    tries, waits = len([c for c in calls if c.startswith("timeout -s KILL 5 plymouth")]), calls.count("sleep 1")
    assert tries == waits == 5 and 5 * tries + waits == 30


def test_without_any_word_of_a_chip_none_is_spoken_of(pc):
    """Second review of D-460: the program that records can end for another reason, also on a PC without a TPM. "Your BIOS says" was wrong there."""
    pc.table = False
    assert pc.run() == "tgos-general-0"
    said = pc.read("screen")
    assert said.startswith("\nTGOS couldn't record this start.\n") and "chip" not in said and "BIOS" not in said


def test_it_claims_no_chip_and_no_measurement():
    """Rule 2: nothing of it may be read as a result. It extends no PCR, and the words that a verifier reads are not in it."""
    text = SCRIPT.read_text()
    assert "pcrextend" not in text and not re.search(r"tgos-(deployment|posture|settings):", text)


# --- the units --------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["tgos-measure-deployment.service", "tgos-pcrphase-initrd.conf"])
def test_both_units_that_measure_run_it_after_they_failed(name):
    """ExecStopPost=, not OnFailure=: systemd counts the unit as failed, and lets the start go on or restarts, only when it has ended. FailureAction= stays the one of
    the unit itself (systemd's own for the barrier; tests/test_pin_initrd_scripts.py), and "-" keeps the script from changing the unit's result."""
    lines = (PIN / name).read_text().splitlines()
    assert lines.count("ExecStopPost=-/usr/libexec/tgos-cannot-measure") == 1 and "TimeoutStopSec=90" in lines
    assert not [x for x in lines if x.startswith(("OnFailure=", "FailureAction=")) and x != "FailureAction=reboot-force"]
    text = SCRIPT.read_text()
    longest = sum(int(re.search(rf"^{n}=(\d+)", text, re.M)[1]) for n in ("DEVICE_WAIT", "SHOWN"))
    assert longest + 2 * 5 + 20 <= 90                                  # the program's own waits, one plymouth that hangs, and a slow disk


def test_only_what_the_initrd_brings_is_run():
    """No path of the system is ever run or read, but for its fstab."""
    code = "\n".join(x for x in SCRIPT.read_text().splitlines() if not x.lstrip().startswith("#"))
    assert re.findall(r"/sysroot\S*", code) == ["/sysroot/etc/fstab"]
    setup = (PIN / "module-setup.sh").read_text()
    for program in ("sleep", "timeout", "mount", "umount", "blockdev", "plymouth"):
        assert re.search(rf"^\s+inst_multiple .*\b{program}\b", setup, re.M) and re.search(rf"^\s+for b in .*\b{program}\b", setup, re.M), program


# --- the running system: General mode stays while the chip gives no answer -----------------------------------------------------------------
def cmdline(tmp_path: Path, mode: str, of: str = CSUM0) -> Path:
    (tmp_path / "running").write_text(f"root=UUID=x {OSTREE.format(of)} tgos.mode={mode}\n")
    return tmp_path / "running"


def stay(system, tmp_path, mode="general", silent=True, table=True, of=CSUM0) -> list[str]:  # noqa: F811
    boot, sysroot, _ = system
    if not (boot / be.CUSTOM_CFG_REL).exists():
        be.regenerate(boot, sysroot, remount=lambda p: p)                # as tgos-bootentries.service does earlier in every start
    names = tmp_path / "TPM2-table"
    names.touch() if table else names.unlink(missing_ok=True)
    return md.after_check(boot, sysroot, cmdline(tmp_path, mode, of), remount=lambda p: p, silent=lambda: silent, table=names, chosen=tmp_path / "chosen")


def test_general_mode_stays_while_the_chip_gives_no_answer(system, tmp_path):  # noqa: F811
    boot, _, _ = system
    assert stay(system, tmp_path)
    assert md.read_grubenv(md.grubenv_path(boot))["next_entry"] == "tgos-general-0"
    assert stay(system, tmp_path) == []                                 # chosen already


@pytest.mark.parametrize("mode, silent", [("general", False), ("protected", True), ("unmarked", True)])
def test_a_chip_that_answers_or_another_start_ends_it(system, tmp_path, mode, silent):  # noqa: F811
    boot, _, _ = system
    assert stay(system, tmp_path, mode, silent) == []
    assert not {"next_entry", "tgos_start_measured"} & set(md.read_grubenv(md.grubenv_path(boot)))


def test_a_recorded_start_is_noted_once_and_nothing_else_is_noted(system, tmp_path):  # noqa: F811
    """The word on which an update's first starts are left to GRUB's count. A start that was not recorded never gets here in Protected Gaming Mode."""
    boot, _, _ = system
    path = md.grubenv_path(boot)
    for mode, silent, table in (("general", False, True), ("unmarked", False, True), ("protected", False, False), ("protected", True, True)):
        assert stay(system, tmp_path, mode, silent, table) == [] or mode == "general"
        assert "tgos_start_measured" not in md.read_grubenv(path), (mode, silent, table)
    path.write_bytes(md.render_grubenv({"boot_success": "1", "tgos_start_measured": f"again:{CSUM0}", "x": "1"}))
    assert "recorded this start" in stay(system, tmp_path, "protected", False)[-1]
    assert md.read_grubenv(path) == {"boot_success": "1", "tgos_start_measured": CSUM0, "x": "1"}
    assert stay(system, tmp_path, "protected", False) == []
    assert stay(system, tmp_path, "protected", False, of=CSUM1) and md.read_grubenv(path)["tgos_start_measured"] == f"{CSUM0},{CSUM1}"         # another version has done it too
    assert stay(system, tmp_path, "protected", False, of=CSUM1) == [] == stay(system, tmp_path, "protected", False)
    for was, of, then in ((f"{'c' * 64},{CSUM1}", CSUM0, f"{CSUM0},{CSUM1}"), ("silent", CSUM1, CSUM1), ("c" * 64, CSUM1, CSUM1), (f"{CSUM1},{CSUM0}", CSUM0, f"{CSUM0},{CSUM1}")):      # what is no longer in the menu goes
        path.write_bytes(md.render_grubenv({"tgos_start_measured": was}))
        assert stay(system, tmp_path, "protected", False, of=of) and md.read_grubenv(path)["tgos_start_measured"] == then


def test_three_versions_at_most_are_noted(system, tmp_path, monkeypatch):  # noqa: F811
    """GRUB's environment has 1024 bytes for all that greenboot and TGOS note there. The first lines of the menu are the ones that GRUB starts by itself."""
    boot, _, _ = system
    of = [c * 64 for c in "abcde"]
    monkeypatch.setattr(be, "status", lambda *_: {"up_to_date": True, "default_entries": [{"options": f"ostree=/ostree/boot.1/default/{c}/0"} for c in (of[0], of[0], *of[1:])]})
    path = md.grubenv_path(boot)
    for runs, then in ((4, "e"), (0, "ae"), (0, "ae"), (2, "ace"), (1, "abc"), (3, "abc")):
        md.after_check(boot, None, cmdline(tmp_path, "protected", of[runs]), remount=lambda p: p, silent=lambda: False, table=boot, chosen=tmp_path / "chosen")
        assert md.read_grubenv(path)["tgos_start_measured"] == ",".join(c * 64 for c in then), runs
    fullest = {"saved_entry": "0", "boot_success": "0", "boot_indeterminate": "0", "boot_counter": "100", "fallback": "1", "greenboot_next_deployment_id": f"sha256:{of[0]}", "tgos_counted": f"running:sha256:{of[0]}",
               "tgos_left": f"ended:running:sha256:{of[0]}", "tgos_picked": f"100,1,sha256:{of[0]}", "tgos_count_seen": f"{of[0]}:100", "tgos_start_measured": f"again:{','.join(of[:3])}", "next_entry": "tgos-general-10"}
    assert len(md.render_grubenv(fullest)) == 1024
    assert "tgos_start_measured=*) measured=" in SCRIPT.read_text() and md.MEASURED == "tgos_start_measured"


def test_a_new_count_does_not_begin_with_what_the_last_one_saw(tmp_path):
    """It begins with the same numbers, and the first start of it would be taken for one of a GRUB that doesn't count."""
    from softboot import program
    fu, asked = program(), []
    fu.run, fu.boot_writable, fu.GRUBENV = lambda cmd, timeout=30: asked.append(cmd) or "", lambda: True, tmp_path / "grubenv"
    fu.edit_env("set", "boot_counter=3")                                      # no file, and no note
    fu.GRUBENV.write_bytes(md.render_grubenv({"x": "tgos_count_seen=1"}))
    fu.edit_env("set", "boot_counter=2")
    fu.GRUBENV.write_bytes(md.render_grubenv({"tgos_count_seen": f"{A}:3"}))
    fu.edit_env("set", "boot_counter=4", "boot_success=0")
    fu.edit_env("set", "tgos_left=x")
    fu.edit_env("unset", "boot_counter")
    assert [c[2:] for c in asked if c[0] == "grub2-editenv"] == [["set", "boot_counter=3"], ["set", "boot_counter=2"], ["set", "boot_counter=4", "boot_success=0", "tgos_count_seen="], ["set", "tgos_left=x"], ["unset", "boot_counter"]]
    assert "tgos_count_seen=*) seen=" in SCRIPT.read_text() and fu.SEEN == "tgos_count_seen"


@pytest.mark.parametrize("noted, of, stays", [(CSUM1, CSUM0, False), (f"again:{CSUM1}", CSUM0, False), (CSUM0, CSUM0, True), ("silent", CSUM0, True), (None, CSUM0, True), ("", CSUM0, True), ("c" * 64, CSUM0, True), (CSUM1, CSUM1, True)])
def test_general_mode_does_not_stay_in_a_version_that_the_version_before_it_can_replace(system, tmp_path, noted, of, stays):  # noqa: F811
    """Third review of D-460: an update whose kernel cannot use the chip, and whose first start was a General one, chosen by the player. General mode stayed there for good: the version was never tried, never left,
    and nothing said that it was the reason. CSUM1 is the menu's second entry, where GRUB's count ends."""
    boot, _, _ = system
    path = md.grubenv_path(boot)
    path.write_bytes(md.render_grubenv({"tgos_start_measured": noted} if noted is not None else {}))
    said = stay(system, tmp_path, of=of)
    assert (md.read_grubenv(path).get("next_entry") == "tgos-general-0") is stays
    assert stays or "the next start tries Protected Gaming Mode" in said[-1]


@pytest.mark.parametrize("of", [A, B])
@pytest.mark.parametrize("noted", [A, B, C, "silent", "", f"again:{B}", f"{A},{B}", f"{C},{B}", f"{B},x"])
def test_the_start_and_the_system_agree_on_which_version_is_waited_for(pc, of, noted):
    """The same question is asked by two programs, in bash and in Python. If only one of them left the start to the count, the PC would try and choose in turns."""
    pc.cmdline = pc.cmdline.replace(OSTREE.format(A), OSTREE.format(of))
    entries = [{"options": (pc.boot / f"loader.0/entries/ostree-{n}.conf").read_text()} for n in (2, 1)]
    env = {"boot_counter": "2", "tgos_counted": "x", "tgos_start_measured": noted}
    pc.env.write_bytes(md.render_grubenv(env))
    pc.run()
    waited = "TGOS tries this version again" in pc.read("screen")
    assert waited is md.measured_before(entries, env, md.version_of(pc.cmdline)) and waited is (of == A and noted.endswith(B) and A not in noted)
    assert md.measured_before(entries[:1], env, md.version_of(pc.cmdline)) is False


def test_a_start_that_was_not_recorded_is_no_news_after_one_that_was_or_needed_no_record(system, tmp_path):  # noqa: F811
    """Third review of D-460: with the TPM switched off afterward, nothing took the word back, and every General start was told that the chip had not recorded the last one."""
    boot, _, _ = system
    path = md.grubenv_path(boot)
    sync = lambda mode: md.boot_sync(boot, cmdline(tmp_path, mode), remount=lambda p: p)  # noqa: E731
    for word in ("refused", "silent", "failed", f"again:{CSUM0}"):
        path.write_bytes(md.render_grubenv({"tgos_start_measured": word, "x": "1"}))
        assert sync("general") == [] and md.read_grubenv(path)["tgos_start_measured"] == word
        assert sync("protected") and md.read_grubenv(path) == {"x": "1"} | ({"tgos_start_measured": word[6:]} if CSUM0 in word else {})
    for noted in (CSUM1, f"{CSUM1},{CSUM0}"):
        path.write_bytes(md.render_grubenv({"tgos_start_measured": noted}))
        assert sync("protected") == [] and md.read_grubenv(path) == {"tgos_start_measured": noted}


def test_a_version_is_known_by_its_kernel_in_every_menu():
    assert md.version_of(f"root=UUID=x {OSTREE.format(A)} quiet") == md.version_of(f"ostree=/ostree/boot.0/default/{A}/1") == A
    for other in ("", "root=x", f"xostree=/ostree/boot.0/default/{A}/0", f"ostree=/ostree/boot.0/default/{A}", f"ostree=/ostree/boot.0/default/{A[:-1]}/0", "ostree=/ostree/deploy/default/deploy/x.0"):
        assert md.version_of(other) == "", other


# --- what is written for GRUB ------------------------------------------------------------------------------------------------------------
def test_what_grub_reads_is_on_the_disk_at_once(system, tmp_path, monkeypatch):  # noqa: F811
    """Third review of D-460: GRUB reads ext4 without its journal, where a new file is for about half a minute. After a power loss in it GRUB went by the old choice, or found the old menu (D-176)."""
    boot, sysroot, _ = system
    synced = []
    monkeypatch.setattr(be.subprocess, "run", lambda argv, **kw: synced.append((argv, (boot / "grub2" / Path(argv[-1]).name).read_bytes())))
    md.write_grubenv(boot / "grub2/grubenv", {"x": "1"}, remount=lambda p: p)
    be.regenerate(boot, sysroot, remount=lambda p: p)
    assert [(argv[:2], Path(argv[2]).name) for argv, _ in synced] == [(["sync", "-f"], "grubenv"), (["sync", "-f"], "custom.cfg")]
    assert b"x=1" in synced[0][1] and b"tgos-general-0" in synced[1][1]                      # after the file is there
    monkeypatch.setattr(be.subprocess, "run", lambda argv, **kw: (_ for _ in ()).throw(FileNotFoundError("sync")))
    md.write_grubenv(boot / "grub2/grubenv", {"x": "2"}, remount=lambda p: p)
    assert md.read_grubenv(boot / "grub2/grubenv") == {"x": "2"}


@pytest.mark.parametrize("fails", ["mkstemp", "fsync"])
def test_a_full_boot_does_not_stop_a_choice(tmp_path, monkeypatch, fails):
    """Third review of D-460: GRUB's environment keeps its size, so a /boot without room for a second file can take a new one in place, as GRUB writes it."""
    env, full, real = tmp_path / "grubenv", OSError(errno.ENOSPC, "No space left on device"), os.fsync
    env.write_bytes(md.render_grubenv({"x": "1"}))
    inode, tries = env.stat().st_ino, []

    def once(*a, **kw):
        tries.append(a)
        if fails == "mkstemp" or len(tries) == 1:
            raise full
        return real(*a, **kw)
    monkeypatch.setattr(*((be.tempfile, "mkstemp") if fails == "mkstemp" else (be.os, "fsync")), once)
    md.write_grubenv(env, {"x": "2"}, remount=lambda p: p)
    assert md.read_grubenv(env) == {"x": "2"} and env.stat().st_ino == inode and os.listdir(tmp_path) == ["grubenv"]
    if fails == "mkstemp":
        with pytest.raises(OSError):                                    # another size would leave a file that is half of each after a power loss
            be.atomic_write(env, b"short")
        assert md.read_grubenv(env) == {"x": "2"}
        full.errno = errno.EIO
        with pytest.raises(OSError):
            md.write_grubenv(env, {"x": "3"}, remount=lambda p: p)


def test_protected_gaming_mode_chosen_by_a_person_in_this_start_stays_chosen(system, tmp_path):  # noqa: F811
    """Second review of D-460: `tgos mode protected` before greenboot's check had passed was turned around by it. The command had promised the try."""
    boot, sysroot, _ = system
    chosen = tmp_path / "chosen"
    stay(system, tmp_path, "protected", True)                           # the menu's entries are there
    def choose(target, silent): return md.select(target, boot, sysroot, remount=lambda p: p, silent=lambda: silent, chosen=chosen)
    choose("protected", True)
    assert chosen.exists() and stay(system, tmp_path) == [] and "next_entry" not in md.read_grubenv(md.grubenv_path(boot))
    choose("general", True)
    assert not chosen.exists()
    choose("protected", False)                                          # the chip answers: nothing would turn it around
    assert not chosen.exists()
    assert "chosen=CHOSEN" in Path(md.__file__).read_text() and str(md.CHOSEN).startswith("/run/")       # gone with this start


def test_a_choice_of_a_person_stays(system, tmp_path):  # noqa: F811
    boot, _, _ = system
    path = md.grubenv_path(boot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(md.render_grubenv({"next_entry": "windows"}))
    assert stay(system, tmp_path) == [] and md.read_grubenv(path)["next_entry"] == "windows"


@pytest.mark.parametrize("table, chips, silent", [(True, None, True), (True, [], True), (True, ["tpmrm0"], False), (False, None, False), (False, [], False)])
def test_the_chip_is_silent_only_when_the_firmware_names_one(tmp_path, table, chips, silent):
    """No table: the PC has no TPM 2.0, or its switch is off. Then nothing is measured, the start goes on, and General mode has no part in it."""
    if table:
        (tmp_path / "TPM2").write_bytes(b"TPM2")
    if chips is not None:
        (tmp_path / "tpmrm").mkdir()
        for c in chips:
            (tmp_path / "tpmrm" / c).mkdir()
    assert md.chip_silent(tmp_path / "TPM2", tmp_path / "tpmrm") is silent
    assert md.chip_there(tmp_path / "tpmrm") is bool(chips)


def test_the_two_programs_look_at_the_same_places_and_use_the_same_word():
    text = SCRIPT.read_text()
    assert tuple(re.findall(r"\bstate=(\w+) text=", text)) == md.NOT_ONE
    assert f"TPM2_TABLE={md.TPM2_TABLE}\n" in text and re.search(rf"^CHIPS={md.TPM_DEVICES}\s", text, re.M)


def test_it_is_chosen_only_after_the_check_has_passed():
    """In GRUB a chosen entry goes before greenboot's way back (custom.cfg comes after 08_greenboot.cfg), so a start that fails must find none."""
    unit = (REPO / "image/files/usr/lib/systemd/system/tgos-count-after-check.service").read_text().splitlines()
    steps = [x for x in unit if x.startswith("ExecStart=")]
    assert steps == ["ExecStart=-/usr/libexec/tgos/tgos-failed-updates arm-next", "ExecStart=-/usr/bin/tgos mode --after-check"]
    assert "Requisite=greenboot-success.target" in unit
    others = [p for p in (REPO / "image/files/usr/lib/systemd").rglob("*") if p.is_file() and b"--after-check" in p.read_bytes()]
    assert [p.name for p in others] == ["tgos-count-after-check.service"]


def test_the_status_says_why_the_next_start_is_general_mode(system, tmp_path):  # noqa: F811
    boot, sysroot, _ = system
    stay(system, tmp_path)
    for silent, note in ((True, "The BIOS says this PC has a security chip (TPM), but it isn't answering. Protected Gaming Mode needs it. `ujust tgos-status` says what to do"), (False, "")):
        nxt = md.status(boot, sysroot, cmdline(tmp_path, "general"), silent=lambda s=silent: s)["next_boot"]
        assert (nxt["mode"], nxt["note"]) == ("general", note)


def test_the_status_says_why_this_start_was_general_mode_where_the_chip_refused(system, tmp_path, monkeypatch):  # noqa: F811
    """Second review of D-460: a chip that is there and refuses each measurement leads to General mode again and again, and nothing in the running system named it."""
    boot, sysroot, _ = system
    stay(system, tmp_path, "protected", False, table=False)
    path = md.grubenv_path(boot)
    path.parent.mkdir(parents=True, exist_ok=True)
    for noted, mode, silent, there, note in (("refused", "general", False, True, md.NOT_RECORDED), (CSUM0, "general", False, True, ""), (None, "general", False, True, ""), ("refused", "protected", False, True, ""),
                                             ("refused", "general", True, False, md.COMES_BACK.rstrip(".")), ("refused", "general", False, False, ""),      # the TPM is switched off by now
                                             ("silent", "general", False, True, md.NOT_RECORDED), ("failed", "general", False, True, md.NOT_RECORDED),       # there now, and too late at each start, for all that is known
                                             (f"again:{CSUM0}", "general", False, True, "")):
        path.write_bytes(md.render_grubenv({"tgos_start_measured": noted} if noted else {}))
        nxt = md.status(boot, sysroot, cmdline(tmp_path, mode), silent=lambda s=silent: s, there=lambda t=there: t)["next_boot"]
        assert (nxt["mode"], nxt["note"]) == ("protected", note), (noted, mode, silent)
        assert md.not_recorded(boot, cmdline(tmp_path, mode), lambda t=there: t) is (note == md.NOT_RECORDED)
        monkeypatch.setattr(md, "not_recorded", lambda boot, note=note: note == md.NOT_RECORDED)
        assert (md.NOT_RECORDED in md.select("protected", boot, sysroot, remount=lambda p: p, silent=lambda: False)["notes"][-1]) is (note == md.NOT_RECORDED)
        monkeypatch.undo()
    path.write_bytes(b"x")
    assert md.not_recorded(boot, cmdline(tmp_path, "general"), lambda: True) is False                     # and no error: the dashboard asks it


@pytest.mark.parametrize("silent", [True, False])
def test_the_command_itself_looks_at_the_chip(system, tmp_path, monkeypatch, capsys, silent):  # noqa: F811
    """Second review of D-460: `--after-check` could do nothing, or do --boot-sync's work, and every test stayed green, because each of them gave the answer about the chip itself."""
    from tgos import cli
    boot, sysroot, _ = system
    where = ["--boot", str(boot), "--sysroot", str(sysroot)]
    (tmp_path / "TPM2").touch()
    if not silent:
        (tmp_path / "tpmrm/tpmrm0").mkdir(parents=True)
    for name, there in (("TPM2_TABLE", "TPM2"), ("TPM_DEVICES", "tpmrm"), ("CHOSEN", "chosen")):
        monkeypatch.setattr(md, name, tmp_path / there)
    runs = ["general"]
    monkeypatch.setattr(md, "_read_cmdline", lambda path: f"root=UUID=x {OSTREE.format(CSUM0)} tgos.mode={runs[-1]}")
    monkeypatch.setattr(be, "is_readonly", lambda path: False)
    monkeypatch.setattr(md.os, "geteuid", lambda: 1000)
    assert cli.main(["mode", "--after-check", *where]) == 2 and "--after-check must run as root" in capsys.readouterr().err
    monkeypatch.setattr(md.os, "geteuid", lambda: 0)
    path = md.grubenv_path(boot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(md.render_grubenv({"next_entry": "", "saved_entry": "0"}))                              # as GRUB leaves it after a chosen start
    assert cli.main(["mode", "--after-check", *where]) == 0
    assert md.read_grubenv(path).get("next_entry") == ("tgos-general-0" if silent else "")
    said = capsys.readouterr().out
    assert ("so the next start is General mode again" in said) is silent
    assert cli.main(["mode", "status", *where]) == 0 and ("isn't answering" in capsys.readouterr().out) is silent
    assert cli.main(["mode", "protected", *where]) == 0 and (md.COMES_BACK in capsys.readouterr().out) is silent
    assert (tmp_path / "chosen").exists() is silent
    assert cli.main(["mode", "--after-check", *where]) == 0 and not md.read_grubenv(path).get("next_entry")          # a person has chosen
    runs.append("protected")
    assert cli.main(["mode", "--after-check", *where]) == 0 and (md.read_grubenv(path).get("tgos_start_measured") == CSUM0) is not silent


# --- the wait for the chip ----------------------------------------------------------------------------------------------------------------
def test_a_start_waits_ten_seconds_for_the_chip_in_both_halves():
    """systemd's own limit is 90 s in the initramfs, and applies again in the system. The same file for both, and for both names that tpm2.target waits for."""
    wait = (PIN / "tgos-tpm-wait.conf").read_text()
    assert [x for x in wait.splitlines() if x and not x.startswith("#")] == ["[Unit]", "JobRunningTimeoutSec=10"]
    from tgos.policy import initramfs
    for device in ("dev-tpm0", "dev-tpmrm0"):
        path = f"usr/lib/systemd/system/{device}.device.d/tgos-wait.conf"
        assert (REPO / "image/files" / path).read_text() == wait and initramfs.FILES[path] == ("tgos-tpm-wait.conf", None)


# --- what the player reads -------------------------------------------------------------------------------------------------
def test_the_check_of_the_chip_says_which_of_the_two_it_is():
    from test_firmware_advice import a_new_pc
    silent, off = (a_new_pc(tpm_silent=named)["TPM-1"] for named in (True, False))
    assert silent.status == off.status == "fail"                                   # a name in the firmware is no chip
    assert "Linux has none that programs can use" in silent.detail and "gives no answer" in silent.remediation and "BitLocker" in silent.remediation
    assert "names a TPM" not in off.detail and off.remediation.startswith("Enable the TPM 2.0")
    works = a_new_pc(tpm_silent=False, tpm_present=True, tpm_version=2)["TPM-1"]
    assert works.status == "pass" and "names a TPM" not in works.detail


@pytest.mark.parametrize("table, listed, usable, silent", [(True, False, False, True), (True, True, False, True), (True, True, True, False), (False, False, False, False)])
def test_everybody_calls_the_same_chip_silent(tmp_path, table, listed, usable, silent):
    """Review of D-460: a chip in the middle of a firmware update, or one that fails after its self-test, is /sys/class/tpm/tpm0 and answers nobody. The start and `tgos mode` called it silent, the
    dashboard told the player to turn it on."""
    from test_firmware_advice import WK
    from tgos.policy.checks import REMEDIATION, EvalContext, evaluate
    from tgos.status import collectors
    for name, there in (("firmware/acpi/tables/TPM2", table), ("class/tpm/tpm0", listed), ("class/tpmrm/tpmrm0", usable)):
        if there:
            (tmp_path / "sys" / name).mkdir(parents=True)
    if usable:
        (tmp_path / "sys/class/tpm/tpm0/tpm_version_major").write_text("2\n")
    rt = collectors.collect_runtime(str(tmp_path))
    assert rt.tpm_silent is md.chip_silent(tmp_path / "sys/firmware/acpi/tables/TPM2", tmp_path / "sys/class/tpmrm") is silent
    check = next(c for c in evaluate(None, rt, WK, EvalContext(mode="local")) if c.id == "TPM-1")
    assert check.status == ("pass" if usable else "fail") and (REMEDIATION["tpm_silent"] in check.remediation) is silent


def silent_pc(**state) -> dict:
    from test_why_game import status_by_tgos
    return status_by_tgos(**{"tpm_present": False, "tpm_version": None, "tpm_silent": True, "kexec_load_disabled": 0} | state)


def test_the_login_notice_says_why_the_pc_restarted():
    from tgos.dashboard import notice
    said = notice.notice_for(silent_pc())
    assert said.title == "No answer from the security chip (TPM)" and "uses General mode until the chip answers" in said.body and "restart the PC" not in said.body
    assert notice.notice_for(silent_pc(tpm_silent=False)).title != said.title               # no chip at all: a protected start goes on there


def test_what_a_start_that_the_chip_refused_leaves_is_told_everywhere(monkeypatch):
    """Second review of D-460: after a chip that is there had refused, the notice said "restart the PC: that takes you back to Protected Gaming Mode", and it did not."""
    from test_why_game import a_pc, entry as game, of, status_by_tgos
    from tgos import whygame
    from tgos.dashboard import notice
    status = a_pc("tgos-0.1.8-general", read=status_by_tgos)
    plain = notice.notice_for(status)
    assert plain.title == "This PC is in General (developer) mode"
    refused = {**status, "meta": {**status["meta"], "last_protected_start_not_recorded": True}}
    said = notice.notice_for(refused)
    assert said.title == "The security chip (TPM) didn't record the last start" and "shut the PC down completely, then switch it on" in said.body and "restart the PC" not in said.body
    assert notice.notice_for({**refused, "checks": [c for c in refused["checks"] if c["id"] != "PM-1"]}).title != said.title       # which mode this is, only the record says
    why, before = (of([game()], checks=whygame.read_checks(s, "b"))[0] for s in (refused, status))
    assert before.todo == [whygame.MODE_FIX] and why.todo == [whygame.TRY_AGAIN] and why.summary.endswith(whygame.TRY_AGAIN) and whygame.MODE_FIX not in why.summary
    protected = a_pc(read=status_by_tgos)
    assert whygame.read_checks({**protected, "meta": {**protected["meta"], "last_protected_start_not_recorded": True}}, "b").refused is False


def test_a_chip_that_failed_after_the_start_is_not_answered_with_a_restart():
    """Then the record of the start is still there, and with it the mode: "Restart the PC to get back to Protected Gaming Mode" stood above what to do about the chip."""
    from test_why_game import a_pc, entry as game, of
    from tgos import whygame
    why = of([game()], checks=a_pc("tgos-0.1.8-general", tpm_silent=True, tpm_present=False, tpm_version=None))[0]
    assert why.summary.startswith("The security chip (TPM) isn't answering.") and "General mode switches off" not in why.summary
    assert not [t for t in [why.summary, *why.todo] if whygame.MODE_FIX in t or whygame.TRY_AGAIN in t]
    assert why.todo[0].startswith(f"About {whygame.SHORT['TPM-1']}: ")                              # not "How to turn on": it may well be on


def test_the_dashboard_says_that_protected_gaming_mode_waits_for_the_chip():
    from test_dashboard_simple import everything, model
    from tgos.dashboard import simple
    view = simple.build(model(silent_pc()))
    said = everything(view)
    assert "It's off: it can't start without the security chip (TPM)." in said and "Shut the PC down completely, then start it again." in said
    assert view.button == "refresh"                                                                 # not a restart that comes back
    assert "it can't start without" not in everything(simple.build(model(silent_pc(tpm_silent=False))))


def test_a_game_that_closes_is_not_blamed_on_a_switch(monkeypatch):
    """Review of D-460: "The security chip (TPM) isn't on. You can turn it on yourself" stood in the desktop's notice, and its switch may well be on."""
    from test_why_game import entry as game, measured_by_tgos, of
    for more, lacks in (({}, "The security chip (TPM) isn't answering."),
                        ({"secure_boot_efivar": 0}, "The security chip (TPM) isn't answering, and Secure Boot isn't on."),
                        ({"secure_boot_efivar": 0, "dmar_or_ivrs_present": False, "iommu_groups": 0},
                         "The security chip (TPM) isn't answering, and Secure Boot and the memory protection (IOMMU) aren't on.")):
        silent, off = (of([game()], checks=measured_by_tgos(**{"tpm_present": False, "tpm_version": None, "tpm_silent": s, "kexec_load_disabled": 0, "lockdown": "none"} | more))[0]
                       for s in (True, False))
        assert silent.summary.startswith(lacks) and "turn" not in silent.summary, silent.summary
        assert "on yourself" in off.summary and "answering" not in off.summary


def test_the_list_of_games_sends_nobody_into_a_restart_that_comes_back(monkeypatch, tmp_path, capsys):
    """Each way to ask for it: only the text of --find was looked at before the second review of D-460."""
    from test_games_library import manifest, steam
    from tgos import cli, games, whygame
    manifest(steam(tmp_path), 77, "Fortnite")
    doc = yaml.safe_load((REPO / "data/games/games.yaml").read_text())
    doc["games"] = [g | {"steam_appid": 77} for g in doc["games"] if g["id"] == "fortnite"]          # the one whose advice names the mode, as if Steam had it
    (tmp_path / "games.yaml").write_text(yaml.safe_dump(doc))
    monkeypatch.setattr(games, "current_mode", lambda *a: "general")
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    (tmp_path / "TPM2").touch()
    for name, there in (("TPM2_TABLE", "TPM2"), ("TPM_DEVICES", "tpmrm")):
        monkeypatch.setattr(md, name, tmp_path / there)
    for silent, refused, says in ((True, False, games.NO_CHIP), (False, True, games.NOT_RECORDED), (False, False, "")):
        if not silent:
            (tmp_path / "tpmrm/tpmrm0").mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(whygame, "this_pcs_checks", lambda r=refused: (whygame.Checks([], [], [], {}, "general", refused=r), None))
        for how in ([], ["--find", "fortnite"], ["--json", "--all"], ["--json"], ["--find", "fortnite", "--json"]):
            assert cli.main(["games", "--games", str(tmp_path / "games.yaml"), "--home", str(tmp_path), *how]) == 0
            said = capsys.readouterr().out
            assert "Fortnite" in said and ("restart into Protected Gaming Mode" in said) is not (silent or refused), (how, says)
            for text in (games.NO_CHIP, games.NOT_RECORDED):
                assert (text in said) is (text == says and "--json" not in how), (how, says)


def test_the_last_lines_of_tgos_status_say_that_the_chip_refused(monkeypatch):
    from test_why_game import a_pc, status_by_tgos
    from tgos import cli
    status = a_pc("tgos-0.1.8-general", read=status_by_tgos)
    checks = [type("C", (), {"to_dict": lambda self, c=c: c})() for c in status["checks"]]
    for refused in (True, False):
        monkeypatch.setattr(md, "not_recorded", lambda r=refused: r)
        said = cli._in_short(checks, status["verdict"])
        assert said.startswith("The security chip (TPM) didn't record the last start" if refused else "This PC is in General (developer) mode") and "Click" not in said


def test_a_restart_into_protected_gaming_mode_says_that_it_may_come_back(system):  # noqa: F811
    boot, sysroot, _ = system
    for silent in (True, False):
        notes = " ".join(md.select("protected", boot, sysroot, remount=lambda p: p, silent=lambda s=silent: s)["notes"])
        assert "Protected Gaming Mode" in notes and (md.COMES_BACK in notes) is silent


def test_the_general_entries_are_made_new_after_each_passed_check(system, tmp_path):  # noqa: F811
    """Review of D-460: greenboot's way back in this session gives ostree's folder in every entry another name, and a session that ends with the reset button writes nothing."""
    boot, _, _ = system
    stay(system, tmp_path, "protected", False)
    menu = boot / "grub2/custom.cfg"
    good = menu.read_text()
    assert "tgos-general-0" in good
    for mode, silent in (("protected", False), ("general", False), ("general", True)):
        menu.write_text(good.replace("ostree=/ostree/boot.", "ostree=/ostree/boot.9"))
        assert "written anew" in stay(system, tmp_path, mode, silent)[0] and menu.read_text() == good
        assert not [n for n in stay(system, tmp_path, mode, silent) if "written anew" in n]
