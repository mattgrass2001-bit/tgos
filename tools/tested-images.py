#!/usr/bin/env python3
"""release/tested-images.json: the digests of the images that passed the whole release test in the lab. GitHub signs and publishes exactly these (.github/workflows/image.yml).

  tools/tested-images.py show VERSION NAME             print the digest (nothing if there is none)
  tools/tested-images.py add VERSION NAME=DIGEST ...   record them (lab/release-all.sh does that after its last step)
"""
import json
import re
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "release" / "tested-images.json"
NAMES = ("tgos", "tgos-nvidia")


def main(argv: list[str], file: Path = FILE) -> int:
    doc = json.loads(file.read_text()) if file.exists() else {}
    if len(argv) == 3 and argv[0] == "show":
        print(doc.get(argv[1], {}).get(argv[2], ""))
        return 0
    if len(argv) >= 3 and argv[0] == "add":
        version, new = argv[1], dict(a.split("=", 1) for a in argv[2:] if "=" in a)
        if not re.fullmatch(r"\d+\.\d+\.\d+", version) or sorted(new) != sorted(NAMES) or not all(re.fullmatch(r"sha256:[0-9a-f]{64}", d) for d in new.values()):
            print(f"wrong version, name or digest: {argv[1:]}", file=sys.stderr)
            return 2
        if doc.get(version, new) != new:
            print(f"{version} is already recorded with other digests: a published version never changes, take a new version number", file=sys.stderr)
            return 1
        doc[version] = new
        file.write_text(json.dumps(doc, indent=2) + "\n")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
