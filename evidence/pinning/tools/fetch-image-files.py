"""Stream chosen files out of a published TGOS image without storing any layer (E-230).

usage: python3 -I fetch-image-files.py HOST/REPO@sha256:... OUTDIR LABEL[,LABEL...]

Reads the layers whose history names one of the labels (chunked images name their packages: rpm/kernel, rpm/ostree,
bigfiles/initramfs.img ...) and saves the initramfs, ostree's prepare-root files, dracut's configuration and systemd's PCR
units from them. Every layer is checked against its digest. Uses tools/bootfiles.py's registry helpers (anonymous pull).
"""
import hashlib
import json
import sys
import tarfile
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import bootfiles as b  # noqa: E402

WANTED = ("initramfs.img", "prepare-root", "usr/lib/dracut/dracut.conf.d", "systemd-pcr")


def main(ref: str, out: str, labels: list[str]) -> None:
    m = b._REF.fullmatch(ref)
    if not m:
        raise SystemExit("give HOST/REPO@sha256:...")
    host, repo, digest = m["host"], m["repo"], m["digest"]
    scope = urllib.parse.quote(f"repository:{repo}:pull", safe=":/")
    token = json.load(urllib.request.urlopen(f"https://{host}/token?scope={scope}", timeout=60))["token"]
    with b._get(f"https://{host}/v2/{repo}/manifests/{digest}", token, b._MANIFEST) as r:
        body = r.read()
    if "sha256:" + hashlib.sha256(body).hexdigest() != digest:
        raise SystemExit("manifest digest differs")
    manifest = json.loads(body)
    with b._get(f"https://{host}/v2/{repo}/blobs/{manifest['config']['digest']}", token) as r:
        config = json.loads(r.read())
    history = [h for h in config.get("history", []) if not h.get("empty_layer")]
    for i, (h, layer) in enumerate(zip(history, manifest["layers"])):
        label = h.get("created_by", "") + " " + h.get("comment", "")
        print(i, layer["size"], label.replace("\n", " ")[:160])
        if not any(k in label for k in labels):
            continue
        zstd = layer.get("mediaType", "").endswith("+zstd")
        hh = hashlib.sha256()
        with b._get(f"https://{host}/v2/{repo}/blobs/{layer['digest']}", token) as r, b._layer_stream(r, hh, zstd) as rd:
            with tarfile.open(fileobj=rd, mode="r|" if zstd else "r|*") as tar:
                for mem in tar:
                    name = mem.name.lstrip("./")
                    if mem.isfile() and any(w in name for w in WANTED):
                        data = tar.extractfile(mem).read()
                        Path(out, name.replace("/", "__")).write_bytes(data)
                        print("saved", name, len(data), hashlib.sha256(data).hexdigest())
            rd.drain()
        if "sha256:" + hh.hexdigest() != layer["digest"]:
            raise SystemExit(f"layer {layer['digest']} does not have its digest")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3].split(","))
