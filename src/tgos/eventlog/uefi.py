"""UEFI structures that appear inside TCG event logs and UEFI variables (little-endian)."""
from __future__ import annotations

import struct
import uuid
from dataclasses import dataclass, field

# Well-known GUIDs
EFI_GLOBAL_VARIABLE = "8be4df61-93ca-11d2-aa0d-00e098032b8c"   # SecureBoot, PK, KEK, Boot####, ...
EFI_IMAGE_SECURITY_DATABASE = "d719b2cb-3d3a-4596-a3bc-dad00e67656f"  # db, dbx, dbt, dbr
SHIM_LOCK_GUID = "605dab50-e046-4300-abb6-3dd810dd8b23"        # MokList*, SbatLevel, Shim authority
EFI_CERT_X509_GUID = "a5c059a1-94e4-4aa7-87b5-ab155c2bf072"
EFI_CERT_SHA256_GUID = "c1c41626-504c-4092-aca9-41f936934328"
EFI_CERT_RSA2048_GUID = "3c5766e8-269c-4e34-aa14-ed776e85b3b6"
EFI_CERT_X509_SHA256_GUID = "3bd2a492-96c0-4079-b420-fcf98ef103ed"
MICROSOFT_OWNER_GUID = "77fa9abd-0359-4d32-bd60-28f4e78f784b"
# UEFI device signature database for SPDM device authentication (EDK2 MdePkg/Include/Guid/DeviceAuthentication.h:
# EFI_DEVICE_SIGNATURE_DATABASE_GUID, EFI_DEVICE_SECURITY_DATABASE L"devdb"; TCG PFP 1.06 PCR 7 SPDM device events).
EFI_DEVICE_SIGNATURE_DATABASE_GUID = "b9c2b4f4-bf5f-462d-8adf-c5c70ac35dad"
EFI_DEVICE_SECURITY_DATABASE = "devdb"

SIGNATURE_TYPES = {
    EFI_CERT_X509_GUID: "x509",
    EFI_CERT_SHA256_GUID: "sha256",
    EFI_CERT_RSA2048_GUID: "rsa2048",
    EFI_CERT_X509_SHA256_GUID: "x509-sha256",
}


class UEFIParseError(ValueError):
    pass


def guid_str(raw: bytes) -> str:
    if len(raw) != 16:
        raise UEFIParseError("GUID must be 16 bytes")
    return str(uuid.UUID(bytes_le=bytes(raw)))


def guid_bytes(text: str) -> bytes:
    return uuid.UUID(text).bytes_le


def ucs2(raw: bytes) -> str:
    return raw.decode("utf-16-le", errors="replace").rstrip("\x00")


@dataclass
class VariableData:
    """UEFI_VARIABLE_DATA as measured into PCR 1/7 (TCG PC Client PFP)."""
    vendor_guid: str
    name: str
    data: bytes
    raw: bytes

    @property
    def key(self) -> str:
        return f"{self.name}-{self.vendor_guid}"


def parse_variable_data(raw: bytes) -> VariableData:
    raw = bytes(raw)
    if len(raw) < 32:
        raise UEFIParseError("UEFI_VARIABLE_DATA shorter than its header")
    vendor = guid_str(raw[:16])
    name_len, data_len = struct.unpack_from("<QQ", raw, 16)
    end_name = 32 + 2 * name_len
    end = end_name + data_len
    if name_len > 1024 or end > len(raw):
        raise UEFIParseError("UEFI_VARIABLE_DATA lengths exceed event size")
    return VariableData(vendor, ucs2(raw[32:end_name]), raw[end_name:end], raw)


@dataclass
class SignatureEntry:
    owner: str
    type: str
    data: bytes  # DER certificate for x509, raw digest for hash types


@dataclass
class SignatureList:
    type_guid: str
    entries: list[SignatureEntry] = field(default_factory=list)

    @property
    def type(self) -> str:
        return SIGNATURE_TYPES.get(self.type_guid, self.type_guid)


def parse_signature_lists(raw: bytes) -> list[SignatureList]:
    """Parse a concatenation of EFI_SIGNATURE_LIST structures (db/dbx/KEK/PK/MokList contents)."""
    raw = bytes(raw)
    out, pos = [], 0
    while pos < len(raw):
        if pos + 28 > len(raw):
            raise UEFIParseError("truncated EFI_SIGNATURE_LIST header")
        tguid = guid_str(raw[pos:pos + 16])
        list_size, header_size, sig_size = struct.unpack_from("<III", raw, pos + 16)
        if list_size < 28 + header_size or pos + list_size > len(raw) or sig_size < 16:
            raise UEFIParseError(f"invalid EFI_SIGNATURE_LIST sizes at offset {pos}")
        body = raw[pos + 28 + header_size:pos + list_size]
        if len(body) % sig_size:
            raise UEFIParseError("EFI_SIGNATURE_LIST body is not a multiple of SignatureSize")
        sl = SignatureList(tguid)
        for i in range(0, len(body), sig_size):
            sl.entries.append(SignatureEntry(guid_str(body[i:i + 16]), sl.type, body[i + 16:i + sig_size]))
        out.append(sl)
        pos += list_size
    return out


def parse_signature_data(raw: bytes, type_hint: str = "x509") -> SignatureEntry:
    """EFI_SIGNATURE_DATA (owner GUID + data), the payload of EV_EFI_VARIABLE_AUTHORITY events."""
    raw = bytes(raw)
    if len(raw) < 17:
        raise UEFIParseError("EFI_SIGNATURE_DATA too short")
    return SignatureEntry(guid_str(raw[:16]), type_hint, raw[16:])


def strip_efivarfs_attributes(raw: bytes) -> bytes:
    """Files under /sys/firmware/efi/efivars start with a 4-byte attribute word; mok-variables files do not."""
    return bytes(raw[4:])


# --- Device paths (enough to make boot-application events readable) -------------------------------------------
def describe_device_path(raw: bytes) -> str:
    parts, pos = [], 0
    raw = bytes(raw)
    while pos + 4 <= len(raw):
        typ, sub, length = raw[pos], raw[pos + 1], struct.unpack_from("<H", raw, pos + 2)[0]
        if length < 4 or pos + length > len(raw):
            parts.append("<malformed>")
            break
        node = raw[pos + 4:pos + length]
        if typ == 0x7F:
            break
        if typ == 4 and sub == 4:
            parts.append(ucs2(node))
        elif typ == 4 and sub == 1 and len(node) >= 38:
            parts.append(f"HD({struct.unpack_from('<I', node, 0)[0]},GPT,{guid_str(node[24:40]) if len(node) >= 40 else '?'})")
        elif typ == 4 and sub == 6 and len(node) >= 16:
            parts.append(f"FvFile({guid_str(node[:16])})")
        elif typ == 4 and sub == 7 and len(node) >= 16:
            parts.append(f"Fv({guid_str(node[:16])})")
        elif typ == 1 and sub == 1 and len(node) >= 2:
            parts.append(f"Pci({node[1]:#x},{node[0]:#x})")
        elif typ == 2 and sub == 1 and len(node) >= 8:
            parts.append(f"Acpi({struct.unpack_from('<I', node, 0)[0]:#x})")
        else:
            parts.append(f"node({typ},{sub})")
        pos += length
    return "/".join(parts)


@dataclass
class ImageLoadEvent:
    location: int
    length: int
    link_time_address: int
    device_path: str


def parse_image_load_event(raw: bytes) -> ImageLoadEvent:
    raw = bytes(raw)
    if len(raw) < 32:
        raise UEFIParseError("UEFI_IMAGE_LOAD_EVENT too short")
    loc, length, link, dp_len = struct.unpack_from("<QQQQ", raw, 0)
    dp = raw[32:32 + dp_len] if dp_len <= len(raw) - 32 else b""
    return ImageLoadEvent(loc, length, link, describe_device_path(dp))
