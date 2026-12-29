"""“Format…” in the menu of a drive (D-592): what is never formatted, what the question says, and what happens when something changes meanwhile. The made-up drives are those of test_drives_on_the_desktop.py."""
import importlib.util
import os
import re
import types

import pytest

from test_drives_on_the_desktop import DATA, EFI, GB, ROOT, TOP, GError, Sys, U, Udisks, m, mounted, opened, screen, stick, udisks  # noqa: F401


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
    ("a file system goes on over a second drive", lambda m, s: (s.disk("sdb"), s.disk("sdc"), (m.SYS / "fs/btrfs/x/devices").mkdir(parents=True), [(m.SYS / "fs/btrfs/x/devices" / d).symlink_to(m.SYS / "class/block" / d) for d in ("sdb1", "sdc1")]), "together with other drives"),
    ("another partition of it is the second half of the system", lambda m, s: (s.disk("sdb", parts=2), s.disk("nvme0n1", "pci0000:00/nvme"), (m.SYS / "fs/btrfs/x/devices").mkdir(parents=True),
                                                                               [(m.SYS / "fs/btrfs/x/devices" / d).symlink_to(m.SYS / "class/block" / d) for d in ("sdb2", "nvme0n1p1")],
                                                                               m.MOUNTS.write_text(mounted("0:33", "/sysroot", "/dev/nvme0n1p1"))), "TGOS runs from it"),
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


def test_a_card_can_be_formatted_and_the_built_in_chip_of_a_handheld_cannot(m, udisks):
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
def test_formatting_closes_the_drive_and_leaves_one_empty_partition(m, udisks, monkeypatch, size, table):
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
                            ("CreatePartitionAndFormat", "sdb", 2**20, 0, "", "", {}, "exfat", {"update-partition-type": True})], "“tear-down” would ask for an administrator's password, and nobody could format anything"


def change(udisks, system):
    """What can happen to a drive while somebody reads the question."""
    block = udisks.faces("sdb")[f"{U}.Block"]
    return {
        "another stick of the same make has its place": lambda: system.turn("sdb"), "it was taken out": udisks.objects.clear, "another size": lambda: block.update(Size=block["Size"] + 512),
        "it was formatted in another window": lambda: udisks.faces("sdb1")[f"{U}.Block"].update(IdUUID="new"), "a partition more": lambda: udisks.part("sdb", 2), "a partition less": lambda: udisks.pull("sdb1"),
    }


@pytest.mark.parametrize("what", ["another stick of the same make has its place", "it was taken out", "another size", "it was formatted in another window", "a partition more", "a partition less"])
@pytest.mark.parametrize("when", ["while the question is there", "while it is closed"])
def test_formatting_stops_when_the_drive_is_not_the_one_that_was_asked_about(m, udisks, what, when):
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


def test_formatting_never_starts_on_a_drive_of_the_system_or_a_busy_one(m, udisks):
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
    assert m.format_(None, udisks.all()["sdb"])[0] == "not done" and len(udisks.asked) == 2
    udisks.fails["Format"] = ["Error synchronizing after initial wipe: Timed out waiting for object", "Error wiping device: Device or resource busy"]
    page, reason = m.format_(None, udisks.all()["sdb"])
    assert page == "not done" and "still uses it" in reason, "the first try has written already"


@pytest.mark.parametrize("ends", ["Error synchronizing after initial wipe: Timed out waiting for object", "Error wiping device: No such device", ""])
def test_a_stick_that_takes_the_place_of_another_while_udisks_waits_is_left_alone(m, udisks, monkeypatch, ends):
    system = Sys(m)
    system.disk("sdb")
    udisks.disk("sdb")
    asked_about = udisks.all()["sdb"]

    def call(*args, **more):
        out = None
        if args[3] == "Format":
            system.turn("sdb")
            udisks.fails["Format"] = [ends] * bool(ends)
        try:
            out = Udisks.call(udisks, *args, **more)
        finally:
            udisks.fails.clear()
        return out
    monkeypatch.setattr(m, "call", call)
    assert m.format_(None, asked_about) == ("not done", "It was taken out.")
    assert [x[0] for x in udisks.asked] == ["Format"], "that one was for the stick of the question, and nothing follows for the next one"


def test_a_drive_that_was_not_touched_is_not_said_to_be_lost(m, udisks):
    Sys(m).disk("sdb")
    udisks.disk("sdb")
    drive = udisks.all()["sdb"]
    m.ask = lambda bus: (_ for _ in ()).throw(GError("Timeout was reached"))
    assert m.format_(None, drive) == ("kept", "Timeout was reached.") and udisks.asked == []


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
    now = m.format_(None, udisks.all()["sdb"])
    assert now[0] == page and reason in now[1] and not re.search("exit status|mkfs|password|GDBus", now[1]) and said.split(": ", 1)[1][:30] in capsys.readouterr().err
    assert ("What was on it may be gone" in m.says(page, udisks.all()["sdb"], "", now[1])["text"]) == (page == "not done")


def test_nothing_is_formatted_before_the_question_was_there_and_answered(m, stick, screen):
    """A click on “Try Again” brought the question with the focus on “Format”, so that Enter formatted, and the second half of a double click did as well."""
    def script():
        view = screen.page()
        assert view.title == "Format “Photos”?" and view.focus == "Cancel" and [b.word for b in view.buttons] == ["Cancel", "Format"]
        screen.press("Format")
        assert screen.work is None, "nobody has read it yet"
        screen.pass_()
        screen.press("Format")
        assert screen.work[0] is m.format_ and screen.page().title == "Formatting…" and screen.page().buttons == []
        screen.finish("kept", "Why.")
        assert screen.page().title == "“Photos” wasn't formatted" and "Why." in screen.page().text and screen.page().focus == "Close"
        screen.work, before = None, screen.page()
        screen.press("Try Again")
        assert not before.sensitive and screen.page().title == "Looking at the drive…"
        screen.press("Try Again", before)                            # a double click: the old page is still there while it fades out
        screen.finish()
        screen.work = None
        screen.press("Format")
        screen.press("Format", view)
        assert screen.work is None and screen.page().title == "Format “Photos”?" and screen.page().focus == "Cancel"
        screen.press("Cancel")
        assert screen.window.gone and screen.work is None
    opened(m, stick, screen, "ask", script)
    assert {x[0] for x in stick.asked} == {"Mount"}, "it only looked"


@pytest.mark.parametrize("page", ["nothing", "hidden", "not done", "kept"])
def test_every_way_to_it_goes_through_the_question(m, stick, screen, page):
    def script():
        assert screen.page().focus == "Close"
        word, = [b.word for b in screen.page().buttons if b.step == "ask"]
        screen.press(word)
        assert screen.work[0] is m.question
        screen.finish()
        screen.work = None
        assert screen.page().title == "Format “Photos”?" and screen.page().focus == "Cancel"
        screen.press("Format")
        assert screen.work is None
    opened(m, stick, screen, page, script, reason="Why.")


def test_a_question_whose_page_is_gone_is_never_answered_by_an_old_timer(m, stick, screen):
    def script():
        screen.app.show("kept", "", "Why.")
        screen.pass_()
        assert not screen.app.actions["format"].enabled
    opened(m, stick, screen, "ask", script)


def test_the_question_is_about_what_is_plugged_in_now(m, stick, screen):
    """After the drive was taken out and put back, “Try Again” asked about the old one forever."""
    def script():
        stick.system.turn("sdb")                                     # taken out and put back
        screen.pass_()
        screen.press("Format")
        screen.finish()
        assert screen.page().title == "“Photos” wasn't formatted" and "taken out" in screen.page().text and stick.asked == []
        screen.press("Try Again")
        screen.finish()
        screen.pass_()
        screen.press("Format")
        assert screen.work[1][1].turn == stick.all()["sdb"].turn, "now it is this one"
        screen.finish("kept", "Why.")
        stick.faces("sdb1")[f"{U}.Block"]["IdLabel"] = "Taxes"
        screen.press("Try Again")
        screen.finish()
        assert screen.page().title == "Format “Taxes”?"
        screen.app.show("kept", "", "Why.")
        stick.pull("sdb")
        screen.press("Try Again")
        assert screen.page().title == "This drive isn't there" and [b.word for b in screen.page().buttons] == ["Close"]
    opened(m, stick, screen, "ask", script)


def test_a_drive_that_may_not_be_formatted_gets_no_question(m, stick, screen):
    m.MOUNTS.write_text(mounted("8:2", "/boot", "/dev/sdb1"))
    assert m.question(None, stick.all()["sdb"]) == ("refused", "TGOS runs from it.")
    m.MOUNTS.write_text("")
    assert m.question(None, stick.all()["sdb"]) == ("ask", "")
    stick.faces("sdb")[f"{U}.Block"]["ReadOnly"] = True
    page, reason = m.question(None, stick.all()["sdb"])
    assert page == "refused" and "small switch" in reason
    def script():
        assert screen.page().title == "“Photos” can't be formatted" and "small switch" in screen.page().text and [b.word for b in screen.page().buttons] == ["Close"]
    opened(m, stick, screen, page, script, reason=reason)


def test_what_is_on_a_closed_drive_is_looked_up_and_the_window_can_be_closed_meanwhile(m, stick, screen, monkeypatch, tmp_path):
    """The question said nothing of what was on a drive that wasn't open."""
    (tmp_path / "in").mkdir()
    stick.folders["sdb1"] = str(tmp_path / "in")
    stick.fails["Unmount"] = ["target is busy", "target is busy"]    # Files looks into it for a moment
    page, holds = m.question(None, stick.all()["sdb"])
    assert page == "ask" and re.fullmatch(r" That's [\d.]+ GB\.", holds), holds
    assert [x[0] for x in stick.asked] == ["Mount", "Unmount", "Unmount", "Unmount"] and not stick.all()["sdb"].open(), "closed again"
    def script():
        assert screen.page().title == "Looking at the drive…" and screen.page().focus == "Cancel"
        screen.press("Cancel")
        assert screen.window.gone
        pages = len(screen.window.pages)
        screen.finish()
        assert len(screen.window.pages) == pages and not screen.window.visible, "no question comes after that"
    opened(m, stick, screen, "looking", script, work=screen.later(m.question, None, stick.all()["sdb"]))
    def asks():
        screen.finish()
        assert screen.page().title == "Format “Photos”?" and holds in screen.page().text
    opened(m, stick, screen, "looking", asks, work=screen.later(m.question, None, stick.all()["sdb"]))
    seen = []
    monkeypatch.setattr(m, "ask", lambda bus: stick.objects)
    m.Gio.bus_get_sync, m.Gio.BusType = lambda which: None, types.SimpleNamespace(SYSTEM=1)
    monkeypatch.setattr(m, "window", lambda bus, drive, page, *more, **works: seen.append((page, *more, *works)) or 0)
    for slow in True, False:
        def result(seconds, slow=slow):
            if slow:
                raise TimeoutError
            return "ask", " Holds."
        monkeypatch.setattr(m, "later", lambda *_: types.SimpleNamespace(result=result))
        m.main(["", "format", "/dev/sdb1"])
    assert seen == [("looking", "work"), ("ask", "", " Holds.")]


def test_the_drive_with_the_keys_of_the_updates_is_named(m, stick, tmp_path):
    """By the names of tools/update-keys.py, without a look into its files."""
    spec = importlib.util.spec_from_file_location("update_keys_names", ROOT / "tools/update-keys.py")
    text = (ROOT / "tools/update-keys.py").read_text()
    folder, = re.findall(r'^FOLDER = "(.+?)"', text, re.M)
    file, = re.findall(r'^SAFE_FILE = "(.+?)"', text, re.M)
    assert spec and f'return f"{{SAFE_FILE}}-{{digest[:6] or \'…\'}}.zip"' in text
    (tmp_path / "in").mkdir()
    stick.folders["sdb1"] = str(tmp_path / "in")
    for name in folder, f"{file}-a1b2c3.zip":
        (tmp_path / "in" / name).write_text("")
        (tmp_path / "in" / name).chmod(0)
        for hidden in False, True:
            stick.faces("sdb1")[f"{U}.Block"]["HintIgnore"] = hidden
            assert m.question(None, stick.all()["sdb"])[1].endswith(" It holds the key that signs the updates of TGOS. Format it only if you have another copy of that key."), name
        (tmp_path / "in" / name).rename(tmp_path / "in" / f"about {name}")
        stick.faces("sdb1")[f"{U}.Block"]["HintIgnore"] = False
        assert "key" not in m.question(None, stick.all()["sdb"])[1]
    assert m.says("ask", stick.all()["sdb"], "", f" {m.HOLDS_KEYS} Format it only.")["title"] == "Format the drive with the TGOS update key?"


@pytest.fixture
def built_in(m, udisks, monkeypatch):
    """A drive with two volumes inside the PC, and what is started for it."""
    udisks.system = Sys(m)
    udisks.system.disk("sda", "pci0000:00/ata1/host0/block", parts=2)
    udisks.disk("sda", outside=False, words="1 TB HDD")
    udisks.part("sda", 1, fs="ntfs", IdLabel="Archive")
    udisks.part("sda", 2, IdLabel="More")
    udisks.ran, udisks.pages = [], []
    monkeypatch.setattr(m.os, "execvp", lambda name, argv: udisks.ran.append(argv))
    monkeypatch.setattr(m, "window", lambda bus, drive, page, name="", reason="", **_: udisks.pages.append((page, reason)) or 1)
    m.Gio.bus_get_sync, m.Gio.BusType = lambda which: None, types.SimpleNamespace(SYSTEM=1)
    udisks.press = lambda device="/dev/sda1": (udisks.ran.clear(), udisks.pages.clear(), m.main(["", "format", device]))[-1]
    return udisks


def test_of_a_drive_that_is_built_in_disks_formats_the_one_volume(m, built_in, tmp_path):
    built_in.press("/dev/sda2")
    assert built_in.ran == [["gnome-disks", "--block-device", "/dev/sda2", "--format-device"]] and built_in.pages == built_in.asked == []
    built_in.part("sda", 1, fs="ntfs", IdLabel="Archive", at=[str(tmp_path)])
    m.MOUNTS.write_text(mounted(built_in.system.number("sda1"), "/run/media/player/Archive", "/dev/sda1"))
    (tmp_path / "Windows").mkdir()
    built_in.press()
    assert built_in.ran, "only a folder with that name"


@pytest.mark.parametrize("name, happens, why", [
    ("TGOS runs from another part of it", lambda m, u, at: m.MOUNTS.write_text(mounted(u.system.number("sda2"), "/boot", "/dev/sda2")), "TGOS runs from it"),
    ("Windows starts from it", lambda m, u, at: u.part("sda", 3, fs="vfat", kind=EFI, HintIgnore=True), "Windows or another system"),
    ("Windows repairs itself with it", lambda m, u, at: u.part("sda", 3, fs="ntfs", kind="de94bba4-06d1-4d40-a16a-bfd50179d6ac", HintIgnore=True), "Windows or another system"),
    ("an old Windows starts from it", lambda m, u, at: u.faces("sda2")[f"{U}.Partition"].update(Flags=0x80), "Windows or another system"),
    ("it has the name that TGOS gives Windows", lambda m, u, at: u.faces("sda1")[f"{U}.Block"].update(HintName="Windows"), "Windows or another system"),
    ("Windows is in it", lambda m, u, at: (at / "WINDOWS/System32").mkdir(parents=True), "Windows or another system"),
    ("the keys of the updates are in it", lambda m, u, at: (at / "TGOS-update-keys").mkdir(), "It holds the key"),
    ("somebody mounted it by hand", lambda m, u, at: m.MOUNTS.write_text(mounted(u.system.number("sda1"), "/mnt/x", "/dev/sda1")), "in use as /mnt/x"),
    ("fstab names it", lambda m, u, at: u.faces("sda1")[f"{U}.Block"].update(Configuration=[("fstab", {})]), "/etc/fstab"),
    ("swap is on it", lambda m, u, at: m.SWAPS.write_text("Filename\n/dev/sda2 partition 1 0 -2\n"), "swap"),
    ("it is one of several that make one", lambda m, u, at: u.part("sda", 1, fs="btrfs", notes={"ID_BTRFS_READY": "0"}), "group of drives"),
])
def test_what_somebody_needs_on_a_drive_that_is_built_in_is_not_formatted(m, built_in, tmp_path, name, happens, why):
    built_in.part("sda", 1, fs="ntfs", at=[str(tmp_path)])
    happens(m, built_in, tmp_path)
    assert built_in.press() == 1 and built_in.ran == []
    (page, reason), = built_in.pages
    assert page == "refused" and why in reason, reason


def test_a_built_in_drive_without_a_volume_is_left_to_disks(m, built_in):
    built_in.disk("sdz", outside=False)
    built_in.press("/dev/sdz")
    assert built_in.ran == [] and "Use Disks" in built_in.pages[0][1]


def test_closing_the_window_while_it_formats_hides_it_and_a_failure_brings_it_back(m, stick, screen):
    def until_formatting():
        screen.pass_()
        screen.press("Format")
        screen.window.close()
        assert not screen.window.visible and not screen.window.gone, "it goes on out of sight"
    def fails():
        until_formatting()
        screen.finish("not done", "Why.")
        assert screen.window.visible and screen.page().title == "“Photos” couldn't be formatted"
        screen.press("Close")
        assert screen.window.gone
    opened(m, stick, screen, "ask", fails)
    def works():
        until_formatting()
        screen.finish("", "")
        assert screen.window.gone
    opened(m, stick, screen, "ask", works)


def test_an_error_of_our_own_while_it_formats_has_a_page_with_a_button(m, stick, screen):
    def fails(*_):
        raise UnicodeDecodeError("utf-8", b"\xd0", 0, 1, "unexpected end of data")
    def script():
        screen.pass_()
        m.format_ = fails
        screen.press("Format")
        screen.finish()
        assert screen.page().title == "“Photos” couldn't be formatted" and m.OURS in screen.page().text and "may be gone" in screen.page().text
    opened(m, stick, screen, "ask", script)
    def looks():
        screen.finish()
        assert screen.page().title == "“Photos” can't be formatted" and m.OURS in screen.page().text
    opened(m, stick, screen, "looking", looks, work=screen.later(fails))


def test_formatting_opens_the_empty_drive(m, stick, monkeypatch):
    ran = []
    monkeypatch.setattr(m, "set_up", lambda bus, drive: "/run/media/player/X")
    monkeypatch.setattr(m.subprocess, "run", lambda argv, **_: ran.append(argv))
    assert m.format_(None, stick.all()["sdb"]) == ("", "") and ran == [["kde-open", "/run/media/player/X"]]


def test_the_window_asks_first_and_says_what_goes(m, udisks):
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="GPARTED")
    drive = udisks.all()["sdb"]
    for page in "nothing", "unreadable", "hidden", "failed", "in use", "ejecting", "out", "early", "lost", "not copied", "refused", "working", "not done", "kept", "gone":
        said = m.says(page, drive, "", "Why.")
        assert "format" not in [b[1] for b in (said["main"], said["other"]) if b], page
    said = m.says("ask", drive, "", " That's 1 GB.")
    assert said["title"] == "Format “GPARTED”?" and "Everything on this 32 GB USB drive is deleted and can't be brought back. That's 1 GB. Then it's empty" in said["text"]
    assert said["main"] == ("Format", "format") and said["other"] == ("Cancel", "close")
    udisks.disk("sdc", words="64 GB USB")
    assert m.says("ask", udisks.all()["sdc"])["title"] == "Format this 64 GB USB drive?"
    assert m.says("failed", drive, "A", "Why.")["main"] == ("Try Again", "open"), "a drive that can't be read may still hold somebody's files: the window doesn't propose to format it"
    small = (ROOT / "packaging/apps/files/usr/libexec/tgos/small-window").read_text()
    assert "for button in other, main:" in small and small.index("box.append(row)") > small.index("box.append(extra)"), "the first button of the last row is Cancel"
    udisks.disk("sda", outside=False)
    assert m.says("nothing", udisks.all()["sda"])["main"] is None and "right-click" not in m.says("unreadable", udisks.all()["sda"])["text"]


def test_the_games_on_a_drive_are_named_before_they_go(m, udisks, tmp_path):
    (tmp_path / "stick/SteamLibrary/steamapps").mkdir(parents=True)
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="Games", at=[str(tmp_path / "stick")])
    assert re.fullmatch(r" That's [\d.]+ GB and games from Steam\.", m.what_it_holds(None, udisks.all()["sdb"]))


def test_everything_on_the_drive_is_in_the_question(m, udisks, tmp_path):
    """“Format…” on the icon of the nearly empty “Backup” said how little is on it, and nothing of the full “Photos” beside it."""
    udisks.disk("sdb", size=1000 * GB)
    udisks.part("sdb", 1, size=100 * GB, IdLabel="Backup", at=[str(tmp_path)])
    udisks.part("sdb", 2, size=900 * GB, IdLabel="Photos")
    drive = udisks.all()["sdb"]
    said = m.says("ask", drive, "", m.what_it_holds(None, drive))
    assert said["title"] == "Format this 32 GB USB drive?" and re.search(r"That includes “Backup” with [\d.]+ GB, and “Photos” \(900\.0 GB, not open\)\.", said["text"]), said
    assert m.says("in use", drive)["title"] == "This 32 GB USB drive is still in use"
    for number in range(3, 9):
        udisks.part("sdb", number, size=2 * GB, IdLabel=f"Part {number}")
    udisks.part("sdb", 9, size=60 * GB, fs="LVM2_member", opens=False, IdUsage="raid")
    assert m.what_it_holds(None, udisks.all()["sdb"]).endswith("“Part 4” (2.0 GB, not open), 4 more, and 60.0 GB that TGOS doesn't show. It may belong to a group of drives, such as a RAID: files on the others can be lost too.")
    udisks.part("sdb", 3, fs="btrfs", notes={"ID_BTRFS_READY": "0"})
    assert m.what_it_holds(None, udisks.all()["sdb"]).endswith(" It belongs to a group of drives: files on the others are lost too."), "that is certain"
    udisks.objects.clear()
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="boot", size=GB)
    udisks.part("sdb", 2, size=60 * GB, fs="")
    said = m.says("ask", udisks.all()["sdb"], "", m.what_it_holds(None, udisks.all()["sdb"]))
    assert said["title"] == "Format this 32 GB USB drive?" and "“boot” (1.0 GB, not open), and 60.0 GB that TGOS doesn't show" in said["text"]


def test_a_drive_that_goes_while_the_window_is_made_doesnt_stop_it(m, udisks, tmp_path):
    udisks.disk("sdb")
    udisks.part("sdb", 1, IdLabel="GPARTED", at=[str(tmp_path / "gone")])
    assert m.what_it_holds(None, udisks.all()["sdb"]) == ""
