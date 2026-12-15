"""Audit EK (EK certificate validation, TPM-1). Proof tests: each EK-n test asserts the SECURE behaviour, so it FAILS on
the current code because of the finding. Controls (prefix test_control_) pass on the current code and show that the
harness reaches the outcome a genuine certificate gets.

Run from the repository root:
    PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/proof-tests/ekcert/   (from the repository root)
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import sys
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

REPO = Path(__file__).resolve().parents[4]
sys.dont_write_bytecode = True   # importing the repo's test helpers must not write into tests/__pycache__
sys.path.insert(0, str(REPO / "tests"))

from test_ima_seal import (MOK_NAMES, VEC, WK, SimTPM, _public_area, protected_boot,  # noqa: E402
                           protected_runtime)

from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.tpm import structures as s  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

NOW = dt.datetime.now(dt.timezone.utc)
EK_EKU = x509.ObjectIdentifier("2.23.133.8.1")
DER = serialization.Encoding.DER
PEM = serialization.Encoding.PEM


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _tpm_san(model: str = "tgos-sim") -> x509.SubjectAlternativeName:
    return x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:494E5443"),
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), model),
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00010000")]))])


def make_cert(subject: str, issuer: str, pub, signer, *, ca: bool | None = None, pathlen: int | None = None,
              eku: list | None = None, ku: x509.KeyUsage | None = None, san: bool = False,
              not_before: dt.datetime | None = None, not_after: dt.datetime | None = None) -> x509.Certificate:
    b = (x509.CertificateBuilder().subject_name(_name(subject) if subject else x509.Name([]))
         .issuer_name(_name(issuer)).public_key(pub).serial_number(x509.random_serial_number())
         .not_valid_before(not_before or NOW - dt.timedelta(days=1))
         .not_valid_after(not_after or NOW + dt.timedelta(days=3650)))
    if ca is not None:
        b = b.add_extension(x509.BasicConstraints(ca=ca, path_length=pathlen), critical=True)
    if eku:
        b = b.add_extension(x509.ExtendedKeyUsage(eku), critical=False)
    if ku is not None:
        b = b.add_extension(ku, critical=True)
    if san:
        b = b.add_extension(_tpm_san(), critical=True)
    return b.sign(signer, hashes.SHA256())


def ku(cert_sign: bool, digital_signature: bool = True, key_encipherment: bool = False) -> x509.KeyUsage:
    return x509.KeyUsage(digital_signature=digital_signature, content_commitment=False,
                         key_encipherment=key_encipherment, data_encipherment=False, key_agreement=False,
                         key_cert_sign=cert_sign, crl_sign=cert_sign, encipher_only=False, decipher_only=False)


def physical_store(tmp_path: Path, root: x509.Certificate, label: str = "vendor-root") -> ekcert.TrustStore:
    p = tmp_path / f"{label}.pem"
    p.write_bytes(root.public_bytes(PEM))
    st = ekcert.TrustStore()
    st.add_file(p, "physical", label)
    return st


def rsa_ek():
    key = rsa.generate_private_key(65537, 2048)
    return key, s.parse_public(_public_area(key, True))


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


# =====================================================================================================================
# EK-1: the leaf's purpose is never enforced. A certificate whose EKU names another purpose (TLS client, DICE alias,
# device identity), that carries no TPM SAN, or that is itself a CA, is accepted as an EK certificate when it chains
# to a physical anchor. The physical set holds general device-identity CAs (DCP DICE Global Root CA, Intel DICE SubCA,
# Microsoft Pluton Root CA 2021, AMD Root CA R4, Infineon OPTIGA roots): any key certified under them whose private
# part the PC's owner can use (a DICE alias key handed to owner-loadable firmware, a secure element that does ECDH or
# RSA decryption) then runs as the "EK" of a software TPM and gets TPM-1 PASS / `met`.
# =====================================================================================================================
def dice_like_chain(ek_public):
    """Stand-in for a vendor DICE hierarchy: root (physical anchor) -> DeviceID CA (sent as ek_chain) -> alias leaf
    for a key the attacker holds, with the purposes such a leaf really carries (TLS client auth), no TPM SAN."""
    rk = ec.generate_private_key(ec.SECP384R1())
    root = make_cert("Vendor DICE Root CA", "Vendor DICE Root CA", rk.public_key(), rk, ca=True, ku=ku(True))
    dk = ec.generate_private_key(ec.SECP384R1())
    devid = make_cert("DeviceID", "Vendor DICE Root CA", dk.public_key(), rk, ca=True, ku=ku(True))
    alias = make_cert("Alias", "DeviceID", ek_public, dk, ca=False, ku=ku(False),
                      eku=[ExtendedKeyUsageOID.CLIENT_AUTH, ExtendedKeyUsageOID.SERVER_AUTH])
    return root, devid, alias


def test_ek1_an_eku_without_the_ek_purpose_is_not_an_ek_certificate(tmp_path):
    key, area = rsa_ek()
    root, devid, alias = dice_like_chain(key.public_key())
    res = ekcert.validate_ek_certificate(alias.public_bytes(DER), area, physical_store(tmp_path, root),
                                         extra_intermediates=[devid.public_bytes(DER)])
    # RFC 5280 4.2.1.12: with an EKU present the key may be used only for the purposes it lists.
    assert not (res.ok and res.trust == "physical"), (res.ok, res.trust, res.problems, res.warnings)


def test_ek1_a_ca_certificate_is_not_an_ek_certificate(tmp_path):
    """The leaf is a CA (cA=TRUE, keyCertSign), e.g. a DICE DeviceID/ECA or a per-chip issuing CA, with the EK EKU
    even present. An EK is a decryption key; a CA key is a signing key."""
    rk = rsa.generate_private_key(65537, 2048)
    root = make_cert("Vendor Root", "Vendor Root", rk.public_key(), rk, ca=True, ku=ku(True))
    key, area = rsa_ek()
    leaf = make_cert("Per-chip CA", "Vendor Root", key.public_key(), rk, ca=True, ku=ku(True), eku=[EK_EKU])
    res = ekcert.validate_ek_certificate(leaf.public_bytes(DER), area, physical_store(tmp_path, root))
    assert not (res.ok and res.trust == "physical"), (res.ok, res.trust, res.problems, res.warnings)


def _run_attestation(tmp_path: Path, trust: ekcert.TrustStore, tpm: SimTPM, ek_cert: bytes, chain: list[bytes]):
    """The real Verifier end to end: session, credential activation by the holder of the EK private key, a quote over
    an honest sealed Protected Gaming Mode boot, appraisal. Returns (session answer, result or None)."""
    v = Verifier(trust, WK, tmp_path / "state", qualified_signer="report")
    sess = v.create_session({"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public),
                             "ek_certificate": _b64(ek_cert), "ek_chain": [_b64(c) for c in chain]})
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    msg, sig = tpm.quote(derive_nonce(sess["session_id"], secret), pcrs, QUOTE_PCRS)
    runtime = dict(protected_runtime(body), virtualization="none")
    ev = Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=ek_cert,
                  ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: pcrs[p] for p in QUOTE_PCRS}}, event_log=log_bytes,
                  uefi_variables={n: (VEC / "fc45-generic" / "mok" / n).read_bytes() for n in MOK_NAMES},
                  runtime=runtime, ima_log=ima_bytes)
    result = v.appraise(sess["session_id"], json.loads(ev.to_json()))["result"]
    return sess, result


def _verdict(result: dict) -> str:
    return result["verdicts"]["eac_linux_v2_platform_requirements"]["state"]


def _tpm1(result: dict) -> dict:
    return next(c for c in result["checks"] if c["id"] == "TPM-1")


def test_control_a_genuine_ek_profile_under_a_physical_anchor_is_met(tmp_path):
    """Control (passes today): the same harness with a proper EK certificate (EK EKU, TPM SAN, not a CA) reaches
    `met` with TPM-1 PASS, so the EK-1 e2e test below differs only in the leaf's profile."""
    tpm = SimTPM(tmp_path)
    rk = ec.generate_private_key(ec.SECP384R1())
    root = make_cert("Vendor TPM Root", "Vendor TPM Root", rk.public_key(), rk, ca=True, ku=ku(True))
    leaf = make_cert("", "Vendor TPM Root", tpm.ek.public_key(), rk, ca=False, eku=[EK_EKU], san=True,
                     ku=ku(False, digital_signature=False, key_encipherment=True))
    sess, result = _run_attestation(tmp_path, physical_store(tmp_path, root), tpm, leaf.public_bytes(DER), [])
    assert sess["ek_certificate"]["ok"] and sess["ek_certificate"]["trust"] == "physical"
    assert _tpm1(result)["status"] == "pass" and _verdict(result) == "met", [
        (c["id"], c["status"]) for c in result["checks"] if c["status"] != "pass"]


def test_ek1_e2e_a_dice_alias_style_certificate_never_gives_met(tmp_path):
    """Attack through the real verifier: the attacker's software TPM uses, as its EK, a key it holds that a physical
    anchor's hierarchy certified for another purpose (here a DICE alias / TLS client certificate). Secure outcome:
    TPM-1 is not PASS and the verdict is not `met`."""
    tpm = SimTPM(tmp_path)
    root, devid, alias = dice_like_chain(tpm.ek.public_key())
    sess, result = _run_attestation(tmp_path, physical_store(tmp_path, root), tpm, alias.public_bytes(DER),
                                    [devid.public_bytes(DER)])
    assert _tpm1(result)["status"] != "pass" and _verdict(result) != "met", (
        sess["ek_certificate"], _tpm1(result)["status"], _verdict(result), result["platform"]["tpm_trust"])


# =====================================================================================================================
# EK-2: an intermediate from the store or from the TPM is used outside its validity period. Anchors and pinned
# non-strict intermediates are checked (ekcert.py:597-598, 613-616); a strictly parsed intermediate never is.
# =====================================================================================================================
@pytest.mark.parametrize("when", ["expired", "not-yet-valid"])
def test_ek2_an_intermediate_outside_its_validity_period_is_not_trusted(tmp_path, when):
    rk = rsa.generate_private_key(65537, 2048)
    root = make_cert("Vendor Root", "Vendor Root", rk.public_key(), rk, ca=True, ku=ku(True))
    ik = rsa.generate_private_key(65537, 2048)
    window = ((NOW - dt.timedelta(days=4000), NOW - dt.timedelta(days=30)) if when == "expired"
              else (NOW + dt.timedelta(days=30), NOW + dt.timedelta(days=4000)))
    inter = make_cert("Vendor Issuing CA", "Vendor Root", ik.public_key(), rk, ca=True, ku=ku(True),
                      not_before=window[0], not_after=window[1])
    key, area = rsa_ek()
    leaf = make_cert("", "Vendor Issuing CA", key.public_key(), ik, ca=False, eku=[EK_EKU], san=True)
    res = ekcert.validate_ek_certificate(leaf.public_bytes(DER), area, physical_store(tmp_path, root),
                                         extra_intermediates=[inter.public_bytes(DER)])
    assert not res.ok and res.trust == "untrusted", (res.ok, res.trust, res.problems)


# =====================================================================================================================
# EK-3: CA constraints of intermediates are not enforced: pathLenConstraint and keyUsage keyCertSign.
# =====================================================================================================================
def test_ek3_path_length_constraint_is_enforced(tmp_path):
    rk = rsa.generate_private_key(65537, 2048)
    root = make_cert("Vendor Root", "Vendor Root", rk.public_key(), rk, ca=True, ku=ku(True))
    ik = rsa.generate_private_key(65537, 2048)
    inter = make_cert("Issuing CA pathlen 0", "Vendor Root", ik.public_key(), rk, ca=True, pathlen=0, ku=ku(True))
    sk = rsa.generate_private_key(65537, 2048)
    sub = make_cert("Sub CA", "Issuing CA pathlen 0", sk.public_key(), ik, ca=True, ku=ku(True))   # forbidden
    key, area = rsa_ek()
    leaf = make_cert("", "Sub CA", key.public_key(), sk, ca=False, eku=[EK_EKU], san=True)
    res = ekcert.validate_ek_certificate(leaf.public_bytes(DER), area, physical_store(tmp_path, root),
                                         extra_intermediates=[sub.public_bytes(DER), inter.public_bytes(DER)])
    assert not res.ok and res.trust == "untrusted", (res.ok, res.trust, res.chain, res.problems)


def test_ek3_an_intermediate_without_keycertsign_cannot_issue(tmp_path):
    rk = rsa.generate_private_key(65537, 2048)
    root = make_cert("Vendor Root", "Vendor Root", rk.public_key(), rk, ca=True, ku=ku(True))
    ik = rsa.generate_private_key(65537, 2048)
    inter = make_cert("Signing-only key", "Vendor Root", ik.public_key(), rk, ca=True, ku=ku(False))
    key, area = rsa_ek()
    leaf = make_cert("", "Signing-only key", key.public_key(), ik, ca=False, eku=[EK_EKU], san=True)
    res = ekcert.validate_ek_certificate(leaf.public_bytes(DER), area, physical_store(tmp_path, root),
                                         extra_intermediates=[inter.public_bytes(DER)])
    assert not res.ok and res.trust == "untrusted", (res.ok, res.trust, res.problems)


# =====================================================================================================================
# EK-4 (robustness): an unsigned attacker certificate with a malformed SAN or EKU makes validate_ek_certificate raise
# IndexError/ValueError out of the lenient TBS readers (ekcert.py:496-506, 485-487, 514-515) before any signature is
# checked; create_session leaks it as an exception that is not a VerifierError (HTTP 500 instead of a refusal or an
# `untrusted` result).
# =====================================================================================================================
def _raw_ext_cert(oid: str, value: bytes, pub) -> bytes:
    """A certificate with an arbitrary extension value, built by patching a placeholder extension's bytes and
    re-signing nothing (the verifier reads extensions before any signature check)."""
    k = rsa.generate_private_key(65537, 2048)
    marker = b"\x04" + bytes([len(value)]) + b"\xAA" * len(value)
    cert = (x509.CertificateBuilder().subject_name(_name("x")).issuer_name(_name("nobody"))
            .public_key(pub).serial_number(7).not_valid_before(NOW - dt.timedelta(days=1))
            .not_valid_after(NOW + dt.timedelta(days=1))
            .add_extension(x509.UnrecognizedExtension(x509.ObjectIdentifier(oid), b"\xAA" * len(value)), critical=False)
            .sign(k, hashes.SHA256())).public_bytes(DER)
    assert cert.count(marker) == 1
    return cert.replace(marker, b"\x04" + bytes([len(value)]) + value)


@pytest.mark.parametrize("oid,value", [
    # SAN: directoryName whose AttributeTypeAndValue has only the type (no value)
    ("2.5.29.17", bytes.fromhex("3009a4073005310330010600")),
    # SAN: directoryName with an empty OID
    ("2.5.29.17", bytes.fromhex("300ba409300731053003060000")),
    # EKU: SEQUENCE holding an empty OID
    ("2.5.29.37", bytes.fromhex("30020600")),
])
def test_ek4_malformed_extensions_give_a_result_not_an_exception(oid, value):
    key, area = rsa_ek()
    der = _raw_ext_cert(oid, value, key.public_key())
    try:
        res = ekcert.validate_ek_certificate(der, area, ekcert.TrustStore())
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"validate_ek_certificate raised {type(exc).__name__}: {exc}")
    assert not res.ok and res.trust == "untrusted"


def test_ek4_create_session_refuses_rather_than_raising_an_internal_error(tmp_path):
    """The same input through Verifier.create_session: today it leaks IndexError (the HTTP front end answers 500 and
    audits an 'error'); a refusal is a VerifierError, or the session states an untrusted EK."""
    from tgos.verifier.service import VerifierError
    tpm = SimTPM(tmp_path)
    der = _raw_ext_cert("2.5.29.17", bytes.fromhex("3009a4073005310330010600"), tpm.ek.public_key())
    v = Verifier(ekcert.TrustStore(), WK, tmp_path / "state")
    try:
        sess = v.create_session({"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public),
                                 "ek_certificate": _b64(der)})
    except VerifierError:
        return
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"create_session raised {type(exc).__name__}: {exc}")
    assert not sess["ek_certificate"]["ok"]


# =====================================================================================================================
# EK-5: unrecognised critical extensions are ignored (RFC 5280 4.2: a certificate with one MUST be rejected). TCG DICE
# certificates mark DiceTcbInfo (2.23.133.5.4.1, the firmware measurements and SVN of the layer whose key is certified)
# critical precisely so that a relying party that does not evaluate it refuses the certificate.
# =====================================================================================================================
@pytest.mark.parametrize("where", ["leaf", "intermediate"])
def test_ek5_an_unknown_critical_extension_is_refused(tmp_path, where):
    tcb = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.23.133.5.4.1"), bytes.fromhex("3003800100"))
    rk = rsa.generate_private_key(65537, 2048)
    root = make_cert("Vendor Root", "Vendor Root", rk.public_key(), rk, ca=True, ku=ku(True))
    ik = rsa.generate_private_key(65537, 2048)
    ib = (x509.CertificateBuilder().subject_name(_name("Layer CA")).issuer_name(_name("Vendor Root"))
          .public_key(ik.public_key()).serial_number(3).not_valid_before(NOW - dt.timedelta(days=1))
          .not_valid_after(NOW + dt.timedelta(days=365))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(ku(True), critical=True))
    if where == "intermediate":
        ib = ib.add_extension(tcb, critical=True)
    inter = ib.sign(rk, hashes.SHA256())
    key, area = rsa_ek()
    lb = (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(_name("Layer CA"))
          .public_key(key.public_key()).serial_number(4).not_valid_before(NOW - dt.timedelta(days=1))
          .not_valid_after(NOW + dt.timedelta(days=365))
          .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
          .add_extension(x509.ExtendedKeyUsage([EK_EKU]), critical=False)
          .add_extension(_tpm_san(), critical=True))
    if where == "leaf":
        lb = lb.add_extension(tcb, critical=True)
    leaf = lb.sign(ik, hashes.SHA256())
    res = ekcert.validate_ek_certificate(leaf.public_bytes(DER), area, physical_store(tmp_path, root),
                                         extra_intermediates=[inter.public_bytes(DER)])
    assert not (res.ok and res.trust == "physical"), (res.ok, res.trust, res.problems, res.warnings)
