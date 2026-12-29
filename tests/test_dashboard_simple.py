"""The simple view of the dashboard (tgos.dashboard.simple, D-325): it uses everyday words, and it hides no problem.

The statuses come from TGOS's real policy: the captures of lab VMs in tests/fixtures, the event logs of TGOS 0.1.8 in tests/vectors, and boot command lines that were
changed on purpose. After a change of a sentence, write the two files of evidence/simple-dashboard again and read what changed:
`TGOS_WRITE_EXAMPLES=1 PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_dashboard_simple.py -k "examples or written_down"`"""
from __future__ import annotations

import ast
import copy
import datetime
import json
import os
import re
import stat
from pathlib import Path

import pytest

import test_deployment_pin as T
import test_kernel_fixes as K
import test_settings as SET
import test_why_game as WG
from test_cmdline_semantics import PROTECTED, STOCK_ARGV, appraise
from test_audit_policy import minimal_entries
from test_dashboard_plain import check
from test_honest_machines import lost
from tgos import games as G, whygame as W
from tgos.dashboard import plain, simple as S
from tgos.dashboard.model import AttestationConfig, Inputs, build_model
from tgos.dashboard.sources import load_games
from tgos.eventlog import tcg, uefi
from tgos.mode import COMES_BACK, NOT_RECORDED
from tgos.policy import checks as C, cmdline as kcmd, measured
from tgos.status import guards

REPO = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"
EXAMPLES = REPO / "evidence/simple-dashboard/examples.md"
NOW = 1796300000.0
RANK = {"pass": 0, "n/a": 0, "warn": 1, "unknown": 2, "fail": 3}


def line(argv, **state) -> dict:
    _, c, v = appraise(argv, "local", **state)
    return {"meta": {}, "checks": [x.to_dict() for x in c.values()], "verdict": v}


def pc(log="tgos-0.1.8-protected", **k) -> dict:
    return WG.a_pc(log, read=WG.status_by_tgos, **k)


def warnings(*ids) -> list[dict]:
    return [{"id": i, "level": "warn", "text": f"technical text of {i}", "sources": []} for i in ids]


UNSEALED = [w.replace("composefs-verity", "composefs") for w in SET.words()]


def newest(day: datetime.date = K.READ, words=None, seal_coming=False, **k) -> dict:
    """A PC whose TGOS is as new as this code. 0.1.8's record of the start does not hold what K-11 to K-14 read, and its kernel and boot loader are old, so the other states
    here show notes that no PC with the newest version has. K-11, K-13 and K-14 are judged by the real policy for a start whose initrd measures like today's and carries no mark
    of a lab run (KI-314), K-15 for a kernel that lacks one repair of 2026-12-19, on `day`. K-12 and SB-5 pass, as on the real PC (evidence/M5/0.1.10)."""
    fixes = K.kf.KernelFixes({K.KERNEL: (K.kf.Fixes("7.3.7", datetime.date(2026, 12, 19), 549),)}, K.READ, "made up")
    start, _ = T.appraise(words=words or SET.words(), seal_coming=seal_coming, mode="local", reference=T.listing(), pins=False, entry={"records_state": True})
    now = {i: start[i].to_dict() for i in ("K-11", "K-13", "K-14")} | {"K-15": K.appraise(fixes=fixes, now=day)["K-15"].to_dict()}
    status = pc(**k)
    return {**status, "checks": [now.get(r["id"]) or ({**r, "status": "pass", "remediation": "", "evidence": {}} if r["id"] in ("K-12", "SB-5") else r) for r in status["checks"]]}


HARDWARE = {"tpm": {"read": True, "kind": "firmware", "text": "x", "notes": warnings("ROCA", "ST-TPM-FAIL")}, "board": {"read": True, "text": "x", "notes": warnings("PREBOOT-DMA")},
            "secure_boot_certs": {"read": True, "text": "x", "kek": [], "db": [], "notes": warnings("DBX-OLD", "KEK-2023")}}
NO_IOMMU = {"iommu_groups": 0, "dmar_or_ivrs_present": False}
CASES = {
    "met, with the newest TGOS": lambda: newest(),
    "met, on the first start after an installation": lambda: newest(words=UNSEALED, seal_coming=True),
    "met, and the files are not sealed after days": lambda: newest(words=UNSEALED),
    "met, and no newer TGOS came for a month": lambda: newest(datetime.date(2027, 1, 20)),
    "met": lambda: pc(),
    "Secure Boot is off": lambda: pc(secure_boot=False),
    "Secure Boot and the IOMMU are off": lambda: pc(secure_boot=False, **NO_IOMMU),
    "after a reset of the BIOS": lambda: WG.status_by_tgos(tpm_present=False, tpm_version=None, secure_boot_efivar=0, **NO_IOMMU),
    "General mode": lambda: pc("tgos-0.1.8-general"),
    "General mode, because the chip didn't record the start": lambda: refused(pc("tgos-0.1.8-general")),
    "General mode, and the chip gives no answer anymore": lambda: pc("tgos-0.1.8-general", tpm_silent=True, tpm_present=False, tpm_version=None),
    "General mode, IOMMU off in the BIOS": lambda: pc("tgos-0.1.8-general", **NO_IOMMU),
    "start options were lost": lambda: line(lost("lockdown", "sysctl.kernel.kexec_load_disabled", "intel_iommu"), cpu_vendor="GenuineIntel"),
    "no marker of TGOS": lambda: line(STOCK_ARGV),
    "an unsigned driver": lambda: line(STOCK_ARGV + PROTECTED, tainted=1 << 13),
    "a start option was added": lambda: line(STOCK_ARGV + PROTECTED + ["iommu=pt"]),
    "a virtual machine": lambda: pc(virtualization="kvm"),
    "General mode, with a tweak for games": lambda: line(STOCK_ARGV + ["tgos.mode=general", "mitigations=off"], lockdown="none", kexec_load_disabled=0),
    "General mode, with an unsigned driver": lambda: pc("tgos-0.1.8-general", tainted=1 << 13),
    "a key was added to Secure Boot": lambda: changed(pc(), "SB-3", status="fail", remediation=C.REMEDIATION["mok"], evidence={"not_well_known": ["CN=My driver key"], "not_well_known_count": 1}),
    "the added keys cannot be read": lambda: pc(mok={}),
    "SELinux was switched off by a start option": lambda: line(STOCK_ARGV + PROTECTED + ["enforcing=0"], selinux="permissive"),
    "a start option with quotation marks": lambda: line(STOCK_ARGV + PROTECTED + ["acpi_osi=!Windows 2020"]),
    "an unsigned driver, and no security chip": lambda: WG.status_by_tgos(tpm_present=False, tpm_version=None, tainted=1 << 13),
    "the security chip gives no answer": lambda: WG.status_by_tgos(tpm_present=False, tpm_version=None, tpm_silent=True, kexec_load_disabled=0),
    "one check gave no answer": lambda: changed(pc(), "K-5", status="unknown", remediation=""),
    "warnings about the hardware": lambda: pc() | HARDWARE,
    "protection settings were lost": lambda: changed(pc(), "PM-1", status="warn", remediation=C._restore(kcmd.parse("tgos.mode=protected"), "no_mark", LOST), evidence={"mode": "protected", "missing": LOST}),
    "a second list of blocked drivers": lambda: line(STOCK_ARGV + ["module_blacklist=nouveau"] + PROTECTED),
    "a second list of blocked drivers, which TGOS keeps blocked": lambda: changed(line(STOCK_ARGV + ["module_blacklist=nouveau"] + PROTECTED), "K-6", remediation=C.KEPT_BLOCKED,
                                                                                  evidence={"unread_blacklist": ["nouveau"], "kept_blocked": True}),
    "the record doesn't match the security chip": lambda: pc(context={"log_bound": False, "log_detail": "Event log replay mismatch in PCR [4]"}),
    "General mode, and the record does not match": lambda: pc("tgos-0.1.8-general", context={"log_bound": False}),
    "the record was changed after the start": lambda: pc(context={"boot_seal": "mismatch"}),
    "General mode, and the record was changed": lambda: pc("tgos-0.1.8-general", context={"boot_seal": "mismatch"}),
    "the record was not sealed": lambda: pc(context={"boot_seal": "missing"}),
    "the firmware shows Secure Boot as on and checks nothing": lambda: pc(edit=WG.without(7, lambda e: e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and "d\0b\0".encode() in e.data[:64])),
    "several keys were added to Secure Boot": lambda: changed(pc(), "SB-3", status="fail", remediation=C.REMEDIATION["mok"], evidence={
        "not_well_known": ["CN=My driver key", "CN=Another key"], "not_well_known_count": 2}),
    "more keys were added than TGOS reads": lambda: pc(context=WG.key_list(minimal_entries(uefi.MAX_SIGNATURE_ENTRIES + 1))),
}
LOST = ["proc_mem.force_override=ptrace", "module_blacklist=ryzen_smu"]                               # two that no check asks for (KI-552)
IN_TECHNICAL_WORDS = ("one check gave no answer", "more keys were added than TGOS reads")          # there the page has no plain words for all of it, and says so


def changed(base: dict, cid: str, **new) -> dict:
    """The status with one check changed, and the verdict that the real policy gives then."""
    base = copy.deepcopy(base)
    next(r for r in base["checks"] if r["id"] == cid).update(new)
    return judged(base, {})


def refused(status: dict) -> dict:
    """The same, after a try of Protected Gaming Mode that a working chip did not record (helper.collect_meta; D-460)."""
    return {**status, "meta": {**status["meta"], "last_protected_start_not_recorded": True}}


def judged(status: dict, changes: dict) -> dict:
    """The status with some checks changed (None: the check is missing), and the verdict that the real policy gives then."""
    rows = [{**r, "status": changes.get(r["id"], r["status"]), "remediation": r["remediation"] or (f"Advice about {r['id']}." if changes else "")} for r in status["checks"]
            if changes.get(r["id"], "") is not None]
    return {**status, "checks": rows, "verdict": C.eac_v2_verdict([C.Check(id=r["id"], title=r["title"], status=r["status"], basis=r["basis"], detail=r["detail"]) for r in rows])}


class Made(dict):
    """The states, each made once and inside a test: tests/conftest.py lets the kernel of the event logs that `line` uses count as published only there."""
    def __missing__(self, name):
        self[name] = CASES[name]()
        return self[name]


MADE = Made()


@pytest.fixture
def cases() -> Made:
    return MADE


def model(status, source="helper", age=20, **k):
    status = copy.deepcopy(status)
    if isinstance(status, dict):
        status["meta"] = {**status.get("meta", {}), "generated_at": NOW - age, "boot_id": "b"}
        status.pop("last_attestation", None)
    return build_model(Inputs(**{"status": status, "status_source": source, "now": NOW, "local_boot_id": "b", **k}))


def everything(v: S.SimpleView) -> str:
    return "\n".join([v.title, v.text, v.virtual, v.old, *(f"{x.title}\n{x.said}" for x in v.attention + v.parts + v.notes), *(f"{a} {b}" for a, b in v.help)])


PROGRAMS = re.compile(r"ujust [a-z-]+[a-z]|rpm-ostree kargs --delete=[^;,` <]+|rpm-ostree kargs --append=[\w=,]*\w|rpm-ostree initramfs(?:-etc --untrack-all| --disable)|systemctl unmask [^;)`]+|mokutil --[a-z-]+[a-z]|bootupctl [a-z]+|"
                      r"fwupdmgr [a-z]+|--delete=|tgos status --json")


def commands(text: str) -> set[str]:
    """What a person has to type for an advice: a plain text must keep all of it."""
    return set(PROGRAMS.findall(text))


ONLY_A_RESTART = {C.REMEDIATION[k] for k in ("lockdown", "kexec", "iommu_restart", "no_mark_general")}


def counted_as(n: int) -> str:
    return f"{n} protection{'' if n == 1 else 's'}"


def hides_nothing(m) -> S.SimpleView:
    """The three promises of simple.py, for one model. What is wrong is read here from the rows and the verdict, not from simple.py."""
    v, by, verdict = S.build(m), S.rows_of(m), m.verdict
    failing = {f["id"] for f in verdict.failing}
    failed = {i for i in {*verdict.gating, *failing} if i in failing or i in by and by[i].status == "fail"}
    wrong = failed | {i for i in verdict.gating if i not in by or by[i].status not in ("pass", "warn", "n/a")} | {*verdict.not_evaluated, *verdict.unknown}
    lines = {x.code: x for x in v.attention if x.code}
    counted = sum(int(n) for x in v.attention if x.look == "unknown" for n in re.findall(r"^(\d+) (?:more )?checks? ha(?:s|ve) no (?:proof yet|result)$", x.title))
    # 1. never milder than the verdict, and green only where the verdict is green
    assert RANK[v.look] >= RANK[verdict.status], (v.look, verdict.label)
    assert (v.look == "pass") <= (verdict.status == "pass" and not wrong and not m.source.stale and not m.platform.is_virtual and m.source.kind == "helper")
    assert not failed or v.look == "fail" or not verdict.available, (failed, v.look)
    if verdict.available:
        # every failed or unclear check that counts has a line of its own, or is counted in one because another failure explains it, or is what General mode itself switches off
        silent = wrong - set(lines)
        off = {i for i in silent if m.mode.current == "general" and i in by and by[i].remediation in ONLY_A_RESTART}
        off -= {"K-10"} if failed & {"TPM-1", "MB-1", "SB-1"} else set()                                               # then one of these explains it, and it is counted there
        assert len(silent - off) == counted, (silent, off, counted, [x.title for x in v.attention])
        n = len(off & failed)                                                                                          # the start files (K-10) are not compared there: nothing of them is off
        assert not off or v.title.count("General mode") == 1 and (("some protection " if not n else f"{counted_as(n)} ") + ({False: "is", True: "was"} if n < 2 else {False: "are", True: "were"})[bool(v.old)] + " off in th" in v.text or not verdict.state == "not_met"), (off, v.text)
        assert not [i for i in silent if i in by and C.REMEDIATION["unsigned_module"] in by[i].remediation]          # evidence of its own
        assert not (silent - off) or any(x.look != "unknown" or "no result" in x.title for x in v.attention), silent
    for i in wrong & set(lines):
        assert lines[i].look == ("fail" if i in failed else "unknown"), (i, lines[i])
    # a part of the PC is green only when every check of it that counts passed
    for (title, ids, _good), part in zip(S.PARTS, v.parts):
        assert part.title == title and (part.look != "pass" or not wrong & set(ids)) and (part.look != "fail" or failed & set(ids)) and (part.look != "pass" or not any(
            i in by and by[i].status == "warn" for i in ids)), (part, wrong)
    # every row that is not in order has its line, with the same sign, whether it counts or not; so has every warning about the hardware, and every message
    noted = {x.code: x for x in v.notes if x.code}
    in_one = [int(x.title.split()[0]) for x in v.notes if x.title.endswith("no proof either")]
    taken_back = {r.id for r in by.values() if r.id not in {*verdict.gating, "PM-1"} and r.status == "unknown" and r.detail.startswith("UNVERIFIED: ") and "(see MB-" in r.detail}
    assert in_one == ([len(taken_back)] if taken_back else []) and (not taken_back or {"MB-1", "MB-2"} & set(lines)), (in_one, taken_back)          # counted in one line, and what is behind it has its own
    quiet = {r.id for r in by.values() if r.shown == "unknown" and r.plain and "What to do" not in r.plain and r.id not in {*wrong, *taken_back, "PM-1"} and r.id not in lines}        # nothing to do about it
    folded = [int(x.title.split()[0]) for x in v.notes if x.title.endswith(" more checks gave no answer")]
    assert folded == ([len(quiet)] if len(quiet) > 1 else []), (folded, quiet)
    for r in by.values():
        if r.shown in ("fail", "warn", "unknown") and r.id not in {*wrong, *taken_back, *(quiet if folded else ()), *(() if r.evidence.get("missing") else ("PM-1",))} and not (r.id in ("VIRT-1", "TPM-1") and (m.platform.is_virtual or verdict.virtual or verdict.state == "met_on_virtual_tpm")):
            x = lines.get(r.id) or noted.get(r.id)
            assert x is not None and x.look == r.shown, (r.id, r.shown, x)
            assert x.said, r.id
            if (r.id, r.status) not in S.CHECKS and not r.plain and not r.remediation:
                assert r.detail in x.said, r.id
    told = "\n".join(f"{x.title}\n{x.text}" for x in v.notes)
    for found in (m.guards, m.tpm.notes, m.board.notes, m.secure_boot_certs.notes):
        for n in found:
            if n["level"] == "warn":
                assert (S.NOTES[n["id"]][0] if n["id"] in S.NOTES else n["text"]) in told, n["id"]
    said = "\n".join(x.title + "\n" + x.said for x in v.attention)
    for n in m.notices:
        assert n.kind in ("stale", "no_status") or n.kind.startswith("account ") and S.accounts.ADVICE[n.kind[8:]][0] in said or n.text.replace("Refresh", f'"{S.AGAIN}"').removeprefix("The last check broke off: ") in said, n.text
    # nobody is told which mode this was while the record that names it is not proven
    pm = by.get("PM-1")
    if pm is not None and pm.status == "unknown" and pm.evidence.get("mode") != "general":
        assert "didn't start in" not in everything(v) and (not v.parts or v.parts[-1].text in ("TGOS can't tell whether it's on.", "It couldn't be checked: see above.", "It needs your attention: see above."))
    if v.title.count("General mode") and v.parts:                   # and the page does not contradict itself
        assert v.parts[-1].look != "pass" and v.parts[-1].text in ("It's off: this is General mode.", "It's off: it can't start without the security chip (TPM).", "It needs your attention: see above.", "It couldn't be checked: see above.")
    # 2. no advice is cut
    for x in v.attention:
        fix = by[x.code].remediation if x.code in by else ""
        if fix and "same step as above" not in x.do:
            assert commands(fix) - LEFT_OUT <= commands(x.do), (fix, x.do)
            assert ("BitLocker" in x.do) >= ("BitLocker" in fix) and ("BitLocker" in x.do) >= S.needs_the_key(x.do), x.do
    # who has to type something is told where (a text that TGOS quotes in technical words may name a command in passing)
    assert ("`" in "".join(x.said.partition("In technical words: ")[0] for x in v.attention + v.notes)) <= (S.TERMINAL_HELP in v.help)
    # a restart into Protected Gaming Mode is offered only where the page is about this PC as it is now
    assert v.button != "protected" or m.mode.current == "general" and not m.source.stale and m.source.kind == "helper"
    assert v.button or m.source.kind != "helper" or v.look == "pass" or verdict.state in ("met", "met_on_virtual_tpm") and not m.source.stale
    return v


JARGON = ("PCR", "TCG", "event log", "cmdline", "command line", "boot_aggregate", "EK certificate", "attest", "MEASURED", "RUNTIME", "kexec", "lockdown=", "swtpm", "OVMF", "emediation", "polkit",
          "pkexec", "JSON", "initramfs", "initrd", "dbx", "shim", "IOTLB", "Authenticode", "policy engine", "verdict", "NOT MET", "D-0", "KI-")


def plain_words_only(v: S.SimpleView):
    """Outside commands and the names of settings, which stand in quotation marks."""
    text = re.sub(r"`[^`\n]*`|\"[^\"\n]*\"", "", "\n".join([v.title, v.text, v.virtual, v.old, *(f"{x.title}\n{x.said}" for x in v.attention + v.parts + [x for x in v.notes if x.title.endswith("either")]), *(b for _a, b in v.help)]))
    assert not [w for w in JARGON if w in text], [ln for ln in text.splitlines() if any(w in ln for w in JARGON)]
    assert "technical words" not in text, text


# --- the page as a whole ----------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", CASES)
def test_every_state_of_a_pc_is_told_in_plain_words_and_nothing_is_hidden(cases, name):
    v = hides_nothing(model(cases[name]))
    if name not in IN_TECHNICAL_WORDS:
        plain_words_only(v)
    hides_nothing(model(cases[name], age=4000))
    hides_nothing(model(cases[name], local_boot_id="another start"))
    for source in ("file", "testing"):
        v = hides_nothing(model(cases[name], source))
        assert v.look != "pass" and v.button == "" and v.title.startswith("The ") and "in this file" in v.title and v.text.startswith("You're looking at a file, not at this PC.")


@pytest.mark.parametrize("name", sorted(p.name for p in FIX.glob("status-*.json")))
def test_the_captures_of_real_runs(name):
    for source in ("helper", "file"):
        hides_nothing(model(json.loads((FIX / name).read_text()), source))


@pytest.mark.parametrize("name", ["met", "General mode", "a virtual machine"])
def test_no_single_check_can_go_wrong_in_silence(cases, name):
    base = cases[name]
    ids = [r["id"] for r in base["checks"]]
    assert set(C.VERDICT_CHECKS if hasattr(C, "VERDICT_CHECKS") else C.EAC_V2_CHECKS) <= set(ids) and len(ids) > 20
    for i in ids:
        for st in ("fail", "unknown", "warn", "n/a", "not a status", None):
            v = hides_nothing(model(judged(base, {i: st})))
            if st in ("fail", "unknown", None) and i in W.PLAIN and name == "met":
                assert v.look == "fail" and v.title in ("This PC doesn't meet the security requirements", "This PC couldn't be fully checked"), (i, st, v.title)


def test_two_checks_at_once(cases):
    counted = [i for i in W.PLAIN]
    for a in counted:
        for b in counted:
            if a < b:
                for x, y in (("fail", "fail"), ("fail", "unknown"), ("unknown", "fail"), ("fail", None)):
                    hides_nothing(model(judged(cases["met"], {a: x, b: y})))


def test_a_check_that_this_view_does_not_know_is_shown_in_its_own_words(cases):
    st = copy.deepcopy(cases["met"])
    st["checks"] += [check("K-99", "fail"), check("K-98", "warn"), check("K-97", "pass")]
    v = S.build(model(st))
    shown = {x.code: x for x in v.notes}
    assert shown["K-99"].said == "In technical words: technical text of K-99\nWhat to do, in technical words: advice of K-99" and shown["K-98"].look == "warn" and "K-97" not in shown
    st["verdict"] = {"state": "not_met", "failing": ["K-99", "K-96"], "not_evaluated": [], "unverified": []}
    v = S.build(model(st))
    new = {x.code: x for x in v.attention}
    assert new["K-99"].title == "K-99" and new["K-99"].text == "In technical words: technical text of K-99" and new["K-96"].title == "The check K-96" and v.look == "fail"


def test_a_verdict_and_its_rows_that_disagree_are_never_met(cases):
    st = copy.deepcopy(cases["met"])
    next(r for r in st["checks"] if r["id"] == "K-2")["status"] = "fail"          # the verdict still says met
    v = S.build(model(st))
    assert v.look == "fail" and v.title == "This PC doesn't meet the security requirements" and [x.code for x in v.attention] == ["K-2"]
    st = copy.deepcopy(cases["met"])
    st["verdict"]["state"] = "super"
    v = S.build(model(st))
    assert v.look != "pass" and v.title == "The result of the last check can't be used" and "super" in v.text and v.button == "refresh"


@pytest.mark.parametrize("name, look, title, button, codes", [
    ("met", "pass", "This PC meets the security requirements", "", []),
    ("Secure Boot is off", "fail", "This PC doesn't meet the security requirements", "refresh", ["SB-1", ""]),
    ("Secure Boot and the IOMMU are off", "fail", "This PC doesn't meet the security requirements", "refresh", ["SB-1", "IO-1", ""]),
    ("after a reset of the BIOS", "fail", "This PC doesn't meet the security requirements", "refresh", ["SB-1", "TPM-1", "IO-1", ""]),
    ("General mode", "fail", "This PC is in General mode", "protected", []),
    ("General mode, IOMMU off in the BIOS", "fail", "This PC is in General mode", "protected", ["IO-1"]),
    ("no marker of TGOS", "fail", "This PC doesn't meet the security requirements", "refresh", ["PM-1", "IO-1", "K-3", "K-4", "K-10"]),
    ("a virtual machine", "warn", "This virtual machine passed the checks", "", []),
    ("General mode, with a tweak for games", "fail", "This PC is in General mode", "protected", ["K-6"]),
    ("General mode, with an unsigned driver", "fail", "This PC is in General mode", "protected", ["K-2"]),
    ("a key was added to Secure Boot", "fail", "This PC doesn't meet the security requirements", "refresh", ["SB-3"]),
    ("an unsigned driver, and no security chip", "fail", "This PC doesn't meet the security requirements", "refresh", ["TPM-1", "K-2", ""]),
    ("the security chip gives no answer", "fail", "This PC doesn't meet the security requirements", "refresh", ["TPM-1", ""]),
    ("one check gave no answer", "fail", "This PC couldn't be fully checked", "refresh", ["K-5"]),
    ("the record doesn't match the security chip", "fail", "This PC doesn't meet the security requirements", "refresh", ["MB-1", ""]),
    ("the record was changed after the start", "fail", "This PC doesn't meet the security requirements", "refresh", ["MB-2", ""]),
    ("General mode, and the record was changed", "fail", "This PC is in General mode", "protected", ["MB-2", ""]),
    ("the record was not sealed", "fail", "This PC doesn't meet the security requirements", "refresh", ["MB-2"]),
    ("the firmware shows Secure Boot as on and checks nothing", "fail", "This PC doesn't meet the security requirements", "refresh", ["K-1"]),
    ("warnings about the hardware", "pass", "This PC meets the security requirements", "", [])])
def test_the_top_of_the_page(cases, name, look, title, button, codes):
    v = S.build(model(cases[name]))
    assert (v.look, v.title, v.button, [x.code for x in v.attention]) == (look, title, button, codes)


def test_an_old_result_is_told_as_the_past(cases):
    v = S.build(model(cases["met"], age=4000))
    assert (v.look, v.title, v.button) == ("warn", "This PC met the security requirements when it was last checked", "refresh") and v.old == "The last security check is old." and v.text.startswith(f"{v.old} ")
    v = S.build(model(cases["General mode"], local_boot_id="another start"))
    assert v.title == "This PC was in General mode when it was last checked" and v.button == "refresh" and "from before the last restart" in v.old      # the restart may have changed the mode
    v = S.build(model(cases["Secure Boot is off"], age=-500))
    assert v.title == "This PC didn't meet the security requirements when it was last checked" and "There's no telling when" in v.old


def test_without_a_result(cases):
    v = S.build(model(None, "none"))
    assert (v.look, v.title, v.button) == ("unknown", "This PC hasn't been checked yet", "refresh") and not v.attention and not v.parts and not v.notes and "BIOS" not in everything(v)
    for bad, look, title in (({"status_refused": "The file is not root's."}, "fail", "TGOS found a result that it doesn't trust"), ({"status_error": "not a JSON file"}, "warn", "The saved result can't be read")):
        v = hides_nothing(model(None, "none", **bad))
        x, = v.attention
        assert (x.look, x.title, v.title, v.button) == (look, title, "The result of the last check can't be used", "refresh") and "been checked yet" not in everything(v)
        assert next(iter(bad.values())) in x.text and x.do == 'What to do: Press "Check now". If this comes back, restart the PC.' and "Refresh" not in everything(v)
    v = S.build(model({"checks": [], "verdict": {"state": "met", "failing": [], "not_evaluated": [], "unverified": []}}))
    assert v.look != "pass" and v.title == "This PC couldn't be fully checked" and v.attention[0].title == "15 checks have no result"
    m = model({"checks": [], "verdict": None, "meta": {"error": "FileNotFoundError: [Errno 2] x"}})                    # the check itself ran into an error (helper.build_snapshot)
    v = hides_nothing(m)
    x, = v.attention
    assert (v.title, v.text, v.button) == ("The result of the last check can't be used", 'Press "Check now". It takes a few seconds.', "refresh")
    assert x.title == "The last check broke off" and x.text == "In technical words: FileNotFoundError: [Errno 2] x" and x.do.startswith('What to do: Press "Check now".')
    assert m.verdict.note == "The last check broke off." and model(None, "none").verdict.note == "No platform status available yet."
    broken = copy.deepcopy(cases["met"]) | {"verdict": {"state": "met", "failing": "SB-1"}}
    v = hides_nothing(model(broken))
    assert v.look == "unknown" and v.title == "The result of the last check can't be used" and v.button == "refresh"


def test_the_line_with_the_age():
    m = model(pc())
    assert S.checked_text(m.source, NOW) == "Last checked 20 s ago." and S.checked_text(m.source, NOW + 600) == "Last checked 10 min ago."
    assert S.checked_text(m.source, NOW - 600) == ""                                                                 # the clock was set back: "There's no telling when" stands above it, and no time beside that
    assert S.checked_text(model(None, "none").source, NOW) == "" and "from a file, not from this PC" in S.checked_text(model(pc(), "file").source, NOW)


def test_the_parts_hold_every_check_that_counts_once():
    ids = [i for _t, those, _g in S.PARTS for i in those]
    assert sorted(ids) == sorted(C.EAC_V2_CHECKS) == sorted(W.PLAIN) == sorted(W.SHORT)


def test_the_same_step_is_written_once(cases):
    v = S.build(model(cases["start options were lost"]))
    steps = [x.do for x in v.attention]
    assert sum("ujust tgos-restore-parameters" in x for x in steps) == 1 and steps[1:3] == ["What to do: same step as above."] * 2 and v.text.startswith("3 things need your attention")


def test_general_mode_does_not_hide_what_a_restart_would_not_help(cases):
    """The restart into Protected Gaming Mode takes the added option and the driver along: without a line of its own the next result would be a surprise."""
    v = S.build(model(cases["General mode, with a tweak for games"]))
    x, = v.attention
    assert x.code == "K-6" and "--delete=mitigations=off" in x.do and "1 thing needs your attention: see below. Fix that, then restart into Protected Gaming Mode" in v.text
    x, = S.build(model(cases["General mode, with an unsigned driver"])).attention
    assert (x.code, x.title) == ("K-2", "A driver without a valid signature was loaded") and "`grep -l E /sys/module/*/taint`" in x.do


@pytest.mark.parametrize("case, says", [("General mode, because the chip didn't record the start", "Shut the PC down completely, then switch it on to try again."),
                                        ("General mode, and the chip gives no answer anymore", "it can't start without the security chip (TPM)")])
def test_no_restart_is_advised_that_comes_back_to_general_mode(cases, case, says):
    """Second review of D-460: the page offered the restart into Protected Gaming Mode, and the PC was back in General mode after it."""
    v = hides_nothing(model(cases[case]))
    said = everything(v)
    assert says in said and v.button == "refresh" and "estart into Protected Gaming Mode" not in said and "Protected Gaming Mode uses the strictest setting." in said
    assert v.title == "This PC is in General mode" and v.text.startswith("It doesn't meet the security requirements: 3 protections are off in this mode")
    old = S.build(model(cases[case], age=20 * 86400))
    assert "didn't record the last start" not in old.text and old.button == "refresh"


def test_general_mode_with_two_things_to_fix_first(cases):
    v = hides_nothing(model(judged(cases["General mode, with an unsigned driver"], {"TPM-1": "warn", "SB-1": "fail"})))
    assert " things need your attention: see below. Fix those, then restart into Protected Gaming Mode" in v.text


def test_changed_settings_are_told_where_to_see_which(cases):
    """What to do depends on whether the player knows the changes (K-14), so this line says where they stand. Other lines leave that to the switch "Advanced"."""
    note, = [n.said for n in S.build(model(changed(cases["met"], "K-14", status="warn"))).notes if n.code == "K-14"]
    assert "The Advanced view's details name the changes. What to do: if you recognize these changes, nothing." in note


def test_general_mode_with_nothing_measured_as_off(cases):
    v = hides_nothing(model(judged(cases["General mode"], {"K-3": "pass", "K-4": "pass", "IO-1": "pass"})))
    assert v.text.startswith("It doesn't meet the security requirements: some protection is off in this mode, ")


def test_a_key_is_named_before_somebody_deletes_one(cases):
    x, = S.build(model(cases["a key was added to Secure Boot"])).attention
    assert x.text == "Its name: CN=My driver key." and "only that one: without the keys of Fedora and Universal Blue, TGOS won't start with Secure Boot on" in x.do and S.GUIDE in x.do
    x, = S.build(model(cases["the added keys cannot be read"])).attention
    assert "mokutil" not in x.do and x.do.endswith("Don't delete a key because of this.") and "couldn't be read" in x.title
    many = changed(cases["met"], "SB-3", status="fail", remediation=C.REMEDIATION["mok"], evidence={"not_well_known": ["A", 7, "B\x1b[31m" + "x" * 300], "not_well_known_count": 3})
    x, = S.build(model(many)).attention
    assert x.text.startswith("Their names: A; B") and x.text.endswith("; and 1 more.") and "\x1b" not in x.text and len(x.text) < 200
    x, = S.build(model(cases["several keys were added to Secure Boot"])).attention
    assert x.title == "Keys were added to Secure Boot that TGOS doesn't know" and x.text == "Their names: CN=My driver key; CN=Another key." and "only those: without the keys of Fedora" in x.do
    assert "only that one" not in x.do and "the right files" in x.do and S.GUIDE in x.do
    x, = S.build(model(cases["more keys were added than TGOS reads"])).attention
    assert x.title == "TGOS couldn't judge the keys that were added to Secure Boot" and "4097 entries" in x.text and "never those of Fedora and Universal Blue" in x.do and "only that one" not in x.do
    for one in S.ONE_KEY:
        assert S.SENTENCES[C.REMEDIATION["mok"]].count(one) == 1, one                                                # what is put in their place finds them


def test_a_record_that_is_not_proven_is_one_finding(cases):
    for name, n in (("the record doesn't match the security chip", 12), ("the record was changed after the start", 11)):
        v = S.build(model(cases[name]))
        assert v.text.startswith("1 thing needs your attention") and v.attention[1].title == f"{n} more checks have no proof yet" and v.parts[-1].text == "TGOS can't tell whether it's on."
    for name in ("the record was changed after the start", "the record was not sealed"):                             # TGOS does not know that a program did it
        x = S.build(model(cases[name])).attention[0]
        assert ("may have changed" in x.do or "can be the reason" in x.do) and "`sudo tgos status --json`" in x.do
    assert S.build(model(cases["General mode, and the record was changed"])).parts[-1].text == "It's off: this is General mode."
    assert "GRUB" not in everything(S.build(model(cases["the record was changed after the start"])))                 # what it says about the boot loader is taken back too, and counted


def test_a_firmware_that_does_not_enforce_secure_boot(cases):
    """Secure Boot reads as on, so "turn it on" would lead nowhere (docs/install-and-recovery.md, section 7)."""
    v = S.build(model(cases["the firmware shows Secure Boot as on and checks nothing"]))
    x, = v.attention
    assert "Image Execution Policy: Deny Execute" in x.do and x.do.startswith(f"What to do: {S.BITLOCKER}") and "On an MSI board, choose" in x.do and "whichever it has" in x.do
    other = changed(cases["the firmware shows Secure Boot as on and checks nothing"], "K-1", evidence={"db_authority_before_shim": True})
    x, = S.build(model(other)).attention                                                                             # another cause: nothing to do in the BIOS settings
    assert x.do == f"What to do: Start TGOS through its own boot menu, with Secure Boot on. {S.ENFORCE}"
    assert (v.parts[0].title, v.parts[0].look, v.parts[0].text) == ("Secure Boot", "pass", "It's on.")              # not "only signed software": that is what K-1 could not find
    assert S.build(model(cases["met"])).parts[0].text == "It's on, and this PC booted using only properly signed software."


def test_the_recovery_key_comes_before_the_step_that_needs_it(cases):
    v = S.build(model(cases["after a reset of the BIOS"]))
    steps = [x.do for x in v.attention if "BIOS settings" in x.do]
    assert len(steps) == 3 and steps[0].startswith(f"What to do: {S.BITLOCKER}") and all(x.startswith(f"What to do: {S.BITLOCKER_AGAIN}") for x in steps[1:])


def test_what_only_tgos_asks_for_is_told(cases):
    v = S.build(model(cases["a start option was added"]))
    assert {x.code for x in v.attention if x.text.startswith("Only TGOS asks for this")} == {"K-6"}


def test_the_page_says_how_to_do_what_it_asks_for(cases):
    assert [h[0] for h in S.build(model(cases["Secure Boot is off"])).help] == ["The commands", "The blue screen", "The BIOS settings"]          # in the order of the steps
    assert [h[0] for h in S.build(model(cases["start options were lost"])).help] == ["The commands"] and not S.build(model(cases["General mode"])).help
    st = changed(cases["met"], "MB-2", status="fail", remediation=measured._R_SHIM_VALIDATION)
    assert S.build(model(st)).help == [S.TERMINAL_HELP, S.BLUE_CHECKS] and "within 10 seconds" in S.BLUE_CHECKS[1] and "a password" in S.BLUE_CHECKS[1] and "press the down arrow once for Yes" in S.BLUE_CHECKS[1]
    assert S.help_for("Restart the PC normally.") == [] and [h[0] for h in S.help_for(f"{S.REPORT} In Terminal, run `x`.")] == ["The commands", "Reporting it"]
    for text in ("Files (Dolphin) and Terminal (Konsole) crashed within seconds of each other.", "The graphics card stopped responding in Terminal Velocity: Boosted Edition."):
        assert S.help_for(text) == [], "a name was taken for a command to type"
    assert S.help_for("To reset Steam, open Terminal and type `ujust x`.") == [S.TERMINAL_HELP]
    for text in (S.REPORT, S.AFTER):                                # wherever a page says that, it says where, too
        assert S.help_for(text)[-1] == S.REPORT_HELP and f"{S.PROJECT}/issues" in S.REPORT_HELP[1]
    assert all("a US keyboard" in h[1] for h in (S.BLUE_HELP, S.BLUE_CHECKS)) and "press Q for the letter a" in S.BLUE_HELP[1] and "usually there already" in S.BLUE_HELP[1]


# --- what to do -------------------------------------------------------------------------------------------------------------------------------

# Advice that stays as the policy engine writes it: a verifier's own (it does not come up on the PC itself), and two for people who know what they did.
KEPT = {"ek_chain", "ek_mismatch", "_R_DBX_MISSING", "_R_MOKPOLICY"}
# What the plain words leave out on purpose: the option of a command where the command itself is there, and the engine's words for how a request comes about and where to look it up.
LEFT_OUT = {"--delete=", "mokutil --import", "mokutil --list-new", "mokutil --list-delete"}
SENTENCES = REPO / "evidence/simple-dashboard/sentences.md"


def fixed_advice() -> dict[str, str]:
    return {**C.REMEDIATION, "BITLOCKER_NOTE": C.BITLOCKER_NOTE, "STATE_NOT_IN_EFFECT": C.STATE_NOT_IN_EFFECT, "tamper, no seal": C.REMEDIATION["tamper"] + C.IMA_NEEDED, **{k: getattr(measured, k) for k in dir(measured) if k.startswith("_R_")}}


def test_every_fixed_advice_has_plain_words():
    for key, text in fixed_advice().items():
        said, all_plain = S.advice(text)
        assert all_plain == (key not in KEPT) and (all_plain or text in said), key
        assert commands(text) - LEFT_OUT <= commands(said), (key, commands(text) - commands(said))
        assert not S.needs_the_key(said) or said.startswith(S.BITLOCKER) and said.count("BitLocker") == 1, key          # before the steps: the page cannot be read in the BIOS


def test_the_sentences_that_are_written_out_here_are_still_the_policy_engines():
    """Most keys of the table are the engine's own constants. The others are copies: after a change there the player would get the technical text, and nobody would notice."""
    source = "\n".join(n.value for f in ("checks", "measured") for n in ast.walk(ast.parse((REPO / f"src/tgos/policy/{f}.py").read_text())) if isinstance(n, ast.Constant) and isinstance(n.value, str))
    joined = {*C.REMEDIATION.values(), measured._R_GRUB_UNLISTED, C.REMEDIATION["tamper"] + C.IMA_NEEDED}                # of two constants, or more
    assert not [s for s in S.SENTENCES if s not in source and s not in joined]


def sentences() -> str:
    """Every text of simple.py's tables beside what it stands for. A change on either side changes this file, so that both have to be read again."""
    out = ["# What the simple view says for every advice and note\n\nThe policy engine's own words, and the plain words that the dashboard's simple view shows for them. `tests/test_dashboard_simple.py` compares "
           "this file with the code. After a change, write it again (the command is in the test's docstring) and read each changed pair: does the plain text still say what to do, in the right order, with "
           "every warning?\n\n## Advice"]
    names = {text: key for key, text in fixed_advice().items()}
    out += [f"**{names.get(text, 'a sentence of one check')}**\n\n- Engine: {text.strip()}\n- Simple: {S.advice(text)[0]}" for text in S.SENTENCES]
    out += [f"**{key}** stays as the engine writes it: {fixed_advice()[key]}" for key in sorted(KEPT)]
    out += ["## Advice with something of this PC in it"] + [f"- Engine (a pattern): `{rx.pattern}`\n- Simple: {to or S.OPTION}" for rx, to in S.PATTERNS]
    out += ["## Checks that do not change the result"] + [f"**{i}, {st}: {t[0]}** {t[1]} {t[2]}".rstrip() for (i, st), t in S.CHECKS.items()]
    out += ["## Warnings about the hardware"] + [f"**{i}: {t[0]}** {t[1]} {t[2]}".rstrip() for i, t in S.NOTES.items()]
    out += ["## Titles, modes and games"] + [f"- {k}: {v}" for table in (S.MODE_NAMES, S.MODE_WORDS, S.MODE_OFF, S.HEADLINES, S.KINDS, S.KIND_LOOK) for k, v in table.items()]
    out += [f"- {t[0]}: {', '.join(t[1])}: {t[2]}" for t in S.PARTS] + [f"- {t}" for t in (*dict.fromkeys(S.BY_ADVICE.values()), S.ABOUT, S.GAMES_INTRO, S.STRICT_IN_GENERAL, S.STRICT_LATER, S.RESTORE_IF, COMES_BACK, NOT_RECORDED, S.STAYS_GENERAL)]
    out += ["## How to do it, and when it did not work"] + [f"- {a}: {b}" for a, b in (S.TERMINAL_HELP, S.BLUE_HELP, S.BLUE_CHECKS, S.BIOS_HELP)]
    out += [f"- {t}" for t in (S.NOT_ENFORCED, S.KEYS[0], S.TOO_MANY_KEYS[0], *S.DID_NOT_WORK.values(), *S.WHY_NOT.values(), S.RESTARTS)]
    return "\n\n".join(out) + "\n"


def test_every_sentence_is_written_down_beside_what_it_stands_for():
    if os.environ.get("TGOS_WRITE_EXAMPLES"):
        SENTENCES.write_text(sentences())
    assert SENTENCES.read_text() == sentences()


def test_the_real_policy_gives_no_advice_without_plain_words(cases):
    """All that the states of a PC above lead to, and the ones that start options bring."""
    more = [line(STOCK_ARGV + PROTECTED + extra) for extra in (["init=/bin/bash"], ["systemd.mask=tgos-protected-hardening.service"], ["ima_hash=sha1"], ["nokaslr"], ["bootconfig"], ["lsm=lockdown"],
                                                              ["lockdown=confidentiality"], ["initcall_blacklist=kexec_core_sysctl_init"], ["x=\"a b\""])]
    seen = 0
    for st in [*(cases[name] for name in CASES), *more]:
        for r in st["checks"]:
            if r["id"] in W.PLAIN and r["status"] not in ("pass", "n/a") and r["remediation"] and not r["remediation"].startswith("Virtual TPM"):
                said, all_plain = S.advice(r["remediation"])
                assert all_plain, (r["id"], r["remediation"], said)
                assert commands(r["remediation"]) - LEFT_OUT <= commands(said), (r["remediation"], said)
                seen += 1
    assert seen > 40


def test_an_advice_is_never_cut():
    odd = "Do the new thing with the flux capacitor."
    assert S.advice(odd) == (odd, False) and S.advice("") == ("", True) and S.todo("") == "" and S.todo(odd) == f"What to do, in technical words: {odd}"
    for text, whole in ((f"{odd} {C.REMEDIATION['tpm']} {C.BITLOCKER_NOTE}", False), (f"{C.REMEDIATION['iommu_fw']} {C.BITLOCKER_NOTE} {C.REMEDIATION['no_cmdline']}", True)):
        said, all_plain = S.advice(text)
        assert all_plain == whole and (whole or odd in said) and ("Turn on the TPM 2.0" in said) != whole and ("TGOS can only check this once" in said) == whole
        assert said.startswith(S.BITLOCKER) and said.count("BitLocker") == 1                                         # before the steps: nobody can read this page in the BIOS settings
    two = C._kargs_delete(["a=1", "b=2"])
    assert all(c in S.advice(two)[0] for c in two.split(": ", 1)[1].removesuffix(", then reboot.").split("; "))
    assert S.advice("Remove a, b from the default boot entry: do something else, then reboot.")[1] is False


# --- what is good to know ---------------------------------------------------------------------------------------------------------------------

def test_every_warning_about_the_hardware_has_plain_words():
    names = ("tpminfo", "tpmrefcode", "boardinfo", "sbcerts", "ekroca")
    source = "\n".join((REPO / f"src/tgos/status/{n}.py").read_text() for n in names)
    warned = set(re.findall(r"(?:Note|return )\(\s*\"([A-Z0-9-]+)\",\s*\"warn\"", source))
    warned |= {i + masked for i, *_ in guards.GUARDS.values() for masked in ("", "-MASKED", "-MASKED-AT-START")}
    assert warned == set(S.NOTES) and {"TPM-REF-CODE", "TPM-REF-CODE-ME", "TPM-REF-CODE-CHIP"} < warned and len(warned) > 12
    for i, (title, text, do) in S.NOTES.items():
        x = S._known((title, text, do), "warn")
        assert not re.search("BIOS|fwupdmgr|firmware from", x.do) or x.do.startswith(f"What to do: {S.BITLOCKER}"), i
    assert "many PCs" in S.NOTES["KEK-2023"][2] and "most PCs" in S.NOTES["UEFI-CA-2023"][2] and all("finds nothing" in S.NOTES[i][2] for i in ("KEK-2023", "UEFI-CA-2023", "DBX-OLD"))


def test_the_warning_about_the_recovery_key_is_kept_where_only_the_engine_has_it(cases):
    """DBX-UEFI-CA: the steps stand in the Advanced view, and some of them are in the BIOS settings."""
    for text, there in ((f"technical. {C.BITLOCKER_NOTE}", True), ("technical.", False)):
        st = pc() | {"secure_boot_certs": {"read": True, "text": "x", "kek": [], "db": [], "notes": [{"id": "DBX-UEFI-CA", "level": "warn", "text": text, "sources": []}]}}
        x = next(x for x in S.build(model(st)).notes if x.title == S.NOTES["DBX-UEFI-CA"][0])
        assert x.do.startswith(f"What to do: {S.BITLOCKER} The Advanced view") == there


def test_a_board_whose_maker_had_no_update_yet():
    from tgos.status import boardinfo
    advisory = next(a for a in boardinfo.ADVISORIES.values() if a.pending)
    note = boardinfo.flaw_note(advisory, sorted(advisory.pending)[0], None)
    said = {}
    for text in (note.text, note.text.replace(S.NOT_OUT_YET, "")):
        st = pc() | {"board": {"read": True, "text": "x", "notes": [{"id": note.id, "level": "warn", "text": text, "sources": []}]}}
        said[S.NOT_OUT_YET in text] = next(x for x in S.build(model(st)).notes if x.title == S.NOTES["PREBOOT-DMA"][0]).do
    assert said[True] == f"{said[False]} In December 2025 the maker said the update for this board wasn't out yet: check whether it's out now."


def test_every_warning_about_the_hardware_is_on_the_page(cases):
    v = S.build(model(cases["warnings about the hardware"]))
    titles = [x.title for x in v.notes if x.look == "warn"]
    assert {S.NOTES[i][0] for i in ("ROCA", "ST-TPM-FAIL", "PREBOOT-DMA", "DBX-OLD", "KEK-2023")} <= set(titles)


def test_the_notes_about_the_hardware_and_about_checks_that_do_not_count(cases):
    st = copy.deepcopy(cases["met"])
    st["secure_boot_certs"] = {"read": True, "text": "x", "kek": [], "db": [], "notes": [
        {"id": "DBX-OLD", "level": "warn", "text": "technical", "sources": []}, {"id": "NEW-ONE", "level": "warn", "text": "A new warning.", "sources": []},
        {"id": "WINDOWS-CA-2023", "level": "info", "text": "only information", "sources": []}]}
    st["checks"] = [r for r in st["checks"] if r["id"] not in ("K-7", "K-9", "K-11")] + [check("K-7", "fail"), check("K-9", "unknown"), check("K-11", "fail", {"only_unproven": True})]
    v = hides_nothing(model(st))
    text = everything(v)
    assert S.NOTES["DBX-OLD"][0] in text and "A new warning." in text and "only information" not in text
    assert v.notes[0].title == S.CHECKS["K-7", "fail"][0] and "technical text of K-9" in text                        # failures first; what has no plain words stands in its own
    assert plain.TITLES["K-11"] not in text                                                                        # nothing about this PC (gray in the other view)
    assert v.look == "pass"                                                                                        # none of this changes the result


def test_a_test_key_of_the_firmware_needs_attention_although_the_pc_meets_the_requirements(cases):
    st = judged(cases["met"], {"SB-1": "warn"})
    next(r for r in st["checks"] if r["id"] == "SB-1")["remediation"] = f"{C.REMEDIATION['pk_test_key']} {C.BITLOCKER_NOTE}"
    v = hides_nothing(model(st))
    assert v.look == "pass" and v.text.endswith("1 thing needs your attention: see below.") and v.attention[0].title == W.WARNED["SB-1"] and "BitLocker" in v.attention[0].do


def test_a_remote_check_is_named_only_when_one_is_set_up(cases):
    assert "remote check" not in everything(S.build(model(cases["met"])))
    v = S.build(model(cases["met"], config=AttestationConfig(present=True, verifier_url="https://v.example", verifier_public_key="A" * 43 + "="), attest_run={"ok": False, "error": "no route"}))
    said, = [x for x in v.notes if x.title == "The remote check of this PC"]
    assert "no route" in said.text and "Attestation page" in said.text and v.look == "pass"
    m = model(cases["met"], config=AttestationConfig(present=True, verifier_url="https://v.example", verifier_public_key="A" * 43 + "="), attest_run={"ok": False, "error": "no route"})
    for m.attestation.status, m.attestation.headline in (("fail", "REFUSED"), ("pass", "MET"), ("warn", "OLD")):      # its own sign and words, whatever they are
        said, = [x for x in S.build(m).notes if x.title == "The remote check of this PC"]
        assert said.look == m.attestation.status and said.text.startswith(m.attestation.headline)


def test_a_part_that_this_pc_does_not_need_is_not_green(cases):
    v = S.build(model(judged(cases["met"], {"IO-1": "n/a"})))
    part = next(x for x in v.parts if x.title == "Memory protection")
    assert (part.look, part.text) == ("n/a", "This kind of PC doesn't need it.")


def test_a_file_offers_nothing_that_only_this_pc_can_do():
    for bad in ({"status_error": "not a JSON file"}, {}):
        for source in ("file", "testing"):
            v = S.build(model(None if bad else {"checks": [], "verdict": {}}, source, **bad))
            assert v.button == "" and "Press" not in v.text and "Press" not in "".join(x.do for x in v.attention if "no result" not in x.title), v
    v = S.build(model(None, "none", status_error="not a JSON file"))
    assert "not a JSON file" in everything(v)
    v = S.build(model({"checks": [], "verdict": {"state": "met", "failing": "SB-1"}}))
    assert "In technical words: " in v.text                                                                          # why it cannot be used


# --- when a button did not work ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("what", ["check", "protected", "general"])
def test_what_did_not_work_is_told_in_plain_words_first(what):
    said = S.did_not_work(what, 1, "tgos-status.service failed (exit 1).")
    first, _, rest = said.partition("\n\n")
    assert first == S.DID_NOT_WORK[what] and "estart the PC" in first and rest == "In technical words: tgos-status.service failed (exit 1)." and not [w for w in JARGON if w in first]
    assert S.did_not_work(what, "cancelled", "Authorization was canceled.") == S.WHY_NOT["cancelled"]
    for why in ("not here", "password", "blocked", "armed"):
        assert S.did_not_work(what, why, "polkit") == f"{S.WHY_NOT[why]}\n\nIn technical words: polkit" and not [w for w in JARGON if w in S.WHY_NOT[why]]
    for why in ("blocked", "armed"):                                # it may be writing firmware
        assert "estart the PC" not in S.WHY_NOT[why] and "Don't switch the PC off" in S.WHY_NOT[why]
    assert "Nothing was changed" not in S.WHY_NOT["armed"]


def test_the_reason_comes_from_how_the_command_ended():
    """pkexec: 126 is a question that was closed, 127 everything else, also a wrong password. Only the check is for the person at this PC alone; the mode asks for an administrator's password."""
    from tgos.dashboard import actions as act
    mode, trigger = act.mode_command("/usr/bin/tgos", "general", "/usr/libexec/tgos/tgos-mode"), [act.PKEXEC, act.TRIGGER, "status"]
    wrong = "Error executing command as another user: Not authorized\n\nThis incident has been reported."
    from tgos.mode import LOST, REFUSED
    blocked, lost = f"{REFUSED}, probably because another program is in the middle of something. Nothing was changed.", f"{LOST}, so a restart wouldn't turn on Protected Gaming Mode."
    for argv, code, err, why in ((mode, 126, "", "cancelled"), (trigger, 126, "", "cancelled"), (mode, 127, wrong, "password"), (trigger, 127, wrong, "not here"), (mode, 1, blocked, "blocked"), (mode, 1, lost, "lost"), (mode, 1, "x", ""),
                                 (mode, 127, "Error executing /usr/bin/tgos: No such file or directory", ""), (mode, 127, "No authentication agent found.", ""), (trigger, 1, "x", "")):
        out = act.interpret_refresh(act.CommandResult(argv, code, "", err)) if argv is trigger else act.interpret_mode("general", act.CommandResult(argv, code, "", err))
        assert (out.ok, out.why) == (False, why), (argv, code, err)


# --- how it is said ---------------------------------------------------------------------------------------------------------------------------

STIFF = re.compile(r"\b(?:is|are|was|were|does|do|did|has|have|had|could|would|should|will) not\b|\bcannot\b|\b(?:it|that|there|what|here|who) is\b(?![,;.:?!)]|$)|\b(?:you|they|we) are\b(?![,;.:?!)]|$)", re.I)
# What stays: the words of the policy engine and of other programs, which are looked for or quoted as they are, and an "is" that nobody would shorten.
WORDS_OF_OTHERS = {*S.SENTENCES, *(rx.pattern for rx, _to in S.PATTERNS), S.NOT_OUT_YET, "Wine, Proton, and Steam Deck are not supported by this application!"}
NOT_SHORTENED = re.compile(r"\b(?:because|cause|nothing|version) of it is\b|\bWhat caused it is\b|, and there is \\?\x22|\bwhether this PC meets it is\b")
# None: the whole module. Of app.py only what draws the simple view and asks the questions of both views. The page Updates also draws the words of tgos-failed-updates: tests/test_failed_updates.py.
ROOTS = "../../image/files/usr/libexec/tgos/"
SAID_BY = {"dashboard/simple.py": None, "dashboard/plain.py": None, "dashboard/updates.py": None, "dashboard/notice.py": None, "whygame.py": None, "graphics.py": None, "games.py": None, "problems.py": None,
           "dashboard/app.py": ("build_simple_overview", "build_simple_games", "build_updates", "build_problems", "report_body", "on_copy", "did_not_open", "render_page", "on_game_notices", "on_back", "on_restart", "_restart", "on_view", "read_updates", "on_refresh", "_run_mode"),
           "dashboard/sources.py": ("read_library_in_time",), "dashboard/actions.py": ("_spawn_failed", "_pkexec_denied"),
           ROOTS + "tgos-crash-report": ("REASONS", "OFF", "TITLES", "BITLOCKER", "OVERCLOCK", "SOFTWARE_HELP", "HELP", "THREE_KEYS", "AROUND_IT", "FREEZE_HELP", "DRIVER", "lasted", "noted", "seen", "help_for", "crash_report", "another_systems", "unclean_end"), ROOTS + "tgos-disk-health": ("judge", "messages"),
           ROOTS + "tgos-failed-updates": ("back_now", "now_starts", "MEANWHILE")}


def said_in(path: Path, only) -> list[tuple[int, str]]:
    """The texts of a module, without its notes for programmers. Neighboring literals are one text, so that "it " "is" is seen too."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    parts = [tree] if only is None else [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in only or isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) in only]
    assert only is None or len(parts) == len(only), path
    notes = {id(n.body[0].value) for p in parts for n in ast.walk(p) if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and isinstance(n.body[0], ast.Expr)}
    unseen = {id(a) for p in parts for n in ast.walk(p) if isinstance(n, ast.Raise) or isinstance(n, ast.Call) and (ast.unparse(n.func).startswith("re.") or "sys.stderr" in ast.unparse(n))
              for a in ast.walk(n)}                # errors that the program catches itself, search patterns, and lines for the journal
    out = []
    for p in parts:
        inner = {id(v) for n in ast.walk(p) if isinstance(n, ast.JoinedStr) for v in n.values}
        for n in ast.walk(p):
            if id(n) in notes | unseen | inner:
                continue
            if isinstance(n, ast.JoinedStr):
                out.append((n.lineno, "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)))
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                out.append((n.lineno, n.value))
    return out


@pytest.mark.parametrize("name", SAID_BY)
def test_a_player_is_talked_to_in_everyday_language(name):
    """"It's on", not "It is on" (decided on 2026-12-23): what a player reads uses the short forms that people use when they talk."""
    stiff = []
    for number, text in said_in(REPO / "src/tgos" / name, SAID_BY[name]):
        for theirs in WORDS_OF_OTHERS:
            text = text.replace(theirs, "")
        stiff += [f"{name}:{number}: {m[0]!r} in {text[max(0, m.start() - 40):m.end() + 40]!r}" for m in STIFF.finditer(NOT_SHORTENED.sub("", text))]
    assert not stiff, "say it's, isn't, can't, ... (a phrase that nobody shortens goes into NOT_SHORTENED):\n" + "\n".join(stiff)


@pytest.mark.parametrize("name", ["tgos-twin-disk", "tgos-keyboard-notice", "tgos-waydroid"])
def test_the_messages_of_the_shell_scripts_are_in_everyday_language(name):
    """Which other programs show a message of their own is what the image's files say: a new one has to be named here."""
    folder = REPO / "image/files/usr/libexec/tgos"
    assert {p.name for p in folder.iterdir() if p.is_file() and re.search("notify-send|tgos-show-notice|kdialog", p.read_text("utf-8", "replace"))} == {
        "tgos-twin-disk", "tgos-keyboard-notice", "tgos-waydroid", "tgos-disk-health", "tgos-show-notice"}                # the last one shows the words of the others
    said = NOT_SHORTENED.sub("", "\n".join(x for x in (folder / name).read_text(encoding="utf-8").splitlines() if not x.lstrip().startswith("#")))
    assert not STIFF.search(said), STIFF.search(said)


@pytest.mark.parametrize("name", CASES)
def test_the_top_of_the_page_is_short(cases, name):
    """The top says how it stands and what it means for games, in a few short sentences. Which checks count, and whose they are, is told by the Advanced view and "About"."""
    for age in (4000, 20):
        v = S.build(model(cases[name], age=age))
        assert 1 <= len(re.findall(r"[.?!](?= |$)", v.text)) <= 4 and len(v.text) <= 260, v.text
        assert not re.search("Epic|Easy Anti-Cheat|Advanced|page|TGOS(?! sees signs)", v.text), v.text
    if v.look == "pass":
        assert v.text.startswith(f"It passed all 15 security checks that count. {S.MEANS}") and S.MEANS.count(".") == 1, v.text


def test_the_gap_of_the_boot_loader_is_told_without_ceremony(cases):
    """What it is, who could use it, what to do, and what to do when that did not help (KI-260)."""
    note, = [n.said for n in S.build(model(cases["met"])).notes if n.code == "SB-5"]
    assert ". Someone who already controls this PC" in note and "real gap" not in note, note
    assert note.endswith("As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. "
                         "If this note is still here after that, the Advanced view's details say what to check next."), note


@pytest.mark.real_firmware_signs
def test_once_the_old_boot_loader_is_refused_it_is_told_at_the_top_and_not_as_a_note(monkeypatch):
    """D-332. "None of this changes the result above" must not stand above the very thing that changed it."""
    from tgos.policy import refusal
    monkeypatch.setattr(refusal, "utc_today", lambda: datetime.date(2027, 1, 22))
    for name in ("met", "General mode"):
        v = S.build(model(CASES[name]()))
        assert [(x.code, x.title, x.text) for x in v.attention] == [("K-1", W.OLD_LOADER, "Only TGOS asks for this.")] and "SB-5" not in [x.code for x in v.notes], name
    v = S.build(model(CASES["met"]()))
    assert v.text == "1 thing needs your attention: see below. Only TGOS asks for this, so it may not matter to your games."          # Epic asks for a signed kernel, not for a version of GRUB
    for name in ("Secure Boot is off", "the firmware shows Secure Boot as on and checks nothing"):                                      # there the top says something else, and the old boot loader is not named in it
        v = S.build(model(CASES[name]()))
        assert W.OLD_LOADER not in [x.title for x in v.attention], name
        assert "Since January 22, 2027, a PC that starts with it doesn't meet the security requirements. What" in next(x.said for x in v.notes if x.code == "SB-5"), name
        assert S.about_notes(v.notes).startswith("None of this changes the result above, except the old boot loader and the signs of a virtual machine. "), name
        assert "Until that's fixed, games that check this may refuse to start." in v.text, name


def test_checks_that_gave_no_answer_are_one_line(cases):
    """Under a green result three lines in a row said that TGOS could not read something that does not count, and there is nothing to do about it. One alone keeps its words."""
    m = model(cases["met"])
    unread = [r.id for r in S.rows_of(m).values() if r.shown == "unknown"]
    last = next(x for x in S.build(m).notes if x.look == "unknown")
    assert unread == ["K-12", "K-13", "K-14"] and (last.look, last.title, last.code) == ("unknown", "3 more checks gave no answer", "") and last.said == "There's nothing for you to do. The Advanced view names them."
    v = S.build(model(judged(cases["met"], {"K-12": "pass", "K-13": "pass"})))
    assert [n.title for n in v.notes if n.look == "unknown"] == ["Changes to the system's own settings"] and "gave no answer" not in everything(v)


def test_only_tgos_asks_for_it(cases):
    """When all that fails is a demand of TGOS's own, no game is said to refuse for it."""
    own = S.build(model(changed(cases["met"], "K-6", status="fail"))).text
    assert own == "1 thing needs your attention: see below. Only TGOS asks for this, so it may not matter to your games."
    for more in ({"K-6": "fail", "SB-1": "fail"}, {"K-6": "fail", "K-5": "unknown"}):
        assert "games that check this may refuse to start" in S.build(model(judged(cases["met"], more))).text


def test_an_old_result_in_general_mode_says_how_it_was(cases):
    """The restart since then normally brought Protected Gaming Mode back: what the PC lacks now is not known."""
    v = hides_nothing(model(cases["General mode"], age=4000))
    assert v.old and v.button == "refresh" and v.text.endswith("It didn't meet the security requirements: 3 protections were off in that mode. Check now to see where it stands."), v.text
    for name in ("General mode", "met"):
        file = S.build(model(cases[name], "file", age=4000))
        assert not file.old and "Check now" not in file.text and not file.button, file.text                            # there is no button for another PC


@pytest.mark.real_firmware_signs
def test_the_line_above_the_notes_leaves_out_the_one_that_changes_the_result():
    note = lambda counts: S.Item("warn", "x", "x", "", "SB-5", counts)
    assert S.about_notes([note("")]).startswith("None of this changes the result above. ")
    assert S.about_notes([note(""), note("the signs of a virtual machine")]).startswith("None of this changes the result above, except the signs of a virtual machine. ")
    for name, there in (("met", True), ("a virtual machine", False)):                       # a virtual machine that says so is told at the top
        v = S.build(model(CASES[name]()))
        assert ("except the signs of a virtual machine." in S.about_notes(v.notes)) is there is ("VIRT-1" in [x.code for x in v.notes]), name


# --- the games --------------------------------------------------------------------------------------------------------------------------------

GAMES = REPO / "data/games/games.yaml"


@pytest.mark.parametrize("name, age, sentence", [
    ("met", 20, ""), ("General mode", 20, "Right now this PC doesn't meet what its anti-cheat asks for: see the Overview page."),
    ("Secure Boot is off", 4000, "At the last check, this PC didn't meet what its anti-cheat asks for: see the Overview page."),
    ("no marker of TGOS", 20, "This PC isn't in Protected Gaming Mode"),
    ("the record doesn't match the security chip", 20, "Right now this PC doesn't meet what its anti-cheat asks for"),
    ("one check gave no answer", 20, "Whether this PC meets what its anti-cheat asks for isn't known right now: see the Overview page."),
    ("a virtual machine", 20, "This is a virtual machine, which its anti-cheat may refuse.")])
def test_the_page_games(cases, name, age, sentence):
    m = model(cases[name], age=age, games=load_games(str(GAMES))[0], games_path="games.yaml")
    v = S.build(m)
    found = S.all_games(m.games.items, v)
    drawn = {x.title: x for _h, those in found for x in those}
    assert len(drawn) == len(m.games.items) > 100                                                                    # every game once, under its kind
    asks = 0
    for gm in m.games.items:
        head = next(h for h, those in found if any(x.title in (gm.title, f"{gm.title}: {gm.advice_headline}") for x in those))
        x = drawn.get(gm.title) or drawn[f"{gm.title}: {gm.advice_headline}"]
        group = G.group_of(gm.advice_kind, gm.advice_headline)
        assert head.title.startswith(S.HEADLINES[group]) and head.look == {"verified": "pass", "open": "unknown", "offline": "unknown", "pending": "fail", "windows": "fail", "unknown": "unknown"}[group] == S.game_look(gm)
        needs = gm.advice_kind in ("verified", "open") and bool(gm.platform.required)
        asks += needs
        assert not sentence or (sentence in x.text) == needs, (gm.title, x.text)
        assert x.text.startswith(gm.advice.split(";")[0].split("opened")[0]), x.text                                 # the same words as in the other view
        assert (x.title == f"{gm.title}: {G.STEAMOS_ONLY}") == (gm.advice_headline == G.STEAMOS_ONLY), x.title
        assert S.game_headline(gm) == (G.STEAMOS_ONLY if gm.advice_headline == G.STEAMOS_ONLY else S.HEADLINES[group])
        assert not re.search("ujust|`|tgos status|page Games|platform check", x.text), x.text
        assert name != "met" or "n't meet" not in x.text
    assert asks                                                                                                      # Fortnite, at the least
    assert any(gm.advice_headline == G.STEAMOS_ONLY for gm in m.games.items) and "or only for Valve's SteamOS" in S.KINDS["pending"]
    assert ("This PC isn't in Protected Gaming Mode" in everything_of(found)) == (name == "no marker of TGOS")
    assert ("At the last check, " in everything_of(found)) == bool(v.old) and ("the button is on the Overview page" in everything_of(found)) == (v.button == "protected")


def everything_of(found) -> str:
    return "\n".join(f"{h.title}\n{h.text}\n" + "\n".join(f"{x.title}\n{x.text}" for x in those) for h, those in found)


def test_the_commands_in_an_advice_about_a_game_are_the_ones_that_are_replaced():
    e = {"id": "x", "title": "X", "status": "fully_verified", "profile": "eac-linux-v2", "anti_cheat": ["easy-anti-cheat"]}
    for status in ("fully_verified", "platform_requirements_satisfied"):
        for mode in ("general", "unmarked", "protected"):
            text = G.advice({**e, "status": status}, mode).text
            for button in ("protected", "refresh", ""):
                said = S.game_advice(text, button)
                assert "ujust" in text and "ujust" not in said and "the Overview page" in said
                # a restart is promised only where the Overview page offers it
                assert ("restart into Protected Gaming Mode" in said) == (button == "protected" and mode != "protected")


def test_a_saved_report_is_read_in_plain_words(cases):
    """The page Problems of this view (tgos.problems): the policy engine's advice in it, and nothing else is touched."""
    for name in CASES:
        for r in cases[name]["checks"]:
            if r["remediation"] and r["id"] in W.PLAIN and not r["remediation"].startswith("Virtual TPM"):
                said = S.report_line(f"    What to do: {r['remediation']}")
                assert said == ("    What to do: ", S.advice(r["remediation"])[0]), said
    assert S.report_line(f"  - {W.PLAIN['K-5'][1]}") == (f"  - {S._bare(W.PLAIN['K-5'][1])}", "") and "(" not in S.report_line(W.PLAIN["K-5"][1])[0]
    for odd in ("", "    12:00:01 kernel: something (else) happened", "What to do: Do the new thing."):
        assert S.report_line(odd) == (odd, "")


def test_a_report_does_not_send_its_reader_to_the_window_that_is_open():
    """The same report is read in a terminal, where the name of the program is what somebody needs."""
    for before, after in (("Open TGOS Security, or run: ujust tgos-status. It says what to do about this: Secure Boot is off.", "The Overview page says what to do about this: Secure Boot is off."),
                          ("Open TGOS Security: it says what to do about each failed check.", "The Overview page says what to do about each failed check."),
                          ("If it began with an update of TGOS, the Updates page of TGOS Security says whether this PC can go back.",
                           "If it began with an update of TGOS, the Updates page says whether this PC can go back."),
                          ("TGOS Security says what to do. To see it, open TGOS Security.", "The Overview page says what to do. To see it, open the Overview page."),
                          ("The Updates page of the TGOS Security Dashboard says it. Open the TGOS Security Dashboard: it says more. The TGOS Security Dashboard says it.",      # a report of version 0.1.10
                           "The Updates page says it. The Overview page says more. The Overview page says it.")):
        assert S.report_line(before) == (after, "")
    theirs = [t for name in ("whygame.py", "graphics.py") for _n, t in said_in(REPO / "src/tgos" / name, None) if "TGOS Security" in t]
    assert theirs and not [t for t in theirs if re.search("TGOS Security|ujust tgos-status", S.report_line(t)[0])]
    for crashed in ("TGOS Security crashed", "Files (Dolphin) and TGOS Security crashed within seconds of each other, at 05:46.", "TGOS Security and Files (Dolphin) went with it.",
                    "05:46:01: the system recorded the crash of TGOS Security (signal 11: it used memory that isn't its own)."):
        assert S.report_line(crashed) == (crashed, ""), "the page says that a page crashed"


def test_an_advice_that_a_report_cut_into_two_lines_is_read_as_one(cases):
    """A line of a report has at most 600 characters (whygame.in_lines), and the advice about the start files is longer."""
    long = [x for x in S.SENTENCES if len(x) > 500]
    assert any("An initramfs built on this PC" in x for x in long)                                                    # the one of K-10 itself
    for fix in long:
        whole = W.checks_section(W.read_checks(changed(cases["start options were lost"], "K-10", status="fail", remediation=fix)), "The end.").lines
        cut = [part for x in whole for part in W.in_lines(x)]
        said = S.report_lines(cut)
        assert len(cut) > len(whole) == len(said) and said == S.report_lines(whole) and said[-1] == ("The end.", "")
        (at, advice), = [x for x in said if "(K-10). " in x[0]]
        assert at.endswith("(K-10). What to do: ") and advice == S.advice(fix)[0] and "technical words" not in advice
    for name in CASES:                                              # and nothing else is put together
        whole = W.checks_section(W.read_checks(cases[name]), "The end.").lines
        assert S.report_lines(whole) == [S.report_line(x) for x in whole], name
    assert S.report_lines([]) == [] and S.report_lines(["a", "b"]) == [("a", ""), ("b", "")]


# --- the choice of the view -------------------------------------------------------------------------------------------------------------------

def test_the_choice_is_kept_in_a_file_of_the_person(tmp_path):
    home, env = tmp_path / "h", {}
    assert S.advanced_on(home, env) is False
    S.set_advanced(home, True, env)
    mark = home / ".config/tgos/dashboard-advanced"
    assert S.advanced_on(home, env) and stat.S_IMODE(mark.stat().st_mode) == 0o600 and stat.S_IMODE(mark.parent.stat().st_mode) == 0o700 and mark.read_bytes() == b""
    S.set_advanced(home, True, env)
    S.set_advanced(home, False, env)
    S.set_advanced(home, False, env)
    assert not S.advanced_on(home, env)
    elsewhere = {"XDG_CONFIG_HOME": str(tmp_path / "x")}
    S.set_advanced(home, True, elsewhere)
    assert S.advanced_on(home, elsewhere) and not S.advanced_on(home, env)


def test_a_pc_with_the_newest_tgos_shows_no_warning(cases):
    """A start with nothing wrong shows nothing that looks wrong (D-380, D-381): green, and at most the calm line about a repair of the kernel that is still on its way."""
    v = S.build(model(cases["met, with the newest TGOS"]))
    assert v.look == "pass" and not v.attention and not v.old and {x.look for x in v.parts} == {"pass"}
    line, = v.notes
    assert (line.code, line.look, line.do) == ("K-15", "n/a", "") and "came out on December 19, 2026" in line.text and "What to do" not in line.text
    late, = S.build(model(cases["met, and no newer TGOS came for a month"])).notes
    assert (late.code, late.look) == ("K-15", "warn") and "that matters" in late.text
    first = S.build(model(cases["met, on the first start after an installation"])).notes
    assert {(x.code, x.look, x.do) for x in first} == {("K-11", "n/a", ""), ("K-15", "n/a", "")}
    stuck = S.build(model(cases["met, and the files are not sealed after days"])).notes
    assert (stuck[0].code, stuck[0].look) == ("K-11", "warn") and "journalctl -b -u tgos-pin-config -u tgos-verity-migrate" in stuck[0].text


@pytest.mark.parametrize("cid, status, look", [("K-11", "fail", "fail"), ("K-11", "unknown", "unknown"), ("K-14", "warn", "warn"), ("K-14", "unknown", "unknown"), ("K-13", "fail", "fail"), ("K-15", "unknown", "unknown")])
def test_a_real_reason_is_shown_beside_the_grey_ones(cases, cid, status, look):
    """Only the engine's own mark moves a row out of the simple view. Without it, or with it set to False, the page names the check."""
    for evidence in ({}, {"only_unproven": False, "only_unlisted": False, "overdue": None}, {"only_unproven": "true", "only_unlisted": 1, "overdue": 0}):
        st = copy.deepcopy(cases["met, with the newest TGOS"])
        next(r for r in st["checks"] if r["id"] == cid).update(status=status, evidence=evidence)
        assert [x.look for x in S.build(model(st)).notes if x.code == cid] == [look], (cid, evidence)


def test_a_record_that_proves_nothing_is_not_a_calm_line():
    """The engine takes K-15's answer back when the record of the start does not match the security chip, and the word that the repairs are not late with it."""
    for context in ({"log_bound": False}, {"boot_seal": "mismatch"}):
        st = pc(context=context)
        c = next(r for r in st["checks"] if r["id"] == "K-15")
        m = model(st)
        assert c["status"] == "unknown" and c["evidence"]["fix_count"] and "overdue" not in c["evidence"] and next(r for g in m.groups for r in g.rows if r.id == "K-15").shown == "unknown"
        assert "K-15" not in [x.code for x in S.build(m).notes if x.look == "n/a"]


# --- what a person reads, in full (evidence/simple-dashboard/examples.md) ----------------------------------------------------------------------

ICON = {"pass": "✔", "fail": "✘", "warn": "!", "unknown": "?", "n/a": "-"}


def example(name: str, m) -> str:
    v = S.build(m)
    out = [f"{ICON[v.look]} {v.title}", v.text] + ([f"[{S.TO_PROTECTED if v.button == 'protected' else S.AGAIN}]"] if v.button else []) + [S.checked_text(m.source, NOW)]
    out = [f"({x})" for x in (v.virtual,) if x] + out
    for head, items in (("What needs your attention", v.attention), ("What was checked", v.parts), ("Good to know", v.notes)):
        if items:
            out += ["", head] + [f"  {ICON[x.look]} {x.title}{f' ({x.code})' if x.code else ''}" + "".join(f"\n      {t}" for t in x.said.splitlines()) for x in items]
        if head == "What needs your attention" and v.help:
            out += ["", "How to do it"] + [f"  {a}: {b}" for a, b in v.help]
    return f"## {name[0].upper()}{name[1:]}\n\nThe Advanced view says: {m.verdict.label}.\n\n```\n" + "\n".join(x for x in out if x is not None).strip() + "\n```\n"


def examples() -> str:
    states = {name: model(MADE[name]) for name in CASES} | {"an old result": model(pc(), age=4000), "not checked yet": model(None, "none")}
    notes = pc() | {"secure_boot_certs": {"read": True, "notes": [{"id": i, "level": "warn", "text": "x"} for i in ("DBX-OLD", "KEK-2023")]}}
    states["the lists of Secure Boot are old"] = model(notes)
    states["an administrator's account has no password"] = model(pc(), without_password="admin")
    states["the account root has no password"] = model(pc(), without_password="root")
    return "\n".join(["# What the simple view says: examples\n\nMade by TGOS's real policy from states that were set up for the tests, not seen on a PC (UNIT). `tests/test_dashboard_simple.py` compares this "
                      "file with what the code writes, and says how to write it again.\n"] + [example({"met": "met, with the record of an old TGOS (0.1.8)"}.get(name, name), m) for name, m in states.items()])


def test_the_examples_are_what_the_code_writes():
    if os.environ.get("TGOS_WRITE_EXAMPLES"):
        EXAMPLES.write_text(examples())
    assert EXAMPLES.read_text() == examples()
