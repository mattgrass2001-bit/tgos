#!/usr/bin/env python3
"""Which public keys accept a published image, and which keys and rule it ships (E-709). It only reads: the public registry and this repository.

  who_accepts.py NAME@sha256:DIGEST | NAME:TAG ...        for example tgos-dev:g9a53e15 tgos-nvidia-dev:g9a53e15

For each key, one at a time, skopeo gets the rule that a PC has. It is stopped as soon as it has judged the rule, so the image is not loaded. The keys and the rule come out of the image's last layers.
The new keys are those of this checkout, the first ones those of the tag v0.1.10.
"""
import base64
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

REPO, OWNER, PKI = Path(__file__).resolve().parents[3], "ghcr.io/mattgrass2001-bit", "image/files/etc/pki/containers/"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
NEW = {n: (REPO / PKI / n).read_bytes() for n in ("tgos-updates.pub", "tgos-updates-backup.pub", "tgos-dev.pub")}


def old(name):
    return subprocess.run(["git", "-C", REPO, "show", f"v0.1.10:{PKI}{name}"], capture_output=True, check=True).stdout


KEYS = {"first main (0.1.6 to 0.1.10)": old("tgos-updates.pub"), "first spare (0.1.6 to 0.1.10)": old("tgos-updates-backup.pub"), "new developer key": NEW["tgos-dev.pub"], "new main": NEW["tgos-updates.pub"],
        "new spare": NEW["tgos-updates-backup.pub"],
        "a key made just now": ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)}


def judge(ref, key):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "registries").mkdir()
        (d / "registries/x.yaml").write_text(f"docker:\n  {OWNER}:\n    use-sigstore-attachments: true\n")
        rule = {"type": "sigstoreSigned", "keyData": base64.b64encode(key).decode(), "signedIdentity": {"type": "matchRepository"}}
        (d / "policy.json").write_text(json.dumps({"default": [{"type": "reject"}], "transports": {"docker": {OWNER: [rule]}}}))
        p = subprocess.Popen(["skopeo", "--debug", "--registries.d", d / "registries", "--policy", d / "policy.json", "copy", "--remove-signatures", f"docker://{OWNER}/{ref}", f"dir:{d}/out"],
                             stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
        said = ""
        for said in p.stderr:
            if "Overall: allowed" in said:
                p.kill()
                p.wait()
                return "accepted"
        p.wait()
        why = re.search(r"Source image rejected: ([A-Za-z ]*signature.*?)[,;:\"]", said)
        return f"refused ({why[1]})" if why else "NOT JUDGED: " + said.strip()


for ref in sys.argv[1:]:
    name, tag = re.split("[@:]", ref, maxsplit=1)
    token = json.load(urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{OWNER.split('/')[1]}/{name}:pull"))["token"]

    def get(path):
        return urllib.request.urlopen(urllib.request.Request(f"https://ghcr.io/v2/{OWNER.split('/')[1]}/{name}/{path}", headers={"Authorization": "Bearer " + token, "Accept": MANIFEST}))

    answer = get(f"manifests/{tag}")
    digest, manifest = answer.headers["docker-content-digest"], json.load(answer)
    labels = json.load(get("blobs/" + manifest["config"]["digest"]))["config"]["Labels"]
    print(f"{ref}\n  {digest}, {labels['org.opencontainers.image.version']}, {labels['org.opencontainers.image.revision']}")
    print("  signatures:", len(json.load(get(f"manifests/{digest.replace(':', '-')}.sig"))["layers"]))
    for who, key in KEYS.items():
        print(f"    {who:30} {judge(f'{name}@{digest}', key)}")
    found = {}
    for layer in reversed(manifest["layers"][-3:]):
        with tarfile.open(fileobj=get("blobs/" + layer["digest"]), mode="r|gz") as t:
            for e in t:
                if e.isfile() and e.name.lstrip("./") not in found and re.fullmatch(r"(\./)?etc/(pki/containers/tgos-.*\.pub|containers/policy\.json)", e.name):
                    found[e.name.lstrip("./")] = t.extractfile(e).read()
        if len(found) == 4:
            break
    for n, key in NEW.items():
        print(f"  ships {n}: {'the new key' if found.get('etc/pki/containers/' + n) == key else 'NOT THE NEW KEY'}")
    for scope, rule in json.loads(found["etc/containers/policy.json"])["transports"]["docker"].items():
        if scope.startswith(OWNER):
            print(f"  its rule for {scope}: {', '.join(Path(k).name for r in rule for k in r['keyPaths'])}")
    print()
