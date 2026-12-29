"""The base's program that mounts the built-in drives at the start, as image/build/built-in-drives.py changes it, and what `ujust check-game-drives` says of a library whose folder is not there. UNIT: the base's own script
(tests/fixtures/base, from Bazzite 45.20261221: Universal Blue's package ublue-os-media-automount-udev 0.21, https://github.com/ublue-os/packages, Apache-2.0) runs with stand-ins for lsblk, findmnt and systemd-mount. What it does with real disks, udev and systemd: evidence/fixes/built-in-drives."""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BASES = REPO / "tests/fixtures/base/ublue-os-media-automount.py"
CHECK = REPO / "image/files/usr/libexec/tgos/tgos-game-drives"
spec = importlib.util.spec_from_file_location("built_in_drives", REPO / "image/build/built-in-drives.py")
step = importlib.util.module_from_spec(spec)
spec.loader.exec_module(step)

AS_ROOT = "import os, runpy, sys; os.getuid = lambda: 0; sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
# systemd-mount: a folder that is taken is refused, and without a folder the name is the drive's label or else its partition's name
MOUNT = '''#!/usr/bin/python3 -I
import json, sys
from pathlib import Path
here = Path(__file__).parent.parent
args = [a for a in sys.argv[1:] if not a.startswith("--")]
drive = next(d for d in json.loads((here / "lsblk.json").read_text())["blockdevices"] if d["name"] == args[0])
where = args[1] if len(args) > 1 else "/run/media/system/" + "_".join((drive["label"] or drive["partlabel"]).split())
log = here / "mounted"
if len(args) == 1 and ("/" in (drive["label"] or "") or where.endswith(("/.", "/.."))):
    sys.exit("Discovered device has a label that is no folder's name")
if drive.get("broken") or f" {where}\\n" in (log.read_text() if log.exists() else ""):
    sys.exit("Failed to start transient mount unit")
with log.open("a") as f:
    f.write(f"{Path(args[0]).name} {where}\\n")
'''


@pytest.fixture
def base(tmp_path):
    script = tmp_path / "root" / step.SCRIPT
    script.parent.mkdir(parents=True)
    shutil.copy(BASES, script)
    service = tmp_path / "root" / step.SERVICE
    service.parent.mkdir(parents=True)
    shutil.copy(BASES.with_name(service.name), service)
    return tmp_path / "root"


class Pc:
    def __init__(self, folder: Path, script: str):
        self.folder, self.drives, self.places, self.env = folder, [], folder / "places/drive-places.json", {}
        (folder / "bin").mkdir()
        (folder / "dev").mkdir()
        (folder / "script.py").write_text(script.replace("/var/lib/tgos/drive-places.json", str(self.places)))
        for name, text in (("lsblk", f"#!/bin/sh\ncat {folder}/lsblk.json\n"), ("findmnt", "#!/bin/sh\necho '{\"filesystems\": [{\"partuuid\": null}]}'\n"), ("systemd-mount", MOUNT)):
            (folder / "bin" / name).write_text(text)
            (folder / "bin" / name).chmod(0o755)

    def drive(self, name, fstype="ext4", label=None, uuid=None, partlabel=None, is_open=False, journal=True, **more):
        """IS_OPEN: an ext4 that was never unmounted. With a journal it "needs recovery" then (0x60, 4), without one it is not "clean" (0x3A, 1)."""
        path = self.folder / "dev" / name
        path.write_bytes(bytes(1024 + 0x38) + b"\x53\xef" + bytes([0 if is_open and not journal else 1]) + bytes(0x60 - 0x3B) + bytes([0x42 | 4 * (is_open and journal)]) + bytes(2000))
        self.drives.append({"name": str(path), "fstype": fstype, "type": "part", "hotplug": False, "mountpoints": [None], "label": label, "partlabel": partlabel, "partuuid": f"p-{name}", "uuid": uuid or f"{name}-0000-0000", "size": "1.8T", "subsystems": "block:scsi:pci"} | more)

    def start(self, *order) -> dict:
        """One start of the PC with the drives in this ORDER: where each was mounted."""
        (self.folder / "mounted").unlink(missing_ok=True)
        shown = [next(d for d in self.drives if d["name"].endswith("/" + n)) for n in order] or self.drives
        (self.folder / "lsblk.json").write_text(json.dumps({"blockdevices": shown}))
        done = subprocess.run([sys.executable, "-I", "-c", AS_ROOT, str(self.folder / "script.py")], capture_output=True, text=True, env={"PATH": f"{self.folder}/bin:{os.environ['PATH']}"} | self.env, timeout=60)
        self.said, self.code = done.stdout + done.stderr, done.returncode
        log = self.folder / "mounted"
        return {line.split(" ", 1)[0]: line.split(" ", 1)[1].removeprefix("/run/media/system/") for line in log.read_text().splitlines()} if log.exists() else {}


@pytest.fixture
def pc(tmp_path, base):
    assert step.main(base) is None
    return Pc(tmp_path, (base / step.SCRIPT).read_text())


# --- the build's step ----------------------------------------------------------------------------------------------------------------------

def test_the_build_stops_at_another_script_and_at_none(base):
    script = base / step.SCRIPT
    assert step.main(base) is None and script.read_text() != BASES.read_text()
    assert "has changed" in step.main(base)                                       # also at its own work
    script.unlink()
    assert "is not there" in step.main(base)


@pytest.mark.parametrize("change", [lambda f: f.unlink(), lambda f: f.write_text(f.read_text().replace("After=local-fs.target\n", ""))], ids=["gone", "another start"])
def test_the_build_stops_when_the_base_starts_the_script_in_another_way(base, change):
    """The wait of the cards lets a built-in drive go on only until this service has run, and the service goes by what is mounted then."""
    change(base / step.SERVICE)
    assert step.SERVICE in step.main(base) and (base / step.SCRIPT).read_text() == BASES.read_text()


def test_what_the_base_chooses_and_how_it_mounts_stays(pc):
    """The mount options and the kinds of file systems are the base's."""
    old, new = BASES.read_text(), (pc.folder / "root" / step.SCRIPT).read_text()
    for piece in ("FS_MAPPINGS = {", '"systemd-mount",\n            "--collect",\n            "--no-block",', "not in FS_MAPPINGS.keys()", 'if block_dev["hotplug"]:'):
        assert old.count(piece) == new.count(piece) == 1
    assert old[old.index("FS_MAPPINGS"):old.index('""" Key')] in new


def test_the_build_stops_when_a_place_is_there_twice_or_not_at_all(base, monkeypatch):
    """Somebody has read the new script and written its SHA-256 into AS_READ, and forgot the pieces."""
    script = base / step.SCRIPT
    for old, new in (("\ndef main() -> None:\n", "\ndef start() -> None:\n"), ('            dev["name"],\n        ]\n', '            dev["name"],\n        ] + []\n'), ("import subprocess\n", "import subprocess\n\nimport os\nimport subprocess\n")):
        text = BASES.read_text().replace(old, new, 1)
        assert text != BASES.read_text()
        script.write_text(text)
        monkeypatch.setattr(step, "AS_READ", hashlib.sha256(text.encode()).hexdigest())
        assert "no single place for" in step.main(base) and script.read_text() == text


def test_a_partition_with_a_higher_number_is_mounted_too(pc):
    """GL-64: the base's patterns have one digit at the end. A whole disk, a card and what is no partition name stay out."""
    names = ["nvme0n1p9", "nvme0n1p10", "nvme10n1p2", "sda11", "sdaa1"]
    for name in (*names, "sdb", "nvme0n1", "mmcblk0p1", "loop0", "nvme0n1p10x", "xsda1"):
        pc.drive(name, label=f"D-{name}")
    assert pc.start() == {name: f"D-{name}" for name in names} and pc.code == 0, pc.said


@pytest.mark.parametrize("where", [["/sysroot", "/var"], ["/"], ["/var/home", "/etc"]])
def test_the_second_disk_of_the_running_system_is_no_drive(pc, where):
    """GL-41: TGOS as one btrfs over two disks. lsblk shows the places of the first disk only, and the base mounted the second one: the system's own folders once more, writable."""
    pc.drive("sda3", label="fedora", fstype="btrfs", uuid="99999999-s", mountpoints=where)
    pc.drive("sdb1", label="fedora", fstype="btrfs", uuid="99999999-s")
    pc.drive("sdc1", label="Games", fstype="btrfs", uuid="11111111-a")
    pc.drive("sdd1", label="Pool", fstype="btrfs", uuid="22222222-b", mountpoints=["/var/mnt/pool"])
    pc.drive("sde1", label="Pool", fstype="btrfs", uuid="22222222-b")                             # a pool of the person's own stays as it was: a library may have been added there
    assert pc.start() == {"sdc1": "Games", "sde1": "Pool"} and "sdb1: it belongs to the file system of the running system" in pc.said


def test_the_image_has_it():
    build = (REPO / "image/build/build.sh").read_text()
    assert build.count('\npython3 "$CTX/image/build/built-in-drives.py"\n') == 1


# --- two drives with one name (IN-10) ----------------------------------------------------------------------------------------------------------

def test_two_drives_with_one_name_are_both_mounted_and_so_are_the_others(pc):
    pc.drive("sda1", label="Games", uuid="11111111-a")
    pc.drive("sdb1", label="Games", uuid="22222222-b")
    pc.drive("sdc1", label="Other", fstype="btrfs")
    assert pc.start() == {"sda1": "Games", "sdb1": "Games-22222222", "sdc1": "Other"} and pc.code == 0, pc.said


def test_each_keeps_its_folder_in_another_order_and_without_the_other(pc):
    for name, uuid in (("sda1", "11111111-a"), ("sdb1", "22222222-b"), ("sdc1", "33333333-c")):
        pc.drive(name, label="Games", uuid=uuid)
    both = {"sda1": "Games", "sdb1": "Games-22222222"}
    assert pc.start("sda1", "sdb1") == pc.start("sdb1", "sda1") == both, pc.said
    assert pc.start("sdb1") == {"sdb1": "Games-22222222"} and pc.start("sdb1", "sda1") == both
    assert pc.start("sdc1", "sda1") == {"sda1": "Games", "sdc1": "Games-33333333"}                   # a new drive takes no other one's folder
    assert pc.start("sdb1") == {"sdb1": "Games-22222222"}                                            # and one that stayed away meanwhile keeps its own
    pc.places.write_text("[1, {")
    assert pc.start("sda1", "sdb1") == both, pc.said


def test_a_new_drive_in_the_place_of_the_old_one_gets_the_old_ones_folder(pc):
    pc.drive("sda1", label="Games", uuid="11111111-a")
    pc.drive("sdb1", label="Games", uuid="22222222-b")
    assert pc.start("sda1") == {"sda1": "Games"} and pc.start("sdb1") == {"sdb1": "Games"}


def test_a_new_name_is_the_new_folder(pc):
    pc.drive("sda1", label="Games")
    pc.start()
    pc.drives[0]["label"] = "Steam"
    assert pc.start() == {"sda1": "Steam"}


def test_a_partitions_name_and_a_name_with_spaces(pc):
    pc.drive("sda1", partlabel="Basic data", uuid="11111111-a")
    pc.drive("sdb1", partlabel="Basic data", uuid="22222222-b")
    pc.drive("sdc1", label="My Games", uuid="33333333-c")
    pc.drive("sdd1", label="My_Games", uuid="44444444-d")
    assert pc.start() == {"sda1": "Basic_data", "sdb1": "Basic_data-22222222", "sdc1": "My_Games", "sdd1": "My_Games-44444444"} and pc.code == 0, pc.said


def test_copies_of_one_drive(pc):
    """A drive copied block by block has the same UUID. Two of them have places, a third has none."""
    for name in ("sda1", "sdb1", "sdc1"):
        pc.drive(name, label="Games", uuid="11111111-a")
    for _ in range(2):
        assert pc.start() == {"sda1": "Games", "sdb1": "Games-11111111"} and pc.code == 0 and "sdc1: another drive has its name and its UUID" in pc.said


def test_a_folder_that_is_in_use_is_not_given_again(pc):
    pc.drive("sda1", label="Games", uuid="11111111-a", mountpoints=["/run/media/system/Games"])
    pc.drive("sdb1", label="Games", uuid="22222222-b")
    assert pc.start() == {"sdb1": "Games-22222222"}


def test_a_drive_that_the_desktop_has_mounted_takes_no_name_away(pc):
    pc.drive("sda1", label="Games", uuid="11111111-a", mountpoints=["/run/media/player/Games"])
    pc.drive("sdb1", label="Games", uuid="22222222-b")
    assert pc.start() == {"sdb1": "Games"}


def test_a_usb_disk_never_takes_a_built_in_drives_folder(pc):
    """lsblk calls a USB disk built-in when neither the disk nor the socket says that it can be unplugged. Then the base mounts it, and the kernel finds it before an NVMe drive."""
    pc.drive("sda1", label="Games", uuid="11111111-a", subsystems="block:scsi:usb:pci")
    pc.drive("nvme0n1p1", label="Games", uuid="22222222-b", subsystems="block:nvme:pci")
    assert pc.start("sda1") == {"sda1": "Games"} and not pc.places.exists()
    assert pc.start() == {"nvme0n1p1": "Games", "sda1": "Games-11111111"}, pc.said
    assert json.loads(pc.places.read_text()) == {"22222222-b": "Games"}
    assert pc.start("nvme0n1p1") == {"nvme0n1p1": "Games"}


def test_a_btrfs_over_several_disks_has_one_folder(pc):
    for name in ("sda1", "sdb1", "sdc1"):
        pc.drive(name, fstype="btrfs", label="Pool", uuid="11111111-a")
    pc.drive("sdd1", label="Other")
    assert pc.start() == {"sda1": "Pool", "sdd1": "Other"} and pc.code == 0
    assert "sdb1: its btrfs file system has a folder already" in pc.said and "sdc1: its btrfs file system has a folder already" in pc.said
    pc.drives[0]["mountpoints"] = ["/run/media/system/Pool"]                      # the service starts once more: only the first disk is shown as mounted
    assert pc.start() == {"sdd1": "Other"}


def test_a_list_that_cannot_be_written_keeps_no_drive_away(pc):
    pc.places.parent.write_text("a file in the folder's place")
    pc.drive("sda1", label="Games")
    pc.drive("sdb1", label="Other")
    assert pc.start() == {"sda1": "Games", "sdb1": "Other"} and pc.code == 0 and "drive-places.json was not written: " in pc.said


def test_a_dry_run_writes_nothing(pc):
    pc.drive("sda1", label="Games")
    pc.env["DRY_RUN"] = "1"
    assert pc.start() == {} and "DRY_RUN ['systemd-mount'" in pc.said and not pc.places.exists()


def test_a_long_name_with_odd_letters_fits_into_a_folders_name(pc):
    for name, uuid in (("sda1", "11111111-a"), ("sdb1", "22222222-b")):
        pc.drive(name, fstype="btrfs", label="Bob's Games" + "x" * 200, uuid=uuid)
    assert pc.start()["sdb1"] == "Bob_s_Games" + "x" * 39 + "-22222222", pc.said


def test_a_partitions_name_with_a_slash_keeps_its_folder(pc):
    """udev writes it as SSD\\x2fGames, and systemd-mount takes that for the folder: such a drive was mounted in every version so far."""
    pc.drive("sda1", partlabel="SSD/Games")
    assert pc.start() == {"sda1": "SSD/Games"} and pc.code == 0, pc.said


@pytest.mark.parametrize("label, folder", [("Games/Steam", "Games_Steam-11111111"), (".", ".-11111111"), ("..", "..-11111111")])
def test_a_name_that_is_no_folders_name_gets_one(pc, label, folder):
    """systemd-mount would refuse such a drive when it had to find the folder itself."""
    pc.drive("sda1", label=label, uuid="11111111-a")
    pc.drive("sdb1", label="Games")
    for _ in range(2):
        assert pc.start() == {"sda1": folder, "sdb1": "Games"} and pc.code == 0, pc.said


def test_the_name_of_another_disk_in_an_old_code_page_stops_nothing(pc):
    """A USB stick that a German Windows called MÜLLER: lsblk gives its name out as it is on the stick, which is no UTF-8."""
    pc.drive("sda1", label="Games")
    pc.drive("sdb1", fstype="vfat", label="M@LLER", hotplug=True)
    (pc.folder / "bin/lsblk").write_text(f"#!/bin/sh\nLC_ALL=C sed 's/M@LLER/M\\x9aLLER/' {pc.folder}/lsblk.json\n")
    assert pc.start() == {"sda1": "Games"} and pc.code == 0, pc.said
    assert b"M\x9aLLER" in subprocess.run([pc.folder / "bin/lsblk"], capture_output=True).stdout


def test_one_that_cannot_be_mounted_does_not_stop_the_others(pc):
    pc.drive("sda1", label="Broken", broken=True)
    pc.drive("sdb1", label="Games")
    assert pc.start() == {"sdb1": "Games"} and pc.code == 1 and "sda1 was not mounted. The other drives go on." in pc.said


# --- another Linux that is hibernated (IN-05) -----------------------------------------------------------------------------------------------------

def linux(pc, **swap):
    pc.drive("sda1", label="root", is_open=True)
    pc.drive("sda2", **{"fstype": "swsuspend"} | swap)
    pc.drive("sdb1", label="home", fstype="btrfs")
    pc.drive("nvme0n1p1", label="Games")


@pytest.mark.parametrize("swap", [{}, {"type": "lvm"}, {"type": "disk"}, {"hotplug": True}])
def test_what_a_hibernated_linux_may_use_is_left_alone_on_every_disk(pc, swap):
    """`hotplug`: lsblk says that of built-in eMMC storage too, and of a USB disk. A Linux that sleeps there may have the built-in drives open as well."""
    linux(pc, **swap)
    assert pc.start() == {"nvme0n1p1": "Games"} and pc.code == 0
    for name in ("sda1", "sdb1"):
        assert f"{name}: another Linux on this PC is hibernated ({pc.folder}/dev/sda2) and may still use it. Start that Linux and shut it down." in pc.said


def test_an_ext4_without_a_journal_says_in_another_way_that_it_is_open(pc):
    linux(pc)
    pc.drive("sdc1", label="Open", is_open=True, journal=False)
    pc.drive("sdd1", label="Closed", journal=False)
    assert pc.start() == {"nvme0n1p1": "Games", "sdd1": "Closed"} and "sdc1: another Linux on this PC is hibernated" in pc.said


def test_a_usb_disk_that_opens_after_the_login_is_left_to_that(pc, tmp_path):
    """On a PC whose board doesn't say that the port is for plugging, the service took the disk named steamgames first. Then it was not at the place in Steam's list, and the other program found it mounted. With the base's
    rule switched off nothing else opens it."""
    pc.drive("sda1", label="steamgames")
    pc.drive("sdb1", label="steamgames", subsystems="block:scsi:usb:pci")
    pc.drive("sdc1", label="Games", subsystems="block:scsi:usb:pci")
    assert pc.start() == {"sda1": "steamgames", "sdc1": "Games"} and "sdb1: a USB disk with this name opens after the login" in pc.said and pc.code == 0
    rule = "/etc/udev/rules.d/99-framework-steam-automount.rules"
    text = (pc.folder / "script.py").read_text()
    assert text.count(rule) == 1
    (pc.folder / "script.py").write_text(text.replace(rule, str(pc.folder / "off")))
    (pc.folder / "off").symlink_to("/dev/null")
    assert pc.start() == {"sda1": "steamgames", "sdb1": "steamgames-sdb1-000", "sdc1": "Games"}


def test_an_ordinary_swap_leaves_nothing_out(pc):
    """Without a hibernated Linux an ext4 that was not unmounted is a games drive after a power loss."""
    linux(pc, fstype="swap")
    assert pc.start() == {"sda1": "root", "sdb1": "home", "nvme0n1p1": "Games"}


def test_a_drive_that_cannot_be_read_counts_as_in_use(pc):
    linux(pc)
    (pc.folder / "dev/nvme0n1p1").unlink()
    assert pc.start() == {} and pc.code == 0


# --- a library whose folder is not there: `ujust check-game-drives` -------------------------------------------------------------------------------

class Player:
    def __init__(self, folder: Path):
        self.folder, self.mounts, self.drives = folder, ["36 1 0:30 / / rw - btrfs /dev/nvme0n1p2 rw"], []
        (folder / "bin").mkdir()
        self.program = CHECK

    def drive(self, name, fstype="ext4", label=None, partlabel=None, **more):
        self.drives.append({"name": f"/dev/{name}", "type": "part", "fstype": fstype, "size": "1.8T", "hotplug": False, "mountpoints": [None], "label": label, "partlabel": partlabel, "uuid": f"uuid-{name}"} | more)

    def mount(self, place, *libraries, number="", fstype="ext4", source="/dev/sdb1"):
        """NUMBER: the one that Steam wrote into the folder of a library."""
        for library in libraries:
            (self.folder / place / library / "steamapps").mkdir(parents=True)
            if number:
                (self.folder / place / library / "libraryfolder.vdf").write_text(f'"libraryfolder"\n{{\n\t"contentid"\t\t"{number}"\n\t"label"\t\t""\n}}\n')
        at = str(self.folder / place).replace(" ", "\\040")
        self.mounts.append(f"40 36 8:17 / {at} rw - {fstype} {source} rw")

    def empty_place(self, place, memory=False):
        """The folder in which a drive is mounted otherwise. What is below this test's folder counts as a place for drives, as /run/media does."""
        (self.folder / place).mkdir(parents=True)
        if memory:
            self.mounts.append(f"39 36 0:25 / {self.folder} rw - tmpfs tmpfs rw")
        text = CHECK.read_text()
        assert text.count('DRIVE_FOLDERS = ("/mnt/", ') == 1
        self.program = self.folder / "check"
        self.program.write_text(text.replace('DRIVE_FOLDERS = ("/mnt/", ', f'DRIVE_FOLDERS = ("{self.folder}/", ').replace('A_DRIVE = re.compile(r"', f'A_DRIVE = re.compile(r"{self.folder}/mnt/[^/]+|'))
        return self.folder / place

    def check(self, *libraries, first="", numbers=()):
        """FIRST: what `lsblk` does before it answers."""
        (self.folder / "bin/lsblk").write_text(f"#!/bin/sh\n{first}\ncat {self.folder}/lsblk.json\n")
        (self.folder / "bin/lsblk").chmod(0o755)
        (self.folder / "lsblk.json").write_text(json.dumps({"blockdevices": self.drives}))
        numbers = dict(enumerate(numbers))
        (self.folder / "l.vdf").write_text('"libraryfolders" {' + "".join(f' "{n}" {{ "path" "{x}" "contentid" "{numbers.get(n, "0")}" }}' for n, x in enumerate(libraries)) + " }")
        (self.folder / "mi").write_text("\n".join(self.mounts))
        done = subprocess.run([sys.executable, "-I", str(self.program), "--vdf", str(self.folder / "l.vdf"), "--mountinfo", str(self.folder / "mi"), "--home", str(self.folder)], capture_output=True, text=True,
                              env={"PATH": f"{self.folder}/bin:{os.environ['PATH']}"}, timeout=60)
        assert done.returncode in (0, 1) and not done.stderr, done.stderr
        return done.stdout


@pytest.fixture
def player(tmp_path):
    return Player(tmp_path)


GONE = "/run/media/player/Games/SteamLibrary"
ADVICE = ("If it is on another drive, open that drive in the file manager and run this again. To have it opened at every login, a USB drive too, switch it on in System Settings, "
          "under Disks & Cameras > Device Auto-Mount. A line in /etc/fstab with the option nofail mounts it at every start. By itself, TGOS mounts a built-in SSD or hard disk at the start "
          "if it has a name and a partition with ext4 or btrfs.")
TODAY = f"The folder is not there. {ADVICE}"
OTHERWISE = "If your games are on another drive, open that drive in the file manager and run this again."


def test_a_library_whose_drive_has_another_place_is_named_with_the_new_one(player):
    player.mount("system/My Bob's Games", "SteamLibrary", number="123")
    player.mount("system/Windows", "SteamLibrary", number="456")                  # nearly every library has this name
    player.drive("sdc1")
    said = player.check(GONE, numbers=["123"])
    assert f"""The folder is not there. This library is now at "{player.folder}/system/My Bob's Games/SteamLibrary". Add that path in Steam's Storage settings.\n""" in said and "sdc1" not in said and "system/Windows" not in said, said


EMPTY = {True: "This folder is in the PC's memory, not on a drive: its drive is not mounted, and a game that is installed here is gone after a restart.",
         False: "This folder is on the system's own drive (/), not on a drive of its own, although it is in a place for mounted drives. If it should be another drive, that drive is not mounted, and games "
                "installed now would fill the system drive. If it is just a folder on this drive, this does not apply."}


@pytest.mark.parametrize("memory", [True, False])
def test_the_empty_place_of_a_drive_is_a_library_that_is_not_there(player, memory):
    """The drive is open somewhere else, and its old folder is still there. The check said that the drive is not mounted; without that folder it named the new place."""
    here = player.empty_place("mnt/games", memory)
    assert f"PROBLEM: {EMPTY[memory]} {ADVICE}\n" in player.check(here, numbers=["123"])
    player.mount("media/Other", "", number="456")
    assert f"PROBLEM: {EMPTY[memory]} {ADVICE}\n" in player.check(here, numbers=["123"])
    player.mount("media/Games", "", number="123", source="/dev/sdc1")
    there = f"{player.folder}/media/Games"
    said = player.check(here, numbers=["123"])
    assert f'PROBLEM: Its drive is not mounted in this place. This library is now at "{there}". Add that path in Steam\'s Storage settings.\n' in said and EMPTY[memory] not in said, said
    said = player.check(here, there, numbers=["123", "123"])
    assert f'NOTE: This is an old line in Steam\'s list. The library is now at "{there}", and Steam has that path too. There is nothing to do.' in said and EMPTY[memory] not in said
    said = player.check(here)
    assert f'{EMPTY[memory]} Libraries that may be this one are at "{there}" and "{player.folder}/media/Other".' in said


@pytest.mark.parametrize("memory", [True, False])
def test_a_drive_of_a_hibernated_linux_is_not_to_be_opened_because_its_place_is_empty(player, memory):
    here = player.empty_place("mnt/games", memory)
    player.drive("sda1", label="Games")
    player.drive("sda2", fstype="swsuspend")
    said = player.check(here, numbers=["123"])
    assert f"{EMPTY[memory]} Another Linux on this PC was hibernated" in said and "Don't open the drive in the file manager before that." in said and OTHERWISE in said and ADVICE not in said


def test_a_folder_with_another_number_is_another_library(player):
    """A library that was deleted from the home folder is not the one on the games drive."""
    player.mount("a", "SteamLibrary", number="456")
    said = player.check(player.folder / "SteamLibrary", numbers=["123"])
    assert TODAY in said and f"{player.folder}/a" not in said


@pytest.mark.parametrize("on_the_drive, in_the_list", [("", ""), ("123", ""), ("", "123"), ("0", "0"), ("123", "0")])
def test_without_two_numbers_to_compare_it_is_no_more_than_a_hint(player, on_the_drive, in_the_list):
    player.mount("a", "SteamLibrary", number=on_the_drive)
    said = player.check(GONE, numbers=[in_the_list])
    assert f'The folder is not there. A library that may be this one is at "{player.folder}/a/SteamLibrary". Look whether your games are in it. If they are, add that path in Steam\'s Storage settings. {ADVICE}' in said, said
    assert "is now at" not in said


def test_the_number_decides_and_not_the_longest_end_of_the_path(player):
    player.mount("a", "Games/SteamLibrary")
    player.mount("b", "SteamLibrary", number="123")
    assert f'now at "{player.folder}/b/SteamLibrary". Add that path' in player.check(GONE, numbers=["123"])
    assert f'may be this one is at "{player.folder}/a/Games/SteamLibrary". Look' in player.check(GONE)


def test_a_damaged_number_is_none(player):
    player.mount("a", "SteamLibrary", number="123")
    for text in ("", '"libraryfolder"', '"libraryfolder" "x"', '"libraryfolder" { "contentid" { } }', '"a" {' * 5000, "\0\xff"):
        (player.folder / "a/SteamLibrary/libraryfolder.vdf").write_text(text)
        assert "A library that may be this one is at" in player.check(GONE, numbers=["123"]), text


@pytest.mark.parametrize("fstype", ["ntfs", "ntfs3", "fuseblk", "exfat", "vfat"])
def test_a_drive_from_windows_is_never_proposed(player, fstype):
    """The next run would warn of the very same library."""
    player.mount("Data", "SteamLibrary", number="123", fstype=fstype)
    for number in ("123", ""):
        assert TODAY in (said := player.check(GONE, numbers=[number])) and f"{player.folder}/Data" not in said


def test_only_drives_are_searched_and_not_the_system_itself(player):
    player.mount("share", "SteamLibrary", source="server:/share", fstype="nfs4")
    player.mounts.append("41 36 8:18 / / rw - ext4 /dev/sda3 rw")
    (player.folder / "x/SteamLibrary/steamapps").mkdir(parents=True)
    assert TODAY in player.check(f"/run/media/player{player.folder}/x/SteamLibrary") and TODAY in player.check(GONE)


def test_a_library_that_is_in_the_list_too_is_another_one(player):
    player.mount("a", "SteamLibrary")
    assert TODAY in player.check(GONE, player.folder / "a/SteamLibrary")
    player.mount("b", "SteamLibrary")
    assert f'is at "{player.folder}/b/SteamLibrary". Look' in player.check(GONE, player.folder / "a/SteamLibrary")
    assert f'Libraries that may be this one are at "{player.folder}/a/SteamLibrary" and "{player.folder}/b/SteamLibrary". Look whether your games are in one of them. If they are, add its path in' in player.check(GONE)


def test_another_library_at_the_path_of_the_list_is_told_of(player):
    """Two drives with one name, plugged in the other way around: the path is there, and the games in Steam's list are not. The tool called that library fine."""
    player.mount("a", "SteamLibrary", number="222")
    player.mount("b", "SteamLibrary", number="111", source="/dev/sdc1")
    here, there = player.folder / "a/SteamLibrary", player.folder / "b/SteamLibrary"
    said = player.check(here, numbers=["111"])
    assert f'PROBLEM: Another library is in this place now, not the one that Steam\'s list means. That one is at "{there}": add that path in Steam\'s Storage settings.' in said
    assert "Another library" not in player.check(here, numbers=["222"]) and "Another library" not in player.check(here, numbers=[""])
    said = player.check(here, numbers=["333"])
    assert "Another library is in this place now" in said and "Two drives may have the same name." in said
    said = player.check(here, there, numbers=["111", "222"])                        # each is at the other's path
    assert said.count("NOTE: Another library is in this place now") == 2 and all(f'That one is at "{x}", and Steam has that path too.' in said for x in (here, there))


def test_a_listed_path_with_another_library_does_not_hide_the_right_one(player):
    player.mount("a", "SteamLibrary", number="111")
    said = player.check(GONE, player.folder / "a/SteamLibrary", numbers=["111", "222"])
    assert "old line" not in said and f'"{player.folder}/a/SteamLibrary"' in said.split("Another library")[0]


def test_the_old_line_of_a_library_that_was_added_again_is_no_problem(player):
    player.mount("a", "SteamLibrary", number="123")
    said = player.check(GONE, player.folder / "a/SteamLibrary", numbers=["123", "123"])
    assert f'  NOTE: This is an old line in Steam\'s list. The library is now at "{player.folder}/a/SteamLibrary", and Steam has that path too. There is nothing to do.' in said and "PROBLEM: The folder" not in said, said


def test_copies_of_one_library(player):
    player.mount("a", "SteamLibrary", number="123")
    player.mount("b", "SteamLibrary", number="123")
    assert f'now at "{player.folder}/a/SteamLibrary" and "{player.folder}/b/SteamLibrary". These are copies of one library: add the path of the one that you use in Steam\'s' in player.check(GONE, numbers=["123"])


def test_a_drive_that_is_mounted_in_two_places_counts_once(player):
    """As a btrfs of two disks can be. A link stands for the second mount: it is the same folder of the same file system."""
    player.mount("Pool", "SteamLibrary")
    (player.folder / "Pool-2").symlink_to(player.folder / "Pool")
    player.mounts.append(player.mounts[-1].replace("/Pool ", "/Pool-2 "))
    assert "Pool-2" not in player.check(GONE)
    assert TODAY in player.check(GONE, player.folder / "Pool/SteamLibrary")


def test_a_library_that_is_a_drive_itself(player):
    player.mount("new", "", "Games")
    assert f'is at "{player.folder}/new". Look' in player.check("/run/media/player/Games")
    assert TODAY in player.check("/run/media/player/Games/Other")                 # only a library that was a drive itself is looked for as one


def test_without_such_a_drive_todays_advice_stays(player):
    player.mount("empty")
    said = player.check(GONE)
    assert TODAY in said and "By itself, TGOS mounts a built-in SSD or hard disk at the start if it has a name and a partition with ext4 or btrfs.\n" in said, said


def test_the_name_of_another_disk_in_an_old_code_page_does_not_hide_the_drives(player):
    player.drive("sdb1")
    player.drive("sdc1", fstype="vfat", label="M@LLER", hotplug=True)
    player.check(GONE)
    (player.folder / "bin/lsblk").write_text(f"#!/bin/sh\nLC_ALL=C sed 's/M@LLER/M\\x9aLLER/' {player.folder}/lsblk.json\n")
    done = subprocess.run([sys.executable, "-I", str(CHECK), "--vdf", str(player.folder / "l.vdf"), "--mountinfo", str(player.folder / "mi"), "--home", str(player.folder)], capture_output=True, text=True,
                          env={"PATH": f"{player.folder}/bin:{os.environ['PATH']}"}, timeout=60)
    assert "a built-in drive without a name: /dev/sdb1" in done.stdout and not done.stderr, done


def test_a_drive_without_a_name_gets_the_way_to_one(player):
    """After today's advice: the drive without a name may be the other Linux, and the library on a USB disk that is not open."""
    player.drive("sda1", fstype="ntfs")
    player.drive("sdb1", fstype="btrfs")
    said = player.check(GONE)
    assert TODAY in said and "without a name: /dev/sdb1 (btrfs, 1.8T)." in said and "Edit Filesystem" in said and "/run/media/system/Games." in said and "sda1" not in said, said


@pytest.mark.parametrize("label", ["Games", None])
def test_a_drive_without_a_partition_needs_a_place_in_fstab(player, label):
    player.drive("sdb", type="disk", label=label)
    said = player.check(GONE)
    assert TODAY in said and f"a built-in drive without a partition: /dev/sdb ({label or 'ext4'}, 1.8T). To have it at every start, give it a place in /etc/fstab." in said and "without a name" not in said, said


@pytest.mark.parametrize("more", [{"hotplug": True}, {"mountpoints": ["/x"]}, {"name": "mmcblk0p1"}, {"fstype": "xfs"}, {"label": "Games"}, {"partlabel": "Games"}])
def test_a_drive_that_a_name_would_not_help_is_not_named(player, more):
    player.drive(**{"name": "sdb1"} | more)
    assert "This PC has" not in (said := player.check(GONE)) and TODAY in said


def test_the_second_disk_of_a_btrfs_that_is_mounted_is_not_named(player):
    """lsblk shows such a file system as mounted at its first disk only."""
    player.drive("sdb1", fstype="btrfs", uuid="one", mountpoints=["/x"])
    player.drive("sdc1", fstype="btrfs", uuid="one")
    assert "sdc1" not in player.check(GONE)
    player.drive("sda2", fstype="swsuspend")
    assert "sdc1" not in player.check(GONE)


@pytest.mark.parametrize("swap", [{}, {"hotplug": True}, {"name": "mapper/vg-swap", "type": "lvm"}])
def test_a_drive_that_a_hibernated_linux_may_use_is_named_with_the_way_out(player, swap):
    player.drive("sda1", label="Games")
    player.drive(**{"name": "sda2", "fstype": "swsuspend"} | swap)
    player.drive("sdb1", fstype="btrfs")                                          # whoever opens one of these would do the same harm, name or not, and in the file manager all of them are one click away
    player.drive("mmcblk0p2", fstype="xfs", hotplug=True)
    player.drive("mapper/vg-home", type="lvm")
    player.drive("sdc1", label="MyUSB", hotplug=True)
    said = player.check(GONE)
    assert "may still be using /dev/sda1 (Games, 1.8T) and /dev/sdb1 (btrfs, 1.8T) and /dev/mmcblk0p2 (xfs, 1.8T) and /dev/mapper/vg-home (ext4, 1.8T)." in said, said
    assert "Start the other Linux, shut it down, and start TGOS again. Don't open the drive in the file manager before that." in said
    assert f"choose the partition {player.drives[1]['name']}," in said and OTHERWISE in said and ADVICE not in said and "This PC has" not in said, said


def test_the_drive_of_a_hibernated_linux_is_not_to_be_opened_for_another_library_either(player):
    """Two drives called Games, and the one with the library belongs to the Linux that is asleep: "Open the other drive in the file manager" was the way to damage it."""
    player.mount("a", "SteamLibrary", number="222")
    player.drive("sdb1", label="Games")
    here = player.folder / "a/SteamLibrary"
    assert "Two drives may have the same name. Open the other drive in the file manager and run this again." in player.check(here, numbers=["111"])
    player.drive("sdb2", fstype="swsuspend")
    said = player.check(here, numbers=["111"])
    assert "Another library is in this place now, not the one that Steam's list means. Another Linux on this PC was hibernated" in said and "may still be using /dev/sdb1 (Games, 1.8T)." in said, said
    assert "Don't open the drive in the file manager before that." in said and "Open the other drive" not in said


@pytest.mark.parametrize("first", ["sleep 3", "exit 1"])
def test_nobody_is_sent_to_a_drive_when_nothing_is_known_of_the_drives(player, first):
    """A PC with a slow disk: the list came after 2 seconds, the warning was gone without a word, and "open that drive in the file manager" stood in its place."""
    player.mount("a", "SteamLibrary", number="222")
    player.drive("sda1", label="Games")
    player.drive("sda2", fstype="swsuspend")
    for said in (player.check(GONE, first=first), player.check(player.folder / "a/SteamLibrary", numbers=["111"], first=first)):
        assert "TGOS doesn't know if another Linux on this PC was hibernated and still uses one of them. Run this check again before you open a drive." in said, said
        assert "in the file manager" not in said and "Two drives may have the same name" not in said and "Auto-Mount" not in said


def test_a_hint_does_not_hide_the_hibernated_linux(player):
    player.mount("Other", "SteamLibrary")
    player.drive("sda1", label="Games")
    player.drive("sda2", fstype="swsuspend")
    said = player.check(GONE)
    assert said.index("was hibernated") < said.index("A library that may be this one is at") < said.index(OTHERWISE)


@pytest.mark.parametrize("drive", [{"name": "sdb1", "fstype": "xfs"}, {"name": "mmcblk0p2", "hotplug": True}, {"name": "mapper/vg-home", "type": "lvm"}])
def test_a_drive_that_tgos_does_not_mount_itself_is_named_beside_a_hibernated_linux_too(player, drive):
    """It is the only one: TGOS leaves it closed in any case, but the other Linux may have it open."""
    player.drive("sda2", fstype="swsuspend")
    player.drive(**drive)
    said = player.check(GONE)
    assert f"may still be using /dev/{drive['name']} (" in said and TODAY not in said, said


def test_the_swap_of_a_linux_that_was_shut_down_is_no_hibernated_one(player):
    player.drive("sda2", fstype="swap")
    player.drive("sdb1", label="Games")
    assert "hibernated" not in (said := player.check(GONE)) and "sda2" not in said and TODAY in said, said


def test_a_hibernated_linux_that_may_use_no_drive_is_not_blamed(player):
    player.drive("sda2", fstype="swsuspend")
    player.drive("sdc1", label="MyUSB", hotplug=True)
    assert TODAY in player.check(GONE)
