"""Stream every layer of a published TGOS image (each digest-checked) and list the files that may set kernel.panic: sysctl.d
files, tuned profiles, kernel-argument files and just recipes, with each line that names panic, and the kernel's own build
options for panics (usr/lib/modules/<version>/config). Nothing is executed.
Usage: python3 -I scan_panic_settings.py ghcr.io/OWNER/tgos@sha256:... OUTPUT.txt"""
import hashlib, json, re, sys, tarfile, urllib.parse, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools"))
import bootfiles as b

ref, out = sys.argv[1], Path(sys.argv[2])
WHERE = re.compile(r"(usr/lib|etc|usr/local/lib|run)/sysctl\.d/.+|etc/sysctl\.conf|usr/lib/tuned/.+|etc/tuned/.+"
                   r"|usr/lib/bootc/kargs\.d/.+|usr/share/ublue-os/just/.+|usr/lib/kernel/cmdline|etc/kernel/cmdline"
                   r"|usr/lib/systemd/system\.conf\.d/.+|usr/lib/modprobe\.d/.+")
WORD = re.compile(rb"kernel[./]panic\b|\bpanic=|panic_on_oops|panic_timeout")
CONFIG = re.compile(rb"(# )?CONFIG_(PANIC_TIMEOUT|PANIC_ON_OOPS|DRM_PANIC|DRM_PANIC_SCREEN|CRASH_DUMP|KEXEC|PSTORE_RAM)[= ].*")
KCONFIG = re.compile(r"usr/lib/modules/[^/]+/config")
m = b._REF.fullmatch(ref); host, repo, digest = m["host"], m["repo"], m["digest"]
scope = urllib.parse.quote(f"repository:{repo}:pull", safe=":/")
token = json.load(urllib.request.urlopen(f"https://{host}/token?scope={scope}", timeout=60))["token"]
with b._get(f"https://{host}/v2/{repo}/manifests/{digest}", token, b._MANIFEST) as r:
    body = r.read()
assert "sha256:" + hashlib.sha256(body).hexdigest() == digest
manifest = json.loads(body)
lines, files, kconf = [f"image {ref}", ""], {}, []
for i, layer in enumerate(manifest["layers"]):
    zstd = layer.get("mediaType", "").endswith("+zstd")
    hh = hashlib.sha256()
    with b._get(f"https://{host}/v2/{repo}/blobs/{layer['digest']}", token) as r, b._layer_stream(r, hh, zstd) as rd:
        with tarfile.open(fileobj=rd, mode="r|" if zstd else "r|*") as tar:
            for mem in tar:
                name = mem.name.lstrip("./")
                if KCONFIG.fullmatch(name) and mem.isfile():
                    data = tar.extractfile(mem).read()
                    kconf = [name, hashlib.sha256(data).hexdigest()] + [m.group(0).decode() for m in CONFIG.finditer(data)]
                elif WHERE.fullmatch(name) and mem.isfile() and mem.size < 4 << 20:
                    data = tar.extractfile(mem).read()
                    hits = [ln.decode("utf-8", "replace").strip() for ln in data.splitlines() if WORD.search(ln)]
                    files[name] = (i, hits)            # a later layer's copy replaces an earlier one
                elif ".wh." in name:
                    files.pop(name.replace(".wh.", ""), None)
        rd.drain()
    assert "sha256:" + hh.hexdigest() == layer["digest"], "layer digest differs"
lines.append(f"{len(files)} files read under sysctl.d, tuned, kargs.d, just recipes, system.conf.d, modprobe.d, kernel/cmdline")
for name, (i, hits) in sorted(files.items()):
    for h in hits:
        lines.append(f"layer {i}: {name}: {h}")
if not any(h for _, h in files.values()):
    lines.append("no line names kernel.panic, panic=, panic_on_oops or panic_timeout")
lines += ["", "kernel build options (" + (kconf[0] + ", sha256 " + kconf[1] if kconf else "no config found") + "):"] + kconf[2:]
out.write_text("\n".join(lines) + "\n")
print("\n".join(lines[-15:]))
