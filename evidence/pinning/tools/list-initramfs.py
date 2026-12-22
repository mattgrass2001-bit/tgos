"""List an initramfs (an uncompressed early cpio, then a zstd-compressed cpio) and save chosen files (E-230).

usage: python3 -I list-initramfs.py INITRAMFS LISTFILE [OUTDIR NAME-PART[,NAME-PART...]]
Writes one line per entry: octal mode, size, name (and the target of a symbolic link). Needs the zstd program.
A hard link's data is stored with its last name, so its other names list size 0 (newc format).
"""
import os
import stat
import subprocess
import sys


def entries(buf: bytes):
    off = 0
    while off + 110 <= len(buf) and buf[off:off + 6] in (b"070701", b"070702"):
        f = [int(buf[off + 6 + 8 * i:off + 14 + 8 * i], 16) for i in range(13)]
        mode, fsize, nsize = f[1], f[6], f[11]
        name = buf[off + 110:off + 110 + nsize - 1].decode(errors="replace")
        p = (off + 110 + nsize + 3) & ~3
        content = buf[p:p + fsize]
        off = (p + fsize + 3) & ~3
        if name == "TRAILER!!!":
            return off, True
        yield_list.append((name, mode, content))
    return off, False


yield_list: list = []


def main(path: str, listfile: str, outdir: str | None, want: list[str]) -> None:
    data = open(path, "rb").read()
    off, part = 0, 0
    while off < len(data):
        while off < len(data) and data[off] == 0:
            off += 1
        if off >= len(data):
            break
        if data[off:off + 6] in (b"070701", b"070702"):
            before = len(yield_list)
            n, _ = entries(data[off:])
            off += n
            print(f"part {part}: uncompressed cpio, {len(yield_list) - before} entries")
        elif data[off:off + 4] == b"\x28\xb5\x2f\xfd":
            raw = subprocess.run(["zstd", "-dc"], input=data[off:], capture_output=True, check=True).stdout
            before = len(yield_list)
            entries(raw)
            print(f"part {part}: zstd cpio, {len(yield_list) - before} entries")
            break
        else:
            raise SystemExit(f"unknown data at {off}: {data[off:off + 8].hex()}")
        part += 1
    with open(listfile, "w") as fh:
        for name, mode, content in yield_list:
            link = f" -> {content.decode(errors='replace')}" if stat.S_ISLNK(mode) else ""
            fh.write(f"{oct(mode)} {len(content)} {name}{link}\n")
    if outdir:
        for name, mode, content in yield_list:
            if stat.S_ISREG(mode) and any(w in name for w in want):
                open(os.path.join(outdir, name.replace("/", "__")), "wb").write(content)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], a[2] if len(a) > 2 else None, a[3].split(",") if len(a) > 3 else [])
