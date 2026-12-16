"""Read the published 0.1.8 ISO through its three release parts: ISO 9660 directories and files by their place (E-229)."""
import os
import struct
import subprocess
import sys
from pathlib import Path

BASE = "https://github.com/mattgrass2001-bit/tgos/releases/download/v0.1.8/tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part"
PART = 2071461888


def get(off: int, n: int) -> bytes:
    """n bytes at offset off of the ISO: from the part files in $ISOREAD_DIR when they are there (run.sh checks them first),
    else with HTTP ranges from the release."""
    out = b""
    while n > 0:
        i, o = divmod(off, PART)
        k = min(n, PART - o)
        local = Path(os.environ.get("ISOREAD_DIR", "/nonexistent")) / (Path(BASE).name + str(i + 1))
        if local.is_file():
            with open(local, "rb") as f:
                f.seek(o)
                got = f.read(k)
        else:
            got = subprocess.run(["curl", "-sfL", "--retry", "4", "-r", f"{o}-{o + k - 1}", BASE + str(i + 1)], capture_output=True,
                                 check=True).stdout
        if len(got) != k:
            raise SystemExit(f"short read at {off}: {len(got)} of {k}")
        out += got
        off += k
        n -= k
    return out


def records(data: bytes):
    p = 0
    while p < len(data):
        ln = data[p]
        if ln == 0:
            p = (p // 2048 + 1) * 2048
            continue
        rec = data[p:p + ln]
        loc, size = struct.unpack("<I", rec[2:6])[0], struct.unpack("<I", rec[10:14])[0]
        flags, nl = rec[25], rec[32]
        name = rec[33:33 + nl]
        yield name, loc, size, flags
        p += ln


def find(path: str):
    pvd = get(16 * 2048, 2048)
    assert pvd[1:6] == b"CD001", pvd[:8]
    root = pvd[156:156 + 34]
    loc, size = struct.unpack("<I", root[2:6])[0], struct.unpack("<I", root[10:14])[0]
    for part in path.strip("/").split("/"):
        data = get(loc * 2048, size)
        for name, l, s, f in records(data):
            n = name.split(b";")[0].decode(errors="replace").lower()
            if n == part.lower():
                loc, size = l, s
                break
        else:
            names = [nm.split(b";")[0].decode(errors="replace") for nm, *_ in records(data)]
            raise SystemExit(f"{part} not in {names}")
    return loc * 2048, size


if __name__ == "__main__":
    if sys.argv[1] == "ls":
        off, size = find(sys.argv[2]) if sys.argv[2] != "/" else (None, None)
        if off is None:
            pvd = get(16 * 2048, 2048)
            root = pvd[156:156 + 34]
            off, size = struct.unpack("<I", root[2:6])[0] * 2048, struct.unpack("<I", root[10:14])[0]
        for name, l, s, f in records(get(off, size)):
            print(name.split(b";")[0].decode(errors="replace"), l * 2048, s, "dir" if f & 2 else "")
    elif sys.argv[1] == "where":
        print(*find(sys.argv[2]))
    elif sys.argv[1] == "get":
        off, size = find(sys.argv[2])
        with open(sys.argv[3], "wb") as fh:
            step = 64 << 20
            for p in range(0, size, step):
                fh.write(get(off + p, min(step, size - p)))
        print(off, size)
