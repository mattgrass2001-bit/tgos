"""A damaged card with FAT, exFAT or ext4 is not "repaired" by itself anymore, which deleted files (KI-513, D-443): tgos-card-check with the real programs that look, on made-up cards (lab/damaged_cards.py)."""
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "image/files/usr/libexec/tgos/tgos-card-check"
spec = importlib.util.spec_from_file_location("damaged_cards", REPO / "lab/damaged_cards.py")
dc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dc)
spec = importlib.util.spec_from_file_location("card_wait", REPO / "image/build/card-wait.py")
cw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cw)
TOOLS = "mkfs.exfat", "fsck.exfat", "mkfs.fat", "fsck.vfat"
pytestmark = pytest.mark.skipif(not all(shutil.which(p) for p in TOOLS), reason="exfatprogs or dosfstools is not installed")


@pytest.fixture
def pc(tmp_path):
    """The program with a systemd-run that writes down what it was asked for, a `timeout` that is over sooner, a card that is there and not open, and a kernel that plays a sound journal back."""
    (tmp_path / "bin").mkdir()
    for name, does in (("systemd-run", f'printf "%s\\n" "$@" >{tmp_path}/told'), ("timeout", '[[ "$1 $2" == "-k 5" && $3 =~ ^(300|60)$ ]] && exec /usr/bin/timeout -k 1 5 "${@:4}"'),
                       ("unshare", f'echo "$*" >>{tmp_path}/mounted; [[ "$1 $2 $3 $4 $5" == "--mount mount -t ext4 -o" && ! -e {tmp_path}/refused ]] && [[ "$6" != ro,* || ! -e {tmp_path}/fast ]] && fsck.ext4 -p -E journal_only "$7" >&2'),
                       ("blockdev", f'[[ $1 != --getro || ! -e {tmp_path}/locked ]] || {{ echo 1; exit; }}; [[ "$*" == "--getsize64 /dev/mmcblk0p1" && ! -e {tmp_path}/gone ]] || {{ echo "cannot open" >&2; exit 1; }}; echo 1000'), ("findmnt", f'[[ "$*" == "-rno TARGET /dev/mmcblk0p1" ]] && cat {tmp_path}/open 2>/dev/null')):
        (tmp_path / "bin" / name).write_text(f"#!/bin/bash\n{does}\n")
        (tmp_path / "bin" / name).chmod(0o755)

    def run(*args):
        return subprocess.run(["bash", CHECK, *args], capture_output=True, text=True, timeout=60, env={**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"})

    def look(kind, card):
        before = hashlib.sha256(card.read_bytes()).digest()
        p = run("look", kind, card)
        assert hashlib.sha256(card.read_bytes()).digest() == before, "it wrote on the card"
        assert not (tmp_path / "told").exists(), "nobody knows yet whether the card can be mounted"
        return p

    def tell(how="open", code=4, name="CARD"):
        (tmp_path / "told").unlink(missing_ok=True)
        p = run(how, str(code), name, *(["/dev/mmcblk0p1"] if how == "closed" else []))
        assert (p.returncode, p.stdout, p.stderr) == (0, "", "")
        if not (tmp_path / "told").exists():
            return None
        told = (tmp_path / "told").read_bytes().decode().splitlines()                 # it is valid UTF-8, or systemd-run would refuse it
        return told
    run.look, run.tell = look, tell
    return run


@pytest.mark.parametrize("kind", ["exfat", "vfat"])
@pytest.mark.parametrize("fault, code", [("", 0), ("dirty", 0), ("orphan", 0), ("short", 4), ("growing", 4), ("start", 4), ("entry", 4)])
def test_a_card_is_looked_at_and_never_written_to(pc, tmp_path, kind, fault, code):
    """A card that was only pulled out is opened as usual. One with a file that a repair would cut or delete is not, and neither is one whose first table is damaged: new files would go over the old ones."""
    dc.card(tmp_path / "card", kind, "CARD", fault, mib=36)
    p = pc.look(kind, tmp_path / "card")
    assert p.returncode == code, p.stdout + p.stderr
    if code:
        assert re.search("3.JPG|checksum|using second FAT", p.stdout)               # the journal says what it found


def test_a_fat_card_whose_top_folder_reads_as_empty_is_no_empty_card(pc, tmp_path):
    """It would look like a new one, and be formatted or written to. The repair of the app Disks brings its files back under other names, so the notice may name it. An empty card with a name is a sound one."""
    card = tmp_path / "card"
    dc.card(card, "vfat", "CARD", "top", mib=36)
    p = pc.look("vfat", card)
    assert p.returncode == 4 and re.search(": 0 files, [0-9]+/", p.stdout)
    p = subprocess.run(["fsck.vfat", "-a", card], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"})
    assert "in 3 chains" in p.stdout and "FSCK0002.REC" in subprocess.run(["fsck.vfat", "-nv", "-l", card], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}).stdout
    with pytest.raises(ValueError):
        dc.card(card, "exfat", "CARD", "top", mib=36)


@pytest.mark.parametrize("kind, fault", [("exfat", "short"), ("exfat", "entry"), ("vfat", "short"), ("vfat", "entry")])
def test_what_the_base_did_with_the_same_card(tmp_path, kind, fault):
    """The control: `fsck -y`, as the base ran it, takes something of the last file away."""
    card = tmp_path / "card"
    dc.card(card, kind, "CARD", fault, mib=36)
    p = subprocess.run([f"fsck.{kind}", "-y", card], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"})
    assert p.returncode == 1 and re.search("[Tt]runcat|Delete", p.stdout)


def test_the_person_hears_of_it_as_the_first_account(pc):
    told = pc.tell("open", 4, "EOS_DIGITAL")
    assert "--uid=1000" in told and "--no-block" in told and "--setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus" in told
    assert told[told.index("--uid=1000") + 3] == f"{CHECK.parent}/tgos-show-notice"
    *_, title, body = told
    assert title == "The card EOS_DIGITAL has errors" and body.startswith("You can read it, and nothing on it was changed.") and "app Disks" in body
    *_, title, body = pc.tell("closed", 4, "EOS_DIGITAL")
    assert title == "The card EOS_DIGITAL has errors" and body.startswith("It can't be opened, and nothing on it was changed.") and "read it" not in body and "app Disks" in body
    *_, title, body = pc.tell("closed", "ntfs", "CAMERA")
    assert title == "The card CAMERA can't be opened" and body.startswith("Nothing on it was changed. Windows can check") and "app Disks" in body
    for code in (5, 127):
        assert pc.tell("open", code, "")[-2] == "The card couldn't be checked"


def test_a_look_that_took_too_long_calls_nothing_damaged(pc, tmp_path):
    body = pc.tell("open", 5)[-1]
    assert "more than" not in body and "longer than five minutes" in body and "close it in the file manager and open it there again" in body and "repair" not in body.lower()
    (tmp_path / "open").write_text("/run/media/player/CARD\n")
    assert pc.tell("closed", 5)[-1].endswith("so TGOS doesn't know if the card has errors.")


@pytest.mark.parametrize("kind", ["ntfs", "vfat", "exfat", "ext4", "f2fs", "btrfs", "xfs"])
def test_a_card_that_does_not_open_is_told_of_without_a_claim(pc, kind):
    """The look found nothing, or there was none. Before, the card was just not there. `btrfs check --repair` behind the button of the app Disks can make a btrfs worse."""
    *_, title, body = pc.tell("closed", kind)
    assert title == "The card CARD can't be opened" and "has errors" not in body and "read it" not in body
    assert ("app Disks" in body) == (kind != "btrfs") and ("don't repair it" in body and "help page" in body) == (kind == "btrfs") and ("Windows" in body) == (kind == "ntfs")


def test_no_notice_is_cut_off(pc):
    """The desktop shows about 280 characters of a short notice."""
    for how, code in [("open", 6), ("closed", 6), ("open", 5), ("closed", "btrfs"), ("closed", "vfat")]:
        assert len(pc.tell(how, code)[-1]) <= 280, (how, code)


@pytest.mark.parametrize("code", [4, 5, 6, "ntfs", "btrfs", "vfat"])
def test_a_card_that_was_pulled_out_meanwhile_is_not_called_damaged(pc, tmp_path, code):
    """The look breaks off then as with a card that can't be read, and the mount fails."""
    assert pc.tell("closed", code)
    (tmp_path / "gone").touch()
    assert pc.tell("closed", code) is None


@pytest.mark.parametrize("code", [4, 6, "ntfs", "btrfs", "exfat"])
def test_a_card_that_the_person_has_opened_meanwhile_is_not_called_closed(pc, tmp_path, code):
    """udisks refuses the second mount. The person can write on it: the notice says not to. When no look found an error, there is nothing to say."""
    (tmp_path / "open").write_text("/run/media/player/CARD\n")
    if isinstance(code, str):
        assert pc.tell("closed", code) is None
    else:
        *_, title, body = pc.tell("closed", code)
        assert title == "The card CARD has errors" and body.startswith("Nothing on it was changed.") and re.search("[Ss]ave nothing new on", body) and "opened" not in body


@pytest.mark.parametrize("how, begins", [("open", "Nothing on it was changed. Copy the files that still open to another drive. Save nothing new on the card, and don't press \"Try to Fix\": a repair can empty the other files for good."),
                                          ("closed", "It can't be opened, and nothing on it was changed. Don't press \"Try to Fix\": a repair can empty its files for good.")])
def test_nobody_is_sent_to_a_repair_that_empties_files(pc, how, begins):
    *_, title, body = pc.tell(how, 6)
    assert title == "The card CARD has errors" and body.startswith(begins) and body.endswith("The help page on the Updates page of TGOS Security says how to get them back.") and "Disks" not in body


@pytest.mark.parametrize("how, begins", [("open", "You can read it, and no file on it was deleted. Copy"), ("closed", "It can't be opened, and no file on it was deleted. The app Disks")])
def test_a_card_with_ext4_is_not_called_unchanged(pc, how, begins):
    """`fsck.ext4 -p` has played its journal back."""
    *_, title, body = pc.tell(how, 7)
    assert title == "The card CARD has errors" and body.startswith(begins) and "nothing on it" not in body.lower()


EXT4 = pytest.mark.skipif(not all(shutil.which(p) for p in ("mkfs.ext4", "fsck.ext4", "debugfs")), reason="e2fsprogs is not installed")


@EXT4
def test_fsck_ext4_p_leaves_the_photo_that_y_deletes(tmp_path):
    """The words that D-443 goes by, with the test PC's own programs: one photo with a damaged entry."""
    card, photo = tmp_path / "card", tmp_path / "photo"
    photo.write_bytes(b"x" * 200000)
    with card.open("wb") as f:
        f.truncate(16 << 20)
    subprocess.run(["mkfs.ext4", "-qF", card], check=True, capture_output=True)
    for what in (f"write {photo} PHOTO.JPG", "set_inode_field PHOTO.JPG mode 0", "set_super_value state 2"):
        subprocess.run(["debugfs", "-w", "-R", what, card], check=True, capture_output=True)
    there = lambda: "200000" in subprocess.run(["debugfs", "-R", "ls -l", card], capture_output=True, text=True).stdout
    assert there() and subprocess.run(["fsck.ext4", "-p", card], capture_output=True).returncode & 4 and there()
    subprocess.run(["fsck.ext4", "-y", card], capture_output=True)
    assert not there()


def branch(pc_tools: Path, card: Path) -> tuple[str, str, str]:
    """What the lines that the build puts into the base's script do with an SD card with ext4: its two numbers at the end and the options so far, in a language that is not English."""
    lines = cw.NO_REPAIR.split('mmcblk* ]]; then\n')[1].replace("/usr/libexec/tgos/", f"{CHECK.parent}/")
    p = subprocess.run(["bash", "-euo", "pipefail", "-c", f'declare -i ret; ret=0; OPTS=rw\n{lines}printf "\n%s %s %s" "$ret" "${{TGOS_FOUND:-}}" "$OPTS"'], capture_output=True, text=True, timeout=60,
                       env={**os.environ, "PATH": f"{pc_tools}:{os.environ['PATH']}", "DEVICE": str(card), "DEVBASE": "mmcblk0p1", "ID_FS_TYPE": "ext4", "LANG": "de_DE.UTF-8"})
    assert p.returncode == 0, p.stdout + p.stderr
    ret, found, options = p.stdout.splitlines()[-1].split(" ")
    return ret, found, options


@EXT4
def test_an_ext4_card_keeps_the_names_of_files_whose_entries_read_as_empty(pc, tmp_path):
    """`fsck.ext4 -p` stops at a damaged entry, but not at an empty one: it deletes the name, ends with 1, and the card was opened for writing without a word."""
    card, control = tmp_path / "ext4", tmp_path / "control"
    dc.ext4(card, "CARD", mib=16)
    shutil.copyfile(card, control)
    assert len(dc.photos(card)) == 20
    assert subprocess.run(["fsck.ext4", "-p", control], capture_output=True).returncode == 1 and 0 < len(dc.photos(control)) < 20
    assert pc.look("ext4", card).returncode == 7
    assert branch(tmp_path / "bin", card) == ("4", "7", "rw,noload") and len(dc.photos(card)) == 20


@EXT4
@pytest.mark.parametrize("does, ends", [((), "0"), (("set_super_value state 2",), "1"), (("set_super_value free_blocks_count 5", "set_super_value state 2"), "1")], ids=["sound", "only marked", "a wrong count"])
def test_an_ext4_card_that_no_file_is_harmed_on_is_repaired_as_before(pc, tmp_path, does, ends):
    card = tmp_path / "ext4"
    with card.open("wb") as f:
        f.truncate(16 << 20)
    subprocess.run(["mkfs.ext4", "-qF", card], check=True, capture_output=True)
    for what in does:
        dc.debugfs(card, what)
    assert pc.look("ext4", card).returncode == 0
    assert branch(tmp_path / "bin", card) == (ends, "", "rw") and re.search("Filesystem state: +clean\n", dc.debugfs(card, "show_super_stats -h"))


@EXT4
@pytest.mark.parametrize("does", [(), ("clri <12>", "set_super_value state 2")], ids=["", "with a lost entry"])
def test_an_ext4_card_with_a_damaged_journal_keeps_it_and_every_name(pc, tmp_path, does):
    """`fsck.ext4 -p` throws it away, and the last photos in it without a word."""
    card = tmp_path / "ext4"
    dc.ext4(card, "CARD", mib=16, journal=True)
    for what in does:
        dc.debugfs(card, what)
    as_it_was = card.read_bytes()
    assert pc("play", card).returncode == 0 and pc.look("ext4", card).returncode == 7
    assert branch(tmp_path / "bin", card) == ("4", "7", "rw,noload") and card.read_bytes() == as_it_was and len(dc.photos(card)) == 20


@pytest.fixture
def pulled(tmp_path) -> Path:
    """A card that was pulled out while something was written: the entries of its last photos are whole only in its journal."""
    card = tmp_path / "ext4"
    (tmp_path / "photos").mkdir()
    for number in range(1, 21):
        (tmp_path / f"photos/P{number}.JPG").write_bytes(bytes([64 + number]) * dc.SIZE)
    with card.open("wb") as f:
        f.truncate(16 << 20)
    subprocess.run(["mkfs.ext4", "-qF", "-b", "4096", "-d", tmp_path / "photos", card], check=True, capture_output=True)
    last = max(dc.photos(card).values())
    dc.pulled_out(card, int(re.search(r"located at block ([0-9]+)", dc.debugfs(card, f"imap <{last}>"))[1]))
    assert len(dc.photos(card)) == 20 and not whole(card)
    return card


def whole(card: Path) -> bool:
    """All 20 photos of the card have a name and what was in them, and no program finds an error."""
    return all(dc.debugfs(card, f"cat P{n}.JPG") == chr(64 + n) * dc.SIZE for n in range(1, 21)) and subprocess.run(["fsck.ext4", "-fn", card], capture_output=True).returncode == 0


@EXT4
def test_an_ext4_card_that_was_pulled_out_opens_as_usual_with_what_is_in_its_journal(pc, tmp_path, pulled):
    """In a place that only that one program sees, or the desktop would take the card for opened."""
    assert branch(tmp_path / "bin", pulled) == ("0", "", "rw")
    assert (tmp_path / "mounted").read_text() == f"--mount mount -t ext4 -o ro,nosuid,nodev,noexec,errors=remount-ro,noinit_itable {pulled} /tmp\n"
    assert whole(pulled)


@EXT4
def test_a_journal_that_the_kernel_plays_back_only_on_a_card_open_for_writing(pc, tmp_path, pulled):
    """fast_commit. `fsck.ext4` throws a part of it away."""
    (tmp_path / "fast").touch()
    assert branch(tmp_path / "bin", pulled) == ("0", "", "rw") and len((tmp_path / "mounted").read_text().splitlines()) == 2 and whole(pulled)


@EXT4
def test_a_journal_that_the_kernel_refuses_is_still_there_afterwards(pc, tmp_path, pulled):
    (tmp_path / "refused").touch()
    as_it_was = pulled.read_bytes()
    assert pc("play", pulled).returncode == 7
    assert branch(tmp_path / "bin", pulled) == ("4", "7", "rw,noload") and pulled.read_bytes() == as_it_was


@EXT4
def test_a_card_with_its_lock_switch_on_is_not_called_damaged_for_what_is_in_its_journal(pc, tmp_path, pulled):
    (tmp_path / "locked").touch()
    assert branch(tmp_path / "bin", pulled) == ("4", "9", "rw,noload") and not (tmp_path / "mounted").exists()
    dc.debugfs(pulled, "feature ^needs_recovery")
    assert branch(tmp_path / "bin", pulled) == ("8", "", "rw,noload") and not (tmp_path / "mounted").exists()
    for how, says in (("open", "You can read it, but what was saved on it last may be missing. To get it back, turn its lock switch off"), ("closed", "It can't be opened while its lock switch is on. Turn the switch off")):
        *_, title, body = pc.tell(how, 9)
        assert title == "The card CARD is locked" and body.startswith(says) and "repair" not in body


@EXT4
def test_a_journal_with_nothing_in_it_is_not_played_back(pc, tmp_path):
    """On a card with the mark of an error the kernel leaves the word that there is something, but the journal has no beginning."""
    card = tmp_path / "ext4"
    dc.ext4(card, "CARD", mib=16, journal=True)
    with card.open("wb") as f:
        f.truncate(16 << 20)
    subprocess.run(["mkfs.ext4", "-qF", card], check=True, capture_output=True)
    assert pc("play", card).returncode == 0
    dc.debugfs(card, "feature needs_recovery")
    assert "needs_recovery" in dc.debugfs(card, "show_super_stats -h") and pc("play", card).returncode == 0 and not (tmp_path / "mounted").exists()


@pytest.mark.parametrize("said, ended, code", [
    ("Entry 'A' in /DCIM (12) has deleted/unused inode 48.  Clear? no", 4, 7), ("Directory inode 12, block #0, offset 0: directory corrupted\nSalvage? no", 4, 7),
    ("Unattached zero-length inode 48.  Clear? no", 4, 0), ("Unattached zero-length inode 48.  Clear? no\nInode 9 has illegal block(s).  Clear? no", 4, 7),
    ("Entry 'Unattached zero-length inode 48.  Clear? no' in / (2) has deleted/unused inode 48.  Clear? no", 4, 7),
    ("Feature orphan_present is set but orphan file is clean.  Clear? no", 4, 0), ("Orphan file (inode 12) block 26 is not clean.\nClear? no\n\nFailed to initialize orphan file.\nRecreate? no", 4, 0),
    ("Orphan file (inode 12) block 26 is not clean.\nClear? no\n\nInode 9 is a zero-length directory.  Clear? no", 4, 7), ("Orphan file (inode 12) block 26 is not clean.\nInode 9 has illegal block(s).  Clear? no", 4, 7),
    ("Journal superblock is corrupt.\nFix? no", 4, 7), ("Superblock has_journal flag is clear, but a journal is present.\nClear? no\n\nPass 1: Checking inodes, blocks, and sizes", 0, 7), ("My_Journal: clean, 12/4096 files, 3000/16384 blocks", 0, 0), ("Superblock has an invalid journal (inode 8).\nClear? no", 4, 7), ("Journal inode is not in use, but contains data.  Clear? no", 4, 7),
    ("Entry 'Journal superblock is corrupt.' in / (2) has an incorrect filetype (was 1, should be 2).\nFix? no", 4, 0),
    ("Free blocks count wrong (5, counted=9).\nFix? no", 4, 0), ("Inode 9, i_size is 4096, should be 20000.  Fix? no", 4, 0), ("", 0, 0),
    ("Error reading block 40 (Input/output error).  Ignore error? no", 8, 7), ("", 139, 7), ("", 127, 7)])
def test_what_the_look_at_ext4_goes_by(pc, tmp_path, said, ended, code):
    stand_in(tmp_path, "ext4", said, ended)
    assert pc.look("ext4", tmp_path / "card").returncode == code


def test_another_part_of_the_first_table_is_damaged(pc, tmp_path):
    """The repair of the app Disks (`fsck.vfat -a`, the same as -y) goes by the damaged table then, and empties files that are whole on the card and in the second table."""
    card = tmp_path / "card"
    dc.card(card, "vfat", "CARD", "table", mib=36)
    assert pc.look("vfat", card).returncode == 6
    p = subprocess.run(["fsck.vfat", "-a", card], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"})
    assert "Using first FAT" in p.stdout and p.stdout.count("Truncating file to 0 bytes") == 2
    dc.card(card, "vfat", "CARD", "start", mib=36)
    p = subprocess.run(["fsck.vfat", "-a", card], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"})
    assert "using second FAT" in p.stdout and "Truncating" not in p.stdout                       # here it is right
    with pytest.raises(ValueError):
        dc.card(card, "exfat", "CARD", "table", mib=36)


@pytest.mark.parametrize("name, shown", [
    ("", "The card has errors"), ("Été 2026", "The card Été 2026 has errors"), ("<b>x</b>\\n&", "The card _b_x__b__n_ has errors"), ('A" is fine. "B', "The card A_ is fine. _B has errors"), ("旅行写真家族二〇二六年", "The card 旅行写真家族二〇二六年 has errors"),
    ("ö" * 40, f"The card {'ö' * 32} has errors"), ("A\nOpen it.\nNow", "The card A_Open it._Now has errors")])
def test_a_card_does_not_speak_in_tgos_words(pc, name, shown):
    assert pc.tell(name=name)[-2] == shown


END, MUCH = "/dev/mmcblk0p1: 3 files, 192/120958 clusters", "/A\n  Contains a free cluster (12). Assuming EOF.\n" * 9000


@pytest.mark.parametrize("words, code, want", [
    ("There is no label in boot sector, but there is volume label 'X' in root directory", 1, 0), ("FATs differ but appear to be intact.\n  Using first FAT.", 1, 0), ('Orphaned long file name part "x"\n  Auto-deleting.', 1, 0),
    ('Orphaned long file name part "truncated.jpg"\n  Auto-deleting.', 1, 0), ("/unreadable.jpg\n  Bad short file name (a?).", 1, 0),
    ("FATs differ - using second FAT.", 1, 4), ("FATs differ but appear to be intact.\n  Using first FAT.\n/A\n  Contains a free cluster (12). Assuming EOF.", 1, 6), ("FATs differ - using first FAT.\n/A\n  Contains a free cluster (12). Assuming EOF.", 1, 6),
    pytest.param("FATs differ but appear to be intact.\n  Using first FAT.\n" + MUCH, 1, 6, id="400 KB, two tables"), pytest.param(MUCH, 1, 4, id="400 KB"), ("/A\n  Contains a free cluster (12). Assuming EOF.", 1, 4), ("/A\n  Cluster 3 out of range (9 > 7). Setting to EOF.", 1, 4), ("/A\n  Circular cluster chain. Truncating to 3 clusters.", 1, 4),
    ("/A  and\n/B\n  share clusters.", 1, 4), ("/DIR\n  Has a large number of bad entries. (3/4)", 1, 4), ("/A\n  Duplicate directory entry.\n  First  Size 3 bytes", 1, 4), (" Start does point to root directory. Deleting dir. ", 1, 4), ("/DIR/SUB\n Start does point to containing directory. Deleting entry. ", 1, 4),
    ("Bad FAT32 root directory! (bad start cluster 1)", 1, 4), ("No root directory! Creating a new one.", 1, 4), ("Root directory has zero size", 1, 4), ("  Cluster 7 is unreadable. Skipping it.", 1, 4), ("Got 0 bytes instead of 512 at 0", 1, 4),
    ("Internal error: something", 1, 4), ("", 2, 4), ("anything", 8, 4), ("", 127, 4)])
def test_what_fsck_fat_says_decides(pc, tmp_path, words, code, want):
    """Its exit code is 1 for a label that differs as well as for a file that a repair would cut. An exit code that it does not explain counts as damage. The more is damaged the more it says: what a pipe can't hold must not
    turn the answer into "sound"."""
    stand_in(tmp_path, "vfat", f"{words}\n\nLeaving filesystem unchanged.\n{END}", code)
    assert {pc.look("vfat", tmp_path / "card").returncode for _ in range(1 if len(words) < 9000 else 5)} == {want}


@pytest.mark.parametrize("words, files, want", [("", 0, 4), ("", 1, 0), ("", 10, 0), ("FATs differ but appear to be intact.\n  Using first FAT.\n", 0, 6)])
def test_lost_room_and_not_one_file_is_a_lost_folder(pc, tmp_path, words, files, want):
    """The name of a card counts as a file. When the first table is damaged as well, a repair by it empties the files: that notice goes first."""
    stand_in(tmp_path, "vfat", f"{words}Reclaimed 1606 unused clusters (822272 bytes) in 43 chains.\n/dev/mmcblk0p1: {files} files, 1/129022 clusters", 1)
    assert pc.look("vfat", tmp_path / "card").returncode == want


@pytest.mark.parametrize("words, want", [("Read 512 bytes at 0:Input/output error", 4), ("Both FATs appear to be corrupt. Giving up.", 6), ("/A.JPG\n  Bad file name.", 4), ("", 4)])
def test_a_look_that_gave_up_is_no_yes(pc, tmp_path, words, want):
    """fsck.fat ends with 1 then too, but without its last line. When it says itself that it gives up, the app Disks can't repair the card either: it starts the same program."""
    stand_in(tmp_path, "vfat", words, 1)
    assert pc.look("vfat", tmp_path / "card").returncode == want


@pytest.mark.parametrize("kind, code", [("exfat", 4), ("vfat", 4), ("ext4", 7)])
def test_a_look_that_talks_without_end_is_ended(pc, tmp_path, kind, code):
    """A garbled table made fsck.fat say gigabytes, and all of it was kept in memory. The stand-in for `timeout` is over after 5 seconds: the look ends sooner."""
    stand_in(tmp_path, kind, "$(:)", 0)
    (tmp_path / f"bin/fsck.{kind}").write_text(f"#!/bin/bash\nexec yes '/A  Contains a free cluster (12). Assuming EOF.'\n")
    p = pc.look(kind, tmp_path / "card")
    assert p.returncode == code and len(p.stdout) < 5000


def test_an_error_that_fsck_exfat_names_and_ends_with_0_counts(pc, tmp_path):
    """exfatprogs 1.4.5 leaves out an entry that it doesn't know, and calls the card clean."""
    stand_in(tmp_path, "exfat", f"ERROR: /DCIM: unknown entry type 0x87 at 0x3040.\n{END}", 0)
    assert pc.look("exfat", tmp_path / "card").returncode == 4
    stand_in(tmp_path, "exfat", f"/ERROR.JPG: a name, no error\n{END}", 0)
    assert pc.look("exfat", tmp_path / "card").returncode == 0


@pytest.mark.parametrize("words, want", [
    ("/DCIM\n  Expected a valid '.' entry in the first slot, found free entry.\n  Creating.", 4), ("/DCIM\n  Invalid '..' entry in the second slot. Fixing.", 4),
    ("FATs differ but appear to be intact.\n  Using first FAT.\nReclaimed 385 unused clusters (197120 bytes).", 6),
    ("Reclaimed 385 unused clusters (197120 bytes).", 0)])
def test_a_folder_or_a_table_that_lost_its_end_counts(pc, tmp_path, words, want):
    """The words of dosfstools 4.2 for a folder whose blocks are zeros, and for a first table that ends too early where the second one is right."""
    stand_in(tmp_path, "vfat", f"{words}\n\nLeaving filesystem unchanged.\n{END}", 1)
    assert pc.look("vfat", tmp_path / "card").returncode == want


REMARK = "ERROR: /4.TXT: empty, but has no Fat chain at 0x2031a0. Fix (y/N)? n"


def corrupted(n: int) -> str:
    return f"/x: corrupted. directories 1, files 3\n/x: files corrupted {n}, files fixed 0"


@pytest.mark.parametrize("words, code, want", [
    (f"{REMARK}\n{corrupted(1)}", 4, 0), (f"{REMARK}\n{REMARK}\n{corrupted(2)}", 4, 0), (f"{REMARK}\n/x: clean. directories 1, files 3", 0, 0),
    (f"{REMARK}\n{corrupted(2)}", 4, 4), (corrupted(1), 4, 4), (REMARK, 4, 4), (corrupted(0), 4, 4),
    (f"{REMARK}\nERROR: /3.JPG: less clusters are allocated. truncates to 4096 bytes at 0x203140. Truncate (y/N)? n\n{corrupted(1)}", 4, 4),
    (f"ERROR: /4.TXT: size 0, but the first cluster 0xc8 at 0x2031a0. Truncate (y/N)? n\n{corrupted(1)}", 4, 4), (f"{REMARK} more\n{corrupted(1)}", 4, 4), (f"{REMARK}\n{corrupted(1)}", 8, 4)])
def test_an_empty_file_written_in_another_way_is_no_fault(pc, tmp_path, words, code, want):
    """The words of exfatprogs 1.4.5 for a file of no length whose entry says that it has no chain, as some devices write it. Nothing can be lost of it, and the whole card was read-only for it."""
    stand_in(tmp_path, "exfat", words, code)
    assert pc.look("exfat", tmp_path / "card").returncode == want


def test_a_real_card_with_such_an_empty_file(pc, tmp_path):
    card = tmp_path / "card"
    dc.card(card, "exfat", "CARD", "empty", mib=36)
    p = pc.look("exfat", card)
    assert p.returncode == 0 and "4.TXT: empty, but has no Fat chain" in p.stdout


def test_every_error_of_fsck_exfat_counts(pc, tmp_path):
    stand_in(tmp_path, "exfat", f"something new\n{END}", 1)
    assert pc.look("exfat", tmp_path / "card").returncode == 4


@pytest.mark.parametrize("kind", ["exfat", "vfat", "ext4"])
def test_a_look_that_does_not_end_is_ended(pc, tmp_path, kind):
    """A made-up folder keeps it busy for hours, and meanwhile no other card would be opened."""
    stand_in(tmp_path, kind, "$(sleep 30)", 0)
    p = pc.look(kind, tmp_path / "card")
    assert p.returncode == 5 and "ended after five minutes" in p.stdout


@pytest.mark.parametrize("how, code, place", [("open", 4, "disks"), ("open", 5, "files"), ("open", 6, "updates"), ("open", 7, "disks"), ("open", 9, "files"), ("closed", 5, "disks"), ("closed", 6, "updates"), ("closed", 7, "disks"), ("closed", "btrfs", "updates"),
                                              *[("closed", kind, "disks") for kind in (4, "ntfs", "ext4", "f2fs", "exfat")], ("theirs", 4, "disks"), ("theirs", 5, "files"), ("theirs", 6, "updates")])
def test_a_press_on_the_notice_opens_what_its_words_name(pc, tmp_path, how, code, place):
    if how == "theirs":
        (tmp_path / "open").write_text("/run/media/player/CARD\n")
    assert f"--hint=string:x-tgos-opens:{place}" in pc.tell("closed" if how == "theirs" else how, code)


def stand_in(tmp_path, kind, words, code):
    (tmp_path / f"bin/fsck.{kind}").write_text(f"#!/bin/bash\n[[ \"$1\" == -n && $LC_ALL == C ]] || exit 9\ncat <<X\nfsck.fat 4.2 (2021-01-31)\n{words}\nX\nexit {code}\n")
    (tmp_path / f"bin/fsck.{kind}").chmod(0o755)
    (tmp_path / "card").touch()


@pytest.mark.parametrize("args", [(), ("look", "vfat"), ("open", "4"), ("closed", "4", "A"), ("repair", "vfat", "/dev/x"), ("play",), ("play", "ext4", "/dev/x"), ("vfat", "/dev/x", "A")])
def test_other_words_do_nothing(pc, args):
    p = pc(*args)
    assert p.returncode == 2 and not p.stdout and "tgos-card-check play DEVICE" in p.stderr and "tgos-card-check look TYPE DEVICE" in p.stderr and "tgos-card-check closed CODE NAME DEVICE" in p.stderr


def test_a_fault_that_it_does_not_know_is_refused(tmp_path):
    with pytest.raises(ValueError):
        dc.card(tmp_path / "card", "vfat", "CARD", "tired", mib=36)
    assert not (tmp_path / "card").exists()
