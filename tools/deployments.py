#!/usr/bin/env python3
"""Reference values for K-11: the deployments TGOS releases published, data/reference/deployments.json (D-115, D-121).

  tools/deployments.py read [--sysroot DIR]       every deployment under DIR/ostree/deploy (default DIR: /sysroot):
                                                  its image, its TGOS version and build id, the SHA-256 of its
                                                  .ostree.cfs, and on the running system which one it booted
  tools/deployments.py add --image NAME --release VER (--sysroot DIR [--deployment ID] | --cfs-sha256 HEX)
  tools/deployments.py verify                     every entry is valid and no digest is listed twice

D-115's initrd measures `tgos-deployment:composefs-verity:cfs-sha256:<hex>` into PCR 11, where <hex> is the SHA-256 of
the deployment's `.ostree.cfs`, the composefs image ostree writes when it deploys a commit. K-11 passes only for a digest
in this list. A release cannot list its own digest (the list is one of the files the digest covers), so the release
steps add it from the lab VMs that the release run installed or updated (docs/build-and-test.md, "Publishing a
version"). A fresh `bootc install-to-filesystem` (never started) and an update to the same build gave the same file
(E-231 step 6, VIRTUAL), and so did an ISO install and an update (E-231 steps 8b and 9, VIRTUAL).

`read` needs nothing but Python's standard library, so a copy of this file runs alone on a TGOS system:
`sudo python3 -I deployments.py read`. `add` and `verify` run in a checkout and use its `src/tgos`, never one in a
directory that anyone may write.

`add --sysroot` reads the digest from a deployment and refuses one whose image, TGOS version or build id (from its
usr/share/tgos/image-info.json) is not the one named or not `release` (the lab's release run and GitHub's release
build use that id; developer builds `dev-...`), a path with a symbolic link anywhere between DIR and the file, a file
that is not a regular file, and a file without composefs's header and EROFS's superblock. `--deployment` names one
(`<commit>.<serial>`, as its directory is named) when more than one is installed. Two release builds of one version
cannot be told apart this way: run it on a VM that the release run tested. `add --cfs-sha256` takes a digest read
elsewhere, unchecked. `add` refuses to name a release in a withdrawn entry: K-11 would still refuse it.

To refuse a deployment (a release found to be unsafe), set its entry's `withdrawn` to the reason, by hand; `verify`
checks the file afterwards. Writes only the file given with --file, through a `.new` file beside it that holds the
result until it has been checked.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LIST = ROOT / "data" / "reference" / "deployments.json"      # = tgos.policy.deployment.DEFAULT_LIST in a checkout
IMAGES = {"desktop": "tgos", "nvidia-open": "tgos-nvidia"}           # = tgos.policy.bootfiles.IMAGES (a test holds them equal)
CFS = ".ostree.cfs"
IMAGE_INFO = ("usr", "share", "tgos", "image-info.json")
RELEASE_BUILD = "release"
_DEPLOYMENT = re.compile(r"[0-9a-f]{64}\.[0-9]{1,9}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_RELEASE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
# libcomposefs writes its header at 0 and EROFS's superblock at 1024, both little-endian (lcfs-erofs.h, lcfs-writer-erofs.c;
# include/uapi/linux/magic.h EROFS_SUPER_MAGIC_V1; read 2026-12-16).
_HEADER = (0, struct.pack("<I", 0xD078629A))
_SUPER = (1024, struct.pack("<I", 0xE0F5E1E2))
_INFO_LIMIT = 64 * 1024
_CHUNK = 1 << 20
RUNNING_SYSROOT = Path("/sysroot")      # the running system's own; only there does the kernel's ostree= name a deployment
PROC_CMDLINE = Path("/proc/cmdline")
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC


def _tgos():
    """The checkout's tgos package, for `add` and `verify` only. Not from a directory anyone may write, such as /tmp for
    a copy at /tmp/x/deployments.py: another user could have put a package there (review RD-6)."""
    src = ROOT / "src"
    for d in (ROOT, src, src / "tgos"):
        if os.stat(d).st_mode & stat.S_IWOTH:
            raise ValueError(f"{d}: anyone may write it, so add and verify do not import tgos from it; run them in a "
                             "checkout")
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    from tgos.policy import deployment
    return deployment


def _open_beneath(top: Path, parts: tuple[str, ...]) -> int:
    """A file descriptor for the regular file top/parts..., opened one part at a time without following any link."""
    fd = os.open(top, _DIR_FLAGS)
    try:
        for part in parts[:-1]:
            nxt = os.open(part, _DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = nxt
        leaf = os.open(parts[-1], _FILE_FLAGS, dir_fd=fd)
    finally:
        os.close(fd)
    try:
        if not stat.S_ISREG(os.fstat(leaf).st_mode):
            raise ValueError(f"{top.joinpath(*parts)}: not a regular file")
    except BaseException:
        os.close(leaf)
        raise
    return leaf


def cfs_digest(deployment: Path) -> str:
    """The SHA-256 of a deployment's composefs image, refused unless it starts as libcomposefs writes one."""
    with os.fdopen(_open_beneath(deployment, (CFS,)), "rb") as f:
        head = f.read(_SUPER[0] + len(_SUPER[1]))
        for at, magic in (_HEADER, _SUPER):
            if head[at:at + len(magic)] != magic:
                raise ValueError(f"{deployment / CFS}: not a composefs image "
                                 f"(no {'composefs header' if at == 0 else 'EROFS superblock'})")
        h = hashlib.sha256(head)
        while chunk := f.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def _image_info(deployment: Path) -> dict:
    try:
        with os.fdopen(_open_beneath(deployment, IMAGE_INFO), "rb") as f:
            blob = f.read(_INFO_LIMIT + 1)
        info = json.loads(blob.decode("utf-8")) if len(blob) <= _INFO_LIMIT else {}
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return {}
    return info if isinstance(info, dict) else {}


def _text(info: dict, key: str) -> str | None:
    v = info.get(key)
    return v if isinstance(v, str) else None


def booted_deployment(sysroot: Path) -> Path | None:
    """The deployment the running system booted: the kernel's one `ostree=` argument is a path whose links lead to it,
    as ostree-prepare-root follows them. None for another system's sysroot."""
    try:
        if sysroot.resolve() != RUNNING_SYSROOT.resolve():
            return None
        values = [w.split("=", 1)[1] for w in PROC_CMDLINE.read_text(encoding="latin-1").split() if w.startswith("ostree=")]
        if len(values) != 1:
            return None
        return (sysroot / values[0].lstrip("/")).resolve(strict=True)
    except (OSError, RuntimeError):
        return None


def deployments(sysroot: Path) -> list[dict]:
    """Every deployment directory under sysroot/ostree/deploy/<stateroot>/deploy/ reached without a link, sorted."""
    out = []
    booted = booted_deployment(sysroot)
    try:
        real_root = sysroot.resolve(strict=True)
    except (OSError, RuntimeError):
        return out
    for d in sorted((sysroot / "ostree" / "deploy").glob("*/deploy/*")):
        try:
            real = d.resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        if not _DEPLOYMENT.fullmatch(d.name) or real != real_root / d.relative_to(sysroot) or not real.is_dir():
            continue                     # a link in ostree/deploy/... or not a deployment's directory
        info = _image_info(d)
        variant = _text(info, "variant")
        found = {"deployment": d.name, "stateroot": d.parent.parent.name, "booted": real == booted,
                 "image": IMAGES.get(variant) if variant else None, "tgos_version": _text(info, "tgos_version"),
                 "image_version": _text(info, "image_version"), "build_id": _text(info, "build_id"),
                 "cfs_sha256": None, "problem": ""}
        try:
            found["cfs_sha256"] = cfs_digest(d)
        except FileNotFoundError:
            found["problem"] = f"no {CFS} (ostree wrote no composefs image for it)"
        except (OSError, ValueError) as exc:
            found["problem"] = str(exc) if isinstance(exc, ValueError) else f"{CFS}: {type(exc).__name__}: {exc.strerror}"
        out.append(found)
    return out


def _from_sysroot(args) -> str:
    found = deployments(Path(args.sysroot))
    if args.deployment:
        found = [d for d in found if d["deployment"] == args.deployment]
    if len(found) != 1:
        raise ValueError(f"{args.sysroot}: {len(found)} deployments match; name one with --deployment" if found else
                         f"{args.sysroot}: no deployment" + (f" named {args.deployment}" if args.deployment else ""))
    d = found[0]
    name = d["deployment"]
    if d["problem"]:
        raise ValueError(f"{name}: {d['problem']}")
    if d["image"] != args.image:                 # values from the deployment are shown with repr(): untrusted text
        raise ValueError(f"{name} is image {d['image'] or '(unknown)'}, not {args.image}")
    if d["tgos_version"] != args.release:
        raise ValueError(f"{name} is TGOS {d['tgos_version']!r:.80}, not {args.release}")
    if d["build_id"] != RELEASE_BUILD:
        raise ValueError(f"{name} has build id {d['build_id']!r:.80}, not {RELEASE_BUILD!r}: not a release build")
    return d["cfs_sha256"]


def _load_raw(path: Path, fmt: str) -> dict:
    from tgos.evidence import strict_json_loads
    data = strict_json_loads(path.read_text(encoding="utf-8"))          # of a key that stands twice, one value would be lost here (D-466)
    if not isinstance(data, dict) or data.get("format") != fmt or not isinstance(data.get("entries"), list):
        raise ValueError(f"{path}: not a {fmt} file")
    return data


def add(args) -> int:
    dp = _tgos()
    if not _RELEASE.fullmatch(args.release):
        raise ValueError(f"--release {args.release!r}: a release is named like 0.1.9")
    path = Path(args.file)
    data = _load_raw(path, dp.FORMAT)
    if args.cfs_sha256 is not None:
        if not _HEX64.fullmatch(args.cfs_sha256):
            raise ValueError("--cfs-sha256: not 64 lower-case hex digits")
        digest = args.cfs_sha256
    else:
        digest = _from_sysroot(args)
    same = [e for e in data["entries"] if isinstance(e, dict) and e.get("cfs_sha256") == digest]
    if same:
        e = same[0]
        if e.get("image") != args.image:
            raise ValueError(f"{digest[:16]}... is listed for image {e.get('image')!r}, not {args.image}")
        if e.get("withdrawn"):
            raise ValueError(f"{digest[:16]}... is withdrawn ({e['withdrawn']!r:.80}): K-11 refuses it for every release")
        releases = e.setdefault("releases", [])
        if not isinstance(releases, list):
            raise ValueError(f"{digest[:16]}...: its 'releases' is not a list")
        if args.release in releases:
            print(f"{args.image} {digest[:16]}...: listed already for release {args.release}")
            return 0
        releases.append(args.release)
        print(f"{args.image} {digest[:16]}...: listed already; release {args.release} added")
    else:
        data["entries"].append({"image": args.image, "cfs_sha256": digest, "releases": [args.release], "withdrawn": ""})
        print(f"{args.image} {digest[:16]}...: new entry for release {args.release}")
    staged = path.with_name(path.name + ".new")
    try:
        with open(staged, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2) + "\n")
            f.flush()
            os.fsync(f.fileno())
        if _verify(staged, shown=path) != 0:        # the list is written only once it holds, as tools/bootfiles.py does
            print(f"{path}: not changed", file=sys.stderr)
            return 1
        os.replace(staged, path)
    finally:
        if staged.exists():
            staged.unlink()
    return 0


def _unknown_keys(path: Path) -> list[str]:
    """A program ignores a key that it does not know, because the list of a later version may have it. Before a list is published it is a mistake."""
    try:
        data = _load_raw(path, _tgos().FORMAT)
    except (OSError, ValueError):
        return []                               # DeploymentList.load() says what is wrong with it
    unknown = (set(data) - {"format", "description", "entries"}) | {
        k for e in data["entries"] if isinstance(e, dict) for k in set(e) - {"image", "cfs_sha256", "releases", "withdrawn"}}
    return [f"{path.name}: the unknown key {k!r:.60}" for k in sorted(unknown)]


def _verify(path: Path, shown: Path | None = None) -> int:
    lst = _tgos().DeploymentList.load(path)
    problems = list(lst.skipped) + _unknown_keys(path)
    if lst.source.endswith(("(missing)", "(unreadable)")):
        problems.append(f"{path.name}: {lst.source.rsplit('(', 1)[1].rstrip(')')}")
    seen: dict[str, int] = {}
    for e in lst.entries:
        seen[e.cfs_sha256] = seen.get(e.cfs_sha256, 0) + 1
        if e.image not in IMAGES.values():
            problems.append(f"{e.cfs_sha256[:16]}...: image {e.image!r} is not a TGOS image")
    problems += [f"{d[:16]}... is listed {n} times" for d, n in seen.items() if n > 1]
    for p in problems:
        print(f"problem: {p}", file=sys.stderr)
    print(f"{shown or path}: {len(lst.entries)} entries, {len(problems)} problems")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--file", default=str(DEFAULT_LIST), help="the list (default: %(default)s)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("read")
    p.add_argument("--sysroot", default=str(RUNNING_SYSROOT), help="the root of an ostree system (default: %(default)s)")
    p = sub.add_parser("add")
    p.add_argument("--image", required=True, choices=sorted(IMAGES.values()))
    p.add_argument("--release", required=True, help="the TGOS version, for example 0.1.9")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--sysroot", help="the root of an ostree system with the release's deployment")
    src.add_argument("--cfs-sha256", help="the digest, read elsewhere")
    p.add_argument("--deployment", help="with --sysroot: the deployment's directory name, <commit>.<serial>")
    sub.add_parser("verify")
    args = ap.parse_args(argv)
    if args.cmd == "add" and args.deployment and not args.sysroot:
        ap.error("--deployment needs --sysroot")
    try:
        if args.cmd == "read":
            found = deployments(Path(args.sysroot))
            print(json.dumps(found, indent=2))
            return 1 if not found or any(d["problem"] for d in found) else 0
        return add(args) if args.cmd == "add" else _verify(Path(args.file))
    except (OSError, ValueError) as exc:
        print(f"tools/deployments.py: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
