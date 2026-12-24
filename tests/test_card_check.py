"""A damaged card with FAT or exFAT is not "repaired" by itself any more, which deleted files (KI-513, D-443): tgos-card-check with the real programs that look, on made-up cards (lab/damaged_cards.py)."""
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
TOOLS = "mkfs.exfat", "fsck.exfat", "mkfs.fat", "fsck.vfat"
pytestmark = pytest.mark.skipif(not all(shutil.which(p) for p in TOOLS), reason="exfatprogs or dosfstools is not installed")


@pytest.fixture
def pc(tmp_path):
    """The program with a systemd-run that writes down what it was asked for, and a `timeout` that is over sooner."""
    (tmp_path / "bin").mkdir()
    for name, does in (("systemd-run", f'printf "%s\\n" "$@" >{tmp_path}/told'), ("timeout", '[[ $1 == 300 ]] && exec /usr/bin/timeout 5 "${@:2}"')):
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
        p = run(how, str(code), name)
        assert (p.returncode, p.stdout, p.stderr) == (0, "", "")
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
    assert title == "The card EOS_DIGITAL has errors" and body.startswith("It cannot be opened, and nothing on it was changed.") and "read it" not in body and "app Disks" in body
    *_, title, body = pc.tell("closed", "ntfs", "CAMERA")
    assert title == "The card CAMERA cannot be opened" and body.startswith("Nothing on it was changed. Windows can check") and "app Disks" in body
    for code in (5, 127):
        assert pc.tell("open", code, "")[-2] == "The card could not be checked"


@pytest.mark.parametrize("name, shown", [
    ("", "The card has errors"), ("Été 2026", "The card Été 2026 has errors"), ("<b>x</b>\\n&", "The card _b_x__b__n_ has errors"), ('A" is fine. "B', "The card A_ is fine. _B has errors"), ("旅行写真家族二〇二六年", "The card 旅行写真家族二〇二六年 has errors"),
    ("ö" * 40, f"The card {'ö' * 32} has errors")])
def test_a_card_does_not_speak_in_tgos_words(pc, name, shown):
    assert pc.tell(name=name)[-2] == shown


END = "/dev/mmcblk0p1: 3 files, 192/120958 clusters"


@pytest.mark.parametrize("words, code, want", [
    ("There is no label in boot sector, but there is volume label 'X' in root directory", 1, 0), ("FATs differ but appear to be intact.\n  Using first FAT.", 1, 0), ('Orphaned long file name part "x"\n  Auto-deleting.', 1, 0),
    ('Orphaned long file name part "truncated.jpg"\n  Auto-deleting.', 1, 0), ("/unreadable.jpg\n  Bad short file name (a?).", 1, 0),
    ("FATs differ - using second FAT.", 1, 4), ("/A\n  Contains a free cluster (12). Assuming EOF.", 1, 4), ("/A\n  Cluster 3 out of range (9 > 7). Setting to EOF.", 1, 4), ("/A\n  Circular cluster chain. Truncating to 3 clusters.", 1, 4),
    ("/A  and\n/B\n  share clusters.", 1, 4), ("/DIR\n  Has a large number of bad entries. (3/4)", 1, 4), ("/A\n  Duplicate directory entry.\n  First  Size 3 bytes", 1, 4), (" Start does point to root directory. Deleting dir. ", 1, 4),
    ("Bad FAT32 root directory! (bad start cluster 1)", 1, 4), ("No root directory! Creating a new one.", 1, 4), ("Root directory has zero size", 1, 4), ("  Cluster 7 is unreadable. Skipping it.", 1, 4), ("Got 0 bytes instead of 512 at 0", 1, 4),
    ("Internal error: something", 1, 4), ("", 2, 4), ("anything", 8, 4), ("", 127, 4)])
def test_what_fsck_fat_says_decides(pc, tmp_path, words, code, want):
    """Its exit code is 1 for a label that differs as well as for a file that a repair would cut. An exit code that it does not explain counts as damage."""
    stand_in(tmp_path, "vfat", f"{words}\n\nLeaving filesystem unchanged.\n{END}", code)
    assert pc.look("vfat", tmp_path / "card").returncode == want


@pytest.mark.parametrize("words", ["Read 512 bytes at 0:Input/output error", "Both FATs appear to be corrupt. Giving up.", "/A.JPG\n  Bad file name.", ""])
def test_a_look_that_gave_up_is_no_yes(pc, tmp_path, words):
    """fsck.fat ends with 1 then too, but without its last line."""
    stand_in(tmp_path, "vfat", words, 1)
    assert pc.look("vfat", tmp_path / "card").returncode == 4


def test_every_error_of_fsck_exfat_counts(pc, tmp_path):
    stand_in(tmp_path, "exfat", f"something new\n{END}", 1)
    assert pc.look("exfat", tmp_path / "card").returncode == 4


@pytest.mark.parametrize("kind", ["exfat", "vfat"])
def test_a_look_that_does_not_end_is_ended(pc, tmp_path, kind):
    """A made-up folder keeps it busy for hours, and meanwhile no other card would be opened."""
    stand_in(tmp_path, kind, "$(sleep 30)", 0)
    p = pc.look(kind, tmp_path / "card")
    assert p.returncode == 5 and "ended after five minutes" in p.stdout


def stand_in(tmp_path, kind, words, code):
    (tmp_path / f"bin/fsck.{kind}").write_text(f"#!/bin/bash\n[[ \"$1\" == -n && $LC_ALL == C ]] || exit 9\ncat <<X\nfsck.fat 4.2 (2021-01-31)\n{words}\nX\nexit {code}\n")
    (tmp_path / f"bin/fsck.{kind}").chmod(0o755)
    (tmp_path / "card").touch()


@pytest.mark.parametrize("args", [(), ("look", "vfat"), ("open", "4"), ("repair", "vfat", "/dev/x"), ("vfat", "/dev/x", "A")])
def test_other_words_do_nothing(pc, args):
    p = pc(*args)
    assert p.returncode == 2 and not p.stdout and "tgos-card-check look TYPE DEVICE" in p.stderr


def test_a_fault_that_it_does_not_know_is_refused(tmp_path):
    with pytest.raises(ValueError):
        dc.card(tmp_path / "card", "vfat", "CARD", "tired", mib=36)
    assert not (tmp_path / "card").exists()
