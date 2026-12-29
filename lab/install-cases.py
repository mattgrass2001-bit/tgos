#!/usr/bin/env python3
"""The edge cases for 0.9 that need an installation (docs/release-criteria-0.9.md), in a lab VM of its own (tgos-install).

  lab/install-cases.py list
  lab/install-cases.py run [--iso FILE] CASE... | all

FILE (default: the newest *-installer.iso of lab/image-iso.sh) is the installer as people get it, not changed, on a USB stick. What a person would click is answered by a
second small drive with the volume name OEMDRV, from which Anaconda reads ks.cfg by itself: the lab's login of image/installer/unattended-lab.ks.in, the partitions of the case,
and the stick's own /osbuild.ks. The firmware has Secure Boot on and the kernel's key enrolled (OVMF_VARS of the lab), so MokManager does not ask; lab/image-install-test.sh
tests that. LAB ONLY: the VM and its disks are deleted before each case and at the end, nothing else is touched.

Output: evidence/edge-cases-1.0/vm/CASE.txt, each ending in RESULT: PASS or FAIL, and pictures of the screen in evidence/edge-cases-1.0/vm/pictures/.
"""
from __future__ import annotations

import argparse
import hashlib
import http.server
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("edge_cases", REPO / "lab/edge-cases.py")
edge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(edge)
Failed, LAB, run = edge.Failed, edge.LAB, edge.run

CASES: dict[str, tuple] = {}                               # name: (function, numbers in the list)
SIZE = 44                                                  # GB of the disk for TGOS
DONE = "The installation has finished."                       # Anaconda's log
WHOLE_DISK = "ignoredisk --only-use={0}\nzerombr\nclearpart --all --initlabel --disklabel=gpt --drives={0}\nautopart --noswap --type=btrfs"
FREE_SPACE = "ignoredisk --only-use=vda\nclearpart --none\nautopart --noswap --type=btrfs"
# What the installer does goes to the serial console, and an error ends the PC instead of waiting for a person.
WATCHED = """
%pre
( tail -n +1 -F /tmp/program.log /tmp/anaconda.log /tmp/tgos-ks-pre-install.log >/dev/ttyS0 2>/dev/null & )
%end
%onerror
{ echo; echo LAB-ONERROR; lsblk -o NAME,SIZE,FSTYPE,PARTLABEL,MOUNTPOINTS; df -m; tail -5 /tmp/tgos-ks-pre-install.log; grep -iE 'error|no space' /tmp/program.log /tmp/anaconda.log | tail -20; echo LAB-ONERROR-END; } >/dev/ttyS0 2>&1
sleep 2; poweroff -f
%end
"""


def case(numbers: str):
    def add(f):
        CASES[f.__name__.replace("_", "-")] = (f, numbers.split())
        return f
    return add


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Pc(edge.Vm):
    name = "tgos-install"

    def __init__(self, report, iso: Path):
        super().__init__(report)
        self.iso, self.work = iso, LAB / "build/install-cases"

    # --- before the installation
    def new(self, *more) -> None:
        """A new PC with an empty disk. MORE: words for lab/vm-create.sh."""
        self.gone()
        self.work.mkdir(parents=True)
        self.lab("vm-create.sh", self.name, "--size", f"{SIZE}G", "--mem", 6144, "--cpus", os.cpu_count() or 4, *more)

    def gone(self) -> None:
        if self.dir.exists():
            if self.running():
                self.cut()
            shutil.rmtree(self.dir)
        shutil.rmtree(self.work, ignore_errors=True)

    def answers(self, partitions: str) -> Path:
        """The small drive OEMDRV with ks.cfg."""
        lab = (REPO / "image/installer/unattended-lab.ks.in").read_text()
        lab = lab.replace("@LAB_SSH_PUBKEY@", (LAB / "keys/lab_ed25519.pub").read_text().strip())
        lab = lab.replace("@CONSOLE_PASSWORD_HASH@", run("openssl", "passwd", "-6", os.urandom(12).hex(), check=True).stdout.strip())
        lines = [line for line in lab.splitlines() if not re.match(r"(ignoredisk|zerombr|clearpart|autopart)\b", line)]
        for name in ("osbuild.ks", "osbuild-base.ks"):
            (self.work / name).unlink(missing_ok=True)
            run("xorriso", "-osirrox", "on", "-indev", self.iso, "-extract", f"/{name}", self.work / name, check=True)
        own, include = (self.work / "osbuild.ks").read_text(), "%include /run/install/repo/osbuild-base.ks"
        if include not in own:
            raise Failed("the stick's osbuild.ks does not include osbuild-base.ks")
        own = own.replace(include, (self.work / "osbuild-base.ks").read_text())
        folder = self.work / "oemdrv"
        folder.mkdir(exist_ok=True)
        (folder / "ks.cfg").write_text("\n".join([*lines, partitions, own, WATCHED]))
        drive = self.work / "oemdrv.iso"
        drive.unlink(missing_ok=True)
        run("xorriso", "-as", "mkisofs", "-quiet", "-V", "OEMDRV", "-J", "-r", "-o", drive, folder, check=True)
        return drive

    def stick(self) -> str:
        return (f"-device qemu-xhci,id=usb -drive file={self.iso},if=none,id=stick,format=raw,readonly=on "
                "-device usb-storage,bus=usb.0,drive=stick,id=stick0,bootindex=0,removable=on")

    # --- the installation
    def log(self) -> str:
        text = (self.dir / "logs/serial.log").read_text(errors="replace") if (self.dir / "logs/serial.log").exists() else ""
        return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\r", "", text)

    def begin(self, partitions: str, extra: str = "", **env) -> None:
        (self.dir / "logs/serial.log").unlink(missing_ok=True)
        drive = self.answers(partitions)
        self.start(f"{self.stick()} -drive file={drive},if=none,id=answers,format=raw,readonly=on -device virtio-blk-pci,drive=answers {extra}", wait=False, **env)

    def install(self, what: str, partitions: str, extra: str = "", works: bool | None = True, **env) -> tuple[bool, str]:
        """The whole installation; the installer turns the PC off at the end. WORKS: whether it has to go through (None: either). Returns whether it did, and the console."""
        t = time.time()
        self.begin(partitions, extra, **env)
        while self.running() and time.time() - t < 3000:
            time.sleep(3)
        stuck = self.running()
        if stuck:
            self.picture("stuck")
            self.cut()
        log = self.log()
        error = "\n".join(re.findall(r"^LAB-ONERROR$.*?^LAB-ONERROR-END$", log, re.S | re.M)[-1:])
        done = not stuck and not error and DONE in log
        for line in dict.fromkeys(re.findall(r"TGOS: .*$", log, re.M)):
            self.r.say("    " + line.strip()[:260])
        self.r.say(f"{what}: the installer {'has finished' if done else 'stopped with an error' if error else 'did not finish'} after {time.time() - t:.0f} s")
        if works is not None:
            self.r.check(done == works, f"{what}: the installation {'goes' if works else 'does not go'} through")
        if not done:
            self.r.say(error or log[-3000:])
        if works and not done:
            raise Failed("no installation")
        return done, log

    def hand(self, *commands) -> None:
        run(REPO / "lab/vm-display.py", self.name, *commands, check=True, env={**os.environ, "LAB_ROOT": str(LAB)})

    # --- after it
    def healthy(self, what: str) -> None:
        """This start of the installed PC."""
        self.r.say(f"{what}: {self.image()}")
        good = self.ssh("systemctl is-active -q greenboot-success.target")[0] == 0
        failed, again = self.answer("systemctl --failed --no-legend --plain | cut -d' ' -f1 | tr '\\n' ' '"), self.answer(edge.AGAIN)
        self.r.check(good and not failed and not again, f"{what}: the start is healthy" + (f" (failed: {failed}; again and again: {again})" if failed or again else ""))
        rc, text = self.ssh("sudo tgos status")
        self.r.check(rc == edge.MET_IN_A_VM, f"{what}: tgos status: exit {rc}" + ("" if rc == edge.MET_IN_A_VM else "\n" + text[-1500:]))

        ranges = self.out("grep -hs ^$USER: /etc/subuid /etc/subgid").splitlines()                 # what a container without root (Podman, Distrobox) needs
        self.r.check(len(ranges) == 2 and all(re.fullmatch(r"\S+:\d+:65536", line) for line in ranges), f"{what}: the account from the installer has user and group numbers for containers: {ranges}")

    def settled(self, what: str, extra: str = "", **env) -> None:
        """The first start and the one after it: Bazzite's hardware setup may restart the PC in the first one."""
        self.start(extra, **env)
        time.sleep(60)
        self.up()
        self.healthy(f"{what}, the first start")
        self.restart()
        self.healthy(f"{what}, the next start")


def other_disk(v: Pc, name: str, size: int, bitlocker: bool = False) -> Path:
    """A disk as in a PC with Windows: EFI partition, reserved, a big one (NTFS, or encrypted by BitLocker as far as its first sectors show it)."""
    disk = v.work / f"{name}.raw"
    disk.unlink(missing_ok=True)
    run("truncate", "-s", f"{size}G", disk, check=True)
    run("sgdisk", "-o", "-n1:2048:+100M", "-t1:EF00", "-n2:0:+16M", "-t2:0C01", "-n3:0:0", "-t3:0700", "-c3:Basic data partition", disk, check=True)
    windows_esp(v, disk, 2048 * 512, 100, None)
    start = int(re.search(r"First sector: (\d+)", run("sgdisk", "-i3", disk, check=True).stdout)[1]) * 512
    if not bitlocker:
        big = v.work / "ntfs.img"
        run("truncate", "-s", "4G", big, check=True)
        run("mkfs.ntfs", "-F", "-Q", "-q", big, check=True)
        run("dd", f"if={big}", f"of={disk}", "bs=1M", "conv=notrunc,sparse", "oflag=seek_bytes", f"seek={start}", check=True)
        big.unlink()
        return disk
    # The first sector of a BitLocker partition since Windows 7, and one of its three blocks of metadata, as libblkid and cryptsetup look for them. The rest is random.
    first = bytearray(os.urandom(512))
    first[:11], first[510:512] = b"\xeb\x58\x90-FVE-FS-", b"\x55\xaa"
    first[11:13] = (512).to_bytes(2, "little")
    first[160:176] = bytes.fromhex("3bd6 6749 292e d84a 8399 f6a3 39e3 d001".replace(" ", ""))
    for n in range(3):
        first[176 + 8 * n:184 + 8 * n] = (0x2000000 * (n + 1)).to_bytes(8, "little")
    with disk.open("r+b") as f:
        f.seek(start)
        f.write(first + os.urandom(65536 - 512))
        for n in range(3):
            f.seek(start + 0x2000000 * (n + 1))
            f.write(b"-FVE-FS-" + (64).to_bytes(2, "little") + (2).to_bytes(2, "little") + bytes(52))                 # the block's header: 64 bytes
            f.write(b"".join(x.to_bytes(4, "little") for x in (48, 1, 48, 48)) + os.urandom(16) + bytes(16) + os.urandom(65536 - 112))      # the metadata's: no entry follows
    return disk


def windows_esp(v: Pc, disk: Path, at: int, size: int, leave: int | None) -> dict[str, str]:
    """An EFI partition as Windows leaves it, with made-up files of the usual names. LEAVE: so many MB of it stay free. Returns the files' checksums."""
    image, files = v.work / "esp.img", v.work / "esp"
    shutil.rmtree(files, ignore_errors=True)
    image.unlink(missing_ok=True)
    for name, kb in {"EFI/Microsoft/Boot/bootmgfw.efi": 2900, "EFI/Microsoft/Boot/bootmgr.efi": 2880, "EFI/Microsoft/Boot/memtest.efi": 2200, "EFI/Microsoft/Boot/BCD": 32,
                     "EFI/Boot/bootx64.efi": 2900, "EFI/Microsoft/Boot/Fonts/segoe_slboot.ttf": 80, "EFI/Microsoft/Boot/Resources/bootres.dll": 90}.items():
        (files / name).parent.mkdir(parents=True, exist_ok=True)
        (files / name).write_bytes(os.urandom(kb * 1024))
    shutil.copy(files / "EFI/Microsoft/Boot/bootmgfw.efi", files / "EFI/Boot/bootx64.efi")
    run("truncate", "-s", f"{size}M", image, check=True)
    run("mkfs.vfat", "-F", "32", "-n", "SYSTEM", image, check=True)
    run("mcopy", "-s", "-i", image, files / "EFI", "::/", check=True)
    if leave is not None:
        free = int(re.sub(r"\D", "", re.search(r"([\d ]+) bytes free", run("mdir", "-i", image, "::/", check=True).stdout)[1]))
        (files / "HP").mkdir()
        (files / "HP/BIOSUpdate.bin").write_bytes(os.urandom(free - leave * 1024 * 1024 - 64 * 1024))        # what PC makers keep there
        run("mcopy", "-s", "-i", image, files / "HP", "::/", check=True)
    run("dd", f"if={image}", f"of={disk}", "bs=1M", "conv=notrunc", "oflag=seek_bytes", f"seek={at}", check=True)
    return {str(p.relative_to(files)): sha256(p) for p in sorted(files.rglob("*")) if p.is_file()}


def nvme(disk: Path | str, serial: str, name: str) -> str:
    return f"-drive file={disk},if=none,id={name},format=raw,cache=writeback -device nvme,drive={name},serial={serial}"


# Where things are on the installer's pages with TGOS's look, on the VM's screen of 1280x800 points (lab/installer-pages draws the same pages without a VM).
MAIN_BUTTON = "1085,728"                                   # Continue, Done, Install TGOS, Restart: the blue one is always in this place
AWAY = "move", "300,620"                                   # a button is darker as long as the pointer is on it, and here is nothing on any page
ON_THE_PAGES = {"Disk": "631,186", "Your account": "961,263", "Full name": "560,151", "User name": "560,196", "Password": "480,314", "Confirm password": "480,382"}


# --- the cases ----------------------------------------------------------------------------------------------------------------------

@case("3.1")
def two_equal_disks(v: Pc):
    """Two disks of one model and size. The installer's page shows them, and marks none by itself; an installation on the second leaves the first alone; then the two change places. For an installer with TGOS's look (0.9 on)."""
    other = other_disk(v, "other", SIZE)
    before = sha256(other)
    v.start(f"{v.stick()} -device usb-tablet,bus=usb.0 {nvme(other, 'TGOSLAB0001', 'other')}", wait=False, LAB_DISK_DEVICE="nvme,serial=TGOSLAB0002")
    time.sleep(240)                                        # the menu's 60 seconds, the stick's own check, and Anaconda
    v.picture("two-equal-disks-1-language")
    v.r.check(main_button_is_on(v), "the page for the language is there")
    v.hand("click", MAIN_BUTTON, *AWAY, "wait", "8")
    v.picture("two-equal-disks-2-overview")
    v.r.check(not main_button_is_on(v), "the main page: Install TGOS is off")
    v.hand("click", ON_THE_PAGES["Disk"], *AWAY, "wait", "8")
    v.picture("two-equal-disks-3-destination")
    v.r.check(main_button_is_on(v), "the page for the disk is there")
    v.r.check(chosen_disks(v) == [False, False], "it marks neither of the two by itself")
    for n, x in enumerate(("252,267", "460,267"), 4):
        v.hand("move", x, "wait", "3")
        v.picture(f"two-equal-disks-{n}-pointer-on-disk-{n - 3}")
    v.hand("click", "460,267", *AWAY, "wait", "3")
    v.picture("two-equal-disks-6-second-one-chosen")
    v.r.check(chosen_disks(v) == [False, True], "a click on the second marks that one alone")
    v.cut()
    v.r.check(sha256(other) == before, "the installer has written nothing to the other disk before it was told to")
    v.install("installation on the second disk", WHOLE_DISK.format("disk/by-id/nvme-QEMU_NVMe_Ctrl_TGOSLAB0002"), nvme(other, "TGOSLAB0001", "other"),
              LAB_DISK_DEVICE="nvme,serial=TGOSLAB0002")
    v.r.check(sha256(other) == before, "every byte of the other disk is as before")
    v.settled("both disks in the PC", nvme(other, "TGOSLAB0001", "other"), LAB_DISK_DEVICE="nvme,serial=TGOSLAB0002")
    v.r.say(v.out("lsblk -o NAME,MODEL,SERIAL,SIZE,FSTYPE,MOUNTPOINTS"))
    v.off()
    v.start(nvme(other, "TGOSLAB0001", "other").replace("-device nvme,", "-device nvme,addr=0x1c,"), LAB_DISK_DEVICE="nvme,serial=TGOSLAB0002,addr=0x1d")
    v.r.say(v.out("lsblk -o NAME,MODEL,SERIAL,SIZE,FSTYPE,MOUNTPOINTS"))
    v.healthy("the two in other places")
    v.off()
    v.r.check(sha256(other) == before, "and after three starts too")


@case("3.2")
def a_nearly_full_efi_partition(v: Pc):
    """Windows' EFI partition on the same disk has 40, 12 or 3 MB left. TGOS is installed there, or says why not and leaves Windows able to start."""
    for leave in (3, 12, 40):
        what = f"{leave} MB free"
        v.new()
        disk = v.work / "disk.raw"
        run("truncate", "-s", f"{SIZE + 10}G", disk, check=True)
        run("sgdisk", "-o", "-n1:2048:+100M", "-t1:EF00", "-n2:0:+16M", "-t2:0C01", "-n3:0:+8G", "-t3:0700", disk, check=True)
        files = windows_esp(v, disk, 2048 * 512, 100, leave)
        run("qemu-img", "convert", "-f", "raw", "-O", "qcow2", disk, v.dir / "disk.qcow2", check=True)
        disk.unlink()
        done, log = v.install(what, FREE_SPACE, works=True if leave == 40 else None)
        after = efi_files(v)
        changed = [f for f, was in files.items() if after.get(f.lower()) != was]
        v.r.say(f"{what}: files of Windows that are gone or changed: {', '.join(changed) or 'none'}; new: {', '.join(sorted(set(after) - {f.lower() for f in files})) or 'none'}")
        if done:
            # The fallback loader belongs to whoever was installed last, on every PC.
            v.r.check(not [f for f in changed if f != "EFI/Boot/bootx64.efi"], f"{what}: Windows' own files are as before")
            v.settled(what)
            v.r.say(v.out("findmnt /boot/efi; df -m /boot/efi; systemctl show -P Result bootloader-update.service; journalctl -b -o cat --no-pager -u bootloader-update.service"))
            v.r.check(v.ssh("mountpoint -q /boot/efi")[0] == 0, f"{what}: /boot/efi is mounted, so tgos-boot-loader-room can look at it")
            v.off()
        else:
            v.r.check(not changed and len(after) == len(files), f"{what}: the EFI partition is as before")
            v.r.check(bool(re.search(r"TGOS: .*boot partition.*free", log)), f"{what}: the installer says what is wrong")


def efi_files(v: Pc) -> dict[str, str]:
    """The files of the VM's EFI partition (the first one, at 1 MiB) and their checksums. The names in small letters, because FAT does not tell them apart."""
    disk, image, files = v.work / "disk.raw", v.work / "esp-after.img", v.work / "esp-after"
    run("qemu-img", "convert", "-f", "qcow2", "-O", "raw", v.dir / "disk.qcow2", disk, check=True)
    run("dd", f"if={disk}", f"of={image}", "bs=1M", "skip=1", "count=100", check=True)
    disk.unlink()
    shutil.rmtree(files, ignore_errors=True)
    files.mkdir()
    run("mcopy", "-s", "-n", "-i", image, "::/*", files, check=True)
    return {str(p.relative_to(files)).lower(): sha256(p) for p in files.rglob("*") if p.is_file()}


@case("3.3")
def the_stick_is_pulled_out(v: Pc):
    """The stick goes while the system is written to the disk, early and late. The disk of Windows is untouched, and the next try works on the disk that was left half written."""
    other = other_disk(v, "other", 32)
    before = sha256(other)
    extra = f"-drive file={other},if=none,id=other,format=raw,cache=writeback -device virtio-blk-pci,drive=other"
    for name, gib in (("early", 0.5), ("late", 6)):
        v.begin(WHOLE_DISK.format("vda"), extra)
        began = time.time()
        while (written := (v.dir / "disk.qcow2").stat().st_blocks / 2**21) < gib:  # The installer's log does not say when it begins to write; the disk's file does.
            if not v.running() or time.time() - began > 1800:
                raise Failed(f"the installer has written {written:.1f} GiB, and the stick was to be pulled out after {gib} GiB")
            time.sleep(1)
        v.qmp("device_del", id="stick0")
        t = time.time()
        while v.running() and time.time() - t < 420:
            time.sleep(3)
        v.r.say(f"{name}: pulled out when {written:.1f} GiB were on the disk, {t - began:.0f} s after the start; after {time.time() - t:.0f} s the PC {'is still on' if v.running() else 'is off'}")
        # DONE is there after an error too; a finished installation turns the PC off. The kernel says "input/output error" or, once it gave the stick up, "no such file".
        log = v.log()
        v.r.check(v.running() and re.search(r"image deploy .*exited with the code [1-9]\d*:\s+error: .*(input/output error|no such file)", log) is not None, f"{name}: the installer stops and says that it cannot read anymore")
        v.r.say("\n".join(log.splitlines()[-25:]))
        if v.running():
            v.picture(f"the-stick-is-pulled-out-{name}")
            v.cut()
        v.r.check(sha256(other) == before, f"{name}: every byte of the other disk is as before")
    v.install("the next try, on the disk that was left half written", WHOLE_DISK.format("vda"), extra)
    v.settled("after the next try", extra)
    v.off()
    v.r.check(sha256(other) == before, "every byte of the other disk is as before")


@case("3.5")
def bitlocker_on_the_other_disk(v: Pc):
    other = other_disk(v, "windows", 32, bitlocker=True)
    before = sha256(other)
    extra = f"-drive file={other},if=none,id=other,format=raw,cache=writeback -device virtio-blk-pci,drive=other"
    v.install("next to a disk with BitLocker", WHOLE_DISK.format("vda"), extra)
    v.r.check(sha256(other) == before, "every byte of the disk with BitLocker is as before")
    v.settled("with the disk in the PC", extra)
    seen = v.out("lsblk -o NAME,SIZE,FSTYPE,PARTTYPENAME,MOUNTPOINTS")
    v.r.say(seen)
    v.r.check("BitLocker" in seen, "TGOS sees that it is BitLocker")
    v.out("sudo tgos mode general")
    v.restart()
    v.r.check("Current boot: general" in v.out("tgos mode status"), "a start in General mode")
    v.off()
    v.r.check(sha256(other) == before, "every byte of the disk with BitLocker is as before, after three starts")


KEEP = """ignoredisk --only-use=vda
{}part /boot/efi --fstype=efi {}
part /boot --fstype=ext4 {}
part btrfs.1 --fstype=btrfs {}
btrfs none --label=tgos btrfs.1
btrfs / --subvol --name=root LABEL=tgos
part /home --fstype=ext4 {}"""


@case("11.10")
def installed_again_over_itself(v: Pc):
    """TGOS is installed over TGOS: the home partition, the EFI partition, the firmware's entries and keys, the TPM and a disk with games stay."""
    games = v.work / "games.raw"
    run("truncate", "-s", "8G", games, check=True)
    run("mkfs.ext4", "-q", "-L", "GAMES", games, check=True)
    extra = f"-drive file={games},if=none,id=games,format=raw,cache=writeback -device virtio-blk-pci,drive=games"
    first = KEEP.format("zerombr\nclearpart --all --initlabel --disklabel=gpt\n", "--size=600", "--size=2048", "--size=30000", "--size=8000 --grow")
    v.install("the first installation", first, extra)
    v.settled("the first installation", extra)
    v.r.say(v.out("lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINTS; findmnt -no SOURCE,FSTYPE /var/home; sudo efibootmgr"))
    v.r.say(v.out("head -c 3M /dev/urandom >~/save-game; sha256sum ~/save-game; mkdir -p ~/.config; echo mine >~/.config/of-the-first-installation; "
                  "sudo mkdir -p /var/mnt/games; echo 'LABEL=GAMES /var/mnt/games ext4 defaults,nofail 0 2' | sudo tee -a /etc/fstab; sudo systemctl daemon-reload; sudo mount /var/mnt/games; "
                  "echo a-game | sudo tee /var/mnt/games/game; sudo tgos mode general; sudo touch /etc/of-the-first-installation /var/lib/tgos/of-the-first-installation; sync"))
    v.restart()
    old = v.out("sha256sum ~/save-game; cat /etc/machine-id; sudo cat /etc/ssh/ssh_host_ed25519_key.pub | cut -d' ' -f2; sudo efibootmgr | grep -c '^Boot0'").splitlines()
    v.r.check("Current boot: general" in v.out("tgos mode status"), "the first installation was left in General mode")
    v.off()
    again = KEEP.format("clearpart --none\n", "--onpart=vda1 --noformat", "--onpart=vda2", "--onpart=vda3", "--onpart=vda4 --noformat")
    v.install("the second installation, over the first", again, extra)
    v.settled("the second installation", extra)
    new = v.out("sha256sum ~/save-game; cat /etc/machine-id; sudo cat /etc/ssh/ssh_host_ed25519_key.pub | cut -d' ' -f2; sudo efibootmgr | grep -c '^Boot0'").splitlines()
    v.r.say(f"before: {old}\nafter:  {new}\n" + v.out("sudo efibootmgr; sudo ls -R /boot/efi/EFI | head -40; ls -l /boot/loader/entries; tgos bootentries status 2>&1 | head"))
    v.r.check(new[:1] == old[:1] and v.out("cat ~/.config/of-the-first-installation") == "mine", "the files at home are there, with their owner")
    v.r.check(len(new) == 4 and new[1] != old[1] and new[2] != old[2], "the PC has a new machine number and new ssh keys")
    v.r.check(new[3:] == old[3:], f"no more firmware entries than before ({old[3:]}, {new[3:]})")
    v.r.check(v.ssh("sudo test ! -e /etc/of-the-first-installation -a ! -e /var/lib/tgos/of-the-first-installation")[0] == 0, "nothing of the first system's settings is left")
    v.r.check("Current boot: protected" in v.out("tgos mode status"), "it starts in Protected Gaming Mode, whatever the first was left in")
    v.r.check(v.out("ls /boot/loader/entries | wc -l") == "1", "one version is in the boot menu")
    v.r.check(v.out("sudo mkdir -p /run/games; sudo mount -o ro LABEL=GAMES /run/games; cat /run/games/game") == "a-game", "the disk with games is untouched")


# A password for the disk, and the keys for it on a German keyboard, by the names of the same places on an American one
GERMAN = "Gr\u00fc\u00dfe-zy@\u20acx", ["shift-g", "r", "bracket_left", "minus", "e", "slash", "y", "z", "alt_r-q", "alt_r-e", "x"]


@case("5.3")
def a_german_keyboard_and_an_encrypted_disk(v: Pc):
    """Installed with a German keyboard and a password with other letters and signs for the disk; at the start it is typed by the places of the keys."""
    password, keys = GERMAN
    v.install("with an encrypted disk", WHOLE_DISK.format("vda") + f' --encrypted --passphrase="{password}"')
    v.start(wait=False)
    time.sleep(60)
    v.picture("german-keyboard-1-the-prompt")
    v.hand(*[word for k in keys for word in ("key", k)], "key", "ret", "wait", "6")
    v.picture("german-keyboard-2-after-the-password")
    v.up()
    v.r.say(v.out("cat /proc/cmdline; lsblk -o NAME,FSTYPE,MOUNTPOINTS; cat /etc/vconsole.conf"))
    v.r.check("crypto_LUKS" in v.out("lsblk -no FSTYPE"), "the password, typed on a German keyboard, opened the encrypted disk")
    v.healthy("the encrypted PC")


@case("5.12")
def the_first_week_without_the_internet(v: Pc):
    """Installed without the internet, and switched on once a day for seven days without it. Then it is there for the first time. The PC's clock is its own: no server sets it back to today."""
    def day(n: int) -> str:
        return time.strftime("-rtc base=%Y-%m-%dT%H:%M:%S", time.gmtime(began + n * 86400))

    began, alone = time.time(), {"LAB_NET": "restrict=on"}
    v.install("without the internet", WHOLE_DISK.format("vda"), day(0), **alone)
    for n in range(1, 8):
        v.start(day(n), **alone)
        time.sleep(60)
        v.up()
        now = v.out("date +%s")
        # Not to the hour: the lab's installation takes the PC's clock for local time, as it is next to Windows.
        v.r.check(now.isdigit() and abs(int(now) - began - n * 86400) < 43200, f"day {n}: the PC says {v.out('date -u; sed -n 3p /etc/adjtime')}")
        v.r.check(v.ssh("timeout 10 bash -c '</dev/tcp/1.1.1.1/443'")[0] in (1, 124), f"day {n}: there is no way to the internet")
        v.healthy(f"day {n}")
        if n in (1, 7):
            update = v.out("sudo timeout 1200 systemctl start uupd.service; echo exit $?", 1500).splitlines()[-1]
            failed = v.answer("systemctl --failed --plain --no-legend | cut -d' ' -f1 | xargs")
            v.r.check(update != "exit 124" and set(failed.split()) <= {"uupd.service"}, f"day {n}: the daily update gives up by itself, and nothing else fails with it ({update}; failed: {failed or 'none'})")
            v.out(f"echo \"$USER:{edge.PASSWORD}\" | sudo chpasswd")
            v.r.check(v.ssh(edge.OPENS.format("plasmalogin", "plasma-login-greeter"))[0] == 0, f"day {n}: the login screen is there")
            edge.type_the_password(v)
            v.r.check(len(edge.desktops_of(v, "tgos")) == 1, f"day {n}: the desktop opens")
            time.sleep(60)                                 # a welcome window and messages come a little later
            v.picture(f"without-the-internet-day-{n}")
            v.r.check(not (failed := v.answer("systemctl --user --failed --plain --no-legend | cut -d' ' -f1 | xargs")), f"day {n}: nothing of the person's has failed{': ' + failed if failed else ''}")
        v.ssh(f"{'sudo systemctl disable chronyd; ' if n == 7 else ''}sudo systemctl poweroff", 60)         # and not the power button: an open desktop asks a question then
        for _ in range(60):
            if not v.running():
                break
            time.sleep(2)
        v.r.check(not v.running(), f"day {n}: the PC has switched itself off")
        v.off()
    v.start(day(8))
    v.healthy("the first day with the internet")
    said = v.out("sudo timeout 600 bootc upgrade --check 2>&1; echo exit $?", 900)
    v.r.check(said.endswith("exit 0"), f"it finds the server of the updates: {said[-300:]}")


@case("9.12")
def an_older_installer(v: Pc):
    """The published installer of an older version (--iso), and then today's developer build from GitHub, with the real keys."""
    v.install("the older version", WHOLE_DISK.format("vda"))
    v.settled("the older version")
    # Developer builds keep the released version's number, so the build is what tells them apart.
    which = "grep -E '^(OSTREE_VERSION|BUILD_ID)=' /etc/os-release"
    old = v.out(which)
    v.r.say(old + "\n" + v.out("yes | sudo ujust tgos-updates dev 2>&1 | tail -15", 2400))
    v.restart()
    v.healthy("the newer version")
    v.restart()
    new = v.out(which)
    v.r.check(new != old and "dev-g" in new, "the PC runs the newer version: " + new.replace("\n", " "))
    v.healthy("the newer version, the next start")


class Shelf(http.server.BaseHTTPRequestHandler):
    """Two small scripts that the lab types the address of into the installer's own shell (Ctrl+Alt+F2)."""
    scripts: dict[str, str] = {}

    def do_GET(self):
        text = self.scripts.get(self.path[1:], "").encode()
        self.send_response(200 if text else 404)
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    def log_message(self, *a):
        pass


# The installer's shell reads these from a pipe: a script of several lines must leave its input alone.
WATCHES = "exec >/dev/ttyS0 2>&1 </dev/null; echo LAB-WATCHES; cat /proc/cmdline; tail -n +1 -F /tmp/anaconda.log /tmp/program.log &\n"
# In the installed system, before its first start: the lab's login, as in an installation with the lab's answers, so that the PC can be asked how it is. The pages are done by then.
LABELS = "chroot /mnt/sysroot setfiles -F /etc/selinux/targeted/contexts/files/file_contexts /etc/ssh /etc/sudoers.d /etc/systemd/system\necho LAB-LOGIN $?\n"


def labs_login(key: str) -> str:
    commands = re.search(r"^%post --erroronfail --log=/root/tgos-ks-post.log\n(.*?)^%end", (REPO / "image/installer/unattended-lab.ks.in").read_text(), re.S | re.M)[1]
    return f"exec >/dev/ttyS0 2>&1\nchroot /mnt/sysroot bash -s <<'LAB'\n{commands.replace('@LAB_SSH_PUBKEY@', key)}LAB\necho LAB-SCRIPT $?\n{LABELS}"


def points(v: Pc, *places: tuple[int, int]) -> list[tuple[int, int, int]]:
    width, height, data = v.screen()
    return [tuple(data[(y * width + x) * 3:][:3]) if x < width and y < height else (0, 0, 0) for x, y in places]


def main_button_is_on(v: Pc) -> bool:
    """The main button of the page is blue: neither gray-blue, as long as something is missing or under way, nor another page."""
    return all(abs(a - b) < 9 for point in points(v, (1060, 717), (1120, 717)) for a, b in zip(point, (36, 104, 200)))


def chosen_disks(v: Pc) -> list[bool]:
    """Which of the first two disks on the page Disk are chosen: such a disk has a blue edge."""
    return [all(abs(a - b) < 9 for a, b in zip(point, (74, 144, 232))) for point in points(v, (252, 191), (460, 191))]


def until_the_button_is_on(v: Pc, what: str, seconds: float, every: float = 5) -> None:
    end = time.time() + seconds * edge.SLOWER
    while not main_button_is_on(v):
        if time.time() > end or not v.running():
            v.picture("installed-by-hand-stuck")
            raise Failed(f"{what}: the main button of the page is not on after {seconds * edge.SLOWER:.0f} s, the PC is {'on' if v.running() else 'off'}")
        edge.wait(every)


def stick_menu(v: Pc, *keys: str) -> None:
    """Waits for the stick's boot menu (GRUB's own text screen: white letters on black, a line that is marked), and presses KEYS there."""
    v.hand("wait", "25", *keys)


def in_the_installers_shell(v: Pc, script: str, port: int, says: str) -> None:
    v.hand("key", "ctrl-alt-f2", "wait", "4", "type", f"curl -s 10.0.2.2:{port}/{script} | sh", "key", "ret", "wait", "4", "key", "ctrl-alt-f6", "wait", "4")
    for _ in range(60):
        if says in v.log():
            return
        edge.wait(2)
    v.r.say(f"the installer's shell did not say {says}")


@case("3.1")
def installed_by_hand(v: Pc):
    """The whole way of a new PC as a person goes it, with the mouse and the keyboard and no answers prepared: the stick's menu, the pages for the language, the disk and the account, the
    installation, the question about the kernel's key, the blue screen, the first start, the sign-in and the welcome. Before that the same stick with "tgos.plain" in its start line:
    the installer as Fedora made it. The firmware has only Microsoft's keys. The pictures are for eyes."""
    Shelf.scripts = {"w": WATCHES, "l": labs_login((LAB / "keys/lab_ed25519.pub").read_text().strip())}
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Shelf)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port, usb = server.server_address[1], f"{v.stick()} -device usb-tablet,bus=usb.0 -no-reboot"
    if (bare := Path("/usr/share/OVMF/OVMF_VARS_4M.ms.fd")).exists():
        v.new("--vars", bare)

    v.start(usb, wait=False)
    stick_menu(v, "key", "e", "wait", "2", "key", "down", "key", "down", "key", "end",      # its title, the empty rest of the line with the brace, and then the kernel's line
               "type", " tgos.plain", "wait", "1")
    v.picture("installed-by-hand-00-plain-1-the-stick-s-menu")
    v.hand("key", "ctrl-x", "wait", "150")
    in_the_installers_shell(v, "w", port, "LAB-WATCHES")
    v.picture("installed-by-hand-00-plain-2-the-first-page")
    edge.wait(5)
    log = v.log()
    v.r.check(re.search(r"BOOT_IMAGE=.* tgos\.plain\b", log) is not None, "the word is in the kernel's start line")
    v.r.check("tgos.plain" in log and "TGOS: the look is off" in log and "TGOS: the look is on" not in log and not main_button_is_on(v), "with tgos.plain in the start line the installer has no look")
    v.cut()
    (v.dir / "logs/serial.log").unlink(missing_ok=True)

    disk = v.dir / "disk.qcow2"
    before = disk.stat().st_blocks
    v.start(usb, wait=False)
    stick_menu(v)
    v.picture("installed-by-hand-01-the-stick-s-menu")
    v.hand("key", "ret")
    began, last = time.time(), []
    for n in range(400):                                   # what there is to see until the first page is there: a picture of each new look
        look = points(v, *((x, y) for x in range(40, 1280, 80) for y in range(40, 800, 80)))
        if sum(a != b for a, b in zip(look, last)) > 8 or not last:
            v.picture(f"installed-by-hand-02-start-{time.time() - began:05.1f}-s")
        last = look
        if main_button_is_on(v) or time.time() - began > 400 * edge.SLOWER:
            break
        time.sleep(0.4)
    until_the_button_is_on(v, "the page for the language", 60)
    v.r.say(f"the first page is there {time.time() - began:.0f} s after Return in the stick's menu")
    edge.wait(3)
    in_the_installers_shell(v, "w", port, "LAB-WATCHES")
    v.picture("installed-by-hand-03-language")
    v.hand("click", MAIN_BUTTON, *AWAY, "wait", "12")
    v.picture("installed-by-hand-04-main-page")
    v.r.check(not main_button_is_on(v), "Install TGOS is off as long as something is missing")
    v.hand("click", ON_THE_PAGES["Disk"], *AWAY, "wait", "8")
    until_the_button_is_on(v, "the page for the disk", 60)
    v.picture("installed-by-hand-05-disk")
    v.hand("click", MAIN_BUTTON, *AWAY, "wait", "12")
    v.picture("installed-by-hand-06-main-page-with-a-disk")
    v.hand("click", ON_THE_PAGES["Your account"], "wait", "6")
    v.picture("installed-by-hand-07-account")
    secret = v.work / "typed"
    secret.write_text(os.urandom(8).hex() + "\n")
    v.hand("click", ON_THE_PAGES["Full name"], "type", "Lab Tester", "click", ON_THE_PAGES["User name"], "key", "ctrl-a", "type", "tgos",
           "click", ON_THE_PAGES["Password"], "typefile", secret, "click", ON_THE_PAGES["Confirm password"], "typefile", secret, "wait", "2")
    v.picture("installed-by-hand-08-account-filled-in")
    v.hand("click", MAIN_BUTTON, *AWAY, "wait", "8")
    until_the_button_is_on(v, "the main page with everything filled in", 60)
    v.picture("installed-by-hand-09-main-page-ready")
    v.r.check(disk.stat().st_blocks == before, "nothing has been written to the disk before Install TGOS")
    v.hand("click", MAIN_BUTTON, *AWAY, "wait", "15")
    v.picture("installed-by-hand-10-installing")
    v.r.check(not main_button_is_on(v), "the page of the installation has come")
    began, n = time.time(), 0
    while not main_button_is_on(v):
        if not v.running() or time.time() - began > 3000:
            v.picture("installed-by-hand-stuck")
            raise Failed(f"the installation has no end after {time.time() - began:.0f} s\n{v.log()[-3000:]}")
        edge.wait(5)
        if (time.time() - began) // 180 > n:
            n += 1
            v.picture(f"installed-by-hand-11-installing-{3 * n:02}-min")
    v.r.say(f"installed {time.time() - began:.0f} s after Install TGOS")
    v.picture("installed-by-hand-12-installed")
    in_the_installers_shell(v, "l", port, "LAB-LOGIN")
    log = v.log()
    v.r.check("LAB-SCRIPT 0" in log, "the lab's login is in the installed system")
    if "LAB-LOGIN 0" not in log:                           # the labels: setfiles checks every line of the installed system's list against the installer's own policy, which lacks some types
        v.r.say("the labels of the lab's login, as the installer's shell told it:\n" + "\n".join(re.findall(r"^(?:.*(?:setfiles|LAB-LOGIN|file_contexts).*)$", log, re.M)[-12:]))
    for line in dict.fromkeys(re.findall(r"TGOS: .*$", log, re.M)):
        v.r.say("    " + line.strip()[:260])
    v.r.check("TGOS: the look is on" in log and not re.search("a part of the look failed|goes on without the look", log), "the look was on, and no part of it failed")
    v.hand("click", MAIN_BUTTON, *AWAY, "wait", "2")
    v.picture("installed-by-hand-13-the-question-after-the-restart-1")
    until_the_button_is_on(v, "the page about the question after the restart", 60, 1)
    v.picture("installed-by-hand-13-the-question-after-the-restart-2")
    v.hand("click", MAIN_BUTTON, *AWAY)
    for _ in range(120):
        if not v.running():
            break
        edge.wait(2)
    v.r.check(not v.running(), "Restart now restarts the PC")
    v.cut()                                                # what is left of it: the TPM's program

    v.start("-device qemu-xhci,id=usb -device usb-tablet,bus=usb.0", wait=False)
    said = run("python3", REPO / "lab/mokmanager-enroll.py", v.name, "--timeout", 300, env={**os.environ, "LAB_ROOT": str(LAB)})
    v.r.say(said.stdout[-1500:])
    v.r.check(said.returncode == 0, "the blue screen asks the questions of the installer's last page, and takes its answers")
    time.sleep(60)
    v.up()
    for _ in range(60):
        if v.ssh(edge.OPENS.format("plasmalogin", "plasma-login-greeter"))[0] == 0:
            break
        edge.wait(3)
    edge.wait(8)
    v.picture("installed-by-hand-14-sign-in")
    v.r.check(v.out("getent passwd tgos | cut -d: -f5") == "Lab Tester" and "wheel" in v.out("id -nG tgos").split(), "the account has the name from the installer's page and is an administrator")
    v.hand("typefile", secret, "key", "ret")
    v.r.check(edge.signed_in(v), "the password from the installer's page opens the desktop")
    for n, seconds in enumerate((1, 8, 15), 1):
        edge.wait(seconds)
        v.picture(f"installed-by-hand-15-desktop-{n}")
    v.r.check(v.ssh("pgrep -u tgos -f '[t]gos/welcome$' >/dev/null")[0] == 0, "the welcome is open")
    v.healthy("the first start")
    v.restart()
    v.healthy("the next start")
    server.shutdown()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("list")
    p = sub.add_parser("run")
    p.add_argument("--iso", type=Path)
    p.add_argument("cases", nargs="+", metavar="CASE")
    a = ap.parse_args(argv)
    if a.do == "list":
        for name, (_, numbers) in CASES.items():
            print(f"{name:45} {', '.join(numbers)}")
        return 0
    if unknown := set(a.cases) - set(CASES) - {"all"}:
        raise SystemExit(f"no such case: {', '.join(sorted(unknown))} (lab/install-cases.py list)")
    iso = a.iso or max((LAB / "images/tgos").glob("*-installer.iso"), key=lambda f: f.stat().st_mtime, default=None)
    if not iso or not iso.is_file():
        raise SystemExit("no installer (lab/image-iso.sh --iso)")
    names = [n for n in CASES if n in a.cases or ("all" in a.cases and n != "an-older-installer")]
    head, failed = run("git", "-C", REPO, "rev-parse", "HEAD").stdout.strip(), []
    for name in names:
        r = edge.Report(edge.OUT / f"{name}.txt")
        r.say(f"{name}: cases {', '.join(CASES[name][1])}. VIRTUAL. {time.strftime('%F %TZ', time.gmtime())}, {iso.name} (sha256 {sha256(iso)}), {head}")
        v = Pc(r, iso)
        try:
            v.new()
            CASES[name][0](v)
        except Exception as exc:                           # as in lab/edge-cases.py
            r.check(False, f"the case ended early: {exc}\n{getattr(exc, 'stdout', '') or ''}\n{traceback.format_exc(limit=-3)}")
            if v.running():
                v.picture(f"{name}-end")
            r.say("--- the end of the console:\n" + v.log()[-3000:])
        v.gone()
        r.say(f"RESULT: {'FAIL' if r.bad or not r.good else 'PASS'} ({r.good} checks passed, {r.bad} failed)")
        if r.bad or not r.good:
            failed.append(name)
    print(f"{len(names) - len(failed)} of {len(names)} cases passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
