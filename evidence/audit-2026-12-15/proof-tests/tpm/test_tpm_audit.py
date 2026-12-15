"""Audit TPM (structures.py / quote.py / credential.py and their use in verifier/service.py): proof tests.

Run from the repository root:
    PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/proof-tests/tpm/   (from the repository root)

Every test asserts the SECURE behaviour, so it fails on the current code because of the finding it names.
Simulated parts: the TPM (tests/test_protocol_hardening.py QNTPM: software EK/AK, real Qualified Name). Every verifier
code path is the real one.
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

import tgos

REPO = Path(tgos.__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests"))

import test_ima_seal as seal                       # noqa: E402
import test_protocol_hardening as ph               # noqa: E402
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce   # noqa: E402
from tgos.tpm import quote as q                    # noqa: E402
from tgos.tpm import structures as s               # noqa: E402

VEC = REPO / "tests" / "vectors"


def _tpm2b(b: bytes) -> bytes:
    return struct.pack(">H", len(b)) + b


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def _violation_ima(n: int) -> bytes:
    """n minimal IMA entries on PCR 10 that ima.parse accepts (violation entries: 33 bytes each)."""
    one = struct.pack("<I", 10) + bytes(20) + struct.pack("<I", 1) + b"x" + struct.pack("<I", 0)
    return one * n


# === TPM-1: the PCR selection's size is unbounded in work, multiplied by every IMA prefix ===========================
def test_tpm1_appraisal_work_does_not_scale_with_an_impossible_pcr_selection(tmp_path, monkeypatch):
    """A client with no TPM at all (software EK/AK, any bytes as the EK certificate) gets a session, activates it and
    signs a TPMS_ATTEST whose TPML_PCR_SELECTION lists the SHA-256 bank 16 times with sizeofSelect 8 (PCR 0-63) - no
    PC Client TPM can produce that (PCR_SELECT_MAX 3, count <= HASH_COUNT). bind_ima_pcr10 then recomputes a
    1,024-value pcrDigest for every prefix of the IMA list: 300,000 entries cost ~95 s of CPU (GIL held) per appraisal
    instead of ~0.7 s, and two such requests hold both appraisal slots (MAX_APPRAISALS=2)."""
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    sess = v.create_session({"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public),
                             "ek_certificate": _b64(b"not a certificate")})       # no TPM, no certificate needed
    assert not sess["ek_certificate"]["ok"]
    sid = sess["session_id"]
    nonce = derive_nonce(sid, tpm.activate_credential(base64.b64decode(sess["credential"])))
    selection = [s.PCRSelection(s.ALG_SHA256, tuple(range(64)))] * 16
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + _tpm2b(tpm.qualified_name)
           + _tpm2b(nonce) + struct.pack(">QIIB", 1, 0, 0, 1) + struct.pack(">Q", 0)
           + s.marshal_pcr_selection_list(selection) + _tpm2b(hashlib.sha256(b"matches no prefix").digest()))
    sig = struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(tpm.ak.sign(att, padding.PKCS1v15(), hashes.SHA256()))
    n = 4000
    ev = Evidence(session_id=sid, ek_public=tpm.ek_public, ak_public=tpm.ak_public, quote_message=att,
                  quote_signature=sig, quoted_pcrs={"sha256": {p: bytes(32) for p in range(64)}}, event_log=b"",
                  ima_log=_violation_ima(n))
    work = {"values": 0}
    real = q.expected_pcr_digest

    def counting(attest, pcr_values, alg):
        work["values"] += sum(len(sel.pcrs) for sel in attest.pcr_selections)
        return real(attest, pcr_values, alg)

    monkeypatch.setattr(q, "expected_pcr_digest", counting)
    result = v.appraise(sid, json.loads(ev.to_json()))["result"]
    assert result["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "not_met"
    # Secure: what a genuine TPM can make the verifier hash per IMA prefix is one bank of 24 PCRs. Anything beyond is
    # refused before the prefix search, or the search is not proportional to the selection.
    assert work["values"] <= (n + 2) * 24, (
        f"appraisal hashed {work['values']} PCR values for {n} IMA entries "
        f"({work['values'] // (n + 1)} per prefix): work = IMA entries x attacker-chosen selection size")


def test_tpm1_parser_refuses_selections_no_tpm_produces():
    """Unit side of TPM-1: sizeofSelect above PCR_SELECT_MAX (3 for the 24 PCRs of a PC Client TPM) and the same bank
    listed twice are structures a TPM never signs; the parser accepts both today."""
    for sel in ([s.PCRSelection(s.ALG_SHA256, tuple(range(64)))],
                [s.PCRSelection(s.ALG_SHA256, (0,)), s.PCRSelection(s.ALG_SHA256, (0,))]):
        r = s.Reader(s.marshal_pcr_selection_list(sel))
        with pytest.raises(s.TPMParseError):
            s.parse_pcr_selection_list(r)


# === TPM-2: the EK pseudonym is an HMAC of the attester's ENCODING, not of the EK ==================================
def _appraise_with_ek_encoding(v, tpm, ek_public: bytes) -> dict:
    sess = v.create_session({"ek_public": _b64(ek_public), "ak_public": _b64(tpm.ak_public),
                             "ek_certificate": _b64(tpm.ek_cert_der)})
    sid = sess["session_id"]
    nonce = derive_nonce(sid, tpm.activate_credential(base64.b64decode(sess["credential"])))
    body = ph.body(tpm, sid, nonce)
    body["ek_public"] = _b64(ek_public)
    return v.appraise(sid, body)["result"]


def test_tpm2_one_tpm_has_one_ek_pseudonym_with_the_qualified_signer_enforced(tmp_path):
    """`tgos verifier` (qualifiedSigner enforced): the same TPM, its EK sent once as TPM2B_PUBLIC (what tpm2-tools and the
    agent send) and once as the bare TPMT_PUBLIC, gets two different subject.ek_pseudonym values, both with
    hardware_trust from the EK chain. A relying party that bans or rate-limits by pseudonym is evaded."""
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    wrapped = tpm.ek_public
    bare = wrapped[2:]
    assert s.parse_public(wrapped).raw == s.parse_public(bare).raw
    r1, r2 = _appraise_with_ek_encoding(v, tpm, wrapped), _appraise_with_ek_encoding(v, tpm, bare)
    for r in (r1, r2):
        assert r["verdicts"]["hardware_trust"] == "virtual" and r["quote"]["qualified_signer"]["matches"]
    assert r1["subject"]["ek_pseudonym"] == r2["subject"]["ek_pseudonym"], "one TPM, two pseudonyms"


def test_tpm2_report_mode_gives_unlimited_pseudonyms_for_one_certified_ek(tmp_path):
    """Library default (qualified_signer='report'): any authPolicy/attribute bytes around the certified EK key are
    accepted (make_credential and the certificate check use only the key, nameAlg and symmetric definition), so one
    TPM can mint as many trusted pseudonyms as it likes."""
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state")
    area = tpm.ek_public[2:]
    seen = set()
    for i in range(3):
        pol = hashlib.sha256(b"any policy %d" % i).digest()
        # TPMT_PUBLIC: type(2) nameAlg(2) attributes(4) authPolicy(TPM2B) ... ; swap only the authPolicy
        plen = struct.unpack(">H", area[8:10])[0]
        variant = area[:8] + _tpm2b(pol) + area[10 + plen:]
        r = _appraise_with_ek_encoding(v, tpm, _tpm2b(variant))
        assert r["verdicts"]["hardware_trust"] == "virtual"
        seen.add(r["subject"]["ek_pseudonym"])
    assert len(seen) == 1, f"one certified EK key got {len(seen)} different trusted pseudonyms"


# === TPM-3: a selection naming a hash the parser knows by size but not by name crashes appraise after consumption ===
def test_tpm3_unnamed_bank_in_the_quote_ends_in_a_signed_not_met_not_a_crash(tmp_path):
    """TPMS_PCR_SELECTION.hash = TPM_ALG_SM3_256 (0x0012; in DIGEST_SIZES, not in HASH_ALGS). _admit accepts the quote
    (signature and nonce fine), the session is consumed, then verify_quote's required-PCR check calls PCRSelection.hash,
    which raises TPMParseError - caught neither in verify_quote nor in appraise: HTTP 500, no signed result (INV-21:
    malformed input must end in a refusal or a FAIL/UNKNOWN row, never a crash)."""
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    nonce = derive_nonce(sid, secret)
    pcrs = seal.quoted_pcrs("fc45-generic")
    selection = [s.PCRSelection(s.ALG_SHA256, tuple(QUOTE_PCRS)), s.PCRSelection(s.ALG_SM3_256, ())]
    digest = hashlib.sha256(b"".join(pcrs[p] for p in QUOTE_PCRS)).digest()
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + _tpm2b(tpm.qualified_name)
           + _tpm2b(nonce) + struct.pack(">QIIB", 1, 0, 0, 1) + struct.pack(">Q", 0)
           + s.marshal_pcr_selection_list(selection) + _tpm2b(digest))
    sig = struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(tpm.ak.sign(att, padding.PKCS1v15(), hashes.SHA256()))
    body = ph.body(tpm, sid, nonce)
    body["quote"]["message"], body["quote"]["signature"] = _b64(att), _b64(sig)
    try:
        signed = v.appraise(sid, body)
    except s.TPMParseError as exc:
        pytest.fail(f"appraise crashed after consuming the session: TPMParseError({exc})")
    assert signed["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "not_met"
