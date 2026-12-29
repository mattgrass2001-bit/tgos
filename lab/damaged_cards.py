#!/usr/bin/python3
"""A made-up exFAT or FAT32 card with three files, sound or with one fault. For tests that nothing on it is "repaired". LAB ONLY: it needs mkfs.exfat (exfatprogs) or mkfs.fat (dosfstools).
ext4() makes one with ext4 and a fault that `fsck.ext4 -p` "repairs" by deleting names; it needs e2fsprogs.

    python3 -I lab/damaged_cards.py FILE exfat|vfat NAME [FAULT] [MIB]

FAULT is one of
    dirty     only the mark that the card was pulled out while it was in use: no file is harmed
    orphan    that mark, and room that belongs to no file anymore, as it stays behind when a copy was cut off
    short     the chain of the last file's clusters ends too early, so the file is longer than what the card has of it
    growing   the last file was being written to when the card was pulled out: its entry has a quarter of the length, and the card has all of it
    start     the first of two copies of something is damaged: FAT32: of the table that says which cluster follows which; exFAT: of the boot sectors
    table     FAT32 only: another part of the first of those two tables is damaged, where a repair takes that one for the good one
    top       FAT32 only: the top folder reads as empty, as if the card were a new one. Both tables still have its files
    empty     exFAT only, and no fault for a person: a fourth file, 4.TXT, has no length, and its entry says in the way of some devices that it has no chain of clusters
    entry     exFAT: the last file's entry has a wrong checksum. FAT32: its chain leads into the clusters of the file before it
FILE is made anew. Each of its files has 32768 bytes: 1.JPG is full of the byte 1, 2.JPG of 2, 3.JPG of 3.
"""
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

MIB, SIZE = 1 << 20, 32768
FAULTS = "dirty", "orphan", "short", "growing", "start", "table", "top", "entry", "empty"


def exfat_entry(name: str, cluster: int, written: int = SIZE) -> bytes:
    """The set of three entries that a file has in its folder."""
    stream = struct.pack("<BBBBHHQIIQ", 0xC0, 1, 0, len(name), exfat_hash(name), 0, written, 0, cluster, written)         # flags 1: the clusters are found through the FAT
    names = struct.pack("<BB", 0xC1, 0) + name.encode("utf-16-le").ljust(30, b"\0")
    when = (2026 - 1980) << 25 | 12 << 21 | 24 << 16 | 12 << 11
    first = struct.pack("<BBHHHIIIBBBBB7x", 0x85, 2, 0, 0x20, 0, when, when, when, 0, 0, 0, 0, 0)
    return checked(bytearray(first + stream + names))


def checked(entry: bytearray) -> bytes:
    """It with its checksum."""
    check = 0
    for n, byte in enumerate(entry):
        if n not in (2, 3):
            check = ((check << 15 | check >> 1) + byte) & 0xFFFF
    entry[2:4] = struct.pack("<H", check)
    return bytes(entry)


def exfat_hash(name: str) -> int:
    value = 0
    for byte in name.upper().encode("utf-16-le"):
        value = ((value << 15 | value >> 1) + byte) & 0xFFFF
    return value


def exfat(image: bytearray, fault: str) -> None:
    fat, _, heap, _, root = struct.unpack_from("<5I", image, 80)
    cluster = 1 << image[108] + image[109]
    at = lambda n: (heap << image[108]) + (n - 2) * cluster
    fat <<= image[108]
    entries = [image[p:p + 32] for p in range(at(root), at(root) + cluster, 32)]
    bitmap = at(next(struct.unpack_from("<I", e, 20)[0] for e in entries if e[0] == 0x81))
    used = lambda n: image.__setitem__(bitmap + (n - 2) // 8, image[bitmap + (n - 2) // 8] | 1 << (n - 2) % 8)
    place, free = at(root) + 32 * next(n for n, e in enumerate(entries) if e[0] == 0), root + 100
    for number in (1, 2, 3):
        chain = list(range(free, free + -(-SIZE // cluster)))
        entry = bytearray(exfat_entry(f"{number}.JPG", chain[0], SIZE // 4 if number == 3 and fault == "growing" else SIZE))
        if number == 3 and fault == "entry":
            entry[2] ^= 1
        image[place:place + 96] = entry
        for n, following in zip(chain, [*chain[1:], 0xFFFFFFFF]):
            struct.pack_into("<I", image, fat + 4 * n, following)
            image[at(n):at(n) + cluster] = bytes([number]) * cluster
            used(n)
        if number == 3 and fault == "short":
            struct.pack_into("<I", image, fat + 4 * chain[0], 0xFFFFFFFF)
        place, free = place + 96, chain[-1] + 1
    if fault == "orphan":
        used(free + 5)
    if fault == "empty":
        entry = bytearray(exfat_entry("4.TXT", 0, 0))
        entry[33] = 3                                                           # 1: it may have clusters, 2: they lie side by side and are not in the FAT
        image[place:place + 96] = checked(entry)
    if fault == "start":
        image[11 * 512] ^= 1                                                    # the checksum of the sectors before it; the second copy starts at sector 12
    if fault:
        image[106] |= 2                                                         # the volume is "dirty"


def vfat(image: bytearray, fault: str) -> None:
    sector, per_cluster, reserved, fats = struct.unpack_from("<HBHB", image, 11)
    length, root = struct.unpack_from("<I", image, 36)[0] * sector, struct.unpack_from("<I", image, 44)[0]
    cluster, tables = sector * per_cluster, [(reserved * sector) + n * length for n in range(fats)]
    at = lambda n: reserved * sector + fats * length + (n - 2) * cluster
    link = lambda n, following: [struct.pack_into("<I", image, table + 4 * n, following) for table in tables]
    place, free, end = at(root) + 32, root + 100, 0x0FFFFFFF                     # the first entry of the root folder is the name of the card
    chains = []
    for number in (1, 2, 3):
        chain = list(range(free, free + -(-SIZE // cluster)))
        image[place:place + 32] = struct.pack("<11sBBBHHHHHHHI", f"{number}       JPG".encode(), 0x20, 0, 0, 0, 0x5C98, 0x5C98, chain[0] >> 16, 0, 0x5C98, chain[0] & 0xFFFF, SIZE // 4 if number == 3 and fault == "growing" else SIZE)
        for n, following in zip(chain, [*chain[1:], end]):
            link(n, following)
            image[at(n):at(n) + cluster] = bytes([number]) * cluster
        chains.append(chain)
        place, free = place + 32, chain[-1] + 1
    if fault == "short":
        link(chains[2][0], end)
    if fault == "entry":
        link(chains[2][0], chains[1][3])
    if fault == "orphan":
        link(free + 5, end)
    if fault == "start":
        image[tables[0]:tables[0] + sector] = bytes(sector)
    if fault == "table":
        which = tables[0] + 4 * chains[1][0] // sector * sector                   # the part with the first cluster of 2.JPG; it begins behind the first 128 clusters
        image[which:which + sector] = bytes(sector)
    if fault == "top":
        image[at(root):at(root) + sector] = bytes(sector)
    information = struct.unpack_from("<H", image, 48)[0] * sector
    left = struct.unpack_from("<I", image, information + 488)[0]
    if fault != "dirty":                                                        # the note of how much is free is written last, so it is wrong after a card was pulled out
        struct.pack_into("<I", image, information + 488, left if fault else left - 3 * len(chains[0]))
    if fault:
        image[65] |= 1


def card(path: Path, kind: str, name: str, fault: str = "", mib: int = 60) -> None:
    if fault and fault not in FAULTS:
        raise ValueError(f"no such fault: {fault}")
    if (fault, kind) in (("table", "exfat"), ("top", "exfat"), ("empty", "vfat")):
        raise ValueError(f"{kind} has no such fault: {fault}")
    with path.open("wb") as f:
        f.truncate(mib * MIB)
    subprocess.run([str(c) for c in (["mkfs.exfat", "-L", name, path] if kind == "exfat" else ["mkfs.fat", "-F", "32", "-n", name, path])], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    image = bytearray(path.read_bytes())
    (exfat if kind == "exfat" else vfat)(image, fault)
    path.write_bytes(image)


def ext4(path: Path, name: str, mib: int = 64, journal: bool = False) -> None:
    """A card with ext4 and the photos P1.JPG to P20.JPG, each full of its number. One block of the table that says where files are reads as zeros, so the last photos have an empty entry, and the kernel has met it: the card has the mark for an error.
    With JOURNAL that table is whole, and the first block of the journal reads as zeros."""
    with tempfile.TemporaryDirectory() as folder:
        for number in range(1, 21):
            (Path(folder) / f"P{number}.JPG").write_bytes(bytes([number]) * SIZE)
        with path.open("wb") as f:
            f.truncate(mib * MIB)
        subprocess.run(["mkfs.ext4", "-qF", "-b", "4096", "-L", name, "-d", folder, path], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    where = int(debugfs(path, "bmap <8> 0") if journal else re.search(r"located at block ([0-9]+)", debugfs(path, f"imap <{max(photos(path).values())}>"))[1])
    with path.open("r+b") as f:
        f.seek(where * 4096)
        f.write(bytes(4096))
    if not journal:
        debugfs(path, "set_super_value state 2")


def pulled_out(path: Path, block: int) -> None:
    """The card with ext4 as it is after it was pulled out while something was written: BLOCK is whole in the journal, and in its place it reads as zeros."""
    with tempfile.TemporaryDirectory() as folder, path.open("r+b") as f:
        f.seek(block * 4096)
        (whole := Path(folder) / "whole").write_bytes(f.read(4096))
        (words := Path(folder) / "words").write_text(f"journal_open\njournal_write -b {block} {whole}\njournal_close\n")
        subprocess.run(["debugfs", "-w", "-f", words, path], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        f.seek(block * 4096)
        f.write(bytes(4096))
    if "needs_recovery" not in debugfs(path, "show_super_stats -h"):
        raise RuntimeError(f"{path}: the journal has nothing to play back")


def debugfs(path: Path, what: str) -> str:
    return subprocess.run(["debugfs", "-w", "-R", what, path], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True).stdout


def photos(path: Path) -> dict[str, int]:
    """The photos that still have a name in the top folder of a card with ext4, and the number of each one's entry. debugfs also shows a name that was deleted, with the number 0."""
    return {name: int(number) for number, name in re.findall(r"^/([1-9][0-9]*)/.*/(P[0-9]+\.JPG)/", debugfs(path, "ls -p"), re.M)}


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5, 6) or sys.argv[2] not in ("exfat", "vfat") or sys.argv[4:5] not in ([], [""], *([f] for f in FAULTS)):
        sys.exit(__doc__)
    card(Path(sys.argv[1]), *sys.argv[2:5], **({"mib": int(sys.argv[5])} if len(sys.argv) > 5 else {}))
