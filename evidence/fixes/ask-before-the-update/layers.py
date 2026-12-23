#!/usr/bin/env python3
"""How much of a version a PC has to download again when it no longer has it: the layers that the version before does not have.
Needs skopeo and the network. Reads only the manifests of TGOS's published images."""
import json
import subprocess

NAME = "docker://ghcr.io/mattgrass2001-bit/tgos:"
had = None
for version in ("0.1.7", "0.1.8", "0.1.9"):
    look = json.loads(subprocess.run(["skopeo", "inspect", "--no-tags", NAME + version], capture_output=True, text=True, check=True).stdout)
    layers = {x["Digest"]: x["Size"] for x in look["LayersData"]}
    new = sum(size for digest, size in layers.items() if had is not None and digest not in had)
    print(f"{version}  {look['Digest'][:19]}  {len(layers)} layers, {sum(layers.values()) / 1e9:.2f} GB" + (f", of which {new / 1e9:.2f} GB are not in the version before" if had else ""))
    had = layers
