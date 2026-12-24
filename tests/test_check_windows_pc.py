"""tools/check-windows-pc.py: what it says about a firmware log, with genuine lab logs and broken copies of them. Reading the PC itself needs Windows; that part ran on one
physical PC (evidence/physical/windows-precheck.md)."""
from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import struct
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
