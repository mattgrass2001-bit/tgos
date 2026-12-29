#!/usr/bin/env python3
"""Boot-path reference values: PE/COFF Authenticode digests of first-stage boot loaders (shim) and of the GRUB builds
TGOS boots through.

UEFI firmware does NOT extend the SHA-256 of a boot application's file into PCR 4: it extends the image's
Authenticode hash (TCG PC Client PFP, EV_EFI_BOOT_SERVICES_APPLICATION; EDK2 DxeTpm2MeasureBootLib
Tcg2MeasurePeImage). This tool computes that digest exactly as EDK2 does, proves it against the digest each embedded
Microsoft signature signed, and maintains data/reference/shim-allowlist.json, which K-1 uses to require that the first
PCR 4 boot application is a Microsoft-signed shim build of a listed distribution. shim measures the second stage the
same way (shim 16.1 pe.c verify_image() -> tpm_log_pe(), PCR 4), so data/reference/grub-allowlist.json holds the
Authenticode digests of the distribution-signed GRUB builds that K-1 requires as the SECOND PCR 4 application (round 3:
a kernel or UKI started by shim directly is measured in that place instead).

  refvalues.py authenticode FILE... [--json]            # Authenticode SHA-256 (what firmware extends into PCR 4)
  refvalues.py signatures FILE...                        # embedded signatures: signed digest, signer, chain to MS CA
  refvalues.py match-eventlog EVENTLOG.bin FILE...       # which PCR 4 boot applications of a TCG log these files are
  refvalues.py add-package ROOT --distro D --release R --package P --version V --package-url URL
                           --package-sha256 HEX --verified TEXT [--log PATH ...] [--allowlist FILE]
                           # scan an unpacked package for shim binaries and merge every Microsoft-signed build
  refvalues.py verify [--allowlist FILE] [--root DIR ...] # structure check; with --root re-hash the listed files
  refvalues.py add-grub ROOT --distro D --release R --package P --version V --package-url URL --package-sha256 HEX
                        --verified TEXT [--seen-in TEXT ...] [--log PATH ...] [--grub-allowlist FILE]
                           # scan an unpacked grub2-efi package for x86-64 GRUB images and merge every build whose
                           # Authenticode signature verifies under a shim vendor CA of data/wellknown-keys
  refvalues.py verify-grub [--grub-allowlist FILE] [--root DIR ...]
  refvalues.py grub-lacks-fixes --digest HEX [--digest HEX ...] --advisory ID --fixed-in VERSION --published YYYY-MM-DD
                                --source URL --cve CVE-... [--cve ...] [--grub-allowlist FILE]
                           # E-381 (D-183): record on listed GRUB builds that they lack the security fixes of an
                           # advisory; FIXED-IN is the `version` of a listed build of the same package that has them.
                           # K-1 keeps accepting the builds; SB-5 shows what they lack (not counted)
  refvalues.py grub-refuse --release VERSION --stable-since YYYY-MM-DD [--from YYYY-MM-DD] [--digest HEX ...]
                           [--grub-allowlist FILE]
                           # D-332: from a day on K-1 refuses the listed builds that lack fixes (or only those named with
                           # --digest). VERSION is the TGOS release that brings the fixed build, --stable-since the day it became
                           # the stable version; --from is 30 days later unless given, and never earlier (refusal.py)
  refvalues.py add-mokmanager ROOT --package-url URL --verified TEXT [--seen-in TEXT ...] [--log PATH ...]
                              [--allowlist FILE]
                           # round 4 (FF3-4): find the x86-64 MokManager image(s) in the unpacked package ROOT that also
                           # holds a listed shim build, and record each whose Authenticode signature verifies under a
                           # vendor CA that this shim build embeds (so this shim accepts it) with that shim's entry
                           # (the entry whose package_url is URL)
  refvalues.py add-pcr14 --root DIR [--root DIR ...] [--allowlist FILE]
                           # round 4b (M1): record each listed build's PCR 14 log order ("pcr14_log": the MOK state
                           # variables it logs into PCR 14, read from the binary's mok_state_variable_data[] table) from
                           # a copy of the build under a root (file path, SHA-256 and Authenticode digest must match);
                           # add-package records it for new builds and `verify --root` re-reads it

Authenticode digest (Microsoft "Windows Authenticode Portable Executable Signature Format", EDK2 HashPeImage):
  1. hash the headers up to SizeOfHeaders, skipping OptionalHeader.CheckSum and the Certificate Table data directory
     entry (if NumberOfRvaAndSizes <= 4 there is no such entry and only the checksum is skipped);
  2. hash every section with SizeOfRawData > 0 in ascending PointerToRawData order, adding SizeOfRawData to
     SUM_OF_BYTES_HASHED (which starts at SizeOfHeaders);
  3. if the file is longer than SUM_OF_BYTES_HASHED, hash file[SUM:FileSize - CertTableSize] (overlay data after the
     sections, excluding the attribute certificate table, which must be the last thing in the file); a file shorter than
     SUM + CertTableSize is rejected, like EDK2 does.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import functools
import hashlib
import importlib.util
import json
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding  # noqa: E402

from tgos.evidence import strict_json_loads  # noqa: E402
from tgos.policy.measured import DEFAULT_GRUB_ALLOWLIST, GRUB_ALLOWLIST_FORMAT, GRUB_REFUSED_OBJECTS  # noqa: E402
from tgos.policy.measured import GrubAllowlist, grub_flaws  # noqa: E402
from tgos.policy.refusal import GRACE_DAYS, parse_refusal  # noqa: E402
from tgos.policy.wellknown import DEFAULT_DIR as WELLKNOWN_DIR  # noqa: E402
from tgos.policy.wellknown import DEFAULT_SHIM_ALLOWLIST, ShimAllowlist  # noqa: E402
# The PE image hash moved to src/tgos (the image build checks the kernel's with it, D-106); these names stay importable here.
from tgos.policy.authenticode import IMAGE_DIRECTORY_ENTRY_SECURITY, AuthenticodeError, PeLayout  # noqa: E402,F401
from tgos.policy.authenticode import authenticode_digest, pe_layout  # noqa: E402,F401

FORMAT = "tgos-shim-allowlist/1"
WIN_CERT_TYPE_PKCS_SIGNED_DATA = 0x0002


# --- embedded Authenticode signatures (minimal DER walk; enough for PKCS#7 SignedData) --------------------------------

OID_SIGNED_DATA = "1.2.840.113549.1.7.2"
OID_SPC_INDIRECT_DATA = "1.3.6.1.4.1.311.2.1.4"
OID_MESSAGE_DIGEST = "1.2.840.113549.1.9.4"
OID_CONTENT_TYPE = "1.2.840.113549.1.9.3"
OID_NESTED_SIGNATURE = "1.3.6.1.4.1.311.2.4.1"
DIGEST_OIDS = {"2.16.840.1.101.3.4.2.1": "sha256", "2.16.840.1.101.3.4.2.2": "sha384",
               "2.16.840.1.101.3.4.2.3": "sha512", "1.3.14.3.2.26": "sha1"}
HASHES = {"sha256": hashes.SHA256, "sha384": hashes.SHA384, "sha512": hashes.SHA512, "sha1": hashes.SHA1}


@dataclass
class Tlv:
    tag: int
    start: int          # offset of the tag byte
    vstart: int         # offset of the value
    end: int            # offset after the value

    def raw(self, buf: bytes) -> bytes:
        return buf[self.start:self.end]

    def value(self, buf: bytes) -> bytes:
        return buf[self.vstart:self.end]


def _tlv(buf: bytes, pos: int, limit: int | None = None) -> Tlv:
    limit = len(buf) if limit is None else limit
    if pos + 2 > limit:
        raise AuthenticodeError("DER: truncated header")
    tag, first = buf[pos], buf[pos + 1]
    if tag & 0x1F == 0x1F:
        raise AuthenticodeError("DER: multi-byte tags are not used in PKCS#7")
    p = pos + 2
    if first < 0x80:
        length = first
    elif first == 0x80:
        raise AuthenticodeError("DER: indefinite length")
    else:
        n = first & 0x7F
        if n > 4 or p + n > limit:
            raise AuthenticodeError("DER: bad length")
        length = int.from_bytes(buf[p:p + n], "big")
        p += n
    if p + length > limit:
        raise AuthenticodeError("DER: value exceeds its container")
    return Tlv(tag, pos, p, p + length)


def _children(buf: bytes, parent: Tlv) -> list[Tlv]:
    out, pos = [], parent.vstart
    while pos < parent.end:
        t = _tlv(buf, pos, parent.end)
        out.append(t)
        pos = t.end
    return out


def _oid(buf: bytes, t: Tlv) -> str:
    if t.tag != 0x06:
        raise AuthenticodeError("DER: expected an OBJECT IDENTIFIER")
    v = t.value(buf)
    if not v:
        raise AuthenticodeError("DER: empty OID")
    parts = [v[0] // 40, v[0] % 40] if v[0] < 80 else [2, v[0] - 80]
    n = 0
    for b in v[1:]:
        n = (n << 7) | (b & 0x7F)
        if not b & 0x80:
            parts.append(n)
            n = 0
    return ".".join(map(str, parts))


@dataclass
class Signature:
    digest_alg: str                 # algorithm of the signed image digest (SpcIndirectDataContent)
    signed_digest: bytes            # the Authenticode digest the signer signed
    signer_subject: str = ""
    signer_issuer: str = ""
    chain_to: str = ""              # id of the data/wellknown-keys CA the signer certificate is directly issued by
    verified: bool = False          # PKCS#7 signature over the signed attributes verified with the signer certificate
    problems: list[str] = field(default_factory=list)
    nested: bool = False


def _parse_signed_data(buf: bytes, ca_certs: dict[str, x509.Certificate], nested: bool = False) -> list[Signature]:
    ci = _tlv(buf, 0)
    ci_kids = _children(buf, ci)
    if len(ci_kids) < 2 or _oid(buf, ci_kids[0]) != OID_SIGNED_DATA:
        raise AuthenticodeError("not a PKCS#7 SignedData")
    sd = _children(buf, ci_kids[1])[0]
    kids = _children(buf, sd)
    encap = _children(buf, kids[2])
    if _oid(buf, encap[0]) != OID_SPC_INDIRECT_DATA:
        raise AuthenticodeError("SignedData content is not SpcIndirectDataContent")
    spc = _children(buf, encap[1])[0]                       # [0] EXPLICIT -> SpcIndirectDataContent SEQUENCE
    digest_info = _children(buf, spc)[1]
    di = _children(buf, digest_info)
    alg = DIGEST_OIDS.get(_oid(buf, _children(buf, di[0])[0]), "unknown")
    signed_digest = di[1].value(buf)
    certs: list[x509.Certificate] = []
    signer_infos: list[Tlv] = []
    for k in kids[3:]:
        if k.tag == 0xA0:                                   # certificates [0] IMPLICIT SET OF Certificate
            for c in _children(buf, k):
                try:
                    certs.append(x509.load_der_x509_certificate(c.raw(buf)))
                except ValueError:
                    pass
        elif k.tag == 0x31:
            signer_infos = _children(buf, k)
    out = []
    for si in signer_infos:
        sig = Signature(alg, signed_digest, nested=nested)
        out.append(sig)
        f = _children(buf, si)
        ias = _children(buf, f[1])
        issuer_der, serial = ias[0].raw(buf), int.from_bytes(ias[1].value(buf), "big", signed=True)
        signer = next((c for c in certs if c.serial_number == serial and c.issuer.public_bytes() == issuer_der), None)
        si_alg = DIGEST_OIDS.get(_oid(buf, _children(buf, f[2])[0]), "unknown")
        pos = 3
        auth = None
        if f[pos].tag == 0xA0:
            auth = f[pos]
            pos += 1
        enc_digest = f[pos + 1].value(buf)
        unauth = f[pos + 2] if len(f) > pos + 2 and f[pos + 2].tag == 0xA1 else None
        if signer is None:
            sig.problems.append("signer certificate not included")
        else:
            sig.signer_subject, sig.signer_issuer = signer.subject.rfc4514_string(), signer.issuer.rfc4514_string()
        if auth is None or si_alg not in HASHES:
            sig.problems.append("no signed attributes / unsupported digest")
        else:
            attrs = {}
            for a in _children(buf, auth):
                ak = _children(buf, a)
                attrs[_oid(buf, ak[0])] = _children(buf, ak[1])[0]
            md = attrs.get(OID_MESSAGE_DIGEST)
            ct = attrs.get(OID_CONTENT_TYPE)
            # Authenticode: messageDigest covers the CONTENTS of the SpcIndirectDataContent SEQUENCE (no tag/length)
            if md is None or md.value(buf) != hashlib.new(si_alg, spc.value(buf)).digest():
                sig.problems.append("messageDigest does not match SpcIndirectDataContent")
            if ct is None or _oid(buf, ct) != OID_SPC_INDIRECT_DATA:
                sig.problems.append("contentType attribute is not SpcIndirectDataContent")
            if signer is not None and not sig.problems:
                signed_attrs = b"\x31" + buf[auth.start + 1:auth.end]      # [0] IMPLICIT -> SET OF for the signature
                try:
                    signer.public_key().verify(enc_digest, signed_attrs, padding.PKCS1v15(), HASHES[si_alg]())
                    sig.verified = True
                except Exception as exc:  # noqa: BLE001 - any failure means "not verified"
                    sig.problems.append(f"signature does not verify: {type(exc).__name__}")
        if signer is not None:
            for ca_id, ca in ca_certs.items():
                if signer.issuer == ca.subject:
                    try:
                        signer.verify_directly_issued_by(ca)
                        sig.chain_to = ca_id
                    except Exception:  # noqa: BLE001
                        sig.problems.append(f"signer certificate is not validly issued by {ca_id}")
        if unauth is not None:
            for a in _children(buf, unauth):
                ak = _children(buf, a)
                if _oid(buf, ak[0]) == OID_NESTED_SIGNATURE:
                    for inner in _children(buf, ak[1]):
                        out.extend(_parse_signed_data(inner.raw(buf), ca_certs, nested=True))
    return out


@functools.lru_cache(maxsize=None)
def microsoft_cas() -> dict[str, x509.Certificate]:
    """The Microsoft UEFI CAs (2011, 2023) a first-stage loader's signature must chain to (not the Option ROM CA)."""
    idx = json.loads((WELLKNOWN_DIR / "index.json").read_text(encoding="utf-8"))
    out = {}
    for k in idx["keys"]:
        if k["id"].startswith("microsoft-uefi-ca-"):
            out[k["id"]] = x509.load_pem_x509_certificate((WELLKNOWN_DIR / k["file"]).read_bytes())
    return out


def embedded_signatures(data: bytes, ca_certs: dict[str, x509.Certificate] | None = None) -> list[Signature]:
    """All Authenticode signatures in the attribute certificate table (including nested ones)."""
    ca_certs = microsoft_cas() if ca_certs is None else ca_certs
    lay = pe_layout(data)
    off, size = lay.cert_table
    if not size:
        return []
    if off + size > len(data):
        raise AuthenticodeError("certificate table exceeds the file")
    out, pos = [], off
    while pos + 8 <= off + size:
        length, _rev, ctype = struct.unpack_from("<IHH", data, pos)
        if length < 8 or pos + length > off + size:
            raise AuthenticodeError("bad WIN_CERTIFICATE length")
        if ctype == WIN_CERT_TYPE_PKCS_SIGNED_DATA:
            out.extend(_parse_signed_data(bytes(data[pos + 8:pos + length]), ca_certs))
        pos += (length + 7) & ~7
    return out


# --- shim identification ----------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _wellknown_tool():
    spec = importlib.util.spec_from_file_location("wellknown_keys_tool", ROOT / "tools" / "wellknown_keys.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@functools.lru_cache(maxsize=None)
def _wellknown_keys():
    from tgos.policy.wellknown import WellKnownKeys

    return WellKnownKeys.load()


def describe_image(data: bytes) -> dict:
    """Facts about one EFI binary: digests, signatures, and (for a shim) its SBAT and built-in vendor certificates."""
    from tgos.policy.wellknown import spki_sha256

    wk = _wellknown_keys()
    info: dict = {"file_sha256": hashlib.sha256(data).hexdigest(), "file_size": len(data),
                  "authenticode_sha256": authenticode_digest(data).hex()}
    sigs = embedded_signatures(data)
    info["signatures"] = [{"signed_digest_alg": s.digest_alg, "signed_digest_matches": (
        s.signed_digest == authenticode_digest(data, s.digest_alg) if s.digest_alg in HASHES else False),
        "signer": s.signer_subject, "issuer": s.signer_issuer, "chain_to": s.chain_to, "verified": s.verified,
        "nested": s.nested, "problems": s.problems} for s in sigs]
    try:
        shim = _wellknown_tool().shim_vendor_certs(data)
    except ValueError:
        shim = None
    if shim is not None:
        info["sbat"] = shim["sbat"]
        info["vendor_form"] = shim["form"]
        info["vendor_certs"] = []
        for c in shim["certs"]:
            cert = x509.load_der_x509_certificate(c["der"])
            fp = spki_sha256(cert)
            k = wk.match(fp)
            info["vendor_certs"].append({"owner_guid": c["owner"], "subject": cert.subject.rfc4514_string(),
                                         "spki_sha256": fp, "cert_sha256": hashlib.sha256(c["der"]).hexdigest(),
                                         "wellknown_id": k.id if k else None})
        try:                                     # round 4b (M1): what this build logs into PCR 14, read from its table
            info["pcr14_log"] = shim_pcr14_log(data)
        except (ValueError, struct.error) as exc:
            info["pcr14_log_error"] = str(exc)
    return info


def microsoft_signed(info: dict) -> list[str]:
    """Microsoft UEFI CAs under which a VERIFIED signature over exactly this Authenticode digest chains."""
    return sorted({s["chain_to"] for s in info["signatures"]
                   if s["verified"] and s["signed_digest_matches"] and s["chain_to"] and not s["problems"]})


# --- allowlist maintenance ----------------------------------------------------------------------------------------------

def _read(path: Path, form: str = FORMAT) -> dict:
    if not path.exists():
        return {"format": form, "updated": "", "entries": []}
    doc = strict_json_loads(path.read_text(encoding="utf-8"))               # of a key that stands twice, one value would be lost here (D-466)
    if not isinstance(doc, dict):
        raise ValueError("it is not an object")
    return doc


def _to_change(path: Path, form: str = FORMAT) -> dict:
    try:
        return _read(path, form)
    except ValueError as exc:
        sys.exit(f"{path}: {exc}. Repair the list by hand first; nothing was written")


def _write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc["entries"].sort(key=lambda e: (e["distro"], e["release"], e["package"], e["version"], e["authenticode_sha256"]))
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="ascii", newline="\n")


def is_shim(data: bytes) -> bool:
    try:
        secs = _wellknown_tool().pe_sections(data)
    except ValueError:
        return False
    return ".vendor_cert" in secs and b"shim," in secs.get(".sbat", b"")


def scan_package(root: Path) -> dict[str, dict]:
    """{authenticode_sha256: description} for every x86-64 shim binary under an unpacked package root."""
    found: dict[str, dict] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        data = p.read_bytes()
        if not is_shim(data) or pe_layout(data).pe32plus is False:
            continue
        if struct.unpack_from("<H", data, struct.unpack_from("<I", data, 0x3C)[0] + 4)[0] != 0x8664:
            continue                                         # x86-64 only (PCR 4 values of other arches differ)
        info = describe_image(data)
        rel = "/" + str(p.relative_to(root)).replace("\\", "/")
        entry = found.setdefault(info["authenticode_sha256"], {"files": [], "ms": set(), "info": info})
        entry["files"].append({"path": rel, "sha256": info["file_sha256"], "size": info["file_size"],
                               "microsoft_signed_under": microsoft_signed(info)})
        entry["ms"].update(microsoft_signed(info))
        if microsoft_signed(info) and not microsoft_signed(entry["info"]):
            entry["info"] = info                             # describe the build by a Microsoft-signed copy
    return found


# --- shim's PCR 14 log order (round 4b, M1) ---------------------------------------------------------------------------
# shim logs its MOK state into PCR 14 in the order of its table mok_state_variable_data[] (mok.c): every entry whose flags
# include MOK_VARIABLE_LOG and whose .pcr is 14, each only when the variable has data on that boot (import_mok_state ->
# import_one_mok_state -> maybe_mirror_one_mok_variable -> mirror_one_mok_variable -> tpm_log_event(): EV_IPL, digest =
# SHA-256 of the variable data, event data = the ASCII name). The table is read from the BINARY, so the PCR 14 grammar
# (policy/measured.py) accepts what the build that ran actually logs, not what a source version suggests. Layouts of
# struct mok_state_variable on x86-64 (pointers and UINTN 8 bytes; name8 is always the 2nd member):
#   shim 15.4    name, name8, rtname, rtname8, guid, data, data_size, categorize_addend, addend, addend_size, build_cert,
#                build_cert_size; u32 yes_attr, no_attr, flags; UINTN pcr; state                         -> 128 bytes
#   shim 15.8    + user_cert, user_cert_size before build_cert                                           -> 144 bytes
#   shim 16.x    + format (mok_variable_format_helper_t *) at the end                                    -> 152 bytes
# (sources: rhboot/shim 15.4 mok.c, 15.8 and 16.1 include/mok.h; evidence/fixes/round4b/bootpath/fetch_sources.log). Every
# listed build was compared with the source of its version (pcr14_log_crosscheck.txt there).
MOK_VARIABLE_MEASURE = 0x04
MOK_VARIABLE_LOG = 0x08
MOK_TABLE_LAYOUTS = {128: (104, 112), 144: (120, 128), 152: (120, 128)}   # entry size -> (flags offset, pcr offset)


def _pe_map(data: bytes) -> tuple[int, list[tuple[int, int, int, int]]]:
    """(ImageBase, [(VirtualAddress, VirtualSize, PointerToRawData, SizeOfRawData)]) of a PE32+ image."""
    pe_layout(data)                                            # validates the headers (raises AuthenticodeError)
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec, opt_size = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    if struct.unpack_from("<H", data, opt)[0] != 0x20B:
        raise AuthenticodeError("not a PE32+ image")
    base = struct.unpack_from("<Q", data, opt + 24)[0]
    secs = [struct.unpack_from("<IIII", data, opt + opt_size + 40 * i + 8) for i in range(nsec)]
    return base, [(va, vsize, rptr, rsize) for vsize, va, rsize, rptr in secs]


def _va_offset(base: int, secs, va: int) -> int | None:
    rva = va - base
    for sva, _vsize, rptr, rsize in secs:
        if sva <= rva < sva + rsize:
            return rptr + rva - sva
    return None


def _offset_va(base: int, secs, off: int) -> int | None:
    for sva, _vsize, rptr, rsize in secs:
        if rptr <= off < rptr + rsize:
            return base + sva + off - rptr
    return None


def shim_mok_table(data: bytes) -> list[dict]:
    """[{"name", "flags", "pcr"}] of the shim binary's mok_state_variable_data[] in table order. The table is located by
    the entry whose name8 points to "MokList" and whose name points to L"MokList"; its entry size is the distance to the
    entry whose name8 is "MokListX" and must be a known layout; every entry is cross-checked (its UCS-2 name equals its
    ASCII name8, pcr <= 23). Raises ValueError when no table with a known layout is found (fail closed)."""
    data = bytes(data)
    base, secs = _pe_map(data)

    def ascii_at(va: int) -> str | None:
        off = _va_offset(base, secs, va)
        if off is None:
            return None
        end = data.find(b"\0", off)
        return data[off:end].decode("ascii") if end > off and data[off:end].isascii() else None

    def ucs2_is(va: int, text: str) -> bool:
        off = _va_offset(base, secs, va)
        want = (text + "\0").encode("utf-16-le")
        return off is not None and data[off:off + len(want)] == want

    tables = []
    pos = data.find(b"MokList\0")
    while pos >= 0:
        va = _offset_va(base, secs, pos)
        ref = data.find(struct.pack("<Q", va)) if va is not None else -1
        while ref >= 8:
            start = ref - 8                                     # name8 is the 2nd member
            if ucs2_is(struct.unpack_from("<Q", data, start)[0], "MokList"):
                for size, (flags_off, pcr_off) in MOK_TABLE_LAYOUTS.items():
                    if start + size + 16 <= len(data) and ascii_at(struct.unpack_from("<Q", data, start + size + 8)[0]) == "MokListX":
                        tables.append((start, size, flags_off, pcr_off))
            ref = data.find(struct.pack("<Q", va), ref + 1)
        pos = data.find(b"MokList\0", pos + 1)
    if len({t[:2] for t in tables}) != 1:
        raise ValueError(f"no single MOK state table with a known layout ({len(tables)} candidates)")
    start, size, flags_off, pcr_off = tables[0]
    rows = []
    for k in range(64):
        s = start + k * size
        if s + size > len(data):
            break
        name_ptr = struct.unpack_from("<Q", data, s)[0]
        if name_ptr == 0:
            return rows
        name8 = ascii_at(struct.unpack_from("<Q", data, s + 8)[0])
        flags, pcr = struct.unpack_from("<I", data, s + flags_off)[0], struct.unpack_from("<Q", data, s + pcr_off)[0]
        if not name8 or not ucs2_is(name_ptr, name8) or pcr > 23:
            raise ValueError(f"MOK state table entry {k} does not decode as a {size}-byte entry")
        rows.append({"name": name8, "flags": flags, "pcr": pcr})
    raise ValueError("MOK state table without a terminating entry")


def shim_pcr14_log(data: bytes) -> list[str]:
    """The MOK state variables this shim build logs into PCR 14, in its order (each only when the variable has data)."""
    return [r["name"] for r in shim_mok_table(data) if r["flags"] & MOK_VARIABLE_LOG and r["pcr"] == 14]


def cmd_add_pcr14(args) -> None:
    """Record every listed build's PCR 14 log order ("pcr14_log"), read from a copy of its binary under a --root: the
    allowlist's own file path, file SHA-256 and Authenticode digest must all match. A build without such a copy keeps
    what it has (no field = the PCR 14 grammar accepts nothing optional for it: fail closed)."""
    path = Path(args.allowlist)
    doc = _to_change(path)
    changed = 0
    for e in doc["entries"]:
        orders = set()
        for root in args.root:
            for f in e["files"]:
                p = Path(root) / f["path"].lstrip("/")
                if not p.is_file() or p.is_symlink():
                    continue
                data = p.read_bytes()
                if hashlib.sha256(data).hexdigest() != f["sha256"] or authenticode_digest(data).hex() != e["authenticode_sha256"]:
                    continue
                try:
                    orders.add(tuple(shim_pcr14_log(data)))
                except ValueError as exc:
                    print(f"SKIP {p}: {exc}")
        if len(orders) > 1:
            sys.exit(f"{e['authenticode_sha256']}: copies of one build disagree: {sorted(orders)}")
        if not orders:
            print(f"NONE {e['authenticode_sha256'][:16]}... {e['distro']} {e['release']} {e['version']}: no matching copy")
            continue
        order = list(orders.pop())
        changed += e.get("pcr14_log") != order
        e["pcr14_log"] = order
        print(f"PCR14 {e['authenticode_sha256'][:16]}... {e['distro']} {e['release']} {e['version']}: {', '.join(order)}")
    if changed:
        doc["updated"] = args.retrieved
    _write(path, doc)
    print(f"{changed} entr{'y' if changed == 1 else 'ies'} changed in {path}")


def cmd_add_package(args) -> None:
    root = Path(args.root)
    path = Path(args.allowlist)
    doc = _to_change(path)
    found = scan_package(root)
    if not found:
        sys.exit(f"no x86-64 shim binaries under {root}")
    added = 0
    for digest, f in sorted(found.items()):
        if not f["ms"]:
            print(f"SKIP {digest}: no verified Microsoft UEFI CA signature over this build ({[x['path'] for x in f['files']]})")
            continue
        info = f["info"]
        entry = {
            "authenticode_sha256": digest, "distro": args.distro, "release": args.release, "package": args.package,
            "version": args.version, "arch": "x86_64",
            "files": f["files"], "microsoft_signed_under": sorted(f["ms"]),
            "sbat": info.get("sbat", ""), "vendor_form": info.get("vendor_form"), "vendor_certs": info.get("vendor_certs", []),
            "package_url": args.package_url, "package_sha256": args.package_sha256, "package_verified": args.verified,
            "logs": list(args.log or []), "retrieved": args.retrieved,
        }
        if info.get("pcr14_log"):
            entry["pcr14_log"] = info["pcr14_log"]
        doc["entries"] = [e for e in doc["entries"] if not (e["authenticode_sha256"] == digest and e["package_url"] == args.package_url)]
        doc["entries"].append(entry)
        added += 1
        print(f"ADD  {digest}  {args.distro} {args.release} {args.package} {args.version}  "
              f"MS-signed under {', '.join(sorted(f['ms']))}  files: {', '.join(x['path'] for x in f['files'])}")
        if not info.get("pcr14_log"):
            print(f"NOTE {digest}: its MOK state table could not be read ({info.get('pcr14_log_error', 'empty')}), so no "
                  "pcr14_log is recorded: a boot on which this shim logs MokPolicy will fail MB-2 and K-1")
    doc["updated"] = args.retrieved
    _write(path, doc)
    print(f"{added} build(s) merged into {path}")


# --- GRUB builds (second PCR 4 application of the TGOS boot path) -----------------------------------------------------

@functools.lru_cache(maxsize=None)
def vendor_cas() -> dict[str, x509.Certificate]:
    """The CAs listed shims trust as their built-in vendor certificate (role 'shim-vendor' in data/wellknown-keys):
    a distribution GRUB build is signed under one of these (that signature is what shim verifies before loading it)."""
    idx = json.loads((WELLKNOWN_DIR / "index.json").read_text(encoding="utf-8"))
    return {k["id"]: x509.load_pem_x509_certificate((WELLKNOWN_DIR / k["file"]).read_bytes())
            for k in idx["keys"] if "shim-vendor" in k.get("roles", [])}


def is_grub(data: bytes) -> bool:
    """An x86-64 GRUB EFI image: GRUB's 'mods' section (embedded modules) and a 'grub,' component in its SBAT."""
    try:
        secs = _wellknown_tool().pe_sections(data)
        lay = pe_layout(data)
    except ValueError:
        return False
    sbat = secs.get(".sbat", b"").decode("ascii", "replace")
    machine = struct.unpack_from("<H", data, struct.unpack_from("<I", data, 0x3C)[0] + 4)[0]
    return ("mods" in secs and any(line.startswith("grub,") for line in sbat.splitlines()) and lay.pe32plus
            and machine == 0x8664)


# GRUB core-image objects (include/grub/kernel.h as patched by Fedora grub2 2.12-83: 0144, 0147, 0311, 0447). The
# 'mods' section starts with struct grub_module_info64 {u32 magic 'mimg', u32 padding, u64 offset, u64 size}, then
# {u32 type, u32 size} headers. A build-time marker can switch measurement or verification off INSIDE a signed image:
# 0447 (--disable-tpm-string-pcr) makes grub_tpm_verify_string() return early, so the image measures NO command or
# kernel command line into PCR 8 - Fedora signs such an image (grub2-efi-x64-cc: cc/grubx64-cc.efi). A GRUB that does
# not measure PCR 8 would let root write the 'linux' command line after boot, so such builds are never listed.
GRUB_MODULE_MAGIC = 0x676D696D
GRUB_OBJECTS = {0: "elf", 1: "memdisk", 2: "config", 3: "prefix", 4: "pubkey", 5: "dtb", 6: "disable_shim_lock",
                7: "gpg_pubkey", 8: "x509_pubkey", 9: "disable_cli", 10: "disable_tpm_string_pcr"}
# GRUB_REFUSED_OBJECTS (imported from tgos.policy.measured, which applies the same rule to extra local allowlists):
# {"disable_shim_lock", "disable_tpm_string_pcr"}.


def grub_objects(data: bytes) -> list[str]:
    """Object types embedded in a GRUB EFI core image ('mods' section), in order."""
    sec = _wellknown_tool().pe_sections(data).get("mods", b"")
    if len(sec) < 24:
        raise AuthenticodeError("GRUB image without a module section")
    magic, _pad, off, size = struct.unpack_from("<IIQQ", sec, 0)
    if magic != GRUB_MODULE_MAGIC or off > len(sec) or size > len(sec):
        raise AuthenticodeError("GRUB module section has no grub_module_info64 header")
    out, pos = [], off
    while pos + 8 <= min(size, len(sec)):
        otype, osize = struct.unpack_from("<II", sec, pos)
        if osize < 8:
            raise AuthenticodeError(f"GRUB module header at {pos} has size {osize}")
        out.append(GRUB_OBJECTS.get(otype, f"type{otype}"))
        pos += osize
    return out


def describe_grub(data: bytes) -> dict:
    """Digests, SBAT, core-image objects and the embedded signatures of a GRUB image (signatures checked against the
    shim vendor CAs)."""
    info: dict = {"file_sha256": hashlib.sha256(data).hexdigest(), "file_size": len(data),
                  "authenticode_sha256": authenticode_digest(data).hex()}
    sbat = _wellknown_tool().pe_sections(data).get(".sbat", b"")
    info["sbat"] = sbat.rstrip(b"\x00 \n").decode("ascii", "replace").strip()
    objects = grub_objects(data)
    info["objects"] = {name: objects.count(name) for name in sorted(set(objects))}
    info["refused_objects"] = sorted(set(objects) & GRUB_REFUSED_OBJECTS)
    sigs = embedded_signatures(data, vendor_cas())
    info["signatures"] = [{"signed_digest_alg": s.digest_alg, "signed_digest_matches": (
        s.signed_digest == authenticode_digest(data, s.digest_alg) if s.digest_alg in HASHES else False),
        "signer": s.signer_subject, "issuer": s.signer_issuer, "chain_to": s.chain_to, "verified": s.verified,
        "nested": s.nested, "problems": s.problems} for s in sigs]
    return info


def vendor_signed(info: dict) -> list[str]:
    """Shim vendor CAs under which a VERIFIED signature over exactly this Authenticode digest chains."""
    return sorted({s["chain_to"] for s in info["signatures"]
                   if s["verified"] and s["signed_digest_matches"] and s["chain_to"] and not s["problems"]})


def scan_grub(root: Path) -> dict[str, dict]:
    """{authenticode_sha256: description} for every x86-64 GRUB image under an unpacked package root (or one file)."""
    found: dict[str, dict] = {}
    paths = [root] if root.is_file() else sorted(root.rglob("*"))
    for p in paths:
        if not p.is_file() or p.is_symlink():
            continue
        data = p.read_bytes()
        if not is_grub(data):
            continue
        info = describe_grub(data)
        rel = "/" + (p.name if p == root else str(p.relative_to(root)).replace("\\", "/"))
        entry = found.setdefault(info["authenticode_sha256"], {"files": [], "signed": set(), "info": info})
        entry["files"].append({"path": rel, "sha256": info["file_sha256"], "size": info["file_size"],
                               "signed_under": vendor_signed(info)})
        entry["signed"].update(vendor_signed(info))
    return found


def _read_grub(path: Path) -> dict:
    return _read(path, GRUB_ALLOWLIST_FORMAT)


def cmd_add_grub(args) -> None:
    root, path = Path(args.root), Path(args.grub_allowlist)
    doc = _to_change(path, GRUB_ALLOWLIST_FORMAT)
    found = scan_grub(root)
    if not found:
        sys.exit(f"no x86-64 GRUB images under {root}")
    added = 0
    for digest, f in sorted(found.items()):
        if not f["signed"]:
            print(f"SKIP {digest}: no verified signature under a shim vendor CA ({[x['path'] for x in f['files']]})")
            continue
        if f["info"]["refused_objects"]:
            print(f"SKIP {digest}: core image embeds {f['info']['refused_objects']} - it does not measure PCR 8 or does "
                  f"not verify through shim ({[x['path'] for x in f['files']]}), so it can never be on the TGOS path")
            continue
        entry = {
            "authenticode_sha256": digest, "distro": args.distro, "release": args.release, "package": args.package,
            "version": args.version, "arch": "x86_64", "files": f["files"], "signed_under": sorted(f["signed"]),
            "core_image_objects": f["info"]["objects"],
            "sbat": f["info"]["sbat"], "package_url": args.package_url, "package_sha256": args.package_sha256,
            "package_verified": args.verified, "seen_in": list(args.seen_in or []), "logs": list(args.log or []),
            "retrieved": args.retrieved,
        }
        replaced = [e for e in doc["entries"] if e["authenticode_sha256"] == digest and e["package_url"] == args.package_url]
        kept = [f for e in replaced for f in e.get("lacks_fixes", [])]
        if kept:
            # Review RG81-2: adding a listed build again (for example to record where it was seen) keeps the published
            # fixes that it lacks (E-381, D-183); only `grub-lacks-fixes` changes them.
            entry["lacks_fixes"] = kept
        for e in replaced:                                  # and the day from which it is refused (`grub-refuse`, D-332)
            entry.update({"refusal": e["refusal"]} if e.get("refusal") else {})
        doc["entries"] = [e for e in doc["entries"] if e not in replaced]
        doc["entries"].append(entry)
        added += 1
        print(f"ADD  {digest}  {args.distro} {args.release} {args.package} {args.version}  signed under "
              f"{', '.join(sorted(f['signed']))}  files: {', '.join(x['path'] for x in f['files'])}")
    doc["updated"] = args.retrieved
    doc.setdefault("semantics", "Authenticode SHA-256 (what shim extends into PCR 4 for its second stage) of distribution-"
                                "signed x86-64 GRUB builds; K-1 requires the second PCR 4 boot application to be one of "
                                "them (TGOS boot path shim -> GRUB -> kernel).")
    _write(path, doc)
    print(f"{added} GRUB build(s) merged into {path}")


# Every key of the two lists. The loader reads past one that it does not know, for a PC that went back to an older version; here it is a mistake (D-466).
_KEYS = {"arch", "authenticode_sha256", "distro", "entries", "files", "format", "logs", "package", "package_sha256", "package_url", "package_verified", "path",
         "release", "retrieved", "sbat", "seen_in", "sha256", "signed_under", "size", "updated", "version"}
KNOWN_KEYS = {FORMAT: _KEYS | {"cert_sha256", "microsoft_signed_under", "mokmanager", "owner_guid", "pcr14_log", "signer", "spki_sha256", "subject", "vendor_certs",
                               "vendor_form", "wellknown_id"},
              GRUB_ALLOWLIST_FORMAT: _KEYS | {"advisory", "core_image_objects", "cves", "fixed_in", "from", "lacks_fixes", "published", "refusal", "semantics", "source",
                                              "stable_since"}}


def unknown_keys(doc: object, form: str) -> list[str]:
    found, todo = set(), [doc]
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            found |= set(x) - KNOWN_KEYS[form]
            todo += [v for k, v in x.items() if k != "core_image_objects"]           # its keys are what the image holds
        elif isinstance(x, list):
            todo += x
    return [f"nothing reads the key {k!r:.60}" for k in sorted(found)]


def outside_a_refusal(doc: object, where: str = "the list") -> list[str]:
    """`from` and `stable_since` anywhere but in a `refusal`: unknown_keys() knows the names, and nothing reads them there."""
    found, todo = [], [(doc, where)]
    while todo:
        x, where = todo.pop()
        if isinstance(x, dict):
            where = str(x.get("authenticode_sha256") or where)
            found += [f"{where}: the key {k!r} belongs in 'refusal'" for k in ("from", "stable_since") if k in x]
            x = [v for k, v in x.items() if k not in ("refusal", "core_image_objects")]
        if isinstance(x, list):
            todo += [(v, where) for v in reversed(x)]
    return found


def verify_grub_allowlist(path: Path, roots: list[Path] | None = None) -> list[str]:
    problems = []
    try:
        doc = _read_grub(path)
    except ValueError as exc:
        return [f"loader rejects the file: {exc}"]
    if doc.get("format") != GRUB_ALLOWLIST_FORMAT:
        problems.append(f"format is {doc.get('format')!r}, expected {GRUB_ALLOWLIST_FORMAT}")
    problems += unknown_keys(doc, GRUB_ALLOWLIST_FORMAT) + outside_a_refusal(doc)
    try:
        GrubAllowlist.load(path)
    except ValueError as exc:
        problems.append(f"loader rejects the file: {exc}")
    cas = set(vendor_cas())
    for e in doc.get("entries", []):
        if not e.get("signed_under") or not set(e["signed_under"]) <= cas:
            problems.append(f"{e.get('authenticode_sha256')}: signed_under {e.get('signed_under')} not shim vendor CAs")
        for k in ("package_url", "package_sha256", "package_verified", "files", "sbat"):
            if not e.get(k):
                problems.append(f"{e.get('authenticode_sha256')}: missing {k}")
        if "grub," not in e.get("sbat", ""):
            problems.append(f"{e.get('authenticode_sha256')}: SBAT names no 'grub' component")
        objects = e.get("core_image_objects")
        if not objects or set(objects) & GRUB_REFUSED_OBJECTS:
            problems.append(f"{e.get('authenticode_sha256')}: core image objects {objects} missing or include a marker "
                            f"that switches off PCR 8 measurement or shim verification")
        problems += [f"{e.get('authenticode_sha256')}: {p}" for p in lacks_fixes_problems(e, doc.get("entries", []))]
    for root in roots or []:
        for e in doc.get("entries", []):
            for f in e["files"]:
                p = root / f["path"].lstrip("/")
                if p.exists():
                    data = p.read_bytes()
                    if hashlib.sha256(data).hexdigest() != f["sha256"]:
                        problems.append(f"{p}: file sha256 differs from the allowlist")
                    elif authenticode_digest(data).hex() != e["authenticode_sha256"]:
                        problems.append(f"{p}: Authenticode digest differs from the allowlist")
                    elif sorted(vendor_signed(describe_grub(data))) != sorted(e["signed_under"]):
                        problems.append(f"{p}: verified signatures differ from the allowlist")
                    elif describe_grub(data)["objects"] != e.get("core_image_objects"):
                        problems.append(f"{p}: core image objects differ from the allowlist")
    return problems


# --- MokManager builds (FF3-4: the only application allowed between shim and GRUB) -------------------------------------
# shim 16.1 starts \mm<arch>.efi from import_mok_state() when a MOK request is pending (mok.c check_mok_request ->
# shim.c start_image -> pe.c handle_image), after verifying it with its own trust (verify_buffer: vendor certificate, db,
# MokList) and measuring its Authenticode digest into PCR 4 (tpm_log_pe), exactly like GRUB. A MokManager image is
# recognized by content: an x86-64 PE with shim's SBAT component, without shim's .vendor_cert section, carrying the
# UTF-16 menu title "Perform MOK management" (MokManager.c enter_mok_menu; neither shim nor fallback has it).
MOKMANAGER_MARKER = "Perform MOK management".encode("utf-16-le")


def is_mokmanager(data: bytes) -> bool:
    try:
        secs = _wellknown_tool().pe_sections(data)
        lay = pe_layout(data)
    except ValueError:
        return False
    sbat = secs.get(".sbat", b"").decode("ascii", "replace")
    machine = struct.unpack_from("<H", data, struct.unpack_from("<I", data, 0x3C)[0] + 4)[0]
    return (".vendor_cert" not in secs and any(line.startswith("shim,") for line in sbat.splitlines())
            and MOKMANAGER_MARKER in data and lay.pe32plus and machine == 0x8664)


def describe_mokmanager(data: bytes, cas: dict[str, x509.Certificate]) -> dict:
    """Digests, SBAT and the embedded signatures of a MokManager image, chains checked against `cas`."""
    info: dict = {"file_sha256": hashlib.sha256(data).hexdigest(), "file_size": len(data),
                  "authenticode_sha256": authenticode_digest(data).hex()}
    info["sbat"] = _wellknown_tool().pe_sections(data).get(".sbat", b"").rstrip(b"\x00 \n").decode("ascii", "replace").strip()
    sigs = embedded_signatures(data, cas)
    info["signatures"] = [{"signed_digest_alg": s.digest_alg, "signed_digest_matches": (
        s.signed_digest == authenticode_digest(data, s.digest_alg) if s.digest_alg in HASHES else False),
        "signer": s.signer_subject, "issuer": s.signer_issuer, "chain_to": s.chain_to, "verified": s.verified,
        "nested": s.nested, "problems": s.problems} for s in sigs]
    return info


def shim_vendor_ca_ids(entry: dict) -> list[str]:
    """data/wellknown-keys ids (role shim-vendor) of the vendor certificates a listed shim build embeds."""
    cas = vendor_cas()
    return sorted({c["wellknown_id"] for c in entry.get("vendor_certs", []) if c.get("wellknown_id") in cas})


def scan_mokmanagers(root: Path, ca_ids: list[str]) -> dict[str, dict]:
    """{authenticode_sha256: description} for every x86-64 MokManager image under an unpacked package root, with the
    vendor CAs (of `ca_ids`) under which a verified signature over exactly its Authenticode digest chains."""
    cas = {i: c for i, c in vendor_cas().items() if i in ca_ids}
    found: dict[str, dict] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        data = p.read_bytes()
        if not is_mokmanager(data):
            continue
        info = describe_mokmanager(data, cas)
        signed = vendor_signed(info)
        rel = "/" + str(p.relative_to(root)).replace("\\", "/")
        entry = found.setdefault(info["authenticode_sha256"], {"files": [], "signed": set(), "info": info})
        entry["files"].append({"path": rel, "sha256": info["file_sha256"], "size": info["file_size"], "signed_under": signed})
        entry["signed"].update(signed)
    return found


def cmd_add_mokmanager(args) -> None:
    root, path = Path(args.root), Path(args.allowlist)
    doc = _to_change(path)
    shims = scan_package(root)
    targets = [e for e in doc["entries"] if e.get("package_url") == args.package_url and e["authenticode_sha256"] in shims]
    if not targets:
        sys.exit(f"no allowlist entry with package_url {args.package_url} lists a shim build found under {root}")
    added = 0
    for e in targets:
        ca_ids = shim_vendor_ca_ids(e)
        if not ca_ids:
            print(f"SKIP shim {e['authenticode_sha256']}: its vendor certificates are not shim-vendor CAs of data/wellknown-keys")
            continue
        found = scan_mokmanagers(root, ca_ids)
        if not found:
            sys.exit(f"no x86-64 MokManager image under {root}")
        listed = []
        for digest, f in sorted(found.items()):
            if not f["signed"]:
                print(f"SKIP {digest}: no verified signature under the vendor CAs {ca_ids} of shim "
                      f"{e['authenticode_sha256'][:16]}... ({[x['path'] for x in f['files']]})")
                continue
            sig = next(s for s in f["info"]["signatures"] if s["verified"] and s["signed_digest_matches"] and s["chain_to"])
            listed.append({"authenticode_sha256": digest, "files": f["files"], "signed_under": sorted(f["signed"]),
                           "signer": sig["signer"], "sbat": f["info"]["sbat"], "package_url": args.package_url,
                           "package_sha256": e.get("package_sha256", ""), "package_verified": args.verified,
                           "seen_in": list(args.seen_in or []), "logs": list(args.log or []), "retrieved": args.retrieved})
            print(f"ADD  MokManager {digest} with shim {e['authenticode_sha256'][:16]}... ({e['distro']} {e['release']} "
                  f"{e['package']} {e['version']}): signed under {', '.join(sorted(f['signed']))}  files: "
                  f"{', '.join(x['path'] for x in f['files'])}")
        if listed:
            e["mokmanager"] = listed
            added += len(listed)
    doc["updated"] = args.retrieved
    _write(path, doc)
    print(f"{added} MokManager build(s) recorded in {path}")


def verify_allowlist(path: Path, roots: list[Path] | None = None) -> list[str]:
    problems = []
    try:
        doc = _read(path)
    except ValueError as exc:
        return [f"loader rejects the file: {exc}"]
    if doc.get("format") != FORMAT:
        problems.append(f"format is {doc.get('format')!r}, expected {FORMAT}")
    problems += unknown_keys(doc, FORMAT)
    try:
        ShimAllowlist.load(path)
    except ValueError as exc:
        problems.append(f"loader rejects the file: {exc}")
    for e in doc.get("entries", []):
        if not e.get("microsoft_signed_under"):
            problems.append(f"{e.get('authenticode_sha256')}: no Microsoft signature recorded")
        for k in ("package_url", "package_sha256", "package_verified", "files", "sbat"):
            if not e.get(k):
                problems.append(f"{e.get('authenticode_sha256')}: missing {k}")
        ca_ids = set(shim_vendor_ca_ids(e))
        for m in e.get("mokmanager", []):
            if not m.get("signed_under") or not set(m["signed_under"]) <= ca_ids:
                problems.append(f"{e.get('authenticode_sha256')}: MokManager {m.get('authenticode_sha256')} signed_under "
                                f"{m.get('signed_under')} is not a vendor CA of this shim build ({sorted(ca_ids)})")
            for k in ("files", "sbat", "package_url", "package_verified"):
                if not m.get(k):
                    problems.append(f"{e.get('authenticode_sha256')}: MokManager {m.get('authenticode_sha256')} missing {k}")
            if "shim," not in m.get("sbat", ""):
                problems.append(f"{e.get('authenticode_sha256')}: MokManager {m.get('authenticode_sha256')} SBAT names "
                                "no 'shim' component")
    for root in roots or []:
        for e in doc.get("entries", []):
            for f in e["files"]:
                p = root / f["path"].lstrip("/")
                if p.exists():
                    data = p.read_bytes()
                    if hashlib.sha256(data).hexdigest() != f["sha256"]:
                        problems.append(f"{p}: file sha256 differs from the allowlist")
                    elif authenticode_digest(data).hex() != e["authenticode_sha256"]:
                        problems.append(f"{p}: Authenticode digest differs from the allowlist")
                    elif "pcr14_log" in e:                     # round 4b (M1): re-read the binary's MOK state table
                        try:
                            if shim_pcr14_log(data) != e["pcr14_log"]:
                                problems.append(f"{p}: PCR 14 log order {shim_pcr14_log(data)} differs from the "
                                                f"allowlist's pcr14_log {e['pcr14_log']}")
                        except ValueError as exc:
                            problems.append(f"{p}: pcr14_log listed, but the MOK state table cannot be read: {exc}")
            cas = {i: c for i, c in vendor_cas().items() if i in shim_vendor_ca_ids(e)}
            for m in e.get("mokmanager", []):
                for f in m.get("files", []):
                    p = root / f["path"].lstrip("/")
                    if not p.exists():
                        continue
                    data = p.read_bytes()
                    if hashlib.sha256(data).hexdigest() != f["sha256"]:
                        problems.append(f"{p}: MokManager file sha256 differs from the allowlist")
                    elif not is_mokmanager(data) or authenticode_digest(data).hex() != m["authenticode_sha256"]:
                        problems.append(f"{p}: not the listed MokManager image")
                    elif sorted(vendor_signed(describe_mokmanager(data, cas))) != sorted(m["signed_under"]):
                        problems.append(f"{p}: MokManager's verified signatures differ from the allowlist")
    return problems


# --- commands -----------------------------------------------------------------------------------------------------------

def cmd_authenticode(args) -> None:
    out = []
    for f in args.files:
        data = Path(f).read_bytes()
        out.append({"file": f, "file_sha256": hashlib.sha256(data).hexdigest(),
                    "authenticode_sha256": authenticode_digest(data).hex()})
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        for o in out:
            print(f"{o['authenticode_sha256']}  {o['file']}  (file sha256 {o['file_sha256']})")


def cmd_signatures(args) -> None:
    for f in args.files:
        info = describe_image(Path(f).read_bytes())
        print(f"{f}\n  authenticode sha256 {info['authenticode_sha256']}  file sha256 {info['file_sha256']}")
        for s in info["signatures"]:
            print(f"  signature{' (nested)' if s['nested'] else ''}: signer {s['signer']}\n"
                  f"    issued by {s['issuer']} -> chain_to={s['chain_to'] or '-'} verified={s['verified']} "
                  f"signed {s['signed_digest_alg']} digest matches the image: {s['signed_digest_matches']}"
                  + (f"\n    problems: {s['problems']}" if s["problems"] else ""))
        if "sbat" in info:
            print("  sbat: " + " | ".join(info["sbat"].splitlines()))
            for c in info["vendor_certs"]:
                print(f"  {info['vendor_form']}: {c['subject']} (owner {c['owner_guid']}, wellknown {c['wellknown_id']})")


def cmd_match_eventlog(args) -> None:
    from tgos.eventlog import tcg

    log = tcg.parse(Path(args.eventlog).read_bytes())
    digests = {authenticode_digest(Path(f).read_bytes()).hex(): f for f in args.files}
    allow = ShimAllowlist.load(Path(args.allowlist)) if Path(args.allowlist).exists() else None
    grubs = GrubAllowlist.load(Path(args.grub_allowlist))
    for e in log.by_pcr(4):
        d = e.digests.get("sha256", b"").hex()
        path = getattr(e.decoded, "device_path", "")
        build = allow.match(d) if allow else None
        grub = grubs.match(d)
        print(f"#{e.index:3} {e.type_name:34} {d}  {path}"
              + (f"\n      == {digests[d]}" if d in digests else "")
              + (f"\n      allowlisted: {build.label}" if build else "")
              + (f"\n      allowlisted GRUB: {grub.label}" if grub else ""))


def cmd_verify(args) -> None:
    problems = verify_allowlist(Path(args.allowlist), [Path(r) for r in args.root or []])
    with contextlib.suppress(ValueError):               # a problem already
        print(f"{len(_read(Path(args.allowlist)).get('entries', []))} allowlisted shim builds")
    for p in problems:
        print(f"PROBLEM: {p}")
    if problems:
        sys.exit(1)
    print("OK")


def lacks_fixes_problems(entry: dict, entries: list) -> list[str]:
    """E-381 (D-183): what is wrong with an entry's `lacks_fixes`, beyond the loader's form checks (measured.grub_flaws):
    each fix must name as `fixed_in` the version of another listed build of the same package, and that build must not
    itself be marked as lacking the same advisory. So the list always holds a build that a PC can move to."""
    try:
        flaws = grub_flaws(entry)
    except ValueError as exc:
        return [str(exc)]
    out = []
    for f in flaws:
        if f.fixed_in == entry.get("version"):
            out.append(f"lacks_fixes {f.advisory!r} names this build's own version {f.fixed_in!r} as the one with the fixes")
            continue
        fixed = [e for e in entries if isinstance(e, dict) and e.get("package") == entry.get("package")
                 and e.get("version") == f.fixed_in]
        if not fixed:
            out.append(f"lacks_fixes {f.advisory!r}: no listed {entry.get('package')} build has version {f.fixed_in!r}")
        elif all(any(g.advisory == f.advisory for g in _flaws_or_none(e)) for e in fixed):
            out.append(f"lacks_fixes {f.advisory!r}: the build {f.fixed_in!r} is marked as lacking the same fixes")
    return out


def _flaws_or_none(entry: dict):
    try:
        return grub_flaws(entry)
    except ValueError:
        return ()


def cmd_grub_lacks_fixes(args) -> None:
    path = Path(args.grub_allowlist)
    doc = _to_change(path, GRUB_ALLOWLIST_FORMAT)
    digests = {d.lower() for d in args.digest}
    targets = [e for e in doc.get("entries", []) if e.get("authenticode_sha256") in digests]
    unknown = sorted(digests - {e.get("authenticode_sha256") for e in targets})
    if unknown:
        sys.exit(f"not in {path}: {', '.join(unknown)}")
    for e in targets:
        try:
            grub_flaws(e)
        except ValueError as exc:
            sys.exit(f"{e['authenticode_sha256']}: its lacks_fixes is malformed already ({exc}); correct it by hand first")
    item = {"advisory": args.advisory, "fixed_in": args.fixed_in, "published": args.published, "cves": list(args.cve),
            "source": args.source}
    for e in targets:
        e["lacks_fixes"] = [f for f in e.get("lacks_fixes", []) if f.get("advisory") != args.advisory] + [item]
        problems = lacks_fixes_problems(e, doc["entries"])
        if problems:
            sys.exit(f"{e['authenticode_sha256']}: " + "; ".join(problems))
        print(f"MARK {e['authenticode_sha256']}  {e.get('package')} {e.get('version')} lacks the fixes of {args.advisory} "
              f"({len(args.cve)} CVEs, published {args.published}, fixed in {args.fixed_in})")
    _write(path, doc)
    print(f"{len(targets)} GRUB build(s) marked in {path}")


def cmd_grub_refuse(args) -> None:
    path = Path(args.grub_allowlist)
    doc = _to_change(path, GRUB_ALLOWLIST_FORMAT)
    since = dt.date.fromisoformat(args.stable_since)
    first = dt.date.fromisoformat(args.first_day) if args.first_day else since + dt.timedelta(days=GRACE_DAYS)
    refused = parse_refusal({"from": first.isoformat(), "release": args.release, "stable_since": since.isoformat()}).as_dict()
    digests = {d.lower() for d in args.digest or []}
    targets = [e for e in doc.get("entries", []) if (e.get("authenticode_sha256") in digests if digests else e.get("lacks_fixes"))]
    unknown = sorted(digests - {e.get("authenticode_sha256") for e in targets})
    if unknown or not targets:
        sys.exit(f"not in {path}: {', '.join(unknown)}" if unknown else f"no build of {path} lacks a fix")
    for e in targets:
        problems = lacks_fixes_problems(e, doc["entries"]) if e.get("lacks_fixes") else ["it lacks no fix that the list records"]
        if problems:
            sys.exit(f"{e['authenticode_sha256']}: " + "; ".join(problems))
        e["refusal"] = refused
        print(f"REFUSE {e['authenticode_sha256']}  {e.get('package')} {e.get('version')} from {first} on")
    _write(path, doc)
    print(f"{len(targets)} GRUB build(s) in {path}: {refused}")


def cmd_verify_grub(args) -> None:
    problems = verify_grub_allowlist(Path(args.grub_allowlist), [Path(r) for r in args.root or []])
    with contextlib.suppress(ValueError):               # a problem already
        print(f"{len(_read_grub(Path(args.grub_allowlist)).get('entries', []))} allowlisted GRUB builds")
    for p in problems:
        print(f"PROBLEM: {p}")
    if problems:
        sys.exit(1)
    print("OK")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("authenticode"); s.add_argument("files", nargs="+"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_authenticode)
    s = sub.add_parser("signatures"); s.add_argument("files", nargs="+"); s.set_defaults(fn=cmd_signatures)
    s = sub.add_parser("match-eventlog"); s.add_argument("eventlog"); s.add_argument("files", nargs="*")
    s.add_argument("--allowlist", default=str(DEFAULT_SHIM_ALLOWLIST))
    s.add_argument("--grub-allowlist", default=str(DEFAULT_GRUB_ALLOWLIST)); s.set_defaults(fn=cmd_match_eventlog)
    s = sub.add_parser("add-grub"); s.add_argument("root")
    for a in ("--distro", "--release", "--package", "--version", "--package-url", "--package-sha256", "--verified"):
        s.add_argument(a, required=True)
    s.add_argument("--seen-in", action="append"); s.add_argument("--log", action="append")
    s.add_argument("--grub-allowlist", default=str(DEFAULT_GRUB_ALLOWLIST))
    s.add_argument("--retrieved", default=f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d}")
    s.set_defaults(fn=cmd_add_grub)
    s = sub.add_parser("verify-grub"); s.add_argument("--grub-allowlist", default=str(DEFAULT_GRUB_ALLOWLIST))
    s.add_argument("--root", action="append"); s.set_defaults(fn=cmd_verify_grub)
    s = sub.add_parser("grub-lacks-fixes")
    s.add_argument("--digest", action="append", required=True); s.add_argument("--cve", action="append", required=True)
    for a in ("--advisory", "--fixed-in", "--published", "--source"):
        s.add_argument(a, required=True)
    s.add_argument("--grub-allowlist", default=str(DEFAULT_GRUB_ALLOWLIST)); s.set_defaults(fn=cmd_grub_lacks_fixes)
    s = sub.add_parser("grub-refuse"); s.add_argument("--digest", action="append")
    s.add_argument("--release", required=True); s.add_argument("--stable-since", required=True)
    s.add_argument("--from", dest="first_day")
    s.add_argument("--grub-allowlist", default=str(DEFAULT_GRUB_ALLOWLIST)); s.set_defaults(fn=cmd_grub_refuse)
    s = sub.add_parser("add-mokmanager"); s.add_argument("root")
    for a in ("--package-url", "--verified"):
        s.add_argument(a, required=True)
    s.add_argument("--seen-in", action="append"); s.add_argument("--log", action="append")
    s.add_argument("--allowlist", default=str(DEFAULT_SHIM_ALLOWLIST))
    s.add_argument("--retrieved", default=f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d}")
    s.set_defaults(fn=cmd_add_mokmanager)
    s = sub.add_parser("add-package"); s.add_argument("root")
    for a in ("--distro", "--release", "--package", "--version", "--package-url", "--package-sha256", "--verified"):
        s.add_argument(a, required=True)
    s.add_argument("--log", action="append"); s.add_argument("--allowlist", default=str(DEFAULT_SHIM_ALLOWLIST))
    s.add_argument("--retrieved", default=f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d}")
    s.set_defaults(fn=cmd_add_package)
    s = sub.add_parser("verify"); s.add_argument("--allowlist", default=str(DEFAULT_SHIM_ALLOWLIST))
    s.add_argument("--root", action="append"); s.set_defaults(fn=cmd_verify)
    s = sub.add_parser("add-pcr14"); s.add_argument("--root", action="append", required=True)
    s.add_argument("--allowlist", default=str(DEFAULT_SHIM_ALLOWLIST))
    s.add_argument("--retrieved", default=f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d}")
    s.set_defaults(fn=cmd_add_pcr14)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
