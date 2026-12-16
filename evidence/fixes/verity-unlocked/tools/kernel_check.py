#!/usr/bin/python3 -I
"""E-263: tgos-verity-migrate's object walk against a real kernel, on a filesystem with fs-verity.

Usage (as root, on a scratch filesystem only):
    truncate -s 64M img && mkfs.ext4 -q -O verity -b 4096 img && mkdir mnt && mount -o loop img mnt
    python3 -I kernel_check.py image/files/usr/libexec/tgos/tgos-verity-migrate mnt

It builds a small repository layout under MNT/repo (objects/<2 hex>/<62 hex>.file), runs the program's own enable_objects()
on it, and checks:
- each regular object got fs-verity, and the kernel's digest (FS_IOC_MEASURE_VERITY) equals the digest computed here for
  version 1, SHA-256, 4096-byte blocks, no salt: the values ostree 2026.4 uses (_ostree_fsverity_enable), which the composefs
  image's digests were computed with;
- a second name for an object (a hard link) answers "had", a symbolic link and a directory named *.file are skipped and
  stay as they were, a file open for writing is skipped (ETXTBSY), other names are left alone;
- a second walk switches nothing on.
Exit 0 when every check holds, 1 when one does not, 2 when the kernel or filesystem has no fs-verity.
"""
import errno
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import os
import struct
import sys
from pathlib import Path

BLOCK = 4096


def load(path):
    loader = importlib.machinery.SourceFileLoader("tgos_verity_migrate", str(path))
    spec = importlib.util.spec_from_loader("tgos_verity_migrate", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def expected_digest(data: bytes) -> bytes:
    """fs-verity's file digest (Documentation/filesystems/fsverity.rst): SHA-256 of the 256-byte descriptor whose root hash is
    the Merkle tree's top over 4096-byte blocks, no salt."""
    if not data:
        root = bytes(32)
    else:
        level = [data[i:i + BLOCK].ljust(BLOCK, b"\0") for i in range(0, len(data), BLOCK)]
        hashes = [hashlib.sha256(b).digest() for b in level]
        while len(hashes) > 1:
            joined = b"".join(hashes)
            blocks = [joined[i:i + BLOCK].ljust(BLOCK, b"\0") for i in range(0, len(joined), BLOCK)]
            hashes = [hashlib.sha256(b).digest() for b in blocks]
        root = hashes[0]
    descriptor = struct.pack("<BBBBIQ", 1, 1, 12, 0, 0, len(data)) + root.ljust(64, b"\0") + bytes(32) + bytes(144)
    assert len(descriptor) == 256
    return hashlib.sha256(descriptor).digest()


def measured(m, path) -> bytes | None:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        buf = bytearray(struct.pack("=HH", 0, m.DIGEST_ROOM) + bytes(m.DIGEST_ROOM))
        try:
            fcntl.ioctl(fd, m.FS_IOC_MEASURE_VERITY, buf, True)
        except OSError as exc:
            if exc.errno == errno.ENODATA:
                return None
            raise
        alg, size = struct.unpack_from("=HH", buf)
        assert alg == 1 and size == 32, (alg, size)
        return bytes(buf[4:4 + size])
    finally:
        os.close(fd)


def main(program: str, mnt: str) -> int:
    m = load(program)
    repo = Path(mnt) / "repo"
    objects = repo / "objects"
    sizes = {"00": [0, 1, 4095], "7f": [4096, 4097], "ab": [BLOCK * 130 + 17], "ff": [BLOCK * 300 + 5]}
    files = {}
    for sub, lengths in sizes.items():
        (objects / sub).mkdir(parents=True, exist_ok=True)
        for n, length in enumerate(lengths):
            name = hashlib.sha256(f"{sub}{n}".encode()).hexdigest()[2:] + ".file"
            data = os.urandom(length)
            (objects / sub / name).write_bytes(data)
            files[objects / sub / name] = data
    # A second name for the first object: the kernel answers EEXIST for it once the first name has fs-verity.
    first = next(iter(files))
    hard = objects / "ff" / ("1" * 62 + ".file")
    os.link(first, hard)
    outside = Path(mnt) / "outside"
    outside.write_bytes(b"not an object")
    link = objects / "ab" / ("2" * 62 + ".file")
    link.symlink_to(outside)
    folder = objects / "ab" / ("3" * 62 + ".file")
    folder.mkdir()
    other = objects / "ab" / ("4" * 62 + ".dirtree")
    other.write_bytes(b"not a file object")
    busy = objects / "7f" / ("5" * 62 + ".file")
    busy.write_bytes(b"open for writing")
    writer = os.open(busy, os.O_WRONLY)

    problems = []
    counts = m.enable_objects(repo)
    print("first walk:", counts)
    if counts["stop"] and counts["enabled"] == counts["had"] == 0:
        os.close(writer)
        print(f"the kernel refused the first object ({counts['stop']}): no fs-verity here, nothing more to check")
        return 2
    want = {"enabled": len(files), "had": 1, "skipped": 3, "stop": None}
    if counts != want:
        problems.append(f"first walk counted {counts}, expected {want}")
    for path, data in files.items():
        got, expect = measured(m, path), expected_digest(data)
        print(f"{path.relative_to(repo)} {len(data):>9} bytes kernel={got.hex() if got else None}")
        if got != expect:
            problems.append(f"{path}: kernel digest {got.hex() if got else None}, computed {expect.hex()}")
    for path, what in ((outside, "the link's target"), (other, "a .dirtree object"), (busy, "a file open for writing")):
        if measured(m, path) is not None:
            problems.append(f"{what} got fs-verity")
    os.close(writer)
    again = m.enable_objects(repo)
    print("second walk:", again)
    if again["enabled"] != 1 or again["had"] != len(files) + 1:     # only the file no longer open for writing is new
        problems.append(f"second walk counted {again}")
    for p in problems:
        print("PROBLEM:", p)
    print("all checks hold" if not problems else f"{len(problems)} problems")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
