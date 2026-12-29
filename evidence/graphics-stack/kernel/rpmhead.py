#!/usr/bin/env python3
"""rpmhead.py RPM...: print who made an rpm, from its header, without rpm tools: NAME, VERSION, RELEASE, VENDOR, URL and the build time."""
import datetime
import struct
import sys

TAGS = {1000: "name", 1001: "version", 1002: "release", 1006: "build time", 1011: "vendor", 1020: "url"}


def header(data: bytes, off: int) -> tuple[dict, int]:
    assert data[off:off + 3] == b"\x8e\xad\xe8", "no rpm header here"
    count, size = struct.unpack(">II", data[off + 8:off + 16])
    store = off + 16 + 16 * count
    found = {}
    for i in range(count):
        tag, kind, at, _ = struct.unpack(">IIII", data[off + 16 + 16 * i:off + 32 + 16 * i])
        if tag in TAGS and kind == 6:                      # a string
            found[TAGS[tag]] = data[store + at:data.index(b"\0", store + at)].decode()
        elif tag in TAGS and kind == 4:                    # a 32-bit number
            found[TAGS[tag]] = datetime.datetime.fromtimestamp(struct.unpack(">I", data[store + at:store + at + 4])[0], datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return found, store + size


for path in sys.argv[1:]:
    data = open(path, "rb").read()
    _, end = header(data, 96)                              # the signature header, padded to 8 bytes
    found, _ = header(data, (end + 7) // 8 * 8)
    print(", ".join(f"{k} {found.get(k, '?')}" for k in ("name", "version", "release", "vendor", "url", "build time")))
