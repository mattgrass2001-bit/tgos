"""Stream every layer of a pinned TGOS image (digest-checked) and hash every file under usr/lib/modules/<kver>/ that is a
kernel module (.ko, .ko.xz, .ko.zst, .ko.gz): the file's SHA-256 and the SHA-256 of its decompressed contents. Writes
one JSON line per module (layer order; a later layer's file replaces an earlier one).
Run: python3 -I evidence/ima-modules/tools/modules_scan.py IMAGE@sha256:DIGEST OUT.jsonl tools
(the last argument is the repository's tools/ folder, for bootfiles.py's registry reader)."""
import hashlib, io, json, lzma, sys, tarfile, gzip
from pathlib import Path
sys.path.insert(0, sys.argv[3])
import bootfiles as b
ref, out = sys.argv[1], Path(sys.argv[2])
host, repo, token, manifest, config = b._open_image(ref)
mods = {}
for i, layer in enumerate(manifest["layers"]):
    zstd = layer.get("mediaType", "").endswith("+zstd")
    hh = hashlib.sha256()
    n = 0
    with b._get(f"https://{host}/v2/{repo}/blobs/{layer['digest']}", token) as r, b._layer_stream(r, hh, zstd) as rd:
        with tarfile.open(fileobj=rd, mode="r|" if zstd else "r|*") as tar:
            for m in tar:
                name = m.name.lstrip("./")
                if not name.startswith("usr/lib/modules/"):
                    continue
                base = name.rsplit("/", 1)[-1]
                if ".wh." in base:
                    mods.pop(name.replace(".wh.", ""), None); continue
                if not (m.isfile() and any(base.endswith(s) for s in (".ko", ".ko.xz", ".ko.zst", ".ko.gz"))):
                    continue
                data = tar.extractfile(m).read()
                if base.endswith(".xz"):
                    plain = lzma.decompress(data)
                elif base.endswith(".gz"):
                    plain = gzip.decompress(data)
                elif base.endswith(".zst"):
                    import subprocess
                    plain = subprocess.run(["zstd", "-dcq"], input=data, capture_output=True, check=True).stdout
                else:
                    plain = data
                mods[name] = {"layer": i, "size": len(data), "file": hashlib.sha256(data).hexdigest(),
                              "plain": hashlib.sha256(plain).hexdigest()}
                n += 1
        rd.drain()
    assert "sha256:" + hh.hexdigest() == layer["digest"], "layer digest differs"
    if n:
        print(f"layer {i}: {n} modules", flush=True)
with out.open("w") as f:
    for name, v in sorted(mods.items()):
        f.write(json.dumps({"path": "/" + name, **v}) + "\n")
print("modules", len(mods), "compressed", sum(1 for k in mods if not k.endswith(".ko")), flush=True)
