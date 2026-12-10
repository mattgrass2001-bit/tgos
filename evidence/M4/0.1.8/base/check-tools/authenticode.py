#!/usr/bin/env python3
"""Independent check: Authenticode SHA-256 of PE files, written here from the PE/COFF spec (not tools/refvalues.py), plus the
lookup in TGOS's reference lists. usage: authenticode.py REPO FILE...  prints: sha256  authenticode  size  certs  list-match  path

Authenticode hash (Microsoft PE/COFF spec, "Calculating the PE Image Hash"): the headers without the CheckSum field and without
the Certificate Table entry of the data directories, then the sections sorted by PointerToRawData, then any data after the last
section that is not the attribute certificate table."""
import hashlib
import json
import struct
import sys
from pathlib import Path


def authenticode(data: bytes) -> tuple[str, int]:
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("not a PE file")
    coff = pe + 4
    nsec = struct.unpack_from("<H", data, coff + 2)[0]
    optsize = struct.unpack_from("<H", data, coff + 16)[0]
    opt = coff + 20
    magic = struct.unpack_from("<H", data, opt)[0]
    dd = opt + (112 if magic == 0x20B else 96)            # data directories: PE32+ / PE32
    cksum = opt + 64
    certdir = dd + 4 * 8                                  # IMAGE_DIRECTORY_ENTRY_SECURITY = 4
    cert_off, cert_size = struct.unpack_from("<II", data, certdir)
    hdrs = struct.unpack_from("<I", data, opt + 60)[0]    # SizeOfHeaders
    h = hashlib.sha256()
    h.update(data[:cksum])
    h.update(data[cksum + 4:certdir])
    h.update(data[certdir + 8:hdrs])
    secs = []
    for i in range(nsec):
        s = opt + optsize + 40 * i
        raw_size, raw_ptr = struct.unpack_from("<II", data, s + 16)
        if raw_size:
            secs.append((raw_ptr, raw_size))
    done = hdrs
    for ptr, size in sorted(secs):
        h.update(data[ptr:ptr + size])
        done = max(done, ptr + size)
    end = cert_off if cert_size and cert_off >= done else len(data)
    if end > done:
        h.update(data[done:end])
    # count the WIN_CERTIFICATE entries
    n, p = 0, cert_off
    while cert_size and p < cert_off + cert_size:
        length = struct.unpack_from("<I", data, p)[0]
        if length < 8:
            break
        n += 1
        p += (length + 7) & ~7
    return h.hexdigest(), n


def lists(repo: Path) -> dict[str, str]:
    out = {}
    shim = json.loads((repo / "data/reference/shim-allowlist.json").read_text())
    for e in shim["entries"]:
        out.setdefault(e["authenticode_sha256"], f"shim-allowlist: {e['distro']} {e['release']} {e['package']} {e['version']}")
        for mm in e.get("mokmanager", []) or []:
            out.setdefault(mm["authenticode_sha256"], f"shim-allowlist mokmanager of {e['distro']} {e['release']} {e['version']}")
    grub = json.loads((repo / "data/reference/grub-allowlist.json").read_text())
    for e in grub["entries"]:
        out.setdefault(e["authenticode_sha256"], f"grub-allowlist: {e['distro']} {e['release']} {e['package']} {e['version']}")
    return out


def main() -> None:
    repo = Path(sys.argv[1])
    known = lists(repo)
    for f in sys.argv[2:]:
        data = Path(f).read_bytes()
        try:
            auth, n = authenticode(data)
        except (ValueError, struct.error) as e:
            print(f"{hashlib.sha256(data).hexdigest()}  -  {len(data)}  -  ({e})  {f}")
            continue
        print(f"{hashlib.sha256(data).hexdigest()}  {auth}  {len(data)}  certs={n}  {known.get(auth, 'IN NO TGOS LIST')}  {f}")


main()
