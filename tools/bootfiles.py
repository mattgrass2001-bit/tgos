#!/usr/bin/env python3
"""Reference values for the kernel and the initrd of each TGOS release: data/reference/boot-files.json (D-106, K-10).

  tools/bootfiles.py read --root DIR                   the kernel and initramfs digests of an image root
  tools/bootfiles.py read --registry REF               the same, streamed from a registry (ghcr.io, anonymous pull)
  tools/bootfiles.py add --image NAME --release VER --base BASE_REF (--root DIR | --registry REF) [--published REF]
                         [--only-a-new-kernel]         reads base-kernels.json next to the list too, and writes it when what it names changes
  tools/bootfiles.py verify                            every entry is valid and no two entries contradict each other; base-kernels.json
                                                       next to the list is read too, and checked against the list

`add` records the files of one image variant (NAME is `tgos` or `tgos-nvidia`) for a release. Up to 0.1.8 TGOS boots its
base's kernel and initramfs unchanged (image/build/build.sh), so the base's own image gives the same values as the TGOS
image built on it. Since 0.1.9 TGOS builds its own initramfs: at a base change, run `add --only-a-new-kernel` with the new base
for both variants before the first build, or the build stops (check_image_root); what the option does is said below.
`--registry` reads the layers whose history names `rpm/kernel-core` or `initramfs.img` (how
Bazzite's chunked images are cut, seen 2026-12-15) and, for a TGOS image, every layer that TGOS's build added on top of its
base (E-257): the image names its base by digest (label io.tgos.base.image), the base's uncompressed layer digests must be
the first of the image's, and a file in a later layer replaces the labeled one. A whiteout or a link over vmlinuz,
initramfs.img, config or a directory above them is refused. `--root` (for example `podman image mount`) reads the whole
image. Both give a kernel's Authenticode digest (PCR 4) and the SHA-256 of both files (PCR 9), and both read the kernel's
record of its build (usr/lib/modules/<version>/config, in the kernel-core layer): `add` refuses a kernel built with an
initramfs or kernel parameters of its own (D-125, E-254, bootfiles.kernel_config_problems), and `read` names it and exits 1.
Within the base, `--registry` still sees the files only as the labeled layers hold them: an unlabeled base layer that
replaced one would not be seen (review RG-1 of E-254). The image build reads the finished image's own files
(check_image_root), so such an image stops there.

To refuse a published kernel (a vulnerable kernel that a TGOS release shipped, threat-model R10), set its entries'
`withdrawn` to the reason, by hand; `verify` checks the file afterward. `pins_deployment` (K-11, D-121) is also set by
hand, and only after a lab run showed that the entry's initrd measures the deployment; this tool never writes it.
`records_state` (D-331) is read from the initramfs: whether it holds TGOS's program that measures the security state
(initramfs.records_state). `report_refusal` is set by hand, for an older release whose initrd records nothing: the first day on
which its PCs' own report of the IOMMU no longer counts (refusal.py for the form; `verify` checks it). Writes nothing but the
file given with --file, and the file base-kernels.json next to it when `add` changes what that file names.

`add --only-a-new-kernel` is the step for a new base (tools/new-base.py), which has no initramfs of TGOS yet. It never adds an entry
for the base's own initramfs (D-571), and it does not write the list at all. A kernel that the list holds for the variant (same
version, file and Authenticode digest) needs nothing, and an earlier name of the variant in base-kernels.json goes. A kernel that the
list does not hold is named in base-kernels.json (D-572), with its three values, its size and its base and without an initramfs: the
build reads that file to name its own initramfs for the kernel, and no judge reads it. The list gets the kernel at the release, with
the initramfs of the published image, and that `add` takes the kernel's name out of base-kernels.json. Refused, with nothing
written: a kernel that the list withdraws, and an image with more than one kernel (an edition has one pinned base, and a base one
kernel). `verify` reads base-kernels.json too. A kernel named there must not be one that the list withdraws, or that the list holds
for the same variant already; it must not share one of its three names with another kernel, in the list or named for the other
variant, without sharing all three; and its base must be pinned by digest. A base-kernels.json with a fault is never written over:
`add` names the fault and stops. Then put the file back as the repository has it, with no kernel in it if need be, and run the step
for both variants (docs/build-and-test.md "Changing the base").
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tgos.evidence import strict_json_loads  # noqa: E402
from tgos.policy import initramfs  # noqa: E402
from tgos.policy.authenticode import authenticode_digest  # noqa: E402
from tgos.policy.bootfiles import (BASE_KERNELS_FORMAT, DEFAULT_BASE_KERNELS, DEFAULT_BOOT_FILES, FORMAT,  # noqa: E402
                                   KERNEL_CONFIG_LIMIT, BaseKernel, BootFilesList, image_boot_files, kernel_config_file_problems,
                                   kernel_config_match_problems, kernel_config_problems, load_base_kernels)

BASE_KERNELS_DESCRIPTION = (
    "The kernel of the pinned base of each edition, while the list of boot files (boot-files.json) holds no version of TGOS with that "
    "kernel (D-572). Only the image build and two tools read this file, tools/bootfiles.py and tools/kernel-fixes.py: the build may name "
    "its own initramfs for such a kernel (D-115). No check of a PC or of a verifier reads it, and it names no initramfs. Written by "
    "tools/bootfiles.py add, which tools/new-base.py runs with --only-a-new-kernel. By hand a kernel is only ever taken out of it, so "
    "that no build stands on that kernel (docs/build-and-test.md, Changing the base).")

_REF = re.compile(r"(?P<host>[a-z0-9.-]+)/(?P<repo>[a-z0-9._/-]+)@(?P<digest>sha256:[0-9a-f]{64})")
_LAYER_LABELS = ("rpm/kernel-core", "initramfs.img")
_MANIFEST = "application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json"


def _get(url: str, token: str, accept: str | None = None):
    headers = {"Authorization": f"Bearer {token}"}
    if accept:
        headers["Accept"] = accept
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=600)


def _open_image(ref: str) -> tuple[str, str, str, dict, dict]:
    """The manifest and config of a pinned image (HOST/REPO@sha256:...), each checked against its digest."""
    m = _REF.fullmatch(ref or "")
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
    config = json.loads(config_body)
    if not isinstance(config, dict):
        raise SystemExit(f"{ref}: the image's config is no JSON object")
    return host, repo, token, manifest, config


def _diff_ids(config: dict) -> list:
    ids = (config.get("rootfs") or {}).get("diff_ids")
    return ids if isinstance(ids, list) else []


def _own_layers(ref: str, manifest: dict, config: dict) -> set[int]:
    """The layers TGOS's build added to its base (image/Containerfile): empty for an image that is no TGOS image. A TGOS
    image names its base, pinned (label io.tgos.base.image); the base's uncompressed layer digests (rootfs.diff_ids) must
    be the first of the image's, and at least one layer must follow them. The compressed layers differ (the base's are
    zstd, the published TGOS images' gzip), so diff_ids are compared. That those name the layers' contents is what a pull
    checks; this reader hashes the compressed layers it streams, as the manifest names them."""
    inner = config.get("config") or {}
    labels = (inner.get("Labels") or {}) if isinstance(inner, dict) else None
    if not isinstance(labels, dict):            # review RR-3: a clean refusal, not a crash
        raise SystemExit(f"{ref}: the image's config has no readable labels; mount the image and use --root")
    base = labels.get("io.tgos.base.image")
    if base is None and not any(k.startswith("io.tgos.") for k in labels):
        return set()
    if not isinstance(base, str) or not _REF.fullmatch(base):
        raise SystemExit(f"{ref}: a TGOS image that does not name its base by digest (io.tgos.base.image {base!r}), so "
                         "its own layers are not known; mount the image and use --root")
    ids = _diff_ids(config)
    base_ids = _diff_ids(_open_image(base)[4])
    if len(ids) != len(manifest["layers"]):
        raise SystemExit(f"{ref}: its config names {len(ids)} layer digests for {len(manifest['layers'])} layers; "
                         "mount the image and use --root")
    if not base_ids or len(ids) <= len(base_ids) or ids[:len(base_ids)] != base_ids:
        raise SystemExit(f"{ref}: its first layers are not those of its base {base} with a layer of its own above them; "
                         "mount the image and use --root")
    return set(range(len(base_ids), len(ids)))


_BOOT_NAMES = ("vmlinuz", "initramfs.img", "config")
_BOOT_DIRS = ("", "usr", "usr/lib", "usr/lib/modules")


def _member_name(name: str) -> str:
    """A layer member's path, relative and normalized ("./usr/x", "/usr/x" and "usr/x" are one path)."""
    return posixpath.normpath("/" + name).lstrip("/")


def _over_boot_files(path: str) -> bool:
    """Whether `path` is a boot file (usr/lib/modules/<version>/vmlinuz|initramfs.img|config) or a directory above one."""
    parts = path.split("/") if path else []
    if path in _BOOT_DIRS or (len(parts) == 4 and parts[:3] == ["usr", "lib", "modules"]):
        return True
    return len(parts) == 5 and parts[:3] == ["usr", "lib", "modules"] and parts[4] in _BOOT_NAMES


def _own_layer_problem(name: str, member: tarfile.TarInfo, links: set[str]) -> str | None:
    """Why a member of a layer TGOS's build added hides or redirects a boot file, so that only the merged file system
    tells what a PC boots (None: it does not). A whiteout deletes, an opaque marker empties a directory, a link or another
    non-regular file at a boot file's path or a non-directory above one points elsewhere. A member below a link that a
    TGOS layer made, or below /lib (the base's link to usr/lib, usr-merge), is written through the link by an extracting
    tool, so it may land on a boot file under another name (review RR-1, RR-2); no build writes such a member."""
    parts = name.split("/")
    for i in range(1, len(parts)):
        above = "/".join(parts[:i])
        if above in links:
            return f"/{name} lies below /{above}, a link made in a layer of TGOS's build"
    if parts[0] == "lib" and len(parts) > 1:
        return f"/{name} lies below /lib, which the base links to usr/lib"
    d, base = posixpath.split(name)
    if base == ".wh..wh..opq":
        return f"/{name} empties /{d}" if _over_boot_files(d) else None
    if base.startswith(".wh."):
        target = posixpath.join(d, base[4:])
        return f"/{name} deletes /{target}" if _over_boot_files(target) else None
    if not _over_boot_files(name):
        return None
    if name.split("/")[-1] in _BOOT_NAMES and len(name.split("/")) == 5:
        return None if member.isfile() else f"/{name} is no regular file"
    return None if member.isdir() else f"/{name} is no directory"


def registry_boot_files(ref: str) -> list[dict]:
    """Stream the kernel and initramfs out of a pinned image (HOST/REPO@sha256:...) without storing any layer: the layers
    labeled rpm/kernel-core or initramfs.img, and every layer that TGOS's build added (_own_layers), in layer order. A
    file in a TGOS layer replaces a labeled one; one that two labeled layers hold, or a TGOS layer that hides one, is
    refused."""
    host, repo, token, manifest, config = _open_image(ref)
    history = [h for h in config.get("history", []) if not h.get("empty_layer")]
    if len(history) != len(manifest["layers"]):
        raise SystemExit(f"{ref}: history and layers do not pair up; mount the image and use --root")
    own = _own_layers(ref, manifest, config)
    labelled = {i for i, h in enumerate(history)
                if any(k in h.get("created_by", "") + " " + h.get("comment", "") for k in _LAYER_LABELS)} - own
    if not labelled:
        raise SystemExit(f"{ref}: no layer is labeled {' or '.join(_LAYER_LABELS)}; mount the image and use --root")
    found: dict[tuple[str, str], dict] = {}
    links: set[str] = set()                     # links that TGOS's layers made, in layer order (review RR-1)
    for i in sorted(labelled | own):
        layer, mine = manifest["layers"][i], i in own
        h = hashlib.sha256()
        zstd = layer.get("mediaType", "").endswith("+zstd")
        with _get(f"https://{host}/v2/{repo}/blobs/{layer['digest']}", token) as r, _layer_stream(r, h, zstd) as reader:
            with tarfile.open(fileobj=reader, mode="r|" if zstd else "r|*") as tar:
                for member in tar:
                    name = _member_name(member.name)
                    if mine:
                        if why := _own_layer_problem(name, member, links):
                            raise SystemExit(f"{ref}: in a layer of TGOS's build, {why}; mount the image and use --root")
                        (links.add if member.issym() else links.discard)(name)
                    parts = name.split("/")
                    if not (len(parts) == 5 and parts[:3] == ["usr", "lib", "modules"] and parts[4] in _BOOT_NAMES):
                        continue
                    key = (parts[3], parts[4])
                    if key in found and not mine and not found[key]["own"]:
                        raise SystemExit(f"{ref}: /{name} is in two labeled layers; mount the image and use --root")
                    if parts[4] == "config":            # the kernel's record of its build (D-125, E-254)
                        if not member.isfile():
                            problems = [f"/{name} is no regular file in the layer; not read"]
                        elif member.size > KERNEL_CONFIG_LIMIT:
                            problems = [f"/{name} is larger than {KERNEL_CONFIG_LIMIT} bytes; not read"]
                        else:
                            raw = tar.extractfile(member).read()
                            problems = kernel_config_problems(raw.decode("utf-8", errors="replace"))
                        found[key] = {"problems": problems, "own": mine}
                        if not problems and member.isfile():
                            found[key]["raw"] = raw             # compared with the kernel's own below (E-371)
                        continue
                    if not member.isfile():
                        continue
                    data = tar.extractfile(member).read()
                    found[key] = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "own": mine}
                    if parts[4] == "vmlinuz":
                        found[key]["authenticode"] = authenticode_digest(data).hex()
                        found[key]["data"] = data
                    else:
                        found[key]["records_state"] = _records_state(data)
            reader.drain()
        if "sha256:" + h.hexdigest() != layer["digest"]:
            raise SystemExit(f"{ref}: layer {layer['digest']} does not have its digest")
    out = []
    for kver in sorted({k for k, f in found if f != "config"}):
        vmlinuz, initrd = found.get((kver, "vmlinuz")), found.get((kver, "initramfs.img"))
        config_found = found.get((kver, "config"), {"problems": ["no config next to vmlinuz in the labeled layers "
                                                                 "or TGOS's own, so nothing shows how the kernel was "
                                                                 "built (D-125)"]})
        if vmlinuz and "raw" in config_found:
            config_found["problems"] = kernel_config_match_problems(vmlinuz["data"], config_found["raw"])
        if vmlinuz and initrd:
            out.append({"kernel_version": kver, "vmlinuz_sha256": vmlinuz["sha256"],
                        "vmlinuz_authenticode_sha256": vmlinuz["authenticode"], "vmlinuz_size": vmlinuz["size"],
                        "initrd": [{"sha256": initrd["sha256"], "size": initrd["size"]}],
                        "records_state": initrd["records_state"], "kernel_config_problems": config_found["problems"]})
        else:
            raise SystemExit(f"{ref}: {kver} has {'no initramfs.img' if vmlinuz else 'no vmlinuz'} in the labeled "
                             "layers or TGOS's own; mount the image and use --root")
    return out


def _records_state(data: bytes) -> bool:
    """initramfs.file_records_state() of an initramfs held in memory."""
    with tempfile.NamedTemporaryFile(prefix="tgos-initramfs-") as f:
        f.write(data)
        f.flush()
        return initramfs.file_records_state(Path(f.name))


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
        for b in found:
            kdir = Path(args.root) / "usr/lib/modules" / b["kernel_version"]
            b["kernel_config_problems"] = kernel_config_file_problems(kdir / "config", (kdir / "vmlinuz").read_bytes())
            b["records_state"] = initramfs.file_records_state(kdir / "initramfs.img")
        return found
    return registry_boot_files(args.registry)


def _load_raw(path: Path) -> dict:
    data = strict_json_loads(path.read_text(encoding="utf-8"))          # of a key that stands twice, one value would be lost here (D-466)
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("entries"), list):
        raise SystemExit(f"{path}: not a {FORMAT} file")
    return data


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _config_problems(found: list[dict]) -> list[str]:
    return [f"{b['kernel_version']}: {p}" for b in found for p in b["kernel_config_problems"]]


def _base_kernels_file(list_path: Path) -> Path:
    return list_path.with_name(DEFAULT_BASE_KERNELS.name)


def _as_named(k: BaseKernel) -> dict:
    """A kernel as base-kernels.json holds it."""
    return {"image": k.image, "kernel_version": k.kernel_version, "base": k.base, "vmlinuz_sha256": k.vmlinuz_sha256,
            "vmlinuz_authenticode_sha256": k.vmlinuz_authenticode_sha256, "vmlinuz_size": k.vmlinuz_size}


def _stage_base_kernels(path: Path, named: list[BaseKernel], changes: list[tuple[str, dict | None]]) -> Path | None:
    """D-572: data/reference/base-kernels.json holds, for each edition, the kernel of its pinned base while the list of boot files does
    not hold that kernel. `named` is what the file names now, read by the build's own rules (load_base_kernels), so nothing of a file
    with a fault is carried over. Each change is (edition, kernel): the kernel takes the place of the edition's, and None removes it.
    The file as it would stand is written next to it with `.new` and returned, with the description of today; None when nothing
    would change."""
    new = [_as_named(k) for k in named]
    for image, kernel in changes:
        new = [k for k in new if k["image"] != image] + ([kernel] if kernel else [])
    new.sort(key=lambda k: k["image"])
    if new == sorted((_as_named(k) for k in named), key=lambda k: k["image"]):
        return None
    staged = path.with_name(path.name + ".new")
    _write(staged, {"format": BASE_KERNELS_FORMAT, "description": BASE_KERNELS_DESCRIPTION, "kernels": new})
    return staged


def add(args) -> int:
    path = Path(args.file)
    beside = _base_kernels_file(path)
    data = _load_raw(path)
    found = _read(args)

    def refuse(*problems: str) -> int:
        for p in problems:
            print(f"problem: {p}", file=sys.stderr)
        print(f"{path}: not changed", file=sys.stderr)
        return 1

    refused = _config_problems(found)
    if refused:                 # a kernel that D-125 does not hold for is never published (E-254)
        return refuse(*refused)
    # D-572: what the file beside the list names, by the build's own rules. A file with a fault names nothing there, so nothing of it
    # is taken over and it is not written over either: which of its kernels were meant cannot be told.
    named, unread = load_base_kernels(beside)
    if unread:
        refuse(*unread)
        print(f"{beside.name}: not changed either. Put it back as the repository has it, with no kernel in it if need be, and run the "
              "step for a new base for both editions (docs/build-and-test.md, Changing the base)", file=sys.stderr)
        return 1
    if args.only_a_new_kernel and len(found) != 1:
        # An edition has one name: of two kernels the second would take the first one's place, or a listed one would take the name out.
        return refuse(f"{args.image}: the image has {len(found)} kernels ({', '.join(b['kernel_version'] for b in found)}); an edition has "
                      "one pinned base, and a base one kernel")
    done: list[str] = []                                    # what is said once the files are written, and not before
    base_kernels: list[tuple[str, dict | None]] = []
    for b in found:
        initrd = [f["sha256"] for f in b["initrd"]]
        kernel = [e for e in data["entries"] if e.get("image") == args.image and e.get("kernel_version") == b["kernel_version"]
                  and e.get("vmlinuz_sha256") == b["vmlinuz_sha256"]
                  and e.get("vmlinuz_authenticode_sha256") == b["vmlinuz_authenticode_sha256"]]
        same = [e for e in kernel if [f.get("sha256") for f in e.get("initrd", [])] == initrd]
        # the edition's name beside the list, and whether it is this kernel by the three values that the list goes by
        mine = [k for k in named if k.image == args.image]
        this = [k for k in mine if (k.kernel_version, k.vmlinuz_sha256, k.vmlinuz_authenticode_sha256)
                == (b["kernel_version"], b["vmlinuz_sha256"], b["vmlinuz_authenticode_sha256"])]
        if args.only_a_new_kernel:
            # D-571: the build needs to know the kernel and names its own initramfs (D-115, own_initramfs_entries). The base's own
            # initramfs is no file of TGOS since 0.1.9, and an entry for it would let K-10 match a start of the plain base.
            # The build's rule (own_initramfs_entries, BootFilesList.withdrawal): a kernel that any entry withdraws, of either edition
            # and by any of the kernel's three names, gets nothing. Said here, before a base with it is taken.
            names = {b["kernel_version"], b["vmlinuz_sha256"], b["vmlinuz_authenticode_sha256"]}
            gone = [e for e in data["entries"] if e.get("withdrawn") and names & {e.get("kernel_version"), e.get("vmlinuz_sha256"), e.get("vmlinuz_authenticode_sha256")}]
            if gone:
                return refuse(f"{args.image} {b['kernel_version']}: the list withdraws this kernel ({gone[0]['withdrawn']}); "
                              "no build can stand on a base with it")
            if kernel:
                base_kernels.append((args.image, None))
                done.append(f"{args.image} {b['kernel_version']}: the list holds this kernel already "
                            f"(for {', '.join(sorted({r for e in kernel for r in e.get('releases', [])}))}); nothing added for the base's own initramfs")
                done += [f"{args.image} {b['kernel_version']}: {beside.name} no longer names {k.kernel_version} for {args.image}; the list holds "
                         "the kernel of this base" for k in mine]
            else:
                # D-572: a kernel that no version of TGOS has had. The list gets an entry only with an initramfs that TGOS built, at
                # the release; until then the kernel stands in base-kernels.json, which the build reads and no judge does.
                base_kernels.append((args.image, {"image": args.image, "kernel_version": b["kernel_version"], "base": args.base,
                                                  "vmlinuz_sha256": b["vmlinuz_sha256"],
                                                  "vmlinuz_authenticode_sha256": b["vmlinuz_authenticode_sha256"], "vmlinuz_size": b["vmlinuz_size"]}))
                done.append(f"{args.image} {b['kernel_version']}: a kernel that the list does not hold (vmlinuz {b['vmlinuz_sha256'][:16]}...); "
                            f"named in {beside.name} for the build, and nothing added to the list for the base's own initramfs")
                done += [f"{args.image} {b['kernel_version']}: {beside.name} no longer names {k.kernel_version} for {args.image}, the kernel "
                         "of an earlier base" for k in mine if k not in this]
            continue
        if same:
            e = same[0]
            if b["records_state"]:
                e["records_state"] = True
            if args.release not in e.setdefault("releases", []):
                e["releases"].append(args.release)
            done.append(f"{args.image} {b['kernel_version']}: listed already; release {args.release} added")
        else:
            e = {"image": args.image, "kernel_version": b["kernel_version"], "base": args.base,
                 "vmlinuz_sha256": b["vmlinuz_sha256"], "vmlinuz_authenticode_sha256": b["vmlinuz_authenticode_sha256"],
                 "vmlinuz_size": b["vmlinuz_size"], "initrd": b["initrd"], "releases": [args.release],
                 "published_images": [], "withdrawn": "", "records_state": b["records_state"]}
            data["entries"].append(e)
            done.append(f"{args.image} {b['kernel_version']}: new entry (vmlinuz {b['vmlinuz_sha256'][:16]}..., "
                        f"initramfs {initrd[0][:16]}..., which {'records' if b['records_state'] else 'does not record'} the security state)")
        if args.published and args.published not in e.setdefault("published_images", []):
            e["published_images"].append(args.published)
        if this:                                             # another kernel's name stays: the pinned base still has that one
            base_kernels.append((args.image, None))          # D-572: the list holds the kernel from here on, so the name beside it goes
            done.append(f"{args.image} {b['kernel_version']}: {beside.name} no longer names this kernel, which the list holds now")
    # Both files are written only once they hold together (review RB-11), and whatever stops this, no staged file stays behind:
    # data/ goes into every image as it is. The step for a new base does not write the list at all (D-571).
    staged = None if args.only_a_new_kernel else path.with_name(path.name + ".new")
    named_new = None
    try:
        if staged is not None:
            _write(staged, data)
        named_new = _stage_base_kernels(beside, named, base_kernels)
        if _verify(staged or path, shown=path, base_kernels=named_new) != 0:
            print(f"{path}: not changed", file=sys.stderr)
            return 1
        if staged is not None:
            os.replace(staged, path)
        if named_new is not None:
            os.replace(named_new, beside)
    finally:
        for left in (staged, named_new):
            if left is not None:
                left.unlink(missing_ok=True)
    for line in done:
        print(line)
    return 0


def verify(args) -> int:
    return _verify(Path(args.file))


# Every key that the list may have. A program reads past another one, because the list of a later version may have it; here it is a mistake.
LIST_KEYS = frozenset(("format", "description", "entries"))
ENTRY_KEYS = frozenset(("image", "kernel_version", "base", "published_images", "vmlinuz_sha256", "vmlinuz_authenticode_sha256", "vmlinuz_size", "initrd",
                        "releases", "withdrawn", "pins_deployment", "records_state", "report_refusal"))
INITRD_KEYS = frozenset(("path", "sha256", "size"))


def _unknown_keys(path: Path) -> list[str]:
    try:
        data = _load_raw(path)
    except (OSError, ValueError, SystemExit):
        return []                               # BootFilesList.load() says what is wrong with it
    entries = [e for e in data["entries"] if isinstance(e, dict)]
    files = [f for e in entries if isinstance(e.get("initrd"), list) for f in e["initrd"] if isinstance(f, dict)]
    unknown = (set(data) - LIST_KEYS) | {k for e in entries for k in set(e) - ENTRY_KEYS} | {k for f in files for k in set(f) - INITRD_KEYS}
    return [f"{path.name}: the unknown key {k!r:.60}" for k in sorted(unknown)]


def _verify(path: Path, shown: Path | None = None, base_kernels: Path | None = None) -> int:
    """`base_kernels`: the staged file to read in the place of base-kernels.json next to the list."""
    lst = BootFilesList.load(path)
    problems = lst.skipped + _unknown_keys(path)
    if not lst.entries:
        problems.append(f"{lst.source}: no entry")
    by_kernel: dict[str, set] = {}
    by_file: dict[str, set] = {}
    by_version: dict[str, set] = {}
    for e in lst.entries:
        by_kernel.setdefault(e.vmlinuz_authenticode_sha256, set()).add(e.vmlinuz_sha256)
        by_file.setdefault(e.vmlinuz_sha256, set()).add(e.vmlinuz_authenticode_sha256)
        by_version.setdefault(e.kernel_version, set()).add(e.vmlinuz_authenticode_sha256)
    for version, auths in by_version.items():
        if len(auths) > 1:          # one of them belongs to no kernel, and if that entry withdraws it, it withdraws nothing
            problems.append(f"the kernel {version} is listed with {len(auths)} different Authenticode digests")
    for file, auths in by_file.items():
        if len(auths) > 1:          # a file has one: a withdrawal with a wrong one would be for no kernel (D-466)
            problems.append(f"the kernel file {file[:16]}... is listed with {len(auths)} different Authenticode digests")
    for auth, files in by_kernel.items():
        if len(files) > 1:          # one PE image hash, two different files: one of them is wrong
            problems.append(f"Authenticode {auth[:16]}... is listed with {len(files)} different kernel files")
    beside = base_kernels or _base_kernels_file(shown or path)             # D-572: what the build may take for a kernel beside the list
    kernels, unread = load_base_kernels(beside)
    name = DEFAULT_BASE_KERNELS.name
    problems += [p.replace(beside.name, name) for p in unread]
    for n, k in enumerate(kernels):
        names = {k.kernel_version, k.vmlinuz_sha256, k.vmlinuz_authenticode_sha256}
        if not _REF.fullmatch(k.base):          # the unit test for the pinned bases compares it with lab/bases.sh
            problems.append(f"{name}: the base of {k.image} {k.kernel_version}, {k.base!r:.100}, is not pinned by digest (HOST/REPO@sha256:...)")
        for e in lst.entries:
            theirs = {e.kernel_version, e.vmlinuz_sha256, e.vmlinuz_authenticode_sha256}
            if e.withdrawn and names & theirs:
                problems.append(f"{name}: {k.image} {k.kernel_version} is a kernel that the list withdraws; the name of {k.image} has to go "
                                "(docs/build-and-test.md, Changing the base)")
            elif names == theirs and e.image == k.image:        # the file is for a kernel that no version has had; this name is left over
                problems.append(f"{name}: {k.image} {k.kernel_version} is a kernel that the list holds for {k.image} already ({e.label}); "
                                f"the name of {k.image} is left over, and `add` for that edition takes it out")
            elif names & theirs and names != theirs:      # a version is one kernel, and a file has one of each digest
                problems.append(f"{name}: {k.image} {k.kernel_version} and the list's {e.label} share a name of the kernel and not all three")
        for o in kernels[n + 1:]:                 # and the same between the two editions' names: one of the two is not what its name says
            theirs = {o.kernel_version, o.vmlinuz_sha256, o.vmlinuz_authenticode_sha256}
            if names & theirs and names != theirs:
                problems.append(f"{name}: {k.image} {k.kernel_version} and {o.image} {o.kernel_version} share a name of the kernel and not all three")
    problems = list(dict.fromkeys(problems))
    said: dict[tuple, tuple] = {}
    for e in lst.entries:           # the same two files under another name record the same (D-331)
        facts = (e.records_state, e.pins_deployment, e.report_refusal)
        if said.setdefault((e.vmlinuz_sha256, e.initrd_sha256), facts) != facts:
            problems.append(f"{e.label}: another entry with the same files says something else about what its initrd records")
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
            p.add_argument("--only-a-new-kernel", action="store_true",
                           help="for a new base (tools/new-base.py): add nothing to the list for the base's own initramfs, because the "
                                "build names its own (D-571). A kernel that the list does not hold is named in base-kernels.json next "
                                "to the list, for the build alone (D-572); a kernel that the list withdraws is refused")
    sub.add_parser("verify")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "read":
            found = _read(args)
            print(json.dumps(found, indent=2))
            for p in _config_problems(found):
                print(f"problem: {p}", file=sys.stderr)
            return 1 if _config_problems(found) else 0
        return add(args) if args.cmd == "add" else verify(args)
    except (OSError, ValueError) as exc:        # network, registry, a symbolic link or a vmlinuz that is no PE image
        print(f"tools/bootfiles.py: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
