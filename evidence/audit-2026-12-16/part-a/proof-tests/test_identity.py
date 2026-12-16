"""A-1: one TPM has as many `ek_pseudonym` identities as it has certified endorsement keys.

docs/attestation-protocol.md section 5.2 says: "One TPM therefore has one pseudonym, whatever encoding its request used",
and D-041 / KI-65 present the pseudonym as the way to ban or rate-limit a TPM. The pseudonym is an HMAC over the EK's
public key (service.Verifier.ek_pseudonym). A TPM 2.0 has one certified EK per TCG EK template its maker provisioned:
the Intel PTT of the development PC stores three EK certificates, RSA-2048 (NV 0x01C00002), ECC P-256 (0x01C0000A) and
ECC P-384 high range (0x01C00016), each `ok=True, trust=physical, key matches`
(evidence/physical/intel-ptt-ek-chain.md, PHYSICAL). The verifier accepts RSA and ECC EKs (D-120: an ECC EK stays
accepted). So the owner of one TPM gets three unrelated pseudonyms, each with `met` and `hardware_trust: physical`, and
a ban by pseudonym is evaded by switching the EK.

Everything below is the real Verifier (qualified-signer check enforced, as `tgos verifier` does). Only the TPM's key
operations are simulated: ActivateCredential for RSA (OAEP) and ECC (ECDH + KDFe) EKs, and an RSA AK created under the
EK that the session presents. The EK certificates are made here under a throw-away physical anchor; nothing is a real
TPM's certificate. UNIT.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import struct

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms

try:
    from cryptography.hazmat.decrepit.ciphers.modes import CFB
except ImportError:  # pragma: no cover
    from cryptography.hazmat.primitives.ciphers.modes import CFB

import test_ima_seal as S
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce
from tgos.tpm import credential as cred
from tgos.tpm import ekcert
from tgos.tpm import structures as s
from tgos.verifier.service import Verifier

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


def test_control_each_ek_of_the_simulated_tpm_attests_with_met_and_physical_trust(tpm, tmp_path):
    """The harness is honest: each EK alone gives `met`, `hardware_trust: physical`, with the qualified signer
    enforced."""
    v = Verifier(tpm.trust(), S.WK, tmp_path / "state", qualified_signer="enforce")
    for kind, ek in tpm.eks.items():
        state, trust, _ = _summary(attest(v, ek))
        assert (state, trust) == ("met", "physical"), kind


def test_control_one_ek_keeps_one_pseudonym_across_sessions_and_aks(tpm, tmp_path):
    v = Verifier(tpm.trust(), S.WK, tmp_path / "state", qualified_signer="enforce")
    ek = tpm.eks["rsa2048"]
    assert _summary(attest(v, ek))[2] == _summary(attest(v, ek))[2]


def test_a1_one_tpm_has_one_ek_pseudonym_whichever_certified_ek_it_presents(tpm, tmp_path):
    """FAILS on cd9ac0a: three pseudonyms, each with `met` and physical trust, for one TPM."""
    v = Verifier(tpm.trust(), S.WK, tmp_path / "state", qualified_signer="enforce")
    seen = {kind: _summary(attest(v, ek)) for kind, ek in tpm.eks.items()}
    assert all(state == "met" and trust == "physical" for state, trust, _ in seen.values()), seen
    pseudonyms = {p for _, _, p in seen.values()}
    assert len(pseudonyms) == 1, (f"one TPM, {len(pseudonyms)} ek_pseudonym identities, each `met` with physical "
                                  f"trust: {seen}")
