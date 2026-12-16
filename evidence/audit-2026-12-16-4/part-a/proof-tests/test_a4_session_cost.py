"""Audit 4, part A: what one session request still costs after the A-2 fix (E-246), and whether the per-address session
limit bounds it. UNIT: the real Verifier and its HTTP handler in-process, no TPM (none is needed: nothing here gets past
credential activation).

A4-1: `ekcert._slow_key` ignores only costly RSA keys. A TPM-supplied chain certificate with a DSA key whose p has
      10,000 bits (OpenSSL's limit) is still put in the pool; every check of a DSA-signed child under it costs about
      11 ms (an RSA 2048 check: 0.04 ms). No CA key in data/tpm-roots is DSA.
A4-2: a request that the verifier refuses AFTER the chain walk creates no session, so MAX_SESSIONS_PER_CLIENT never
      applies to it. An EK area of template L-1 whose 2048-bit modulus is even passes `check_endorsement_key`, gets the
      whole walk, and then `credential.make_credential` raises ValueError("Encryption failed") (HTTP 400).
"""
from __future__ import annotations

import datetime as dt
import json
import random
import struct
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import dsa, rsa
from cryptography.x509.oid import NameOID

import test_ima_seal as S
from tgos.tpm import ekcert
from tgos.tpm import structures as s
from tgos.verifier import service
from tgos.verifier.service import Verifier, VerifierClientLimit, VerifierError

ROOT = Path(__file__).resolve().parent
REPO = Path(S.__file__).resolve().parents[1]
NOW = dt.datetime.now(dt.timezone.utc)
DER = serialization.Encoding.DER
X = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "X")])
EK_EKU = x509.ObjectIdentifier("2.23.133.8.1")


# --- DER helpers: a DSA public key with a 10,000-bit p (odd, not prime: only its size matters to the cost) ---------------
def _len(n: int) -> bytes:
    if n < 128:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _len(len(body)) + body


def _int(v: int) -> bytes:
    return _tlv(0x02, v.to_bytes(v.bit_length() // 8 + 1, "big"))


def _read(buf: bytes, pos: int) -> tuple[int, int]:
    """(content start, end) of the DER element at pos."""
    first = buf[pos + 1]
    if first < 0x80:
        return pos + 2, pos + 2 + first
    n = first & 0x7F
    return pos + 2 + n, pos + 2 + n + int.from_bytes(buf[pos + 2:pos + 2 + n], "big")


def big_dsa_spki(seed: int, bits: int = 10_000) -> bytes:
    rng = random.Random(seed)
    p = (1 << (bits - 1)) | rng.getrandbits(bits - 1) | 1
    q = (1 << 256) - 189        # the largest 256-bit prime: every r and s of a real signature is below it and s is
    #                             invertible, so OpenSSL gets to the modular exponentiation mod p (no early refusal)
    g, y = rng.getrandbits(bits - 2) | 2, rng.getrandbits(bits - 2) | 3
    alg = _tlv(0x30, _tlv(0x06, bytes.fromhex("2a8648ce380401")) + _tlv(0x30, _int(p) + _int(q) + _int(g)))
    return _tlv(0x30, alg + _tlv(0x03, b"\x00" + _int(y)))


def with_spki(cert_der: bytes, new_spki: bytes) -> bytes:
    """The certificate with its SubjectPublicKeyInfo replaced (its own signature no longer verifies; it never has to:
    a decoy is only ever a candidate issuer, and its check fails)."""
    old = x509.load_der_x509_certificate(cert_der).public_key().public_bytes(
        DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    cs, ce = _read(cert_der, 0)
    ts, te = _read(cert_der, cs)
    tbs = cert_der[ts:te]
    assert tbs.count(old) == 1
    return _tlv(0x30, _tlv(0x30, tbs.replace(old, new_spki)) + cert_der[te:ce])


def _ca(public_key, signer, serial: int) -> bytes:
    return (x509.CertificateBuilder().subject_name(X).issuer_name(X).public_key(public_key).serial_number(serial)
            .not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=100))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(signer, hashes.SHA256())).public_bytes(DER)


def _leaf(ek_public_key, signer) -> bytes:
    return (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(X).public_key(ek_public_key)
            .serial_number(5).not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=100))
            .add_extension(x509.ExtendedKeyUsage([EK_EKU]), critical=False)
            .sign(signer, hashes.SHA256())).public_bytes(DER)


@pytest.fixture(scope="module")
def dsa_key():
    return dsa.generate_private_key(2048)


@pytest.fixture(scope="module")
def dsa_chain(dsa_key):
    """5 self-issued CAs named X under one ordinary DSA key (each issues the next: five walk steps), and 11 decoys named
    X with a 10,000-bit DSA key (checked at each of the six steps, never verifying). 16 = the most ek_chain allows."""
    real = [_ca(dsa_key.public_key(), dsa_key, 100 + i) for i in range(5)]
    decoys = [with_spki(_ca(dsa_key.public_key(), dsa_key, 200 + i), big_dsa_spki(i)) for i in range(11)]
    return real + decoys


def even_l1_area() -> tuple[bytes, rsa.RSAPublicKey]:
    """An EK public area of template L-1 (every field as the TCG template) whose 2048-bit modulus is even."""
    n = (1 << 2047) | (random.Random(2048).getrandbits(2047) & ~1)
    body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, s.EK_L1_ATTRIBUTES) + S._tpm2b(s.EK_L1_POLICY)
            + struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB) + struct.pack(">H", s.ALG_NULL)
            + struct.pack(">HI", 2048, 0) + S._tpm2b(n.to_bytes(256, "big")))
    return S._tpm2b(body), rsa.RSAPublicNumbers(65537, n).public_key()


@pytest.fixture
def checks(monkeypatch):
    """Every signature check of the walk: (parent key type, parent key size, seconds)."""
    calls = []
    real = ekcert._issued_by

    def issued_by(child, parent):
        t = time.perf_counter()
        try:
            return real(child, parent)
        finally:
            pk = parent.public_key()
            size = pk.parameters().parameter_numbers().p.bit_length() if isinstance(pk, dsa.DSAPublicKey) else \
                getattr(pk, "key_size", 0)
            calls.append((type(pk).__name__, size, time.perf_counter() - t))
    monkeypatch.setattr(ekcert, "_issued_by", issued_by)
    return calls


def _request(ek_public: bytes, ak_public: bytes, leaf: bytes, chain: list[bytes]) -> dict:
    return {"ek_public": S._b64(ek_public), "ak_public": S._b64(ak_public), "ek_certificate": S._b64(leaf),
            "ek_chain": [S._b64(c) for c in chain], "challenge": S._b64(b"12345678")}


# === A4-1 =================================================================================================================
def test_a4_1_a_chain_certificate_with_a_costly_dsa_key_is_ignored(tmp_path, dsa_key, dsa_chain, checks):
    """The A-2 rule, applied to every key type: a TPM-supplied CA certificate whose key costs more to check than any
    stored CA key is ignored, not checked six times per request. FAILS on 5d3df91: 66 checks under 10,000-bit DSA keys."""
    sim = S.SimTPM(tmp_path)
    v = Verifier(ekcert.TrustStore(), S.WK, tmp_path / "state")
    t0 = time.process_time()
    sess = v.create_session(_request(sim.ek_public, sim.ak_public, _leaf(sim.ek.public_key(), dsa_key), dsa_chain),
                            client="203.0.113.9")
    cpu = time.process_time() - t0
    assert not sess["ek_certificate"]["ok"]
    costly = [c for c in checks if c[0].startswith("DSA") and c[1] > 4096]
    assert not costly, (f"_slow_key(decoy) == {ekcert._slow_key(x509.load_der_x509_certificate(dsa_chain[5]))!r}; "
                        f"{len(costly)} signature checks under 10,000-bit DSA keys ({sum(c[2] for c in costly):.3f} s), "
                        f"{len(checks)} checks in all; create_session took {cpu:.3f} s of CPU for one request")


def test_a4_1_control_no_stored_ca_key_is_dsa():
    """Ignoring TPM-supplied DSA keys drops no genuine chain: data/tpm-roots has RSA and EC keys only. PASSES."""
    kinds = set()
    for p in (REPO / "data" / "tpm-roots").rglob("*"):
        if p.suffix.lower() not in (".cer", ".crt", ".pem", ".der"):
            continue
        b = p.read_bytes()
        try:
            c = x509.load_pem_x509_certificate(b) if b.startswith(b"-----") else x509.load_der_x509_certificate(b)
            kinds.add(type(c.public_key()).__name__)
        except ValueError:
            continue
    assert kinds and not any("DSA" in k for k in kinds), kinds


def test_a4_1_control_one_decoy_check_costs_more_than_a_hundred_rsa_checks(dsa_key, dsa_chain, plain_rsa):
    """The measurement behind A4-1 (PASSES on any version): one failing check under a 10,000-bit DSA key against an RSA
    2048 check, by `ekcert._issued_by` directly."""
    child = x509.load_der_x509_certificate(dsa_chain[0])
    decoy = x509.load_der_x509_certificate(dsa_chain[5])
    t = time.perf_counter()
    for _ in range(5):
        assert not ekcert._issued_by(child, decoy)
    dsa_ms = (time.perf_counter() - t) / 5 * 1000
    rsa_child = x509.load_der_x509_certificate(_ca(plain_rsa.public_key(), plain_rsa, 1))
    t = time.perf_counter()
    for _ in range(50):
        assert ekcert._issued_by(rsa_child, rsa_child)
    rsa_ms = (time.perf_counter() - t) / 50 * 1000
    print(f"10,000-bit DSA decoy: {dsa_ms:.2f} ms per check; RSA 2048: {rsa_ms:.3f} ms per check")
    assert dsa_ms > 100 * rsa_ms


@pytest.fixture(scope="module")
def plain_rsa():
    return rsa.generate_private_key(65537, 2048)


@pytest.fixture(scope="module")
def rsa_chain():
    """16 self-issued CAs named X under ONE ordinary RSA 2048 key (e = 65537): the review's 81-check case."""
    k = rsa.generate_private_key(65537, 2048)
    return [k], [_ca(k.public_key(), k, 300 + i) for i in range(16)]


# === A4-2 =================================================================================================================
def test_a4_2_a_request_refused_without_a_session_costs_no_signature_check(tmp_path, rsa_chain, checks):
    """Every refusal that creates no session (so no per-address session limit counts it) comes before the EK chain's
    signature checks, as the A-2 fix says of the challenge. FAILS on 5d3df91: the walk runs (81 checks with 16 ordinary
    RSA 2048 CAs), then make_credential raises ValueError and no session exists."""
    keys, chain = rsa_chain
    area, pub = even_l1_area()
    sim = S.SimTPM(tmp_path)
    v = Verifier(ekcert.TrustStore(), S.WK, tmp_path / "state")
    template = s.check_endorsement_key(s.parse_public(area))
    try:
        v.create_session(_request(area, sim.ak_public, _leaf(pub, keys[0]), chain), client="203.0.113.9")
    except ValueError as exc:       # VerifierError included
        refused = f"{type(exc).__name__}: {exc}"
    else:
        refused = None
    assert refused is not None and v.sessions == {}
    assert not checks, (f"check_endorsement_key gave {template}; refused ({refused}) with no session after {len(checks)} "
                        "signature checks")


def test_a4_2_the_per_address_session_limit_never_counts_such_requests(tmp_path, dsa_key, dsa_chain, checks):
    """Over HTTP, with max_sessions_per_client=1: requests from one address beyond the first should be refused (429) or
    cost no signature check. FAILS on 5d3df91: every request gets 400 after the whole walk (66 checks under 10,000-bit DSA
    keys each, about 0.7 s), none is ever limited."""
    area, pub = even_l1_area()
    sim = S.SimTPM(tmp_path)
    v = Verifier(ekcert.TrustStore(), S.WK, tmp_path / "state", max_sessions_per_client=1)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(v))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    body = json.dumps(_request(area, sim.ak_public, _leaf(pub, dsa_key), dsa_chain)).encode()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/v1/sessions"
    statuses, walls, per_request = [], [], []
    try:
        for _ in range(4):
            before = len(checks)
            t = time.perf_counter()
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    statuses.append(r.status)
            except urllib.error.HTTPError as e:
                statuses.append(e.code)
            walls.append(time.perf_counter() - t)
            per_request.append(len(checks) - before)
    finally:
        httpd.shutdown()
    print(f"statuses {statuses}; signature checks per request {per_request}; seconds per request "
          f"{[round(w, 3) for w in walls]}; open sessions {len(v.sessions)}")
    assert v.sessions == {}
    beyond_the_limit = [n for st, n in zip(statuses[1:], per_request[1:]) if st != 429]
    assert not any(beyond_the_limit), (f"statuses {statuses}, signature checks per request {per_request}, seconds "
                                       f"{[round(w, 3) for w in walls]}: the address's session limit (1) never applied")


def test_a4_2_control_an_odd_modulus_request_is_counted_by_the_limit(tmp_path, rsa_chain):
    """Control (PASSES): the same crafted request with an ordinary EK creates a session, so the limit applies."""
    keys, chain = rsa_chain
    sim = S.SimTPM(tmp_path)
    v = Verifier(ekcert.TrustStore(), S.WK, tmp_path / "state", max_sessions_per_client=1)
    req = _request(sim.ek_public, sim.ak_public, _leaf(sim.ek.public_key(), keys[0]), chain)
    assert not v.create_session(req, client="203.0.113.9")["ek_certificate"]["ok"]
    with pytest.raises(VerifierClientLimit):
        v.create_session(req, client="203.0.113.9")
