"""Does the RSA endorsement key in an Infineon TPM's certificate have the ROCA weakness (CVE-2017-15361)? Shown only. Decision D-048.

Infineon's RSA library made keys whose primes have the form k*M + (65537^a mod M), M being a product of the first primes (Nemec, Sys,
Svenda, Klinec, Matyas: "The Return of Coppersmith's Attack", ACM CCS 2017). The modulus N of such a key, taken mod each small prime p, then
lies in the subgroup that 65537 generates mod p. `fingerprint()` is the moduli test of the authors' detector (github.com/crocs-muni/roca,
roca/detect.py, has_fingerprint_moduli; MIT licence): the 38 primes from 3 to 167. The subgroups are computed here; they equal the
detector's constants (tests/test_firmware_flaws.py). A modulus from another generator passes all 38 by chance with a probability of
about 2^-27.8 (one in about 240 million); a modulus built to pass is possible, but this test looks only at the TPM's own certificate.

Only Infineon TPMs are tested: ROCA is a flaw of Infineon's library. The certificate is read from the TPM's NV index 0x01C00002 (TCG EK
Credential Profile: the RSA 2048 EK certificate), in three kinds of command, none of which creates an object, a session or a handle:

  TPM2_GetCapability   the TPM's largest NV read (TPM_PT_NV_BUFFER_MAX)
  TPM2_NV_ReadPublic   the index's attributes, without authorization
  TPM2_NV_Read         the certificate, with the index's own empty password (TPM_RS_PW), only if the attributes allow reading with it
                       (TPMA_NV_AUTHREAD) and exempt it from the dictionary-attack counter (TPMA_NV_NO_DA): a refused read can then
                       never count towards a lockout. tpm2_nvread, which the attestation agent uses, reads the same index the same way.

The certificate is never printed or stored: only whether its key has the fingerprint.
"""
from __future__ import annotations

import struct

from .tpminfo import Note, TpmInfoError, parse as parse_properties, command as properties_command

EK_CERT_INDEX = 0x01C00002
TPM_ST_NO_SESSIONS, TPM_ST_SESSIONS = 0x8001, 0x8002
TPM_CC_NV_READ_PUBLIC, TPM_CC_NV_READ = 0x00000169, 0x0000014E
TPM_RS_PW = 0x40000009
PT_NV_BUFFER_MAX = 0x12C
TPMA_NV_AUTHREAD, TPMA_NV_NO_DA, TPMA_NV_READLOCKED, TPMA_NV_WRITTEN = 1 << 18, 1 << 25, 1 << 28, 1 << 29
MAX_CERT = 4096
DEFAULT_CHUNK = 512
RSA_OID = bytes.fromhex("06092a864886f70d010101")         # 1.2.840.113549.1.1.1 rsaEncryption, with its tag and length

PRIMES = (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101, 103, 107, 109, 113, 127, 131,
          137, 139, 149, 151, 157, 163, 167)

ROCA_PAPER = "https://crocs.fi.muni.cz/public/papers/rsa_ccs17"
CVE = "https://nvd.nist.gov/vuln/detail/CVE-2017-15361"
NCSC = "https://www.ncsc.gov.uk/sites/default/files/2026-06/ROCA-Infineon-TPM-and-Secure-Element-RSA-Vulnerability-Guidance.pdf"


def _subgroup_mask(p: int, g: int = 65537) -> int:
    """Bit r set for each r in the subgroup that g generates mod p."""
    mask, x = 0, 1
    while True:
        x = x * g % p
        mask |= 1 << x
        if x == 1:
            return mask


MASKS = tuple(_subgroup_mask(p) for p in PRIMES)


def fingerprint(n: int) -> bool:
    """True when the modulus has ROCA's fingerprint."""
    return n > 1 and all((1 << (n % p)) & m for p, m in zip(PRIMES, MASKS))


# --------------------------------------------------------------------------------------------------------------
# the certificate's RSA modulus (a minimal DER reader: the certificate is only searched for its public key)
# --------------------------------------------------------------------------------------------------------------
def _element(buf: bytes, pos: int, end: int) -> tuple[int, int, int]:
    """(tag, start of the content, end of the content) of the DER element at pos."""
    if pos + 2 > end:
        raise TpmInfoError("the certificate ends early")
    tag, length = buf[pos], buf[pos + 1]
    pos += 2
    if length & 0x80:
        count = length & 0x7F
        if not 1 <= count <= 3 or pos + count > end:
            raise TpmInfoError("the certificate has an odd length field")
        length = int.from_bytes(buf[pos:pos + count], "big")
        pos += count
    if pos + length > end:
        raise TpmInfoError("the certificate ends early")
    return tag, pos, pos + length


def _children(buf: bytes, start: int, end: int) -> list[tuple[int, int, int]]:
    out, pos = [], start
    while pos < end:
        tag, s, e = _element(buf, pos, end)
        out.append((tag, s, e))
        pos = e
    return out


def rsa_modulus(der: bytes) -> int | None:
    """The RSA modulus of an X.509 certificate's subject public key, or None if the key is not RSA. Raises TpmInfoError for a
    certificate that cannot be read. Bytes after the certificate (NV padding) are ignored."""
    tag, s, e = _element(der, 0, len(der))
    if tag != 0x30:
        raise TpmInfoError("the certificate is not a DER sequence")
    parts = _children(der, s, e)
    if not parts or parts[0][0] != 0x30:
        raise TpmInfoError("the certificate has no tbsCertificate")
    tbs = _children(der, parts[0][1], parts[0][2])
    fields = tbs[1:] if tbs and tbs[0][0] == 0xA0 else tbs        # [0] version is optional
    if len(fields) < 6 or fields[5][0] != 0x30:
        raise TpmInfoError("the certificate has no subject public key")
    spki = _children(der, fields[5][1], fields[5][2])
    if len(spki) != 2 or spki[0][0] != 0x30 or spki[1][0] != 0x03:
        raise TpmInfoError("the certificate's public key is malformed")
    alg = _children(der, spki[0][1], spki[0][2])
    if not alg or der[alg[0][1] - 2:alg[0][2]] != RSA_OID:
        return None
    bits_start, bits_end = spki[1][1], spki[1][2]
    if bits_end - bits_start < 2 or der[bits_start] != 0:
        raise TpmInfoError("the certificate's RSA key is malformed")
    tag, s, e = _element(der, bits_start + 1, bits_end)
    key = _children(der, s, e) if tag == 0x30 else []
    if len(key) != 2 or key[0][0] != 0x02:
        raise TpmInfoError("the certificate's RSA key is malformed")
    return int.from_bytes(der[key[0][1]:key[0][2]], "big")


# --------------------------------------------------------------------------------------------------------------
# reading the certificate
# --------------------------------------------------------------------------------------------------------------
def _header(response: bytes, tag: int) -> None:
    if len(response) < 10:
        raise TpmInfoError(f"the TPM's answer is {len(response)} bytes long")
    t, size, rc = struct.unpack_from(">HII", response)
    if size != len(response):
        raise TpmInfoError(f"the TPM's answer says it is {size} bytes long but has {len(response)}")
    if rc:
        raise TpmInfoError(f"the TPM answered with 0x{rc:x}")
    if t != tag:
        raise TpmInfoError("the TPM's answer has an unexpected tag")


class NoCertificate(TpmInfoError):
    pass


def nv_public(send, index: int = EK_CERT_INDEX) -> tuple[int, int]:
    """(attributes, data size) of an NV index. Raises NoCertificate if the TPM has no such index."""
    r = send(struct.pack(">HIII", TPM_ST_NO_SESSIONS, 14, TPM_CC_NV_READ_PUBLIC, index))
    if len(r) >= 10 and struct.unpack_from(">I", r, 6)[0] & 0xFFF in (0x18B, 0x08B):   # TPM_RC_HANDLE (for handle 1, or without number)
        raise NoCertificate("the TPM stores no RSA endorsement certificate (NV index 0x01c00002)")
    _header(r, TPM_ST_NO_SESSIONS)
    if len(r) < 12:
        raise TpmInfoError("the TPM's answer to NV_ReadPublic is too short")
    size = struct.unpack_from(">H", r, 10)[0]
    if 12 + size > len(r) or size < 14:
        raise TpmInfoError("the TPM's answer to NV_ReadPublic does not fit")
    got, _alg, attrs, policy = struct.unpack_from(">IHIH", r, 12)
    if got != index or 24 + policy + 2 > 12 + size:
        raise TpmInfoError("the TPM's answer to NV_ReadPublic does not fit")
    data_size = struct.unpack_from(">H", r, 24 + policy)[0]
    return attrs, data_size


def nv_buffer_max(send) -> int:
    try:
        props, _ = parse_properties(send(properties_command(PT_NV_BUFFER_MAX, 1)))
    except TpmInfoError:
        return DEFAULT_CHUNK
    value = props.get(PT_NV_BUFFER_MAX, DEFAULT_CHUNK)
    return value if 64 <= value <= 4096 else DEFAULT_CHUNK


def nv_read(send, index: int, size: int, chunk: int) -> bytes:
    data = b""
    while len(data) < size:
        n = min(chunk, size - len(data))
        auth = struct.pack(">IHBH", TPM_RS_PW, 0, 0x01, 0)          # password session: no nonce, continueSession, empty password
        body = struct.pack(">II", index, index) + struct.pack(">I", len(auth)) + auth + struct.pack(">HH", n, len(data))
        r = send(struct.pack(">HII", TPM_ST_SESSIONS, 10 + len(body), TPM_CC_NV_READ) + body)
        _header(r, TPM_ST_SESSIONS)
        if len(r) < 16:
            raise TpmInfoError("the TPM's answer to NV_Read is too short")
        param_size, got = struct.unpack_from(">IH", r, 10)
        if got != n or param_size < 2 + n or 14 + param_size > len(r):
            raise TpmInfoError("the TPM's answer to NV_Read does not fit")
        data += r[16:16 + n]
    return data


def read_certificate(send) -> bytes:
    attrs, size = nv_public(send)
    if (attrs >> 4) & 0xF:
        raise TpmInfoError("NV index 0x01c00002 is not an ordinary index")
    if not attrs & TPMA_NV_WRITTEN:
        raise NoCertificate("NV index 0x01c00002 was never written")
    if attrs & TPMA_NV_READLOCKED:
        raise TpmInfoError("NV index 0x01c00002 is locked for reading")
    if not attrs & TPMA_NV_AUTHREAD or not attrs & TPMA_NV_NO_DA:
        raise TpmInfoError("NV index 0x01c00002 cannot be read without the owner's password or outside the lockout counter, "
                           "so it is not read")
    if not 0 < size <= MAX_CERT:
        raise TpmInfoError(f"NV index 0x01c00002 holds {size} bytes")
    return nv_read(send, EK_CERT_INDEX, size, nv_buffer_max(send))


def note(send) -> Note:
    """The ROCA note for an Infineon TPM. Never raises."""
    try:
        n = rsa_modulus(read_certificate(send))
    except NoCertificate as exc:
        return Note("ROCA", "info", f"Not tested for the ROCA weakness (CVE-2017-15361): {exc}.")
    except (OSError, TpmInfoError, struct.error) as exc:
        return Note("ROCA", "info", f"Not tested for the ROCA weakness (CVE-2017-15361): the certificate could not be read ({exc}).")
    except Exception as exc:  # noqa: BLE001 - shown only: it must never stop `tgos status` or the Windows pre-check
        return Note("ROCA", "info", "Not tested for the ROCA weakness (CVE-2017-15361): the certificate could not be read "
                                    f"({exc.__class__.__name__}: {exc}).")
    if n is None:
        return Note("ROCA", "info", "Not tested for the ROCA weakness (CVE-2017-15361): the certificate's key is not an RSA key.")
    if not fingerprint(n):
        return Note("ROCA", "info", "The RSA endorsement key in this TPM's certificate does not have the ROCA weakness of Infineon's "
                                    "key generator (CVE-2017-15361).")
    return Note("ROCA", "warn",
                "The RSA endorsement key in this TPM's certificate has the ROCA weakness of Infineon's key generator (CVE-2017-15361): "
                "its private key can be computed from the public key, which the researchers put at 140.8 processor-years for a 2048-bit "
                "key at worst (20,000 to 40,000 USD of computing in 2017). Whoever does that can make software pass as this TPM, so an anti-cheat or a remote verifier may "
                "refuse this TPM. Infineon fixed the key generator with firmware updates in 2017, but an update fixes only keys made after it: "
                "this certificate and its key were made at the factory, and TGOS will go on showing this warning. Ask the maker of the PC or "
                "of the TPM module for a replacement module.", [CVE, ROCA_PAPER, NCSC])
