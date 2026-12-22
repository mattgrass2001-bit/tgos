"""Check an RPM's header signature and payload digest without rpm, then unpack its payload (E-381).

python3 -I rpm_verify_unpack.py PACKAGE.rpm KEYFILE OUTDIR

- The header signature (signature-header tag RPMSIGTAG_RSA 268, an OpenPGP signature over the main header) is checked
  with gpgv against only KEYFILE, in a fresh keyring.
- The payload digest: the main header's RPMTAG_PAYLOADSHA256 (5092, which the signature covers) must equal the SHA-256 of
  the compressed payload.
- The payload (zstd or xz, cpio "newc") is unpacked into OUTDIR, which must not exist: regular files and directories only,
  no path that leaves OUTDIR. Nothing in the package is run.
"""
import hashlib
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

MAGIC = b"\x8e\xad\xe8\x01"


def header(buf: bytes, pos: int) -> tuple[dict, int, int]:
    if buf[pos:pos + 4] != MAGIC:
        raise SystemExit(f"no RPM header at {pos}")
    nindex, hsize = struct.unpack(">II", buf[pos + 8:pos + 16])
    index = pos + 16
    store = index + 16 * nindex
    tags = {}
    for i in range(nindex):
        tag, typ, off, count = struct.unpack(">IIII", buf[index + 16 * i:index + 16 * i + 16])
        tags[tag] = (typ, store + off, count)
    return tags, pos, store + hsize


def value(buf: bytes, tags: dict, tag: int, end: int):
    typ, off, count = tags[tag]
    if typ == 7:                                   # BIN
        return buf[off:off + count]
    if typ in (6, 8, 9):                           # STRING, STRING_ARRAY, I18NSTRING
        out, p = [], off
        for _ in range(count if typ != 6 else 1):
            e = buf.index(b"\0", p, end)
            out.append(buf[p:e].decode())
            p = e + 1
        return out[0] if typ == 6 else out
    if typ == 4:
        return list(struct.unpack(f">{count}I", buf[off:off + 4 * count]))
    raise SystemExit(f"tag {tag}: type {typ} not read here")


def main() -> None:
    pkg, keyfile, outdir = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    buf = pkg.read_bytes()
    sig, _, sig_end = header(buf, 96)
    main_pos = (sig_end + 7) // 8 * 8
    hdr, hstart, hend = header(buf, main_pos)
    print(f"package {pkg.name}: {len(buf)} bytes, sha256 {hashlib.sha256(buf).hexdigest()}")
    name = "-".join(value(buf, hdr, t, hend) for t in (1000, 1001, 1002)) + "." + value(buf, hdr, 1022, hend)
    print(f"header names {name}")
    if 268 not in sig:
        raise SystemExit(f"no RSA header signature (tag 268); signature tags: {sorted(sig)}")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "sig").write_bytes(value(buf, sig, 268, sig_end))
        (t / "header").write_bytes(buf[hstart:hend])
        subprocess.run(["gpg", "--batch", "--quiet", "--homedir", str(t), "--dearmor", "-o", str(t / "k.gpg"), str(keyfile)],
                       check=True)
        r = subprocess.run(["gpgv", "--homedir", str(t), "--keyring", str(t / "k.gpg"), str(t / "sig"), str(t / "header")],
                           capture_output=True, text=True)
        print("gpgv: " + "\ngpgv: ".join(r.stderr.strip().splitlines()))
        if r.returncode != 0:
            raise SystemExit("header signature: BAD")
    print("header signature: OK")
    payload = buf[hend:]
    want = value(buf, hdr, 5092, hend)[0]
    got = hashlib.sha256(payload).hexdigest()
    if got != want:
        raise SystemExit(f"payload SHA-256 {got} != header's {want}")
    print(f"payload SHA-256 OK ({got})")
    comp = value(buf, hdr, 1125, hend)
    tool = {"zstd": ["zstd", "-dc"], "xz": ["xz", "-dc"]}.get(comp)
    if tool is None:
        raise SystemExit(f"payload compressor {comp!r} not handled")
    cpio = subprocess.run(tool, input=payload, capture_output=True, check=True).stdout
    outdir.mkdir()
    p, n = 0, 0
    while True:
        if cpio[p:p + 6] != b"070701":
            raise SystemExit(f"not a newc cpio entry at {p}")
        f = [int(cpio[p + 6 + 8 * i:p + 14 + 8 * i], 16) for i in range(13)]
        mode, size, namesize = f[1], f[6], f[11]
        nstart = p + 110
        fname = cpio[nstart:nstart + namesize - 1].decode()
        p = (nstart + namesize + 3) // 4 * 4
        data = cpio[p:p + size]
        p = (p + size + 3) // 4 * 4
        if fname == "TRAILER!!!":
            break
        rel = Path(fname.lstrip("./").lstrip("/"))
        if ".." in rel.parts:
            raise SystemExit(f"path leaves the root: {fname}")
        dest = outdir / rel
        kind = mode & 0o170000
        if kind == 0o040000:
            dest.mkdir(parents=True, exist_ok=True)
        elif kind == 0o100000:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            n += 1
        else:
            print(f"skipped (not a file or directory): {fname}")
    print(f"unpacked {n} files into {outdir}")


main()
