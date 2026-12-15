"""Independent review of the EK-1..EK-5 fix (src/tgos/tpm/ekcert.py, commits daf1dcd, bf78d36).

Run from the review tree:
    PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/review/ekcert/
Each test asserts the SECURE or EXPECTED outcome; a failing test is a finding. Tests named test_ok_* are controls that
show the attack harness works (they pass).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.x509.oid import ExtendedKeyUsageOID

import test_ima_seal as S
import test_audit_ekcert as A
from tgos.tpm import ekcert
from test_audit_ekcert import ek  # noqa: F401  (module-scoped fixture)

REVIEW = Path(".").resolve()
DICE_KP_ECA = x509.ObjectIdentifier("2.23.133.5.4.100.12")     # tcg-dice-kp-eca (TCG DICE Certificate Profiles)
TCB_INFO = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.23.133.5.4.1"), bytes.fromhex("3003800100"))


# ---------------------------------------------------------------------------------------------------------------------
# RE-1: no EKU chaining. A DICE Embedded-CA (ECA) certificate - cA=TRUE, keyCertSign, EKU tcg-dice-kp-eca only, its
# TcbInfo NOT marked critical - whose key is held by the (possibly owner-chosen) firmware layer it certifies, can issue
# a perfect-looking EK certificate for any key. The new leaf rules see only the leaf; EK-5 refuses the ECA only if the
# issuer marked TcbInfo critical. The physical set holds DICE anchors (intel/DCP_DICE_Global_RootCA.cer,
# intel/Intel_DICE_SubCA_CAID343_1_001.cer).
# ---------------------------------------------------------------------------------------------------------------------
def _dice_eca_chain(ek_public, tcb_critical: bool):
    rk, rootc = A.root("Vendor DICE Root CA")
    dk, ek_ca = A.ca_key(), A.ca_key()
    devid = A.make_cert("DeviceID", "Vendor DICE Root CA", dk.public_key(), rk, ca=True, key_usage=A.CA_KU)
    eca = A.make_cert("Layer1 ECA", "DeviceID", ek_ca.public_key(), dk, ca=True, key_usage=A.CA_KU,
                      eku=[DICE_KP_ECA], extra=((TCB_INFO, tcb_critical),))
    return rootc, devid, eca, ek_ca


def test_re1_a_dice_eca_that_is_not_an_ek_ca_cannot_issue_a_physical_ek_certificate(tmp_path, ek):
    rootc, devid, eca, ek_ca = _dice_eca_chain(ek[0].public_key(), tcb_critical=False)
    leaf = A.ek_leaf("Layer1 ECA", ek[0], ek_ca)            # made by the holder of the ECA key: EK EKU, TPM SAN
    res = A.validate(leaf, ek, A.physical_store(tmp_path, rootc), [eca, devid])
    assert not res.ok and res.trust != "physical", (res.ok, res.trust, res.chain, res.problems)


def test_re1_e2e_dice_eca_issued_ek_gives_met(tmp_path):
    """The same through the real Verifier: TPM-1 and the EAC verdict."""
    tpm = S.SimTPM(tmp_path)
    rootc, devid, eca, ek_ca = _dice_eca_chain(tpm.ek.public_key(), tcb_critical=False)
    leaf = A.ek_leaf("Layer1 ECA", tpm.ek, ek_ca)
    sess, result = A._run_attestation(tmp_path, A.physical_store(tmp_path, rootc), tpm, leaf.public_bytes(A.DER),
                                      [eca.public_bytes(A.DER), devid.public_bytes(A.DER)])
    assert A._verdict(result) != "met", (sess["ek_certificate"], A._tpm1(result), A._verdict(result))


def test_ok_re1_control_a_critical_tcbinfo_in_the_eca_is_refused(tmp_path, ek):
    rootc, devid, eca, ek_ca = _dice_eca_chain(ek[0].public_key(), tcb_critical=True)
    res = A.validate(A.ek_leaf("Layer1 ECA", ek[0], ek_ca), ek, A.physical_store(tmp_path, rootc), [eca, devid])
    assert A.refused(res, "unknown critical extension")


# ---------------------------------------------------------------------------------------------------------------------
# RE-2: "a TCG subjectAltName naming a TPM maker" (record, code comment and warning text) is any non-empty
# 2.23.133.2.1 value; the value is not checked against TPM_MANUFACTURERS.
# ---------------------------------------------------------------------------------------------------------------------
def test_re2_a_san_whose_manufacturer_is_no_tpm_maker_does_not_replace_the_ek_eku(tmp_path, ek):
    rk, rootc = A.root()
    san = x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
        x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "not a TPM maker")]))])
    leaf = A.make_cert("", "Vendor TPM Root", ek[0].public_key(), rk, ca=False, key_usage=A.EK_KU,
                       extra=((san, True),))
    res = A.validate(leaf, ek, A.physical_store(tmp_path, rootc))
    assert not res.ok, (res.ok, res.trust, res.manufacturer, res.warnings)


# ---------------------------------------------------------------------------------------------------------------------
# RE-3: the changed helper of tests/test_round4_protocol.py now filters every problem that starts with "EK certificate",
# which includes the last-resort handler's "EK certificate could not be checked: ..." and "EK certificate extensions
# unreadable". Three asserts there (lines 192, 208, 211) check only chain_problems(res) == [], so a walk that crashes
# would pass them.
# ---------------------------------------------------------------------------------------------------------------------
def test_re3_the_round4_filter_does_not_hide_a_crash():
    import test_round4_protocol as R
    crashed = ekcert.EKCertResult(problems=["EK certificate could not be checked: RuntimeError: boom"])
    unreadable = ekcert.EKCertResult(problems=["EK certificate extensions unreadable: extension 2.5.29.37 appears twice"])
    assert R.chain_problems(crashed) != [] and R.chain_problems(unreadable) != []


# ---------------------------------------------------------------------------------------------------------------------
# RE-4: clock policy. An EK certificate outside its dates is a warning ("TPMs often outlive EK certificate dates"), but an
# intermediate that was valid when it issued that EK certificate and expired later is now fatal. Shown with synthetic
# certificates and with the stored IFX_TPM_EK_Intermediate_CA_02 (valid to 2026-12-21, six days after this review).
# ---------------------------------------------------------------------------------------------------------------------
def _aged_chain(ek, leaf_expired: bool, inter_expired: bool):
    now = A.NOW
    rk, rootc = A.root()
    ik = A.ca_key()
    i_window = (now - dt.timedelta(days=7000), now - dt.timedelta(days=30) if inter_expired else now + dt.timedelta(days=99))
    inter = A.make_cert("Old Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=A.CA_KU,
                        not_before=i_window[0], not_after=i_window[1])
    leaf = A.ek_leaf("Old Issuing CA", ek[0], ik, not_before=now - dt.timedelta(days=5000),
                     not_after=now - dt.timedelta(days=60) if leaf_expired else now + dt.timedelta(days=99))
    return rootc, inter, leaf


def test_ok_re4_an_expired_ek_certificate_is_only_a_warning(tmp_path, ek):
    rootc, inter, leaf = _aged_chain(ek, leaf_expired=True, inter_expired=False)
    res = A.validate(leaf, ek, A.physical_store(tmp_path, rootc), [inter])
    assert A.accepted(res) and any("validity period" in w for w in res.warnings)


def test_re4_an_intermediate_that_expired_after_issuing_the_ek_certificate_is_treated_like_the_ek_certificate(tmp_path, ek):
    rootc, inter, leaf = _aged_chain(ek, leaf_expired=False, inter_expired=True)
    res = A.validate(leaf, ek, A.physical_store(tmp_path, rootc), [inter])
    assert res.ok, res.problems


def test_re4_info_the_stored_infineon_intermediate_02_expires_on_2026_12_21():
    cert = ekcert.load_certificate((REVIEW / "data/tpm-roots/intermediates/infineon/IFX_TPM_EK_Intermediate_CA_02.crt")
                                   .read_bytes())
    before = ekcert._strict_issuer_problems(cert, 0, dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc))
    after = ekcert._strict_issuer_problems(cert, 0, dt.datetime(2026, 12, 22, tzinfo=dt.timezone.utc))
    assert before == [] and any("not currently valid" in p for p in after)


# ---------------------------------------------------------------------------------------------------------------------
# EK-4 for TPM-supplied intermediates (the record fuzzes only the leaf): changes inside an ek_chain certificate's
# extensions and anywhere in it never reach the last-resort handler and never give trust.
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("region", ["extensions", "certificate"])
def test_ok_fuzz_tpm_supplied_intermediate(tmp_path, ek, region):
    import random
    rk, rootc = A.root()
    ik = A.ca_key()
    inter = A.make_cert("Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, pathlen=0, key_usage=A.CA_KU,
                        eku=[A.EK_EKU], extra=((TCB_INFO, False),)).public_bytes(A.DER)
    leaf = A.ek_leaf("Issuing CA", ek[0], ik).public_bytes(A.DER)
    store = A.physical_store(tmp_path, rootc)
    assert ekcert.validate_ek_certificate(leaf, ek[1], store, extra_intermediates=[inter]).ok
    start, end = A._extensions_span(inter) if region == "extensions" else (0, len(inter))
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


# ---------------------------------------------------------------------------------------------------------------------
# Bypass attempts that the fix withstands (controls; they pass).
# ---------------------------------------------------------------------------------------------------------------------
def test_ok_eku_critical_without_the_ek_purpose_is_refused(tmp_path, ek):
    rk, rootc = A.root()
    leaf = A.make_cert("", "Vendor TPM Root", ek[0].public_key(), rk, ca=False, key_usage=A.EK_KU, san=True,
                       extra=((x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), True),))
    assert A.refused(A.validate(leaf, ek, A.physical_store(tmp_path, rootc)), "2.23.133.8.1")


def test_ok_self_issued_with_a_foreign_key_cannot_stretch_the_path(tmp_path, ek):
    """A 'self-issued' CA (same names) is exempt from pathLen counting, but it must still be signed by the CA above:
    an attacker's same-name CA with its own key never verifies under the pathLen-0 CA."""
    rk, rootc = A.root()
    k0, kx = A.ca_key(), A.ca_key()
    top = A.make_cert("Issuing CA", "Vendor TPM Root", k0.public_key(), rk, ca=True, pathlen=0, key_usage=A.CA_KU)
    fake = A.make_cert("Issuing CA", "Issuing CA", kx.public_key(), kx, ca=True, key_usage=A.CA_KU)  # self-signed
    res = A.validate(A.ek_leaf("Issuing CA", ek[0], kx), ek, A.physical_store(tmp_path, rootc), [fake, top])
    assert not res.ok and res.trust == "untrusted", (res.chain, res.problems)


def test_ok_any_eku_with_the_ek_purpose_is_accepted(tmp_path, ek):
    rk, rootc = A.root()
    leaf = A.ek_leaf("Vendor TPM Root", ek[0], rk, eku=[ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE, A.EK_EKU])
    assert A.accepted(A.validate(leaf, ek, A.physical_store(tmp_path, rootc)))


# ---------------------------------------------------------------------------------------------------------------------
# Kill tests for planted faults that the whole suite misses (M9, M10, M11) or catches only by accident (M14). They pass
# on the new code; see evidence/audit-2026-12-15/review/ekcert/mutants-output.txt and kill-*.txt.
# ---------------------------------------------------------------------------------------------------------------------
def test_ok_kill_m14_a_leaf_not_signed_by_the_genuine_intermediate_it_names_is_refused(tmp_path, ek):
    rk, rootc = A.root()
    ik, attacker = A.ca_key(), A.ca_key()
    inter = A.make_cert("Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=A.CA_KU)
    forged = A.ek_leaf("Issuing CA", ek[0], attacker)                  # names the genuine CA, signed by the attacker
    res = A.validate(forged, ek, A.physical_store(tmp_path, rootc), [inter])
    assert not res.ok and res.trust == "untrusted", (res.chain, res.problems)


@pytest.mark.parametrize("ca", [False, None], ids=["cA=FALSE", "no-BasicConstraints"])
def test_ok_kill_m10_m11_an_end_entity_certificate_cannot_issue(tmp_path, ek, ca):
    """A genuine non-CA certificate under a physical anchor (e.g. another TPM's EK certificate whose private key was
    extracted) used as the issuer of a made-up EK certificate."""
    rk, rootc = A.root()
    victim = A.ca_key()
    other_ek = A.make_cert("Other EK", "Vendor TPM Root", victim.public_key(), rk, ca=ca, key_usage=None)
    forged = A.ek_leaf("Other EK", ek[0], victim)
    res = A.validate(forged, ek, A.physical_store(tmp_path, rootc), [other_ek])
    assert A.refused(res, "Other EK"), (res.chain, res.problems)


def test_ok_kill_m9_an_expired_pinned_non_strict_intermediate_is_refused(tmp_path, ek):
    import hashlib, json
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    now = A.NOW
    rk = ec.generate_private_key(ec.SECP384R1())
    rootc = (x509.CertificateBuilder().subject_name(A._name("Pinned Root")).issuer_name(A._name("Pinned Root"))
             .public_key(rk.public_key()).serial_number(1).not_valid_before(now - dt.timedelta(days=4000))
             .not_valid_after(now + dt.timedelta(days=4000))
             .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
             .add_extension(A.CA_KU, critical=True).sign(rk, hashes.SHA384()))
    ik = A.ca_key()
    inter = A.with_null_ecdsa_params(
        x509.CertificateBuilder().subject_name(A._name("Pinned Lenient CA")).issuer_name(A._name("Pinned Root"))
        .public_key(ik.public_key()).serial_number(2).not_valid_before(now - dt.timedelta(days=3000))
        .not_valid_after(now - dt.timedelta(days=10))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(A.CA_KU, critical=True).sign(rk, hashes.SHA384()), rk)
    roots = tmp_path / "tpm-roots"
    (roots / "physical" / "t").mkdir(parents=True)
    (roots / "intermediates" / "t").mkdir(parents=True)
    (roots / "physical" / "t" / "root.pem").write_bytes(rootc.public_bytes(A.PEM))
    (roots / "intermediates" / "t" / "lenient.cer").write_bytes(inter)
    (roots / "index.json").write_text(json.dumps({"format": "tgos-tpm-roots/1", "files": [
        {"file": "intermediates/t/lenient.cer", "kind": "intermediates", "lenient": True,
         "sha256": hashlib.sha256(inter).hexdigest()}]}))
    st = ekcert.TrustStore()
    st.add_dir(roots / "physical", "physical")
    st.add_dir(roots / "intermediates", "physical", as_intermediate=True)
    assert len(st.usable_lenient()) == 1
    leaf = A.ek_leaf("Pinned Lenient CA", ek[0], ik, not_before=now - dt.timedelta(days=2000))
    assert A.refused(A.validate(leaf, ek, st), "not currently valid")


# ---------------------------------------------------------------------------------------------------------------------
# RE-5: the rewritten _oid() is quadratic in the length of one sub-identifier. A leaf (no size limit but the 1 MiB
# session body; read before any signature check) whose extKeyUsage holds one long OID costs 45 s of CPU per request in
# Verifier.create_session (measure_long_oid.py, long-oid-output.txt). Pre-existing: the old _raw_eku/_oid did the same.
# ---------------------------------------------------------------------------------------------------------------------
def test_re5_a_long_oid_in_the_unsigned_leaf_is_refused_cheaply(ek):
    import time
    import measure_long_oid as M   # noqa: E402  (module only builds the certificate when run as a script)
    der = M.leaf(ek[0].public_key(), 200_000)
    t = time.process_time()
    res = ekcert.validate_ek_certificate(der, ek[1], ekcert.TrustStore())
    spent = time.process_time() - t
    assert not res.ok and spent < 0.5, f"{spent:.1f}s CPU for a {len(der)}-byte certificate: {res.problems[:1]}"
