"""TPM 2.0 structure (un)marshalling needed by an independent attestation verifier.

Implements, from the TPM 2.0 Library Specification Part 2 (Structures), exactly the subset a verifier needs:
TPMS_ATTEST (quotes), TPMT_SIGNATURE, TPML_PCR_SELECTION, TPM2B_PUBLIC/TPMT_PUBLIC (RSA + ECC keys) and
object Names. Everything is big-endian ("canonical") as marshalled by the TPM. No TPM access happens here.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass, field

# --- Constants (TPM 2.0 Part 2) -------------------------------------------------------------------------------
TPM_GENERATED_VALUE = 0xFF544347  # "\xffTCG": only the TPM itself may produce attestation data with this magic

TPM_ST_ATTEST_CERTIFY = 0x8017
TPM_ST_ATTEST_QUOTE = 0x8018

ALG_RSA = 0x0001
ALG_SHA1 = 0x0004
ALG_HMAC = 0x0005
ALG_AES = 0x0006
ALG_KEYEDHASH = 0x0008
ALG_XOR = 0x000A
ALG_SHA256 = 0x000B
ALG_SHA384 = 0x000C
ALG_SHA512 = 0x000D
ALG_NULL = 0x0010
ALG_SM3_256 = 0x0012
ALG_RSASSA = 0x0014
ALG_RSAES = 0x0015
ALG_RSAPSS = 0x0016
ALG_OAEP = 0x0017
ALG_ECDSA = 0x0018
ALG_ECDH = 0x0019
ALG_ECDAA = 0x001A
ALG_ECSCHNORR = 0x001C
ALG_ECC = 0x0023
ALG_SYMCIPHER = 0x0025
ALG_SHA3_256 = 0x0027
ALG_SHA3_384 = 0x0028
ALG_SHA3_512 = 0x0029
ALG_CFB = 0x0043

HASH_ALGS = {
    ALG_SHA1: "sha1",
    ALG_SHA256: "sha256",
    ALG_SHA384: "sha384",
    ALG_SHA512: "sha512",
    ALG_SHA3_256: "sha3_256",
    ALG_SHA3_384: "sha3_384",
    ALG_SHA3_512: "sha3_512",
}
HASH_ALG_IDS = {v: k for k, v in HASH_ALGS.items()}
DIGEST_SIZES = {ALG_SHA1: 20, ALG_SHA256: 32, ALG_SHA384: 48, ALG_SHA512: 64,
                ALG_SHA3_256: 32, ALG_SHA3_384: 48, ALG_SHA3_512: 64, ALG_SM3_256: 32}

ECC_NIST_P256 = 0x0003
ECC_NIST_P384 = 0x0004
ECC_NIST_P521 = 0x0005
ECC_CURVES = {ECC_NIST_P256: "secp256r1", ECC_NIST_P384: "secp384r1", ECC_NIST_P521: "secp521r1"}

# Permanent hierarchy handles (TPM 2.0 Part 2, TPM_RH). The Name - and the Qualified Name - of a hierarchy is its
# handle, marshalled as 4 big-endian bytes (Part 1, "Names" / "Qualified Name").
TPM_RH_OWNER = 0x40000001
TPM_RH_NULL = 0x40000007
TPM_RH_ENDORSEMENT = 0x4000000B
TPM_RH_PLATFORM = 0x4000000C

# TPMA_OBJECT bits
OA_FIXED_TPM = 1 << 1
OA_ST_CLEAR = 1 << 2
OA_FIXED_PARENT = 1 << 4
OA_SENSITIVE_DATA_ORIGIN = 1 << 5
OA_USER_WITH_AUTH = 1 << 6
OA_ADMIN_WITH_POLICY = 1 << 7
OA_NO_DA = 1 << 10
OA_ENCRYPTED_DUPLICATION = 1 << 11
OA_RESTRICTED = 1 << 16
OA_DECRYPT = 1 << 17
OA_SIGN_ENCRYPT = 1 << 18

ATTRIBUTE_NAMES = {
    OA_FIXED_TPM: "fixedTPM", OA_ST_CLEAR: "stClear", OA_FIXED_PARENT: "fixedParent",
    OA_SENSITIVE_DATA_ORIGIN: "sensitiveDataOrigin", OA_USER_WITH_AUTH: "userWithAuth",
    OA_ADMIN_WITH_POLICY: "adminWithPolicy", OA_NO_DA: "noDA", OA_ENCRYPTED_DUPLICATION: "encryptedDuplication",
    OA_RESTRICTED: "restricted", OA_DECRYPT: "decrypt", OA_SIGN_ENCRYPT: "sign",
}


class TPMParseError(ValueError):
    """Raised when a TPM structure is malformed. Verifiers must treat this as an attestation failure."""


def hash_name(alg: int) -> str:
    try:
        return HASH_ALGS[alg]
    except KeyError:
        raise TPMParseError(f"unsupported hash algorithm 0x{alg:04x}") from None


def tpm_hash(alg: int, data: bytes) -> bytes:
    return hashlib.new(hash_name(alg), data).digest()


class Reader:
    """Bounds-checked big-endian reader. Every read fails loudly instead of returning short data."""

    def __init__(self, data: bytes, what: str = "structure"):
        self.data = bytes(data)
        self.pos = 0
        self.what = what

    def take(self, n: int) -> bytes:
        if n < 0 or self.pos + n > len(self.data):
            raise TPMParseError(f"{self.what}: truncated (need {n} bytes at offset {self.pos}, have {len(self.data) - self.pos})")
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def u8(self) -> int:
        return self.take(1)[0]

    def u16(self) -> int:
        return struct.unpack(">H", self.take(2))[0]

    def u32(self) -> int:
        return struct.unpack(">I", self.take(4))[0]

    def u64(self) -> int:
        return struct.unpack(">Q", self.take(8))[0]

    def tpm2b(self) -> bytes:
        return self.take(self.u16())

    def remaining(self) -> int:
        return len(self.data) - self.pos

    def expect_end(self) -> None:
        if self.remaining():
            raise TPMParseError(f"{self.what}: {self.remaining()} unexpected trailing bytes")


# --- PCR selections -------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class PCRSelection:
    hash_alg: int
    pcrs: tuple[int, ...]

    @property
    def hash(self) -> str:
        return hash_name(self.hash_alg)


# A PC Client TPM has 24 PCRs (TCG PC Client Platform TPM Profile), so it takes a pcrSelect of at most PCR_SELECT_MAX
# bytes and refuses a larger sizeofSelect (TPM_RC_VALUE).
IMPLEMENTATION_PCR = 24
PCR_SELECT_MAX = 3


def parse_pcr_selection_list(r: Reader) -> list[PCRSelection]:
    """TPML_PCR_SELECTION. Refused (TPMParseError) is what no PC Client TPM signs or the TGOS agent never asks for,
    because every selected value multiplies the verifier's work (audit TPM-1: 16 x SHA-256 PCR 0-63 cost 108.5 s of
    CPU): more entries than there are hash algorithms here, a hash algorithm this module cannot name (audit TPM-3:
    SM3-256, TPM_ALG_NULL, unassigned values), the same algorithm twice, and a sizeofSelect above PCR_SELECT_MAX (PCR 24
    and up). A TPM does not refuse a repeated bank itself, but the agent never asks for one and a verifier gains nothing
    from it."""
    count = r.u32()
    if count > len(HASH_ALGS):
        raise TPMParseError(f"TPML_PCR_SELECTION: {count} entries, more than the {len(HASH_ALGS)} known hash algorithms")
    out, seen = [], set()
    for _ in range(count):
        alg = r.u16()
        if alg not in HASH_ALGS:
            raise TPMParseError(f"TPMS_PCR_SELECTION: unsupported hash algorithm 0x{alg:04x}")
        if alg in seen:
            raise TPMParseError(f"TPML_PCR_SELECTION: the {HASH_ALGS[alg]} bank is listed twice")
        seen.add(alg)
        size = r.u8()
        if size > PCR_SELECT_MAX:
            raise TPMParseError(f"TPMS_PCR_SELECTION: sizeofSelect {size} is larger than {PCR_SELECT_MAX} "
                                f"(a PC Client TPM has PCR 0-{IMPLEMENTATION_PCR - 1})")
        bitmap = r.take(size)
        pcrs = tuple(i for i in range(size * 8) if bitmap[i // 8] & (1 << (i % 8)))
        out.append(PCRSelection(alg, pcrs))
    return out


def marshal_pcr_selection_list(selections: list[PCRSelection]) -> bytes:
    out = struct.pack(">I", len(selections))
    for sel in selections:
        size = max(3, (max(sel.pcrs) // 8 + 1) if sel.pcrs else 3)
        bitmap = bytearray(size)
        for p in sel.pcrs:
            bitmap[p // 8] |= 1 << (p % 8)
        out += struct.pack(">HB", sel.hash_alg, size) + bytes(bitmap)
    return out


# --- TPMS_ATTEST ----------------------------------------------------------------------------------------------
@dataclass
class ClockInfo:
    clock: int
    reset_count: int
    restart_count: int
    safe: bool


@dataclass
class Attest:
    magic: int
    type: int
    qualified_signer: bytes
    extra_data: bytes
    clock_info: ClockInfo
    firmware_version: int
    pcr_selections: list[PCRSelection] = field(default_factory=list)  # quotes only
    pcr_digest: bytes = b""                                            # quotes only
    certified_name: bytes = b""                                        # TPM2_Certify only: the object's Name ...
    certified_qualified_name: bytes = b""                              # ... and its Qualified Name
    raw: bytes = b""

    @property
    def is_quote(self) -> bool:
        return self.type == TPM_ST_ATTEST_QUOTE


def parse_attest(data: bytes) -> Attest:
    """Parse a marshalled TPMS_ATTEST (as output by tpm2_quote -m and tpm2_certify -o). Accepts a TPM2B_ATTEST wrapper too.
    The body is read for the two types that TGOS uses, a quote and TPM2_Certify's TPMS_CERTIFY_INFO."""
    data = bytes(data)
    if len(data) >= 6 and struct.unpack(">I", data[:4])[0] != TPM_GENERATED_VALUE:
        size = struct.unpack(">H", data[:2])[0]
        if size == len(data) - 2:
            data = data[2:]
    r = Reader(data, "TPMS_ATTEST")
    magic = r.u32()
    typ = r.u16()
    signer = r.tpm2b()
    extra = r.tpm2b()
    if len(signer) > 66 or len(extra) > 64:  # TPM2B_NAME <= 2+64, TPM2B_DATA <= sizeof(TPMT_HA)
        raise TPMParseError("TPMS_ATTEST qualifiedSigner/extraData larger than the TPM allows")
    clock = ClockInfo(r.u64(), r.u32(), r.u32(), bool(r.u8()))
    fw = r.u64()
    att = Attest(magic, typ, signer, extra, clock, fw, raw=data)
    if typ == TPM_ST_ATTEST_QUOTE:
        att.pcr_selections = parse_pcr_selection_list(r)
        att.pcr_digest = r.tpm2b()
        r.expect_end()
    elif typ == TPM_ST_ATTEST_CERTIFY:
        att.certified_name, att.certified_qualified_name = r.tpm2b(), r.tpm2b()
        r.expect_end()
    return att


# --- TPMT_SIGNATURE -------------------------------------------------------------------------------------------
@dataclass
class Signature:
    sig_alg: int
    hash_alg: int
    rsa_sig: bytes = b""
    ecc_r: bytes = b""
    ecc_s: bytes = b""
    hmac: bytes = b""


def parse_signature(data: bytes) -> Signature:
    r = Reader(data, "TPMT_SIGNATURE")
    alg = r.u16()
    if alg in (ALG_RSASSA, ALG_RSAPSS):
        sig = Signature(alg, r.u16(), rsa_sig=r.tpm2b())
    elif alg in (ALG_ECDSA, ALG_ECSCHNORR):
        sig = Signature(alg, r.u16(), ecc_r=r.tpm2b(), ecc_s=r.tpm2b())
    elif alg == ALG_HMAC:                      # TPMT_HA: the hash algorithm and its digest, without a size
        hash_alg = r.u16()
        if hash_alg not in DIGEST_SIZES:
            raise TPMParseError(f"TPMT_SIGNATURE: unknown hash algorithm 0x{hash_alg:04x}")
        sig = Signature(alg, hash_alg, hmac=r.take(DIGEST_SIZES[hash_alg]))
    else:
        raise TPMParseError(f"unsupported signature algorithm 0x{alg:04x}")
    r.expect_end()
    return sig


# --- TPMT_PUBLIC ----------------------------------------------------------------------------------------------
@dataclass
class PublicArea:
    type: int
    name_alg: int
    attributes: int
    auth_policy: bytes
    sym_alg: int = ALG_NULL
    sym_bits: int = 0
    sym_mode: int = ALG_NULL
    scheme: int = ALG_NULL
    scheme_hash: int = ALG_NULL
    rsa_bits: int = 0
    rsa_exponent: int = 65537
    rsa_modulus: bytes = b""
    ecc_curve: int = 0
    ecc_kdf: int = ALG_NULL
    ecc_x: bytes = b""
    ecc_y: bytes = b""
    raw: bytes = b""  # marshalled TPMT_PUBLIC (input to the Name hash)

    def has(self, attr: int) -> bool:
        return bool(self.attributes & attr)

    def attribute_names(self) -> list[str]:
        return [n for bit, n in sorted(ATTRIBUTE_NAMES.items()) if self.attributes & bit]

    @property
    def name(self) -> bytes:
        """TPM object Name: nameAlg || H_nameAlg(TPMT_PUBLIC)."""
        return struct.pack(">H", self.name_alg) + tpm_hash(self.name_alg, self.raw)

    @property
    def kind(self) -> str:
        return {ALG_RSA: "rsa", ALG_ECC: "ecc"}.get(self.type, f"0x{self.type:04x}")

    def public_key(self):
        """Return a `cryptography` public key object for RSA/ECC areas."""
        from cryptography.hazmat.primitives.asymmetric import ec, rsa

        if self.type == ALG_RSA:
            return rsa.RSAPublicNumbers(self.rsa_exponent, int.from_bytes(self.rsa_modulus, "big")).public_key()
        if self.type == ALG_ECC:
            curve_name = ECC_CURVES.get(self.ecc_curve)
            if not curve_name:
                raise TPMParseError(f"unsupported ECC curve 0x{self.ecc_curve:04x}")
            curve = {"secp256r1": ec.SECP256R1(), "secp384r1": ec.SECP384R1(), "secp521r1": ec.SECP521R1()}[curve_name]
            return ec.EllipticCurvePublicNumbers(int.from_bytes(self.ecc_x, "big"),
                                                 int.from_bytes(self.ecc_y, "big"), curve).public_key()
        raise TPMParseError(f"no public key for object type 0x{self.type:04x}")


def hierarchy_qualified_name(handle: int) -> bytes:
    """Qualified Name of a hierarchy (= its Name): the 4-byte handle (TPM 2.0 Part 1, Qualified Name)."""
    return struct.pack(">I", handle)


def qualified_name(parent_qn: bytes, child: PublicArea) -> bytes:
    """TPM 2.0 Part 1, Qualified Name: QN(child) = nameAlg || H_nameAlg(QN(parent) || Name(child)), with the child's
    nameAlg, as the TPM puts it into TPMS_ATTEST.qualifiedSigner."""
    return struct.pack(">H", child.name_alg) + tpm_hash(child.name_alg, parent_qn + child.name)


def ak_qualified_name_under_ek(ek: PublicArea, ak: PublicArea) -> bytes:
    """QN of an AK created as a child of the primary EK in the endorsement hierarchy (`tpm2_createak -C ek.ctx`, what
    the TGOS agent does): QN(EK) = H(TPM_RH_ENDORSEMENT || Name(EK)), QN(AK) = H(QN(EK) || Name(AK)).
    Checked against the genuine fc45-generic and fc45-uki vTPM quotes (tests/vectors/*/quote.msg)."""
    return qualified_name(qualified_name(hierarchy_qualified_name(TPM_RH_ENDORSEMENT), ek), ak)


def _parse_sym_def_object(r: Reader, pub: PublicArea) -> None:
    pub.sym_alg = r.u16()
    if pub.sym_alg != ALG_NULL:
        pub.sym_bits = r.u16()
        pub.sym_mode = r.u16()


def parse_public(data: bytes, sized: bool | None = None) -> PublicArea:
    """Parse TPM2B_PUBLIC (size-prefixed, as written by tpm2_createak/-createek -u) or a bare TPMT_PUBLIC."""
    data = bytes(data)
    if sized is None:
        sized = len(data) >= 2 and struct.unpack(">H", data[:2])[0] == len(data) - 2
    if sized:
        outer = Reader(data, "TPM2B_PUBLIC")
        data = outer.tpm2b()
        outer.expect_end()
    r = Reader(data, "TPMT_PUBLIC")
    pub = PublicArea(type=r.u16(), name_alg=r.u16(), attributes=r.u32(), auth_policy=r.tpm2b(), raw=data)
    if pub.type == ALG_RSA:
        _parse_sym_def_object(r, pub)
        pub.scheme = r.u16()
        if pub.scheme in (ALG_RSASSA, ALG_RSAPSS, ALG_OAEP):
            pub.scheme_hash = r.u16()
        elif pub.scheme not in (ALG_NULL, ALG_RSAES):
            raise TPMParseError(f"unsupported RSA scheme 0x{pub.scheme:04x}")
        pub.rsa_bits = r.u16()
        exp = r.u32()
        pub.rsa_exponent = exp or 65537
        pub.rsa_modulus = r.tpm2b()
        if len(pub.rsa_modulus) * 8 != pub.rsa_bits:
            raise TPMParseError("RSA modulus length does not match keyBits")
    elif pub.type == ALG_ECC:
        _parse_sym_def_object(r, pub)
        pub.scheme = r.u16()
        if pub.scheme != ALG_NULL:
            pub.scheme_hash = r.u16()
            if pub.scheme == ALG_ECDAA:
                r.u16()  # count
        pub.ecc_curve = r.u16()
        pub.ecc_kdf = r.u16()
        if pub.ecc_kdf != ALG_NULL:
            r.u16()  # kdf hash
        pub.ecc_x = r.tpm2b()
        pub.ecc_y = r.tpm2b()
    else:
        raise TPMParseError(f"unsupported object type 0x{pub.type:04x}")
    r.expect_end()
    return pub


# ROCA (CVE-2017-15361; Nemec, Sys, Svenda, Klinec, Matyas, "The Return of Coppersmith's Attack", ACM CCS 2017): Infineon's
# RSA library made primes of the form k*M + (65537^a mod M), M a product of small primes, and the private key of such a
# key can be computed from its public key. The modulus N then lies, mod each small prime p, in the subgroup that 65537
# generates mod p. This is the moduli test of the authors' detector (github.com/crocs-muni/roca, roca/detect.py,
# has_fingerprint_moduli; MIT licence) with its 38 primes from 3 to 167. Another generator's modulus passes all 38 by
# chance with a probability of about 2^-27.8. One definition for the verifier (EK and AK, D-118) and `tgos status` (D-048).
ROCA_PRIMES = (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101, 103,
               107, 109, 113, 127, 131, 137, 139, 149, 151, 157, 163, 167)


def _roca_subgroup_mask(p: int, g: int = 65537) -> int:
    """Bit r set for each r in the subgroup that g generates mod p."""
    mask, x = 0, 1
    while True:
        x = x * g % p
        mask |= 1 << x
        if x == 1:
            return mask


ROCA_MASKS = tuple(_roca_subgroup_mask(p) for p in ROCA_PRIMES)
ROCA_PROBLEM = ("has the ROCA fingerprint (CVE-2017-15361, a flaw of Infineon's RSA library): its private key can be "
                "computed from the public key, so software without the TPM could answer for it (D-118)")


def roca_fingerprint(n: int) -> bool:
    """True when the RSA modulus `n` has ROCA's fingerprint."""
    return n > 1 and all((1 << (n % p)) & m for p, m in zip(ROCA_PRIMES, ROCA_MASKS))


def rsa_key_has_roca_fingerprint(pub: PublicArea) -> bool:
    """For an RSA public area: does its modulus have ROCA's fingerprint? False for every other key type."""
    return pub.type == ALG_RSA and roca_fingerprint(int.from_bytes(pub.rsa_modulus, "big"))


# TPM-Fail (Moghimi, Sunar, Eisenbarth, Heninger, USENIX Security 2020; https://tpm.fail/): the ECDSA and ECSchnorr
# signing of Intel's firmware TPM (CVE-2019-11090) and of an STMicroelectronics TPM chip (ST33, CVE-2019-16863) takes a
# time that depends on the secret nonce, and the authors recovered the 256-bit private key from the timing of its
# signatures (Intel's fTPM, by a local program: 4 to 20 minutes, as they report). Whoever has the AK's private key signs
# any quote. Fixed firmware exists, but TGOS has no source that maps the firmware version a TPM reports (itself, in the
# quote) to the fix (KI-71, D-048), and TGOS's agent makes RSA AKs only (tpm2_createak -G rsa). So an AK must be RSA
# (D-120). TPM-Fail gave no reason to refuse an elliptic-curve EK (credential activation decrypts with it, it does not
# sign); D-123 refuses it for another reason: an EK must be the RSA key of template L-1.
ECC_AK_PROBLEM = ("is an elliptic-curve key: the ECDSA and ECSchnorr signing of Intel's firmware TPM and of ST33 TPMs "
                  "before their fixes gives away the private key through its timing (TPM-Fail, CVE-2019-11090, "
                  "CVE-2019-16863), and TGOS has no source that maps a TPM's reported firmware version to the fix; "
                  "TGOS's agent makes RSA AKs (D-120)")


# D-123 (audit 2026-12-16, A-1): the TCG EK Credential Profile's low-range RSA 2048 template L-1 (profile 2.6, Table 2),
# whose certificate sits at NV index 0x01C00002 and which `tpm2_createek -G rsa` (the agent) recreates. Its authPolicy is
# PolicySecret(TPM_RH_ENDORSEMENT). The TPM derives a primary key from its endorsement seed and the whole template, so one
# TPM has one key of this template and one certificate index for it: one ek_pseudonym. Keys of the same shape with another
# unique value are not the maker's and carry no certificate. The high-range RSA 2048 template H-1 (Table 4, certificate at
# 0x01C00012) sets userWithAuth (0x000300F2) and has PolicyB as its authPolicy, so it is refused like the ECC templates.
EK_L1_ATTRIBUTES = (OA_FIXED_TPM | OA_FIXED_PARENT | OA_SENSITIVE_DATA_ORIGIN | OA_ADMIN_WITH_POLICY | OA_RESTRICTED |
                    OA_DECRYPT)                                                         # 0x000300B2
EK_L1_POLICY = bytes.fromhex("837197674484B3F81A90CC8D46A5D724FD52D76E06520B64F2A1DA1B331469AA")
EK_TEMPLATE_PROBLEM = ("is not the TCG RSA 2048 endorsement key (EK Credential Profile template L-1, certificate at NV "
                       "index 0x01C00002): a TPM can carry several certified EKs (RSA, ECC P-256, P-384, the high-range "
                       "templates), and only this one gives one identity per TPM (D-123)")


def check_endorsement_key(pub: PublicArea) -> list[str]:
    """D-123: the reasons `pub` is NOT the TCG template L-1 RSA 2048 EK (empty list == it is). Every field of the
    template is compared, the exponent as written (0, not an explicit 65537, which is another template and so another
    key); the unique field is the key's modulus, 2048 bits with the top bit set."""
    fields = (pub.type, pub.name_alg, pub.attributes, pub.auth_policy, pub.sym_alg, pub.sym_bits, pub.sym_mode,
              pub.scheme, pub.rsa_bits)
    # TPMT_PUBLIC of L-1: type, nameAlg, objectAttributes (8 bytes), authPolicy (2 + 32), symmetric (6), scheme (2),
    # keyBits (2) at 50, exponent (4) at 52, unique (2 + 256) at 56: 314 bytes.
    if (fields != (ALG_RSA, ALG_SHA256, EK_L1_ATTRIBUTES, EK_L1_POLICY, ALG_AES, 128, ALG_CFB, ALG_NULL, 2048)
            or len(pub.raw) != 314 or pub.raw[52:56] != bytes(4)):
        return ["the endorsement key " + EK_TEMPLATE_PROBLEM]
    if int.from_bytes(pub.rsa_modulus, "big").bit_length() != 2048:
        return ["the endorsement key's modulus is not 2048 bits long"]
    return []


def check_attestation_key(pub: PublicArea) -> list[str]:
    """Return the reasons `pub` is NOT acceptable as an attestation key (empty list == acceptable).

    A restricted signing key whose private part was generated inside the TPM and can never leave it is what
    guarantees the TPM only signs structures it produced itself (TPM_GENERATED_VALUE)."""
    problems = []
    required = {OA_FIXED_TPM: "fixedTPM", OA_FIXED_PARENT: "fixedParent",
                OA_SENSITIVE_DATA_ORIGIN: "sensitiveDataOrigin", OA_RESTRICTED: "restricted",
                OA_SIGN_ENCRYPT: "sign"}
    for bit, name in required.items():
        if not pub.has(bit):
            problems.append(f"AK lacks {name}")
    if pub.has(OA_DECRYPT):
        problems.append("AK must not be a decryption key")
    if pub.type != ALG_RSA:
        problems.append("AK " + ECC_AK_PROBLEM)       # E-238, D-120
    elif pub.rsa_bits < 2048 or int.from_bytes(pub.rsa_modulus, "big").bit_length() < 2048:
        problems.append("RSA AK shorter than 2048 bits")    # the modulus itself, not only keyBits (audit A-3)
    if pub.name_alg not in (ALG_SHA256, ALG_SHA384, ALG_SHA512):
        problems.append("AK nameAlg weaker than SHA-256")
    # The AK must carry a fixed signing scheme with a strong hash, so it can never sign SHA-1 quotes.
    if pub.scheme not in (ALG_RSASSA, ALG_RSAPSS):
        problems.append("AK has no fixed RSASSA or RSAPSS signing scheme")
    elif pub.scheme_hash not in (ALG_SHA256, ALG_SHA384, ALG_SHA512):
        problems.append("AK signing scheme uses a hash weaker than SHA-256")
    if rsa_key_has_roca_fingerprint(pub):
        problems.append("AK " + ROCA_PROBLEM)       # anyone who computes it can sign quotes (E-236)
    return problems
