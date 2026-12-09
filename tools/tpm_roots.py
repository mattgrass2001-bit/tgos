#!/usr/bin/env python3
"""Maintain data/tpm-roots: physical TPM manufacturer roots + intermediates for EK certificate validation.

  tpm_roots.py import-trustedtpm TrustedTpm.cab --sha256 PIN [--signature-note TEXT] [--include-microsoft-intermediates]
  tpm_roots.py list

Source: Microsoft's TrustedTpm package (https://go.microsoft.com/fwlink/?linkid=2097925), the curated TPM
manufacturer CA set Windows uses for TPM key attestation. The CAB must match the pinned SHA-256 (record the
Authenticode check you performed with --signature-note). Requires `cabextract`. Files that do not parse even
leniently are skipped and listed in the index (never trusted silently).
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


def cmd_import(args) -> None:
    cab = Path(args.cab)
    digest = hashlib.sha256(cab.read_bytes()).hexdigest()
    if digest != args.sha256.lower():
        sys.exit(f"refusing: {cab} sha256 {digest} != pinned {args.sha256}")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["cabextract", "-q", "-d", tmp, str(cab)], check=True)
        root = Path(tmp)
        version = (root / "version.txt").read_text(errors="replace").splitlines()
        updated = next((line.strip() for line in version[1:4] if re.search(r"\d{4}", line)), "")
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


def cmd_list(_args) -> None:
    idx = json.loads((DATA / "index.json").read_text())
    by = {}
    for e in idx["files"]:
        by.setdefault((e["vendor"], e["kind"]), 0)
        by[(e["vendor"], e["kind"])] += 1
    for (v, k), n in sorted(by.items()):
        print(f"{v:10} {k:13} {n}")
    print(f"skipped: {len(idx['skipped_unparsable'])}; source sha256 {idx['source']['sha256']}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("import-trustedtpm"); s.add_argument("cab"); s.add_argument("--sha256", required=True)
    s.add_argument("--signature-note", default="not recorded"); s.add_argument("--include-microsoft-intermediates", action="store_true")
    s.set_defaults(fn=cmd_import)
    s = sub.add_parser("list"); s.set_defaults(fn=cmd_list)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
