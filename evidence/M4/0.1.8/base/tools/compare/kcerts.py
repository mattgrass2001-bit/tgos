#!/usr/bin/env python3
"""TGOS 0.1.8 base move, plan step 3: the X.509 certificates built into a kernel.

  python3 -B -I kcerts.py VMLINUX SYSTEM_MAP

1. The kernel's own key list: the bytes between the symbols system_certificate_list and system_certificate_list_size
   (certs/system_certificates.S: the build's module signing key, then CONFIG_SYSTEM_TRUSTED_KEYS), read through the ELF
   program headers of the decompressed vmlinux. These keys go to the .builtin_trusted_keys keyring.
2. Every other DER certificate anywhere in vmlinux (a scan for 30 82 .. .. 30 82), so that nothing else is missed.
Each certificate: subject, issuer, serial, validity, SHA-256 of the DER and of the SubjectPublicKeyInfo, and the
data/wellknown-keys entry with that SPKI, if any. Reads the two files and the repo; writes nothing.
"""
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization

REPO = Path(__file__).resolve().parents[6]
WK = REPO / "data" / "wellknown-keys"
INDEX = json.loads((WK / "index.json").read_text(encoding="utf-8"))
BY_SPKI = {k["spki_sha256"]: k["id"] for k in INDEX["keys"]}


def segments(data: bytes) -> list[tuple[int, int, int]]:
    if data[:4] != b"\x7fELF" or data[4] != 2:
        sys.exit("not an ELF64 file")
    phoff, = struct.unpack_from("<Q", data, 0x20)
    phentsize, phnum = struct.unpack_from("<HH", data, 0x36)
    out = []
    for i in range(phnum):
        p_type, _flags, off, vaddr, _paddr, filesz, _memsz, _align = struct.unpack_from("<IIQQQQQQ", data, phoff + i * phentsize)
        if p_type == 1:
            out.append((vaddr, off, filesz))
    return out


def offset(segs, va: int) -> int | None:
    for vaddr, off, size in segs:
        if vaddr <= va < vaddr + size:
            return off + va - vaddr
    return None


def describe(der: bytes) -> str:
    c = x509.load_der_x509_certificate(der)
    spki = hashlib.sha256(c.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
    try:
        ski = c.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value.digest.hex().upper()
    except x509.ExtensionNotFound:
        ski = "-"
    return (f"subject {c.subject.rfc4514_string()}\n      issuer {c.issuer.rfc4514_string()}\n      serial {c.serial_number:X}  valid "
            f"{c.not_valid_before_utc:%Y-%m-%d} .. {c.not_valid_after_utc:%Y-%m-%d}  key {c.public_key().__class__.__name__.lstrip('_')} "
            f"{getattr(c.public_key(), 'key_size', '')}\n      subjectKeyIdentifier {ski}\n      sha256(DER) {hashlib.sha256(der).hexdigest()}\n"
            f"      sha256(SPKI) {spki}  data/wellknown-keys: {BY_SPKI.get(spki, 'not listed')}")


def certs_in(blob: bytes) -> list[bytes]:
    out, pos = [], 0
    while pos + 4 <= len(blob) and blob[pos] == 0x30 and blob[pos + 1] == 0x82:
        n = 4 + struct.unpack_from(">H", blob, pos + 2)[0]
        out.append(blob[pos:pos + n])
        pos += n
    return out


def main() -> int:
    vmlinux, sysmap = Path(sys.argv[1]), Path(sys.argv[2])
    data = vmlinux.read_bytes()
    syms = {}
    for line in sysmap.read_text().splitlines():
        parts = line.split()
        if len(parts) == 3:
            syms.setdefault(parts[2], int(parts[0], 16))
    segs = segments(data)
    print(f"vmlinux {vmlinux.name}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}")
    for s in ("system_certificate_list", "system_certificate_list_size", "module_cert_size", "system_extra_cert", "system_extra_cert_used",
              "revocation_certificate_list", "revocation_certificate_list_size", "blacklist_hashes"):
        print(f"  System.map {s}: {hex(syms[s]) if s in syms else 'absent'}")
    start, size_va = syms.get("system_certificate_list"), syms.get("system_certificate_list_size")
    builtin = set()
    if start is not None and size_va is not None:
        so = offset(segs, size_va)
        size = struct.unpack_from("<Q", data, so)[0]
        lo = offset(segs, start)
        blob = data[lo:lo + size]
        found = certs_in(blob)
        print(f"\n1. system_certificate_list: {size} bytes at file offset {lo:#x}; {len(found)} certificate(s), "
              f"{size - sum(map(len, found))} byte(s) after them")
        for i, der in enumerate(found, 1):
            builtin.add(hashlib.sha256(der).hexdigest())
            print(f"  [{i}] {describe(der)}")
    else:
        print("\n1. no system_certificate_list in System.map")
    print("\n2. every DER certificate in vmlinux (scan for 30 82 .. .. 30 82)")
    seen = {}
    for m in re.finditer(rb"\x30\x82(..)\x30\x82", data, re.S):
        n = 4 + struct.unpack(">H", m.group(1))[0]
        der = data[m.start():m.start() + n]
        try:
            x509.load_der_x509_certificate(der)
        except ValueError:
            continue
        seen.setdefault(hashlib.sha256(der).hexdigest(), (m.start(), der))
    for h, (off, der) in sorted(seen.items(), key=lambda kv: kv[1][0]):
        print(f"  at {off:#x} ({'in system_certificate_list' if h in builtin else 'elsewhere'}): {describe(der)}")
    print(f"  {len(seen)} distinct certificate(s); {len(set(seen) - builtin)} outside system_certificate_list")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
