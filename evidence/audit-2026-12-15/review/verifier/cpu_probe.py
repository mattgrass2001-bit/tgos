"""Reviewer probe: CPU seconds of parse_request_json + Verifier.appraise for hostile bodies inside INV-20's limits
(32 MiB evidence body, 300,000 IMA entries), against the honest maxima. Run from the review tree:
  PYTHONPATH=src python3 evidence/audit-2026-12-15/review/verifier/cpu_probe.py [case ...]
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tests"))   # the repository's tests/
import test_ima_seal as seal                  # noqa: E402
import test_protocol_hardening as ph          # noqa: E402
from tgos.evidence import derive_nonce        # noqa: E402
from tgos.verifier import service             # noqa: E402

work = Path(tempfile.mkdtemp())
tpm = ph.QNTPM(work / "tpm")
v = ph.verifier_for(tpm, work / "state", qualified_signer="enforce")
BASE_LOG = seal.raw_log("fc45-generic")


def event(pcr: int, etype: int, data: bytes) -> bytes:
    return (struct.pack("<III", pcr, etype, 1) + struct.pack("<H", 0x000B) + hashlib.sha256(data).digest()
            + struct.pack("<I", len(data)) + data)


EV_IPL = 0x0D


def violation_ima(n):
    return (struct.pack("<I", 10) + bytes(20) + struct.pack("<I", 1) + b"x" + struct.pack("<I", 0)) * n


def legacy_ima(n):
    """'ima' template entries, minimal on the wire, padded to 276 bytes for hashing."""
    d = bytes(20)
    name = b""
    hash_input = d + name.ljust(256, b"\x00")
    td = hashlib.sha1(hash_input).digest()
    return (struct.pack("<I", 10) + td + struct.pack("<I", 3) + b"ima" + d + struct.pack("<I", 0) + name) * n


def run(label, **kw):
    sid, secret, _ = ph.session(v, tpm)
    body = ph.body(tpm, sid, derive_nonce(sid, secret), **kw)
    raw = json.dumps(body).encode()
    t = time.process_time()
    try:
        b = service.parse_request_json(raw, service.EVIDENCE_LIMITS)
        out = v.appraise(sid, b)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
    except service.VerifierError as exc:
        out = f"refused: {str(exc)[:120]}"
    print(f"{label}: body {len(raw) / 2**20:.1f} MiB, {time.process_time() - t:.2f} s CPU, {out}", flush=True)


def small_cert():
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes as h
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.x509.oid import NameOID
    k = ec.generate_private_key(ec.SECP256R1())
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "a")])
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(1)
         .not_valid_before(datetime.datetime(2020, 1, 1)).not_valid_after(datetime.datetime(2030, 1, 1)).sign(k, h.SHA256()))
    return c.public_bytes(Encoding.DER)


def var_data(name: str, data: bytes) -> bytes:
    u = name.encode("utf-16-le")
    return bytes(16) + struct.pack("<QQ", len(name), len(data)) + u + data


EV_AUTH, EV_ACTION = 0x800000E0, 0x80000007


CASES = {
    "honest-fc45": lambda: run("honest fc45 body"),
    "ima-300k-violations": lambda: run("300,000 violation IMA entries", ima_bytes=violation_ima(300_000)),
    "ima-300k-legacy": lambda: run("300,000 legacy 'ima' IMA entries", ima_bytes=legacy_ima(300_000)),
    "ima-one-huge-entry": lambda: run("one IMA entry with 23 MiB template data", ima_bytes=(
        lambda data: struct.pack("<I", 10) + hashlib.sha1(data).digest() + struct.pack("<I", 6) + b"ima-ng"
        + struct.pack("<I", len(data)) + data)(struct.pack("<I", 23 * 2**20 - 8) + bytes(23 * 2**20 - 8)
                                                + struct.pack("<I", 0))),
    "pcr8-linux-loads": lambda: run("PCR 8: many 'linux' loads each followed by a 64 KiB cmdline", log_bytes=BASE_LOG + b"".join(
        event(8, EV_IPL, b"grub_cmd: linux /vmlinuz" + b" x" * 32768) + event(8, EV_IPL, b"kernel_cmdline: /vmlinuz" + b" x" * 32768)
        for _ in range(300))),
    "pcr8-one-huge-pair": lambda: run("PCR 8: one 'linux' load with a 11 MiB argument list", log_bytes=BASE_LOG
                                      + event(8, EV_IPL, b"grub_cmd: linux /vmlinuz" + b" x" * (5 * 2**20 + 2**19))
                                      + event(8, EV_IPL, b"kernel_cmdline: /vmlinuz" + b" x" * (5 * 2**20 + 2**19))),
    "pcr8-many-small": lambda: run("PCR 8: 99,000 small grub_cmd events", log_bytes=BASE_LOG + b"".join(
        event(8, EV_IPL, b"grub_cmd: linux /v") for _ in range(99_000))),
    "pcr7-authorities": lambda: (lambda cert: run(f"PCR 7: 60,000 authority events ({len(cert)}-byte EC cert)", log_bytes=BASE_LOG + b"".join(
        event(7, EV_AUTH, var_data("db", bytes(16) + cert)) for _ in range(60_000))))(small_cert()),
    "pcr7-actions": lambda: run("PCR 7: 99,000 unknown EV_EFI_ACTION events", log_bytes=BASE_LOG + b"".join(
        event(7, EV_ACTION, b"x%06d" % i) for i in range(99_000))),
    "proc-cmdline-big": lambda: run("runtime proc_cmdline of 30 MiB", runtime={"proc_cmdline": "x " * (15 * 2**20)}),
}

if __name__ == "__main__":
    for name in sys.argv[1:] or CASES:
        CASES[name]()
