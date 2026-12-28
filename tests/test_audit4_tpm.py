"""Fourth audit (2026-12-16), part A: the TPM identity and session-cost changes of E-243 to E-246, ported from the
auditor's proof tests (evidence/audit-2026-12-16-4/part-a/). UNIT: the real Verifier, its HTTP handler in-process and
the real ekcert walk; the TPM's key operations are simulated (tests/test_tpm_identity.py's Ek).

A4-1: `ekcert._slow_key` ignored only costly RSA keys; a TPM-supplied chain certificate with a 10,000-bit DSA key cost
      about 11 ms per check. Now only RSA (e = 65537, at most 4096 bits) and EC on P-256, P-384 or P-521 enter the pool.
A4-2: a request refused after the chain walk creates no session, so the per-address session limit never counted it. An
      L-1 area with an even modulus passed the template rule, got the whole walk, then make_credential raised. Now the
      credential is made before the walk.
A4-3: the L-1 rule checks the area the client presents; only the AK's qualifiedSigner ties it to the TPM's key. In
      `report` mode the H-1 key presented as L-1 gives a second pseudonym; the result now says it is unbound.
"""
from __future__ import annotations

import base64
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
from cryptography.hazmat.primitives.asymmetric import dsa, ec, rsa
from cryptography.x509.oid import NameOID

import keyproof_support as kp
import test_ima_seal as S
import test_tpm_identity as I
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce
from tgos.tpm import ekcert
from tgos.tpm import structures as s
from tgos.verifier import service
from tgos.verifier.service import Verifier, VerifierClientLimit


REPO = Path(__file__).resolve().parents[1]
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


# === A4-1: other key types ===============================================================================

def _key_cert(public_key) -> x509.Certificate:
    signer = ec.generate_private_key(ec.SECP256R1())
    return x509.load_der_x509_certificate(_ca(public_key, signer, 7))


@pytest.mark.parametrize("make", [
    lambda: dsa.generate_private_key(2048).public_key(),
    lambda: ec.generate_private_key(ec.BrainpoolP512R1()).public_key(),
    lambda: ec.generate_private_key(ec.SECP256K1()).public_key(),
    lambda: rsa.generate_private_key(3, 2048).public_key(),
    lambda: rsa.generate_private_key(65537, 4608).public_key(),
], ids=["dsa-2048", "brainpool-p512", "secp256k1", "rsa-e3", "rsa-4608"])
def test_a4_1_only_the_stored_key_types_enter_the_pool(make):
    """`_slow_key` is an allow-list: any key type or curve that no stored CA uses is named. FAILS on 5d3df91 for DSA,
    Brainpool and secp256k1 (RSA was covered by E-246)."""
    assert ekcert._slow_key(_key_cert(make())) != ""


@pytest.mark.parametrize("make", [
    lambda: rsa.generate_private_key(65537, 2048).public_key(),
    lambda: rsa.generate_private_key(65537, 4096).public_key(),
    lambda: ec.generate_private_key(ec.SECP256R1()).public_key(),
    lambda: ec.generate_private_key(ec.SECP384R1()).public_key(),
    lambda: ec.generate_private_key(ec.SECP521R1()).public_key(),
], ids=["rsa-2048", "rsa-4096", "p256", "p384", "p521"])
def test_a4_1_control_the_stored_key_types_stay_in_the_pool(make):
    assert ekcert._slow_key(_key_cert(make())) == ""


def test_a4_1_control_every_stored_ca_key_is_of_an_allowed_type():
    """The allow-list drops no genuine chain: every CA key in data/tpm-roots that loads is RSA (e = 65537, at most 4096
    bits) or EC on P-256, P-384 or P-521. (Stored certificates are not filtered anyway; a TPM-supplied copy of one is.)"""
    seen = 0
    for p in (REPO / "data" / "tpm-roots").rglob("*"):
        if p.suffix.lower() not in (".cer", ".crt", ".pem", ".der"):
            continue
        b = p.read_bytes()
        try:
            c = x509.load_pem_x509_certificate(b) if b.startswith(b"-----") else x509.load_der_x509_certificate(b)
        except ValueError:
            continue
        seen += 1
        assert ekcert._slow_key(c) == "", (p.name, ekcert._slow_key(c))
    assert seen > 50


# === A4-3 =================================================================================================================


def h1_area_as_the_tpm_has_it(modulus: bytes) -> s.PublicArea:
    """The TPM's own public area of the H-1 key (TCG EK Credential Profile 2.6 Table 4, as the repository's tests give
    it): userWithAuth set, PolicyB, otherwise L-1's fields; this is the area whose Name the TPM puts in an AK's QN."""
    body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, I.H1_ATTRIBUTES) + I._tpm2b(I.H1_POLICY)
            + struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB) + struct.pack(">H", s.ALG_NULL)
            + struct.pack(">HI", 2048, 0) + I._tpm2b(modulus))
    return s.parse_public(I._tpm2b(body))


class _KeyProof:
    """The TPM's side of the key proof with `tpm_key` as its endorsement key."""
    def __init__(self, tpm_key: I.Ek, ak_public: bytes):
        self.ek, self.ek_public, self.ak_public = tpm_key.key, tpm_key.public, ak_public


def attest_presenting_signed(v: Verifier, presented_public: bytes, tpm_key: I.Ek, tpm_parent: s.PublicArea, certify: bool = False) -> dict:
    """An honest sealed protected boot. The client presents `presented_public` as its EK; the TPM activates the credential
    with `tpm_key` (its private key) and quotes with an AK created under `tpm_parent` (the TPM's real key)."""
    ak_key = rsa.generate_private_key(65537, 2048)
    ak_public = S._public_area(ak_key, False)
    ak_area = s.parse_public(ak_public)
    sess = v.create_session({"ek_public": S._b64(presented_public), "ak_public": S._b64(ak_public),
                             "ek_certificate": S._b64(tpm_key.cert)}, client="198.51.100.7")
    assert sess["ek_certificate"]["ok"] and sess["ek_certificate"]["trust"] == "physical", sess["ek_certificate"]
    secret = tpm_key.activate(base64.b64decode(sess["credential"]), ak_area.name)
    log_bytes, ima_bytes, pcrs, body = S.protected_boot()
    msg, sig = I._quote(ak_key, ak_area, tpm_parent, derive_nonce(sess["session_id"], secret), pcrs)
    ev = Evidence(session_id=sess["session_id"], ek_public=presented_public, ek_certificate=tpm_key.cert,
                  ak_public=ak_public, quote_message=msg, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: pcrs[p] for p in QUOTE_PCRS}}, event_log=log_bytes,
                  uefi_variables={n: (S.VEC / "fc45-generic" / "mok" / n).read_bytes() for n in S.MOK_NAMES},
                  runtime=dict(S.protected_runtime(body), virtualization="none"), ima_log=ima_bytes)
    if certify:
        ev.key_proof = [kp.answer(_KeyProof(tpm_key, ak_public), f) for f in kp.files_of(sess)]
    return v.appraise(sess["session_id"], json.loads(ev.to_json()))


def attest_presenting(v: Verifier, presented_public: bytes, tpm_key: I.Ek, tpm_parent: s.PublicArea, certify: bool = False) -> dict:
    return attest_presenting_signed(v, presented_public, tpm_key, tpm_parent, certify)["result"]


@pytest.fixture(scope="module")
def two_rsa_eks(tmp_path_factory):
    import datetime as dt
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from tgos.tpm import ekcert

    ca_key = ec.generate_private_key(ec.SECP384R1())
    ca_name = "Sim PTT EK Issuing CA"
    ca = (x509.CertificateBuilder().subject_name(I._name(ca_name)).issuer_name(I._name(ca_name))
          .public_key(ca_key.public_key()).serial_number(1).not_valid_before(I.NOW - dt.timedelta(days=1))
          .not_valid_after(I.NOW + dt.timedelta(days=3650))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .sign(ca_key, hashes.SHA384()))
    anchor = tmp_path_factory.mktemp("anchor") / "physical-anchor.pem"
    anchor.write_bytes(ca.public_bytes(serialization.Encoding.PEM))

    def trust():
        st = ekcert.TrustStore()
        st.add_file(anchor, "physical", label="sim-ptt-root")
        return st
    l1, h1 = I.Ek("rsa2048", ca_key, ca_name), I.Ek("rsa2048", ca_key, ca_name)
    return trust, l1, h1, h1_area_as_the_tpm_has_it(h1.area.rsa_modulus)


def _summary(result: dict) -> tuple[str, str, str]:
    return (result["verdicts"]["eac_linux_v2_platform_requirements"]["state"], result["verdicts"]["hardware_trust"],
            result["subject"]["ek_pseudonym"])


def test_a4_3_setting_the_h1_area_itself_is_refused_and_the_presented_area_is_l1(two_rsa_eks):
    """Setting (PASSES): the TPM's own H-1 area is refused by D-123; the L-1-shaped area with H-1's modulus is not."""
    _, _, h1, h1_tpm = two_rsa_eks
    assert s.check_endorsement_key(h1_tpm)
    assert s.check_endorsement_key(h1.area) == []
    assert h1.area.rsa_modulus == h1_tpm.rsa_modulus and h1.area.name != h1_tpm.name


def test_a4_3_enforce_mode_refuses_the_h1_key_presented_as_l1(two_rsa_eks, tmp_path):
    """D-123's one pseudonym per TPM rests on the qualifiedSigner check: the TPM attests honestly with its L-1 EK, then
    presents its H-1 key's modulus in an L-1-shaped area. With `enforce` (the `tgos verifier` default) the quote names
    the H-1 area, not the presented one, so the second attempt is not met and untrusted. This pins the defense (it
    passed on 5d3df91 too; nothing tested it there)."""
    trust, l1, h1, h1_tpm = two_rsa_eks
    v = Verifier(trust(), S.WK, tmp_path / "state", qualified_signer="enforce")
    first = attest_presenting(v, l1.public, l1, l1.area)
    assert _summary(first)[:2] == ("met", "physical")
    second = attest_presenting(v, h1.public, h1, h1_tpm)
    assert _summary(second)[:2] == ("not_met", "untrusted"), _summary(second)


def test_a4_3_report_mode_marks_the_second_pseudonym_unbound(two_rsa_eks, tmp_path):
    """In `report` mode (the class default, for harnesses with placeholder signers) the same TPM's H-1 key presented as
    L-1 still gets `met` with another pseudonym, but the result says that pseudonym is not bound to the TPM's key.
    FAILS on 5d3df91: the result has no `ek_pseudonym_bound`."""
    trust, l1, h1, h1_tpm = two_rsa_eks
    v = Verifier(trust(), S.WK, tmp_path / "state", qualified_signer="report")
    first = attest_presenting(v, l1.public, l1, l1.area, certify=True)        # since D-365 the pseudonym needs this proof too
    second = attest_presenting(v, h1.public, h1, h1_tpm)
    assert _summary(first)[2] != _summary(second)[2]
    assert first["subject"].get("ek_pseudonym_bound") is True
    assert second["subject"].get("ek_pseudonym_bound") is False, second["subject"]
    assert "ek_pseudonym_bound" in second["subject"]["note"]


# === Checked and sound: the walk change refuses no genuine CA shape =========================================

PEM = serialization.Encoding.PEM


def _named_ca(subject: str, issuer: str, public_key, signer, serial: int) -> x509.Certificate:
    return (x509.CertificateBuilder().subject_name(I._name(subject)).issuer_name(I._name(issuer)).public_key(public_key)
            .serial_number(serial).not_valid_before(NOW - dt.timedelta(days=1))
            .not_valid_after(NOW + dt.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(signer, hashes.SHA384()))


def _store(tmp_path, anchor: x509.Certificate) -> ekcert.TrustStore:
    p = tmp_path / "anchor.pem"
    p.write_bytes(anchor.public_bytes(PEM))
    st = ekcert.TrustStore()
    st.add_file(p, "physical", label="test-root")
    return st


def test_sound_a_key_rollover_self_issued_ca_still_chains(tmp_path):
    """Root (old key) is the anchor; the TPM sends NewWithOld (subject = issuer = Root, new key, signed by the old key)
    and the issuing CA signed by the new key."""
    old, new, iss = (ec.generate_private_key(ec.SECP384R1()) for _ in range(3))
    root = _named_ca("Root", "Root", old.public_key(), old, 1)
    new_with_old = _named_ca("Root", "Root", new.public_key(), old, 2)
    issuing = _named_ca("Issuing", "Root", iss.public_key(), new, 3)
    ek = I.Ek("rsa2048", iss, "Issuing")
    res = ekcert.validate_ek_certificate(ek.cert, ek.area, _store(tmp_path, root),
                                         extra_intermediates=[new_with_old.public_bytes(DER), issuing.public_bytes(DER)])
    assert res.ok and res.trust == "physical", res.problems


def test_sound_a_self_signed_and_cross_signed_root_chains_whatever_comes_first(tmp_path):
    """A is the anchor; B exists self-signed and cross-signed by A; the TPM sends the self-signed copy first. The walk
    takes B (self-signed), then may not take it again, and goes on with the cross-signed copy to A."""
    a, b, iss = (ec.generate_private_key(ec.SECP384R1()) for _ in range(3))
    anchor = _named_ca("A", "A", a.public_key(), a, 1)
    b_self = _named_ca("B", "B", b.public_key(), b, 2)
    b_cross = _named_ca("B", "A", b.public_key(), a, 3)
    issuing = _named_ca("Issuing", "B", iss.public_key(), b, 4)
    ek = I.Ek("rsa2048", iss, "Issuing")
    res = ekcert.validate_ek_certificate(ek.cert, ek.area, _store(tmp_path, anchor),
                                         extra_intermediates=[c.public_bytes(DER) for c in (b_self, b_cross, issuing)])
    assert res.ok and res.trust == "physical", res.problems


def test_a4_3_verify_result_names_an_unbound_pseudonym(two_rsa_eks, tmp_path, capsys):
    """Review RA4-5: `tgos verify-result` says so when the verifier marked the pseudonym unbound. The exit code stays 0
    for a matching pseudonym: the key behind it is in the attesting TPM (it activated the credential), so the match is
    true; what the flag warns of is that the same TPM can have another pseudonym. FAILS on 5d3df91 (no flag)."""
    from tgos import cli
    trust, l1, h1, h1_tpm = two_rsa_eks
    v = Verifier(trust(), S.WK, tmp_path / "state", qualified_signer="report")
    pin = ["--public-key", v.public_key_b64]
    for name, signed, unbound in (("L-1", attest_presenting_signed(v, l1.public, l1, l1.area, certify=True), False),
                                  ("H-1 as L-1", attest_presenting_signed(v, h1.public, h1, h1_tpm), True)):
        f = tmp_path / f"{name}.json"
        f.write_text(json.dumps(signed))
        subject = signed["result"]["subject"]
        args = ["verify-result", str(f), *pin, "--expect-ak-name", subject["ak_name"],
                "--expect-ek-pseudonym", subject["ek_pseudonym"]]
        assert subject["ek_pseudonym_bound"] is (not unbound), name
        assert cli.main(args) == 0, (name, capsys.readouterr().out)
        out = capsys.readouterr().out
        assert ("ek_pseudonym_bound is false" in out) == unbound, (name, out)
