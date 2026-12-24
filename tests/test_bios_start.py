"""A PC that started the old BIOS way, without UEFI (IN-12): what `tgos status`, the dashboard and `tgos why` tell the person at this PC. "Turn Secure Boot on" would be wrong there: an
installation that was made that way has no EFI partition and starts neither by UEFI nor with Secure Boot on. Only the advice changes, and only on the PC itself."""
from __future__ import annotations

import gzip
import json
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

import test_dashboard_simple as D
import test_why_game as WG
from test_ima_seal import tcg_event
from tgos import cli, whygame as W
from tgos.dashboard import simple as S
from tgos.eventlog import tcg
from tgos.policy import checks as C, measured
from tgos.policy.wellknown import WellKnownKeys
from tgos.status import boardinfo, collectors, sbcerts, tpminfo, tpmrefcode

REPO = Path(__file__).resolve().parents[1]
ADVICE, SEE_SB1 = C.with_bitlocker_note(C.REMEDIATION["bios_start"]), C.REMEDIATION["bios_start_too"]
NO_LOG = C.EvalContext(mode="local", log_bound=False, log_detail="Event log unreadable (run as root) or not provided by firmware.")


def bios_log() -> measured.MeasuredBoot:
    """What a BIOS writes: its version, the start of the option ROMs and of the disk's boot code, and no variable of UEFI. The head is that of a log from the lab."""
    raw = gzip.decompress((REPO / "tests/fixtures/eventlogs/fc45-mokpolicy00.eventlog.bin.gz").read_bytes())
    head = raw[:32 + struct.unpack("<I", raw[28:32])[0]]
    events = [tcg_event(0, tcg.EV_S_CRTM_VERSION, b"1\0"), *(tcg_event(p, tcg.EV_SEPARATOR, bytes(4)) for p in range(8)), tcg_event(4, 0x5, b"Calling INT 19h"), tcg_event(4, 0xD, b"x" * 440)]
    return measured.interpret(tcg.parse(head + b"".join(events)), bound_pcrs=set(collectors.FIRMWARE_PCRS))


PCS = {"no log": (None, NO_LOG), "a log of the BIOS": (bios_log(), C.EvalContext(mode="local", log_bound=True, log_detail="Event log replay equals the TPM's PCRs."))}


def status(monkeypatch, capsys, uefi: bool, which: str = "no log") -> dict:
    """What `tgos status --json` prints. Everything but the policy and this PC's way of starting is a stand-in."""
    mb, context = PCS[which]
    nothing = SimpleNamespace(to_dict=dict, bios_date="")
    monkeypatch.setattr(cli.os, "geteuid", lambda: 0)
    monkeypatch.setattr(collectors, "started_by_uefi", lambda: uefi)
    monkeypatch.setattr(collectors, "collect_runtime", lambda: C.RuntimeState(kernel_release="7.3", os_id="bazzite", lockdown="integrity", sig_enforce=True, kexec_load_disabled=1, iommu_groups=20,
                                                                              iommu_domain_types=["DMA"] * 20, dmar_or_ivrs_present=True, tpm_present=True, tpm_version=2, virtualization="none"))
    monkeypatch.setattr(collectors, "collect_local_measured_boot", lambda: collectors.LocalMeasuredBoot(measured=mb, context=context))
    for module in (tpminfo, boardinfo, sbcerts):
        monkeypatch.setattr(module, "read_linux", lambda *_: nothing)
    monkeypatch.setattr(tpminfo, "with_reference_code", lambda *_: nothing)
    monkeypatch.setattr(tpmrefcode, "me_version", lambda: "")
    monkeypatch.setattr(cli, "_load_last_attestation", lambda: (None, ""))
    assert cli.main(["status", "--json"]) == 1
    return json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("which", PCS)
def test_only_the_advice_changes_and_only_without_uefi(monkeypatch, capsys, which):
    before, after = (status(monkeypatch, capsys, uefi, which) for uefi in (True, False))
    advice = {c["id"]: c.pop("remediation") for c in after["checks"]}
    old = {c["id"]: c.pop("remediation") for c in before["checks"]}
    assert after == before                                             # statuses, details, evidence and the verdict
    changed = {i for i in advice if advice[i] != old[i]}
    assert changed == ({"MB-1", "SB-1"} if which == "no log" else {"MB-2", "SB-1", "SB-2", "K-1", "K-6"})
    assert advice["SB-1"] == ADVICE and {advice[i] for i in changed - {"SB-1"}} == {SEE_SB1}              # the whole text stands once in the output of `tgos status`
    assert "Enable Secure Boot in firmware setup" in old["SB-1"] and not [i for i, a in advice.items() if "Secure Boot in firmware setup" in a or "enroll-secure-boot-key" in a]


def test_which_checks_and_which_results_get_it():
    """Directly, because the two PCs above have no key of their own (SB-3) and nothing that only warns."""
    every = ("TPM-1", "MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "SB-4", "K-1", "K-2", "K-6", "IO-1")

    def after(sb1=C.FAIL, status=C.FAIL, was="was"):
        rows = [C.Check(i, i, sb1 if i == "SB-1" else status, "measured", "detail", was) for i in every]
        C.without_uefi(rows)
        assert [(c.id, c.status, c.detail) for c in rows] == [(i, sb1 if i == "SB-1" else status, "detail") for i in every]
        return {c.id: c.remediation for c in rows if c.remediation != was}
    others = {i: SEE_SB1 for i in ("MB-1", "MB-2", "SB-2", "SB-3", "K-1", "K-6")}
    assert after() == after(status=C.UNKNOWN) == {"SB-1": ADVICE, **others}
    for status in (C.PASS, C.WARN, C.NA):
        assert after(status=status) == {"SB-1": ADVICE}
        assert after(sb1=status) == {}                                 # Secure Boot was on: the PC started by UEFI, whatever hides the kernel's folder
    assert after(was=C.REMEDIATION["no_cmdline"]) == {}                # that advice points at MB-1 already


@pytest.mark.parametrize("text", [C.REMEDIATION["bios_start"], S.SENTENCES[C.REMEDIATION["bios_start"]]], ids=["the engine", "the simple view"])
def test_the_steps_stand_in_an_order_that_keeps_the_files_and_windows(text):
    """Files first: converting a disk can't be undone. Then Windows, which doesn't start without CSM. One on the same disk as TGOS can't be converted: TGOS's boot program has taken the
    place of its start code, and mbr2gpt refuses a disk with partitions of Linux."""
    steps = ("save your files on another disk", "leave CSM on for now", "disk of its own", S.MBR2GPT, "the same disk as TGOS", "refuses: change nothing", "help first", "once it", "CSM", "from", "entry with UEFI in its name")
    at = [0]
    for step in steps:
        at.append(text.index(step, at[-1]))
    assert text.count("turn off CSM") + text.count("turn CSM off") == 1 and "install" in text[at[-1]:]


def test_how_the_pc_started_is_read_from_the_kernel(tmp_path):
    assert collectors.started_by_uefi(str(tmp_path)) is False
    (tmp_path / "sys/firmware/efi").mkdir(parents=True)                # also when its variables cannot be read (noefi, efi=noruntime)
    assert collectors.started_by_uefi(str(tmp_path)) is True


def test_a_verifier_and_the_evidence_know_nothing_of_it():
    """The word of the PC about its own start must not reach a judge, not even for an advice (docs/security-invariants.md)."""
    for f in (REPO / "src/tgos").rglob("*.py"):
        names = [x for x in ("without_uefi", "started_by_uefi") if x in f.read_text()]
        assert not names or f.name in ("cli.py", "checks.py", "collectors.py"), f
    for mode in ("local", "remote"):
        rows = C.evaluate(None, C.RuntimeState(), WellKnownKeys.load(), C.EvalContext(mode=mode, log_bound=False))
        assert rows and not [c.id for c in rows if "old BIOS way" in c.remediation]


def test_the_simple_view_and_the_report_about_a_game_say_it_too(monkeypatch, capsys):
    doc = status(monkeypatch, capsys, uefi=False)
    said = S.build(D.model({k: doc[k] for k in ("checks", "verdict")}))
    plain = S.advice(ADVICE)[0]
    assert [x.do for x in said.attention if x.code == "SB-1"] == [f"What to do: {plain}"] and plain.startswith(S.BITLOCKER) and "CSM or Legacy" in plain
    assert S.advice(SEE_SB1) == (plain, True) and [x.do for x in said.attention if x.code == "MB-1"] == ["What to do: same step as above."]
    assert not [x for x in said.attention if "enroll-secure-boot-key" in x.do or "UEFI mode" in x.do]
    w, text = WG.of([WG.entry()], checks=W.read_checks({**doc, "meta": {"boot_id": "b"}}, "b"))
    assert plain in " ".join(w.todo) + w.summary and "enroll-secure-boot-key" not in text and "CSM or Legacy" in text
