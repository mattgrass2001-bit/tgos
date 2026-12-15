"""CPU time of one Verifier.appraise with MAX_IMA_ENTRIES minimal IMA entries, for three PCR selections (audit TPM-1/VER-1).

Run from the repository root:  PYTHONPATH=src python3 evidence/audit-2026-12-15/fixes/measure_verifier_cpu.py [--skip-wide]
--skip-wide leaves out the audit's 16 x SHA-256 PCR 0-63 selection (on dev 37794b8 it takes about 100 s; the auditors
measured 108.5 s, proof-tests/tpm/measure_tpm1.txt). Simulated part: the TPM's keys and signing (QNTPM from
tests/test_protocol_hardening.py). The request goes through the real parse_request_json and Verifier.appraise.
"""
from __future__ import annotations

import base64
import hashlib
import struct
import sys
import tempfile
import time
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tests"))

import test_protocol_hardening as ph          # noqa: E402
from tgos.evidence import Evidence, derive_nonce   # noqa: E402
from tgos.tpm import structures as s          # noqa: E402
from tgos.verifier import service             # noqa: E402


def tpm2b(b: bytes) -> bytes:
    return struct.pack(">H", len(b)) + b


SELECTIONS = [
    ("agent (SHA-256 PCR 0-15)", struct.pack(">IHB", 1, s.ALG_SHA256, 3) + b"\xff\xff\x00"),
    ("widest a TPM signs and the verifier uses (SHA-256 PCR 0-23)", struct.pack(">IHB", 1, s.ALG_SHA256, 3) + b"\xff" * 3),
    ("audit TPM-1 (16 x SHA-256 PCR 0-63)", struct.pack(">I", 16) + (struct.pack(">HB", s.ALG_SHA256, 8) + b"\xff" * 8) * 16),
]
ima = (struct.pack("<I", 10) + bytes(20) + struct.pack("<I", 1) + b"x" + struct.pack("<I", 0)) * service.MAX_IMA_ENTRIES
work = Path(tempfile.mkdtemp())
tpm = ph.QNTPM(work / "tpm")
v = ph.verifier_for(tpm, work / "state", qualified_signer="enforce")
print(f"IMA list: {service.MAX_IMA_ENTRIES} entries, {len(ima)} bytes")
for label, selection in SELECTIONS:
    if "--skip-wide" in sys.argv and "audit" in label:
        print(f"{label}: skipped")
        continue
    sid, secret, _ = ph.session(v, tpm)
    nonce = derive_nonce(sid, secret)
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + tpm2b(tpm.qualified_name) + tpm2b(nonce)
           + struct.pack(">QIIB", 1, 0, 0, 1) + struct.pack(">Q", 0) + selection
           + tpm2b(hashlib.sha256(b"matches no prefix").digest()))
    sig = struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + tpm2b(tpm.ak.sign(att, padding.PKCS1v15(), hashes.SHA256()))
    ev = Evidence(session_id=sid, ek_public=tpm.ek_public, ak_public=tpm.ak_public, quote_message=att, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: bytes(32) for p in range(64)}}, event_log=b"", ima_log=ima)
    raw = ev.to_json().encode()
    t = time.process_time()
    try:
        body = service.parse_request_json(raw, service.EVIDENCE_LIMITS)
        outcome = v.appraise(sid, body)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
    except service.VerifierError as exc:
        outcome = f"refused: ...{str(exc)[-110:]}"
    print(f"{label}: request {len(raw)} bytes, parse + appraise {time.process_time() - t:.1f} s CPU, {outcome}",
          flush=True)
