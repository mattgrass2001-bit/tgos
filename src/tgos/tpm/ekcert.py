"""Endorsement Key certificate validation and TPM provenance classification.

The EK certificate is what turns "some TPM" into "a TPM made by X": it must chain to a root the verifier trusts,
and its public key must equal the EK the TPM actually holds (otherwise a genuine certificate could be paired
with a software key). Roots are classified: `physical` (TPM manufacturer CAs) or `virtual` (e.g. the lab's
swtpm CA). A virtual classification can never be upgraded to physical by policy.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import threading
import warnings
from dataclasses import dataclass, field
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from .structures import PublicArea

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


def load_pem_certificates(data: bytes) -> list[x509.Certificate]:
    """x509.load_pem_x509_certificates() without that warning, as load_certificate()."""
    return _quietly(x509.load_pem_x509_certificates, data)


OID_TCG_KP_EK_CERTIFICATE = x509.ObjectIdentifier("2.23.133.8.1")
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
    subject_name: x509.Name | None = None   # strict anchors: Name equality ignores ASN.1 string-type differences

    def issues(self, cert: x509.Certificate) -> bool:
        """True if `cert` names this anchor as issuer (DER or Name equality) and its signature verifies."""
        named = self.subject_der == cert.issuer.public_bytes() or (
            self.subject_name is not None and self.subject_name == cert.issuer)
        return named and _signed_by(cert, self.public_key)


def _der_element(buf: bytes, pos: int) -> tuple[int, int, int, int]:
    """Return (tag, content_start, content_end, element_end) of the DER element at pos."""
    tag, first = buf[pos], buf[pos + 1]
    if first < 0x80:
        length, hdr = first, 2
    else:
        n = first & 0x7F
        if not 1 <= n <= 4:
            raise ValueError("unsupported DER length")
        length, hdr = int.from_bytes(buf[pos + 2:pos + 2 + n], "big"), 2 + n
    start = pos + hdr
    if start + length > len(buf):
        raise ValueError("DER element exceeds buffer")
    return tag, start, start + length, start + length


def _der_time(buf: bytes, start: int, end: int, tag: int) -> dt.datetime:
    text = buf[start:end].decode("ascii").rstrip("Z")
    fmt = "%y%m%d%H%M%S" if tag == 0x17 else "%Y%m%d%H%M%S"
    return dt.datetime.strptime(text, fmt).replace(tzinfo=dt.timezone.utc)


def _lenient_anchor(der: bytes, klass: str, label: str) -> TrustAnchor:
    """Extract subject, SubjectPublicKeyInfo and validity from a certificate a strict parser refuses."""
    from cryptography.hazmat.primitives.serialization import load_der_public_key

    _, c0, _, _ = _der_element(der, 0)                 # Certificate SEQUENCE
    _, t0, t1, _ = _der_element(der, c0)               # tbsCertificate SEQUENCE
    fields, pos = [], t0
    while pos < t1:
        tag, s, e, nxt = _der_element(der, pos)
        fields.append((tag, pos, s, e, nxt))
        pos = nxt
    if fields and fields[0][0] == 0xA0:                # explicit [0] version
        fields = fields[1:]
    # serialNumber, signature, issuer, validity, subject, subjectPublicKeyInfo
    _, _, vs, ve, _ = fields[3]
    tag_nb, nb_s, nb_e, after_nb = _der_element(der, vs)
    tag_na, na_s, na_e, _ = _der_element(der, after_nb)
    subj = der[fields[4][1]:fields[4][4]]
    spki = der[fields[5][1]:fields[5][4]]
    return TrustAnchor(subject_der=subj, public_key=load_der_public_key(spki), klass=klass, label=label,
                       display=f"{label} (non-strict encoding)", not_before=_der_time(der, nb_s, nb_e, tag_nb),
                       not_after=_der_time(der, na_s, na_e, tag_na), lenient=True)


def _signed_by(child: x509.Certificate, public_key) -> bool:
    """Verify child's signature with a raw public key (used for anchors)."""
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
    except Exception:
        return False


# --- Non-strict intermediates of the hash-pinned trust set (review FF3-2) -------------------------------------------
# Intel's first-generation On-Die CA 'OnDie CA CSME Intermediate CA' encodes ecdsa-with-SHA384 with NULL parameters (the
# defect for which the OnDie root is already a lenient anchor, RFC 5758 forbids the parameters). Strict X.509 parsers
# refuse it, it has no strict twin, and it is the only issuer of the 'On Die CSME P_TGL / P_EBG / P_MCC' issuing CAs,
# so dropping it failed the EK chain of every such Intel PTT. A certificate that strict parsers refuse is used as an
# intermediate ONLY if all of this holds:
#   1. it is listed in the hash-pinned trust set (data/tpm-roots/index.json, format tgos-tpm-roots/1, imported from
#      Microsoft's Authenticode-signed TrustedTpm package) under its own path, with its SHA-256, as a lenient intermediate;
#   2. its signature verifies over its ORIGINAL to-be-signed bytes, with a supported algorithm named identically inside
#      and outside the TBS, under the key of a configured trust anchor whose subject is byte-for-byte its issuer;
#   3. BasicConstraints cA=TRUE, read from the signed TBS bytes;
#   4. at chain-walk time it is within its validity period and its own child's signature verifies under its key.
# Certificates the TPM supplies (ek_chain) are never handled leniently: a non-strict one is ignored, not trusted.
PINNED_INDEX_NAME = "index.json"
PINNED_INDEX_FORMAT = "tgos-tpm-roots/1"
_SIG_ALGS = {   # signatureAlgorithm OID -> (key type, hash); RSASSA-PSS is deliberately not accepted leniently
    "1.2.840.10045.4.3.2": ("ecdsa", hashes.SHA256), "1.2.840.10045.4.3.3": ("ecdsa", hashes.SHA384),
    "1.2.840.10045.4.3.4": ("ecdsa", hashes.SHA512), "1.2.840.113549.1.1.11": ("rsa", hashes.SHA256),
    "1.2.840.113549.1.1.12": ("rsa", hashes.SHA384), "1.2.840.113549.1.1.13": ("rsa", hashes.SHA512),
}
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
    pinned_as: str = ""              # path of the index entry that pins this file
    verified_by: TrustAnchor | None = None
    problem: str = ""

    @property
    def subject(self) -> str:
        return _name_text(self.subject_der)

    @property
    def display(self) -> str:
        return (f"{self.subject} (non-strict encoding; hash-pinned {self.label}; signature verified with "
                f"{self.verified_by.label})" if self.verified_by else f"{self.subject} (non-strict encoding; NOT verified)")

    def signed_by(self, public_key) -> bool:
        """This certificate's own signature over its original TBS bytes, verified with `public_key`."""
        kind, hash_cls = _SIG_ALGS.get(self.sig_oid, (None, None))
        try:
            if kind == "ecdsa" and isinstance(public_key, ec.EllipticCurvePublicKey):
                public_key.verify(self.signature, self.tbs, ec.ECDSA(hash_cls()))
            elif kind == "rsa" and isinstance(public_key, rsa.RSAPublicKey):
                public_key.verify(self.signature, self.tbs, padding.PKCS1v15(), hash_cls())
            else:
                return False
            return True
        except Exception:  # noqa: BLE001 - any failure means "not signed by this key"
            return False

    def issues(self, cert: x509.Certificate) -> bool:
        """True only for a VERIFIED intermediate that `cert` names (byte-equal DER) and whose key verifies `cert`."""
        return (self.verified_by is not None and cert.issuer.public_bytes() == self.subject_der
                and _signed_by(cert, self.public_key))


def parse_lenient_intermediate(der: bytes, label: str) -> LenientIntermediate:
    """Split one DER Certificate that a strict parser refuses. Raises ValueError for anything that is not exactly one
    Certificate SEQUENCE of tbsCertificate, signatureAlgorithm and a BIT STRING signature."""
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
    fields, pos = [], t0
    while pos < t1:
        ftag, fs, fe, nxt = _der_element(der, pos)
        fields.append((ftag, pos, fs, fe, nxt))
        pos = nxt
    if fields and fields[0][0] == 0xA0:                # explicit [0] version
        fields = fields[1:]
    if len(fields) < 6 or any(fields[i][0] != 0x30 for i in (1, 2, 3, 4, 5)):
        raise ValueError("tbsCertificate lacks signature, issuer, validity, subject or subjectPublicKeyInfo")
    tbs_sig_oid = _alg_oid(der, fields[1][1])
    _, _, vs, _, _ = fields[3]
    tag_nb, nb_s, nb_e, after_nb = _der_element(der, vs)
    tag_na, na_s, na_e, _ = _der_element(der, after_nb)
    tbs = der[c0:tbs_end]
    bc = _raw_extensions_from_tbs(tbs).get("2.5.29.19")
    return LenientIntermediate(
        label=label, sha256=hashlib.sha256(der).hexdigest(), tbs=tbs, signature=der[b0 + 1:b1], sig_oid=sig_oid,
        tbs_sig_oid=tbs_sig_oid, issuer_der=der[fields[2][1]:fields[2][4]], subject_der=der[fields[4][1]:fields[4][4]],
        public_key=load_der_public_key(der[fields[5][1]:fields[5][4]]),
        not_before=_der_time(der, nb_s, nb_e, tag_nb), not_after=_der_time(der, na_s, na_e, tag_na),
        is_ca=None if bc is None else _is_ca_value(bc))


@dataclass
class TrustStore:
    anchors: list[TrustAnchor] = field(default_factory=list)
    intermediates: list[x509.Certificate] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    # FF3-2: pinned non-strict intermediates; only those with verified_by set are ever used (see verify_lenient)
    lenient_intermediates: list[LenientIntermediate] = field(default_factory=list)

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
                    self.intermediates.append(load_certificate(data))  # intermediates parse strictly...
                except ValueError as exc:
                    self._add_pinned_lenient(Path(path), data, label or Path(path).name, exc)   # ...unless pinned
                return
        for der in ders:
            try:
                c = load_certificate(der)
                self.anchors.append(TrustAnchor(c.subject.public_bytes(), c.public_key(), klass,
                                                label or c.subject.rfc4514_string(), c.subject.rfc4514_string(),
                                                c.not_valid_before_utc, c.not_valid_after_utc, subject_name=c.subject))
            except ValueError:
                self.anchors.append(_lenient_anchor(der, klass, label or Path(path).name))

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
            else:
                li.verified_by = next((a for a in self.anchors
                                       if a.subject_der == li.issuer_der and li.signed_by(a.public_key)), None)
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
        for p in sorted(Path(directory).glob("**/*")):
            if p.is_file() and p.suffix.lower() in (".pem", ".crt", ".cer", ".der"):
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
    key_matches_ek: bool = False
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _same_key(cert: x509.Certificate, ek: PublicArea) -> bool:
    pk = cert.public_key()
    try:
        ek_key = ek.public_key()
    except Exception:
        return False
    if isinstance(pk, rsa.RSAPublicKey) and isinstance(ek_key, rsa.RSAPublicKey):
        return pk.public_numbers() == ek_key.public_numbers()
    if isinstance(pk, ec.EllipticCurvePublicKey) and isinstance(ek_key, ec.EllipticCurvePublicKey):
        return pk.public_numbers() == ek_key.public_numbers()
    return False


# --- Lenient extension reading ------------------------------------------------------------------------------
# Real EK certificates are not always strict DER (e.g. Intel PTT EK certificates encode BasicConstraints cA=FALSE,
# a DEFAULT value DER forbids). pyca/cryptography then refuses to expose *any* extension. The signature over the
# TBS bytes is unaffected, so we read the few extensions we need directly from the signed TBS bytes.
_TCG_KEYS = {"2.23.133.2.1": "manufacturer", "2.23.133.2.2": "model", "2.23.133.2.3": "version"}


def _oid(raw: bytes) -> str:
    parts, val = [raw[0] // 40, raw[0] % 40], 0
    for b in raw[1:]:
        val = (val << 7) | (b & 0x7F)
        if not b & 0x80:
            parts.append(val)
            val = 0
    return ".".join(map(str, parts))


def _children(buf: bytes, start: int, end: int):
    pos = start
    while pos < end:
        tag, s, e, nxt = _der_element(buf, pos)
        yield tag, s, e
        pos = nxt


def _raw_extensions(cert: x509.Certificate) -> dict[str, bytes]:
    return _raw_extensions_from_tbs(cert.tbs_certificate_bytes)


def _raw_extensions_from_tbs(tbs: bytes) -> dict[str, bytes]:
    _, t0, t1, _ = _der_element(tbs, 0)
    out = {}
    for tag, s, _e in _children(tbs, t0, t1):
        if tag != 0xA3:  # [3] extensions
            continue
        _, s2, e2, _ = _der_element(tbs, s)
        for _, xs, xe in _children(tbs, s2, e2):
            items = list(_children(tbs, xs, xe))
            oid = _oid(tbs[items[0][1]:items[0][2]])
            value = items[2] if items[1][0] == 0x01 else items[1]
            out[oid] = tbs[value[1]:value[2]]
    return out


def _raw_tcg_attributes(cert: x509.Certificate) -> dict[str, str]:
    out, v = {}, _raw_extensions(cert).get("2.5.29.17")
    if not v:
        return out
    _, s, e, _ = _der_element(v, 0)
    for tag, gs, _ge in _children(v, s, e):
        if tag != 0xA4:  # directoryName
            continue
        _, ns, ne, _ = _der_element(v, gs)
        for _, rs, rend in _children(v, ns, ne):
            for _, a0, a1 in _children(v, rs, rend):
                items = list(_children(v, a0, a1))
                key = _TCG_KEYS.get(_oid(v[items[0][1]:items[0][2]]))
                if key:
                    out[key] = v[items[1][1]:items[1][2]].decode("utf-8", "replace")
    return out


def _raw_eku(cert: x509.Certificate) -> list[str] | None:
    v = _raw_extensions(cert).get("2.5.29.37")
    if v is None:
        return None
    _, s, e, _ = _der_element(v, 0)
    return [_oid(v[cs:ce]) for tag, cs, ce in _children(v, s, e) if tag == 0x06]


def _raw_is_ca(cert: x509.Certificate) -> bool | None:
    v = _raw_extensions(cert).get("2.5.29.19")
    return None if v is None else _is_ca_value(v)


def _is_ca_value(v: bytes) -> bool:
    """cA of a BasicConstraints extension value: SEQUENCE { cA BOOLEAN DEFAULT FALSE, pathLenConstraint OPTIONAL }."""
    _, s, e, _ = _der_element(v, 0)
    for tag, cs, _ce in _children(v, s, e):
        if tag == 0x01:
            return v[cs] != 0
    return False  # cA DEFAULT FALSE


def _tcg_attributes(cert: x509.Certificate, warnings: list[str] | None = None) -> dict[str, str]:
    out = {}
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return out
    except ValueError:
        if warnings is not None:
            warnings.append("EK certificate is not strict DER (encoded DEFAULT); extensions read leniently from the signed TBS")
        return _raw_tcg_attributes(cert)
    for dn in san.get_values_for_type(x509.DirectoryName):
        for attr in dn:
            key = {OID_TPM_MANUFACTURER: "manufacturer", OID_TPM_MODEL: "model", OID_TPM_VERSION: "version"}.get(attr.oid)
            if key:
                out[key] = str(attr.value)
    return out


def _issued_by(child: x509.Certificate, parent: x509.Certificate) -> bool:
    try:
        child.verify_directly_issued_by(parent)
        return True
    except Exception:
        return False


def validate_ek_certificate(cert_der: bytes, ek: PublicArea, store: TrustStore,
                            extra_intermediates: list[bytes] | None = None,
                            now: dt.datetime | None = None) -> EKCertResult:
    res = EKCertResult()
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        leaf = load_certificate(cert_der)
    except Exception as exc:
        res.problems.append(f"EK certificate is not valid DER X.509: {exc}")
        return res
    attrs = _tcg_attributes(leaf, res.warnings)
    res.manufacturer_id = attrs.get("manufacturer", "").removeprefix("id:").upper()
    res.manufacturer = TPM_MANUFACTURERS.get(res.manufacturer_id, "unknown")
    res.model, res.version = attrs.get("model", ""), attrs.get("version", "")
    res.key_matches_ek = _same_key(leaf, ek)
    if not res.key_matches_ek:
        res.problems.append("EK certificate public key does not match the TPM's endorsement key")
    try:
        eku_oids = [o.dotted_string for o in leaf.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value]
    except x509.ExtensionNotFound:
        eku_oids = None
    except ValueError:
        eku_oids = _raw_eku(leaf)
    if eku_oids is None:
        res.warnings.append("EK certificate has no EKU (common on older TPMs)")
    elif OID_TCG_KP_EK_CERTIFICATE.dotted_string not in eku_oids:
        res.warnings.append("EK certificate lacks the tcg-kp-EKCertificate EKU")
    if not (leaf.not_valid_before_utc <= now <= leaf.not_valid_after_utc):
        res.warnings.append("EK certificate outside its validity period (TPMs often outlive EK certificate dates)")

    pool = list(store.intermediates)
    lenient = store.usable_lenient()
    pinned_lenient = {li.sha256: li for li in lenient}
    for i, d in enumerate(extra_intermediates or [], 1):
        try:
            pool.append(load_certificate(d))
        except Exception:  # noqa: BLE001 - TPM-supplied path material is untrusted: never lenient, never fatal (FF3-2)
            twin = pinned_lenient.get(hashlib.sha256(d).hexdigest()) if isinstance(d, (bytes, bytearray)) else None
            res.warnings.append(f"TPM-supplied chain certificate #{i} is byte-identical to the hash-pinned non-strict "
                                f"intermediate {twin.label}; the pinned copy is used" if twin else
                                f"TPM-supplied chain certificate #{i} is not strict DER X.509 and was ignored (certificates "
                                "from the TPM are never accepted leniently)")
    chain, current = [leaf], leaf
    for _ in range(6):
        anchor = next((a for a in store.anchors if a.issues(current)), None)
        if anchor:
            res.trust, res.anchor = anchor.klass, anchor.label
            res.chain = [c.subject.rfc4514_string() for c in chain] + [anchor.display]
            if anchor.not_before and anchor.not_after and not (anchor.not_before <= now <= anchor.not_after):
                res.problems.append(f"trust anchor {anchor.label} is not currently valid")
            break
        parent = next((c for c in pool if c.subject == current.issuer and _issued_by(current, c)), None)
        if parent is None:
            # FF3-2: a hash-pinned non-strict intermediate whose own signature over its original TBS bytes was verified
            # with a configured anchor (TrustStore.verify_lenient); `current` must verify under its key. The walk ends
            # at that anchor, which is checked again here.
            li = next((x for x in lenient if x.issues(current)), None)
            if li is not None and li.signed_by(li.verified_by.public_key):
                anchor = li.verified_by
                res.trust, res.anchor = anchor.klass, anchor.label
                res.chain = [c.subject.rfc4514_string() for c in chain] + [li.display, anchor.display]
                res.warnings.append(f"the chain runs through {li.subject} ({li.label}), a non-strict-DER intermediate CA "
                                    f"of the hash-pinned trust set; its signature was verified over its original TBS "
                                    f"bytes with {anchor.label}")
                if not li.not_before <= now <= li.not_after:
                    res.problems.append(f"intermediate {li.label} is not currently valid")
                if anchor.not_before and anchor.not_after and not (anchor.not_before <= now <= anchor.not_after):
                    res.problems.append(f"trust anchor {anchor.label} is not currently valid")
                break
            res.problems.append(f"no trusted issuer found for {current.issuer.rfc4514_string()}")
            break
        try:
            is_ca = parent.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
        except x509.ExtensionNotFound:
            is_ca = None
        except ValueError:
            is_ca = _raw_is_ca(parent)
        if is_ca is None:
            res.problems.append(f"{parent.subject.rfc4514_string()} lacks BasicConstraints")
            break
        if not is_ca:
            res.problems.append(f"{parent.subject.rfc4514_string()} is not a CA")
            break
        chain.append(parent)
        current = parent
    else:
        res.problems.append("certificate chain too long")
    if res.trust == "virtual" or res.model.lower() == "swtpm" or res.manufacturer_id == "00001014":
        res.trust = "virtual" if res.trust != "untrusted" else "untrusted"
        res.warnings.append("software/virtual TPM: proves the attestation path only, not physical platform trust")
    if res.problems:
        # A chain to an anchor proves nothing if e.g. the certificate's key is not this TPM's EK (review verifier-3).
        res.trust = "untrusted"
    res.ok = not res.problems and res.trust in ("physical", "virtual")
    return res
