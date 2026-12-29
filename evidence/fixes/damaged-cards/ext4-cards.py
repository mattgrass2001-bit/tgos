#!/usr/bin/python3
"""Real cards with ext4, made up in files: what `fsck.ext4 -p` alone does with each, and what the lines do that the build puts into the base's script (image/build/card-wait.py, D-443).

    sudo unshare -m --propagation private python3 -I ext4-cards.py [FOLDER WITH fsck.ext4 debugfs mkfs.ext4]

LAB ONLY: it needs root, for loop devices and mounts, and writes only into a temporary folder. For each card: the number at the end (0 sound, 1 repaired, 4 left to a person, 8 lock switch on), the code of the notice (7: errors, 9: locked with something in its journal, both opened
read-only), how many of its photos still have a name, and how many open with what was in them, when the kernel mounts the card with the options that the script gives it.
"""
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("card_wait", REPO / "image/build/card-wait.py")
card_wait = importlib.util.module_from_spec(spec)
spec.loader.exec_module(card_wait)
if len(sys.argv) > 1:
    os.environ["PATH"] = f"{sys.argv[1]}:{os.environ['PATH']}"
os.environ["LC_ALL"] = "C"
ALONE = 'fsck.ext4 -p "${DEVICE}" || ret=$?\n(( (ret & 4) == 0 )) || TGOS_FOUND=7\n(( ret < 4 )) || OPTS+=",noload"\n'
NOW = card_wait.NO_REPAIR.split("mmcblk* ]]; then\n")[1].replace("/usr/libexec/tgos/", f"{REPO}/image/files/usr/libexec/tgos/")
MARK = "set_super_value state 2"                                                  # the kernel sets it when it meets an error
WORK = Path(tempfile.mkdtemp())
AT = WORK / "at"
AT.mkdir()


def run(*args) -> str:
    return subprocess.run([str(a) for a in args], check=True, capture_output=True, text=True).stdout


def debugfs(card: Path, *does: str) -> str:
    return [run("debugfs", "-w", "-R", what, card) for what in does][-1]


def photo(name: str) -> bytes:
    return hashlib.shake_256(name.encode()).digest(30000)


def write(first: int, last: int, at_once: bool = False) -> None:
    for n in range(first, last + 1):
        with (AT / "DCIM" / f"IMG_{n}.JPG").open("wb") as f:
            f.write(photo(f"IMG_{n}.JPG"))
            f.flush()
            if at_once:
                os.fsync(f.fileno())


def new(name: str, *options: str) -> Path:
    """A card with 40 photos."""
    card = WORK / name
    with card.open("wb") as f:
        f.truncate(64 << 20)
    run("mkfs.ext4", "-qF", "-b", "4096", *options, card)
    run("mount", "-o", "loop", card, AT)
    (AT / "DCIM").mkdir()
    write(1, 40)
    run("umount", AT)
    return card


def block(card: Path, number: int, data: bytes) -> Path:
    with card.open("r+b") as f:
        f.seek(number * 4096)
        f.write(data)
    return card


def entries(card: Path) -> int:
    """The block of the table that has the entry of IMG_36.JPG."""
    return int(re.search(r"located at block (\d+)", debugfs(card, "imap DCIM/IMG_36.JPG"))[1])


def marked(card: Path, *does: str) -> Path:
    debugfs(card, *does, MARK)
    return card


def pulled(name: str, *options: str, deleted: bool = False, begun: bool = False, error: bool = False) -> Path:
    """What is on it when it is pulled out: 29 more photos, the last ten only in the journal. DELETED: one photo is gone, and a file is open that has no name anymore. BEGUN: five more names with nothing in them yet.
    ERROR: at the end the kernel meets an error."""
    source = new(name + "-source", *options)
    run("mount", "-o", "loop,errors=remount-ro" + ",commit=1" * ("^has_journal" not in options), source, AT)
    write(41, 59)
    if deleted:
        still_open = (AT / "open").open("wb")
        still_open.write(b"x" * 300000)
        still_open.flush()
        os.fsync(still_open.fileno())
        (AT / "open").unlink()
        (AT / "DCIM/IMG_1.JPG").unlink()
    run("sync", "-f", AT)
    write(60, 69, at_once=True)
    for n in range(70, 75) if begun else ():
        (AT / "DCIM" / f"IMG_{n}.JPG").touch()
    folder = os.open(AT / "DCIM", os.O_RDONLY)
    os.fsync(folder)
    os.close(folder)
    if error:
        Path("/sys/fs/ext4", Path(run("findmnt", "-nro", "SOURCE", AT).strip()).name, "trigger_fs_error").write_text("made by hand")
    shutil.copyfile(source, WORK / name)
    if deleted:
        still_open.close()
    run("umount", AT)
    source.unlink()
    return WORK / name


def played_back(card: Path) -> Path:
    subprocess.run(["fsck.ext4", "-p", "-E", "journal_only", card], capture_output=True)
    return card


def without_a_journal_to_play(card: Path, data: bytes = bytes(4096)) -> Path:
    """The first block of the journal is gone."""
    return block(card, int(debugfs(card, "bmap <8> 0")), data)


def one_bit(card: Path, block_of_the_journal: int) -> Path:
    where = int(debugfs(card, f"bmap <8> {block_of_the_journal}")) * 4096 + 40
    with card.open("r+b") as f:
        f.seek(where)
        was = f.read(1)[0]
        f.seek(where)
        f.write(bytes([was ^ 1]))
    return card


def end(card: Path, lines: str, locked: bool) -> str:
    copy = WORK / "copy"
    shutil.copyfile(card, copy)
    device = run("losetup", "-f", "--show", *(["-r"] if locked else []), copy).strip()
    try:
        said = subprocess.run(["bash", "-euo", "pipefail", "-c", f'declare -i ret=0; OPTS=rw\n{lines}(( ret == 0 || ret == 1 )) || OPTS+=,ro\nprintf "\\n%s %s %s" "$ret" "${{TGOS_FOUND:--}}" "$OPTS"'], check=True, capture_output=True, text=True,
                              env={**os.environ, "DEVICE": device, "DEVBASE": "mmcblk0p1"}).stdout
        ret, found, options = said.splitlines()[-1].split()
        names, whole = names_on(copy), 0
        if subprocess.run(["mount", "-t", "ext4", "-o", options, device, AT], capture_output=True).returncode == 0:
            for n in range(1, 75):
                try:
                    whole += (AT / f"DCIM/IMG_{n}.JPG").read_bytes() == photo(f"IMG_{n}.JPG")
                except OSError:
                    pass
            run("umount", AT)
        else:
            whole = "not opened, 0"
    finally:
        run("losetup", "-d", device)
    return f"ends {ret}, notice {found}, {names} names, {whole} whole"


def names_on(copy: Path) -> int:
    return len(re.findall(r"\b[1-9][0-9]* +\([0-9]+\) IMG_", debugfs(copy, "ls DCIM")))             # a name that was deleted stands there with the number 0


ZEROS = bytes(4096)
CARDS = {
    "sound": lambda c: new(c),
    "sound, with the name My Journal": lambda c: new(c, "-L", "My Journal"),
    "a block of entries is zeros, not met yet": lambda c: block(x := new(c), entries(x), ZEROS),
    "a block of entries is zeros": lambda c: marked(block(x := new(c), entries(x), ZEROS)),
    "the same after it was pulled out": lambda c: marked(block(x := played_back(pulled(c)), entries(x), ZEROS)),
    "a block of entries is 0xFF": lambda c: marked(block(x := new(c), entries(x), b"\xff" * 4096)),
    "a block of entries is noise": lambda c: marked(block(x := new(c), entries(x), os.urandom(4096))),
    "a block of the folder is zeros": lambda c: marked(block(x := new(c), int(debugfs(x, "blocks DCIM").split()[0]), ZEROS)),
    "a file without a name": lambda c: marked(new(c), "unlink DCIM/IMG_5.JPG"),
    "only the mark": lambda c: marked(new(c)),
    "a wrong count of what is free": lambda c: marked(new(c), "set_super_value free_blocks_count 5"),
    "pulled out": lambda c: pulled(c),
    "pulled out, deleted files": lambda c: pulled(c, deleted=True),
    "pulled out, deleted files, with orphan_file": lambda c: pulled(c, "-O", "orphan_file", deleted=True),
    "pulled out, files just begun": lambda c: pulled(c, begun=True),
    "pulled out, first block of the journal zeros": lambda c: without_a_journal_to_play(pulled(c)),
    "pulled out, first block of the journal noise": lambda c: without_a_journal_to_play(pulled(c), os.urandom(4096)),
    "the same with a block of entries as zeros": lambda c: marked(without_a_journal_to_play(block(x := pulled(c), entries(x), ZEROS))),
    "pulled out, one bit of the journal's first block": lambda c: one_bit(pulled(c), 0),
    "pulled out, one bit of the journal's next block": lambda c: one_bit(pulled(c), int(re.search(r"Journal start: +([0-9]+)", run("dumpe2fs", "-h", WORK / c))[1])),
    "pulled out, with fast_commit": lambda c: pulled(c, "-O", "fast_commit"),
    "pulled out after an error": lambda c: pulled(c, error=True),
    "pulled out after an error, deleted files": lambda c: pulled(c, "-O", "orphan_file", deleted=True, error=True),
    "a journal, and no word of it": lambda c: marked(new(c), "feature ^has_journal"),
    "pulled out, no journal": lambda c: pulled(c, "-O", "^has_journal"),
    "pulled out, no journal, all of it": lambda c: pulled(c, "-O", "^has_journal", deleted=True, begun=True),
}
LOCKED = "sound", "a block of entries is zeros", "pulled out"

print(f"{run('uname', '-r').strip()}, {subprocess.run(['fsck.ext4', '-V'], capture_output=True, text=True).stderr.splitlines()[0]}")
try:
    made = {name: make(f"card{n}") for n, (name, make) in enumerate(CARDS.items())}
    for name, locked in [*((name, False) for name in made), *((name, True) for name in LOCKED)]:
        alone, now = (end(made[name], lines, locked) for lines in (ALONE, NOW))
        print(f"{name + (', lock switch on' if locked else ''):48} -p alone: {alone:46} now: {now}{'' if alone == now else '   <- another end'}")
finally:
    shutil.rmtree(WORK)
