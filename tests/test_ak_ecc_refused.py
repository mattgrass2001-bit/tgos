"""E-238, D-120: the verifier accepts only RSA attestation keys.

TPM-Fail (Moghimi, Sunar, Eisenbarth, Heninger, USENIX Security 2020; https://tpm.fail/): the elliptic-curve signing of
Intel's firmware TPM (CVE-2019-11090) and of an STMicroelectronics TPM chip (CVE-2019-16863) leaks the secret nonce's
length through its timing, and a local program recovers the 256-bit private key (Intel's fTPM: 4 to 20 minutes). A
cheat on such a TPM makes an ECDSA AK, lets the verifier tie it to the EK by credential activation (the TPM really made
it), recovers its private key, and then signs quotes of any PCR values. Fixed firmware cannot be told apart by the
verifier (D-048), and TGOS's agent makes RSA AKs only, so the verifier refuses every elliptic-curve AK.

UNIT: a simulated TPM (test_ima_seal.SimTPM) with an ECDSA AK, through the real verifier.
"""
from __future__ import annotations

import base64
import hashlib
import struct

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

import test_ima_seal as S
from tgos.evidence import derive_nonce
from tgos.tpm import ekcert
from tgos.tpm import quote as Q
from tgos.tpm import structures as s
from tgos.verifier.service import Verifier, VerifierError

AK_ATTRS = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_USER_WITH_AUTH | s.OA_RESTRICTED |
            s.OA_SIGN_ENCRYPT)


def _ecc_ak_area(key: ec.EllipticCurvePrivateKey, scheme: int = s.ALG_ECDSA) -> bytes:
    """TPM2B_PUBLIC of a restricted ECC P-256 signing key, as `tpm2_createak -G ecc -s ecdsa` writes it."""
    nums = key.public_key().public_numbers()
    params = struct.pack(">H", s.ALG_NULL) + (struct.pack(">HH", scheme, s.ALG_SHA256) if scheme != s.ALG_NULL
                                              else struct.pack(">H", s.ALG_NULL))
    if scheme == s.ALG_ECDAA:
        params += struct.pack(">H", 0)          # TPMS_SCHEME_ECDAA.count
    body = (struct.pack(">HHI", s.ALG_ECC, s.ALG_SHA256, AK_ATTRS) + S._tpm2b(b"") + params +
            struct.pack(">HH", 0x0003, s.ALG_NULL) + S._tpm2b(nums.x.to_bytes(32, "big")) +
            S._tpm2b(nums.y.to_bytes(32, "big")))
    return S._tpm2b(body)


def _rsa_ak_area(key: rsa.RSAPrivateKey, scheme: int = s.ALG_RSAPSS) -> bytes:
    bits = key.key_size
    n = key.public_key().public_numbers().n.to_bytes(bits // 8, "big")
    body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, AK_ATTRS) + S._tpm2b(b"") + struct.pack(">H", s.ALG_NULL) +
            (struct.pack(">H", scheme) if scheme in (s.ALG_NULL, s.ALG_RSAES) else
             struct.pack(">HH", scheme, s.ALG_SHA256)) + struct.pack(">HI", bits, 0) + S._tpm2b(n))
    return S._tpm2b(body)


class EccAkTPM(S.SimTPM):
    """The simulated TPM, but its AK is an ECDSA P-256 key and it signs quotes with ECDSA."""

    def __init__(self, workdir):
        super().__init__(workdir)
        self.ak = ec.generate_private_key(ec.SECP256R1())
        self.ak_public = _ecc_ak_area(self.ak)
        self.ak_area = s.parse_public(self.ak_public)

    def quote(self, nonce, pcrs, selection):
        digest = hashlib.sha256(b"".join(pcrs[p] for p in sorted(selection))).digest()
        att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + S._tpm2b(b"\x00\x0b" + bytes(32)) +
               S._tpm2b(nonce) + struct.pack(">QIIB", 123456789, 7, 0, 1) + struct.pack(">Q", 0x2024012500120000) +
               s.marshal_pcr_selection_list([s.PCRSelection(s.ALG_SHA256, tuple(sorted(selection)))]) +
               S._tpm2b(digest))
        r, sv = decode_dss_signature(self.ak.sign(att, ec.ECDSA(hashes.SHA256())))
        return att, (struct.pack(">HH", s.ALG_ECDSA, s.ALG_SHA256) + S._tpm2b(r.to_bytes(32, "big")) +
                     S._tpm2b(sv.to_bytes(32, "big")))


def _verifier(tpm, tmp_path) -> Verifier:
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return Verifier(trust, S.WK, tmp_path / "state")


def _session(tpm, v):
    return v.create_session({"ek_public": S._b64(tpm.ek_public), "ak_public": S._b64(tpm.ak_public),
                             "ek_certificate": S._b64(tpm.ek_cert_der)})


# --- the key check ---------------------------------------------------------------------------------------------------
def test_an_ecdsa_ak_is_refused():
    problems = s.check_attestation_key(s.parse_public(_ecc_ak_area(ec.generate_private_key(ec.SECP256R1()))))
    assert any("elliptic-curve" in p and "TPM-Fail" in p for p in problems), problems


@pytest.mark.parametrize("scheme", [s.ALG_NULL, s.ALG_ECSCHNORR, s.ALG_ECDAA])
def test_an_ecc_ak_with_another_scheme_is_refused_too(scheme):
    """TPM-Fail covers ECSchnorr too; an AK without a fixed scheme signs with whatever scheme the caller names."""
    problems = s.check_attestation_key(s.parse_public(_ecc_ak_area(ec.generate_private_key(ec.SECP256R1()),
                                                                   scheme=scheme)))
    assert any("elliptic-curve" in p for p in problems), problems


def test_control_rsassa_and_rsapss_aks_are_accepted():
    key = rsa.generate_private_key(65537, 2048)
    assert s.check_attestation_key(s.parse_public(S._public_area(key, False))) == []
    assert s.check_attestation_key(s.parse_public(_rsa_ak_area(key))) == []


@pytest.mark.parametrize("scheme", [s.ALG_NULL, s.ALG_RSAES, s.ALG_OAEP])
def test_control_an_rsa_ak_without_a_fixed_signing_scheme_is_still_refused(scheme):
    """Review RV38-2: the scheme list lost ECDSA; an RSA AK must still name RSASSA or RSAPSS (as before)."""
    area = _rsa_ak_area(rsa.generate_private_key(65537, 2048), scheme)
    problems = s.check_attestation_key(s.parse_public(area))
    assert any(p.startswith("AK has no fixed RSASSA") for p in problems), problems


def test_control_a_short_rsa_ak_is_still_refused():
    """The RSA length check now sits in the branch after the type check: it must still run."""
    problems = s.check_attestation_key(s.parse_public(_rsa_ak_area(rsa.generate_private_key(65537, 1024),
                                                                   s.ALG_RSASSA)))
    assert "RSA AK shorter than 2048 bits" in problems and not any("elliptic-curve" in p for p in problems), problems


def test_the_real_vectors_aks_are_rsa():
    """Every AK of the lab and release vectors was made by TGOS's agent: RSA, so nothing TGOS makes is refused."""
    import test_vectors_core as V
    assert len(V.VMS) >= 8
    for vm in V.VMS:
        ak = V.load(vm)["ak"]
        assert ak.type == s.ALG_RSA and s.check_attestation_key(ak) == [], vm


# --- a quote signed by an ECDSA AK ------------------------------------------------------------------------------------
def test_a_valid_ecdsa_quote_is_refused(tmp_path):
    tpm = EccAkTPM(tmp_path)
    nonce = bytes(range(32))
    pcrs = {i: bytes(32) for i in range(24)}
    att, sig = tpm.quote(nonce, pcrs, (0, 7))
    assert Q.verify_signature(tpm.ak_area, att, s.parse_signature(sig))     # the signature itself is good
    res = Q.verify_quote(att, sig, tpm.ak_area, nonce)
    assert not res.ok and any("elliptic-curve" in p for p in res.problems), res.problems


# --- end to end through the real Verifier ------------------------------------------------------------------------------
def test_the_verifier_refuses_a_session_for_an_ecdsa_ak(tmp_path):
    tpm = EccAkTPM(tmp_path)
    v = _verifier(tpm, tmp_path)
    with pytest.raises(VerifierError, match="elliptic-curve"):
        _session(tpm, v)
    assert v.sessions == {}


def test_control_the_rsa_simulated_tpm_still_opens_a_session(tmp_path):
    tpm = S.SimTPM(tmp_path)
    sess = _session(tpm, _verifier(tpm, tmp_path))
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    assert len(derive_nonce(sess["session_id"], secret)) == 32 and sess["ek_certificate"]["ok"]
