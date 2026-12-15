"""LOG-1: what one appraisal costs when the attester's bound MokListRT is a list of minimal 16-byte entries.

Usage, from the repository's root:  PYTHONPATH=src python3 evidence/audit-2026-12-15/fixes/log1_measure.py N [N ...]
For each N it runs the real Verifier (the harness of tests/test_ima_seal.py: a simulated TPM, the genuine fc45-generic
vector, shim's PCR 14 MokList measurement replaced by one of the N-entry list) and prints the Python heap peak during
appraise() above the genuine boot's (tracemalloc), the SB-3 status, the length of its detail and of the signed result,
and how many EFI_SIGNATURE_DATA entries the parser built. The same method as the auditors' proof test
(proof-tests/eventlog/test_log_mok_list_amplification.py). Wall time is printed too, but it depends on the machine.
"""
import base64
import gc
import json
import struct
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tests"))

import test_ima_seal as S  # noqa: E402

from tgos.eventlog import tcg, uefi  # noqa: E402
from tgos.evidence import Evidence  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402


def big_mok_list(n: int) -> bytes:
    body = bytes(16) * n
    return uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + len(body), 0, 16) + body


def appraise(v, tpm, mok: bytes | None) -> tuple[int, dict, float]:
    sess = v.create_session({"ek_public": S._b64(tpm.ek_public), "ak_public": S._b64(tpm.ak_public),
                             "ek_certificate": S._b64(tpm.ek_cert_der)})
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    pcrs = S.quoted_pcrs("fc45-generic")
    msg, sig = tpm.quote(S.derive_nonce(sess["session_id"], secret), pcrs, S.QUOTE_PCRS)
    raw = S.raw_log("fc45-generic")
    uv = {n: (S.VEC / "fc45-generic" / "mok" / n).read_bytes() for n in S.MOK_NAMES}
    if mok is not None:
        first14 = tcg.parse(raw).by_pcr(14)[0]
        raw = S.rewrite(raw, {first14.index: S.tcg_event(14, tcg.EV_IPL, b"MokList\x00", mok)})
        uv["MokListRT"] = mok
    ev = Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der,
                  ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: pcrs[p] for p in S.QUOTE_PCRS}}, event_log=raw, uefi_variables=uv,
                  runtime={}, ima_log=S.raw_ima("fc45-generic"))
    body = json.loads(ev.to_json())
    gc.collect()
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        base = tracemalloc.get_traced_memory()[0]
        t0 = time.monotonic()
        result = v.appraise(sess["session_id"], body)["result"]
        took = time.monotonic() - t0
        peak = tracemalloc.get_traced_memory()[1] - base
    finally:
        tracemalloc.stop()
    return peak, result, took


def main() -> None:
    import tempfile
    built = [0]
    real = uefi.SignatureEntry

    def counting(*a, **kw):
        built[0] += 1
        return real(*a, **kw)
    uefi.SignatureEntry = counting
    with tempfile.TemporaryDirectory() as work:
        tpm = S.SimTPM(Path(work))
        trust = ekcert.TrustStore()
        trust.add_file(tpm.ca_path, "virtual", label="log1-measure")
        v = S.Verifier(trust, S.WK, Path(work) / "state")
        genuine_peak, genuine, _ = appraise(v, tpm, None)
        print(f"genuine boot: heap peak {genuine_peak / 1e6:.1f} MB, signed result {len(json.dumps(genuine))} bytes")
        for n in map(int, sys.argv[1:]):
            mok = big_mok_list(n)
            built[0] = 0
            peak, result, took = appraise(v, tpm, mok)
            sb3 = next(c for c in result["checks"] if c["id"] == "SB-3")
            print(f"{n} entries ({len(mok) / 1e6:.1f} MB MokListRT): heap peak +{(peak - genuine_peak) / 1e6:.1f} MB "
                  f"({(peak - genuine_peak) / len(mok):.1f} x its size); entries built {built[0]}; SB-3 {sb3['status']}, "
                  f"detail {len(sb3['detail'])} bytes: {sb3['detail'][:150]!r}; signed result "
                  f"{len(json.dumps(result))} bytes; {took:.2f} s")


if __name__ == "__main__":
    main()
