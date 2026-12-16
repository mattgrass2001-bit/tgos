"""E-236, D-118: the verifier refuses a TPM key with ROCA's fingerprint (CVE-2017-15361).

Infineon's RSA library made keys whose private key can be computed from the public key (Nemec et al., ACM CCS 2017). A
remote verdict rests on two TPM keys: the endorsement key (EK), which credential activation ties to the attestation key,
and the attestation key (AK), which signs the quote. If either key's private part can be computed, software without the
TPM can answer the verifier, and a verdict says nothing about the PC. Before E-236 `tgos status` only showed a warning
for an Infineon EK certificate (D-048); the verifier accepted the key.

The keys here are real RSA keys whose primes have ROCA's form k*M + (65537^a mod M), M the product of the primes 3 to
167, so the simulated TPM can still decrypt and sign with them. The rest of the verifier path is the real one.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import random
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID

import test_ima_seal as S
from tgos.evidence import derive_nonce
from tgos.status import ekroca
from tgos.tpm import ekcert
from tgos.tpm import structures as s
from tgos.verifier.service import Verifier, VerifierError

ROCA_PRIMES = (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101, 103, 107,
               109, 113, 127, 131, 137, 139, 149, 151, 157, 163, 167)
M = 1
for _p in ROCA_PRIMES:
    M *= _p
NOW = dt.datetime.now(dt.timezone.utc)
EK_EKU = x509.ObjectIdentifier("2.23.133.8.1")
DER = serialization.Encoding.DER


def _probably_prime(n: int, rng: random.Random) -> bool:
    if n < 2:
        return False
    for p in ROCA_PRIMES + (2,):
        if n % p == 0:
            return n == p
    d, r = n - 1, 0
    while d % 2 == 0:
        d, r = d // 2, r + 1
    for _ in range(24):
        x = pow(rng.randrange(2, n - 1), d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _roca_prime(rng: random.Random, bits: int = 1024) -> int:
    """A prime of ROCA's form with its two top bits set, so two of them make a 2048-bit modulus."""
    low, high = (3 << (bits - 2)) // M + 1, (1 << bits) // M
    while True:
        p = rng.randrange(low, high) * M + pow(65537, rng.randrange(1, 10 ** 6), M)
        if p.bit_length() == bits and (p - 1) % 65537 and _probably_prime(p, rng):
            return p


def roca_key(seed: int = 7) -> rsa.RSAPrivateKey:
    rng = random.Random(seed)
    p = _roca_prime(rng)
    q = _roca_prime(rng)
    n, e = p * q, 65537
    d = pow(e, -1, (p - 1) * (q - 1))
    numbers = rsa.RSAPrivateNumbers(p, q, d, rsa.rsa_crt_dmp1(d, p), rsa.rsa_crt_dmq1(d, q), rsa.rsa_crt_iqmp(p, q),
                                    rsa.RSAPublicNumbers(e, n))
    return numbers.private_key()


@pytest.fixture(scope="module")
def weak():
    key = roca_key()
    n = key.public_key().public_numbers().n
    assert n.bit_length() == 2048 and ekroca.fingerprint(n)
    return key


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]) if cn else x509.Name([])


def _ek_cert(pub, ca_key, ca_name="Test EK CA") -> bytes:
    c = (x509.CertificateBuilder().subject_name(_name("")).issuer_name(_name(ca_name)).public_key(pub)
         .serial_number(2).not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=30))
         .add_extension(x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
             x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:49465800"),
             x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "SLB9670"),
             x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00070055")]))]), critical=True)
         .add_extension(x509.ExtendedKeyUsage([EK_EKU]), critical=False)
         .sign(ca_key, hashes.SHA256()))
    return c.public_bytes(DER)


@pytest.fixture(scope="module")
def anchor(tmp_path_factory):
    """A physical test anchor that issues EK certificates directly."""
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = (x509.CertificateBuilder().subject_name(_name("Test EK CA")).issuer_name(_name("Test EK CA"))
          .public_key(ca_key.public_key()).serial_number(1).not_valid_before(NOW - dt.timedelta(days=1))
          .not_valid_after(NOW + dt.timedelta(days=3650))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True).sign(ca_key, hashes.SHA256()))
    path = tmp_path_factory.mktemp("roca") / "anchor.pem"
    path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    store = ekcert.TrustStore()
    store.add_file(path, "physical", label="test-physical-anchor")
    return ca_key, store


def _area(key) -> s.PublicArea:
    return s.parse_public(S._public_area(key, True))


# --- the EK: validate_ek_certificate -------------------------------------------------------------------------------
def test_control_an_ordinary_rsa_ek_is_trusted(anchor):
    ca_key, store = anchor
    key = rsa.generate_private_key(65537, 2048)
    res = ekcert.validate_ek_certificate(_ek_cert(key.public_key(), ca_key), _area(key), store)
    assert res.ok and res.trust == "physical", res.problems


def test_an_ek_with_rocas_fingerprint_is_not_trusted(anchor, weak):
    ca_key, store = anchor
    res = ekcert.validate_ek_certificate(_ek_cert(weak.public_key(), ca_key), _area(weak), store)
    assert not res.ok and res.trust == "untrusted"
    assert any("ROCA" in p and "CVE-2017-15361" in p for p in res.problems), res.problems


def test_the_tpms_own_ek_is_tested_even_when_the_certificate_holds_another_key(anchor, weak):
    """The EK that credential activation uses is the TPM's public area; a certificate for another key fails anyway."""
    ca_key, store = anchor
    other = rsa.generate_private_key(65537, 2048)
    res = ekcert.validate_ek_certificate(_ek_cert(other.public_key(), ca_key), _area(weak), store)
    assert not res.ok and any("ROCA" in p for p in res.problems), res.problems


def test_control_an_ecc_ek_is_not_tested_for_roca(anchor):
    ca_key, store = anchor
    key = ec.generate_private_key(ec.SECP256R1())
    nums = key.public_key().public_numbers()
    area = s.PublicArea(type=s.ALG_ECC, name_alg=s.ALG_SHA256, attributes=0, auth_policy=b"", ecc_curve=0x0003,
                        ecc_x=nums.x.to_bytes(32, "big"), ecc_y=nums.y.to_bytes(32, "big"))
    res = ekcert.validate_ek_certificate(_ek_cert(key.public_key(), ca_key), area, store)
    assert not any("ROCA" in p for p in res.problems + res.warnings)


@pytest.mark.parametrize("seed", range(5))
def test_random_moduli_do_not_have_the_fingerprint(seed):
    n = rsa.generate_private_key(65537, 2048).public_key().public_numbers().n
    assert not ekroca.fingerprint(n)
    assert not s.roca_fingerprint(n)


# --- the AK: check_attestation_key -----------------------------------------------------------------------------------
def test_an_ak_with_rocas_fingerprint_is_refused(weak):
    ak = s.parse_public(S._public_area(weak, False))
    problems = s.check_attestation_key(ak)
    assert any("ROCA" in p for p in problems), problems


def test_control_an_ordinary_ak_is_accepted():
    ak = s.parse_public(S._public_area(rsa.generate_private_key(65537, 2048), False))
    assert s.check_attestation_key(ak) == []


def test_the_fingerprint_is_the_status_tools_fingerprint():
    """One definition: `tgos status` (D-048) and the verifier test the same 38 residues."""
    assert s.ROCA_PRIMES == ekroca.PRIMES == ROCA_PRIMES and s.ROCA_MASKS == ekroca.MASKS


# --- end to end through the real Verifier ------------------------------------------------------------------------------
def _sim_tpm(monkeypatch, tmp_path, ek_key=None, ak_key=None) -> S.SimTPM:
    """test_ima_seal.SimTPM with the EK (the first key it makes) or the AK (the second) replaced."""
    real, made = rsa.generate_private_key, []

    def generate(*args, **kwargs):
        made.append(1)
        if len(made) == 1 and ek_key is not None:
            return ek_key
        if len(made) == 2 and ak_key is not None:
            return ak_key
        return real(*args, **kwargs)
    monkeypatch.setattr(S.rsa, "generate_private_key", generate)
    tpm = S.SimTPM(tmp_path)
    monkeypatch.setattr(S.rsa, "generate_private_key", real)
    return tpm


def _verifier(tpm, tmp_path) -> Verifier:
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return Verifier(trust, S.WK, tmp_path / "state")


def _appraise(tpm, v):
    """S.evidence_body() without its assertion that the EK certificate is ok: the sealed protected boot of
    test_e2e_sealed_protected_boot_is_met, quoted by the simulated TPM."""
    log_bytes, ima_bytes, pcrs, body = S.protected_boot()
    sess = v.create_session({"ek_public": S._b64(tpm.ek_public), "ak_public": S._b64(tpm.ak_public),
                             "ek_certificate": S._b64(tpm.ek_cert_der)})
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    msg, sig = tpm.quote(derive_nonce(sess["session_id"], secret), pcrs, S.QUOTE_PCRS)
    ev = S.Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der,
                    ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig,
                    quoted_pcrs={"sha256": {p: pcrs[p] for p in S.QUOTE_PCRS}}, event_log=log_bytes,
                    uefi_variables={n: (S.VEC / "fc45-generic" / "mok" / n).read_bytes() for n in S.MOK_NAMES},
                    runtime=S.protected_runtime(body), ima_log=ima_bytes)
    return sess, v.appraise(sess["session_id"], json.loads(ev.to_json()))["result"]


def test_control_the_simulated_tpm_gives_met_on_virtual_tpm(monkeypatch, tmp_path):
    tpm = _sim_tpm(monkeypatch, tmp_path)
    sess, res = _appraise(tpm, _verifier(tpm, tmp_path))
    assert sess["ek_certificate"]["ok"] and S.state(res) == "met_on_virtual_tpm"


def test_a_roca_ek_gives_not_met_end_to_end(monkeypatch, tmp_path, weak):
    tpm = _sim_tpm(monkeypatch, tmp_path, ek_key=weak)
    assert ekroca.fingerprint(int.from_bytes(s.parse_public(tpm.ek_public).rsa_modulus, "big"))
    sess, res = _appraise(tpm, _verifier(tpm, tmp_path))
    ek = sess["ek_certificate"]
    assert not ek["ok"] and ek["trust"] == "untrusted" and any("ROCA" in p for p in ek["problems"])
    assert S.state(res) == "not_met"
    tpm1 = S.by_id(res)["TPM-1"]
    assert tpm1["status"] == "fail", tpm1


def test_a_roca_ak_is_refused_end_to_end(monkeypatch, tmp_path, weak):
    tpm = _sim_tpm(monkeypatch, tmp_path, ak_key=weak)
    v = _verifier(tpm, tmp_path)
    with pytest.raises(VerifierError, match="ROCA"):
        v.create_session({"ek_public": S._b64(tpm.ek_public), "ak_public": S._b64(tpm.ak_public),
                          "ek_certificate": S._b64(tpm.ek_cert_der)})
    assert v.sessions == {}


def test_a_roca_ek_without_a_certificate_is_named(monkeypatch, tmp_path, weak):
    """A verifier that allows a missing EK certificate (development use) still says why the key is weak."""
    tpm = _sim_tpm(monkeypatch, tmp_path, ek_key=weak)
    v = _verifier(tpm, tmp_path)
    v.allow_missing_ek_cert = True
    sess = v.create_session({"ek_public": S._b64(tpm.ek_public), "ak_public": S._b64(tpm.ak_public)})
    ek = sess["ek_certificate"]
    assert not ek["ok"] and any("ROCA" in p for p in ek["problems"]) and "no EK certificate supplied" in ek["problems"]


def test_only_rsa_keys_are_tested():
    """An ECC key is not affected by ROCA: its coordinates are never read as a modulus, even ones of ROCA's form."""
    x = (1 << 36) * M + pow(65537, 12345, M)
    assert x.bit_length() <= 256 and s.roca_fingerprint(x)
    area = s.PublicArea(type=s.ALG_ECC, name_alg=s.ALG_SHA256, attributes=0, auth_policy=b"", ecc_curve=0x0003,
                        ecc_x=x.to_bytes(32, "big"), ecc_y=x.to_bytes(32, "big"), rsa_modulus=x.to_bytes(32, "big"))
    assert not s.rsa_key_has_roca_fingerprint(area)
