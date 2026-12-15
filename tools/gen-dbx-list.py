#!/usr/bin/env python3
"""Write src/tgos/status/dbxlist.py, the boot programs that Microsoft revoked in dbx for 64-bit x86 PCs, from Microsoft's own list.

    python3 -I tools/gen-dbx-list.py [--json FILE] [--check]

The list is PreSignedObjects/DBX/dbx_info_msft_latest.json in microsoft/secureboot_objects, at the commit in COMMIT; a copy is in
tests/fixtures/secureboot-dbx/, where tests/test_secure_boot_dbx.py checks the module against it. Without --json it is downloaded from
raw.githubusercontent.com. Its SHA-256 must be JSON_SHA256: a new list of Microsoft's needs a new commit and hash here, on
purpose, so that the data never changes unnoticed. --check exits with 1 when the module differs from what this would write.

The verdict uses the list too (D-078: a PCR 2 or PCR 4 measurement on it fails K-1). So a list that revokes a build that
data/reference/shim-allowlist.json or grub-allowlist.json allows (a shim, its MokManager, a GRUB) stops this tool, naming the
digest and the entry: a maintainer removes the entry from the allowlist on purpose, then runs this again."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

COMMIT = "81b51ff1a4bcbba9f61464df6c2d9413b86f687d"     # 2026-12-01; main was byte-identical on 2026-12-15
COMMIT_DATE = "2026-12-01"
PATH = "PreSignedObjects/DBX/dbx_info_msft_latest.json"
JSON_SHA256 = "029fbd1056a5b17c1ef8017ef452996a05ded37ad9dde24503e5a2a3cf9326da"
URL = f"https://raw.githubusercontent.com/microsoft/secureboot_objects/{COMMIT}/{PATH}"
OUT = Path(__file__).resolve().parents[1] / "src/tgos/status/dbxlist.py"
ALLOWLISTS = tuple(Path(__file__).resolve().parents[1] / "data/reference" / n for n in ("shim-allowlist.json", "grub-allowlist.json"))


DIGEST = re.compile(r"[0-9a-f]{64}")


def _digest(item, p, where: str) -> str:
    """The Authenticode SHA-256 of an allowlist entry or MokManager, in lower case. Anything else stops the tool with a
    message that names the file and the place (independent review RX-3: before, a traceback)."""
    h = item.get("authenticode_sha256") if isinstance(item, dict) else None
    if not isinstance(h, str) or not DIGEST.fullmatch(h.lower()):
        raise SystemExit(f"cannot read the allowlist {p}: {where} has no Authenticode SHA-256 "
                         "('authenticode_sha256', 64 hexadecimal digits)")
    return h.lower()


def allowlisted(paths=ALLOWLISTS) -> dict[str, str]:
    """Authenticode SHA-256 -> the allowlist entry that allows it: every shim, MokManager and GRUB build of `paths`. An
    allowlist that cannot be read whole stops the tool: a build it skipped could be revoked unnoticed."""
    out: dict[str, str] = {}
    for p in paths:
        try:
            entries = json.loads(Path(p).read_text(encoding="utf-8"))["entries"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise SystemExit(f"cannot read the allowlist {p}: {exc}") from None
        if not isinstance(entries, list):
            raise SystemExit(f"cannot read the allowlist {p}: 'entries' is not a list")
        for n, e in enumerate(entries):
            h = _digest(e, p, f"entry {n}")
            label = f"{Path(p).name}: {e.get('distro', '')} {e.get('release', '')} {e.get('package', '')} {e.get('version', '')}"
            out[h] = label
            mokmanagers = e.get("mokmanager") or []
            if not isinstance(mokmanagers, list):
                raise SystemExit(f"cannot read the allowlist {p}: entry {n}: 'mokmanager' is not a list")
            for k, m in enumerate(mokmanagers):
                out[_digest(m, p, f"entry {n}, MokManager {k}")] = f"{label} (its MokManager)"
    return out


def render(raw: bytes) -> str:
    if hashlib.sha256(raw).hexdigest() != JSON_SHA256:
        raise SystemExit(f"the list's SHA-256 is not {JSON_SHA256}: a new list needs a new COMMIT and JSON_SHA256 here")
    groups: dict[bool, dict[str, set[str]]] = {False: {}, True: {}}
    seen: set[str] = set()
    for e in json.loads(raw)["images"]["x64"]:
        h, d, optional = e["authenticodeHash"].lower(), e["dateOfAddition"], e.get("isOptional")
        if e.get("hashType") != "SHA256" or not re.fullmatch(r"[0-9a-f]{64}", h) or not re.fullmatch(r"\d{4}-\d\d-\d\d", d) \
                or optional not in (None, "true") or h in seen:
            raise SystemExit(f"unexpected entry: {e}")
        seen.add(h)
        groups[optional == "true"].setdefault(d, set()).add(h)
    allowed = allowlisted()
    clash = sorted(h for h in seen if h in allowed)
    if clash:
        raise SystemExit("Microsoft's list revokes builds that TGOS allows, and the verdict would refuse every boot through them (D-078): "
                         + "; ".join(f"{h} ({allowed[h]})" for h in clash)
                         + ". Remove each entry from its allowlist on purpose, then run this again.")
    lines = [
        '"""The boot programs that Microsoft revoked in dbx for 64-bit x86 PCs: their Authenticode SHA-256 by the date Microsoft added them.',
        "",
        "X64: the revocations that Microsoft's signed dbx updates for these PCs carry (PostSignedObjects/SignedByKEK2023/dbx_x64.efiauth2 holds",
        'exactly these). X64_OPTIONAL: the ones its list marks "isOptional" (Windows boot managers signed under Windows Production PCA 2011, which',
        "Microsoft revokes as a whole in its optional update, and three GRUB files); its signed updates leave them out.",
        "",
        "Used by tgos status, the dashboard and the Windows pre-check to compare this PC's dbx (sbcerts.py, D-081), and by the verdict too",
        "(D-078): a PCR 2 or PCR 4 measurement on either table fails K-1 (src/tgos/policy/measured.py DBX_REVOKED).",
        "",
        f"Generated by tools/gen-dbx-list.py from microsoft/secureboot_objects, {PATH}, commit {COMMIT} ({COMMIT_DATE}).",
        "That list is Copyright (C) Microsoft Corporation, under BSD-2-Clause-Patent (tests/fixtures/secureboot-dbx/License.txt).",
        'Do not edit: change the commit there and run it again."""',
        "",
        f'SOURCE = "https://github.com/microsoft/secureboot_objects/blob/{COMMIT}/{PATH}"',
        f'LIST_DATE = "{COMMIT_DATE}"     # the commit\'s date: the list as of that day',
    ]
    for name, optional in (("X64", False), ("X64_OPTIONAL", True)):
        lines.append(f"{name} = {{")
        for d in sorted(groups[optional]):
            lines.append(f'    "{d}": (')
            lines += [f'        "{h}",' for h in sorted(groups[optional][d])]
            lines.append("    ),")
        lines.append("}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", type=Path, help="Microsoft's list, already downloaded")
    ap.add_argument("--check", action="store_true", help="only compare with src/tgos/status/dbxlist.py")
    a = ap.parse_args()
    if a.json:
        raw = a.json.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=60) as r:       # noqa: S310 - a fixed https URL
            raw = r.read()
    text = render(raw)
    if a.check:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print(f"{OUT.name} is {'current' if same else 'NOT the list of ' + COMMIT}")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(OUT.parents[3])} ({text.count(chr(10))} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
