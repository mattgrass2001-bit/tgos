#!/usr/bin/env python3
"""Put new public keys for the updates into the source. Nothing here is secret, and no private key is needed.

  tools/new-update-keys.py           take them from release/update-keys.json, which `tools/update-keys.py make` has written (docs/update-keys.md)
  tools/new-update-keys.py --check   change nothing; status 1 if the source has other keys than that file

Three files in image/files/etc/pki/containers, "keys" of "dev" in data/update-source.json, and the two keys in tools/switch-from-bazzite.py. A PC trusts only what stands there, and a key
whose private half does not exist would cut it off for good. So every key in release/update-keys.json comes with a proof, a text that its private half has signed, and without a good
proof this program stops. tests/test_update_keys.py asks the same in every run of the unit tests.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILES = {"main": "tgos-updates.pub", "spare": "tgos-updates-backup.pub", "developer": "tgos-dev.pub"}


def tool():
    spec = importlib.util.spec_from_file_location("update_keys", REPO / "tools/update-keys.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def proven(doc: dict, keys) -> dict[str, str]:
    """The public halves in DOC, or an exit with the name of the first key that has no good proof."""
    public = doc["public"]
    for name in FILES:
        if not keys.good(public[name], (keys.PROOF % public[name]).encode(), doc["proofs"][name]):
            raise SystemExit(f"new-update-keys: no good proof that the private half of the key {name!r} exists. Do not ship it")
    if len({public[n] for n in FILES} | set(keys.FIRST.values())) != len(FILES) + len(keys.FIRST):
        raise SystemExit("new-update-keys: the keys are not all different from each other and from those of 0.1.6 to 0.1.10")
    return public


def wanted(repo: Path, public: dict[str, str], keys) -> dict[Path, bytes]:
    """FILE: what must be in it."""
    out = {repo / "image/files" / keys.PKI / f: keys.pem(public[n]) for n, f in FILES.items()}
    source = repo / "data/update-source.json"
    doc = json.loads(source.read_text())
    doc["dev"]["keys"] = [f"/{keys.PKI}{FILES['developer']}"]
    out[source] = (json.dumps(doc, indent=2) + "\n").encode()
    switch = repo / "tools/switch-from-bazzite.py"
    text = switch.read_text()
    for name in ("main", "spare"):
        text, n = re.subn(rf'("/{keys.PKI}{re.escape(FILES[name])}": """).*?(""")', lambda m: m[1] + keys.pem(public[name]).decode() + m[2], text, flags=re.S)
        if n != 1:
            raise SystemExit(f"new-update-keys: {switch} has the key {name} {n} times")
    out[switch] = text.encode()
    return out


def main(argv: list[str], repo: Path = REPO) -> int:
    keys = tool()
    files = wanted(repo, proven(json.loads((repo / "release/update-keys.json").read_text()), keys), keys)
    version = re.search(r'__version__ = "(.*)"', (repo / "src/tgos/__init__.py").read_text())[1]
    if argv != ["--check"] and version in json.loads((repo / "release/tested-images.json").read_text()):
        raise SystemExit(f"new-update-keys: the images of {version} are tested and recorded, with their keys. Raise the version in src/tgos/__init__.py first")
    other = [f for f, data in files.items() if not f.exists() or f.read_bytes() != data]
    for f in other:
        print("another key in" if argv == ["--check"] else "written:", f.relative_to(repo))
        if argv != ["--check"]:
            f.write_bytes(files[f])
    if not other:
        print("the source has these keys")
    return 1 if other and argv == ["--check"] else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
