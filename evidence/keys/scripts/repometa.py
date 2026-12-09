#!/usr/bin/env python3
"""Parse distribution repository metadata. Standard library only; run as `python3 -I repometa.py ...`.

  repometa.py inrelease-hash INRELEASE PATH        -> "<algo> <digest> <size>" of PATH (SHA256 section, else SHA512)
  repometa.py deb-find PACKAGES NAME [ARCH]         -> one line per stanza: "<version> <arch> <filename> <algo> <digest> <size>"
  repometa.py repomd-data REPOMD.xml [TYPE]         -> "<href> <checksum-type> <checksum>" of the TYPE (primary) data
  repometa.py rpm-find PRIMARY NAME [ARCH]          -> one line per package: "<epoch:ver-rel> <arch> <href> <ctype> <csum> <size>"

PACKAGES / PRIMARY may be plain, .gz, .xz or .zst. Input is untrusted data that was already checksum- or
signature-verified by the caller where the repository format allows it.
"""
from __future__ import annotations

import gzip
import lzma
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def read_maybe_compressed(path: str) -> bytes:
    raw = Path(path).read_bytes()
    if raw[:2] == b"\x1f\x8b":
        return gzip.decompress(raw)
    if raw[:6] == b"\xfd7zXZ\x00":
        return lzma.decompress(raw)
    if raw[:4] == b"\x28\xb5\x2f\xfd":
        try:
            from compression import zstd  # Python >= 3.14
            return zstd.decompress(raw)
        except ImportError:
            return subprocess.run(["zstd", "-dc"], input=raw, capture_output=True, check=True).stdout
    return raw


def inrelease_hash(inrelease: str, want: str) -> None:
    found: dict[str, tuple[str, str]] = {}
    section = None
    for line in Path(inrelease).read_text(errors="replace").splitlines():
        if line and not line[0].isspace():
            section = line.split(":", 1)[0]
            continue
        if section in ("SHA256", "SHA512"):
            parts = line.split()
            if len(parts) == 3 and parts[2] == want:
                found[section] = (parts[0], parts[1])
    for algo in ("SHA256", "SHA512"):  # newer Ubuntu releases publish SHA512 only
        if algo in found:
            print(algo.lower(), *found[algo])
            return
    sys.exit(f"{want} not listed in the SHA256/SHA512 sections")


def deb_find(packages: str, name: str, arch: str | None) -> None:
    text = read_maybe_compressed(packages).decode("utf-8", "replace")
    found = 0
    for stanza in text.split("\n\n"):
        fields: dict[str, str] = {}
        for line in stanza.splitlines():
            if line and not line[0].isspace() and ":" in line:
                k, v = line.split(":", 1)
                fields[k] = v.strip()
        if fields.get("Package") != name or (arch and fields.get("Architecture") not in (arch, "all")):
            continue
        algo = "sha256" if fields.get("SHA256") else "sha512"
        print(fields.get("Version"), fields.get("Architecture"), fields.get("Filename"), algo,
              fields.get("SHA256") or fields.get("SHA512"), fields.get("Size"))
        found += 1
    if not found:
        sys.exit(f"package {name} not found")


NS = {"repo": "http://linux.duke.edu/metadata/repo", "c": "http://linux.duke.edu/metadata/common",
      "rpm": "http://linux.duke.edu/metadata/rpm"}


def repomd_data(repomd: str, dtype: str) -> None:
    root = ET.fromstring(Path(repomd).read_bytes())
    for d in root.findall("repo:data", NS):
        if d.get("type") == dtype:
            cs = d.find("repo:checksum", NS)
            print(d.find("repo:location", NS).get("href"), cs.get("type"), cs.text.strip())
            return
    sys.exit(f"no {dtype} data in repomd.xml")


def rpm_find(primary: str, name: str, arch: str | None) -> None:
    data = read_maybe_compressed(primary)
    found = 0
    for _, el in ET.iterparse(__import__("io").BytesIO(data), events=("end",)):
        if el.tag != "{%s}package" % NS["c"]:
            continue
        n = el.findtext("c:name", namespaces=NS)
        a = el.findtext("c:arch", namespaces=NS)
        if n == name and (not arch or a == arch):
            v = el.find("c:version", NS)
            cs = el.find("c:checksum", NS)
            size = el.find("c:size", NS).get("package")
            print(f"{v.get('epoch')}:{v.get('ver')}-{v.get('rel')}", a, el.find("c:location", NS).get("href"),
                  cs.get("type"), cs.text.strip(), size)
            found += 1
        el.clear()
    if not found:
        sys.exit(f"package {name} not found")


def main() -> None:
    cmd, *args = sys.argv[1:]
    if cmd == "inrelease-hash":
        inrelease_hash(*args)
    elif cmd == "deb-find":
        deb_find(args[0], args[1], args[2] if len(args) > 2 else None)
    elif cmd == "repomd-data":
        repomd_data(args[0], args[1] if len(args) > 1 else "primary")
    elif cmd == "rpm-find":
        rpm_find(args[0], args[1], args[2] if len(args) > 2 else None)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
