"""Audit of 2026-12-15, findings EK-1 to EK-5 (src/tgos/tpm/ekcert.py): the EK certificate's purpose, the validity
periods and CA constraints of intermediates, malformed extensions, and unknown critical extensions. Record:
evidence/audit-2026-12-15/fixes/ekcert.md. Ported from the auditor's proof tests
(evidence/audit-2026-12-15/proof-tests/ekcert/test_ek_audit.py).

Every certificate here is built in code with throw-away keys; nothing is a real TPM's certificate. Tests whose name
starts with test_control_ pass on the old code on purpose: they show that honest inputs keep their result. Every other
test fails on the old code (evidence/audit-2026-12-15/fixes/ekcert-tests-on-old.txt).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import random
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
                      extra: tuple = ()):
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
         .public_key(ik.public_key()).serial_number(2).not_valid_before(NOW - dt.timedelta(days=1))
         .not_valid_after(NOW + dt.timedelta(days=3650))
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
    lambda pub: _raw_ext_cert("2.5.29.15", bytes.fromhex("03020187"), pub),
    _duplicate_eku_cert,
], ids=["san-no-value", "san-empty-oid", "eku-empty-oid", "eku-not-an-oid", "bc-empty-boolean", "bc-negative-pathlen",
        "ku-unused-bit-set", "eku-twice"])
def test_ek4_malformed_extensions_give_a_result_not_an_exception(ek, make):
    der = make(ek[0].public_key())
    try:
        res = ekcert.validate_ek_certificate(der, ek[1], ekcert.TrustStore())
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"validate_ek_certificate raised {type(exc).__name__}: {exc}")
    assert refused(res, "unreadable"), res.problems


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
