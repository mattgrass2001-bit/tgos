"""Stream the kernel and initramfs layers of a published TGOS image from ghcr.io and print their reference digests.
Usage: python3 -I fetch2.py REPO_ROOT NAME VERSION IMAGE_DIGEST  (prints one JSON object; keeps no file)."""
import hashlib, importlib.util, json, sys, tarfile, urllib.request

root, name, version, digest = sys.argv[1:5]
spec = importlib.util.spec_from_file_location("refvalues", f"{root}/tools/refvalues.py")
rv = importlib.util.module_from_spec(spec); sys.modules["refvalues"] = rv; spec.loader.exec_module(rv)
REPO = "mattgrass2001-bit/" + name
def get(url, token, accept=None):
    h = {"Authorization": f"Bearer {token}"}
    if accept: h["Accept"] = accept
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=300)
token = json.load(urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{REPO}:pull", timeout=30))["token"]
m = json.load(get(f"https://ghcr.io/v2/{REPO}/manifests/{digest}", token, "application/vnd.oci.image.manifest.v1+json"))
c = json.load(get(f"https://ghcr.io/v2/{REPO}/blobs/{m['config']['digest']}", token))
hist = [h for h in c["history"] if not h.get("empty_layer")]
assert len(hist) == len(m["layers"])
want = [(h.get("created_by", "") + " " + h.get("comment", ""), l) for h, l in zip(hist, m["layers"])
        if any(k in h.get("created_by", "") + h.get("comment", "") for k in ("rpm/kernel-core", "initramfs.img"))]
files, layers = {}, []
for label, l in want:
    layers.append({"digest": l["digest"], "history": label.strip()[:120]})
    with get(f"https://ghcr.io/v2/{REPO}/blobs/{l['digest']}", token) as r, tarfile.open(fileobj=r, mode="r|*") as t:
        for mbr in t:
            n = mbr.name.lstrip("./")
            base = n.rsplit("/", 1)[-1]
            if mbr.isfile() and n.startswith("usr/lib/modules/") and n.count("/") == 4 and base in ("vmlinuz", "initramfs.img"):
                data = t.extractfile(mbr).read()
                e = {"path": "/" + n, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                if base == "vmlinuz":
                    e["authenticode_sha256"] = rv.authenticode_digest(data).hex()
                files[n] = e
print(json.dumps({"image": name, "version": version, "image_digest": digest, "layers": layers,
                  "files": sorted(files.values(), key=lambda e: e["path"])}, indent=1))
