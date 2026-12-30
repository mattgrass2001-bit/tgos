#!/usr/bin/env python3
"""Every file that differs between two images, read out of the layers that they do not share (a layer with the same digest has the same files).

    python3 -I filediff.py CHECKOUT REPOSITORY OLD_DIGEST NEW_DIGEST        for example ublue-os/bazzite sha256:... sha256:...

Prints one line for each path: + came, - went, c content, m mode or owner, l link, x extended attributes. Nothing is unpacked. Needs the program zstd."""
import concurrent.futures, hashlib, importlib.util, json, subprocess, sys, tarfile, tempfile
from pathlib import Path

checkout, repo, *digests = sys.argv[1:]
spec = importlib.util.spec_from_file_location("unpack_base", Path(checkout) / "tools/unpack-base.py")
unpack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(unpack)
registry = unpack.Registry(repo)
layers = []
for digest in digests:
    manifest = registry.manifest(digest)
    config = json.load(registry.open("blobs", manifest["config"]["digest"]))
    layers.append(dict(zip(config["rootfs"]["diff_ids"], (x["digest"] for x in manifest["layers"]))))


def read(digest: str) -> dict:
    out = {}
    with tempfile.NamedTemporaryFile(dir=".") as part:
        registry.blob(digest, Path(part.name))
        zstd = subprocess.Popen(["zstd", "-dcq", part.name], stdout=subprocess.PIPE)
        with tarfile.open(fileobj=zstd.stdout, mode="r|") as tar:
            for m in tar:
                h = hashlib.sha256()
                if m.isfile():
                    f = tar.extractfile(m)
                    while b := f.read(1 << 20):
                        h.update(b)
                x = {k: v for k, v in m.pax_headers.items() if k.startswith("SCHILY.xattr.") and not k.endswith("user.component")}
                out[m.name.lstrip("./")] = (h.hexdigest(), (m.mode, m.uid, m.gid, m.type), m.linkname, x, m.size)
        while zstd.stdout.read(1 << 20):
            pass
        if zstd.wait():
            raise SystemExit(f"{digest}: zstd failed")
    return out


def files(mine: dict, other: dict) -> dict:
    own = [d for diff, d in mine.items() if diff not in other]
    out = {}
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for part in pool.map(read, own):                       # in the order of the layers
            out.update(part)
    print(f"# {len(own)} of {len(mine)} layers are not in the other image: {len(out)} paths", flush=True)
    return out


old, new = files(layers[0], layers[1]), files(layers[1], layers[0])
for p in sorted(old | new):
    a, b = old.get(p), new.get(p)
    if a is None or b is None:
        if (a or b)[1][3] != tarfile.DIRTYPE:                 # a directory stands in every layer that has a file in it
            print("+" if a is None else "-", p)
        continue
    if what := "".join(k for k, i in (("c", 0), ("m", 1), ("l", 2), ("x", 3)) if a[i] != b[i]):
        print(what, p)
