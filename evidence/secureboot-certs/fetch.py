#!/usr/bin/env python3
"""Fetch Microsoft's seven Secure Boot certificates from two sources and compare them with the table in src/tgos/status/sbcerts.py and the
copies in tests/fixtures/secureboot-certs/. Read-only; prints one line per certificate and source.

    python3 -I evidence/secureboot-certs/fetch.py [REPOSITORY]

First source: Microsoft's PKI repository (www.microsoft.com/pkiops/certs, the files that Microsoft's key-management guidance links).
Second source: microsoft/secureboot_objects at a fixed commit, PreSignedObjects/{KEK,DB}/Certificates."""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

REPO = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2])
sys.path.insert(0, str(REPO / "src"))
from tgos.status.sbcerts import CERTS  # noqa: E402

PKI = "https://www.microsoft.com/pkiops/certs/"
COMMIT = "81b51ff1a4bcbba9f61464df6c2d9413b86f687d"      # the commit that data/wellknown-keys/ used as its second source
OBJECTS = f"https://raw.githubusercontent.com/microsoft/secureboot_objects/{COMMIT}/PreSignedObjects/"
FILES = {   # id: (file in Microsoft's PKI repository, path in secureboot_objects)
    "kek-2011": ("MicCorKEKCA2011_2011-06-24.crt", "KEK/Certificates/MicCorKEKCA2011_2011-06-24.der"),
    "kek-2023": ("microsoft%20corporation%20kek%202k%20ca%202023.crt", "KEK/Certificates/microsoft%20corporation%20kek%202k%20ca%202023.der"),
    "windows-2011": ("MicWinProPCA2011_2011-10-19.crt", "DB/Certificates/MicWinProPCA2011_2011-10-19.der"),
    "windows-2023": ("windows%20uefi%20ca%202023.crt", "DB/Certificates/windows%20uefi%20ca%202023.der"),
    "uefi-2011": ("MicCorUEFCA2011_2011-06-27.crt", "DB/Certificates/MicCorUEFCA2011_2011-06-27.der"),
    "uefi-2023": ("microsoft%20uefi%20ca%202023.crt", "DB/Certificates/microsoft%20uefi%20ca%202023.der"),
    "option-rom-2023": ("microsoft%20option%20rom%20uefi%20ca%202023.crt", "DB/Certificates/microsoft%20option%20rom%20uefi%20ca%202023.der"),
}


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:       # noqa: S310 - fixed https URLs
        return r.read()


def main() -> int:
    bad = 0
    for c in CERTS:
        pki, objects = FILES[c.id]
        fixture = (REPO / "tests/fixtures/secureboot-certs" / f"{c.id}.der").read_bytes()
        for source, data in (("pki", get(PKI + pki)), ("secureboot_objects", get(OBJECTS + objects)), ("fixture", fixture)):
            digest = hashlib.sha256(data).hexdigest()
            same = digest == c.cert_sha256
            bad += not same
            print(f"{c.id:16} {source:18} {len(data):5} bytes sha256 {digest} {'= table' if same else 'DIFFERS FROM THE TABLE'}")
    print(f"{len(CERTS) * 3 - bad} of {len(CERTS) * 3} equal to the table")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
