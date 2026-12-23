#!/usr/bin/python3 -I
"""Put the signatures of release/signatures/VERSION.json next to the images that GitHub built. Runs in the tool container of sign.sh, without any key.

  attach.py FILE NAME DIGEST FOLDER [EMPTY]

FILE is release/signatures/VERSION.json, made by hand with `tools/update-keys.py sign` where the keys are, never on GitHub (D-360). NAME is tgos or tgos-nvidia, DIGEST its tested digest.
FOLDER is a copy of the image's signature list (the tag sha256-HEX.sig) as `skopeo copy ... dir:FOLDER` writes it; with EMPTY it is made new. The signatures of FILE that are not in
it are added; one that is there stays. `skopeo` then copies the folder back. Whether a PC accepts the result is judged afterwards by skopeo with the rule of the PCs, not here.

This is the storage that skopeo and cosign use: an OCI manifest with one layer for each signature, whose data is the signed text and whose annotation is the signature.
"""
import base64
import hashlib
import json
import sys
from pathlib import Path

MANIFEST, CONFIG = "application/vnd.oci.image.manifest.v1+json", "application/vnd.oci.image.config.v1+json"
SIGNED, NOTE = "application/vnd.dev.cosign.simplesigning.v1+json", "dev.cosignproject.cosign/signature"


def signatures(doc: dict, name: str, digest: str) -> list[tuple[bytes, str]]:
    """(signed text, signature) of NAME in DOC. A text for another image, or for another digest than the tested one, stops here with its reason."""
    image = doc["images"][name]
    if image["digest"] != digest:
        raise SystemExit(f"attach: the signatures of {name} are for {image['digest']}, and the tested image is {digest}: sign again")
    out = []
    for s in image["signatures"]:
        text = base64.b64decode(s["payload"], validate=True)
        said = json.loads(text)["critical"]
        if said["image"]["docker-manifest-digest"] != digest or said["identity"]["docker-reference"].rsplit("/", 1)[-1].split(":")[0] != name:
            raise SystemExit(f"attach: a signature in the list of {name} is for {said['identity']['docker-reference']} {said['image']['docker-manifest-digest']}")
        base64.b64decode(s["signature"], validate=True)
        out.append((text, s["signature"]))
    if not out:
        raise SystemExit(f"attach: no signature for {name}")
    return out


def attach(folder: Path, new: list[tuple[bytes, str]], empty: bool) -> int:
    """Add NEW to the list in FOLDER. Returns how many were not there yet."""
    def put(data: bytes) -> dict:
        h = hashlib.sha256(data).hexdigest()
        (folder / h).write_bytes(data)
        return {"digest": "sha256:" + h, "size": len(data)}
    if empty:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "version").write_text("Directory Transport Version: 1.1\n")
        config, layers = {"architecture": "", "os": "", "config": {}, "rootfs": {"type": "layers", "diff_ids": []}}, []
    else:
        manifest = json.loads((folder / "manifest.json").read_text())
        config, layers = json.loads((folder / manifest["config"]["digest"].removeprefix("sha256:")).read_text()), manifest["layers"]
    there = {(layer["digest"], layer.get("annotations", {}).get(NOTE)) for layer in layers}
    added = 0
    for text, signature in new:
        layer = {"mediaType": SIGNED, **put(text), "annotations": {NOTE: signature}}
        if (layer["digest"], signature) not in there:
            layers.append(layer)
            config["rootfs"]["diff_ids"].append(layer["digest"])
            added += 1
    data = json.dumps(config).encode()
    (folder / "manifest.json").write_text(json.dumps({"schemaVersion": 2, "mediaType": MANIFEST, "config": {"mediaType": CONFIG, **put(data)}, "layers": layers}))
    return added


def main(argv: list[str]) -> int:
    file, name, digest, folder = argv[:4]
    new = signatures(json.loads(Path(file).read_text()), name, digest)
    print(f"{name}: {attach(Path(folder), new, argv[4:] == ['EMPTY'])} of {len(new)} signatures added")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
