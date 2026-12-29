#!/usr/bin/env python3
"""Maintain data/tpm-roots: physical TPM manufacturer roots + intermediates for EK certificate validation.

  tpm_roots.py import-trustedtpm TrustedTpm.cab --sha256 PIN [--signature-note TEXT] [--include-microsoft-intermediates]
  tpm_roots.py add-anchor FILE --vendor V --url URL --fetched YYYY-MM-DD [--note TEXT] [--name FILE_NAME]
  tpm_roots.py add-intermediate FILE --vendor V --url URL --fetched YYYY-MM-DD [--sha256 FINGERPRINT] [--note TEXT]
                                [--name FILE_NAME]
  tpm_roots.py add-crl FILE --url URL --fetched YYYY-MM-DD
  tpm_roots.py list

Source: Microsoft's TrustedTpm package (https://go.microsoft.com/fwlink/?linkid=2097925), the curated TPM
manufacturer CA set Windows uses for TPM key attestation. The CAB must match the pinned SHA-256 (record the
Authenticode check you performed with --signature-note). Requires `cabextract`. Files that do not parse even
leniently are skipped and listed in the index (never trusted silently).

Anchors from outside the package (D-044). The package ships some intermediates without their roots (KI-68: the AMD
fTPM ones). `add-anchor` stores such a root only if it is one strict X.509 certificate, self-signed with a valid
self-signature, a CA (BasicConstraints cA=TRUE, keyCertSign if it has keyUsage), new (not stored by hash or key), and
its key verifies, under an exact issuer-name match, at least one stored intermediate that came from the signed package
(an index entry without its own `source`). A self-signed CA that merely copies a name verifies nothing and is refused.
The index entry carries its own `source` (URL, fetch date, check, intermediates verified). `import-trustedtpm` deletes
`physical/` and `intermediates/`, so it saves such anchors first and re-adds them through the same checks against the
new intermediates; those that no longer pass are dropped and printed. The functions take the data directory as an
argument so that tests can use a copy.

Intermediates from outside the package (E-232). The package lacks newer issuing CAs of some makers (Infineon's OPTIGA
TPM 2.0 CAs 059 to 087, ST's STSAFE CAs 20 and 21), and a TPM rarely stores its issuing CA in its own NV indices, so an
EK certificate from such a TPM finds no path (a false `not_met`). `add-intermediate` stores such a CA only if it is one
strict X.509 certificate, not self-issued, has no DICE evidence, has none of the problems the verifier's own issuer
rules find for a CA directly above an EK certificate on its fetch date (BasicConstraints cA=TRUE, keyCertSign, an EKU
that allows EK certificates, no unknown critical extension, valid), is new (not stored by hash or key), matches the
--sha256 fingerprint when one is given, and is issued (exact issuer name and signature) by a stored PHYSICAL anchor
whose bytes match the index. It adds no trust: the anchor already admits any CA it signed when a TPM sends that CA; the
stored copy only lets the path be found. Its index entry has its own `source` (URL, fetch date, check, issuing anchor),
and `import-trustedtpm` keeps it and re-checks it after the anchors, like an anchor from outside the package.

Revocations (E-237, D-119). `add-crl` reads one CRL that a stored CA's key signed and writes its entries into
revoked.json (serial number, issuer key, and the issuer name when a stored CA of that name holds the key), in place of
earlier entries from the same address and key. The verifier reads that file with the trust set and refuses a path
through a certificate it names. See data/tpm-roots/README.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, rsa  # noqa: E402

from tgos.tpm import ekcert  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data" / "tpm-roots"
EXTS = (".cer", ".crt", ".der", ".pem")


def _describe(path: Path) -> dict:
    st = ekcert.TrustStore()
    try:
        st.add_file(path, "physical", label=path.name)
        a = st.anchors[0]
        return {"subject": a.display, "lenient": a.lenient,
                "not_after": a.not_after.date().isoformat() if a.not_after else None}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:200]}


class Refused(Exception):
    """An anchor that add_anchor() will not store; the message says why."""


def _index(data: Path) -> dict:
    return json.loads((data / "index.json").read_text())


def _write_index(data: Path, index: dict) -> None:
    (data / "index.json").write_text(json.dumps(index, indent=1) + "\n")


def _fetch_date(fetched: str) -> dt.datetime:
    """The fetch date as UTC midnight, or Refused: YYYY-MM-DD, a real calendar date, not after today (review RI-1, RI-2)."""
    if not isinstance(fetched, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fetched):
        raise Refused("--fetched must be YYYY-MM-DD")
    try:
        when = dt.datetime.strptime(fetched, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
    except ValueError as exc:
        raise Refused(f"--fetched is not a date: {exc}") from exc
    if when.date() > dt.datetime.now(dt.timezone.utc).date():
        raise Refused(f"--fetched {fetched} is after today")
    return when


def _check_url(url) -> None:
    if not isinstance(url, str) or not re.fullmatch(r"https?://\S+", url):
        raise Refused(f"--url must be an http(s) address, not {url!r}")


def _strict_one(raw: bytes):
    """The one strict X.509 certificate in `raw` (DER or PEM), or Refused."""
    try:
        if b"-----BEGIN" in raw:
            certs = ekcert.load_pem_certificates(raw)
            if len(certs) != 1:
                raise Refused(f"expected exactly one certificate, found {len(certs)}")
            cert = certs[0]
        else:
            cert = ekcert.load_certificate(raw)
        cert.subject.rfc4514_string(), cert.issuer.rfc4514_string()      # noqa: B018 - parse now
        cert.not_valid_before_utc, cert.not_valid_after_utc               # noqa: B018
        return cert
    except Refused:
        raise
    except Exception as exc:  # noqa: BLE001
        raise Refused(f"does not parse strictly as one X.509 certificate: {str(exc)[:120]}") from exc


def _spki(cert) -> bytes:
    return cert.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def _check_anchor(data: Path, raw: bytes, index: dict):
    """Return (certificate, files of the package intermediates it verifies), or raise Refused."""
    cert = _strict_one(raw)
    if cert.subject != cert.issuer:
        raise Refused("not self-signed: subject and issuer differ")
    if not ekcert._signed_by(cert, cert.public_key()):     # noqa: SLF001 - the verifier's own signature check
        raise Refused("its self-signature does not verify")
    try:
        bc = cert.extensions.get_extension_for_class(x509.BasicConstraints).value
    except x509.ExtensionNotFound:
        bc = None
    if bc is None or not bc.ca:
        raise Refused("BasicConstraints cA=TRUE is missing")
    try:
        ku = cert.extensions.get_extension_for_class(x509.KeyUsage).value
        if not ku.key_cert_sign:
            raise Refused("its keyUsage lacks keyCertSign")
    except x509.ExtensionNotFound:
        pass
    digest = hashlib.sha256(raw).hexdigest()
    verified, key = [], _spki(cert)
    for e in index["files"]:
        path = data / e["file"]
        if e["kind"] == "physical":
            if e["sha256"] == digest:
                raise Refused(f"already stored as {e['file']} (same SHA-256)")
            try:
                other = _strict_one(path.read_bytes())
            except (Refused, OSError):
                continue                  # a non-strict anchor cannot be compared by key here; same hash is checked above
            if _spki(other) == key:
                raise Refused(f"already stored as {e['file']} (same public key)")
        elif e["kind"] == "intermediates" and "source" not in e:
            try:
                inter = _strict_one(path.read_bytes())
            except (Refused, OSError):
                continue
            if inter.subject == inter.issuer or _spki(inter) == key:
                continue                  # a self-issued CA, or the candidate itself, "verifies" itself: no tie (RK-2)
            if hashlib.sha256(path.read_bytes()).hexdigest() == e["sha256"] and inter.issuer == cert.subject \
                    and ekcert._signed_by(inter, cert.public_key()):    # noqa: SLF001
                verified.append(e["file"])
    if not verified:
        raise Refused("its key verifies no stored intermediate of the signed package (exact issuer name and "
                      "signature): nothing ties it to the package")
    return cert, sorted(verified)


def add_anchor(data: Path, raw: bytes, vendor: str, url: str, fetched: str, note: str = "", name: str = "",
               source_name: str = "") -> dict:
    """Check `raw` (see the module docstring) and store it under physical/<vendor>/ with an index entry that has its own
    `source`. Returns the entry. Raises Refused; nothing is written then."""
    if not re.fullmatch(r"[a-z0-9_-]+", vendor):
        raise Refused(f"bad vendor name {vendor!r}")
    _fetch_date(fetched)
    _check_url(url)
    index = _index(data)
    cert, verified = _check_anchor(data, raw, index)
    name = re.sub(r"[^A-Za-z0-9._()-]+", "_", name or "anchor")
    if Path(name).suffix.lower() not in EXTS:
        name += ".crt"
    out = data / "physical" / vendor / name
    if out.exists():
        raise Refused(f"{out.relative_to(data).as_posix()} exists")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)
    entry = {"file": out.relative_to(data).as_posix(), "vendor": vendor, "kind": "physical",
             "sha256": hashlib.sha256(raw).hexdigest(), **_describe(out),
             "source": {"name": source_name or "Fetched outside the TrustedTpm package (D-044)", "url": url,
                        "fetched": fetched,
                        "check": ("self-signed, cA=TRUE; its key verifies the signed-package intermediates in "
                                  f"`verifies` ({len(verified)}) under an exact issuer-name match"),
                        "verifies": verified}}
    if note:
        entry["source"]["note"] = note
    index["files"].append(entry)
    _write_index(data, index)
    return entry


def _check_intermediate(data: Path, raw: bytes, index: dict, fetched: str, sha256: str = ""):
    """Return (certificate, file of the stored anchor that issues it), or raise Refused."""
    cert = _strict_one(raw)
    der = cert.public_bytes(serialization.Encoding.DER)
    if sha256:
        want = sha256.replace(":", "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", want):
            raise Refused("--sha256 must be 64 hex digits (colons allowed)")
        if hashlib.sha256(der).hexdigest() != want:
            raise Refused(f"its SHA-256 {hashlib.sha256(der).hexdigest()} is not the listed fingerprint {want}")
    if cert.subject == cert.issuer:
        raise Refused("self-issued (subject equals issuer): a root is added with add-anchor, not as an intermediate")
    if ekcert._strict_dice(cert):                                                   # noqa: SLF001
        raise Refused("it carries DICE evidence: such a CA issues EK certificates only under Intel's own anchors "
                      "(D-105), and this tool does not add one")
    when = _fetch_date(fetched)
    problems, _warnings = ekcert._strict_issuer_problems(cert, 0, when, child_not_before=when)   # noqa: SLF001
    if problems:
        raise Refused("the verifier's issuer rules refuse it: " + "; ".join(problems)[:300])
    digest, key = hashlib.sha256(raw).hexdigest(), _spki(cert)
    for e in index["files"]:
        if e["sha256"] == digest or e["sha256"] == hashlib.sha256(der).hexdigest():
            raise Refused(f"already stored as {e['file']} (same SHA-256)")
        try:
            other = _strict_one((data / e["file"]).read_bytes())
        except (Refused, OSError):
            continue
        if _spki(other) != key:
            continue
        if e["kind"] == "physical":
            raise Refused(f"its key is the stored anchor {e['file']}: that anchor already ends every path through it")
        if (other.subject, other.issuer, other.not_valid_before_utc, other.not_valid_after_utc) == \
                (cert.subject, cert.issuer, cert.not_valid_before_utc, cert.not_valid_after_utc):
            raise Refused(f"already stored as {e['file']} (same public key, subject, issuer and dates)")
        # same key, other name or dates: a renewed copy, which the verifier tries as one more candidate (review RI-3)
    for e in index["files"]:
        if e["kind"] != "physical":
            continue
        path = data / e["file"]
        try:
            if hashlib.sha256(path.read_bytes()).hexdigest() != e["sha256"]:
                continue
            store = ekcert.TrustStore()
            store.add_file(path, "physical", label=e["file"])
        except Exception:  # noqa: BLE001 - an anchor the verifier cannot load issues nothing here either
            continue
        for a in store.anchors:
            if not a.issues(cert):
                continue
            if (a.not_before and when < a.not_before) or (a.not_after and when > a.not_after):
                raise Refused(f"the stored anchor {e['file']} that issues it is not valid on the fetch date: the "
                              "verifier refuses every path through it")
            return cert, e["file"]
    raise Refused("no stored physical anchor issues it (exact issuer name and signature): it would add nothing the "
                  "verifier can use")


def add_intermediate(data: Path, raw: bytes, vendor: str, url: str, fetched: str, sha256: str = "", note: str = "",
                     name: str = "", source_name: str = "") -> dict:
    """Check `raw` (see the module docstring) and store it under intermediates/<vendor>/ with an index entry that has its
    own `source`. Returns the entry. Raises Refused; nothing is written then."""
    if not re.fullmatch(r"[a-z0-9_-]+", vendor):
        raise Refused(f"bad vendor name {vendor!r}")
    _fetch_date(fetched)
    _check_url(url)
    index = _index(data)
    _cert, anchor = _check_intermediate(data, raw, index, fetched, sha256)
    name = re.sub(r"[^A-Za-z0-9._()-]+", "_", name or "intermediate")
    if Path(name).suffix.lower() not in EXTS:
        name += ".crt"
    out = data / "intermediates" / vendor / name
    if out.exists():
        raise Refused(f"{out.relative_to(data).as_posix()} exists")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)
    entry = {"file": out.relative_to(data).as_posix(), "vendor": vendor, "kind": "intermediates",
             "sha256": hashlib.sha256(raw).hexdigest(), **_describe(out),
             "source": {"name": source_name or "Fetched outside the TrustedTpm package (E-232)", "url": url,
                        "fetched": fetched,
                        "check": ("strict X.509, not self-issued, no DICE evidence, no problem under the verifier's "
                                  "issuer rules on the fetch date; issued by the stored anchor in `issued_by` "
                                  "(exact issuer name and signature)"),
                        "issued_by": anchor}}
    if sha256:
        entry["source"]["listed_sha256"] = sha256.replace(":", "").lower()
    if note:
        entry["source"]["note"] = note
    index["files"].append(entry)
    _write_index(data, index)
    return entry


def save_anchors(data: Path, kinds: tuple[str, ...] = ("physical",)) -> tuple[list[tuple[dict, bytes]], list[str]]:
    """The index entries of `kinds` that have their own `source`, with their bytes. One whose file is missing or no
    longer matches its pinned SHA-256 is not kept: it is returned in the second list (messages)."""
    kept, dropped = [], []
    for e in _index(data)["files"]:
        if "source" not in e or e["kind"] not in kinds:
            continue
        try:
            raw = (data / e["file"]).read_bytes()
        except OSError:
            dropped.append(f"{e['file']}: file missing")
            continue
        if hashlib.sha256(raw).hexdigest() != e["sha256"]:
            dropped.append(f"{e['file']}: bytes no longer match the pinned SHA-256")
            continue
        kept.append((e, raw))
    return kept, dropped


def save_supplementary(data: Path) -> tuple[list[tuple[dict, bytes]], list[str]]:
    """save_anchors() for the anchors and the intermediates from outside the package."""
    return save_anchors(data, ("physical", "intermediates"))


def restore_anchors(data: Path, saved: list[tuple[dict, bytes]]) -> tuple[list[str], list[str]]:
    """Add each saved entry again through its own checks: anchors first through add_anchor() against the (new)
    package intermediates, then intermediates through add_intermediate() against the (new) anchors. Returns (kept files,
    messages for the dropped ones)."""
    kept, dropped = [], []
    for e, raw in sorted(saved, key=lambda s: s[0]["kind"] != "physical"):
        src = e["source"]
        try:
            if e["kind"] == "physical":
                add_anchor(data, raw, e["vendor"], src["url"], src["fetched"], src.get("note", ""),
                           Path(e["file"]).name, src.get("name", ""))
            else:
                add_intermediate(data, raw, e["vendor"], src["url"], src["fetched"], src.get("listed_sha256", ""),
                                 src.get("note", ""), Path(e["file"]).name, src.get("name", ""))
            kept.append(e["file"])
        except (Refused, KeyError, TypeError, ValueError, AttributeError) as exc:   # a malformed entry is dropped, not a crash
            dropped.append(f"{e['file']}: {exc if isinstance(exc, Refused) else f'unusable entry: {type(exc).__name__}: {exc}'}")
    return kept, dropped


# --- Revocation list (E-237, D-119) ----------------------------------------------------------------------------------
REVOKED = ekcert.REVOCATIONS_NAME
# CRL extensions that do not change which certificates a CRL speaks for; any other critical one refuses the CRL
_CRL_EXTENSIONS = {"2.5.29.35", "2.5.29.20", "2.5.29.28", "1.3.6.1.5.5.7.1.1"}   # AKI, cRLNumber, IDP, AIA
_ENTRY_EXTENSIONS = {"2.5.29.21", "2.5.29.24"}                                   # reasonCode, invalidityDate


# Extensions whose value is a SEQUENCE SIZE (1..MAX) (RFC 5280 4.2.1.7, 4.2.2.1, 5.2.2, 5.2.6).
_NON_EMPTY_LISTS = {"2.5.29.18": "issuer alternative name", "2.5.29.46": "freshest CRL",
                    "1.3.6.1.5.5.7.1.1": "authority information access"}


def _empty_required_list(der: bytes) -> str | None:
    """Name of a CRL extension whose value is an empty SEQUENCE although RFC 5280 asks for at least one element.
    Nations Technologies' and NSING's 24 CRLs of 2026-12-16 carry an issuer alternative name `30 00`: cryptography 51
    refuses to read their extensions and cryptography 50 reads them. Anything this walk cannot read is left to the
    strict parser."""
    der_element, children, oid = ekcert._der_element, ekcert._children, ekcert._oid     # noqa: SLF001
    try:
        tag, s, e, _ = der_element(der, 0)
        tbs = next(children(der, s, e)) if tag == 0x30 else None
        if tbs is None or tbs[0] != 0x30:
            return None
        for ftag, fs, fe in children(der, tbs[1], tbs[2]):
            if ftag != 0xA0:
                continue
            seq = next(children(der, fs, fe))
            for _, xs, xe in children(der, seq[1], seq[2]):
                parts = list(children(der, xs, xe))
                if parts and parts[0][0] == 0x06 and parts[-1][0] == 0x04:
                    name = _NON_EMPTY_LISTS.get(oid(der[parts[0][1]:parts[0][2]]))
                    if name and der[parts[-1][1]:parts[-1][2]] == b"\x30\x00":
                        return name
    except (ValueError, StopIteration):
        return None
    return None


# Intel's OnDie CA root CRL (OnDie_CA.crl) encodes ecdsa-with-SHA384 with NULL parameters, which RFC 5758 forbids: the
# defect for which the OnDie root itself is a lenient anchor. Strict parsers refuse it, so the CRL of the root above
# Intel's PTT chains was not read (KI-145 (1)). A CRL is read in spite of it only when that is its one defect: both of
# its AlgorithmIdentifiers name the same ECDSA algorithm, at least one carries NULL parameters, the copy without them
# parses strictly, and the signature verifies over the CRL's ORIGINAL to-be-signed bytes (E-239).
_ECDSA_SIGS = {"1.2.840.10045.4.3.2": hashes.SHA256, "1.2.840.10045.4.3.3": hashes.SHA384,
               "1.2.840.10045.4.3.4": hashes.SHA512}
NULL_PARAMETERS_NOTE = ("its ECDSA algorithm carries NULL parameters, which RFC 5758 forbids; read without them, its "
                        "signature checked over its original bytes")


def _der_tlv(tag: int, content: bytes) -> bytes:
    n = len(content)
    if n < 0x80:
        return bytes([tag, n]) + content
    size = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(size)]) + size + content


def _minimal(der: bytes, start: int) -> bool:
    """Whether the element at `start` has the one DER header its content allows (review RV39-1: the copy re-encodes the
    headers around the fields, so a longer header in the original would otherwise be a second defect undone quietly)."""
    tag, s, e, nxt = ekcert._der_element(der, start)     # noqa: SLF001
    return der[start:nxt] == _der_tlv(tag, der[s:e])


def _ecdsa_algorithm(der: bytes, start: int, end: int) -> tuple[str, bool, bytes] | None:
    """(OID, whether it carries NULL parameters, the OID's own DER) of the ECDSA AlgorithmIdentifier der[start:end];
    None for anything else."""
    tag, s, e, nxt = ekcert._der_element(der, start)     # noqa: SLF001 - the verifier's DER reader
    if tag != 0x30 or nxt != end:
        return None
    parts = list(ekcert._children(der, s, e))            # noqa: SLF001
    if not parts or parts[0][0] != 0x06:
        return None
    oid = ekcert._oid(der[parts[0][1]:parts[0][2]])      # noqa: SLF001
    if oid not in _ECDSA_SIGS:
        return None
    if len(parts) == 1:
        return oid, False, der[s:parts[0][2]]
    if len(parts) == 2 and parts[1][0] == 0x05 and parts[1][1] == parts[1][2]:
        return oid, True, der[s:parts[0][2]]
    return None


def _without_ecdsa_null(der: bytes):
    """(the CRL's DER without the NULL parameters, its original TBS bytes, its signature, the hash) when NULL parameters
    of an ECDSA algorithm can be its one encoding defect; None otherwise."""
    try:
        tag, c0, c1, cend = ekcert._der_element(der, 0)                # noqa: SLF001
        if tag != 0x30 or cend != len(der):
            return None
        ttag, t0, t1, tbs_end = ekcert._der_element(der, c0)           # noqa: SLF001
        _atag, _a0, _a1, alg_end = ekcert._der_element(der, tbs_end)   # noqa: SLF001
        btag, b0, b1, bend = ekcert._der_element(der, alg_end)         # noqa: SLF001
        if ttag != 0x30 or btag != 0x03 or bend != c1 or b1 - b0 < 2 or der[b0] != 0:
            return None
        if not all(_minimal(der, at) for at in (0, c0, tbs_end, alg_end)):
            return None
        fields, pos = [], t0
        while pos < t1:
            nxt = ekcert._der_element(der, pos)[3]                       # noqa: SLF001
            if nxt > t1:
                return None
            fields.append((pos, nxt))
            pos = nxt
        i = 1 if fields and der[fields[0][0]] == 0x02 else 0             # an optional version first
        if i >= len(fields) or not _minimal(der, fields[i][0]):
            return None
        inner, outer = _ecdsa_algorithm(der, *fields[i]), _ecdsa_algorithm(der, tbs_end, alg_end)
    except ValueError:
        return None
    if inner is None or outer is None or inner[0] != outer[0] or not (inner[1] or outer[1]):
        return None
    alg = _der_tlv(0x30, inner[2])
    tbs = _der_tlv(0x30, b"".join(alg if k == i else der[a:b] for k, (a, b) in enumerate(fields)))
    return _der_tlv(0x30, tbs + alg + der[alg_end:bend]), der[c0:tbs_end], der[b0 + 1:b1], _ECDSA_SIGS[inner[0]]


def _parse_crl(der: bytes):
    crl = x509.load_der_x509_crl(der)
    list(crl), crl.extensions, crl.issuer.rfc4514_string()      # noqa: B018 - parse everything now
    return crl


def _load_crl(raw: bytes):
    """(CRL, its DER, a test whether a key signed it, a note or None) from DER or PEM. Some makers serve PEM under
    another label (ST: `BEGIN root.crl`), so any one armored block is read; the strict DER parser decides the rest, but
    for NULL parameters of an ECDSA algorithm (Intel's OnDie root CRL; see above)."""
    import base64

    der = raw
    if raw.lstrip().startswith(b"-----BEGIN"):
        lines = raw.decode("ascii", "replace").splitlines()
        begin = [i for i, line in enumerate(lines) if line.strip().startswith("-----BEGIN")]
        end = [i for i, line in enumerate(lines) if line.strip().startswith("-----END")]
        if len(begin) != 1 or len(end) != 1 or end[0] < begin[0]:
            raise Refused("expected exactly one PEM block")
        try:
            der = base64.b64decode("".join(line.strip() for line in lines[begin[0] + 1:end[0]]), validate=True)
        except ValueError as exc:
            raise Refused(f"its PEM body is not base64: {exc}") from exc
    empty = _empty_required_list(der)
    if empty:
        raise Refused(f"its {empty} extension is an empty list, which RFC 5280 does not allow; cryptography 51 refuses "
                      "such a CRL and 50 reads it, so the tool refuses it with every release and the stored list does "
                      "not depend on the release")
    try:
        crl = _parse_crl(der)
    except Exception as exc:  # noqa: BLE001
        lenient = _without_ecdsa_null(der)
        if lenient is None:
            raise Refused(f"does not parse strictly as one X.509 CRL: {str(exc)[:120]}") from exc
        copy, tbs, signature, hash_cls = lenient
        try:
            crl = _parse_crl(copy)
        except Exception as exc2:  # noqa: BLE001
            raise Refused("does not parse strictly as one X.509 CRL, also without the NULL parameters of its ECDSA "
                          f"algorithm: {str(exc2)[:120]}") from exc2

        def signed_by(key) -> bool:
            if not isinstance(key, ec.EllipticCurvePublicKey):
                return False
            try:
                key.verify(signature, tbs, ec.ECDSA(hash_cls()))
            except Exception:  # noqa: BLE001 - any failure means "not signed by this key"
                return False
            return True
        return crl, der, signed_by, NULL_PARAMETERS_NOTE
    return crl, der, crl.is_signature_valid, None


def _stored_keys(data: Path, index: dict) -> list[tuple[str, bytes, object]]:
    """(file, subject DER, public key) of every stored certificate whose bytes match the index: the anchors as the
    verifier loads them (also non-strict ones), the strict intermediates and the pinned non-strict ones."""
    out = []
    for e in index["files"]:
        path = data / e["file"]
        try:
            if hashlib.sha256(path.read_bytes()).hexdigest() != e["sha256"]:
                continue
            st = ekcert.TrustStore()
            if e["kind"] == "physical":
                st.add_file(path, "physical", label=e["file"])
                out += [(e["file"], a.subject_der, a.public_key) for a in st.anchors]
            else:
                st.add_file(path, "physical", label=e["file"], as_intermediate=True)
                out += [(e["file"], c.subject.public_bytes(), c.public_key()) for c in st.intermediates]
                out += [(e["file"], li.subject_der, li.public_key) for li in st.lenient_intermediates]
        except Exception:  # noqa: BLE001 - a file the verifier cannot load signs no CRL here either
            continue
    return out


def _revoked_doc(data: Path) -> dict:
    path = data / REVOKED
    if not path.exists():
        return {"format": ekcert.REVOCATIONS_FORMAT,
                "about": "Certificates that their issuers revoked, from the issuers' CRLs, each checked with a stored "
                         "CA's key by tools/tpm_roots.py add-crl (E-237, D-119). The verifier refuses an EK path "
                         "through any of them. A snapshot: the verifier fetches nothing.",
                "issuers": {}, "names": {}, "crls": [], "revoked": []}
    doc = json.loads(path.read_text())
    if doc.get("format") != ekcert.REVOCATIONS_FORMAT:
        raise Refused(f"{REVOKED} is not of format {ekcert.REVOCATIONS_FORMAT}")
    return doc


def _iso(t) -> str | None:
    return None if t is None else t.strftime("%Y-%m-%dT%H:%M:%SZ")


def add_crl(data: Path, raw: bytes, url: str, fetched: str) -> dict:
    """Check a CRL and put its entries into revoked.json in place of earlier ones from the same issuer key and URL.
    Returns the CRL's record. Raises Refused; nothing is written then."""
    import base64

    when = _fetch_date(fetched)
    _check_url(url)
    crl, der, signed_by, note = _load_crl(raw)
    for ext in crl.extensions:
        oid = ext.oid.dotted_string
        if oid == "2.5.29.27":
            raise Refused("a delta CRL: only complete CRLs are read")
        if oid == "2.5.29.28":
            idp = ext.value
            if idp.indirect_crl or idp.only_some_reasons or idp.only_contains_attribute_certs:
                raise Refused("its issuingDistributionPoint makes it indirect, partial by reason or for attribute "
                              "certificates: not read")
        elif ext.critical and oid not in _CRL_EXTENSIONS:
            raise Refused(f"it carries an unknown critical extension {oid}")
    for r in crl:
        for ext in r.extensions:
            if ext.oid.dotted_string == "2.5.29.29":
                raise Refused("an entry names another certificate issuer (an indirect CRL): not read")
            if ext.critical and ext.oid.dotted_string not in _ENTRY_EXTENSIONS:
                raise Refused(f"an entry carries an unknown critical extension {ext.oid.dotted_string}")
    if crl.last_update_utc > when + dt.timedelta(days=1):
        raise Refused(f"it was issued on {crl.last_update_utc.date()}, after the fetch date {fetched}")
    index = _index(data)
    issuer_der, issuer_text = crl.issuer.public_bytes(), crl.issuer.rfc4514_string()
    stored = _stored_keys(data, index)
    signers, key = [], None
    # the CAs named as its issuer first; if none of them verifies it, every stored key (a name may be encoded otherwise
    # in the CRL than in the CA certificate; the signature is what ties the CRL to the key)
    for same_name in (True, False):
        for f, subject_der, public_key in stored:
            if (subject_der == issuer_der) != same_name:
                continue
            try:
                ok = signed_by(public_key)
            except Exception:  # noqa: BLE001
                ok = False
            if ok:
                signers.append(f)
                key = public_key
        if key is not None:
            name_bound = same_name
            break
    if key is None:
        raise Refused(f"no stored CA verifies its signature (issuer {issuer_text})")
    if not isinstance(key, (rsa.RSAPublicKey, ec.EllipticCurvePublicKey)):     # review RV37-3: the verifier checks
        raise Refused(f"its issuer key is a {type(key).__name__}: the verifier reads only RSA and EC issuer keys")
    spki = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    key_sha = hashlib.sha256(spki).hexdigest()
    digest = hashlib.sha256(der).hexdigest()
    doc = _revoked_doc(data)
    number = None
    try:
        number = crl.extensions.get_extension_for_class(x509.CRLNumber).value.crl_number
    except x509.ExtensionNotFound:
        pass
    for c in doc["crls"]:
        if c["sha256"] == digest:
            raise Refused(f"already stored (same SHA-256) from {c['url']}")
        if c["url"] == url and c["issuer_key_sha256"] == key_sha and c["this_update"] > _iso(crl.last_update_utc):
            raise Refused(f"older than the stored CRL from this address ({c['this_update']})")
    # The entries are bound to the CRL's issuer name when a stored CA of that exact name holds the key: then a CA that
    # shares the key under another name (AMD does this) is not hit by its serial numbers (review RV37-1). Otherwise
    # (the CRL names its issuer otherwise than the CA certificate does) the key alone decides, which fails closed.
    name_sha = hashlib.sha256(issuer_der).hexdigest() if name_bound else None
    record = {"url": url, "fetched": fetched, "sha256": digest, "issuer": issuer_text, "issuer_key_sha256": key_sha,
              "issuer_name_bound": name_bound,
              "verified_with": sorted(set(signers)), "this_update": _iso(crl.last_update_utc),
              "next_update": _iso(crl.next_update_utc), "crl_number": None if number is None else str(number),
              "entries": sum(1 for _ in crl)}
    if note:
        record["encoding"] = note
    doc["crls"] = sorted([c for c in doc["crls"] if not (c["url"] == url and c["issuer_key_sha256"] == key_sha)]
                         + [record], key=lambda c: (c["issuer"], c["url"]))
    kept = [e for e in doc["revoked"] if not (e["crl"] == url and e["issuer_key_sha256"] == key_sha)]
    for r in crl:
        reason = None
        try:
            reason = r.extensions.get_extension_for_class(x509.CRLReason).value.reason.name
        except x509.ExtensionNotFound:
            pass
        kept.append({"issuer_key_sha256": key_sha, "issuer_name_sha256": name_sha, "serial": hex(r.serial_number),
                     "date": _iso(r.revocation_date_utc), "reason": reason or "unspecified", "crl": url})
    doc["revoked"] = sorted(kept, key=lambda e: (e["issuer_key_sha256"], int(e["serial"], 16), e["crl"]))
    used = {e["issuer_key_sha256"] for e in doc["revoked"]}
    doc["issuers"] = {h: v for h, v in doc["issuers"].items() if h in used}
    if key_sha in used:
        doc["issuers"][key_sha] = {"name": issuer_text, "spki": base64.b64encode(spki).decode()}
    doc["issuers"] = dict(sorted(doc["issuers"].items()))
    used = {e["issuer_name_sha256"] for e in doc["revoked"]}
    doc["names"] = {h: v for h, v in doc.get("names", {}).items() if h in used}
    if name_sha is not None and name_sha in used:
        doc["names"][name_sha] = {"text": issuer_text, "der": base64.b64encode(issuer_der).decode()}
    doc["names"] = dict(sorted(doc["names"].items()))
    out = data / REVOKED
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1) + "\n")
    tmp.replace(out)                                  # all or nothing (review RV37-7)
    return record


def cmd_add_crl(args) -> None:
    try:
        r = add_crl(DATA, Path(args.file).read_bytes(), args.url, args.fetched)
    except Refused as exc:
        sys.exit(f"refusing {args.file}: {exc}")
    stale = r["next_update"] and r["next_update"] < args.fetched
    print(f"stored CRL of {r['issuer']} dated {r['this_update']}: {r['entries']} revoked, checked with "
          f"{', '.join(r['verified_with'])}" + (f" (its next update was due {r['next_update']})" if stale else "")
          + ("" if r["issuer_name_bound"] else "; no stored CA of its issuer name holds the key, so its entries are "
             "bound to the key alone and also hit other CAs under that key"))


def cmd_add_anchor(args) -> None:
    try:
        e = add_anchor(DATA, Path(args.file).read_bytes(), args.vendor, args.url, args.fetched, args.note or "",
                       args.name or Path(args.file).name)
    except Refused as exc:
        sys.exit(f"refusing {args.file}: {exc}")
    print(f"stored {e['file']} ({e['subject']}); verifies {len(e['source']['verifies'])} package intermediates")


def cmd_add_intermediate(args) -> None:
    try:
        e = add_intermediate(DATA, Path(args.file).read_bytes(), args.vendor, args.url, args.fetched, args.sha256 or "",
                             args.note or "", args.name or Path(args.file).name)
    except Refused as exc:
        sys.exit(f"refusing {args.file}: {exc}")
    print(f"stored {e['file']} ({e['subject']}); issued by {e['source']['issued_by']}")


def cmd_import(args) -> None:
    cab = Path(args.cab)
    digest = hashlib.sha256(cab.read_bytes()).hexdigest()
    if digest != args.sha256.lower():
        sys.exit(f"refusing: {cab} sha256 {digest} != pinned {args.sha256}")
    with tempfile.TemporaryDirectory() as backup_dir:
        backup = Path(backup_dir) / "tpm-roots"
        shutil.copytree(DATA, backup)              # put back if anything below fails (review RI-1)
        try:
            _import_package(args, cab, digest)
        except BaseException:
            for sub in ("physical", "intermediates"):
                shutil.rmtree(DATA / sub, ignore_errors=True)
            shutil.copytree(backup, DATA, dirs_exist_ok=True)
            print("import failed: the trust set was put back as it was", file=sys.stderr)
            raise


def _import_package(args, cab: Path, digest: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["cabextract", "-q", "-d", tmp, str(cab)], check=True)
        root = Path(tmp)
        version = (root / "version.txt").read_text(errors="replace").splitlines()
        updated = next((line.strip() for line in version[1:4] if re.search(r"\d{4}", line)), "")
        saved, lost = save_supplementary(DATA)    # entries from outside the package survive the rewrite (D-044, E-232)
        for sub in ("physical", "intermediates"):
            shutil.rmtree(DATA / sub, ignore_errors=True)
        entries, skipped = [], []
        for vendor_dir in sorted(p for p in root.iterdir() if p.is_dir()):
            vendor = vendor_dir.name.lower()
            for kind, dest in (("RootCA", "physical"), ("IntermediateCA", "intermediates")):
                if dest == "intermediates" and vendor == "microsoft" and not args.include_microsoft_intermediates:
                    continue
                src = next((d for d in vendor_dir.iterdir() if d.is_dir() and d.name.lower() == kind.lower()), None)
                if not src:
                    continue
                for f in sorted(src.iterdir()):
                    if f.suffix.lower() not in EXTS:
                        continue
                    out = DATA / dest / vendor / re.sub(r"[^A-Za-z0-9._()-]+", "_", f.name)
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(f, out)
                    info = {"file": str(out.relative_to(DATA)).replace("\\", "/"), "vendor": vendor, "kind": dest,
                            "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), **_describe(out)}
                    (skipped if "error" in info else entries).append(info)
    index = {
        "format": "tgos-tpm-roots/1",
        "source": {"name": "Microsoft TrustedTpm package", "url": "https://go.microsoft.com/fwlink/?linkid=2097925",
                   "sha256": digest, "package_last_updated": updated, "signature_check": args.signature_note,
                   "imported": dt.date.today().isoformat()},
        "classification": "All roots here are PHYSICAL TPM manufacturer anchors. Virtual/lab CAs never belong here.",
        "files": entries, "skipped_unparsable": skipped,
    }
    (DATA / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    roots = sum(1 for e in entries if e["kind"] == "physical")
    print(f"imported {roots} roots, {len(entries) - roots} intermediates, skipped {len(skipped)} (see index.json)")
    kept, dropped = restore_anchors(DATA, saved)
    for f in kept:
        print(f"kept {'anchor' if f.startswith('physical/') else 'intermediate'} from outside the package: {f}")
    for msg in lost + dropped:
        print(f"DROPPED {'anchor' if msg.startswith('physical/') else 'intermediate'} from outside the package: {msg}")


def cmd_list(_args) -> None:
    idx = json.loads((DATA / "index.json").read_text())
    by = {}
    for e in idx["files"]:
        by.setdefault((e["vendor"], e["kind"]), 0)
        by[(e["vendor"], e["kind"])] += 1
    for (v, k), n in sorted(by.items()):
        print(f"{v:10} {k:13} {n}")
    print(f"skipped: {len(idx['skipped_unparsable'])}; source sha256 {idx['source']['sha256']}")
    for e in idx["files"]:
        if "source" in e and e["kind"] == "physical":
            print(f"own source: {e['file']} sha256 {e['sha256']} {e['source']['url']} fetched {e['source']['fetched']}, "
                  f"verifies {len(e['source']['verifies'])} intermediates")
        elif "source" in e:
            print(f"own source: {e['file']} sha256 {e['sha256']} {e['source']['url']} fetched {e['source']['fetched']}, "
                  f"issued by {e['source']['issued_by']}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("import-trustedtpm"); s.add_argument("cab"); s.add_argument("--sha256", required=True)
    s.add_argument("--signature-note", default="not recorded"); s.add_argument("--include-microsoft-intermediates", action="store_true")
    s.set_defaults(fn=cmd_import)
    s = sub.add_parser("add-anchor"); s.add_argument("file"); s.add_argument("--vendor", required=True)
    s.add_argument("--url", required=True); s.add_argument("--fetched", required=True)
    s.add_argument("--note"); s.add_argument("--name", help="stored file name (default: the file's name; .crt if no suffix fits)")
    s.set_defaults(fn=cmd_add_anchor)
    s = sub.add_parser("add-intermediate"); s.add_argument("file"); s.add_argument("--vendor", required=True)
    s.add_argument("--url", required=True); s.add_argument("--fetched", required=True)
    s.add_argument("--sha256", help="the fingerprint a second source lists for it (SHA-256 of the DER, colons allowed)")
    s.add_argument("--note"); s.add_argument("--name", help="stored file name (default: the file's name; .crt if no suffix fits)")
    s.set_defaults(fn=cmd_add_intermediate)
    s = sub.add_parser("add-crl"); s.add_argument("file"); s.add_argument("--url", required=True)
    s.add_argument("--fetched", required=True); s.set_defaults(fn=cmd_add_crl)
    s = sub.add_parser("list"); s.set_defaults(fn=cmd_list)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
