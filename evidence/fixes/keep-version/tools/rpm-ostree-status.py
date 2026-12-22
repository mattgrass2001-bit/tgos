#!/usr/bin/python3.12 -I
"""`rpm-ostree status --json` for the rehearsal: the fields that tgos-failed-updates reads, from the real ostree's own list."""
import json
import re
import subprocess


def ostree(*args):
    return subprocess.run(["ostree", *args], capture_output=True, text=True).stdout


def digest(checksum):
    for ref in (checksum, checksum + "^"):
        commit = ostree("rev-parse", "--repo=/ostree/repo", ref).strip()
        found = re.search("sha256:[0-9a-f]{64}", ostree("show", "--repo=/ostree/repo", "--print-metadata-key=ostree.manifest-digest", commit))
        if found:
            return found[0]
    return None


def version(d):
    with open(f"/ostree/deploy/default/deploy/{d['checksum']}.{d['serial']}/usr/lib/os-release") as f:
        return re.search("OSTREE_VERSION='(.*)'", f.read())[1]


print(json.dumps({"deployments": [
    {"checksum": d["checksum"], "booted": d["booted"], "staged": d["staged"], "pinned": d["pinned"], "version": version(d),
     "container-image-reference-digest": digest(d["checksum"])} for d in json.loads(ostree("admin", "status", "--json"))["deployments"]]}))
