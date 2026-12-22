#!/usr/bin/env python3
"""Independent check helpers for the kernel (written for this check, not taken from tools/compare).

  extract VMLINUZ OUT        decompress the payload of a bzImage (header fields payload_offset/payload_length) to OUT
  certs DIR                  the certificates the kernel trusts by itself: system_certificate_list (and the revocation list and
                             blacklist hashes if the kernel has them), located with System.map and the ELF program headers;
                             then a scan of the whole vmlinux for anything that parses as an X.509 certificate.
                             Writes DIR/builtin-N.pem. DIR holds vmlinux and System.map.
"""
import hashlib
import re
import struct
import subprocess
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization


def extract(vmlinuz: Path, out: Path) -> None:
    b = vmlinuz.read_bytes()
    assert b[0x1FE:0x200] == b"\x55\xaa" and b[0x202:0x206] == b"HdrS", "not a bzImage"
    setup = ((b[0x1F1] or 4) + 1) * 512
    off, length = struct.unpack_from("<II", b, 0x248)
    payload = b[setup + off: setup + off + length]
    magic = payload[:6]
    if payload[:4] == b"\x28\xb5\x2f\xfd":
        try:
            from compression import zstd
        except ImportError:                     # Python before 3.14: the zstd command, without the size field at the end
            data = subprocess.run(["zstd", "-dcq"], input=payload[:-4], stdout=subprocess.PIPE, check=True).stdout
            assert len(data) == struct.unpack("<I", payload[-4:])[0], "the unpacked kernel does not have the size its image names"
            kind = "zstd (unpacked by the zstd command; the appended size field is right)"
        else:
            d = zstd.ZstdDecompressor()
            data = d.decompress(payload)
            kind = f"zstd (trailing {len(d.unused_data)} bytes: the appended size field)"
    elif payload[:6] == b"\xfd7zXZ\x00":
        import lzma
        data = lzma.LZMADecompressor().decompress(payload)
        kind = "xz"
    elif payload[:2] == b"\x1f\x8b":
        import zlib
        data = zlib.decompressobj(31).decompress(payload)
        kind = "gzip"
    else:
        sys.exit(f"unknown payload magic {magic.hex()}")
    out.write_bytes(data)
    print(f"vmlinuz {vmlinuz} sha256 {hashlib.sha256(b).hexdigest()}; payload at {setup + off}, {length} bytes, {kind}")
    print(f"vmlinux {out}: {len(data)} bytes, ELF={data[:4] == b'\x7fELF'}, sha256 {hashlib.sha256(data).hexdigest()}")


def loads(elf: bytes):
    phoff, = struct.unpack_from("<Q", elf, 0x20)
    phentsize, phnum = struct.unpack_from("<HH", elf, 0x36)
    segs = []
    for i in range(phnum):
        p_type, _f, p_offset, p_vaddr, _pa, p_filesz, _ms, _al = struct.unpack_from("<IIQQQQQQ", elf, phoff + i * phentsize)
        if p_type == 1:
            segs.append((p_vaddr, p_offset, p_filesz))
    return segs


def va2off(segs, va):
    for vaddr, off, size in segs:
        if vaddr <= va < vaddr + size:
            return off + va - vaddr
    return None


def describe(c: x509.Certificate) -> str:
    der = c.public_bytes(serialization.Encoding.DER)
    try:
        kt = type(c.public_key()).__name__
    except Exception as e:  # noqa: BLE001 - an unknown key type is shown, not fatal
        kt = f"(public key not loadable here: {type(e).__name__}; OID {c.public_key_algorithm_oid.dotted_string})"
    return (f"subject={c.subject.rfc4514_string()} | issuer={c.issuer.rfc4514_string()} | serial={c.serial_number:X} | "
            f"valid {c.not_valid_before_utc:%Y-%m-%d}..{c.not_valid_after_utc:%Y-%m-%d} | key {kt} | sig OID "
            f"{c.signature_algorithm_oid.dotted_string} | sha256(DER) {hashlib.sha256(der).hexdigest()}")


def parse_list(blob: bytes) -> list[x509.Certificate]:
    out, i = [], 0
    while i + 4 <= len(blob) and blob[i] == 0x30 and blob[i + 1] == 0x82:
        n = 4 + int.from_bytes(blob[i + 2:i + 4], "big")
        out.append(x509.load_der_x509_certificate(blob[i:i + n]))
        i += n
    rest = blob[i:]
    if rest.strip(b"\x00"):
        print(f"  !!! {len(rest)} bytes after the certificates are not all zero")
    return out


def certs(d: Path) -> None:
    elf = (d / "vmlinux").read_bytes()
    segs = loads(elf)
    sm = {}
    for line in (d / "System.map").read_text().splitlines():
        a, _t, n = line.split()[:3]
        sm.setdefault(n, int(a, 16))
    print(f"System.map sha256 {hashlib.sha256((d / 'System.map').read_bytes()).hexdigest()}; linux_banner in vmlinux: ", end="")
    o = va2off(segs, sm["linux_banner"])
    print(elf[o:elf.index(b"\n", o)].decode(errors="replace") if o is not None else "not found")
    n = 0
    for lst, size in (("system_certificate_list", "system_certificate_list_size"),
                      ("revocation_certificate_list", "revocation_certificate_list_size")):
        if lst not in sm:
            print(f"{lst}: no such symbol in System.map")
            continue
        so = va2off(segs, sm[size])
        length = struct.unpack_from("<Q", elf, so)[0] if so is not None else None
        lo = va2off(segs, sm[lst])
        print(f"{lst}: address {sm[lst]:x}, file offset {lo}, {size} = {length}")
        if lo is None or length is None:
            continue
        for c in parse_list(elf[lo:lo + length]):
            print(f"  [{lst}] {describe(c)}")
            if lst == "system_certificate_list":
                (d / f"builtin-{n}.pem").write_bytes(c.public_bytes(serialization.Encoding.PEM))
                print(f"  written: builtin-{n}.pem")
                n += 1
    for sym in ("blacklist_hashes", "blacklist_hash_list"):
        if sym in sm:
            o = va2off(segs, sm[sym])
            print(f"{sym}: present at {sm[sym]:x}; first bytes {elf[o:o + 32] if o is not None else b''!r}")
    print("symbols with 'cert' or 'blacklist' and 'list' in System.map: "
          + ", ".join(sorted(k for k in sm if re.search(r"(cert|blacklist).*list|list.*(cert|blacklist)", k))))
    # brute-force scan: every DER SEQUENCE(0x82 len) whose first element is a SEQUENCE(0x82 len), parsed as a certificate
    seen = {}
    for m in re.finditer(rb"\x30\x82(..)\x30\x82", elf, re.S):
        i = m.start()
        total = 4 + int.from_bytes(m.group(1), "big")
        try:
            c = x509.load_der_x509_certificate(elf[i:i + total])
        except Exception:  # noqa: BLE001 - most candidates are not certificates
            continue
        h = hashlib.sha256(elf[i:i + total]).hexdigest()
        seen.setdefault(h, (i, c))
    print(f"scan of the whole vmlinux ({len(elf)} bytes): {len(seen)} distinct parseable X.509 certificate(s)")
    for h, (i, c) in sorted(seen.items(), key=lambda kv: kv[1][0]):
        print(f"  at file offset {i}: {describe(c)}")


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(Path(sys.argv[2]), Path(sys.argv[3]))
    elif sys.argv[1] == "certs":
        certs(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
