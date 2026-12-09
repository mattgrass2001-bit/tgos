"""TPM2_MakeCredential implemented on the verifier side (TPM 2.0 Part 1 §24 "Credential Protection").

Purpose: prove that an attestation key (identified by its Name) is resident in the same TPM as an endorsement
key (whose certificate chains to a TPM manufacturer). Only the TPM holding the EK private key can recover the
seed, and the TPM releases the credential only if the named object (the AK) is loaded in it.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import struct

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms

try:  # cryptography >= 47 moved CFB (required by the TPM spec) to the "decrepit" namespace
    from cryptography.hazmat.decrepit.ciphers.modes import CFB
except ImportError:  # pragma: no cover - older cryptography
    from cryptography.hazmat.primitives.ciphers.modes import CFB

from .structures import ALG_AES, ALG_CFB, ALG_ECC, ALG_RSA, DIGEST_SIZES, PublicArea, TPMParseError, hash_name

TPM2_TOOLS_CRED_MAGIC = 0xBADCC0DE
TPM2_TOOLS_CRED_VERSION = 1


def _label(text: str) -> bytes:
    return text.encode() + b"\x00"


def kdfa(hash_alg: int, key: bytes, label: str, context_u: bytes, context_v: bytes, bits: int) -> bytes:
    """SP 800-108 counter-mode KDF with HMAC, as specified for TPM 2.0 (label is NUL-terminated)."""
    name = hash_name(hash_alg)
    out, counter = b"", 1
    while len(out) * 8 < bits:
        msg = struct.pack(">I", counter) + _label(label) + context_u + context_v + struct.pack(">I", bits)
        out += hmac.new(key, msg, name).digest()
        counter += 1
    nbytes = (bits + 7) // 8
    out = bytearray(out[:nbytes])
    if bits % 8:
        out[0] &= (1 << (bits % 8)) - 1
    return bytes(out)


def kdfe(hash_alg: int, z: bytes, label: str, party_u: bytes, party_v: bytes, bits: int) -> bytes:
    """SP 800-56A concatenation KDF as specified for TPM 2.0 ECC secret sharing."""
    name = hash_name(hash_alg)
    out, counter = b"", 1
    while len(out) * 8 < bits:
        out += hashlib.new(name, struct.pack(">I", counter) + z + _label(label) + party_u + party_v).digest()
        counter += 1
    return out[:(bits + 7) // 8]


def _tpm2b(data: bytes) -> bytes:
    return struct.pack(">H", len(data)) + data


def _encrypt_seed(ek: PublicArea) -> tuple[bytes, bytes]:
    """Return (seed, encrypted_secret_contents) for the EK's key type."""
    digest_size = DIGEST_SIZES[ek.name_alg]
    if ek.type == ALG_RSA:
        seed = os.urandom(digest_size)
        h = {"sha1": hashes.SHA1, "sha256": hashes.SHA256, "sha384": hashes.SHA384, "sha512": hashes.SHA512}[hash_name(ek.name_alg)]()
        enc = ek.public_key().encrypt(seed, padding.OAEP(mgf=padding.MGF1(h), algorithm=h, label=_label("IDENTITY")))
        return seed, enc
    if ek.type == ALG_ECC:
        ek_key = ek.public_key()
        eph = ec.generate_private_key(ek_key.curve)
        z = eph.exchange(ec.ECDH(), ek_key)
        size = (ek_key.curve.key_size + 7) // 8
        nums = eph.public_key().public_numbers()
        eph_x, eph_y = nums.x.to_bytes(size, "big"), nums.y.to_bytes(size, "big")
        seed = kdfe(ek.name_alg, z, "IDENTITY", eph_x, ek.ecc_x, digest_size * 8)
        return seed, _tpm2b(eph_x) + _tpm2b(eph_y)  # TPMS_ECC_POINT
    raise TPMParseError("EK must be an RSA or ECC storage key")


def make_credential(ek: PublicArea, credential: bytes, object_name: bytes) -> tuple[bytes, bytes]:
    """Return (TPM2B_ID_OBJECT, TPM2B_ENCRYPTED_SECRET), both marshalled with their size prefixes."""
    if ek.sym_alg != ALG_AES or ek.sym_mode != ALG_CFB:
        raise TPMParseError("EK symmetric definition must be AES-CFB (TCG EK templates)")
    digest_size = DIGEST_SIZES[ek.name_alg]
    if len(credential) > digest_size:
        raise ValueError("credential longer than the EK nameAlg digest")
    seed, secret = _encrypt_seed(ek)
    sym_key = kdfa(ek.name_alg, seed, "STORAGE", object_name, b"", ek.sym_bits)
    enc = Cipher(algorithms.AES(sym_key), CFB(bytes(16))).encryptor()
    enc_identity = enc.update(_tpm2b(credential)) + enc.finalize()
    hmac_key = kdfa(ek.name_alg, seed, "INTEGRITY", b"", b"", digest_size * 8)
    outer = hmac.new(hmac_key, enc_identity + object_name, hash_name(ek.name_alg)).digest()
    id_object = _tpm2b(_tpm2b(outer) + enc_identity)
    return id_object, _tpm2b(secret)


def tpm2_tools_credential_file(id_object: bytes, encrypted_secret: bytes) -> bytes:
    """Serialize like `tpm2_makecredential -o` so `tpm2_activatecredential -i` can consume it."""
    return struct.pack(">II", TPM2_TOOLS_CRED_MAGIC, TPM2_TOOLS_CRED_VERSION) + id_object + encrypted_secret
