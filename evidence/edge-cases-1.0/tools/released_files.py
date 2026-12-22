#!/usr/bin/env python3
"""1.0 edge case 9.11: does a published image hold a credential or a setting of the lab? Every file that TGOS adds to the base is searched.

    python3 -I evidence/edge-cases-1.0/tools/released_files.py [TAG]        (default: stable; both editions; no account, nothing is started)

TGOS's layers are those whose content the pinned base does not have. Printed: what each pattern finds, with the file and a few characters around it."""
import collections
import importlib.util
import json
import re
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("unpack_base", REPO / "tools/unpack-base.py")
ub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ub)
TAG = sys.argv[1] if sys.argv[1:] else "stable"
LOOK_FOR = {
    "a private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY",
    "a token": rb"\bgh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|\bAKIA[0-9A-Z]{16}\b|\bxox[abp]-[0-9A-Za-z-]{10,}",
    "a password's hash": rb"\$(?:y|gy|7|2b|6|5|1)\$[./A-Za-z0-9$=,]{16,}",
    "a name of the lab": rb"[a-z0-9.-]*\btgos\.lab\b|/srv/tgos-lab|tgos-lab-[a-z]+",
    "a private address": rb"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
    "a person's folder": rb"/(?:var/)?home/[a-z][a-z0-9_-]*",
    "sudo without a password": rb"NOPASSWD",
}
PLACES = re.compile(r"(authorized_keys|ssh_host_\w+_key|\.pem|\.key|id_(rsa|ed25519)|credentials|\.netrc|auth\.json|/etc/(shadow|sudoers\.d/.*))$")


def read_json(reg, kind, name):
    with reg.open(kind, name) as r:
        return json.load(r)


for repo, variant in (("mattgrass2001-bit/tgos", "desktop"), ("mattgrass2001-bit/tgos-nvidia", "nvidia")):
    reg = ub.Registry(repo)
    m = read_json(reg, "manifests", TAG)
    config = read_json(reg, "blobs", m["config"]["digest"])
    base_repo, digest = ub.pinned(variant)
    named = m["annotations"]["org.opencontainers.image.base.name"].split("@")
    base = ub.Registry(named[0].removeprefix("ghcr.io/"))
    b = read_json(base, "manifests", named[1])
    if "manifests" in b:
        b = read_json(base, "manifests", next(x["digest"] for x in b["manifests"] if x["platform"]["architecture"] == "amd64"))
    known = set(read_json(base, "blobs", b["config"]["digest"])["rootfs"]["diff_ids"])
    mine = [x for x, d in zip(m["layers"], config["rootfs"]["diff_ids"], strict=True) if d not in known]
    print(f"{repo}:{TAG} = {config['config']['Labels']['io.tgos.version']}, on {named[0]}: {len(mine)} of {len(m['layers'])} layers are TGOS's")
    found, files, size, places = collections.defaultdict(list), 0, 0, []
    with tempfile.TemporaryDirectory() as t:
        for x in mine:
            with tarfile.open(reg.blob(x["digest"], Path(t) / "layer")) as tar:
                for f in tar:
                    if PLACES.search("/" + f.name):
                        places.append(f.name)
                    if not f.isfile():
                        continue
                    data = tar.extractfile(f).read()
                    files, size = files + 1, size + len(data)
                    for what, pattern in LOOK_FOR.items():
                        for hit in sorted({h[0] for h in re.finditer(pattern, data)})[:6]:
                            found[what].append(f"{f.name}: {hit.decode(errors='replace')[:70]}")
    for text in [json.dumps(config.get("history", [])), json.dumps(config["config"])]:
        for what, pattern in LOOK_FOR.items():
            found[what] += [f"(the image's own description): {h[0].decode()[:70]}" for h in re.finditer(pattern, text.encode())]
    print(f"  {files} files, {size / 1e6:.0f} MB searched")
    for what in LOOK_FOR:
        print(f"  {what}: {len(found[what]) or 'none'}")
        for line in found[what][:40]:
            print(f"      {line}")
    print("  files whose name says that they may hold a secret: " + (", ".join(sorted(set(places))) or "none"))
