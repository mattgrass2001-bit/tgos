"""A-3: check_attestation_key reads the AK's size from its declared keyBits, not from its modulus.

INV-09 asks for "an RSA key of at least 2048 bits". parse_public (src/tgos/tpm/structures.py) only checks that the
modulus field has keyBits / 8 bytes, and check_attestation_key compares keyBits with 2048. A 1024-bit modulus written
as 256 bytes with leading zero bytes is a 1024-bit key with keyBits 2048, and it is accepted, by create_session and by
verify_quote. No TPM makes such a key (TPM2_Create fills the modulus), and the AK has to be an object loaded in the TPM
for credential activation; whether a TPM would activate a credential for a public-only object from TPM2_LoadExternal
(the one way to load a key the owner chose) was not run here (THEORETICAL; the reference code refuses authorisation
for public-only objects, from memory). So no attack is shown: the check itself is wrong. UNIT.
"""
from __future__ import annotations

import struct

from cryptography.hazmat.primitives.asymmetric import rsa

from tgos.tpm import structures as s

AK_ATTRS = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_USER_WITH_AUTH | s.OA_RESTRICTED
            | s.OA_SIGN_ENCRYPT)


def _ak(bits: int, declared: int = 2048) -> s.PublicArea:
    n = rsa.generate_private_key(65537, bits).public_key().public_numbers().n.to_bytes(declared // 8, "big")

    def t2(b: bytes) -> bytes:
        return struct.pack(">H", len(b)) + b
    body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, AK_ATTRS) + t2(b"") + struct.pack(">H", s.ALG_NULL)
            + struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + struct.pack(">HI", declared, 0) + t2(n))
    return s.parse_public(t2(body))


def test_control_a_2048_bit_ak_is_accepted():
    assert s.check_attestation_key(_ak(2048)) == []


def test_a3_a_1024_bit_ak_padded_to_256_bytes_is_refused():
    """FAILS on cd9ac0a: keyBits says 2048, the key has 1024 bits, and no problem is reported."""
    ak = _ak(1024)
    assert ak.public_key().key_size == 1024
    assert s.check_attestation_key(ak), "a 1024-bit RSA AK passes the 'at least 2048 bits' check"
