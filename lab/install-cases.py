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
# Anaconda's text mode: a page with these words waits for an answer. The three pages for the disk with what is marked already, and the list of pages after them.
PAGE = "{}.*?make a selection from the above.*?\\]:"
WORD = "a-Lab-password-7"
AS_MARKED = [("c", PAGE.format(name)) for name in ("Partitioning Options", "Partition Scheme Options", "User creation")]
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


def once(text: str) -> str:
    """TEXT to compare with what a console said: without the ends of the lines, because the console moves its cursor instead, and each sign once, because in software emulation the serial port has sent one twice."""
    return re.sub(r"(.)\1+", r"\1", "".join(text.split()))


def twice(pattern: str) -> str:
    """The PATTERN with each letter allowed twice, as in once()."""
    return re.sub("[A-Za-z]", r"\g<0>+", pattern)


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

    def by_kernel(self, words: str, extra: str = "", **env) -> None:
        """The stick's own kernel and installer without its boot menu, as a stick with a menu of its own (for several ISOs) can start them. The installer is on the serial console. WORDS: more for its command line."""
        (self.dir / "logs/serial.log").unlink(missing_ok=True)
        self.heard = 0
        for name in ("images/pxeboot/vmlinuz", "images/pxeboot/initrd.img", "EFI/BOOT/grub.cfg"):
            (self.work / Path(name).name).unlink(missing_ok=True)
            run("xorriso", "-osirrox", "on", "-indev", self.iso, "-extract", f"/{name}", self.work / Path(name).name, check=True)
        found = re.search(r"inst\.stage2=\S+", (self.work / "grub.cfg").read_text())
        if not found:
            raise Failed("the stick's boot menu does not say where the installer is (inst.stage2=)")
        start = self.work / "start.cfg"                    # a file, because vm-start.sh splits its --extra at spaces
        start.write_text(f'[machine]\n  kernel = "{self.work}/vmlinuz"\n  initrd = "{self.work}/initrd.img"\n  append = "{found[0]} {words} console=tty0 console=ttyS0,115200n8"\n')
        # QEMU gives a kernel of its own the first place in the order of the start (0), and refuses a second device with that number.
        self.start(f"{self.stick().replace(',bootindex=0', '')} -readconfig {start} {extra}".strip(), wait=False, sb="off", **env)

    def says(self, what: str, minutes: float = 10) -> str:
        """Waits until the serial console says WHAT (a pattern) after what it had said at the last call. Returns the text up to there."""
        end, pattern = time.time() + minutes * 60 * edge.SLOWER, twice(what)
        while True:
            new = self.log()[self.heard:]
            if found := re.search(pattern, new, re.S):
                self.heard += found.end()
                return new[:found.end()]
            if not self.running() or time.time() > end:
                raise Failed(f"{what!r} did not come within {minutes:.0f} minutes, and the PC is {'on' if self.running() else 'off'}:\n{new[-1500:]}")
            time.sleep(2)

    def text_mode(self) -> None:
        """The installer in text mode as far as its list of pages, without a network: with one it stops (KI-24). When it restarts the PC, the PC goes off instead."""
        self.by_kernel("inst.text", "-no-reboot")
        self.qmp("set_link", name="n0", up=False)
        self.says(PAGE.format("Installation Destination"), 15)

    def page(self, name: str, *answers: tuple[str, str]) -> str:
        """Opens a page by its NAME in the list. ANSWERS: what to type, and what has to stand there then. Returns what the console said."""
        said = ""
        for line, then in ((re.findall(rf"(\d+)\) \[.\] {twice(name)}", self.log())[-1], PAGE.format(name)), *answers):
            self.type(line + "\r")
            said += self.says(then)
        return said

    def off_by_itself(self, minutes: float = 2) -> bool:
        for _ in range(int(minutes * 30)):
            if not self.running():
                self.cut()                                 # what is left of it: the TPM's program
                return True
            edge.wait(2)
        return False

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


def efi_files(v: Pc, disk: Path | None = None) -> dict[str, str]:
    """The files of the VM's EFI partition (the first one, at 1 MiB), or of the copy DISK, and their checksums. The names in small letters, because FAT does not tell them apart."""
    raw, image, files = disk or v.work / "disk.raw", v.work / "esp-after.img", v.work / "esp-after"
    if not disk:
        run("qemu-img", "convert", "-f", "qcow2", "-O", "raw", v.dir / "disk.qcow2", raw, check=True)
    run("dd", f"if={raw}", f"of={image}", "bs=1M", "skip=1", "count=100", check=True)
    if not disk:
        raw.unlink()
    shutil.rmtree(files, ignore_errors=True)
    files.mkdir()
    run("mcopy", "-s", "-n", "-i", image, "::/*", files, check=True)
    return {str(p.relative_to(files)).lower(): sha256(p) for p in files.rglob("*") if p.is_file()}


def windows_and_free_space(v: Pc, windows: int, free: int) -> Path:
    """The PC's only disk: Windows' three partitions on WINDOWS GB, then FREE GB that belong to nobody, as after "Shrink Volume" in Windows. Returns a copy of it."""
    disk = other_disk(v, "disk-of-windows", windows)
    run("truncate", "-s", f"{windows + free}G", disk, check=True)
    run("sgdisk", "-e", disk, check=True)
    run("qemu-img", "convert", "-f", "raw", "-O", "qcow2", disk, v.dir / "disk.qcow2", check=True)
    return disk


def as_before(v: Pc, disk: Path) -> None:
    """Windows' partitions on the PC's disk are those of the copy DISK: their lines in the table, every byte of the reserved one and of the big one, and Windows' own files on the EFI partition."""
    now = v.work / "disk-now.raw"
    run("qemu-img", "convert", "-f", "qcow2", "-O", "raw", v.dir / "disk.qcow2", now, check=True)
    # Anaconda gives the EFI partition that it shares the name "EFI System Partition". Nothing goes by that name: kind, number and place count.
    was, is_now = ([re.sub(r"Partition name: .*", "", run("sgdisk", f"-i{n}", d, check=True).stdout) for n in (1, 2, 3)] for d in (disk, now))
    v.r.say(run("sgdisk", "-p", now, check=True).stdout)
    v.r.check(was == is_now, "Windows' three partitions are in the partition table as before")
    first, last = int(re.search(r"First sector: (\d+)", was[1])[1]), int(re.search(r"Last sector: (\d+)", was[2])[1])
    v.r.check(run("cmp", "-i", first * 512, "-n", (last + 1 - first) * 512, disk, now).returncode == 0, "every byte of Windows' reserved partition and of its big one (NTFS) is as before")
    after = efi_files(v, now)
    now.unlink()
    changed = [f for f, x in efi_files(v, disk).items() if after.get(f) != x and f != "efi/boot/bootx64.efi"]       # the fallback loader belongs to whoever was installed last
    v.r.check(not changed, f"Windows' own files on the EFI partition are as before{': ' + ', '.join(changed) if changed else ''}")


def the_disk(v: Pc) -> str:
    """Text mode: the pages for the disk with only the answers that are marked already. Returns what they said."""
    v.text_mode()
    said = v.page("Installation Destination", *AS_MARKED)
    v.r.say(said)
    return said


def a_user(v: Pc) -> None:
    """Text mode: an administrator with a password. A name that the system uses itself has to be refused, but an installer that takes it is looked at to its end."""
    asks = "new value for 'User name'"
    said = v.page("User creation", ("1", PAGE.format("Full name")), ("2", "new value for 'Full name'"), ("Lab Person", PAGE.format("Lab Person")), ("3", asks),
                  ("power", f"User name is reserved for system: power.*?{asks}|{PAGE.format('power')}"))
    if not v.r.check(once("User name is reserved for system: power") in once(said), "a login name that the system uses itself is refused"):
        v.type("3\r")
        said += v.says(asks)
    for line, then in (("labperson", PAGE.format("labperson")), ("5", "Password: "), (WORD, r"\(confirm\): "), (WORD, PAGE.format("Password")), ("c", PAGE.format("Installation Destination"))):
        v.type(line + "\r")
        said += v.says(then)
    v.r.say(said)


@case("")
def text_mode_next_to_windows(v: Pc):
    """Text mode, a disk with Windows and 70 GB of free space, and on the pages for the disk only the answers that are marked already: TGOS goes into the free space and Windows stays."""
    disk = windows_and_free_space(v, 40, 70)
    said = the_disk(v)
    v.r.check(once("[x] Use Free Space") in once(said) and once("[ ] Use All Space") in once(said), "\"Use Free Space\" is marked at first")
    a_user(v)
    v.type("b\r")
    while once(page := v.says("Press ENTER to (continue|start)")).endswith(once("continue")):       # TGOS's own page, because Secure Boot is off in this PC. The console has room for a part of it at a time
        v.r.say(page)
        v.type("\r")
    v.type("\r")
    v.r.say(v.says("Installation complete", 50)[-2000:])
    v.type("\r")
    v.r.check(v.off_by_itself(), "the installer restarts the PC at the end")
    as_before(v, disk)
    v.start(wait=False)                                    # no login of the lab in this one: pictures have to do, before and after the person's password
    edge.wait(240)
    v.r.check(v.running(), "the installed TGOS runs four minutes after its start")
    v.picture("text-mode-next-to-windows-1-sign-in")
    v.hand("type", WORD, "key", "ret", "wait", "90")
    v.picture("text-mode-next-to-windows-2-signed-in")
    v.cut()


@case("")
def too_little_free_space(v: Pc):
    """5 and 20 GB of free space beside Windows: the installer says that this is not enough and doesn't begin, although all the rest is answered. With 35 GB it warns and would begin. Nothing is written."""
    for free, enough in ((5, False), (20, False), (35, True)):
        what = f"{free} GB of free space"
        v.new()
        windows_and_free_space(v, 40, free)
        before = v.work / "before.qcow2"
        shutil.copy(v.dir / "disk.qcow2", before)
        said = once(the_disk(v))
        v.r.check((once("lower than required 27.5 GiB") in said) != enough and once("less than 40 GiB which is lower than recommended") in said, f"{what}: the installer says that it {'recommends 40 GiB' if enough else 'needs 27.5 GiB'}")
        a_user(v)
        v.type("b\r")
        v.r.say(said := v.says("Please complete all spokes before continuing|Press ENTER to"))
        v.r.check((once("Please complete") in once(said)) != enough, f"{what}: the installation {'could' if enough else 'does not'} begin")          # TGOS's page about Secure Boot comes before the first write
        v.cut()
        v.r.check(run("qemu-img", "compare", before, v.dir / "disk.qcow2").returncode == 0, f"{what}: every byte of the disk is as before")


@case("")
def started_the_old_bios_way(v: Pc):
    """A PC that starts the stick the old BIOS way (CSM): the stick's boot menu says how to start it with UEFI, and so does the installer when it is started without that menu, in both modes. Enter restarts the PC
    (here -no-reboot turns it off), but not an Enter from before the words, and nothing is written."""
    words = once((REPO / "image/installer/product/usr/share/anaconda/tgos-needs-uefi.txt").read_text())
    before = v.work / "before.qcow2"
    shutil.copy(v.dir / "disk.qcow2", before)
    for what, start, shown in (("the stick's boot menu", lambda: v.start(f"{v.stick()} -no-reboot", wait=False, sb="off", LAB_FIRMWARE="bios"), lambda: text_screen(v)),
                               ("the installer without that menu", lambda: v.by_kernel("", "-no-reboot", LAB_FIRMWARE="bios"), v.log),
                               ("its text mode without that menu", lambda: v.by_kernel("inst.text", "-no-reboot", LAB_FIRMWARE="bios"), v.log)):
        def enter(): v.type("\r") if shown == v.log else v.qmp("send-key", keys=[{"type": "qcode", "data": "ret"}])
        start()
        end, early = time.time() + 900 * edge.SLOWER, 0
        while words not in (said := once(seen := shown())) and v.running() and time.time() < end:
            if words[:15] not in said:                     # somebody impatient
                enter()
                early += 1
            time.sleep(1)
        v.r.say(seen[-1500:])
        v.r.check(words in said, f"{what} says what to do")
        time.sleep(20)
        if v.r.check(v.running(), f"{what} waits, although Enter was pressed {early} times before the words"):
            enter()
            v.r.check(v.off_by_itself(), f"{what}: Enter restarts the PC")
        v.cut()
        v.r.check(run("qemu-img", "compare", before, v.dir / "disk.qcow2").returncode == 0, f"{what}: every byte of the disk is as before")


def text_screen(v: Pc) -> str:
    """The 80 x 25 signs on the screen of a PC without UEFI, as GRUB shows them."""
    shot = v.dir / "logs/screen.bin"
    v.qmp("pmemsave", val=0xb8000, size=4000, filename=str(shot))
    signs = shot.read_bytes()[::2].decode("cp437")
    shot.unlink()
    return "\n".join(signs[n:n + 80].rstrip() for n in range(0, 2000, 80))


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
    edge.in_general_mode(v, "the next start", 1, typed=opens is opened)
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
    # Until `stable` is a version with the new keys, a PC on 0.9 refuses what it offers (D-362). It has asked the server for it all the same.
    v.r.check(said.endswith("exit 0") or "cryptographic signature verification failed: invalid signature" in said, f"it finds the server of the updates: {said[-300:]}")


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
