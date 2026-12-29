"""Endorsement Key certificate validation and TPM provenance classification.

The EK certificate is what turns "some TPM" into "a TPM made by X": it must chain to a root the verifier trusts,
and its public key must equal the EK the TPM actually holds (otherwise a genuine certificate could be paired
with a software key). Roots are classified: `physical` (TPM manufacturer CAs) or `virtual` (e.g. the lab's
swtpm CA). A virtual classification can never be upgraded to physical by policy.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import os
import re
import threading
import warnings
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from ..evidence import strict_json_loads
from .structures import ROCA_PROBLEM, PublicArea, parse_public, rsa_key_has_roca_fingerprint

# The library warns when a certificate's serial number is zero or negative, and says that a future release will raise an
# exception instead. Real firmware and TPM vendors issue such certificates (E-064); nobody who reads `tgos status`, the
# agent's output or the journal can do anything about them, and every caller below is ready for the exception.
_NOT_POSITIVE_SERIAL = "Parsed a serial number which wasn't positive"
# warnings.catch_warnings() changes the filters of the whole process unless Python runs with context-aware warnings, and
# the verifier answers in threads: one thread at a time, or one thread's exit restores the filters while another loads.
_WARNINGS_LOCK = threading.Lock()


def _quietly(load, data: bytes):
    with _WARNINGS_LOCK, warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=_NOT_POSITIVE_SERIAL)
        return load(data)


def load_certificate(data: bytes, *, pem: bool = False) -> x509.Certificate:
    """x509.load_der_x509_certificate() (pem: load_pem_x509_certificate()) without the warning about a serial number
    that is not positive. It raises what the library raises. The one loader of TGOS: tgos.policy.measured, the agent and
    this module use it."""
    return _quietly(x509.load_pem_x509_certificate if pem else x509.load_der_x509_certificate, data)


def _load_path_certificate(data: bytes) -> x509.Certificate:
    """load_certificate() for a certificate of the chain walk, with the fields the walk reads (names, validity) parsed
    now: the library parses them only when they are first read, and a malformed name then raised out of the walk
    (audit EK-4). Raises what the library raises."""
    cert = load_certificate(data)
    cert.subject.rfc4514_string(), cert.issuer.rfc4514_string()      # noqa: B018 - parse now, not during the walk
    cert.not_valid_before_utc, cert.not_valid_after_utc               # noqa: B018
    return cert


def load_pem_certificates(data: bytes) -> list[x509.Certificate]:
    """x509.load_pem_x509_certificates() without that warning, as load_certificate()."""
    return _quietly(x509.load_pem_x509_certificates, data)


OID_TCG_KP_EK_CERTIFICATE = x509.ObjectIdentifier("2.23.133.8.1")
OID_ANY_EXTENDED_KEY_USAGE = "2.5.29.37.0"
# KI-90: Intel's on-die PTT CA ("ODCA 2 CSME ... PTT CA", read from the TPM) restricts its key to the purpose
# 2.23.133.8.12, in TCG's key-purpose arc but not in TCG's OID registry (revision 0.74). It issues the EK certificates of
# Intel PTT (seen on the development PC, PHYSICAL, evidence/physical/ek-rules-2026-12-15.md). It counts as a purpose that
# may issue EK certificates only in a chain that ends at a key of Intel's On-Die CA hierarchy below; anywhere else a CA
# restricted to it is refused, as every other purpose of EKU chaining (review RE-1).
OID_INTEL_ODCA_EK_ISSUING = "2.23.133.8.12"
# SHA-256 of the SubjectPublicKeyInfo of the anchors of Intel's On-Die CA hierarchy in data/tpm-roots/physical/intel
# (tests/test_ekcert_intel_odca.py keeps them equal to the stored files).
INTEL_ON_DIE_ANCHOR_KEYS = {
    "84b25305bf5f90c399d7f520ad81f451e09b0025d0292143e1388970f9651484": "OnDie CA Root Cert Signing",
    "c41d0c203022aa2f2758bd1eab527d6a64a99c7cb820f030649b276e753b72a8": "ODCA CA2 CSME Intermediate CA",
    "2fd3194de47380c8b45caf6fd0fb1ab34850d52950eb5f95de633eca2a9ee528": "ODCA CA2 OSSE Intermediate CA",
}
# KI-62 residual (E-210, D-105): a CA whose certificate carries DICE evidence is a DICE layer CA: an extension in TCG
# DICE's arc 2.23.133.5.4 (TcbInfo .1, UEID .4, MultiTcbInfo .5 and the rest) or Open DICE's 1.3.6.1.4.1.11129.2.1.24,
# or a key purpose in TCG DICE's arc (tcg-dice-kp, 2.23.133.5.4.100, for instance tcg-dice-kp-eca next to
# anyExtendedKeyUsage; review RK-1). Its key belongs to the firmware layer it certifies, so whoever runs that layer can
# sign a certificate with any profile. Such a CA issues EK certificates only if its EKU names tcg-kp-EKCertificate, or
# in a chain that ends at one of Intel's own anchors (the On-Die CA above, Intel's DICE SubCA below). Below those every
# DICE layer CA is trusted as Intel's, whatever Intel product it belongs to, as Intel's on-die PTT CA is (D-066).
DICE_EXTENSION_ARC = "2.23.133.5.4."
OID_OPEN_DICE = "1.3.6.1.4.1.11129.2.1.24"
DICE_NAMES = {"2.23.133.5.4.1": "TcbInfo", "2.23.133.5.4.4": "UEID", "2.23.133.5.4.5": "MultiTcbInfo",
              OID_OPEN_DICE: "Open DICE", "2.23.133.5.4.100.12": "tcg-dice-kp-eca"}
# SHA-256 of the SubjectPublicKeyInfo of data/tpm-roots/physical/intel/Intel_DICE_SubCA_CAID343_1_001.cer. Not the DCP
# DICE Global Root above it: that root certifies other DCP licensees too (tests/test_audit_ekcert.py, section KI-62).
INTEL_DICE_ANCHOR_KEYS = {
    "54b4e194a99ed4540171abe71e101c4797b99afbbba7dfd2ce1eb05f71f85dd1": "Intel DICE SubCA CAID:343_1",
}
OID_TPM_MANUFACTURER = x509.ObjectIdentifier("2.23.133.2.1")
OID_TPM_MODEL = x509.ObjectIdentifier("2.23.133.2.2")
OID_TPM_VERSION = x509.ObjectIdentifier("2.23.133.2.3")

# TCG vendor ID registry (4-byte ASCII or PCI-style IDs as found in EK certificates)
TPM_MANUFACTURERS = {
    "414D4400": "AMD", "41544D4C": "Atmel", "4252434D": "Broadcom", "48504500": "HPE", "49424D00": "IBM",
    "49465800": "Infineon", "494E5443": "Intel", "4C454E00": "Lenovo", "4D534654": "Microsoft",
    "4E534D20": "National Semiconductor", "4E545A00": "Nationz", "4E544300": "Nuvoton", "51434F4D": "Qualcomm",
    "534D5343": "SMSC", "53544D20": "STMicroelectronics", "534D534E": "Samsung", "534E5300": "Sinosun",
    "54584E00": "Texas Instruments", "57454300": "Winbond", "474F4F47": "Google", "00001014": "IBM (swtpm)",
}


@dataclass
class TrustAnchor:
    """A trust anchor is trusted by configuration (pinned file), not by its self-signature, so only the subject,
    public key and validity are needed. `lenient` marks anchors whose encoding strict X.509 parsers reject (e.g.
    Intel's OnDie CA root encodes ecdsa-with-SHA384 with NULL parameters, forbidden by RFC 5758); signatures of
    certificates issued under them are still verified cryptographically over the original signed bytes."""
    subject_der: bytes
    public_key: object
    klass: str      # "physical" | "virtual"
    label: str
    display: str
    not_before: dt.datetime | None = None
    not_after: dt.datetime | None = None
    lenient: bool = False
    certificate: "x509.Certificate | LenientIntermediate | None" = None    # to look it up in the lists of revocations (D-119)

    def issues(self, cert: x509.Certificate, original: "LenientIntermediate | None" = None) -> bool:
        """True if `cert` names this anchor as issuer and its signature verifies. `original`: `cert` is the copy to read of
        this certificate (_load_repaired_leaf), whose bytes the issuer signed."""
        return _same_name(self.subject_der, cert.issuer.public_bytes()) and (
            _signed_by(cert, self.public_key) if original is None else original.signed_by(self.public_key))


def _der_element(buf: bytes, pos: int) -> tuple[int, int, int, int]:
    """Return (tag, content_start, content_end, element_end) of the DER element at pos. Raises ValueError for anything
    that does not fit in `buf` (audit EK-4: short input raised IndexError, which the verifier answered with HTTP 500)."""
    if pos < 0 or pos + 2 > len(buf):
        raise ValueError("truncated DER element")
    tag, first = buf[pos], buf[pos + 1]
    if first < 0x80:
        length, hdr = first, 2
    else:
        n = first & 0x7F
        if not 1 <= n <= 4:
            raise ValueError("unsupported DER length")
        if pos + 2 + n > len(buf):
            raise ValueError("truncated DER length")
        length, hdr = int.from_bytes(buf[pos + 2:pos + 2 + n], "big"), 2 + n
    start = pos + hdr
    if start + length > len(buf):
        raise ValueError("DER element exceeds buffer")
    return tag, start, start + length, start + length


def _der_time(buf: bytes, start: int, end: int, tag: int) -> dt.datetime:
    text = buf[start:end].decode("ascii").rstrip("Z")
    if tag == 0x17 and len(text) == 10:         # no seconds; strptime would take the minute's two digits for a minute and a second
        text += "00"
    fmt = "%y%m%d%H%M%S" if tag == 0x17 else "%Y%m%d%H%M%S"
    return dt.datetime.strptime(text, fmt).replace(tzinfo=dt.timezone.utc)


def _tbs_fields(der: bytes, t0: int, t1: int) -> list[tuple[int, int, int, int, int]]:
    """(tag, element start, content start, content end, element end) of each field of the tbsCertificate whose content
    is der[t0:t1], without the explicit [0] version. ValueError unless the six fields up to subjectPublicKeyInfo are
    there and every field lies inside the TBS."""
    fields, pos = [], t0
    while pos < t1:
        tag, s, e, nxt = _der_element(der, pos)
        if nxt > t1:
            raise ValueError("a tbsCertificate field runs past the tbsCertificate")
        fields.append((tag, pos, s, e, nxt))
        pos = nxt
    if fields and fields[0][0] == 0xA0:                # explicit [0] version
        fields = fields[1:]
    if len(fields) < 6:
        raise ValueError("tbsCertificate lacks signature, issuer, validity, subject or subjectPublicKeyInfo")
    return fields


def _name_bytes(cert: x509.Certificate, field_number: int = 2) -> bytes:
    """The issuer's name of a certificate (4: the subject's), as its bytes stand there. The library's reader raises for a text that it cannot decode."""
    tbs = cert.tbs_certificate_bytes
    _, t0, t1, _ = _der_element(tbs, 0)
    _, start, _, _, end = _tbs_fields(tbs, t0, t1)[field_number]
    return tbs[start:end]


def _lenient_anchor(der: bytes, klass: str, label: str) -> TrustAnchor:
    """The anchor from a certificate that a strict parser refuses. What follows the certificate in its file, and its extensions,
    are not read: an anchor is a name and a key."""
    read = parse_lenient_intermediate(der[:_der_element(der, 0)[3]], label, anchor=True)
    return TrustAnchor(read.subject_der, read.public_key, klass, label, f"{label} (non-strict encoding)", read.not_before, read.not_after,
                       lenient=True, certificate=read)


def _signed_by(child: x509.Certificate, public_key, unsure: bool = False) -> bool:
    """Verify child's signature with a raw public key (used for anchors). `unsure`: the answer where the signature cannot be
    checked at all, for instance because this system's library refuses SHA-1."""
    from cryptography.hazmat.primitives.asymmetric import padding as _pad

    try:
        if isinstance(public_key, ec.EllipticCurvePublicKey):
            public_key.verify(child.signature, child.tbs_certificate_bytes, ec.ECDSA(child.signature_hash_algorithm))
        elif isinstance(public_key, rsa.RSAPublicKey):
            params = child.signature_algorithm_parameters
            if not isinstance(params, (_pad.PKCS1v15, _pad.PSS)):
                params = _pad.PKCS1v15()
            public_key.verify(child.signature, child.tbs_certificate_bytes, params, child.signature_hash_algorithm)
        else:
            return False
        return True
    except InvalidSignature:
        return False
    except Exception:
        return unsure


# --- Non-strict intermediates of the hash-pinned trust set (review FF3-2) -------------------------------------------
# Intel's first-generation On-Die CA 'OnDie CA CSME Intermediate CA' encodes ecdsa-with-SHA384 with NULL parameters (the
# defect for which the OnDie root is already a lenient anchor, RFC 5758 forbids the parameters). Strict X.509 parsers
# refuse it, it has no strict twin, and it is the only issuer of the 'On Die CSME P_TGL / P_EBG / P_MCC' issuing CAs,
# so dropping it failed the EK chain of every such Intel PTT. A certificate that strict parsers refuse is used as an
# intermediate ONLY if all of this holds:
#   1. it is listed in the hash-pinned trust set (data/tpm-roots/index.json, format tgos-tpm-roots/1, imported from
#      Microsoft's Authenticode-signed TrustedTpm package) under its own path, with its SHA-256, as a lenient intermediate;
#   2. its signature verifies over its ORIGINAL to-be-signed bytes, with a supported algorithm named identically inside
#      and outside the TBS, under the key of a configured trust anchor that it names as its issuer (_same_name);
#   3. BasicConstraints cA=TRUE, read from the signed TBS bytes; keyCertSign if it has a keyUsage extension; no critical
#      extension outside KNOWN_CRITICAL_EXTENSIONS (audit EK-3, EK-5);
#   4. at chain-walk time it is valid now, or it was valid at its child's notBefore and has expired since (a warning,
#      D-043); its pathLenConstraint allows the CAs below it (EK-3); an extendedKeyUsage, if it has one, names the EK
#      purpose (EKU chaining, review RE-1); and its own child's signature verifies under its key.
# Certificates the TPM supplies (ek_chain) are never handled leniently: a non-strict one is ignored, not trusted.
PINNED_INDEX_NAME = "index.json"
PINNED_INDEX_FORMAT = "tgos-tpm-roots/1"
_SIG_ALGS = {   # signatureAlgorithm OID -> (key type, hash); RSASSA-PSS is deliberately not accepted leniently
    "1.2.840.10045.4.3.2": ("ecdsa", hashes.SHA256), "1.2.840.10045.4.3.3": ("ecdsa", hashes.SHA384),
    "1.2.840.10045.4.3.4": ("ecdsa", hashes.SHA512), "1.2.840.113549.1.1.11": ("rsa", hashes.SHA256),
    "1.2.840.113549.1.1.12": ("rsa", hashes.SHA384), "1.2.840.113549.1.1.13": ("rsa", hashes.SHA512),
}
_OLD_SIG_ALGS = {"1.2.840.113549.1.1.5": ("rsa", hashes.SHA1), "1.2.840.10045.4.1": ("ecdsa", hashes.SHA1)}     # they show a revocation, never trust
_NAME_KEYS = {"2.5.4.3": "CN", "2.5.4.11": "OU", "2.5.4.10": "O", "2.5.4.7": "L", "2.5.4.8": "ST", "2.5.4.6": "C",
              "2.5.4.5": "serialNumber", "1.2.840.113549.1.9.1": "emailAddress"}


def _alg_oid(buf: bytes, pos: int) -> str:
    """OID of the AlgorithmIdentifier SEQUENCE at `pos` (its parameters are ignored: their encoding is the defect)."""
    tag, s, e, _ = _der_element(buf, pos)
    if tag != 0x30:
        raise ValueError("AlgorithmIdentifier is not a SEQUENCE")
    otag, o0, o1, _ = _der_element(buf, s)
    if otag != 0x06 or o1 > e or o1 == o0:
        raise ValueError("AlgorithmIdentifier has no OID")
    return _oid(buf[o0:o1])


def _name_text(der: bytes) -> str:
    """RFC 4514-style text of a DER Name (display only; most specific RDN first, like pyca's rfc4514_string)."""
    try:
        _, s, e, _ = _der_element(der, 0)
        parts = []
        for _, rs, re_ in _children(der, s, e):                # RelativeDistinguishedName SET
            for _, a0, a1 in _children(der, rs, re_):           # AttributeTypeAndValue SEQUENCE
                (_, k0, k1), (vtag, v0, v1) = list(_children(der, a0, a1))[:2]
                raw = der[v0:v1]
                value = raw.decode("utf-16-be" if vtag == 0x1E else "utf-8", "replace")
                key = _oid(der[k0:k1])
                parts.append(f"{_NAME_KEYS.get(key, key)}={value}")
        return ",".join(reversed(parts))
    except (ValueError, IndexError):
        return "(undecodable name)"


def load_pinned_index(index_path: Path) -> dict[str, dict]:
    """{relative file path: entry} of a hash-pinned TPM trust set index (data/tpm-roots/index.json). Empty when the file
    is absent, unreadable or not of format tgos-tpm-roots/1: then nothing is ever handled leniently."""
    try:
        idx = json.loads(Path(index_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(idx, dict) or idx.get("format") != PINNED_INDEX_FORMAT or not isinstance(idx.get("files"), list):
        return {}
    return {e["file"]: e for e in idx["files"]
            if isinstance(e, dict) and isinstance(e.get("file"), str) and isinstance(e.get("sha256"), str)}


def _index_remarks(index: Path) -> list[str]:
    """What an operator has to know about an index: that it cannot be read, and a word in it that looks like a withdrawal, which nothing reads."""
    from ..policy.bootfiles import withdrawal_keys              # here, because the policy package imports this module

    if not load_pinned_index(index):
        return [f"{index}: not a readable list of the trust set, so it pins no intermediate CA. One that is not strict DER is used only where another index pins it"]
    doc = json.loads(index.read_text(encoding="utf-8"))
    places = [(str(e.get("file")) if isinstance(e, dict) else "an entry", e) for e in doc.pop("files")] + [("the list itself", doc)]
    return [f"{index}: nothing reads the key {odd[0]!r:.60} of {name:.120}, so it withdraws nothing. A root that signed itself is withdrawn by removing every "
            f"copy of its file, any other CA only by {REVOCATIONS_NAME}, because a TPM can send its certificate" for name, held in places if (odd := withdrawal_keys(held))]


def find_pinned_index(path: Path, levels: int = 3) -> tuple[Path, dict[str, dict]] | None:
    """The hash-pinned index that covers `path`: index.json of format tgos-tpm-roots/1 in its directory or up to
    `levels` parent directories (data/tpm-roots/intermediates/<vendor>/<file> -> data/tpm-roots/index.json)."""
    d = Path(path).resolve().parent
    for _ in range(levels + 1):
        entries = load_pinned_index(d / PINNED_INDEX_NAME)
        if entries:
            return d, entries
        if d.parent == d:
            break
        d = d.parent
    return None


# --- Revocations (E-237, D-119) -------------------------------------------------------------------------------------
# The trust set's revocation list (data/tpm-roots/revoked.json) holds the certificates that their issuers revoked, read
# from the issuers' CRLs when the list was made (tools/tpm_roots.py add-crl checks each CRL's signature with a stored
# CA's key). The verifier fetches nothing: the list is a snapshot, like the dbx list (D-078). It can only take trust
# away. A certificate on an EK path counts as revoked only if an entry has its serial number AND the revoking issuer's
# key verifies the certificate's own signature, so a match never depends on how a name is encoded, and an entry
# cannot hit a certificate that another key issued. Where the signature cannot be checked, because the library does not know its
# algorithm or refuses it, the serial number and the name decide alone (D-466). It covers what removing a CA from the trust set cannot: a copy of
# that CA which the TPM sends in its own chain. A list that exists but cannot be read refuses every EK certificate.
REVOCATIONS_NAME = "revoked.json"
REVOCATIONS_FORMAT = "tgos-tpm-revocations/1"
REVOCATIONS_MAX_BYTES = 4 * 1024 * 1024
CRL_KEYS = ("issuer", "issuer_key_sha256", "issuer_name_bound", "url", "fetched", "sha256", "crl_number", "this_update", "next_update", "entries",
            "verified_with", "encoding")       # what tools/tpm_roots.py writes about each CRL


def _only_keys(what: str, record: dict, *known: str) -> None:
    if other := set(record) - set(known):
        raise ValueError(f"{what} has a key that is not known: {sorted(other)[0]!r:.60}")


@dataclass
class Revocations:
    sources: list[str] = field(default_factory=list)
    # serial -> [(issuer key, issuer name (DER, text) or None, entry)]; the name is None for a CRL whose issuer name is
    # not the subject of the stored CA whose key signed it (then the key alone decides: fail closed, review RV37-1)
    by_serial: dict[int, list[tuple[object, tuple[bytes, str] | None, dict]]] = field(default_factory=dict)
    crls: int = 0
    problems: list[str] = field(default_factory=list)

    def count(self) -> int:
        return sum(len(v) for v in self.by_serial.values())

    def add_file(self, path: Path) -> None:
        """Read one revocation list into this one. Any defect drops the whole file and records a problem: then every
        EK certificate is refused (fail closed), never accepted because an entry could not be read."""
        from base64 import b64decode
        from cryptography.hazmat.primitives.serialization import load_der_public_key

        self.sources.append(str(path))
        try:
            raw = Path(path).read_bytes()
            if len(raw) > REVOCATIONS_MAX_BYTES:
                raise ValueError(f"larger than {REVOCATIONS_MAX_BYTES} bytes")
            doc = strict_json_loads(raw.decode("utf-8"))              # of a key that stands twice, one value would be lost (D-466)
            if not isinstance(doc, dict) or doc.get("format") != REVOCATIONS_FORMAT:
                raise ValueError(f"not of format {REVOCATIONS_FORMAT}")
            _only_keys("it", doc, "format", "about", "issuers", "names", "crls", "revoked")       # never read past (D-466)
            issuers, names, crls, revoked = doc.get("issuers"), doc.get("names"), doc.get("crls"), doc.get("revoked")
            if not isinstance(issuers, dict) or not isinstance(names, dict) or not isinstance(crls, list) \
                    or not isinstance(revoked, list):
                raise ValueError("issuers and names must be objects, crls and revoked lists")
            for crl in crls:
                _only_keys("a CRL's record", crl, *CRL_KEYS)
            keys = {}
            for digest, issuer in issuers.items():
                _only_keys("an issuer", issuer, "name", "spki")
                spki = b64decode(issuer["spki"], validate=True)
                if hashlib.sha256(spki).hexdigest() != digest:
                    raise ValueError(f"the key of issuer {digest[:16]}... does not match its SHA-256")
                key = load_der_public_key(spki)
                if not isinstance(key, (rsa.RSAPublicKey, ec.EllipticCurvePublicKey)):   # review RV37-3
                    raise ValueError(f"issuer {digest[:16]}... has a {type(key).__name__}, not an RSA or EC key")
                keys[digest] = (key, str(issuer["name"]))
            by_name = {}
            for digest, name in names.items():
                _only_keys("an issuer's name", name, "der", "text")
                der = b64decode(name["der"], validate=True)
                if hashlib.sha256(der).hexdigest() != digest:
                    raise ValueError(f"issuer name {digest[:16]}... does not match its SHA-256")
                by_name[digest] = (der, str(name["text"]))
            found: dict[int, list] = {}
            for e in revoked:
                _only_keys("an entry", e, "issuer_key_sha256", "issuer_name_sha256", "serial", "date", "reason", "crl")
                key, key_name = keys[e["issuer_key_sha256"]]
                name = None if e["issuer_name_sha256"] is None else by_name[e["issuer_name_sha256"]]
                serial = e["serial"]
                if not isinstance(serial, str) or not serial.startswith(("0x", "-0x")):
                    raise ValueError(f"serial {serial!r} is not a hex string with 0x")
                found.setdefault(int(serial, 16), []).append(
                    (key, name, {"issuer": name[1] if name else key_name, "date": str(e["date"]),
                                 "reason": str(e["reason"]), "crl": str(e["crl"])}))
        except Exception as exc:  # noqa: BLE001 - any defect, also RecursionError or an unknown key type (RV37-2)
            self.problems.append(f"the trust set's revocation list {path.name} could not be read ({type(exc).__name__}: "
                                 f"{(exc.strerror if isinstance(exc, OSError) else None) or str(exc):.160}), so no EK certificate is accepted until it is fixed (D-119)")
            return
        for serial, items in found.items():
            self.by_serial.setdefault(serial, []).extend(items)
        self.crls += len(crls)

    def revoked(self, serial: int | None, signed_by, issuer_der: bytes) -> str:
        """Why a certificate is revoked, or "": an entry with its serial number whose issuer key verifies its signature
        (`signed_by(key, the answer where it cannot be checked)`: yes only if a name was compared) and, when the entry has an issuer name, whose name is the certificate's issuer. Two CAs can share one key under different names, each with its own serial
        numbers and CRL (review RV37-1)."""
        for key, name, e in self.by_serial.get(serial, ()) if serial is not None else ():
            if name is not None and not _same_name(issuer_der, name[0]):
                continue
            if signed_by(key, name is not None):
                return (f"was revoked by its issuer {e['issuer']} on {e['date']} (reason: {e['reason']}; CRL {e['crl']}; "
                        "in the trust set's revocation list, D-119)")
        return ""


@dataclass
class LenientIntermediate:
    """A pinned CA certificate that strict parsers refuse, split by hand into its ORIGINAL signed TBS bytes and the
    fields needed to verify it and its children. Usable only once `verified_by` is set by TrustStore.verify_lenient()."""
    label: str
    sha256: str
    tbs: bytes                       # exactly the bytes the issuer signed, as stored in the pinned file
    signature: bytes
    sig_oid: str                     # Certificate.signatureAlgorithm
    tbs_sig_oid: str                 # TBSCertificate.signature (must name the same algorithm)
    issuer_der: bytes
    subject_der: bytes
    public_key: object
    not_before: dt.datetime
    not_after: dt.datetime
    is_ca: bool | None
    path_length: int | None = None   # BasicConstraints pathLenConstraint, read from the signed TBS (audit EK-3)
    key_usage: frozenset[int] | None = None       # keyUsage bits set (5 = keyCertSign); None: no keyUsage extension
    unknown_critical: tuple[str, ...] = ()        # critical extensions not in KNOWN_CRITICAL_EXTENSIONS (audit EK-5)
    eku: tuple[str, ...] | None = None            # extendedKeyUsage purposes; None: no EKU extension (review RE-1)
    dice: tuple[str, ...] = ()                    # DICE evidence extensions it carries (KI-62, D-105)
    pinned_as: str = ""              # path of the index entry that pins this file
    verified_by: TrustAnchor | None = None
    problem: str = ""
    serial: int | None = None        # serialNumber, read from the signed TBS (revocation list, D-119)

    @property
    def subject(self) -> str:
        return _name_text(self.subject_der)

    @property
    def display(self) -> str:
        return (f"{self.subject} (non-strict encoding; hash-pinned {self.label}; signature verified with "
                f"{self.verified_by.label})" if self.verified_by else f"{self.subject} (non-strict encoding; NOT verified)")

    def signed_by(self, public_key, unsure: bool | None = None) -> bool:
        """This certificate's own signature over its original TBS bytes, verified with `public_key`. `unsure`: the answer where it
        cannot be checked at all; only the lists of revocations ask with it, and for them SHA-1 counts too."""
        algorithms = _SIG_ALGS if unsure is None else {**_SIG_ALGS, **_OLD_SIG_ALGS}
        if self.sig_oid not in algorithms:
            return bool(unsure)
        kind, hash_cls = algorithms[self.sig_oid]
        try:
            if kind == "ecdsa" and isinstance(public_key, ec.EllipticCurvePublicKey):
                public_key.verify(self.signature, self.tbs, ec.ECDSA(hash_cls()))
            elif kind == "rsa" and isinstance(public_key, rsa.RSAPublicKey):
                public_key.verify(self.signature, self.tbs, padding.PKCS1v15(), hash_cls())
            else:
                return False
            return True
        except InvalidSignature:
            return False
        except Exception:  # noqa: BLE001 - not checked, so not signed by this key as far as trust goes
            return bool(unsure)

    def signed_by_certificate(self, issuer: x509.Certificate) -> bool:
        try:
            return self.signed_by(issuer.public_key())
        except Exception:  # noqa: BLE001 - a key type that the library does not support signed nothing
            return False

    def issues(self, cert: x509.Certificate, original: "LenientIntermediate | None" = None) -> bool:
        """True only for a VERIFIED intermediate that `cert` names and whose key verifies `cert`, or the `original` that `cert`
        is the copy to read of."""
        return (self.verified_by is not None and _same_name(self.subject_der, cert.issuer.public_bytes())
                and (_signed_by(cert, self.public_key) if original is None else original.signed_by(self.public_key)))


def parse_lenient_intermediate(der: bytes, label: str, leaf: bool = False, anchor: bool = False) -> LenientIntermediate:
    """Split one DER Certificate that a strict parser refuses. Raises ValueError for anything that is not exactly one
    Certificate SEQUENCE of tbsCertificate, signatureAlgorithm and a BIT STRING signature. `leaf`: the EK certificate itself. `anchor`: a root, whose extensions nothing reads."""
    from cryptography.hazmat.primitives.serialization import load_der_public_key

    tag, c0, c1, cend = _der_element(der, 0)
    if tag != 0x30 or cend != len(der):
        raise ValueError("not exactly one DER Certificate SEQUENCE")
    ttag, t0, t1, tbs_end = _der_element(der, c0)
    if ttag != 0x30:
        raise ValueError("tbsCertificate is not a SEQUENCE")
    sig_oid = _alg_oid(der, tbs_end)
    _, _, _, alg_end = _der_element(der, tbs_end)
    btag, b0, b1, bend = _der_element(der, alg_end)
    if btag != 0x03 or bend != c1 or b1 - b0 < 2 or der[b0] != 0:
        raise ValueError("signatureValue is not a BIT STRING (no unused bits) that ends the Certificate")
    fields = _tbs_fields(der, t0, t1)
    if any(fields[i][0] != 0x30 for i in (1, 2, 3, 4, 5)):
        raise ValueError("tbsCertificate lacks signature, issuer, validity, subject or subjectPublicKeyInfo")
    tbs_sig_oid = _alg_oid(der, fields[1][1])
    serial = int.from_bytes(der[fields[0][2]:fields[0][3]], "big", signed=True) if fields[0][0] == 0x02 else None
    _, _, vs, _, _ = fields[3]
    tag_nb, nb_s, nb_e, after_nb = _der_element(der, vs)
    tag_na, na_s, na_e, _ = _der_element(der, after_nb)
    tbs = der[c0:tbs_end]
    exts = {} if anchor else _extension_map(tbs)
    ca, path_length, key_usage, unknown = _ca_constraints(exts, leaf)
    eku = _eku(exts[OID_EXTENDED_KEY_USAGE][1]) if OID_EXTENDED_KEY_USAGE in exts else None
    return LenientIntermediate(
        label=label, sha256=hashlib.sha256(der).hexdigest(), tbs=tbs, signature=der[b0 + 1:b1], sig_oid=sig_oid,
        tbs_sig_oid=tbs_sig_oid, issuer_der=der[fields[2][1]:fields[2][4]], subject_der=der[fields[4][1]:fields[4][4]],
        public_key=load_der_public_key(der[fields[5][1]:fields[5][4]]),
        not_before=_der_time(der, nb_s, nb_e, tag_nb), not_after=_der_time(der, na_s, na_e, tag_na),
        is_ca=ca, path_length=path_length, key_usage=key_usage, unknown_critical=unknown,
        eku=None if eku is None else tuple(eku), dice=_dice_extensions(exts), serial=serial)


# --- An EK certificate that is not strict DER (AT-05, D-465) ----------------------------------------------------------
# Real EK certificates break DER in ways that a strict parser refuses as a whole, so every PC with such a chip was "not met"
# at every verifier. Three are read (evidence/fixes/honest-pcs/README.md):
#   - the members of a SET inside a name in another order than DER's: 13 of the 17 stored Nuvoton roots have such a name,
#     and a chip's certificate repeats its root's name as the issuer;
#   - an extension's critical flag FALSE, the DEFAULT, written out: Intel's EK certificates of the platforms before its On-Die CA;
#   - a time without its seconds, "1606071212Z": AMD's EK certificates from the issuer TPMINTRM. It means the full minute.
# The certificate is then read from a copy that differs in nothing but these, and the library reads the copy as strictly as any
# other certificate, so every other defect is refused. The copy says what the certificate holds and proves nothing: the
# signature must verify over the ORIGINAL bytes, and every rule of the chain walk holds as for any other certificate.
def _tlv(tag: int, content: bytes) -> bytes:
    """One DER element."""
    n = len(content)
    size = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag, n] if n < 0x80 else [tag, 0x80 | len(size), *size]) + content


def _elements(buf: bytes) -> list[tuple[int, bytes]]:
    """(tag, content) of the elements that fill `buf`. ValueError if one's length is not in DER's one form, so that writing it
    again with _tlv() gives the same bytes."""
    out = [(tag, buf[s:e]) for tag, s, e in _children(buf, 0, len(buf))]
    if b"".join(_tlv(*x) for x in out) != buf:
        raise ValueError("a length is not in DER's shortest form")
    return out


def _one(buf: bytes, tag: int, what: str) -> bytes:
    """The content of `buf`, which is one element with this tag."""
    found = _elements(buf)
    if len(found) != 1 or found[0][0] != tag:
        raise ValueError(f"{what} is not one element with the tag {tag:#04x}")
    return found[0][1]


def _name_in_order(name: bytes) -> bytes:
    """`name`, one Name, with the members of each SET sorted by their bytes, as DER has them: the same bytes, moved."""
    rdns = [_elements(_one(_tlv(*rdn), 0x31, "a part of a name")) for rdn in _elements(_one(name, 0x30, "a name"))]
    return _tlv(0x30, b"".join(_tlv(0x31, b"".join(sorted(_tlv(*m) for m in members))) for members in rdns))


# The text types of a name and how each holds its characters, as the library reads them (a PrintableString with other bytes than ASCII is out there)
_TEXT_TYPES = {**dict.fromkeys((0x0C, 0x12, 0x13, 0x14, 0x16, 0x1A), "utf-8"), 0x1C: "utf-32-be", 0x1E: "utf-16-be"}
NAME_MAX_BYTES = 1024                       # the longest name in data/tpm-roots has 180


@functools.lru_cache(maxsize=256)
def _name_read(name: bytes) -> tuple[frozenset, ...] | None:
    """A DER name as its parts in their order, each a set of (attribute, value) and how often it stands there. A text is its characters, whatever text type holds
    them; anything else stays its tag and its bytes. None: not readable, or longer than any maker's. A PC sends the name, and the
    walk compares it with that of every anchor, so what was read is kept."""
    def value(tag: int, content: bytes):
        return content.decode(_TEXT_TYPES[tag]) if tag in _TEXT_TYPES else (tag, content)

    if len(name) > NAME_MAX_BYTES:
        return None
    try:
        parts = [[_elements(_one(_tlv(*m), 0x30, "a member of a name")) for m in _elements(_one(_tlv(*rdn), 0x31, "a part of a name"))]
                 for rdn in _elements(_one(name, 0x30, "a name"))]
        return tuple(frozenset(Counter((attribute, value(*held)) for attribute, held in members).items()) for members in parts)
    except ValueError:                                  # UnicodeDecodeError is one too, and so is a member of another number of elements
        return None


def _same_name(a: bytes, b: bytes) -> bool:
    """Whether two DER names are the same, whatever the order inside their SETs, because a SET has none (X.501), and whatever text
    types they are written in (RFC 5280, 7.1). It only finds the key that has to verify the signature; it proves nothing."""
    return a == b or ((read := _name_read(a)) is not None and read == _name_read(b))


def _without_false_flags(field: bytes) -> bytes:
    """The [3] field of a tbsCertificate without the critical flags that say FALSE, which DER leaves out."""
    out = []
    for ext in _elements(_one(_one(field, 0xA3, "the extensions field"), 0x30, "the extensions")):
        items = _elements(_one(_tlv(*ext), 0x30, "an extension"))
        if len(items) == 3 and items[1] == (0x01, b"\x00"):
            del items[1]
        out.append(_tlv(0x30, b"".join(_tlv(*i) for i in items)))
    return _tlv(0xA3, _tlv(0x30, b"".join(out)))


def _with_seconds(validity: bytes) -> bytes:
    """The validity field with ":00" where a UTCTime has no seconds."""
    times = _elements(_one(validity, 0x30, "the validity"))
    return _tlv(0x30, b"".join(_tlv(tag, text[:10] + b"00Z" if tag == 0x17 and re.fullmatch(rb"[0-9]{10}Z", text) else text)
                               for tag, text in times))


def _strict_copy(der: bytes) -> tuple[bytes, str]:
    """`der`, one DER Certificate, without the defects named above, and which of them it had."""
    cert = _elements(_one(der, 0x30, "the certificate"))
    fields, repaired = _elements(_one(_tlv(*cert[0]), 0x30, "the tbsCertificate")) if cert else [], []
    if not fields:
        raise ValueError("an empty certificate")
    issuer = 3 if fields[0][0] == 0xA0 else 2                   # after the version, if one is there, and two more fields
    for i, element in enumerate(fields):
        old = _tlv(*element)
        if i in (issuer, issuer + 2):
            new, what = _name_in_order(old), "the parts of a name are not in DER's order"
        elif i == issuer + 1:
            new, what = _with_seconds(old), "a time has no seconds"
        elif element[0] == 0xA3:
            new, what = _without_false_flags(old), "an extension's critical flag FALSE is written out"
        else:
            continue
        if new != old:
            fields[i] = _elements(new)[0]
            repaired += [what] * (what not in repaired)
    cert[0] = (0x30, b"".join(_tlv(*f) for f in fields))
    return _tlv(0x30, b"".join(_tlv(*c) for c in cert)), "; ".join(repaired)


def _load_leaf(der: bytes) -> tuple[x509.Certificate, LenientIntermediate | None, str]:
    """An EK certificate: (the certificate, None, "") for one in strict DER. For one that only those defects keep from it: the
    copy to read, the original split into its signed bytes, its signature and its issuer's name, and what was repaired in the
    copy. Any other one raises what the strict reader says, and what it says about the copy when that is something else."""
    try:
        return _load_path_certificate(der), None, ""
    except Exception as strict:
        try:
            return _load_repaired_leaf(der)
        except Exception as second:  # noqa: BLE001 - not even readable that way
            if str(second) == str(strict) or isinstance(second, _NoKnownDefect):
                raise strict from None
            raise ValueError(f"{strict}; and without the defects that TGOS allows (D-465): {second}") from None


class _NoKnownDefect(ValueError):
    """A certificate that is not strict DER for another reason than the known defects."""


def certifies(der: bytes, ek_public: bytes) -> bool:
    """Whether `der` is a certificate for the key `ek_public` (TPM2B_PUBLIC). It says nothing about who signed it."""
    try:
        return _same_key(_load_leaf(der)[0], parse_public(ek_public))
    except Exception:  # noqa: BLE001 - what cannot be read is no certificate for it
        return False


def _load_repaired_leaf(der: bytes) -> tuple[x509.Certificate, LenientIntermediate, str]:
    try:
        copy, repaired = _strict_copy(der)
    except ValueError:
        repaired = ""
    if not repaired:
        raise _NoKnownDefect("none of the known defects")
    split = parse_lenient_intermediate(der, "EK certificate", leaf=True)
    if split.sig_oid not in _SIG_ALGS or split.tbs_sig_oid != split.sig_oid:
        raise ValueError(f"signature algorithm {split.sig_oid} (inside the signed part {split.tbs_sig_oid}) is not supported")
    return _load_path_certificate(copy), split, repaired


def _ways(path: Path, links: list[Path] | None = None) -> list[Path]:
    """`path` as it was named, and each name that a link on the way leads to; the last one is where it really is. The way is walked as the
    kernel walks it: ".." is the folder above the one that a link leads to."""
    links = [] if links is None else links
    ways = [Path("/")]
    for part in (path if path.is_absolute() else Path.cwd() / path).parts[1:]:
        if part == "..":
            ways = [*(way.parent for way in ways[:-1] if not way.is_symlink()), ways[-1].parent]
            continue
        ways = [way / part for way in ways]
        if ways[-1].is_symlink() and len(links) < 40:                   # as many as Linux follows
            links.append(ways[-1])
            ways += _ways(ways[-1].parent / os.readlink(ways[-1]), links)
    return ways


@dataclass
class TrustStore:
    anchors: list[TrustAnchor] = field(default_factory=list)
    intermediates: list[x509.Certificate] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    # FF3-2: pinned non-strict intermediates; only those with verified_by set are ever used (see verify_lenient)
    lenient_intermediates: list[LenientIntermediate] = field(default_factory=list)
    # D-119: the revocation lists of the trust sets that add_dir loaded from (None: no list was found), and the
    # strict anchors that a loaded list revokes (not used; review RV37-7)
    revocations: Revocations | None = None
    dropped_anchors: list[str] = field(default_factory=list)
    remarks: list[str] = field(default_factory=list)        # what is wrong with an index of a trust set, which is no certificate

    def add_revocations(self, path: Path) -> None:
        """Read a revocation list (format tgos-tpm-revocations/1) once; add_dir does this for the list of the trust set
        that covers a directory. A list that cannot be read refuses every EK certificate. The list counts for every anchor,
        whichever was read first."""
        if self.revocations is None:
            self.revocations = Revocations()
        if os.path.realpath(path) not in map(os.path.realpath, self.revocations.sources):
            self.revocations.add_file(path)
            kept = [a for a in self.anchors if self._not_revoked(a)]
            if len(kept) < len(self.anchors):
                self.anchors = kept
                for li in self.lenient_intermediates:                   # one that a dropped anchor verified needs another
                    if li.verified_by is not None and not any(li.verified_by is a for a in kept):
                        li.verified_by = None
                self.verify_lenient()

    def _not_revoked(self, anchor: TrustAnchor) -> bool:
        """Whether no list revokes this anchor; one that is revoked is noted. Microsoft's package stores some issuing CAs as roots,
        and one that its issuer revoked is no anchor."""
        why = self.revoked(anchor.certificate) if anchor.certificate is not None else ""
        if why:
            self.dropped_anchors.append(f"{anchor.label} {why}")
        return not why

    def revoked(self, cert, original: "LenientIntermediate | None" = None) -> str:
        """Why `cert` (a strict certificate or a pinned non-strict intermediate) is revoked, or "". `original`: `cert` is the
        copy to read of this certificate (_load_repaired_leaf), whose bytes the issuer signed."""
        if self.revocations is None:
            return ""
        if original is not None:
            cert = original
        if isinstance(cert, LenientIntermediate):
            return self.revocations.revoked(cert.serial, cert.signed_by, cert.issuer_der)
        return self.revocations.revoked(cert.serial_number, lambda key, unsure: _signed_by(cert, key, unsure), _name_bytes(cert))

    def add_file(self, path: Path, klass: str, label: str | None = None, as_intermediate: bool = False) -> None:
        data = Path(path).read_bytes()
        if not as_intermediate and klass not in ("physical", "virtual"):
            raise ValueError("trust class must be physical or virtual")
        if b"-----BEGIN" in data:
            ders = [c.public_bytes(serialization.Encoding.DER) for c in load_pem_certificates(data)] \
                if not as_intermediate else []
            if as_intermediate:
                self.intermediates.extend(load_pem_certificates(data))
                return
        else:
            ders = [data]
            if as_intermediate:
                try:
                    self.intermediates.append(_load_path_certificate(data))  # intermediates parse strictly...
                except ValueError as exc:
                    self._add_pinned_lenient(Path(path), data, label or Path(path).name, exc)   # ...unless pinned
                return
        for der in ders:
            try:
                c = load_certificate(der)
                anchor = TrustAnchor(c.subject.public_bytes(), c.public_key(), klass, label or c.subject.rfc4514_string(),
                                     c.subject.rfc4514_string(), c.not_valid_before_utc, c.not_valid_after_utc, certificate=c)
            except ValueError:
                anchor = _lenient_anchor(der, klass, label or Path(path).name)
            if self._not_revoked(anchor):
                self.anchors.append(anchor)

    def _add_pinned_lenient(self, path: Path, der: bytes, label: str, strict_error: Exception) -> None:
        """Keep a non-strict intermediate aside (unverified) if, and only if, the hash-pinned trust set lists exactly
        this file as a lenient intermediate; otherwise refuse it as before (the caller reports it as skipped)."""
        found = find_pinned_index(path)
        digest = hashlib.sha256(der).hexdigest()
        if found is None:
            raise ValueError(f"{strict_error} (not strict DER, and no hash-pinned trust set index covers it)")
        root, entries = found
        try:
            rel = path.resolve().relative_to(root).as_posix()
        except ValueError:
            rel = ""
        entry = entries.get(rel)
        if not entry or entry.get("sha256") != digest or entry.get("lenient") is not True \
                or entry.get("kind") != "intermediates":
            raise ValueError(f"{strict_error} (not strict DER, and not pinned as a lenient intermediate in "
                             f"{root / PINNED_INDEX_NAME}: sha256 {digest[:16]}...)")
        li = parse_lenient_intermediate(der, label)
        li.pinned_as = f"{root / PINNED_INDEX_NAME}:{rel}"
        self.lenient_intermediates.append(li)

    def verify_lenient(self) -> list[LenientIntermediate]:
        """Verify every pinned non-strict intermediate that is not verified yet against the configured trust anchors
        (idempotent; re-run after adding anchors). Returns the usable ones; the others keep `problem` and are never used.
        Validity is checked at each chain walk, like an anchor's."""
        for li in self.lenient_intermediates:
            if li.verified_by is not None:
                continue
            if li.sig_oid not in _SIG_ALGS:
                li.problem = f"unsupported signature algorithm {li.sig_oid}"
            elif li.tbs_sig_oid != li.sig_oid:
                li.problem = f"signature algorithm {li.sig_oid} differs from the one inside the TBS ({li.tbs_sig_oid})"
            elif li.is_ca is not True:
                li.problem = "not a CA (no BasicConstraints cA=TRUE in the signed TBS)"
            elif li.key_usage is not None and _KU_KEY_CERT_SIGN not in li.key_usage:
                li.problem = "may not sign certificates (its keyUsage lacks keyCertSign)"
            elif li.unknown_critical:
                li.problem = (f"carries an unknown critical extension {', '.join(li.unknown_critical)} "
                              "(RFC 5280 4.2: refused)")
            else:
                li.verified_by = next((a for a in self.anchors
                                       if _same_name(a.subject_der, li.issuer_der) and li.signed_by(a.public_key)), None)
                li.problem = "" if li.verified_by else (
                    "no configured trust anchor named as its issuer verifies its signature over its original TBS bytes")
        return [li for li in self.lenient_intermediates if li.verified_by is not None]

    def usable_lenient(self) -> list[LenientIntermediate]:
        return [li for li in self.lenient_intermediates if li.verified_by is not None]

    def add_dir(self, directory: Path, klass: str, as_intermediate: bool = False) -> list[str]:
        """Load every certificate under `directory`; unparsable files are skipped and reported, never trusted. A
        non-strict intermediate pinned in the trust set index is used only once its signature verified with a configured
        anchor (verify_lenient, run here; run it again if anchors are added later); until then it is reported here."""
        skipped = []
        before = len(self.lenient_intermediates)
        # D-119: the revocation list sits next to the index of the hash-pinned trust set that covers this directory
        # (data/tpm-roots/revoked.json for data/tpm-roots/physical), so the documented command uses it without a flag. It counts
        # also where that index cannot be read or is missing, and each one that is there counts: beside the folder as it was named and beside the one that a
        # link of that name leads to, beside each link on the way, also to one certificate, and in each folder whose certificates are read (D-466).
        inside = sorted(Path(directory).glob("**/*"))
        certificates = [p for p in inside if p.suffix.lower() in (".pem", ".crt", ".cer", ".der") and p.is_file()]
        ways = _ways(Path(directory))
        above = [ways[-1], *list(ways[-1].parents)[:2]]
        ways += [way.parent for p in certificates if p.is_symlink() for way in _ways(p)]
        beside = [d / REVOCATIONS_NAME for way in ways for d in (way, *list(way.parents)[:2])]
        for found in {os.path.realpath(p): p for p in (*beside, *(p for p in inside if p.name == REVOCATIONS_NAME)) if os.path.lexists(p)}.values():
            self.add_revocations(found)
        if index := next((d / PINNED_INDEX_NAME for d in above if os.path.lexists(d / PINNED_INDEX_NAME)), None):
            self.remarks += [r for r in _index_remarks(index) if r not in self.remarks]
        for p in certificates:
            try:
                self.add_file(p, klass, label=f"{p.parent.name}/{p.name}", as_intermediate=as_intermediate)
            except Exception as exc:  # noqa: BLE001 - report, do not trust
                skipped.append(f"{p.name}: {exc}")
        if len(self.lenient_intermediates) > before:
            self.verify_lenient()
            skipped += [f"{li.label}: pinned non-strict intermediate NOT used: {li.problem}"
                        for li in self.lenient_intermediates[before:] if li.verified_by is None]
        self.skipped.extend(skipped)
        return skipped


@dataclass
class EKCertResult:
    ok: bool = False
    trust: str = "untrusted"            # physical | virtual | untrusted
    anchor: str = ""
    manufacturer_id: str = ""
    manufacturer: str = ""
    model: str = ""
    version: str = ""
    chain: list[str] = field(default_factory=list)
    # E-382 (D-184): the chain as a signed result shows it (see shown_chain)
    chain_shown: list[str] = field(default_factory=list)
    key_matches_ek: bool = False
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# The key types of the TPM makers' CAs in data/tpm-roots that load strictly: RSA with e = 65537 and 2048 or 4096 bits, and
# EC on P-256, P-384 and P-521 (audit A4-1 counted 127 RSA 2048, 54 RSA 4096, 109 P-256, 78 P-384, 36 P-521).
CHAIN_KEY_CURVES = frozenset({"secp256r1", "secp384r1", "secp521r1"})


def _slow_key(cert: x509.Certificate) -> str:
    """Audits A-2 and A4-1: why a TPM-supplied chain certificate's key is not used to verify signatures, or "". An
    allow-list: RSA with the public exponent 65537 and at most 4096 bits, or EC on P-256, P-384 or P-521, the key types of
    every TPM maker's CA in data/tpm-roots (E-246, E-251). Any other key that the library can read (a DSA key of 10,000
    bits costs about 11 ms per check, an RSA 2048 key 0.03 ms) is ignored, so a request cannot make the chain walk slow
    with keys no maker uses. A key the library cannot read is left in: its signature check fails at once (about 1 us,
    review RA4-6)."""
    try:
        pk = cert.public_key()
    except Exception:  # noqa: BLE001 - an unreadable key is refused by the walk's own checks
        return ""
    if isinstance(pk, rsa.RSAPublicKey):
        n = pk.public_numbers()
        if n.e != 65537:
            return f"RSA key has a {n.e.bit_length()}-bit public exponent, not 65537"
        if pk.key_size > 4096:
            return f"RSA key has {pk.key_size} bits, more than 4096"
        return ""
    if isinstance(pk, ec.EllipticCurvePublicKey):
        if pk.curve.name in CHAIN_KEY_CURVES:
            return ""
        return f"elliptic-curve key is on {pk.curve.name[:40]}, not P-256, P-384 or P-521"
    kind = type(pk).__name__.replace("_", "").replace("PublicKey", "") or "unknown"
    return f"key is of the type {kind[:40]}, not RSA or EC on P-256, P-384 or P-521"


def _same_key(cert: x509.Certificate, ek: PublicArea) -> bool:
    try:
        pk = cert.public_key()          # raises for a key type the library does not support (audit EK-4)
        ek_key = ek.public_key()
    except Exception:  # noqa: BLE001 - a key that cannot be read is not this TPM's EK
        return False
    if isinstance(pk, rsa.RSAPublicKey) and isinstance(ek_key, rsa.RSAPublicKey):
        return pk.public_numbers() == ek_key.public_numbers()
    if isinstance(pk, ec.EllipticCurvePublicKey) and isinstance(ek_key, ec.EllipticCurvePublicKey):
        return pk.public_numbers() == ek_key.public_numbers()
    return False


# --- Lenient extension reading ------------------------------------------------------------------------------
# Real EK certificates are not always strict DER (e.g. Intel PTT EK certificates encode BasicConstraints cA=FALSE,
# a DEFAULT value DER forbids). pyca/cryptography then refuses to expose *any* extension. The signature over the
# TBS bytes is unaffected, so the extensions are read directly from the signed TBS bytes: leniently on DEFAULT values,
# strictly on structure. Every malformation is a ValueError, never an IndexError (audit EK-4), and every certificate of
# the path is read this way, so one reader decides for strict and non-strict certificates alike.
_TCG_KEYS = {"2.23.133.2.1": "manufacturer", "2.23.133.2.2": "model", "2.23.133.2.3": "version"}
OID_BASIC_CONSTRAINTS, OID_KEY_USAGE, OID_EXTENDED_KEY_USAGE, OID_SUBJECT_ALT_NAME = (
    "2.5.29.19", "2.5.29.15", "2.5.29.37", "2.5.29.17")
_KU_KEY_CERT_SIGN, _KU_CRL_SIGN = 5, 6            # keyUsage bit numbers (RFC 5280 4.2.1.3)
_KU_NAMES = {_KU_KEY_CERT_SIGN: "keyCertSign", _KU_CRL_SIGN: "cRLSign"}

# Audit EK-5. RFC 5280 4.2: a certificate that marks critical an extension the relying party does not recognize MUST be
# refused. These are the extensions TGOS reads, or recognizes as ones that only identify or locate and restrict nothing.
# Every certificate of the path (the EK certificate and every intermediate, strict or pinned non-strict) is refused if it
# marks any other extension critical. Trust anchors are a pinned name and key (RFC 5280 6.1.1 d); their extensions are
# not read. Not recognized, so refused when critical: nameConstraints, policyConstraints, policyMappings,
# inhibitAnyPolicy (constraints TGOS does not evaluate), cRLDistributionPoints and freshestCRL (TGOS checks no
# revocation), the TCG DICE extensions (TcbInfo and others) and every vendor extension. The stored trust set and the
# vectors mark only the first five critical (tests/test_audit_ekcert.py).
KNOWN_CRITICAL_EXTENSIONS = {
    OID_BASIC_CONSTRAINTS: "basicConstraints: read (cA, pathLenConstraint)",
    OID_KEY_USAGE: "keyUsage: read (keyCertSign, cRLSign)",
    OID_EXTENDED_KEY_USAGE: "extKeyUsage: read in the EK certificate (tcg-kp-EKCertificate) and in every intermediate "
                            "(EKU chaining, review RE-1); Intel's EPID and Microsoft's Pluton issuing CAs mark it critical",
    OID_SUBJECT_ALT_NAME: "subjectAltName: read in the EK certificate (TCG TPM manufacturer, model, version); RFC 5280 "
                          "makes it critical when the subject is empty, as in TPM 2.0 EK certificates",
    "2.5.29.32": "certificatePolicies: every policy is accepted, as RFC 5280 6.1 with the initial policy set "
                 "any-policy and no explicit policy required (90 stored CA certificates mark it critical)",
    "2.5.29.35": "authorityKeyIdentifier: identifies only",
    "2.5.29.14": "subjectKeyIdentifier: identifies only",
    "2.5.29.18": "issuerAltName: identifies only",
    "2.5.29.9": "subjectDirectoryAttributes: describes only (TCG TPM specification and security assertions)",
    "1.3.6.1.5.5.7.1.1": "authorityInfoAccess: locates only (TGOS never fetches anything)",
    "1.3.6.1.5.5.7.1.11": "subjectInfoAccess: locates only (TGOS never fetches anything)",
}


# Review RE-5: decoding one sub-identifier of n bytes costs time quadratic in n (each step shifts a growing integer), and
# the EK certificate is read before any signature is checked. The library (pyca/cryptography) refuses an OBJECT
# IDENTIFIER over 63 content bytes and an arc over 128 bits; a UUID OID (ITU-T X.667, 2.25.<128-bit arc>) needs 19 bytes
# for its arc. The longest OID in the stored trust set and the vectors has 12 bytes, its longest sub-identifier 3
# (evidence/audit-2026-12-15/fixes/ekcert_chain_check.py, part 4).
_OID_MAX_BYTES = 64
_OID_MAX_SUBID_BYTES = 19


def _oid(raw: bytes) -> str:
    """Dotted text of the content octets of an OBJECT IDENTIFIER. ValueError if it is empty, its last sub-identifier
    never ends (audit EK-4), it is longer than 64 bytes or one sub-identifier is longer than 19 bytes (review RE-5)."""
    if not raw or raw[-1] & 0x80:
        raise ValueError("empty or truncated OBJECT IDENTIFIER")
    if len(raw) > _OID_MAX_BYTES:
        raise ValueError(f"OBJECT IDENTIFIER of {len(raw)} bytes (at most {_OID_MAX_BYTES} are read)")
    subids, val, run = [], 0, 0
    for b in raw:
        run += 1
        if run > _OID_MAX_SUBID_BYTES:
            raise ValueError(f"OBJECT IDENTIFIER with a sub-identifier over {_OID_MAX_SUBID_BYTES} bytes")
        val = (val << 7) | (b & 0x7F)
        if not b & 0x80:
            subids.append(val)
            val, run = 0, 0
    first = subids[0]
    head = [0, first] if first < 40 else [1, first - 40] if first < 80 else [2, first - 80]
    return ".".join(map(str, head + subids[1:]))


def _children(buf: bytes, start: int, end: int):
    pos = start
    while pos < end:
        tag, s, e, nxt = _der_element(buf, pos)
        if nxt > end:
            raise ValueError("DER element runs past its parent")
        yield tag, s, e
        pos = nxt


def _extension_list(tbs: bytes) -> list[tuple[str, bool, bytes]]:
    """(OID, critical, DER value) of every extension of a TBSCertificate, read from its signed bytes, in order. ValueError
    unless the [3] field is one Extensions SEQUENCE of SEQUENCE {OID, [BOOLEAN], OCTET STRING} that names no extension
    twice (RFC 5280 4.2)."""
    _, t0, t1, _ = _der_element(tbs, 0)
    out, seen, blocks = [], set(), 0
    for tag, s, e in _children(tbs, t0, t1):
        if tag != 0xA3:  # [3] extensions
            continue
        blocks += 1
        stag, s2, e2, send = _der_element(tbs, s)
        if blocks > 1 or stag != 0x30 or send != e:
            raise ValueError("extensions are not one SEQUENCE in one [3] field")
        for xtag, xs, xe in _children(tbs, s2, e2):
            items = list(_children(tbs, xs, xe)) if xtag == 0x30 else []
            if not 2 <= len(items) <= 3 or items[0][0] != 0x06 or items[-1][0] != 0x04:
                raise ValueError("an extension is not SEQUENCE {OID, [critical BOOLEAN], OCTET STRING}")
            critical = False
            if len(items) == 3:
                btag, b0, b1 = items[1]
                if btag != 0x01 or b1 - b0 != 1:
                    raise ValueError("an extension's critical flag is not a BOOLEAN")
                critical = tbs[b0] != 0
            oid = _oid(tbs[items[0][1]:items[0][2]])
            if oid in seen:
                raise ValueError(f"extension {oid} appears twice")
            seen.add(oid)
            out.append((oid, critical, tbs[items[-1][1]:items[-1][2]]))
    return out


def _extension_map(tbs: bytes) -> dict[str, tuple[bool, bytes]]:
    return {oid: (critical, value) for oid, critical, value in _extension_list(tbs)}


def _raw_extensions(cert: x509.Certificate) -> dict[str, bytes]:
    return {oid: value for oid, (_critical, value) in _extension_map(cert.tbs_certificate_bytes).items()}


def _single(v: bytes, tag: int, what: str) -> tuple[int, int]:
    """(content start, content end) of `v`, which must be exactly one DER element with `tag`."""
    t, s, e, end = _der_element(v, 0)
    if t != tag or end != len(v):
        raise ValueError(f"{what} is not one {'SEQUENCE' if tag == 0x30 else 'BIT STRING'}")
    return s, e


def _basic_constraints(v: bytes) -> tuple[bool, int | None]:
    """(cA, pathLenConstraint) of a BasicConstraints value: SEQUENCE { cA BOOLEAN DEFAULT FALSE, pathLenConstraint
    INTEGER (0..MAX) OPTIONAL }. An encoded DEFAULT (Intel's cA=FALSE) is read; anything else is a ValueError."""
    s, e = _single(v, 0x30, "BasicConstraints")
    items, ca, path_length = list(_children(v, s, e)), False, None
    if items and items[0][0] == 0x01:
        _, b0, b1 = items.pop(0)
        if b1 - b0 != 1:
            raise ValueError("BasicConstraints cA is not a BOOLEAN")
        ca = v[b0] != 0
    if items and items[0][0] == 0x02:
        _, n0, n1 = items.pop(0)
        if n1 == n0 or v[n0] & 0x80:
            raise ValueError("BasicConstraints pathLenConstraint is not an INTEGER 0..MAX")
        path_length = int.from_bytes(v[n0:n1], "big")
    if items:
        raise ValueError("BasicConstraints holds more than cA and pathLenConstraint")
    return ca, path_length


def _key_usage(v: bytes, every_set_bit: bool = False) -> frozenset[int]:
    """Numbers of the bits set in a KeyUsage BIT STRING (0 digitalSignature ... 5 keyCertSign, 6 cRLSign). ValueError if
    a bit the encoding marks as unused is set (X.690 11.2.1; none of the 401 stored keyUsage values does), unless
    `every_set_bit`: then such a bit counts as set. That is the reading for the EK certificate itself (KI-91): EK
    certificates need not be strict DER (Intel's encode a DEFAULT cA=FALSE, which is why the raw reader exists), and the
    leaf's keyUsage is read only to refuse keyCertSign and cRLSign, which a set bit can only add. A CA keeps the strict
    reading. Whether any vendor sets a bit in the unused region is not known (UNIT: made-up certificates only)."""
    s, e = _single(v, 0x03, "keyUsage")
    if e == s or v[s] > 7 or (e - s == 1 and v[s]):
        raise ValueError("keyUsage is not a BIT STRING")
    if v[s] and v[e - 1] & ((1 << v[s]) - 1) and not every_set_bit:
        raise ValueError("keyUsage sets a bit its encoding marks as unused")
    used = (e - s - 1) * 8 - (0 if every_set_bit else v[s])
    # Only the nine named bits (0 digitalSignature ... 8 decipherOnly) mean something; reading no further keeps the work
    # independent of the length of a keyUsage in an unsigned certificate (review RE-5).
    return frozenset(i for i in range(min(used, 9)) if v[s + 1 + i // 8] & (0x80 >> (i % 8)))


def _eku(v: bytes) -> list[str]:
    """The purposes of an ExtKeyUsageSyntax value: SEQUENCE SIZE (1..MAX) OF OBJECT IDENTIFIER."""
    s, e = _single(v, 0x30, "extKeyUsage")
    out = []
    for tag, cs, ce in _children(v, s, e):
        if tag != 0x06:
            raise ValueError("extKeyUsage holds something that is not an OBJECT IDENTIFIER")
        out.append(_oid(v[cs:ce]))
    if not out:
        raise ValueError("extKeyUsage is empty")
    return out


def _ca_constraints(exts: dict[str, tuple[bool, bytes]], leaf: bool = False) -> tuple[bool | None, int | None,
                                                                                     frozenset[int] | None,
                                                                                     tuple[str, ...]]:
    """(cA or None without BasicConstraints, pathLenConstraint, keyUsage bits or None, unknown critical OIDs). `leaf`: the
    EK certificate itself, whose keyUsage counts every set bit (KI-91)."""
    bc = _basic_constraints(exts[OID_BASIC_CONSTRAINTS][1]) if OID_BASIC_CONSTRAINTS in exts else None
    ku = _key_usage(exts[OID_KEY_USAGE][1], every_set_bit=leaf) if OID_KEY_USAGE in exts else None
    unknown = tuple(o for o, (critical, _) in exts.items() if critical and o not in KNOWN_CRITICAL_EXTENSIONS)
    ca, path_length = (None, None) if bc is None else bc
    return ca, path_length, ku, unknown


def _raw_tcg_attributes(cert: x509.Certificate) -> dict[str, str]:
    out, v = {}, _raw_extensions(cert).get(OID_SUBJECT_ALT_NAME)
    if not v:
        return out
    s, e = _single(v, 0x30, "subjectAltName")
    for tag, gs, ge in _children(v, s, e):
        if tag != 0xA4:  # directoryName
            continue
        _, ns, ne, nend = _der_element(v, gs)
        if nend != ge:
            raise ValueError("directoryName is not one Name")
        for _, rs, rend in _children(v, ns, ne):
            for _, a0, a1 in _children(v, rs, rend):
                items = list(_children(v, a0, a1))
                if len(items) < 2 or items[0][0] != 0x06:
                    raise ValueError("a directoryName attribute is not {type, value}")
                key = _TCG_KEYS.get(_oid(v[items[0][1]:items[0][2]]))
                if key:
                    out[key] = v[items[1][1]:items[1][2]].decode("utf-8", "replace")
    return out


def _tcg_attributes(cert: x509.Certificate, warnings: list[str] | None = None) -> dict[str, str]:
    out = {}
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return out
    except Exception:  # noqa: BLE001 - ValueError for an encoded DEFAULT; the raw reader raises ValueError if malformed
        if warnings is not None:
            warnings.append("EK certificate is not strict DER (encoded DEFAULT); extensions read leniently from the signed TBS")
        return _raw_tcg_attributes(cert)
    for dn in san.get_values_for_type(x509.DirectoryName):
        for attr in dn:
            key = {OID_TPM_MANUFACTURER: "manufacturer", OID_TPM_MODEL: "model", OID_TPM_VERSION: "version"}.get(attr.oid)
            if key:
                out[key] = str(attr.value)
    return out


def _under_the_name(cert: x509.Certificate, name: bytes) -> x509.Certificate:
    """`cert` with `name` as its subject. Its own signature no longer fits, so it is good for nothing but its key."""
    der = cert.public_bytes(serialization.Encoding.DER)
    _, c0, c1, _ = _der_element(der, 0)
    _, t0, t1, _ = _der_element(der, c0)
    _, start, _, _, end = _tbs_fields(der, t0, t1)[4]
    return _load_path_certificate(_tlv(0x30, _tlv(0x30, der[t0:start] + name + der[end:t1]) + der[t1:c1]))


def _issued_by(child: x509.Certificate, parent: x509.Certificate) -> bool:
    """Whether `child` names `parent` as its issuer and the parent's key signed it. The library compares the names' text types
    too, which say nothing (D-465): then it gets the parent under the name that the child writes, and still checks all the rest itself."""
    try:
        named, own = _name_bytes(child), _name_bytes(parent, 4)
        if named != own and _same_name(named, own):
            parent = _under_the_name(parent, named)
        child.verify_directly_issued_by(parent)
        return True
    except Exception:
        return False


def _names_a_tpm_maker(attrs: dict[str, str]) -> bool:
    """Does the TCG subjectAltName's TPM manufacturer (2.23.133.2.1) name a vendor of TPM_MANUFACTURERS? Any other
    value, or none, does not (review RE-2)."""
    return attrs.get("manufacturer", "").removeprefix("id:").upper() in TPM_MANUFACTURERS


def _leaf_profile_problems(exts: dict[str, tuple[bool, bytes]], attrs: dict[str, str],
                           warnings: list[str]) -> list[str]:
    """Audit EK-1 and EK-5: is the leaf an EK certificate? A key certified for another purpose (a DICE alias or TLS
    client certificate, a device-identity key, a CA key) is not an EK, even when a physical anchor's hierarchy issued it.
    The purpose of the CAs above it is checked in the walk (EKU chaining, review RE-1)."""
    problems = []
    unknown = [o for o, (critical, _) in exts.items() if critical and o not in KNOWN_CRITICAL_EXTENSIONS]
    if unknown:
        problems.append(f"EK certificate carries an unknown critical extension {', '.join(unknown)} "
                        "(RFC 5280 4.2: refused)")
    if OID_EXTENDED_KEY_USAGE in exts:
        if OID_TCG_KP_EK_CERTIFICATE.dotted_string not in _eku(exts[OID_EXTENDED_KEY_USAGE][1]):
            problems.append("EK certificate's extended key usage lacks tcg-kp-EKCertificate (2.23.133.8.1): its key is "
                            "certified for other purposes only (RFC 5280 4.2.1.12)")
    elif _names_a_tpm_maker(attrs):
        warnings.append("EK certificate has no EKU (common on older TPMs); its TCG subjectAltName names the TPM maker")
    else:
        problems.append("EK certificate has neither the tcg-kp-EKCertificate EKU (2.23.133.8.1) nor a TCG "
                        "subjectAltName naming a TPM manufacturer of the TCG vendor registry: nothing says that it "
                        "certifies a TPM's endorsement key")
    ca, _, ku, _ = _ca_constraints(exts, leaf=True)
    if ca:
        problems.append("EK certificate is a CA certificate (BasicConstraints cA=TRUE): an EK is a decryption key")
    signs = [name for bit, name in _KU_NAMES.items() if ku is not None and bit in ku]
    if signs:
        problems.append(f"EK certificate's key usage allows {' and '.join(signs)}: an EK never signs certificates or CRLs")
    return problems


def _issuer_problems(name: str, not_before: dt.datetime, not_after: dt.datetime, ca: bool | None,
                     path_length: int | None, ku: frozenset[int] | None, unknown: tuple[str, ...],
                     eku: list[str] | tuple[str, ...] | None, below: int, child_not_before: dt.datetime,
                     now: dt.datetime) -> tuple[list[str], list[str]]:
    """(problems, warnings): why an intermediate cannot issue the certificate below it, and what is only worth a
    warning. RFC 5280 6.1.4 (k), (l), (m), (n) (audit EK-3, EK-5); EKU chaining (review RE-1); validity (audit EK-2, D-043).
    `below`: the CA certificates between it and the EK certificate, self-issued ones not counted. `child_not_before`: the
    notBefore of the certificate it issued."""
    problems, warnings = [], []
    if unknown:
        problems.append(f"{name} carries an unknown critical extension {', '.join(unknown)} (RFC 5280 4.2: refused)")
    if ca is None:
        problems.append(f"{name} lacks BasicConstraints")
    elif not ca:
        problems.append(f"{name} is not a CA")
    elif path_length is not None and below > path_length:
        problems.append(f"{name} allows {path_length} CA certificate(s) below it (pathLenConstraint), the path has {below}")
    if ku is not None and _KU_KEY_CERT_SIGN not in ku:
        problems.append(f"{name} may not sign certificates (its keyUsage lacks keyCertSign)")
    # Review RE-1, EKU chaining: a CA whose extendedKeyUsage restricts its key to other purposes (a DICE Embedded CA:
    # tcg-dice-kp-eca) does not issue EK certificates, whatever profile the certificate it signed claims. A CA without
    # an EKU is not restricted (RFC 5280 4.2.1.12); the stored ones that have one all name tcg-kp-EKCertificate. Intel's
    # on-die PTT CA, which comes from the TPM, names 2.23.133.8.12: it passes here, and the walk then requires an
    # anchor of Intel's On-Die CA hierarchy (KI-90, _odca_purpose_only). A CA without an EKU (or with
    # anyExtendedKeyUsage) that carries a DICE extension passes here too; the walk then requires one of Intel's own
    # anchors (KI-62, D-105, _dice_extensions).
    if eku is not None and OID_TCG_KP_EK_CERTIFICATE.dotted_string not in eku and OID_ANY_EXTENDED_KEY_USAGE not in eku \
            and OID_INTEL_ODCA_EK_ISSUING not in eku:
        problems.append(f"{name} may not issue EK certificates: its extended key usage names "
                        f"{', '.join(list(eku)[:4])}{' ...' if len(eku) > 4 else ''}, neither tcg-kp-EKCertificate "
                        "(2.23.133.8.1) nor anyExtendedKeyUsage (EKU chaining)")
    # D-043 (review RE-4): valid now, or valid when it issued the certificate below it and expired since. The second is
    # a warning, as for an EK certificate outside its dates: TPMs outlive the CAs that certified them. Not yet valid
    # now, or expired and dated outside its period by the certificate it issued: refused.
    period = f"valid from {not_before:%Y-%m-%d} to {not_after:%Y-%m-%d}"
    if now < not_before:
        problems.append(f"intermediate {name} is not currently valid ({period})")
    elif now > not_after:
        if not not_before <= child_not_before <= not_after:
            problems.append(f"intermediate {name} is not currently valid ({period}), and the certificate it issued is "
                            f"dated outside that period (notBefore {child_not_before:%Y-%m-%d})")
        else:
            warnings.append(f"intermediate {name} expired on {not_after:%Y-%m-%d}; it was valid on "
                            f"{child_not_before:%Y-%m-%d}, the notBefore of the certificate it issued (D-043: like an "
                            "EK certificate outside its dates, a warning)")
    return problems, warnings


EK_SHOWN = "EK certificate (its subject is not shown, D-184)"
TPM_CA_SHOWN = "a CA certificate that the TPM supplied (its subject is not shown, D-184)"


def shown_chain(chain: list, store: "TrustStore") -> list[str]:
    """E-382 (D-184, TGOS-PRIV-1): the path below the anchor as a signed result shows it. A maker may write a serial number
    or a device's own name into the EK certificate's subject, and a DICE layer CA that the TPM supplies is one device's
    by design: shown, such a subject is the same at every verifier and names the TPM, whatever pseudonym each verifier
    gives it. Only the subjects of CA certificates of the verifier's own trust set are shown."""
    known = store.intermediates
    return [EK_SHOWN] + [c.subject.rfc4514_string() if any(c == k for k in known) else TPM_CA_SHOWN for c in chain[1:]]


def _odca_purpose_only(eku) -> bool:
    """KI-90: does this extendedKeyUsage allow EK certificates only through Intel's on-die purpose 2.23.133.8.12?"""
    return (eku is not None and OID_INTEL_ODCA_EK_ISSUING in eku and OID_TCG_KP_EK_CERTIFICATE.dotted_string not in eku
            and OID_ANY_EXTENDED_KEY_USAGE not in eku)


def _anchor_key_hash(anchor: TrustAnchor) -> str:
    try:
        spki = anchor.public_key.public_bytes(serialization.Encoding.DER,
                                              serialization.PublicFormat.SubjectPublicKeyInfo)
    except Exception:  # noqa: BLE001 - a key that cannot be written out is not one of Intel's
        return ""
    return hashlib.sha256(spki).hexdigest()


def _intel_on_die_anchor(anchor: TrustAnchor) -> bool:
    return _anchor_key_hash(anchor) in INTEL_ON_DIE_ANCHOR_KEYS


def _intel_firmware_anchor(anchor: TrustAnchor) -> bool:
    """KI-62 (D-105): an anchor of Intel's On-Die CA or Intel's DICE SubCA, below which DICE layer CAs are Intel's."""
    key = _anchor_key_hash(anchor)
    return bool(key) and (key in INTEL_ON_DIE_ANCHOR_KEYS or key in INTEL_DICE_ANCHOR_KEYS)


def _dice_extensions(exts: dict[str, tuple[bool, bytes]]) -> tuple[str, ...]:
    """The DICE evidence extensions among `exts`, in the certificate's order (KI-62): TCG DICE's arc 2.23.133.5.4 and
    Open DICE's extension."""
    return tuple(oid for oid in exts if oid.startswith(DICE_EXTENSION_ARC) or oid == OID_OPEN_DICE)


def _dice_layer(dice_exts: tuple[str, ...], eku) -> str:
    """KI-62 (D-105): '' if the CA may issue EK certificates under any anchor, else how it is a DICE layer CA without
    the EK purpose. DICE evidence: its DICE extensions and the key purposes of its EKU in TCG DICE's arc (RK-1)."""
    evidence = list(dice_exts) + [p for p in eku or () if p.startswith(DICE_EXTENSION_ARC)]
    if not evidence or (eku is not None and OID_TCG_KP_EK_CERTIFICATE.dotted_string in eku):
        return ""
    shown = ", ".join(f"{DICE_NAMES[o]} {o}" if o in DICE_NAMES else o for o in evidence[:3])
    return (f"DICE evidence {shown}{' ...' if len(evidence) > 3 else ''}; "
            f"{'no extended key usage' if eku is None else 'an extended key usage without tcg-kp-EKCertificate'}")


def _strict_dice(cert: x509.Certificate) -> tuple[str, ...]:
    try:
        return _dice_extensions(_extension_map(cert.tbs_certificate_bytes))
    except ValueError:  # unreadable extensions are already a problem of _strict_issuer_problems
        return ()


def _strict_eku(cert: x509.Certificate):
    try:
        exts = _extension_map(cert.tbs_certificate_bytes)
        return _eku(exts[OID_EXTENDED_KEY_USAGE][1]) if OID_EXTENDED_KEY_USAGE in exts else None
    except ValueError:
        return None


def _strict_issuer_problems(cert: x509.Certificate, below: int, now: dt.datetime, *,
                            child_not_before: dt.datetime) -> tuple[list[str], list[str]]:
    name = cert.subject.rfc4514_string()
    try:
        exts = _extension_map(cert.tbs_certificate_bytes)
        ca, path_length, ku, unknown = _ca_constraints(exts)
        eku = _eku(exts[OID_EXTENDED_KEY_USAGE][1]) if OID_EXTENDED_KEY_USAGE in exts else None
    except ValueError as exc:
        return [f"extensions of {name} unreadable: {exc}"], []
    return _issuer_problems(name, cert.not_valid_before_utc, cert.not_valid_after_utc, ca, path_length, ku, unknown,
                            eku, below, child_not_before, now)


def validate_ek_certificate(cert_der: bytes, ek: PublicArea, store: TrustStore,
                            extra_intermediates: list[bytes] | None = None,
                            now: dt.datetime | None = None) -> EKCertResult:
    """Is `cert_der` an EK certificate for `ek` that chains to a configured anchor? Never raises: whatever the input, the
    answer is a result, and one that cannot be checked is untrusted (INV-21, audit EK-4)."""
    try:
        return _validate_ek_certificate(cert_der, ek, store, extra_intermediates, now)
    except Exception as exc:  # noqa: BLE001 - defense in depth: the readers above raise ValueError, handled inside
        return EKCertResult(problems=[f"EK certificate could not be checked: {type(exc).__name__}: {exc}"])


def _validate_ek_certificate(cert_der: bytes, ek: PublicArea, store: TrustStore,
                             extra_intermediates: list[bytes] | None, now: dt.datetime | None) -> EKCertResult:
    res = EKCertResult()
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        leaf, original, repaired = _load_leaf(cert_der)
    except Exception as exc:  # noqa: BLE001 - whatever the library raises for bytes that are no certificate
        res.problems.append(f"EK certificate is not valid DER X.509: {exc}")
        return res
    if original is not None:                # what its issuer signed (D-465)
        res.warnings.append(f"the EK certificate is not strict DER: {repaired}. It is read from a copy in DER's form, and its "
                            "signature is verified over its original bytes (D-465)")
    try:
        exts = _extension_map(leaf.tbs_certificate_bytes)
        attrs = _tcg_attributes(leaf, res.warnings)
        res.problems += _leaf_profile_problems(exts, attrs, res.warnings)
    except ValueError as exc:   # the leaf is not signed-checked yet: anything may be in it (audit EK-4)
        attrs = {}
        res.problems.append(f"EK certificate extensions unreadable: {exc}")
    res.manufacturer_id = attrs.get("manufacturer", "").removeprefix("id:").upper()
    res.manufacturer = TPM_MANUFACTURERS.get(res.manufacturer_id, "unknown")
    res.model, res.version = attrs.get("model", ""), attrs.get("version", "")
    res.key_matches_ek = _same_key(leaf, ek)
    if not res.key_matches_ek:
        res.problems.append("EK certificate public key does not match the TPM's endorsement key")
    # E-236, D-118: the key credential activation encrypts to is the TPM's own EK; whoever can compute its private key can
    # activate the credential without the TPM, whatever certificate it carries.
    if rsa_key_has_roca_fingerprint(ek):
        res.problems.append("the TPM's RSA endorsement key " + ROCA_PROBLEM)
    if not (leaf.not_valid_before_utc <= now <= leaf.not_valid_after_utc):
        res.warnings.append("EK certificate outside its validity period (TPMs often outlive EK certificate dates)")
    if store.revocations is not None:   # D-119
        res.problems += store.revocations.problems
        why = store.revoked(leaf, original)
        if why:
            res.problems.append("EK certificate " + why)

    pool = list(store.intermediates)
    lenient = store.usable_lenient()
    pinned_lenient = {li.sha256: li for li in lenient}
    for i, d in enumerate(extra_intermediates or [], 1):
        try:
            c = _load_path_certificate(d)
            slow = _slow_key(c)
            if slow:            # audit A-2: a signature check with such a key costs up to a hundred times more
                res.warnings.append(f"TPM-supplied chain certificate #{i} was ignored: its {slow}; no TPM maker's CA in "
                                    "data/tpm-roots has one")
                continue
            pool.append(c)
        except Exception:  # noqa: BLE001 - TPM-supplied path material is untrusted: never lenient, never fatal (FF3-2)
            twin = pinned_lenient.get(hashlib.sha256(d).hexdigest()) if isinstance(d, (bytes, bytearray)) else None
            res.warnings.append(f"TPM-supplied chain certificate #{i} is byte-identical to the hash-pinned non-strict "
                                f"intermediate {twin.label}; the pinned copy is used" if twin else
                                f"TPM-supplied chain certificate #{i} is not strict DER X.509 and was ignored (certificates "
                                "from the TPM are never accepted leniently)")
    chain, current = [leaf], leaf
    final_anchor, odca_only, dice_layers = None, [], []
    for _ in range(6):
        signed = original if current is leaf else None
        anchor = next((a for a in store.anchors if a.issues(current, signed)), None)
        if anchor:
            final_anchor = anchor
            res.trust, res.anchor = anchor.klass, anchor.label
            res.chain = [c.subject.rfc4514_string() for c in chain] + [anchor.display]
            res.chain_shown = shown_chain(chain, store) + [anchor.display]
            if anchor.not_before and anchor.not_after and not (anchor.not_before <= now <= anchor.not_after):
                res.problems.append(f"trust anchor {anchor.label} is not currently valid")
            break
        # EK-3: CA certificates between the next issuer and the EK certificate; a self-issued one does not count
        below = sum(1 for c in chain[1:] if c.subject != c.issuer)
        # Every certificate that names `current`'s issuer and verifies its signature is a candidate; the first one that
        # may issue it (validity, CA, path length, keyCertSign, critical extensions, EKU) is used, so a stored expired
        # copy of a CA does not hide the renewed one the TPM sends (audit EK-2).
        child_not_before = current.not_valid_before_utc
        options = []
        for c in pool:
            # audit A-2: a certificate already on the path is no candidate (a self-issued CA would be checked again at
            # every step)
            if any(c is x or c == x for x in chain):
                continue
            if c.subject == current.issuer and (_issued_by(current, c) if signed is None else signed.signed_by_certificate(c)):
                problems, cautions = _strict_issuer_problems(c, below, now, child_not_before=child_not_before)
                # D-119: a revoked candidate is one with a problem, so a renewed copy that is not revoked is used
                # instead (a maker that re-issues a CA under the same key revokes the old certificate, not the key).
                why = store.revoked(c)
                options.append((c, problems + [f"{c.subject.rfc4514_string()} {why}"] if why else problems, cautions))
        # FF3-2: a hash-pinned non-strict intermediate whose own signature over its original TBS bytes was verified
        # with a configured anchor (TrustStore.verify_lenient); `current` must verify under its key. The walk ends at
        # that anchor, which is checked again here.
        # Every one that issues `current`, so a revoked copy does not hide a renewed one (review RV37-6).
        for li in (x for x in lenient if x.issues(current, signed) and x.signed_by(x.verified_by.public_key)):
            problems, cautions = _issuer_problems(li.label, li.not_before, li.not_after, li.is_ca, li.path_length,
                                                  li.key_usage, li.unknown_critical, li.eku, below, child_not_before,
                                                  now)
            why = store.revoked(li)
            options.append((li, problems + [f"{li.subject} {why}"] if why else problems, cautions))
        if not options:
            res.problems.append(f"no trusted issuer found for {current.issuer.rfc4514_string()}")
            break
        parent, problems, cautions = next((o for o in options if not o[1]), options[0])
        res.warnings += cautions
        parent_name = parent.subject if isinstance(parent, LenientIntermediate) else parent.subject.rfc4514_string()
        parent_eku = parent.eku if isinstance(parent, LenientIntermediate) else _strict_eku(parent)
        if _odca_purpose_only(parent_eku):
            odca_only.append(parent_name)
        # KI-62 (D-105): a DICE layer CA without the EK purpose; judged once the anchor is known
        why = _dice_layer(parent.dice if isinstance(parent, LenientIntermediate) else _strict_dice(parent), parent_eku)
        if why:
            dice_layers.append(f"{parent_name} ({why})")
        if isinstance(parent, LenientIntermediate):
            anchor = final_anchor = parent.verified_by
            res.trust, res.anchor = anchor.klass, anchor.label
            res.chain = [c.subject.rfc4514_string() for c in chain] + [parent.display, anchor.display]
            res.chain_shown = shown_chain(chain, store) + [parent.display, anchor.display]
            res.warnings.append(f"the chain runs through {parent.subject} ({parent.label}), a non-strict-DER intermediate "
                                f"CA of the hash-pinned trust set; its signature was verified over its original TBS "
                                f"bytes with {anchor.label}")
            res.problems += problems
            if anchor.not_before and anchor.not_after and not (anchor.not_before <= now <= anchor.not_after):
                res.problems.append(f"trust anchor {anchor.label} is not currently valid")
            break
        if problems:
            res.problems += problems
            break
        chain.append(parent)
        current = parent
    else:
        res.problems.append("certificate chain too long")
    if odca_only and final_anchor is not None and not _intel_on_die_anchor(final_anchor):
        res.problems.append(f"{'; '.join(odca_only)} may issue EK certificates only under Intel's On-Die CA: the "
                            f"extended key usage names {OID_INTEL_ODCA_EK_ISSUING} (the purpose of Intel's on-die PTT "
                            f"CAs, KI-90) and neither tcg-kp-EKCertificate (2.23.133.8.1) nor anyExtendedKeyUsage, and "
                            f"the chain ends at {final_anchor.label} (EKU chaining)")
    if dice_layers and final_anchor is not None:
        which = (f"{dice_layers[0]} is a DICE layer CA" if len(dice_layers) == 1
                 else f"{'; '.join(dice_layers)}: each is a DICE layer CA")
        if _intel_firmware_anchor(final_anchor):
            res.warnings.append(f"{which}; accepted because the chain ends at Intel's {final_anchor.label}, below which "
                                "DICE layer CAs are trusted as Intel's (D-105)")
        else:
            res.problems.append(f"{which}: its key belongs to the firmware layer it certifies, and only a CA whose "
                                "extended key usage names tcg-kp-EKCertificate (2.23.133.8.1) issues EK certificates "
                                f"under any anchor; the chain ends at {final_anchor.label}, not at one of Intel's own "
                                "anchors (KI-62, D-105)")
    if res.trust == "virtual" or res.model.lower() == "swtpm" or res.manufacturer_id == "00001014":
        res.trust = "virtual" if res.trust != "untrusted" else "untrusted"
        res.warnings.append("software/virtual TPM: proves the attestation path only, not physical platform trust")
    if res.problems:
        # A chain to an anchor proves nothing if e.g. the certificate's key is not this TPM's EK (review verifier-3).
        res.trust = "untrusted"
    res.ok = not res.problems and res.trust in ("physical", "virtual")
    return res
