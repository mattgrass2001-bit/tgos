"""This PC's TPM: its type and the faulty firmware that AMD, Activision or the Linux kernel name (src/tgos/status/tpminfo.py, D-047).

The TPM is a fake that answers TPM2_GetCapability as the TPM 2.0 Library (Part 3, 30.2) says, from a table of properties. No real TPM
is used.
"""
from __future__ import annotations

import json
import os
import struct
import types

import pytest

from tgos.status import tpminfo as T


@pytest.fixture(autouse=True)
def _never_this_computers_processor(monkeypatch):
    """No test reads the real /proc/cpuinfo: read_linux() without `cpu` reads it, and on GitHub's AMD EPYC runners (Zen 2 or
    3) an AMD fTPM then got the faulTPM note. A path given to read_cpu() is still read."""
    real = T.read_cpu
    monkeypatch.setattr(T, "read_cpu", lambda path=None: None if path is None else real(path))


def props(maker: bytes, v1: int, v2: int, vendor: bytes = b"") -> dict[int, int]:
    """The fixed properties 0x105 to 0x10C as a TPM reports them: four ASCII bytes each, NUL-padded."""
    vendor = vendor.ljust(16, b"\0")
    out = {0x105: int.from_bytes(maker.ljust(4, b"\0"), "big")}
    for i, p in enumerate(T.PT_VENDOR_STRINGS):
        out[p] = int.from_bytes(vendor[4 * i:4 * i + 4], "big")
    out[0x10A] = 0
    out[0x10B], out[0x10C] = v1, v2
    return out


class FakeTpm:
    """Answers GetCapability(TPM_PROPERTIES) from `table`, at most `per_answer` properties at a time (moreData), and records every
    command it gets."""

    def __init__(self, table: dict[int, int], per_answer: int = 8):
        self.table, self.per_answer, self.commands = table, per_answer, []

    def __call__(self, cmd: bytes) -> bytes:
        self.commands.append(cmd)
        tag, size, cc = struct.unpack_from(">HII", cmd)
        cap, first, count = struct.unpack_from(">III", cmd, 10)
        assert (tag, size, cc, cap) == (0x8001, len(cmd), 0x17A, 6)
        want = [p for p in sorted(self.table) if first <= p < first + count]
        got, more = want[:self.per_answer], len(want) > self.per_answer
        body = struct.pack(">BII", more, 6, len(got)) + b"".join(struct.pack(">II", p, self.table[p]) for p in got)
        return struct.pack(">HII", 0x8001, 10 + len(body), 0) + body


def info(maker: bytes, v1: int, v2: int, vendor: bytes = b"", virt: str | None = "none") -> T.TpmInfo:
    """An Intel processor, so that the host's processor never adds the faulTPM note (D-048; tests/test_firmware_flaws.py has those)."""
    return T.read_linux(virt, send=FakeTpm(props(maker, v1, v2, vendor)), cpu=("GenuineIntel", 6, 0))


# --- the command and the answer -------------------------------------------------------------------------------------------------------------
def test_the_only_command_is_one_getcapability_for_eight_fixed_properties():
    assert T.command() == bytes.fromhex("8001" "00000016" "0000017a" "00000006" "00000105" "00000008")
    tpm = FakeTpm(props(b"AMD", 0x0003005C, 5))
    T.read_linux("none", send=tpm)
    assert tpm.commands == [T.command()]


def test_a_tpm_that_answers_in_parts_is_asked_for_the_rest():
    tpm = FakeTpm(props(b"INTC", 0x02580010, 0x00010000), per_answer=3)
    i = T.read_linux("none", send=tpm)
    assert i.read and i.manufacturer == "INTC" and i.firmware == "600.16.1.0"
    assert len(tpm.commands) == 3 and all(struct.unpack_from(">I", c, 6)[0] == 0x17A for c in tpm.commands)


@pytest.mark.parametrize("answer, why", [
    (b"\x80\x01\x00\x00", "bytes long"),
    (struct.pack(">HII", 0x8001, 99, 0), "says it is 99"),
    (struct.pack(">HII", 0x8001, 10, 0x101), "error 0x101"),
    (struct.pack(">HIIBII", 0x8001, 19, 0, 0, 5, 0), "capability 0x5"),
    (struct.pack(">HIIBII", 0x8001, 19, 0, 0, 6, 1), "does not fit"),
    (struct.pack(">HIIBII", 0x8001, 19, 0, 7, 6, 0), "does not fit"),
    (struct.pack(">HII", 0x8002, 10, 0), "not one to GetCapability"),
])
def test_odd_answers_are_refused_and_never_stop_the_status(answer, why):
    with pytest.raises(T.TpmInfoError, match=why):
        T.parse(answer)
    i = T.read_linux("none", send=lambda cmd: answer)
    assert not i.read and why in i.error and i.status == "unknown"


def test_a_missing_device_no_root_and_anything_else_are_reported():
    def raise_(exc):
        def send(cmd):
            raise exc
        return send
    assert "no /dev/tpmrm0" in T.read_linux(send=raise_(FileNotFoundError())).error
    assert "needs root" in T.read_linux(send=raise_(PermissionError())).error
    assert "ZeroDivisionError" in T.read_linux(send=raise_(ZeroDivisionError("x"))).error


def test_the_device_is_written_read_and_always_closed(tmp_path, monkeypatch):
    fifo = tmp_path / "tpmrm0"
    os.mkfifo(fifo)                     # what is written comes back: enough to see one write and one read on one descriptor
    opened, closed = [], []
    real_open, real_close = os.open, os.close
    monkeypatch.setattr(T.os, "open", lambda *a: opened.append(a[1]) or real_open(*a))
    monkeypatch.setattr(T.os, "close", lambda fd: closed.append(fd) or real_close(fd))
    assert T.send_linux(b"\x80\x01ping", str(fifo)) == b"\x80\x01ping"
    assert opened[0] & os.O_CLOEXEC and not opened[0] & os.O_NONBLOCK and len(closed) == 1
    monkeypatch.setattr(T.os, "write", lambda fd, b: 3)                          # a command not taken whole
    with pytest.raises(T.TpmInfoError, match="not taken whole"):
        T.send_linux(b"\x80\x01ping", str(fifo))
    def broken(fd, b):
        raise OSError(5, "Input/output error")
    monkeypatch.setattr(T.os, "write", broken)
    assert "Input/output error" in T.read_linux(send=lambda c: T.send_linux(c, str(fifo))).error
    assert len(closed) == len(opened) == 3                                        # closed on every path


def test_out_of_order_answers_and_moredata_at_the_end_send_no_extra_command():
    class Odd(FakeTpm):
        def __call__(self, cmd):
            self.commands.append(cmd)
            first = struct.unpack_from(">I", cmd, 14)[0]
            if first == 0x105:          # two late properties and one below the range, out of order, "more to come"
                got, more = [(0x10C, 0), (0x105, int.from_bytes(b"AMD\0", "big")), (0x100, 1)], 1
            else:                       # the rest, and "more" again after the last wanted property
                got, more = [(p, v) for p, v in self.table.items() if first <= p <= 0x10C], 1
            body = struct.pack(">BII", more, 6, len(got)) + b"".join(struct.pack(">II", p, v) for p, v in got)
            return struct.pack(">HII", 0x8001, 10 + len(body), 0) + body
    tpm = Odd(props(b"AMD", 0x0003005C, 5))
    i = T.read_linux("none", send=tpm)
    assert len(tpm.commands) == 1 and i.manufacturer == "AMD" and i.firmware == ""        # 0x10C came: nothing after it is asked
    tpm = Odd({0x105: 1, 0x106: 2})
    assert T.read_linux("none", send=tpm).read and len(tpm.commands) == 1


def test_a_firmware_update_of_the_tpm_shows_at_once_and_nothing_of_the_old_one_stays():
    """Edge case 6.11 (docs/release-criteria-0.9.md): the same PC before and after its maker's update, and back to a faulty one."""
    tpm = FakeTpm(props(b"AMD", 0x00030036, 5))                                   # 3.54.0.5: AMD's list of firmware whose attestation may fail
    def look():
        return T.read_linux("none", send=tpm, cpu=("AuthenticAMD", 0x19, 0x61))
    old = look()
    assert old.firmware == "3.54.0.5" and old.status == "warn" and {n.id for n in old.notes} >= {"AMD-FTPM-ATTEST", "AMD-FTPM-STUTTER"}
    tpm.table = props(b"AMD", 0x0003005C, 0x00020005)                             # 3.92.2.5
    new = look()
    assert new.firmware == "3.92.2.5" and not new.notes and "3.54" not in json.dumps(T.text_lines(new))
    tpm.table = props(b"AMD", 0x00030036, 5)
    assert look().notes == old.notes


# --- what the TPM is -------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("maker, vendor, virt, kind, words", [
    (b"AMD", b"AMD\0", "none", "amd-ftpm", "AMD fTPM"),
    (b"INTC", b"Intel", "none", "intel-ptt", "Intel PTT"),
    (b"MSFT", b"Pluton.TPM.A", "none", "pluton", "Microsoft Pluton"),
    (b"MSFT", b"", None, "microsoft", "Pluton in the processor, or the virtual TPM of Hyper-V"),
    (b"IFX", b"SLB9672", "none", "chip", "a separate TPM chip by Infineon"),
    (b"NTC", b"NPCT75x", "none", "chip", "by Nuvoton"),
    (b"STM", b"", "none", "chip", "by STMicroelectronics"),
    (b"IBM", b"SW   TPM", "none", "software", "TPM software (IBM's TPM 2.0 code, which swtpm runs), not a chip"),
    (b"IBM", b"", "none", "other", "a TPM by IBM"),
    (b"IBM", b"SW   TPM", "qemu", "virtual", "inside a virtual machine: qemu"),
    (b"AMD", b"", "kvm", "virtual", "inside a virtual machine: kvm"),
    (b"AMD", b"", "docker", "amd-ftpm", "AMD fTPM, a firmware TPM in the processor's security processor (seen from a container: docker)"),
    (b"XYZ", b"", "none", "other", "a TPM by XYZ"),
])
def test_the_kind_of_tpm(maker, vendor, virt, kind, words):
    i = info(maker, 0x00010002, 0, vendor, virt)
    assert (i.kind, i.read) == (kind, True) and words in i.text


def test_names_from_the_tpm_are_printable_and_short():
    i = info(b"\x1b[2J", 1, 2, b"\x07ab\ncd" + b"\xff" * 10)
    assert i.manufacturer == "[2J" and i.vendor_string == "abcd" and "\x1b" not in T.text_lines(i)[0]


# --- faulty firmware ------------------------------------------------------------------------------------------------------------------------
def ids(i: T.TpmInfo) -> list[str]:
    return [n.id for n in i.notes]


@pytest.mark.parametrize("v1, v2, firmware, expected", [
    (0x0003005C, 0x00000005, "3.92.0.5", ["AMD-FTPM-ATTEST"]),                       # Activision's example of a version to update
    (0x0003005C, 0x00050005, "3.92.5.5", []),                                        # and its example of a good one
    (0x0003005C, 0x00020005, "3.92.2.5", []),                                        # PA-420: 3.*.2.* is not affected
    (0x00030057, 0x00000004, "3.87.0.4", ["AMD-FTPM-ATTEST", "AMD-FTPM-STUTTER"]),   # below the kernel's 0x0003005700000005
    (0x00030057, 0x00000005, "3.87.0.5", ["AMD-FTPM-ATTEST"]),                       # the kernel's first good 3.x version
    (0x00030050, 0x00020001, "3.80.2.1", ["AMD-FTPM-STUTTER"]),
    (0x00060000, 0x00180005, "6.0.24.5", ["AMD-FTPM-STUTTER"]),
    (0x00060000, 0x00180006, "6.0.24.6", []),                                        # the kernel's first good 6.x version
    (0x00060000, 0x00000000, "6.0.0.0", ["AMD-FTPM-STUTTER"]),                       # 6.*: never AMD-FTPM-ATTEST (PA-420)
    (0x00050000, 0x00000000, "5.0.0.0", []),                                         # a series the kernel does not judge
])
def test_amd_firmware_against_amds_and_the_kernels_versions(v1, v2, firmware, expected):
    i = info(b"AMD", v1, v2)
    assert i.firmware == firmware and i.firmware_raw == f"0x{v1:08x}{v2:08x}" and ids(i) == expected
    assert i.status == ("warn" if "AMD-FTPM-ATTEST" in expected else "info")      # the stutter is only "info": Linux 6.5+ avoids it
    for n in i.notes:
        assert n.level == ("info" if n.id == "AMD-FTPM-STUTTER" else "warn")
        assert n.sources and all(u.startswith("https://") for u in n.sources)


def test_the_stutter_rule_is_the_kernels():
    """The same comparison as tpm_amd_is_rng_defective() of Linux 6.3 and 6.4 (drivers/char/tpm/tpm-chip.c)."""
    def kernel(version: int) -> bool:
        if version >> 48 == 6:
            return not version >= 0x0006000000180006
        if version >> 48 == 3:
            return not version >= 0x0003005700000005
        return False
    for version in (0x0003005700000004, 0x0003005700000005, 0x0003005800000000, 0x0006000000180005, 0x0006000000180006,
                    0x0006000100000000, 0x0007000000000000, 0x0002FFFFFFFFFFFF):
        i = info(b"AMD", version >> 32, version & 0xFFFFFFFF)
        assert ("AMD-FTPM-STUTTER" in ids(i)) == kernel(version), hex(version)


@pytest.mark.parametrize("v1, expected", [((302 << 16) | 12, ["INTC-302-303"]), ((303 << 16) | 12, ["INTC-302-303"]),
                                          ((302 << 16) | 13, []), ((600 << 16) | 12, [])])
def test_intel_firmware_that_activision_names(v1, expected):
    assert ids(info(b"INTC", v1, 0x00010000)) == expected


def test_only_amd_and_intel_get_firmware_notes_and_a_vm_gets_none():
    assert ids(info(b"NTC", (302 << 16) | 12, 0)) == []
    assert ids(info(b"IFX", 0x0003005C, 5)) == ["ROCA"]           # only the ROCA test of an Infineon chip (D-048), not a firmware note
    assert ids(info(b"AMD", 0x0003005C, 5, virt="qemu")) == ["VIRTUAL"]
    assert ids(info(b"MSFT", 1, 2, b"Pluton.TPM.A")) == ["PLUTON"]
    assert "TPM-1 warns" in info(b"AMD", 0x0003005C, 5, virt="qemu").notes[0].text


def test_software_tpm_without_a_detected_vm_says_what_the_local_checks_make_of_it():
    """Tester 3, finding 1: the note must say what TPM-1 does. It passed until D-355; since then a TPM that is a program is a sign (KI-42)."""
    i = info(b"IBM", 0x20240125, 0x00120000, b"SW   TPM", virt="none")
    (n,) = i.notes
    assert (i.kind, n.id, n.level, i.status) == ("software", "SOFTWARE-TPM", "warn", "warn")
    assert "TPM-1 warns about it" in n.text and "never" not in n.text


def test_no_note_says_more_than_its_sources():
    for v1, v2, maker in ((0x00030057, 4, b"AMD"), ((302 << 16) | 12, 0, b"INTC"), (1, 2, b"MSFT")):
        for n in info(maker, v1, v2, b"Pluton.TPM.A" if maker == b"MSFT" else b"").notes:
            low = n.text.lower()
            assert not any(w in low for w in ("guarantee", "will work", "safe", "is supported", "banned")), n.text
    attest = info(b"AMD", 0x0003005C, 5).notes[0].text
    assert "on Windows" in attest and "on Linux" not in attest                                            # AMD says it of Windows only: the note claims nothing about Linux
    stutter = info(b"AMD", 0x00030050, 0x00020001).notes[0].text
    assert "for Windows" in stutter and "TGOS" not in stutter and "AMD names" not in stutter
    assert "kernel's comment writes these limits as 3.57.y.5 and 6.0.18.6" in stutter                 # tester 3, finding 2
    assert "does not always bring firmware above the kernel's limit" in stutter


# --- tgos status, the dashboard, the Windows pre-check --------------------------------------------------------------------------------------
def test_tgos_status_shows_the_tpm_and_keeps_its_exit_code(monkeypatch, capsys):
    from tgos import cli
    from tgos.policy.checks import EvalContext
    from tgos.status import collectors
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(collectors, "collect_local_measured_boot",
                        lambda *a, **k: types.SimpleNamespace(measured=None, context=EvalContext(mode="local", log_bound=False)))
    monkeypatch.setattr(cli, "_load_last_attestation", lambda: (None, ""))
    bad = info(b"AMD", 0x00030057, 4)
    monkeypatch.setattr(T, "read_linux", lambda virt: T.TpmInfo(error="no /dev/tpmrm0: the kernel drives no TPM 2.0"))
    rc_without = cli.main(["status", "--json"])
    assert json.loads(capsys.readouterr().out)["tpm"]["read"] is False
    monkeypatch.setattr(T, "read_linux", lambda virt: bad)
    assert cli.main(["status", "--json"]) == rc_without                            # the TPM's type never changes the exit code
    doc = json.loads(capsys.readouterr().out)
    assert [n["id"] for n in doc["tpm"]["notes"]] == ["AMD-FTPM-ATTEST", "AMD-FTPM-STUTTER", "TPM-REF-CODE"]
    assert all(c["id"] != "TPM-TYPE" for c in doc["checks"])                     # and is no check
    assert cli.main(["status"]) == rc_without
    out = capsys.readouterr().out
    assert "This PC's TPM: AMD fTPM, a firmware TPM in the processor's security processor, firmware 3.87.0.4" in out
    assert "[WARN] AMD lists fTPM firmware 3.*.0.*" in out


def test_the_dashboard_shows_what_status_read_and_checks_every_field():
    from tgos.dashboard.model import TpmView, build_tpm
    assert build_tpm(None) == TpmView() and build_tpm(None).text == "No status yet."
    assert build_tpm({"tpm": "x"}).read is False and build_tpm({"checks": []}).text.startswith("Not reported")
    for odd in (5, True, 1.5, "https://a.example/", {"a": 1}):                     # tester 3, finding 5
        v = build_tpm({"tpm": {"read": True, "notes": [{"level": "warn", "text": "t", "sources": odd}]}})
        assert v.notes[0]["sources"] == []
    assert build_tpm({"tpm": {"read": False, "error": "needs root"}}).text == "Not read: needs root"
    good = build_tpm({"tpm": info(b"AMD", 0x0003005C, 5).to_dict()})
    assert good.read and good.status == "warn" and good.firmware == "3.92.0.5" and good.notes[0]["id"] == "AMD-FTPM-ATTEST"
    odd = build_tpm({"tpm": {"read": True, "text": "x" * 5000 + "\x1b", "firmware": 7,
                             "notes": [{"level": "warn", "text": "t", "sources": ["javascript:alert(1)", "https://a.example/"]},
                                       {"level": "loud", "text": "u"}, "junk"]}})
    assert len(odd.text) == 300 and odd.firmware == "" and odd.notes == [{"id": "", "level": "warn", "text": "t",
                                                                          "sources": ["https://a.example/"]}]
    assert build_tpm({"tpm": info(b"IFX", 0x00070055, 0).to_dict()}).status == "info"


def test_the_dashboard_model_carries_the_tpm():
    from tgos.dashboard.model import Inputs, build_model
    m = build_model(Inputs(status={"checks": [], "verdict": None, "tpm": info(b"INTC", (302 << 16) | 12, 0).to_dict()}, now=0))
    assert m.tpm.read and m.tpm.notes[0]["id"] == "INTC-302-303" and m.to_dict()["tpm"]["status"] == "warn"
    assert build_model(Inputs(status={"checks": [], "verdict": None}, now=0)).tpm.read is False


def test_the_windows_precheck_names_the_tpm_and_keeps_its_exit_status(monkeypatch, capsys):
    from test_check_windows_pc import facts, pc
    plain = facts()
    with_tpm = facts(tpm_info=info(b"AMD", 0x0003005C, 5, virt=None).to_dict())
    lines = [(k, w, t) for k, w, t in pc.assess(with_tpm) if w.startswith("TPM ")]
    assert [(k, w) for k, w, _ in lines] == [("OK", "TPM 2.0"), ("INFO", "TPM type"), ("INFO", "TPM firmware")]
    assert lines[1][2] == "AMD fTPM, a firmware TPM in the processor's security processor, firmware 3.92.0.5"
    assert "pa-420" in lines[2][2]
    assert [x for x in pc.assess(with_tpm) if x[0] == pc.FIX] == [x for x in pc.assess(plain) if x[0] == pc.FIX]
    nopcr = pc.assess(facts(pcrs={}, tpm_info=T.TpmInfo(error="busy").to_dict()))
    assert ("INFO", "TPM type", "not read: busy") in nopcr
    pluton = pc.assess(facts(tpm_info=info(b"MSFT", 1, 2, b"Pluton.TPM.A").to_dict()))
    assert [w for k, w, t in pluton if t.startswith("Linux drives Pluton")] == ["TPM type"]   # not filed as "TPM firmware"
    monkeypatch.setattr(pc.sys, "platform", "win32")
    for f in (plain, with_tpm):
        monkeypatch.setattr(pc, "collect", lambda f=f: f)
        assert pc.main(["--no-games"]) == 0                                       # INFO lines never change the exit status
    out = capsys.readouterr().out
    assert out.count("[INFO] TPM type: AMD fTPM") == 1 and out.count("[INFO] TPM firmware: AMD lists fTPM firmware 3.*.0.*") == 1
    assert out.count("The TPM's firmware or key is on a list of faulty ones") == 1             # once: only after the AMD run


def test_the_windows_precheck_reads_the_tpm_with_the_same_bytes():
    """collect() sends tpminfo.command() through Windows' TPM Base Services (Tbsip_Submit_Command); the bytes are the same."""
    src = (T.__file__.rsplit("/src/", 1)[0] + "/tools/check-windows-pc.py")
    text = open(src, encoding="utf-8").read()
    assert "send = lambda cmd: submit(tbs, ctx, cmd)" in text and "tpminfo.read_properties(send)" in text
