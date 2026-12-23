"""The key proof: the TPM itself certifies the attestation key (AK), with keys that only this session's verifier and this
TPM know (D-365).

Why the credential (credential.py) is not enough: CVE-2026-6726 and CVE-2026-6727, flaws of the TPM 2.0 reference code
that most makers' firmware is built on (CERT/CC VU#431093, 2026-08-11; KI-405). With the first, an administrator of the PC
can make a TPM release a credential for a key of which it holds only the public half. Whoever has the private half then
signs any quote. With the second, the time an RSA decryption takes gives the credential away, given enough decryptions.

What the Trusted Computing Group asks of a verifier (TCG VRT0010 and VRT0011; "EK-Based Key Attestation with TPM Firmware
Version", version 1.0), and what is done here:

  1. For each session the verifier makes KEYS fresh HMAC keys, restricted signing keys that sign nothing but what the TPM
     itself writes, and wraps each for the TPM's endorsement key (EK) in the form that TPM2_Import takes.
  2. The PC imports and loads each key and lets the TPM certify the AK with it (TPM2_Certify).
  3. The verifier checks each answer: the HMAC, which only it and that TPM can make; that the statement is TPM2_Certify's;
     and that it gives the AK's Name and, separately, the AK's Qualified Name as a child of this EK. A TPM without the repair
     can be made to certify a key of which it holds only the public half too, but then the two names are equal: they differ if
     and only if the key is inside the TPM (the TCG's extended guidance for VRT0010 and VRT0011, 2026-08-11).

The TCG says that this makes the proof hold on any TPM, repaired or not. Against CVE-2026-6727 it does
not help by itself, because an RSA EK decrypts these keys too. There the TCG asks for a strict time limit and for several
challenges at once, each of which has to be broken within it: KEYS here, and Verifier.answer_limit in verifier/service.py.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import struct
from dataclasses import dataclass

from .credential import _tpm2b, encrypt_seed, protect
from .structures import (ALG_AES, ALG_CFB, ALG_HMAC, ALG_KEYEDHASH, ALG_SHA256, OA_NO_DA, OA_RESTRICTED, OA_SIGN_ENCRYPT,
                         OA_USER_WITH_AUTH, TPM_GENERATED_VALUE, TPM_RH_ENDORSEMENT, TPM_ST_ATTEST_CERTIFY, PublicArea,
                         TPMParseError, ak_qualified_name_under_ek, hierarchy_qualified_name, parse_attest,
                         parse_signature)

KEYS = 3                    # challenges in one session
MAX_ANSWERS = 8             # answers read from one evidence body
MAX_MESSAGE = 1024          # bytes of one TPMS_ATTEST or TPMT_SIGNATURE; the genuine ones have 169 and 36
# A key that signs only what the TPM writes (restricted), needs no authorization value, and whose wrong use never counts
# towards the TPM's lockout (noDA). It can neither be fixedTPM nor fixedParent, because it comes from outside.
ATTRIBUTES = OA_SIGN_ENCRYPT | OA_RESTRICTED | OA_NO_DA | OA_USER_WITH_AUTH


@dataclass(frozen=True)
class Challenge:
    """What the verifier keeps of one HMAC key: the key, and the Name that the TPM gives it."""
    key: bytes
    name: bytes

    def qualified_name(self, ek: PublicArea) -> bytes:
        """The key's Qualified Name as a child of `ek`: what a statement signed with it carries as qualifiedSigner."""
        parent = hierarchy_qualified_name(TPM_RH_ENDORSEMENT)
        for name in (ek.name, self.name):
            parent = name[:2] + hashlib.sha256(parent + name).digest()
        return parent


def _public(unique: bytes) -> bytes:
    """TPMT_PUBLIC of a challenge's key: KEYEDHASH, its attributes, no policy, scheme HMAC with SHA-256, unique."""
    return (struct.pack(">HHI", ALG_KEYEDHASH, ALG_SHA256, ATTRIBUTES) + _tpm2b(b"") + struct.pack(">HH", ALG_HMAC, ALG_SHA256)
            + _tpm2b(unique))


def is_challenge(public: bytes) -> bool:
    """Whether the TPM2B_PUBLIC that a verifier sent is of exactly the kind that make_challenge() makes. The agent lets its TPM use no
    other key: the verifier's answer is not signed, and a key without noDA whose authorization value the agent does not know would
    raise the TPM's lockout counter with each use, which other systems on the PC (BitLocker with a PIN) feel."""
    return public == _tpm2b(_public(public[-32:]))


def make_challenge(ek: PublicArea) -> tuple[Challenge, dict[str, bytes]]:
    """A fresh HMAC key, and the three files with which tpm2_import takes it in under `ek`: public (TPM2B_PUBLIC), private
    (TPM2B_PRIVATE, the duplicate) and seed (TPM2B_ENCRYPTED_SECRET). check_endorsement_key() has accepted `ek`."""
    if ek.sym_alg != ALG_AES or ek.sym_mode != ALG_CFB or ek.name_alg != ALG_SHA256:
        raise TPMParseError("the EK must be a SHA-256 storage key with AES-CFB (TCG EK template L-1)")
    key, obfuscation = os.urandom(32), os.urandom(32)
    public = _public(hashlib.sha256(obfuscation + key).digest())
    name = struct.pack(">H", ALG_SHA256) + hashlib.sha256(public).digest()
    # TPMT_SENSITIVE: type, no authorization value, the obfuscation value (seedValue), the key
    sensitive = struct.pack(">H", ALG_KEYEDHASH) + _tpm2b(b"") + _tpm2b(obfuscation) + _tpm2b(key)
    seed, secret = encrypt_seed(ek, "DUPLICATE")
    return Challenge(key, name), {"public": _tpm2b(public), "private": _tpm2b(protect(ek, seed, name, _tpm2b(sensitive))),
                                  "seed": _tpm2b(secret)}


def problem(challenge: Challenge, ek: PublicArea, ak: PublicArea, message: bytes, signature: bytes) -> str | None:
    """Why (`message`, `signature`) does not prove that `ak` is in the TPM that holds `ek`; None if it does."""
    try:
        att, sig = parse_attest(message), parse_signature(signature)
    except TPMParseError as exc:
        return f"malformed: {exc}"
    if sig.sig_alg != ALG_HMAC or sig.hash_alg != ALG_SHA256:
        return "not signed with HMAC and SHA-256"
    digest = hashlib.sha256(att.raw).digest()       # TPM2_Certify signs the statement's hash, as every TPM signature does
    if not hmac.compare_digest(sig.hmac, hmac.new(challenge.key, digest, hashlib.sha256).digest()):
        return "the HMAC is not one made with this session's key"
    if att.magic != TPM_GENERATED_VALUE or att.type != TPM_ST_ATTEST_CERTIFY:
        return "the statement is not one of TPM2_Certify"
    if not hmac.compare_digest(att.qualified_signer, challenge.qualified_name(ek)):
        return "the key that signed is not this session's key under the presented EK"
    if not hmac.compare_digest(att.certified_name, ak.name):
        return "the statement is about another key"
    # The TCG asks a verifier to refuse equal, empty and unlike names (another hash algorithm or length). The comparison with
    # the one right Qualified Name covers all of these; the first condition says the rule itself.
    if (att.certified_qualified_name == att.certified_name
            or not hmac.compare_digest(att.certified_qualified_name, ak_qualified_name_under_ek(ek, ak))):
        return "the statement does not place the key inside the TPM, as a child of the presented EK"
    return None


def problems(challenges: tuple[Challenge, ...], ek: PublicArea, ak: PublicArea,
             answers: list[tuple[bytes, bytes]]) -> list[str]:
    """What is wrong with the answers of one session, in the order of its challenges; empty if every one proves the key."""
    if not challenges or len(answers) != len(challenges):        # no challenge proves nothing
        return [f"{len(answers)} answers to {len(challenges)} challenges"]
    found = [(n, problem(c, ek, ak, *a)) for n, (c, a) in enumerate(zip(challenges, answers, strict=True), 1)]
    return [f"answer {n}: {why}" for n, why in found if why]
