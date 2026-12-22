"""E-371 (review RG-3 of E-254): the build gate and tools/bootfiles.py judge a kernel's options by its config file,
usr/lib/modules/<version>/config. That file is what the kernel package says; the kernel itself carries its config inside
(CONFIG_IKCONFIG=y), and the file is taken only when it is that one byte for byte. The kernel of 0.1.8 passes
(evidence/fixes/kernel-embedded-config/)."""
from __future__ import annotations

import gzip
import json
import lzma
import os
import shutil
import struct
import subprocess
import sys
import tracemalloc
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kernel_image import bzimage, compress, vmlinux  # noqa: E402
from test_boot_files import KERNEL_CONFIG, ROOT, fake_root, ref, write_kernel  # noqa: E402

from tgos.policy import bootfiles  # noqa: E402
from tgos.policy.bootfiles import embedded_kernel_config, kernel_config_match_problems  # noqa: E402

CONFIG = KERNEL_CONFIG.read_bytes()
OTHER = CONFIG.replace(b"# CONFIG_CMDLINE_BOOL is not set", b"CONFIG_CMDLINE_BOOL=y")


def reason(vmlinuz: bytes) -> str:
    with pytest.raises(ValueError) as exc:
        embedded_kernel_config(vmlinuz)
    return str(exc.value)


# --- reading the config out of the kernel --------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["gzip", "xz", "zstd"])
def test_the_config_inside_is_read_from_each_payload_kind(kind):
    assert embedded_kernel_config(bzimage(CONFIG, kind)) == CONFIG
    assert kernel_config_match_problems(bzimage(CONFIG, kind), CONFIG) == []


def test_without_pythons_zstd_module_the_zstd_program_reads_it(monkeypatch):
    """The image build has Python 3.14's module; a checkout elsewhere may have only the program, which refuses the size
    the kernel appends after the stream: then the stream is read without it."""
    monkeypatch.setattr(bootfiles, "_zstd_module", lambda: None)
    image = bzimage(CONFIG, "zstd")
    if shutil.which("zstd"):
        assert embedded_kernel_config(image) == CONFIG
        assert embedded_kernel_config(bzimage(CONFIG, payload=compress(vmlinux(CONFIG), "zstd"))) == CONFIG  # no size
        assert "zstd stream is damaged" in reason(bzimage(CONFIG, payload=compress(vmlinux(CONFIG), "zstd")[:-300]))
    else:
        assert "neither Python's zstd module nor the zstd program" in reason(image)


def test_the_payload_can_start_after_the_setup_sectors():
    assert embedded_kernel_config(bzimage(CONFIG, offset=1024)) == CONFIG


@pytest.mark.parametrize("sects", [0, 4, 7])
def test_a_setup_sector_count_of_0_means_4(sects):
    image = bzimage(CONFIG, setup_sects=sects)
    assert image[0x1F1] == sects and embedded_kernel_config(image) == CONFIG


def _zeros(kind: str, size: int) -> bytes:
    """A small stream that decompresses to `size` zero bytes, made without holding them."""
    piece = bytes(1 << 20)
    if kind == "zstd":
        return subprocess.run(f"head -c {size} /dev/zero | zstd -q -c", shell=True, capture_output=True, check=True).stdout
    c = zlib.compressobj(9, zlib.DEFLATED, 31) if kind == "gzip" else lzma.LZMACompressor(lzma.FORMAT_XZ, preset=0)
    return b"".join(c.compress(piece) for _ in range(size >> 20)) + c.flush()


@pytest.mark.parametrize("kind, program", [("gzip", False), ("xz", False), ("zstd", False), ("zstd", True)],
                         ids=["gzip", "xz", "zstd-module", "zstd-program"])
def test_a_payload_that_grows_too_large_stops_while_it_is_unpacked(monkeypatch, kind, program):
    """A small file that would grow to 64 MiB is stopped just past the limit (1 MiB here, 512 MiB in use): not unpacked
    whole and then measured."""
    if kind == "zstd" and not shutil.which("zstd"):
        pytest.skip("the test makes its zstd stream with the zstd program")
    if kind == "zstd" and not program and bootfiles._zstd_module() is None:
        pytest.skip("no Python zstd module here (CI installs backports.zstd)")
    if program:
        monkeypatch.setattr(bootfiles, "_zstd_module", lambda: None)
    image = bzimage(CONFIG, payload=_zeros(kind, 64 << 20))
    monkeypatch.setattr(bootfiles, "VMLINUX_LIMIT", 1 << 20)
    tracemalloc.start()
    try:
        why = reason(image)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert "larger than 1048576 bytes" in why, why
    assert peak < 16 << 20, f"{peak} bytes held while reading"


@pytest.mark.parametrize("change, why", [
    (dict(magic=b"HdrX"), "no x86 bzImage"),
    (dict(version=0x0207), "older than 2.08"),
    (dict(length=1 << 30), "lies outside the file"),
    (dict(length=0), "lies outside the file"),
    (dict(payload=b"\x02\x21\x4c\x18" + bytes(64)), "not gzip, xz or zstd"),           # lz4
    (dict(payload=b"\x1f\x8b" + bytes(64)), "gzip stream is damaged"),
    (dict(payload=compress(vmlinux(CONFIG), "gzip")[:-200]), "ends early"),
    (dict(payload=compress(vmlinux(CONFIG), "xz")[:-100]), "ends early"),
    (dict(payload=None, markers=(b"IKCFG_XX", b"IKCFG_YY")), "carries no config inside"),
    (dict(payload=None, extra=b"IKCFG_ST"), "IKCFG_ST 2 and IKCFG_ED 1 times"),
    (dict(payload=None, markers=(b"IKCFG_ED", b"IKCFG_ST")), "not once each in that order"),
    (dict(payload=None, blob=b"plain text, not gzip"), "not gzip"),
    (dict(payload=None, blob=gzip.compress(CONFIG)[:-12]), "ends early"),
], ids=["no-setup-header", "old-protocol", "past-the-end", "no-length", "lz4", "damaged", "gzip-cut", "xz-cut",
        "no-config", "two-starts", "reversed", "config-not-gzip", "config-cut"])
def test_a_kernel_whose_config_cannot_be_read_is_named(change, why):
    assert why in reason(bzimage(CONFIG, **change)), reason(bzimage(CONFIG, **change))


def test_a_shim_or_other_pe_without_a_setup_header_is_named():
    pe = gzip.decompress((ROOT / "tests/fixtures/shim/fedora-45-shim-x64-16.1-7.mmx64.efi.gz").read_bytes())
    assert "no x86 bzImage" in reason(pe)
    assert "no x86 bzImage" in reason(b"")


def test_a_payload_that_grows_too_large_is_not_unpacked(monkeypatch):
    image = bzimage(CONFIG, "gzip", extra=bytes(4 << 20))
    monkeypatch.setattr(bootfiles, "VMLINUX_LIMIT", 1 << 20)
    assert "larger than 1048576 bytes" in reason(image)


def test_a_config_inside_that_grows_too_large_is_not_unpacked(monkeypatch):
    assert len(CONFIG) > 500
    monkeypatch.setattr(bootfiles, "KERNEL_CONFIG_LIMIT", 500)
    assert "larger than 500 bytes" in reason(bzimage(CONFIG))


# --- comparing it with the file --------------------------------------------------------------------------------------------
def test_a_config_file_that_is_not_the_kernels_is_named():
    got = kernel_config_match_problems(bzimage(CONFIG), OTHER)
    assert len(got) == 1 and "is not the config the kernel carries inside" in got[0], got
    assert ("only the file has 1 line, first 'CONFIG_CMDLINE_BOOL=y'; only the kernel's has 1 line, first "
            "'# CONFIG_CMDLINE_BOOL is not set';") in got[0], got
    two = kernel_config_match_problems(bzimage(CONFIG), OTHER + b"CONFIG_X=y\n")
    assert "only the file has 2 lines, first 'CONFIG_CMDLINE_BOOL=y'; only the kernel's has 1 line" in two[0], two


def test_the_same_lines_with_other_line_ends_are_not_the_same_file():
    got = kernel_config_match_problems(bzimage(CONFIG), CONFIG.replace(b"\n", b"\r\n"))
    assert len(got) == 1 and "other line ends" in got[0], got


def test_the_gate_stops_an_image_whose_config_file_is_not_its_kernels(tmp_path):
    """A listed kernel, a config file that D-125 would pass, but the kernel was built with another config."""
    root, entry = fake_root(tmp_path)
    write_kernel(root, entry, CONFIG, vmlinuz=bzimage(OTHER))
    got = bootfiles.check_image_root(root, "tgos", ref([entry]))
    assert len(got) == 1 and got[0].startswith(f"tgos {entry['kernel_version']}: ") and "carries inside" in got[0], got


def test_the_gate_stops_an_image_whose_kernel_carries_no_config(tmp_path):
    root, entry = fake_root(tmp_path)
    write_kernel(root, entry, CONFIG, vmlinuz=bzimage(None))
    got = bootfiles.check_image_root(root, "tgos", ref([entry]))
    assert len(got) == 1 and "carries no config inside" in got[0], got


def test_the_tool_does_not_add_a_kernel_whose_config_file_is_not_its_own(tmp_path):
    root, entry = fake_root(tmp_path)
    write_kernel(root, entry, CONFIG, vmlinuz=bzimage(OTHER))
    lst = tmp_path / "list.json"
    lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": []}))
    tool = [sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(lst)]
    args = ["add", "--image", "tgos", "--base", "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64, "--root", str(root),
            "--release", "9.9.9"]
    r = subprocess.run(tool + args, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert r.returncode == 1 and "carries inside" in r.stderr and json.loads(lst.read_text())["entries"] == [], r.stderr


def test_the_test_kernel_has_the_real_kernels_layout():
    """The test image is a PE (Authenticode digest) and a bzImage at once, like 0.1.8's vmlinuz: PE header at 0x40, its
    section table ending before the setup header at 0x1f1."""
    from tgos.policy.authenticode import pe_layout
    image = bzimage(CONFIG)
    lay = pe_layout(image)
    assert struct.unpack_from("<I", image, 0x3C)[0] == 0x40 and lay.sections and image[0x202:0x206] == b"HdrS"
