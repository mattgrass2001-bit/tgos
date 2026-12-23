"""E-254: the image build and tools/bootfiles.py refuse a kernel that D-125 does not hold for.

D-125 (K-10, KI-150) shows that a kernel GRUB started without its initrd stops before user space. That rests on how the
kernel was built: no initramfs of its own, no kernel parameters of its own, no embedded boot configuration. These tests
check that a kernel built otherwise never reaches an image (check_image_root, image/build/build.sh section 8b) or the
published list (tools/bootfiles.py add), from an image root and from a registry. Each fails on dev 45c4dd8.
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from test_boot_files import ROOT, fake_initramfs, fake_root, ref, write_kernel  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/kernel-config/7.3.6-ogc4.1.fc45.x86_64.lines"
GOOD = FIXTURE.read_text()
TOOL = [sys.executable, "-I", str(ROOT / "tools/bootfiles.py")]


def problems(text: str) -> list[str]:
    from tgos.policy.bootfiles import kernel_config_problems
    return kernel_config_problems(text)


def swap(old: str, new: str, text: str = GOOD) -> str:
    assert text.count(old + "\n") == 1, old
    return text.replace(old + "\n", new + "\n" if new else "")


# =========================================================================================================================
# 1. The rule on a config file's text
# =========================================================================================================================
def test_the_published_kernels_config_passes():
    """0.1.7, 0.1.8 and the bases of the next build: evidence/fixes/ki150/gate/real-configs.txt (full files)."""
    assert problems(GOOD) == []
    assert "c81f25ce06d2f142d20932c71a1eaa943b707181024c14b63a8e2be145f0d3f4" in GOOD


@pytest.mark.parametrize("text, key", [
    (swap('CONFIG_INITRAMFS_SOURCE=""', 'CONFIG_INITRAMFS_SOURCE="/usr/src/initramfs.cpio"'), "CONFIG_INITRAMFS_SOURCE"),
    (swap('CONFIG_INITRAMFS_SOURCE=""', 'CONFIG_INITRAMFS_SOURCE=" "'), "CONFIG_INITRAMFS_SOURCE"),
    (swap('CONFIG_INITRAMFS_SOURCE=""', ""), "CONFIG_INITRAMFS_SOURCE is not named"),
    (swap("CONFIG_BLK_DEV_INITRD=y", "# CONFIG_BLK_DEV_INITRD is not set"), "CONFIG_BLK_DEV_INITRD is not set"),
    (swap("CONFIG_X86_64=y", ""), "CONFIG_X86_64 is not named"),
    (swap("# CONFIG_CMDLINE_BOOL is not set", 'CONFIG_CMDLINE_BOOL=y\nCONFIG_CMDLINE="root=/dev/sda3"'),
     "CONFIG_CMDLINE_BOOL=y"),
    (swap("# CONFIG_CMDLINE_BOOL is not set", 'CONFIG_CMDLINE_BOOL=y\nCONFIG_CMDLINE="root=/dev/sda3"'), "CONFIG_CMDLINE="),
    (swap("# CONFIG_CMDLINE_BOOL is not set", "CONFIG_CMDLINE_BOOL=y"), "CONFIG_CMDLINE_BOOL=y"),
    (swap("# CONFIG_CMDLINE_BOOL is not set", ""), "CONFIG_CMDLINE_BOOL is not named"),
    (GOOD + 'CONFIG_CMDLINE=""\n', "CONFIG_CMDLINE="),
    (GOOD + "CONFIG_CMDLINE_OVERRIDE=y\n", "CONFIG_CMDLINE_OVERRIDE"),
    (swap("# CONFIG_BOOT_CONFIG_EMBED is not set", 'CONFIG_BOOT_CONFIG_EMBED=y\nCONFIG_BOOT_CONFIG_EMBED_FILE="/b"'),
     "CONFIG_BOOT_CONFIG_EMBED=y"),
    (swap("# CONFIG_BOOT_CONFIG_EMBED is not set", 'CONFIG_BOOT_CONFIG_EMBED=y\nCONFIG_BOOT_CONFIG_EMBED_FILE="/b"'),
     "CONFIG_BOOT_CONFIG_EMBED_FILE"),
    (GOOD + 'CONFIG_INITRAMFS_SOURCE="/x"\n', "CONFIG_INITRAMFS_SOURCE is named twice"),
    (GOOD + 'CONFIG_INITRAMFS_SOURCE=""\n', "CONFIG_INITRAMFS_SOURCE is named twice"),
    (GOOD + "CONFIG_CMDLINE_BOOL=y\n", "CONFIG_CMDLINE_BOOL is named twice"),
    (GOOD + "# CONFIG_CMDLINE_BOOL is not set\n", "CONFIG_CMDLINE_BOOL is named twice"),
    (swap("# CONFIG_BOOT_CONFIG_EMBED is not set", ""), "CONFIG_BOOT_CONFIG_EMBED is not named"),
    ("", "CONFIG_X86_64 is not named"),
    ("not a kernel config\n", "CONFIG_INITRAMFS_SOURCE is not named"),
    (swap("CONFIG_IKCONFIG=y", "CONFIG_IKCONFIG=m"), "CONFIG_IKCONFIG"),                 # E-371: a module holds it,
    (swap("CONFIG_IKCONFIG=y", ""), "CONFIG_IKCONFIG is not named"),                     # vmlinuz does not
], ids=["initramfs-source", "initramfs-space", "initramfs-missing", "no-initrd-support", "not-x86-64",
        "cmdline-bool+cmdline", "cmdline-value", "cmdline-bool", "cmdline-bool-missing", "cmdline-empty-alone",
        "cmdline-override", "bootconfig-embed", "bootconfig-embed-file", "twice-set", "twice-same", "twice-off-then-on",
        "twice-off", "embed-not-named", "empty", "garbage", "ikconfig-module", "ikconfig-missing"])
def test_a_kernel_built_otherwise_is_refused(text, key):
    got = problems(text)
    assert any(key in p for p in got), got


@pytest.mark.parametrize("text", [
    GOOD.replace("\n", "\r\n"),                                                       # CRLF: the same file
    swap("# CONFIG_BOOT_CONFIG_FORCE is not set", "CONFIG_BOOT_CONFIG_FORCE=y"),     # only reads the measured initrd
    swap("# CONFIG_CMDLINE_PARTITION is not set", "CONFIG_CMDLINE_PARTITION=y"),     # a name that starts the same
    swap("CONFIG_BOOT_CONFIG=y", "# CONFIG_BOOT_CONFIG is not set"),
    GOOD + "CONFIG_LOCALVERSION=\"\"\n# a comment\n\n",
    swap("# CONFIG_BOOT_CONFIG_EMBED is not set", "", swap("CONFIG_BOOT_CONFIG=y", "# CONFIG_BOOT_CONFIG is not set")),
], ids=["crlf", "bootconfig-force", "cmdline-partition", "no-bootconfig", "other-lines", "no-bootconfig-no-embed"])
def test_control_other_options_do_not_matter(text):
    assert problems(text) == []


def test_a_full_size_config_is_read_quickly_and_judged_by_its_lines():
    """Review RG-7: the real files are about 300 KB (evidence/fixes/ki150/gate/real-configs.txt has the full runs)."""
    import time
    def filler(tag: str) -> str:
        return "".join(f"CONFIG_{tag}_{i}=y\n# CONFIG_{tag}_OFF_{i} is not set\n" for i in range(4000))
    start = time.monotonic()
    assert problems(filler("A") + GOOD + filler("B")) == []
    bad = problems(filler("A") + swap('CONFIG_INITRAMFS_SOURCE=""', 'CONFIG_INITRAMFS_SOURCE="x"') + filler("B"))
    assert any("INITRAMFS_SOURCE" in p for p in bad) and time.monotonic() - start < 5, bad


# =========================================================================================================================
# 2. The image build's gate (check_image_root)
# =========================================================================================================================
def gate(root: Path, entry: dict) -> list[str]:
    from tgos.policy.bootfiles import check_image_root
    return check_image_root(root, "tgos", ref([entry]))


def config_of(root: Path, entry: dict) -> Path:
    return root / "usr/lib/modules" / entry["kernel_version"] / "config"


def test_control_the_gate_passes_a_listed_kernel_built_as_d125_needs(tmp_path):
    root, entry = fake_root(tmp_path)
    assert gate(root, entry) == []


def test_the_gate_stops_a_listed_kernel_with_an_initramfs_of_its_own(tmp_path):
    root, entry = fake_root(tmp_path)
    write_kernel(root, entry, swap('CONFIG_INITRAMFS_SOURCE=""', 'CONFIG_INITRAMFS_SOURCE="/usr/src/i.cpio"'))
    got = gate(root, entry)
    assert len(got) == 1 and got[0].startswith(f"tgos {entry['kernel_version']}: ") and "INITRAMFS_SOURCE" in got[0], got


def test_the_gate_stops_a_listed_kernel_with_parameters_of_its_own(tmp_path):
    root, entry = fake_root(tmp_path)
    write_kernel(root, entry, swap("# CONFIG_CMDLINE_BOOL is not set", "CONFIG_CMDLINE_BOOL=y"))
    got = gate(root, entry)
    assert len(got) == 1 and "CONFIG_CMDLINE_BOOL=y" in got[0], got


def test_the_gate_stops_a_kernel_without_a_config(tmp_path):
    root, entry = fake_root(tmp_path)
    config_of(root, entry).unlink()
    got = gate(root, entry)
    assert len(got) == 1 and "no config next to vmlinuz" in got[0], got


def test_the_gate_stops_a_config_that_is_a_directory(tmp_path):
    root, entry = fake_root(tmp_path)
    config_of(root, entry).unlink()
    config_of(root, entry).mkdir()
    got = gate(root, entry)
    assert len(got) == 1 and "no config next to vmlinuz" in got[0], got


def test_the_gate_does_not_follow_a_linked_config(tmp_path):
    root, entry = fake_root(tmp_path)
    (tmp_path / "good").write_text(GOOD)
    config_of(root, entry).unlink()
    config_of(root, entry).symlink_to(tmp_path / "good")      # in a mounted image an absolute link reads this machine
    got = gate(root, entry)
    assert len(got) == 1 and "symbolic link" in got[0], got


def test_the_gate_does_not_read_an_oversized_config(tmp_path):
    root, entry = fake_root(tmp_path)
    config_of(root, entry).write_text(GOOD + "#" * (4 << 20))
    got = gate(root, entry)
    assert len(got) == 1 and "larger than" in got[0], got


def test_the_gate_names_both_reasons_of_an_unlisted_kernel_built_otherwise(tmp_path):
    root, entry = fake_root(tmp_path)
    write_kernel(root, entry, GOOD + "CONFIG_CMDLINE_OVERRIDE=y\n")
    entry["vmlinuz_sha256"] = "00" * 32
    got = gate(root, entry)
    assert len(got) == 2 and any("CMDLINE_OVERRIDE" in p for p in got) and any("is not in test list" in p for p in got)


# =========================================================================================================================
# 3. tools/bootfiles.py from an image root
# =========================================================================================================================
def empty_list(tmp_path: Path) -> Path:
    lst = tmp_path / "list.json"
    lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": []}))
    return lst


ADD = ["add", "--image", "tgos", "--release", "9.9.9", "--base", "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64]


def test_the_tool_does_not_publish_a_kernel_built_otherwise(tmp_path):
    root, entry = fake_root(tmp_path)
    write_kernel(root, entry, swap("# CONFIG_CMDLINE_BOOL is not set", "CONFIG_CMDLINE_BOOL=y"))
    lst = empty_list(tmp_path)
    before = lst.read_bytes()
    r = subprocess.run(TOOL + ["--file", str(lst)] + ADD + ["--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 1 and lst.read_bytes() == before, r.stdout + r.stderr
    assert "CONFIG_CMDLINE_BOOL=y" in r.stderr and "not changed" in r.stderr, r.stderr


def test_the_tool_reads_and_names_a_kernel_built_otherwise(tmp_path):
    root, entry = fake_root(tmp_path)
    config_of(root, entry).unlink()
    r = subprocess.run(TOOL + ["read", "--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 1 and "no config next to vmlinuz" in r.stderr, r.stdout + r.stderr
    got = json.loads(r.stdout)[0]
    assert got["vmlinuz_sha256"] == entry["vmlinuz_sha256"] and got["kernel_config_problems"], got


def test_control_the_tool_reads_and_adds_a_kernel_built_as_d125_needs(tmp_path):
    root, _ = fake_root(tmp_path)
    r = subprocess.run(TOOL + ["read", "--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 0 and json.loads(r.stdout)[0]["kernel_config_problems"] == [], r.stdout + r.stderr
    lst = empty_list(tmp_path)
    r = subprocess.run(TOOL + ["--file", str(lst)] + ADD + ["--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 0 and "new entry" in r.stdout, r.stdout + r.stderr
    assert "kernel_config_problems" not in lst.read_text()           # the list holds digests only


# =========================================================================================================================
# 4. tools/bootfiles.py from a registry (a fake one: the network is not used)
# =========================================================================================================================
@pytest.fixture()
def tool():
    spec = importlib.util.spec_from_file_location("bootfiles_tool_e254", ROOT / "tools/bootfiles.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


KVER = "7.9.9-test.fc45.x86_64"


def layer(files: dict[str, bytes | None], links: dict[str, str] | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo("./" + name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo("./" + name)
            info.type, info.linkname = tarfile.SYMTYPE, target
            tar.addfile(info)
    return buf.getvalue()


def registry(monkeypatch, tool, blob: bytes, own: bytes | None = None) -> str:
    """Serve one image with one layer labelled rpm/kernel-core (and, with `own`, a layer of TGOS's build after it);
    return its pinned reference."""
    def sha(b: bytes) -> str:
        return "sha256:" + hashlib.sha256(b).hexdigest()
    layers = [blob] + ([own] if own is not None else [])
    history = [{"created_by": "chunkah rpm/kernel-core"}] + ([{"created_by": "tgos build"}] if own is not None else [])
    config = json.dumps({"history": history}).encode()
    manifest = json.dumps({"config": {"digest": sha(config)},
                           "layers": [{"digest": sha(b), "mediaType": "application/vnd.oci.image.layer.v1.tar+gzip"}
                                      for b in layers]}).encode()
    blobs = {sha(manifest): manifest, sha(config): config} | {sha(b): b for b in layers}
    if own is not None:                         # _own_layers itself: tests/test_bootfiles_own_layers.py
        monkeypatch.setattr(tool, "_own_layers", lambda ref, manifest, config: {1})

    def get(url, token, accept=None):
        assert token == "t", token
        return io.BytesIO(blobs[url.rsplit("/", 1)[1]])

    monkeypatch.setattr(tool, "_get", get)
    monkeypatch.setattr(tool.urllib.request, "urlopen", lambda url, timeout=None: io.BytesIO(b'{"token": "t"}'))
    return f"ghcr.io/test/kernel@{sha(manifest)}"


def kernel_files(config: bytes | None = GOOD.encode(), inside: bytes | None = None) -> dict[str, bytes]:
    """A kernel, its initramfs and its config file; the kernel carries `inside` (default: the same config) (E-371)."""
    from kernel_image import bzimage
    d = f"usr/lib/modules/{KVER}/"
    files = {d + "vmlinuz": bzimage(inside or config or GOOD.encode()), d + "initramfs.img": fake_initramfs()}
    if config is not None:
        files[d + "config"] = config
    return files


def test_control_a_registry_kernel_built_as_d125_needs_has_no_problem(monkeypatch, tool):
    ref_ = registry(monkeypatch, tool, layer(kernel_files() | {"usr/lib/modules/6.0.0-old/config": b"x"}))
    got = tool.registry_boot_files(ref_)
    assert [(b["kernel_version"], b["kernel_config_problems"]) for b in got] == [(KVER, [])], got   # a lone config: no kernel


@pytest.mark.parametrize("blob, why", [
    (lambda: layer(kernel_files(swap("# CONFIG_CMDLINE_BOOL is not set", "CONFIG_CMDLINE_BOOL=y").encode())),
     "CONFIG_CMDLINE_BOOL=y"),
    (lambda: layer(kernel_files(None)), "no config next to vmlinuz in the labelled layers"),
    (lambda: layer(kernel_files(None), {f"usr/lib/modules/{KVER}/config": "/etc/hostname"}), "no regular file"),
    (lambda: layer(kernel_files(GOOD.encode() + b"#" * (4 << 20))), "larger than"),
    (lambda: layer(kernel_files(GOOD.encode(), inside=swap("# CONFIG_CMDLINE_BOOL is not set", "CONFIG_CMDLINE_BOOL=y").encode())),
     "is not the config the kernel carries inside"),
], ids=["cmdline-bool", "no-config", "linked-config", "oversized", "not-the-kernels"])
def test_a_registry_kernel_built_otherwise_is_named(monkeypatch, tool, blob, why):
    got = tool.registry_boot_files(registry(monkeypatch, tool, blob()))
    assert len(got) == 1 and any(why in p for p in got[0]["kernel_config_problems"]), got


def test_a_tgos_layer_that_replaces_the_kernel_but_not_its_config_is_named(monkeypatch, tool):
    """E-371: the config file is compared with the kernel that the image ends up with, not the labelled layer's."""
    from kernel_image import bzimage
    other = bzimage(swap("# CONFIG_CMDLINE_BOOL is not set", "CONFIG_CMDLINE_BOOL=y").encode())
    got = tool.registry_boot_files(registry(monkeypatch, tool, layer(kernel_files()),
                                            own=layer({f"usr/lib/modules/{KVER}/vmlinuz": other})))
    assert len(got) == 1 and got[0]["vmlinuz_sha256"] == hashlib.sha256(other).hexdigest(), got
    assert any("is not the config the kernel carries inside" in p for p in got[0]["kernel_config_problems"]), got
    same = tool.registry_boot_files(registry(monkeypatch, tool, layer(kernel_files()),           # control: the same kernel
                                             own=layer({f"usr/lib/modules/{KVER}/vmlinuz": bzimage(GOOD.encode())})))
    assert same[0]["kernel_config_problems"] == [], same


def test_the_tool_does_not_publish_a_registry_kernel_built_otherwise(monkeypatch, tool, tmp_path, capsys):
    ref_ = registry(monkeypatch, tool, layer(kernel_files(GOOD.encode() + b'CONFIG_CMDLINE="init=/bin/sh"\n')))
    lst = empty_list(tmp_path)
    before = lst.read_bytes()
    assert tool.main(["--file", str(lst)] + ADD + ["--registry", ref_]) == 1
    assert lst.read_bytes() == before
    assert "CONFIG_CMDLINE=" in capsys.readouterr().err


# =========================================================================================================================
# 5. Where the gate runs
# =========================================================================================================================
def test_the_build_gate_runs_check_image_root_on_the_images_own_root():
    """image/build/build.sh section 8b calls check_image_root on the image's own root, which reads the kernel's config
    (section 2 above), so a base whose kernel D-125 does not hold for stops the build."""
    text = (ROOT / "image/build/build.sh").read_text()
    gate_text = text[text.index("# --- 8b. "):text.index("# --- 9. ")]
    assert 'check_image_root(Path("/"), image, listed)' in gate_text, gate_text
