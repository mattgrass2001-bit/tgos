#!/usr/bin/env python3
"""Test versions of TGOS for the update cases, made without a container program and signed with keys made here. LAB ONLY.

  images.py STORE pull NAME REPOSITORY:TAG            a published image with its signature, as it is (needs skopeo)
  images.py STORE built NAME IMAGE BASE-NAME          an image from podman's storage that was built on BASE-NAME's layers (lab/image-build.sh)
  images.py STORE edges PARENT ROOT [OVER]            the versions of the cases, from PARENT (unpacked at ROOT), signed with the lab's keys

STORE is lab/cloud/registry.py's folder. A version of the cases is its parent plus one small layer, so a VM that has the parent loads only
that. Each one carries the lab's public keys in the place of TGOS's (/etc/pki/containers/tgos-updates*.pub), so the PC's own rule for
signatures is in force, for keys that exist only on this machine. The real keys are never used.
"""
import base64
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import time
from pathlib import Path

OWNER = "mattgrass2001-bit"
LAYER = "application/vnd.oci.image.layer.v1.tar+gzip"
KEY_FILES = ("etc/pki/containers/tgos-updates.pub", "etc/pki/containers/tgos-updates-backup.pub")


def sh(*cmd, **kw) -> bytes:
    return subprocess.run([str(c) for c in cmd], check=True, stdout=subprocess.PIPE, **kw).stdout


class Store:
    def __init__(self, folder: Path):
        self.folder, self.blobs = folder, folder / "blobs/sha256"
        self.blobs.mkdir(parents=True, exist_ok=True)
        (folder / "keys").mkdir(exist_ok=True, mode=0o700)
        self.names = folder / "names.json"                 # NAME -> digest

    def put(self, data: bytes) -> str:
        digest = hashlib.sha256(data).hexdigest()
        path = self.blobs / digest
        if not path.exists():
            path.with_suffix(".new").write_bytes(data)
            path.with_suffix(".new").rename(path)
        return "sha256:" + digest

    def json(self, digest: str) -> dict:
        return json.loads((self.blobs / digest[7:]).read_bytes())

    def load(self, path: Path) -> dict:
        return json.loads(path.read_text()) if path.exists() else {}

    def name(self, name: str, digest: str | None = None) -> str:
        names = self.load(self.names)
        if digest:
            names[name] = digest
            self.names.write_text(json.dumps(names, indent=1))
        return names[name]

    def tag(self, repo: str, tag: str, digest: str) -> None:
        path = self.folder / "tags.json"
        tags = self.load(path)
        tags.setdefault(repo, {})[tag] = digest
        path.with_suffix(".new").write_text(json.dumps(tags, indent=1))
        path.with_suffix(".new").rename(path)

    # --- keys and signatures
    def key(self, name: str) -> Path:
        path = self.folder / "keys" / f"{name}.pem"
        if not path.exists():
            sh("openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", path)
            path.chmod(0o600)
        return path

    def public(self, name: str) -> bytes:
        return sh("openssl", "ec", "-in", self.key(name), "-pubout", stderr=subprocess.DEVNULL)

    def sign(self, repo: str, tag: str, digest: str, key: str | None) -> None:
        """A sigstore signature as `skopeo copy --sign-by-sigstore-private-key` attaches it. key None: none, and an old one goes."""
        name = digest.replace(":", "-") + ".sig"
        if key is None:
            path = self.folder / "tags.json"
            tags = self.load(path)
            tags.get(repo, {}).pop(name, None)
            path.write_text(json.dumps(tags, indent=1))
            return
        said = json.dumps({"critical": {"identity": {"docker-reference": f"ghcr.io/{repo}:{tag}"}, "image": {"docker-manifest-digest": digest},
                                        "type": "cosign container image signature"}, "optional": {"creator": "lab/cloud/images.py"}}).encode()
        sig = base64.b64encode(sh("openssl", "dgst", "-sha256", "-sign", self.key(key), input=said)).decode()
        layer = self.put(said)
        config = json.dumps({"architecture": "", "os": "", "rootfs": {"type": "layers", "diff_ids": [layer]}}).encode()
        self.tag(repo, name, self.put(json.dumps({
            "schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
            "config": {"mediaType": "application/vnd.oci.image.config.v1+json", "digest": self.put(config), "size": len(config)},
            "layers": [{"mediaType": "application/vnd.dev.cosign.simplesigning.v1+json", "digest": layer, "size": len(said),
                        "annotations": {"dev.cosignproject.cosign/signature": sig}}]}).encode()))

    # --- images
    def layer(self, tar: bytes) -> tuple[dict, str]:
        data = gzip.compress(tar, 1, mtime=0)
        return {"mediaType": LAYER, "digest": self.put(data), "size": len(data)}, "sha256:" + hashlib.sha256(tar).hexdigest()

    def image(self, manifest: dict, config: dict, layers: list[bytes], labels: dict, created: float, by: str) -> str:
        """MANIFEST and CONFIG of the parent (changed here), plus LAYERS."""
        when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(created))
        for tar in layers:
            descriptor, diff = self.layer(tar)
            manifest["layers"].append(descriptor)
            config["rootfs"]["diff_ids"].append(diff)
            config["history"].append({"created": when, "created_by": by})
        config["created"] = when
        config["config"].setdefault("Labels", {}).update(labels)
        data = json.dumps(config).encode()
        manifest["config"] = {"mediaType": "application/vnd.oci.image.config.v1+json", "digest": self.put(data), "size": len(data)}
        return self.put(json.dumps(manifest).encode())

    def derive(self, name: str, parent: str, files: dict[str, bytes | None], labels: dict, days: float) -> str:
        """The image NAME: PARENT with FILES ({path: contents, None deletes}) changed, DAYS younger."""
        manifest = self.json(self.name(parent))
        config = self.json(manifest["config"]["digest"])
        made = time.mktime(time.strptime(config["created"][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone + days * 86400
        return self.name(name, self.image(manifest, config, [make_tar(files, made)], labels, made, f"lab/cloud/images.py {name}"))


def make_tar(files: dict[str, bytes | None], when: float) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as t:
        for path, data in sorted(files.items()):
            where = Path(path)
            info = tarfile.TarInfo(str(where if data is not None else where.with_name(".wh." + where.name)))
            info.mtime, info.mode = int(when), 0o755 if data is not None and data[:2] == b"#!" else 0o644
            info.size = len(data or b"")
            t.addfile(info, io.BytesIO(data or b""))
    return out.getvalue()


def pull(s: Store, name: str, what: str) -> None:
    repo, tag = f"{OWNER}/{what.rsplit(':', 1)[0]}", what.rsplit(":", 1)[1]
    tmp = s.folder / "oci" / name

    def copy(ref: str) -> str:
        sh("skopeo", "copy", "--quiet", "--preserve-digests", "--dest-shared-blob-dir", s.folder / "blobs", f"docker://ghcr.io/{repo}:{ref}", f"oci:{tmp}:x")
        return json.loads((tmp / "index.json").read_text())["manifests"][0]["digest"]
    digest = copy(tag)
    s.tag(repo, tag, s.name(name, digest))
    sig = digest.replace(":", "-") + ".sig"
    s.tag(repo, sig, copy(sig))
    print(name, digest)


def named(s: Store, name: str, digest: str) -> None:
    """An image whose parts lie in the store already."""
    print(s.name(name, digest), len(s.json(digest)["layers"]), "layers")


def shared(ours: list, theirs: list) -> int:
    """How many layers both images begin with; one of them may have more."""
    return next((i for i, (a, b) in enumerate(zip(ours, theirs)) if a != b), min(len(ours), len(theirs)))


def built(s: Store, name: str, image: str, base: str) -> None:
    look = json.loads(sh("podman", "image", "inspect", image))[0]
    config = json.loads(sh("podman", "image", "inspect", image, "--format", "{{json .Config}}"))
    parent = s.json(s.name(base))
    known = s.json(parent["config"]["digest"])
    data, diffs = look["GraphDriver"]["Data"], look["RootFS"]["Layers"]
    folders = [data["UpperDir"], *data["LowerDir"].split(":")][::-1]          # oldest first
    same = shared(diffs, known["rootfs"]["diff_ids"])
    print(f"{name}: {same} of {len(diffs)} layers are {base}'s")
    parent["layers"], known["rootfs"]["diff_ids"] = parent["layers"][:same], known["rootfs"]["diff_ids"][:same]
    known["history"], known["config"] = [{"created_by": "shared"}] * same, {**known["config"], **config}
    tars = []
    for folder in folders[same:]:
        t = subprocess.run(["bash", "-c", 'cd "$1" && find . -mindepth 1 -printf "%P\\0" | LC_ALL=C sort -z | tar --null --no-recursion --xattrs '
                            "--xattrs-include='security.capability' --xattrs-include='user.*' --numeric-owner --format=posix -cf - -T -", "x", folder],
                           check=True, stdout=subprocess.PIPE).stdout
        tars.append(whiteouts(t, Path(folder)))
    made = float(sh("podman", "image", "inspect", image, "--format", "{{.Created.Unix}}"))
    print(name, s.name(name, s.image(parent, known, tars, {}, made, image)), [len(t) for t in tars])


def whiteouts(tar: bytes, folder: Path) -> bytes:
    """overlayfs says "deleted" with a character device 0:0 and a mark on a folder; an image's layer with a file .wh.NAME and .wh..wh..opq."""
    out = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(tar)) as src, tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as dst:
        for m in src:
            if m.ischr() and m.devmajor == m.devminor == 0:
                p = Path(m.name)
                gone = tarfile.TarInfo(str(p.with_name(".wh." + p.name)))
                dst.addfile(gone)
                continue
            dst.addfile(m, src.extractfile(m) if m.isreg() else None)
            if m.isdir():
                try:
                    if os.getxattr(folder / m.name, "trusted.overlay.opaque") == b"y":
                        dst.addfile(tarfile.TarInfo(m.name + "/.wh..wh..opq"))
                except OSError:
                    pass
    return out.getvalue()


def edges(s: Store, parent: str, root: str, over: str | None = None) -> None:
    """ROOT is PARENT's unpacked file system: usr/lib/modules/*/initramfs.img and usr/share/tgos/image-info.json are read. OVER is a folder whose
    files are laid over PARENT's (a fix that is not in an image yet)."""
    config = s.json(s.json(s.name(parent))["config"]["digest"])
    label = config["config"]["Labels"]["org.opencontainers.image.version"]
    front, number = label.rsplit(".", 1)
    initramfs = next(Path(root).glob("usr/lib/modules/*/initramfs.img"))
    kinds: dict[str, dict] = {
        "older": {},
        "good": {"usr/share/tgos-lab/good": b"good\n"},
        "newer": {"usr/share/tgos-lab/newer": b"newer\n"},
        "hang": {"usr/lib/bootc/kargs.d/99-tgos-lab-edge.toml": b'kargs = ["systemd.unit=emergency.target"]\n'},
        "fails": {"etc/greenboot/check/required.d/50-tgos-lab.sh": b"#!/bin/bash\n# LAB ONLY\necho the lab wants this check to fail\nexit 1\n"},
        "big": {"usr/share/tgos-lab/big": os.urandom(1 << 30)},
        "kernel": {str(initramfs.relative_to(root)): initramfs.read_bytes() + bytes(512)},      # other boot files: the kernel passes over the zeros
        "clash": {"usr/share/tgos-lab-tool/file": b"the image has this file now\n"},            # the extra package tgos-lab-tool has it too
        "nvidia": {}, "nvidia-newer": {"usr/share/tgos-lab/newer": b"newer\n"},                 # the other edition as far as updates know it
        "rotated": {}, "next-keys": {}, "after-next": {}, "strange": {}, "unsigned": {},
    }
    signed = {"rotated": "lab-2", "next-keys": "lab-2", "after-next": "lab-3", "strange": "nobodys", "unsigned": None}
    trusts = {"next-keys": ("lab-2", "lab-3"), "after-next": ("lab-2", "lab-3")}
    # All ask for composefs without fs-verity (D-115), which this machine's kernel does not have: with it
    # ostree reads all 11 GB at each deployment to work out by itself what the kernel would know.
    light = {"usr/lib/ostree/prepare-root.conf": b"[composefs]\nenabled = yes\n[sysroot]\nreadonly = true\n"}
    info = json.loads((Path(root) / "usr/share/tgos/image-info.json").read_text())
    more = {str(p.relative_to(over)): p.read_bytes() for p in Path(over).rglob("*") if p.is_file()} if over else {}
    for n, (name, files) in enumerate(kinds.items()):
        version, repo = f"{front}.{int(number) + n}", f"{OWNER}/tgos" + ("-nvidia" if "nvidia" in name else "")
        about = {**info, "tgos_version": version.split("-tgos.")[1], "image_version": version, "variant": "nvidia-open" if "nvidia" in name else "desktop"}
        keys = {path: s.public(key) for path, key in zip(KEY_FILES, trusts.get(name, ("lab-1", "lab-2")))}
        digest = s.derive(name, parent, {"usr/share/tgos-lab/name": name.encode(), "usr/share/tgos/image-info.json": json.dumps(about, indent=2).encode(),
                                         **more, **keys, **light, **files},
                          {"io.tgos.lab.edge": name, "org.opencontainers.image.version": version, "version": version}, n)
        s.tag(repo, about["tgos_version"], digest)
        s.sign(repo, "stable", digest, signed.get(name, "lab-1"))
        print(f"{name:10} {version} {digest}")
    if "0.1.6" in s.load(s.names):                           # the oldest published version as it is, but for the keys
        digest = s.derive("first", "0.1.6", {"usr/share/tgos-lab/name": b"first", **{path: s.public(key) for path, key in zip(KEY_FILES, ("lab-1", "lab-2"))}},
                          {"io.tgos.lab.edge": "first"}, 0)
        s.sign(f"{OWNER}/tgos", "stable", digest, "lab-1")
        print(f"first      0.1.6 {digest}")


if __name__ == "__main__":
    store = Store(Path(sys.argv[1]))
    {"pull": pull, "named": named, "built": built, "edges": edges}[sys.argv[2]](store, *sys.argv[3:])
