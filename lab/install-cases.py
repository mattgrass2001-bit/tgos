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
import importlib.util
import os
import re
import shutil
import subprocess
import sys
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
    def new(self) -> None:
        """A new PC with an empty disk."""
        self.gone()
        self.work.mkdir(parents=True)
        self.lab("vm-create.sh", self.name, "--size", f"{SIZE}G", "--mem", 6144, "--cpus", os.cpu_count() or 4)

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


# --- the cases ----------------------------------------------------------------------------------------------------------------------

@case("3.1")
def two_equal_disks(v: Pc):
    """Two disks of one model and size. The installer's page shows them, and marks none by itself; an installation on the second leaves the first alone; then the two change places."""
    other = other_disk(v, "other", SIZE)
    before = sha256(other)
    v.start(f"{v.stick()} -device usb-tablet,bus=usb.0 {nvme(other, 'TGOSLAB0001', 'other')}", wait=False, LAB_DISK_DEVICE="nvme,serial=TGOSLAB0002")
    time.sleep(240)                                        # the menu's 60 seconds, the stick's own check, and Anaconda
    v.picture("two-equal-disks-1-language")
    v.hand("click", "1224,771", "wait", "8")
    v.picture("two-equal-disks-2-overview")
    v.hand("click", "757,319", "wait", "8")
    v.picture("two-equal-disks-3-destination")
    for n, x in enumerate(("100,265", "289,265"), 4):
        v.hand("move", x, "wait", "3")
        v.picture(f"two-equal-disks-{n}-pointer-on-disk-{n - 3}")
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
LABORANT = "laborant"                                      # one whose letters are at the same places on both: the installed PC has a German keyboard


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


def damaged(partition: Path | str) -> None:
    """Both copies of the root of btrfs's list of what is in use become zeros. An ordinary mount fails then, also a read-only one, and the files are all there still (MX-02)."""
    root = re.search(r"extent tree key .*? (\d+) level", run("btrfs", "inspect-internal", "dump-tree", "-r", partition, check=True).stdout)[1]
    copies = [int(x) for x in re.findall(r"physical (\d+)", run("btrfs-map-logical", "-l", root, partition, check=True).stdout)]
    with open(partition, "r+b") as f:
        for at in copies:
            f.seek(at)
            f.write(bytes(16384))
        f.flush()
        os.fsync(f.fileno())


@case("KI-606")
def a_damaged_disk_and_the_stick(v: Pc):
    """TGOS does not start anymore, because its file system is damaged. The person starts the stick, "Rescue a TGOS system" says that there is no Linux, and `tgos-files` still finds the files.
    One disk is encrypted, a second one is not. The line that the program shows is then typed word for word, to copy the files to another drive, and neither disk has changed by one byte.
    With choice 1 of the installer's menu first, which looks for a Linux itself, and with choice 3 in a second start."""
    password, mine, odd = "1357924680", "3f1e2d4c lab: my only copy", "größe: 1.txt"                      # FAT can't keep the colon, and needs an option for the other letters
    v.install("with an encrypted disk", WHOLE_DISK.format("vda") + f' --encrypted --passphrase="{password}"')
    v.start(wait=False)
    time.sleep(60)
    v.hand("type", password, "key", "ret")
    v.up()
    me = v.out("echo $USER")
    v.r.check(v.out(f"mkdir -p ~/Pictures; echo '{mine}' >~/Pictures/lab.txt; echo x >~/Pictures/'{odd}'; sync; cat ~/Pictures/lab.txt") == mine, "a file of the person's is on the encrypted disk")
    v.off()

    raw, second, usb = v.work / "disk.raw", v.work / "second.raw", v.work / "usb.raw"
    run("qemu-img", "convert", "-O", "raw", v.dir / "disk.qcow2", raw, check=True)
    loop = run("losetup", "-P", "-f", "--show", raw, check=True).stdout.strip()
    try:
        part = next(x for x in run("lsblk", "-rnpo", "NAME", loop, check=True).stdout.split()[1:] if run("cryptsetup", "isLuks", x).returncode == 0)
        run("cryptsetup", "open", part, "lab-mx02", input=password, check=True)
        try:
            damaged("/dev/mapper/lab-mx02")
            if not v.r.check(run("mount", "-o", "ro", "/dev/mapper/lab-mx02", "/mnt").returncode != 0, "the encrypted disk is damaged: an ordinary mount fails, also a read-only one"):
                run("umount", "/mnt")
        finally:
            run("cryptsetup", "close", "lab-mx02")
    finally:
        run("losetup", "-d", loop)
    (v.dir / "disk.qcow2").unlink()
    run("qemu-img", "convert", "-O", "qcow2", raw, v.dir / "disk.qcow2", check=True)
    # The second disk: a file system with the same parts and somebody else's file, not encrypted, damaged in the same way. And the drive that gets the files, as it comes from a shop: FAT.
    tree = v.work / "tree"
    (tree / "root").mkdir(parents=True)
    (tree / "home/second").mkdir(parents=True)
    (tree / "home/second/lab.txt").write_text(f"{mine}, too\n")
    run("chown", "-R", "1000:1000", tree / "home/second", check=True)
    run("truncate", "-s", "1G", second, check=True)
    run("mkfs.btrfs", "-q", "--rootdir", tree, second, check=True)
    damaged(second)
    run("truncate", "-s", "2G", usb, check=True)
    run("mkfs.vfat", "-F", "32", "-n", "LABUSB", usb, check=True)
    was = sha256(second)

    def rescue(choice: str) -> None:
        """The stick's menu, down to the command line."""
        v.start(f"{v.stick()} -drive file={second},if=none,id=second,format=raw -device virtio-blk-pci,drive=second,serial=lab-second", wait=False)
        time.sleep(20)
        v.picture(f"rescue-{choice}-1-the-menu")
        v.hand("key", "home", "key", "down", "key", "down", "wait", "1", "key", "ret", "wait", "2")
        v.picture(f"rescue-{choice}-2-troubleshooting")
        v.hand("key", "down", "key", "ret")
        time.sleep(120)
        v.picture(f"rescue-{choice}-3-the-question")
        v.hand("type", choice, "key", "ret", "wait", "15")
        if choice == "1":
            v.picture("rescue-1-4-the-passphrase")
            v.hand("type", password, "key", "ret", "wait", "40")
        v.picture(f"rescue-{choice}-5-the-answer")                                    # with 1: "No Linux systems found"
        v.hand("key", "ret", "wait", "5")
        v.picture(f"rescue-{choice}-6-the-command-line")

    def typed(line: str, seconds: int = 20, passphrase: str = "") -> str:
        """LINE is typed, and PASSPHRASE when it is asked for; what it prints is on the screen and on the serial console."""
        before = len(v.log())
        v.r.say(f"$ {line}")
        v.hand("type", f"{{ {line}; echo lab-end $?; }} 2>&1 | tee /dev/ttyS0", "key", "ret")
        for _ in range(seconds):
            time.sleep(1)
            if passphrase and "is encrypted" in v.log()[before:]:
                time.sleep(3)                                                         # what is typed before cryptsetup asks is thrown away
                v.r.say("(the passphrase is typed)")
                v.hand("type", passphrase, "key", "ret")
                passphrase = ""
            if re.search(r"^lab-end \d+", v.log()[before:], re.M):
                break
        v.r.say(said := v.log()[before:].strip())
        return said

    def finds_both(said: str, what: str) -> None:
        folders = re.findall(r"^  \d  (\S+)  \(.*: (\S+)\)$", said, re.M)                      # the person, and the place on the disk
        v.r.check(len(folders) == 2 and {name for name, _ in folders} == {me, "second"}, f"{what}: tgos-files finds the files on both damaged disks: {folders}")
        v.r.check(said.count("It is damaged, but it can be read.") == 2, f"{what}: and says that both are damaged")

    rescue("1")
    typed("grep -iE 'mount of|roots found|existing' /tmp/anaconda.log /tmp/storage.log | tail -8")
    said = typed("tgos-files", 120, password)
    v.picture("rescue-1-7-tgos-files")
    finds_both(said, "after choice 1")
    v.r.check("plug in a USB stick or a USB disk" in said, "and says to plug in a drive")
    v.qmp("blockdev-add", **{"node-name": "usb", "driver": "raw", "file": {"driver": "file", "filename": str(usb)}})
    v.qmp("device_add", driver="usb-storage", bus="usb.0", drive="usb", id="usbstick", removable=True)
    time.sleep(8)
    typed("lsblk --version; lsblk -po NAME,TYPE,SIZE,FSTYPE,HOTPLUG,SUBSYSTEMS")
    said = typed("tgos-files", 120, password)
    line = re.search(r"^  (tgos-files \S+)\r?$", said, re.M)
    v.picture("rescue-1-8-with-a-drive")
    for own in ("vda3", "vdb"):
        v.r.check(bool(re.search("is on a disk that holds your files|is encrypted", no := typed(f"tgos-files {own}"))) and "lab-end 1" in no, f"it copies nothing to the PC's own disk {own}")
    said = typed(line[1], 300) if line else "it shows no line for the copy"
    v.picture("rescue-1-9-copied")
    v.r.check("You can unplug" in said and "lab-end 0" in said, "the line that it shows, typed word for word, copies the files")
    v.hand("type", "exit", "key", "ret", "wait", "15")
    v.cut()
    copied = [run("mtype", "-i", usb, f"::/tgos-files-1/{x}").stdout.strip() for x in (f"{me}/Pictures/lab.txt", "second/lab.txt")]
    v.r.check(copied == [mine, f"{mine}, too"], f"they are on the other drive: {copied}")
    names = run("mdir", "-b", "-i", usb, f"::/tgos-files-1/{me}/Pictures", env={**os.environ, "LC_ALL": "C.UTF-8"}).stdout
    v.r.check(odd.replace(":", "_") in names, f"also the one with a name that FAT can't keep: {names.split(chr(10))}")

    rescue("3")
    v.r.check("lab-end 1" in typed("grep /mnt/sys /proc/mounts"), "after choice 3 the installer has opened no disk")
    finds_both(typed("tgos-files", 120, password), "after choice 3")
    v.picture("rescue-3-7-tgos-files")
    v.cut()
    v.r.check(sha256(second) == was and run("qemu-img", "compare", "-f", "raw", "-F", "qcow2", raw, v.dir / "disk.qcow2").returncode == 0, "neither damaged disk has changed")


@case("KI-535")
def a_new_installation_without_an_answer_from_the_chip(v: Pc):
    """The firmware names a TPM 2.0, and Linux finds none, from the installer on. An installation has one version and no start that the chip recorded: no count of GRUB's ends anything, and its boot menu is the
    installer's own. The PC has to come to rest in General mode by itself. Then the chip answers."""
    v.install("with a chip that gives no answer", WHOLE_DISK.format("vda"), **edge.chip_that_does_not_answer(v))
    v.console_from = v.console_length()
    v.start(wait=False, **edge.chip_that_does_not_answer(v))
    if edge.in_general_mode(v, "the first start", 2, "new-no-chip"):
        the_chip_answers(v)


@case("KI-535")
def a_new_encrypted_installation_without_an_answer_from_the_chip(v: Pc):
    """The same with an encrypted disk, whose password is asked for at each start. /boot is a partition beside it."""
    v.install("with an encrypted disk and a chip that gives no answer", WHOLE_DISK.format("vda") + f' --encrypted --passphrase="{LABORANT}"', **edge.chip_that_does_not_answer(v))
    v.console_from = v.console_length()
    v.start(wait=False, **edge.chip_that_does_not_answer(v))
    if edge.in_general_mode(v, "the first start", 2, seen=(opened(v, 1), opened(v, 2))):
        v.r.check("crypto_LUKS" in v.out("lsblk -no FSTYPE"), "its disk is encrypted")
        the_chip_answers(v, opened)


def opened(v: Pc, n: int) -> float:
    """The disk's password is typed at start number N since the last look. Returns when that start began."""
    end = time.time() + 300 * edge.SLOWER
    while len(v.starts(100000, repeats=True)) < n:
        if time.time() > end:
            v.picture(f"no-start-number-{n}")
            raise Failed(f"start number {n} never began")
        time.sleep(1)
    began = time.time()
    time.sleep(60)
    v.hand(*[word for k in LABORANT for word in ("key", k)], "key", "ret")
    return began


def the_chip_answers(v: Pc, opens=lambda v, n: None) -> None:
    """After a first start that ended in General mode. OPENS: types the disk's password at start number N."""
    left = v.out("grep -hE '^options |^[^#]* /boot ' /boot/loader/entries/*.conf /etc/fstab")
    v.r.check(left.startswith("options ostree=") and " boot=UUID=" not in left, f"the installer's own boot menu, which as_the_installer_leaves_it (lab/edge-cases.py) copies: {left}")
    time.sleep(60)                                         # Bazzite's hardware setup may restart the PC
    v.console_from = v.console_length()
    v.ssh("sudo systemctl reboot", 60)
    opens(v, 1)
    edge.in_general_mode(v, "the next start", 1)
    v.off()
    v.console_from = v.console_length()
    v.start(wait=False)
    opens(v, 1)
    edge.protected_again(v, "with a chip that answers", lambda: opens(v, 1))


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
