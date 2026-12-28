"""KI-606, D-498: tgos-files on the TGOS stick finds people's files on the PC's disks without writing to them, and copies them to another drive. The PC's disks are folders here, and the programs
that open them are stand-ins. Real file systems, also damaged ones, are in evidence/recovery-round-13/damaged-disk.sh, and the whole way from the stick is a case of the lab
(lab/install-cases.py, MX-02)."""
import builtins
import errno
import itertools
import json
import os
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
        p = self.program = types.ModuleType("tgos_files")
        exec(compile(PROGRAM.read_text(), PROGRAM, "exec"), p.__dict__)
        p.AT, p.SYS, p.TTY, p.run, p.open = str(tmp_path / "run"), str(tmp_path / "sys"), "/dev/null", self.run, self.open
        p.os = types.ModuleType("os")
        p.os.__dict__.update(vars(os), geteuid=lambda: 0, umask=lambda mode: None, lstat=self.lstat, open=self.create, mkdir=self.mkdir, symlink=self.symlink, chown=lambda path, uid, gid: self.owned.update({os.path.basename(path): uid}),
                             statvfs=lambda path: types.SimpleNamespace(f_flag=self.flags, f_bavail=self.room // 512, f_frsize=512))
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
                    return {**d, "mountpoints": [m for m, x in self.mounts.items() if x == d["name"]] or [None], "children": [full(x) for x in d["children"]]}
                out = json.dumps({"blockdevices": [full(d) for d in self.whole]})
            case ("mount", "--bind", "-o", "ro", source, folder):
                os.rmdir(folder)
                os.rename(source, folder)
                self.mounts[folder] = self.mounts.pop(source)
            case ("mount", "-t", kind, "-o", how, device, folder):
                needs = self.opens[device]
                code = 0 if kind in ("vfat", "exfat", "ntfs3") or "rw" in how and needs or needs and all(x in how for x in needs.split()) or kind != "btrfs" and needs == SOUND else 32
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

    def new(self, path):
        if f"{self.program.AT}/copy" in str(path) and self.fat:
            if ":" in os.path.basename(path):
                raise OSError(errno.EINVAL, "Invalid argument", path)
            if os.path.basename(path).lower() in (x.lower() for x in os.listdir(os.path.dirname(path))):
                raise FileExistsError(errno.EEXIST, "File exists", path)
        for end, error in self.fails.items():
            if str(path).endswith(end) and "/copy/" in str(path):
                raise KeyboardInterrupt if error is KeyboardInterrupt else OSError(error, os.strerror(error), path)
        return path

    def create(self, path, *a):
        return os.open(self.new(path), *a)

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
            blocks = [f.read(3)]
            __enter__, __exit__ = lambda self: self, lambda self, *a: f.close()

            def read(self, n):
                if self.blocks:
                    return self.blocks.pop()
                raise OSError(errno.EIO, "Input/output error")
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


def usual(pc, *files, opens=SOUND):
    """TGOS's disk and a stick from the shop."""
    pc.disk("nvme0n1", pc.device("nvme0n1p1", "vfat", size=6 * 10**8), pc.device("nvme0n1p3", "btrfs", files or ["home/kid/diary"], opens=opens), model="Lab SSD")
    pc.disk("sdb", pc.device("sdb1", "vfat", ["old/thing"], size=64 * 10**9), model="Lab Stick", outside=True)


def test_the_two_commands_in_the_usual_case(pc):
    usual(pc)
    at = pc.program.AT
    code, text = pc.typed()
    assert code == 0 and f"  1  kid  (Lab SSD, 100 GB)  {at}/nvme0n1p3/home/kid\nFiles from the last moments before the PC stopped can be missing.\n" in text
    assert "type its line and press Enter:\n  tgos-files sdb1      (Lab Stick, 100 GB)\nSteam's games are left out" in text
    assert [x for x in pc.log if x.startswith("mount")] == [f"mount -t btrfs -o ro,subvolid=5,rescue=nologreplay /dev/nvme0n1p3 {at}/nvme0n1p3"]
    code, text = pc.typed("sdb1")
    assert code == 0 and "Files in the folder tgos-files-1 on the drive: 1 (0 MB)" in text and text.endswith("You can unplug sdb1 now. `exit` restarts the PC.\n")
    assert [x for x in pc.log if x.split()[0] in ("mount", "sync", "umount")] == [f"mount -t vfat -o rw,utf8,nosuid,nodev /dev/sdb1 {at}/copy", f"sync -f {at}/copy", f"umount {at}/copy"]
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
    assert (f"  tgos-files {name}p1  " in text, "plug in a USB stick" in text) == (offered, not offered)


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
    assert os.listdir(f"{pc.program.AT}/copy") == []


def test_a_write_protected_drive_and_one_that_is_too_small(pc):
    usual(pc, "home/kid/diary", "home/mum/film")
    pc.typed()
    pc.flags = os.ST_RDONLY
    code, text = pc.typed("sdb1")
    assert code == 1 and "is write-protected. Nothing was copied." in text and "You can unplug sdb1 now." in text
    pc.flags, pc.room = 0, 3 * 512
    (Path(pc.program.AT) / "nvme0n1p3/home/mum/film").write_text("x" * 3000)
    code, text = pc.typed("sdb1")
    assert code == 1 and "sdb1 (Lab Stick, 100 GB) is too small." in text and "  1  kid: 0 MB\n  2  mum: 0 MB\nNothing was copied. Use a larger drive, or choose what fits, for example: tgos-files sdb1 1\n" in text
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
    assert [x.split()[-1] for x in text.splitlines() if x.startswith("  ")] == [f"{at}/nvme0n1p3/home/kid", f"{at}/nvme0n1p4/home/old", f"{at}/sda2/home/kid"]
    assert (Path(at) / "sda2/home/kid/diary").exists() and (Path(at) / "nvme0n1p3/home/kid/thesis").exists()


def test_what_the_installer_has_opened(pc):
    """With choice 1 it opens the system's part first, and stops when /boot fails: the part home was never looked at, and "no files" was the answer. A file system other than btrfs opens only once."""
    usual(pc, "home/kid/diary", "root/etc/")
    pc.disk("sda", pc.device("sda3", "xfs", ["kid/.config/", "kid/thesis"]))
    pc.installer_opens("/dev/nvme0n1p3")
    pc.installer_opens("/dev/sda3", "sysimage-home")
    code, text = pc.typed()
    at = pc.program.AT
    assert f"{at}/nvme0n1p3/home/kid\n" in text and f"{at}/sda3/kid\n" in text and "Other folders" not in text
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
    assert code == 0 and len(ways) == tries and (f"\nnvme0n1p3 (Lab SSD, 100 GB): {said}\nYour files are here:" in text if says else "-\nYour files are here:" in text)
    assert all(LAST not in w for w in ways[:4]) and all(w.startswith("ro,subvolid=5,rescue=") for w in ways)
    code, text = pc.typed("sdb1")
    assert code == 0 and (pc.program.WORSE in text) == ("WORSE" in says)


def test_nothing_plays_back_a_journal_or_writes_to_a_disk():
    program = PROGRAM.read_text()
    ways = {}
    exec(program[program.index("WAYS = {"):program.index("# How the other drive opens")], ways)
    assert ways["WAYS"]["ext4"] == ["ro,noload"] and ways["WAYS"]["xfs"] == ["ro,norecovery,nouuid"]          # nouuid: a disk and its copy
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
    assert code == 0 and "  1  kid  (Disk a, 100 GB and Disk b, 100 GB)" in text and "can't look into" not in text
    assert pc.typed() == (code, text)
    code, text = pc.typed("sdb2")
    assert code == 1 and "sdb2 (Disk b, 100 GB) is on a disk that holds your files" in text


def test_a_copy_of_a_disk_is_a_disk_of_its_own(pc):
    for x in "ab":
        pc.disk(f"sd{x}", pc.device(f"sd{x}2", "btrfs", [f"home/kid/{x}"], uuid="u"), model=f"Disk {x}")
    (pc.dir / "sys/fs/btrfs/u/devices/sda2").mkdir(parents=True)
    assert "  1  kid  (Disk a, 100 GB)" in (text := pc.typed()[1]) and "  2  kid  (Disk b, 100 GB)" in text


def test_the_drive_for_the_copy_does_not_stay_open(pc):
    """An empty backup drive with a Linux file system was opened for reading only and kept, so the copy could not be written."""
    usual(pc)
    pc.whole[1]["children"][0]["fstype"] = "ext4"
    pc.owners["/old"] = 0
    pc.typed()
    assert "/dev/sdb1" not in pc.mounts.values()
    pc.owners["/old"] = 1000                                                                             # and one with a folder of a person's stays open
    assert "Other folders, for example with games:\n  2  old" in pc.typed()[1] and "/dev/sdb1" in pc.mounts.values()
    assert "sdb1 (Lab Stick, 100 GB) holds one of these folders itself." in pc.typed("sdb1", "2")[1]
    assert pc.typed("sdb1")[0] == 0 and pc.on("sdb1", "tgos-files-1/kid/diary").exists()


def test_the_pcs_own_disk_and_the_stick_take_no_copy(pc):
    """Below encryption and a volume group too, and a disk into which the program couldn't look."""
    pc.disk("nvme0n1", pc.device("nvme0n1p1", "vfat"), pc.device("nvme0n1p2", "ext4", ["loader/"]), pc.device("nvme0n1p3", "crypto_LUKS", children=[
        pc.device("mapper/luks", "LVM2_member", kind="crypt", children=[pc.device("mapper/vg-home", "ext4", ["home/kid/diary"], kind="lvm")])]))
    pc.disk("sda", pc.device("sda1", "exfat"), pc.device("sda2", "linux_raid_member"), outside=True)
    pc.disk("sdc", pc.device("sdc1", "iso9660"), pc.device("sdc2", "vfat"), outside=True)
    pc.disk("sdd", fstype="exfat", outside=True)
    pc.disk("sde", pc.device("sde1", "exfat"), pc.device("sde2", "ntfs"), outside=True)
    pc.disk("sdf", outside=True)
    pc.mounts["/run/install/repo"] = "/dev/sdd"
    code, text = pc.typed()
    assert code == 0 and [x.split()[1] for x in text.splitlines() if x.startswith("  tgos-files ")] == ["sde1", "sde2"]
    pc.log.clear()
    for name, says in {"nvme0n1p1": "is on a disk that holds your files", "/dev/nvme0n1p2": "is on a disk that holds your files", "mapper/vg-home": "is on a disk that holds your files", "sda1": "or may hold some", "sdc2": "is the TGOS stick itself",
                       "sdd": "is the TGOS stick itself", "sde": "is a whole drive. Type the name of a part of it: sde1, sde2", "sdf": "has no file system that this program can write to", "sdx": "There is no drive with the name sdx."}.items():
        code, text = pc.typed(name)
        assert code == 1 and says in text, name
        assert not any(x.startswith("mount") for x in pc.log)
    pc.mounts["/mnt"] = "/dev/sde1"
    assert pc.typed("sde1")[1].endswith("is in use. Type these two lines, then try again:\n  cd /\n  umount /mnt\n")
    pc.whole[-2]["children"][0]["fstype"] = "zfs_member"
    assert "has no file system that this program can write to. It never formats a drive." in pc.typed("sde1")[1]


@pytest.mark.parametrize("home", ["home/kid", "home00/kid", "root/home/kid", "root/ostree/deploy/default/var/home/kid", "root00/var/home/kid", "ostree/deploy/default/var/home/kid", "@home/kid", "@/home/kid", "var/home/kid"])
@pytest.mark.parametrize("uid", [0, 500, 1000, 60001, 1234567890])
def test_every_home_folder_counts_whoever_owns_it(pc, home, uid):
    """One that was copied back as root, or of an account of a company, was left out without a word."""
    usual(pc, f"{home}/diary", *(f"{home[:-3]}{x}/thing" for x in ("linuxbrew", "lost+found", ".snapshots")))
    pc.owners[home] = uid
    text = pc.typed()[1]
    assert f"  1  kid  (Lab SSD, 100 GB)  {pc.program.AT}/nvme0n1p3/{home}\nFiles from" in text


def test_home_folders_come_first_and_other_folders_only_when_asked_for(pc):
    """A disk with games came first, and filled the stick."""
    pc.disk("sda", pc.device("sda1", "ext4", ["SteamLibrary/steamapps/common/Game/data", "backup-of-root/x", "mum/.bashrc", "lost+found/"]))
    pc.owners |= {"/backup-of-root": 0, "/mum": 1001}
    usual(pc)
    code, text = pc.typed()
    assert [x.split()[1] for x in text.splitlines() if x.startswith("  ") and x[2].isdigit()] == ["mum", "kid", "SteamLibrary"] and "Other folders, for example with games:\n  3" in text
    assert pc.typed("sdb1")[0] == 0 and sorted(os.listdir(pc.on("sdb1", "tgos-files-1"))) == ["kid", "mum"]
    assert pc.typed("sdb1", "3", "2")[0] == 0 and sorted(os.listdir(pc.on("sdb1", "tgos-files-2"))) == ["SteamLibrary", "kid"]
    assert pc.on("sdb1", "tgos-files-2/SteamLibrary/steamapps/common/Game/data").exists()
    for wrong in "0", "4", "kid", "-1":
        assert pc.typed("sdb1", wrong) == (1, "The numbers are 1 to 3. Type tgos-files to see the list.\n")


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
    assert "No folder with a person's files was found. If the PC went off suddenly, type\n`exit`, start the stick again, and choose 1 instead of 3 before tgos-files." in text


def test_folders_that_can_not_be_read_are_named_too(pc, monkeypatch):
    usual(pc, "home/kid/diary")
    pc.program.os.listdir = lambda path: (_ for _ in ()).throw(OSError(errno.EIO, "Input/output error", path)) if str(path).endswith("/home") else os.listdir(path)
    code, text = pc.typed()
    assert code == 1 and "  nvme0n1p3, 100 GB (Lab SSD, 100 GB): some of its folders can't be read\n" in text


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
    pc.fat, pc.fails = True, {"large.iso": errno.EFBIG}
    pc.typed()
    code, text = pc.typed("sdb1")
    kept = sorted(str(x.relative_to(pc.on("sdb1", "tgos-files-1/kid"))).lower() for x in pc.on("sdb1", "tgos-files-1/kid").rglob("*") if x.is_file())
    assert code == 1 and len(kept) == 5 and {"at 12_30.png", "save", "save-2"} < set(kept)
    assert "Links left out, because this drive can't keep them: 1." in text and "Names changed a little, because this drive can't keep them or had them already: 3" in text
    assert "NOT in the copy, or not completely: 1\n  kid/large.iso: too large for this drive (FAT32 takes files up to 4 GB)\n" in text
    assert "at 12_30.png   (was: at 12:30.png)" in pc.on("sdb1", "tgos-files-1/tgos-files.txt").read_text()


def test_files_that_can_not_be_read_are_named_and_the_others_copied(pc):
    usual(pc, *(f"home/kid/broken{n}" for n in range(5)), "home/kid/zebra", "home/kid/\x1b[31mbroken", "home/kid/rotten", "home/kid/rotten-too/x")
    pc.typed()
    code, text = pc.typed("sdb1")
    assert code == 1 and "NOT in the copy, or not completely: 8\n" in text and text.count("can't be read, or not to its end") == 5 and "\x1b" not in text
    assert pc.on("sdb1", "tgos-files-1/tgos-files.txt").read_text().count("can't be read") == 8 and "\x1b" not in pc.on("sdb1", "tgos-files-1/tgos-files.txt").read_text() and pc.on("sdb1", "tgos-files-1/kid/zebra").exists()
    assert "You can unplug sdb1 now." in text


@pytest.mark.parametrize("error, says", [(errno.ENOSPC, "NOT complete, because the drive takes no more files (No space left on device)"), (errno.EIO, "NOT complete, because the drive"), (KeyboardInterrupt, "Stopped. The copy is NOT complete.")])
def test_a_copy_that_ends_early_says_so_and_closes_the_drive(pc, error, says):
    usual(pc, "home/kid/a/1", "home/kid/b/2")
    pc.typed()
    pc.fails = {"/b": error}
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
