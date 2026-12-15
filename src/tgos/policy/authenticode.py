"""The PE/COFF Authenticode image hash: what UEFI firmware and shim extend into PCR 4 for a boot application.

Moved here from tools/refvalues.py (which still imports it) so that the image build can check the kernel's PCR 4 digest
against data/reference/boot-files.json without the tools directory (bootfiles.check_image_root, D-106). EDK2 HashPeImage
semantics: the image without its checksum, its certificate table entry and the certificate table itself.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass

IMAGE_DIRECTORY_ENTRY_SECURITY = 4


class AuthenticodeError(ValueError):
    pass


# --- PE/COFF Authenticode digest ------------------------------------------------------------------------------------

@dataclass
class PeLayout:
    pe32plus: bool
    checksum_off: int
    nrva: int
    cert_dir_off: int | None          # file offset of the Certificate Table data directory entry
    cert_table: tuple[int, int]       # (file offset, size) of the attribute certificate table
    size_of_headers: int
    sections: list[tuple[str, int, int]]   # (name, PointerToRawData, SizeOfRawData)


def pe_layout(data: bytes) -> PeLayout:
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise AuthenticodeError("not a PE image (no MZ header)")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if pe + 24 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        raise AuthenticodeError("not a PE image (no PE signature)")
    nsec, = struct.unpack_from("<H", data, pe + 6)
    opt_size, = struct.unpack_from("<H", data, pe + 20)
    opt = pe + 24
    if opt + opt_size > len(data) or opt_size < 96:
        raise AuthenticodeError("optional header truncated")
    magic, = struct.unpack_from("<H", data, opt)
    if magic == 0x20B:
        pe32plus, dd = True, opt + 112
    elif magic == 0x10B:
        pe32plus, dd = False, opt + 96
    else:
        raise AuthenticodeError(f"unknown optional header magic 0x{magic:x}")
    size_of_headers, = struct.unpack_from("<I", data, opt + 60)
    nrva, = struct.unpack_from("<I", data, dd - 4)
    cert_dir_off, cert_table = None, (0, 0)
    if nrva > IMAGE_DIRECTORY_ENTRY_SECURITY:
        cert_dir_off = dd + 8 * IMAGE_DIRECTORY_ENTRY_SECURITY
        if cert_dir_off + 8 > opt + opt_size:
            raise AuthenticodeError("data directories exceed the optional header")
        cert_table = struct.unpack_from("<II", data, cert_dir_off)
    if size_of_headers > len(data) or (cert_dir_off or 0) + 8 > size_of_headers:
        raise AuthenticodeError("SizeOfHeaders inconsistent with the file")
    table = opt + opt_size
    if table + 40 * nsec > len(data):
        raise AuthenticodeError("section table truncated")
    sections = []
    for i in range(nsec):
        raw_name, _vsize, _va, rsize, rptr = struct.unpack_from("<8sIIII", data, table + 40 * i)
        sections.append((raw_name.rstrip(b"\0").decode("ascii", "replace"), rptr, rsize))
    return PeLayout(pe32plus, opt + 64, nrva, cert_dir_off, cert_table, size_of_headers, sections)


def authenticode_digest(data: bytes, hash_name: str = "sha256") -> bytes:
    """The PE image hash UEFI firmware extends into PCR 4 for a boot application (EDK2 HashPeImage semantics)."""
    data = bytes(data)
    lay = pe_layout(data)
    h = hashlib.new(hash_name)
    h.update(data[:lay.checksum_off])
    if lay.cert_dir_off is None:
        h.update(data[lay.checksum_off + 4:lay.size_of_headers])
        cert_size = 0
    else:
        h.update(data[lay.checksum_off + 4:lay.cert_dir_off])
        h.update(data[lay.cert_dir_off + 8:lay.size_of_headers])
        cert_size = lay.cert_table[1]
    summed = lay.size_of_headers
    for _name, ptr, size in sorted((s for s in lay.sections if s[2]), key=lambda s: s[1]):
        if ptr + size > len(data):
            raise AuthenticodeError("section raw data extends beyond the file")
        h.update(data[ptr:ptr + size])
        summed += size
    if len(data) > summed:
        if len(data) < summed + cert_size:
            raise AuthenticodeError("certificate table overlaps hashed image data")
        h.update(data[summed:len(data) - cert_size])
    return h.digest()
