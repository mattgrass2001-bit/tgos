"""The icons of drives on the desktop, and what tgos-drives does when one is pressed, ejected or erased (D-591, D-592). No drive, no udisks and no GTK here: what it reads is made up."""
import concurrent.futures
import importlib.machinery
import importlib.util
import os
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

import test_look

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "image/files/usr/libexec/tgos/tgos-drives"
ENTRY = ROOT / "packaging/look/files/usr/share/applications/org.tgos.drives.desktop"
UNIT = ROOT / "image/files/usr/lib/systemd/user/tgos-drives.service"
U, TOP, GB = "org.freedesktop.UDisks2", "/org/freedesktop/UDisks2", 10**9
EFI, DATA = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"


class GError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


@pytest.fixture
def m(monkeypatch, tmp_path):
    """The program, with GLib's few functions that it needs without a window."""
    GLib = types.SimpleNamespace(Error=GError, Variant=lambda kind, value: value, VariantType=str, MAXINT32=2**31 - 1, format_size=lambda n: f"{n / GB:.1f} GB", markup_escape_text=lambda t: t.replace("<", "&lt;"),
                                 UserDirectory=types.SimpleNamespace(DIRECTORY_DESKTOP=0), get_user_special_dir=lambda _: str(tmp_path / "Desktop"), get_user_name=lambda: "player",
                                 get_user_state_dir=lambda: str(tmp_path / "state"), get_user_runtime_dir=lambda: str(tmp_path / "runtime"))
    repo = types.ModuleType("gi.repository")
    repo.GLib, repo.Gio, repo.GLibUnix = GLib, types.SimpleNamespace(), types.SimpleNamespace()
    gi = types.ModuleType("gi")
    gi.repository = repo
    monkeypatch.setitem(sys.modules, "gi", gi)
    monkeypatch.setitem(sys.modules, "gi.repository", repo)
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader = importlib.machinery.SourceFileLoader("tgos_drives", str(PROGRAM))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_drives", loader))
    monkeypatch.setitem(sys.modules, "tgos_drives", module)
    loader.exec_module(module)
    for name in "udev", "sys/class/block", "sys/fs/btrfs", "Desktop", "runtime":
        (tmp_path / name).mkdir(parents=True)
    module.NOTES, module.SYS, module.MOUNTS, module.SWAPS = tmp_path / "udev", tmp_path / "sys", tmp_path / "mountinfo", tmp_path / "swaps"
    module.MACHINE = tmp_path / "machine-id"
    module.MACHINE.write_text("0123456789abcdef0123456789abcdef\n")
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    module.MOUNTS.write_text("")
    module.SWAPS.write_text("Filename Type Size Used Priority\n")
    return module


class Udisks:
    """What udisks says of made-up drives, and what udev has noted down. `asked` is each call that would change something, `fails` what the next ones of a kind end with, and `after` what one does."""

    def __init__(self, m):
        self.m, self.objects, self.asked, self.number, self.fails, self.after, self.looks = m, {}, [], 2048, {}, {}, []
        m.ask = self.ask
        m.call = self.call

    def ask(self, bus):
        """`looks` is what happens between one look and the next."""
        if self.looks:
            self.looks.pop(0)()
        return self.objects

    def _block(self, name, drive, size, **more):
        self.number += 1
        said = {"TGOS_DRIVE": more.pop("words", "32 GB USB")} | ({"TGOS_DRIVE_EXTERNAL": "1"} if more.pop("outside", True) else {}) | more.pop("notes", {})
        (self.m.NOTES / f"b{os.major(self.number)}:{os.minor(self.number)}").write_text("".join(f"E:{k}={v}\n" for k, v in said.items() if v))
        return {"Device": f"/dev/{name}".encode() + b"\0", "DeviceNumber": self.number, "Drive": f"{TOP}/drives/{drive}", "Size": size, "HintIgnore": False, "HintName": "", "IdLabel": "", "IdUUID": "", "IdType": "",
                "IdUsage": "", "Configuration": [], "ReadOnly": False, "CryptoBackingDevice": "/"} | more

    def disk(self, name, size=32 * GB, stick=True, **more):
        self.objects[f"{TOP}/drives/{name}"] = {f"{U}.Drive": {"MediaRemovable": stick}}
        self.objects[f"{TOP}/block_devices/{name}"] = {f"{U}.Block": self._block(name, name, size, **more)}

    def part(self, disk, number, size=30 * GB, fs="exfat", at=(), kind=DATA, container=False, opens=True, **more):
        name = disk + ("p" if disk[-1].isdigit() else "") + str(number)
        faces = {f"{U}.Block": self._block(name, disk, size, IdType=fs, **more), f"{U}.Partition": {"Table": f"{TOP}/block_devices/{disk}", "Type": kind, "IsContainer": container}}
        if fs == "crypto_LUKS":
            faces[f"{U}.Encrypted"] = {}
        elif fs and opens:
            faces[f"{U}.Filesystem"] = {"MountPoints": [x.encode() + b"\0" for x in at]}
        self.objects[f"{TOP}/block_devices/{name}"] = faces

    def unlocked(self, name, inside, at=(), fs="ext4", **more):
        self.objects[f"{TOP}/block_devices/{inside}"] = {f"{U}.Block": self._block(inside, "", 30 * GB, CryptoBackingDevice=f"{TOP}/block_devices/{name}", Drive="/", words="", IdType=fs, **more),
                                                         f"{U}.Filesystem": {"MountPoints": [x.encode() + b"\0" for x in at]}}

    def job(self, what, *names):
        self.objects[f"{TOP}/jobs/1"] = {f"{U}.Job": {"Operation": what, "Objects": [f"{TOP}/block_devices/{x}" for x in names]}}

    def faces(self, name):
        return self.objects[f"{TOP}/block_devices/{name}"]

    def pull(self, name):
        for path in [p for p in self.objects if p.rsplit("/", 1)[1].startswith(name)]:
            del self.objects[path]

    def all(self):
        return self.m.drives(self.objects)

    def call(self, bus, path, face, method, kinds="", *values, answer=None):
        name = path.rsplit("/", 1)[1]
        self.asked.append((method, name, *values))
        if self.fails.get(method):
            raise GError(self.fails[method].pop(0) if isinstance(self.fails[method], list) else self.fails[method])
        if method == "Unmount":
            self.faces(name)[f"{U}.Filesystem"]["MountPoints"] = []
        if method == "Lock":
            self.objects = {p: o for p, o in self.objects.items() if o.get(f"{U}.Block", {}).get("CryptoBackingDevice") != path}
        self.after.get(method, lambda: None)()
        return (f"{TOP}/block_devices/{name}1",)


@pytest.fixture
def udisks(m):
    return Udisks(m)


# --- what is there -------------------------------------------------------------------------------------------------------------------------
def test_a_drive_has_its_volumes_in_order_and_what_is_hidden_is_not_one(udisks):
    udisks.disk("sdb")
    udisks.part("sdb", 1, HintIgnore=True, IdLabel="hidden")
    udisks.part("sdb", 2, IdLabel="Photos", at=["/run/media/player/Photos"])
    udisks.part("sdb", 3, fs="")
    udisks.part("sdb", 4, HintName="4 GB on USB", IdLabel="")
    drive = udisks.all()["sdb"]
    assert [(v.device, v.name, v.at) for v in drive.volumes] == [("sdb2", "Photos", ["/run/media/player/Photos"]), ("sdb4", "4 GB on USB", [])]
    assert drive.called() == "Photos" and drive.kind() == "32 GB USB drive" and drive.outside


def test_an_encrypted_drive_is_one_volume_and_is_mounted_where_its_inside_is(udisks):
    udisks.disk("sdb")
    udisks.part("sdb", 1, fs="crypto_LUKS")
    assert udisks.all()["sdb"].volumes[0].locked and udisks.all()["sdb"].volumes[0].at == []
    assert udisks.all()["sdb"].volumes[0].inside == "" and not udisks.all()["sdb"].open()
    udisks.unlocked("sdb1", "dm-0")
    assert udisks.all()["sdb"].volumes[0].inside == f"{TOP}/block_devices/dm-0" and udisks.all()["sdb"].open(), "unlocked and not mounted is open as well"
    udisks.unlocked("sdb1", "dm-0", at=["/run/media/player/Safe"])
    assert [(v.device, v.at) for v in udisks.all()["sdb"].volumes] == [("sdb1", ["/run/media/player/Safe"])] and list(udisks.all()) == ["sdb"]


def test_what_tgos_does_not_open_is_known_too(m, udisks):
    """It decides whether a drive is called empty, and it is in the question before everything is erased."""
    def rest(*parts):
        udisks.objects.clear()
        udisks.disk("sdb")
        for number, more in enumerate(parts, 1):
            udisks.part("sdb", number, **more)
        drive = udisks.all()["sdb"]
        return len(drive.parts), drive.rest // GB, drive.joined
    assert rest() == (0, 0, "")
    assert rest({}) == (1, 0, "")
    assert rest({"size": 5 * GB, "fs": ""}) == (1, 5, ""), "a partition that nobody can read"
    assert rest({"size": 6 * GB, "fs": "LVM2_member", "opens": False, "IdUsage": "raid"}) == (1, 6, "maybe")
    assert rest({}, {"size": GB // 10, "HintIgnore": True}) == (2, 0, ""), "the small ones of Windows and Macs are nobody's files"
    assert rest({}, {"size": 7 * GB, "HintIgnore": True}) == (2, 7, "")
    assert rest({"size": 8 * GB, "fs": "", "container": True}, {}) == (2, 0, ""), "an extended partition only holds the others"
    udisks.objects.clear()
    udisks.disk("sdb", size=9 * GB, IdUsage="raid", IdType="linux_raid_member")
    drive = udisks.all()["sdb"]
    assert (len(drive.parts), drive.rest, drive.joined) == (1, 9 * GB, "maybe"), "without a partition table"


def test_a_stick_with_an_installer_is_counted_once(m, udisks):
    """The image has a file system over the whole stick and a partition table in the same place. “32 GB that TGOS doesn't show” stood in the question, beside the 3 GB that are there."""
    udisks.disk("sdb", IdType="iso9660", IdUsage="filesystem", IdUUID="2026-12-01")
    udisks.part("sdb", 1, IdLabel="Fedora", size=3 * GB, fs="iso9660")
    udisks.part("sdb", 2, size=GB // 100, HintIgnore=True, kind=EFI)
    drive = udisks.all()["sdb"]
    assert (drive.rest, drive.joined, len(drive.parts)) == (0, "", 3) and m.says("ask", drive)["title"] == "Erase “Fedora”?" and m.what_it_holds(drive) == ""
    before = udisks.all()["sdb"]
    udisks.faces("sdb")[f"{U}.Block"]["IdUUID"] = "another image"
    assert not before.same(udisks.all()["sdb"])
    udisks.disk("sdc", IdUsage="raid", IdType="linux_raid_member")
    udisks.part("sdc", 1, IdLabel="Photos")
    assert (udisks.all()["sdc"].rest, udisks.all()["sdc"].joined) == (0, ""), "the mark of an old RAID behind the table"


def test_a_table_that_this_pc_cannot_read_is_not_an_empty_drive(m, udisks, pressed):
    """A disk that was set up in a case with sectors of 4096 bytes and hangs on another one now: “TGOS finds nothing on this drive”, with the button to erase it."""
    for kind, page in ("PMBR", "unreadable"), ("mac", "unreadable"), ("dos", "nothing"), ("gpt", "nothing"):
        udisks.disk("sdb")
        udisks.faces("sdb")[f"{U}.PartitionTable"] = {"Type": kind}
        m.open_(None, udisks.all()["sdb"], None, [])
        assert pressed.windows.pop() == (page,), kind
    udisks.faces("sdb")[f"{U}.PartitionTable"] = {"Type": "mac"}
    udisks.part("sdb", 1)
    assert udisks.all()["sdb"].rest == 0


def test_drives_that_belong_together_are_known_and_two_copies_of_one_do_not(m, udisks):
    for names, joined in (("one", "two"), "yes"), (("same", "same"), ""):
        for disk, name in zip(("sdb", "sdc"), names):
            udisks.disk(disk)
            udisks.part(disk, 1, fs="btrfs", IdUUID="GAMES", notes={"ID_FS_UUID_SUB": name})
        assert [d.joined for d in udisks.all().values()] == [joined] * 2
    udisks.objects.clear()
    udisks.disk("sdb")
    udisks.part("sdb", 1, fs="btrfs", IdUUID="GAMES", notes={"ID_BTRFS_READY": "0"})
    assert udisks.all()["sdb"].joined, "the other one isn't plugged in"
    udisks.part("sdb", 1, fs="crypto_LUKS")
    udisks.unlocked("sdb1", "dm-0", fs="btrfs", IdUUID="GAMES", notes={"ID_BTRFS_READY": "0"})
    assert udisks.all()["sdb"].joined, "and behind a password"


def test_an_empty_card_reader_and_what_has_no_name_are_no_drives(udisks):
    udisks.disk("sdb", size=0)
    udisks.disk("loop0", words="")
    assert udisks.all() == {}


def test_a_word_means_a_drive_or_one_volume(m, udisks):
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="A")
    udisks.part("sdb", 2, IdLabel="B")
    udisks.disk("sdc")
    udisks.part("sdc", 1, fs="")
    udisks.disk("sdaa")
    def found(word):
        drive, volume = m.find(udisks.all(), word)
        return drive and drive.device, volume and volume.device
    assert [found(x) for x in ("/dev/sdb", "sdb2", f"{TOP}/block_devices/sdb2", "/dev/sdc", "/dev/sdc1", "/dev/sda", "/dev/sdaa", "/dev/sdb9x")] == [
        ("sdb", "sdb1"), ("sdb", "sdb2"), ("sdb", "sdb2"), ("sdc", None), ("sdc", None), (None, None), ("sdaa", None), (None, None)]


# --- the icons -----------------------------------------------------------------------------------------------------------------------------
def keys(text):
    """The first group of a desktop entry, as KDE reads it."""
    return dict(line.split("=", 1) for line in text.split("\n[")[0].splitlines()[1:] if "=" in line and not line.startswith("#"))


def test_only_what_can_be_taken_out_has_an_icon_and_a_drive_with_nothing_to_open_has_one_too(m, udisks):
    udisks.disk("sda", outside=False, words="1 TB HDD")
    udisks.part("sda", 1, IdLabel="Games", outside=False)
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="A", IdUUID="1")
    udisks.part("sdb", 2, IdLabel="B", IdUUID="2")
    udisks.disk("sdc", words="64 GB USB")
    udisks.disk("mmcblk0", words="128 GB SD")
    udisks.part("mmcblk0", 1, IdLabel="Camera", IdUUID="3", words="128 GB SD")
    udisks.disk("sdd", words="4 TB USB HDD", stick=False)
    udisks.part("sdd", 1, IdLabel="Passport", IdUUID="4")
    icons = [keys(x) for x in m.wanted(udisks.all(), ENTRY.read_text()).values()]
    assert all(x["Exec"].split()[2].endswith(f"@{x['X-TGOS-Drive']}") for x in icons)
    assert sorted((x["Name"], x["Icon"], x["Exec"].split()[2].split("@")[0]) for x in icons) == [
        ("64 GB USB", "tgos-drive-usb", "/dev/sdc"), ("A", "tgos-drive-usb", "/dev/sdb1"), ("B", "tgos-drive-usb", "/dev/sdb2"), ("Camera", "tgos-drive-card", "/dev/mmcblk0p1"),
        ("Passport", "tgos-drive", "/dev/sdd1")]
    assert all("NoDisplay" not in x and x["Actions"] == "eject;erase;" for x in icons)
    drawn = (ROOT / "packaging/look/draw/icons.py").read_text()
    assert [x for x in ("tgos-drive", "tgos-drive-usb", "tgos-drive-card") if not re.search(rf"\b{x}\b(?!-)", drawn)] == []


@pytest.mark.parametrize("label", ["x\nExec=/bin/evil", "x\r[Desktop Action erase]", "DRIVE", "a\\nExec=evil", "$(evil)", "%f %F", " ", "A" * 300, "=;#"])
def test_the_name_of_a_stick_is_only_ever_a_name(m, udisks, label):
    """A stick can come from anybody, and its icon may be started."""
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel=label)
    (mark, text), = m.wanted(udisks.all(), ENTRY.read_text()).items()
    plain = keys(text)
    assert plain["Exec"] == f"/usr/libexec/tgos/tgos-drives open /dev/sdb1@{mark} %F" and plain["Type"] == "Application" and 0 < len(plain["Name"]) <= 70
    assert re.findall(r"^Exec=(.*)", text, re.M) == [plain["Exec"], f"/usr/libexec/tgos/tgos-drives eject /dev/sdb1@{mark}", f"/usr/libexec/tgos/tgos-drives erase /dev/sdb1@{mark}"]
    assert re.findall(r"^\[.*", text, re.M) == ["[Desktop Entry]", "[Desktop Action eject]", "[Desktop Action erase]"]
    assert label != "DRIVE" or plain["Name"] == "DRIVE"


@pytest.fixture
def desk(m, udisks, tmp_path):
    """The Desktop folder, and what the service makes of it. `session()` is another sign-in."""
    desktop = tmp_path / "Desktop"
    def session():
        return m.Watch(None, desktop, ENTRY.read_text())
    seen = types.SimpleNamespace(folder=desktop, session=session, watch=session(), names=lambda: sorted(x.name for x in desktop.iterdir()),
                                 icons=lambda: sorted((keys(x.read_text())["Name"], keys(x.read_text())["Exec"].split()[2].split("@")[0]) for x in desktop.iterdir() if "X-TGOS-Drive=" in x.read_text()),
                                 look=lambda: seen.watch.look(m.wanted(udisks.all(), ENTRY.read_text())))
    return seen


def a_stick(udisks, name, label, uuid, **more):
    udisks.disk(name, **more)
    udisks.part(name, 1, IdLabel=label, IdUUID=uuid)


def test_the_desktop_has_the_icons_of_now_and_everything_else_stays(m, udisks, desk, tmp_path):
    own, other, launcher, link = desk.folder / "Steam.desktop", desk.folder / "notes.txt", desk.folder / "my launcher.desktop", desk.folder / "link.desktop"
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    a_stick(udisks, "sdc", "Backup", "2222-BBBB")
    desk.look()
    first, second = desk.names()
    assert desk.icons() == [("Backup", "/dev/sdc1"), ("Photos", "/dev/sdb1")] and all(os.access(desk.folder / x, os.X_OK) for x in (first, second))
    text = (desk.folder / first).read_text()
    own.write_text("[Desktop Entry]\nName=Steam\n")
    other.write_text("X-TGOS-Drive=" + first[11:29] + "\n")
    launcher.write_text(re.sub("Exec=.*", "Exec=/home/player/backup.sh", text))          # somebody made something of their own from a copy
    (tmp_path / "kept.desktop").write_text(text)
    link.symlink_to(tmp_path / "kept.desktop")
    before = [x.read_text() for x in (own, other, launcher)]
    (desk.folder / "a copy.desktop").write_text(text)
    udisks.objects.clear()
    desk.look()
    assert desk.names() == ["Steam.desktop", "link.desktop", "my launcher.desktop", "notes.txt"] and [x.read_text() for x in (own, other, launcher)] == before


def test_a_renamed_icon_keeps_its_name_and_goes_with_the_drive(m, udisks, desk):
    """Plasma's “Rename” takes “.desktop” off the name. The icon stayed behind and stood for the next stick."""
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    desk.look()
    (desk.folder / desk.names()[0]).rename(desk.folder / "mine")
    udisks.faces("sdb1")[f"{U}.Block"]["IdLabel"] = "Photos 2"
    desk.look()
    assert desk.names() == ["mine"] and desk.icons() == [("Photos 2", "/dev/sdb1")]
    udisks.pull("sdb")
    desk.look()
    assert desk.names() == []


def test_an_icon_that_was_thrown_away_stays_away_until_the_drive_is_plugged_in_again(m, udisks, desk):
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    desk.look()
    (desk.folder / desk.names()[0]).unlink()
    udisks.faces("sdb1")[f"{U}.Block"]["IdLabel"] = "Photos 2"
    desk.look()
    assert desk.names() == []
    desk.watch = desk.session()                                      # signed out and in, or the PC was restarted
    desk.look()
    assert desk.names() == [], "after the next sign-in too"
    stick = {p: o for p, o in udisks.objects.items()}
    udisks.pull("sdb")
    desk.look()
    desk.watch = desk.session()
    udisks.objects = stick
    desk.look()
    assert desk.icons() == [("Photos 2", "/dev/sdb1")]


def test_an_icon_stays_where_it_is_over_a_sign_out(m, udisks, desk):
    """Plasma forgets the place of an icon as soon as its file is gone, so nothing is taken away at the end, and an unchanged one isn't written again."""
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    a_stick(udisks, "sdc", "Backup", "2222-BBBB")
    desk.look()
    before = {x: (desk.folder / x).stat().st_ino for x in desk.names()}
    desk.watch = desk.session()
    desk.look()
    assert {x: (desk.folder / x).stat().st_ino for x in desk.names()} == before
    udisks.objects = {p.replace("sdc", "sdd"): o for p, o in udisks.objects.items() if "sdb" not in p}
    udisks.faces("sdd1")[f"{U}.Block"]["Device"] = b"/dev/sdd1\0"
    udisks.faces("sdd1")[f"{U}.Partition"]["Table"] = f"{TOP}/block_devices/sdd"
    udisks.faces("sdd")[f"{U}.Block"] |= {"Device": b"/dev/sdd\0", "Drive": f"{TOP}/drives/sdd"}
    desk.watch = desk.session()
    desk.look()
    assert desk.icons() == [("Backup", "/dev/sdd1")] and set(desk.names()) < set(before), "one stick was taken out while the PC was off, and the other one has a new name in the kernel"


def test_two_copies_of_one_stick_have_an_icon_each_and_ejecting_one_leaves_the_other(m, udisks, desk):
    for name in "sdb", "sdc":
        a_stick(udisks, name, "Copy", "same")
    desk.look()
    assert desk.icons() == [("Copy", "/dev/sdb1"), ("Copy", "/dev/sdc1")]
    udisks.after["Eject"] = lambda: udisks.pull("sdb")
    assert m.eject(None, udisks.all()["sdb"]) == 0
    desk.look()
    assert desk.icons() == [("Copy", "/dev/sdc1")]


def test_a_full_disk_leaves_no_broken_icon_and_an_empty_one_goes(m, udisks, desk, monkeypatch, capsys):
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    real, full = os.open, [True]
    class Full:
        def __enter__(self):
            return self
        def __exit__(self, *_):
            return False
        def write(self, text):
            raise OSError(28, "No space left on device")
    monkeypatch.setattr(m, "open", lambda fd, *a: (os.close(fd), Full())[1] if full[0] else open(fd, *a), raising=False)
    desk.look()
    assert desk.names() == [] and "No space left" in capsys.readouterr().err
    full[0] = False
    desk.look()
    name, = desk.names()
    old = (desk.folder / name).read_text()
    full[0] = True
    udisks.faces("sdb1")[f"{U}.Block"]["IdLabel"] = "Photos 2"
    desk.look()
    assert desk.names() == [name] and (desk.folder / name).read_text() == old, "what is there stays whole"
    (desk.folder / name).write_text("")                              # the PC lost its power
    udisks.objects.clear()
    desk.look()
    assert desk.names() == [] and real is os.open


def test_an_icon_that_found_no_room_comes_when_there_is_some(m, udisks, desk, monkeypatch):
    """Somebody plugs a drive in because the disk is full."""
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    a_stick(udisks, "sdc", "Backup", "2222-BBBB")
    desk.look()
    (desk.folder / desk.names()[0]).unlink()                         # thrown away: no reason to look again
    timers, real = [], m.written
    monkeypatch.setattr(m.GLib, "timeout_add", lambda ms, what: timers.append((ms, what)) or len(timers), raising=False)
    monkeypatch.setattr(m.GLib, "source_remove", lambda number: None, raising=False)
    desk.watch.again()
    assert timers == []
    a_stick(udisks, "sdd", "Games", "3333-CCCC")
    monkeypatch.setattr(m, "written", lambda *_: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    desk.watch.again()
    ((ms, what),) = timers
    monkeypatch.setattr(m, "written", real)
    what()
    assert ms <= 60000 and ("Games", "/dev/sdd1") in desk.icons() and len(desk.names()) == 2 and len(timers) == 1


def test_a_letter_about_an_icon_is_no_icon(m, udisks, desk):
    """Its text can be in there as well. The letter was written over with the next name of the stick, and deleted with the stick."""
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    desk.look()
    icon, = desk.names()
    text = (desk.folder / icon).read_text()
    (desk.folder / "question.txt").write_text("What is this?\n" + text)
    (desk.folder / "only the text.txt").write_text(text)
    (desk.folder / ".tgos-drive.part").write_text(text)              # signed out while it was written
    desk.watch = desk.session()
    udisks.faces("sdb1")[f"{U}.Block"]["IdLabel"] = "Photos 2"
    desk.look()
    assert (desk.folder / "question.txt").read_text() == "What is this?\n" + text and "Photos 2" in (desk.folder / icon).read_text()
    udisks.objects.clear()
    desk.look()
    assert [x for x in desk.names() if x[0] != "."] == ["only the text.txt", "question.txt"]


def test_an_icon_that_was_being_written_at_the_sign_out_is_there_after_the_next_one(m, udisks, desk):
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    (mark, text), = m.wanted(udisks.all(), ENTRY.read_text()).items()
    (desk.folder / ".tgos-drive.part").write_text(text)
    (desk.folder / ".tgos-drive.part").chmod(0o755)
    desk.look()
    assert desk.names() == [f"tgos-drive-{mark}.desktop"]


def test_another_desktop_folder_has_the_icons_too(m, udisks, desk, tmp_path):
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    desk.look()
    (new := tmp_path / "Schreibtisch").mkdir()
    m.Watch(None, new, ENTRY.read_text()).look(m.wanted(udisks.all(), ENTRY.read_text()))
    assert len([*new.iterdir()]) == 1, "it wasn't thrown away there"


def test_one_icon_that_cannot_be_written_keeps_no_other_away(m, udisks, desk, capsys):
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    a_stick(udisks, "sdc", "Backup", "2222-BBBB")
    first = next(iter(m.wanted(udisks.all(), ENTRY.read_text())))
    (desk.folder / f"tgos-drive-{first}.desktop/x").mkdir(parents=True)
    desk.look()
    assert [x for x in desk.names() if first not in x] and "tgos-drives: " in capsys.readouterr().err


def test_nothing_is_written_through_a_link(m, udisks, desk, tmp_path):
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    (tmp_path / "important").write_text("kept")
    name = f"tgos-drive-{next(iter(m.wanted(udisks.all(), ENTRY.read_text())))}.desktop"
    (desk.folder / name).symlink_to(tmp_path / "important")
    desk.look()
    assert (tmp_path / "important").read_text() == "kept" and desk.icons() == [("Photos", "/dev/sdb1")] and not (desk.folder / name).is_symlink()


def test_the_icons_of_another_pc_are_left_alone(m, udisks, desk):
    """A Desktop folder that Nextcloud or Syncthing keeps the same on two PCs."""
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    desk.look()
    m.MACHINE.write_text("fedcba9876543210fedcba9876543210\n")
    desk.watch = desk.session()
    desk.watch.shown = {}
    desk.look()
    assert len(desk.names()) == 2
    udisks.objects.clear()
    desk.look()
    assert len(desk.names()) == 1


def test_an_icon_means_its_own_drive_and_never_the_next_one_with_that_name(m, udisks, desk, monkeypatch):
    """The kernel calls the next stick sdb1 again. An icon that somebody moved into a folder opened, ejected and offered to erase that one."""
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    udisks.disk("sdc")
    texts = m.wanted(udisks.all(), ENTRY.read_text()).values()
    commands = [x.split()[1:3] for text in texts for x in re.findall("^Exec=(.*)", text, re.M)]
    monkeypatch.setattr(m.Gio, "BusType", types.SimpleNamespace(SYSTEM=0), raising=False)
    monkeypatch.setattr(m.Gio, "bus_get_sync", lambda _: None, raising=False)
    did = []
    monkeypatch.setattr(m, "open_", lambda bus, drive, volume, files: did.append(("open", drive.device, volume and volume.name)) or 0)
    monkeypatch.setattr(m, "eject", lambda bus, drive: did.append(("eject", drive.device)) or 0)
    monkeypatch.setattr(m, "window", lambda bus, drive, page, *_, **__: did.append((page, drive and drive.device)) or 0)
    def all_of_them():
        did.clear()
        for command in commands:
            assert m.main(["tgos-drives", *command]) == 0
        return did
    assert all_of_them() == [("open", "sdb", "Photos"), ("eject", "sdb"), ("ask", "sdb"), ("open", "sdc", None), ("eject", "sdc"), ("ask", "sdc")]
    a_stick(udisks, "sdb", "Backup", "2222-BBBB")
    a_stick(udisks, "sdc", "Taxes", "3333-CCCC")
    assert all_of_them() == [("gone", None)] * 6 and udisks.asked == []
    udisks.objects.clear()
    a_stick(udisks, "sdd", "Photos", "1111-AAAA")
    assert ("open", "sdd", "Photos") in all_of_them(), "it came back under another letter. An icon that was moved into a folder said that it was taken out"
    a_stick(udisks, "sde", "Photos", "1111-AAAA")
    assert all_of_them() == [("gone", None)] * 6, "with a copy of it beside it nobody knows which one is meant"
    did.clear()
    assert m.main(["tgos-drives", "erase", "/dev/sdd1"]) == 0 and did == [("ask", "sdd")], "Files hands over the name alone"


def test_the_service_waits_for_udisks_and_can_be_ended_at_any_time(m, udisks, desk, monkeypatch, capsys):
    """It said nothing after udisks had started late or crashed, and a sign-out waited 15 seconds when the home folder could no longer be written."""
    timers, watches = [], []
    monkeypatch.setattr(m.GLib, "timeout_add", lambda ms, what: timers.append((ms, what)) or len(timers), raising=False)
    monkeypatch.setattr(m.GLib, "source_remove", lambda number: None, raising=False)
    monkeypatch.setattr(m.GLib, "MainLoop", lambda: types.SimpleNamespace(run=lambda: None), raising=False)
    monkeypatch.setattr(m.Gio, "bus_watch_name_on_connection", lambda bus, name, flags, there, gone: watches.append((name, there, gone)), raising=False)
    a_stick(udisks, "sdb", "Photos", "1111-AAAA")
    desk.watch.bus = types.SimpleNamespace(signal_subscribe=lambda *a: None)
    ask, m.ask = m.ask, lambda bus: (_ for _ in ()).throw(GError("Timeout was reached"))
    now = [5000.0]
    monkeypatch.setattr(m.time, "monotonic", lambda: now[0])
    desk.watch.run()
    assert desk.names() == [] and [ms for ms, _ in timers] == [1000] and "Timeout" in capsys.readouterr().err, "it runs and gives no answer: it says nothing later on either"
    m.ask = ask
    (name, there, gone), = watches
    there()
    assert name == "org.freedesktop.UDisks2" and [ms for ms, _ in timers] == [1000, 250]
    timers.clear()
    for _ in range(7):
        gone()
    assert [ms // 1000 for ms, _ in timers] == [4, 16, 64, 256, 900, 900, 900], "one that ends again and again was started every four seconds"
    now[0] += 3600
    gone()
    assert timers[-1][0] == 1000
    timers[:-1] = []
    timers[0][1]()
    assert len(desk.names()) == 1 and len(timers) == 1, "it goes on as long as a drive is there"
    body = PROGRAM.read_text()
    assert "signal_add" not in body and "import signal" not in body


def test_the_service_ends_a_minute_after_the_last_drive_and_at_once(m, desk, monkeypatch):
    timers, ended = [], []
    monkeypatch.setattr(m.GLib, "timeout_add", lambda ms, what: timers.append((ms, what)) or len(timers), raising=False)
    monkeypatch.setattr(m.GLib, "source_remove", lambda number: None, raising=False)
    monkeypatch.setattr(m.os, "_exit", ended.append)
    ask, m.ask = m.ask, lambda bus: pytest.fail("nothing is there, and nothing is left over: udisks isn't started for it")
    desk.watch.again()
    ((ms, what),) = timers
    m.ask = ask
    assert ms >= 30000, "somebody who changes sticks takes a few seconds"
    (m.NOTES / "b8:99").write_text("E:TGOS_DRIVE_EXTERNAL=1\n")
    what()
    assert ended == []
    (m.NOTES / "b8:99").unlink()
    what()
    assert ended == [0]


# --- open, eject ---------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def kde(m, udisks, monkeypatch):
    """solid-hardware6 and the other programs. `says` is what the next one writes, `does` what it does."""
    seen = types.SimpleNamespace(ran=[], says="", does=lambda: None, env={}, code=0)
    def run(command, **more):
        seen.ran.append(command)
        seen.env, seen.more = more.get("env", {}), more
        seen.does()
        return types.SimpleNamespace(stderr=seen.says, returncode=seen.code)
    class Popen:
        def __init__(self, command, **more):
            self.communicate = lambda timeout: (None, run(command, **more).stderr)
        def __enter__(self):
            return self
        def __exit__(self, *_):
            return False
    monkeypatch.setattr(m.subprocess, "run", run)
    monkeypatch.setattr(m.subprocess, "Popen", Popen)
    return seen


def test_opening_mounts_as_files_does_and_says_what_went_wrong(m, udisks, kde, monkeypatch):
    monkeypatch.setenv("LANGUAGE", "de")
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="A")
    drive = udisks.all()["sdb"]
    for stderr, means in (("Error: The requested operation has failed: Error mounting /dev/sdb1 at /run/media/x: wrong fs type, bad option", "TGOS can't read what's on it."), ("", "It doesn't answer anymore."),
                          ("Error: Not authorized to perform operation", "Your account may not"), ("Error: Operation not permitted", "Operation not permitted."),
                          ("Error: The requested operation has failed: Error mounting /dev/sdb2 at /run/media/player/01020304: Filesystem type apfs not configured in kernel.", "TGOS can't read what's on it.")):
        kde.says = stderr
        with pytest.raises(ValueError, match=means):
            m.mount(None, drive, drive.volumes[0])
    assert kde.ran[0] == ["solid-hardware6", "mount", f"{TOP}/block_devices/sdb1"] and udisks.asked == []
    assert kde.env["LANGUAGE"] == "" and kde.env["LC_ALL"] == "C.UTF-8", "with German in the settings it wrote “Fehler:”, and nobody was told anything"
    udisks.faces("sdb1")[f"{U}.Filesystem"]["MountPoints"] = [b"/mnt/x\0", b"/run/media/player/A\0"]
    assert m.mount(None, drive, drive.volumes[0]) == "/run/media/player/A"


def test_the_password_of_an_encrypted_drive(m, udisks, kde):
    udisks.disk("sdb")
    udisks.part("sdb", 1, fs="crypto_LUKS")
    drive = udisks.all()["sdb"]
    for kde.says in "Error: Error unlocking /dev/sdb1: Failed to activate device: Incorrect passphrase", "Error: Failed to activate device: Operation not permitted":
        with pytest.raises(ValueError, match="That isn't its password"):
            m.mount(None, drive, drive.volumes[0])
    kde.says = "Error: "                                             # the person closed the question
    assert m.mount(None, drive, drive.volumes[0]) == ""


@pytest.mark.parametrize("inside", ["", "dm-0"])
def test_a_big_disk_that_takes_longer_than_kde_waits_is_open_in_the_end(m, udisks, kde, inside):
    udisks.disk("sdb")
    udisks.part("sdb", 1, fs="crypto_LUKS" if inside else "exfat")
    drive = udisks.all()["sdb"]
    kde.says = "Error: An unspecified error has occurred: Did not receive a reply. Possible causes include: the remote application did not send a reply"
    def takes_long():
        if inside:
            udisks.unlocked("sdb1", inside)
        udisks.job("filesystem-mount", inside or "sdb1")             # nobody knew the name of what is inside before
    kde.does = takes_long
    def ready():
        del udisks.objects[f"{TOP}/jobs/1"]
        udisks.faces(inside or "sdb1")[f"{U}.Filesystem"]["MountPoints"] = [b"/run/media/player/A\0"]
    udisks.looks = [lambda: None, lambda: None, ready]
    assert m.mount(None, drive, drive.volumes[0]) == "/run/media/player/A"


@pytest.mark.parametrize("what, happens", [
    ("unmount", lambda udisks: udisks.system.turn("sdb")), ("mount", lambda udisks: udisks.pull("sdb")), ("unmount", lambda udisks: udisks.part("sdb", 1)),
    ("mount", lambda udisks: udisks.part("sdb", 1, at=["/run/media/player/A"]))])
def test_kde_is_not_waited_for_when_there_is_nothing_left_to_do(m, udisks, monkeypatch, what, happens):
    """solid-hardware6 waits forever when the drive is pulled out, or when another program opens or closes it at the same time: “Ejecting…” stayed with its wheel and without a button."""
    udisks.system = Sys(m)
    udisks.system.disk("sdb")
    udisks.disk("sdb")
    udisks.part("sdb", 1, at=["/run/media/player/A"] if what == "unmount" else [])
    drive, told = udisks.all()["sdb"], []
    class Popen:
        def __init__(self, command, **_):
            self.waits, self.killed = 0, False
            told.append(self)
        def __enter__(self):
            return self
        def __exit__(self, *_):
            return False
        def kill(self):
            self.killed = True
        def communicate(self, timeout):
            self.waits += 1
            if self.waits == 100:                                    # a slow stick, or a person who looks for the password
                assert not self.killed
                happens(udisks)
            if self.waits > 120:
                pytest.fail("it waits forever")
            if not self.killed:
                raise subprocess.TimeoutExpired("solid-hardware6", timeout)
            return None, ""
    monkeypatch.setattr(m.subprocess, "Popen", Popen)
    assert m.kde(None, drive, drive.volumes[0], what) == "" and told[0].waits > 102, "a moment for KDE to say it itself"


def test_one_btrfs_on_two_drives_is_open_on_both(m, udisks, kde):
    """udisks shows it as mounted on one of them. The icon of the other said that it doesn't answer, and that it should be pulled out."""
    for disk, at in ("sdb", ()), ("sdc", ["/run/media/player/GAMES"]):
        udisks.disk(disk)
        udisks.part(disk, 1, fs="btrfs", IdUUID="GAMES", notes={"ID_FS_UUID_SUB": disk}, at=at)
    drive = udisks.all()["sdb"]
    assert drive.open() and drive.volumes[0].device == "sdb1" and m.mount(None, drive, drive.volumes[0]) == "/run/media/player/GAMES" and kde.ran == []
    kde.does = lambda: closes(udisks)(kde.ran[-1])
    assert m.put_out(None, drive) == ("", "") and [x[2][-4:] for x in kde.ran] == ["sdc1"] and [x[:2] for x in udisks.asked] == [("Eject", "sdb")]
    udisks.objects.clear()
    for disk, at in ("sdb", ()), ("sdc", ["/run/media/player/GAMES"]):
        udisks.disk(disk)
        udisks.part(disk, 1, fs="btrfs", IdUUID="GAMES", notes={"ID_FS_UUID_SUB": "same"}, at=at)
    assert not udisks.all()["sdb"].open(), "two copies of one stick"


def test_a_drive_that_another_account_has_open_is_said_to_be_that(m, udisks, kde, tmp_path):
    """Nothing blamed the other account: Files showed an empty window, “Eject” spoke of a program and “Erase” of TGOS."""
    Sys(m).disk("sdb")
    udisks.disk("sdb")
    udisks.part("sdb", 1, at=["/run/media/sister/A"])
    drive = udisks.all()["sdb"]
    with pytest.raises(ValueError, match="Another account on this PC has it open"):
        m.mount(None, drive, drive.volumes[0])
    page, reason = m.put_out(None, drive)
    assert page == "in use" and reason.startswith("Another account")
    assert kde.ran == [], "KDE would ask for an administrator's password and close it there"
    m.MOUNTS.write_text(mounted("8:2", "/run/media/sister/A", "/dev/sdb1"))
    assert m.taken(drive).startswith("Another account")
    drive.volumes[0].at = ["/run/media/player2/A"]
    assert m.still_used(drive).startswith("Another account"), "a name that begins like this person's is somebody else's"


@pytest.fixture
def pressed(m, udisks, monkeypatch):
    """A stick that is mounted when somebody asks, and what tgos-drives starts, shows and offers. `answer` is whether the button of the notice is pressed, `reason` why not everything was copied."""
    seen = types.SimpleNamespace(ran=[], windows=[], offers=[], answer=False, folder="/run/media/player/GPARTED", copied=[], reason="")
    monkeypatch.setattr(m, "mount", lambda bus, drive, volume: seen.folder)
    monkeypatch.setattr(m, "copied", lambda files, folder: seen.copied.append((files, folder)) or seen.reason)
    monkeypatch.setattr(m, "window", lambda bus, drive, page, *more, **_: seen.windows.append((page, *more)) or 0)
    monkeypatch.setattr(m, "offered", lambda drive, *words: seen.offers.append(words) or seen.answer)
    monkeypatch.setattr(m.subprocess, "run", lambda argv, **k: seen.ran.append(argv))
    return seen


def test_a_press_opens_the_drive_and_a_boot_stick_is_offered_to_be_set_up(m, udisks, pressed):
    udisks.disk("sdb")
    udisks.part("sdb", 1, size=GB, kind=EFI, IdLabel="GPARTED")
    drive = udisks.all()["sdb"]
    m.open_(None, drive, drive.volumes[0], [])
    assert pressed.ran == [["kde-open", "/run/media/player/GPARTED"]] and pressed.windows == [], "the notice alone changes nothing"
    ((title, text, button),) = pressed.offers
    assert title == "“GPARTED” is a boot drive" and "1.0 GB of this 32 GB USB drive" in text and button == "Erase and Set Up…"
    pressed.answer = True
    m.open_(None, drive, drive.volumes[0], [])
    assert pressed.windows == [("ask",)], "the button asks first"


@pytest.mark.parametrize("size, kind, outside, files", [(30 * GB, EFI, True, []), (GB, DATA, True, []), (GB, EFI, False, []), (GB, EFI, True, ["/tmp/a b.txt", "/tmp/c"])])
def test_nothing_is_offered_for_any_other_drive_or_when_files_are_dropped(m, udisks, pressed, size, kind, outside, files):
    udisks.disk("sdb", outside=outside)
    udisks.part("sdb", 1, size=size, kind=kind, outside=outside)
    drive = udisks.all()["sdb"]
    m.open_(None, drive, drive.volumes[0], files)
    assert pressed.offers == pressed.windows == []
    assert (pressed.ran, pressed.copied) == (([], [(files, "/run/media/player/GPARTED")]) if files else ([["kde-open", "/run/media/player/GPARTED"]], []))
    pressed.reason = "Why."
    m.open_(None, drive, drive.volumes[0], files)
    assert pressed.windows == [("not copied", drive.volumes[0].name, "Why.")] * bool(files)
    assert m.says("not copied", drive, "A", "Why.")["title"] == "Not everything was copied to “A”"


def test_what_did_not_get_onto_the_drive_is_said(m, kde, tmp_path, monkeypatch):
    """kioclient asks about a name that is taken. When a drive is full it only ends, and nobody was told that the film isn't there."""
    drive, film, folder = tmp_path / "a drive", tmp_path / "a b.mkv", tmp_path / "Photos"
    for x in drive, folder / "2025":
        x.mkdir(parents=True)
    film.write_text("x" * 3000)
    (folder / "2025/1.jpg").write_text("x" * 5000)
    m.MOUNTS.write_text(mounted("8:17", str(drive).replace(" ", "\\040"), "/dev/sdb1").replace(" - ext4", " - vfat"))
    room = types.SimpleNamespace(f_bavail=4, f_frsize=1000)
    monkeypatch.setattr(m.os, "statvfs", lambda at: room)
    monkeypatch.setattr(m.GLib, "format_size", lambda n: f"{n} bytes")
    files = [str(film), str(folder)]
    assert m.copied(files, str(drive)) == "" and kde.ran == [["kioclient", "--interactive", "copy", film.as_uri(), folder.as_uri(), drive.as_uri()]] and "%20" in film.as_uri()
    kde.code = 1
    assert m.copied(files, str(drive)) == "That's 8000 bytes, and 4000 bytes was free on the drive."
    room.f_bavail = 10**9
    assert m.copied(files, str(drive)) == "“a b.mkv” and 1 more isn't there. Copy them again."
    (drive / "Photos").mkdir()
    assert m.copied(files, str(drive)) == "“a b.mkv” isn't there. Copy it again."
    (drive / "a b.mkv").touch()
    assert m.copied(files, str(drive)) == "", "the person said no to the question whether it may be replaced"
    with film.open("wb") as f:
        f.truncate(2**32)
    assert "“a b.mkv” is larger than 4 GB" in m.copied(files, str(drive)) and "FAT32" in m.copied(files, str(drive))
    m.MOUNTS.write_text(m.MOUNTS.read_text().replace("vfat", "exfat"))
    assert m.copied(files, str(drive)) == ""
    monkeypatch.setattr(m.os, "statvfs", lambda at: (_ for _ in ()).throw(OSError(5, "Input/output error")))
    assert m.copied(files, str(drive)).startswith("It doesn't answer anymore")


class Notices:
    """The desktop's program for notices. `script` is what happens while one is shown."""
    def __init__(self, m, monkeypatch):
        self.sent, self.closed, self.hears, self.script, self.ends, self.limits = [], [], None, lambda: None, 0, []
        seen = self
        class Loop:
            def run(self):
                seen.script()
                assert seen.ends or seen.limits, "it would wait forever"
            def quit(self):
                seen.ends += 1
        monkeypatch.setattr(m.GLib, "MainLoop", Loop, raising=False)
        monkeypatch.setattr(m.GLib, "timeout_add", lambda ms, what: seen.limits.append(ms), raising=False)
        monkeypatch.setattr(m.Gio, "BusType", types.SimpleNamespace(SESSION="session"), raising=False)
        monkeypatch.setattr(m.Gio, "bus_get_sync", lambda which: self, raising=False)

    def signal_subscribe(self, _from, _face, _what, _path, _first, _flags, hears):
        self.hears = hears

    def call_sync(self, _to, _path, _face, method, given, *_):
        (self.sent if method == "Notify" else self.closed).append(given)
        return types.SimpleNamespace(unpack=lambda: (7,))

    def says(self, what, *given):
        self.hears(None, "", "", "", what, types.SimpleNamespace(unpack=lambda: given))


def test_the_notice_comes_once_and_its_button_works_for_as_long_as_it_is_there(m, udisks, monkeypatch):
    udisks.disk("sdb")
    Sys(m).disk("sdb")
    drive, notices = udisks.all()["sdb"], Notices(m, monkeypatch)
    monkeypatch.delenv("XDG_ACTIVATION_TOKEN", raising=False)
    def pressed():
        notices.says("ActionInvoked", 6, "do")
        notices.says("NotificationClosed", 6, 1)
        assert not notices.ends, "another program's"
        notices.says("ActivationToken", 7, "token")
        assert not notices.ends
        notices.says("ActionInvoked", 7, "do")
    notices.script = pressed
    assert m.offered(drive, "Title", "a < b", "Do It…") is True and notices.ends == 1 and notices.closed == []
    ((name, _, sign, title, text, buttons, hints, time),) = notices.sent
    assert (name, sign, title, text, buttons, time) == ("Drives", "tgos-drive-usb", "Title", "a &lt; b", ["do", "Do It…"], 30000)
    assert hints["transient"] is True and hints["desktop-entry"] == "org.tgos.drives", "in the list of old notices its button would do nothing"
    assert m.os.environ["XDG_ACTIVATION_TOKEN"] == "token", "without it the window can stay behind the others"
    assert notices.limits[0] >= 300000, "under the pointer it stays for longer than its half minute, and its button was gone by then"
    assert m.offered(drive, "Title", "text", "Do It…") is False and len(notices.sent) == 1, "once for each time that it is plugged in"
    drive.turn += 1
    notices.script = lambda: notices.says("NotificationClosed", 7, 1)
    assert m.offered(drive, "Title", "text", "Do It…") is False and len(notices.sent) == 2
    drive.turn += 1
    notices.script, notices.closed = lambda: None, []
    assert m.offered(drive, "Title", "text", "Do It…") is False and notices.closed == [(7,)], "after the longest time it goes, and doesn't stay with a button that does nothing"
    drive.turn += 1
    monkeypatch.setattr(m.Gio, "bus_get_sync", lambda which: (_ for _ in ()).throw(GError("no bus")))
    assert m.offered(drive, "Title", "text", "Do It…") is False


def test_what_does_not_open_says_why_and_a_password_that_nobody_gives_is_no_fault(m, udisks, pressed, monkeypatch):
    udisks.disk("sdb")
    m.open_(None, udisks.all()["sdb"], None, [])
    assert pressed.windows == [("nothing",)] and pressed.ran == []
    udisks.part("sdb", 1, IdLabel="Photos")
    drive = udisks.all()["sdb"]
    pressed.folder = ""
    assert m.open_(None, drive, drive.volumes[0], []) == 1 and len(pressed.windows) == 1 and pressed.ran == []
    def broken(bus, drive, volume):
        raise ValueError("Why.")
    monkeypatch.setattr(m, "mount", broken)
    m.open_(None, drive, drive.volumes[0], [])
    assert pressed.windows[1:] == [("failed", "Photos", "Why.", drive.volumes[0].path)] and pressed.ran == []


@pytest.mark.parametrize("name, parts, page", [
    ("a photo stick whose first sector is gone", [{"fs": ""}], "unreadable"),
    ("the disk of a NAS", [{"fs": "linux_raid_member", "opens": False, "IdUsage": "raid"}], "unreadable"),
    ("only what Windows starts and repairs itself with", [{"size": GB // 10, "HintIgnore": True}, {"size": GB // 2, "HintIgnore": True}], "hidden"),
    ("a new one", [], "nothing"),
])
def test_a_drive_that_may_hold_files_is_never_called_empty(m, udisks, pressed, name, parts, page):
    udisks.disk("sdb")
    for number, more in enumerate(parts, 1):
        udisks.part("sdb", number, **more)
    drive = udisks.all()["sdb"]
    m.open_(None, *m.find({"sdb": drive}, "sdb"), [])
    assert pressed.windows == [(page,)]
    said = m.says(page, drive)
    words = f"{said['title']} {said['text']}"
    if page == "unreadable":
        assert "Files may still be on it" in words and "right-click its icon to erase it" in words and said["main"] is None and not re.search("(?i)empty|no files", words), words
        assert ("group of drives" in words) == bool(drive.joined)
    else:
        assert said["main"] == ("Erase and Set Up…", "ask")
    assert page != "nothing" or "If files should be on it" in words


def test_the_longest_words_fit_into_a_notice_and_are_everyday_ones(m, udisks, pressed):
    """95 characters of a title and 280 of a text is what Plasma shows beside an icon (E-760)."""
    udisks.disk("sdb", words="999.9 GB USB")
    udisks.part("sdb", 1, size=GB, kind=EFI, IdLabel="W" * 90)
    drive = udisks.all()["sdb"]
    m.open_(None, drive, drive.volumes[0], [])
    ((title, text, _),) = pressed.offers
    assert len(title) <= 95 and len(text) <= 280
    pages = [m.says(x, drive, "", "Why.") for x in ("ask", "nothing", "unreadable", "hidden", "failed", "in use", "ejecting", "out", "early", "lost", "not copied", "refused", "working", "not done", "kept")] + [m.says("gone", None)]
    for words in (title, text, m.ANOTHER, m.HELD, m.OURS, *(x[k] for x in pages for k in ("title", "text")), *(means for _, means in m.REASONS)):
        assert not re.search(r"(?i)\b(is|are|was|does|do|has) not\b|\bcannot\b|\b(it|that) is\b", words), words


def test_what_uses_a_drive_is_named(m, udisks, tmp_path):
    (folder := tmp_path / "stick").mkdir()
    udisks.disk("sdb")
    udisks.part("sdb", 1, at=[str(folder)])
    with subprocess.Popen(["sleep", "60"], cwd=folder) as used:
        try:
            assert m.users_of([str(folder)]) == ["sleep"] and m.users_of([str(tmp_path / "sti")]) == []
            assert m.still_used(udisks.all()["sdb"]) == "sleep has files on it open. Close it and try again."
        finally:
            used.kill()
    assert m.still_used(udisks.all()["sdb"]) == f"It's mounted as {folder}, and your account can't close that.", "somebody did that by hand"
    udisks.part("sdb", 1, at=["/run/media/player/A"])
    assert m.still_used(udisks.all()["sdb"]).startswith("A program has files on it open")
    udisks.part("sdb", 1)
    assert "program" not in m.still_used(udisks.all()["sdb"]), "nothing is open: there is no program to close"
    system = Sys(m)
    system.disk("sdb")
    system.on_top("dm-0", "sdb1")
    assert m.still_used(udisks.all()["sdb"]) == m.HELD


def test_a_program_whose_name_is_cut_in_the_middle_of_a_letter_is_named(m, tmp_path):
    """The kernel keeps 15 bytes of it. “Eject” ended without a window, and “Erase” said that everything may be gone."""
    name = "Фотоальбом-просмотр"
    (tmp_path / name).symlink_to("/bin/sleep")
    (folder := tmp_path / "stick").mkdir()
    with subprocess.Popen([tmp_path / name, "60"], cwd=folder) as used:
        try:
            if (Path("/proc") / str(used.pid) / "comm").read_bytes().startswith("Ф".encode()):
                assert m.users_of([str(folder)]) == ["Фотоаль"]
            else:
                pytest.skip("this sleep names itself")
        finally:
            used.kill()


def test_a_drive_that_is_built_in_is_never_ejected(m, udisks):
    udisks.disk("sda", outside=False)
    assert m.eject(None, udisks.all()["sda"]) == 1 and udisks.asked == []


def test_a_stick_is_ejected_and_a_hard_disk_stops_turning_and_the_icon_goes(m, udisks, desk):
    a_stick(udisks, "sdb", "A", "1")
    a_stick(udisks, "sdc", "C", "3", stick=False)
    a_stick(udisks, "sdbb", "BB", "4")
    desk.look()
    assert m.eject(None, udisks.all()["sdb"]) == 0 and m.eject(None, udisks.all()["sdc"]) == 0
    assert [x[:2] for x in udisks.asked] == [("Eject", "sdb"), ("PowerOff", "sdc")] and desk.icons() == [("BB", "/dev/sdbb1")]
    desk.look()
    assert desk.icons() == [("BB", "/dev/sdbb1")], "the card is still in its slot"
    desk.watch = desk.session()
    desk.look()
    assert len(desk.icons()) == 3, "nobody threw the icon away: after the next sign-in it is there again"


def closes(udisks, *stay):
    """What “unmount” of KDE does to the volume that it is called for."""
    def do(command):
        name = command[2].rsplit("/", 1)[1]
        if command[:2] == ["solid-hardware6", "unmount"] and name not in stay:
            udisks.faces(name)[f"{U}.Filesystem"]["MountPoints"] = []
    return do


def test_every_volume_is_closed_before_the_power_goes(m, udisks, kde, desk):
    udisks.disk("sdb", stick=False)
    udisks.part("sdb", 1, IdLabel="A", at=["/run/media/player/A"])
    udisks.part("sdb", 2, IdLabel="B", at=["/run/media/player/B"])
    udisks.part("sdb", 3, fs="crypto_LUKS")
    udisks.unlocked("sdb3", "dm-0")
    desk.look()
    stay = ["sdb2"]
    kde.does = lambda: closes(udisks, *stay)(kde.ran[-1])
    assert m.put_out(None, udisks.all()["sdb"]) == ("in use", "A program has files on it open. Close it and try again.")
    assert [x[0] for x in udisks.asked] == ["Lock"] and len(desk.names()) == 3, "one of two is still open: the drive goes on, and its icon stays"
    stay.clear()
    assert m.put_out(None, udisks.all()["sdb"]) == ("", "") and [x[:2] for x in udisks.asked[1:]] == [("PowerOff", "sdb")] and desk.names() == []


def test_a_second_press_on_eject_waits_until_everything_is_written(m, udisks, kde, desk):
    """The kernel takes the stick off its list first and writes what is left to it then. The second press ended at once, took the icon away, and what was not yet written was lost."""
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="A")
    desk.look()
    udisks.job("filesystem-unmount", "sdb1")
    waited = []
    udisks.looks = [lambda: waited.append(udisks.asked[:] + desk.names())] * 5 + [lambda: udisks.objects.pop(f"{TOP}/jobs/1")]
    name = desk.names()
    assert m.put_out(None, udisks.all()["sdb"]) == ("", "")
    assert waited == [name] * 5 and [x[0] for x in udisks.asked] == ["Eject"]
    udisks.job("ata-smart-selftest", "sdb")
    udisks.looks = [lambda: None] * 9 + [lambda: pytest.fail("it waits for a test that takes hours")]
    assert m.put_out(None, udisks.all()["sdb"]) == ("", "")


@pytest.mark.parametrize("said, stays", [
    ("Error opening /dev/sdb for fsync: Device or resource busy", True), ("Cannot eject drive in use: Device /dev/sdb1 is mounted", True),
    ("A drive that is part of the same device is in use: Device /dev/sdc1 is mounted", False), ("Error ejecting: unable to eject, last error: Inappropriate ioctl for device", False)])
def test_an_icon_only_goes_when_the_drive_can_go(m, udisks, kde, desk, said, stays):
    udisks.disk("sdb", stick=False)
    udisks.part("sdb", 1, IdLabel="A")
    desk.look()
    udisks.fails["PowerOff"] = said
    page, reason = m.put_out(None, udisks.all()["sdb"])
    assert (page == "in use") == bool(reason) == stays == bool(desk.names()) and "program" not in reason


def test_what_no_list_shows_is_closed_too(m, udisks, kde, desk):
    """Bazzite mounts everything on a card, also a start partition. The card could neither be ejected nor erased, ever: “Something still uses it.”"""
    Sys(m).disk("mmcblk0", type="SD", parts=2)
    udisks.disk("mmcblk0", words="64 GB SD")
    udisks.part("mmcblk0", 1, IdLabel="Ventoy", at=["/run/media/player/Ventoy"])
    udisks.part("mmcblk0", 2, IdLabel="VTOYEFI", HintIgnore=True, kind=EFI, size=GB // 30, at=["/run/media/player/VTOYEFI"])
    drive = udisks.all()["mmcblk0"]
    assert [v.name for v in drive.volumes] == ["Ventoy"] and len(m.marks(udisks.all())) == 1
    kde.does = lambda: closes(udisks)(kde.ran[-1])
    assert m.put_out(None, drive) == ("", "") and [x[:2] for x in udisks.asked] == [("Unmount", "mmcblk0p2"), ("Eject", "mmcblk0")] and [x[2][-9:] for x in kde.ran] == ["mmcblk0p1"]
    udisks.asked.clear()
    udisks.faces("mmcblk0p2")[f"{U}.Filesystem"]["MountPoints"] = [b"/run/media/player/VTOYEFI\0"]
    assert m.ready(None, udisks.all()["mmcblk0"]).device == "mmcblk0" and [x[:2] for x in udisks.asked] == [("Unmount", "mmcblk0p2")]
    udisks.faces("mmcblk0p2")[f"{U}.Filesystem"]["MountPoints"] = [b"/run/media/player/VTOYEFI\0"]
    udisks.fails["Unmount"] = "target is busy"
    assert m.put_out(None, udisks.all()["mmcblk0"]) == ("in use", "A program has files on it open. Close it and try again.")


def test_it_can_be_taken_out_only_when_everything_is_on_it(m, udisks, kde, desk, monkeypatch):
    """udisks and KDE say nothing of files that got lost on the way, and “Everything is written” stood there. The person deletes the originals then."""
    system = Sys(m)
    system.disk("sdb")
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="Photos", at=["/run/media/player/Photos"])
    desk.look()
    kde.does, looked = (lambda: closes(udisks)(kde.ran[-1])), []
    monkeypatch.setattr(m, "on_it", lambda folder: looked.append((folder, len(kde.ran))) or len(looked) > 1)
    drive = udisks.all()["sdb"]
    assert m.put_out(None, drive) == ("lost", "") and kde.ran == udisks.asked == [] and len(desk.names()) == 1
    said = m.says("lost", drive)
    assert said["title"] == "“Photos” didn't take every file" and "before you delete them" in said["text"] and said["main"] == ("Eject", "eject")
    assert m.put_out(None, drive) == ("", "") and looked == [("/run/media/player/Photos", 0)] * 2, "it asks before anything is closed, and the next press ejects it"
    udisks.faces("sdb1")[f"{U}.Filesystem"]["MountPoints"] = [b"/run/media/player/Photos\0"]
    monkeypatch.setattr(m, "on_it", lambda folder: system.turn("sdb"))
    assert m.put_out(None, udisks.all()["sdb"]) == ("early", "") and "taken out too early" in m.says("early", drive)["title"]
    monkeypatch.setattr(m, "on_it", lambda folder: True)
    udisks.fails["Eject"] = "Error syncing /dev/sdb: Input/output error"
    assert m.put_out(None, udisks.all()["sdb"]) == ("lost", "")


def test_whether_everything_arrived_is_the_kernels_word(m, tmp_path, monkeypatch):
    synced = []
    monkeypatch.setattr(m.ctypes, "CDLL", lambda _: types.SimpleNamespace(syncfs=lambda at: synced.append(os.readlink(f"/proc/self/fd/{at}")) or answer))
    answer = 0
    assert m.on_it(str(tmp_path)) is True and synced == [str(tmp_path)]
    answer = -1
    assert m.on_it(str(tmp_path)) is False
    assert m.on_it(str(tmp_path / "closed by now")) is True
    monkeypatch.setattr(m.os, "open", lambda *_: (_ for _ in ()).throw(OSError(5, "Input/output error")))
    assert m.on_it(str(tmp_path)) is False


def test_eject_goes_by_what_is_there_now(m, udisks, kde):
    """The window “is still in use” can be there for a long time."""
    system = Sys(m)
    system.disk("sdb", parts=2)
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="A", at=["/run/media/player/A"])
    udisks.part("sdb", 2, IdLabel="B")
    old = udisks.all()["sdb"]
    udisks.part("sdb", 1, IdLabel="A")
    udisks.part("sdb", 2, IdLabel="B", at=["/run/media/player/B"])
    kde.does = lambda: closes(udisks)(kde.ran[-1])
    assert m.put_out(None, old) == ("", "") and [x[2][-4:] for x in kde.ran] == ["sdb2"]
    kde.ran.clear()
    for goes in lambda: system.turn("sdb"), lambda: udisks.pull("sdb"):
        goes()
        page, reason = m.put_out(None, old)
        assert page == "gone" and "If it wasn't ejected first" in reason and kde.ran == [], "it was open, and nobody knows how it was closed"
        said = m.says(page, old, "", reason)
        assert said["title"] == "This drive isn't there" and said["text"] == reason and said["main"] is None


@pytest.mark.parametrize("at", ["/", "/sysroot", "/etc", "/var/home", "/boot/efi"])
def test_the_drive_that_tgos_runs_from_has_no_icon_and_is_not_closed(m, udisks, kde, at):
    """TGOS on a USB disk: “Eject” unmounted its folders one by one, with the administrator's password."""
    udisks.disk("sdb", stick=False)
    udisks.part("sdb", 1, IdLabel="tgos", at=[at], HintIgnore=at == "/boot/efi")
    udisks.part("sdb", 2, IdLabel="Games", at=["/run/media/player/Games"])
    drive = udisks.all()["sdb"]
    assert m.marks(udisks.all()) == {} and m.put_out(None, drive) == ("in use", "TGOS runs from it.") and kde.ran == udisks.asked == []


def test_when_udisks_ends_in_the_middle_the_icon_stays(m, udisks, kde, desk):
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="A", at=["/run/media/player/A"])
    desk.look()
    m.ask = lambda bus: (_ for _ in ()).throw(GError("Message recipient disconnected from message bus without replying")) if kde.ran else udisks.objects
    page, reason = m.put_out(None, udisks.all()["sdb"])
    assert page == "in use" and reason and len(desk.names()) == 1


def test_udisks_is_asked_without_a_question_for_a_password_and_without_an_end(m, tmp_path):
    """An erased drive of 4 TB takes longer than the 25 seconds that the bus waits by itself."""
    fresh = importlib.util.module_from_spec(m.__spec__)
    m.__spec__.loader.exec_module(fresh)
    asked = []
    bus = types.SimpleNamespace(call_sync=lambda *args: asked.append(args) or types.SimpleNamespace(unpack=lambda: ("/new",)))
    fresh.call(bus, "/x", "Filesystem", "Unmount")
    assert fresh.call(bus, "/x", "Block", "Format", "(sa{sv})", "dos", {}, answer="(o)") == ("/new",)
    for (to, path, face, method, given, _, _, wait, _), (name, what) in zip(asked, (("Filesystem", ({},)), ("Block", ("dos", {})))):
        assert (to, path, face, wait) == (U, "/x", f"{U}.{name}", 2**31 - 1) and given[-1] == {"auth.no_user_interaction": True} and given[:-1] == what[:-1]


def test_a_drive_with_a_running_raid_is_not_ejected_under_it(m, udisks, kde):
    system = Sys(m)
    system.disk("sdb")
    system.on_top("md0", "sdb1")
    udisks.disk("sdb")
    udisks.part("sdb", 1, fs="linux_raid_member", opens=False)
    assert m.put_out(None, udisks.all()["sdb"]) == ("in use", m.HELD) and udisks.asked == []


def test_ejecting_has_a_window_as_soon_as_it_takes_longer(m, udisks, monkeypatch):
    udisks.disk("sdb")
    shown, answer = [], {"slow": False, "says": ("", "")}
    def put_out(bus, drive):
        if answer["slow"]:
            raise concurrent.futures.TimeoutError
        return answer["says"]
    class Work:
        def __init__(self, what, *args):
            self.result = lambda seconds=None: what(*args)
    monkeypatch.setattr(m, "later", Work)
    monkeypatch.setattr(m, "put_out", put_out)
    monkeypatch.setattr(m, "window", lambda bus, drive, page, name="", reason="", work=None: shown.append((page, reason, bool(work))) or 0)
    drive = udisks.all()["sdb"]
    assert m.eject(None, drive) == 0 and shown == []
    answer["says"] = "in use", "Why."
    m.eject(None, drive)
    answer["slow"] = True
    m.eject(None, drive)
    answer.pop("slow")
    m.eject(None, drive)
    assert shown == [("in use", "Why.", False), ("ejecting", "", True), ("ejecting", "", True)], "the window also says it when the work ended in an error"
    assert "being written" in m.says("ejecting", drive)["text"] and "Leave the 32 GB USB drive plugged in" in m.says("ejecting", drive)["text"]


# --- erase ---------------------------------------------------------------------------------------------------------------------------------
class Sys:
    def __init__(self, m):
        self.m, self.minor = m, 0

    def disk(self, name, on="pci0000:00/usb2/2-3/host6/block", parts=1, type=""):
        disk = self.m.SYS / "devices" / on / name
        for path in disk, *(disk / f"{name}{'p' if name[-1].isdigit() else ''}{i + 1}" for i in range(parts)):
            (path / "holders").mkdir(parents=True)
            self.minor += 1
            (path / "dev").write_text(f"8:{self.minor}\n")
            if path == disk:
                (path / "diskseq").write_text(f"{100 + self.minor}\n")
            else:
                (path / "partition").write_text("1\n")
            (self.m.SYS / "class/block" / path.name).symlink_to(path)
        if type:
            (disk / "device").mkdir()
            (disk / "device/type").write_text(type + "\n")

    def turn(self, name):
        """Another one was plugged in."""
        file = self.m.SYS / "class/block" / name / "diskseq"
        file.write_text(f"{int(file.read_text()) + 1}\n")

    def on_top(self, name, of, parts=0):
        self.disk(name, "virtual/block", parts)
        (self.m.SYS / "class/block" / of / "holders" / name).symlink_to(self.m.SYS / "class/block" / name)

    def number(self, name):
        return (self.m.SYS / "class/block" / name / "dev").read_text().strip()


def mounted(number, at, source):
    return f"30 1 {number} / {at} rw,relatime shared:1 - ext4 {source} rw\n"


HERE = "/dev/sdb1"


@pytest.mark.parametrize("name, uses, why", [
    ("a stick", lambda m, s: s.disk("sdb"), ""),
    ("a built-in drive", lambda m, s: s.disk("sdb", "pci0000:00/ata1/host0/block"), "built into"),
    ("a built-in drive in a folder that has usb in its name", lambda m, s: s.disk("sdb", "pci0000:00/usbish2/ata1/block"), "built into"),
    ("nothing known of it", lambda m, s: None, "can't tell"),
    ("the kernel has no number for it", lambda m, s: (s.disk("sdb"), (m.SYS / "class/block/sdb/diskseq").unlink()), "can't tell"),
    ("the person has it open", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/run/media/player/A", HERE))), ""),
    ("somebody else has it open", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/run/media/other/A", HERE))), "Another account"),
    ("somebody whose name begins alike", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/run/media/player2/A", HERE))), "Another account"),
    ("the person mounted it by hand", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/var/mnt/my\\040stick", HERE))), "in use as /var/mnt/my stick"),
    ("in a folder of the person", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/var/home/player/stick", HERE))), "in use as /var/home/player/stick"),
    ("a home folder is on it", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/var/home/player", HERE))), "TGOS runs from it"),
    ("the system starts from it", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/boot", HERE))), "TGOS runs from it"),
    ("the system runs from it", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted("0:33", "/", HERE))), "TGOS runs from it"),
    ("the system's btrfs is on it", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted("0:33", "/var", HERE))), "TGOS runs from it"),
    ("the system is in an encrypted part of it", lambda m, s: (s.disk("sdb"), s.on_top("dm-0", "sdb1"), m.MOUNTS.write_text(mounted(s.number("dm-0"), "/", "/dev/mapper/luks"))), "TGOS runs from it"),
    ("and in LVM behind that", lambda m, s: (s.disk("sdb"), s.on_top("dm-0", "sdb1"), s.on_top("dm-1", "dm-0"), m.MOUNTS.write_text(mounted(s.number("dm-1"), "/", "/dev/mapper/lv"))), "TGOS runs from it"),
    ("and in Btrfs behind that, whose number no device has", lambda m, s: (s.disk("sdb"), s.on_top("dm-0", "sdb1"), (m.SYS / "luks-1").symlink_to(m.SYS / "class/block/dm-0"),
                                                                          m.MOUNTS.write_text(mounted("0:33", "/sysroot", "/dev/mapper/luks-1"))), "TGOS runs from it"),
    ("in a partition of a RAID", lambda m, s: (s.disk("sdb"), s.on_top("md0", "sdb1", parts=1), m.MOUNTS.write_text(mounted(s.number("md0p1"), "/var/home", "/dev/md0p1"))), "TGOS runs from it"),
    ("swap is on it", lambda m, s: (s.disk("sdb"), m.SWAPS.write_text("Filename\n/dev/sdb1 partition 1 0 -2\n")), "swap"),
    ("a file system goes on over a second drive", lambda m, s: (s.disk("sdb"), [(m.SYS / "fs/btrfs/x/devices" / d).mkdir(parents=True) for d in ("sdb1", "sda3")]), "together with other drives"),
    ("a btrfs of its own", lambda m, s: (s.disk("sdb"), (m.SYS / "fs/btrfs/x/devices/sdb1").mkdir(parents=True)), ""),
    ("a folder of another drive with a name in an old character set", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_bytes(b"30 1 0:77 / /mnt/b\xfc\xe2\x80\xa8ro rw - cifs //nas/b\xfcro rw\n")), ""),
    ("a list that ends in the middle", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text("30 1 0:77 / /mnt rw\n")), "can't tell"),
    ("no list", lambda m, s: (s.disk("sdb"), m.MOUNTS.unlink()), "can't tell"),
])
def test_what_the_system_uses_is_known(m, udisks, monkeypatch, name, uses, why):
    uses(m, Sys(m))
    real = os.path.realpath
    monkeypatch.setattr(m.os.path, "realpath", lambda x: "/dev/dm-0" if str(x) == "/dev/mapper/luks-1" else real(x))
    udisks.disk("sdb")
    udisks.part("sdb", 1)
    said = m.taken(udisks.all()["sdb"])
    assert why in said and bool(why) == bool(said), said


def test_a_card_can_be_erased_and_the_built_in_chip_of_a_handheld_cannot(m, udisks):
    for name, type in ("mmcblk0", "SD"), ("mmcblk1", "MMC"):
        Sys(m).disk(name, f"pci0000:00/mmc_host/{name}/block", type=type)
        udisks.disk(name)
    assert [bool(m.taken(udisks.all()[x])) for x in ("mmcblk0", "mmcblk1")] == [False, True]


def test_a_drive_that_fstab_names_is_the_systems(m, udisks):
    system = Sys(m)
    system.disk("sdb")
    system.on_top("dm-0", "sdb1")
    udisks.disk("sdb")
    udisks.part("sdb", 1, Configuration=[("fstab", {})])
    assert "/etc/fstab" in m.taken(udisks.all()["sdb"])
    udisks.part("sdb", 1, fs="crypto_LUKS")
    udisks.unlocked("sdb1", "dm-0")
    assert m.taken(udisks.all()["sdb"]) == ""
    udisks.unlocked("sdb1", "dm-0", Configuration=[("fstab", {})])
    assert "/etc/fstab" in m.taken(udisks.all()["sdb"]), "the line can be for what is inside of an encrypted one"


@pytest.mark.parametrize("size, table", [(32 * GB, "dos"), (4000 * GB, "gpt")])
def test_erasing_closes_the_drive_and_leaves_one_empty_partition(m, udisks, monkeypatch, size, table):
    system = Sys(m)
    system.disk("sdb", parts=2)
    system.on_top("dm-0", "sdb2")
    udisks.disk("sdb", size=size)
    udisks.part("sdb", 1, kind=EFI, at=["/run/media/player/A"])
    udisks.part("sdb", 2, fs="crypto_LUKS")
    udisks.unlocked("sdb2", "dm-0", at=["/run/media/player/Safe"])
    udisks.after["Lock"] = (m.SYS / "class/block/sdb2/holders/dm-0").unlink
    monkeypatch.setattr(m, "mount", lambda bus, drive, volume: f"mounted {volume.path}")
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: pytest.fail("KDE's own way turns the drive off after closing it"))
    assert m.set_up(None, udisks.all()["sdb"]) == f"mounted {TOP}/block_devices/sdb1"
    assert udisks.asked == [("Unmount", "sdb1"), ("Unmount", "dm-0"), ("Lock", "sdb2"), ("Format", "sdb", table, {}),
                            ("CreatePartitionAndFormat", "sdb", 2**20, 0, "", "", {}, "exfat", {"update-partition-type": True})], "“tear-down” would ask for an administrator's password, and nobody could erase anything"


def change(udisks, system):
    """What can happen to a drive while somebody reads the question."""
    block = udisks.faces("sdb")[f"{U}.Block"]
    return {
        "another stick of the same make has its place": lambda: system.turn("sdb"), "it was taken out": udisks.objects.clear, "another size": lambda: block.update(Size=block["Size"] + 512),
        "it was erased in another window": lambda: udisks.faces("sdb1")[f"{U}.Block"].update(IdUUID="new"), "a partition more": lambda: udisks.part("sdb", 2), "a partition less": lambda: udisks.pull("sdb1"),
    }


@pytest.mark.parametrize("what", ["another stick of the same make has its place", "it was taken out", "another size", "it was erased in another window", "a partition more", "a partition less"])
@pytest.mark.parametrize("when", ["while the question is there", "while it is closed"])
def test_erasing_stops_when_the_drive_is_not_the_one_that_was_asked_about(m, udisks, what, when):
    system = Sys(m)
    system.disk("sdb", parts=2)
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdUUID="old", at=["/run/media/player/A"])
    asked_about = udisks.all()["sdb"]
    if when == "while the question is there":
        change(udisks, system)[what]()
    else:
        udisks.after["Unmount"] = change(udisks, system)[what]
    with pytest.raises(m.Kept, match="It was taken out, or something on it has changed since"):
        m.set_up(None, asked_about)
    assert [x[0] for x in udisks.asked] == ["Unmount"] * (when != "while the question is there")


def test_erasing_never_starts_on_a_drive_of_the_system_or_a_busy_one(m, udisks):
    system = Sys(m)
    system.disk("sdb")
    udisks.disk("sdb")
    udisks.part("sdb", 1)
    asked_about = udisks.all()["sdb"]
    udisks.faces("sdb1")[f"{U}.Block"]["Configuration"] = [("crypttab", {})]          # since the question
    with pytest.raises(m.Kept, match="/etc/crypttab"):
        m.set_up(None, asked_about)
    assert udisks.asked == []
    udisks.faces("sdb1")[f"{U}.Block"]["Configuration"] = []
    udisks.faces("sdb1")[f"{U}.Filesystem"]["MountPoints"] = [b"/run/media/player/A\0"]
    udisks.fails["Unmount"] = "Error unmounting /dev/sdb1: target is busy"
    with pytest.raises(m.Kept, match="has files on it open"):
        m.set_up(None, asked_about)
    assert [x[0] for x in udisks.asked] == ["Unmount"], "nothing is written while it is open"
    udisks.faces("sdb1")[f"{U}.Filesystem"]["MountPoints"] = []
    udisks.asked.clear()
    for udisks.fails["Format"], means in (("Error wiping device: Failed to open the device '/dev/sdb': Device or resource busy", "Something still uses it"), ("Not authorized to perform operation", "Your account may not")):
        with pytest.raises(m.Kept, match=means):
            m.set_up(None, asked_about)
    system.on_top("dm-0", "sdb1")
    with pytest.raises(m.Kept, match="LVM or RAID volume that's active"):
        m.set_up(None, asked_about)
    assert [x[0] for x in udisks.asked] == ["Format", "Format"]


def test_an_old_raid_behind_the_table_needs_no_second_press(m, udisks, monkeypatch):
    Sys(m).disk("sdb")
    udisks.disk("sdb")
    monkeypatch.setattr(m, "mount", lambda bus, drive, volume: "/run/media/player/X")
    udisks.fails["Format"] = ["Error synchronizing after initial wipe: Timed out waiting for object"]
    calls = [True, False]
    def call(*args, **more):
        if args[3] == "Format" and not calls.pop(0):
            udisks.fails.clear()
        return Udisks.call(udisks, *args, **more)
    m.call = call
    assert m.set_up(None, udisks.all()["sdb"]) == "/run/media/player/X" and [x[0] for x in udisks.asked] == ["Format", "Format", "CreatePartitionAndFormat"]
    m.call = udisks.call
    udisks.fails["Format"] = "Error synchronizing after initial wipe: Timed out waiting for object"
    udisks.asked.clear()
    assert m.erase(None, udisks.all()["sdb"])[0] == "not done" and len(udisks.asked) == 2
    udisks.fails["Format"] = ["Error synchronizing after initial wipe: Timed out waiting for object", "Error wiping device: Device or resource busy"]
    page, reason = m.erase(None, udisks.all()["sdb"])
    assert page == "not done" and "still uses it" in reason, "the first try has written already"


def test_a_drive_that_was_not_touched_is_not_said_to_be_lost(m, udisks):
    Sys(m).disk("sdb")
    udisks.disk("sdb")
    drive = udisks.all()["sdb"]
    m.ask = lambda bus: (_ for _ in ()).throw(GError("Timeout was reached"))
    assert m.erase(None, drive) == ("kept", "Timeout was reached.") and udisks.asked == []


@pytest.mark.parametrize("method, said, page, reason", [
    ("Format", "Error wiping device: Input/output error", "not done", "It doesn't answer anymore."),
    ("CreatePartitionAndFormat", "Error creating file system: Command-line mkfs.exfat -n '' '/dev/sdb1' exited with non-zero exit status 1: stdout: 'x' stderr: 'write failed(errno : 5)'", "not done", "may be worn out."),
    ("Format", "Error wiping device: Operation not permitted", "not done", "may be worn out."),
    ("Format", "GDBus.Error:org.freedesktop.UDisks2.Error.NotAuthorizedCanObtain: Not authorized to perform operation", "kept", "Your account may not"),
])
def test_a_failure_is_said_in_plain_words(m, udisks, capsys, method, said, page, reason):
    Sys(m).disk("sdb")
    udisks.disk("sdb")
    udisks.fails[method] = said
    now = m.erase(None, udisks.all()["sdb"])
    assert now[0] == page and reason in now[1] and not re.search("exit status|mkfs|password|GDBus", now[1]) and said.split(": ", 1)[1][:30] in capsys.readouterr().err
    assert ("What was on it may be gone" in m.says(page, udisks.all()["sdb"], "", now[1])["text"]) == (page == "not done")


# --- the window ----------------------------------------------------------------------------------------------------------------------------
class Action:
    def __init__(self, name):
        self.name, self.enabled = name, True

    def connect(self, _signal, what):
        self.what = what

    def set_enabled(self, yes):
        self.enabled = yes


class View:
    """A page as small-window makes it: the words, and the row with its buttons at the end."""
    def __init__(self, title, text, main, other):
        self.title, self.text, self.main, self.other, self.sensitive = title, text, main, other, True
        self.buttons = [types.SimpleNamespace(word=b[0], step=b[1], look=b[2] if len(b) > 2 else "", grab_focus=lambda b=b: setattr(self, "focus", b[0])) for b in (other, main) if b]
        self.focus = None

    def get_last_child(self):
        return types.SimpleNamespace(get_first_child=lambda: self.buttons[0] if self.buttons else None)

    def set_sensitive(self, yes):
        self.sensitive = yes


class Pages(list):
    add_child = list.append
    shown = None

    def set_visible_child(self, view):
        self.shown = view

    def get_visible_child(self):
        return self.shown


@pytest.fixture
def screen(m, monkeypatch):
    """The window without GTK. Its pages are real, a press goes to the action of the button if that is enabled, `pass_()` is the time that goes by, and `work` is what later() was given."""
    now = types.SimpleNamespace(app=None, timers=[], idle=[], ran=[], work=None, script=lambda: None)

    class SmallWindow:
        def __init__(self, app, *_):
            self.pages, self.visible, self.gone, now.window = Pages(), False, False, self

        def connect(self, signal, what):
            assert signal == "close-request"
            self.closing = what

        def present(self):
            self.visible = True

        def set_visible(self, yes):
            self.visible = yes

        def get_visible(self):
            return self.visible

        def destroy(self):
            self.gone, self.visible = True, False

        def close(self):
            if not self.closing(self):
                self.destroy()

    class Application:
        def __init__(self, **_):
            now.app, self.actions = self, {}

        def add_action(self, action):
            self.actions[action.name] = action

        def run(self, _):
            self.do_activate()
            now.script()
            return 0

    def page():
        return now.window.pages.shown

    def press(word, view=None):
        """A click, on the page that is there or on one that fades out."""
        view = view or page()
        button, = [b for b in view.buttons if b.word == word]
        action = now.app.actions[button.step]
        if view.sensitive and action.enabled:
            action.what()

    def pass_():
        timers, now.timers = now.timers, []
        for what, *args in timers:
            what(*args)

    def finish(*result):
        """What works beside the window is through."""
        does, given, done = now.work
        future = types.SimpleNamespace(result=lambda: result or does(*given))
        for x in done:
            x(future)
        while now.idle:
            what, *args = now.idle.pop(0)
            what(*args)

    def later(what, *args):
        now.work = what, args, []
        return types.SimpleNamespace(add_done_callback=now.work[2].append)

    repo = sys.modules["gi.repository"]
    monkeypatch.setattr(repo, "Adw", types.SimpleNamespace(Application=Application, Spinner=lambda **_: "wheel"), raising=False)
    m.Gio.ApplicationFlags, m.Gio.SimpleAction = types.SimpleNamespace(NON_UNIQUE=1), types.SimpleNamespace(new=lambda name, _: Action(name))
    monkeypatch.setattr(m.GLib, "timeout_add", lambda ms, *what: now.timers.append(what) or len(now.timers), raising=False)
    monkeypatch.setattr(m.GLib, "idle_add", lambda *what: now.idle.append(what), raising=False)
    monkeypatch.setattr(m, "small_window", lambda: types.SimpleNamespace(SmallWindow=SmallWindow, page=lambda icon, title, text, main, other, wheel: (View(title, text, main, other), None)))
    monkeypatch.setattr(m, "later", later)
    monkeypatch.setattr(m.subprocess, "Popen", lambda argv, **_: now.ran.append(argv))
    now.page, now.press, now.pass_, now.finish, now.later = page, press, pass_, finish, later
    return now


@pytest.fixture
def stick(m, udisks):
    system = Sys(m)
    system.disk("sdb")
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="Photos", IdUUID="1111-AAAA")
    udisks.system = system
    return udisks


def opened(m, udisks, screen, page, script, **more):
    screen.script = script
    m.window(None, udisks.all().get("sdb"), page, **more)


def test_nothing_is_erased_before_the_question_was_there_and_answered(m, stick, screen):
    """A click on “Erase and Set Up…” or “Try Again” brought the question with the focus on “Erase”, so that Enter erased, and the second half of a double click erased as well."""
    def script():
        view = screen.page()
        assert view.title == "Erase “Photos”?" and view.focus == "Cancel" and [b.word for b in view.buttons] == ["Cancel", "Erase"]
        screen.press("Erase")
        assert screen.work is None, "nobody has read it yet"
        screen.pass_()
        screen.press("Erase")
        assert screen.work[0] is m.erase and screen.page().title == "Erasing…" and screen.page().buttons == []
        screen.finish("kept", "Why.")
        assert screen.page().title == "“Photos” wasn't erased" and "Why." in screen.page().text and screen.page().focus == "Close"
        screen.work, before = None, screen.page()
        screen.press("Try Again")
        assert not before.sensitive
        screen.press("Try Again", before)                            # a double click: the old page is still there while it fades out
        screen.press("Erase")
        screen.press("Erase", view)
        assert screen.work is None and screen.page().title == "Erase “Photos”?" and screen.page().focus == "Cancel"
        screen.press("Cancel")
        assert screen.window.gone and screen.work is None
    opened(m, stick, screen, "ask", script)
    assert stick.asked == []


@pytest.mark.parametrize("page", ["nothing", "hidden", "not done", "kept"])
def test_every_way_to_erasing_goes_through_the_question(m, stick, screen, page):
    def script():
        assert screen.page().focus == "Close"
        word, = [b.word for b in screen.page().buttons if b.step == "ask"]
        screen.press(word)
        assert screen.work is None and screen.page().title == "Erase “Photos”?" and screen.page().focus == "Cancel"
        screen.press("Erase")
        assert screen.work is None
    opened(m, stick, screen, page, script, reason="Why.")


def test_a_question_whose_page_is_gone_is_never_answered_by_an_old_timer(m, stick, screen):
    def script():
        screen.app.show("kept", "", "Why.")
        screen.pass_()
        assert not screen.app.actions["erase"].enabled
    opened(m, stick, screen, "ask", script)


def test_the_question_is_about_what_is_plugged_in_now(m, stick, screen):
    """After the drive was taken out and put back, “Try Again” asked about the old one forever."""
    def script():
        stick.system.turn("sdb")                                     # taken out and put back
        screen.pass_()
        screen.press("Erase")
        screen.finish()
        assert screen.page().title == "“Photos” wasn't erased" and "taken out" in screen.page().text and stick.asked == []
        screen.press("Try Again")
        screen.pass_()
        screen.press("Erase")
        assert screen.work[1][1].turn == stick.all()["sdb"].turn, "now it is this one"
        screen.finish("kept", "Why.")
        stick.faces("sdb1")[f"{U}.Block"]["IdLabel"] = "Taxes"
        screen.press("Try Again")
        assert screen.page().title == "Erase “Taxes”?"
        screen.app.show("kept", "", "Why.")
        stick.pull("sdb")
        screen.press("Try Again")
        assert screen.page().title == "This drive isn't there" and [b.word for b in screen.page().buttons] == ["Close"]
    opened(m, stick, screen, "ask", script)


def test_a_drive_that_may_not_be_erased_gets_no_question(m, stick, screen, monkeypatch):
    def refused(why):
        def script():
            assert screen.page().title == "This drive can't be erased" and why in screen.page().text and [b.word for b in screen.page().buttons] == ["Close"], screen.page().text
        return script
    m.MOUNTS.write_text(mounted("8:2", "/boot", "/dev/sdb1"))
    opened(m, stick, screen, "ask", refused("TGOS runs from it."))
    m.MOUNTS.write_text("")
    stick.faces("sdb")[f"{U}.Block"]["ReadOnly"] = True
    opened(m, stick, screen, "ask", refused("small switch"))
    drive = stick.all()["sdb"]
    m.ask = lambda bus: (_ for _ in ()).throw(GError("Timeout was reached"))
    screen.script = refused("Timeout was reached.")
    m.window(None, drive, "ask")


def test_closing_the_window_while_it_erases_hides_it_and_a_failure_brings_it_back(m, stick, screen):
    def until_erasing():
        screen.pass_()
        screen.press("Erase")
        screen.window.close()
        assert not screen.window.visible and not screen.window.gone, "it goes on out of sight"
    def fails():
        until_erasing()
        screen.finish("not done", "Why.")
        assert screen.window.visible and "isn't set up" in screen.page().title
        screen.press("Close")
        assert screen.window.gone
    opened(m, stick, screen, "ask", fails)
    def works():
        until_erasing()
        screen.finish("", "")
        assert screen.window.gone
    opened(m, stick, screen, "ask", works)


def test_the_window_answers_while_a_drive_is_ejected(m, stick, screen):
    def script():
        assert screen.page().title == "Ejecting…" and screen.page().buttons == [] and screen.window.visible
        screen.finish("in use", "sleep has files on it open.")
        assert screen.page().title == "“Photos” is still in use"
        screen.press("Eject")
        assert screen.work[0] is m.put_out and screen.page().title == "Ejecting…", "not in the window's own time: it stood still for as long as the stick wrote"
        screen.finish("", "")
        assert screen.page().title == "“Photos” can be taken out now" and not screen.window.gone
        screen.press("Close")
        assert screen.window.gone
    opened(m, stick, screen, "ejecting", script, work=screen.later(m.put_out, None, None))
    def hidden():
        screen.window.close()
        screen.finish("", "")
        assert screen.window.gone, "nobody looks at it anymore"
    opened(m, stick, screen, "ejecting", hidden, work=screen.later(m.put_out, None, None))


def test_an_error_of_our_own_has_a_page_with_a_button(m, stick, screen):
    """“Ejecting…” stayed for ever, without a button."""
    def fails(*_):
        raise UnicodeDecodeError("utf-8", b"\xd0", 0, 1, "unexpected end of data")
    def script():
        screen.finish()
        assert screen.page().title == "“Photos” is still in use" and m.OURS in screen.page().text and screen.page().focus == "Close"
    opened(m, stick, screen, "ejecting", script, work=screen.later(fails))
    def erases():
        screen.pass_()
        m.erase = fails
        screen.press("Erase")
        screen.finish()
        assert screen.page().title == "“Photos” isn't set up" and m.OURS in screen.page().text and "may be gone" in screen.page().text
    opened(m, stick, screen, "ask", erases)


def test_try_again_opens_the_same_volume(m, stick, screen):
    opened(m, stick, screen, "failed", lambda: screen.press("Try Again"), name="Photos", reason="Why.", again="/the/volume")
    assert screen.ran == [["/usr/libexec/tgos/tgos-drives", "open", "/the/volume"]] and screen.window.gone


def test_erasing_opens_the_empty_drive(m, stick, monkeypatch):
    ran = []
    monkeypatch.setattr(m, "set_up", lambda bus, drive: "/run/media/player/X")
    monkeypatch.setattr(m.subprocess, "run", lambda argv, **_: ran.append(argv))
    assert m.erase(None, stick.all()["sdb"]) == ("", "") and ran == [["kde-open", "/run/media/player/X"]]


def test_the_window_asks_before_it_erases_and_says_what_goes(m, udisks):
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="GPARTED")
    drive = udisks.all()["sdb"]
    for page in "nothing", "unreadable", "hidden", "failed", "in use", "ejecting", "out", "early", "lost", "not copied", "refused", "working", "not done", "kept", "gone":
        said = m.says(page, drive, "", "Why.")
        assert "erase" not in [b[1] for b in (said["main"], said["other"]) if b], page
    said = m.says("ask", drive, "", "", " That includes “GPARTED” with 1 GB.")
    assert said["title"] == "Erase “GPARTED”?" and "Everything on this 32 GB USB drive is deleted and can't be brought back. That includes “GPARTED” with 1 GB. Then it's empty" in said["text"]
    assert said["main"] == ("Erase", "erase") and said["other"] == ("Cancel", "close")
    udisks.disk("sdc", words="64 GB USB")
    assert m.says("ask", udisks.all()["sdc"])["title"] == "Erase this 64 GB USB drive?"
    assert m.says("failed", drive, "A", "Why.")["main"] == ("Try Again", "open"), "a drive that can't be read may still hold somebody's files: the window doesn't propose to erase it"
    small = (ROOT / "packaging/apps/files/usr/libexec/tgos/small-window").read_text()
    assert "for button in other, main:" in small and small.index("box.append(row)") > small.index("box.append(extra)"), "the first button of the last row is Cancel"
    udisks.disk("sda", outside=False)
    assert m.says("nothing", udisks.all()["sda"])["main"] is None and "right-click" not in m.says("unreadable", udisks.all()["sda"])["text"]


def test_the_games_on_a_drive_are_named_before_they_go(m, udisks, tmp_path):
    (tmp_path / "stick/SteamLibrary/steamapps").mkdir(parents=True)
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="Games", at=[str(tmp_path / "stick")])
    assert re.fullmatch(r" That includes “Games” with [\d.]+ GB and games from Steam\.", m.what_it_holds(udisks.all()["sdb"]))


def test_everything_on_the_drive_is_in_the_question(m, udisks, tmp_path):
    """“Erase…” on the icon of the nearly empty “Backup” said how little is on it, and nothing of the full “Photos” beside it."""
    udisks.disk("sdb", size=1000 * GB)
    udisks.part("sdb", 1, size=100 * GB, IdLabel="Backup", at=[str(tmp_path)])
    udisks.part("sdb", 2, size=900 * GB, IdLabel="Photos")
    drive = udisks.all()["sdb"]
    said = m.says("ask", drive, "", "", m.what_it_holds(drive))
    assert said["title"] == "Erase this 32 GB USB drive?" and re.search(r"That includes “Backup” with [\d.]+ GB, and “Photos” \(900\.0 GB, not open\)\.", said["text"]), said
    assert m.says("in use", drive)["title"] == "This 32 GB USB drive is still in use"
    for number in range(3, 9):
        udisks.part("sdb", number, size=2 * GB, IdLabel=f"Part {number}")
    udisks.part("sdb", 9, size=60 * GB, fs="LVM2_member", opens=False, IdUsage="raid")
    assert m.what_it_holds(udisks.all()["sdb"]).endswith("“Part 4” (2.0 GB, not open), 4 more, and 60.0 GB that TGOS doesn't show. It may belong to a group of drives, such as a RAID: files on the others can be lost too.")
    udisks.part("sdb", 3, fs="btrfs", notes={"ID_BTRFS_READY": "0"})
    assert m.what_it_holds(udisks.all()["sdb"]).endswith(" It belongs to a group of drives: files on the others are lost too."), "that is certain"
    udisks.objects.clear()
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="boot", size=GB)
    udisks.part("sdb", 2, size=60 * GB, fs="")
    said = m.says("ask", udisks.all()["sdb"], "", "", m.what_it_holds(udisks.all()["sdb"]))
    assert said["title"] == "Erase this 32 GB USB drive?" and "“boot” (1.0 GB, not open), and 60.0 GB that TGOS doesn't show" in said["text"]


def test_a_drive_that_goes_while_the_window_is_made_doesnt_stop_it(m, udisks, tmp_path):
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="GPARTED", at=[str(tmp_path / "gone")])
    assert m.what_it_holds(udisks.all()["sdb"]) == ""


# --- how it starts -------------------------------------------------------------------------------------------------------------------------
def test_it_starts_with_the_desktop_and_when_a_drive_comes():
    unit, build = UNIT.read_text(), (ROOT / "image/build/build.sh").read_text()
    assert "\nExecStart=/usr/libexec/tgos/tgos-drives watch\n" in unit and "\nConditionUser=!@system\n" in unit and "\nConditionEnvironment=XDG_CURRENT_DESKTOP=KDE\n" in unit
    assert "/usr/lib/systemd/user/graphical-session.target.wants/tgos-drives.service" in build and os.access(PROGRAM, os.X_OK)


def test_the_words_of_the_menu_are_there_in_every_language():
    text = ENTRY.read_text()
    for action in "eject", "erase":
        group = text.split(f"[Desktop Action {action}]")[1].split("\n[")[0]
        assert [x for x in test_look.check.LANGUAGES if f"\nName[{x}]=" not in group] == [] and f"\nExec=/usr/libexec/tgos/tgos-drives {action} DRIVE" in group
    assert "\nNoDisplay=true\n" in text and "\nExec=/usr/libexec/tgos/tgos-drives open DRIVE %F\n" in text
