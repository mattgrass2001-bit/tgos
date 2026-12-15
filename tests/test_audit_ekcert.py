"""Audit of 2026-12-15, findings EK-1 to EK-5 (src/tgos/tpm/ekcert.py): the EK certificate's purpose, the validity
periods and CA constraints of intermediates, malformed extensions, and unknown critical extensions. Record:
evidence/audit-2026-12-15/fixes/ekcert.md. Ported from the auditor's proof tests
(evidence/audit-2026-12-15/proof-tests/ekcert/test_ek_audit.py).

Every certificate here is built in code with throw-away keys; nothing is a real TPM's certificate. Tests whose name
starts with test_control_ pass on the old code on purpose: they show that honest inputs keep their result. Every other
test fails on the old code (evidence/audit-2026-12-15/fixes/ekcert-tests-on-old.txt).

The last part holds the second round: the findings RE-1 to RE-5 of the independent review of that fix
(evidence/audit-2026-12-15/review/ekcert/), ported from the reviewer's tests. On the first round's code (bf78d36) every
test_re* function fails; test_control_* and test_kill_* pass there on purpose. A test_kill_* test guards a fault that
the reviewer planted and that no earlier test caught (evidence/audit-2026-12-15/fixes/ekcert-review-tests-before.txt).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import random
import sys
import time
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

import test_ima_seal as S
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce
from tgos.tpm import ekcert
from tgos.tpm import structures as s
from tgos.verifier.service import Verifier, VerifierError

NOW = dt.datetime.now(dt.timezone.utc)
EK_EKU = x509.ObjectIdentifier("2.23.133.8.1")
DICE_TCB_INFO = x509.ObjectIdentifier("2.23.133.5.4.1")     # TCG DICE TcbInfo, marked critical by DICE certificates
DER = serialization.Encoding.DER
PEM = serialization.Encoding.PEM
ROOTS = Path(__file__).resolve().parents[1] / "data" / "tpm-roots"
ECDSA_SHA384 = bytes.fromhex("300a06082a8648ce3d040303")
ECDSA_SHA384_NULL = bytes.fromhex("300c06082a8648ce3d0403030500")    # the encoding defect of Intel's OnDie CA


# --- builders ---------------------------------------------------------------------------------------------------------
def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]) if cn else x509.Name([])


def _tpm_san() -> x509.SubjectAlternativeName:
    return x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:494E5443"),
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "tgos-sim"),
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00010000")]))])


def ku(cert_sign: bool, digital_signature: bool = False, key_encipherment: bool = False,
       crl_sign: bool | None = None) -> x509.KeyUsage:
    return x509.KeyUsage(digital_signature=digital_signature, content_commitment=False,
                         key_encipherment=key_encipherment, data_encipherment=False, key_agreement=False,
                         key_cert_sign=cert_sign, crl_sign=cert_sign if crl_sign is None else crl_sign,
                         encipher_only=False, decipher_only=False)


EK_KU = ku(False, key_encipherment=True)
CA_KU = ku(True)


def make_cert(subject: str, issuer: str, pub, signer, *, ca: bool | None = None, pathlen: int | None = None,
              eku: list | None = None, key_usage: x509.KeyUsage | None = None, san: bool = False,
              not_before: dt.datetime | None = None, not_after: dt.datetime | None = None,
              extra: tuple = ()) -> x509.Certificate:
    """`extra`: (ExtensionType, critical) pairs added last."""
    b = (x509.CertificateBuilder().subject_name(_name(subject)).issuer_name(_name(issuer)).public_key(pub)
         .serial_number(x509.random_serial_number())
         .not_valid_before(not_before or NOW - dt.timedelta(days=1))
         .not_valid_after(not_after or NOW + dt.timedelta(days=3650)))
    if ca is not None:
        b = b.add_extension(x509.BasicConstraints(ca=ca, path_length=pathlen), critical=True)
    if key_usage is not None:
        b = b.add_extension(key_usage, critical=True)
    if eku:
        b = b.add_extension(x509.ExtendedKeyUsage(eku), critical=False)
    if san:
        b = b.add_extension(_tpm_san(), critical=True)
    for ext, critical in extra:
        b = b.add_extension(ext, critical=critical)
    return b.sign(signer, hashes.SHA256())


def ca_key():
    return ec.generate_private_key(ec.SECP256R1())


def root(cn: str = "Vendor TPM Root"):
    k = ca_key()
    return k, make_cert(cn, cn, k.public_key(), k, ca=True, key_usage=CA_KU)


def ek_leaf(issuer: str, ek_key, signer, **kw) -> x509.Certificate:
    """A certificate with the profile of a TPM 2.0 EK certificate (TCG EK Credential Profile); `kw` overrides."""
    args = {"ca": False, "key_usage": EK_KU, "eku": [EK_EKU], "san": True}
    args.update(kw)
    return make_cert("", issuer, ek_key.public_key(), signer, **args)


def physical_store(tmp_path: Path, anchor: x509.Certificate, label: str = "vendor-root") -> ekcert.TrustStore:
    p = tmp_path / f"{label}.pem"
    p.write_bytes(anchor.public_bytes(PEM))
    st = ekcert.TrustStore()
    st.add_file(p, "physical", label)
    return st


@pytest.fixture(scope="module")
def ek():
    """(EK private key, its TPM public area): one RSA-2048 key for the whole module (key generation is slow)."""
    key = rsa.generate_private_key(65537, 2048)
    return key, s.parse_public(S._public_area(key, True))


def validate(leaf: x509.Certificate, ek, store: ekcert.TrustStore, chain: list | None = None) -> ekcert.EKCertResult:
    return ekcert.validate_ek_certificate(leaf.public_bytes(DER), ek[1], store,
                                          extra_intermediates=[c.public_bytes(DER) for c in chain or []])


def refused(res: ekcert.EKCertResult, *words: str) -> bool:
    text = " | ".join(res.problems)
    return not res.ok and res.trust == "untrusted" and all(w in text for w in words)


def accepted(res: ekcert.EKCertResult) -> bool:
    return res.ok and res.trust == "physical" and not res.problems


# --- small DER tools (independent of the code under test) -------------------------------------------------------------
def _der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag: int, content: bytes) -> bytes:
    return bytes([tag]) + _der_len(len(content)) + content


def _content(der: bytes) -> bytes:
    n = der[1]
    if n < 0x80:
        return der[2:2 + n]
    k = n & 0x7F
    return der[2 + k:2 + k + int.from_bytes(der[2:2 + k], "big")]


def _header(der: bytes, pos: int) -> tuple[int, int]:
    """(content start, element end) of the DER element at `pos`."""
    n = der[pos + 1]
    if n < 0x80:
        return pos + 2, pos + 2 + n
    k = n & 0x7F
    return pos + 2 + k, pos + 2 + k + int.from_bytes(der[pos + 2:pos + 2 + k], "big")


def _extensions_span(der: bytes) -> tuple[int, int]:
    """(start, end) offsets in `der` of the [3] extensions element of the TBS."""
    tbs_start, _ = _header(der, 0)
    pos, tbs_end = _header(der, tbs_start)
    while pos < tbs_end:
        _, nxt = _header(der, pos)
        if der[pos] == 0xA3:
            return pos, nxt
        pos = nxt
    raise AssertionError("no extensions")


def with_null_ecdsa_params(cert: x509.Certificate, issuer_key) -> bytes:
    """`cert` (signed with ecdsa-with-SHA384) re-encoded with NULL parameters in both AlgorithmIdentifiers, the defect of
    Intel's OnDie CA, and re-signed over the new TBS by `issuer_key`: strict parsers refuse it, its signature is valid."""
    tbs_content = _content(cert.tbs_certificate_bytes)
    assert tbs_content.count(ECDSA_SHA384) == 1
    tbs = _tlv(0x30, tbs_content.replace(ECDSA_SHA384, ECDSA_SHA384_NULL))
    sig = issuer_key.sign(tbs, ec.ECDSA(hashes.SHA384()))
    der = _tlv(0x30, tbs + ECDSA_SHA384_NULL + _tlv(0x03, b"\x00" + sig))
    with pytest.raises(ValueError):
        x509.load_der_x509_certificate(der)
    return der


def lenient_trust_set(tmp_path: Path, *, key_usage: x509.KeyUsage | None = CA_KU, pathlen: int | None = None,
                      extra: tuple = (), not_before: dt.datetime | None = None, not_after: dt.datetime | None = None):
    """A miniature hash-pinned trust set as data/tpm-roots lays it out: a strict physical root and ONE non-strict
    intermediate pinned in index.json as a lenient intermediate. Returns (store, intermediate key, its name)."""
    rk = ec.generate_private_key(ec.SECP384R1())
    rootc = (x509.CertificateBuilder().subject_name(_name("Pinned Root")).issuer_name(_name("Pinned Root"))
             .public_key(rk.public_key()).serial_number(1).not_valid_before(NOW - dt.timedelta(days=1))
             .not_valid_after(NOW + dt.timedelta(days=3650))
             .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
             .add_extension(CA_KU, critical=True).sign(rk, hashes.SHA384()))
    ik = ca_key()
    b = (x509.CertificateBuilder().subject_name(_name("Pinned Lenient CA")).issuer_name(_name("Pinned Root"))
         .public_key(ik.public_key()).serial_number(2).not_valid_before(not_before or NOW - dt.timedelta(days=1))
         .not_valid_after(not_after or NOW + dt.timedelta(days=3650))
         .add_extension(x509.BasicConstraints(ca=True, path_length=pathlen), critical=True))
    if key_usage is not None:
        b = b.add_extension(key_usage, critical=True)
    for ext, critical in extra:
        b = b.add_extension(ext, critical=critical)
    inter = with_null_ecdsa_params(b.sign(rk, hashes.SHA384()), rk)
    roots = tmp_path / "tpm-roots"
    (roots / "physical" / "test").mkdir(parents=True)
    (roots / "intermediates" / "test").mkdir(parents=True)
    (roots / "physical" / "test" / "root.pem").write_bytes(rootc.public_bytes(PEM))
    (roots / "intermediates" / "test" / "lenient.cer").write_bytes(inter)
    (roots / "index.json").write_text(json.dumps({"format": "tgos-tpm-roots/1", "files": [
        {"file": "intermediates/test/lenient.cer", "kind": "intermediates", "lenient": True,
         "sha256": hashlib.sha256(inter).hexdigest()}]}))
    st = ekcert.TrustStore()
    st.add_dir(roots / "physical", "physical")
    st.add_dir(roots / "intermediates", "physical", as_intermediate=True)
    return st, ik, "Pinned Lenient CA"


# =====================================================================================================================
# EK-1: the leaf must be an EK certificate: its EKU (when present) names tcg-kp-EKCertificate, it is not a CA, its key
# may not sign certificates or CRLs, and a leaf without any EKU must at least carry the TCG TPM subjectAltName.
# =====================================================================================================================
def dice_like_chain(ek_public, alias_eku: list | None):
    """Stand-in for a vendor DICE hierarchy: root (physical anchor) -> DeviceID CA (sent as ek_chain) -> alias leaf
    for a key the attacker holds, with the purposes such a leaf carries (TLS client and server auth), no TPM SAN."""
    rk, rootc = root("Vendor DICE Root CA")
    dk = ca_key()
    devid = make_cert("DeviceID", "Vendor DICE Root CA", dk.public_key(), rk, ca=True, key_usage=CA_KU)
    alias = make_cert("Alias", "DeviceID", ek_public, dk, ca=False, key_usage=ku(False, digital_signature=True),
                      eku=alias_eku)
    return rootc, devid, alias


def test_ek1_an_eku_without_the_ek_purpose_is_not_an_ek_certificate(tmp_path, ek):
    rootc, devid, alias = dice_like_chain(ek[0].public_key(),
                                          [ExtendedKeyUsageOID.CLIENT_AUTH, ExtendedKeyUsageOID.SERVER_AUTH])
    res = validate(alias, ek, physical_store(tmp_path, rootc), [devid])
    assert refused(res, "2.23.133.8.1"), (res.ok, res.trust, res.problems, res.warnings)


def test_ek1_any_extended_key_usage_is_not_the_ek_purpose(tmp_path, ek):
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, eku=[ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE])
    assert refused(validate(leaf, ek, physical_store(tmp_path, rootc)), "2.23.133.8.1")


def test_ek1_a_leaf_without_eku_and_without_the_tpm_san_is_not_an_ek_certificate(tmp_path, ek):
    """A DICE alias-style certificate that simply carries no EKU at all."""
    rootc, devid, alias = dice_like_chain(ek[0].public_key(), None)
    res = validate(alias, ek, physical_store(tmp_path, rootc), [devid])
    assert refused(res, "subjectAltName"), (res.ok, res.trust, res.problems, res.warnings)


@pytest.mark.parametrize("ca,key_usage,why", [
    (True, CA_KU, "CA certificate"),                                              # a per-chip issuing CA or DICE ECA
    (True, None, "CA certificate"),
    (False, ku(True, key_encipherment=True), "keyCertSign"),                      # not a CA, but may sign certificates
    (None, ku(False, key_encipherment=True, crl_sign=True), "cRLSign"),
])
def test_ek1_a_certificate_signing_key_is_not_an_ek(tmp_path, ek, ca, key_usage, why):
    """The leaf even carries the EK EKU and the TPM SAN. An EK is a decryption key; a CA key is a signing key."""
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, ca=ca, key_usage=key_usage)
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert refused(res, why), (res.ok, res.trust, res.problems)


def test_ek1_a_non_strict_leaf_is_judged_from_its_signed_tbs(tmp_path, ek):
    """Like Intel's EK certificates, BasicConstraints cA=FALSE is encoded explicitly (a DER-forbidden DEFAULT), so the
    library refuses every extension and they are read from the signed TBS bytes. The purpose is checked there too."""
    rk, rootc = root()
    bc_default = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.5.29.19"), bytes.fromhex("3003010100"))
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, ca=None, eku=[ExtendedKeyUsageOID.CLIENT_AUTH],
                   extra=((bc_default, True),))
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert refused(res, "2.23.133.8.1"), (res.problems, res.warnings)


def test_control_a_non_strict_intel_like_ek_certificate_is_accepted(tmp_path, ek):
    rk, rootc = root()
    bc_default = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.5.29.19"), bytes.fromhex("3003010100"))
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, ca=None, extra=((bc_default, True),))
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert accepted(res) and res.manufacturer == "Intel", (res.problems, res.warnings)
    assert any("not strict DER" in w for w in res.warnings)


def test_control_a_leaf_without_eku_but_with_the_tpm_san_is_still_accepted(tmp_path, ek):
    """The leniency that stays: a TPM EK certificate with the TCG subjectAltName but no EKU (older profiles; the test
    EK certificates of tests/test_review_regressions.py look like this). It gets a warning, not a problem."""
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, eku=None)
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert accepted(res), res.problems
    assert any("no EKU" in w for w in res.warnings)


def _run_attestation(tmp_path: Path, trust: ekcert.TrustStore, tpm: S.SimTPM, ek_cert: bytes, chain: list[bytes]):
    """The real Verifier end to end: session, credential activation by the holder of the EK private key, a quote over
    an honest sealed Protected Gaming Mode boot, appraisal. Returns (session answer, result)."""
    v = Verifier(trust, S.WK, tmp_path / "state", qualified_signer="report")
    sess = v.create_session({"ek_public": S._b64(tpm.ek_public), "ak_public": S._b64(tpm.ak_public),
                             "ek_certificate": S._b64(ek_cert), "ek_chain": [S._b64(c) for c in chain]})
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    log_bytes, ima_bytes, pcrs, body = S.protected_boot()
    msg, sig = tpm.quote(derive_nonce(sess["session_id"], secret), pcrs, QUOTE_PCRS)
    runtime = dict(S.protected_runtime(body), virtualization="none")
    ev = Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=ek_cert,
                  ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: pcrs[p] for p in QUOTE_PCRS}}, event_log=log_bytes,
                  uefi_variables={n: (S.VEC / "fc45-generic" / "mok" / n).read_bytes() for n in S.MOK_NAMES},
                  runtime=runtime, ima_log=ima_bytes)
    return sess, v.appraise(sess["session_id"], json.loads(ev.to_json()))["result"]


def _verdict(result: dict) -> str:
    return result["verdicts"]["eac_linux_v2_platform_requirements"]["state"]


def _tpm1(result: dict) -> str:
    return next(c for c in result["checks"] if c["id"] == "TPM-1")["status"]


def test_control_a_genuine_ek_profile_under_a_physical_anchor_is_met(tmp_path):
    """The same harness as the attack below with a proper EK certificate reaches `met` with TPM-1 PASS, so the attack
    differs only in the leaf's profile."""
    tpm = S.SimTPM(tmp_path)
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", tpm.ek, rk)
    sess, result = _run_attestation(tmp_path, physical_store(tmp_path, rootc), tpm, leaf.public_bytes(DER), [])
    assert sess["ek_certificate"]["ok"] and sess["ek_certificate"]["trust"] == "physical"
    assert _tpm1(result) == "pass" and _verdict(result) == "met"


def test_ek1_e2e_a_dice_alias_style_certificate_never_gives_met(tmp_path):
    """The attacker's software TPM uses as its EK a key it holds that a physical anchor's hierarchy certified for
    another purpose (a DICE alias / TLS client certificate)."""
    tpm = S.SimTPM(tmp_path)
    rootc, devid, alias = dice_like_chain(tpm.ek.public_key(), [ExtendedKeyUsageOID.CLIENT_AUTH])
    sess, result = _run_attestation(tmp_path, physical_store(tmp_path, rootc), tpm, alias.public_bytes(DER),
                                    [devid.public_bytes(DER)])
    assert not sess["ek_certificate"]["ok"]
    assert _tpm1(result) != "pass" and _verdict(result) != "met", (sess["ek_certificate"], _tpm1(result))


# =====================================================================================================================
# EK-2: every intermediate must be within its validity period, from the store as from the TPM.
# =====================================================================================================================
@pytest.mark.parametrize("source", ["tpm", "store"])
@pytest.mark.parametrize("when", ["expired", "not-yet-valid"])
def test_ek2_an_intermediate_outside_its_validity_period_is_not_trusted(tmp_path, ek, when, source):
    rk, rootc = root()
    ik = ca_key()
    window = ((NOW - dt.timedelta(days=4000), NOW - dt.timedelta(days=30)) if when == "expired"
              else (NOW + dt.timedelta(days=30), NOW + dt.timedelta(days=4000)))
    inter = make_cert("Vendor Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=CA_KU,
                      not_before=window[0], not_after=window[1])
    leaf = ek_leaf("Vendor Issuing CA", ek[0], ik)
    st = physical_store(tmp_path, rootc)
    if source == "store":
        st.intermediates.append(inter)
    res = validate(leaf, ek, st, [inter] if source == "tpm" else [])
    assert refused(res, "Vendor Issuing CA", "not currently valid"), (res.ok, res.trust, res.problems)


def test_control_a_renewed_intermediate_is_used_instead_of_its_expired_copy(tmp_path, ek):
    """The store holds an expired copy of an issuing CA; the TPM sends the renewed one (same name, same key). The path
    uses the valid copy: the check of EK-2 must not refuse an honest chain because an old copy is stored too."""
    rk, rootc = root()
    ik = ca_key()
    old = make_cert("Vendor Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=CA_KU,
                    not_before=NOW - dt.timedelta(days=4000), not_after=NOW - dt.timedelta(days=30))
    new = make_cert("Vendor Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=CA_KU)
    st = physical_store(tmp_path, rootc)
    st.intermediates.append(old)
    res = validate(ek_leaf("Vendor Issuing CA", ek[0], ik), ek, st, [new])
    assert accepted(res), res.problems


# =====================================================================================================================
# EK-3: pathLenConstraint and keyUsage keyCertSign of intermediates, strict and pinned non-strict.
# =====================================================================================================================
def _three_level(pathlen_top: int | None, pathlen_mid: int | None = None):
    """root -> "Top CA" (pathlen_top) -> "Middle CA" (pathlen_mid) -> "Issuing CA" -> EK; all CAs sent as ek_chain."""
    rk, rootc = root()
    tk, mk, ik = ca_key(), ca_key(), ca_key()
    top = make_cert("Top CA", "Vendor TPM Root", tk.public_key(), rk, ca=True, pathlen=pathlen_top, key_usage=CA_KU)
    mid = make_cert("Middle CA", "Top CA", mk.public_key(), tk, ca=True, pathlen=pathlen_mid, key_usage=CA_KU)
    iss = make_cert("Issuing CA", "Middle CA", ik.public_key(), mk, ca=True, key_usage=CA_KU)
    return rootc, [iss, mid, top], ik


def test_ek3_path_length_constraint_is_enforced(tmp_path, ek):
    rk, rootc = root()
    ik, sk = ca_key(), ca_key()
    inter = make_cert("Issuing CA pathlen 0", "Vendor TPM Root", ik.public_key(), rk, ca=True, pathlen=0,
                      key_usage=CA_KU)
    sub = make_cert("Sub CA", "Issuing CA pathlen 0", sk.public_key(), ik, ca=True, key_usage=CA_KU)   # forbidden
    res = validate(ek_leaf("Sub CA", ek[0], sk), ek, physical_store(tmp_path, rootc), [sub, inter])
    assert refused(res, "pathLenConstraint"), (res.ok, res.trust, res.chain, res.problems)


@pytest.mark.parametrize("pathlen_top,pathlen_mid", [(1, None), (0, None), (None, 0)])
def test_ek3_path_length_counts_every_ca_below(tmp_path, ek, pathlen_top, pathlen_mid):
    rootc, chain, ik = _three_level(pathlen_top, pathlen_mid)
    res = validate(ek_leaf("Issuing CA", ek[0], ik), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "pathLenConstraint"), (res.chain, res.problems)


@pytest.mark.parametrize("pathlen_top,pathlen_mid", [(2, 1), (None, 1), (None, None)])
def test_control_path_length_constraints_that_are_met_are_accepted(tmp_path, ek, pathlen_top, pathlen_mid):
    rootc, chain, ik = _three_level(pathlen_top, pathlen_mid)
    res = validate(ek_leaf("Issuing CA", ek[0], ik), ek, physical_store(tmp_path, rootc), chain)
    assert accepted(res), res.problems


def test_control_a_self_issued_ca_does_not_count_against_the_path_length(tmp_path, ek):
    """RFC 5280 6.1.4 (l): a self-issued certificate (a key rollover, same name) is not counted."""
    rk, rootc = root()
    k1, k2 = ca_key(), ca_key()
    top = make_cert("Issuing CA", "Vendor TPM Root", k1.public_key(), rk, ca=True, pathlen=0, key_usage=CA_KU)
    rollover = make_cert("Issuing CA", "Issuing CA", k2.public_key(), k1, ca=True, pathlen=0, key_usage=CA_KU)
    res = validate(ek_leaf("Issuing CA", ek[0], k2), ek, physical_store(tmp_path, rootc), [rollover, top])
    assert accepted(res), (res.chain, res.problems)
    assert len(res.chain) == 4


def test_ek3_an_intermediate_without_keycertsign_cannot_issue(tmp_path, ek):
    rk, rootc = root()
    ik = ca_key()
    inter = make_cert("Signing-only key", "Vendor TPM Root", ik.public_key(), rk, ca=True,
                      key_usage=ku(False, digital_signature=True))
    res = validate(ek_leaf("Signing-only key", ek[0], ik), ek, physical_store(tmp_path, rootc), [inter])
    assert refused(res, "keyCertSign"), (res.ok, res.trust, res.problems)


def test_ek3_the_path_length_of_a_pinned_non_strict_intermediate_is_read_from_its_signed_tbs():
    """The six STMicro intermediates of the trust set are non-strict; their BasicConstraints carry pathLenConstraint."""
    st = ekcert.TrustStore()
    st.add_dir(ROOTS / "physical", "physical")
    st.add_dir(ROOTS / "intermediates", "physical", as_intermediate=True)
    by_label = {li.label: li for li in st.usable_lenient()}
    assert by_label["stmicro/STM_TPM_EK_Intermediate_CA_02.crt"].path_length == 1
    assert by_label["stmicro/STM_TPM_EK_Intermediate_CA_01.crt"].path_length == 0
    assert by_label["intel/OnDie_CA_CSME_Intermediate.cer"].path_length is None


def test_control_a_pinned_non_strict_intermediate_built_here_is_used(tmp_path, ek):
    st, ik, name = lenient_trust_set(tmp_path)
    assert len(st.usable_lenient()) == 1, st.skipped
    res = validate(ek_leaf(name, ek[0], ik), ek, st)
    assert accepted(res) and "Pinned Lenient CA" in res.chain[-2], (res.problems, res.chain)


def test_ek3_a_pinned_non_strict_intermediate_without_keycertsign_is_not_used(tmp_path, ek):
    st, ik, name = lenient_trust_set(tmp_path, key_usage=ku(False, digital_signature=True))
    assert st.usable_lenient() == [] and any("keyCertSign" in x for x in st.skipped), st.skipped
    assert refused(validate(ek_leaf(name, ek[0], ik), ek, st), "no trusted issuer")


def test_ek3_a_pinned_non_strict_intermediate_keeps_its_path_length(tmp_path, ek):
    st, ik, name = lenient_trust_set(tmp_path, pathlen=0)
    sk = ca_key()
    sub = make_cert("Sub CA", name, sk.public_key(), ik, ca=True, key_usage=CA_KU)
    res = validate(ek_leaf("Sub CA", ek[0], sk), ek, st, [sub])
    assert refused(res, "pathLenConstraint"), (res.chain, res.problems)


# =====================================================================================================================
# EK-4: malformed extensions of the (unsigned) leaf give a result with a problem, never an exception.
# =====================================================================================================================
def _raw_ext_cert(oid: str, value: bytes, pub) -> bytes:
    """A certificate with an arbitrary extension value, made by patching a placeholder extension's bytes after
    signing (the extensions are read before any signature is checked)."""
    k = ca_key()
    marker = b"\x04" + bytes([len(value)]) + b"\xAA" * len(value)
    der = make_cert("x", "nobody", pub, k, extra=((x509.UnrecognizedExtension(x509.ObjectIdentifier(oid),
                                                                              b"\xAA" * len(value)), False),)
                    ).public_bytes(DER)
    assert der.count(marker) == 1
    return der.replace(marker, b"\x04" + bytes([len(value)]) + value)


def _duplicate_eku_cert(pub) -> bytes:
    """Two extendedKeyUsage extensions (RFC 5280 4.2: a certificate MUST NOT carry one extension twice)."""
    k = ca_key()
    der = make_cert("x", "nobody", pub, k, eku=[EK_EKU], extra=((x509.UnrecognizedExtension(
        x509.ObjectIdentifier("2.5.29.99"), bytes.fromhex("300a06082b06010505070302")), False),)).public_bytes(DER)
    placeholder = bytes.fromhex("0603551d63")                    # OID 2.5.29.99, same length as 2.5.29.37
    assert der.count(placeholder) == 1
    return der.replace(placeholder, bytes.fromhex("0603551d25"))


@pytest.mark.parametrize("make", [
    # SAN: directoryName whose AttributeTypeAndValue has only the type (no value)
    lambda pub: _raw_ext_cert("2.5.29.17", bytes.fromhex("3009a4073005310330010600"), pub),
    # SAN: directoryName with an empty OID
    lambda pub: _raw_ext_cert("2.5.29.17", bytes.fromhex("300ba409300731053003060000"), pub),
    # EKU: SEQUENCE holding an empty OID
    lambda pub: _raw_ext_cert("2.5.29.37", bytes.fromhex("30020600"), pub),
    # EKU: an element that is not an OID
    lambda pub: _raw_ext_cert("2.5.29.37", bytes.fromhex("3003020101"), pub),
    # BasicConstraints: an empty BOOLEAN
    lambda pub: _raw_ext_cert("2.5.29.19", bytes.fromhex("30020100"), pub),
    # BasicConstraints: a negative pathLenConstraint
    lambda pub: _raw_ext_cert("2.5.29.19", bytes.fromhex("30060101ff0201ff"), pub),
    # keyUsage: a bit set that the encoding marks as unused
    _duplicate_eku_cert,
], ids=["san-no-value", "san-empty-oid", "eku-empty-oid", "eku-not-an-oid", "bc-empty-boolean", "bc-negative-pathlen",
        "eku-twice"])
def test_ek4_malformed_extensions_give_a_result_not_an_exception(ek, make):
    der = make(ek[0].public_key())
    try:
        res = ekcert.validate_ek_certificate(der, ek[1], ekcert.TrustStore())
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"validate_ek_certificate raised {type(exc).__name__}: {exc}")
    assert refused(res, "unreadable"), res.problems


def test_ek4_a_leaf_keyusage_with_an_unused_bit_set_gives_a_result_not_an_exception(ek):
    """Until KI-91 this was a malformed-extension case ("unreadable"). The EK certificate's own keyUsage now counts every
    set bit, so 03 02 01 87 allows keyCertSign and cRLSign, and the certificate is refused for that."""
    der = _raw_ext_cert("2.5.29.15", bytes.fromhex("03020187"), ek[0].public_key())
    res = ekcert.validate_ek_certificate(der, ek[1], ekcert.TrustStore())
    assert refused(res, "keyCertSign and cRLSign") and not any("unreadable" in p for p in res.problems), res.problems


@pytest.mark.parametrize("call", [
    lambda: ekcert._der_element(b"", 0),
    lambda: ekcert._der_element(b"\x30", 0),
    lambda: ekcert._oid(b""),
    lambda: ekcert._oid(b"\x2a\x86"),                         # the last sub-identifier never ends
    lambda: list(ekcert._children(b"\x30\x03\x04\x05\xAA\xAA\xAA\xAA\xAA", 2, 5)),   # a child longer than its parent
], ids=["empty", "tag-only", "empty-oid", "open-oid", "child-overruns-parent"])
def test_ek4_der_helpers_raise_value_error_on_short_input(call):
    with pytest.raises(ValueError):
        call()


@pytest.mark.parametrize("call", [
    lambda: ekcert._der_element(b"\x30\x82\x01", 0),
    lambda: ekcert._der_element(b"\x30\x05\x01\x01", 0),
], ids=["long-length-cut", "content-cut"])
def test_control_der_helpers_already_refused_a_cut_length_or_content(call):
    with pytest.raises(ValueError):
        call()


def test_ek4_create_session_answers_rather_than_raising_an_internal_error(tmp_path):
    """Through Verifier.create_session the old code leaked IndexError (the HTTP front end answered 500)."""
    tpm = S.SimTPM(tmp_path)
    der = _raw_ext_cert("2.5.29.17", bytes.fromhex("3009a4073005310330010600"), tpm.ek.public_key())
    v = Verifier(ekcert.TrustStore(), S.WK, tmp_path / "state")
    try:
        sess = v.create_session({"ek_public": S._b64(tpm.ek_public), "ak_public": S._b64(tpm.ak_public),
                                 "ek_certificate": S._b64(der)})
    except VerifierError:
        return
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"create_session raised {type(exc).__name__}: {exc}")
    assert not sess["ek_certificate"]["ok"] and sess["ek_certificate"]["trust"] == "untrusted"


@pytest.mark.parametrize("region", ["extensions", "certificate"])
def test_ek4_no_change_to_an_unsigned_leaf_raises(tmp_path, ek, region):
    """INV-21 for the leaf: 600 seeded random changes (flip, drop, insert, cut) inside the extensions of an EK
    certificate, or anywhere in it. Each one gives a result, from the readers themselves and not from the last-resort
    handler of validate_ek_certificate; a changed extension never gives trust (the signature no longer matches)."""
    rk, rootc = root()
    der = ek_leaf("Vendor TPM Root", ek[0], rk, extra=(
        (x509.UnrecognizedExtension(x509.ObjectIdentifier("2.5.29.9"), bytes.fromhex("3000")), False),)
    ).public_bytes(DER)
    store = physical_store(tmp_path, rootc)
    start, end = _extensions_span(der) if region == "extensions" else (0, len(der))
    rnd = random.Random(20261215)
    crashes = []
    for i in range(600):
        b = bytearray(der)
        pos = rnd.randrange(start, end)
        op = i % 4
        if op == 0:
            b[pos] = rnd.randrange(256)
        elif op == 1:
            del b[pos]
        elif op == 2:
            b.insert(pos, rnd.randrange(256))
        else:
            b[pos] = rnd.choice((0x00, 0x01, 0x7F, 0x80, 0x81, 0x82, 0x84, 0xFF))
        if bytes(b) == der:
            continue
        try:
            res = ekcert.validate_ek_certificate(bytes(b), ek[1], store)
        except Exception as exc:  # noqa: BLE001
            crashes.append((i, pos, type(exc).__name__, str(exc)[:80]))
            continue
        crashes += [(i, pos, p[:80]) for p in res.problems if p.startswith("EK certificate could not be checked")]
        if region == "extensions":
            assert not res.ok and res.trust == "untrusted", (i, pos)
    assert crashes == [], crashes[:10]


def test_ek4_an_unsupported_public_key_gives_a_result(ek):
    """A leaf whose key algorithm the library does not support (a made-up OID in place of id-ecPublicKey)."""
    k = ca_key()
    der = make_cert("", "nobody", ca_key().public_key(), k, san=True, eku=[EK_EKU]).public_bytes(DER)
    ec_public_key = bytes.fromhex("06072a8648ce3d0201")
    assert der.count(ec_public_key) == 1
    der = der.replace(ec_public_key, bytes.fromhex("06072a8648ce3d0209"))
    try:
        res = ekcert.validate_ek_certificate(der, ek[1], ekcert.TrustStore())
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"validate_ek_certificate raised {type(exc).__name__}: {exc}")
    assert not res.ok and not res.key_matches_ek


# =====================================================================================================================
# EK-5: an unknown critical extension is refused in every certificate of the path (RFC 5280 4.2).
# =====================================================================================================================
TCB = x509.UnrecognizedExtension(DICE_TCB_INFO, bytes.fromhex("3003800100"))


@pytest.mark.parametrize("where", ["leaf", "intermediate", "non-strict leaf", "intermediate from the store"])
def test_ek5_an_unknown_critical_extension_is_refused(tmp_path, ek, where):
    rk, rootc = root()
    ik = ca_key()
    inter = make_cert("Layer CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=CA_KU,
                      extra=((TCB, True),) if where.startswith("intermediate") else ())
    extra = ()
    if where == "leaf":
        extra = ((TCB, True),)
    elif where == "non-strict leaf":
        bc_default = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.5.29.19"), bytes.fromhex("3003010100"))
        extra = ((bc_default, True), (TCB, True))
    leaf = ek_leaf("Layer CA", ek[0], ik, ca=None if where == "non-strict leaf" else False, extra=extra)
    st = physical_store(tmp_path, rootc)
    if where == "intermediate from the store":
        st.intermediates.append(inter)
    res = validate(leaf, ek, st, [] if where == "intermediate from the store" else [inter])
    assert refused(res, "unknown critical extension", "2.23.133.5.4.1"), (res.ok, res.trust, res.problems)


def test_ek5_a_pinned_non_strict_intermediate_with_an_unknown_critical_extension_is_not_used(tmp_path, ek):
    st, ik, name = lenient_trust_set(tmp_path, extra=((TCB, True),))
    assert st.usable_lenient() == [] and any("2.23.133.5.4.1" in x for x in st.skipped), st.skipped
    assert refused(validate(ek_leaf(name, ek[0], ik), ek, st), "no trusted issuer")


def test_control_the_critical_extensions_real_tpm_certificates_carry_are_accepted(tmp_path, ek):
    """What the stored trust set and the vectors mark critical: BasicConstraints, keyUsage, subjectAltName (the EK's),
    extendedKeyUsage and certificatePolicies (Intel's EPID and Pluton issuing CAs). A non-critical unknown extension
    (Microsoft's 1.3.6.1.4.1.311.21.43, subjectDirectoryAttributes) is ignored as before."""
    rk, rootc = root()
    ik = ca_key()
    policies = x509.CertificatePolicies([x509.PolicyInformation(x509.ObjectIdentifier("1.2.840.113741.1.5.2.1"), None)])
    ms_ext = x509.UnrecognizedExtension(x509.ObjectIdentifier("1.3.6.1.4.1.311.21.43"), bytes.fromhex("0500"))
    inter = make_cert("EK Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, pathlen=0, key_usage=CA_KU,
                      extra=((policies, True), (x509.ExtendedKeyUsage([EK_EKU]), True), (ms_ext, False)))
    sda = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.5.29.9"), bytes.fromhex("3000"))
    leaf = ek_leaf("EK Issuing CA", ek[0], ik, extra=((policies, True), (sda, False)))
    res = validate(leaf, ek, physical_store(tmp_path, rootc), [inter])
    assert accepted(res), res.problems


def test_ek5_every_critical_extension_of_the_stored_trust_set_and_the_vectors_is_known():
    """The survey behind the list of known critical extensions (ekcert.KNOWN_CRITICAL_EXTENSIONS): every stored
    anchor, intermediate and vector certificate, read from its signed TBS bytes."""
    seen = {}
    files = [p for p in sorted(ROOTS.glob("**/*")) if p.suffix.lower() in (".pem", ".crt", ".cer", ".der")]
    files += sorted((Path(__file__).parent / "vectors").glob("*/ek-rsa-cert.der"))
    files += sorted((Path(__file__).parent / "vectors").glob("lab-swtpm-ca-*.pem"))
    for p in files:
        data = p.read_bytes()
        ders = ([c.public_bytes(DER) for c in ekcert.load_pem_certificates(data)] if b"-----BEGIN" in data
                else [data])
        for der in ders:
            _, c0, _, _ = ekcert._der_element(der, 0)
            _, _, _, tbs_end = ekcert._der_element(der, c0)
            for oid, critical, _value in ekcert._extension_list(der[c0:tbs_end]):
                if critical:
                    seen.setdefault(oid, p.name)
    assert len(files) > 390
    assert set(seen) <= set(ekcert.KNOWN_CRITICAL_EXTENSIONS), {o: f for o, f in seen.items()
                                                                 if o not in ekcert.KNOWN_CRITICAL_EXTENSIONS}
    assert set(seen) == {"2.5.29.15", "2.5.29.19", "2.5.29.17", "2.5.29.32", "2.5.29.37"}, seen


# =====================================================================================================================
# Second round: the independent review of the fix (evidence/audit-2026-12-15/review/ekcert/README.md), findings RE-1
# to RE-5, and the faults the reviewer planted that no earlier test caught (M6, M9, M10/M11, M14).
# =====================================================================================================================
DICE_KP_ECA = x509.ObjectIdentifier("2.23.133.5.4.100.12")     # tcg-dice-kp-eca (TCG DICE Certificate Profiles)
PLUTON_PURPOSE = x509.ObjectIdentifier("1.3.6.1.4.1.311.122.2")  # the second EKU purpose of the 18 stored Pluton CAs
UTC = dt.timezone.utc


# --- RE-1: EKU chaining ------------------------------------------------------------------------------------------------
def dice_eca_chain(*, tcb_critical: bool = False, eca_eku: list | None = None):
    """A vendor DICE hierarchy: root (physical anchor) -> DeviceID CA -> Embedded CA (ECA: cA=TRUE, keyCertSign, by
    default the EKU tcg-dice-kp-eca only, a TcbInfo extension). The ECA's key belongs to the firmware layer it
    certifies, so whoever runs that layer can issue a certificate with any profile. Returns (root, ek_chain, ECA key)."""
    rk, rootc = root("Vendor DICE Root CA")
    dk, eca_key = ca_key(), ca_key()
    devid = make_cert("DeviceID", "Vendor DICE Root CA", dk.public_key(), rk, ca=True, key_usage=CA_KU)
    eca = make_cert("Layer1 ECA", "DeviceID", eca_key.public_key(), dk, ca=True, key_usage=CA_KU,
                    eku=[DICE_KP_ECA] if eca_eku is None else eca_eku, extra=((TCB, tcb_critical),))
    return rootc, [eca, devid], eca_key


def test_re1_a_dice_embedded_ca_cannot_issue_an_ek_certificate(tmp_path, ek):
    """The ECA's certificate restricts its key to tcg-dice-kp-eca. The certificate it issues has the full EK profile
    (EK EKU, TPM subjectAltName, keyEncipherment), so the leaf checks of EK-1 find nothing; only the CA's purpose can."""
    rootc, chain, eca_key = dice_eca_chain()
    res = validate(ek_leaf("Layer1 ECA", ek[0], eca_key), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "Layer1 ECA", "2.23.133.8.1"), (res.ok, res.trust, res.chain, res.problems)


def test_re1_e2e_an_ek_certificate_from_a_dice_embedded_ca_never_gives_met(tmp_path):
    """The same through the real Verifier: the attacker's software TPM uses a key that the ECA certified as its EK."""
    tpm = S.SimTPM(tmp_path)
    rootc, chain, eca_key = dice_eca_chain()
    sess, result = _run_attestation(tmp_path, physical_store(tmp_path, rootc), tpm,
                                    ek_leaf("Layer1 ECA", tpm.ek, eca_key).public_bytes(DER),
                                    [c.public_bytes(DER) for c in chain])
    assert not sess["ek_certificate"]["ok"]
    assert _tpm1(result) != "pass" and _verdict(result) != "met", (sess["ek_certificate"], _tpm1(result))


def test_re1_a_pinned_non_strict_intermediate_without_the_ek_purpose_cannot_issue(tmp_path, ek):
    st, ik, name = lenient_trust_set(tmp_path, extra=((x509.ExtendedKeyUsage([DICE_KP_ECA]), False),))
    assert len(st.usable_lenient()) == 1, st.skipped
    res = validate(ek_leaf(name, ek[0], ik), ek, st)
    assert refused(res, "2.23.133.8.1"), (res.chain, res.problems)


@pytest.mark.parametrize("purposes", [[EK_EKU], [ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE], [EK_EKU, PLUTON_PURPOSE],
                                      None], ids=["ek", "any", "ek-and-pluton", "no-eku"])
def test_control_eku_chaining_lets_an_ek_issuing_ca_issue(tmp_path, ek, purposes):
    """What the stored CAs carry: 181 name tcg-kp-EKCertificate only, 18 (Pluton) also 1.3.6.1.4.1.311.122.2, the
    others no EKU (ekcert_chain_check.py, part 4). anyExtendedKeyUsage restricts nothing."""
    rk, rootc = root()
    ik = ca_key()
    inter = make_cert("EK Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=CA_KU, eku=purposes)
    res = validate(ek_leaf("EK Issuing CA", ek[0], ik), ek, physical_store(tmp_path, rootc), [inter])
    assert accepted(res), res.problems


def test_ki62_re1_residual_a_dice_ca_without_any_eku_cannot_issue(tmp_path, ek):
    """Was test_control_re1_residual_a_dice_ca_without_any_eku_still_issues (accepted on purpose until E-210): an ECA
    with no EKU and a non-critical TcbInfo. Closed by the KI-62 rule below (D-105)."""
    rootc, chain, eca_key = dice_eca_chain(eca_eku=[])
    res = validate(ek_leaf("Layer1 ECA", ek[0], eca_key), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "CN=Layer1 ECA", "DICE layer CA", "2.23.133.5.4.1"), res.problems


def test_control_re1_a_dice_ca_that_marks_its_tcbinfo_critical_is_refused(tmp_path, ek):
    rootc, chain, eca_key = dice_eca_chain(tcb_critical=True, eca_eku=[])
    res = validate(ek_leaf("Layer1 ECA", ek[0], eca_key), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "unknown critical extension", "2.23.133.5.4.1"), res.problems


# --- RE-2: the TPM maker of the no-EKU leniency must be one of the TCG registry --------------------------------------
def _tcg_san(**attrs: str) -> x509.SubjectAlternativeName:
    oids = {"manufacturer": "2.23.133.2.1", "model": "2.23.133.2.2", "version": "2.23.133.2.3"}
    return x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
        x509.NameAttribute(x509.ObjectIdentifier(oids[k]), v) for k, v in attrs.items()]))])


@pytest.mark.parametrize("manufacturer", ["not a TPM maker", "id:00000000", "id:"])
def test_re2_a_manufacturer_outside_the_tcg_registry_does_not_replace_the_ek_eku(tmp_path, ek, manufacturer):
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, eku=None, san=False,
                   extra=((_tcg_san(manufacturer=manufacturer, model="m", version="id:00010000"), True),))
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert refused(res, "subjectAltName"), (res.ok, res.manufacturer, res.problems, res.warnings)


def test_kill_m6_a_tcg_subjectaltname_without_the_manufacturer_does_not_replace_the_ek_eku(tmp_path, ek):
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, eku=None, san=False,
                   extra=((_tcg_san(model="tgos-sim", version="id:00010000"), True),))
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert refused(res, "subjectAltName"), (res.ok, res.problems, res.warnings)


# --- RE-3: the walk filter of tests/test_round4_protocol.py -----------------------------------------------------------
@pytest.mark.parametrize("problem", [
    "EK certificate could not be checked: RuntimeError: boom",
    "EK certificate extensions unreadable: extension 2.5.29.37 appears twice",
    "EK certificate is not valid DER X.509: error parsing asn1 value",
    "EK certificate carries an unknown critical extension 1.2.3.4 (RFC 5280 4.2: refused)",
])
def test_re3_the_round4_walk_filter_hides_only_the_leaf_profile_and_the_key_mismatch(problem):
    """Those tests walk a genuine CA certificate as if it were an EK certificate and filter what that must give. A
    crash, unreadable extensions or another fault of the walked certificate must stay visible to their asserts."""
    import test_round4_protocol as R
    assert R.chain_problems(ekcert.EKCertResult(problems=[problem])) == [problem]


# --- RE-4 (D-043): an intermediate is judged at the notBefore of the certificate it issued ---------------------------
def _expired_issuing_ca(ek, *, expired_days_ago: int = 30, leaf_not_before_days_ago: int = 5000):
    rk, rootc = root()
    ik = ca_key()
    inter = make_cert("Old Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=CA_KU,
                      not_before=NOW - dt.timedelta(days=7000), not_after=NOW - dt.timedelta(days=expired_days_ago))
    leaf = ek_leaf("Old Issuing CA", ek[0], ik, not_before=NOW - dt.timedelta(days=leaf_not_before_days_ago))
    return rootc, inter, leaf


@pytest.mark.parametrize("source", ["tpm", "store"])
def test_re4_an_intermediate_that_expired_after_it_issued_the_ek_certificate_gives_a_warning(tmp_path, ek, source):
    """An EK certificate issued 5000 days ago by a CA that expired 30 days ago. Like an EK certificate outside its own
    dates (TPMs outlive their certificates), this is a warning, not a refusal."""
    rootc, inter, leaf = _expired_issuing_ca(ek)
    st = physical_store(tmp_path, rootc)
    if source == "store":
        st.intermediates.append(inter)
    res = validate(leaf, ek, st, [inter] if source == "tpm" else [])
    assert accepted(res), res.problems
    assert any("Old Issuing CA" in w and "expired" in w for w in res.warnings), res.warnings


def test_re4_each_intermediate_is_judged_at_the_not_before_of_the_certificate_it_issued(tmp_path, ek):
    """Top CA (expired 30 days ago) -> Middle CA (issued 3000 days ago, valid now) -> EK certificate (issued
    yesterday). The top CA is judged at the middle CA's notBefore, not at the EK certificate's."""
    rk, rootc = root()
    tk, mk = ca_key(), ca_key()
    top = make_cert("Top CA", "Vendor TPM Root", tk.public_key(), rk, ca=True, key_usage=CA_KU,
                    not_before=NOW - dt.timedelta(days=7000), not_after=NOW - dt.timedelta(days=30))
    mid = make_cert("Middle CA", "Top CA", mk.public_key(), tk, ca=True, key_usage=CA_KU,
                    not_before=NOW - dt.timedelta(days=3000))
    res = validate(ek_leaf("Middle CA", ek[0], mk), ek, physical_store(tmp_path, rootc), [mid, top])
    assert accepted(res), res.problems
    assert any("Top CA" in w and "expired" in w for w in res.warnings), res.warnings


def test_re4_a_pinned_non_strict_intermediate_that_expired_after_it_issued_gives_a_warning(tmp_path, ek):
    st, ik, name = lenient_trust_set(tmp_path, not_before=NOW - dt.timedelta(days=3000),
                                     not_after=NOW - dt.timedelta(days=10))
    assert len(st.usable_lenient()) == 1, st.skipped
    res = validate(ek_leaf(name, ek[0], ik, not_before=NOW - dt.timedelta(days=2000)), ek, st)
    assert accepted(res), res.problems
    assert any("expired" in w for w in res.warnings), res.warnings


def test_re4_the_stored_infineon_intermediates_are_judged_at_the_not_before_of_their_child():
    """The real IFX_TPM_EK_Intermediate_CA_01 (expired 2025-10-20) and CA_02 (valid to 2026-12-21), judged on
    2026-12-22: a certificate one of them issued while it was valid gives a warning; one dated later is refused."""
    later = dt.datetime(2026, 12, 22, tzinfo=UTC)
    for name in ("IFX_TPM_EK_Intermediate_CA_01.crt", "IFX_TPM_EK_Intermediate_CA_02.crt"):
        cert = ekcert.load_certificate((ROOTS / "intermediates" / "infineon" / name).read_bytes())
        problems, cautions = ekcert._strict_issuer_problems(cert, 0, later,
                                                            child_not_before=dt.datetime(2015, 1, 1, tzinfo=UTC))
        assert problems == [] and any("expired" in w for w in cautions), (name, problems, cautions)
        problems, _ = ekcert._strict_issuer_problems(cert, 0, later, child_not_before=later)
        assert any("not currently valid" in p for p in problems), (name, problems)


def test_control_re4_an_expired_ek_certificate_is_only_a_warning(tmp_path, ek):
    rk, rootc = root()
    ik = ca_key()
    inter = make_cert("Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=CA_KU)
    leaf = ek_leaf("Issuing CA", ek[0], ik, not_before=NOW - dt.timedelta(days=5000),
                   not_after=NOW - dt.timedelta(days=60))
    res = validate(leaf, ek, physical_store(tmp_path, rootc), [inter])
    assert accepted(res) and any("validity period" in w for w in res.warnings), (res.problems, res.warnings)


@pytest.mark.parametrize("leaf_not_before_days_ago", [1, 7001], ids=["after-it-expired", "before-it-existed"])
def test_control_re4_a_certificate_dated_outside_its_expired_issuers_period_is_refused(tmp_path, ek,
                                                                                       leaf_not_before_days_ago):
    rootc, inter, leaf = _expired_issuing_ca(ek, leaf_not_before_days_ago=leaf_not_before_days_ago)
    res = validate(leaf, ek, physical_store(tmp_path, rootc), [inter])
    assert refused(res, "Old Issuing CA", "not currently valid"), res.problems


@pytest.mark.parametrize("window", [(-3000, -10), (10, 4000)], ids=["expired-before-it-issued", "not-yet-valid"])
def test_kill_m9_the_validity_of_a_pinned_non_strict_intermediate_is_checked(tmp_path, ek, window):
    st, ik, name = lenient_trust_set(tmp_path, not_before=NOW + dt.timedelta(days=window[0]),
                                     not_after=NOW + dt.timedelta(days=window[1]))
    assert len(st.usable_lenient()) == 1, st.skipped
    res = validate(ek_leaf(name, ek[0], ik), ek, st)
    assert refused(res, "not currently valid"), res.problems


# --- RE-5: an OBJECT IDENTIFIER is read in bounded time ---------------------------------------------------------------
def _oid_content(dotted: str) -> bytes:
    """The content octets of an OBJECT IDENTIFIER (X.690 8.19), independent of the code under test."""
    arcs = [int(a) for a in dotted.split(".")]
    out = b""
    for v in [arcs[0] * 40 + arcs[1]] + arcs[2:]:
        chunk = [v & 0x7F]
        v >>= 7
        while v:
            chunk.append(0x80 | (v & 0x7F))
            v >>= 7
        out += bytes(reversed(chunk))
    return out


def _with_extension(der: bytes, extension: bytes) -> bytes:
    """`der` with one more Extension element at the end of its extensions, lengths re-encoded, the old signature kept
    (an EK certificate's extensions are read before any signature is checked)."""
    c0, c_end = _header(der, 0)
    t0, t_end = _header(der, c0)
    x_start, x_end = _extensions_span(der)
    s0, s_end = _header(der, _header(der, x_start)[0])
    tbs = _tlv(0x30, der[t0:x_start] + _tlv(0xA3, _tlv(0x30, der[s0:s_end] + extension)) + der[x_end:t_end])
    return _tlv(0x30, tbs + der[t_end:c_end])


def _long_oid_leaf(pub, where: str, n: int) -> bytes:
    """An EK certificate with one OBJECT IDENTIFIER of n + 2 bytes, 1.3.<one sub-identifier of n + 1 bytes>."""
    oid = _tlv(0x06, b"\x2b" + b"\x81" * n + b"\x01")
    if where == "eku":
        ext = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.5.29.37"), _tlv(0x30, oid))
    elif where == "san":
        attribute = _tlv(0x31, _tlv(0x30, oid + _tlv(0x0C, b"x")))
        ext = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.5.29.17"), _tlv(0x30, _tlv(0xA4, _tlv(0x30, attribute))))
    else:
        der = make_cert("", "nobody", pub, ca_key(), ca=False, key_usage=EK_KU).public_bytes(DER)
        return _with_extension(der, _tlv(0x30, oid + _tlv(0x04, b"\x05\x00")))
    return make_cert("", "nobody", pub, ca_key(), ca=False, key_usage=EK_KU, extra=((ext, False),)).public_bytes(DER)


def _lines_of_ekcert(call):
    """(call(), number of source lines of ekcert.py that ran): a measure of work that does not depend on the machine."""
    count, target = 0, ekcert.__file__

    def local(frame, event, arg):
        nonlocal count
        if event == "line":
            count += 1
        return local

    def tracer(frame, event, arg):
        return local if frame.f_code.co_filename == target else None

    before = sys.gettrace()
    sys.settrace(tracer)
    try:
        return call(), count
    finally:
        sys.settrace(before)


def _refused_cheaply(der: bytes, ek) -> ekcert.EKCertResult:
    res, lines = _lines_of_ekcert(lambda: ekcert.validate_ek_certificate(der, ek[1], ekcert.TrustStore()))
    assert not res.ok and res.trust == "untrusted" and res.problems
    assert lines < 5_000, f"{lines} lines of ekcert.py ran for one {len(der)}-byte certificate: {res.problems[:1]}"
    started = time.process_time()
    ekcert.validate_ek_certificate(der, ek[1], ekcert.TrustStore())
    assert time.process_time() - started < 2.0   # a second guard only; the line count decides
    return res


@pytest.mark.parametrize("where", ["eku", "san"])
def test_re5_a_long_object_identifier_in_the_unsigned_leaf_is_refused_cheaply(ek, where):
    """The leaf is read before any signature is checked. The first round's _oid was quadratic in the length of one
    sub-identifier: 2.9 s of CPU for this 200 kB certificate, 44 s for one 1 MB session request (review RE-5). The
    library parses these extension values only when asked, so ekcert's own reader meets the OID."""
    res = _refused_cheaply(_long_oid_leaf(ek[0].public_key(), where, 200_000), ek)
    assert any("OBJECT IDENTIFIER" in p for p in res.problems), res.problems


def test_control_a_long_extension_id_is_refused_cheaply_by_the_library(ek):
    """An extension's own id is parsed when the library loads the certificate, and it refuses one over 63 bytes."""
    res = _refused_cheaply(_long_oid_leaf(ek[0].public_key(), "extension-id", 200_000), ek)
    assert any("not valid DER X.509" in p for p in res.problems), res.problems


@pytest.mark.parametrize("raw", [b"\x2b" + b"\x81" * 64 + b"\x01", b"\x2b" + b"\x06" * 64, b"\x2b" + b"\x81" * 19 + b"\x01"],
                         ids=["one-sub-identifier-of-65-bytes", "65-bytes-of-short-sub-identifiers",
                              "a-sub-identifier-of-20-bytes"])
def test_re5_oid_refuses_more_than_it_needs_to_read(raw):
    with pytest.raises(ValueError):
        ekcert._oid(raw)


@pytest.mark.parametrize("dotted", ["2.25.329800735698586629295641978511506172918", "1.3" + ".6" * 62,
                                    "2.23.133.8.1", "1.2.840.10045.4.3.3"],
                         ids=["uuid-arc-of-128-bits", "63-bytes", "ek-purpose", "ecdsa-with-sha384"])
def test_control_oid_reads_every_identifier_the_library_reads(dotted):
    """The library (pyca/cryptography) reads OIDs of up to 63 bytes, and arcs of up to 128 bits: a UUID OID (ITU-T
    X.667, 2.25 and a 128-bit arc in 19 bytes) is one. ekcert's reader reads all of them, and 64 bytes too."""
    assert x509.ObjectIdentifier(dotted).dotted_string == dotted
    assert ekcert._oid(_oid_content(dotted)) == dotted
    assert ekcert._oid(b"\x2b" + b"\x06" * 63) == "1.3" + ".6" * 63


# --- planted faults that no earlier test caught (the reviewer's M10/M11, M14) and bypass attempts the fix withstands --
@pytest.mark.parametrize("ca", [False, None], ids=["cA=FALSE", "no-BasicConstraints"])
def test_kill_m10_m11_an_end_entity_certificate_cannot_issue(tmp_path, ek, ca):
    """A genuine non-CA certificate under a physical anchor (another TPM's EK certificate whose private key was
    extracted, say) used as the issuer of a made-up EK certificate."""
    rk, rootc = root()
    victim = ca_key()
    other_ek = make_cert("Other EK", "Vendor TPM Root", victim.public_key(), rk, ca=ca, key_usage=None)
    res = validate(ek_leaf("Other EK", ek[0], victim), ek, physical_store(tmp_path, rootc), [other_ek])
    assert refused(res, "Other EK"), (res.chain, res.problems)


def test_kill_m14_a_leaf_not_signed_by_the_intermediate_it_names_is_refused(tmp_path, ek):
    rk, rootc = root()
    ik, attacker = ca_key(), ca_key()
    inter = make_cert("Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=CA_KU)
    forged = ek_leaf("Issuing CA", ek[0], attacker)              # names the genuine CA, signed by the attacker
    res = validate(forged, ek, physical_store(tmp_path, rootc), [inter])
    assert refused(res, "no trusted issuer"), (res.chain, res.problems)


def test_control_an_eku_marked_critical_without_the_ek_purpose_is_refused(tmp_path, ek):
    rk, rootc = root()
    leaf = make_cert("", "Vendor TPM Root", ek[0].public_key(), rk, ca=False, key_usage=EK_KU, san=True,
                     extra=((x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), True),))
    assert refused(validate(leaf, ek, physical_store(tmp_path, rootc)), "2.23.133.8.1")


def test_control_a_same_name_ca_with_a_foreign_key_cannot_stretch_the_path(tmp_path, ek):
    """A self-issued CA (same names) does not count against pathLenConstraint, but it must still be signed by the CA
    above it: an attacker's same-name CA with its own key never verifies under the pathLen-0 CA."""
    rk, rootc = root()
    k0, kx = ca_key(), ca_key()
    top = make_cert("Issuing CA", "Vendor TPM Root", k0.public_key(), rk, ca=True, pathlen=0, key_usage=CA_KU)
    fake = make_cert("Issuing CA", "Issuing CA", kx.public_key(), kx, ca=True, key_usage=CA_KU)
    res = validate(ek_leaf("Issuing CA", ek[0], kx), ek, physical_store(tmp_path, rootc), [fake, top])
    assert not res.ok and res.trust == "untrusted", (res.chain, res.problems)


def test_control_any_extended_key_usage_next_to_the_ek_purpose_is_accepted(tmp_path, ek):
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, eku=[ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE, EK_EKU])
    assert accepted(validate(leaf, ek, physical_store(tmp_path, rootc)))


@pytest.mark.parametrize("region", ["extensions", "certificate"])
def test_control_no_change_to_a_tpm_supplied_intermediate_raises_or_gives_trust(tmp_path, ek, region):
    """INV-21 for ek_chain (the first round fuzzed only the leaf): 1,500 seeded changes inside one TPM-supplied
    intermediate's extensions, or anywhere in it, never reach the last-resort handler and never give `ok`."""
    rk, rootc = root()
    ik = ca_key()
    inter = make_cert("Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, pathlen=0, key_usage=CA_KU,
                      eku=[EK_EKU], extra=((TCB, False),)).public_bytes(DER)
    leaf = ek_leaf("Issuing CA", ek[0], ik).public_bytes(DER)
    store = physical_store(tmp_path, rootc)
    assert ekcert.validate_ek_certificate(leaf, ek[1], store, extra_intermediates=[inter]).ok
    start, end = _extensions_span(inter) if region == "extensions" else (0, len(inter))
    rnd, bad = random.Random(4711), []
    for i in range(1500):
        b = bytearray(inter)
        pos = rnd.randrange(start, end)
        op = i % 4
        if op == 0:
            b[pos] = rnd.randrange(256)
        elif op == 1:
            del b[pos]
        elif op == 2:
            b.insert(pos, rnd.randrange(256))
        else:
            b[pos] = rnd.choice((0x00, 0x01, 0x7F, 0x80, 0x81, 0x82, 0x84, 0xFF))
        if bytes(b) == inter:
            continue
        try:
            res = ekcert.validate_ek_certificate(leaf, ek[1], store, extra_intermediates=[bytes(b)])
        except Exception as exc:  # noqa: BLE001
            bad.append((i, "raised", type(exc).__name__))
            continue
        bad += [(i, p[:60]) for p in res.problems if "could not be checked" in p]
        if res.ok:
            bad.append((i, pos, "ok with a changed intermediate"))
    assert bad == [], bad[:5]


# =====================================================================================================================
# KI-90: Intel's on-die PTT CA restricts its key to 2.23.133.8.12 (seen on the development PC's Intel PTT, PHYSICAL,
# evidence/physical/ek-rules-2026-12-15.md). RE-1's EKU chaining refused it, so every PC whose PTT chain runs through
# such a CA got `not_met`. The purpose now counts, but only in a chain that ends at a key of Intel's On-Die CA hierarchy.
# =====================================================================================================================
ODCA_PURPOSE = x509.ObjectIdentifier("2.23.133.8.12")
INTEL_ODIE = ROOTS / "physical" / "intel"


def _spki_sha256(pub) -> str:
    return hashlib.sha256(pub.public_bytes(DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()


def on_die_chain(*, ptt_eku: list | None = None, kernel_eku: list | None = None, rom_eku: list | None = None):
    """The shape of the development PC's Intel PTT chain, as read from its TPM on 2026-12-15 (names, constraints and
    extension OIDs only): root (physical anchor) -> ROM CA (pathLen 4) -> Kernel CA (pathLen 3) -> PTT CA (pathLen 2) ->
    EK. Each of the three CAs from the TPM has keyCertSign and the EKU 2.23.133.8.12 only; the stored Intel CAs above
    them have no EKU. `[]` leaves a CA's EKU out. Returns (root key, root, [PTT CA, Kernel CA, ROM CA] as the TPM sends
    them, PTT CA key)."""
    rk, rootc = root("OnDie Like Root")
    romk, kk, pk = ca_key(), ca_key(), ca_key()
    rom = make_cert("ROM CA", "OnDie Like Root", romk.public_key(), rk, ca=True, pathlen=4, key_usage=CA_KU,
                    eku=[ODCA_PURPOSE] if rom_eku is None else rom_eku)
    kernel = make_cert("Kernel CA", "ROM CA", kk.public_key(), romk, ca=True, pathlen=3, key_usage=CA_KU,
                       eku=[ODCA_PURPOSE] if kernel_eku is None else kernel_eku)
    ptt = make_cert("PTT CA", "Kernel CA", pk.public_key(), kk, ca=True, pathlen=2, key_usage=CA_KU,
                    eku=[ODCA_PURPOSE] if ptt_eku is None else ptt_eku)
    return rk, rootc, [ptt, kernel, rom], pk


@pytest.fixture
def as_intel_on_die(monkeypatch):
    """Make a test root count as a key of Intel's On-Die CA hierarchy (Intel's own keys cannot sign test certificates).
    On code before KI-90 the table does not exist and nothing reads it, so the tests there fail for the refusal itself."""
    keys = dict(getattr(ekcert, "INTEL_ON_DIE_ANCHOR_KEYS", {}))
    monkeypatch.setattr(ekcert, "INTEL_ON_DIE_ANCHOR_KEYS", keys, raising=False)

    def mark(key):
        keys[_spki_sha256(key.public_key() if isinstance(key, x509.Certificate) else key)] = "test root"
    return mark


def test_ki90_the_pinned_on_die_keys_are_those_of_the_stored_intel_anchors():
    """INTEL_ON_DIE_ANCHOR_KEYS holds exactly the keys of the stored On-Die root and its two CA2 intermediates, which
    test_ekcert_intel_odca.py pins by hash (two sources). Not the EPID EK root, not the DICE roots."""
    st = ekcert.TrustStore()
    st.add_dir(INTEL_ODIE, "physical")
    keys = {a.label: _spki_sha256(a.public_key) for a in st.anchors}
    on_die = {"intel/OnDie_CA_RootCA_Certificate.cer", "intel/ODCA_CA2_CSME_Intermediate.cer",
              "intel/ODCA_CA2_OSSE_Intermediate.cer"}
    assert {keys[label] for label in on_die} == set(ekcert.INTEL_ON_DIE_ANCHOR_KEYS)
    assert not {k for label, k in keys.items() if label not in on_die} & set(ekcert.INTEL_ON_DIE_ANCHOR_KEYS)


@pytest.mark.parametrize("ptt_eku, kernel_eku, rom_eku", [(None, None, None), (None, [], []),
                                                          ([ODCA_PURPOSE, DICE_KP_ECA], None, None)],
                         ids=["as-on-the-development-pc", "ptt-ca-only", "ptt-ca-with-another-purpose"])
def test_ki90_the_on_die_ptt_ca_issues_ek_certificates_under_intels_on_die_anchor(tmp_path, ek, as_intel_on_die,
                                                                                   ptt_eku, kernel_eku, rom_eku):
    """Fails on ae04419 (RE-1 refused the PTT CA: "may not issue EK certificates ... 2.23.133.8.12")."""
    _, rootc, chain, pk = on_die_chain(ptt_eku=ptt_eku, kernel_eku=kernel_eku, rom_eku=rom_eku)
    as_intel_on_die(rootc)
    res = validate(ek_leaf("PTT CA", ek[0], pk), ek, physical_store(tmp_path, rootc), chain)
    assert accepted(res), res.problems


def test_ki90_the_on_die_purpose_issues_nothing_under_any_other_anchor(tmp_path, ek):
    """The same chain under a physical anchor that is not Intel's On-Die CA: whoever made that hierarchy chose the
    purpose, and nothing says what it means there."""
    _, rootc, chain, pk = on_die_chain()
    res = validate(ek_leaf("PTT CA", ek[0], pk), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "CN=PTT CA", "only under Intel's On-Die CA", "2.23.133.8.12"), res.problems


@pytest.mark.parametrize("purpose", ["2.23.133.8.2", "2.23.133.8.3", "2.23.133.8.13", "2.23.133.8", "2.23.133.8.12.1",
                                     "2.23.133.5.4.100.12"])
def test_ki90_no_other_purpose_issues_ek_certificates_even_under_intels_on_die_anchor(tmp_path, ek, as_intel_on_die,
                                                                                        purpose):
    """Only 2.23.133.8.12 itself: not its neighbours in TCG's key-purpose arc, not a longer or shorter OID, not the DICE
    ECA purpose (RE-1 stays closed under Intel's anchor too)."""
    _, rootc, chain, pk = on_die_chain(ptt_eku=[x509.ObjectIdentifier(purpose)])
    as_intel_on_die(rootc)
    res = validate(ek_leaf("PTT CA", ek[0], pk), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "CN=PTT CA", "may not issue EK certificates"), res.problems


def test_ki90_a_dice_embedded_ca_is_still_refused_under_intels_on_die_anchor(tmp_path, ek, as_intel_on_die):
    rootc, chain, eca_key = dice_eca_chain()
    as_intel_on_die(rootc)
    res = validate(ek_leaf("Layer1 ECA", ek[0], eca_key), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "Layer1 ECA", "2.23.133.8.1"), res.problems


def test_ki90_the_leaf_still_needs_the_ek_profile(tmp_path, ek, as_intel_on_die):
    """2.23.133.8.12 is a purpose for the CA only: a leaf that names it instead of tcg-kp-EKCertificate is no EK
    certificate (EK-1)."""
    _, rootc, chain, pk = on_die_chain()
    as_intel_on_die(rootc)
    res = validate(ek_leaf("PTT CA", ek[0], pk, eku=[ODCA_PURPOSE]), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "lacks tcg-kp-EKCertificate"), res.problems


@pytest.mark.parametrize("intel", [True, False], ids=["intel-anchor", "other-anchor"])
def test_ki90_a_pinned_non_strict_intermediate_with_the_on_die_purpose(tmp_path, ek, as_intel_on_die, intel):
    """The walk's second way to an anchor: a hash-pinned non-strict intermediate restricted to 2.23.133.8.12."""
    st, ik, name = lenient_trust_set(tmp_path, extra=((x509.ExtendedKeyUsage([ODCA_PURPOSE]), False),))
    assert len(st.usable_lenient()) == 1, st.skipped
    if intel:
        as_intel_on_die(st.usable_lenient()[0].verified_by.public_key)
    res = validate(ek_leaf(name, ek[0], ik), ek, st)
    assert accepted(res) if intel else refused(res, "only under Intel's On-Die CA"), (res.chain, res.problems)


@pytest.mark.parametrize("intel", [True, False], ids=["intel-anchor", "other-anchor"])
def test_ki90_e2e_the_verdict_through_the_real_verifier(tmp_path, as_intel_on_die, intel):
    """The development PC's case through the real Verifier: an EK certificate from an on-die PTT CA gives `met` with
    TPM-1 PASS under Intel's On-Die anchor (it gave `not_met` on ae04419), and never under another anchor."""
    tpm = S.SimTPM(tmp_path)
    _, rootc, chain, pk = on_die_chain()
    if intel:
        as_intel_on_die(rootc)
    sess, result = _run_attestation(tmp_path, physical_store(tmp_path, rootc), tpm,
                                    ek_leaf("PTT CA", tpm.ek, pk).public_bytes(DER), [c.public_bytes(DER) for c in chain])
    if intel:
        assert sess["ek_certificate"]["ok"] and sess["ek_certificate"]["trust"] == "physical", sess["ek_certificate"]
        assert _tpm1(result) == "pass" and _verdict(result) == "met"
    else:
        assert not sess["ek_certificate"]["ok"] and _tpm1(result) != "pass" and _verdict(result) != "met"


# =====================================================================================================================
# KI-62 residual (E-210, D-105): RE-1's EKU chaining left a DICE layer CA without an EKU free to issue EK certificates.
# A CA whose certificate carries DICE evidence (TCG DICE's arc 2.23.133.5.4, Open DICE's 1.3.6.1.4.1.11129.2.1.24) holds
# a key that belongs to the firmware layer it certifies. Unless its EKU names tcg-kp-EKCertificate it now issues EK
# certificates only under Intel's own anchors (On-Die CA, DICE SubCA), and there with a warning. Every test_ki62_* test
# fails on 77a65b6 (evidence/fixes/ki62-dice-layer-ca/); test_control_* pass there on purpose. The tests named
# test_rk1_* and test_kill_rk2_* come from the independent review of af9327a (evidence/fixes/ki62-dice-layer-ca/review/):
# test_rk1_* fail on af9327a, each test_kill_rk2_* catches a planted fault that the first tests let through.
# =====================================================================================================================
DICE_UEID = x509.ObjectIdentifier("2.23.133.5.4.4")
DICE_MULTI_TCB_INFO = x509.ObjectIdentifier("2.23.133.5.4.5")
OPEN_DICE = x509.ObjectIdentifier("1.3.6.1.4.1.11129.2.1.24")
INTEL_DICE_SUBCA = INTEL_ODIE / "Intel_DICE_SubCA_CAID343_1_001.cer"
DCP_DICE_ROOT = INTEL_ODIE / "DCP_DICE_Global_RootCA.cer"


def _opaque(oid: x509.ObjectIdentifier) -> x509.UnrecognizedExtension:
    """An extension with that OID; its value is never read (TcbInfo's minimal encoding)."""
    return x509.UnrecognizedExtension(oid, bytes.fromhex("3003800100"))


def dice_layer_chain(*oids, layer_eku: list | None = None, devid_oids: tuple = ()):
    """Vendor root (physical anchor) -> DeviceID CA -> Layer1 CA, sent by the TPM. The Layer1 CA carries the DICE
    extensions `oids` (non-critical), the DeviceID CA `devid_oids`; neither has an EKU unless `layer_eku` gives one.
    Returns (root key, root, [Layer1 CA, DeviceID CA], Layer1 CA key)."""
    rk, rootc = root("Vendor DICE Root CA")
    dk, lk = ca_key(), ca_key()
    devid = make_cert("DeviceID", "Vendor DICE Root CA", dk.public_key(), rk, ca=True, key_usage=CA_KU,
                      extra=tuple((_opaque(o), False) for o in devid_oids))
    layer = make_cert("Layer1 CA", "DeviceID", lk.public_key(), dk, ca=True, key_usage=CA_KU, eku=layer_eku,
                      extra=tuple((_opaque(o), False) for o in oids))
    return rk, rootc, [layer, devid], lk


@pytest.fixture
def as_intel_dice(monkeypatch):
    """Make a test root count as Intel's DICE SubCA (Intel's key cannot sign test certificates). On code before E-210
    the table does not exist and nothing reads it."""
    keys = dict(getattr(ekcert, "INTEL_DICE_ANCHOR_KEYS", {}))
    monkeypatch.setattr(ekcert, "INTEL_DICE_ANCHOR_KEYS", keys, raising=False)

    def mark(key):
        keys[_spki_sha256(key.public_key() if isinstance(key, x509.Certificate) else key)] = "test root"
    return mark


@pytest.mark.parametrize("oids", [(DICE_TCB_INFO,), (DICE_UEID,), (DICE_MULTI_TCB_INFO,), (OPEN_DICE,),
                                  (x509.ObjectIdentifier("2.23.133.5.4.9"),), (DICE_UEID, DICE_TCB_INFO)],
                         ids=["tcbinfo", "ueid", "multitcbinfo", "open-dice", "another-dice-extension", "two"])
def test_ki62_a_dice_layer_ca_without_an_eku_cannot_issue(tmp_path, ek, oids):
    """The reviewer's RE-1 attack with the EKU left out: the layer CA's certificate says only that it is a CA, and its
    DICE evidence says whose key it is."""
    _, rootc, chain, lk = dice_layer_chain(*oids)
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "CN=Layer1 CA", "DICE layer CA", oids[0].dotted_string if len(oids) == 1 else "2.23.133.5.4.1",
                   "vendor-root"), res.problems


def test_ki62_a_dice_layer_ca_with_any_extended_key_usage_cannot_issue(tmp_path, ek):
    """anyExtendedKeyUsage restricts nothing (RFC 5280 4.2.1.12), so it does not say the CA issues EK certificates."""
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO, layer_eku=[ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE])
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "CN=Layer1 CA", "DICE layer CA"), res.problems


def test_ki62_a_dice_layer_ca_higher_up_the_path_counts_too(tmp_path, ek):
    """The DeviceID CA carries the DICE evidence and the CA it certified carries none: that CA's key was certified by a
    firmware layer, so it is no better."""
    _, rootc, chain, lk = dice_layer_chain(devid_oids=(DICE_UEID,))
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "CN=DeviceID", "DICE layer CA", "2.23.133.5.4.4"), res.problems


def test_ki62_a_stored_dice_layer_ca_is_judged_the_same(tmp_path, ek):
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO)
    st = physical_store(tmp_path, rootc)
    st.intermediates += chain
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, st)
    assert refused(res, "CN=Layer1 CA", "DICE layer CA"), res.problems


def test_ki62_a_pinned_non_strict_dice_layer_ca_cannot_issue(tmp_path, ek):
    st, ik, name = lenient_trust_set(tmp_path, extra=((TCB, False),))
    assert len(st.usable_lenient()) == 1 and st.usable_lenient()[0].dice == ("2.23.133.5.4.1",), st.skipped
    res = validate(ek_leaf(name, ek[0], ik), ek, st)
    assert refused(res, name, "DICE layer CA"), (res.chain, res.problems)


def test_ki62_e2e_an_ek_certificate_from_a_dice_layer_ca_never_gives_met(tmp_path):
    tpm = S.SimTPM(tmp_path)
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO)
    sess, result = _run_attestation(tmp_path, physical_store(tmp_path, rootc), tpm,
                                    ek_leaf("Layer1 CA", tpm.ek, lk).public_bytes(DER),
                                    [c.public_bytes(DER) for c in chain])
    assert not sess["ek_certificate"]["ok"]
    assert _tpm1(result) != "pass" and _verdict(result) != "met", (sess["ek_certificate"], _tpm1(result))


@pytest.mark.parametrize("anchor", ["on-die", "dice-subca"])
def test_ki62_a_dice_layer_ca_under_intels_own_anchors_issues_with_a_warning(tmp_path, ek, as_intel_on_die,
                                                                               as_intel_dice, anchor):
    """Intel's CSME runs only layers Intel signed, and TGOS already trusts Intel's on-die PTT CA (D-066). A Nova Lake
    PTT chain whose CSME DICE layer CAs carry a non-critical TcbInfo without an EKU (none is seen) must not fail here.
    A critical TcbInfo is refused by EK-5 under every anchor (test_control_ki62_a_critical_tcbinfo_...)."""
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO)
    (as_intel_on_die if anchor == "on-die" else as_intel_dice)(rootc)
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert accepted(res), res.problems
    assert any("CN=Layer1 CA" in w and "DICE layer CA" in w and "Intel's vendor-root" in w for w in res.warnings), \
        res.warnings


def test_ki62_a_pinned_non_strict_dice_layer_ca_under_intels_dice_anchor_issues_with_a_warning(tmp_path, ek,
                                                                                               as_intel_dice):
    st, ik, name = lenient_trust_set(tmp_path, extra=((TCB, False),))
    as_intel_dice(st.usable_lenient()[0].verified_by.public_key)
    res = validate(ek_leaf(name, ek[0], ik), ek, st)
    assert accepted(res), res.problems
    assert any("DICE layer CA" in w for w in res.warnings), res.warnings


def test_ki62_intels_dice_anchor_key_is_the_stored_subcas_and_not_the_dcp_roots():
    """The exemption is Intel's SubCA, by its key; the DCP DICE Global Root above it certifies other licensees too."""
    st = ekcert.TrustStore()
    st.add_dir(INTEL_ODIE, "physical")
    by_label = {a.label: a for a in st.anchors}
    subca, dcp = by_label["intel/" + INTEL_DICE_SUBCA.name], by_label["intel/" + DCP_DICE_ROOT.name]
    assert set(ekcert.INTEL_DICE_ANCHOR_KEYS) == {_spki_sha256(subca.public_key)}
    assert ekcert._intel_firmware_anchor(subca) and not ekcert._intel_firmware_anchor(dcp)
    others = [a for a in st.anchors if a is not subca and _spki_sha256(a.public_key) not in ekcert.INTEL_ON_DIE_ANCHOR_KEYS]
    assert others and not any(ekcert._intel_firmware_anchor(a) for a in others), [a.label for a in others]


def _stored_anchors():
    st = ekcert.TrustStore()
    st.add_dir(ROOTS / "physical", "physical")
    return st.anchors


@pytest.mark.parametrize("anchor_file", sorted(p.name for p in INTEL_ODIE.glob("*.cer")))
def test_kill_rk2_through_the_walk_only_intels_firmware_keys_exempt(tmp_path, ek, monkeypatch, anchor_file):
    """The walk itself, with each stored Intel anchor's real key hash and label: exempt for the three On-Die keys and
    the DICE SubCA, refused for the DCP DICE Global Root and the EPID EK root. Catches an exemption by label (review
    fault F10) and one that adds the DCP root's key in the walk only (F11b)."""
    stored = {a.label: a for a in _stored_anchors()}["intel/" + anchor_file]
    real_hash = ekcert._anchor_key_hash(stored)
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO)
    test_hash = _spki_sha256(rootc.public_key())
    original = ekcert._anchor_key_hash
    monkeypatch.setattr(ekcert, "_anchor_key_hash", lambda a: real_hash if original(a) == test_hash else original(a))
    f = tmp_path / "test-root.pem"
    f.write_bytes(rootc.public_bytes(PEM))
    st = ekcert.TrustStore()
    st.add_file(f, "physical", "intel/" + anchor_file)
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, st, chain)
    exempt = real_hash in ekcert.INTEL_ON_DIE_ANCHOR_KEYS or real_hash in ekcert.INTEL_DICE_ANCHOR_KEYS
    assert exempt == (anchor_file not in ("DCP_DICE_Global_RootCA.cer", "EKRootPublicKey.cer"))
    if exempt:
        assert accepted(res) and any("DICE layer CA" in w for w in res.warnings), (res.problems, res.warnings)
    else:
        assert refused(res, "DICE layer CA", anchor_file), res.problems


def test_kill_rk2_the_rule_holds_with_the_whole_stored_trust_set_loaded(tmp_path, ek):
    """The verifier always loads Intel's anchors. A rule that asks "is there an Intel anchor in the store?" instead of
    "does this chain end at one?" (review fault F20) would be switched off for every real store."""
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO)
    st = ekcert.TrustStore()
    st.add_dir(ROOTS / "physical", "physical")
    st.add_dir(ROOTS / "intermediates", "physical", as_intermediate=True)
    f = tmp_path / "extra-root.pem"
    f.write_bytes(rootc.public_bytes(PEM))
    st.add_file(f, "physical", "vendor-root")
    assert any(ekcert._intel_firmware_anchor(a) for a in st.anchors)
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, st, chain)
    assert refused(res, "CN=Layer1 CA", "DICE layer CA", "vendor-root"), res.problems


@pytest.mark.parametrize("oid", [DICE_TCB_INFO, DICE_UEID, OPEN_DICE], ids=["tcbinfo", "ueid", "open-dice"])
def test_kill_rk2_an_ek_certificate_that_carries_dice_evidence_is_still_accepted(tmp_path, ek, oid):
    """The rule judges the CAs, not the EK certificate: a DICE-based TPM's EK certificate may carry a UEID or TcbInfo
    (review fault F9 counted the leaf too)."""
    rk, rootc = root("Vendor TPM Root")
    ik = ca_key()
    issuing = make_cert("Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=CA_KU)
    leaf = ek_leaf("Issuing CA", ek[0], ik, extra=((_opaque(oid), False),))
    res = validate(leaf, ek, physical_store(tmp_path, rootc), [issuing])
    assert accepted(res), res.problems


def test_kill_rk2_the_problem_names_every_dice_layer_ca_of_the_path(tmp_path, ek):
    """Two DICE layer CAs in one path: the problem names both, with what makes each one (review fault F15 kept only
    the last)."""
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO, devid_oids=(DICE_UEID,))
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "CN=Layer1 CA (DICE evidence TcbInfo 2.23.133.5.4.1; no extended key usage)",
                   "CN=DeviceID (DICE evidence UEID 2.23.133.5.4.4; no extended key usage)", "each is a DICE layer CA",
                   "vendor-root"), res.problems


def test_kill_rk2_a_dice_layer_ca_whose_eku_names_the_ek_purpose_among_others_issues(tmp_path, ek):
    """The EK purpose next to DICE purposes is enough (review fault F18 wanted the EK purpose alone)."""
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO, layer_eku=[EK_EKU, DICE_KP_ECA])
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert accepted(res), res.problems
    assert not any("DICE" in w for w in res.warnings), res.warnings


@pytest.mark.parametrize("purposes", [[DICE_KP_ECA, ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE],
                                      [x509.ObjectIdentifier("2.23.133.5.4.100.8"), DICE_KP_ECA,
                                       ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE]],
                         ids=["eca+any", "attestinit+eca+any"])
def test_rk1_a_ca_whose_eku_names_a_dice_purpose_and_any_eku_cannot_issue(tmp_path, ek, purposes):
    """Review RK-1: no DICE extension, but the EKU says outright that this is a DICE Embedded CA; anyExtendedKeyUsage
    let it past RE-1."""
    _, rootc, chain, lk = dice_layer_chain(layer_eku=purposes)
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert refused(res, "CN=Layer1 CA", "DICE layer CA", "tcg-dice-kp-eca 2.23.133.5.4.100.12",
                   "an extended key usage without tcg-kp-EKCertificate"), (res.ok, res.trust, res.problems)


def test_control_ki62_a_critical_tcbinfo_is_refused_under_intels_anchor_too(tmp_path, ek, as_intel_dice):
    """Review RK-4: the exemption covers DICE extensions marked non-critical only; a critical TcbInfo is an unknown
    critical extension (EK-5) under every anchor. Fails closed."""
    rk, rootc = root("Vendor DICE Root CA")
    dk, lk = ca_key(), ca_key()
    devid = make_cert("DeviceID", "Vendor DICE Root CA", dk.public_key(), rk, ca=True, key_usage=CA_KU)
    layer = make_cert("Layer1 CA", "DeviceID", lk.public_key(), dk, ca=True, key_usage=CA_KU,
                      extra=((_opaque(DICE_TCB_INFO), True),))
    as_intel_dice(rootc)
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), [layer, devid])
    assert refused(res, "unknown critical extension 2.23.133.5.4.1"), res.problems


def test_control_ki62_a_dice_free_twin_of_a_dice_layer_ca_gets_nowhere(tmp_path, ek):
    """Review: the firmware that holds the layer key also sends a copy of its CA certificate without the DICE
    evidence, self-signed or signed with its own key under the DeviceID's name. Neither reaches an anchor."""
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO)
    for twin in (make_cert("Layer1 CA", "Layer1 CA", lk.public_key(), lk, ca=True, key_usage=CA_KU),
                 make_cert("Layer1 CA", "DeviceID", lk.public_key(), lk, ca=True, key_usage=CA_KU)):
        res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), [twin] + chain)
        assert not res.ok and res.trust == "untrusted", res.problems


def test_control_ki62_a_dice_layer_ca_that_names_the_ek_purpose_issues(tmp_path, ek):
    """Whoever made the hierarchy said this CA issues EK certificates (a DICE-based TPM may do so)."""
    _, rootc, chain, lk = dice_layer_chain(DICE_TCB_INFO, layer_eku=[EK_EKU])
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert accepted(res), res.problems
    assert not any("DICE" in w for w in res.warnings), res.warnings


def test_control_ki62_residual_a_ca_without_an_eku_or_a_dice_extension_still_issues(tmp_path, ek):
    """NOT closed (D-105): a CA with neither an EKU nor DICE evidence looks like any EK issuing CA. None of the 54
    stored anchors has an EKU, nor do 142 stored intermediates (135 strict, 7 non-strict). Whoever holds a DeviceID key
    may also sign the next layer's CA certificate without DICE evidence; if the DeviceID certificate carries none
    either, nothing in the path is marked (the review's note). If this test starts to fail, update D-105 and KI-62."""
    _, rootc, chain, lk = dice_layer_chain()
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert accepted(res), res.problems


@pytest.mark.parametrize("oid", ["2.23.133.5.40.1", "2.23.133.5.4", "2.23.133.5.1", "1.3.6.1.4.1.11129.2.1.240",
                                 "1.3.6.1.4.1.11129.2.1.2", "1.3.6.1.4.1.311.21.43"])
def test_control_ki62_other_extensions_do_not_make_a_dice_layer_ca(tmp_path, ek, oid):
    """Neighbours of the two DICE arcs (a longer number at the same level, the arc itself, a sibling) and Microsoft's
    extension that stored CAs carry."""
    _, rootc, chain, lk = dice_layer_chain(x509.ObjectIdentifier(oid))
    res = validate(ek_leaf("Layer1 CA", ek[0], lk), ek, physical_store(tmp_path, rootc), chain)
    assert accepted(res), res.problems


def test_control_ki62_no_stored_certificate_carries_a_dice_extension():
    """Why the rule changes no stored path: no anchor, intermediate or vector certificate carries an extension in either
    DICE arc, the Intel DICE certificates included."""
    files = [p for p in sorted(ROOTS.glob("**/*")) if p.suffix.lower() in (".pem", ".crt", ".cer", ".der")]
    files += sorted((Path(__file__).parent / "vectors").glob("*/ek-rsa-cert.der"))
    files += sorted((Path(__file__).parent / "vectors").glob("lab-swtpm-ca-*.pem"))
    found = {}
    for p in files:
        data = p.read_bytes()
        ders = ([c.public_bytes(DER) for c in ekcert.load_pem_certificates(data)] if b"-----BEGIN" in data
                else [data])
        for der in ders:
            _, c0, _, _ = ekcert._der_element(der, 0)
            _, _, _, tbs_end = ekcert._der_element(der, c0)
            for oid, _critical, _value in ekcert._extension_list(der[c0:tbs_end]):
                if oid.startswith("2.23.133.5.4.") or oid == "1.3.6.1.4.1.11129.2.1.24":
                    found.setdefault(p.name, oid)
    assert len(files) > 390 and INTEL_DICE_SUBCA in files and DCP_DICE_ROOT in files
    assert found == {}, found


# === KI-91 (final review of 0.1.8, A-3): a leaf keyUsage with a bit set in the BIT STRING's unused region ===============
# Before the fix (dev a4c3921 and 0.1.8) such a leaf was "extensions unreadable" and TPM-1 failed. Now every set bit of the
# EK certificate's own keyUsage counts as set, so a stray bit can only add keyCertSign or cRLSign, which refuse; CAs keep the
# strict reading. Raw keyUsage values through an UnrecognizedExtension with the keyUsage OID, critical as a profile has it.
OID_KU = x509.ObjectIdentifier("2.5.29.15")


def raw_ku(hex_value: str) -> tuple:
    return ((x509.UnrecognizedExtension(OID_KU, bytes.fromhex(hex_value)), True),)


def test_ki91_a_leaf_keyusage_with_a_set_unused_bit_is_read_bit_by_bit(tmp_path, ek):
    """03 02 07 20: keyEncipherment, but the count says 7 unused bits (the final review's example)."""
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, key_usage=None, extra=raw_ku("03020720"))
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert accepted(res) and res.trust == "physical", (res.problems, res.warnings)


@pytest.mark.parametrize("value, why", [("03020704", "keyCertSign"), ("03020702", "cRLSign"),
                                        ("03020726", "keyCertSign and cRLSign")])
def test_ki91_a_set_unused_bit_still_refuses_a_signing_leaf(tmp_path, ek, value, why):
    """The bit in the unused region is keyCertSign (0x04) or cRLSign (0x02): counted, so refused."""
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, key_usage=None, extra=raw_ku(value))
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert refused(res, why) and not any("unreadable" in p for p in res.problems), (res.problems, res.warnings)


def test_control_ki91_a_strict_leaf_keyusage_is_read_as_before(tmp_path, ek):
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, key_usage=None, extra=raw_ku("03020520"))
    assert accepted(validate(leaf, ek, physical_store(tmp_path, rootc)))


def test_control_ki91_an_intermediate_keeps_the_strict_reading(tmp_path, ek):
    """03 02 01 07: keyCertSign, cRLSign and bit 7, which the count marks unused. A CA's keyUsage stays strict."""
    rk, rootc = root()
    ik = ca_key()
    inter = make_cert("Vendor Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=None,
                      extra=raw_ku("03020107"))
    leaf = ek_leaf("Vendor Issuing CA", ek[0], ik)
    res = validate(leaf, ek, physical_store(tmp_path, rootc), chain=[inter])
    assert not res.ok and res.trust != "physical", (res.problems, res.warnings)
    assert any("Vendor Issuing CA" in p and "marks as unused" in p for p in res.problems), (res.problems, res.warnings)


def test_ki91_the_parser_reads_every_set_bit_only_when_asked():
    assert ekcert._key_usage(bytes.fromhex("03020520")) == frozenset({2})
    with pytest.raises(ValueError, match="marks as unused"):
        ekcert._key_usage(bytes.fromhex("03020720"))
    assert ekcert._key_usage(bytes.fromhex("03020720"), every_set_bit=True) == frozenset({2})
    assert ekcert._key_usage(bytes.fromhex("03020704"), every_set_bit=True) == frozenset({5})
    assert ekcert._key_usage(bytes.fromhex("0303070080"), every_set_bit=True) == frozenset({8})   # decipherOnly
