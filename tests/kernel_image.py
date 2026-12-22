"""A small x86 kernel image for tests (E-371): a PE/COFF image, as UEFI and shim read it (one section, so its
Authenticode digest can be taken), that is also a bzImage, as GRUB and the check read it: a setup header ("HdrS" at
0x202, boot protocol 2.15) naming a compressed payload, which holds a stand-in for vmlinux with the config inside between
IKCFG_ST and IKCFG_ED, as CONFIG_IKCONFIG=y puts it. The real kernel of 0.1.8 has the same layout (PE header at 0x40,
section table before 0x1f1, one zstd frame with the size appended)."""
from __future__ import annotations

import gzip
import lzma
import shutil
import struct
import subprocess

SETUP_SECTS = 1


def compress(data: bytes, kind: str) -> bytes:
    if kind == "gzip":
        return gzip.compress(data, mtime=0)
    if kind == "xz":
        return lzma.compress(data, format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC32)
    if kind == "zstd":
        assert shutil.which("zstd"), "the zstd program"
        return subprocess.run(["zstd", "-q", "-c"], input=data, capture_output=True, check=True).stdout
    raise ValueError(kind)


def vmlinux(config: bytes | None, *, markers: tuple[bytes, bytes] = (b"IKCFG_ST", b"IKCFG_ED"), blob: bytes | None = None,
            extra: bytes = b"") -> bytes:
    """A stand-in for the uncompressed kernel: an ELF magic, filler, and the gzip-compressed config between the markers
    (none at all for config None)."""
    inside = b"" if config is None else markers[0] + (gzip.compress(config, mtime=0) if blob is None else blob) + markers[1]
    return b"\x7fELF" + bytes(range(256)) * 16 + inside + bytes(range(255, -1, -1)) * 16 + extra


def bzimage(config: bytes | None, kind: str = "gzip", *, payload: bytes | None = None, version: int = 0x020F,
            magic: bytes = b"HdrS", length: int | None = None, offset: int = 0, setup_sects: int = SETUP_SECTS,
            **inner) -> bytes:
    """The whole vmlinuz. `payload` replaces the compressed kernel; otherwise it is made as the kernel build makes it: a
    gzip stream (whose last 4 bytes are the size), or an xz or zstd stream with the size appended. A setup_sects of 0
    means 4, as the boot protocol says."""
    image = vmlinux(config, **inner)
    sized = struct.pack("<I", len(image)) if kind != "gzip" else b""
    data = payload if payload is not None else compress(image, kind) + sized
    headers = ((setup_sects or 4) + 1) * 512
    raw = bytes(offset) + data
    raw += bytes(-len(raw) % 512)
    nsec, opt_size, pe_off = 1, 112 + 8 * 6, 0x40
    out = bytearray(headers)
    out[0:2] = b"MZ"
    struct.pack_into("<I", out, 0x3C, pe_off)
    out[pe_off:pe_off + 4] = b"PE\0\0"
    struct.pack_into("<HHIIIHH", out, pe_off + 4, 0x8664, nsec, 0, 0, 0, opt_size, 0x206)
    opt = pe_off + 24
    struct.pack_into("<H", out, opt, 0x20B)                         # PE32+
    struct.pack_into("<I", out, opt + 60, headers)                  # SizeOfHeaders
    struct.pack_into("<I", out, opt + 108, 6)                       # NumberOfRvaAndSizes (no certificate table entry used)
    table = opt + opt_size
    struct.pack_into("<8sIIII", out, table, b".text", len(raw), headers, len(raw), headers)
    assert table + 40 * nsec <= 0x1F1
    out[0x1F1] = setup_sects
    out[0x202:0x206] = magic
    struct.pack_into("<H", out, 0x206, version)
    struct.pack_into("<II", out, 0x248, offset, len(data) if length is None else length)
    return bytes(out) + raw
