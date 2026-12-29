#!/usr/bin/env python3
"""Read, add and verify data/reference/kernel-modules.json, the kernel modules TGOS releases published per kernel build,
which check K-12 compares IMA's module entries with (D-133, E-374; src/tgos/policy/kernelmodules.py).

  tools/kernelmodules.py read IMAGE@sha256:DIGEST | --root DIR
      Print, per kernel under /usr/lib/modules, how many module files the image holds and how many are compressed.
  tools/kernelmodules.py add --image NAME [--release VERSION ...] [--list FILE] IMAGE@sha256:DIGEST | --root DIR
      Add every module file of the image to the list, under its kernel: the SHA-256 of the file (what IMA records for
      a module loaded from a file) and, for a compressed one, the SHA-256 of its contents (what IMA records for a module
      loaded from memory). An entry for the same kernel is merged; a registry reference is kept in "sources".
  tools/kernelmodules.py withdraw --kernel KERNEL_VERSION [--module PATH] --reason TEXT [--list FILE]
      Withdraw one listed module of a kernel (its path under /usr/lib/modules/<kernel>/, as the list names it), or with
      no --module the kernel's whole list: K-12 then fails where a start read it for loading, and names the reason
      (TGOS-REV-1, D-134). What is withdrawn are the digests the path has in the list now (the file's and, for a
      compressed module, its contents'): a fixed build that `add` lists later at the same path is not. Not undone by
      `add`.
  tools/kernelmodules.py verify [--list FILE]
      Check that the list is readable, every kernel named once, every withdrawn module a listed one, and the file
      written as `add` writes it.

A registry image is streamed layer by layer, each layer checked against its digest; whiteouts and opaque directories of
later layers apply, and a hard link to a module file is followed. A member that would make the merged file system differ
from what this reader sees (a module path below /lib, a hard link to a file that is no module) stops the reader: mount
the image and use --root. With --root, regular files only (no symbolic links) under DIR/usr/lib/modules/<kernel>/.
Run from the repository's root: python3 -I tools/kernelmodules.py ...
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import lzma
import os
import posixpath
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from tgos.evidence import strict_json_loads  # noqa: E402
from tgos.policy.kernelmodules import DEFAULT_LIST, ENTRY_KEYS, FORMAT, KernelModulesList  # noqa: E402

SUFFIXES = (".ko", ".ko.xz", ".ko.gz", ".ko.zst")
MODULES_DIR = "usr/lib/modules/"
DESCRIPTION = ("Kernel modules of TGOS releases, per kernel build, for check K-12 (D-133): under 'modules' the SHA-256 "
               "of each module file (what IMA records when a module is loaded from its file, the compressed file for a "
               ".ko.xz), under 'unpacked' the SHA-256 of a compressed module's contents (what IMA records, as critical "
               "data, for a module loaded from memory). Each digest names the module's path under "
               "/usr/lib/modules/<kernel_version>/. Written by tools/kernelmodules.py add; a non-empty 'withdrawn' "
               "refuses the kernel's list, in any list, and 'withdrawn_modules' (SHA-256 -> reason, written by "
               "tools/kernelmodules.py withdraw) names module files and contents with a known flaw, in any list (D-134).")


def is_module(name: str) -> bool:
    return name.endswith(SUFFIXES)


def unpack(name: str, data: bytes) -> bytes:
    """The module as init_module receives it: a compressed file's contents, else the file."""
    if name.endswith(".xz"):
        return lzma.decompress(data)
    if name.endswith(".gz"):
        return gzip.decompress(data)
    if name.endswith(".zst"):
        try:
            from compression import zstd             # Python 3.14
        except ImportError:
            try:
                from backports import zstd           # type: ignore[no-redef]
            except ImportError:
                zstd = None
        if zstd is not None:
            return zstd.decompress(data)
        if not shutil.which("zstd"):
            raise SystemExit(f"{name}: a zstd module; install the zstd command or Python's zstd module")
        return subprocess.run(["zstd", "-dcq"], input=data, capture_output=True, check=True).stdout
    return data


def digests(name: str, data: bytes) -> tuple[str, str]:
    """(SHA-256 of the file, SHA-256 of its contents if it is compressed, else "")."""
    plain = unpack(name, data)
    return hashlib.sha256(data).hexdigest(), (hashlib.sha256(plain).hexdigest() if plain is not data else "")


def _split(path: str) -> tuple[str, str] | None:
    """(kernel, path under its directory) for usr/lib/modules/<kernel>/<path>, else None."""
    if not path.startswith(MODULES_DIR):
        return None
    kver, _, rel = path[len(MODULES_DIR):].partition("/")
    return (kver, rel) if kver and rel else None


def root_modules(root: Path) -> dict[str, dict[str, tuple[str, str]]]:
    """{kernel: {path: (file SHA-256, contents SHA-256 or "")}} of the regular module files under root/usr/lib/modules."""
    out: dict[str, dict[str, tuple[str, str]]] = {}
    base = root / MODULES_DIR
    if not base.is_dir():
        raise SystemExit(f"{root}: no /usr/lib/modules")
    for kdir in sorted(p for p in base.iterdir() if p.is_dir() and not p.is_symlink()):
        found: dict[str, tuple[str, str]] = {}
        for dirpath, dirnames, filenames in os.walk(kdir):           # does not follow links to directories
            for fn in filenames:
                p = Path(dirpath) / fn
                if not is_module(fn) or not stat.S_ISREG(os.lstat(p).st_mode):
                    continue
                found[p.relative_to(kdir).as_posix()] = digests(fn, p.read_bytes())
        if found:
            out[kdir.name] = found
    return out


def _norm(path: str) -> str:
    """A path relative to the image's root ("" for the root itself); ".." cannot leave the root."""
    out: list[str] = []
    for part in path.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if out:
                out.pop()
        else:
            out.append(part)
    return "/".join(out)


def _resolve(path: str, links: dict[str, tuple[int, str]], depth: int = 0) -> str:
    """Where `path` lands once every symbolic link the layers made so far is followed (at most 40 hops)."""
    parts = path.split("/") if path else []
    for j in range(1, len(parts) + 1):
        p = "/".join(parts[:j])
        if p in links and depth < 40:
            return _resolve(_norm(links[p][1] + "/" + "/".join(parts[j:])), links, depth + 1)
    return path


def _near_modules(path: str) -> bool:
    """Whether `path` is the root, a directory above /usr/lib/modules, that directory or something below it."""
    return path == "" or (MODULES_DIR.rstrip("/") + "/").startswith(path + "/") or path.startswith(MODULES_DIR)


def _through_link(name: str, links: dict[str, tuple[int, str]]) -> str | None:
    """The link above `name` (made by an earlier member) through which an extracting tool would write it, when the link
    lies in /usr/lib/modules or leads to it or above it: then the merged file system holds the member elsewhere than
    its name says (review RK12-4)."""
    parts = name.split("/")
    for j in range(1, len(parts)):
        p = "/".join(parts[:j])
        if p in links and (_near_modules(p) or _near_modules(_resolve(p, links))):
            return p
    return None


class _Tree:
    """Paths of one image's merged file system -> (layer, value), with the directories above them, so that a member
    that replaces a directory drops what lies below it without a walk over every path (an image has ~200,000 members)."""
    def __init__(self) -> None:
        self.items: dict[str, tuple[int, object]] = {}
        self.dirs: set[str] = set()

    def put(self, path: str, value: tuple[int, object]) -> None:
        self.items[path] = value
        parts = path.split("/")
        self.dirs.update("/".join(parts[:j]) for j in range(1, len(parts)))

    def drop(self, path: str, itself: bool = True, below_it: bool = True, below: int | None = None) -> None:
        """Drop `path` itself and what lies below it; with `below`, only what layers under that one put there."""
        if itself and path in self.items and (below is None or self.items[path][0] < below):
            del self.items[path]
        if below_it and (path == "" or path in self.dirs):
            prefix = path + "/" if path else ""
            for k in [k for k, (li, _) in self.items.items() if k.startswith(prefix) and (below is None or li < below)]:
                del self.items[k]


def registry_modules(ref: str) -> dict[str, dict[str, tuple[str, str]]]:
    """As root_modules(), for a registry image pinned by digest, streamed layer by layer. A whiteout deletes from the
    layers below only, an opaque marker empties its directory of what the layers below put there (at the root too), and
    any member that is not a directory replaces what was at its path, a directory with everything below it."""
    import bootfiles as b
    host, repo, token, manifest, _ = b._open_image(ref)
    found = _Tree()                                          # usr/lib/modules/... -> (layer, digests)
    links = _Tree()                                          # symbolic links made so far -> (layer, target from root)

    def drop(path: str, itself: bool = True, below_it: bool = True, below: int | None = None) -> None:
        for tree in (found, links):
            tree.drop(path, itself, below_it, below)

    for i, layer in enumerate(manifest["layers"]):
        zstd = str(layer.get("mediaType", "")).endswith("+zstd")
        h = hashlib.sha256()
        seen: dict[str, tuple[str, str]] = {}                # module files of this layer, any path, for hard links
        with b._get(f"https://{host}/v2/{repo}/blobs/{layer['digest']}", token) as r, b._layer_stream(r, h, zstd) as rd:
            with tarfile.open(fileobj=rd, mode="r|" if zstd else "r|*") as tar:
                for m in tar:
                    name = b._member_name(m.name)
                    d, base = posixpath.split(name)
                    if name.startswith("lib/modules/") or name == "lib/modules":
                        raise SystemExit(f"{ref}: layer {i} writes /{name} below /lib; mount the image and use --root")
                    via = _through_link(name, links.items)
                    if via is not None:
                        raise SystemExit(f"{ref}: layer {i} writes /{name} through the link /{via}, which is in or "
                                         "leads to /usr/lib/modules or above it; mount the image and use --root")
                    if base == ".wh..wh..opq":
                        drop(d, itself=False, below=i)
                        continue
                    if base.startswith(".wh."):
                        gone = posixpath.join(d, base[4:])
                        drop(gone, below=i)
                        continue
                    if m.isdir():
                        drop(name, below_it=False)
                        continue
                    drop(name)
                    if m.issym():
                        target = m.linkname
                        links.put(name, (i, _norm(target if target.startswith("/") else posixpath.join(d, target))))
                        continue
                    if m.isfile() and is_module(base):
                        seen[name] = digests(base, tar.extractfile(m).read())
                    elif m.islnk() and is_module(base):
                        target = b._member_name(m.linkname)
                        if target not in seen:
                            raise SystemExit(f"{ref}: layer {i}: /{name} is a hard link to /{target}, which is no "
                                             "module file of that layer; mount the image and use --root")
                        seen[name] = seen[target]
                    else:
                        continue
                    if _split(name) is not None:
                        found.put(name, (i, seen[name]))
            rd.drain()
        if "sha256:" + h.hexdigest() != layer["digest"]:
            raise SystemExit(f"{ref}: layer {i} does not have its digest")
    out: dict[str, dict[str, tuple[str, str]]] = {}
    for name, (_, dg) in sorted(found.items.items()):
        kver, rel = _split(name)
        out.setdefault(kver, {})[rel] = dg
    return out


def _source(args) -> dict[str, dict[str, tuple[str, str]]]:
    mods = root_modules(Path(args.root)) if args.root else registry_modules(args.registry)
    if not mods:
        raise SystemExit("no kernel module found under /usr/lib/modules")
    return mods


def _load_raw(path: Path) -> dict:
    if not path.exists():
        return {"format": FORMAT, "description": DESCRIPTION, "kernels": []}
    data = strict_json_loads(path.read_text(encoding="utf-8"))          # of a key that stands twice, one value would be lost here (D-466)
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("kernels"), list):
        raise SystemExit(f"{path}: not a {FORMAT} file")
    for k in data["kernels"]:                # canonical() would drop an unknown key, a misspelled withdrawal say (RW76-6)
        unknown = sorted(set(k) - ENTRY_KEYS) if isinstance(k, dict) else ["(not an object)"]
        if unknown:
            raise SystemExit(f"{path}: an entry has unknown key(s) {unknown[:3]}; correct it by hand first")
    return data


def canonical(data: dict) -> str:
    """The list as `add` writes it: kernels in their order, each digest map sorted by path, then digest."""
    kernels = []
    for k in data["kernels"]:
        out = {key: k[key] for key in ("kernel_version", "images", "releases", "sources", "withdrawn") if key in k}
        if k.get("withdrawn_modules"):
            out["withdrawn_modules"] = dict(sorted(k["withdrawn_modules"].items()))
        for key in ("modules", "unpacked"):
            out[key] = dict(sorted(k.get(key, {}).items(), key=lambda kv: (kv[1], kv[0])))
        kernels.append(out)
    return json.dumps({"format": data["format"], "description": data.get("description", DESCRIPTION),
                       "kernels": kernels}, indent=1) + "\n"


def add(args) -> int:
    path = Path(args.list)
    data = _load_raw(path)
    mods = _source(args)
    for kver, found in sorted(mods.items()):
        entry = next((k for k in data["kernels"] if k.get("kernel_version") == kver), None)
        if entry is None:
            entry = {"kernel_version": kver, "images": [], "releases": [], "sources": [], "withdrawn": "",
                     "modules": {}, "unpacked": {}}
            data["kernels"].append(entry)
        for key, new in (("images", [args.image]), ("releases", args.release or []),
                         ("sources", [] if args.root else [args.registry])):
            entry[key] = list(dict.fromkeys(list(entry.get(key, [])) + new))
        files, unpacked = entry.setdefault("modules", {}), entry.setdefault("unpacked", {})
        before = len(files)
        pulled = entry.get("withdrawn_modules", {})
        withdrawn_paths = {p for table in (files, unpacked) for d, p in table.items() if d in pulled}
        for rel, (fd, pd) in found.items():
            if rel in withdrawn_paths and fd not in pulled and fd not in files:
                print(f"{kver}: {rel} is a new build of a withdrawn module; this build is not withdrawn")
            files.setdefault(fd, rel)
            if pd:
                unpacked.setdefault(pd, rel)
        print(f"{kver}: {len(found)} module files of {args.image} "
              f"({sum(1 for v in found.values() if v[1])} compressed); {len(files) - before} new digests, "
              f"{len(files)} in the list")
    path.write_text(canonical(data), encoding="utf-8")
    return _verify(path)


def withdraw(args) -> int:
    path = Path(args.list)
    data = _load_raw(path)
    reason = " ".join(args.reason.split())
    if not reason or len(reason) > 300 or not all(" " <= c <= "~" for c in reason):
        raise SystemExit("--reason must be printable ASCII text of 1 to 300 characters (a result shows it)")
    entry = next((k for k in data["kernels"] if k.get("kernel_version") == args.kernel), None)
    if entry is None:
        raise SystemExit(f"{path}: no list for the kernel {args.kernel}")
    if args.module is None:
        if entry.get("withdrawn"):
            raise SystemExit(f"{args.kernel}: already withdrawn ({entry['withdrawn']})")
        entry["withdrawn"] = reason
        print(f"{args.kernel}: the whole list withdrawn: {reason}")
    else:
        digests = sorted({d for key in ("modules", "unpacked") for d, p in entry.get(key, {}).items() if p == args.module})
        if not digests:
            raise SystemExit(f"{args.kernel}: {args.module!r} is not a module path of this list (paths are relative to "
                             f"/usr/lib/modules/{args.kernel}/, as `read` and the list name them)")
        pulled = entry.setdefault("withdrawn_modules", {})
        new = [d for d in digests if d not in pulled]
        if not new:
            raise SystemExit(f"{args.kernel}: {args.module} is already withdrawn ({pulled[digests[0]]})")
        for d in new:
            pulled[d] = reason
        print(f"{args.kernel}: {args.module} withdrawn ({len(new)} digest(s)): {reason}")
    path.write_text(canonical(data), encoding="utf-8")
    return _verify(path)


def _verify(path: Path) -> int:
    lst = KernelModulesList.load(path)
    problems = list(lst.skipped)
    if lst.source.endswith(("(missing)", "(unreadable)")):
        problems.append(f"{path}: {lst.label}")
    names = [k.kernel_version for k in lst.kernels]
    problems += [f"{v}: named {names.count(v)} times" for v in sorted(set(names)) if names.count(v) > 1]
    for k in lst.kernels:                  # a withdrawal that names no listed module would withdraw nothing (D-134)
        problems += [f"{k.kernel_version}: withdrawn digest {d[:16]}... is no module of this list"
                     for d in sorted(k.withdrawn_modules) if d not in k.files and d not in k.unpacked]
    if not problems:
        try:
            if path.read_text(encoding="utf-8") != canonical(json.loads(path.read_text(encoding="utf-8"))):
                problems.append(f"{path}: not written as `add` writes it (run add again or rewrite it)")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            problems.append(f"{path}: {type(exc).__name__}")
    for p in problems:
        print(f"problem: {p}")
    for k in lst.kernels:
        print(f"{k.label}{' WITHDRAWN: ' + k.withdrawn if k.withdrawn else ''}")
        for d, why in sorted(k.withdrawn_modules.items(), key=lambda kv: (k.path_of(kv[0]), kv[0])):
            print(f"  withdrawn module {k.path_of(d)} ({d[:16]}...): {why}")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("read", "add"):
        p = sub.add_parser(name)
        src = p.add_mutually_exclusive_group(required=True)
        src.add_argument("registry", nargs="?", help="HOST/REPO@sha256:DIGEST")
        src.add_argument("--root", help="a mounted image or a build's root")
        if name == "add":
            p.add_argument("--image", required=True, help="the image's name, e.g. tgos or tgos-nvidia")
            p.add_argument("--release", action="append", help="a release that ships these modules (repeatable)")
            p.add_argument("--list", default=str(DEFAULT_LIST))
    w = sub.add_parser("withdraw")
    w.add_argument("--kernel", required=True, help="the kernel_version of a list entry")
    w.add_argument("--module", help="a module's path as the list names it; without it, the kernel's whole list")
    w.add_argument("--reason", required=True, help="why, for example the flaw's CVE; results show it")
    w.add_argument("--list", default=str(DEFAULT_LIST))
    v = sub.add_parser("verify")
    v.add_argument("--list", default=str(DEFAULT_LIST))
    args = ap.parse_args(argv)
    if args.cmd == "verify":
        return _verify(Path(args.list))
    if args.cmd == "withdraw":
        return withdraw(args)
    if args.cmd == "add":
        return add(args)
    for kver, found in sorted(_source(args).items()):
        print(f"{kver}: {len(found)} module files ({sum(1 for v in found.values() if v[1])} compressed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
