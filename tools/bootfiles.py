#!/usr/bin/env python3
"""Reference values for the kernel and the initrd of each TGOS release: data/reference/boot-files.json (D-106, K-10).

  tools/bootfiles.py read --root DIR                   the kernel and initramfs digests of an image root
  tools/bootfiles.py read --registry REF               the same, streamed from a registry (ghcr.io, anonymous pull)
  tools/bootfiles.py add --image NAME --release VER --base BASE_REF (--root DIR | --registry REF) [--published REF]
  tools/bootfiles.py verify                            every entry is valid and no two entries contradict each other

`add` records the files of one image variant (NAME is `tgos` or `tgos-nvidia`) for a release. TGOS boots its base's
kernel and initramfs unchanged (image/build/build.sh), so the base's own image gives the same values as the TGOS image
built on it: at a base change, run `add` with the new base for both variants before the first build, or the build stops
(check_image_root). `--registry` reads only the layers whose history names `rpm/kernel-core` or `initramfs.img` (how
Bazzite's and TGOS's chunked images are cut, seen 2026-12-15); `--root` (for example `podman image mount`) reads the whole
image. Both give a kernel's Authenticode digest (PCR 4) and the SHA-256 of both files (PCR 9).

To refuse a published kernel (a vulnerable kernel that a TGOS release shipped, threat-model R10), set its entries'
`withdrawn` to the reason, by hand; `verify` checks the file afterwards. `pins_deployment` (K-11, D-121) is also set by
hand, and only after a lab run showed that the entry's initrd measures the deployment; this tool never writes it. Writes nothing but the file given with --file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tgos.policy.authenticode import authenticode_digest  # noqa: E402
from tgos.policy.bootfiles import DEFAULT_BOOT_FILES, FORMAT, BootFilesList, image_boot_files  # noqa: E402

_REF = re.compile(r"(?P<host>[a-z0-9.-]+)/(?P<repo>[a-z0-9._/-]+)@(?P<digest>sha256:[0-9a-f]{64})")
_LAYER_LABELS = ("rpm/kernel-core", "initramfs.img")
_MANIFEST = "application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json"


def _get(url: str, token: str, accept: str | None = None):
    headers = {"Authorization": f"Bearer {token}"}
    if accept:
        headers["Accept"] = accept
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=600)


def registry_boot_files(ref: str) -> list[dict]:
    """Stream the kernel and initramfs out of a pinned image (HOST/REPO@sha256:...) without storing any layer."""
    m = _REF.fullmatch(ref)
    if not m:
        raise SystemExit(f"{ref!r}: give a registry reference pinned by digest, HOST/REPO@sha256:...")
    host, repo, digest = m["host"], m["repo"], m["digest"]
    scope = urllib.parse.quote(f"repository:{repo}:pull", safe=":/")
    token = json.load(urllib.request.urlopen(f"https://{host}/token?scope={scope}", timeout=60))["token"]
    with _get(f"https://{host}/v2/{repo}/manifests/{digest}", token, _MANIFEST) as r:
        body = r.read()
    if "sha256:" + hashlib.sha256(body).hexdigest() != digest:
        raise SystemExit(f"{ref}: the registry's manifest does not have the digest asked for")
    manifest = json.loads(body)
    if "layers" not in manifest:
        raise SystemExit(f"{ref}: a manifest list; give the digest of one image (linux/amd64)")
    with _get(f"https://{host}/v2/{repo}/blobs/{manifest['config']['digest']}", token) as r:
        config_body = r.read()
    if "sha256:" + hashlib.sha256(config_body).hexdigest() != manifest["config"]["digest"]:
        raise SystemExit(f"{ref}: the image's config does not have its digest")
    history = [h for h in json.loads(config_body).get("history", []) if not h.get("empty_layer")]
    if len(history) != len(manifest["layers"]):
        raise SystemExit(f"{ref}: history and layers do not pair up; mount the image and use --root")
    layers = [layer for h, layer in zip(history, manifest["layers"])
              if any(k in h.get("created_by", "") + " " + h.get("comment", "") for k in _LAYER_LABELS)]
    if not layers:
        raise SystemExit(f"{ref}: no layer is labelled {' or '.join(_LAYER_LABELS)}; mount the image and use --root")
    found: dict[str, dict] = {}
    for layer in layers:
        h = hashlib.sha256()
        zstd = layer.get("mediaType", "").endswith("+zstd")
        with _get(f"https://{host}/v2/{repo}/blobs/{layer['digest']}", token) as r, _layer_stream(r, h, zstd) as reader:
            with tarfile.open(fileobj=reader, mode="r|" if zstd else "r|*") as tar:
                for member in tar:
                    name = member.name.lstrip("./")
                    parts = name.split("/")
                    if not (member.isfile() and len(parts) == 5 and parts[:3] == ["usr", "lib", "modules"]
                            and parts[4] in ("vmlinuz", "initramfs.img")):
                        continue
                    data = tar.extractfile(member).read()
                    if (parts[3], parts[4]) in found:
                        raise SystemExit(f"{ref}: /{name} is in two labelled layers; mount the image and use --root")
                    found[(parts[3], parts[4])] = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
                    if parts[4] == "vmlinuz":
                        found[(parts[3], parts[4])]["authenticode"] = authenticode_digest(data).hex()
            reader.drain()
        if "sha256:" + h.hexdigest() != layer["digest"]:
            raise SystemExit(f"{ref}: layer {layer['digest']} does not have its digest")
    out = []
    for kver in sorted({k for k, _ in found}):
        vmlinuz, initrd = found.get((kver, "vmlinuz")), found.get((kver, "initramfs.img"))
        if vmlinuz and initrd:
            out.append({"kernel_version": kver, "vmlinuz_sha256": vmlinuz["sha256"],
                        "vmlinuz_authenticode_sha256": vmlinuz["authenticode"], "vmlinuz_size": vmlinuz["size"],
                        "initrd": [{"sha256": initrd["sha256"], "size": initrd["size"]}]})
        else:
            raise SystemExit(f"{ref}: {kver} has {'no initramfs.img' if vmlinuz else 'no vmlinuz'} in the labelled "
                             "layers; mount the image and use --root")
    return out


class _HashingReader:
    """A file-like reader that hashes what passes through it, so a streamed layer is checked against its digest."""
    def __init__(self, raw, h):
        self.raw, self.h = raw, h

    def read(self, n: int = -1) -> bytes:
        data = self.raw.read(n)
        self.h.update(data)
        return data

    def drain(self) -> None:
        while self.read(1 << 20):
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        pass


class _ZstdReader(_HashingReader):
    """Bazzite's own layers are zstd (tarfile of Python 3.13 cannot read it): the compressed bytes are hashed on their
    way into `zstd -dc`, and the tar is read from its output."""
    def __init__(self, raw, h):
        if not shutil.which("zstd"):
            raise SystemExit("this image's layers are zstd: install the zstd command, or mount the image and use --root")
        self.raw, self.h = raw, h
        self.proc = subprocess.Popen(["zstd", "-dcq"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.pump = threading.Thread(target=self._feed, daemon=True)
        self.pump.start()

    def _feed(self) -> None:
        try:
            for chunk in iter(lambda: self.raw.read(1 << 20), b""):
                self.h.update(chunk)
                self.proc.stdin.write(chunk)
        except (OSError, ValueError):
            pass
        finally:
            try:
                self.proc.stdin.close()
            except OSError:
                pass

    def read(self, n: int = -1) -> bytes:
        return self.proc.stdout.read(n)

    def drain(self) -> None:
        while self.proc.stdout.read(1 << 20):
            pass
        self.pump.join()
        if self.proc.wait() != 0:
            raise SystemExit("zstd could not decompress a layer")

    def __exit__(self, *exc) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
        self.pump.join(timeout=60)


def _layer_stream(raw, h, zstd: bool) -> _HashingReader:
    return _ZstdReader(raw, h) if zstd else _HashingReader(raw, h)


def _read(args) -> list[dict]:
    if args.root:
        found = image_boot_files(Path(args.root))
        if not found:
            raise SystemExit(f"{args.root}: no /usr/lib/modules/<version>/ with vmlinuz and initramfs.img")
        return found
    return registry_boot_files(args.registry)


def _load_raw(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != FORMAT or not isinstance(data.get("entries"), list):
        raise SystemExit(f"{path}: not a {FORMAT} file")
    return data


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def add(args) -> int:
    path = Path(args.file)
    data = _load_raw(path)
    for b in _read(args):
        initrd = [f["sha256"] for f in b["initrd"]]
        same = [e for e in data["entries"] if e.get("image") == args.image and e.get("kernel_version") == b["kernel_version"]
                and e.get("vmlinuz_sha256") == b["vmlinuz_sha256"]
                and e.get("vmlinuz_authenticode_sha256") == b["vmlinuz_authenticode_sha256"]
                and [f.get("sha256") for f in e.get("initrd", [])] == initrd]
        if same:
            e = same[0]
            if args.release not in e.setdefault("releases", []):
                e["releases"].append(args.release)
            print(f"{args.image} {b['kernel_version']}: listed already; release {args.release} added")
        else:
            e = {"image": args.image, "kernel_version": b["kernel_version"], "base": args.base,
                 "vmlinuz_sha256": b["vmlinuz_sha256"], "vmlinuz_authenticode_sha256": b["vmlinuz_authenticode_sha256"],
                 "vmlinuz_size": b["vmlinuz_size"], "initrd": b["initrd"], "releases": [args.release],
                 "published_images": [], "withdrawn": ""}
            data["entries"].append(e)
            print(f"{args.image} {b['kernel_version']}: new entry (vmlinuz {b['vmlinuz_sha256'][:16]}..., "
                  f"initramfs {initrd[0][:16]}...)")
        if args.published and args.published not in e.setdefault("published_images", []):
            e["published_images"].append(args.published)
    staged = path.with_name(path.name + ".new")
    _write(staged, data)
    if _verify(staged, shown=path) != 0:        # the list is written only once it holds (review RB-11)
        staged.unlink()
        print(f"{path}: not changed", file=sys.stderr)
        return 1
    os.replace(staged, path)
    return 0


def verify(args) -> int:
    return _verify(Path(args.file))


def _verify(path: Path, shown: Path | None = None) -> int:
    lst = BootFilesList.load(path)
    problems = list(lst.skipped)
    if not lst.entries:
        problems.append(f"{lst.source}: no entry")
    by_kernel: dict[str, set] = {}
    for e in lst.entries:
        by_kernel.setdefault(e.vmlinuz_authenticode_sha256, set()).add(e.vmlinuz_sha256)
    for auth, files in by_kernel.items():
        if len(files) > 1:          # one PE image hash, two different files: one of them is wrong
            problems.append(f"Authenticode {auth[:16]}... is listed with {len(files)} different kernel files")
    for p in problems:
        print(f"problem: {p}", file=sys.stderr)
    print(f"{shown or path}: {len(lst.entries)} entries, {len(problems)} problems")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--file", default=str(DEFAULT_BOOT_FILES), help="the list (default: %(default)s)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("read", "add"):
        p = sub.add_parser(name)
        src = p.add_mutually_exclusive_group(required=True)
        src.add_argument("--root", help="an image's root directory (for example from `podman image mount`)")
        src.add_argument("--registry", help="an image in a registry, pinned: HOST/REPO@sha256:...")
        if name == "add":
            p.add_argument("--image", required=True, choices=("tgos", "tgos-nvidia"))
            p.add_argument("--release", required=True, help="the TGOS version, for example 0.1.9")
            p.add_argument("--base", required=True, help="the Bazzite base the image is built on, pinned by digest")
            p.add_argument("--published", default="", help="a published TGOS image with these files, pinned by digest")
    sub.add_parser("verify")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "read":
            print(json.dumps(_read(args), indent=2))
            return 0
        return add(args) if args.cmd == "add" else verify(args)
    except (OSError, ValueError) as exc:        # network, registry, a symbolic link or a vmlinuz that is no PE image
        print(f"tools/bootfiles.py: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
