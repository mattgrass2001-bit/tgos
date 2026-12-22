"""Stream usr/lib/modules/*/config (and vmlinuz size) out of a published TGOS image; every layer is digest-checked."""
import hashlib, json, sys, tarfile, urllib.parse, urllib.request, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools"))
import bootfiles as b
ref, out, labels = sys.argv[1], Path(sys.argv[2]), sys.argv[3].split(",")
m = b._REF.fullmatch(ref); host, repo, digest = m["host"], m["repo"], m["digest"]
scope = urllib.parse.quote(f"repository:{repo}:pull", safe=":/")
token = json.load(urllib.request.urlopen(f"https://{host}/token?scope={scope}", timeout=60))["token"]
with b._get(f"https://{host}/v2/{repo}/manifests/{digest}", token, b._MANIFEST) as r:
    body = r.read()
assert "sha256:" + hashlib.sha256(body).hexdigest() == digest
manifest = json.loads(body)
with b._get(f"https://{host}/v2/{repo}/blobs/{manifest['config']['digest']}", token) as r:
    config = json.loads(r.read())
history = [h for h in config.get("history", []) if not h.get("empty_layer")]
for i, (h, layer) in enumerate(zip(history, manifest["layers"])):
    label = h.get("created_by", "") + " " + h.get("comment", "")
    if not any(k in label for k in labels):
        continue
    print(i, layer["size"], label.replace("\n", " ")[:120])
    zstd = layer.get("mediaType", "").endswith("+zstd")
    hh = hashlib.sha256()
    with b._get(f"https://{host}/v2/{repo}/blobs/{layer['digest']}", token) as r, b._layer_stream(r, hh, zstd) as rd:
        with tarfile.open(fileobj=rd, mode="r|" if zstd else "r|*") as tar:
            for mem in tar:
                name = mem.name.lstrip("./")
                if mem.isfile() and re.fullmatch(r"usr/lib/modules/[^/]+/config", name):
                    data = tar.extractfile(mem).read()
                    (out / name.replace("/", "__")).write_bytes(data)
                    print("saved", name, len(data), hashlib.sha256(data).hexdigest())
        rd.drain()
    assert "sha256:" + hh.hexdigest() == layer["digest"], "layer digest differs"
