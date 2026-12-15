"""Reviewer: TPM-2/VER-2 pseudonym canonicalisation. Every encoding of one EK key gives one pseudonym; different keys
never share one. Encodings: TPM2B vs bare TPMT, exponent 0 vs 65537, a modulus with a leading zero byte (keyBits 2056),
authPolicy/attributes/symmetric/scheme bytes, ECC coordinates with and without leading zeros."""
from __future__ import annotations

import base64
import struct

from cryptography.hazmat.primitives.asymmetric import ec, rsa

import test_protocol_hardening as ph
from tgos.evidence import derive_nonce
from tgos.tpm import structures as s

_tpm2b = ph._tpm2b


def rsa_area(n: int, *, nbytes: int = 256, bits: int | None = None, exponent: int = 0, policy: bytes = b"",
             attrs: int = s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_RESTRICTED | s.OA_DECRYPT, sym=(s.ALG_AES, 128, s.ALG_CFB),
             name_alg: int = s.ALG_SHA256) -> bytes:
    symb = struct.pack(">HHH", *sym) if sym[0] != s.ALG_NULL else struct.pack(">H", s.ALG_NULL)
    return (struct.pack(">HHI", s.ALG_RSA, name_alg, attrs) + _tpm2b(policy) + symb + struct.pack(">H", s.ALG_NULL)
            + struct.pack(">HI", bits if bits is not None else nbytes * 8, exponent) + _tpm2b(n.to_bytes(nbytes, "big")))


def ecc_area(x: int, y: int, size: int = 32, curve: int = s.ECC_NIST_P256, policy: bytes = b"") -> bytes:
    return (struct.pack(">HHI", s.ALG_ECC, s.ALG_SHA256, s.OA_FIXED_TPM | s.OA_RESTRICTED | s.OA_DECRYPT) + _tpm2b(policy)
            + struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB) + struct.pack(">H", s.ALG_NULL)
            + struct.pack(">HH", curve, s.ALG_NULL) + _tpm2b(x.to_bytes(size, "big")) + _tpm2b(y.to_bytes(size, "big")))


def _verifier(tmp_path):
    tpm = ph.QNTPM(tmp_path / "tpm")
    return tpm, ph.verifier_for(tpm, tmp_path / "state")


def test_rv_every_encoding_of_one_rsa_key_has_one_pseudonym(tmp_path):
    _, v = _verifier(tmp_path)
    n = rsa.generate_private_key(65537, 2048).public_key().public_numbers().n
    encodings = [rsa_area(n), rsa_area(n, exponent=65537), _tpm2b(rsa_area(n)), rsa_area(n, nbytes=257),    # leading 0
                 rsa_area(n, policy=b"\x01" * 32), rsa_area(n, attrs=0), rsa_area(n, sym=(s.ALG_NULL, 0, 0)),
                 rsa_area(n, name_alg=s.ALG_SHA384)]
    assert s.parse_public(rsa_area(n, nbytes=257)).public_key().public_numbers().n == n
    names = {v.ek_pseudonym(e) for e in encodings}
    assert len(names) == 1, names


def test_rv_every_encoding_of_one_ecc_key_has_one_pseudonym(tmp_path):
    _, v = _verifier(tmp_path)
    while True:   # a point whose x has a leading zero byte, so that the short encoding differs
        k = ec.generate_private_key(ec.SECP256R1())
        nums = k.public_key().public_numbers()
        if nums.x < 2 ** 248:
            break
    encodings = [ecc_area(nums.x, nums.y), ecc_area(nums.x, nums.y, size=33), _tpm2b(ecc_area(nums.x, nums.y)),
                 ecc_area(nums.x, nums.y, policy=b"\x02" * 32)]
    short = (struct.pack(">HHI", s.ALG_ECC, s.ALG_SHA256, 0) + _tpm2b(b"") + struct.pack(">H", s.ALG_NULL)
             + struct.pack(">H", s.ALG_NULL) + struct.pack(">HH", s.ECC_NIST_P256, s.ALG_NULL)
             + _tpm2b(nums.x.to_bytes(31, "big")) + _tpm2b(nums.y.to_bytes(32, "big")))
    encodings.append(short)
    assert len({v.ek_pseudonym(e) for e in encodings}) == 1


def test_rv_different_keys_never_share_a_pseudonym(tmp_path):
    _, v = _verifier(tmp_path)
    seen = {}
    for i in range(40):
        k = rsa.generate_private_key(65537, 2048).public_key().public_numbers()
        seen.setdefault(v.ek_pseudonym(rsa_area(k.n)), []).append(i)
        seen.setdefault(v.ek_pseudonym(rsa_area(k.n, exponent=3)), []).append(("e3", i))   # same n, other key
        p = ec.generate_private_key(ec.SECP256R1()).public_key().public_numbers()
        seen.setdefault(v.ek_pseudonym(ecc_area(p.x, p.y)), []).append(("ecc", i))
    assert all(len(x) == 1 for x in seen.values())


def test_rv_leading_zero_modulus_ek_gets_the_same_pseudonym_through_the_verifier(tmp_path):
    """End to end in report mode: the TPM's EK re-encoded with a 257-byte modulus (keyBits 2056) is still the certified key
    (public_numbers equal) and must not mint a second trusted pseudonym."""
    tpm, v = _verifier(tmp_path)
    n = tpm.ek.public_key().public_numbers().n
    import test_audit_verifier as tav
    wrapped = _tpm2b(rsa_area(n, nbytes=257, policy=b"\x83" + bytes(31), attrs=s.parse_public(tpm.ek_public).attributes))
    results = [tav._appraise_with_ek(v, tpm, ek) for ek in (tpm.ek_public, wrapped)]
    assert results[1]["verdicts"]["hardware_trust"] == results[0]["verdicts"]["hardware_trust"] == "virtual"
    assert results[0]["subject"]["ek_pseudonym"] == results[1]["subject"]["ek_pseudonym"]
