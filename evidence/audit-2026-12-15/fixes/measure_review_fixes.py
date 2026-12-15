"""CPU cost of the second-round changes (review RV-2, RV-3, RE-5), one run each, process CPU time.

Run from the repository's root: PYTHONPATH=src python3 evidence/audit-2026-12-15/fixes/measure_review_fixes.py
Level UNIT: simulated TPM (QNTPM from tests/test_protocol_hardening.py), no VM, no lab.
"""
from __future__ import annotations

import base64
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "tests")
import test_protocol_hardening as ph  # noqa: E402
from tgos import evidence  # noqa: E402
from tgos.evidence import derive_nonce  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier import service  # noqa: E402


def cpu(f):
    t = time.process_time()
    r = f()
    return time.process_time() - t, r


def main() -> None:
    print(f"# Python {sys.version.split()[0]}")
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        tpm = ph.QNTPM(d / "tpm")
        v = ph.verifier_for(tpm, d / "state")
        sid, secret, _ = ph.session(v, tpm)
        nonce = derive_nonce(sid, secret)
        ima = (b"\x0a\x00\x00\x00" + bytes(20) + b"\x01\x00\x00\x00x\x00\x00\x00") * 300_000
        body = ph.body(tpm, sid, nonce, ima_bytes=ima)
        bodies = [("300,000 minimal IMA entries", json.dumps(body).encode())]
        many = ph.body(tpm, sid, nonce)
        many["runtime"] = {"iommu_group_devices": {str(i): ["d%02x" % j for j in range(12)] for i in range(18_000)}}
        bodies.append(("18,000 lists of 12 ASCII strings", json.dumps(many).encode()))
        many["runtime"] = {"iommu_group_devices": {str(i): ["d%02x" % j if (i * 12 + j) % 4 else "dé"
                                                            for j in range(12)] for i in range(18_000)}}
        bodies.append(("the same, every 4th string with a non-ASCII character", json.dumps(many).encode()))
        print("## RV-2: the surrogate walk in strict_json_loads and canonical")
        for name, raw in bodies:
            assert service.json_body_problem(raw, service.EVIDENCE_LIMITS) is None
            t_parse, doc = cpu(lambda: service.parse_request_json(raw, service.EVIDENCE_LIMITS))
            t_walk, _ = cpu(lambda: evidence.refuse_unpaired_surrogates(doc))
            t_canon, _ = cpu(lambda: service.canonical(doc))
            print(f"{name}: body {len(raw) / 2**20:.1f} MiB; parse_request_json {t_parse:.3f} s (walk included); "
                  f"the walk alone {t_walk:.4f} s; canonical {t_canon:.3f} s (walk included)")
        print("## RV-3: strict_b64decode against b64decode(validate=True)")
        text = body["ima_log"]
        t1, _ = cpu(lambda: base64.b64decode(text, validate=True))
        t2, _ = cpu(lambda: evidence.strict_b64decode(text))
        print(f"ima_log, {len(text) / 2**20:.1f} MiB of base64: b64decode(validate=True) {t1:.3f} s, "
              f"strict_b64decode {t2:.3f} s")
        print("## RE-5: ekcert._oid on one OID of n bytes (unchanged code; ends in ValueError when the number is turned "
              "into text)")
        for n in (16 * 1024, 64 * 1024, 256 * 1024):
            raw = b"\x2a" + b"\xff" * (n - 2) + b"\x7f"

            def decode(raw=raw) -> str:
                try:
                    ekcert._oid(raw)
                    return "returned"
                except ValueError:
                    return "ValueError"
            t, how = cpu(decode)
            print(f"OID of {n} bytes: {t:.3f} s, {how}")
        req = {"ek_public": ph._b64(tpm.ek_public), "ak_public": ph._b64(tpm.ak_public),
               "ek_certificate": ph._b64(b"\x30\x83" + (760_000).to_bytes(3, "big") + bytes(760_000))}
        start = time.process_time()
        try:
            v.create_session(req)
            how = "accepted"
        except service.VerifierError as exc:
            how = f"refused: {exc}"
        print(f"create_session with a 760,005-byte EK certificate: {time.process_time() - start:.3f} s, {how}")


if __name__ == "__main__":
    main()
