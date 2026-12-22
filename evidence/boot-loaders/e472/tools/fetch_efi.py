"""E-472: stream the EFI payload that bootupd writes (usr/lib/efi, usr/lib/bootupd) and bootupd itself out of a published image.
Every layer is checked against its digest, and the manifest against the reference. Output: efi-payload.txt (layer, kind, path, size, sha256).
    python3 -I fetch_efi.py REPO_ROOT IMAGE_REF OUT_DIR"""
import hashlib, json, sys, tarfile, urllib.parse, urllib.request, re
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "tools"))
import bootfiles as b
ref, out = sys.argv[2], Path(sys.argv[3])
m = b._REF.fullmatch(ref); host, repo, digest = m["host"], m["repo"], m["digest"]
scope = urllib.parse.quote(f"repository:{repo}:pull", safe=":/")
token = json.load(urllib.request.urlopen(f"https://{host}/token?scope={scope}", timeout=60))["token"]
with b._get(f"https://{host}/v2/{repo}/manifests/{digest}", token, b._MANIFEST) as r:
    body = r.read()
assert "sha256:" + hashlib.sha256(body).hexdigest() == digest
manifest = json.loads(body)
WANT = re.compile(r"usr/lib/efi/.*|usr/lib/bootupd/.*|usr/bin/bootupctl|usr/libexec/bootupd|usr/lib/systemd/system/bootloader-update.*")
for i, layer in enumerate(manifest["layers"]):
    zstd = layer.get("mediaType", "").endswith("+zstd")
    hh = hashlib.sha256()
    with b._get(f"https://{host}/v2/{repo}/blobs/{layer['digest']}", token) as r, b._layer_stream(r, hh, zstd) as rd:
        with tarfile.open(fileobj=rd, mode="r|" if zstd else "r|*") as tar:
            for mem in tar:
                name = mem.name.lstrip("./")
                if not WANT.fullmatch(name.replace(".wh.", "")):
                    continue
                kind = "file" if mem.isfile() else "dir" if mem.isdir() else "link->" + mem.linkname if mem.issym() or mem.islnk() else "other"
                if mem.isfile():
                    data = tar.extractfile(mem).read()
                    dest = out / f"layer{i}" / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                    print(i, kind, name, len(data), hashlib.sha256(data).hexdigest(), flush=True)
                else:
                    print(i, kind, name, flush=True)
        rd.drain()
    assert "sha256:" + hh.hexdigest() == layer["digest"], "layer digest differs"
print("done", len(manifest["layers"]), "layers")
