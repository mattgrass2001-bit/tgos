#!/usr/bin/env python3
"""TGOS 0.1.8 base move, plan step 3: the boot chain that bootc/bootupd installs, in each base.

  python3 -B -I bootchain.py NAME=ROOT [NAME=ROOT ...]

For every PE file under usr/lib/efi, usr/lib/bootupd, usr/lib/ostree-boot and boot of each ROOT (a read-only image mount):
what it is (shim, MokManager, fallback, GRUB, other), its machine, sha256 and Authenticode SHA-256 - computed with the
project's own tools/refvalues.py, the code that K-1 and the build's reference check rely on -, its embedded signatures,
and whether data/reference lists it (shim-allowlist.json, the MokManager records in it, grub-allowlist.json).
Then the same relative path is compared across the roots. Reads the roots and the repo; writes nothing.
"""
import hashlib
import importlib.util
import json
import struct
import sys
from pathlib import Path

from cryptography import x509

REPO = Path(__file__).resolve().parents[6]
_spec = importlib.util.spec_from_file_location("refvalues", REPO / "tools" / "refvalues.py")
rv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rv)          # refvalues puts REPO/src on sys.path itself

DIRS = ("usr/lib/efi", "usr/lib/bootupd", "usr/lib/ostree-boot", "boot")
MACHINES = {0x8664: "x86-64", 0x14C: "ia32", 0xAA64: "aarch64"}


def wellknown_certs() -> dict:
    idx = json.loads((rv.WELLKNOWN_DIR / "index.json").read_text(encoding="utf-8"))
    return {k["id"]: x509.load_pem_x509_certificate((rv.WELLKNOWN_DIR / k["file"]).read_bytes()) for k in idx["keys"]}


SHIMS = rv.ShimAllowlist.load(rv.DEFAULT_SHIM_ALLOWLIST)
GRUBS = rv.GrubAllowlist.load(rv.DEFAULT_GRUB_ALLOWLIST)
SHIM_DOC = json.loads(rv.DEFAULT_SHIM_ALLOWLIST.read_text(encoding="utf-8"))
MOK_LISTED = {}                       # MokManager Authenticode -> the shim entries that list it
for e in SHIM_DOC["entries"]:
    for m in e.get("mokmanager", []):
        MOK_LISTED.setdefault(m["authenticode_sha256"], []).append(f"{e['distro']} {e['release']} {e['package']} {e['version']} ({e['authenticode_sha256'][:16]}...)")
ALL_CAS = wellknown_certs()


def machine(data: bytes) -> str:
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    m = struct.unpack_from("<H", data, pe + 4)[0]
    return MACHINES.get(m, f"0x{m:x}")


def sigs_text(sigs) -> list[str]:
    out = []
    for s in sigs:
        out.append(f"signature{' (nested)' if s['nested'] else ''}: signer {s['signer']} | issued by {s['issuer']} | chain_to={s['chain_to'] or '-'}"
                   f" verified={s['verified']} signed {s['signed_digest_alg']} digest = this image's: {s['signed_digest_matches']}"
                   + (f" | problems {s['problems']}" if s["problems"] else ""))
    return out


def describe(path: Path) -> dict:
    data = path.read_bytes()
    info = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
    if data[:2] != b"MZ":
        info["kind"] = "not a PE file"
        return info
    try:
        info["authenticode"] = rv.authenticode_digest(data).hex()
        info["machine"] = machine(data)
    except (ValueError, struct.error) as exc:
        info["kind"] = f"PE that refvalues cannot hash: {exc}"
        return info
    lines = []
    if rv.is_shim(data):
        d = rv.describe_image(data)
        build = SHIMS.match(info["authenticode"])
        info["kind"] = "shim (x86-64)" if info["machine"] == "x86-64" else f"shim ({info['machine']})"
        info["listed"] = f"shim-allowlist.json: {build.label}" if build else "shim-allowlist.json: NOT LISTED"
        lines += sigs_text(d["signatures"])
        lines.append("microsoft_signed (verified, over exactly this digest): " + (", ".join(rv.microsoft_signed(d)) or "none"))
        lines.append("sbat: " + " | ".join(d.get("sbat", "").splitlines()))
        for c in d.get("vendor_certs", []):
            lines.append(f"{d.get('vendor_form')}: {c['subject']} (spki {c['spki_sha256'][:16]}..., data/wellknown-keys: {c['wellknown_id']})")
        if "pcr14_log" in d:
            lines.append("pcr14_log (read from the binary): " + ", ".join(d["pcr14_log"]) + (
                f"; allowlist: {', '.join(build.pcr14_log)}" if build else ""))
        if build:
            lines.append("MokManager images listed with this shim build: " + (", ".join(sorted(SHIMS.mokmanagers(info['authenticode']))) or "none"))
    elif rv.is_mokmanager(data):
        d = rv.describe_mokmanager(data, rv.vendor_cas())
        info["kind"] = "MokManager (x86-64)"
        info["listed"] = ("shim-allowlist.json mokmanager record of: " + "; ".join(MOK_LISTED[info["authenticode"]])
                          if info["authenticode"] in MOK_LISTED else "shim-allowlist.json mokmanager records: NOT LISTED")
        lines += sigs_text(d["signatures"])
        lines.append("vendor_signed (verified, over exactly this digest): " + (", ".join(rv.vendor_signed(d)) or "none"))
        lines.append("sbat: " + " | ".join(d.get("sbat", "").splitlines()))
    elif rv.is_grub(data):
        d = rv.describe_grub(data)
        build = GRUBS.match(info["authenticode"])
        info["kind"] = "GRUB (x86-64)"
        info["listed"] = f"grub-allowlist.json: {build.label}" if build else "grub-allowlist.json: NOT LISTED"
        lines += sigs_text(d["signatures"])
        lines.append("vendor_signed (verified, over exactly this digest): " + (", ".join(rv.vendor_signed(d)) or "none"))
        lines.append("sbat: " + " | ".join(d.get("sbat", "").splitlines()))
        lines.append(f"core image objects: {d['objects']}; refused objects: {d['refused_objects'] or 'none'}")
    else:
        name = path.name.lower()
        info["kind"] = ("fallback (fb)" if name.startswith("fb") else "MokManager" if name.startswith("mm")
                        else "GRUB" if name.startswith("grub") else "shim" if name.startswith(("shim", "boot")) else "other PE") + f" ({info['machine']})"
        info["listed"] = "not looked up (no data/reference list for this kind)"
        try:
            lines += sigs_text([{"nested": s.nested, "signer": s.signer_subject, "issuer": s.signer_issuer, "chain_to": s.chain_to,
                                 "verified": s.verified, "signed_digest_alg": s.digest_alg, "problems": s.problems,
                                 "signed_digest_matches": (s.signed_digest == rv.authenticode_digest(data, s.digest_alg)
                                                           if s.digest_alg in rv.HASHES else False)}
                                for s in rv.embedded_signatures(data, ALL_CAS)])
        except (ValueError, struct.error) as exc:
            lines.append(f"signatures: cannot parse: {exc}")
    info["details"] = lines
    return info


def files(root: Path) -> list[str]:
    out = []
    for d in DIRS:
        base = root / d
        if base.is_dir():
            out += [p.relative_to(root).as_posix() for p in base.rglob("*") if p.is_file() and not p.is_symlink()]
    return sorted(out)


def main() -> int:
    roots = dict(a.split("=", 1) for a in sys.argv[1:])
    seen: dict[str, dict[str, dict]] = {}
    print(f"# bootchain.py: Authenticode with {REPO / 'tools/refvalues.py'}; lists: {rv.DEFAULT_SHIM_ALLOWLIST.relative_to(REPO)} "
          f"({len(SHIMS)} shim builds), {rv.DEFAULT_GRUB_ALLOWLIST.relative_to(REPO)}")
    for name, root in roots.items():
        root = Path(root)
        print(f"\n=================== {name}: PE files under {', '.join(DIRS)}")
        for rel in files(root):
            info = describe(root / rel)
            seen.setdefault(rel, {})[name] = info
            if "authenticode" not in info:
                continue
            print(f"\n{rel}\n  kind {info['kind']} | size {info['size']} | sha256 {info['sha256']}\n  authenticode sha256 {info['authenticode']}")
            if "listed" in info:
                print(f"  {info['listed']}")
            for line in info.get("details", []):
                print(f"  {line}")
    names = list(roots)
    print("\n=================== the same path in each base (sha256, first 16 hex digits; '-' = absent)")
    print("path | " + " | ".join(names) + " | same in all?")
    for rel in sorted(seen):
        vals = [seen[rel].get(n, {}).get("sha256", "-")[:16] for n in names]
        print(f"{rel} | " + " | ".join(vals) + f" | {'yes' if len(set(vals)) == 1 else 'NO'}")
    print("\n=================== x86-64 boot applications and data/reference")
    for rel in sorted(seen):
        for n in names:
            i = seen[rel].get(n)
            if i and i.get("machine") == "x86-64" and "listed" in i:
                print(f"{n:12} {rel}: {i['kind']}, authenticode {i['authenticode']}: {i['listed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
