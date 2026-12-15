"""LOG-1: an attester-supplied MokListRT (EFI_SIGNATURE_LIST) is parsed in full, entry by entry, with no bound.

Run from the repository root:
    PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/proof-tests/eventlog/

A client with any TPM-backed session (it passed credential activation and signed the quote over the session nonce)
uploads evidence whose MokListRT is one EFI_SIGNATURE_LIST of minimal 16-byte entries (owner GUID only) and whose event
log carries shim's PCR 14 MokList measurement of exactly those bytes, so SB-3 calls mok_certificates() on it. The quote
does not have to match the log: Verifier.appraise() runs interpret(), bind_mok_variables() and evaluate() whatever
the quote says. Every 16 bytes become a SignatureEntry, an Authority, a string in the SB-3 detail and a list item in the
signed result - about 24 times the input in memory. The verifier bounds IMA entries (MAX_IMA_ENTRIES, ~4x) and the
measured command line, but not this list. Measured by hand with a 24 MB MokListRT (32 MB body, under MAX_BODY): one
appraisal ran 8 s and raised the process's maximum RSS from 182 MB to 765 MB, and its SB-3 detail alone was 16.5 MB.
"""
from __future__ import annotations

import base64
import gc
import json
import struct
import sys
import tracemalloc
from pathlib import Path

import pytest

REPO = Path.cwd()
sys.path.insert(0, str(REPO / "tests"))

from test_ima_seal import (MOK_NAMES, QUOTE_PCRS, VEC, WK, SimTPM, Verifier, _b64, derive_nonce,  # noqa: E402
                           quoted_pcrs, raw_ima, raw_log, rewrite, tcg_event)

from tgos.eventlog import tcg, uefi  # noqa: E402
from tgos.evidence import Evidence  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402

ENTRIES = 100_000


def big_mok_list(n: int) -> bytes:
    body = bytes(16) * n          # EFI_SIGNATURE_DATA = owner GUID only, SignatureSize 16 (accepted: sig_size >= 16)
    return uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + len(body), 0, 16) + body


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    work = tmp_path_factory.mktemp("logmok")
    tpm = SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="audit-anchor")
    return tpm, Verifier(trust, WK, work / "state")


def evidence(harness, mok: bytes | None) -> tuple[str, dict]:
    tpm, v = harness
    sess = v.create_session({"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public),
                             "ek_certificate": _b64(tpm.ek_cert_der)})
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    pcrs = quoted_pcrs("fc45-generic")
    msg, sig = tpm.quote(derive_nonce(sess["session_id"], secret), pcrs, QUOTE_PCRS)
    raw = raw_log("fc45-generic")
    uv = {n: (VEC / "fc45-generic" / "mok" / n).read_bytes() for n in MOK_NAMES}
    if mok is not None:
        first14 = tcg.parse(raw).by_pcr(14)[0]          # shim's MokList measurement (position 1)
        raw = rewrite(raw, {first14.index: tcg_event(14, tcg.EV_IPL, b"MokList\x00", mok)})
        uv["MokListRT"] = mok
    ev = Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der,
                  ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: pcrs[p] for p in QUOTE_PCRS}}, event_log=raw, uefi_variables=uv,
                  runtime={}, ima_log=raw_ima("fc45-generic"))
    return sess["session_id"], json.loads(ev.to_json())


def appraisal_peak(harness, mok: bytes | None) -> tuple[int, dict]:
    sid, body = evidence(harness, mok)
    gc.collect()
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        base = tracemalloc.get_traced_memory()[0]
        signed = harness[1].appraise(sid, body)
        peak = tracemalloc.get_traced_memory()[1] - base
    finally:
        tracemalloc.stop()
    return peak, signed["result"]


def test_log1_mok_list_parsing_is_bounded(harness):
    mok = big_mok_list(ENTRIES)
    genuine_peak, _ = appraisal_peak(harness, None)
    peak, result = appraisal_peak(harness, mok)
    sb3 = next(c for c in result["checks"] if c["id"] == "SB-3")
    # The attack really reaches SB-3's parser: the list is bound to the (attacker's) PCR 14 measurement and parsed.
    assert sb3["status"] == "fail" and f"{ENTRIES} entries in MokListRT" in sb3["detail"]
    extra = peak - genuine_peak
    # Secure behaviour: the MOK list costs at most a small multiple of its own size (the IMA list, which the verifier
    # does bound, costs ~4x), and the signed result does not grow with the number of entries an attester invents.
    assert extra <= 8 * len(mok), (f"appraisal peak grew by {extra / 1e6:.1f} MB for a {len(mok) / 1e6:.1f} MB MokListRT "
                                   f"({extra / len(mok):.0f}x)")
    assert len(sb3["detail"]) < 64 * 1024, f"SB-3 detail is {len(sb3['detail'])} bytes"
