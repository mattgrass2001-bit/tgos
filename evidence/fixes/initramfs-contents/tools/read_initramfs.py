"""Stream every layer of a published TGOS image (each digest-checked), take its initramfs and the real root's TGOS files
that work with it, and judge them against REPO_ROOT (a checkout of the commit the image was built from): the initramfs with
the build's own check (src/tgos/policy/initramfs.py, pin_problems, against the repository's module files) and a listing of
the same files, the real root's files byte for byte. Nothing from the image is executed. Exits 1 on any problem.
Usage: python3 -I read_initramfs.py ghcr.io/OWNER/tgos-dev@sha256:... REPO_ROOT OUTPUT.txt [SAVED_INITRAMFS]"""
import hashlib, json, re, sys, tarfile, urllib.parse, urllib.request
from pathlib import Path

ref, repo_root, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))       # the check as on this branch, imported first
from tgos.policy import initramfs as ir  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "tools"))     # the registry reader
import bootfiles as b  # noqa: E402

MOD = repo_root / "image/files" / ir.MODULE
UNITS = ir.UNITS
INITRAMFS = re.compile(r"usr/lib/modules/([^/]+)/initramfs\.img")
# The real root's half (D-130, E-263), compared with image/files.
ROOT = ("usr/libexec/tgos/tgos-panic-restart-end", f"{UNITS}/tgos-panic-restart-end.service",
        f"{UNITS}/tgos-verity-migrate.service", f"{UNITS}/tgos-verity-migrate.timer", "usr/libexec/tgos/tgos-verity-migrate")
ROOT_LINKS = {f"{UNITS}/greenboot-success.target.wants/tgos-panic-restart-end.service": "../tgos-panic-restart-end.service"}

m = b._REF.fullmatch(ref)
host, repo, digest = m["host"], m["repo"], m["digest"]
scope = urllib.parse.quote(f"repository:{repo}:pull", safe=":/")
token = json.load(urllib.request.urlopen(f"https://{host}/token?scope={scope}", timeout=60))["token"]
with b._get(f"https://{host}/v2/{repo}/manifests/{digest}", token, b._MANIFEST) as r:
    body = r.read()
assert "sha256:" + hashlib.sha256(body).hexdigest() == digest
manifest = json.loads(body)
img, kver, root = None, None, {}
for layer in manifest["layers"]:
    zstd = layer.get("mediaType", "").endswith("+zstd")
    hh = hashlib.sha256()
    with b._get(f"https://{host}/v2/{repo}/blobs/{layer['digest']}", token) as r, b._layer_stream(r, hh, zstd) as rd:
        with tarfile.open(fileobj=rd, mode="r|" if zstd else "r|*") as tar:
            for mem in tar:
                name = mem.name.lstrip("./")
                k = INITRAMFS.fullmatch(name)
                if k and mem.isfile():
                    img, kver = tar.extractfile(mem).read(), k.group(1)
                elif name in ROOT and mem.isfile():
                    root[name] = ("file", mem.mode, tar.extractfile(mem).read())
                elif name in ROOT_LINKS and mem.issym():
                    root[name] = ("link", mem.mode, mem.linkname)
                elif ".wh." in name:
                    root.pop(name.replace(".wh.", ""), None)
        rd.drain()
    assert "sha256:" + hh.hexdigest() == layer["digest"], "layer digest differs"

saved = Path(sys.argv[4]) if len(sys.argv) > 4 else out.with_suffix(".initramfs.img")
saved.write_bytes(img)
ent, parts = ir.read(saved)
bad = ir.pin_problems(ent, MOD)
lines = [f"image {ref}", f"initramfs usr/lib/modules/{kver}/initramfs.img: {len(img)} bytes, "
         f"sha256 {hashlib.sha256(img).hexdigest()}", f"parts: {', '.join(parts)}; {len(ent)} entries", ""]
lines.append("tgos-pin files (initramfs path, mode, sha256 of the initramfs's copy, the module's file):")
for path, (src, mode) in sorted(ir.FILES.items()):
    e = ent.get(path)
    same = e is not None and e.data == (MOD / src).read_bytes()
    lines.append(f"  {'same' if same else 'DIFF'} /{path} {e.mode & 0o7777:04o} "
                 f"{hashlib.sha256(e.data).hexdigest()[:16]} {src}" if e and e.data is not None else f"  MISSING /{path}")
lines += ["", "start links (the module's, then the base's that the pin needs):"]
for target, unit in ir.WANTS + ir.BASE_WANTS:
    found = [n for n in ent if n.endswith(f"/{target}.wants/{unit}")]
    lines += [f"  /{n} -> {ent[n].data.decode()}" for n in found] or [f"  MISSING {target}.wants/{unit}"]
lines += ["", "programs (the module's, then the base's that its scripts run), each as the initrd finds it:"]
for prog in ir.PROGRAMS + ir.BASE_PROGRAMS + ("bash", "sh"):
    lines.append(f"  {prog}: " + (", ".join(f"/{d}/{prog} -> /{ir.resolve(ent, f'{d}/{prog}')}" for d in ir._PROGRAM_DIRS
                                            if ir._program(ent, f"{d}/{prog}")) or "MISSING"))
lines += ["", "the base's units that the pin needs, under /" + UNITS + ":"]
lines += [f"  /{UNITS}/{u}: {ent[f'{UNITS}/{u}'].kind if f'{UNITS}/{u}' in ent else 'MISSING'}" for u in ir.BASE_UNITS]
lines += ["", "every drop-in in systemd's unit directories (the module's are marked):"]
lines += [f"  {'module' if n in ir.FILES else 'other '} /{n} ({ent[n].kind})" for n in sorted(ent)
          if any(n.startswith(d + "/") for d in ir._UNIT_DIRS) and ".d/" in n and ent[n].kind != "dir"]
lines += ["", "systemd's configuration files:"]
lines += [f"  /{n} ({ent[n].kind})" for n in sorted(ent)
          if (n in ir._MAIN_CONF or any(n.startswith(d + "/") for d in ir._CONF_DIRS)) and ent[n].kind != "dir"]
found, sources, unread = ir.manager_settings(ent)
lines += ["", "the initrd's systemd reads, in order:"] + [f"  {x}" for x in sources + unread] + [f"  result: {found}"]
lines += ["", "the real root's half (image path, same as image/files?):"]
for p in ROOT:
    got = root.get(p)
    same = bool(got) and got[2] == (repo_root / "image/files" / p).read_bytes()
    lines.append(f"  {'same' if same else 'MISSING' if not got else 'DIFF'} /{p}")
    if not same:
        bad.append(f"root file: /{p}")
for p, target in ROOT_LINKS.items():
    got = root.get(p)
    okl = bool(got) and got[2] == target
    lines.append(f"  {'same' if okl else 'MISSING'} /{p} -> {got[2] if got else '-'}")
    if not okl:
        bad.append(f"root link: /{p}")
lines += ["", f"RESULT: {'PASS' if not bad else 'FAIL'} ({len(bad)} problems)"] + [f"  {x}" for x in bad]
out.write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if bad else 0)
