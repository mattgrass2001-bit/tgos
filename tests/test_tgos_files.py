"""KI-606, D-498: tgos-files on the TGOS stick finds people's files on the PC's disks without writing to them, and copies them to another drive. The PC's disks are folders here, and the programs
that open them are stand-ins. Real file systems, also damaged ones, are in evidence/recovery-round-13/damaged-disk.sh, and the whole way from the stick is a case of the lab
(lab/install-cases.py, MX-02)."""
import builtins
import ctypes
import errno
import itertools
import json
import os
import re
import shlex
import struct
import subprocess
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "image/installer/product/usr/bin/tgos-files"
SOUND, KEEPS_SUMS, LAST = "rescue=nologreplay", "rescue=ignorebadroots", "rescue=all"


class Pc:
    """A PC with disks. `typed("sdb1", "2")` is `tgos-files sdb1 2`; the answer is the exit code and what is on the screen."""

    def __init__(self, tmp_path, capsys):
        self.dir, self.capsys, self.whole, self.opens, self.mounts, self.log = tmp_path, capsys, [], {}, {}, []
        self.owned, self.passphrases, self.groups, self.dmesg, self.owners, self.saved, self.sticks_fast, self.fat, self.room, self.flags, self.fails = {}, {}, [], "", {}, True, False, False, 10**12, 0, {}
        self.roots, self.read_only, self.protects, self.written, self.names_left = {}, set(), True, set(), 10**6
        self.bad, self.reads = range(10**9), 0              # the bad 4096 bytes of each file whose name has "broken" in it
        p = self.program = types.ModuleType("tgos_files")
        exec(compile(PROGRAM.read_text(), PROGRAM, "exec"), p.__dict__)
        p.AT, p.SYS, p.TTY, p.run, p.open = str(tmp_path / "run"), str(tmp_path / "sys"), "/dev/null", self.run, self.open
        p.os = types.ModuleType("os")
        p.os.__dict__.update(vars(os), geteuid=lambda: 0, umask=lambda mode: None, lstat=self.lstat, open=self.create, mkdir=self.mkdir, symlink=self.symlink, chown=lambda path, uid, gid: self.owned.update({os.path.basename(path): uid}),
                             statvfs=lambda path: types.SimpleNamespace(f_flag=self.flags | os.ST_RDONLY * any(path.startswith(m) and d in self.read_only for m, d in self.mounts.items()), f_bavail=self.room // 512, f_frsize=512,
                                                                        f_files=10**6, f_favail=self.names_left))
        p.os.path = types.ModuleType("path")
        p.os.path.__dict__.update(vars(os.path), ismount=lambda path: str(path) in self.mounts)
        p.signal = types.SimpleNamespace(**{x: x for x in ("SIGINT", "SIGTERM", "SIGHUP", "SIG_IGN", "default_int_handler")}, signal=lambda *a: None)
        p.subprocess = types.SimpleNamespace(run=self.cryptsetup, DEVNULL=None, CompletedProcess=subprocess.CompletedProcess)

    def disk(self, name, *parts, model="Lab Disk", outside=False, fstype=None, uuid=None):
        self.whole.append(d := self.device(name, fstype, uuid=uuid, kind="disk", model=model, outside=outside))
        d["children"] = list(parts)
        return d

    def device(self, name, fstype, files=(), size=10**11, uuid=None, kind="part", model=None, outside=False, opens=SOUND, children=()):
        """FILES that end with / are folders. OPENS is what has to be in the mount options."""
        name = f"/dev/{name}"
        self.opens[name] = opens
        for x in files:
            self.put(name, x)
        return {"name": name, "kname": name, "type": kind, "size": size, "fstype": fstype, "uuid": uuid or name, "model": model, "hotplug": False, "subsystems": "block:scsi:usb:pci" if outside else "block:nvme:pci", "children": list(children)}

    def there(self, device):
        """The folder that is on a disk."""
        (folder := self.dir / "disks" / device.replace("/", "_")).mkdir(parents=True, exist_ok=True)
        return folder

    def put(self, device, name, text="x"):
        path = self.there(device) / name
        (path if name.endswith("/") else path.parent).mkdir(parents=True, exist_ok=True)
        if not name.endswith("/"):
            path.write_text(text)
        return path

    def installer_opens(self, device, at="sysimage", part=""):
        self.mounts[str(self.dir / at)] = device
        (self.dir / at).parent.mkdir(exist_ok=True)
        (self.there(device) / part).rename(self.dir / at) if device not in self.btrfs() else (self.dir / at).mkdir()

    def btrfs(self):
        return {d["name"] for d in self.program.disks().values() if d["fstype"] == "btrfs"}

    # the programs
    def run(self, *command):
        self.log.append(" ".join(command))
        out, code = "", 0
        match command:
            case ("lsblk", *_):
                def full(d):
                    return {**d, "mountpoints": (on := [m for m, x in self.mounts.items() if x == d["name"]]) or [None], "fsroots": [self.roots.get(m, "/") for m in on] or [None], "children": [full(x) for x in d["children"]]}
                out = json.dumps({"blockdevices": [full(d) for d in self.whole]})
            case ("mount", "--bind", "-o", "ro", source, folder):
                os.rmdir(folder)
                os.rename(source, folder)
                self.mounts[folder] = self.mounts.pop(source)
            case ("blockdev", way, device):
                code = 0 if self.protects else 1
                if self.protects:
                    self.read_only = self.read_only | {device} if way == "--setro" else self.read_only - {device}
            case ("mount", "-t", kind, "-o", how, device, folder):
                needs = self.opens[device]
                if kind.startswith("ext") and "rw" not in how and device not in self.read_only:          # as Linux does it, also with `ro,noload`
                    self.written.add(device)
                code = 32 if kind == "ext2" and "noload" in how else 0 if kind in ("vfat", "exfat", "ntfs3") or "rw" in how and needs or needs and all(x in how for x in needs.split()) or kind != "btrfs" and needs == SOUND else 32
                if code == 0 and self.opens[device] != "says yes, and is not there":
                    os.rmdir(folder)
                    os.rename(self.there(device), folder)
                    self.mounts[folder] = device
                    self.mounts_how = {**getattr(self, "mounts_how", {}), folder: how.replace("rescue=all", "rescue=ignorebadroots:ignoredatacsums")}
            case ("umount", folder) if not self.sticks_fast:
                os.rename(folder, self.there(self.mounts[folder]).parent / self.mounts.pop(folder).replace("/", "_"))
                os.mkdir(folder)
            case ("findmnt", "-no", "OPTIONS", folder):
                out = getattr(self, "mounts_how", {}).get(folder, "ro")
            case ("dmesg",):
                out = self.dmesg
            case ("vgs", *_):
                out = "".join(f"  {g}\n" for g in self.groups)
            case ("sync", "-f", _):
                code = 0 if self.saved else 1
        return subprocess.CompletedProcess(command, code, out, "mount: no\nmore" if code else "")

    def cryptsetup(self, command, stdin):
        self.log.append(" ".join(command))
        name, mapping = command[-2:]
        if name in self.passphrases:
            next(x for d in self.whole for x in (d, *d["children"]) if x["name"] == name)["children"] = [self.device(f"mapper/{mapping}", kind="crypt", **dict(zip(("fstype", "files", "opens"), self.passphrases[name])))]

    # the other drive, and a disk with faults
    def lstat(self, path):
        if "rotten" in str(path):
            raise OSError(errno.EIO, "Input/output error", path)
        st = os.lstat(path)
        uid = next((u for end, u in self.owners.items() if str(path).endswith(end)), 0 if os.path.basename(path) in ("home", "root", "var", "etc") else 1000)
        return types.SimpleNamespace(**{x: getattr(st, x) for x in dir(st) if x.startswith("st_")} | {"st_uid": uid})

    def new(self, path, how=os.O_EXCL):
        if f"{self.program.AT}/copy" in str(path) and self.fat:
            if ":" in os.path.basename(path):
                raise OSError(errno.EINVAL, "Invalid argument", path)
            if there := [x for x in os.listdir(os.path.dirname(path)) if x.lower() == os.path.basename(path).lower()]:
                if not how & os.O_EXCL:                     # FAT opens the file that has the name already, and a program that asks for that empties it
                    return os.path.join(os.path.dirname(path), there[0])
                raise FileExistsError(errno.EEXIST, "File exists", path)
        for end, error in self.fails.items():
            if str(path).endswith(end) and "/copy/" in str(path):
                raise KeyboardInterrupt if error is KeyboardInterrupt else OSError(error, os.strerror(error), path)
        return path

    def create(self, path, how, *a):
        return os.open(self.new(path, how), how, *a)

    def mkdir(self, path, *a):
        return os.mkdir(self.new(path), *a)

    def symlink(self, to, path):
        if self.fat:
            raise PermissionError(errno.EPERM, "Operation not permitted", path)
        os.symlink(to, path)

    def open(self, path, *a, **kw):
        f = builtins.open(path, *a, **kw)
        if "broken" not in str(path) or "/copy/" in str(path):
            return f

        class Broken:
            """As the kernel reads: up to the first bad spot, and an error for a read that begins there. With `large` a large read fails also when it begins before the spot."""
            __enter__, __exit__, seek = lambda self: self, lambda self, *a: f.close(), lambda self, *a: f.seek(*a)

            def read(_, n):
                self.reads += 1
                at = f.tell()
                spot = next((x * 4096 for x in range(at // 4096, (at + n - 1) // 4096 + 1) if x in self.bad), None)
                if spot is not None and (spot <= at or "large" in str(path) and n > 4096):
                    f.seek(n, 1)                            # where a file stands after an error is nobody's promise
                    raise OSError(errno.EIO, "Input/output error")
                return f.read(n if spot is None else spot - at)
        return Broken()

    def typed(self, *words):
        self.log.clear()
        self.capsys.readouterr()
        try:
            code = self.program.main(list(words))
        except SystemExit as e:
            print(e.code)
            code = 1
        return code, self.capsys.readouterr().out

    def on(self, device, name=""):
        assert f"/dev/{device}" not in self.mounts.values(), "still open"
        return self.there(f"/dev/{device}") / name


@pytest.fixture
def pc(tmp_path, capsys):
    return Pc(tmp_path, capsys)


def offered(text):
    """The words of each line that the program shows for typing."""
    return [shlex.split(x) for x in re.findall(r"^  (tgos-files .+)$", text, re.M)]


def usual(pc, *files, opens=SOUND):
    """TGOS's disk and a stick from the shop."""
    pc.disk("nvme0n1", pc.device("nvme0n1p1", "vfat", size=6 * 10**8), pc.device("nvme0n1p3", "btrfs", files or ["home/kid/diary"], opens=opens), model="Lab SSD")
    pc.disk("sdb", pc.device("sdb1", "vfat", ["old/thing"], size=64 * 10**9), model="Lab Stick", outside=True)


def test_the_two_commands_in_the_usual_case(pc):
    usual(pc)
    at = pc.program.AT
    code, text = pc.typed()
    assert code == 0 and "  1  kid  (Lab SSD, 100 GB: nvme0n1p3/home)\nFiles from the last moments before the PC stopped can be missing.\n" in text
    assert text.endswith("Steam's games are left out, because Steam can load them again. A few games keep\nsaves or mods in their own folder. To copy the whole list, with games:\n  tgos-files sdb1 all\n"
                         "To copy the home folders to a drive, type its line and press Enter:\nLab Stick, 100 GB:\n  tgos-files sdb1\n")
    assert [x for x in pc.log if x.startswith(("mount", "blockdev"))] == ["blockdev --setro /dev/nvme0n1p3", f"mount -t btrfs -o ro,subvolid=5,rescue=nologreplay /dev/nvme0n1p3 {at}/nvme0n1p3"]
    code, text = pc.typed("sdb1")
    assert code == 0 and "Files in the folder tgos-files-1 on the drive: 1 (1 KB)" in text and text.endswith("You can unplug sdb1 now. `exit` restarts the PC.\n")
    assert [x for x in pc.log if x.split()[0] in ("blockdev", "mount", "sync", "umount")] == ["blockdev --setrw /dev/sdb1", f"mount -t vfat -o rw,utf8,nosuid,nodev /dev/sdb1 {at}/copy", f"sync -f {at}/copy", f"umount {at}/copy"]
    assert pc.on("sdb1", "tgos-files-1/kid/diary").read_text() == "x" and pc.on("sdb1", "old/thing").exists()


def test_without_a_drive_it_says_to_plug_one_in(pc):
    pc.disk("sda", pc.device("sda2", "ext4", ["home/kid/diary"]))
    assert "plug in a USB stick or a USB disk, wait a few seconds, and type\ntgos-files again." in pc.typed()[1]
    assert pc.typed("sdb1") == (1, "There is no drive with the name sdb1.\nTo copy them, plug in a USB stick or a USB disk, wait a few seconds, and type\ntgos-files again.\n")


@pytest.mark.parametrize("name, subsystems, hotplug, kind, offered", [
    ("sdb", "block:scsi:usb:pci", False, None, True),                       # a USB disk, as the lsblk of Fedora 45 (util-linux 2.42.4) tells it in a VM
    ("mmcblk0", "block:mmc:mmc_host:pci", False, "SD", True), ("mmcblk0", "block:mmc:mmc_host:pci", False, "MMC", False),          # an SD card, and the built-in disk of a small laptop
    ("nvme1n1", "block:nvme:pci", True, None, True), ("nvme1n1", "block:nvme:pci", False, None, False), ("sdc", "block:scsi:pci", False, None, False), ("sdc", None, False, None, False)])
def test_a_drive_that_was_plugged_in_is_offered_whatever_the_mainboard_says_of_its_port(pc, name, subsystems, hotplug, kind, offered):
    """lsblk's HOTPLUG says no for a USB disk when the mainboard doesn't name its port. The program went by that alone, and in the lab's VM it said "plug in a USB stick" again and again."""
    pc.disk("nvme0n1", pc.device("nvme0n1p3", "btrfs", ["home/kid/diary"]))
    pc.disk(name, pc.device(f"{name}p1", "vfat")).update(subsystems=subsystems, hotplug=hotplug)
    if kind:
        (at := pc.dir / f"sys/class/block/{name}/device").mkdir(parents=True)
        (at / "type").write_text(f"{kind}\n")
    text = pc.typed()[1]
    assert (f"  tgos-files {name}p1\n" in text, "plug in a USB stick" in text) == (offered, not offered)


def test_the_copy_comes_after_the_list(pc):
    usual(pc)
    assert pc.typed("sdb1") == (1, "First type tgos-files alone. It finds your files and says what to type next.\n")


@pytest.mark.parametrize("opens", [None, "says yes, and is not there"])
def test_a_drive_that_does_not_open_gets_nothing_and_neither_does_the_memory(pc, opens):
    """The old commands copied into the installer's memory then, without an error, and `exit` deleted the copy."""
    usual(pc)
    pc.typed()
    pc.whole[1]["children"][0]["fstype"] = "ext4"
    pc.opens["/dev/sdb1"] = opens
    code, text = pc.typed("sdb1")
    assert code == 1 and "sdb1 (Lab Stick, 100 GB) can't be opened for writing. Nothing was copied." in text
    assert os.listdir(f"{pc.program.AT}/copy") == [] and "eject it there first, or use another drive." in text
    pc.disk("sda", pc.device("sda3", "ntfs", opens="says yes, and is not there"))
    assert "start Windows and shut it down with the Shift key held down, or use another drive." in pc.typed("sda3", "--inside")[1]


def test_a_write_protected_drive_and_one_that_is_too_small(pc):
    usual(pc, "home/kid/diary", "home/mum/film")
    pc.typed()
    pc.flags = os.ST_RDONLY
    code, text = pc.typed("sdb1")
    assert code == 1 and "is write-protected. Nothing was copied." in text and "You can unplug sdb1 now." in text
    pc.flags, pc.room = 0, 3 * 512
    (Path(pc.program.AT) / "nvme0n1p3/home/mum/film").write_text("x" * 3000)
    code, text = pc.typed("sdb1")
    assert code == 1 and "sdb1 (Lab Stick, 100 GB) is too small." in text and "  1  kid: 1 KB\n  2  mum: 4 KB\nThe largest parts:\n     3 KB  2/film\n     1 KB  1/diary\nNothing was copied. Use a larger drive, or copy what fits, for example:\n  tgos-files sdb1 1\n" in text
    assert os.listdir(pc.on("sdb1")) == ["old"]
    assert pc.typed("sdb1", "1")[0] == 0 and os.listdir(pc.on("sdb1", "tgos-files-1")) == ["kid"]


def test_nothing_on_the_drive_is_replaced(pc):
    """Two people of one name, on two disks or in capitals, and a copy of last month."""
    usual(pc, "home/kid/diary", "home/Kid/letters")
    pc.disk("sda", pc.device("sda2", "ext4", ["home/kid/thesis"]))
    pc.fat = True
    pc.put("/dev/sdb1", "tgos-files-1/kid/diary", "last month")
    pc.typed()
    assert pc.typed("sdb1")[0] == 0
    assert pc.on("sdb1", "tgos-files-1/kid/diary").read_text() == "last month"
    assert sorted(str(x.relative_to(pc.on("sdb1"))) for x in pc.on("sdb1", "tgos-files-2").glob("*/*")) == ["tgos-files-2/Kid/letters", "tgos-files-2/kid-2/diary", "tgos-files-2/kid-3/thesis"]
    assert pc.typed("sdb1")[0] == 0 and pc.on("sdb1", "tgos-files-3").is_dir()


def test_a_disk_keeps_its_folder_when_another_one_is_unlocked_later(pc):
    """After a mistyped passphrase the second run opened the encrypted disk over the other one, whose files were then gone from the list."""
    pc.disk("nvme0n1", pc.device("nvme0n1p3", "crypto_LUKS"), pc.device("nvme0n1p4", "crypto_LUKS"))
    pc.disk("sda", pc.device("sda2", "ext4", ["home/kid/diary"]))
    pc.passphrases["/dev/nvme0n1p4"] = "ext4", ["home/old/letters"]
    code, text = pc.typed()
    asked = [f"cryptsetup open --readonly --tries 3 /dev/nvme0n1p{n} tgos-files-nvme0n1p{n}" for n in (3, 4)]
    assert [x for x in pc.log if "cryptsetup" in x] == asked and "nvme0n1p3 (Lab Disk, 100 GB) is encrypted. Type its passphrase" in text
    assert "  nvme0n1p3, 100 GB (Lab Disk, 100 GB): encrypted, and it stayed locked. To try again, type tgos-files\n" in text
    pc.passphrases["/dev/nvme0n1p3"] = "btrfs", ["home/kid/thesis"]
    code, text = pc.typed()
    assert [x for x in pc.log if "cryptsetup" in x] == asked[:1] and "can't look into" not in text
    at = pc.program.AT
    assert re.findall(r"^  \d  (\S+)  \(.*: (\S+)\)$", text, re.M) == [("kid", "nvme0n1p3/home"), ("old", "nvme0n1p4/home"), ("kid", "sda2/home")]
    assert (Path(at) / "sda2/home/kid/diary").exists() and (Path(at) / "nvme0n1p3/home/kid/thesis").exists()


def test_what_the_installer_has_opened(pc):
    """With choice 1 it opens the system's part first, and stops when /boot fails: the part home was never looked at, and "no files" was the answer. A file system other than btrfs opens only once."""
    usual(pc, "home/kid/diary", "root/etc/")
    pc.disk("sda", pc.device("sda3", "xfs", ["kid/.config/", "kid/thesis"]))
    pc.installer_opens("/dev/nvme0n1p3")
    pc.installer_opens("/dev/sda3", "sysimage-home")
    code, text = pc.typed()
    at = pc.program.AT
    assert "  1  kid  (Lab SSD, 100 GB: nvme0n1p3/home)\n  2  kid  (Lab Disk, 100 GB: sda3)\n" in text and "Other folders" not in text
    assert f"mount --bind -o ro {pc.dir}/sysimage-home {at}/sda3" in pc.log


@pytest.mark.parametrize("opens, dmesg, tries, says", [
    (SOUND, "", 1, []), (KEEPS_SUMS, "", 3, ["DAMAGED"]), (LAST, "", 5, ["WORSE"]), (KEEPS_SUMS, "[ 1.0] BTRFS info (device sda2 state EC): ignoring bad roots\n", 3, ["WORSE"]),
    ("degraded", "", 2, ["MISSING"]), (f"{KEEPS_SUMS} degraded", "", 4, ["DAMAGED", "MISSING"]), (f"{LAST} degraded", "", 6, ["WORSE", "MISSING"])])
def test_a_damaged_btrfs_opens_in_the_gentlest_way_that_works(pc, opens, dmesg, tries, says):
    """rescue=all came right after the ordinary way: it gives up the checksums, and a broken photo was copied without a word. So the person hears it twice when there is no other way. The kernel
    gives them up by itself, too, when their own list is damaged."""
    usual(pc, opens=opens)
    pc.dmesg, said = dmesg, " ".join(getattr(pc.program, x) for x in says)
    code, text = pc.typed()
    ways = [x.split()[4] for x in pc.log if x.startswith("mount")]
    assert code == 0 and len(ways) == tries and (f"-\nYour files are here:\n  1  kid  (Lab SSD, 100 GB: nvme0n1p3/home)\n" + (f"nvme0n1p3 (Lab SSD, 100 GB): {said}\n" if says else "") + "Files from the last") in text
    assert all(LAST not in w for w in ways[:4]) and all(w.startswith("ro,subvolid=5,rescue=") for w in ways)
    code, text = pc.typed("sdb1")
    assert code == 0 and (pc.program.WORSE in text) == ("WORSE" in says)


def test_nothing_plays_back_a_journal_or_writes_to_a_disk():
    program = PROGRAM.read_text()
    ways = {}
    exec(program[program.index("WAYS = {"):program.index("# How the other drive opens")], ways)
    assert ways["WAYS"]["ext4"] == ways["WAYS"]["ext3"] == ["ro,noload"] and ways["WAYS"]["ext2"] == ["ro"] and ways["WAYS"]["xfs"] == ["ro,norecovery,nouuid"]          # nouuid: a disk and its copy
    assert all(w.startswith("ro,") and ("rescue=nologreplay" in w or "rescue=all" in w) for w in ways["WAYS"]["btrfs"])
    assert program.count('"cryptsetup"') == program.count('"cryptsetup", "open", "--readonly"') == 1
    assert not any(word in program for word in ("btrfs check", "fsck", "mkfs", "wipefs", '"dd"', "zero-log", "--force"))


@pytest.mark.parametrize("opens", [SOUND, KEEPS_SUMS])
def test_a_btrfs_over_two_disks_is_one(pc, opens):
    """Its second disk was called unreadable, and the PC's own disk could take the copy."""
    for x in "ab":
        pc.disk(f"sd{x}", pc.device(f"sd{x}2", "btrfs", ["home/kid/diary"] if x == "a" else [], uuid="u", opens=opens), model=f"Disk {x}")
        (pc.dir / "sys/fs/btrfs/u/devices" / f"sd{x}2").mkdir(parents=True)
    code, text = pc.typed()
    assert code == 0 and "  1  kid  (Disk a, 100 GB and Disk b, 100 GB: sda2/home)" in text and "can't look into" not in text
    assert pc.typed() == (code, text)
    code, text = pc.typed("sdb2")
    assert code == 1 and "sdb2 (Disk b, 100 GB) is on a disk that holds your files" in text


def test_a_copy_of_a_disk_is_a_disk_of_its_own(pc):
    for x in "ab":
        pc.disk(f"sd{x}", pc.device(f"sd{x}2", "btrfs", [f"home/kid/{x}"], uuid="u"), model=f"Disk {x}")
    (pc.dir / "sys/fs/btrfs/u/devices/sda2").mkdir(parents=True)
    assert "  1  kid  (Disk a, 100 GB: sda2/home)" in (text := pc.typed()[1]) and "  2  kid  (Disk b, 100 GB: sdb2/home)" in text


def test_the_drive_for_the_copy_does_not_stay_open(pc):
    """An empty backup drive with a Linux file system was opened for reading only and kept, so the copy could not be written."""
    usual(pc)
    pc.whole[1]["children"][0]["fstype"] = "ext4"
    pc.owners["/old"] = 0
    pc.there("/dev/sdb1").joinpath("old").rename(pc.there("/dev/sdb1") / "lost+found")
    pc.typed()
    assert "/dev/sdb1" not in pc.mounts.values()
    pc.there("/dev/sdb1").joinpath("lost+found").rename(pc.there("/dev/sdb1") / "old")
    pc.owners["/old"] = 1000                                                                             # and one with a folder of a person's stays open
    assert "Other folders and files, for example games:\n  2  old  (Lab Stick, 100 GB: sdb1)\n" in pc.typed()[1] and "/dev/sdb1" in pc.mounts.values()
    assert "sdb1 (Lab Stick, 100 GB) holds one of these folders itself." in pc.typed("sdb1", "2")[1]
    assert pc.typed("sdb1")[0] == 0 and pc.on("sdb1", "tgos-files-1/kid/diary").exists()


def test_the_pcs_own_disk_and_the_stick_take_no_copy(pc):
    """Below encryption and a volume group too, and a disk into which the program couldn't look."""
    pc.disk("nvme0n1", pc.device("nvme0n1p1", "vfat"), pc.device("nvme0n1p2", "ext4", ["loader/"]), pc.device("nvme0n1p3", "crypto_LUKS", children=[
        pc.device("mapper/luks", "LVM2_member", kind="crypt", children=[pc.device("mapper/vg-home", "ext4", ["home/kid/diary"], kind="lvm")])]))
    pc.disk("sda", pc.device("sda1", "exfat"), pc.device("sda2", "linux_raid_member"), outside=True)
    pc.disk("sdc", pc.device("sdc1", "iso9660"), pc.device("sdc2", "vfat", size=10**7), fstype="iso9660", outside=True)
    pc.disk("sdg", pc.device("sdg1", "exfat"), model="Old Stick", fstype="iso9660", outside=True)        # it started a PC once, and has a new partition table since
    pc.disk("sdd", fstype="exfat", outside=True)
    pc.disk("sde", pc.device("sde1", "exfat"), pc.device("sde2", "ntfs"), outside=True)
    pc.disk("sdf", outside=True)
    pc.mounts["/run/install/repo"] = "/dev/sdd"
    code, text = pc.typed()
    assert code == 0 and [x[1] for x in offered(text)] == ["sdg1", "sdg1", "sdg1", "sde1", "sde2"]
    pc.log.clear()
    for name, says in {"nvme0n1p1": "is on a disk that holds your files", "/dev/nvme0n1p2": "is on a disk that holds your files", "mapper/vg-home": "is on a disk that holds your files", "sda1": "or may hold some", "sdc2": "is the TGOS stick itself, or another one that starts a PC",
                       "sdd": "is the TGOS stick itself", "sde": "is a whole drive. Type the name of a part of it: sde1, sde2", "sdf": "has no file system that this program can write to", "sdx": "There is no drive with the name sdx."}.items():
        code, text = pc.typed(name)
        assert code == 1 and says in text, name
        assert not any(x.startswith("mount") for x in pc.log)
    pc.mounts["/mnt"] = "/dev/sde1"
    assert pc.typed("sde1")[1].endswith("is in use. Type these two lines, then try again:\n  cd /\n  umount /mnt\n")
    next(d for d in pc.whole if d["name"] == "/dev/sde")["children"][0]["fstype"] = "zfs_member"
    assert "has no file system that this program can write to, and it never formats a drive. Plug in another drive. One as it comes from a shop is ready to use.\n" in pc.typed("sde1")[1]


@pytest.mark.parametrize("home", ["home/kid", "home00/kid", "root/home/kid", "root/ostree/deploy/default/var/home/kid", "root00/var/home/kid", "ostree/deploy/default/var/home/kid", "@home/kid", "@/home/kid", "@rootfs/home/kid", "var/home/kid"])
@pytest.mark.parametrize("uid", [0, 500, 1000, 60001, 1234567890])
def test_every_home_folder_counts_whoever_owns_it(pc, home, uid):
    """One that was copied back as root, or of an account of a company, was left out without a word."""
    usual(pc, f"{home}/diary", *(f"{home[:-3]}{x}/thing" for x in ("linuxbrew", "lost+found", ".snapshots")))
    pc.owners[home] = uid
    text = pc.typed()[1]
    place = {"root/ostree/deploy/default/var/home/kid": "root/.../home", "ostree/deploy/default/var/home/kid": "ostree/.../home"}.get(home, home[:-4])
    assert f"  1  kid  (Lab SSD, 100 GB: nvme0n1p3/{place})\nFiles from" in text


def test_home_folders_come_first_and_other_folders_only_when_asked_for(pc):
    """A disk with games came first, and filled the stick."""
    pc.disk("sda", pc.device("sda1", "ext4", ["SteamLibrary/steamapps/common/Game/data", "backup-of-root/x", "mum/.bashrc", "lost+found/"]))
    pc.owners |= {"/backup-of-root": 0, "/mum": 1001}
    usual(pc)
    code, text = pc.typed()
    assert [x.split()[1] for x in text.splitlines() if x.startswith("  ") and x[2].isdigit()] == ["SteamLibrary", "backup-of-root", "mum", "kid"] and "Other folders and files, for example games:\n  3" in text
    assert pc.typed("sdb1")[0] == 0 and sorted(os.listdir(pc.on("sdb1", "tgos-files-1"))) == ["kid", "mum"]
    assert pc.typed("sdb1", "3", "2")[0] == 0 and sorted(os.listdir(pc.on("sdb1", "tgos-files-2"))) == ["SteamLibrary", "kid"]
    assert pc.on("sdb1", "tgos-files-2/SteamLibrary/steamapps/common/Game/data").exists()
    assert pc.typed("sdb1", "4")[0] == 0 and pc.on("sdb1", "tgos-files-3/sda1/backup-of-root/x").exists()
    for wrong in "0", "5", "kid", "-1":
        assert pc.typed("sdb1", wrong) == (1, "The numbers are 1 to 4. Type tgos-files to see the list.\n")


def test_steams_games_are_left_out_but_not_what_was_saved(pc):
    steam = [f"home/kid/{s}/steamapps/{x}" for s in (".local/share/Steam", ".var/app/com.valvesoftware.Steam/data/Steam") for x in ("common/Game/data", "shadercache/1/a", "downloading/1/a", "compatdata/1/save", "appmanifest_1.acf")]
    usual(pc, *steam, "home/kid/common/letter")
    assert "tgos-files sdb1 all" in pc.typed()[1]
    code, text = pc.typed("sdb1")
    copied = {str(x.relative_to(pc.on("sdb1", "tgos-files-1/kid"))) for x in pc.on("sdb1", "tgos-files-1/kid").rglob("*") if x.is_file()}
    assert code == 0 and copied == {x[9:] for x in steam if "compatdata" in x or "manifest" in x} | {"common/letter"}
    assert pc.typed("sdb1", "all")[0] == 0 and sum(x.is_file() for x in pc.on("sdb1", "tgos-files-2/kid").rglob("*")) == len(steam) + 1


def test_a_disk_that_it_can_not_look_into_is_named(pc):
    """The answer was only "No folder was found", and the guide's next step is the installation, which erases everything."""
    pc.disk("sda", *(pc.device(f"sda{n}", kind, size=size, opens=None) for n, (kind, size) in enumerate(
        [("btrfs", 10**11), (None, 10**11), ("LVM2_member", 10**11), ("linux_raid_member", 10**11), ("ntfs", 10**11), ("vfat", 10**11), ("BitLocker", 10**11), ("swap", 10**11), (None, 10**8)])))
    pc.disk("sdb", model="Lost Table")
    code, text = pc.typed()
    named = text.split("This program can't look into:\n")[1].split("Files may still be there. A data rescue service can help, but only before you\ninstall anything on that disk.")[0]
    assert code == 1 and [x.split(",")[0].strip() for x in named.splitlines()] == ["sda0", "sda1", "sda2", "sda3", "sdb"] and "sda0, 100 GB (Lab Disk, 100 GB): damaged, and no way to open it worked" in named
    assert text.endswith("No home folder was found. If the PC went off suddenly, type `exit`, start the stick\nagain, and choose 1 instead of 3 before tgos-files.\n")


@pytest.fixture
def damaged_lists(pc, monkeypatch):
    """The list of each folder in the answer has a damaged spot after two names. Python's own listdir and walk give nothing of such a list."""
    folders = []

    def half(path="."):
        if not str(path).endswith(tuple(folders) or "-"):
            return scandir(path)

        class Half:
            __enter__, __exit__ = lambda self: self, lambda self, *a: None

            def __iter__(self):
                with scandir(path) as names:
                    yield from sorted(names, key=lambda x: x.name)[:2]
                raise OSError(errno.EIO, "Input/output error", str(path))

            def __next__(self):
                self.names = getattr(self, "names", None) or iter(self)
                return next(self.names)
        return Half()

    def none(path="."):
        if str(path).endswith(tuple(folders) or "-"):
            raise OSError(errno.EIO, "Input/output error", str(path))
        return listdir(path)
    scandir, listdir = os.scandir, os.listdir
    monkeypatch.setattr(os, "scandir", half)
    pc.program.os.scandir, pc.program.os.listdir, pc.program.ctypes = half, none, types.SimpleNamespace(CDLL=lambda name: object())           # a file system on which nothing goes on behind the spot
    return folders


def test_the_files_before_a_damaged_spot_in_a_folders_list_are_copied(pc, damaged_lists):
    """Of 4000 photos the kernel still named 2038, and none of them was in the copy."""
    usual(pc, "home/kid/Pictures/1", "home/kid/Pictures/2", "home/kid/Pictures/3", "home/kid/Texts/t", *(f"home/kid/broken{n}" for n in range(6)))
    damaged_lists.append("/Pictures")
    pc.typed()
    code, text = pc.typed("sdb1")
    assert code == 1 and sorted(os.listdir(pc.on("sdb1", "tgos-files-1/kid/Pictures"))) == ["1", "2"] and pc.on("sdb1", "tgos-files-1/kid/Texts/t").exists()
    assert "NOT in the copy, or not completely: 7\n  kid/Pictures: the list of this folder is damaged, so files in it may be missing\n" in text


def test_a_damaged_spot_in_the_list_of_home_does_not_hide_all_people(pc, damaged_lists):
    usual(pc, "home/kid/diary", "home/mum/diary", "home/old/diary")
    damaged_lists.append("/nvme0n1p3/home")
    code, text = pc.typed()
    assert code == 0 and re.findall(r"^  \d  (\S+)", text, re.M) == ["kid", "mum"] and "  nvme0n1p3, 100 GB (Lab SSD, 100 GB): can't be read, or not to the end: home\n" in text
    code, text = pc.typed("sdb1")
    assert code == 1 and "NOT in the copy, or not completely: 1\n  nvme0n1p3/home: can't be read, or not to the end. What is in it may be missing\n" in text
    assert pc.typed("sdb1", "1")[0] == 0                    # somebody who types a number knows what is in the list


def test_a_home_folder_that_can_not_be_opened_is_named(pc):
    """The list and the copy said only that some folders can't be read, and nobody learned that dad's files are missing."""
    usual(pc, "home/kid/diary", "home/rotten-dad/diary")
    assert "nvme0n1p3, 100 GB (Lab SSD, 100 GB): can't be read, or not to the end: home/rotten-dad\n" in pc.typed()[1]
    code, text = pc.typed("sdb1")
    assert code == 1 and "nvme0n1p3/home/rotten-dad: can't be read" in text and "home/rotten-dad" in pc.on("sdb1", "tgos-files-1/tgos-files.txt").read_text()


@pytest.mark.parametrize("bad, there", [(range(3, 6), [0, 1, 2, 6, 7, 8, 9]), (range(0, 2), range(2, 10)), ([2, 7], [0, 1, 3, 4, 5, 6, 8, 9]), (range(4, 10), range(4)), (range(9), [9])],
                         ids=["the middle", "the start", "two spots", "up to the end", "all but the last"])
def test_the_names_behind_a_damaged_spot_in_a_folders_list_are_copied_too(pc, damaged_lists, bad, there):
    """Of 4000 photos behind one damaged block 1666 were copied, and 3788 could be read. The kernel gives an error for each place that the block holds."""
    usual(pc, *(f"home/kid/Pictures/{n}.jpg" for n in range(10)), "home/kid/Pictures/new/x")
    damaged_lists.append("/Pictures")
    at, real = {}, pc.program.os.lseek

    def getdents64(fd, buffer, size):
        n = at.setdefault(fd, 0)
        if n >= 11:
            return 0
        if n in bad:
            return -1
        name = (f"{n}.jpg" if n < 10 else "new").encode() + b"\0"
        record = struct.pack("=QqHB", 1, n + 1, 19 + len(name) + 3, 0) + name + b"\0\0\0"
        buffer[:len(record)], at[fd] = record, n + 1
        return len(record)
    pc.program.ctypes = types.SimpleNamespace(CDLL=lambda name: types.SimpleNamespace(getdents64=getdents64), create_string_buffer=ctypes.create_string_buffer)
    pc.program.os.lseek = lambda fd, n, how: at.__setitem__(fd, n) if fd in at else real(fd, n, how)
    pc.program.os.close = lambda fd: (at.pop(fd, None), os.close(fd))
    pc.typed()
    code, text = pc.typed("sdb1")
    known = {"0.jpg", "1.jpg"}                              # what Python's own reading gives before its error
    assert code == 1 and set(os.listdir(pc.on("sdb1", "tgos-files-1/kid/Pictures"))) == known | {f"{n}.jpg" for n in there} | {"new"} and pc.on("sdb1", "tgos-files-1/kid/Pictures/new/x").exists()
    assert "  kid/Pictures: the list of this folder is damaged, so files in it may be missing\n" in text


@pytest.mark.parametrize("bad, there", [((10, 20), 9), ((0, 3), 8), ((60, 64), 9)], ids=["the middle", "the start", "the end"])
def test_ext4_orders_the_names_by_a_checksum(pc, damaged_lists, bad, there):
    """Single steps never came out of the damaged block there. The places are numbers of 63 bits, and this list has a name at each 2 ** 57th."""
    usual(pc, *(f"home/kid/Pictures/{n}.jpg" for n in range(64)))
    damaged_lists.append("/Pictures")
    at = {}

    def getdents64(fd, buffer, size):
        n = -(-at.setdefault(fd, 0) >> 57)
        if n >= 64:
            return 0
        if bad[0] <= n < bad[1]:
            return -1
        name = f"{n}.jpg".encode() + b"\0"
        record = struct.pack("=QqHB", 1, min((n << 57) + 1, 2**63 - 1), 19 + len(name), 0) + name
        buffer[:len(record)], at[fd] = record, (n << 57) + 1
        return len(record)

    def lseek(fd, n, how):
        if n >= 2**63:
            raise OverflowError("Python int too large to convert to C long")
        at[fd] = n
    pc.program.ctypes = types.SimpleNamespace(CDLL=lambda name: types.SimpleNamespace(getdents64=getdents64), create_string_buffer=ctypes.create_string_buffer)
    pc.program.os.lseek, pc.program.os.close = lseek, lambda fd: (at.pop(fd, None), os.close(fd))
    pc.typed()
    assert pc.typed("sdb1")[0] == 1
    got = {int(x[:-4]) for x in os.listdir(pc.on("sdb1", "tgos-files-1/kid/Pictures"))} - {0, 1}                # what Python's own reading gives before its error
    assert len(got) >= 64 - 2 * (bad[1] - bad[0]) - 2 and not got & set(range(*bad)) - {0, 1}


def test_a_list_that_leads_back_to_an_earlier_place_ends(pc, damaged_lists):
    """What damaged blocks say about the next place can be anything, also the place before. Without the check it's read until the time is up."""
    usual(pc, "home/kid/Pictures/1", "home/kid/Pictures/2")
    damaged_lists.append("/Pictures")
    record, reads = struct.pack("=QqHB", 1, 1, 21, 0) + b"3\0", []

    def getdents64(fd, buffer, size):
        buffer[:21] = record
        reads.append(fd)
        assert len(reads) < 99
        return 21
    pc.program.ctypes = types.SimpleNamespace(CDLL=lambda name: types.SimpleNamespace(getdents64=getdents64), create_string_buffer=ctypes.create_string_buffer)
    assert pc.typed()[0] == 0 and pc.typed("sdb1")[0] == 1 and len(reads) == 4


def test_a_list_that_goes_on_forever_ends(pc, damaged_lists, monkeypatch):
    usual(pc, "home/kid/Pictures/1", "home/kid/Pictures/2")
    damaged_lists.append("/Pictures")
    tries = []
    pc.program.ctypes = types.SimpleNamespace(CDLL=lambda name: types.SimpleNamespace(getdents64=lambda *a: tries.append(a) or -1), create_string_buffer=ctypes.create_string_buffer)
    assert pc.typed()[0] == 0 and pc.typed("sdb1")[0] == 1 and len(tries) == 2 * (pc.program.STEPS + 27)          # when the files are added up, and in the copy


@pytest.mark.parametrize("kind, opens", [("btrfs", SOUND), ("btrfs", LAST), ("ext4", SOUND), ("ext3", SOUND), ("ext2", SOUND), ("xfs", SOUND)])
def test_the_kernel_is_told_that_a_disk_can_not_be_written_to_before_it_is_opened(pc, kind, opens):
    """`ro,noload` is not enough for ext4: it freed files that were deleted while a program had them open, although the journal still waited, and the disk didn't open anymore after that."""
    pc.disk("nvme0n1", pc.device("nvme0n1p3", kind, ["home/kid/diary"], opens=opens))
    pc.disk("sdb", pc.device("sdb1", "ext4", ["old/thing"]), outside=True)
    pc.typed()
    first = {}
    for n, x in enumerate(pc.log):
        first.setdefault(" ".join((x.split()[0], x.split()[-2] if x.startswith("mount") else x.split()[-1])), n)
    assert not pc.written and all(first[f"blockdev /dev/{x}"] < first[f"mount /dev/{x}"] for x in ("nvme0n1p3", "sdb1"))
    code, text = pc.typed("sdb1")
    at = pc.program.AT
    assert code == 0 and pc.read_only == {"/dev/nvme0n1p3"} and [x for x in pc.log if x.startswith(("mount", "umount", "blockdev"))] == [
        f"umount {at}/sdb1", "blockdev --setrw /dev/sdb1", f"mount -t ext4 -o rw,nosuid,nodev /dev/sdb1 {at}/copy", f"umount {at}/copy"]


def test_a_disk_that_can_not_be_protected_stays_closed_when_its_kind_would_write(pc):
    pc.disk("sda", pc.device("sda1", "btrfs", ["home/kid/diary"]), pc.device("sda2", "ext4", ["home/mum/diary"]))
    pc.protects = False
    text = pc.typed()[1]
    assert not pc.written and "  1  kid  " in text and "mum" not in text and "  sda2, 100 GB (Lab Disk, 100 GB): it can't be protected from changes, so it stays closed\n" in text


def test_an_encrypted_disk_can_not_be_written_to_before_its_header_is_read(pc):
    pc.disk("sda", pc.device("sda1", "crypto_LUKS"))
    pc.passphrases["/dev/sda1"] = "ext4", ["home/kid/diary"]
    pc.typed()
    did = [x for x in pc.log if x.startswith(("blockdev", "cryptsetup", "mount"))]
    assert did[:2] == ["blockdev --setro /dev/sda1", "cryptsetup open --readonly --tries 3 /dev/sda1 tgos-files-sda1"] and did[2] == "blockdev --setro /dev/mapper/tgos-files-sda1" and not pc.written


def test_a_folder_of_the_home_folder_can_be_copied_when_the_whole_does_not_fit(pc):
    """The only answer was "Use a larger drive", for a home folder with games of a shop other than Steam."""
    usual(pc, *(f"home/kid/Small {n}/x" for n in range(12)), "home/kid/Texts/a", "home/kid/Texts/new/b", "home/kid/.cache/c", "home/kid/Vidéos/d")
    for name, n in {"Games/Heroic/data": 9000, "Pictures/1.jpg": 2000, "My Music/song": 1000, "Vidéos/film": 1500, ".cache/web": 3000, "Texts/new/b": 700}.items():
        pc.put("/dev/nvme0n1p3", f"home/kid/{name}", "x" * n * 1000)
    pc.typed()
    pc.room = 5 * 10**6
    code, text = pc.typed("sdb1")
    assert code == 1 and "sdb1 (Lab Stick, 100 GB) is too small. It has 5 MB free, and this needs 17 MB:\n  1  kid: 17 MB\nThe largest parts:\n     9 MB  1/Games\n     3 MB  1/.cache\n     2 MB  1/Pictures\n     2 MB  '1/Vid?os'  (Vidéos)\n     1 MB  '1/My Music'\n   702 KB  1/Texts\n" in text
    assert text.count("'1/Small ") == 4 and "     8 KB  8 more\nNothing was copied. Use a larger drive, or copy what fits, for example:\n  tgos-files sdb1 1/Pictures '1/Vid?os' '1/My Music'\n" in text and not (pc.on("sdb1") / "tgos-files-1").exists()
    assert pc.typed(*offered(text)[0][1:])[0] == 0 and sorted(os.listdir(pc.on("sdb1", "tgos-files-1/kid"))) == ["My Music", "Pictures", "Vidéos"]
    assert pc.typed("sdb1", "1/Texts/new/", "1/.cache")[0] == 0 and sorted(str(x.relative_to(pc.on("sdb1", "tgos-files-2/kid"))) for x in pc.on("sdb1", "tgos-files-2/kid").rglob("*") if x.is_file()) == [".cache/c", ".cache/web", "Texts/new/b"]
    (Path(pc.program.AT) / "nvme0n1p3/home/mum").mkdir()
    pc.typed()
    pc.room = 10**6
    line = offered(pc.typed("sdb1")[1])[0]                                                               # who fits as a whole, and the largest parts of the other
    assert line[:4] == ["tgos-files", "sdb1", "2", "1/Texts"] and pc.typed(*line[1:])[0] == 0
    text = pc.typed("sdb1", "1/Texts", "1/Pictures")[1]                                                  # one level deeper, and what fits of it
    assert "The largest parts:\n     2 MB  1/Pictures/1.jpg\n   701 KB  1/Texts/new\n     1 KB  1/Texts/a\n" in text and "  tgos-files sdb1 1/Texts/new 1/Texts/a\n" in text and pc.typed(*offered(text)[0][1:])[0] == 0
    for wrong in "1/Musik", "1/Texts/../Pictures", "1//", "1/Texts/new/b/c":
        code, text = pc.typed("sdb1", "1/Texts", wrong)
        assert code == 1 and f"There is no {wrong.rstrip('/')}. Nothing was copied." in text or wrong == "1//"


def test_a_part_of_the_home_folder_that_is_a_link_or_a_folder_of_games(pc):
    usual(pc, "home/kid/.local/share/Steam/steamapps/common/Game/data", "home/kid/diary")
    (pc.there("/dev/nvme0n1p3") / "home/kid/Pictures").symlink_to("/var/mnt/data/Pictures")
    pc.typed()
    code, text = pc.typed("sdb1", "1/Pictures")
    assert code == 0 and "  kid/Pictures leads to /var/mnt/data/Pictures\n" in text
    assert pc.typed("sdb1", "1/.local/share/Steam/steamapps/common/Game")[0] == 0 and pc.on("sdb1", "tgos-files-2/kid/.local/share/Steam/steamapps/common/Game/data").exists()


def test_a_file_with_holes_counts_with_the_room_that_its_copy_takes(pc):
    usual(pc)
    with open(pc.there("/dev/nvme0n1p3") / "home/kid/windows.img", "wb") as f:
        f.truncate(10**10)
    pc.typed()
    pc.room = 10**9
    assert "It has 1.0 GB free, and this needs 10 GB:\n  1  kid: 10 GB\nThe largest parts:\n    10 GB  1/windows.img\n     1 KB  1/diary\n" in (text := pc.typed("sdb1")[1]) and offered(text) == [["tgos-files", "sdb1", "1/diary"]]


def test_a_folder_with_more_files_than_fat_can_keep_costs_only_the_rest_of_that_folder(pc):
    """FAT says "no space" then, too. Everything after a browser's cache was missing, on a drive that was nearly empty."""
    usual(pc, "home/kid/.cache/1", "home/kid/.cache/2", "home/kid/Pictures/one.jpg", "home/kid/Texts/t")
    pc.typed()
    pc.fails = {".cache/2": errno.ENOSPC}
    code, text = pc.typed("sdb1")
    assert code == 1 and "NOT in the copy, or not completely: 1\n  kid/.cache/2: too many files in one folder for this drive\n" in text and "Files in the folder tgos-files-1 on the drive: 3 " in text
    pc.names_left = 0                                                                                    # and a Linux drive that is full with files, however small
    assert "NOT complete, because the drive takes no more files" in pc.typed("sdb1")[1]


@pytest.mark.parametrize("kind, files, why", [
    ("BitLocker", [], "is locked with BitLocker"), ("apfs", [], "has no file system that this program can write to, and it never formats a drive"), (None, [], "has no file system that this program can write to, and it never formats a drive"),
    ("udf", [], "has no file system that this program can write to, and it never formats a drive"), ("iso9660", [], "is the TGOS stick itself, or another one that starts a PC"),
    ("crypto_LUKS", [], "is encrypted or in a volume group, and this program only reads such drives"),
    ("ext4", ["home/kid/diary", "usr/x", "etc/x"], "is on a disk that holds your files, or may hold some. A copy there would be lost together with them"),
    ("btrfs", ["home/kid/diary", "root/ostree/x"], "is on a disk that holds your files, or may hold some. A copy there would be lost together with them")])
def test_a_drive_that_was_plugged_in_and_can_not_take_the_copy_is_named_with_the_reason(pc, kind, files, why):
    """The program only asked for a drive, again and again, as if none was there."""
    pc.disk("nvme0n1", pc.device("nvme0n1p1", "ntfs"), pc.device("nvme0n1p3", "btrfs", ["home/kid/diary"]))
    pc.disk("sdb", pc.device("sdb1", "vfat", size=10**8), pc.device("sdb2", kind, files), model="WD Elements", outside=True)
    text = pc.typed()[1]
    assert text.endswith(f"\nThese drives can't take the copy:\n  sdb2 (WD Elements, 100 GB) {why}.\nTo copy them, plug in a USB stick or a USB disk, wait a few seconds, and type\ntgos-files again.\n")
    assert pc.typed("sdb2") == (1, f"sdb2 (WD Elements, 100 GB) {why}. Plug in another drive. One as it comes from a shop is ready to use.\n")
    pc.disk("sdc", pc.device("sdc1", "vfat"), pc.device("sdc2", "udf"), model="Good Stick", outside=True)                         # a drive with one good part isn't named for its other parts
    assert "  sdb2 (WD Elements, 100 GB) " in (text := pc.typed()[1]) and "sdc2" not in text and "Good Stick, 100 GB:\n  tgos-files sdc1\n" in text


def test_a_disk_inside_the_pc_takes_the_copy_only_when_it_is_said(pc):
    """`tgos-files sda3` instead of sdb1 wrote into Windows' partition."""
    usual(pc)
    pc.disk("sda", pc.device("sda3", "ntfs"), model="Windows Disk")
    assert "sda3" not in pc.typed()[1]
    may = "It can be Windows' own. If Windows only sleeps, start it and shut it down with the Shift key held down first. "
    assert pc.typed("sda3") == (1, f"sda3 (Windows Disk, 100 GB) is a disk inside this PC. {may}To copy to it anyway, type:\n  tgos-files sda3 --inside\n")
    code, text = pc.typed("sda3", "1/diary", "all")
    assert code == 1 and text == f"sda3 (Windows Disk, 100 GB) is a disk inside this PC. {may}To copy to it anyway, type:\n  tgos-files sda3 1/diary all --inside\n" and not any(x.startswith(("mount", "blockdev")) for x in pc.log)
    pc.room = 1
    assert "Use a larger drive." in pc.typed("sda3", "--inside")[1]
    pc.room = 10**12
    code, text = pc.typed(*offered(text)[0][1:])
    assert code == 0 and pc.on("sda3", "tgos-files-1/kid/diary").exists() and "You can unplug" not in text and text.endswith("\n`exit` restarts the PC.\n")
    code, text = pc.typed("nvme0n1p3", "--inside")
    assert code == 1 and "is on a disk that holds your files" in text


def test_a_drive_that_holds_the_only_home_folder_takes_the_files_of_the_pc(pc):
    """The home folders are the usual choice, and here the drive holds the only one itself. So nothing would be copied, although the PC's disk has photos."""
    pc.disk("sda", pc.device("sda1", "ext4", ["Photos/a.jpg"]))
    pc.disk("sdb", pc.device("sdb1", "ext4", ["home/kid/diary"]), outside=True)
    pc.typed()
    code, text = pc.typed("sdb1")
    assert code == 0 and "holds them itself" in text and os.listdir(pc.on("sdb1", "tgos-files-1")) == ["Photos"], text


def test_a_disk_without_a_home_folder_that_has_files_is_named(pc):
    """A disk with films, or folders made with sudo, was passed over without a word."""
    usual(pc)
    pc.disk("sda", pc.device("sda1", "ext4", ["wedding.mkv", "Photos/a.jpg", "Our house/plan", "Zoo/z", "lost+found/", ".Trash-0/x", "tgos-files-1/kid/diary", "config-backup/x"]), pc.device("sda2", "ext4", ["SteamLibrary/x", "notes.txt"]), model="Data Disk")
    pc.disk("nvme1n1", pc.device("nvme1n1p2", "ext4", ["vmlinuz-6.1", "initramfs-6.1.img", "config-6.1", "loader/x", "loader.0/x", "grub2/x", "efi/x", "ostree/x", "boot/", "bootupd-state.json", ".vmlinuz.hmac"]),
            pc.device("nvme1n1p3", "btrfs", ["root/usr/x", "home/", "var/x", "@log/x", "snapshots/x"]), pc.device("nvme1n1p4", "ext4", ["bin/x", "usr/x", "etc/x", "lib64/x", "vmlinuz", "initrd.img.old", "swapfile", "opt/x"]))
    pc.owners |= {x: 0 for x in ("Photos", "config-backup", "Our house", "Zoo", "tgos-files-1", *"loader loader.0 grub2 efi ostree boot @log snapshots bin usr lib64 opt".split())}
    text = pc.typed()[1]
    assert "Other folders and files, for example games:\n  2  Our house, Photos, Zoo and 2 more  (Data Disk, 100 GB: sda1)\n  3  SteamLibrary  (Data Disk, 100 GB: sda2)\n  4  notes.txt  (Data Disk, 100 GB: sda2)\nYour files are here:\n  1  kid" in text and "nvme1n1" not in text
    assert pc.typed("sdb1", "2")[0] == 0 and sorted(os.listdir(pc.on("sdb1", "tgos-files-1/sda1"))) == ["Our house", "Photos", "Zoo", "config-backup", "wedding.mkv"]
    assert pc.typed("sdb1", "2/Our house")[0] == 0 and os.listdir(pc.on("sdb1", "tgos-files-2/sda1")) == ["Our house"]
    assert pc.typed("sdb1", "all")[0] == 0 and sorted(os.listdir(pc.on("sdb1", "tgos-files-3"))) == ["SteamLibrary", "kid", "sda1", "sda2"] and os.listdir(pc.on("sdb1", "tgos-files-3/sda2")) == ["notes.txt"]


def test_the_way_to_the_installers_first_choice_is_named_when_only_other_folders_were_found(pc):
    pc.disk("sda", pc.device("sda1", "ext4", ["wedding.mkv"]))
    code, text = pc.typed()
    assert code == 0 and "  1  wedding.mkv  (Lab Disk, 100 GB: sda1)\nNo home folder was found. If the PC went off suddenly, type `exit`" in text


def test_an_encrypted_home_folder_is_named_as_one_that_stays_closed(pc):
    """The one of Ubuntu and Mint was listed, 0 files were copied, and the program said that the drive can be unplugged."""
    pc.disk("sda", pc.device("sda1", "ext4", ["home/.ecryptfs/kid/.Private/ECRYPTFS_FNEK_ENCRYPTED.FW", "home/kid/", "home/mum/diary", "home/dad.home", "home/new.homedir/x8Gf", "home/old.homedir/.identity", "home/note"]))
    (pc.there("/dev/sda1") / "home/kid/.Private").symlink_to("/home/.ecryptfs/kid/.Private")
    pc.disk("sdc", pc.device("sdc1", "ext4", ["kid/README.txt", "kid/.cache/motd.legal-displayed"]))      # a home partition
    (pc.there("/dev/sdc1") / "kid/.Private").symlink_to("/home/.ecryptfs/kid/.Private")
    text = pc.typed()[1]
    assert re.findall(r"^  \d  (\S+)", text, re.M) == ["home/note", "mum", "old.homedir"]
    assert re.findall(r"^  (\S+), 100 GB \(Lab Disk, 100 GB\): the home folder (\S+) is encrypted, and this program can't open it$", text, re.M) == [("sda1", "dad.home"), ("sda1", "kid"), ("sda1", "new.homedir"), ("sdc1", "kid")]


def test_a_home_folder_that_was_encrypted_once_can_be_copied(pc):
    """Somebody's files from Mint, copied out of the open folder with its two links, were called encrypted and left out."""
    usual(pc, "home/kid/diary", "home/mum/diary", "home/.ecryptfs/mum/.ecryptfs/x")
    for link in ".Private", ".ecryptfs":
        (pc.there("/dev/nvme0n1p3") / "home/kid" / link).symlink_to(f"/home/.ecryptfs/kid/{link}")
    code, text = pc.typed()
    assert code == 0 and re.findall(r"^  \d  (\S+)", text, re.M) == ["kid", "mum"] and "encrypted" not in text


def test_an_encrypted_drive_that_was_unlocked_is_no_drive_for_the_copy(pc):
    """It was offered, and the line was refused because "sdb1 has no file system"."""
    pc.disk("nvme0n1", pc.device("nvme0n1p3", "btrfs", ["home/kid/diary"]))
    pc.disk("sdb", pc.device("sdb1", "crypto_LUKS"), model="Backup Disk", outside=True)
    pc.passphrases["/dev/sdb1"] = "ext4", ["lost+found/"]
    text = pc.typed()[1]
    assert not offered(text) and "  sdb1 (Backup Disk, 100 GB) is encrypted or in a volume group, and this program only reads such drives.\n" in text and text.count("sdb1 (") == 2
    for name in "sdb1", "mapper/tgos-files-sdb1":
        assert "is encrypted or in a volume group" in pc.typed(name)[1]


def test_a_place_that_shows_only_the_systems_version_is_not_taken_for_the_disk(pc):
    """After choice 1 the installer has an ext4 or xfs disk open twice, and lsblk names the last one first. The home folders are not in it."""
    pc.disk("sda", pc.device("sda3", "ext4", ["ostree/deploy/default/var/home/kid/diary"]))
    (version := pc.dir / "sysroot/var/home").mkdir(parents=True)
    pc.mounts[str(pc.dir / "sysroot")], pc.roots[str(pc.dir / "sysroot")] = "/dev/sda3", "/ostree/deploy/default/deploy/abc.0"
    pc.installer_opens("/dev/sda3")
    code, text = pc.typed()
    assert code == 0 and "  1  kid  (Lab Disk, 100 GB: sda3/ostree/.../home)\n" in text and f"mount --bind -o ro {pc.dir}/sysimage {pc.program.AT}/sda3" in pc.log and version.exists()


def test_a_disk_of_which_only_a_part_is_open_is_not_called_damaged(pc):
    pc.disk("sda", pc.device("sda3", "ext4", ["ostree/deploy/default/var/home/kid/diary"], opens=None))                          # Linux refuses it then: "already mounted"
    pc.mounts["/mnt/sysroot"], pc.roots["/mnt/sysroot"] = "/dev/sda3", "/ostree/deploy/default/deploy/abc.0"
    text = pc.typed()[1]
    assert "mount -t ext4 -o ro,noload /dev/sda3" in " ".join(pc.log) and "  sda3, 100 GB (Lab Disk, 100 GB): in use by something else\n" in text


def test_a_sound_ext2_opens(pc):
    pc.disk("sda", pc.device("sda1", "ext2", ["home/kid/diary"]))
    assert "  1  kid  (Lab Disk, 100 GB: sda1/home)\n" in pc.typed()[1]


@pytest.mark.parametrize("kind", ["ntfs", "vfat", "exfat", "ext4"])
def test_names_that_windows_can_not_open_change_before_they_are_tried(pc, kind):
    """NTFS takes them all from Linux. Of `a:b` it makes a hidden part of the file a and says that the name is taken, so the program tried a:b-2, a:b-3 and so on without an end."""
    usual(pc, "home/kid/Who?.mp3", "home/kid/What is this?/one", "home/kid/setup.exe", "home/kid/setup.exe:Zone.Identifier", "home/kid/dot.", "home/kid/Con.txt", "home/kid/contract")
    pc.whole[1]["children"][0]["fstype"], tries, new = kind, [], pc.new

    def ntfs(path, *how):
        if ":" in os.path.basename(path) and "/copy/" in str(path) and kind == "ntfs":
            tries.append(path)
            assert len(tries) < 5000, "it goes on and on"
            raise FileExistsError(errno.EEXIST, "File exists", path)
        return new(path, *how)
    pc.new = ntfs
    pc.typed()
    code, text = pc.typed("sdb1")
    names = sorted(os.listdir(pc.on("sdb1", "tgos-files-1/kid")))
    if kind == "ext4":
        assert code == 0 and names == ["Con.txt", "What is this?", "Who?.mp3", "contract", "dot.", "setup.exe", "setup.exe:Zone.Identifier"] and "Names changed" not in text
    else:
        assert code == 0 and not tries and names == ["What is this_", "Who_.mp3", "_Con.txt", "contract", "dot_", "setup.exe", "setup.exe_Zone.Identifier"] and "had them already: 5\n" in text


def test_a_drive_that_calls_every_name_taken_ends_the_search(pc):
    usual(pc, "home/kid/one", "home/kid/two")
    pc.typed()
    tries, new = [], pc.new

    def taken(path, *how):
        if "/one" in str(path) and "/copy/" in str(path):
            tries.append(path)
            assert len(tries) < 5000, "it goes on and on"
            raise FileExistsError(errno.EEXIST, "File exists", path)
        return new(path, *how)
    pc.new = taken
    code, text = pc.typed("sdb1")
    assert code == 1 and "  kid/one: this drive has no free name for it\n" in text and pc.on("sdb1", "tgos-files-1/kid/two").exists()


def test_a_drive_with_a_folder_of_its_own(pc):
    """The shown line with `all`, and the one with 1 and 2, named the drive's own folder too, and both were refused."""
    pc.disk("sdb", pc.device("sdb1", "ext4", ["Backup/x"]), outside=True, model="Linux USB")
    pc.disk("sdc", pc.device("sdc1", "ext4", ["Films/x", "Games/x"]))
    pc.disk("sdd", pc.device("sdd1", "btrfs", ["home/kid/diary"]))
    text = pc.typed()[1]
    assert ["tgos-files", "sdb1", "1", "3"] in offered(text) and "  2  Backup  " in text
    code, text = pc.typed("sdb1", "all")
    assert code == 0 and "Left out, because sdb1 holds them itself:\n  2  Backup\n" in text and sorted(os.listdir(pc.on("sdb1", "tgos-files-1"))) == ["Films", "Games", "kid"]


def test_a_drive_that_holds_everything_that_was_found_is_not_offered(pc):
    pc.disk("sdb", pc.device("sdb1", "ext4", ["Backup/x"]), outside=True, model="Linux USB")
    text = pc.typed()[1]
    assert not offered(text) and "  sdb1 (Linux USB, 100 GB) holds these folders itself.\n" in text


def test_links_that_lead_out_of_the_copy_are_named(pc):
    """Pictures was a link to a second disk. The program said that all is copied."""
    usual(pc, "home/kid/Texts/t", "home/kid/.wine/drive_c/x")
    home = pc.there("/dev/nvme0n1p3") / "home/kid"
    for name, to in {"Pictures": "/var/mnt/data/kid/Pictures", "Videos": "../mum/Videos", "Desk": "Texts", "Mail": "/var/home/kid/Texts", ".wine/z:": "/", ".wine/c:": "drive_c", ".wine/py": "/usr/bin/python3", "Stick": "/run/media/kid/USB", "Zoo": "/data/Zoo"}.items():
        (home / name).symlink_to(to)
    pc.typed()
    for pc.fat in True, False:
        code, text = pc.typed("sdb1")
        named = text.split("Links to other places. What lies there isn't in this copy, unless you chose it too:\n")[1].split("The file tgos-files.txt in that folder names all of them.\n")[0].splitlines()
        assert code == 0 and len(named) == 4 and named[3] == "  and 1 more"
    listed = pc.on("sdb1", "tgos-files-2/tgos-files.txt").read_text().splitlines()[1:-1]
    assert sorted(listed) == ["kid/Pictures leads to /var/mnt/data/kid/Pictures", "kid/Stick leads to /run/media/kid/USB", "kid/Videos leads to ../mum/Videos", "kid/Zoo leads to /data/Zoo"]


def test_a_link_to_a_part_that_was_not_chosen_is_named(pc):
    """Without a word the copy of Pictures had a link to Videos, and not the videos."""
    usual(pc, "home/kid/Videos/film", "home/kid/Pictures/a", "home/kid/Pictures/b/c")
    for name, to in {"film": "../Videos/film", "far": "/home/kid/Videos", "b/up": "../a", "near": "/var/home/kid/Pictures/b"}.items():
        (pc.there("/dev/nvme0n1p3") / "home/kid/Pictures" / name).symlink_to(to)
    pc.typed()
    text = pc.typed("sdb1", "1/Pictures")[1]
    assert sorted(re.findall(r"^  (kid/.+) leads to (.+)$", text, re.M)) == [("kid/Pictures/far", "/home/kid/Videos"), ("kid/Pictures/film", "../Videos/film")]
    assert " leads to " not in pc.typed("sdb1", "1")[1] and " leads to " not in pc.typed("sdb1", "1/Pictures", "1/Videos")[1]


def test_a_disk_whose_only_folder_has_a_name_that_systems_use_too(pc):
    pc.disk("sda", pc.device("sda1", "ext4", ["media/Films/wedding.mkv", "lost+found/", "srv/"]), pc.device("sda2", "btrfs", ["@data/Photos/a", "@home/", "@/usr/x", "@var_log/x", "@.snapshots/x", "opt/x"]),
            pc.device("sda3", "ext4", ["home/", "bin.usr-is-merged/", "lib.usr-is-merged/", "usr/x", "media/x", "nix/x"]), pc.device("sda4", "ext4", ["amd-ucode.img", "intel-ucode.img", "vmlinuz-linux", "loader/x"]))
    pc.owners |= {x: 0 for x in "media srv @data @home @ @var_log @.snapshots opt bin.usr-is-merged lib.usr-is-merged usr nix loader".split()}
    assert re.findall(r"^  \d  (.+)  \(Lab Disk, 100 GB: (\w+)\)$", pc.typed()[1], re.M) == [("media", "sda1"), ("@data", "sda2")]


def test_a_drive_without_a_partition_for_the_copy_is_named(pc):
    """A disk that Windows had only initialized: the program asked for a drive each time, as if none was there."""
    usual(pc)
    pc.disk("sdc", pc.device("sdc1", None, size=16 << 20), model="WD Elements", outside=True)
    pc.disk("sdd", pc.device("sdd1", "vfat", size=250 << 20), model="Old Stick", outside=True)
    pc.disk("sde", model="Card Reader", outside=True)["size"] = 0
    pc.disk("sdf", pc.device("sdf1", None, size=16 << 20), model="Inside")
    text = pc.typed()[1]
    named = "  sdc (WD Elements, 100 GB) has no partition that is large enough, and this program never formats a drive.\n  sdd (Old Stick, 100 GB) has no partition that is large enough, and this program never formats a drive.\n"
    assert f"These drives can't take the copy:\n{named}" in text and "Card Reader" not in text and "Inside" not in text and "  tgos-files sdb1 " in text


def test_what_matters_most_is_on_a_screen_of_25_lines(pc):
    """With ten folders on a second disk, the home folders and the warning had left the screen, and the text screen can't go back."""
    names = ["SteamLibrary", "Heroic", "Lutris", "GOG Games", "Videos", "Music", "Backup of the old PC", "Emulation", "Bottles", "Mods"]
    pc.disk("nvme0n1", pc.device("nvme0n1p2", "ext4", ["loader/"]), pc.device("nvme0n1p3", "btrfs", ["home/kid/x", "home/mum/x"], opens=LAST), pc.device("nvme0n1p4", None), model="Samsung SSD 990 PRO 2TB")
    pc.disk("sda", pc.device("sda1", "ext4", [f"{n}/x" for n in names]), model="Samsung SSD 870 EVO 1TB")
    pc.disk("sdb", pc.device("sdb1", "exfat"), outside=True, model="SanDisk Ultra USB 3.0")
    pc.disk("sdc", pc.device("sdc1", "BitLocker"), outside=True, model="WD Elements")
    text = pc.typed()[1]
    screen = "\n".join([line[i:i + 80] for line in text.splitlines() for i in range(0, max(len(line), 1), 80)][-24:])                  # one line is left for what is typed
    assert all(x in screen for x in ("Your files are here:\n  1  kid  (", "\n  2  mum  (", "It is badly damaged", "is locked with BitLocker")) and screen.endswith("SanDisk Ultra USB 3.0, 100 GB:\n  tgos-files sdb1")


DRIVES = {"FAT": ("vfat", []), "exFAT": ("exfat", []), "NTFS": ("ntfs", ["System Volume Information/x"]), "ext4": ("ext4", ["lost+found/"]), "xfs": ("xfs", []), "btrfs": ("btrfs", []), "files at the top": ("ext4", ["film.mkv"]),
          "a person's folder": ("ext4", ["Backup/x"]), "an older copy": ("ext4", ["tgos-files-1/kid/diary"]), "a backup of home": ("ext4", ["home/kid/diary"]), "locked": ("crypto_LUKS", []), "BitLocker": ("BitLocker", []), "new": (None, [])}


@pytest.mark.parametrize("also_ones_own", [False, True], ids=["alone", "beside a disk with games"])
@pytest.mark.parametrize("home", [True, False], ids=["a home folder", "only other folders"])
@pytest.mark.parametrize("drive", [*DRIVES, "unlocked", "in a volume group", "too small", "without partitions", "two drives", "opened by hand"])
def test_every_line_that_is_shown_works_when_it_is_typed(pc, drive, home, also_ones_own):
    pc.disk("nvme0n1", pc.device("nvme0n1p3", "btrfs", ["home/kid/My Music/a", "home/kid/Texts/b", "home/kid/c"] if home else ["Films/My Music/a", "Films/c"]))
    if also_ones_own:
        pc.disk("sda", pc.device("sda1", "ext4", ["SteamLibrary/x", "GOG Games/x", "note.txt"]))
    kind, files = DRIVES.get(drive, ("vfat", []))
    if drive == "without partitions":
        pc.disk("sdb", fstype="vfat", outside=True)
    elif drive == "in a volume group":
        pc.disk("sdb", pc.device("sdb1", "LVM2_member", children=[pc.device("mapper/usb-one", "ext4", [], kind="lvm")]), outside=True)
    elif drive == "unlocked":
        pc.disk("sdb", pc.device("sdb1", "crypto_LUKS"), outside=True)
        pc.passphrases["/dev/sdb1"] = "ext4", []
    else:
        pc.disk("sdb", pc.device("sdb1", kind, files), outside=True)
    if drive == "two drives":
        pc.disk("sdc", pc.device("sdc1", "ext4", ["Backup/x"]), outside=True)
    if drive == "opened by hand":
        (pc.dir / "My Stick").mkdir()
        pc.mounts[str(pc.dir / "My Stick")] = "/dev/sdb1"
    text = pc.typed()[1]
    good = drive not in ("locked", "BitLocker", "new", "unlocked", "in a volume group")
    lines = offered(text)
    assert bool(lines) == good and ("These drives can't take the copy:\n  sdb1 " in text or "These drives can't take the copy:\n  usb-one " in text) != good
    if drive == "too small":
        whole = lines.pop(0) if home else lines.pop()
        room, pc.room = pc.room, 3 * 512
        lines += offered(pc.typed(*whole[1:])[1])
        assert lines and pc.typed(*lines[-1][1:])[0] == 0, lines[-1]
        pc.room = room
    if drive == "opened by hand":
        text = pc.typed(*lines[-1][1:])[1]
        umount = shlex.split(re.search("^  (umount .*)$", text, re.M)[1])
        assert umount == ["umount", str(pc.dir / "My Stick")]
        pc.run(*umount)
    for line in lines:
        code, text = pc.typed(*line[1:])
        assert code == 0 and "You can unplug" in text, (line, text)
    assert not pc.written


def test_volume_groups_open_for_reading_only(pc):
    """`vgchange -ay --readonly` opens nothing: LVM switches its own work with the kernel off then."""
    usual(pc)
    pc.typed()
    assert not any(x.startswith("vgchange") for x in pc.log)
    pc.groups = ["fedora", "data"]
    pc.typed()
    assert [x for x in pc.log if x.startswith("vgchange")] == ['vgchange -ay --config activation{read_only_volume_list=["fedora","data"]}'] * 2


def test_the_copies_keep_their_dates_rights_and_owners(pc):
    """All files had today's date. And a private folder that belongs to root is closed for its owner later."""
    usual(pc, "home/kid/photos/one", "home/kid/run-me")
    pc.owners = {"kid": 1001, "one": 1001, "run-me": 1002, "photos": 1001}
    home = pc.there("/dev/nvme0n1p3") / "home/kid"
    (home / "run-me").chmod(0o750)
    for x in "photos/one", "photos", "run-me", "":
        os.utime(home / x, (10**9, 10**9))
    pc.typed()
    assert pc.typed("sdb1")[0] == 0
    copy = pc.on("sdb1", "tgos-files-1/kid")
    assert [os.stat(copy / x).st_mtime for x in ("photos/one", "photos", "run-me", "")] == [10**9] * 4 and os.stat(copy / "run-me").st_mode & 0o777 == 0o750
    assert pc.owned == pc.owners


def test_what_fat_can_not_keep(pc):
    """cp loses one of two names that differ in capitals only, without a word, and each name with a colon."""
    usual(pc, "home/kid/Save", "home/kid/save", "home/kid/Dir/a", "home/kid/dir/b", "home/kid/at 12:30.png", "home/kid/large.iso")
    (pc.there("/dev/nvme0n1p3") / "home/kid/link").symlink_to("save")
    for name in ("Save", "save"):
        (pc.there("/dev/nvme0n1p3") / "home/kid" / name).write_text(name)
    pc.fat, pc.fails = True, {"large.iso": errno.EFBIG}
    pc.typed()
    code, text = pc.typed("sdb1")
    kept = sorted(str(x.relative_to(pc.on("sdb1", "tgos-files-1/kid"))).lower() for x in pc.on("sdb1", "tgos-files-1/kid").rglob("*") if x.is_file())
    assert code == 1 and len(kept) == 5 and {"at 12_30.png", "save", "save-2"} < set(kept)
    assert {x.read_text() for x in pc.on("sdb1", "tgos-files-1/kid").iterdir() if x.name.lower().startswith("save")} == {"Save", "save"}
    assert "Links left out, because this drive can't keep them: 1." in text and "Names changed a little, because this drive can't keep them or had them already: 3" in text
    assert "NOT in the copy, or not completely: 1\n  kid/large.iso: too large for this drive (FAT32 takes files up to 4 GB)\n" in text
    assert "at 12_30.png   (was: at 12:30.png)" in pc.on("sdb1", "tgos-files-1/tgos-files.txt").read_text()


def test_files_that_can_not_be_read_are_named_and_the_others_copied(pc):
    usual(pc, *(f"home/kid/broken{n}" for n in range(5)), "home/kid/zebra", "home/kid/\x1b[31mbroken", "home/kid/rotten", "home/kid/rotten-too/x")
    pc.typed()
    code, text = pc.typed("sdb1")
    assert code == 1 and "Files in the folder tgos-files-1 on the drive: 1 (" in text and "NOT in the copy, or not completely: 8\n" in text and text.count("can't be read, or not to its end") == 5 and "\x1b" not in text
    assert sorted(os.listdir(pc.on("sdb1", "tgos-files-1/kid"))) == ["zebra"]                             # and no empty file that looks like one
    assert pc.on("sdb1", "tgos-files-1/tgos-files.txt").read_text().count("can't be read") == 8 and "\x1b" not in pc.on("sdb1", "tgos-files-1/tgos-files.txt").read_text() and pc.on("sdb1", "tgos-files-1/kid/zebra").exists()
    assert "You can unplug sdb1 now." in text


SPOT, MB = 4096, 1 << 20


@pytest.mark.parametrize("name", ["broken", "large and broken"])
@pytest.mark.parametrize("bad, gaps, length, says", [
    ([700], [(700, 701)], 1024, "4 KB of 4 MB can't be read. That part is empty in the copy"),
    ([0, 300, 301, 302, 1000], [(0, 1), (300, 303), (1000, 1001)], 1024, "20 KB of 4 MB can't be read. That part is empty in the copy"),
    (range(500, 510), [(500, 515)], 1024, "61 KB of 4 MB can't be read. That part is empty in the copy"),          # the step doubles, so a little of what is good goes too
    (range(1000, 2000), [(1000, 1024)], 1024, "98 KB of 4 MB can't be read. That part is empty in the copy"),
    (range(100, 1024, 2), [(x, x + 1) for x in range(100, 298, 2)], 298, "The copy ends early")])
def test_what_stands_behind_a_bad_spot_in_a_file_is_copied(pc, name, bad, gaps, length, says):
    """Of a film of 80 MB with one bad spot the first 2 MB were in the copy."""
    usual(pc)
    film = b"".join(n.to_bytes(4, "big") * (SPOT // 4) for n in range(1, 1025))
    (pc.there("/dev/nvme0n1p3") / f"home/kid/{name}").write_bytes(film)
    pc.typed()
    pc.bad = bad
    code, text = pc.typed("sdb1")
    copy = pc.on("sdb1", f"tgos-files-1/kid/{name}").read_bytes()
    wanted = bytearray(film[:length * SPOT])
    for a, b in gaps:
        wanted[a * SPOT:b * SPOT] = bytes((b - a) * SPOT)
    assert code == 1 and len(copy) == len(wanted) and copy == wanted and f"NOT in the copy, or not completely: 1\n  kid/{name}: " in text and says in text and "drive: 2 (" in text
    assert pc.reads < 1000


def test_an_iso_beside_a_system_does_not_hide_the_disk(pc):
    """Any ISO on it made the PC's own disk count as the installer's stick, and the answer was "No home folder was found"."""
    pc.disk("nvme0n1", pc.device("nvme0n1p1", "iso9660"), pc.device("nvme0n1p3", "btrfs", ["home/kid/diary"]))
    pc.disk("sdc", pc.device("sdc1", "iso9660"), pc.device("sdc3", "ext4", ["home/me/x"]), outside=True)
    pc.mounts["/run/install/repo"] = "/dev/sdc1"
    code, text = pc.typed()
    assert code == 0 and re.findall(r"^  \d  (\S+)", text, re.M) == ["kid"]


def test_the_end_of_the_copy_names_what_was_not_chosen(pc):
    """The list stood on a screen that can't go back, and the copy ended with "You can unplug"."""
    usual(pc, "home/kid/diary", *(f"home/kid/.local/share/Steam/steamapps/{x}" for x in ("common/Game/save", "compatdata/1/s")))
    pc.disk("sda", pc.device("sda1", "ext4", ["Photos/1.jpg", "SteamLibrary/steamapps/common/x/y", "wedding.mkv"]))
    pc.typed()
    code, text = pc.typed("sdb1")
    assert code == 0 and "Steam's games are not in this copy. To copy them too:\n  tgos-files sdb1 1/.local/share/Steam/steamapps\n" in text
    assert "Not copied, because you didn't choose them:\n  2  Photos\n  3  SteamLibrary\n  4  wedding.mkv\nTo copy them too:\n  tgos-files sdb1 2 3 4\n" in text
    games, others = offered(text)
    assert pc.typed(*games[1:])[0] == 0 and pc.on("sdb1", "tgos-files-2/kid/.local/share/Steam/steamapps/common/Game/save").exists() and not pc.on("sdb1", "tgos-files-2/kid/diary").exists()
    code, text = pc.typed(*others[1:])
    assert code == 0 and pc.on("sdb1", "tgos-files-3/SteamLibrary/steamapps/common/x/y").exists() and "Not copied" not in text and "Steam's games" not in text
    text = pc.typed("sdb1", "all")[1]
    assert "Not copied" not in text and "Steam's games" not in text


@pytest.mark.parametrize("system", ["", "root/", "@/", "root/ostree/deploy/default/"])
def test_virtual_pcs_and_folders_in_var_are_listed(pc, system):
    """The disk of a virtual Windows and a folder that somebody made in /var stayed behind without a word."""
    usual(pc, "home/kid/diary", f"{system}var/lib/libvirt/images/windows11.qcow2", f"{system}var/data/photo.jpg", f"{system}var/log/x", f"{system}usr/x")
    pc.owners |= {f"{system}var/{x}": 0 for x in ("lib/libvirt/images", "log", "lib")} | {x: 0 for x in ("/usr", "/ostree", "/@")}
    text = pc.typed()[1]
    assert sorted(re.findall(r"^  \d  (\S+)", text, re.M)) == ["data", "images", "kid"] and "Other folders and files, for example games:" in text
    assert pc.typed("sdb1", "all")[0] == 0 and sorted(os.listdir(pc.on("sdb1", "tgos-files-1"))) == ["data", "images", "kid"]


def test_an_empty_folder_for_virtual_pcs_is_not_listed(pc):
    usual(pc, "home/kid/diary", "var/lib/libvirt/images/")
    pc.owners["/images"] = 0
    assert "images" not in pc.typed()[1]


def test_a_stopped_copy_is_marked_and_does_not_block_the_next_one(pc):
    """The second try said "Use a larger drive", although only the first one took the room. Half a film lay there under its own name."""
    usual(pc, "home/kid/1", "home/kid/b/2")
    pc.typed()
    read = pc.program.Copy.read

    def stopped(self, data, out, name):
        if name == "2":
            out.write(b"half")
            raise KeyboardInterrupt
        return read(self, data, out, name)
    pc.program.Copy.read = stopped
    code, text = pc.typed("sdb1")
    assert code == 1 and "Stopped. The copy is NOT complete. Unfinished on the drive: tgos-files-1-not-complete. Don't unplug the drive yet.\n" in text
    assert sorted(str(x.relative_to(pc.on("sdb1"))) for x in pc.on("sdb1", "tgos-files-1-not-complete").rglob("*") if x.is_file()) == ["tgos-files-1-not-complete/kid/1"]
    pc.program.Copy.read, whole = read, pc.room
    pc.room = 3 * 512
    code, text = pc.typed("sdb1", "1")
    assert code == 1 and "is too small. It has 2 KB free, and this needs " in text and "Nothing was copied. 2 KB are taken by an unfinished copy from before: tgos-files-1-not-complete.\n" in text
    assert offered(text) == [["tgos-files", "sdb1", "1", "--start-over"]] and "Use a larger drive" not in text
    pc.room = whole
    assert pc.typed("sdb1")[0] == 0 and sorted(os.listdir(pc.on("sdb1"))) == ["old", "tgos-files-1-not-complete", "tgos-files-2"]
    pc.put("/dev/sdb1", "my tgos-files-7-not-complete/x")
    assert pc.typed(*offered(text)[0][1:])[0] == 0 and sorted(os.listdir(pc.on("sdb1"))) == ["my tgos-files-7-not-complete", "old", "tgos-files-1", "tgos-files-2"]
    assert (Path(pc.program.AT) / "nvme0n1p3/home/kid/b/2").exists()


def test_an_unfinished_copy_that_is_too_small_to_matter(pc):
    usual(pc)
    pc.put("/dev/sdb1", "tgos-files-1-not-complete/x")
    pc.typed()
    pc.room = 0
    text = pc.typed("sdb1")[1]
    assert "Nothing was copied. Use a larger drive.\n" in text and "--start-over" not in text


def test_a_backup_disk_of_ones_own_comes_after_an_empty_one(pc):
    """The only USB disk with room for the files was refused, because an older copy of the home folder is on it."""
    pc.disk("sdb", pc.device("sdb1", "ext4", ["kid/.bashrc", "kid/old"]), model="Backup Disk", outside=True)
    usual(pc)
    pc.whole[-1]["name"] = pc.whole[-1]["kname"] = "/dev/sdc"
    pc.whole[-1]["children"][0] |= {"name": "/dev/sdc1", "kname": "/dev/sdc1"}
    pc.opens["/dev/sdc1"] = SOUND
    text = pc.typed()[1]
    assert text.endswith("press Enter:\nLab Stick, 100 GB:\n  tgos-files sdc1\nBackup Disk, 100 GB:\n  tgos-files sdb1\n")
    code, text = pc.typed("sdb1")
    assert code == 0 and "Left out, because sdb1 holds them itself:\n  1  kid\n" in text and pc.on("sdb1", "tgos-files-1/kid/diary").exists() and pc.on("sdb1", "kid/old").exists()


def test_a_damaged_partition_table_is_read_from_its_second_copy(pc):
    """One bad sector, and the advice was a data rescue service. The kernel doesn't look at the copy at the end of the disk by itself."""
    d = pc.disk("sda", model="Lab SSD")
    pc.disk("sdb", pc.device("sdb1", "vfat"), outside=True)
    pc.disk("sdc", fstype="ext4")
    found, run = pc.device("sda2", "btrfs", ["home/kid/diary"]), pc.run

    def partx(*command):
        if command[0] == "partx":
            assert command == ("partx", "-a", "/dev/sda")
            d["children"] = [found]
        return run(*command)
    pc.program.run = partx
    assert "  1  kid  (Lab SSD, 100 GB: sda2/home)\n" in pc.typed()[1]


@pytest.mark.parametrize("error, says", [(errno.ENOSPC, "NOT complete, because the drive takes no more files (No space left on device)"), (errno.EIO, "NOT complete, because the drive"), (KeyboardInterrupt, "Stopped. The copy is NOT complete.")])
def test_a_copy_that_ends_early_says_so_and_closes_the_drive(pc, error, says):
    usual(pc, "home/kid/a/1", "home/kid/b/2")
    pc.typed()
    pc.fails, pc.room = {"/b": error}, 1 << 20                                                          # room for the files, and then no more
    code, text = pc.typed("sdb1")
    assert code == 1 and says in text and "Files in the folder" not in text and text.endswith("You can unplug sdb1 now. `exit` restarts the PC.\n") and pc.log[-1].startswith("umount")


def test_a_drive_that_did_not_save_or_did_not_close(pc):
    usual(pc)
    pc.typed()
    pc.saved = False
    code, text = pc.typed("sdb1")
    assert code == 1 and "The drive reported an error at the end. Don't rely on this copy." in text
    pc.saved, pc.sticks_fast = True, True
    code, text = pc.typed("sdb1")
    assert code == 1 and "You can unplug" not in text and "sdb1 is still in use. Type `exit`, and unplug it only when the PC restarts." in text


def test_only_for_root(pc):
    pc.program.os.geteuid = lambda: 1000
    assert pc.typed() == (1, "tgos-files needs root: sudo tgos-files\n") and not pc.log


def test_the_help_page_and_the_guide_name_the_command():
    """The help page said "ask for help" and went on with the installation. With choice 1 the installer opens the disk for writing before this program looks at it."""
    page = (ROOT / "docs/when-something-goes-wrong.md").read_text().split("**If you want your files first:**")[1].split("**Reinstalling erases")[0]
    guide = next(x for x in (ROOT / "docs/install-and-recovery.md").read_text().splitlines() if x.startswith("| Nothing boots, and you want to save your files first"))
    for text in page, guide:
        assert "`tgos-files`" in text and "`3`" in text and "passphrase" in text and "/mnt/sysimage/home" in text
