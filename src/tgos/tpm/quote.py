"""TPM2_Quote verification: signature, freshness, and binding of PCR values (e.g. replayed from an event log)."""
from __future__ import annotations

import hmac
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from .structures import (ALG_ECDSA, ALG_NULL, ALG_RSAPSS, ALG_RSASSA, ALG_SHA256, ALG_SHA384, ALG_SHA512, DIGEST_SIZES,
                         TPM_GENERATED_VALUE, TPM_ST_ATTEST_QUOTE, Attest, PublicArea, Signature, TPMParseError,
                         check_attestation_key, hash_name, parse_attest, parse_signature, tpm_hash)

STRONG_HASHES = (ALG_SHA256, ALG_SHA384, ALG_SHA512)

_HASHES = {"sha1": hashes.SHA1, "sha256": hashes.SHA256, "sha384": hashes.SHA384, "sha512": hashes.SHA512}


@dataclass
class QuoteVerification:
    ok: bool = False
    attest: Attest | None = None
    signature_valid: bool = False
    nonce_matches: bool = False
    pcr_digest_matches: bool | None = None   # None when no PCR values were supplied
    qualified_signer_matches: bool | None = None  # None when no expected qualified name was supplied
    problems: list[str] = field(default_factory=list)

    def fail(self, msg: str) -> "QuoteVerification":
        self.problems.append(msg)
        self.ok = False
        return self


def verify_signature(ak: PublicArea, message: bytes, sig: Signature) -> bool:
    key = ak.public_key()
    try:
        h = _HASHES[hash_name(sig.hash_alg)]()
    except (KeyError, TPMParseError):
        return False
    try:
        if sig.sig_alg == ALG_RSASSA and isinstance(key, rsa.RSAPublicKey):
            key.verify(sig.rsa_sig, message, padding.PKCS1v15(), h)
        elif sig.sig_alg == ALG_RSAPSS and isinstance(key, rsa.RSAPublicKey):
            key.verify(sig.rsa_sig, message, padding.PSS(mgf=padding.MGF1(h), salt_length=padding.PSS.AUTO), h)
        elif sig.sig_alg == ALG_ECDSA and isinstance(key, ec.EllipticCurvePublicKey):
            der = encode_dss_signature(int.from_bytes(sig.ecc_r, "big"), int.from_bytes(sig.ecc_s, "big"))
            key.verify(der, message, ec.ECDSA(h))
        else:
            return False
    except InvalidSignature:
        return False
    return True


def expected_pcr_digest(attest: Attest, pcr_values: dict[str, dict[int, bytes]], digest_alg: int) -> bytes:
    """pcrDigest = H(PCR values concatenated in selection-list order, ascending PCR index within each bank).

    Every value must be exactly the bank's digest size: otherwise an attacker could shift bytes between adjacent
    attester-supplied and replayed PCRs (e.g. an oversized PCR 13 carrying PCR 13||PCR 14 next to a zeroed,
    events-stripped PCR 14) and still reproduce the TPM's digest (review finding tpm-3)."""
    blob = b""
    for sel in attest.pcr_selections:
        bank = pcr_values.get(sel.hash)
        if bank is None:
            raise KeyError(f"no {sel.hash} PCR values supplied")
        size = DIGEST_SIZES.get(sel.hash_alg)
        for p in sel.pcrs:
            if p not in bank:
                raise KeyError(f"PCR {p} ({sel.hash}) not supplied")
            if size is None or len(bank[p]) != size:
                raise KeyError(f"PCR {p} ({sel.hash}) value has length {len(bank[p])}, expected {size}")
            blob += bank[p]
    return tpm_hash(digest_alg, blob)


def verify_quote(attest_raw: bytes, sig_raw: bytes, ak: PublicArea, nonce: bytes,
                 pcr_values: dict[str, dict[int, bytes]] | None = None,
                 required_pcrs: dict[str, set[int]] | None = None,
                 expected_qualified_signer: bytes | None = None) -> QuoteVerification:
    """Verify a quote end to end. `pcr_values` are the values the caller believes in (normally replayed from
    the event log); `required_pcrs` lists PCRs the quote must cover so a partial quote cannot be substituted;
    `expected_qualified_signer` is the AK's Qualified Name the TPM must have put into TPMS_ATTEST.qualifiedSigner
    (structures.ak_qualified_name_under_ek), so no byte of the signed structure is left to the signer's choice
    (review verifier-6)."""
    res = QuoteVerification()
    problems = check_attestation_key(ak)
    if problems:
        return res.fail("; ".join(problems))
    try:
        att = parse_attest(attest_raw)
        sig = parse_signature(sig_raw)
    except TPMParseError as exc:
        return res.fail(f"malformed quote: {exc}")
    res.attest = att
    if att.magic != TPM_GENERATED_VALUE:
        return res.fail("attestation magic is not TPM_GENERATED_VALUE (not produced by a TPM)")
    if att.type != TPM_ST_ATTEST_QUOTE:
        return res.fail(f"attestation type 0x{att.type:04x} is not a quote")
    if ak.scheme != ALG_NULL and (sig.sig_alg != ak.scheme or sig.hash_alg != ak.scheme_hash):
        return res.fail("signature scheme differs from the AK's fixed scheme")
    if sig.hash_alg not in STRONG_HASHES:
        # A SHA-1 signed quote is open to chosen-prefix collisions on TPMS_ATTEST (review finding verifier-6).
        return res.fail("quote signed with a hash weaker than SHA-256")
    res.signature_valid = verify_signature(ak, att.raw, sig)
    if not res.signature_valid:
        return res.fail("quote signature does not verify with the attestation key")
    res.nonce_matches = hmac.compare_digest(att.extra_data, nonce)
    if not res.nonce_matches:
        return res.fail("nonce (extraData) mismatch: stale or replayed quote")
    if expected_qualified_signer is not None:
        res.qualified_signer_matches = hmac.compare_digest(att.qualified_signer, expected_qualified_signer)
        if not res.qualified_signer_matches:
            return res.fail(f"qualifiedSigner {att.qualified_signer.hex()} is not the AK's qualified name "
                            f"{expected_qualified_signer.hex()} (AK as a child of the presented EK, TPM 2.0 Part 1)")
    if required_pcrs:
        covered = {(s.hash, p) for s in att.pcr_selections for p in s.pcrs}
        missing = sorted((b, p) for b, ps in required_pcrs.items() for p in ps if (b, p) not in covered)
        if missing:
            return res.fail(f"quote does not cover required PCRs: {missing}")
    if pcr_values is not None:
        try:
            exp = expected_pcr_digest(att, pcr_values, sig.hash_alg)
        except KeyError as exc:
            return res.fail(str(exc))
        res.pcr_digest_matches = hmac.compare_digest(exp, att.pcr_digest)
        if not res.pcr_digest_matches:
            return res.fail("PCR digest in quote does not match the supplied/replayed PCR values")
    res.ok = True
    return res
