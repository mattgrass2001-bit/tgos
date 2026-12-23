"""The TPM's side of the key proof (tgos.tpm.keyproof, D-365) for tests with a simulated TPM: what TPM2_Import and TPM2_Certify do,
written from the TPM 2.0 Library (Part 1, protected storage; Part 3, the two commands). The keyword arguments make the wrong answers."""
from __future__ import annotations

import base64
import hashlib
import hmac
import struct

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms

from tgos.tpm import structures as s
from tgos.tpm.credential import CFB, kdfa


def _tpm2b(b: bytes) -> bytes:
    return struct.pack(">H", len(b)) + b


def import_key(ek, files: dict[str, bytes]) -> tuple[bytes, bytes]:
    """(HMAC key, its Name), as TPM2_Import takes it in under the private key `ek`. Raises AssertionError where a TPM would refuse."""
    public, duplicate, secret = (files[k][2:] for k in ("public", "private", "seed"))
    name = b"\x00\x0b" + hashlib.sha256(public).digest()
    seed = ek.decrypt(secret, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=b"DUPLICATE\x00"))
    size = struct.unpack(">H", duplicate[:2])[0]
    integrity, encrypted = duplicate[2:2 + size], duplicate[2 + size:]
    hmac_key = kdfa(s.ALG_SHA256, seed, "INTEGRITY", b"", b"", 256)
    assert hmac.compare_digest(hmac.new(hmac_key, encrypted + name, "sha256").digest(), integrity), "TPM_RC_INTEGRITY"
    dec = Cipher(algorithms.AES(kdfa(s.ALG_SHA256, seed, "STORAGE", name, b"", 128)), CFB(bytes(16))).decryptor()
    r = s.Reader(s.Reader(dec.update(encrypted) + dec.finalize()).tpm2b(), "TPMT_SENSITIVE")
    assert r.u16() == s.ALG_KEYEDHASH and r.tpm2b() == b""
    obfuscation, key = r.tpm2b(), r.tpm2b()
    r.expect_end()
    r = s.Reader(public, "TPMT_PUBLIC")
    assert (r.u16(), r.u16()) == (s.ALG_KEYEDHASH, s.ALG_SHA256)
    assert r.u32() == s.OA_SIGN_ENCRYPT | s.OA_RESTRICTED | s.OA_NO_DA | s.OA_USER_WITH_AUTH
    assert r.tpm2b() == b"" and (r.u16(), r.u16()) == (s.ALG_HMAC, s.ALG_SHA256)
    assert r.tpm2b() == hashlib.sha256(obfuscation + key).digest(), "TPM_RC_BINDING"
    return key, name


def answer(tpm, files: dict[str, bytes], *, name: bytes | None = None, qualified: bytes | None = None, signer: bytes | None = None,
           key: bytes | None = None, magic: int = s.TPM_GENERATED_VALUE, kind: int = s.TPM_ST_ATTEST_CERTIFY) -> tuple[bytes, bytes]:
    """(TPMS_ATTEST, TPMT_SIGNATURE) of TPM2_Certify over `tpm`'s AK with the key in `files`."""
    hmac_key, key_name = import_key(tpm.ek, files)
    ek, ak = s.parse_public(tpm.ek_public), s.parse_public(tpm.ak_public)
    under_ek = b"\x00\x0b" + hashlib.sha256(struct.pack(">I", s.TPM_RH_ENDORSEMENT) + ek.name).digest()
    att = (struct.pack(">IH", magic, kind)
           + _tpm2b(b"\x00\x0b" + hashlib.sha256(under_ek + key_name).digest() if signer is None else signer)
           + _tpm2b(b"") + struct.pack(">QIIBQ", 123456789, 7, 0, 1, 0x2024012500120000)
           + _tpm2b(ak.name if name is None else name)
           + _tpm2b(b"\x00\x0b" + hashlib.sha256(under_ek + ak.name).digest() if qualified is None else qualified))
    digest = hmac.new(hmac_key if key is None else key, hashlib.sha256(att).digest(), "sha256").digest()
    return att, struct.pack(">HH", s.ALG_HMAC, s.ALG_SHA256) + digest


def files_of(session: dict) -> list[dict[str, bytes]]:
    return [{k: base64.b64decode(v) for k, v in c.items()} for c in session["key_challenges"]]


def in_evidence(answers: list[tuple[bytes, bytes]]) -> list[dict[str, str]]:
    """The evidence's field `key_proof`."""
    return [{"message": base64.b64encode(m).decode(), "signature": base64.b64encode(sig).decode()} for m, sig in answers]
