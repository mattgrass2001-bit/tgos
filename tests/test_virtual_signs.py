"""Signs of a virtual machine besides systemd-detect-virt's word (TPM-1, VIRT-1; D-355, KI-42).

Two questions, each with its own danger: does a virtual machine that systemd does not report lose `met`, and does no real PC get a sign?
The shapes of real PCs come from logs and tables that others published (evidence/virtual-signs/README.md).
"""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path

import pytest

import test_dbx_verdict as dbx
import test_ima_seal as seal
import test_protocol_hardening as ph
import test_round4_protocol as r4
from tgos.dashboard.model import AttestationConfig, Inputs, build_model
from tgos.eventlog import ima, tcg
from tgos.evidence import derive_nonce
from tgos.policy import virtual
from tgos.policy.checks import RuntimeState
from tgos.status import collectors, tpminfo, virtsigns
from tgos.tpm import ekcert
from tgos.verifier import service

pytestmark = pytest.mark.real_firmware_signs
VECTORS = Path(__file__).resolve().parent / "vectors"
GUID = bytes.fromhex("1efb6b540c1d5540a4ad4ef4bf17b83a")


def utf16(text: str) -> bytes:
    return text.encode("utf-16-le") + b"\0\0"


def log_of(version: bytes | None, *parts: int, blob2: bool = False, bound: bool = True) -> tcg.EventLog:
    """The PCR 0 events of a start: the firmware's version, then its parts at these addresses."""
    found = []
    if version is not None:
        found.append((tcg.EV_S_CRTM_VERSION, version, hashlib.sha256(version if bound else b"another").digest()))
    for at in parts:
        data = (b"\x07FV_MAIN" if blob2 else b"") + struct.pack("<QQ", at, 0x40000)
        found.append((tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB2 if blob2 else tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB, data, bytes(32)))
    events = [tcg.Event(index=i, pcr=0, type=t, digests={"sha256": d}, data=data) for i, (t, data, d) in enumerate(found, 1)]
    for e in events:
        tcg._decode(e)
    return tcg.EventLog(spec_version=(2, 0, 0), algorithms={"sha256": 32}, events=events)


# --- the start-up log ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("log", [
    log_of(utf16("N3VET59W "), 0x9B00000, 0xFFF3A000, 0xFFA0A000),                      # ThinkPads
    log_of(utf16("R1BET56W"), 0x9C00000),
    log_of(utf16("N22ET68W "), 0xFFFE0000, 0xFFEA0000, 0xFFDA0000, 0xFF970000),
    log_of(utf16("2.3.5"), 0xFFDC0000, 0xFF781000, 0x2000000, 0x0, bound=False),        # a Dell server: a part at 0, a version that is not its digest's
    log_of(utf16(""), 0x35C0C000, 0x35E94000),                                          # a Dell laptop: no version
    log_of(utf16("v1.1.8"), 0x890000),                                                  # MSI boards with Dasharo: the only part where virtual machines have theirs
    log_of(utf16(""), 0x890000),
    log_of(utf16("Dhyana2.05.43.29.0003"), 0x31E00000, 0xFF980000),                     # a server with a Hygon processor
    log_of(bytes.fromhex("052b10a7") + bytes(12), 0xFF641000, blob2=True),              # an MSI B550 board
    log_of(GUID), log_of(GUID, 0xFF171000), log_of(utf16("90")), log_of(None), log_of(utf16("")), log_of(None, 0x830000, 0x900000),
    log_of(utf16("2.05"), 0x830000, 0x900000), log_of(utf16("edk2-20261117-3.fc45"), bound=False),
])
def test_the_start_up_log_of_a_real_pc_is_no_sign(log):
    assert virtual.firmware(log) == ""


@pytest.mark.parametrize("log, seen", [
    (log_of(utf16("edk2-20261117-3.fc45"), 0x830000, 0x900000), "edk2-20261117-3.fc45"),
    (log_of(utf16("edk2-stable202408"), 0x830000), "edk2-stable202408"),
    (log_of(utf16("2024.02-2ubuntu0.10"), 0x820000, 0x900000), "2024.02-2ubuntu0.10"),
    (log_of(utf16(""), 0x820000, 0x900000), "OVMF without a version"),
    (log_of(utf16(""), 0x830000, 0x900000, blob2=True), "OVMF without a version"),
    (log_of(utf16("GCE Virtual Firmware v2")), "GCE Virtual Firmware v2"),
])
def test_the_start_up_log_of_virtual_firmware_is_one(log, seen):
    assert virtual.firmware(log) == seen


@pytest.mark.parametrize("vector", sorted(p.name for p in VECTORS.iterdir() if (p / "eventlog.bin").exists()))
def test_the_logs_recorded_in_our_virtual_machines_say_so(vector):
    raw = (VECTORS / vector / "eventlog.bin").read_bytes()
    assert virtual.firmware(tcg.parse(raw)).startswith("edk2-20261117-")
    assert virtual.firmware(tcg.parse(tcg.without_private_data(raw))).startswith("edk2-20261117-")      # and still do as `tgos attest` sends them


# --- the PC's own parts ----------------------------------------------------------------------------------------------
def machine(root: Path, tables=(), acpi=(), pci=()) -> str:
    """A /sys with these ACPI table makers, ACPI devices and PCI devices (vendor, device, subsystem vendor, subsystem device)."""
    for i, maker in enumerate(tables):
        at = root / f"firmware/acpi/tables/SSD{i}"
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_bytes(b"SSDT" + bytes(6) + maker.encode().ljust(6) + b"TABLE   " + bytes(12))
    (root / "firmware/acpi/tables/dynamic").mkdir(parents=True, exist_ok=True)          # the kernel's folders beside the tables
    for name in acpi:
        (root / "bus/acpi/devices" / name).mkdir(parents=True)
    for i, ids in enumerate(pci):
        at = root / f"bus/pci/devices/0000:00:{i:02x}.0"
        at.mkdir(parents=True)
        for name, value in zip(("vendor", "device", "subsystem_vendor", "subsystem_device"), ids):
            (at / name).write_text(f"0x{value:04x}\n")
    return str(root)


def chip(maker: bytes, words: bytes = b""):
    """A TPM that names this maker and vendor string, for tpminfo.read_properties()."""
    values = [maker.ljust(4, b"\0"), *(words.ljust(16, b"\0")[i:i + 4] for i in range(0, 16, 4)), bytes(4), bytes(4), bytes(4)]
    body = struct.pack(">BII", 0, tpminfo.TPM_CAP_TPM_PROPERTIES, 8) + b"".join(struct.pack(">I", 0x105 + i) + v for i, v in enumerate(values))
    return lambda command: struct.pack(">HII", 0x8001, 10 + len(body), 0) + body


def test_a_real_pc_has_no_sign(tmp_path):
    """Makers and ids that real PCs show and that look like a virtual machine's: old Phoenix tables, Chromebooks, Intel's own G33 chipset
    (which QEMU imitates), a network card that shows itself as virtio, Microsoft's Surface parts."""
    root = machine(tmp_path, ["ALASKA", "LENOVO", "DELL", "INTEL", "PTLTD", "PTL", "GOOGLE", "MSFT", "AMD", "AMAZON", "HPQOEM", "_ASUS_", "GBT", "VALVE"],
                   ["PNP0A08:00", "MSFT0101:00", "ACPI0010:00", "AMDI0010:00", "GOOG0003:00", "device:00", "LNXSYSTM:00"],
                   [(0x8086, 0x29C0, 0x8086, 0x4F4D), (0x8086, 0x1237, 0, 0), (0x1022, 0x14D8, 0x1022, 0x14D8), (0x1002, 0x7550, 0x1849, 0x5413),
                    (0x10DE, 0x2684, 0x1043, 0x889A), (0x1AF4, 0x1041, 0x1AF4, 0x0001), (0x8086, 0xA0D0, 0x1414, 0x0055), (0x1414, 0x00BA, 0x1414, 0)])
    for maker, words in ((b"AMD", b"AMD"), (b"INTC", b"Intel"), (b"IFX", b"SLB9672"), (b"STM", b""), (b"NTC", b"rls NPCT75x"), (b"MSFT", b"Pluton"),
                         (b"MSFT", b"xCG fTPM"), (b"CROS", b"xCG fTPM"), (b"GOOG", b""), (b"IBM", b"")):
        assert virtsigns.look(root, chip(maker, words)) == [], maker


@pytest.mark.parametrize("parts, send, sign", [
    ({"tables": ["ALASKA", "BOCHS"]}, chip(b"AMD"), "acpi-table:BOCHS"),
    ({"tables": ["PTLTD", "VMWARE"]}, chip(b"AMD"), "acpi-table:VMWARE"),
    ({"tables": ["VRTUAL"]}, chip(b"AMD"), "acpi-table:VRTUAL"),
    ({"tables": ["VBOX"]}, chip(b"AMD"), "acpi-table:VBOX"),
    ({"tables": ["Xen"]}, chip(b"AMD"), "acpi-table:Xen"),
    ({"tables": ["PRLS"]}, chip(b"AMD"), "acpi-table:PRLS"),
    ({"acpi": ["QEMU0002:00"]}, chip(b"AMD"), "acpi-device:QEMU0002"),
    ({"acpi": ["VMBus:00"]}, chip(b"AMD"), "acpi-device:VMBus"),
    ({"pci": [(0x1B36, 0x000D, 0x1AF4, 0x1100)]}, chip(b"AMD"), "pci-device:1b36:000d"),
    ({"pci": [(0x8086, 0x29C0, 0x1AF4, 0x1100)]}, chip(b"AMD"), "pci-device:subsystem 1af4:1100"),
    ({"pci": [(0x15AD, 0x0405, 0x15AD, 0x0405)]}, chip(b"AMD"), "pci-device:15ad:0405"),
    ({"pci": [(0x1414, 0x5353, 0, 0)]}, chip(b"AMD"), "pci-device:1414:5353"),
    ({}, chip(b"IBM", b"SW   TPM"), "tpm-maker:IBM SWTPM"),
])
def test_each_sign_is_found_by_itself(tmp_path, parts, send, sign):
    assert virtsigns.look(machine(tmp_path, **parts), send) == [sign]
    assert virtual.words([sign, sign])[0].endswith(f" ({sign.partition(':')[2]})")


def test_looking_never_fails(tmp_path):
    def silent(command):
        raise OSError("the TPM does not answer")
    assert virtsigns.look(str(tmp_path / "nothing"), silent) == []
    assert virtsigns.look(machine(tmp_path, ["ALASKA"], pci=[(0x8086,)]), lambda command: b"junk") == []
    (tmp_path / "firmware/acpi/tables/SHORT").write_bytes(b"x")
    assert virtsigns.look(str(tmp_path), silent) == []


def test_tgos_status_and_the_agent_look_for_them(monkeypatch):
    monkeypatch.setattr(virtsigns, "look", lambda: ["acpi-table:BOCHS"])
    assert collectors.collect_runtime().virtual_signs == ["acpi-table:BOCHS"]


# --- what a sign does to the checks ----------------------------------------------------------------------------------
@pytest.fixture
def pc(monkeypatch):
    """appraise(mode, facts): a start that meets everything, by `tgos status` ("local") or by a verifier that found a real chip ("remote")."""
    def appraise(mode: str = "local", firmware: str = "", **facts):
        monkeypatch.setattr(virtual, "firmware", lambda log: firmware)
        monkeypatch.setattr(dbx.cs, "CLEAN_RUNTIME", dict(dbx.cs.CLEAN_RUNTIME, **facts))
        rows, verdict = dbx.appraise(dbx.protected_log(), mode)
        return rows, verdict["state"]
    return appraise


@pytest.mark.parametrize("facts", [
    {"virtual_signs": ["acpi-table:BOCHS"]}, {"virtual_signs": ["tpm-maker:IBM SWTPM"]}, {"cpu_flags": ["smep", "smap", "umip", "hypervisor"]},
    {"firmware": "edk2-20261117-3.fc45"}])
def test_a_virtual_machine_that_systemd_does_not_report_gives_no_met_on_the_pc(pc, facts):
    """KI-42: with systemd's answer "none", the PC's own check said `met`."""
    rows, state = pc(**facts)
    assert state == "met_on_virtual_tpm" and rows["TPM-1"].status == "warn" and "there are signs of a virtual machine (VIRT-1)" in rows["TPM-1"].detail
    assert rows["VIRT-1"].status == "warn" and rows["VIRT-1"].detail.startswith("Signs of a virtual machine: ")


@pytest.mark.parametrize("facts, basis", [
    ({"virtual_signs": ["pci-device:1b36:000d"]}, "runtime"), ({"firmware": "edk2-20261117-3.fc45"}, "measured")])
def test_a_real_chip_in_a_virtual_machine_gives_no_met_remotely(pc, facts, basis):
    rows, state = pc("remote", **facts)
    assert state == "met_on_virtual_tpm" and rows["TPM-1"].status == "warn" and "The chip is a real one" in rows["TPM-1"].detail
    assert (rows["VIRT-1"].status, rows["VIRT-1"].basis) == ("warn", basis)


@pytest.mark.parametrize("mode", ["local", "remote"])
@pytest.mark.parametrize("signs", [None, []])
def test_without_a_sign_nothing_changes(pc, mode, signs):
    rows, state = pc(mode, virtual_signs=signs)
    assert state == "met" and rows["TPM-1"].status == "pass"
    assert ("VIRT-1" in rows) == (mode == "remote") and (mode == "local" or rows["VIRT-1"].status == "unknown")      # never "this is a real PC"


@pytest.mark.parametrize("sent", ["acpi-table", 7, {"a": 1}, [None], [["x"]], ["\x1b[31mred"], ["new-sign:of a newer agent"], ["acpi-table:\x1b]0;x\x07"],
                                  [f"pci-device:{i:04x}:0000" for i in range(5000)]])
def test_whatever_the_attester_sends_counts_against_it_and_is_not_repeated(pc, sent):
    rows, state = pc("remote", virtual_signs=sent)
    said = rows["VIRT-1"].detail + rows["TPM-1"].detail + repr(rows["VIRT-1"].evidence)
    assert state == "met_on_virtual_tpm" and "\\x1b" not in said and "\x1b" not in said and "newer agent" not in said and len(said) < 2000


# --- through the verifier --------------------------------------------------------------------------------------------
def judge(where: Path, trust: str, log: bytes, ima_list: bytes, pcrs: dict, command_line: str) -> dict:
    """The signed result for a TPM that holds `pcrs` and whose certificate the verifier takes for a real chip's ("physical") or not."""
    tpm, store = ph.QNTPM(where / "tpm"), ekcert.TrustStore()
    store.add_file(tpm.ca_path, trust, label="test only")
    v = service.Verifier(store, ph.WK, where / "verifier", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    runtime = dict(seal.protected_runtime(command_line), virtualization="none")                                       # it hides
    return v.appraise(sid, ph.body(tpm, sid, derive_nonce(sid, secret), log_bytes=log, pcrs=pcrs, ima_bytes=ima_list, runtime=runtime))


def said(signed: dict) -> tuple:
    r = signed["result"]
    return r["verdicts"]["eac_linux_v2_platform_requirements"]["state"], r["verdicts"]["tgos_baseline_v1"]["state"], ph.by_id(r)


def test_the_certificate_settles_a_software_tpm(tmp_path):
    """The first case of KI-42: whatever the virtual machine says about itself, its TPM's certificate is no chip maker's."""
    log, ima_list, pcrs, line = seal.protected_boot()
    signed = judge(tmp_path, "virtual", log, ima_list, pcrs, line)
    state, baseline, rows = said(signed)
    assert state == "met_on_virtual_tpm" and baseline != "met" and signed["result"]["verdicts"]["hardware_trust"] == "virtual"
    assert "contradicted by the virtual TPM" in rows["VIRT-1"]["detail"]


def test_a_real_chip_that_only_a_virtual_machine_started_is_told_by_its_signed_log(tmp_path):
    log, ima_list, pcrs, line = seal.protected_boot()
    signed = judge(tmp_path, "physical", log, ima_list, pcrs, line)
    state, baseline, rows = said(signed)
    assert state == "met_on_virtual_tpm" and baseline != "met" and signed["result"]["verdicts"]["hardware_trust"] == "physical"
    assert rows["VIRT-1"]["basis"] == "measured" and "edk2-20261117" in rows["VIRT-1"]["detail"]
    shown = build_model(Inputs(attestation=signed, config=AttestationConfig(verifier_public_key=signed["verifier_public_key"]),
                               now=float(signed["result"]["issued_at"]) + 5)).attestation
    assert shown.status == "warn" and shown.headline.startswith("MET IN A VIRTUAL MACHINE ONLY - a physical TPM")


def test_a_chip_that_the_pc_around_the_virtual_machine_started_is_refused(tmp_path):
    """The PC's own firmware wrote its start into the chip first, and a virtual machine cannot take that back. Its log alone does not give the
    chip's values, and the two logs together show two starts."""
    log, ima_list, pcrs, line = seal.protected_boot()
    both = log + log[32 + struct.unpack_from("<I", log, 28)[0]:]
    ran = bytes(32)
    for entry in ima.parse(ima_list).entries * 2:
        ran = hashlib.sha256(ran + entry.extend_value("sha256")).digest()
    twice = tcg.parse(both).replay("sha256")
    held = {**{n: twice.get(n, bytes(32)) for n in pcrs}, 10: ran}
    for i, (sent_log, sent_ima) in enumerate(((log, ima_list), (both, ima_list), (both, ima_list * 2))):
        state, _, rows = said(judge(tmp_path / str(i), "physical", sent_log, sent_ima, held, line))
        assert state == "not_met" and rows["MB-2"]["status"] == "fail", (i, rows["MB-2"])


def test_an_older_agent_sends_no_signs_and_is_judged_as_before(tmp_path, monkeypatch):
    monkeypatch.setattr(virtual, "firmware", lambda log: "")
    assert RuntimeState(virtualization="none").virtual_signs is None
    state, _, rows = said(r4.physical_result(tmp_path, "none"))
    assert state == "met" and rows["VIRT-1"]["status"] == "unknown"
    state, _, rows = said(r4.physical_result(tmp_path, "kvm"))                         # before D-355: `met`, with a note in VIRT-1
    assert state == "met_on_virtual_tpm" and rows["TPM-1"]["status"] == "warn"


# --- the replay of a real PC's log -----------------------------------------------------------------------------------
def test_a_processor_that_measures_the_firmware_itself_starts_pcr_0_at_4():
    """KI-396: a real server (Hygon, in the tests of tpm2-tss 4.2.3) logs an H-CRTM event and no StartupLocality event. Its PCR 0 was
    15f4e6ca...; TGOS computed 2162942d... from the same log, and MB-1 would have failed on that machine."""
    events = [tcg.Event(index=i, pcr=0, type=t, digests={"sha1": bytes.fromhex(d)}, data=b"") for i, (t, d) in enumerate((
        (tcg.EV_EFI_HCRTM_EVENT, "1f29fc784497b2858bd7cf698e0a949c836a0720"), (tcg.EV_S_CRTM_VERSION, "0465ac6aed8e31ffcbd8ddbb0a9d1bec6850a5df"),
        (tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB, "e86604816ba16fc654d5e1a073bf2d9881b2b94e"),
        (tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB, "ff8c9e380c920efa7e5c54bfe4d14147aa1940e2"), (tcg.EV_SEPARATOR, "9069ca78e7450a285173431b3e52c5c25299e473")), 1)]
    log = tcg.EventLog(spec_version=(2, 0, 0), algorithms={"sha1": 20}, events=events)
    assert log.replay("sha1")[0].hex() == "15f4e6ca457d1af6bc49511a93ba3500ad69acc5"
    log.startup_locality = 3                                                     # a log that says where it starts is believed
    assert log.replay("sha1")[0].hex() != "15f4e6ca457d1af6bc49511a93ba3500ad69acc5"
