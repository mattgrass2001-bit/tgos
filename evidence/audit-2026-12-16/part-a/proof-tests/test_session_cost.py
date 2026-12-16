"""A-2: one unauthenticated session request makes the verifier check up to 96 certificate signatures under keys the
client chose, and a cheap refusal (a malformed challenge) comes only after that work.

create_session (src/tgos/verifier/service.py) validates the EK certificate chain before it looks at the challenge. The
chain walk (src/tgos/tpm/ekcert.py, _validate_ek_certificate) tries, at each of its 6 steps, every pool certificate
whose subject is the current certificate's issuer, and checks the signature (_issued_by) before anything else. The 16
certificates of `ek_chain` may all carry that subject; one self-issued CA among them keeps the walk going (it issues
itself, so the walk visits it again at every step until "certificate chain too long"). An RSA key of 3,072 bits may have a
public exponent of almost 3,072 bits (OpenSSL limits the exponent only above 3,072 bits), which makes each check about
5 ms instead of 0.04 ms. Measured here: 96 checks, about 0.5 s of CPU for a 30 KB request, against 0.5 to 1 ms for an
honest request; with a challenge of the wrong length no session is created, so the per-address session limit
(MAX_SESSIONS_PER_CLIENT) never applies, only the connection limits. No TPM is needed. In-process measurement with 8
such requests in flight did not slow honest session requests much (the work runs outside the GIL), so this burns CPU
cores rather than stopping the verifier. UNIT.
"""
from __future__ import annotations

import datetime as dt
import math
import random
import time

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

import test_ima_seal as S
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier, VerifierError

NOW = dt.datetime.now(dt.timezone.utc)
DER = serialization.Encoding.DER
X = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "X")])


def _big_exponent_key(seed: int, bits: int = 3072) -> rsa.RSAPrivateKey:
    """An RSA key whose public exponent has about bits - 12 bits (legal: OpenSSL accepts e < n for n <= 3072 bits)."""
    k = rsa.generate_private_key(65537, bits)
    pn = k.private_numbers()
    p, q = pn.p, pn.q
    phi, rng = (p - 1) * (q - 1), random.Random(seed)
    while True:
        e = rng.getrandbits(bits - 12) | 1 | (1 << (bits - 13))
        if math.gcd(e, phi) == 1:
            break
    d = pow(e, -1, phi)
    return rsa.RSAPrivateNumbers(p, q, d, rsa.rsa_crt_dmp1(d, p), rsa.rsa_crt_dmq1(d, q), rsa.rsa_crt_iqmp(p, q),
                                 rsa.RSAPublicNumbers(e, p * q)).private_key()


def _self_issued_ca(key) -> bytes:
    return (x509.CertificateBuilder().subject_name(X).issuer_name(X).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(NOW - dt.timedelta(days=1))
            .not_valid_after(NOW + dt.timedelta(days=100))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256())).public_bytes(DER)


@pytest.fixture(scope="module")
def crafted(tmp_path_factory):
    """A software 'TPM' (no TPM at all), a leaf for its EK issued by A, and 16 self-issued CAs named X (A first)."""
    tpm = S.SimTPM(tmp_path_factory.mktemp("cost"))
    keys = [_big_exponent_key(i) for i in range(16)]
    leaf = (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(X).public_key(tpm.ek.public_key())
            .serial_number(5).not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=100))
            .add_extension(x509.ExtendedKeyUsage([x509.ObjectIdentifier("2.23.133.8.1")]), critical=False)
            .sign(keys[0], hashes.SHA256())).public_bytes(DER)
    return tpm, leaf, [_self_issued_ca(k) for k in keys]


@pytest.fixture
def counted(monkeypatch):
    calls = []
    real = ekcert._issued_by

    def issued_by(child, parent):
        calls.append(1)
        return real(child, parent)
    monkeypatch.setattr(ekcert, "_issued_by", issued_by)
    return calls


def _verifier(tmp_path, tpm=None) -> Verifier:
    trust = ekcert.TrustStore()
    if tpm is not None:
        trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return Verifier(trust, S.WK, tmp_path / "state")


def _request(tpm, leaf: bytes, chain: list[bytes], challenge: bytes | None) -> dict:
    req = {"ek_public": S._b64(tpm.ek_public), "ak_public": S._b64(tpm.ak_public), "ek_certificate": S._b64(leaf),
           "ek_chain": [S._b64(c) for c in chain]}
    if challenge is not None:
        req["challenge"] = S._b64(challenge)
    return req


def test_control_an_honest_session_request_checks_one_or_two_signatures(tmp_path, counted):
    tpm = S.SimTPM(tmp_path)
    v = _verifier(tmp_path, tpm)
    sess = v.create_session(_request(tpm, tpm.ek_cert_der, [], b"12345678"), client="192.0.2.1")
    assert sess["ek_certificate"]["ok"] and len(counted) <= 2


def test_a2_a_malformed_challenge_is_refused_before_any_certificate_signature_is_checked(tmp_path, crafted, counted):
    """FAILS on cd9ac0a: 96 signature checks (about 0.5 s of CPU) before the one-byte challenge is refused."""
    tpm, leaf, chain = crafted
    v = _verifier(tmp_path)
    t = time.process_time()
    with pytest.raises(VerifierError, match="challenge"):
        v.create_session(_request(tpm, leaf, chain, b"x"), client="203.0.113.9")
    cpu = time.process_time() - t
    assert v.sessions == {}
    assert len(counted) == 0, f"{len(counted)} signature checks ({cpu:.2f} s CPU) before refusing a 1-byte challenge"


def test_a2_one_session_request_costs_a_bounded_number_of_signature_checks(tmp_path, crafted, counted):
    """FAILS on cd9ac0a: the walk checks the same 16 client-chosen keys at each of its 6 steps (96 checks), walking
    a self-issued CA again and again. A bound of two checks per client-supplied certificate is generous."""
    tpm, leaf, chain = crafted
    v = _verifier(tmp_path)
    t = time.process_time()
    sess = v.create_session(_request(tpm, leaf, chain, b"12345678"), client="203.0.113.9")
    cpu = time.process_time() - t
    assert not sess["ek_certificate"]["ok"]
    assert len(counted) <= 2 * len(chain), f"{len(counted)} signature checks, {cpu:.2f} s CPU, for one request"
