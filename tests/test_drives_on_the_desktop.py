"""The icons of drives on the desktop, and what tgos-drives does when one is pressed, ejected or erased (D-591, D-592). No drive, no udisks and no GTK here: what it reads is made up."""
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
                                 UserDirectory=types.SimpleNamespace(DIRECTORY_DESKTOP=0), get_user_special_dir=lambda _: str(tmp_path / "Desktop"), get_user_name=lambda: "player")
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
    for name in "udev", "sys/class/block", "sys/fs/btrfs", "Desktop":
        (tmp_path / name).mkdir(parents=True)
    module.NOTES, module.SYS, module.MOUNTS, module.SWAPS = tmp_path / "udev", tmp_path / "sys", tmp_path / "mountinfo", tmp_path / "swaps"
    module.MOUNTS.write_text("")
    module.SWAPS.write_text("Filename Type Size Used Priority\n")
    return module


class Udisks:
    """What udisks says of made-up drives, and what udev has noted down. `asked` is each call that would change something."""

    def __init__(self, m):
        self.m, self.objects, self.asked, self.number, self.fails = m, {}, [], 2048, {}
        m.ask = lambda bus: self.objects
        m.call = self.call

    def _block(self, name, drive, size, **more):
        self.number += 1
        said = {"TGOS_DRIVE": more.pop("words", "32 GB USB")} | ({"TGOS_DRIVE_EXTERNAL": "1"} if more.pop("outside", True) else {})
        (self.m.NOTES / f"b{os.major(self.number)}:{os.minor(self.number)}").write_text("".join(f"E:{k}={v}\n" for k, v in said.items() if v))
        return {"Device": f"/dev/{name}".encode() + b"\0", "DeviceNumber": self.number, "Drive": f"{TOP}/drives/{drive}", "Size": size, "HintIgnore": False, "HintName": "", "IdLabel": "", "IdUUID": "", "IdType": "",
                "Configuration": [], "ReadOnly": False, "CryptoBackingDevice": "/"} | more

    def disk(self, name, size=32 * GB, stick=True, **more):
        self.objects[f"{TOP}/drives/{name}"] = {f"{U}.Drive": {"TimeMediaDetected": 7, "MediaRemovable": stick}}
        self.objects[f"{TOP}/block_devices/{name}"] = {f"{U}.Block": self._block(name, name, size, **more)}

    def part(self, disk, number, size=30 * GB, fs="exfat", at=(), kind=DATA, **more):
        name = disk + ("p" if disk[-1].isdigit() else "") + str(number)
        faces = {f"{U}.Block": self._block(name, disk, size, IdType=fs, **more), f"{U}.Partition": {"Table": f"{TOP}/block_devices/{disk}", "Type": kind}}
        if fs == "crypto_LUKS":
            faces[f"{U}.Encrypted"] = {}
        elif fs:
            faces[f"{U}.Filesystem"] = {"MountPoints": [x.encode() + b"\0" for x in at]}
        self.objects[f"{TOP}/block_devices/{name}"] = faces

    def all(self):
        return self.m.drives(self.objects)

    def call(self, bus, path, face, method, kinds="", *values, answer=None):
        self.asked.append((method, path.rsplit("/", 1)[1], *values))
        if method in self.fails:
            raise GError(self.fails[method])
        return (f"{TOP}/block_devices/sdb1",)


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
    udisks.objects[f"{TOP}/block_devices/dm_2d0"] = {f"{U}.Block": udisks._block("dm-0", "", 30 * GB, CryptoBackingDevice=f"{TOP}/block_devices/sdb1", Drive="/", words=""),
                                                     f"{U}.Filesystem": {"MountPoints": [b"/run/media/player/Safe\0"]}}
    assert [(v.device, v.at) for v in udisks.all()["sdb"].volumes] == [("sdb1", ["/run/media/player/Safe"])] and list(udisks.all()) == ["sdb"]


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
    assert sorted((x["Name"], x["Icon"], x["Exec"].split()[2]) for x in icons) == [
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
    text, = m.wanted(udisks.all(), ENTRY.read_text()).values()
    plain = keys(text)
    assert plain["Exec"] == "/usr/libexec/tgos/tgos-drives open /dev/sdb1 %F" and plain["Type"] == "Application" and 0 < len(plain["Name"]) <= 70
    assert re.findall(r"^Exec=(.*)", text, re.M) == [plain["Exec"], "/usr/libexec/tgos/tgos-drives eject /dev/sdb1", "/usr/libexec/tgos/tgos-drives erase /dev/sdb1"]
    assert re.findall(r"^\[.*", text, re.M) == ["[Desktop Entry]", "[Desktop Action eject]", "[Desktop Action erase]"]
    assert label != "DRIVE" or plain["Name"] == "DRIVE"


def test_two_copies_of_one_stick_have_an_icon_each(m, udisks):
    for name in "sdb", "sdc":
        udisks.disk(name)
        udisks.part(name, 1, IdLabel="Copy", IdUUID="same")
    assert len(m.wanted(udisks.all(), ENTRY.read_text())) == 2


def test_the_desktop_has_the_icons_of_now_and_everything_else_stays(m, tmp_path):
    desktop = tmp_path / "Desktop"
    own, other = desktop / "Steam.desktop", desktop / "notes.txt"
    own.write_text("[Desktop Entry]\nName=Steam\n")
    other.write_text("X-TGOS-Drive=aaaaaaaaaaaa\n")
    link = desktop / "link.desktop"
    link.symlink_to(other)
    (desktop / "tgos-drive-old.desktop").write_text("[Desktop Entry]\nX-TGOS-Drive=0123456789ab\n")          # the PC lost its power with a stick in it
    watch = m.Watch(None, desktop, "")
    icon = "[Desktop Entry]\nName={}\nX-TGOS-Drive={}\n".format
    watch.look({"aaaaaaaaaaaa": icon("A", "aaaaaaaaaaaa"), "bbbbbbbbbbbb": icon("B", "bbbbbbbbbbbb")})
    a, b = desktop / "tgos-drive-aaaaaaaaaaaa.desktop", desktop / "tgos-drive-bbbbbbbbbbbb.desktop"
    assert sorted(desktop.iterdir()) == sorted([own, other, link, a, b]) and os.access(a, os.X_OK)
    b.rename(desktop / "mine.desktop")                               # renamed in Files, and one thrown away
    a.unlink()
    watch.look({"aaaaaaaaaaaa": icon("New too", "aaaaaaaaaaaa"), "bbbbbbbbbbbb": icon("New", "bbbbbbbbbbbb")})
    assert sorted(desktop.iterdir()) == sorted([own, other, link, desktop / "mine.desktop"]) and "Name=New" in (desktop / "mine.desktop").read_text()
    watch.look({})
    assert sorted(desktop.iterdir()) == sorted([own, other, link])
    watch.look({"aaaaaaaaaaaa": icon("A", "aaaaaaaaaaaa")})          # plugged in again
    assert a.exists() and other.read_text() == "X-TGOS-Drive=aaaaaaaaaaaa\n"


def test_no_icon_is_written_through_a_link(m, tmp_path):
    (tmp_path / "important").write_text("kept")
    (tmp_path / "Desktop/tgos-drive-aaaaaaaaaaaa.desktop").symlink_to(tmp_path / "important")
    with pytest.raises(OSError):
        m.Watch(None, tmp_path / "Desktop", "").look({"aaaaaaaaaaaa": "X-TGOS-Drive=aaaaaaaaaaaa\n"})
    assert (tmp_path / "important").read_text() == "kept"


# --- open, eject ---------------------------------------------------------------------------------------------------------------------------
def test_opening_mounts_as_files_does_and_says_what_went_wrong(m, udisks, monkeypatch):
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="A")
    ran, said = [], {"stderr": ""}
    def run(command, **_):
        ran.append(command[:3])
        return types.SimpleNamespace(stderr=said["stderr"], stdout="")
    monkeypatch.setattr(m.subprocess, "run", run)
    volume = udisks.all()["sdb"].volumes[0]
    for stderr, means in (("Error: The requested operation has failed: Error mounting /dev/sdb1 at /run/media/x: wrong fs type, bad option", "TGOS can't read what's on it."), ("", "It doesn't answer anymore."),
                          ("Error: Not authorized to perform operation", "Your account may not")):
        said["stderr"] = stderr
        with pytest.raises(ValueError, match=means):
            m.mount(None, volume)
    assert ran[0] == ["solid-hardware6", "mount", f"{TOP}/block_devices/sdb1"] and udisks.asked == []
    udisks.objects[f"{TOP}/block_devices/sdb1"][f"{U}.Filesystem"]["MountPoints"] = [b"/mnt/x\0", b"/run/media/player/A\0"]
    assert m.mount(None, volume) == "/run/media/player/A"
    volume.locked, said["stderr"], udisks.objects = True, "Error: ", {}                                          # the person closed the question for the password
    assert m.mount(None, volume) == ""


@pytest.fixture
def pressed(m, udisks, monkeypatch):
    """A stick that is mounted when somebody asks, and what tgos-drives starts, shows and offers. `answer` is whether the button of the notice is pressed."""
    seen = types.SimpleNamespace(ran=[], windows=[], offers=[], answer=False, folder="/run/media/player/GPARTED")
    monkeypatch.setattr(m, "mount", lambda bus, volume: seen.folder)
    monkeypatch.setattr(m, "window", lambda bus, drive, page, *more: seen.windows.append((page, *more)) or 0)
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


@pytest.mark.parametrize("size, kind, outside, files", [(30 * GB, EFI, True, []), (GB, DATA, True, []), (GB, EFI, False, []), (GB, EFI, True, ["/tmp/a b.txt"])])
def test_nothing_is_offered_for_any_other_drive_or_when_files_are_dropped(m, udisks, pressed, size, kind, outside, files):
    udisks.disk("sdb", outside=outside)
    udisks.part("sdb", 1, size=size, kind=kind, outside=outside)
    drive = udisks.all()["sdb"]
    m.open_(None, drive, drive.volumes[0], files)
    assert pressed.offers == pressed.windows == []
    assert pressed.ran == [["kioclient", "copy", "file:///tmp/a%20b.txt", "file:///run/media/player/GPARTED"] if files else ["kde-open", "/run/media/player/GPARTED"]]


def test_what_does_not_open_says_why_and_a_password_that_nobody_gives_is_no_fault(m, udisks, pressed, monkeypatch):
    udisks.disk("sdb")
    m.open_(None, udisks.all()["sdb"], None, [])
    assert pressed.windows == [("nothing",)] and pressed.ran == []
    udisks.part("sdb", 1, IdLabel="Photos")
    drive = udisks.all()["sdb"]
    pressed.folder = ""
    assert m.open_(None, drive, drive.volumes[0], []) == 1 and len(pressed.windows) == 1 and pressed.ran == []
    def broken(bus, volume):
        raise ValueError("Why.")
    monkeypatch.setattr(m, "mount", broken)
    m.open_(None, drive, drive.volumes[0], [])
    assert pressed.windows[1:] == [("failed", "Photos", "Why.", drive.volumes[0].path)] and pressed.ran == []


def test_the_longest_words_fit_into_a_notice_and_are_everyday_ones(m, udisks, pressed):
    """95 characters of a title and 280 of a text is what Plasma shows beside an icon (E-760)."""
    udisks.disk("sdb", words="999.9 GB USB")
    udisks.part("sdb", 1, size=GB, kind=EFI, IdLabel="W" * 90)
    drive = udisks.all()["sdb"]
    m.open_(None, drive, drive.volumes[0], [])
    ((title, text, _),) = pressed.offers
    assert len(title) <= 95 and len(text) <= 280
    pages = [m.says(x, drive, "", "Why.") for x in ("ask", "nothing", "failed", "in use", "refused", "working", "not done", "kept")] + [m.says("gone", None)]
    for words in (title, text, *(x[k] for x in pages for k in ("title", "text")), *(means for _, means in m.REASONS)):
        assert not re.search(r"(?i)\b(is|are|was|does|do|has) not\b|\bcannot\b|\b(it|that) is\b", words), words


def test_what_uses_a_drive_is_named(m, tmp_path):
    (folder := tmp_path / "stick").mkdir()
    with subprocess.Popen(["sleep", "60"], cwd=folder) as used:
        try:
            assert m.users_of([str(folder)]) == ["sleep"] and m.users_of([str(tmp_path / "sti")]) == []
            assert m.still_used(m.Drive("", "sdb", "", "", 1, True, 1, True, False, False, [m.Volume("", "sdb1", "A", "", False, False, 1, [str(folder)])])) == "sleep has files on it open. Close it and try again."
        finally:
            used.kill()


def test_a_drive_that_is_built_in_is_never_ejected(m, udisks):
    udisks.disk("sda", outside=False)
    assert m.eject(None, udisks.all()["sda"]) == 1 and udisks.asked == []


def test_a_stick_is_ejected_and_a_hard_disk_stops_turning_and_the_icon_goes(m, udisks, tmp_path):
    udisks.disk("sdb")
    udisks.disk("sdc", stick=False)
    udisks.disk("sdbb")
    for name in "sdb", "sdc", "sdbb":
        (tmp_path / f"Desktop/{name}.desktop").write_text(f"X-TGOS-Drive={name}\nExec=x open /dev/{name}1 %F\n")
    assert m.eject(None, udisks.all()["sdb"]) == 0 and m.eject(None, udisks.all()["sdc"]) == 0
    assert [x[:2] for x in udisks.asked] == [("Eject", "sdb"), ("PowerOff", "sdc")] and [x.name for x in (tmp_path / "Desktop").iterdir()] == ["sdbb.desktop"]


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
            if path != disk:
                (path / "partition").write_text("1\n")
            (self.m.SYS / "class/block" / path.name).symlink_to(path)
        if type:
            (disk / "device").mkdir()
            (disk / "device/type").write_text(type + "\n")

    def on_top(self, name, of):
        self.disk(name, "virtual/block", 0)
        (self.m.SYS / "class/block" / of / "holders" / name).symlink_to(self.m.SYS / "class/block" / name)

    def number(self, name):
        return (self.m.SYS / "class/block" / name / "dev").read_text().strip()


def mounted(number, at, source):
    return f"30 1 {number} / {at} rw,relatime shared:1 - ext4 {source} rw\n"


@pytest.mark.parametrize("name, uses, its_own", [
    ("a stick", lambda m, s: s.disk("sdb"), False),
    ("a card in the PC's own reader", lambda m, s: s.disk("sdb", "pci0000:00/mmc_host/mmc0/block", type="SD"), True),
    ("a built-in drive", lambda m, s: s.disk("sdb", "pci0000:00/ata1/host0/block"), True),
    ("nothing known of it", lambda m, s: None, True),
    ("the person has it open", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/run/media/player/A", "/dev/sdb1"))), False),
    ("somebody else has it open", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/run/media/other/A", "/dev/sdb1"))), True),
    ("the system runs from it", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted(s.number("sdb1"), "/boot", "/dev/sdb1"))), True),
    ("the system's btrfs is on it", lambda m, s: (s.disk("sdb"), m.MOUNTS.write_text(mounted("0:33", "/var", "/dev/sdb1"))), True),
    ("the system is in an encrypted part of it", lambda m, s: (s.disk("sdb"), s.on_top("dm-0", "sdb1"), m.MOUNTS.write_text(mounted(s.number("dm-0"), "/", "/dev/mapper/luks"))), True),
    ("swap is on it", lambda m, s: (s.disk("sdb"), m.SWAPS.write_text("Filename\n/dev/sdb1 partition 1 0 -2\n")), True),
    ("a file system goes on over a second drive", lambda m, s: (s.disk("sdb"), [(m.SYS / "fs/btrfs/x/devices" / d).mkdir(parents=True) for d in ("sdb1", "sda3")]), True),
    ("a btrfs of its own", lambda m, s: (s.disk("sdb"), (m.SYS / "fs/btrfs/x/devices/sdb1").mkdir(parents=True)), False),
])
def test_what_the_system_uses_is_known(m, udisks, name, uses, its_own):
    uses(m, Sys(m))
    udisks.disk("sdb")
    udisks.part("sdb", 1)
    assert m.of_the_system(udisks.all()["sdb"], "player") is its_own


def test_a_card_can_be_erased_and_the_built_in_chip_of_a_handheld_cannot(m, udisks):
    for name, type in ("mmcblk0", "SD"), ("mmcblk1", "MMC"):
        Sys(m).disk(name, f"pci0000:00/mmc_host/{name}/block", type=type)
        udisks.disk(name)
    assert [m.of_the_system(udisks.all()[x], "player") for x in ("mmcblk0", "mmcblk1")] == [False, True]


def test_a_drive_that_fstab_names_is_the_systems(m, udisks):
    Sys(m).disk("sdb")
    udisks.disk("sdb")
    udisks.part("sdb", 1, Configuration=[("fstab", {})])
    assert m.of_the_system(udisks.all()["sdb"], "player")


@pytest.mark.parametrize("size, table", [(32 * GB, "dos"), (4000 * GB, "gpt")])
def test_erasing_takes_one_drive_and_leaves_one_empty_partition(m, udisks, monkeypatch, size, table):
    Sys(m).disk("sdb")
    udisks.disk("sdb", size=size)
    udisks.part("sdb", 1, kind=EFI)
    monkeypatch.setattr(m, "mount", lambda bus, volume: f"mounted {volume.path}")
    assert m.set_up(None, udisks.all()["sdb"], "player") == f"mounted {TOP}/block_devices/sdb1"
    assert udisks.asked == [("Format", "sdb", table, {"tear-down": True}), ("CreatePartitionAndFormat", "sdb", 2**20, 0, "", "", {}, "exfat", {"update-partition-type": True})]


def test_erasing_stops_when_the_drive_is_not_the_one_that_was_asked_about(m, udisks):
    """Between the question and the answer somebody can take out the stick and put in another one, which gets the same name."""
    Sys(m).disk("sdb")
    udisks.disk("sdb")
    asked_about = udisks.all()["sdb"]
    udisks.objects[f"{TOP}/drives/sdb"][f"{U}.Drive"]["TimeMediaDetected"] = 8
    with pytest.raises(m.Kept, match="isn't plugged in"):
        m.set_up(None, asked_about, "player")
    udisks.objects[f"{TOP}/drives/sdb"][f"{U}.Drive"]["TimeMediaDetected"] = 7
    udisks.objects[f"{TOP}/block_devices/sdb"][f"{U}.Block"]["Size"] += 512
    with pytest.raises(m.Kept):
        m.set_up(None, asked_about, "player")
    udisks.objects.clear()
    with pytest.raises(m.Kept):
        m.set_up(None, asked_about, "player")
    assert udisks.asked == []


def test_erasing_never_starts_on_a_drive_of_the_system_or_a_busy_one(m, udisks):
    Sys(m).disk("sdb")
    udisks.disk("sdb")
    udisks.part("sdb", 1, Configuration=[("crypttab", {})])
    with pytest.raises(m.Kept, match="TGOS uses it itself"):
        m.set_up(None, udisks.all()["sdb"], "player")
    assert udisks.asked == []
    udisks.objects[f"{TOP}/block_devices/sdb1"][f"{U}.Block"]["Configuration"] = []
    udisks.fails["Format"] = "Error unmounting /dev/sdb1: target is busy"
    with pytest.raises(m.Kept, match="has files on it open"):
        m.set_up(None, udisks.all()["sdb"], "player")
    udisks.fails["Format"] = "Error wiping device: Input/output error"
    with pytest.raises(GError):
        m.set_up(None, udisks.all()["sdb"], "player")
    assert [x[0] for x in udisks.asked] == ["Format", "Format"]


def test_the_window_asks_before_it_erases_and_says_what_goes(m, udisks):
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="GPARTED")
    drive = udisks.all()["sdb"]
    for page in "nothing", "failed", "in use", "refused", "working", "not done", "kept", "gone":
        said = m.says(page, drive if page != "gone" else None, "", "Why.")
        assert "erase" not in [b[1] for b in (said["main"], said["other"]) if b], page
    said = m.says("ask", drive, "", "", " That includes “GPARTED” with 1 GB.")
    assert said["title"] == "Erase “GPARTED”?" and "Everything on this 32 GB USB drive is deleted and can't be brought back. That includes “GPARTED” with 1 GB. Then it's empty" in said["text"]
    assert said["main"] == ("Erase", "erase") and said["other"] == ("Cancel", "close")
    assert m.says("ask", m.Drive("", "sdc", "", "64 GB USB", 1, True, 1, True, False, False))["title"] == "Erase this 64 GB USB drive?"
    assert m.says("failed", drive, "A", "Why.")["main"] == ("Try Again", "open"), "a drive that can't be read may still hold somebody's files: the window doesn't propose to erase it"
    body = PROGRAM.read_text()
    assert re.search(r"for button in other, main:", (ROOT / "packaging/apps/files/usr/libexec/tgos/small-window").read_text()) and "child_focus(Gtk.DirectionType.TAB_FORWARD)" in body, "Enter cancels"
    udisks.disk("sda", outside=False)
    assert m.says("nothing", udisks.all()["sda"])["main"] is None


def test_the_games_on_a_drive_are_named_before_they_go(m, udisks, tmp_path):
    (tmp_path / "stick/SteamLibrary/steamapps").mkdir(parents=True)
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="Games", at=[str(tmp_path / "stick")])
    assert re.fullmatch(r" That includes “Games” with [\d.]+ GB and games from Steam\.", m.what_it_holds(udisks.all()["sdb"]))


def test_every_name_on_the_drive_is_in_the_question(m, udisks, tmp_path):
    """“Erase…” on the icon of the second volume asked about the first one only, and nothing said that both go."""
    udisks.disk("sdb")
    for number, name in enumerate(("GPARTED", "Photos"), 1):
        udisks.part("sdb", number, IdLabel=name, at=[str(tmp_path)] if number == 1 else [])
    drive = udisks.all()["sdb"]
    said = m.says("ask", drive, "", "", m.what_it_holds(drive))
    assert said["title"] == "Erase this 32 GB USB drive?" and re.search(r"That includes “GPARTED” with [\d.]+ .?B, and “Photos”\.", said["text"]), said
    assert m.says("in use", drive)["title"] == "This 32 GB USB drive is still in use"
    for number in range(3, 9):
        udisks.part("sdb", number, IdLabel=f"Part {number}")
    assert m.what_it_holds(udisks.all()["sdb"]).endswith("“Photos”, “Part 3”, “Part 4”, and 4 more.")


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
