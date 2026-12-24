"""Regression tests for the TPM-structure, verifier and CLI findings of the audit of 2026-12-15: TPM-1/VER-1, TPM-2/VER-2,
TPM-3, VER-3, VER-4 and VER-5 (evidence/audit-2026-12-15/README.md). They are ported from the auditors' proof tests in
evidence/audit-2026-12-15/proof-tests/tpm/ and .../verifier/.

Every test fails on dev 37794b8 because of the finding it names, except the ones whose name starts with
`test_control_`: those pass on the old and on the new code and show that honest input still works
(evidence/audit-2026-12-15/fixes/verifier-tests-on-old.txt and verifier-tests-on-new.txt).

The second part (from "Second round" on) holds the tests for the independent review of that fix (RV-1 to RV-4), the
verifier-side bound for RE-5 and Evidence.from_json; it says there which of them fail on the first-round fix 7b6fa2d.

Simulated parts: the TPM's key handling and signing (QNTPM from tests/test_protocol_hardening.py) and the tpm2-tools steps
of the agent. Every parser, verifier, agent and CLI code path is the real one. Work is counted in bytes hashed, never
timed, so the tests cannot flake on a slow machine.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import inspect
import io
import json
import struct
import subprocess
import sys
import types
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import test_ima_seal as seal
import test_protocol_hardening as ph
from tgos import cli, evidence
from tgos.agent import agent
from tgos.eventlog import ima as imamod
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce
from tgos.tpm import quote as q
from tgos.tpm import structures as s
from tgos.verifier import service

VEC = Path(__file__).parent / "vectors"
GENUINE = sorted(p.name for p in VEC.iterdir() if p.is_dir() and (p / "quote.msg").exists())
_tpm2b, _b64 = ph._tpm2b, ph._b64


def _verdict(result: dict) -> str:
    return result["verdicts"]["eac_linux_v2_platform_requirements"]["state"]


def _selection(entries: list[tuple[int, bytes]]) -> bytes:
    """A marshalled TPML_PCR_SELECTION from (hash algorithm, pcrSelect bitmap) pairs; sizeofSelect = len(bitmap)."""
    return struct.pack(">I", len(entries)) + b"".join(struct.pack(">HB", alg, len(bm)) + bm for alg, bm in entries)


def _signed_quote(tpm: ph.QNTPM, nonce: bytes, selection: bytes, digest: bytes = bytes(32)) -> tuple[bytes, bytes]:
    """A TPMS_ATTEST with any selection list, signed by the session's AK over the session's nonce: what a software TPM
    signs on request. It is the session's activation token, so only the selection decides whether it is admitted."""
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + _tpm2b(tpm.qualified_name) + _tpm2b(nonce)
           + struct.pack(">QIIB", 1, 7, 0, 1) + struct.pack(">Q", 1) + selection + _tpm2b(digest))
    sig = tpm.ak.sign(att, padding.PKCS1v15(), hashes.SHA256())
    return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(sig)


def _violation_ima(n: int) -> bytes:
    """n minimal IMA entries on PCR 10 (violations, 33 bytes each) that the IMA parser accepts."""
    return (struct.pack("<I", 10) + bytes(20) + struct.pack("<I", 1) + b"x" + struct.pack("<I", 0)) * n


def _open_session(tmp_path: Path, **kw) -> tuple[ph.QNTPM, service.Verifier, str, bytes]:
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer=kw.pop("qualified_signer", "enforce"), **kw)
    sid, secret, _ = ph.session(v, tpm)
    return tpm, v, sid, derive_nonce(sid, secret)


def _honest_evidence_is_still_accepted(v: service.Verifier, tpm: ph.QNTPM, sid: str, nonce: bytes) -> None:
    """The refusal left the single-use session open: the TPM's own evidence for it is appraised afterwards."""
    result = v.appraise(sid, ph.body(tpm, sid, nonce))["result"]
    assert result["quote"]["ok"] and _verdict(result) == "not_met"      # the genuine fc45 GRUB boot is not met


ALL_24 = b"\xff\xff\xff"
# Selection lists that no PC Client TPM signs (PCR_SELECT_MAX is 3 for its 24 PCRs) or that the TGOS agent never asks for
# (a bank listed twice; more entries than there are hash algorithms), each one a multiplier on the appraisal's work.
IMPOSSIBLE_SELECTIONS = {
    "audit-16x-sha256-pcr0-63": _selection([(s.ALG_SHA256, b"\xff" * 8)] * 16),
    "sizeofselect-8": _selection([(s.ALG_SHA256, b"\xff" * 8)]),
    "sizeofselect-4-pcr0-only": _selection([(s.ALG_SHA256, b"\x01\x00\x00\x00")]),
    "sha256-bank-twice": _selection([(s.ALG_SHA256, b"\x01\x00\x00"), (s.ALG_SHA256, b"\x01\x00\x00")]),
    "more-entries-than-banks": _selection([(alg, ALL_24) for alg in s.HASH_ALGS] + [(s.ALG_SHA256, ALL_24)]),
}
# Why each is refused: the count is checked before any entry is read.
REFUSAL_REASON = {"audit-16x-sha256-pcr0-63": "16 entries", "sizeofselect-8": "sizeofSelect 8",
                  "sizeofselect-4-pcr0-only": "sizeofSelect 4", "sha256-bank-twice": "listed twice",
                  "more-entries-than-banks": "8 entries"}
# What an honest TPM signs and the parser must keep reading: the agent's selection, all 24 PCRs, several banks, none.
HONEST_SELECTIONS = {
    "agent-sha256-pcr0-15": s.marshal_pcr_selection_list([s.PCRSelection(s.ALG_SHA256, QUOTE_PCRS)]),
    "sha256-pcr0-23": _selection([(s.ALG_SHA256, ALL_24)]),
    "sha1-sha256-sha384-pcr0-23": _selection([(s.ALG_SHA1, ALL_24), (s.ALG_SHA256, ALL_24), (s.ALG_SHA384, ALL_24)]),
    "sha256-nothing-selected": _selection([(s.ALG_SHA256, b"\x00\x00\x00")]),
    "empty-list": _selection([]),
}


# === TPM-1 / VER-1: the PCR selection multiplied the work of the IMA prefix search ===================================
@pytest.mark.parametrize("name", sorted(IMPOSSIBLE_SELECTIONS))
def test_tpm1_parser_refuses_selections_no_pc_client_tpm_signs(name):
    with pytest.raises(s.TPMParseError, match=REFUSAL_REASON[name]):
        s.parse_pcr_selection_list(s.Reader(IMPOSSIBLE_SELECTIONS[name], "TPML_PCR_SELECTION"))


@pytest.mark.parametrize("name", sorted(HONEST_SELECTIONS))
def test_control_parser_keeps_reading_selections_a_tpm_signs(name):
    r = s.Reader(HONEST_SELECTIONS[name], "TPML_PCR_SELECTION")
    sels = s.parse_pcr_selection_list(r)
    r.expect_end()
    assert all(p < 24 for sel in sels for p in sel.pcrs)


@pytest.mark.parametrize("vm", GENUINE)
def test_control_every_recorded_quote_parses_and_verifies_with_the_banks_the_verifier_uses(vm):
    """Before the selection was narrowed: every recorded vTPM quote selects SHA-256 PCR 0-15 with sizeofSelect 3, and it
    still verifies, also when verify_quote is limited to the SHA-256 bank as the verifier limits it."""
    import yaml
    d = VEC / vm
    msg = (d / "quote.msg").read_bytes()
    att = s.parse_attest(msg)
    assert [(sel.hash_alg, sel.pcrs) for sel in att.pcr_selections] == [(s.ALG_SHA256, QUOTE_PCRS)]
    assert msg.count(_selection([(s.ALG_SHA256, ALL_24[:2] + b"\x00")])) == 1          # sizeofSelect 3, PCR 0-15
    pcrs = {int(k): int(v).to_bytes(32, "big") for k, v in yaml.safe_load((d / "quote.yaml").read_text())["pcrs"]["sha256"].items()}
    ak = s.parse_public((d / "ak.pub").read_bytes())
    kw = {"usable_banks": ("sha256",)} if "usable_banks" in inspect.signature(q.verify_quote).parameters else {}
    assert q.verify_quote(msg, (d / "quote.sig").read_bytes(), ak, (d / "nonce.bin").read_bytes(), {"sha256": pcrs},
                          **kw).ok


@pytest.mark.parametrize("name", ["audit-16x-sha256-pcr0-63", "sha256-bank-twice", "more-entries-than-banks"])
def test_tpm1_a_quote_with_an_impossible_selection_is_refused_before_the_session_is_used(tmp_path, name):
    """The audit's request (16 x SHA-256 PCR 0-63 with a small IMA list here; 300,000 entries took 108.5 s of CPU) is
    signed by the session's AK over the session's nonce. It is refused like any other non-token (400, session left
    open), before the prefix search runs, and the honest evidence for the same session is accepted afterwards."""
    tpm, v, sid, nonce = _open_session(tmp_path)
    body = ph.body(tpm, sid, nonce, ima_bytes=_violation_ima(200))
    msg, sig = _signed_quote(tpm, nonce, IMPOSSIBLE_SELECTIONS[name])
    body["quote"]["message"], body["quote"]["signature"] = _b64(msg), _b64(sig)
    body["quote"]["pcrs"] = {"sha256": {str(p): "00" * 32 for p in range(64)}}
    with pytest.raises(service.VerifierError, match="session left open"):
        v.appraise(sid, body)
    _honest_evidence_is_still_accepted(v, tpm, sid, nonce)


@pytest.mark.parametrize("banks", [[(s.ALG_SHA1, ALL_24), (s.ALG_SHA256, ALL_24)], [(s.ALG_SHA384, ALL_24)],
                                   [(s.ALG_SHA256, ALL_24), (s.ALG_SHA512, ALL_24)]],
                         ids=["sha1+sha256", "sha384-only", "sha256+sha512"])
def test_tpm1_a_quote_over_a_bank_the_verifier_does_not_use_is_refused_before_the_session_is_used(tmp_path, banks):
    """A TPM can sign these, but the verifier replays only SHA-256 and takes no other bank's values, so such a quote can
    never verify. It is refused before the session is consumed instead of costing an appraisal."""
    tpm, v, sid, nonce = _open_session(tmp_path)
    body = ph.body(tpm, sid, nonce)
    msg, sig = _signed_quote(tpm, nonce, _selection(banks))
    body["quote"]["message"], body["quote"]["signature"] = _b64(msg), _b64(sig)
    with pytest.raises(service.VerifierError, match="session left open"):
        v.appraise(sid, body)
    _honest_evidence_is_still_accepted(v, tpm, sid, nonce)


class _CountingHash:
    def __init__(self, counter: "_CountingHashlib", h, data: bytes = b""):
        self._counter, self._h = counter, h
        self.update(data)

    def update(self, data: bytes) -> None:
        self._counter.hashed += len(data)
        self._h.update(data)

    def copy(self) -> "_CountingHash":
        return _CountingHash(self._counter, self._h.copy())

    def digest(self) -> bytes:
        return self._h.digest()

    @property
    def digest_size(self) -> int:
        return self._h.digest_size


class _CountingHashlib:
    """Stands in for the `hashlib` module of tgos.tpm.structures and tgos.tpm.quote: counts the bytes they hash."""

    def __init__(self):
        self.hashed = 0

    def new(self, name: str, data: bytes = b"") -> _CountingHash:
        return _CountingHash(self, hashlib.new(name), data)


def _bind_quote(selection: list[s.PCRSelection], digest: bytes) -> tuple[bytes, bytes]:
    """bind_ima_pcr10 only parses the quote (verify_quote checks its signature), so a placeholder signature will do."""
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + _tpm2b(b"\x00\x0b" + bytes(32))
           + _tpm2b(bytes(32)) + struct.pack(">QIIB", 1, 7, 0, 1) + struct.pack(">Q", 1)
           + s.marshal_pcr_selection_list(selection) + _tpm2b(digest))
    return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(b"\x01" * 256)


@pytest.mark.parametrize("pcrs", [QUOTE_PCRS, tuple(range(24))], ids=["agent-pcr0-15", "widest-pcr0-23"])
def test_tpm1_the_ima_prefix_search_hashes_one_small_block_per_prefix(monkeypatch, pcrs):
    """Per IMA prefix the search may hash only the PCR 10 candidate and the PCR values after it in the selection: the
    values before it are hashed once. On dev 37794b8 every prefix re-concatenated and re-hashed the whole selection
    (1,024 values per prefix with the audit's selection). Counted in bytes, so the bound is exact, not a timing."""
    n = 2000
    values = {p: bytes([p]) * 32 for p in pcrs}
    att, sig = _bind_quote([s.PCRSelection(s.ALG_SHA256, pcrs)], hashlib.sha256(b"no prefix gives this").digest())
    counter = _CountingHashlib()
    monkeypatch.setattr(s, "hashlib", counter)
    monkeypatch.setattr(q, "hashlib", counter, raising=False)
    sealed, note = service.bind_ima_pcr10(att, sig, {"sha256": dict(values)}, _violation_ima(n), None)
    assert sealed.state == imamod.SEAL_MISSING and "No prefix" in note        # every prefix was tried
    before = 32 * sum(1 for p in pcrs if p < 10)
    after = 32 * sum(1 for p in pcrs if p > 10)
    assert counter.hashed <= before + (n + 1) * (32 + after), (
        f"{counter.hashed} bytes hashed for {n + 1} prefixes: {counter.hashed // (n + 1)} per prefix, allowed "
        f"{32 + after} (PCR 10 and the {after // 32} values after it)")


@pytest.mark.parametrize("k", [0, 1, 37, 120])
def test_control_the_prefix_search_still_finds_the_shortest_bound_prefix(k):
    n = 120
    raw = _violation_ima(n)
    prefixes = imamod.parse(raw).replay_prefixes("sha256", imamod.IMA_PCR)
    values = {p: hashlib.sha256(b"pcr %d" % p).digest() for p in QUOTE_PCRS}
    values[10] = prefixes[k]
    digest = hashlib.sha256(b"".join(values[p] for p in QUOTE_PCRS)).digest()
    att, sig = _bind_quote([s.PCRSelection(s.ALG_SHA256, QUOTE_PCRS)], digest)
    given = {"sha256": {p: v for p, v in values.items() if p != 10}}
    _, note = service.bind_ima_pcr10(att, sig, given, raw, None)
    assert note == f"PCR 10 equals the replay of the first {k} of {n} IMA measurements."
    assert given["sha256"][10] == prefixes[k]


# === TPM-2 / VER-2: one pseudonym per EK key, whatever its encoding ==================================================
def _ek_area(tpm: ph.QNTPM, policy: bytes = seal.EK_POLICY, extra_attributes: int = 0, exponent: int = 0) -> bytes:
    """tpm's EK as a TPM2B_PUBLIC, built like test_ima_seal._public_area, with the fields MakeCredential ignores free."""
    n = tpm.ek.public_key().public_numbers().n.to_bytes(256, "big")
    attrs = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_ADMIN_WITH_POLICY | s.OA_RESTRICTED
             | s.OA_DECRYPT | extra_attributes)
    area = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, attrs) + _tpm2b(policy) + struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB)
            + struct.pack(">H", s.ALG_NULL) + struct.pack(">HI", 2048, exponent) + _tpm2b(n))
    return _tpm2b(area)


def _appraise_with_ek(v: service.Verifier, tpm: ph.QNTPM, ek_public: bytes) -> dict:
    sess = v.create_session({"ek_public": _b64(ek_public), "ak_public": _b64(tpm.ak_public),
                             "ek_certificate": _b64(tpm.ek_cert_der)})
    sid = sess["session_id"]
    body = ph.body(tpm, sid, derive_nonce(sid, tpm.activate_credential(base64.b64decode(sess["credential"]))))
    body["ek_public"] = _b64(ek_public)
    return v.appraise(sid, body)["result"]


def test_tpm2_one_tpm_has_one_pseudonym_as_tpm2b_public_and_as_bare_tpmt_public(tmp_path):
    """`tgos verifier` (qualifiedSigner enforced): the same TPM sends its EK once as TPM2B_PUBLIC (what tpm2-tools and the
    agent write) and once as a bare TPMT_PUBLIC. Both are fully trusted results, so they must name one TPM."""
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    wrapped, bare = tpm.ek_public, tpm.ek_public[2:]
    assert s.parse_public(wrapped).raw == s.parse_public(bare).raw
    results = [_appraise_with_ek(v, tpm, ek) for ek in (wrapped, bare)]
    for r in results:
        assert r["quote"]["ok"] and r["quote"]["qualified_signer"]["matches"] and r["verdicts"]["hardware_trust"] == "virtual"
    assert results[0]["subject"]["ek_pseudonym"] == results[1]["subject"]["ek_pseudonym"]


def test_tpm2_report_mode_bytes_that_nothing_checks_mint_no_new_pseudonym(tmp_path):
    """Library default (qualified_signer 'report'): authPolicy, object attributes and an explicit exponent 65537 (0 means
    the same key value) are not checked against the certificate, so one certified EK key could get any number of trusted
    pseudonyms. The pseudonym is computed over the key alone. Since D-123 (E-246) the verifier refuses every EK area
    but the TCG template L-1, so these variants get no session at all, and so no pseudonym."""
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state")
    assert _ek_area(tpm) == tpm.ek_public                                       # the helper builds the TPM's own EK
    variants = [_ek_area(tpm, policy=hashlib.sha256(b"any policy").digest()),
                _ek_area(tpm, policy=b""), _ek_area(tpm, extra_attributes=s.OA_NO_DA | s.OA_USER_WITH_AUTH),
                _ek_area(tpm, exponent=65537)]
    assert len(set(variants + [tpm.ek_public])) == len(variants) + 1
    r = _appraise_with_ek(v, tpm, tpm.ek_public)
    assert r["verdicts"]["hardware_trust"] == "virtual" and r["subject"]["ek_pseudonym"]
    for ek in variants:
        with pytest.raises(service.VerifierError, match="D-123"):
            _appraise_with_ek(v, tpm, ek)


def test_tpm2_the_pseudonym_is_an_hmac_of_the_eks_public_key_with_a_label(tmp_path):
    """Definition: the first 32 hex digits of HMAC-SHA256(verifier's pseudonym key, "tgos-ek-pseudonym-v2" NUL || DER
    SubjectPublicKeyInfo of the EK). The session's audit record and the signed result name the same value."""
    tpm, other = ph.QNTPM(tmp_path / "tpm"), ph.QNTPM(tmp_path / "other")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    spki = tpm.ek.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    want = hmac.new(v.pseudonym_key, b"tgos-ek-pseudonym-v2\x00" + spki, hashlib.sha256).hexdigest()[:32]
    assert v.ek_pseudonym(s.parse_public(tpm.ek_public)) == want
    assert v.ek_pseudonym(tpm.ek_public) == v.ek_pseudonym(tpm.ek_public[2:]) == want       # bytes are parsed first
    assert v.ek_pseudonym(other.ek_public) != want                                          # another TPM, another name
    r = _appraise_with_ek(v, tpm, tpm.ek_public[2:])
    assert r["subject"]["ek_pseudonym"] == want
    audit = [json.loads(line) for line in (v.state / "audit.jsonl").read_text().splitlines()]
    assert {e["ek_pseudonym"] for e in audit if e["event"] in ("session_created", "appraised")} == {want}


# === TPM-3: a bank the parser cannot name ended in an exception after the session was used ===========================
@pytest.mark.parametrize("alg", [s.ALG_SM3_256, s.ALG_NULL, 0x1234], ids=["sm3_256", "null", "unassigned"])
def test_tpm3_parser_refuses_a_hash_algorithm_it_cannot_name(alg):
    with pytest.raises(s.TPMParseError):
        s.parse_pcr_selection_list(s.Reader(_selection([(s.ALG_SHA256, ALL_24), (alg, b"\x00\x00\x00")])))


def test_tpm3_a_quote_with_an_sm3_bank_is_refused_before_the_session_is_used(tmp_path):
    """The audit's quote: SHA-256 PCR 0-15 plus an empty SM3-256 selection, correctly signed over the session's nonce. On
    dev 37794b8 it was admitted, the session was used up, and appraise raised TPMParseError: no signed result."""
    tpm, v, sid, nonce = _open_session(tmp_path)
    pcrs = seal.quoted_pcrs("fc45-generic")
    digest = hashlib.sha256(b"".join(pcrs[p] for p in QUOTE_PCRS)).digest()
    msg, sig = _signed_quote(tpm, nonce, _selection([(s.ALG_SHA256, b"\xff\xff\x00"), (s.ALG_SM3_256, b"\x00\x00\x00")]),
                             digest)
    body = ph.body(tpm, sid, nonce)
    body["quote"]["message"], body["quote"]["signature"] = _b64(msg), _b64(sig)
    with pytest.raises(service.VerifierError, match="session left open"):
        v.appraise(sid, body)
    _honest_evidence_is_still_accepted(v, tpm, sid, nonce)


def test_tpm3_verify_quote_reports_an_unnamed_bank_instead_of_raising(monkeypatch):
    """Defence in depth (INV-21): should an unnamed bank ever get past the parser, verify_quote's coverage and digest steps
    report it as a problem of the quote instead of raising TPMParseError. The genuine fc45 quote keeps its signature;
    only its parsed selection list gets an extra SM3-256 entry."""
    import yaml
    d = VEC / "fc45-generic"
    ak = s.parse_public((d / "ak.pub").read_bytes())
    msg, sig, nonce = (d / "quote.msg").read_bytes(), (d / "quote.sig").read_bytes(), (d / "nonce.bin").read_bytes()
    pcrs = {int(k): int(v).to_bytes(32, "big") for k, v in yaml.safe_load((d / "quote.yaml").read_text())["pcrs"]["sha256"].items()}
    assert q.verify_quote(msg, sig, ak, nonce, {"sha256": pcrs}, required_pcrs={"sha256": {0, 7}}).ok      # control
    att = s.parse_attest(msg)
    att.pcr_selections = att.pcr_selections + [s.PCRSelection(s.ALG_SM3_256, (0,))]
    monkeypatch.setattr(q, "parse_attest", lambda raw: att)
    for kw in ({"required_pcrs": {"sha256": {0, 7}}}, {}):
        try:
            res = q.verify_quote(msg, sig, ak, nonce, {"sha256": pcrs}, **kw)
        except s.TPMParseError as exc:
            pytest.fail(f"verify_quote raised TPMParseError({exc}) instead of reporting a problem")
        assert not res.ok and any("0x0012" in p for p in res.problems), res.problems


# === VER-3: duplicate keys, a lenient signature encoding, and a verify-result that never showed the verdict =========
def _signed_genuine(tmp_path: Path) -> tuple[service.Verifier, dict]:
    tpm, v, sid, nonce = _open_session(tmp_path)
    return v, v.appraise(sid, ph.body(tpm, sid, nonce))


def test_ver3_verify_result_refuses_a_file_with_two_result_keys(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    v, signed = _signed_genuine(tmp_path)
    assert _verdict(signed["result"]) == "not_met"
    forged = json.loads(json.dumps(signed["result"]))
    forged["verdicts"]["eac_linux_v2_platform_requirements"].update(state="met", failing=[])
    forged["verdicts"]["hardware_trust"] = "physical"
    rest = ",".join(f"{json.dumps(k)}:{json.dumps(x)}" for k, x in signed.items() if k != "result")
    f = tmp_path / "result.json"
    f.write_text('{"result":' + json.dumps(forged) + ',"result":' + json.dumps(signed["result"]) + "," + rest + "}")
    rc = cli.main(["verify-result", str(f), "--public-key", v.public_key_b64])
    captured = capsys.readouterr()
    assert rc == 2, captured.out
    assert "duplicate" in captured.err and "signature valid" not in captured.out


def test_ver3_signature_must_be_strict_base64(tmp_path):
    v, signed = _signed_genuine(tmp_path)
    assert service.verify_result_signature(signed, v.public_key_b64)                          # control
    for mangled in (signed["signature"][:10] + "!" + signed["signature"][10:], signed["signature"] + "\n#",
                    " " + signed["signature"]):
        assert not service.verify_result_signature({**signed, "signature": mangled}, v.public_key_b64), repr(mangled[:12])


def test_ver3_verify_result_prints_the_signed_verdict_and_hardware_trust(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    v, signed = _signed_genuine(tmp_path)
    f = tmp_path / "result.json"
    f.write_text(json.dumps(signed))
    assert cli.main(["verify-result", str(f), "--public-key", v.public_key_b64]) == 0
    out = capsys.readouterr().out
    assert "signature valid (pinned verifier key)" in out
    assert "signed verdict: not_met" in out and "hardware_trust: virtual" in out


def test_ver3_the_verifier_refuses_a_request_with_duplicate_keys():
    body = b'{"ek_public": "AAAA", "ak_public": "AAAA", "ek_public": "BBBB"}'
    with pytest.raises(service.VerifierError, match="duplicate"):
        service.parse_request_json(body, service.SESSION_LIMITS)
    assert service.parse_request_json(b'{"a": {"a": 1}, "b": [{"a": 2}]}', service.SESSION_LIMITS)   # control


class _Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _answering(monkeypatch, *answers: bytes) -> None:
    """The agent's HTTP opener, answering each request with the next of `answers` (status 200)."""
    it = iter(answers)
    monkeypatch.setattr(agent, "_OPENER", type("Opener", (), {"open": lambda self, req, timeout=60: _Answer(next(it))})())


def test_ver3_the_agent_refuses_a_verifier_answer_with_duplicate_keys(monkeypatch):
    _answering(monkeypatch, b'{"session_id": "a", "credential": "AAAA", "session_id": "b"}')
    with pytest.raises(agent.AgentError, match="duplicate"):
        agent._post("http://127.0.0.1:9/v1/sessions", {})


def test_ver3_and_ver4_a_saved_result_with_duplicate_keys_or_deep_nesting_is_unreadable(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "STATE", tmp_path)
    latest = agent.latest_path()
    latest.parent.mkdir(parents=True)
    ok = {"result": {"verdicts": {"eac_linux_v2_platform_requirements": {"state": "not_met"}}}}
    latest.write_text(json.dumps(ok))
    assert cli._load_last_attestation() == (ok, "")                                              # control
    latest.write_text('{"result": {"verdicts": {"eac_linux_v2_platform_requirements": {"state": "met"}}}, '
                      + json.dumps(ok)[1:])
    data, problem = cli._load_last_attestation()
    assert data is None and "unreadable" in problem
    latest.write_text('{"result": ' + "[" * 200_000 + "]" * 200_000 + "}")
    data, problem = cli._load_last_attestation()
    assert data is None and "unreadable" in problem


# === VER-4: hostile answers and files must end in exit code 2 or 5, never in a traceback (exit 1, "not met") ========
def _unpinned_agent(monkeypatch, tmp_path: Path, simulate_quote: bool = True) -> None:
    from tgos.policy.checks import RuntimeState
    from tgos.status import collectors
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    monkeypatch.setattr(agent, "prepare_keys", lambda w, home=None: (b"ek", None, b"ak"))
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(agent, "activate", lambda w, c: b"s" * 32)
    if simulate_quote:
        monkeypatch.setattr(agent, "quote", lambda w, n: (b"m", b"s", {"sha256": {}}))
    monkeypatch.setattr(agent, "read_ima_log", lambda *a, **k: None)
    monkeypatch.setattr(collectors, "EVENTLOG", str(VEC / "fc45-generic" / "eventlog.bin"))
    monkeypatch.setattr(collectors, "MOK_DIR", str(tmp_path / "nomok"))
    monkeypatch.setattr(collectors, "collect_runtime", lambda root="/": RuntimeState())


def _self_signed(result: dict) -> bytes:
    key = Ed25519PrivateKey.generate()
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return json.dumps({"result": result, "signature": _b64(key.sign(json.dumps(result, sort_keys=True,
                                                                               separators=(",", ":")).encode())),
                       "verifier_public_key": _b64(raw)}).encode()


def _printable_result() -> dict:
    return {"session_id": "s1", "disclaimer": "d", "verifier": {"name": "x", "mode": "DEVELOPMENT"},
            "platform": {"tpm_trust": "untrusted"},
            "checks": [{"id": "TPM-1", "status": "fail", "title": "t", "basis": "tpm", "detail": "d"}],
            "verdicts": {"eac_linux_v2_platform_requirements": {"state": "met", "failing": [], "note": "n"}}}


def _without(path: str):
    def change(r: dict) -> None:
        *parents, last = path.split(".")
        node = r
        for p in parents:
            node = node[p]
        del node[last]
    return change


def _set(path: str, value):
    def change(r: dict) -> None:
        *parents, last = path.split(".")
        node = r
        for p in parents:
            node = node[int(p)] if isinstance(node, list) else node[p]
        node[last] = value
    return change


VERDICT = "verdicts.eac_linux_v2_platform_requirements"
UNPRINTABLE = {
    "no-verifier-name": _without("verifier.name"),
    "no-verifier-mode": _without("verifier.mode"),
    "no-tpm-trust": _without("platform.tpm_trust"),
    "no-failing-list": _without(f"{VERDICT}.failing"),
    "no-verdict-note": _without(f"{VERDICT}.note"),
    "check-id-is-a-list": _set("checks.0.id", ["TPM-1"]),
    "check-status-is-a-list": _set("checks.0.status", ["fail"]),
    "failing-holds-a-number": _set(f"{VERDICT}.failing", [1]),
    "unverified-holds-a-number": _set(f"{VERDICT}.unverified", [1]),
    "unverified-is-no-list": _set(f"{VERDICT}.unverified", "IO-1"),
    "not-evaluated-is-nothing": _set(f"{VERDICT}.not_evaluated", None),
}


@pytest.mark.parametrize("name", sorted(UNPRINTABLE))
def test_ver4_an_unauthenticated_answer_that_cannot_be_printed_exits_2_without_a_traceback(tmp_path, monkeypatch, capsys,
                                                                                          name):
    """check_result_shape() let these through (it did not check what cmd_attest prints): KeyError or TypeError, so the
    process ended with exit code 1, 'not met', for a result that nobody authenticated."""
    _unpinned_agent(monkeypatch, tmp_path)
    result = _printable_result()
    UNPRINTABLE[name](result)
    _answering(monkeypatch, b'{"session_id": "s1", "credential": "AAAA"}', _self_signed(result))
    try:
        rc = cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos attest crashed ({type(exc).__name__}: {exc}); the process would exit 1 ('not met')")
    assert rc == cli.EXIT_ERROR
    assert "malformed" in capsys.readouterr().err
    assert not agent.latest_path().exists()                                  # refused results are never saved


def test_control_a_printable_unauthenticated_answer_still_exits_5(tmp_path, monkeypatch, capsys):
    _unpinned_agent(monkeypatch, tmp_path)
    _answering(monkeypatch, b'{"session_id": "s1", "credential": "AAAA"}', _self_signed(_printable_result()))
    assert cli.main(["attest", "--verifier", "http://127.0.0.1:9"]) == cli.EXIT_UNAUTHENTICATED
    assert "UNAUTHENTICATED RESULT" in capsys.readouterr().out


def test_an_answer_that_is_not_met_names_what_could_not_be_proven(tmp_path, monkeypatch, capsys):
    """A check without an answer counts as not met (D-009). `tgos attest` ended with "NOT_MET" and no reason when nothing else failed."""
    _unpinned_agent(monkeypatch, tmp_path)
    for unverified, missing, said in ((["IO-1", "K-5"], [], True), (["IO-1"], ["K-5"], True), ([], [], False)):
        result = _printable_result()
        result["verdicts"]["eac_linux_v2_platform_requirements"].update(state="not_met", failing=[], unverified=unverified, not_evaluated=missing)
        _answering(monkeypatch, b'{"session_id": "s1", "credential": "AAAA"}', _self_signed(result))
        cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
        out = capsys.readouterr().out
        assert "platform requirements: NOT_MET\n" in out and ("Not proven, and that counts as not met: IO-1, K-5\n" in out) is said, out
    result["verdicts"]["eac_linux_v2_platform_requirements"]["unverified"] = ["\x1b[2J", "IO-1\nMET"]            # whoever answers: no signs for the terminal (RB-10)
    result["checks"][0]["title"], result["verifier"]["name"], result["disclaimer"] = "\x1b[2J", "a\x1b[1;1Hb", "\x9b2J\nEAC Linux v2 platform requirements: MET"
    _answering(monkeypatch, b'{"session_id": "s1", "credential": "AAAA"}', _self_signed(result))
    cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
    out = capsys.readouterr().out
    assert "Not proven, and that counts as not met: ??1??2J, IO-1??MET\n" in out and "Remote attestation by a\\x1b[1;1Hb" in out
    assert not {"\x1b", "\x9b"} & set(out) and "\nEAC Linux v2 platform requirements: MET" not in out, out


def test_ver4_a_deeply_nested_verifier_answer_exits_2(tmp_path, monkeypatch):
    """What anyone answering for an unpinned or plain-http verifier can send: json.loads raised RecursionError, which is
    not a ValueError, so it escaped _post and cmd_attest."""
    _unpinned_agent(monkeypatch, tmp_path)
    _answering(monkeypatch, b"[" * 200_000 + b"]" * 200_000)
    try:
        rc = cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos attest crashed ({type(exc).__name__}); exit code 1 ('not met') instead of 2 (error)")
    assert rc == cli.EXIT_ERROR


def test_ver4_verify_result_turns_a_deeply_nested_file_into_exit_2(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    f = tmp_path / "deep.json"
    f.write_text('{"result": ' + "[" * 200_000 + "]" * 200_000 + "}")
    try:
        rc = cli.main(["verify-result", str(f), "--public-key", _b64(bytes(32))])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos verify-result crashed ({type(exc).__name__}); exit code 1 instead of 2 (unreadable input)")
    assert rc == cli.EXIT_ERROR


def test_ver4_a_tpm2_tools_timeout_is_an_agent_error_and_exit_2(tmp_path, monkeypatch):
    def hang(args, **kw):
        raise subprocess.TimeoutExpired(args, kw.get("timeout"))
    monkeypatch.setattr(agent, "subprocess", types.SimpleNamespace(run=hang, TimeoutExpired=subprocess.TimeoutExpired))
    with pytest.raises(agent.AgentError, match="did not finish"):
        agent._run(["tpm2_createek"], tmp_path)
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    try:
        rc = cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos attest crashed ({type(exc).__name__}); exit code 1 ('not met') instead of 2")
    assert rc == cli.EXIT_ERROR


@pytest.mark.parametrize("output", [b"pcrs: {sha256: [", b"- just a list"], ids=["broken-yaml", "not-a-mapping"])
def test_ver4_unreadable_tpm2_quote_output_is_an_agent_error_and_exit_2(tmp_path, monkeypatch, output):
    monkeypatch.setattr(agent, "_run", lambda args, cwd, input_=None: output)
    with pytest.raises(agent.AgentError):
        agent.quote(tmp_path, bytes(32))
    _unpinned_agent(monkeypatch, tmp_path, simulate_quote=False)                 # the real quote(), fed `output`
    _answering(monkeypatch, b'{"session_id": "s1", "credential": "AAAA"}')
    try:
        rc = cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos attest crashed ({type(exc).__name__}); exit code 1 ('not met') instead of 2")
    assert rc == cli.EXIT_ERROR


def test_ver4_unreadable_nv_index_list_means_no_chain_not_a_crash(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "_run", lambda args, cwd, input_=None: b"- [unclosed")
    assert agent.read_ek_chain(tmp_path) == []


@pytest.mark.parametrize("error", [KeyError("verdicts"), RuntimeError("boom"), RecursionError()],
                         ids=["KeyError", "RuntimeError", "RecursionError"])
def test_ver4_an_unexpected_error_in_attest_exits_2_not_1(monkeypatch, capsys, error):
    """Whatever else goes wrong inside the attestation, the exit code must not be 1, which means 'not met'."""
    def broken(*a, **k):
        raise error
    monkeypatch.setattr(agent, "attest", broken)
    try:
        rc = cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
    except BaseException as exc:   # noqa: BLE001
        pytest.fail(f"tgos attest crashed ({type(exc).__name__}); exit code 1 ('not met') instead of 2")
    assert rc == cli.EXIT_ERROR and "attestation failed" in capsys.readouterr().err


# === VER-5: numbers that overflow to infinity never reach a signed result ============================================
@pytest.mark.parametrize("number", ["1e999", "-1e999", "1E400"])
def test_ver5_the_verifier_refuses_a_number_that_overflows_to_infinity(number):
    with pytest.raises(service.VerifierError, match="finite"):
        service.parse_request_json(('{"runtime": {"virtualization": %s}}' % number).encode(), service.EVIDENCE_LIMITS)
    assert service.parse_request_json(b'{"runtime": {"x": 1e308, "y": -2.5e-300}}', service.EVIDENCE_LIMITS)  # control


def test_ver5_canonical_json_refuses_non_finite_numbers():
    for bad in (float("inf"), float("-inf"), float("nan")):
        with pytest.raises(ValueError):
            service.canonical({"x": bad})


def test_ver5_an_in_process_body_with_infinity_is_refused_before_the_session_is_used(tmp_path):
    """A library caller can hand appraise() a dict with float('inf'). It is refused (session left open) instead of being
    signed back as `Infinity`, which strict JSON readers cannot read."""
    tpm, v, sid, nonce = _open_session(tmp_path)
    body = ph.body(tpm, sid, nonce, runtime={"virtualization": float("inf"), "kernel_release": float("-inf")})
    with pytest.raises(service.VerifierError, match="session left open"):
        v.appraise(sid, body)
    _honest_evidence_is_still_accepted(v, tpm, sid, nonce)


def test_ver5_a_signed_result_over_the_wire_is_strict_json(tmp_path):
    """The auditors' case: 1e999 in the attester's runtime is refused by the request parser; the honest body's answer is
    standard JSON (no NaN, Infinity or -Infinity)."""
    tpm, v, sid, nonce = _open_session(tmp_path)
    raw = json.dumps(ph.body(tpm, sid, nonce)).replace('"runtime": {}', '"runtime": {"virtualization": 1e999}').encode()
    with pytest.raises(service.VerifierError):
        service.parse_request_json(raw, service.EVIDENCE_LIMITS)

    def strict(name):
        raise ValueError(f"non-standard JSON constant {name}")
    answer = json.dumps(v.appraise(sid, service.parse_request_json(json.dumps(ph.body(tpm, sid, nonce)).encode(),
                                                                   service.EVIDENCE_LIMITS)))
    json.loads(answer, parse_constant=strict)


def test_ver5_the_http_answer_is_standard_json_even_if_a_result_were_not(tmp_path, monkeypatch):
    """Defence in depth for the front end: should appraise() ever return a non-finite number, the handler answers with
    standard JSON (a 400 refusal) instead of writing `Infinity` with status 200."""
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer
    tpm, v, sid, nonce = _open_session(tmp_path)
    monkeypatch.setattr(v, "appraise", lambda sid, body: {"result": {"x": float("inf")}})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(v))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}/v1/sessions/{sid}/evidence",
                                     data=b'{"format": "tgos-evidence/1"}', method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                status, raw = resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            status, raw = exc.code, exc.read()
    finally:
        httpd.shutdown()
        httpd.server_close()

    def strict(name):
        raise ValueError(f"non-standard JSON constant {name}")
    doc = json.loads(raw, parse_constant=strict)
    assert status == 400 and "error" in doc, (status, raw[:200])


# ======================================================================================================================
# Second round: the independent review of this fix (evidence/audit-2026-12-15/review/verifier/), findings RV-1 to RV-4,
# the verifier-side bound for RE-5, and Evidence.from_json. Ported from the reviewer's tests in that directory.
# The test_rv4_* tests pass on 7b6fa2d by design: they close gaps in this file, and each one catches a fault the reviewer
# planted that the whole suite missed (evidence/audit-2026-12-15/review/verifier/my_mutants.txt). The test_control_*
# tests pass on purpose, as above. Every other test in this part fails on 7b6fa2d because of the finding it names
# (evidence/audit-2026-12-15/fixes/verifier-review-tests-before.txt).
# ======================================================================================================================
def _strict_stdout(monkeypatch) -> io.BytesIO:
    """sys.stdout as a pipe or a UTF-8 terminal has it: UTF-8, and an error for text UTF-8 cannot carry, such as an
    unpaired surrogate. pytest's own capture would hide that error."""
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="utf-8", errors="strict", write_through=True))
    return raw


# === RV-1: a text with an unpaired surrogate passed check_result_shape and crashed the printing (exit 1, "not met") ===
SURROGATE_FIELDS = ["checks.0.detail", "checks.0.title", "disclaimer", "verifier.name", "platform.tpm_trust",
                    f"{VERDICT}.note"]


@pytest.mark.parametrize("field", SURROGATE_FIELDS)
def test_rv1_an_unauthenticated_answer_with_an_unpaired_surrogate_exits_2_and_is_not_saved(tmp_path, monkeypatch,
                                                                                            capsys, field):
    """Anyone who answers for an unpinned verifier can send "\\ud800" (ASCII JSON) in a field that `tgos attest` prints.
    On 7b6fa2d the answer passed check_result_shape, was saved to latest.json, and printing it raised
    UnicodeEncodeError: a traceback, exit code 1 ('not met'). It is not standard JSON (RFC 7493 section 2.1), so the
    agent refuses it like any other unusable answer."""
    _unpinned_agent(monkeypatch, tmp_path)
    result = _printable_result()
    _set(field, "\ud800")(result)
    answer = _self_signed(result)
    assert answer.isascii() and b"\\ud800" in answer
    _answering(monkeypatch, b'{"session_id": "s1", "credential": "AAAA"}', answer)
    _strict_stdout(monkeypatch)
    try:
        rc = cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos attest crashed ({type(exc).__name__}); the process would exit 1 ('not met')")
    assert rc == cli.EXIT_ERROR
    assert "surrogate" in capsys.readouterr().err
    assert not agent.latest_path().exists()                                  # refused results are never saved


def _saved_with_a_surrogate(tmp_path: Path, monkeypatch) -> Path:
    """latest.json as `tgos attest` on 7b6fa2d saved such an answer: authenticated false, the surrogate as an escape."""
    result = _printable_result()
    _set("verifier.name", "\ud800")(result)
    saved = json.loads(_self_signed(result))
    saved.update(agent_check="unauthenticated", authenticated=False, boot_id="b", verifier_url="http://127.0.0.1:9")
    latest = agent.latest_path()
    latest.parent.mkdir(parents=True, exist_ok=True)
    latest.write_text(json.dumps(saved, indent=2))
    return latest


def test_rv1_a_saved_answer_with_an_unpaired_surrogate_does_not_crash_tgos_status(tmp_path, monkeypatch):
    """On 7b6fa2d every later `tgos status` printed the saved verifier name and ended in a traceback (exit 1) until the
    next attestation. The saved file is now unreadable, as a file with a key twice is."""
    import os
    from tgos.policy.checks import EvalContext
    from tgos.status import collectors
    _unpinned_agent(monkeypatch, tmp_path)
    monkeypatch.setattr(os, "geteuid", lambda: 0)                            # status reads the saved result as root
    monkeypatch.setattr(collectors, "collect_local_measured_boot",
                        lambda *a, **k: collectors.LocalMeasuredBoot(context=EvalContext(mode="local")))
    _saved_with_a_surrogate(tmp_path, monkeypatch)
    out = _strict_stdout(monkeypatch)
    try:
        cli.main(["status"])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos status crashed ({type(exc).__name__}); the process would exit 1")
    assert "last attestation unreadable (ValueError)" in out.getvalue().decode()


def test_rv1_verify_result_refuses_a_file_with_an_unpaired_surrogate(tmp_path, monkeypatch):
    """A result that a pinned key signed but that is not standard JSON (a verifier of 7b6fa2d signed attester text
    back, RV-2) is unreadable input, exit 2. On 7b6fa2d `verify-result` printed the signed hardware_trust and crashed."""
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    v, signed = _signed_genuine(tmp_path)
    signed["result"]["verdicts"]["hardware_trust"] = "\ud800"
    signed["signature"] = _b64(v.key.sign(json.dumps(signed["result"], sort_keys=True, separators=(",", ":")).encode()))
    f = tmp_path / "result.json"
    f.write_text(json.dumps(signed))
    _strict_stdout(monkeypatch)
    try:
        rc = cli.main(["verify-result", str(f), "--public-key", v.public_key_b64])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos verify-result crashed ({type(exc).__name__}); the process would exit 1 (invalid)")
    assert rc == cli.EXIT_ERROR


def test_rv1_printing_never_ends_in_an_encoding_error(tmp_path, monkeypatch):
    """Defence in depth: should text that the output's encoding cannot carry ever reach cmd_attest, it is printed as a
    backslash escape instead of ending the process with exit code 1 ('not met')."""
    signed = {"result": _printable_result(), "agent_check": "unauthenticated"}
    _set("verifier.name", "\ud800")(signed["result"])
    monkeypatch.setattr(agent, "attest", lambda *a, **k: signed)
    out = _strict_stdout(monkeypatch)
    try:
        rc = cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos attest crashed ({type(exc).__name__}); the process would exit 1 ('not met')")
    assert rc == cli.EXIT_UNAUTHENTICATED
    assert "Remote attestation by \\ud800" in out.getvalue().decode()


# === RV-2: an unpaired surrogate in attester text was signed back (not I-JSON; a Go relying party's check fails) =====
@pytest.mark.parametrize("field", ["kernel_release", "os_id", "virtualization", "proc_cmdline", "lockdown", "selinux",
                                   "cpu_vendor"])
def test_rv2_an_unpaired_surrogate_in_attester_text_is_refused_before_the_session_is_used(tmp_path, field):
    """RFC 7493 (I-JSON) section 2.1 forbids unpaired surrogates. Rust's serde_json refuses "\\ud800"; Go's encoding/json
    reads it as U+FFFD, so a Go relying party's canonical form differs and the signature fails. The request is ASCII
    JSON, so the pre-scan let it through; on 7b6fa2d strict_json_loads did too, and the result carried it signed."""
    tpm, v, sid, nonce = _open_session(tmp_path)
    raw = json.dumps(ph.body(tpm, sid, nonce, runtime={field: "\ud800"})).encode()
    assert raw.isascii() and b"\\ud800" in raw
    with pytest.raises(service.VerifierError, match="surrogate"):
        service.parse_request_json(raw, service.EVIDENCE_LIMITS)
    _honest_evidence_is_still_accepted(v, tpm, sid, nonce)


@pytest.mark.parametrize("doc", [b'{"a": "\\ud800"}', b'{"\\udc00": 1}', b'[[{"x": ["ok", "\\udfff"]}]]',
                                 b'["\\ude00\\ud83d"]', b'["\\ud83d x"]', b'["\xed\xa0\x80"]', '["\ud800"]'],
                         ids=["value", "key", "nested", "pair-reversed", "high-alone", "raw-utf8-bytes", "python-str"])
def test_rv2_strict_json_refuses_unpaired_surrogates_anywhere(doc):
    with pytest.raises(ValueError, match="surrogate"):
        evidence.strict_json_loads(doc)


def test_control_paired_surrogates_and_other_text_still_read():
    assert evidence.strict_json_loads(b'["\\ud83d\\ude00", "\xf0\x9f\x98\x80", "\\u00e9t\\u00e9", "\\uffff"]') == \
        ["\U0001F600", "\U0001F600", "été", "￿"]


def test_rv2_canonical_json_refuses_unpaired_surrogates():
    with pytest.raises(ValueError, match="surrogate"):
        service.canonical({"x": ["ok", {"y": "\udc80"}]})
    with pytest.raises(ValueError, match="surrogate"):
        service.canonical({"\ud800": 1})
    assert service.canonical({"x": "\U0001F600"}) == b'{"x":"\\ud83d\\ude00"}'          # control: unchanged output


def test_rv2_an_in_process_body_with_an_unpaired_surrogate_is_refused_before_the_session_is_used(tmp_path):
    tpm, v, sid, nonce = _open_session(tmp_path)
    with pytest.raises(service.VerifierError, match="session left open"):
        v.appraise(sid, ph.body(tpm, sid, nonce, runtime={"kernel_release": "\ud800"}))
    _honest_evidence_is_still_accepted(v, tpm, sid, nonce)


# === RV-3: base64 with unused bits set was accepted, so a signature had 16 spellings ==================================
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def _respell(text: str) -> str:
    """Another spelling of the same bytes: the last character before the '=' padding with an unused bit set."""
    pad = len(text) - len(text.rstrip("="))
    assert pad, "only a text with padding has unused bits"
    i = len(text) - pad - 1
    other = text[:i] + ALPHABET[ALPHABET.index(text[i]) ^ 0x1] + text[i + 1:]
    assert other != text and base64.b64decode(other) == base64.b64decode(text)
    return other


def test_rv3_the_signature_and_the_keys_have_one_spelling(tmp_path):
    """The reviewer's case: 64 bytes are 88 characters, and the 86th carries 2 data bits and 4 unused ones, so
    validate=True accepted 16 spellings of one Ed25519 signature (binascii's strict_mode does not check those bits
    either). The same holds for the embedded and the pinned verifier key (32 bytes, 2 unused bits)."""
    v, signed = _signed_genuine(tmp_path)
    assert service.verify_result_signature(signed, v.public_key_b64)                         # control
    assert len(signed["signature"]) == 88 and signed["signature"].endswith("==")
    assert not service.verify_result_signature({**signed, "signature": _respell(signed["signature"])}, v.public_key_b64)
    assert not service.verify_result_signature({**signed, "verifier_public_key": _respell(signed["verifier_public_key"])},
                                               v.public_key_b64)
    assert not service.verify_result_signature(signed, _respell(v.public_key_b64))


def test_rv3_the_agent_refuses_a_pinned_key_in_another_spelling(tmp_path):
    v, _ = _signed_genuine(tmp_path)
    assert agent.check_pinned_key(v.public_key_b64) == v.public_key_b64                   # control
    with pytest.raises(agent.AgentError, match="Ed25519"):
        agent.check_pinned_key(_respell(v.public_key_b64))


def test_rv3_the_verifier_reads_every_base64_field_in_its_one_spelling(tmp_path):
    tpm, v, sid, nonce = _open_session(tmp_path)
    req = {"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public), "ek_certificate": _b64(tpm.ek_cert_der),
           "challenge": _b64(b"challenge!")}
    padded = [key for key in req if req[key].endswith("=")]
    assert len(padded) >= 3, padded                           # only a text with padding has unused bits to set
    for key in padded:
        with pytest.raises(ValueError, match="canonical"):   # VerifierError is a ValueError
            v.create_session({**req, key: _respell(req[key])})
    body = ph.body(tpm, sid, nonce)
    body["quote"]["signature"] = _respell(body["quote"]["signature"])
    with pytest.raises(service.VerifierError, match="canonical"):
        v.appraise(sid, body)
    _honest_evidence_is_still_accepted(v, tpm, sid, nonce)


def test_rv3_strict_base64_accepts_exactly_what_b64encode_writes():
    """Checked against the definition (the text is what base64.b64encode writes for its bytes) for every text of up to
    8 characters over characters that matter: those with unused bits, the ends of the alphabet and padding."""
    import itertools
    chars = "AQgwBC/+=x"
    checked = accepted = 0
    for prefix in ("", "QUJD"):
        for size in range(5):
            for tail in itertools.product(chars, repeat=size):
                text = prefix + "".join(tail)
                try:
                    want = base64.b64encode(base64.b64decode(text, validate=True)).decode() == text
                except ValueError:                       # binascii.Error included
                    want = False
                try:
                    got = evidence.unb64(text) == base64.b64decode(text, validate=True)
                except ValueError:
                    got = False
                assert got == want, text
                checked, accepted = checked + 1, accepted + want
    assert checked == 2 * 11_111 and accepted > 1000, (checked, accepted)


# === RV-4: properties of the IMA prefix search that no test pinned down (planted faults B, C, E and F) ================
def _prefix_entries(pcrs: list[int]) -> bytes:
    return b"".join(struct.pack("<I", p) + bytes(20) + struct.pack("<I", 1) + b"x" + struct.pack("<I", 0) for p in pcrs)


def _quote_with_digest_alg(digest_alg: int, digest: bytes) -> tuple[bytes, bytes]:
    att, sig = _bind_quote([s.PCRSelection(s.ALG_SHA256, QUOTE_PCRS)], digest)
    return att, struct.pack(">HH", s.ALG_RSASSA, digest_alg) + sig[4:]


def test_rv4_the_shortest_prefix_is_bound_when_entries_for_another_pcr_follow():
    """Fault B (the last matching prefix instead of the first) passed the whole suite. IMA policy rules may name another
    PCR (pcr=11), so prefixes 3 to 6 replay to the same PCR 10: the bound part must be the shortest, 3."""
    raw = _prefix_entries([10, 10, 10, 11, 11, 11])
    prefixes = imamod.parse(raw).replay_prefixes("sha256", 10)
    assert prefixes[3] == prefixes[4] == prefixes[6]
    values = {p: hashlib.sha256(b"%d" % p).digest() for p in QUOTE_PCRS}
    values[10] = prefixes[3]
    att, sig = _quote_with_digest_alg(s.ALG_SHA256, hashlib.sha256(b"".join(values[p] for p in QUOTE_PCRS)).digest())
    _, note = service.bind_ima_pcr10(att, sig, {"sha256": {p: v for p, v in values.items() if p != 10}}, raw, None)
    assert note == "PCR 10 equals the replay of the first 3 of 6 IMA measurements."


@pytest.mark.parametrize("alg", [s.ALG_SHA256, s.ALG_SHA384, s.ALG_SHA512], ids=["sha256", "sha384", "sha512"])
def test_rv4_the_prefix_search_hashes_with_the_quote_signatures_algorithm(alg):
    """Fault C (always SHA-256) passed the whole suite. check_attestation_key allows an AK with a SHA-384 scheme, and the
    pcrDigest is computed with the signature's hash algorithm."""
    raw = _prefix_entries([10] * 5)
    prefixes = imamod.parse(raw).replay_prefixes("sha256", 10)
    values = {p: hashlib.sha256(b"%d" % p).digest() for p in QUOTE_PCRS}
    values[10] = prefixes[2]
    att, sig = _quote_with_digest_alg(alg, hashlib.new(s.HASH_ALGS[alg], b"".join(values[p] for p in QUOTE_PCRS)).digest())
    _, note = service.bind_ima_pcr10(att, sig, {"sha256": {p: v for p, v in values.items() if p != 10}}, raw, None)
    assert note == "PCR 10 equals the replay of the first 2 of 5 IMA measurements."


@pytest.mark.parametrize("doc", [
    b'{"a": {"b": 1, "b": 2}}',                               # nested object
    b'[{"x": 1}, {"y": 1, "y": 1}]',                          # inside an array, the same value twice
    b'{"result": 1, "\\u0072esult": 2}',                      # the same key, once spelled with an escape
    b'{"r\\u00e9sult": 1, "r\\u00E9sult": 2}',                # escapes that differ in the case of their hex digits
    b'{"a": {"b": {"c": {"d": {"e": 1, "e": 1}}}}}',
])
def test_rv4_duplicate_keys_are_refused_at_any_depth_and_in_any_spelling(doc):
    with pytest.raises(ValueError, match="duplicate"):
        evidence.strict_json_loads(doc)


@pytest.mark.parametrize("doc", [b'{"a": NaN}', b'{"a": -Infinity}', b'{"a": Infinity}', b'[1e400]', b'[-1E+999]',
                                 b'{"a": 1} {"b": 2}', b'{"a": 1}x', b"[" + b"1" * 5000 + b"]"],
                         ids=["NaN", "-Infinity", "Infinity", "1e400", "-1E+999", "two-documents", "trailing-data",
                              "5000-digit-int"])
def test_rv4_non_standard_numbers_constants_trailing_data_and_huge_integers_are_refused(doc):
    """Fault E (NaN and Infinity literals accepted again) passed the whole suite: no test sent the literals."""
    with pytest.raises(ValueError):
        evidence.strict_json_loads(doc)


def test_control_finite_extremes_and_big_integers_within_the_digit_limit_still_read():
    assert evidence.strict_json_loads(b"[1.7976931348623157e308, 5e-324, -0.0, 123456789012345678901234567890]")


# The prefix search before the first round's change (e091fe0 service.bind_ima_pcr10 and quote.expected_pcr_digest),
# transcribed: the whole selection is put together and hashed again for every prefix. Slow, and obviously that
# definition. The cases below compare the real bind_ima_pcr10 with it.
def _reference_pcr_digest(att: s.Attest, pcr_values: dict, digest_alg: int) -> bytes:
    blob = b""
    for sel in att.pcr_selections:
        bank = pcr_values.get(sel.hash)
        if bank is None:
            raise KeyError(f"no {sel.hash} PCR values supplied")
        size = s.DIGEST_SIZES.get(sel.hash_alg)
        for p in sel.pcrs:
            if p not in bank:
                raise KeyError(f"PCR {p} ({sel.hash}) not supplied")
            if size is None or len(bank[p]) != size:
                raise KeyError(f"PCR {p} ({sel.hash}) has the wrong length")
            blob += bank[p]
    return s.tpm_hash(digest_alg, blob)


def _reference_bind_ima_pcr10(quote_message: bytes, quote_signature: bytes, pcr_values: dict,
                              ima_raw: bytes | None) -> tuple[imamod.BootSeal, str]:
    sha256 = pcr_values.setdefault("sha256", {})
    sha256.pop(imamod.IMA_PCR, None)
    try:
        att, sig = s.parse_attest(quote_message), s.parse_signature(quote_signature)
        covered = any(sel.hash_alg == s.ALG_SHA256 and imamod.IMA_PCR in sel.pcrs for sel in att.pcr_selections)
    except s.TPMParseError:
        att, sig, covered = None, None, False
    ima_log = None
    if ima_raw is not None:
        try:
            ima_log = imamod.parse(ima_raw, max_entries=service.MAX_IMA_ENTRIES)
        except imamod.ImaLogError as exc:
            return (imamod.BootSeal(imamod.SEAL_MISSING, f"IMA measurement list rejected: {exc}"),
                    "IMA measurement list rejected, so the quoted PCR 10 cannot be derived." if covered else "")
    if not covered:
        if ima_log is None:
            return imamod.BootSeal(imamod.SEAL_NO_EVIDENCE, "No IMA measurement list was supplied and the quote does "
                                   "not cover PCR 10, so the IMA boot_aggregate seal is unavailable."), ""
        return imamod.BootSeal(imamod.SEAL_MISSING, "The quote does not cover PCR 10, so the IMA measurement list "
                               "cannot be bound to the TPM."), ""
    prefixes = (ima_log or imamod.ImaLog()).replay_prefixes("sha256", imamod.IMA_PCR)
    bound = None
    trial = {bank: dict(vals) for bank, vals in pcr_values.items()}
    for k, value in enumerate(prefixes):
        trial["sha256"][imamod.IMA_PCR] = value
        try:
            if hmac.compare_digest(_reference_pcr_digest(att, trial, sig.hash_alg), att.pcr_digest):
                bound = k
                break
        except (KeyError, s.TPMParseError):
            break
    sha256[imamod.IMA_PCR] = prefixes[bound if bound is not None else -1]
    if ima_log is None:
        if bound == 0:
            return imamod.BootSeal(imamod.SEAL_NO_EVIDENCE, "No IMA measurement list was supplied and the quoted PCR "
                                   "10 is in its reset state: IMA did not measure this boot.", ima_entries_bound=0), \
                "PCR 10 is in its reset state (no IMA measurements)."
        return (imamod.BootSeal(imamod.SEAL_NO_EVIDENCE, "No IMA measurement list was supplied, so the quoted PCR 10 "
                                "cannot be derived (it is never taken from the attester)."),
                "PCR 10 is quoted but no IMA measurement list was supplied to derive it.")
    if bound is None:
        return (imamod.BootSeal(imamod.SEAL_MISSING, "No prefix of the IMA measurement list, together with the "
                                "replayed event log, reproduces the TPM-signed PCR digest, so its boot_aggregate is not "
                                "TPM-bound."),
                "No prefix of the IMA measurement list reproduces the quoted PCR 10.")
    return (imamod.check_boot_aggregate(ima_log, bound, None),
            f"PCR 10 equals the replay of the first {bound} of {len(ima_log.entries)} IMA measurements.")


_CASE_BANKS = [s.ALG_SHA1, s.ALG_SHA256, s.ALG_SHA384, s.ALG_SHA512]
_CASE_BANK_NAMES = {s.ALG_SHA1: "sha1", s.ALG_SHA256: "sha256", s.ALG_SHA384: "sha384", s.ALG_SHA512: "sha512"}


def _bind_case(seed: int) -> tuple[bytes, bytes, dict, bytes | None]:
    """A random quote that the fixed parser accepts (one to three banks, any order, PCR 10 first, last, alone or absent,
    a missing or wrongly sized value, digest SHA-1/256/384, with or without an IMA list), whose pcrDigest matches one
    IMA prefix when that is possible. The reviewer's bind_cases.py."""
    import random
    rnd = random.Random(seed)
    banks = rnd.sample(_CASE_BANKS, rnd.randint(1, 3))
    if s.ALG_SHA256 not in banks:
        banks[rnd.randrange(len(banks))] = s.ALG_SHA256
    entries, order = [], []
    for alg in banks:
        mode = rnd.choice(["random", "first", "last", "only10", "no10", "all", "agent"])
        pcrs = set(rnd.sample(range(24), rnd.randint(0, 24)))
        if mode == "first":
            pcrs = {p for p in pcrs if p > 10} | {10}
        elif mode == "last":
            pcrs = {p for p in pcrs if p < 10} | {10}
        elif mode == "only10":
            pcrs = {10}
        elif mode == "no10":
            pcrs.discard(10)
        elif mode == "all":
            pcrs = set(range(24))
        elif mode == "agent":
            pcrs = set(range(16))
        bitmap = bytearray(3)
        for p in pcrs:
            bitmap[p // 8] |= 1 << (p % 8)
        entries.append((alg, bytes(bitmap)))
        order.append((alg, sorted(pcrs)))
    values = {_CASE_BANK_NAMES[alg]: {p: rnd.randbytes(s.DIGEST_SIZES[alg]) for p in range(24)} for alg in banks}
    fault = rnd.random()
    if fault < 0.08:
        b = rnd.choice(list(values))
        values[b].pop(rnd.choice([p for p in values[b] if p != 10] or [0]), None)
    elif fault < 0.16:
        b = rnd.choice(list(values))
        p = rnd.choice([p for p in values[b] if p != 10])
        values[b][p] += b"\x00"
    elif fault < 0.2:
        values.pop(rnd.choice(list(values)))
    n = rnd.randint(0, 40)
    raw = _violation_ima(n) if rnd.random() > 0.1 else None
    prefixes = (imamod.parse(raw) if raw is not None else imamod.ImaLog()).replay_prefixes("sha256", 10)
    digest_alg = rnd.choice([s.ALG_SHA256, s.ALG_SHA384, s.ALG_SHA1])
    k = rnd.randrange(len(prefixes) + 1)
    digest = rnd.randbytes(s.DIGEST_SIZES[digest_alg])
    if k < len(prefixes):
        parts = []
        for alg, pcrs in order:
            bank = values.get(_CASE_BANK_NAMES[alg], {})
            parts += [prefixes[k] if (alg == s.ALG_SHA256 and p == 10) else bank.get(p) for p in pcrs]
        if None not in parts:
            digest = hashlib.new(s.HASH_ALGS[digest_alg], b"".join(parts)).digest()
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + _tpm2b(b"\x00\x0b" + bytes(32))
           + _tpm2b(bytes(32)) + struct.pack(">QIIB", 1, 7, 0, 1) + struct.pack(">Q", 1) + _selection(entries)
           + _tpm2b(digest))
    sig = struct.pack(">HH", s.ALG_RSASSA, digest_alg) + _tpm2b(b"\x01" * 256)
    return att, sig, values, raw


def test_rv4_bind_ima_pcr10_agrees_with_the_old_per_prefix_digest_on_1500_accepted_quotes():
    """Fault F (an unusable PCR value read as PCR 10's reset state) passed the whole suite; B and C are caught here too.
    For each case the seal, the note and the PCR 10 value that bind_ima_pcr10 sets must equal the reference's."""
    differ, bound = [], 0
    for seed in range(1500):
        att, sig, values, raw = _bind_case(seed)
        got_values, want_values = ({b: dict(v) for b, v in values.items()} for _ in range(2))
        got = service.bind_ima_pcr10(att, sig, got_values, raw, None)
        want = _reference_bind_ima_pcr10(att, sig, want_values, raw)
        got_case = (got[0].to_dict(), got[1], got_values.get("sha256", {}).get(10))
        want_case = (want[0].to_dict(), want[1], want_values.get("sha256", {}).get(10))
        if got_case != want_case:
            differ.append((seed, got[1], want[1]))
        bound += want[1].startswith("PCR 10 equals")
    assert not differ, f"{len(differ)} of 1500 cases differ, first: {differ[:3]}"
    assert bound > 300, bound           # the cases reach real matches, not only refusals


# === RE-5 (another reviewer): one huge OID in the EK certificate cost 44 s of CPU before any signature check =========
def test_re5_an_ek_certificate_over_16_kib_is_refused_before_it_is_parsed(tmp_path, monkeypatch):
    """A leaf with one 760,000-byte OID in a ~1 MB session request cost 44 s of CPU in ekcert's OID decoding, outside the
    appraisal slots. Chain certificates were already limited to 16 KiB each; the EK certificate now is too, and both
    are refused before ekcert sees a byte (the OID decoding itself is fixed in ekcert.py separately)."""
    from tgos.tpm import ekcert
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state")
    seen = []
    real = ekcert.validate_ek_certificate
    monkeypatch.setattr(ekcert, "validate_ek_certificate",
                        lambda cert, *a, **k: seen.append(len(cert)) or real(cert, *a, **k))
    req = {"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public)}
    oversized = b"\x30\x83" + (16_381).to_bytes(3, "big") + bytes(16_381)           # 16,386 bytes, one DER element
    for bad in ({**req, "ek_certificate": _b64(oversized)},
                {**req, "ek_certificate": _b64(tpm.ek_cert_der), "ek_chain": [_b64(oversized)]},
                {"ek_public": "AAAA", "ak_public": "AAAA", "ek_certificate": _b64(oversized)}):   # before the keys too
        with pytest.raises(service.VerifierError, match="too large"):
            v.create_session(bad)
    assert seen == [], "an oversized certificate reached the certificate parser"
    # Controls: the TPM's own certificate, and one of exactly 16 KiB, still go to the certificate check.
    assert v.create_session({**req, "ek_certificate": _b64(tpm.ek_cert_der)})["ek_certificate"]["ok"]
    v.create_session({**req, "ek_certificate": _b64(bytes(16_384))})
    assert seen == [len(tpm.ek_cert_der), 16_384]


# === Evidence.from_json read with plain json.loads (left open by the first round) ====================================
@pytest.mark.parametrize("change", ["duplicate-key", "1e999", "NaN", "surrogate", "deep-nesting"])
def test_evidence_from_json_reads_as_strictly_as_the_verifier(change):
    """Evidence.from_json is the public reader of an attester's evidence (tools and harnesses read stored evidence with
    it). It used plain json.loads: the last of two keys won, 1e999 became infinity, and deep nesting raised
    RecursionError, which is not the ValueError its docstring promises."""
    good = Evidence(session_id="s", ek_public=b"e", ak_public=b"a", quote_message=b"m", quote_signature=b"q",
                    event_log=b"l", quoted_pcrs={"sha256": {0: bytes(32)}}).to_json()
    assert Evidence.from_json(good).session_id == "s"                                       # control
    bad = {"duplicate-key": good[:-1] + ', "session_id": "t"}',
           "1e999": good.replace('"runtime": {}', '"runtime": {"x": 1e999}'),
           "NaN": good.replace('"runtime": {}', '"runtime": {"x": NaN}'),
           "surrogate": good.replace('"runtime": {}', '"runtime": {"x": "\\ud800"}'),
           "deep-nesting": good.replace('"runtime": {}', '"runtime": {"x": ' + "[" * 200_000 + "]" * 200_000 + "}")}[change]
    assert bad != good
    with pytest.raises(ValueError):
        Evidence.from_json(bad)
