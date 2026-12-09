#!/usr/bin/env python3
"""Maintain data/wellknown-keys: add certificates with provenance and SPKI pins.

  wellknown_keys.py list
  wellknown_keys.py describe CERT... [--json]                # subject, validity, CA flag, SPKI and certificate SHA-256
  wellknown_keys.py verify                                   # recompute every pin, check Epic owner coverage
  wellknown_keys.py report                                   # Markdown provenance table for evidence/keys/provenance.md
  wellknown_keys.py from-eventlog EVENTLOG.bin [--out DIR]   # certs seen in PCR 7 authorities and db
  wellknown_keys.py from-siglist FILE [--efivarfs]           # certs in an EFI_SIGNATURE_LIST blob (MokListRT, db)
  wellknown_keys.py from-shim SHIM.efi [--out DIR] [--json]  # vendor_cert / vendor_db / vendor_dbx built into a shim
  wellknown_keys.py add CERT --id ID --name NAME --source TEXT [--owner EPIC_OWNER] [--epic-entry TEXT] [--vendor ORG]
                    [--role ROLE ...] [--not-epic] [--pending-epic-confirmation] [--second-source TEXT ...]
                    [--note TEXT ...] [--source-url URL ...] [--provenance-json FILE] [--retrieved YYYY-MM-DD]
                    [--leaf-authority-reason TEXT]

CERT may be PEM or DER. The index pins SHA-256(SubjectPublicKeyInfo) -- tgos refuses to load a file whose SPKI does
not match -- and records SHA-256(certificate DER) for provenance. Only certification authorities are accepted by
`add`; a non-CA (leaf) certificate needs --leaf-authority-reason explaining why it appears as a PCR 7 authority
(e.g. a self-signed MOK that signs kernels directly).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402

from tgos.eventlog import tcg, uefi  # noqa: E402
from tgos.policy.wellknown import DEFAULT_DIR, WellKnownKeys, spki_sha256  # noqa: E402

FORMAT = "tgos-wellknown-keys/1"
# index.json "semantics.roles"; tgos.policy.wellknown decides SB-2/SB-3/K-1 treatment from these.
KNOWN_ROLES = {"shim-vendor", "mok", "db", "kernel-signer", "module-signer", "option-rom", "shim-vendor-db"}


def load_cert(path: Path) -> x509.Certificate:
    data = path.read_bytes()
    return x509.load_pem_x509_certificate(data) if b"-----BEGIN" in data else x509.load_der_x509_certificate(data)


def cert_sha256(cert: x509.Certificate) -> str:
    return hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()


def is_ca(cert: x509.Certificate) -> bool:
    try:
        return bool(cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
    except x509.ExtensionNotFound:
        return False


def cert_info(cert: x509.Certificate) -> dict:
    return {"subject": cert.subject.rfc4514_string(), "issuer": cert.issuer.rfc4514_string(),
            "serial": format(cert.serial_number, "x"), "not_before": f"{cert.not_valid_before_utc:%Y-%m-%d}",
            "not_after": f"{cert.not_valid_after_utc:%Y-%m-%d}", "self_signed": cert.subject == cert.issuer,
            "ca": is_ca(cert), "key": _key_desc(cert), "spki_sha256": spki_sha256(cert), "cert_sha256": cert_sha256(cert)}


def _key_desc(cert: x509.Certificate) -> str:
    k = cert.public_key()
    size = getattr(k, "key_size", None)
    return f"{type(k).__name__.replace('_', '').replace('PublicKey', '')}{'-' + str(size) if size else ''}"


def describe(cert: x509.Certificate, where: str) -> None:
    i = cert_info(cert)
    print(f"{where}\n  subject: {i['subject']}\n  issuer:  {i['issuer']}\n  serial:  {i['serial']}\n"
          f"  valid: {i['not_before']} .. {i['not_after']}  key: {i['key']}  CA: {i['ca']}  self-signed: {i['self_signed']}\n"
          f"  spki-sha256: {i['spki_sha256']}\n  cert-sha256: {i['cert_sha256']}")


def _safe_name(cert: x509.Certificate) -> str:
    cns = cert.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
    ous = cert.subject.get_attributes_for_oid(x509.NameOID.ORGANIZATIONAL_UNIT_NAME)
    label = cns[0].value if cns else (ous[0].value if ous else cert_sha256(cert)[:16])
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(label)).strip("_") + "-" + cert_sha256(cert)[:8]


# --- shim .vendor_cert parsing ---------------------------------------------------------------------------------------

def pe_sections(data: bytes) -> dict[str, bytes]:
    """Return {section name: raw bytes} for a PE/COFF image, resolving long ('/N') names via the COFF string table."""
    if data[:2] != b"MZ":
        raise ValueError("not a PE image (no MZ header)")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("not a PE image (no PE signature)")
    nsec, = struct.unpack_from("<H", data, pe + 6)
    symptr, nsym = struct.unpack_from("<II", data, pe + 12)
    optsize, = struct.unpack_from("<H", data, pe + 20)
    strtab = symptr + 18 * nsym if symptr else None
    table = pe + 24 + optsize
    out: dict[str, bytes] = {}
    for i in range(nsec):
        raw_name, vsize, _vaddr, rsize, rptr = struct.unpack_from("<8sIIII", data, table + 40 * i)
        name = raw_name.rstrip(b"\0").decode("ascii", "replace")
        if name.startswith("/") and name[1:].isdigit() and strtab is not None:
            start = strtab + int(name[1:])
            name = data[start:data.index(b"\0", start)].decode("ascii", "replace")
        size = min(vsize, rsize) if vsize else rsize
        if rptr + size > len(data):
            raise ValueError(f"section {name} extends beyond the file")
        out[name] = data[rptr:rptr + size]
    return out


def shim_vendor_certs(data: bytes) -> dict:
    """Parse shim's .vendor_cert section (struct cert_table: authorized size, deauthorized size, offsets).

    The authorized blob is either one DER certificate (VENDOR_CERT_FILE -> 'vendor_cert') or an EFI_SIGNATURE_LIST
    database (VENDOR_DB_FILE -> 'vendor_db'); the deauthorized blob is the built-in vendor_dbx.
    """
    secs = pe_sections(data)
    sec = secs.get(".vendor_cert")
    if sec is None:
        cands = [n for n in secs if n.startswith(".vendor_")]
        if not cands:
            raise ValueError("no .vendor_cert section (not a shim?)")
        sec = secs[cands[0]]
    auth_size, deauth_size, auth_off, deauth_off = struct.unpack_from("<IIII", sec, 0)
    if auth_off + auth_size > len(sec) or deauth_off + deauth_size > len(sec):
        raise ValueError("cert_table offsets exceed the .vendor_cert section")
    auth, deauth = sec[auth_off:auth_off + auth_size], sec[deauth_off:deauth_off + deauth_size]
    result: dict = {"form": None, "certs": [], "hashes": [], "dbx_certs": [], "dbx_hashes": 0,
                    "sbat": secs.get(".sbat", b"").rstrip(b"\0").decode("utf-8", "replace")}
    if auth[:1] == b"\x30":
        result["form"] = "vendor_cert"
        result["certs"].append({"owner": None, "der": bytes(auth)})
    elif auth:
        result["form"] = "vendor_db"
        for sl in uefi.parse_signature_lists(auth):
            for e in sl.entries:
                if sl.type == "x509":
                    result["certs"].append({"owner": e.owner, "der": e.data})
                else:
                    result["hashes"].append({"type": sl.type, "owner": e.owner, "hex": e.data.hex()})
    if deauth:
        for sl in uefi.parse_signature_lists(deauth):
            for e in sl.entries:
                if sl.type == "x509":
                    result["dbx_certs"].append({"owner": e.owner, "der": e.data})
                else:
                    result["dbx_hashes"] += 1
    return result


def cmd_from_shim(args) -> None:
    data = Path(args.file).read_bytes()
    info = shim_vendor_certs(data)
    out = Path(args.out) if args.out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    js = {"file": args.file, "sha256": hashlib.sha256(data).hexdigest(), "form": info["form"],
          "sbat": info["sbat"], "authorized": [], "deauthorized_certs": [], "deauthorized_hash_count": info["dbx_hashes"],
          "authorized_hash_count": len(info["hashes"])}
    for kind, items in (("authorized", info["certs"]), ("deauthorized_certs", info["dbx_certs"])):
        for it in items:
            cert = x509.load_der_x509_certificate(it["der"])
            entry = cert_info(cert) | {"owner_guid": it["owner"]}
            js[kind].append(entry)
            if out:
                sub = out if kind == "authorized" else out / "vendor_dbx"
                sub.mkdir(parents=True, exist_ok=True)
                (sub / f"{_safe_name(cert)}.der").write_bytes(it["der"])
    if args.json:
        print(json.dumps(js, indent=2))
        return
    print(f"shim sha256={js['sha256']}  .vendor_cert form: {info['form']}")
    for line in info["sbat"].splitlines():
        print(f"  sbat: {line}")
    for i, it in enumerate(info["certs"]):
        describe(x509.load_der_x509_certificate(it["der"]),
                 f"[{info['form']} #{i}]" + (f" owner {it['owner']}" if it["owner"] else ""))
    if info["hashes"]:
        print(f"[vendor_db] {len(info['hashes'])} hash entries")
    print(f"[vendor_dbx] {len(info['dbx_certs'])} certificates, {info['dbx_hashes']} hashes")
    for it in info["dbx_certs"]:
        c = x509.load_der_x509_certificate(it["der"])
        print(f"  revoked cert: {c.subject.rfc4514_string()}  spki-sha256 {spki_sha256(c)}")


# --- event log / signature lists -----------------------------------------------------------------------------------

def cmd_from_eventlog(args) -> None:
    log = tcg.parse(Path(args.file).read_bytes())
    out = Path(args.out) if args.out else None
    for ev in log.by_pcr(7):
        if not isinstance(ev.decoded, uefi.VariableData):
            continue
        v = ev.decoded
        certs = []
        if ev.type == tcg.EV_EFI_VARIABLE_AUTHORITY and v.name != "SbatLevel":
            payload = bytes(v.data)
            # shim measures a raw DER vendor certificate under the name "Shim"; everything else is EFI_SIGNATURE_DATA
            der = payload if payload[:1] == b"\x30" and v.name == "Shim" else uefi.parse_signature_data(payload).data
            certs.append((f"authority {v.name}", der))
        elif ev.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and v.name in ("db", "KEK", "PK"):
            for sl in uefi.parse_signature_lists(v.data):
                certs += [(f"{v.name} entry", e.data) for e in sl.entries if sl.type == "x509"]
        for where, der in certs:
            cert = x509.load_der_x509_certificate(der)
            describe(cert, where)
            if out:
                out.mkdir(parents=True, exist_ok=True)
                (out / f"{_safe_name(cert)}.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def cmd_from_siglist(args) -> None:
    raw = Path(args.file).read_bytes()
    if args.efivarfs:
        raw = raw[4:]
    for sl in uefi.parse_signature_lists(raw):
        for e in sl.entries:
            if sl.type == "x509":
                describe(x509.load_der_x509_certificate(e.data), f"x509 (owner {e.owner})")
            else:
                print(f"{sl.type} entry, owner {e.owner}: {e.data.hex()}")


# --- index maintenance ---------------------------------------------------------------------------------------------

def _read_index(d: Path) -> dict:
    p = d / "index.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"format": FORMAT, "keys": []}


def _write_index(d: Path, index: dict) -> None:
    # ASCII-only JSON (non-ASCII escaped) so every reader decodes it identically regardless of locale
    (d / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=True) + "\n", encoding="ascii", newline="\n")


class AddError(ValueError):
    pass


def add_entry(d: Path, cert: x509.Certificate, *, id: str, name: str, source: str, owner: str | None = None,
              epic_listed: bool = True, epic_entry: str | None = None, pending_epic_confirmation: bool = False,
              vendor: str | None = None, roles: list[str] | None = None, source_urls: list[str] | None = None,
              second_source: list[str] | None = None, notes: list[str] | None = None,
              provenance: list[dict] | None = None, retrieved: str | None = None,
              leaf_authority_reason: str | None = None) -> dict:
    """Add (or replace, by id) one certificate in the index at d and write its PEM file. Returns the entry.

    Backward compatible with tgos.policy.wellknown: id/name/file/spki_sha256/subject/epic_listed/epic_list_entry/
    roles/source keep their meaning; every other field is additional metadata the loader ignores.
    """
    d.mkdir(parents=True, exist_ok=True)
    index = _read_index(d)
    info = cert_info(cert)
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", id):
        raise AddError(f"invalid id {id!r} (lower-case letters, digits, '.', '-')")
    if not info["ca"] and not leaf_authority_reason:
        raise AddError(f"{info['subject']} is not a CA certificate. Leaf signing certificates are only added when they "
                       "appear as authorities in PCR 7 (give a leaf_authority_reason explaining why).")
    owners = index.get("epic_list", {}).get("owners")
    if epic_listed:
        owner = owner or epic_entry or name
        if owners and owner not in owners:
            raise AddError(f"owner {owner!r} is not one of the Epic list owners in index.json: {owners}")
    else:
        owner = None
        if pending_epic_confirmation:
            raise AddError("pending_epic_confirmation only applies to keys counted as Epic-listed")
    for other in index["keys"]:
        if other["id"] != id and other["spki_sha256"] == info["spki_sha256"]:
            raise AddError(f"the same key is already listed as {other['id']}")
    fname = f"{id}.pem"
    (d / fname).write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    entry = {"id": id, "name": name, "file": fname, "spki_sha256": info["spki_sha256"],
             "cert_sha256": info["cert_sha256"], "subject": info["subject"], "issuer": info["issuer"],
             "serial": info["serial"], "not_before": info["not_before"], "not_after": info["not_after"],
             "key": info["key"], "ca": info["ca"], "vendor": vendor or "",
             "epic_listed": bool(epic_listed), "owner": owner,
             "epic_list_entry": (epic_entry or owner) if epic_listed else "",
             "pending_epic_confirmation": bool(pending_epic_confirmation),
             "roles": list(roles or []), "source": source, "source_urls": list(source_urls or []),
             "second_source": list(second_source or []), "notes": list(notes or []),
             "retrieved": retrieved or f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d}"}
    if leaf_authority_reason:
        entry["notes"].append(f"Leaf (non-CA) certificate kept on purpose: {leaf_authority_reason}")
    if provenance:
        entry["provenance"] = provenance
    index["keys"] = [k for k in index["keys"] if k["id"] != id] + [entry]
    _write_index(d, index)
    return entry


def cmd_add(args) -> None:
    try:
        entry = add_entry(
            Path(args.dir), load_cert(Path(args.cert)), id=args.id, name=args.name, source=args.source,
            owner=args.owner, epic_listed=not args.not_epic, epic_entry=args.epic_entry,
            pending_epic_confirmation=args.pending_epic_confirmation, vendor=args.vendor, roles=args.role,
            source_urls=args.source_url, second_source=args.second_source, notes=args.note,
            provenance=json.loads(Path(args.provenance_json).read_text()) if args.provenance_json else None,
            retrieved=args.retrieved, leaf_authority_reason=args.leaf_authority_reason)
    except AddError as e:
        sys.exit(str(e))
    print(f"added {entry['id']}: {entry['subject']} spki={entry['spki_sha256']}")


def verify_index(d: Path) -> list[str]:
    """Return a list of problems (empty = index consistent). Loading through WellKnownKeys enforces the SPKI pins."""
    problems: list[str] = []
    index = _read_index(d)
    wk = WellKnownKeys.load(d)  # raises on any SPKI mismatch
    by_id = {k.id: k for k in wk.keys}
    for e in index["keys"]:
        k = by_id[e["id"]]
        if e.get("cert_sha256") and e["cert_sha256"] != k.cert_sha256:
            problems.append(f"{e['id']}: cert_sha256 {k.cert_sha256} != pinned {e['cert_sha256']}")
        if e.get("subject") and e["subject"] != k.subject:
            problems.append(f"{e['id']}: subject differs from the certificate")
        if e.get("pending_epic_confirmation") and not e.get("epic_listed"):
            problems.append(f"{e['id']}: pending_epic_confirmation set on a key that is not counted as Epic-listed")
        if not e.get("epic_listed") and e.get("owner"):
            problems.append(f"{e['id']}: not Epic-listed but has an Epic owner")
        roles = set(e.get("roles", []))
        if roles - KNOWN_ROLES:
            problems.append(f"{e['id']}: unknown role(s) {sorted(roles - KNOWN_ROLES)} (policy only understands {sorted(KNOWN_ROLES)})")
        # Roles the policy never counts as boot authorities must not be Epic-listed (review policy-7/policy-9).
        if e.get("epic_listed") and roles & {"shim-vendor-db", "option-rom"}:
            problems.append(f"{e['id']}: Epic-listed key with a non-boot role {sorted(roles & {'shim-vendor-db', 'option-rom'})}")
    if len(by_id) != len(index["keys"]):
        problems.append("duplicate ids")
    spkis = [e["spki_sha256"] for e in index["keys"]]
    if len(set(spkis)) != len(spkis):
        problems.append("the same key (SPKI) is listed twice")
    owners = index.get("epic_list", {}).get("owners", [])
    for e in index["keys"]:
        if e.get("epic_listed") and owners and e.get("owner") not in owners:
            problems.append(f"{e['id']}: owner {e.get('owner')!r} is not an Epic list owner")
    for owner in owners:
        if not any(e.get("epic_listed") and e.get("owner") == owner for e in index["keys"]):
            problems.append(f"Epic list owner not covered: {owner}")
    for x in index.get("excluded", []):
        if x.get("spki_sha256") in spkis:
            problems.append(f"excluded certificate {x.get('subject')} is also listed as a key")
    return problems


def cmd_verify(args) -> None:
    d = Path(args.dir)
    problems = verify_index(d)
    index = _read_index(d)
    print(f"{len(index['keys'])} keys, {len(index.get('epic_list', {}).get('owners', []))} Epic owners")
    for p in problems:
        print(f"PROBLEM: {p}")
    if problems:
        sys.exit(1)
    print("OK: every SPKI and certificate pin matches; every Epic-listed owner is covered")


def cmd_describe(args) -> None:
    for f in args.certs:
        cert = load_cert(Path(f))
        if args.json:
            print(json.dumps(cert_info(cert) | {"file": f}, indent=2))
        else:
            describe(cert, f)


def cmd_list(args) -> None:
    idx = _read_index(Path(args.dir))
    for k in idx["keys"]:
        flag = "pending" if k.get("pending_epic_confirmation") else ("epic" if k["epic_listed"] else "-")
        print(f"{k['id']:40} {flag:8} {k['spki_sha256'][:16]}...  {k['subject']}")


def _md(v) -> str:
    return str(v).replace("|", "/").replace("\n", " ")


def cmd_report(args) -> None:
    """Markdown rendering of the index (used for evidence/keys/provenance.md)."""
    idx = _read_index(Path(args.dir))
    print("| Key (id) | Epic owner | Subject CN | SPKI SHA-256 | Certificate SHA-256 | Validity |\n|---|---|---|---|---|---|")
    for k in idx["keys"]:
        owner = (k.get("owner") or "not on Epic's list") + (" (pending Epic confirmation)" if k.get("pending_epic_confirmation") else "")
        cn = next((p.split("=", 1)[1] for p in re.split(r"(?<!\\),", k["subject"]) if p.startswith("CN=")), k["subject"])
        print(f"| `{k['id']}` | {_md(owner)} | {_md(cn)} | `{k['spki_sha256']}` | `{k.get('cert_sha256', '')}` | "
              f"{k.get('not_before', '?')} .. {k.get('not_after', '?')} |")
    for k in idx["keys"]:
        print(f"\n### {k['name']} (`{k['id']}`)\n")
        rows = [("Epic owner", (k.get("owner") or "-- (not on Epic's list; recognised in reports, NOT counted as well-known)") +
                 (" -- **counted, but inclusion pending Epic confirmation**" if k.get("pending_epic_confirmation") else "")),
                ("Vendor", k.get("vendor", "")), ("Subject", f"`{k['subject']}`"), ("Issuer", f"`{k.get('issuer', '')}`"),
                ("Serial", f"`{k.get('serial', '')}`"),
                ("Validity (UTC)", f"{k.get('not_before', '?')} .. {k.get('not_after', '?')}"),
                ("Key / CA flag", f"{k.get('key', '?')} / CA={k.get('ca', '?')}"),
                ("SPKI SHA-256 (pin)", f"`{k['spki_sha256']}`"), ("Certificate SHA-256", f"`{k.get('cert_sha256', '')}`"),
                ("Roles", ", ".join(k.get("roles", []))), ("Primary source", k.get("source", "")),
                ("Second source", "<br>".join(k.get("second_source", []))), ("Retrieved", k.get("retrieved", ""))]
        print("| Field | Value |\n|---|---|")
        for a, b in rows:
            print(f"| {a} | {_md(b)} |")
        for p in k.get("provenance", []):
            print(f"\n- **{p.get('what', '')}**: {p.get('detail', '')}")
            for u in p.get("urls", []):
                print(f"  - `{u}`")
        if k.get("notes"):
            print("\nNotes:")
            for n in k["notes"]:
                print(f"- {n}")
    if idx.get("excluded"):
        print("\n### Certificates deliberately NOT in the index\n")
        print("| Subject | SPKI SHA-256 | Certificate SHA-256 | Why excluded |\n|---|---|---|---|")
        for x in idx["excluded"]:
            print(f"| `{_md(x.get('subject', ''))}` | `{x.get('spki_sha256', '-')}` | `{x.get('cert_sha256', '-')}` | {_md(x.get('reason', ''))} |")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dir", default=str(DEFAULT_DIR))
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("from-eventlog"); s.add_argument("file"); s.add_argument("--out"); s.set_defaults(fn=cmd_from_eventlog)
    s = sub.add_parser("from-siglist"); s.add_argument("file"); s.add_argument("--efivarfs", action="store_true"); s.set_defaults(fn=cmd_from_siglist)
    s = sub.add_parser("from-shim"); s.add_argument("file"); s.add_argument("--out"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_from_shim)
    s = sub.add_parser("add"); s.add_argument("cert"); s.add_argument("--id", required=True); s.add_argument("--name", required=True)
    s.add_argument("--source", required=True); s.add_argument("--epic-entry"); s.add_argument("--owner")
    s.add_argument("--vendor"); s.add_argument("--role", action="append"); s.add_argument("--not-epic", action="store_true")
    s.add_argument("--pending-epic-confirmation", action="store_true")
    s.add_argument("--second-source", action="append"); s.add_argument("--note", action="append")
    s.add_argument("--source-url", action="append"); s.add_argument("--provenance-json")
    s.add_argument("--retrieved"); s.add_argument("--leaf-authority-reason")
    s.set_defaults(fn=cmd_add)
    s = sub.add_parser("describe"); s.add_argument("certs", nargs="+"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_describe)
    s = sub.add_parser("list"); s.set_defaults(fn=cmd_list)
    s = sub.add_parser("verify"); s.set_defaults(fn=cmd_verify)
    s = sub.add_parser("report"); s.set_defaults(fn=cmd_report)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
