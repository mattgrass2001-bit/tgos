"""KI-606, D-498: tgos-files on the TGOS stick opens the PC's disks for reading only, also a damaged one, and says where people's files are. The commands that need disks are stand-ins here; a
real damaged btrfs is evidence/recovery-round-13/a-damaged-disk-in-the-container.txt, and the whole way from the stick is a case of the lab (lab/install-cases.py, MX-02)."""
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "image/installer/product/usr/bin/tgos-files"
LUKS, DISK, OPEN = "/dev/nvme0n1p3", "/dev/sda2", "/dev/mapper/tgos-files-1"


@pytest.fixture
def pc(tmp_path):
    """`run(disks, works=…)`: DISKS {device: type}, WORKS {device: the mount options with which it opens, None: with none}, HOMES the folders of people on each disk that opens."""
    tools, log, disks = tmp_path / "tools", tmp_path / "log", tmp_path / "disks"
    tools.mkdir()

    def run(devices, works, homes=("home/kid",), mounted="", uid=1000):
        disks.write_text("".join(f"{d} {t}\n" for d, t in devices.items()))
        log.write_text("")
        ways = "\n".join(f'  "{d} {w}") mkdir -p ' + " ".join(f'"$at/{h}"' for h in homes) + "; exit 0 ;;" for d, w in works.items() if w)
        for name, body in {
                "lsblk": f'case "$*" in "-rnpo NAME,FSTYPE") cat {disks} ;; *MODEL*) echo "Lab\\x20Disk 1T disk" ;; "-rnpo NAME "*) echo "${{@: -1}}"; [[ -e {tmp_path}/opened ]] && echo child ;; esac; exit 0',
                "findmnt": f'[[ -n "{mounted}" ]] && echo "{mounted}"', "udevadm": "exit 0", "blkid": "exit 1",
                "cryptsetup": f'echo "cryptsetup $*" >>{log}; echo "{OPEN} btrfs" >>{disks}',
                "mount": f'echo "mount $*" >>{log}; at="${{@: -1}}"; case "$5 $4" in\n{ways}\nesac; exit 32',
                "stat": f'd="${{@: -1}}"; case "$d" in */home/ | */var/ | */root/) u=0 ;; *) u={uid} ;; esac; echo "$(command -p stat -c %d:%i "$d") $u"'}.items():
            (tools / name).write_text(f"#!/bin/bash\n{body}\n")
            (tools / name).chmod(0o755)
        text = PROGRAM.read_text().replace("[[ $EUID == 0 ]] ||", "[[ 0 == 0 ]] ||").replace("</dev/tty", "</dev/null")
        (tmp_path / "program").write_text(text)
        r = subprocess.run(["bash", tmp_path / "program"], capture_output=True, text=True, env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "TGOS_FILES_AT": str(tmp_path / "at")})
        return r, log.read_text().splitlines()

    run.at = tmp_path / "at"
    return run


def test_a_sound_disk_is_opened_without_its_journal(pc):
    r, asked = pc({DISK: "btrfs"}, {DISK: "ro,rescue=nologreplay"})
    assert asked == [f"mount -t btrfs -o ro,rescue=nologreplay {DISK} {pc.at}/1"]
    assert r.returncode == 0 and f"Your files are here:\n  {pc.at}/1/home/kid\n" in r.stdout and not r.stderr
    assert f"  cp -rT {pc.at}/1/home/kid /run/copy/kid\n" in r.stdout


def test_a_damaged_one_is_opened_all_the_same(pc):
    """The installer's rescue mode stops at the first way and says "No Linux systems found"."""
    r, asked = pc({DISK: "btrfs"}, {DISK: "ro,rescue=all"})
    assert [a.split()[4] for a in asked] == ["ro,rescue=nologreplay", "ro,rescue=all"]
    assert "is damaged, but it can still be read" in r.stderr and f"{pc.at}/1/home/kid" in r.stdout


def test_an_encrypted_disk_is_opened_read_only(pc):
    r, asked = pc({LUKS: "crypto_LUKS"}, {OPEN: "ro,rescue=all"})
    assert asked[0] == f"cryptsetup open --readonly --tries 3 {LUKS} tgos-files-1" and "Nothing shows while you type" in r.stdout
    assert f"{pc.at}/1/home/kid" in r.stdout


def test_what_the_installer_has_opened_is_taken_as_it_is(pc, tmp_path):
    (tmp_path / "opened").touch()
    (tmp_path / "sysimage/home/kid").mkdir(parents=True)
    (tmp_path / "sysimage/home/linuxbrew").mkdir()
    r, asked = pc({LUKS: "crypto_LUKS", OPEN: "btrfs"}, {}, mounted=tmp_path / "sysimage")
    assert not asked and f"Your files are here:\n  {tmp_path}/sysimage/home/kid\n\n" in r.stdout


@pytest.mark.parametrize("home", ["home/kid", "root/home/kid", "root/ostree/deploy/default/var/home/kid", "ostree/deploy/default/var/home/kid", "@home/kid", "kid"])
def test_where_homes_can_be(pc, home):
    r, _ = pc({DISK: "btrfs"}, {DISK: "ro,rescue=nologreplay"}, homes=[home])
    assert f"  {pc.at}/1/{home}\n" in r.stdout


def test_two_folders_of_one_name_do_not_end_in_one(pc):
    """Copied into the same folder, the files of the second disk would take the place of those of the first."""
    r, _ = pc({DISK: "btrfs", "/dev/sdb2": "btrfs"}, {DISK: "ro,rescue=nologreplay", "/dev/sdb2": "ro,rescue=all"}, homes=["home/kid", "home/some one"])
    copies = [x.strip() for x in r.stdout.splitlines() if x.startswith("  cp ")]
    assert copies == [f"cp -rT {pc.at}/1/home/kid /run/copy/kid", f"cp -rT {pc.at}/1/home/some\\ one /run/copy/some\\ one",
                      f"cp -rT {pc.at}/2/home/kid /run/copy/kid-2", f"cp -rT {pc.at}/2/home/some\\ one /run/copy/some\\ one-2"]


def test_nothing_there(pc):
    r, asked = pc({DISK: "btrfs"}, {DISK: None})
    assert r.returncode == 1 and len(asked) == 3
    assert f"{DISK} (Lab Disk 1T) can't be read, not even in this way." in r.stdout and "No folder with a person's files was found." in r.stdout
    r, _ = pc({DISK: "ext4"}, {DISK: "ro,noload"}, uid=0)                                              # a Linux with folders of root only
    assert r.returncode == 1 and "can't be read" not in r.stdout and "No folder with a person's files was found." in r.stdout


def test_nothing_in_it_can_write_to_a_disk():
    program = PROGRAM.read_text().split("cat <<END")[0]
    lines = [x for x in program.splitlines() if not x.lstrip().startswith("#")]
    ways = [w for x in lines if "ways=(" in x and ";;" in x for w in x.split("(")[1].split(")")[0].split()]
    assert len(ways) == 5 and all(w.startswith("ro,") and ("rescue=nologreplay" in w or "rescue=all" in w or "noload" in w or "norecovery" in w) for w in ways)
    assert [x for x in lines if "cryptsetup" in x] == [x for x in lines if "cryptsetup open --readonly" in x] and sum("mount -t" in x for x in lines) == 1
    assert not any(word in program for word in ("btrfs check", "fsck", "mkfs", "wipefs", "dd ", "zero-log"))
