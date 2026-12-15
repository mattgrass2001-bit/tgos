"""Cost of reading a hostile, unsigned EK certificate (review RE-5): is any reader of ekcert.py super-linear?

For each shape below the script builds one certificate at size n and at size 2n and runs validate_ek_certificate on it
with an empty trust store. It counts the source lines of ekcert.py that run (independent of the machine) and the CPU
time. A ratio near 2 (or near 1) between 2n and n is linear (or bounded); near 4 is quadratic. Look at both ratios: the
first round's _oid ran a linear number of lines, but each of them shifted a growing integer. Every value is read
before any signature is checked, so anyone who can open a session can send it. Shapes that the library refuses when it
loads the certificate never reach ekcert's own readers; they are listed too.

Usage, from the repository's root (the argument is the `src` directory whose tgos is checked; default src):
    python3 evidence/audit-2026-12-15/fixes/ekcert_der_cost.py [SRC]
Throw-away keys only.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import struct
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO / "src"))
sys.dont_write_bytecode = True

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, rsa  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

from tgos.tpm import ekcert  # noqa: E402
from tgos.tpm import structures as s  # noqa: E402

NOW = dt.datetime.now(dt.timezone.utc)
# BasicConstraints with an encoded DEFAULT cA=FALSE (as Intel's EK certificates): the library then refuses every
# extension, and ekcert reads the subjectAltName with its own reader too.
BC_DEFAULT = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.5.29.19"), bytes.fromhex("3003010100"))


def tlv(tag: int, content: bytes) -> bytes:
    n = len(content)
    if n < 0x80:
        return bytes([tag, n]) + content
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(b)]) + b + content


def ek_public_area(key: rsa.RSAPrivateKey) -> bytes:
    def tpm2b(b: bytes) -> bytes:
        return struct.pack(">H", len(b)) + b
    attrs = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_ADMIN_WITH_POLICY | s.OA_RESTRICTED
             | s.OA_DECRYPT)
    policy = bytes.fromhex("837197674484B3F81A90CC8D46A5D724FD52D76E06520B64F2A1DA1B331469AA")
    body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, attrs) + tpm2b(policy)
            + struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB) + struct.pack(">H", s.ALG_NULL)
            + struct.pack(">HI", 2048, 0) + tpm2b(key.public_key().public_numbers().n.to_bytes(256, "big")))
    return tpm2b(body)


def cert(pub, extensions=(), issuer: x509.Name | None = None) -> bytes:
    b = (x509.CertificateBuilder().subject_name(x509.Name([]))
         .issuer_name(issuer or x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "nobody")]))
         .public_key(pub).serial_number(1).not_valid_before(NOW - dt.timedelta(days=1))
         .not_valid_after(NOW + dt.timedelta(days=1)))
    for ext, critical in extensions:
        b = b.add_extension(ext, critical=critical)
    return b.sign(ec.generate_private_key(ec.SECP256R1()), hashes.SHA256()).public_bytes(serialization.Encoding.DER)


def raw(oid: str, value: bytes, critical: bool = False):
    return x509.UnrecognizedExtension(x509.ObjectIdentifier(oid), value), critical


def san_value(attributes: bytes) -> bytes:
    return tlv(0x30, tlv(0xA4, tlv(0x30, attributes)))


SHAPES = {
    "EKU: one OID of n bytes": lambda pub, n: cert(pub, [raw("2.5.29.37", tlv(0x30, tlv(0x06, b"\x2b" + b"\x81" * n + b"\x01")))]),
    "subjectAltName: one attribute type OID of n bytes": lambda pub, n: cert(pub, [(BC_DEFAULT, True), raw(
        "2.5.29.17", san_value(tlv(0x31, tlv(0x30, tlv(0x06, b"\x2b" + b"\x81" * n + b"\x01") + tlv(0x0C, b"x")))))]),
    "EKU: n/5 short OIDs": lambda pub, n: cert(pub, [raw("2.5.29.37", tlv(0x30, bytes.fromhex("06032b0601") * (n // 5)))]),
    "subjectAltName: n/12 TCG attributes (own reader)": lambda pub, n: cert(pub, [(BC_DEFAULT, True), raw(
        "2.5.29.17", san_value(tlv(0x31, b"".join(tlv(0x30, tlv(0x06, bytes.fromhex("67810502")) + tlv(0x0C, b"ab"))
                                                   for _ in range(n // 12)))))]),
    "subjectAltName: one attribute value of n bytes (own reader)": lambda pub, n: cert(pub, [(BC_DEFAULT, True), raw(
        "2.5.29.17", san_value(tlv(0x31, tlv(0x30, tlv(0x06, bytes.fromhex("67810201")) + tlv(0x0C, b"a" * n)))))]),
    "n/16 extensions with distinct OIDs": lambda pub, n: cert(pub, [raw(f"1.3.6.1.4.1.{i}", b"\x05\x00")
                                                                     for i in range(n // 16)]),
    "keyUsage: a BIT STRING of n bytes": lambda pub, n: cert(pub, [raw("2.5.29.15", tlv(0x03, b"\x00" + b"\xff" * n),
                                                                       True)]),
    "issuer name: n/16 attributes": lambda pub, n: cert(pub, issuer=x509.Name(
        [x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, f"u{i}") for i in range(n // 16)])),
}


def lines_and_cpu(call):
    count, target = 0, ekcert.__file__

    def local(frame, event, arg):
        nonlocal count
        if event == "line":
            count += 1
        return local

    def tracer(frame, event, arg):
        return local if frame.f_code.co_filename == target else None

    sys.settrace(tracer)
    try:
        res = call()
    finally:
        sys.settrace(None)
    started = time.process_time()
    call()
    return res, count, time.process_time() - started


def main() -> None:
    print(f"# ekcert_der_cost.py over ekcert.py with SHA-256 "
          f"{hashlib.sha256(Path(ekcert.__file__).read_bytes()).hexdigest()[:16]}..., run {NOW:%Y-%m-%dT%H:%MZ}")
    key = rsa.generate_private_key(65537, 2048)
    ek = s.parse_public(ek_public_area(key))
    store = ekcert.TrustStore()
    for name, make in SHAPES.items():
        rows = []
        for n in (100_000, 200_000):
            der = make(key.public_key(), n)
            res, lines, cpu = lines_and_cpu(lambda: ekcert.validate_ek_certificate(der, ek, store))
            rows.append((len(der), lines, cpu, res))
        (s1, l1, c1, _), (s2, l2, c2, res) = rows
        first = (res.problems[0] if res.problems else "-")[:110]
        print(f"{name}:\n  {s1} bytes: {l1} lines, {c1:.3f} s CPU; {s2} bytes: {l2} lines, {c2:.3f} s CPU; "
              f"ratio: lines {l2 / max(l1, 1):.2f}, CPU {c2 / c1 if c1 >= 0.005 else float('nan'):.2f}\n"
              f"  ok={res.ok} first problem: {first}")


if __name__ == "__main__":
    main()
