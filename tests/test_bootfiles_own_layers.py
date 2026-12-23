"""E-257: tools/bootfiles.py reads, from a registry, the layers that TGOS's own build added on top of its base.

`tools/bootfiles.py read|add --registry` streams only the layers whose history names `rpm/kernel-core` or `initramfs.img`
(how Bazzite's chunked images are cut). A TGOS image is its Bazzite base plus the layers of TGOS's build
(image/Containerfile), and those carry no such label. Until now TGOS left the kernel and the initramfs alone, so the
labelled layers held the image's files. Once TGOS builds its own initramfs (D-115), its file sits in TGOS's layer, and
the old reader recorded the base's initramfs for a TGOS release without a word (review RG-1 of E-254). Release step 7 would then
have listed a digest that no PC with that release measures.

The reader now also reads every layer the TGOS build added: the image names its base (label `io.tgos.base.image`, pinned),
the base's uncompressed layer digests (`rootfs.diff_ids`) must be the first of the image's, and the layers after them are
TGOS's. A regular file in them replaces the labelled one, in layer order. A whiteout or a non-regular file that would hide
or redirect vmlinuz, initramfs.img or config makes the reader refuse ("mount the image and use --root"): from those, only
the merged file system tells what a PC boots. A fake registry serves the images; the network is not used.
Tests named test_control_* pass on the code before the change (dev e2b98ac); every other one fails there
(evidence/fixes/registry-own-layers/old-code-new-tests.txt). Section 4 came with the independent review (RR-1 to RR-3).
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import io
import json
import tarfile

import pytest

from kernel_image import bzimage  # noqa: E402
from test_boot_files import ROOT, fake_initramfs  # noqa: E402

GOOD = (ROOT / "tests/fixtures/kernel-config/7.3.6-ogc4.1.fc45.x86_64.lines").read_bytes()
PE = bzimage(GOOD)                  # a PE (its Authenticode digest is taken) and a kernel that carries GOOD inside (E-371)
KVER = "7.9.9-test.fc45.x86_64"
MOD = f"usr/lib/modules/{KVER}"
BASE_INITRD, TGOS_INITRD = fake_initramfs("the base's"), fake_initramfs("TGOS's own")      # read back since D-331 (records_state)
GZ = "application/vnd.oci.image.layer.v1.tar+gzip"


def sha(b: bytes) -> str:
    return "sha256:" + hashlib.sha256(b).hexdigest()


def hexsha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@pytest.fixture()
def tool():
    spec = importlib.util.spec_from_file_location("bootfiles_tool_e257", ROOT / "tools/bootfiles.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def layer(files: dict[str, bytes] | None = None, links: dict[str, str] | None = None,
          hard: dict[str, str] | None = None, dirs: tuple[str, ...] = (), prefix: str = "./") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name in dirs:
            info = tarfile.TarInfo(prefix + name)
            info.type = tarfile.DIRTYPE
            tar.addfile(info)
        for name, data in (files or {}).items():
            info = tarfile.TarInfo(prefix + name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(prefix + name)
            info.type, info.linkname = tarfile.SYMTYPE, target
            tar.addfile(info)
        for name, target in (hard or {}).items():
            info = tarfile.TarInfo(prefix + name)
            info.type, info.linkname = tarfile.LNKTYPE, target
            tar.addfile(info)
    return buf.getvalue()


def kernel_layer(initrd: bytes = BASE_INITRD) -> bytes:
    return layer({f"{MOD}/vmlinuz": PE, f"{MOD}/initramfs.img": initrd, f"{MOD}/config": GOOD})


BASE_LAYERS = [("chunkah rpm/tailscale", lambda: layer({"usr/bin/tailscale": b"x"})),
               ("chunkah rpm/kernel-core", kernel_layer),
               ("chunkah rpm/bash", lambda: layer({"usr/bin/bash": b"y"}))]


class Registry:
    """Images by repository; `_get` serves any blob or manifest by its digest, as ghcr.io does."""

    def __init__(self, monkeypatch, tool):
        self.blobs: dict[str, bytes] = {}
        self.seen: list[str] = []

        def get(url, token, accept=None):
            assert token == "t", token
            self.seen.append(url)
            return io.BytesIO(self.blobs[url.rsplit("/", 1)[1]])

        monkeypatch.setattr(tool, "_get", get)
        monkeypatch.setattr(tool.urllib.request, "urlopen", lambda url, timeout=None: io.BytesIO(b'{"token": "t"}'))

    def image(self, repo: str, layers: list[tuple[str, bytes]], labels: dict | None = None,
              diff_ids: list[str] | None = None) -> str:
        ids = [sha(gzip.decompress(b)) for _, b in layers] if diff_ids is None else diff_ids
        config = json.dumps({"config": {"Labels": labels or {}}, "rootfs": {"type": "layers", "diff_ids": ids},
                             "history": [{"created_by": h} for h, _ in layers]}).encode()
        manifest = json.dumps({"config": {"digest": sha(config)},
                               "layers": [{"digest": sha(b), "mediaType": GZ, "size": len(b)} for _, b in layers]}).encode()
        for b in [config, manifest] + [b for _, b in layers]:
            self.blobs[sha(b)] = b
        return f"ghcr.io/{repo}@{sha(manifest)}"

    def base(self) -> tuple[str, list[tuple[str, bytes]]]:
        layers = [(h, make()) for h, make in BASE_LAYERS]
        return self.image("ublue-os/bazzite", layers), layers

    def tgos(self, *own: bytes, base: str | None = None, base_layers=None, labels: dict | None = None,
             diff_ids: list[str] | None = None) -> str:
        if base is None:
            base, base_layers = self.base()
        tgos_labels = {"io.tgos.version": "9.9.9", "io.tgos.base.image": base} if labels is None else labels
        layers = list(base_layers) + [("|11 BASE_DIGEST=... /bin/sh -c bash /ctx/image/build/build.sh", b) for b in own]
        return self.image("mattgrass2001-bit/tgos", layers, tgos_labels, diff_ids)


def initrd_of(got: list[dict]) -> str:
    assert len(got) == 1, got
    return got[0]["initrd"][0]["sha256"]


# =========================================================================================================================
# 1. What a TGOS build put in its own layers is what is read
# =========================================================================================================================
def test_an_initramfs_the_tgos_build_replaced_is_read_from_its_layer(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    ref = reg.tgos(layer({f"{MOD}/initramfs.img": TGOS_INITRD, "usr/lib/tgos/x": b"z"}))
    got = tool.registry_boot_files(ref)
    assert initrd_of(got) == hexsha(TGOS_INITRD), "the base's labelled initramfs was read, not the image's own"
    assert got[0]["initrd"][0]["size"] == len(TGOS_INITRD)
    assert got[0]["vmlinuz_sha256"] == hexsha(PE)                      # the kernel is still the base's, from its layer


def test_control_a_tgos_image_that_leaves_the_boot_files_alone_reads_the_bases(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    got = tool.registry_boot_files(reg.tgos(layer({"usr/lib/tgos/x": b"z"}), layer({"etc/tgos": b"w"})))
    assert initrd_of(got) == hexsha(BASE_INITRD) and got[0]["kernel_config_problems"] == []


def test_control_a_bazzite_base_reads_as_before(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    ref, _ = reg.base()
    assert initrd_of(tool.registry_boot_files(ref)) == hexsha(BASE_INITRD)


def test_the_last_of_two_tgos_layers_wins(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    ref = reg.tgos(layer({f"{MOD}/initramfs.img": fake_initramfs("first")}), layer({f"{MOD}/initramfs.img": TGOS_INITRD}))
    assert initrd_of(tool.registry_boot_files(ref)) == hexsha(TGOS_INITRD)


def test_a_kernel_config_the_tgos_build_replaced_is_judged(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    bad = GOOD.replace(b"# CONFIG_CMDLINE_BOOL is not set\n", b"CONFIG_CMDLINE_BOOL=y\n")
    assert bad != GOOD
    got = tool.registry_boot_files(reg.tgos(layer({f"{MOD}/config": bad})))
    assert any("CONFIG_CMDLINE_BOOL=y" in p for p in got[0]["kernel_config_problems"]), got


def test_a_kernel_the_tgos_build_replaced_is_read(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    other = PE + b"\0" * 512
    got = tool.registry_boot_files(reg.tgos(layer({f"{MOD}/vmlinuz": other})))
    assert got[0]["vmlinuz_sha256"] == hexsha(other) and got[0]["vmlinuz_size"] == len(other)


def test_a_kernel_only_in_a_tgos_layer_is_read(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    k2 = "7.9.10-test.fc45.x86_64"
    files = {f"usr/lib/modules/{k2}/vmlinuz": PE, f"usr/lib/modules/{k2}/initramfs.img": TGOS_INITRD,
             f"usr/lib/modules/{k2}/config": GOOD}
    got = tool.registry_boot_files(reg.tgos(layer(files)))
    assert sorted(b["kernel_version"] for b in got) == sorted([KVER, k2]), got


@pytest.mark.parametrize("prefix", ["", "/", "./"], ids=["bare", "absolute", "dot"])
def test_names_are_read_however_the_layer_writes_them(monkeypatch, tool, prefix):
    reg = Registry(monkeypatch, tool)
    ref = reg.tgos(layer({f"{MOD}/initramfs.img": TGOS_INITRD}, prefix=prefix))
    assert initrd_of(tool.registry_boot_files(ref)) == hexsha(TGOS_INITRD)


def test_the_tool_lists_the_tgos_initramfs_as_a_new_entry_not_under_the_bases(monkeypatch, tool, tmp_path, capsys):
    reg = Registry(monkeypatch, tool)
    base, base_layers = reg.base()
    lst = tmp_path / "list.json"
    lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": []}))
    add = ["--file", str(lst), "add", "--image", "tgos", "--base", base]
    assert tool.main(add + ["--release", "9.9.8", "--registry", base]) == 0
    ref = reg.tgos(layer({f"{MOD}/initramfs.img": TGOS_INITRD}), base=base, base_layers=base_layers)
    assert tool.main(add + ["--release", "9.9.9", "--registry", ref, "--published", ref]) == 0
    entries = json.loads(lst.read_text())["entries"]
    assert [(e["releases"], e["initrd"][0]["sha256"]) for e in entries] == [
        (["9.9.8"], hexsha(BASE_INITRD)), (["9.9.9"], hexsha(TGOS_INITRD))], entries
    assert entries[1]["published_images"] == [ref] and "new entry" in capsys.readouterr().out


# =========================================================================================================================
# 2. What only the merged file system can tell: refused
# =========================================================================================================================
OPQ = ".wh..wh..opq"


@pytest.mark.parametrize("own", [
    lambda: layer({f"{MOD}/.wh.initramfs.img": b""}),
    lambda: layer({f"{MOD}/.wh.vmlinuz": b""}),
    lambda: layer({f"{MOD}/.wh.config": b""}),
    lambda: layer({f"usr/lib/modules/.wh.{KVER}": b""}),
    lambda: layer({"usr/lib/.wh.modules": b""}),
    lambda: layer({"usr/.wh.lib": b""}),
    lambda: layer({".wh.usr": b""}),
    lambda: layer({".wh.usr": b""}, prefix=""),
    lambda: layer({f"{MOD}/{OPQ}": b""}),
    lambda: layer({f"usr/lib/modules/{OPQ}": b""}),
    lambda: layer({f"usr/lib/{OPQ}": b""}),
    lambda: layer({f"usr/{OPQ}": b""}),
    lambda: layer({OPQ: b""}),
], ids=["initramfs", "vmlinuz", "config", "kernel-dir", "modules", "lib", "usr", "usr-bare", "opaque-kernel-dir",
        "opaque-modules", "opaque-lib", "opaque-usr", "opaque-root"])
def test_a_whiteout_over_the_boot_files_is_refused(monkeypatch, tool, own):
    reg = Registry(monkeypatch, tool)
    with pytest.raises(SystemExit, match="use --root"):
        tool.registry_boot_files(reg.tgos(own()))


def test_control_a_whiteout_elsewhere_is_no_reason(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    own = layer({"etc/.wh.motd": b"", f"usr/share/{OPQ}": b"", f"{MOD}/kernel/drivers/.wh.x.ko.xz": b"",
                 "usr/lib/.wh.modules-load.d": b""})
    assert initrd_of(tool.registry_boot_files(reg.tgos(own))) == hexsha(BASE_INITRD)


@pytest.mark.parametrize("own", [
    lambda: layer(links={f"{MOD}/initramfs.img": "/boot/elsewhere.img"}),
    lambda: layer(links={f"{MOD}/vmlinuz": "../../../../boot/vmlinuz"}),
    lambda: layer(hard={f"{MOD}/initramfs.img": "usr/lib/tgos/initramfs.img"}),
    lambda: layer(links={f"usr/lib/modules/{KVER}": "/var/kernel"}),
    lambda: layer(links={"usr/lib/modules": "/var/modules"}),
    lambda: layer(links={"usr/lib": "/var/lib"}),
    lambda: layer(dirs=(f"{MOD}/initramfs.img",)),
], ids=["symlinked-initramfs", "symlinked-vmlinuz", "hardlinked-initramfs", "symlinked-kernel-dir", "symlinked-modules",
        "symlinked-lib", "initramfs-as-directory"])
def test_a_boot_file_or_its_directory_that_is_no_regular_file_is_refused(monkeypatch, tool, own):
    reg = Registry(monkeypatch, tool)
    with pytest.raises(SystemExit, match="use --root"):
        tool.registry_boot_files(reg.tgos(own()))


def test_directories_in_a_tgos_layer_are_no_reason(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    own = layer({f"{MOD}/initramfs.img": TGOS_INITRD}, dirs=("usr", "usr/lib", "usr/lib/modules", MOD))
    assert initrd_of(tool.registry_boot_files(reg.tgos(own))) == hexsha(TGOS_INITRD)


# =========================================================================================================================
# 3. Which layers are TGOS's: only what the image's base and its own config say together
# =========================================================================================================================
def test_an_image_whose_first_layers_are_not_its_bases_is_refused(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    base, base_layers = reg.base()
    other = [base_layers[0], ("chunkah rpm/kernel-core", kernel_layer(b"changed")), base_layers[2]]
    with pytest.raises(SystemExit, match="use --root"):
        tool.registry_boot_files(reg.tgos(layer({"usr/lib/tgos/x": b"z"}), base=base, base_layers=other))


def test_an_image_with_no_layer_above_its_base_is_refused(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    with pytest.raises(SystemExit, match="use --root"):
        tool.registry_boot_files(reg.tgos())


def test_an_image_whose_layer_digests_do_not_pair_with_its_layers_is_refused(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    base, base_layers = reg.base()
    first = layer({"usr/lib/tgos/x": b"z"})
    ids = [sha(gzip.decompress(b)) for _, b in base_layers] + [sha(gzip.decompress(first))]   # the second has none
    with pytest.raises(SystemExit, match="use --root"):
        tool.registry_boot_files(reg.tgos(first, layer({f"{MOD}/initramfs.img": TGOS_INITRD}), base=base,
                                          base_layers=base_layers, diff_ids=ids))


@pytest.mark.parametrize("labels", [
    {"io.tgos.version": "9.9.9"},
    {"io.tgos.version": "9.9.9", "io.tgos.base.image": "ghcr.io/ublue-os/bazzite:stable"},
    {"io.tgos.version": "9.9.9", "io.tgos.base.image": ""},
], ids=["no-base", "base-by-tag", "empty-base"])
def test_a_tgos_image_that_does_not_name_its_base_by_digest_is_refused(monkeypatch, tool, labels):
    reg = Registry(monkeypatch, tool)
    with pytest.raises(SystemExit, match="use --root"):
        tool.registry_boot_files(reg.tgos(layer({f"{MOD}/initramfs.img": TGOS_INITRD}), labels=labels))


def test_the_base_named_is_fetched_by_its_digest(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    base, base_layers = reg.base()
    tool.registry_boot_files(reg.tgos(layer({"usr/lib/tgos/x": b"z"}), base=base, base_layers=base_layers))
    digest = base.split("@", 1)[1]
    assert f"https://ghcr.io/v2/ublue-os/bazzite/manifests/{digest}" in reg.seen, reg.seen


# =========================================================================================================================
# 4. Independent review (evidence/fixes/registry-own-layers/review/REPORT.md): writing through a link
# =========================================================================================================================
def ordered_layer(*members: tuple[str, str, bytes | str]) -> bytes:
    """A layer whose members come in the order given: ("file", name, data), ("link", name, target) or ("dir", name, "")."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for kind, name, value in members:
            info = tarfile.TarInfo("./" + name)
            if kind == "file":
                info.size = len(value)
                tar.addfile(info, io.BytesIO(value))
                continue
            info.type = tarfile.SYMTYPE if kind == "link" else tarfile.DIRTYPE
            info.linkname = value if kind == "link" else ""
            tar.addfile(info)
    return buf.getvalue()


@pytest.mark.parametrize("own", [
    lambda: [ordered_layer(("link", "usr/lib/alias", "modules"), ("file", f"usr/lib/alias/{KVER}/initramfs.img", TGOS_INITRD))],
    lambda: [ordered_layer(("link", "usr/lib/alias", "modules")),
             ordered_layer(("file", f"usr/lib/alias/{KVER}/initramfs.img", TGOS_INITRD))],
    lambda: [ordered_layer(("link", "usr/x", "lib"), ("file", f"usr/x/modules/{KVER}/vmlinuz", PE))],
    lambda: [ordered_layer(("link", "usr/share/a", "../lib/modules"), ("file", "usr/share/a/b", b"c"))],
], ids=["same-layer", "next-layer", "vmlinuz-two-levels", "elsewhere"])
def test_a_member_below_a_link_a_tgos_layer_made_is_refused(monkeypatch, tool, own):
    """RR-1: an extracting tool writes such a member through the link, so it can land on a boot file under another name."""
    reg = Registry(monkeypatch, tool)
    with pytest.raises(SystemExit, match="use --root"):
        tool.registry_boot_files(reg.tgos(*own()))


def test_control_a_link_that_a_tgos_layer_replaced_with_a_directory_is_no_reason(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    own = ordered_layer(("link", "usr/share/a", "b"), ("dir", "usr/share/a", ""), ("file", "usr/share/a/c", b"d"),
                        ("link", "usr/lib/systemd/system/multi-user.target.wants/x.service", "../x.service"))
    assert initrd_of(tool.registry_boot_files(reg.tgos(own))) == hexsha(BASE_INITRD)


def test_a_member_below_lib_is_refused(monkeypatch, tool):
    """RR-2: Fedora's /lib is a link to usr/lib (usr-merge), so lib/modules/<version>/initramfs.img is a boot file."""
    reg = Registry(monkeypatch, tool)
    with pytest.raises(SystemExit, match="use --root"):
        tool.registry_boot_files(reg.tgos(layer({f"lib/modules/{KVER}/initramfs.img": TGOS_INITRD})))


@pytest.mark.parametrize("inner", [{"Labels": ["io.tgos.base.image"]}, {"Labels": "io.tgos.version"}, ["Labels"]],
                         ids=["labels-list", "labels-text", "config-list"])
def test_a_config_of_odd_shape_is_refused_cleanly(monkeypatch, tool, inner):
    """RR-3: a refusal, not an AttributeError."""
    reg = Registry(monkeypatch, tool)
    base, base_layers = reg.base()
    ref = reg.tgos(layer({"usr/lib/tgos/x": b"z"}), base=base, base_layers=base_layers)
    manifest = json.loads(reg.blobs[ref.split("@", 1)[1]])
    config = json.loads(reg.blobs[manifest["config"]["digest"]])
    config["config"] = inner
    body = json.dumps(config).encode()
    manifest["config"]["digest"] = sha(body)
    mbody = json.dumps(manifest).encode()
    reg.blobs[sha(body)], reg.blobs[sha(mbody)] = body, mbody
    with pytest.raises(SystemExit, match="use --root"):
        tool.registry_boot_files(f"ghcr.io/mattgrass2001-bit/tgos@{sha(mbody)}")
