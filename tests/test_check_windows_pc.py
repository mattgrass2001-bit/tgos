"""tools/check-windows-pc.py: what it says about a firmware log, with genuine lab logs and broken copies of them. Reading the PC itself needs Windows; that part ran on one
physical PC (evidence/physical/windows-precheck.md)."""
from __future__ import annotations

import ctypes
import dataclasses
import hashlib
import importlib.util
import struct
import uuid
from pathlib import Path

import pytest

from tgos.eventlog import tcg

from test_cmdline_semantics import ALG_ID, RAW

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_windows_pc", REPO / "tools" / "check-windows-pc.py")
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


def rebuild(events) -> bytes:
    out = bytearray(RAW[:32 + struct.unpack_from("<I", RAW, 28)[0]])
    for ev in events:
        out += struct.pack("<III", ev.pcr, ev.type, len(ev.digests))
        for name, digest in ev.digests.items():
            out += struct.pack("<H", ALG_ID[name]) + digest
        out += struct.pack("<I", len(ev.data)) + ev.data
    return bytes(out)


def events():
    head = 32 + struct.unpack_from("<I", RAW, 28)[0]
    evs = [e for e in tcg.parse(RAW).events if not (e.index == 0 and e.type == 3 and head)]
    return evs if rebuild(evs) == RAW else tcg.parse(RAW).events


def facts(evs=None, pcrs_of=None, **change) -> dict:
    raw = rebuild(evs if evs is not None else events())
    replay = tcg.parse(rebuild(pcrs_of) if pcrs_of is not None else raw).replay("sha256")
    f = {"machine": "AMD64", "firmware": "uefi", "tpm_version": 2, "pcrs": {p: replay[p] for p in range(8)}, "log": raw, "tables": {"DMAR": True, "IVRS": False}, "gpus": []}
    return f | change


def fixes(f: dict) -> dict[str, str]:
    return {what: text for kind, what, text in pc.assess(f) if kind == pc.FIX}


def with_data(ev, data: bytes):
    return dataclasses.replace(ev, data=data, digests={n: hashlib.new(n, data).digest() for n in ev.digests})


def test_the_copy_of_a_log_is_exact():
    assert rebuild(events()) == RAW


def test_an_honest_firmware_has_nothing_to_change():
    assert fixes(facts()) == {}
    assert [w for k, w, _ in pc.assess(facts()) if k == pc.OK] == ["Firmware mode", "TPM 2.0", "Measurement log", "Secure Boot", "Secure Boot keys",
                                                                   "Programs before the boot manager", "IOMMU"]


def test_an_incomplete_firmware_log_is_found():
    """Review HW-1: the TPM holds more than the log says."""
    evs = events()
    short = [e for e in evs if not (e.pcr == 5 and e.data.startswith(b"Exit Boot Services"))]
    assert len(short) < len(evs)
    f = fixes(facts(short, pcrs_of=evs))
    assert list(f) == ["Measurement log"] and "PCR 5." in f["Measurement log"] and "firmware" in f["Measurement log"]


def test_secure_boot_off_and_missing_keys():
    evs = events()
    i = next(n for n, e in enumerate(evs) if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and "SecureBoot".encode("utf-16-le") in e.data)
    off = evs[:i] + [with_data(evs[i], evs[i].data[:-1] + b"\x00")] + evs[i + 1:]
    assert list(fixes(facts(off))) == ["Secure Boot"]
    j = next(n for n, e in enumerate(evs) if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.data[32:36] == "db".encode("utf-16-le") and struct.unpack_from("<Q", e.data, 16)[0] == 2)
    data = evs[j].data
    for ca in pc.THIRD_PARTY_CAS:
        data = data.replace(ca, b"X" * len(ca))
    f = fixes(facts(evs[:j] + [with_data(evs[j], data)] + evs[j + 1:]))
    assert list(f) == ["Secure Boot keys"] and "3rd Party UEFI CA" in f["Secure Boot keys"]


def test_a_forged_text_does_not_count():
    """The TPM has the digest of 'SecureBoot is off', the text says on: the entry is not used, so the tool does not say 'on'."""
    evs = events()
    i = next(n for n, e in enumerate(evs) if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and "SecureBoot".encode("utf-16-le") in e.data)
    off = with_data(evs[i], evs[i].data[:-1] + b"\x00")
    lie = dataclasses.replace(off, data=evs[i].data)
    assert "Secure Boot" in fixes(facts(evs[:i] + [lie] + evs[i + 1:]))


def test_a_firmware_agent_before_the_boot_manager():
    """Review HW-3. The device path is the one of a program in the firmware's flash: media device path, firmware volume and firmware file."""
    evs = events()
    i = next(n for n, e in enumerate(evs) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION)
    path = struct.pack("<BBH", 4, 7, 20) + bytes(16) + struct.pack("<BBH", 4, 6, 20) + bytes(16) + struct.pack("<BBH", 0x7F, 0xFF, 4)
    agent = dataclasses.replace(evs[i], data=struct.pack("<QQQQ", 0, 0, 0, len(path)) + path, digests={n: hashlib.new(n, b"agent").digest() for n in evs[i].digests})
    f = fixes(facts(evs[:i] + [agent] + evs[i:]))
    assert list(f) == ["Programs before the boot manager"] and "Absolute" in f["Programs before the boot manager"]


@pytest.mark.parametrize("change, what", [
    ({"tpm_version": None}, "TPM 2.0"), ({"tpm_version": 1}, "TPM 2.0"), ({"pcrs": {}}, "TPM 2.0"), ({"log": b""}, "Measurement log"), ({"log": b"garbage" * 20}, "Measurement log"),
    ({"tables": {}}, "IOMMU"), ({"firmware": "legacy"}, "Firmware mode"), ({"machine": "ARM64"}, "Processor")])
def test_what_is_missing_is_named(change, what):
    assert list(fixes(facts(**change))) == [what]


def test_the_iommu_of_amd_and_graphics_adapters():
    r = pc.assess(facts(tables={"DMAR": False, "IVRS": True}, gpus=["NVIDIA GeForce RTX 4070"]))
    assert ("OK", "IOMMU", "switched on (AMD-Vi)") in r and any(k == "INFO" and "NVIDIA image" in t for k, _, t in r)


def test_reading_the_registers_of_a_tpm_that_answers_in_two_parts():
    values = {p: bytes([p]) * 32 for p in range(8)}

    def tpm(cmd: bytes) -> bytes:
        tag, size, code, count, alg, width, b0, b1, b2 = struct.unpack(">HIIIHBBBB", cmd)
        assert (tag, size, code, count, alg, width, b1, b2) == (0x8001, len(cmd), 0x17E, 1, 0x000B, 3, 0, 0)
        now = [p for p in range(8) if b0 >> p & 1][:5]
        body = struct.pack(">II", 7, 1) + struct.pack(">HB", alg, 3) + bytes([sum(1 << p for p in now), 0, 0]) + struct.pack(">I", len(now)) \
            + b"".join(struct.pack(">H", 32) + values[p] for p in now)
        return struct.pack(">HII", 0x8001, 10 + len(body), 0) + body
    assert pc.read_pcrs(tpm) == values
    empty = struct.pack(">II", 7, 1) + struct.pack(">HB", 11, 3) + bytes(3) + struct.pack(">I", 0)
    assert pc.read_pcrs(lambda c: struct.pack(">HII", 0x8001, 10 + len(empty), 0) + empty) == {}                # the SHA-256 bank is not in use
    assert pc.read_pcrs(lambda c: struct.pack(">HII", 0x8001, 10, 0x184)) == {}                                 # the TPM does not know the algorithm
    for rc in (0x101, 0x922, 0x90A):                                                                            # failure mode, retry, testing: says nothing about the bank
        with pytest.raises(OSError, match="restart Windows"):
            pc.read_pcrs(lambda c, rc=rc: struct.pack(">HII", 0x8001, 10, rc))


def test_whoever_has_to_change_the_firmware_is_warned_about_bitlocker(monkeypatch, capsys):
    monkeypatch.setattr(pc.sys, "platform", "win32")
    monkeypatch.setattr(pc, "collect", lambda: facts(tables={}))
    assert pc.main([]) == 1 and "Device encryption" in capsys.readouterr().out
    monkeypatch.setattr(pc, "collect", lambda: facts())
    assert pc.main([]) == 0 and "Device encryption" not in capsys.readouterr().out


@pytest.mark.parametrize("notes,first", [
    ([], "No setting has to be changed for TGOS. "),
    ([{"id": "DBX-OLD", "level": "info"}], "No setting has to be changed for TGOS. "),
    ([{"id": "DBX-UEFI-CA", "level": "warn"}], "One thing to settle before you install TGOS: "),
])
def test_it_does_not_say_that_all_is_well_above_a_firmware_that_refuses_tgos(monkeypatch, capsys, notes, first):
    monkeypatch.setattr(pc.sys, "platform", "win32")
    monkeypatch.setattr(pc, "collect", lambda: facts())
    monkeypatch.setattr(pc, "assess", lambda f: f.update(sb_certs={"notes": notes}) or [(pc.OK, "Secure Boot", "on")])
    assert pc.main(["--no-games"]) == 0
    said = capsys.readouterr().out
    assert first in said and ("likely refuses TGOS" in said) is first.startswith("One")


def test_elsewhere_it_says_where_to_go(capsys):
    if pc.sys.platform != "win32":
        assert pc.main([]) == 2 and "sudo tgos status" in capsys.readouterr().err


def test_the_end_says_again_that_the_disks_could_not_be_read():
    for told in ("OSError: Windows error 5", {"system": [], "windows": []}):
        (again,) = [s for s in pc.closing(facts(disks=told)) if "could not be told" in s]
        assert "unplug it once and see that Windows still starts" in again


@pytest.mark.parametrize("change,notes,code", [({}, [], 0), ({"tables": {}}, [], 1), ({}, [{"id": "DBX-UEFI-CA", "level": "warn"}], 0)])
def test_every_ending_names_the_key_of_another_encrypted_drive(monkeypatch, capsys, change, notes, code):
    monkeypatch.setattr(pc.sys, "platform", "win32")
    monkeypatch.setattr(pc, "collect", lambda: facts(**change))
    assess = pc.assess
    monkeypatch.setattr(pc, "assess", lambda f: (result := assess(f), f.update(sb_certs={"notes": notes}))[0])
    assert pc.main(["--no-games"]) == code
    assert "if Windows has encrypted another drive of this PC, such as D:, write down that drive's 48-digit recovery key" in capsys.readouterr().out


# --- which disk Windows starts from (IN-07) ---------------------------------------------------------------------------------------------------------------

SSD, OLD = (0, "Fast SSD 1TB", 1000204886016), (1, "OLD DISK 500", 500107862016)


def test_windows_starting_from_another_disk_is_said_twice():
    f = facts(disks={"system": [OLD], "windows": [SSD]})
    (line,) = [text for kind, what, text in pc.assess(f) if what == "Disks"]
    assert line == ("Windows is on Disk 0 (Fast SSD 1TB, 932 GB), but it starts from Disk 1 (OLD DISK 500, 466 GB). Windows needs all of these disks. Do not give TGOS any of these "
                    "disks as a whole disk, unless Windows may go. Erasing Disk 1 (OLD DISK 500, 466 GB) would stop Windows from starting, and erasing Disk 0 (Fast SSD 1TB, 932 GB) "
                    "would delete Windows.")
    (again,) = [s for s in pc.closing(f) if "starts from" in s]
    assert again.endswith("Do not give TGOS any of these as a whole disk: Disk 0 (Fast SSD 1TB, 932 GB) and Disk 1 (OLD DISK 500, 466 GB).")     # both
    assert "Disks" not in fixes(f)                     # nothing to change: the exit status stays 0


def test_windows_on_one_disk_is_told_without_promising_that_another_is_safe():
    f = facts(disks={"system": [SSD], "windows": [SSD]})
    (line,) = [text for kind, what, text in pc.assess(f) if what == "Disks"]
    assert "Windows is on Disk 0 (Fast SSD 1TB, 932 GB) and starts from Disk 0" in line and "Do not give TGOS that whole disk, unless Windows may go." in line
    assert "safe" not in line and [s for s in pc.closing(f) if "starts from" in s] == []


@pytest.mark.parametrize("change", [{"tpm_version": None}, {"pcrs": {}}, {"log": b""}])
def test_the_disk_line_is_there_when_the_check_ends_early(change):
    f = facts(disks={"system": [OLD], "windows": [SSD]}, **change)     # seen on a Windows machine without a TPM
    (line,) = [text for kind, what, text in pc.assess(f) if what == "Disks"]
    assert "starts from Disk 1" in line


@pytest.mark.parametrize("info", ["Windows does not name the partition it started from", {"system": [], "windows": []}, None])
def test_an_unknown_start_disk_says_how_to_find_out(info):
    ((kind, what, line),) = pc.assess_disks(info)
    assert kind == pc.UNKNOWN and what == "Disks" and "could not be told" in line and "unplug it once and see that Windows still starts" in line


class _Kernel32:
    """The functions of kernel32 that collect_disks() calls, with disks that are made up. It tests the reading of Windows' answers, not Windows."""

    def __init__(self, devices: dict):
        self.devices, self.open, self.error = devices, {}, 0
        for name, f in (("CreateFileW", self._create), ("DeviceIoControl", self._ioctl), ("CloseHandle", lambda handle: 1), ("GetSystemWindowsDirectoryW", self._windows)):
            setattr(self, name, _Function(f))

    def _create(self, path, access, share, security, disposition, flags, template):
        assert (access, share, disposition) == (0, 3, 3)                  # no access rights, so no administrator is needed
        if path not in self.devices:
            self.error = 5
            return ctypes.c_void_p(-1).value
        self.open[len(self.open) + 100] = path
        return len(self.open) + 99

    def _ioctl(self, handle, code, inp, size_in, out, size, got, overlapped):
        data = self.devices[self.open[handle]].get(code)
        if data is None or len(data) > size:
            self.error = 1 if data is None else 234
            return 0
        ctypes.memmove(out, data, len(data))
        got._obj.value = len(data)
        return 1

    def _windows(self, buffer, size):
        buffer.value = "C:\\Windows"
        return 10


class _Function:
    def __init__(self, f):
        self.f = f

    def __call__(self, *args):
        return self.f(*args)


def _descriptor(vendor: str, product: str, bus: int) -> bytes:
    text, offsets = b"", []
    for s in (vendor, product, "SERIALNUMBER"):
        offsets.append(40 + len(text) if s else 0)
        text += s.encode() + b"\0" if s else b""
    head = struct.pack("<IIBBBBIIIIII", 40, 40 + len(text), 0, 0, 0, 1, offsets[0], offsets[1], 0, offsets[2], bus, 0)
    return head + bytes(40 - len(head)) + text


def _disk(vendor, product, bus, size) -> dict:
    return {0x002D1400: _descriptor(vendor, product, bus), 0x000700A0: struct.pack("<qIIIIq8x", 1, 12, 255, 63, 512, size)}


def _extents(*disks) -> bytes:
    return struct.pack("<I4x", len(disks)) + b"".join(struct.pack("<I4xqq", n, 1 << 20, 1 << 30) for n in disks)


START, C = "\\\\?\\GLOBALROOT\\Device\\HarddiskVolume1", "\\\\.\\C:"
# The type of an EFI system partition as the UEFI specification gives it, not the tool's own constant: a wrong byte there has to fail here.
ESP_PARTITION = struct.pack("<I4xqqIBB2x", 1, 0, 0, 1, 0, 0) + uuid.UUID("c12a7328-f81f-11d2-ba4b-00a0c93ec93b").bytes_le + bytes(96)


def _registry(start):
    """The one value of the registry that names the partition Windows started from; every other question gets no answer."""
    return lambda kind=str: lambda key, name: start if (key, name) == (r"SYSTEM\Setup", "SystemPartition") else None


def _two_disks() -> dict:
    return {START: {0x00070048: ESP_PARTITION, 0x00560000: _extents(1)}, C: {0x00560000: _extents(0)},
            "\\\\.\\PhysicalDrive0": _disk("NVMe", "Fast SSD 1TB", 17, SSD[2]), "\\\\.\\PhysicalDrive1": _disk("", "OLD DISK 500  ", 11, OLD[2])}


def _read(monkeypatch, devices: dict, start="\\Device\\HarddiskVolume1"):
    k32 = _Kernel32(devices)
    monkeypatch.setattr(ctypes, "WinDLL", lambda *a, **k: k32, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: k32.error, raising=False)
    monkeypatch.setattr(pc, "registry", _registry(start))
    return pc.collect_disks()


def test_the_disks_are_read_from_windows_answers_without_a_serial_number(monkeypatch):
    found = _read(monkeypatch, _two_disks())
    assert found == {"system": [OLD], "windows": [SSD]} and "SERIAL" not in repr(found)


@pytest.mark.parametrize("change", [
    {"start": None},
    {"devices": {START: None}},
    {"devices": {"\\\\.\\PhysicalDrive1": None}},
    {"devices": {START: {0x00070048: ESP_PARTITION[:32] + uuid.UUID("ebd0a0a2-b9e5-4433-87c0-68b6b72699c7").bytes_le + bytes(96), 0x00560000: _extents(1)}}},
    {"devices": {"\\\\.\\PhysicalDrive0": _disk("Msft", "Virtual Disk", 15, 1)}},
    {"devices": {"\\\\.\\PhysicalDrive0": _disk("Msft", "Storage Space Device", 16, 1)}},
    {"devices": {C: {0x00560000: _extents()}}},
    {"devices": {"\\\\.\\PhysicalDrive0": {0x002D1400: b"short"}}},
])
def test_an_answer_that_cannot_be_read_is_a_sentence(monkeypatch, change):
    devices = {**_two_disks(), **change.get("devices", {})}
    devices = {k: v for k, v in devices.items() if v is not None}
    found = _read(monkeypatch, devices, change.get("start", "\\Device\\HarddiskVolume1"))
    assert isinstance(found, str) and found


def test_a_disk_that_looks_like_one_windows_needs_is_named(monkeypatch):
    drive = "\\\\.\\PhysicalDrive"
    devices = _two_disks() | {drive + "2": _disk("NVMe", "Fast SSD 1TB", 17, SSD[2]), drive + "3": _disk("", "Another disk", 11, SSD[2])}
    found = _read(monkeypatch, devices)
    assert found == {"system": [OLD], "windows": [SSD], "alike": [(2, *SSD[1:])]} and "SERIAL" not in repr(found)
    ((_, _, line),) = pc.assess_disks(found)
    closing = [s for s in pc.closing(facts(disks=found)) if "Take care" in s]
    assert len(closing) == 1
    for text in (line, *closing):
        assert "Disk 2 (Fast SSD 1TB, 932 GB) looks the same" in text and "does not show Windows' disk numbers" in text and "serial numbers" in text


@pytest.mark.parametrize("extents", [1, 30])      # 30 times two extents do not fit the first buffer: Windows answers "more data"
def test_a_drive_that_lies_on_two_disks_names_both(monkeypatch, extents):
    third = (2, "SECOND SSD", 2000398934016)
    devices = _two_disks() | {"\\\\.\\PhysicalDrive2": _disk("", third[1], 17, third[2]), C: {0x00560000: _extents(*[0, 2] * extents)}}
    assert _read(monkeypatch, devices) == {"system": [OLD], "windows": [SSD, third]}


def test_only_another_disk_of_the_same_model_and_size_looks_alike(monkeypatch):
    drive = "\\\\.\\PhysicalDrive"
    cut_off = _disk("NVMe", SSD[1], 17, SSD[2]) | {0x000700A0: b"short"}
    devices = _two_disks() | {drive + "2": cut_off, drive + "3": _disk("NVMe", SSD[1], 17, 2 * SSD[2]), drive + "17": _disk("NVMe", SSD[1], 17, SSD[2])}
    assert _read(monkeypatch, devices) == {"system": [OLD], "windows": [SSD], "alike": [(17, *SSD[1:])]}


# --- collect() and main() on a made-up Windows: what is printed about the disks when the TPM is missing or fails --------------------------------------------

class _Dll:
    def __init__(self, **functions):
        for name, f in functions.items():
            setattr(self, name, _Function(f))


def _whole_pc(monkeypatch, tpm_version, context=0, command=0, answer=b""):
    """Windows on Disk 0 that starts from Disk 1. `tpm_version`: None for no TPM; `context` and `command`: what Windows' TPM service returns;
    `answer`: the TPM's answer to a command."""
    def firmware_type(kind):
        kind._obj.value = 2
        return 1

    def device_info(size, info):
        if tpm_version is None:
            return 0x8028400F
        info._obj.tpmVersion = tpm_version
        return 0

    def submit_command(ctx, locality, priority, cmd, size, out, got):
        out[:len(answer)] = answer
        got._obj.value = len(answer)
        return command

    k32 = _Kernel32(_two_disks())
    k32.GetFirmwareType, k32.GetSystemFirmwareTable = _Function(firmware_type), _Function(lambda *a: 0)
    tbs = _Dll(Tbsi_GetDeviceInfo=device_info, Tbsi_Context_Create=lambda params, ctx: context, Tbsip_Submit_Command=submit_command,
               Tbsip_Context_Close=lambda ctx: 0)
    dlls = {"kernel32": k32, "user32": _Dll(EnumDisplayDevicesW=lambda *a: 0), "tbs": tbs}
    monkeypatch.setattr(pc.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, **k: dlls[name], raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: k32.error, raising=False)
    monkeypatch.setattr(pc, "registry", _registry("\\Device\\HarddiskVolume1"))


@pytest.mark.parametrize("tpm_version", [None, 1])
def test_the_disks_that_were_read_are_printed(monkeypatch, capsys, tpm_version):
    _whole_pc(monkeypatch, tpm_version)
    assert pc.main(["--no-games"]) == 1
    out = capsys.readouterr().out
    assert "Windows is on Disk 0 (Fast SSD 1TB, 932 GB), but it starts from Disk 1 (OLD DISK 500, 466 GB)" in out


@pytest.mark.parametrize("fails, why", [
    ({"context": 0x80284008}, "Windows' TPM service does not answer"),
    ({"command": 0x80284001}, "the TPM could not be read (0x80284001)"),
    ({"answer": struct.pack(">HII", 0x8001, 10, 0x101)}, "the TPM answered with error 0x101"),
    ({"answer": b"\x80\x01"}, "the TPM's answer could not be read"),          # cut off: no traceback
])
def test_a_tpm_that_fails_still_leaves_the_disks_named(monkeypatch, capsys, fails, why):
    _whole_pc(monkeypatch, 2, **fails)
    assert pc.main(["--no-games"]) == 2
    said = capsys.readouterr()
    assert "starts from Disk 1 (OLD DISK 500, 466 GB)" in said.out and pc.OTHER_DRIVES in said.out
    assert "No setting has to be changed" not in said.out and f"This PC could not be read: {why}" in said.err


def test_a_missing_answer_about_the_disks_is_said():
    ((kind, line),) = [(kind, text) for kind, what, text in pc.assess(facts()) if what == "Disks"]
    assert kind == pc.UNKNOWN and "could not be told" in line


def test_the_advice_to_restore_the_factory_keys_says_that_windows_may_not_start():
    evs = events()
    i = next(n for n, e in enumerate(evs) if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.data[32:36] == "PK".encode("utf-16-le"))
    name = evs[i].data[32:32 + 2 * struct.unpack_from("<Q", evs[i].data, 16)[0]]
    no_pk = with_data(evs[i], evs[i].data[:24] + struct.pack("<Q", 0) + name)
    line = fixes(facts(evs[:i] + [no_pk] + evs[i + 1:]))["Secure Boot keys"]
    assert "restore the factory keys" in line and "Windows UEFI CA 2023" in line and "Windows may then not start" in line
