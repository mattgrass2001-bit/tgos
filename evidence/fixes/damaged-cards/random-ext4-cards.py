#!/usr/bin/python3
"""Real cards with ext4, made up in files, that are pulled out at any moment while two programs write on them, or damaged at any place: which files can a player still open afterwards?

    sudo unshare -m --propagation private python3 -I random-ext4-cards.py pulled|torn|damaged SEED NUMBER [FOLDER WITH fsck.ext4 dumpe2fs debugfs mkfs.ext4]

LAB ONLY: it needs root, for loop devices and mounts, and writes only into a temporary folder. PULLED: the kernel is told to write nothing more. TORN: the card is copied while it is written to, so the copy has blocks of different
moments. DAMAGED: a card that was pulled out, or was not, and then one to three places on it are overwritten. For each card it compares what the kernel alone can open of a copy with what it can open after the lines that the build puts
into the base's script (image/build/card-wait.py, D-443), with the options that the script gives it, and after `fsck.ext4 -y`, as in the base. A file counts as gone when it isn't there or has other contents.
"""
import collections
import fcntl
import hashlib
import importlib.util
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("card_wait", REPO / "image/build/card-wait.py")
card_wait = importlib.util.module_from_spec(spec)
spec.loader.exec_module(card_wait)
HOW, SEED, NUMBER = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
if len(sys.argv) > 4:
    os.environ["PATH"] = f"{sys.argv[4]}:{os.environ['PATH']}"
os.environ["LC_ALL"] = "C"
NOW = card_wait.NO_REPAIR.split("mmcblk* ]]; then\n")[1].replace("/usr/libexec/tgos/", f"{REPO}/image/files/usr/libexec/tgos/")
BASE = 'timeout -k 1 60 fsck.ext4 -y "${DEVICE}" || ret=$?\n'                        # the base has no limit; with some damaged tables e2fsck 1.47.4 never ends
NO_SUMS = "^metadata_csum,^64bit,^orphan_file,^metadata_csum_seed"
KINDS = {"as the base makes it": "metadata_csum_seed,orphan_file", "like the Steam Deck": "^orphan_file,^metadata_csum_seed", "older": NO_SUMS + ",uninit_bg", "older, no flex_bg": NO_SUMS + ",^flex_bg", "like ext3": NO_SUMS + ",^extent,^flex_bg",
         "blocks of 1024 bytes": "orphan_file", "fast_commit": "fast_commit,orphan_file", "bigalloc": "bigalloc,orphan_file"}
MORE = {"blocks of 1024 bytes": ["-b", "1024"], "bigalloc": ["-b", "4096", "-C", "16384"]}
WORK = Path(tempfile.mkdtemp())
AT = WORK / "at"
AT.mkdir()
dice = random.Random(SEED)


def run(*args, check: bool = True) -> str:
    return subprocess.run([str(a) for a in args], check=check, capture_output=True, text=True, errors="replace").stdout


def files() -> dict[str, str]:
    """Every file that opens, with what is in it, every folder and every link."""
    found = {}
    for folder, folders, names in os.walk(AT):
        for name in folders + names:
            path = os.path.join(folder, name)
            try:
                found[path] = os.readlink(path) if os.path.islink(path) else "folder" if os.path.isdir(path) else hashlib.sha1(Path(path).read_bytes()).hexdigest() if os.path.getsize(path) < 300 << 20 else ""
            except OSError:
                pass
    return found


def close() -> None:
    while subprocess.run(["umount", AT], capture_output=True).returncode:
        time.sleep(.1)


def opened(device: str, options: str) -> dict[str, str] | None:
    if subprocess.run(["mount", "-t", "ext4", "-o", options, device, AT], capture_output=True).returncode:
        return None
    try:
        return files()
    finally:
        close()


def on_a_copy(card: Path, lines: str = "") -> tuple:
    """How LINES end, the options of the mount, and what the kernel opens then. Without LINES: what it opens of the card as it is, and, when it refuses that, without the journal."""
    copy = WORK / "copy"
    shutil.copyfile(card, copy)
    device = run("losetup", "-f", "--show", copy).strip()
    try:
        if not lines:
            there = opened(device, "rw")
            return "", "", opened(device, "ro,noload") if there is None else there
        said = subprocess.run(["bash", "-euo", "pipefail", "-c", f'declare -i ret=0; OPTS=rw\n{lines}(( ret == 0 || ret == 1 )) || OPTS+=,ro\nprintf "\\n%s %s %s" "$ret" "${{TGOS_FOUND:--}}" "$OPTS"'], check=True, capture_output=True,
                              text=True, errors="replace", env={**os.environ, "DEVICE": device, "DEVBASE": "mmcblk0p1"}).stdout
        ret, found, options = said.splitlines()[-1].split()
        return f"ends {ret}, notice {found}", options, opened(device, options)
    finally:
        run("losetup", "-d", device)


def write(top: Path, number: int, stop: threading.Event) -> None:
    mine, n = random.Random(number), 0
    try:
        top.mkdir()
        while not stop.is_set():
            n += 1
            folder = top / f"folder{mine.randrange(6)}"
            folder.mkdir(exist_ok=True)
            file = folder / f"file{n}"
            with file.open("wb") as f:
                f.write(mine.randbytes(mine.choice([0, 20, 300, 4096, 9000, 30000])))
                f.flush()
                if mine.random() < .25:
                    os.fsync(f.fileno())
            what = mine.random()
            if what > .8:
                some = mine.choice(sorted(folder.iterdir()))
                some.unlink()
            elif what > .7:
                file.rename(folder / f"other{n % 40}")
            elif what > .6:
                (folder / f"link{n}").symlink_to(file.name)
            if not n % 400:
                time.sleep(.01)
    except OSError:                                                                 # the card is out
        pass


def new(name: str, kind: str, mib: int, mounted: str, torn: bool, seconds: float) -> Path:
    """A card that two programs write on for so long."""
    live, card = WORK / "live", WORK / name
    with live.open("wb") as f:
        f.truncate(mib << 20)
    run("mkfs.ext4", "-qF", *(MORE.get(kind) or ["-b", "4096"]), "-O", KINDS[kind], *(["-J", "size=4"] if dice.random() < .5 else []), live)                  # a small journal goes round and round
    run("mount", "-o", f"loop,{mounted}", live, AT)
    stop = threading.Event()
    writers = [threading.Thread(target=write, args=(AT / f"by{k}", dice.randrange(1 << 30), stop)) for k in range(2)]
    for w in writers:
        w.start()
    time.sleep(seconds)
    if torn:
        shutil.copyfile(live, card)
    folder = os.open(AT, os.O_RDONLY)
    fcntl.ioctl(folder, 0x8004587D, struct.pack("I", 2))                                # EXT4_IOC_SHUTDOWN, without writing the journal first
    os.close(folder)
    if not torn:
        shutil.copyfile(live, card)
    stop.set()
    for w in writers:
        w.join()
    close()
    return card


def places(card: Path) -> tuple[int, dict[str, list[int]]]:
    """The size of a block, and where the parts of the file system are."""
    said = run("dumpe2fs", card, check=False)                                           # of some torn cards it can read only the beginning
    of = lambda what: [n for a, b in re.findall(what + r" at ([0-9]+)(?:-([0-9]+))?", said) for n in range(int(a), int(b or a) + 1)]
    blocks = lambda what: [int(n) for n in run("debugfs", "-R", f"blocks {what}", card, check=False).split() if n.isdigit()]
    journal, start = blocks("<8>"), int((re.search(r"Journal start: +([0-9]+)", said) or [0, 0])[1])
    size, table = int((re.search(r"Block size: +([0-9]+)", said) or [0, 4096])[1]), of("Inode table")
    return size, {"groups": of("Group descriptors"), "entries": table[:32 * 4096 // size], "free room": of("Block bitmap"), "free entries": of("Inode bitmap"), "journal's head": journal[:1], "journal": journal[start:start + 80],
                  "folders": [n for path in ("/", "by0", "by1", *(f"by{k}/folder{m}" for k in (0, 1) for m in range(6))) for n in blocks(path)]}


def damage(card: Path) -> str:
    size, where = places(card)
    data, did = bytearray(card.read_bytes()), []
    for _ in range(dice.choice([1, 1, 1, 2, 3])):
        part = dice.choice([p for p in where if where[p]] + ["journal", "entries", "anywhere"])
        block = dice.choice(where.get(part) or range(1, len(data) // size))
        how, at = dice.choice(["zeros", "noise", "0xFF", "bits", "bits", "bits", "half", "another block"]), block * size
        if how == "bits":
            for _ in range(dice.choice([1, 1, 2, 8])):
                data[at + dice.randrange(size)] ^= 1 << dice.randrange(8)
        else:
            other = dice.choice(where.get(part) or [1]) * size
            data[at:at + size] = {"zeros": bytes(size), "noise": dice.randbytes(size), "0xFF": b"\xff" * size, "half": data[at:at + size // 2] + bytes(size // 2), "another block": data[other:other + size]}[how]
        did.append(f"{part}, block {block}: {how}")
    card.write_bytes(data)
    if dice.random() < .6:
        subprocess.run(["debugfs", "-w", "-R", "set_super_value state 2", card], capture_output=True)               # the kernel has met it
        did.append("the mark of an error")
    return "; ".join(did)


print(f"{run('uname', '-r').strip()}, {subprocess.run(['fsck.ext4', '-V'], capture_output=True, text=True).stderr.splitlines()[0]}; {HOW}, seed {SEED}, {NUMBER} cards")
ends, gone, cards = collections.Counter(), collections.Counter(), collections.Counter()
try:
    for n in range(NUMBER):
        kind = dice.choice(list(KINDS))
        card = new("card", kind, 32, f"commit={dice.choice([1, 1, 5, 30])}", HOW == "torn" or HOW == "damaged" and dice.random() < .2, dice.choice([.05, .2, .5, 1, 2]) * dice.uniform(.5, 1.5))
        did = damage(card) if HOW == "damaged" else ""
        alone = on_a_copy(card)[2]
        for whose, lines in (("this version", NOW), ("the base", BASE)):
            end, options, then = on_a_copy(card, lines)
            ends[f"{whose}: {end}, {'for writing' if options == 'rw' else 'read-only'}{'' if then is not None else ', not opened'}"] += 1
            if lost := [path for path, what in (alone or {}).items() if (then or {}).get(path) != what]:
                cards[whose] += 1
                gone[whose] += len(lost)
                if whose == "this version":
                    print(f"card {n}, {kind}: {end}, {options}, {len(lost)} of {len(alone)} files gone. {did}", flush=True)
    for end, times in sorted(ends.items()):
        print(f"{times:5} {end}")
    for whose in ("this version", "the base"):
        print(f"{whose}: files that the kernel could open before are gone on {cards[whose]} of {NUMBER} cards, {gone[whose]} files")
finally:
    shutil.rmtree(WORK)
