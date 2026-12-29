"""Reads the files that KDE keeps inside its programs (Qt resources), so that a part of the look can start from KDE's own file and change a few lines of it."""
import re
import struct
import zlib
from pathlib import Path

try:
    from compression import zstd                            # Python 3.14; the base has 3.15
except ImportError:
    zstd = None

DIRECTORY, ZLIB, ZSTD = 2, 1, 4


def replaced(who: str, name: str, text: str, changes: list[tuple[str, str]]) -> str:
    """KDE's file NAME with CHANGES: each finds its old lines, or the build stops."""
    for old, new in changes:
        if old not in text:
            raise SystemExit(f"{who}: KDE's {name} no longer has these lines, so look at what is new there:\n{old}")
        text = text.replace(old, new)
    return text


def resources(program: Path, wanted: str) -> dict[str, bytes]:
    """Every file of the resource in PROGRAM that has a file named WANTED: {its path: what is in it}. Qt keeps three tables without a sign of where they start: the tree (22 bytes for
    each entry), the names, and the files. The name of WANTED tells where the names start, and where every name of a tree can be read and every file has its length, the place is right."""
    data = program.read_bytes()
    name_at = [m.start() - 6 for m in re.finditer(re.escape(wanted.encode("utf-16-be")), data) if int.from_bytes(data[m.start() - 6:m.start() - 4]) == len(wanted)]
    for root in re.finditer(rb"\x00{4}\x00\x02\x00\x00\x00.\x00\x00\x00\x01", data, re.S):
        tree = data[root.start():root.start() + 22 * 4000]
        entries = [struct.unpack_from(">IHII", tree, i) for i in range(0, len(tree) - 22, 22)]
        for place in name_at:
            for names in {place - e[0] for e in entries}:
                found = walk(data, entries, names)
                if found and any(p.endswith("/" + wanted) for p in found) and (files := contents(data, found)):
                    return files
    raise LookupError(f"{program}: no resource with a file {wanted}" + ("" if zstd else ". This Python cannot read zstd, which most of KDE's are packed with: take 3.14 or later"))


def walk(data: bytes, entries: list, names: int) -> dict[str, tuple[int, int]] | None:
    """{path: (flags, where the file starts in the table of files)}, or None where this is not the tree of these names."""
    out, todo = {}, [("", entries[0])]
    while todo:
        path, (_, flags, a, b) = todo.pop()
        if not flags & DIRECTORY:
            out[path] = flags, b
            continue
        if not 0 < a < 500 or b + a > len(entries) or len(out) + len(todo) > 2000:
            return None
        for child in entries[b:b + a]:
            at = names + child[0]
            length = int.from_bytes(data[at:at + 2]) if 0 <= at < len(data) else 0
            word = data[at + 6:at + 6 + 2 * length].decode("utf-16-be", "replace")
            if not 0 < length < 120 or not re.fullmatch(r"[\w.+@ -]+", word, re.A):
                return None
            todo.append((f"{path}/{word}", child))
    return out


def contents(data: bytes, found: dict[str, tuple[int, int]]) -> dict[str, bytes] | None:
    """What is in the files: the table starts where each of them has a length that fits."""
    first = max((x for x in found.values() if x[0] & (ZSTD | ZLIB)), default=None)
    if not first:
        return None
    sign = rb"\x28\xb5\x2f\xfd" if first[0] & ZSTD else rb"\x78[\x01\x5e\x9c\xda]"
    for m in re.finditer(sign, data):
        base = m.start() - 4 - (0 if first[0] & ZSTD else 4) - first[1]
        try:
            return {path: one(data, base + at, flags) for path, (flags, at) in found.items()}
        except Exception:                                   # noqa: BLE001  not the right place: the next one
            continue
    return None


def one(data: bytes, at: int, flags: int) -> bytes:
    length = int.from_bytes(data[at:at + 4])
    body = data[at + 4:at + 4 + length]
    if at < 0 or len(body) != length or not length:
        raise ValueError("no file here")
    if flags & ZSTD:
        return zstd.decompress(body)
    if flags & ZLIB:
        return zlib.decompress(body[4:])
    body.decode()                                           # the small ones are plain text
    return body
