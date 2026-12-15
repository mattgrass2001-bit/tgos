"""Regression tests for the TPM-structure, verifier and CLI findings of the audit of 2026-12-15: TPM-1/VER-1, TPM-2/VER-2,
TPM-3, VER-3, VER-4 and VER-5 (evidence/audit-2026-12-15/README.md). They are ported from the auditors' proof tests in
evidence/audit-2026-12-15/proof-tests/tpm/ and .../verifier/.

Every test fails on dev 37794b8 because of the finding it names, except the ones whose name starts with
`test_control_`: those pass on the old and on the new code and show that honest input still works
(evidence/audit-2026-12-15/fixes/verifier-tests-on-old.txt and verifier-tests-on-new.txt).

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
import types
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import test_ima_seal as seal
import test_protocol_hardening as ph
from tgos import cli
from tgos.agent import agent
from tgos.eventlog import ima as imamod
from tgos.evidence import QUOTE_PCRS, derive_nonce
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
    the same) are not checked against the certificate, so one certified EK key could get any number of trusted
    pseudonyms. The pseudonym is computed over the key alone."""
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state")
    assert _ek_area(tpm) == tpm.ek_public                                       # the helper builds the TPM's own EK
    variants = [tpm.ek_public, _ek_area(tpm, policy=hashlib.sha256(b"any policy").digest()),
                _ek_area(tpm, policy=b""), _ek_area(tpm, extra_attributes=s.OA_NO_DA | s.OA_USER_WITH_AUTH),
                _ek_area(tpm, exponent=65537)]
    assert len(set(variants)) == len(variants)
    seen = set()
    for ek in variants:
        r = _appraise_with_ek(v, tpm, ek)
        assert r["verdicts"]["hardware_trust"] == "virtual"
        seen.add(r["subject"]["ek_pseudonym"])
    assert len(seen) == 1, f"one certified EK key got {len(seen)} different trusted pseudonyms"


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
    monkeypatch.setattr(agent, "prepare_keys", lambda w: (b"ek", None, b"ak"))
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
