#!/usr/bin/env python3
"""release/tested-images.json: for every version that passed the whole release test in the lab, the digests of both images and the two keys that it ships.
GitHub signs exactly these images, and checks the signature with the keys of this version and of the one before it (.github/workflows/image.yml).

  tools/tested-images.py show VERSION NAME             print the digest (nothing if there is none)
  tools/tested-images.py keys VERSION                  print the keys that a PC with this version accepts, as JSON (nothing if the version is not listed)
  tools/tested-images.py before VERSION                print the version before it (nothing if there is none)
  tools/tested-images.py add VERSION NAME=DIGEST ...   record a version, with the keys in image/files (lab/release-all.sh does that after its last step)
  tools/tested-images.py shipped                       print the keys in image/files of this source, as JSON (for the builds of the developer branch, which are not recorded)
"""
import base64
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILE = REPO / "release" / "tested-images.json"
NAMES = ("tgos", "tgos-nvidia")


def shipped_keys() -> list[str]:
    """The public keys in the image, as policy.json takes them ("keyDatas")."""
    return [base64.b64encode((REPO / "image/files" / k.lstrip("/")).read_bytes()).decode() for k in json.loads((REPO / "data/update-source.json").read_text())["keys"]]


def number(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split("."))


def main(argv: list[str], file: Path = FILE) -> int:
    doc = json.loads(file.read_text()) if file.exists() else {}
    if len(argv) == 3 and argv[0] == "show":
        print(doc.get(argv[1], {}).get(argv[2], ""))
        return 0
    if len(argv) == 2 and argv[0] == "keys":
        print(json.dumps(doc[argv[1]]["keys"]) if argv[1] in doc else "")
        return 0
    if argv == ["shipped"]:
        print(json.dumps(shipped_keys()))
        return 0
    if len(argv) == 2 and argv[0] == "before":
        print(max((v for v in doc if number(v) < number(argv[1])), key=number, default=""))
        return 0
    if len(argv) >= 3 and argv[0] == "add":
        version, new = argv[1], dict(a.split("=", 1) for a in argv[2:] if "=" in a)
        if not re.fullmatch(r"\d+\.\d+\.\d+", version) or sorted(new) != sorted(NAMES) or not all(re.fullmatch(r"sha256:[0-9a-f]{64}", d) for d in new.values()):
            print(f"wrong version, name or digest: {argv[1:]}", file=sys.stderr)
            return 2
        entry = new | {"keys": shipped_keys()}
        if doc.get(version, entry) != entry:
            print(f"{version} is already recorded with other digests or keys: a published version never changes, take a new version number", file=sys.stderr)
            return 1
        doc[version] = entry
        file.write_text(json.dumps(doc, indent=2) + "\n")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
