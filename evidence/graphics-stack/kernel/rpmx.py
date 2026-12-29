#!/usr/bin/env python3
"""rpmx.py RPM DEST SUBSTRING...: write the files of an rpm whose path holds one of the substrings under DEST.

Reads the rpm's lead, signature header and header by hand, then the cpio payload (newc, zstd/xz/gzip). No rpm tools needed."""
import io, lzma, gzip, os, struct, sys


def header_end(data: bytes, off: int, pad: bool) -> int:
    assert data[off:off + 3] == b"\x8e\xad\xe8", data[off:off + 4]
    nindex, hsize = struct.unpack(">II", data[off + 8:off + 16])
    end = off + 16 + 16 * nindex + hsize
    return (end + 7) // 8 * 8 if pad else end


def payload(path: str):
    data = open(path, "rb").read()
    off = header_end(data, 96, True)
    off = header_end(data, off, False)
    blob = data[off:]
    if blob[:4] == b"\x28\xb5\x2f\xfd":
        import zstandard
        return zstandard.ZstdDecompressor().stream_reader(io.BytesIO(blob))
    if blob[:6] == b"\xfd7zXZ\x00":
        return lzma.open(io.BytesIO(blob))
    if blob[:2] == b"\x1f\x8b":
        return gzip.open(io.BytesIO(blob))
    raise SystemExit(f"unknown payload {blob[:8]!r}")


def read(f, n):
    out = b""
    while len(out) < n:
        b = f.read(n - len(out))
        if not b:
            break
        out += b
    return out


def main():
    rpm, dest, wants = sys.argv[1], sys.argv[2], sys.argv[3:]
    f = payload(rpm)
    while True:
        head = read(f, 110)
        if len(head) < 110:
            break
        assert head[:6] in (b"070701", b"070702"), head[:6]
        fields = [int(head[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
        mode, size, namesize = fields[1], fields[6], fields[11]
        name = read(f, namesize)[:-1].decode()
        read(f, (4 - (110 + namesize) % 4) % 4)
        if name == "TRAILER!!!":
            break
        keep = (mode & 0o170000) == 0o100000 and any(w in name for w in wants)
        if keep:
            out = os.path.join(dest, name.lstrip("./"))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "wb") as o:
                left = size
                while left:
                    b = read(f, min(left, 1 << 20))
                    o.write(b)
                    left -= len(b)
            print(name, size)
        else:
            left = size
            while left:
                left -= len(read(f, min(left, 1 << 20)))
        read(f, (4 - size % 4) % 4)


if __name__ == "__main__":
    main()
