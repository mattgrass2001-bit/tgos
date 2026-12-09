"""EK certificate provenance and credential protection tests.

Interoperability of make_credential with a real TPM is proven separately by lab/xcheck-credential.sh
(evidence/E-005/credential-xcheck.txt); these tests cover internal consistency and failure handling.
"""
from __future__ import annotations

import hashlib
import hmac
import struct
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms

from tgos.tpm import credential as c
from tgos.tpm import ekcert
from tgos.tpm import structures as s

VEC = Path(__file__).parent / "vectors"
VM = VEC / "fc45-generic"


def lab_store(klass="virtual") -> ekcert.TrustStore:
    st = ekcert.TrustStore()
    st.add_file(VEC / "lab-swtpm-ca-root.pem", klass, "lab-root")
    st.add_file(VEC / "lab-swtpm-ca-issuer.pem", klass, as_intermediate=True)
    return st


def ek():
    return s.parse_public((VM / "ek.pub").read_bytes())


def test_lab_ek_certificate_chains_and_is_virtual():
    res = ekcert.validate_ek_certificate((VM / "ek-rsa-cert.der").read_bytes(), ek(), lab_store())
    assert res.ok, res.problems
    assert res.trust == "virtual"
    assert res.key_matches_ek
    assert res.model == "swtpm" and res.manufacturer == "IBM (swtpm)"
    assert any("virtual TPM" in w for w in res.warnings)


def test_untrusted_without_anchor():
    res = ekcert.validate_ek_certificate((VM / "ek-rsa-cert.der").read_bytes(), ek(), ekcert.TrustStore())
    assert not res.ok and res.trust == "untrusted"


def test_cert_key_must_match_tpm_ek():
    ak = s.parse_public((VM / "ak.pub").read_bytes())
    res = ekcert.validate_ek_certificate((VM / "ek-rsa-cert.der").read_bytes(), ak, lab_store())
    assert not res.ok and not res.key_matches_ek


def test_swtpm_never_classified_physical_even_if_misconfigured():
    res = ekcert.validate_ek_certificate((VM / "ek-rsa-cert.der").read_bytes(), ek(), lab_store("physical"))
    assert res.trust == "virtual"


# --- credential protection round trip with a test-only EK private key ------------------------------------------
def _test_ek():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    n = priv.public_key().public_numbers().n.to_bytes(256, "big")
    tmpl = s.ek_template_rsa2048() if hasattr(s, "ek_template_rsa2048") else None
    area = struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, 0x000300B2) + struct.pack(">H", 32) + bytes.fromhex(
        "837197674484b3f81a90cc8d46a5d724fd52d76e06520b64f2a1da1b331469aa") + struct.pack(
        ">HHH", s.ALG_AES, 128, s.ALG_CFB) + struct.pack(">HHI", s.ALG_NULL, 2048, 0) + struct.pack(">H", 256) + n
    assert tmpl is None or tmpl
    return priv, s.parse_public(area, sized=False)


def _activate(priv, ek_area, id_object: bytes, secret: bytes, name: bytes) -> bytes:
    """Reference TPM2_ActivateCredential (Part 1 §24) used only to test make_credential."""
    seed = priv.decrypt(secret[2:], padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(),
                                                 label=b"IDENTITY\x00"))
    body = id_object[2:]
    hsize = struct.unpack(">H", body[:2])[0]
    outer, enc_identity = body[2:2 + hsize], body[2 + hsize:]
    hkey = c.kdfa(s.ALG_SHA256, seed, "INTEGRITY", b"", b"", 256)
    if not hmac.compare_digest(hmac.new(hkey, enc_identity + name, hashlib.sha256).digest(), outer):
        raise ValueError("integrity check failed")
    key = c.kdfa(s.ALG_SHA256, seed, "STORAGE", name, b"", 128)
    dec = Cipher(algorithms.AES(key), c.CFB(bytes(16))).decryptor()
    plain = dec.update(enc_identity) + dec.finalize()
    return plain[2:2 + struct.unpack(">H", plain[:2])[0]]


def test_make_credential_round_trip():
    priv, area = _test_ek()
    name = b"\x00\x0b" + hashlib.sha256(b"some ak").digest()
    idobj, sec = c.make_credential(area, b"\x42" * 32, name)
    assert _activate(priv, area, idobj, sec, name) == b"\x42" * 32


def test_wrong_name_fails_integrity():
    priv, area = _test_ek()
    name = b"\x00\x0b" + hashlib.sha256(b"some ak").digest()
    idobj, sec = c.make_credential(area, b"\x42" * 32, name)
    with pytest.raises(ValueError):
        _activate(priv, area, idobj, sec, b"\x00\x0b" + hashlib.sha256(b"other ak").digest())


def test_tpm2_tools_file_header():
    blob = c.tpm2_tools_credential_file(b"\x00\x01A", b"\x00\x01B")
    assert blob[:8] == bytes.fromhex("badcc0de00000001") and blob[8:] == b"\x00\x01A\x00\x01B"


def test_kdfa_masks_odd_bit_lengths():
    out = c.kdfa(s.ALG_SHA256, b"k" * 32, "TEST", b"", b"", 12)
    assert len(out) == 2 and out[0] < 16
