#!/usr/bin/env python3
"""Everything that goes into the digest of an exported image (an OCI folder), as short text. If two builds of the same version have different digests, compare the two texts.
usage: tools/describe-image.py FOLDER"""
import hashlib
import json
import sys
from pathlib import Path

d = Path(sys.argv[1])
blob = lambda digest: (d / "blobs" / "sha256" / digest.removeprefix("sha256:")).read_bytes()
digest = json.loads((d / "index.json").read_text())["manifests"][0]["digest"]
m = json.loads(blob(digest))
c = json.loads(blob(m["config"]["digest"]))
history = c.pop("history")
layers, diffs = m.pop("layers"), c["rootfs"].pop("diff_ids")
print("manifest", digest)
print("layers  ", len(layers), "sha256 of their digests", hashlib.sha256("".join(x["digest"] for x in layers).encode()).hexdigest())
print("contents", len(diffs), "sha256 of their digests", hashlib.sha256("".join(diffs).encode()).hexdigest())
print("rest of the manifest", json.dumps(m, sort_keys=True))
print("configuration", json.dumps(c, sort_keys=True))
print("history ", len(history), "entries, all but the last six:", hashlib.sha256(json.dumps(history[:-6], sort_keys=True).encode()).hexdigest())
for h in history[-6:]:
    print("  ", json.dumps(h, sort_keys=True))
