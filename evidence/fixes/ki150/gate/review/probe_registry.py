# usage: python3 -I probe_registry.py <tree>   (reads only the copy of the repo; builds fake in-memory registries)
import sys, io, json, hashlib, tarfile, gzip, importlib.util
from pathlib import Path
T = Path(sys.argv[1]); sys.path.insert(0, str(T/"src"))
spec = importlib.util.spec_from_file_location("bf", T/"tools/bootfiles.py"); tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)
PE = gzip.decompress((T/"tests/fixtures/shim/fedora-45-shim-x64-16.1-7.mmx64.efi.gz").read_bytes())
GOOD = (T/"tests/fixtures/kernel-config/7.3.6-ogc4.1.fc45.x86_64.lines").read_bytes()
BAD = GOOD.replace(b"# CONFIG_CMDLINE_BOOL is not set", b"CONFIG_CMDLINE_BOOL=y")
K = "7.9.9-test.fc45.x86_64"
def sha(b): return "sha256:" + hashlib.sha256(b).hexdigest()
def tarlayer(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data, typ, link in members:
            i = tarfile.TarInfo(name); i.type = typ
            if typ == tarfile.REGTYPE: i.size = len(data)
            else: i.linkname = link
            tar.addfile(i, io.BytesIO(data) if typ == tarfile.REGTYPE else None)
    return buf.getvalue()
def run(label, layers):
    # layers: list of (blob, labelled)
    hist = [{"created_by": "rpm/kernel-core" if l else "other"} for _, l in layers]
    cfg = json.dumps({"history": hist}).encode()
    man = json.dumps({"config": {"digest": sha(cfg)}, "layers": [{"digest": sha(b), "mediaType": "application/vnd.oci.image.layer.v1.tar+gzip"} for b, _ in layers]}).encode()
    blobs = {sha(man): man, sha(cfg): cfg, **{sha(b): b for b, _ in layers}}
    tool._get = lambda url, token, accept=None: io.BytesIO(blobs[url.rsplit("/", 1)[1]])
    tool.urllib.request.urlopen = lambda url, timeout=None: io.BytesIO(b'{"token": "t"}')
    try:
        out = tool.registry_boot_files(f"ghcr.io/t/k@{sha(man)}")
        print(label, "->", [(b["kernel_version"], b["kernel_config_problems"]) for b in out])
    except SystemExit as e: print(label, "-> SystemExit", e)
R = tarfile.REGTYPE
d = f"./usr/lib/modules/{K}/"
base = [(d+"vmlinuz", PE, R, ""), (d+"initramfs.img", b"i", R, "")]
run("good", [(tarlayer(base+[(d+"config", GOOD, R, "")]), True)])
run("dup-config-bad-then-good", [(tarlayer(base+[(d+"config", BAD, R, ""), (d+"config", GOOD, R, "")]), True)])
run("hardlink-config", [(tarlayer(base+[(d+"config", b"", tarfile.LNKTYPE, f"usr/lib/modules/{K}/vmlinuz")]), True)])
run("config-in-unlabelled-later-layer(bad) ", [(tarlayer(base+[(d+"config", GOOD, R, "")]), True), (tarlayer([(d+"config", BAD, R, "")]), False)])
run("config-only-in-unlabelled-layer", [(tarlayer(base), True), (tarlayer([(d+"config", GOOD, R, "")]), False)])
run("dotdot-prefix .usr", [(tarlayer(base+[(".usr/lib/modules/%s/config" % K, BAD, R, "")]), True)])
run("config-dir", [(tarlayer(base+[(d+"config", b"", tarfile.DIRTYPE, "")]), True)])
run("config-for-other-kver-bad-only", [(tarlayer(base+[(d+"config", GOOD, R, ""), ("./usr/lib/modules/6.0/config", BAD, R, "")]), True)])
