#!/usr/bin/env python3
"""E-257 live check: read every published image in data/reference/boot-files.json from ghcr.io with the changed
tools/bootfiles.py, name the layers it streamed (labelled ones and TGOS's own), and compare with the listed entry.
Run from the repository's root: python3 -I evidence/fixes/registry-own-layers/tools/live_check.py
"""
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))
spec = importlib.util.spec_from_file_location("bootfiles_tool", REPO / "tools/bootfiles.py")
bf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bf)

seen: list[str] = []
_orig = bf._get


def _get(url, token, accept=None):
    seen.append(url)
    return _orig(url, token, accept)


bf._get = _get
entries = json.loads((REPO / "data/reference/boot-files.json").read_text())["entries"]
bad = 0
for e in entries:
    for ref in e["published_images"]:
        host, repo, token, manifest, config = bf._open_image(ref)
        index = {layer["digest"]: i for i, layer in enumerate(manifest["layers"])}
        own = sorted(bf._own_layers(ref, manifest, config))
        seen.clear()
        got = bf.registry_boot_files(ref)
        read = sorted(index[u.rsplit("/", 1)[1]] for u in seen if u.rsplit("/", 1)[1] in index)
        same = (len(got) == 1 and got[0]["vmlinuz_sha256"] == e["vmlinuz_sha256"]
                and got[0]["vmlinuz_authenticode_sha256"] == e["vmlinuz_authenticode_sha256"]
                and got[0]["initrd"] == e["initrd"] and got[0]["kernel_config_problems"] == [])
        bad += not same
        print(f"{e['image']} {','.join(e['releases'])} {ref.split('@')[1][:19]}: {len(manifest['layers'])} layers, TGOS's own "
              f"{own}, read {read}; initramfs {got[0]['initrd'][0]['sha256'][:16]}; "
              f"{'same as the list' if same else 'DIFFERS from the list'}")
print(f"{bad} images differ from the list")
sys.exit(1 if bad else 0)
