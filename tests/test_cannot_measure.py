"""KI-535, D-460: a Protected Gaming Mode start that cannot be measured ends with a restart, and tgos-cannot-measure leads the PC out of the round.

The script is run as it is, with its fixed paths pointed into a folder of the test and stand-ins for mount, umount, plymouth, timeout and sleep. GRUB's
menu and environment are written by TGOS's own code (bootentries.py, mode.py), and what the script leaves is read by it, so the two cannot drift apart.
What systemd makes of the units, and the real disk, screen and GRUB, are the lab's: evidence/no-security-chip/."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from test_bootentries import system  # noqa: F401  (fixture)
from tgos import bootentries as be
from tgos import mode as md

REPO = Path(__file__).resolve().parents[1]
PIN = REPO / "image/files/usr/lib/dracut/modules.d/99tgos-pin"
SCRIPT = PIN / "tgos-cannot-measure.sh"
UUID = "3f0c9a52-6c1e-4a57-9d0e-5a3a2f0b7c11"
OSTREE = "ostree=/ostree/boot.1/default/{}/0"
A, B = "a" * 64, "b" * 64
SYSTEM, LOCKED = "7be1d5de-0f7c-4a5e-8a35-1f2a77c0d9e4", "c2a4b8f0-3a57-4d5e-9a6c-0b6d0f3e1a27"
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
        for n in (1, 2):
            (self.boot / f"loader.0/entries/ostree-{n}.conf").write_text(f"title TGOS {n}\n")
        self.cmdline = f"BOOT_IMAGE=(hd0,gpt2)/vmlinuz root=UUID=x rw boot=UUID={UUID} {OSTREE.format(A)} tgos.mode=protected"
        self.fstab: str | None = None
        self.table, self.chip = True, False
        self.disks = tmp_path / "by-uuid"
        self.disks.mkdir()
        (self.disks / UUID).write_text("")
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        self.calls = tmp_path / "calls"
        self.nodes, self.block = tmp_path / "dev", tmp_path / "block"
        self.nodes.mkdir()
        self.block.mkdir()
        self.stand_in("mount")
        self.stand_in("umount")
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
                          ("PARTITIONS", self.block), ("NODES", self.nodes), ("BOOT", self.boot), ("SCREEN", self.root / "screen")):
            text, n = re.subn(rf"^{name}=\S+", f"{name}={new}", text, flags=re.M)
            assert n == 1, name
        assert text.count('[ -b "$device" ]') == 1 and text.count("> /dev/kmsg") == 1
        text = text.replace('[ -b "$device" ]', '[ -e "$device" ]').replace("> /dev/kmsg", f">> {self.root / 'kmsg'}")
        copy = self.root / "tgos-cannot-measure"
        copy.write_text(text)
        env = {"PATH": f"{self.bin}:{os.environ['PATH']}"}
        if result is not None:
            env |= {"SERVICE_RESULT": result, "EXIT_CODE": "exited", "EXIT_STATUS": status}
        r = subprocess.run(["bash", str(copy)], capture_output=True, text=True, env=env, timeout=60)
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
    assert md.read_grubenv(pc.env) == {**before, "next_entry": chosen}
    data = pc.env.read_bytes()
    assert data == md.render_grubenv({**before, "next_entry": chosen}) and len(data) == 1024


def test_it_is_written_in_place(pc):
    """GRUB writes the same blocks of the disk later (save_env), and no moment may leave another size: no new file, no truncation."""
    inode = pc.env.stat().st_ino
    pc.run()
    assert pc.env.stat().st_ino == inode and '1<> "$env"' in SCRIPT.read_text()


def test_the_disk_with_boot_is_mounted_for_the_moment_only(pc):
    pc.run()
    calls = pc.read("calls").splitlines()
    assert calls[0] == f"mount -o nosuid\\,nodev\\,noexec {pc.disks / UUID} {pc.boot}" and calls[1] == f"umount {pc.boot}", calls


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
    pc.cmdline = (f"BOOT_IMAGE=(hd1,gpt2)/boot/ostree/default-{A}/vmlinuz-7.3.9 {OSTREE.format(A)} lockdown=integrity tgos.mode=protected rhgb quiet root=UUID={SYSTEM} "
                  + (f"rd.luks.uuid=luks-{LOCKED} " if locked else "") + "vconsole.keymap=us rootflags=subvol=root rw")
    return boot


@pytest.mark.parametrize("locked", [False, True])
def test_the_barrier_fails_before_the_system_is_mounted_and_boot_is_found_beside_it(pc, locked):
    """Review of D-460: a chip that refuses stops the start at systemd's barrier, where an installation from the ISO has neither boot= nor an fstab yet. GRUB's word for the
    partition and the disk with the system name it, also when that disk is still encrypted. It is looked at without a write first, and no other partition is."""
    pc.chip = True
    boot = installed_from_the_iso(pc, locked)
    assert pc.run() == "tgos-general-0" and "TGOS starts in General mode instead" in pc.read("screen")
    mounts = [c for c in pc.read("calls").splitlines() if "mount" in c]
    node = next(p for p in pc.block.iterdir() if p.name == boot.name).name
    assert mounts == [f"mount -t ext4 -o ro\\,noload\\,nosuid\\,nodev\\,noexec {pc.nodes / node} {pc.boot}", f"umount {pc.boot}",
                      f"mount -o nosuid\\,nodev\\,noexec {pc.nodes / node} {pc.boot}", f"umount {pc.boot}"]


@pytest.mark.parametrize("what", ["another system's partition", "no such partition", "GRUB says nothing", "a disk without partitions", "the system never comes", "not an ext4 file system"])
def test_a_partition_that_is_not_tgos_own_boot_is_never_written_to(pc, what):
    installed_from_the_iso(pc)
    if what == "another system's partition":                            # /boot is on the other disk
        pc.menu.write_text(pc.menu.read_text().replace(A, "c" * 64))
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
@pytest.mark.parametrize("name", [f"sha256:{B}", "unnamed"])
@pytest.mark.parametrize("count", ["3", "1", "0"])
def test_an_updates_first_starts_wait_for_the_end_of_grubs_count(pc, count, name, chip):
    """An update whose kernel has no driver for this chip looks like a chip that gives no answer. The version is the reason then, and at the end of the count GRUB starts
    the previous one, where Protected Gaming Mode works (D-112; review of D-460)."""
    pc.chip = chip
    pc.env.write_bytes(before := md.render_grubenv({"boot_counter": count, "boot_success": "0", "tgos_counted": name}))
    assert pc.run() == "" and pc.env.read_bytes() == before
    assert not pc.read("screen") and "GRUB counts the first starts of this update" in pc.read("kmsg") and "sleep" not in pc.read("calls")


def test_an_update_that_never_reached_the_menu_is_not_waited_for(pc):
    """The count starts just before ostree writes the update's entry. After a power cut in between, the one version there is would be counted, and the end of the count is GRUB's second
    entry, the firmware's settings, at every start from then on (D-176)."""
    (pc.boot / "loader/entries/ostree-2.conf").unlink()
    pc.env.write_bytes(md.render_grubenv({"boot_counter": "3", "boot_success": "0", "tgos_counted": f"sha256:{B}"}))
    assert pc.run() == "tgos-general-0"


@pytest.mark.parametrize("chip", [False, True])
@pytest.mark.parametrize("name", [f"running:sha256:{A}", "", None])
@pytest.mark.parametrize("order", [1, -1])
def test_no_other_count_is_waited_for(pc, chip, name, order):
    """TGOS counts each start of a version that works, too (D-135, D-176). The chip is the reason then, and the previous version may have no way out of its own: 0.1.10 restarts
    without end. A count without a name is greenboot's, after a check that failed; on a PC with one version its end is the firmware's settings (KI-227)."""
    pc.chip = chip
    env = {"boot_counter": "3", "boot_success": "0"} | ({"tgos_counted": name} if name is not None else {})
    pc.env.write_bytes(md.render_grubenv(dict(list(env.items())[::order])))
    assert pc.run() == "tgos-general-0" and md.read_grubenv(pc.env) == {**env, "next_entry": "tgos-general-0"}


@pytest.mark.parametrize("env", [{}, {"boot_counter": "-1"}, {"boot_counter": "-2"}])
def test_a_chip_that_refuses_ends_in_general_mode_when_nothing_counts(pc, env):
    pc.chip = True
    pc.env.write_bytes(md.render_grubenv({**env, "boot_success": "0"}))
    assert pc.run() == "tgos-general-0" and pc.read("screen").strip().startswith(REFUSED)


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
    elif how == "damaged":
        pc.env.write_bytes(bytes(1024))
    elif how == "short":
        pc.env.write_bytes(pc.env.read_bytes()[:900])
    elif how == "full":
        pc.env.write_bytes(md.render_grubenv({"x": "y" * 985}))
    elif how == "no mount":
        pc.stand_in("mount", "exit 32")
    elif how == "no umount":
        pc.stand_in("umount", "exit 32")


@pytest.mark.parametrize("how", ["no entry", "another version's entry", "a longer word", "a strange id", "no environment", "a link", "damaged", "short", "full", "no mount", "no umount"])
def test_what_cannot_be_chosen_is_asked_for(pc, how):
    spoil(pc, how)
    before = pc.env.read_bytes() if pc.env.exists() else None
    pc.run()
    if how != "no umount":                                             # there nobody knows whether it reached the disk
        assert (pc.env.read_bytes() if pc.env.exists() else None) == before
    other = "another entry" if how in ("no entry", "another version's entry", "a longer word", "a strange id") else "General mode"       # the menu has none for this version
    assert pc.read("screen") == f"\n{SILENT}\nProtected Gaming Mode can't start without it.\nThe PC restarts in 30 seconds. Then choose {other} in the boot menu.\n"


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
    for program in ("sleep", "timeout", "mount", "umount", "plymouth"):
        assert re.search(rf"^\s+inst_multiple .*\b{program}\b", setup, re.M) and re.search(rf"^\s+for b in .*\b{program}\b", setup, re.M), program


# --- the running system: General mode stays while the chip gives no answer -----------------------------------------------------------------
def cmdline(tmp_path: Path, mode: str) -> Path:
    (tmp_path / "running").write_text(f"root=UUID=x tgos.mode={mode}\n")
    return tmp_path / "running"


def stay(system, tmp_path, mode="general", silent=True) -> list[str]:  # noqa: F811
    boot, sysroot, _ = system
    if not (boot / be.CUSTOM_CFG_REL).exists():
        be.regenerate(boot, sysroot, remount=lambda p: p)                # as tgos-bootentries.service does earlier in every start
    return md.after_check(boot, sysroot, cmdline(tmp_path, mode), remount=lambda p: p, silent=lambda: silent)


def test_general_mode_stays_while_the_chip_gives_no_answer(system, tmp_path):  # noqa: F811
    boot, _, _ = system
    assert stay(system, tmp_path)
    assert md.read_grubenv(md.grubenv_path(boot))["next_entry"] == "tgos-general-0"
    assert stay(system, tmp_path) == []                                 # chosen already


@pytest.mark.parametrize("mode, silent", [("general", False), ("protected", True), ("unmarked", True)])
def test_a_chip_that_answers_or_another_start_ends_it(system, tmp_path, mode, silent):  # noqa: F811
    boot, _, _ = system
    assert stay(system, tmp_path, mode, silent) == []
    assert "next_entry" not in md.read_grubenv(md.grubenv_path(boot))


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


def test_the_two_programs_look_at_the_same_places():
    text = SCRIPT.read_text()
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
    for silent, note in ((True, "The BIOS says this PC has a security chip (TPM), but it isn't answering. Protected Gaming Mode needs it"), (False, "")):
        nxt = md.status(boot, sysroot, cmdline(tmp_path, "general"), silent=lambda s=silent: s)["next_boot"]
        assert (nxt["mode"], nxt["note"]) == ("general", note)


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
    from tgos import cli, games
    monkeypatch.setattr(games, "current_mode", lambda *a: "general")
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    for silent in (True, False):
        monkeypatch.setattr(games, "no_chip", lambda s=silent: s)
        assert cli.main(["games", "--games", str(REPO / "data/games/games.yaml"), "--home", str(tmp_path), "--find", "fortnite"]) == 0
        said = capsys.readouterr().out
        assert ("ujust tgos-mode protected" in said) is not silent and ("because the security chip (TPM) isn't answering" in said) is silent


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
