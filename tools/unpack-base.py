#!/usr/bin/python3
"""Unpack the Bazzite base that TGOS is built on into a folder, to read its files or run its programs without a PC or a lab (E-290).

    python3 -I tools/unpack-base.py FOLDER            the desktop base (the digest in lab/bases.sh)
    python3 -I tools/unpack-base.py FOLDER nvidia     the NVIDIA base

FOLDER must not exist or must be empty. The work is done in FOLDER.partial, which becomes FOLDER at the end, so a FOLDER with files in it is complete; nothing else is written. It needs up to
15 GB (4.5 GB are downloaded, 11 GB stay) and about a minute on a fast line. Every part is checked against the pinned digest before it is unpacked, so the files are the pinned base's; whether Universal Blue signed that digest is checked by the image build (lab/bases.sh), not here. No password and no account is used.
Run it as root to keep the owners of the files. Nothing is started. Needs `tar`, and zstd as Python's module
`compression.zstd` (3.14), the module `zstandard`, or the program `zstd`.
Some versions of `tar` do not make a link that leads out of FOLDER (an absolute one) and write its target into a plain file instead; tar's message is then shown. A program that
is run with FOLDER as its root (chroot) may trip over such a file: /etc/nsswitch.conf and the files of /etc/crypto-policies/back-ends are links like that.
"""
import concurrent.futures
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TYPES = "application/vnd.oci.image.index.v1+json,application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json"


def pinned(variant: str) -> tuple[str, str]:
    name = {"desktop": "DESKTOP_BASE", "nvidia": "NVIDIA_BASE"}[variant]
    m = re.search(rf"^{name}=.*?ghcr\.io/([a-z0-9/_-]+)@(sha256:[0-9a-f]{{64}})", (REPO / "lab/bases.sh").read_text(), re.M)
    if not m:
        raise SystemExit(f"unpack-base: lab/bases.sh has no pinned {name}")
    return m[1], m[2]


class Registry:
    def __init__(self, repo: str):
        self.repo = repo
        with urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{repo}:pull", timeout=60) as r:
            self.token = json.load(r)["token"]

    def open(self, kind: str, digest: str):
        q = urllib.request.Request(f"https://ghcr.io/v2/{self.repo}/{kind}/{digest}", headers={"Authorization": f"Bearer {self.token}", "Accept": TYPES})
        return urllib.request.urlopen(q, timeout=60)

    def manifest(self, digest: str) -> dict:
        with self.open("manifests", digest) as r:
            raw = r.read()
        if "sha256:" + hashlib.sha256(raw).hexdigest() != digest:
            raise SystemExit(f"unpack-base: the registry's answer is not {digest}")
        return json.loads(raw)

    def blob(self, digest: str, to: Path) -> Path:
        for attempt in range(5):
            h = hashlib.sha256()
            try:
                with self.open("blobs", digest) as r, to.open("wb") as f:
                    while part := r.read(1 << 20):
                        h.update(part)
                        f.write(part)
            except OSError as e:
                why = str(e)
            else:
                if "sha256:" + h.hexdigest() == digest:
                    return to
                why = "the content does not match the digest"
            time.sleep(2 ** attempt)
        raise SystemExit(f"unpack-base: {digest}: {why}")


def can_decompress() -> bool:
    """Whether one of the three ways below is there: asked before 4.5 GB are downloaded."""
    return any(importlib.util.find_spec(m) for m in ("compression", "zstandard")) or shutil.which("zstd") is not None


def decompress(path: Path, out) -> None:
    try:
        from compression import zstd
        with zstd.open(path) as f:
            shutil.copyfileobj(f, out, 1 << 20)
        return
    except ImportError:
        pass
    try:
        import zstandard
        with path.open("rb") as f:
            zstandard.ZstdDecompressor().copy_stream(f, out)
    except ImportError:
        subprocess.run(["zstd", "-dc", str(path)], stdout=out, check=True)


def unpack(reg: Registry, layers: list[dict], parts: Path, root: Path) -> list[str]:
    """The layers, in order, into the new folder ROOT; what tar said is the result."""
    parts.mkdir()
    root.mkdir()
    messages: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        jobs = [pool.submit(reg.blob, x["digest"], parts / f"{i}") for i, x in enumerate(layers)]
        try:
            for job in jobs:                                                  # in order: a later layer replaces files of an earlier one
                part = job.result()
                with tempfile.TemporaryFile("w+") as said:
                    tar = subprocess.Popen(["tar", "-x", "-p", "--numeric-owner", "--overwrite", "-C", str(root), "-f", "-"], stdin=subprocess.PIPE, stderr=said)
                    decompress(part, tar.stdin)
                    tar.stdin.close()
                    failed = tar.wait()
                    said.seek(0)
                    messages += said.read().splitlines()
                if failed:
                    raise SystemExit("unpack-base: tar failed: " + " / ".join(messages[-3:]))
                part.unlink()
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
    if gone := list(root.rglob(".wh.*")):
        raise SystemExit(f"unpack-base: the image deletes files by whiteouts, which this tool does not apply: {gone[:3]}")
    return messages


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2) or argv[0].startswith("-") or argv[1:] not in ([], ["desktop"], ["nvidia"]):
        print(__doc__)
        return 2
    folder = Path(argv[0]).resolve()
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir()) or folder.is_mount()):
        raise SystemExit(f"unpack-base: {folder} is not an empty folder, or a disk is mounted there: name a new folder in it")
    work = folder.with_name(folder.name + ".partial")
    if work.exists():
        raise SystemExit(f"unpack-base: {work} is there: another run works in it, or a killed run left it (then delete it)")
    if not can_decompress():
        raise SystemExit("unpack-base: no zstd here: install the program `zstd` (apt, dnf) or Python's module `zstandard`")
    repo, digest = pinned(argv[1] if argv[1:] else "desktop")
    reg = Registry(repo)
    m = reg.manifest(digest)
    if "manifests" in m:
        m = reg.manifest(next(x["digest"] for x in m["manifests"] if x.get("platform", {}).get("architecture") == "amd64"))
    layers = m["layers"]
    if any(not x["mediaType"].endswith("tar+zstd") for x in layers):
        raise SystemExit("unpack-base: a layer is not tar+zstd")
    print(f"{repo}@{digest}: {len(layers)} layers, {sum(x['size'] for x in layers) / 1e9:.1f} GB", flush=True)
    work.mkdir(parents=True)
    try:
        messages = unpack(reg, layers, work / "parts", work / "root")
        (work / "root").rename(folder)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for text in sorted(set(m for m in messages if "saved as a file: " not in m)):
        print(text)
    print("unpacked into", folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
