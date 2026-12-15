"""Reviewer: VER-3's strict base64 (b64decode(validate=True)) checks the alphabet only. The unused low bits of the last
character before '=' padding are not checked, so one Ed25519 signature has 16 accepted spellings (64 bytes -> 88
characters; the 86th character carries 2 data bits and 4 unused bits). binascii's strict_mode does not check those
bits either (Python 3.13: a2b_base64(b"AB==", strict_mode=True) == b"\\x00"); only re-encoding and comparing does."""
import base64

import test_protocol_hardening as ph
from tgos.evidence import derive_nonce
from tgos.verifier import service

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def test_rv_signature_text_has_one_spelling(tmp_path):
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state")
    sid, secret, _ = ph.session(v, tpm)
    signed = v.appraise(sid, ph.body(tpm, sid, derive_nonce(sid, secret)))
    sig = signed["signature"]
    assert sig.endswith("==") and len(sig) == 88
    last = ALPHABET.index(sig[85])
    other = sig[:85] + ALPHABET[last ^ 0x1] + "=="          # flips an unused bit
    assert other != sig and base64.b64decode(other) == base64.b64decode(sig)
    assert not service.verify_result_signature({**signed, "signature": other}, v.public_key_b64), \
        "a second spelling of the signature verifies (base64 not canonical; fix: b64encode(decoded) == text)"
