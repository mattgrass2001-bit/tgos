"""E-246, D-123 and KI-148: the three findings of the third audit's TPM side (evidence/audit-2026-12-16/part-a/).

- A-1: one TPM had one ek_pseudonym per certified endorsement key. The development PC's Intel PTT carries three (RSA 2048,
  ECC P-256, ECC P-384; evidence/physical/intel-ptt-ek-chain.md, PHYSICAL), so its owner could present three unrelated
  identities, each `met` with physical trust, and evade a ban by pseudonym. Since D-123 the verifier takes only the TCG
  RSA 2048 EK of template L-1 (the key the agent recreates with `tpm2_createek -G rsa`, certificate at NV 0x01C00002),
  of which one TPM has exactly one.
- A-2: a session request made the verifier check up to 96 certificate signatures, under keys the client chose (a
  self-issued CA walked again at every step, RSA keys with a public exponent of thousands of bits), before a malformed
  challenge was refused. Now the challenge is checked first, a certificate already on the path is no candidate, and a
  TPM-supplied chain certificate with an RSA exponent other than 65537 or more than 4096 bits is ignored.
- A-3: the "RSA AK of at least 2048 bits" rule read the declared keyBits; a 1024-bit modulus padded with zero bytes
  passed. Now the modulus itself is measured.

The simulated multi-EK TPM, the attestation helper and the big-exponent key are the auditor's (kept as they ran in
evidence/audit-2026-12-16/part-a/proof-tests/). Everything is the real Verifier with the qualified signer enforced; only
the TPM's key operations are simulated. UNIT.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import math
import random
import struct
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
from cryptography.x509.oid import NameOID

try:
    from cryptography.hazmat.decrepit.ciphers.modes import CFB
except ImportError:  # pragma: no cover
    from cryptography.hazmat.primitives.ciphers.modes import CFB

import test_ima_seal as S
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce
from tgos.tpm import credential as cred
from tgos.tpm import ekcert
from tgos.tpm import structures as s
from tgos.verifier.service import Verifier, VerifierError

ROOT = Path(__file__).resolve().parents[1]

NOW = dt.datetime.now(dt.timezone.utc)
DER = serialization.Encoding.DER
PEM = serialization.Encoding.PEM
EK_EKU = x509.ObjectIdentifier("2.23.133.8.1")
EK_ATTRS = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_ADMIN_WITH_POLICY | s.OA_RESTRICTED
            | s.OA_DECRYPT)
DIGEST = {s.ALG_SHA256: hashes.SHA256, s.ALG_SHA384: hashes.SHA384}


def _tpm2b(b: bytes) -> bytes:
    return struct.pack(">H", len(b)) + b


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME, cn)]) if cn else x509.Name([])


class Ek:
    """One endorsement key of the simulated TPM: its private key, TPM public area (a TCG EK template) and certificate."""

    def __init__(self, kind: str, ca_key, ca_name: str):
        if kind == "rsa2048":                     # TCG template L-1
            self.key = rsa.generate_private_key(65537, 2048)
            self.public = S._public_area(self.key, True)
            self.name_alg, self.sym_bits = s.ALG_SHA256, 128
        else:                                     # L-2 (ECC P-256, SHA-256, AES-128) or H-3 (ECC P-384, SHA-384, AES-256)
            curve, cid, size, self.name_alg, self.sym_bits = (
                (ec.SECP256R1(), s.ECC_NIST_P256, 32, s.ALG_SHA256, 128) if kind == "ecc256" else
                (ec.SECP384R1(), s.ECC_NIST_P384, 48, s.ALG_SHA384, 256))
            self.key = ec.generate_private_key(curve)
            nums = self.key.public_key().public_numbers()
            self.x = nums.x.to_bytes(size, "big")
            body = (struct.pack(">HHI", s.ALG_ECC, self.name_alg, EK_ATTRS) + _tpm2b(S.EK_POLICY[:size] if size == 32
                                                                                     else bytes(48))
                    + struct.pack(">HHH", s.ALG_AES, self.sym_bits, s.ALG_CFB) + struct.pack(">H", s.ALG_NULL)
                    + struct.pack(">HH", cid, s.ALG_NULL) + _tpm2b(self.x) + _tpm2b(nums.y.to_bytes(size, "big")))
            self.public = _tpm2b(body)
        self.area = s.parse_public(self.public)
        self.cert = (x509.CertificateBuilder().subject_name(_name("")).issuer_name(_name(ca_name))
                     .public_key(self.key.public_key()).serial_number(x509.random_serial_number())
                     .not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=3650))
                     .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                     .add_extension(x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
                         x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:494E5443"),
                         x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "sim PTT"),
                         x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00020000")]))]), critical=True)
                     .add_extension(x509.ExtendedKeyUsage([EK_EKU]), critical=False)
                     .sign(ca_key, hashes.SHA256())).public_bytes(DER)

    def activate(self, cred_file: bytes, ak_name: bytes) -> bytes:
        """TPM2_ActivateCredential with this EK for the object named `ak_name`."""
        p = 8
        n = struct.unpack(">H", cred_file[p:p + 2])[0]
        id_obj = cred_file[p + 2:p + 2 + n]
        p += 2 + n
        m = struct.unpack(">H", cred_file[p:p + 2])[0]
        secret = cred_file[p + 2:p + 2 + m]
        h = DIGEST[self.name_alg]
        if isinstance(self.key, rsa.RSAPrivateKey):
            seed = self.key.decrypt(secret, padding.OAEP(mgf=padding.MGF1(h()), algorithm=h(), label=b"IDENTITY\x00"))
        else:
            xl = struct.unpack(">H", secret[:2])[0]
            ex = secret[2:2 + xl]
            yl = struct.unpack(">H", secret[2 + xl:4 + xl])[0]
            ey = secret[4 + xl:4 + xl + yl]
            eph = ec.EllipticCurvePublicNumbers(int.from_bytes(ex, "big"), int.from_bytes(ey, "big"),
                                                self.key.curve).public_key()
            z = self.key.exchange(ec.ECDH(), eph)
            seed = cred.kdfe(self.name_alg, z, "IDENTITY", ex, self.x, h.digest_size * 8)
        hl = struct.unpack(">H", id_obj[:2])[0]
        integrity, enc_identity = id_obj[2:2 + hl], id_obj[2 + hl:]
        hname = s.hash_name(self.name_alg)
        hmac_key = cred.kdfa(self.name_alg, seed, "INTEGRITY", b"", b"", h.digest_size * 8)
        assert hmac.compare_digest(hmac.new(hmac_key, enc_identity + ak_name, hname).digest(), integrity)
        sym = cred.kdfa(self.name_alg, seed, "STORAGE", ak_name, b"", self.sym_bits)
        dec = Cipher(algorithms.AES(sym), CFB(bytes(16))).decryptor()
        plain = dec.update(enc_identity) + dec.finalize()
        return plain[2:2 + struct.unpack(">H", plain[:2])[0]]


class MultiEkTPM:
    """One simulated TPM with the three certified EKs of the development PC's Intel PTT (E-015)."""

    def __init__(self, tmp_path, kinds=("rsa2048", "ecc256", "ecc384")):
        ca_key = ec.generate_private_key(ec.SECP384R1())
        ca_name = "Sim PTT EK Issuing CA"
        ca = (x509.CertificateBuilder().subject_name(_name(ca_name)).issuer_name(_name(ca_name))
              .public_key(ca_key.public_key()).serial_number(1).not_valid_before(NOW - dt.timedelta(days=1))
              .not_valid_after(NOW + dt.timedelta(days=3650))
              .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
              .sign(ca_key, hashes.SHA384()))
        self.anchor = tmp_path / "physical-anchor.pem"
        self.anchor.write_bytes(ca.public_bytes(PEM))
        self.eks = {k: Ek(k, ca_key, ca_name) for k in kinds}

    def trust(self) -> ekcert.TrustStore:
        st = ekcert.TrustStore()
        st.add_file(self.anchor, "physical", label="sim-ptt-root")
        return st


def _quote(ak_key, ak_area, ek_area, nonce, pcrs):
    """TPM2_Quote by an RSA AK created under `ek_area` (so qualifiedSigner is the AK's QN under that EK)."""
    digest = hashlib.sha256(b"".join(pcrs[p] for p in sorted(QUOTE_PCRS))).digest()
    qn = s.ak_qualified_name_under_ek(ek_area, ak_area)
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + _tpm2b(qn) + _tpm2b(nonce)
           + struct.pack(">QIIB", 123456789, 7, 0, 1) + struct.pack(">Q", 0x2024012500120000)
           + s.marshal_pcr_selection_list([s.PCRSelection(s.ALG_SHA256, tuple(sorted(QUOTE_PCRS)))]) + _tpm2b(digest))
    sig = ak_key.sign(att, padding.PKCS1v15(), hashes.SHA256())
    return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(sig)


def attest(v: Verifier, ek: Ek) -> dict:
    """A whole attestation of an honest, sealed Protected Gaming Mode boot, with a fresh AK under `ek`."""
    ak_key = rsa.generate_private_key(65537, 2048)
    ak_public = S._public_area(ak_key, False)
    ak_area = s.parse_public(ak_public)
    sess = v.create_session({"ek_public": S._b64(ek.public), "ak_public": S._b64(ak_public),
                             "ek_certificate": S._b64(ek.cert)}, client="198.51.100.7")
    assert sess["ek_certificate"]["ok"] and sess["ek_certificate"]["trust"] == "physical", sess["ek_certificate"]
    secret = ek.activate(base64.b64decode(sess["credential"]), ak_area.name)
    log_bytes, ima_bytes, pcrs, body = S.protected_boot()
    msg, sig = _quote(ak_key, ak_area, ek.area, derive_nonce(sess["session_id"], secret), pcrs)
    ev = Evidence(session_id=sess["session_id"], ek_public=ek.public, ek_certificate=ek.cert, ak_public=ak_public,
                  quote_message=msg, quote_signature=sig, quoted_pcrs={"sha256": {p: pcrs[p] for p in QUOTE_PCRS}},
                  event_log=log_bytes,
                  uefi_variables={n: (S.VEC / "fc45-generic" / "mok" / n).read_bytes() for n in S.MOK_NAMES},
                  runtime=dict(S.protected_runtime(body), virtualization="none"), ima_log=ima_bytes)
    return v.appraise(sess["session_id"], json.loads(ev.to_json()))["result"]




def _summary(result: dict) -> tuple[str, str, str]:
    return (result["verdicts"]["eac_linux_v2_platform_requirements"]["state"], result["verdicts"]["hardware_trust"],
            result["subject"]["ek_pseudonym"])


@pytest.fixture(scope="module")
def tpm(tmp_path_factory):
    return MultiEkTPM(tmp_path_factory.mktemp("multi-ek"))


# === A-1: one identity per TPM ===========================================================================================
def test_the_rsa_l1_ek_attests_with_met_and_physical_trust(tpm, tmp_path):
    v = Verifier(tpm.trust(), S.WK, tmp_path / "state", qualified_signer="enforce")
    first, second = _summary(attest(v, tpm.eks["rsa2048"])), _summary(attest(v, tpm.eks["rsa2048"]))
    assert first[:2] == ("met", "physical") and first[2] == second[2]


@pytest.mark.parametrize("kind", ["ecc256", "ecc384"])
def test_a1_another_certified_ek_of_the_same_tpm_gets_no_session(tpm, tmp_path, kind):
    """Before D-123 each gave `met`, physical trust and a pseudonym of its own (the auditor's A-1)."""
    v = Verifier(tpm.trust(), S.WK, tmp_path / "state", qualified_signer="enforce")
    ek = tpm.eks[kind]
    ak_public = S._public_area(rsa.generate_private_key(65537, 2048), False)
    with pytest.raises(VerifierError, match="template L-1.*D-123"):
        v.create_session({"ek_public": S._b64(ek.public), "ak_public": S._b64(ak_public),
                          "ek_certificate": S._b64(ek.cert)}, client="198.51.100.7")
    assert v.sessions == {}


def _rsa_area(n: bytes, attrs: int = EK_ATTRS, policy: bytes = S.EK_POLICY, name_alg: int = s.ALG_SHA256,
              sym: tuple[int, int, int] = (s.ALG_AES, 128, s.ALG_CFB), bits: int = 2048, exponent: int = 0) -> bytes:
    body = (struct.pack(">HHI", s.ALG_RSA, name_alg, attrs) + _tpm2b(policy) + struct.pack(">HHH", *sym)
            + struct.pack(">H", s.ALG_NULL) + struct.pack(">HI", bits, exponent) + _tpm2b(n))
    return _tpm2b(body)


N2048 = rsa.generate_private_key(65537, 2048).public_key().public_numbers().n.to_bytes(256, "big")


# The high-range RSA 2048 template H-1, as TCG EK Credential Profile 2.6 Table 4 gives it: L-1's fields except
# userWithAuth = 1 and the authPolicy PolicyB (SHA-256). A TPM can certify it too (NV index 0x01C00012).
H1_ATTRIBUTES = 0x000300F2
H1_POLICY = bytes.fromhex("CA3D0A99A2B93906F7A3342414EFCFB3A385D44CD1FD459089D19B5071C0B7A0")


def test_the_high_range_h1_template_differs_from_l1_in_attributes_and_policy():
    assert H1_ATTRIBUTES == EK_ATTRS | s.OA_USER_WITH_AUTH and H1_POLICY != S.EK_POLICY


@pytest.mark.parametrize("area", [
    _rsa_area(N2048, attrs=H1_ATTRIBUTES, policy=H1_POLICY),                                 # the high-range H-1
    _rsa_area(N2048, attrs=H1_ATTRIBUTES),                                                   # H-1's attributes only
    _rsa_area(N2048, policy=H1_POLICY),                                                      # H-1's policy only
    _rsa_area(N2048, attrs=EK_ATTRS | s.OA_USER_WITH_AUTH | s.OA_NO_DA, policy=b""),        # high-range-like
    _rsa_area(N2048, policy=hashlib.sha256(b"another policy").digest()),
    _rsa_area(N2048, exponent=65537),                                                        # another template, key
    _rsa_area(N2048, name_alg=s.ALG_SHA384),
    _rsa_area(N2048, sym=(s.ALG_AES, 256, s.ALG_CFB)),
    _rsa_area(rsa.generate_private_key(65537, 3072).public_key().public_numbers().n.to_bytes(384, "big"), bits=3072),
    _rsa_area(bytes(1) + N2048[1:]),                                                         # top byte zero
], ids=["h1", "h1-attributes", "h1-policy", "high-range-like", "policy", "explicit-exponent", "sha384", "aes256",
        "rsa3072", "short-modulus"])
def test_an_ek_area_that_is_not_template_l1_is_refused(area):
    assert s.check_endorsement_key(s.parse_public(area))


def test_every_ek_the_lab_recorded_is_template_l1():
    """The EKs of the genuine VIRTUAL vectors (swtpm, recreated by tpm2_createek -G rsa as the agent does)."""
    found = sorted((ROOT / "tests" / "vectors").glob("*/ek.pub"))
    assert len(found) >= 8
    for p in found:
        assert s.check_endorsement_key(s.parse_public(p.read_bytes())) == [], p


def test_the_test_tpm_and_the_template_agree():
    assert s.check_endorsement_key(s.parse_public(_rsa_area(N2048))) == []
    assert s.EK_L1_ATTRIBUTES == 0x000300B2 and s.EK_L1_POLICY == S.EK_POLICY


# === A-2: what a session request costs ===================================================================================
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


def _self_issued_ca(key) -> bytes:
    return (x509.CertificateBuilder().subject_name(X).issuer_name(X).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(NOW - dt.timedelta(days=1))
            .not_valid_after(NOW + dt.timedelta(days=100))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256())).public_bytes(DER)


def _crafted(tmp_path, keys) -> tuple:
    """A software 'TPM' (no TPM at all), a leaf for its EK issued by the first key, and self-issued CAs named X."""
    sim = S.SimTPM(tmp_path)
    leaf = (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(X).public_key(sim.ek.public_key())
            .serial_number(5).not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=100))
            .add_extension(x509.ExtendedKeyUsage([x509.ObjectIdentifier("2.23.133.8.1")]), critical=False)
            .sign(keys[0], hashes.SHA256())).public_bytes(DER)
    return sim, leaf, [_self_issued_ca(k) for k in keys]


@pytest.fixture(scope="module")
def plain_keys():
    return [rsa.generate_private_key(65537, 2048) for _ in range(16)]


@pytest.fixture(scope="module")
def big_keys():
    return [_big_exponent_key(i) for i in range(4)]


@pytest.fixture
def counted(monkeypatch):
    calls = []
    real = ekcert._issued_by

    def issued_by(child, parent):
        calls.append(1)
        return real(child, parent)
    monkeypatch.setattr(ekcert, "_issued_by", issued_by)
    return calls


def _request(sim, leaf: bytes, chain: list[bytes], challenge: bytes | None) -> dict:
    req = {"ek_public": S._b64(sim.ek_public), "ak_public": S._b64(sim.ak_public), "ek_certificate": S._b64(leaf),
           "ek_chain": [S._b64(c) for c in chain]}
    if challenge is not None:
        req["challenge"] = S._b64(challenge)
    return req


def test_an_honest_session_request_checks_one_or_two_signatures(tmp_path, counted):
    sim = S.SimTPM(tmp_path)
    trust = ekcert.TrustStore()
    trust.add_file(sim.ca_path, "virtual", label="tgos-test-anchor")
    sess = Verifier(trust, S.WK, tmp_path / "state").create_session(_request(sim, sim.ek_cert_der, [], b"12345678"),
                                                                    client="192.0.2.1")
    assert sess["ek_certificate"]["ok"] and len(counted) <= 2


@pytest.mark.parametrize("challenge", [b"x", b"y" * 65], ids=["short", "long"])
def test_a2_a_malformed_challenge_is_refused_before_any_signature_check(tmp_path, plain_keys, counted, challenge):
    sim, leaf, chain = _crafted(tmp_path, plain_keys)
    v = Verifier(ekcert.TrustStore(), S.WK, tmp_path / "state")
    with pytest.raises(VerifierError, match="challenge"):
        v.create_session(_request(sim, leaf, chain, challenge), client="203.0.113.9")
    assert v.sessions == {} and len(counted) == 0


def test_a2_a_self_issued_ca_is_not_walked_again(tmp_path, plain_keys, counted):
    """16 self-issued CAs named like the leaf's issuer: each is tried at most twice (first for the leaf, then once as
    a candidate for the CA chosen), not at each of the walk's six steps (96 before the fix)."""
    sim, leaf, chain = _crafted(tmp_path, plain_keys)
    sess = Verifier(ekcert.TrustStore(), S.WK, tmp_path / "state").create_session(
        _request(sim, leaf, chain, b"12345678"), client="203.0.113.9")
    assert not sess["ek_certificate"]["ok"]
    assert len(counted) <= 2 * len(chain), len(counted)


def test_a2_a_chain_certificate_with_a_costly_rsa_key_is_ignored(tmp_path, big_keys, counted):
    sim, leaf, chain = _crafted(tmp_path, big_keys)
    sess = Verifier(ekcert.TrustStore(), S.WK, tmp_path / "state").create_session(
        _request(sim, leaf, chain, b"12345678"), client="203.0.113.9")
    ek = sess["ek_certificate"]
    assert not ek["ok"] and len(counted) == 0
    assert sum("public exponent, not 65537" in w for w in ek["warnings"]) == len(chain), ek["warnings"]


def _ca_with_public_key(public_key, signer) -> x509.Certificate:
    der = (x509.CertificateBuilder().subject_name(X).issuer_name(X).public_key(public_key)
           .serial_number(x509.random_serial_number()).not_valid_before(NOW - dt.timedelta(days=1))
           .not_valid_after(NOW + dt.timedelta(days=100))
           .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
           .sign(signer, hashes.SHA256())).public_bytes(DER)
    return x509.load_der_x509_certificate(der)


def test_a2_an_rsa_key_above_4096_bits_is_costly_too(plain_keys):
    """A public key needs no private key: an odd 4,104-bit modulus (not a real key; only its size is read)."""
    n = (1 << 4103) | (random.Random(4104).getrandbits(4103) | 1)
    big = rsa.RSAPublicNumbers(65537, n).public_key()
    assert "4104 bits, more than 4096" in ekcert._slow_key(_ca_with_public_key(big, plain_keys[0]))
    n4096 = (1 << 4095) | (random.Random(4096).getrandbits(4095) | 1)
    assert ekcert._slow_key(_ca_with_public_key(rsa.RSAPublicNumbers(65537, n4096).public_key(), plain_keys[0])) == ""


def test_a2_every_stored_rsa_ca_key_would_pass_the_cost_rule():
    """No TPM maker's CA in data/tpm-roots has a key the rule ignores (181 RSA keys, all e = 65537, 2048 or 4096 bits)."""
    n = 0
    for p in (ROOT / "data" / "tpm-roots").rglob("*"):
        if p.suffix.lower() not in (".cer", ".crt", ".pem", ".der"):
            continue
        b = p.read_bytes()
        try:
            c = x509.load_pem_x509_certificate(b) if b.startswith(b"-----") else x509.load_der_x509_certificate(b)
        except ValueError:
            continue          # the non-strict copies, read by the lenient path, never TPM-supplied
        assert ekcert._slow_key(c) == "", p
        n += 1
    assert n >= 400


# === A-3: the AK's size is the modulus's =================================================================================
AK_ATTRS = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_USER_WITH_AUTH | s.OA_RESTRICTED
            | s.OA_SIGN_ENCRYPT)


def _ak(bits: int, declared: int = 2048) -> s.PublicArea:
    n = rsa.generate_private_key(65537, bits).public_key().public_numbers().n.to_bytes(declared // 8, "big")
    body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, AK_ATTRS) + _tpm2b(b"") + struct.pack(">H", s.ALG_NULL)
            + struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + struct.pack(">HI", declared, 0) + _tpm2b(n))
    return s.parse_public(_tpm2b(body))


def test_a_2048_bit_ak_is_accepted():
    assert s.check_attestation_key(_ak(2048)) == []


def test_a3_a_1024_bit_ak_padded_to_256_bytes_is_refused():
    ak = _ak(1024)
    assert ak.public_key().key_size == 1024
    assert "RSA AK shorter than 2048 bits" in s.check_attestation_key(ak)
