"""TCG PC Client crypto-agile event log parser and PCR replay.

Spec: TCG PC Client Platform Firmware Profile (PFP) — TCG_EfiSpecIdEvent header followed by TCG_PCR_EVENT2
records. All integers are little-endian. The log is untrusted input: replay binds it to a TPM quote, and
`check_event_data()` binds the human-meaningful event *data* to the extended *digest* for the event types a
policy relies on. A policy must never read event data whose digest binding was not checked.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass, field

from ..tpm.structures import DIGEST_SIZES, HASH_ALGS
from . import uefi

EV_PREBOOT_CERT = 0x0
EV_POST_CODE = 0x1
EV_NO_ACTION = 0x3
EV_SEPARATOR = 0x4
EV_ACTION = 0x5
EV_EVENT_TAG = 0x6
EV_S_CRTM_CONTENTS = 0x7
EV_S_CRTM_VERSION = 0x8
EV_CPU_MICROCODE = 0x9
EV_PLATFORM_CONFIG_FLAGS = 0xA
EV_TABLE_OF_DEVICES = 0xB
EV_COMPACT_HASH = 0xC
EV_IPL = 0xD
EV_IPL_PARTITION_DATA = 0xE
EV_NONHOST_CODE = 0xF
EV_NONHOST_CONFIG = 0x10
EV_NONHOST_INFO = 0x11
EV_OMIT_BOOT_DEVICE_EVENTS = 0x12
EV_EFI_VARIABLE_DRIVER_CONFIG = 0x80000001
EV_EFI_VARIABLE_BOOT = 0x80000002
EV_EFI_BOOT_SERVICES_APPLICATION = 0x80000003
EV_EFI_BOOT_SERVICES_DRIVER = 0x80000004
EV_EFI_RUNTIME_SERVICES_DRIVER = 0x80000005
EV_EFI_GPT_EVENT = 0x80000006
EV_EFI_ACTION = 0x80000007
EV_EFI_PLATFORM_FIRMWARE_BLOB = 0x80000008
EV_EFI_HANDOFF_TABLES = 0x80000009
EV_EFI_PLATFORM_FIRMWARE_BLOB2 = 0x8000000A
EV_EFI_HANDOFF_TABLES2 = 0x8000000B
EV_EFI_VARIABLE_BOOT2 = 0x8000000C
EV_EFI_GPT_EVENT2 = 0x8000000D
EV_EFI_HCRTM_EVENT = 0x80000010
EV_EFI_VARIABLE_AUTHORITY = 0x800000E0
EV_EFI_SPDM_FIRMWARE_BLOB = 0x800000E1
EV_EFI_SPDM_FIRMWARE_CONFIG = 0x800000E2
# TCG PFP 1.06 r52 section 3.3.4.8 items 4-5 and Table 9, PCR 7 only: the UEFI device signature variable ('devdb') and an
# entry of it that verified an SPDM device. Both carry a UEFI_VARIABLE_DATA and their digest is the hash of that whole
# structure (EDK2 edk2-stable202508: Tcg2Dxe MeasureVariable for the policy, SpdmSecurityLib SpdmAuthentication.c
# MeasureVariable -> TpmMeasureAndLogData(VarLog, VarLogSize, VarLog, VarLogSize) for the authority).
EV_EFI_SPDM_DEVICE_POLICY = 0x800000E3
EV_EFI_SPDM_DEVICE_AUTHORITY = 0x800000E4

EVENT_NAMES = {v: k for k, v in globals().items() if k.startswith("EV_") and isinstance(v, int)}

SPEC_ID_SIGNATURE = b"Spec ID Event03\x00"
STARTUP_LOCALITY_SIGNATURE = b"StartupLocality\x00"

# Linux EFI stub tagged events (drivers/firmware/efi/libstub)
LINUX_INITRD_EVENT_TAG = 0x8F3B22EC
LINUX_LOAD_OPTIONS_EVENT_TAG = 0x8F3B22ED


class EventLogError(ValueError):
    pass


@dataclass
class Event:
    index: int
    pcr: int
    type: int
    digests: dict[str, bytes]          # hash name -> digest
    data: bytes
    decoded: object = None              # parsed payload for known types
    data_check: str = "unchecked"       # "bound" | "mismatch" | "unchecked" | "n/a"
    note: str = ""

    @property
    def type_name(self) -> str:
        return EVENT_NAMES.get(self.type, f"0x{self.type:08x}")

    def text(self) -> str:
        """Event data as text (EV_IPL / EV_EFI_ACTION strings), without trailing NULs."""
        return self.data.rstrip(b"\x00").decode("utf-8", errors="replace")


@dataclass
class EventLog:
    spec_version: tuple[int, int, int]
    algorithms: dict[str, int]          # hash name -> digest size, from the Spec ID event
    events: list[Event] = field(default_factory=list)
    startup_locality: int = 0
    vendor_info: bytes = b""

    def by_pcr(self, pcr: int) -> list[Event]:
        return [e for e in self.events if e.pcr == pcr]

    def replay(self, hash_name: str = "sha256", pcrs: range | list[int] = range(24)) -> dict[int, bytes]:
        """Recompute PCR values from the log for one bank (EV_NO_ACTION events are not extended)."""
        if hash_name not in self.algorithms:
            raise EventLogError(f"bank {hash_name} not present in event log")
        size = self.algorithms[hash_name]
        values = {}
        for p in pcrs:
            init = bytearray(size)
            if p == 0:                                 # KI-396: when the processor measures the firmware itself (H-CRTM), the TPM starts PCR 0 at 4,
                                                       # whatever the later start command says (TPM 2.0 Library, part 1, section 34)
                measured_first = any(ev.type == EV_EFI_HCRTM_EVENT and ev.pcr == 0 for ev in self.events)
                init[-1] = 4 if measured_first else self.startup_locality
            if 17 <= p <= 22:
                init = bytearray(b"\xff" * size)  # DRTM PCRs reset to all-ones until a dynamic launch
            values[p] = bytes(init)
        for ev in self.events:
            if ev.type == EV_NO_ACTION or ev.pcr not in values:
                continue
            d = ev.digests.get(hash_name)
            if d is None:
                raise EventLogError(f"event {ev.index} lacks a {hash_name} digest")
            values[ev.pcr] = hashlib.new(hash_name, values[ev.pcr] + d).digest()
        return values


def _hash_size_table(spec_data: bytes) -> tuple[tuple[int, int, int], dict[int, int], dict[str, int], bytes]:
    if not spec_data.startswith(SPEC_ID_SIGNATURE):
        raise EventLogError("first event is not a TCG_EfiSpecIdEvent (not a crypto-agile log)")
    pos = 16
    if len(spec_data) < pos + 12:
        raise EventLogError("TCG_EfiSpecIdEvent truncated before its algorithm count")
    platform_class, minor, major, errata, uintn, nalg = struct.unpack_from("<IBBBBI", spec_data, pos)
    pos += 12
    if nalg == 0 or nalg > 16:
        raise EventLogError(f"implausible number of algorithms {nalg}")
    if len(spec_data) < pos + 4 * nalg:
        raise EventLogError(f"TCG_EfiSpecIdEvent declares {nalg} algorithms but is truncated")
    by_id, by_name = {}, {}
    for _ in range(nalg):
        alg, size = struct.unpack_from("<HH", spec_data, pos)
        pos += 4
        if not 0 < size <= 64 or DIGEST_SIZES.get(alg, size) != size:
            raise EventLogError(f"TCG_EfiSpecIdEvent: implausible digest size {size} for algorithm 0x{alg:04x}")
        by_id[alg] = size
        name = HASH_ALGS.get(alg)
        if name:
            by_name[name] = size
    vendor_size = spec_data[pos] if pos < len(spec_data) else 0
    vendor = spec_data[pos + 1:pos + 1 + vendor_size]
    return (major, minor, errata), by_id, by_name, vendor


def parse(raw: bytes, max_events: int = 100000) -> EventLog:
    """Parse a crypto-agile log. Malformed input always raises EventLogError - never struct.error or IndexError -
    so every caller takes its 'event log rejected' path (review eventlog-2)."""
    try:
        return _parse(raw, max_events)
    except (struct.error, IndexError) as exc:  # defense in depth: every read below is bounds-checked first
        raise EventLogError(f"malformed event log: {exc}") from exc


def _parse(raw: bytes, max_events: int) -> EventLog:
    raw = bytes(raw)
    if len(raw) < 32:
        raise EventLogError("event log too short")
    # First record: legacy TCG_PCClientPCREvent carrying the Spec ID event.
    pcr, etype = struct.unpack_from("<II", raw, 0)
    if etype != EV_NO_ACTION:
        raise EventLogError("first event is not EV_NO_ACTION; SHA1-only (legacy) logs are not supported")
    size = struct.unpack_from("<I", raw, 28)[0]
    if 32 + size > len(raw):
        raise EventLogError("TCG_EfiSpecIdEvent exceeds the log")
    spec_data = raw[32:32 + size]
    version, sizes_by_id, sizes_by_name, vendor = _hash_size_table(spec_data)
    log = EventLog(version, sizes_by_name, vendor_info=vendor)
    pos = 32 + size
    idx = 0
    while pos < len(raw):
        if len(log.events) >= max_events:
            raise EventLogError("too many events")
        if pos + 12 > len(raw):
            # Some firmware pads the log with 0xff/0x00; a short tail is tolerated only if it is padding.
            if set(raw[pos:]) <= {0x00, 0xFF}:
                break
            raise EventLogError(f"truncated event header at offset {pos}")
        pcr, etype, count = struct.unpack_from("<III", raw, pos)
        if pcr == 0xFFFFFFFF and etype == 0xFFFFFFFF:
            break
        p = pos + 12
        if count == 0 or count > 16:
            raise EventLogError(f"event at offset {pos}: implausible digest count {count}")
        digests = {}
        for _ in range(count):
            if p + 2 > len(raw):
                raise EventLogError(f"event at offset {pos}: digest list truncated")
            alg = struct.unpack_from("<H", raw, p)[0]
            p += 2
            dsize = sizes_by_id.get(alg)
            if dsize is None:
                raise EventLogError(f"event at offset {pos}: digest algorithm 0x{alg:04x} not in Spec ID event")
            name = HASH_ALGS.get(alg, f"0x{alg:04x}")
            if name in digests:
                raise EventLogError(f"event at offset {pos}: duplicate {name} digest")
            if p + dsize > len(raw):
                raise EventLogError(f"event at offset {pos}: {name} digest truncated")
            digests[name] = raw[p:p + dsize]
            p += dsize
        if p + 4 > len(raw):
            raise EventLogError(f"event at offset {pos}: eventSize truncated")
        esize = struct.unpack_from("<I", raw, p)[0]
        p += 4
        if p + esize > len(raw):
            raise EventLogError(f"event at offset {pos}: data exceeds log")
        data = raw[p:p + esize]
        idx += 1
        ev = Event(idx, pcr, etype, digests, data)
        if etype == EV_NO_ACTION and pcr == 0 and data.startswith(STARTUP_LOCALITY_SIGNATURE) and len(data) >= 17:
            log.startup_locality = data[16]
        _decode(ev)
        log.events.append(ev)
        pos = p + esize
    return log


def _decode(ev: Event) -> None:
    try:
        if ev.type in (EV_EFI_VARIABLE_DRIVER_CONFIG, EV_EFI_VARIABLE_BOOT, EV_EFI_VARIABLE_BOOT2,
                       EV_EFI_VARIABLE_AUTHORITY, EV_EFI_SPDM_DEVICE_POLICY, EV_EFI_SPDM_DEVICE_AUTHORITY):
            ev.decoded = uefi.parse_variable_data(ev.data)
        elif ev.type in (EV_EFI_BOOT_SERVICES_APPLICATION, EV_EFI_BOOT_SERVICES_DRIVER,
                         EV_EFI_RUNTIME_SERVICES_DRIVER):
            ev.decoded = uefi.parse_image_load_event(ev.data)
        elif ev.type == EV_EVENT_TAG and len(ev.data) >= 8:
            tag, size = struct.unpack_from("<II", ev.data, 0)
            ev.decoded = {"tag": tag, "data": ev.data[8:8 + size]}
        elif ev.type == EV_S_CRTM_VERSION:
            ev.decoded = uefi.ucs2(ev.data)
    except uefi.UEFIParseError as exc:
        ev.note = f"undecodable: {exc}"


# --- Binding event data to digests --------------------------------------------------------------------------
GRUB_PREFIXES = ("grub_cmd: ", "kernel_cmdline: ", "module_cmdline: ", "grub_kernel_cmdline ")


def _digest_matches(ev: Event, payload: bytes) -> bool:
    if not ev.digests:
        return False
    return all(hashlib.new(name, payload).digest() == d for name, d in ev.digests.items() if name in hashlib.algorithms_available)


def check_event_data(ev: Event) -> str:
    """Verify that the event's data is what was hashed, for event types whose data a policy may read.

    Returns "bound" (data matches digest), "mismatch" (forged or inconsistent), or "n/a" (digest covers
    content that is not in the log, e.g. PE images or variables measured by name only)."""
    result = "n/a"
    if ev.type == EV_SEPARATOR:
        result = "bound" if _digest_matches(ev, ev.data) else "mismatch"
    elif ev.type in (EV_EFI_ACTION, EV_ACTION):
        result = "bound" if (_digest_matches(ev, ev.data) or _digest_matches(ev, ev.data.rstrip(b"\x00"))) else "mismatch"
    elif ev.type in (EV_EFI_VARIABLE_DRIVER_CONFIG, EV_EFI_VARIABLE_AUTHORITY, EV_EFI_SPDM_DEVICE_POLICY,
                     EV_EFI_SPDM_DEVICE_AUTHORITY):
        # The digest covers the whole UEFI_VARIABLE_DATA (variable GUID, name and contents) for all four types.
        result = "bound" if _digest_matches(ev, ev.data) else "mismatch"
    elif ev.type == EV_IPL and ev.pcr == 8:
        text = ev.data.rstrip(b"\x00")
        for prefix in GRUB_PREFIXES:
            if text.startswith(prefix.encode()):
                body = text[len(prefix):]
                result = "bound" if (_digest_matches(ev, body) or _digest_matches(ev, body + b"\x00")) else "mismatch"
                break
        else:
            result = "bound" if (_digest_matches(ev, text) or _digest_matches(ev, ev.data)) else "unchecked"
    ev.data_check = result
    return result


def check_all(log: EventLog) -> list[Event]:
    """Run data/digest binding on every event; return the events whose data contradicts their digest."""
    return [ev for ev in log.events if check_event_data(ev) == "mismatch"]


# --- What leaves the machine (E-379, D-181, TGOS-PRIV-1) ------------------------------------------------------------
# Some firmware events name the PC: PCR 5's GPT event holds the disk's GUID and each partition's GUID and name, PCR 1's
# boot variables the firmware's boot entries with their device paths, and the handoff tables, platform configuration
# flags and non-host records what the firmware chose to describe. A verifier replays a PCR from the digests alone, and no
# check reads that data (tests/test_firmware_log_privacy.py), so `tgos attest` sends those events without it: the types
# in PRIVATE_TYPES in every PCR, and every type in PRIVATE_PCRS except those in DATA_KEPT. DATA_KEPT are the types whose
# data check_event_data binds to the digest: MB-2 fails an event whose data contradicts its digest, so their data must
# stay. In PCR 1, 3, 5 and 6 that means the separators, the firmware's fixed action strings and, if a firmware measures
# one there, a configuration variable (UEFI_VARIABLE_DATA): such a variable is sent whole (none of the vectors has one).
# In every PCR an image load event (shim, GRUB, a driver) names its file by a device path, and its digest is the image's
# Authenticode hash, not the event data. Only the parts that describe_device_path shows are sent (PCI and ACPI nodes, a
# file path, a firmware volume, a hard drive's partition number); every other byte of the path is sent as zero, so a
# hard drive's GUID, start and size, a messaging node's MAC address, USB serial or NVMe EUI-64, and vendor-defined data
# do not leave the PC. The node types and lengths stay, so the checks read the same path.
PRIVATE_PCRS = (1, 3, 5, 6)
PRIVATE_TYPES = frozenset({EV_EFI_GPT_EVENT, EV_EFI_GPT_EVENT2, EV_EFI_VARIABLE_BOOT, EV_EFI_VARIABLE_BOOT2,
                           EV_EFI_HANDOFF_TABLES, EV_EFI_HANDOFF_TABLES2, EV_PLATFORM_CONFIG_FLAGS, EV_TABLE_OF_DEVICES,
                           EV_NONHOST_CONFIG, EV_NONHOST_INFO})
DATA_KEPT = frozenset({EV_SEPARATOR, EV_ACTION, EV_EFI_ACTION, EV_EFI_VARIABLE_DRIVER_CONFIG, EV_EFI_VARIABLE_AUTHORITY,
                       EV_EFI_SPDM_DEVICE_POLICY, EV_EFI_SPDM_DEVICE_AUTHORITY})
IMAGE_LOAD_TYPES = frozenset({EV_EFI_BOOT_SERVICES_APPLICATION, EV_EFI_BOOT_SERVICES_DRIVER, EV_EFI_RUNTIME_SERVICES_DRIVER})
_PATH_NODES_SHOWN = frozenset({(1, 1), (2, 1), (4, 4), (4, 6), (4, 7)})
_ALG_IDS = {name: alg for alg, name in HASH_ALGS.items()}


# A withheld event keeps the smallest data that other verifiers' parsers take for its type, with nothing of the PC in it
# (E-473, D-218). tpm2-tools' tpm2_eventlog 5.6 refuses the whole log when an event of these types has less than its header:
# a boot variable gets an empty UEFI_VARIABLE_DATA (no GUID, no name, no data, which no firmware measures), a firmware blob
# a UEFI_PLATFORM_FIRMWARE_BLOB of base 0 and length 0, an image load event a UEFI_IMAGE_LOAD_EVENT without a device path,
# and an H-CRTM event its fixed text. check_event_data binds none of these to the digest, so MB-2 reads them as before.
WITHHELD_DATA = {EV_EFI_VARIABLE_BOOT: bytes(32), EV_EFI_VARIABLE_BOOT2: bytes(32), EV_S_CRTM_CONTENTS: bytes(16),
                 EV_EFI_PLATFORM_FIRMWARE_BLOB: bytes(16), **{t: bytes(32) for t in IMAGE_LOAD_TYPES}}
HCRTM_TEXT = b"HCRTM"


def withheld_data(ev: Event) -> bytes:
    """What `tgos attest` sends in place of a withheld event's data (WITHHELD_DATA)."""
    if ev.type == EV_EFI_HCRTM_EVENT and ev.data == HCRTM_TEXT:
        return HCRTM_TEXT
    return WITHHELD_DATA.get(ev.type, b"")


def withheld(ev: Event, pcrs: tuple[int, ...] = PRIVATE_PCRS) -> bool:
    """Whether `tgos attest` sends this event without its data."""
    return ev.type in PRIVATE_TYPES or (ev.pcr in pcrs and ev.type not in DATA_KEPT)


def _without_device_ids(data: bytes) -> bytes:
    """An UEFI_IMAGE_LOAD_EVENT of the same length with only its header and the shown parts of its device path (see
    above); every other byte is zero, also data after the path, after its end node or after a node that runs past it."""
    data = bytes(data)
    if len(data) < 32:
        return bytes(len(data))
    dp_len = struct.unpack_from("<Q", data, 24)[0]
    out = bytearray(data[:32]) + bytearray(len(data) - 32)
    if dp_len > len(data) - 32:                     # describe_device_path shows no path then: none is sent
        return bytes(out)
    end = 32 + dp_len
    pos = 32
    while pos + 4 <= end:
        typ, sub, length = data[pos], data[pos + 1], struct.unpack_from("<H", data, pos + 2)[0]
        if length < 4 or pos + length > end:
            break
        out[pos:pos + 4] = data[pos:pos + 4]
        if (typ, sub) in _PATH_NODES_SHOWN:
            out[pos + 4:pos + length] = data[pos + 4:pos + length]
        elif (typ, sub) == (4, 1) and length >= 42:   # hard drive: the number and the two type bytes, not GUID, start, size
            out[pos + 4:pos + 8] = data[pos + 4:pos + 8]
            out[pos + 40:pos + 42] = data[pos + 40:pos + 42]
        if typ == 0x7F and sub == 0xFF:
            break
        pos += length
    return bytes(out)


def without_private_data(raw: bytes, pcrs: tuple[int, ...] = PRIVATE_PCRS) -> bytes:
    """The firmware log as `tgos attest` sends it: every event with its PCR, type and digests, in the same order, with
    no data where withheld() says so (only the empty header of WITHHELD_DATA), and with an image load event's device identifiers set to zero
    (_without_device_ids). The Spec ID event is copied as it is; the
    padding some firmware leaves after the last event is not. It replays to the same PCRs. A log that parse() refuses
    raises EventLogError, so nothing of it is sent."""
    raw = bytes(raw)
    log = parse(raw)
    out = bytearray(raw[:32 + struct.unpack_from("<I", raw, 28)[0]])
    for ev in log.events:
        if withheld(ev, pcrs):
            data = withheld_data(ev)
        elif ev.type in IMAGE_LOAD_TYPES:
            data = _without_device_ids(ev.data)
        else:
            data = ev.data
        out += struct.pack("<III", ev.pcr, ev.type, len(ev.digests))
        for name, digest in ev.digests.items():
            out += struct.pack("<H", _ALG_IDS[name] if name in _ALG_IDS else int(name, 16)) + digest
        out += struct.pack("<I", len(data)) + data
    return bytes(out)
