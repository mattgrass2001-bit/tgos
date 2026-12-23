"""D-219 (E-476): the security state that TGOS's initrd measured into PCR 11 decides the checks that ask for it.

Until then a remote verifier saw what the measured command line asked for (K-2 to K-5, IO-1) and the attester's report of
what came of it, and a report can only add a failure (D-023): a PC whose IOMMU is off in the firmware, and whose root says
that it is on, passed IO-1 (KI-30). The published initrd reads the state before anything of the PC's own runs and measures
it (K-13, D-180). Where K-13 reads a word of version 2, a state that contradicts one of these checks fails it, and a state
that meets it takes the attester's report out of the pass."""
from __future__ import annotations

import json

import pytest
import test_deployment_pin as T
from pm2_support import enforcement_ok
from test_pin_initrd_scripts import HEALTHY_POSTURE, HEALTHY_POSTURE_V1, HEALTHY_POSTURE_V2
from test_posture import APU_74, apu

from tgos.policy import baseline
from tgos.policy import posture as ps
from tgos.policy.checks import FAIL, NA, NOT_PROVEN, PASS, REMEDIATION, UNKNOWN, VERDICT_CHECKS, WARN

STATES = ps.STATE_CHECKS


def boot(word: str | None = HEALTHY_POSTURE, pin: str = T.PIN) -> list[str]:
    return ["enter-initrd", *([word] if word else []), pin, "leave-initrd", "sysinit", "ready"]


def on_the_report(**kw) -> tuple[dict, dict]:
    """The same start with the initrd of an older release, which records nothing: the PC's own report still counts there, until a day
    (D-331, tests/test_own_report.py), and the texts are without the sentence that names the day."""
    c, v = T.appraise(words=boot(None), pins=False, **kw)
    for name in ("K-5", "IO-1"):
        c[name].detail = c[name].detail.split(" From 2999-01-01 on")[0]
    return c, v


def changed(**fields) -> str:
    """The healthy word with other values in some of its fields."""
    parts = HEALTHY_POSTURE.split(";")
    for name, value in fields.items():
        at = [i for i, p in enumerate(parts) if p.startswith(name + "=")]
        assert len(at) == 1, name
        parts[at[0]] = f"{name}={value}"
    word = ";".join(parts)
    assert ps.parse(word) is not None and word != HEALTHY_POSTURE, word
    return word



CONTRADICTED = [
    ("K-3", {"lockdown": "none", "sig_enforce": "Y"}, "not locked down"),
    ("K-4", {"kexec_load_disabled": "0"}, "kexec was not disabled"),
    ("K-5", {"lsm": "lockdown,capability,yama,selinux"}, "the BPF LSM was not among"),
    ("IO-1", {"iommus": "0", "groups": "none"}, "no IOMMU was running"),
    ("IO-1", {"groups": "none"}, "the IOMMUs had no group"),
    ("IO-1", {"groups": "DMA:5,identity:1", "identity": "8086.0200.root.dmar.f.e1000e.0"}, "1 identity"),
]


def the_five(c: dict) -> dict:
    return {name: (c[name].status, c[name].basis) for name in STATES}


# --- what a lying report hid until now ------------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["remote", "local"])
@pytest.mark.parametrize("check, fields, why", CONTRADICTED)
def test_a_measured_state_that_contradicts_a_check_fails_it_whatever_is_reported(check, fields, why, mode):
    """The runtime report (cs.CLEAN_RUNTIME) says that all is well."""
    before, was = on_the_report(mode=mode)
    c, v = T.appraise(mode=mode, words=boot(changed(**fields)))
    assert before[check].status == PASS and was["state"] == "met", was
    assert (c[check].status, c[check].basis) == (FAIL, "measured") and why in c[check].detail, c[check].detail
    assert "measured by the initrd, K-13" in c[check].detail and c[check].remediation
    assert (v["state"], v["failing"]) == ("not_met", [check]), v
    assert c[check].evidence["measured_state"] == "contradicted" and NOT_PROVEN.get(check, "x x") not in c[check].detail
    assert c["IO-1"].evidence["hardware_state_basis"] == ("measured" if mode == "remote" or check == "IO-1" else "runtime")
    assert all(c[name].status == PASS for name in STATES if name not in (check, "IO-2"))


def test_no_lockdown_and_no_enforced_signatures_fail_both_checks():
    """sig_enforce is N on a healthy start too: lockdown refuses unsigned modules there (module_sig_check())."""
    assert "sig_enforce=N" in HEALTHY_POSTURE
    c, v = T.appraise(words=boot(changed(lockdown="none")))
    assert v["failing"] == ["K-2", "K-3"], v
    assert "module signatures were not enforced" in c["K-2"].detail


def test_each_contradicted_check_says_what_helps():
    """K-13 reads protected starts alone, so "restart into Protected Gaming Mode" helps nobody here (review RS476-4)."""
    advice = {(check, why): T.appraise(words=boot(changed(**fields)))[0][check].remediation for check, fields, why in CONTRADICTED}
    assert advice["IO-1", "no IOMMU was running"].startswith(REMEDIATION["iommu_fw"])
    assert advice["K-5", "the BPF LSM was not among"].startswith(REMEDIATION["bpf"])
    rest = [a for (check, why), a in advice.items() if check != "K-5" and why != "no IOMMU was running"]
    assert len(rest) == 4 and all("report it to TGOS if it stays" in a and "firmware setup" not in a for a in rest), rest


def test_a_check_that_fails_already_keeps_its_own_reason_and_remedy():
    argv = [a for a in T.ARGV if a != "sysctl.kernel.kexec_load_disabled=1"]
    without, _ = on_the_report(argv=argv)
    c, _ = T.appraise(argv=argv, words=boot(changed(kexec_load_disabled="0")))
    assert without["K-4"].status == c["K-4"].status == FAIL
    assert c["K-4"].remediation == without["K-4"].remediation and c["K-4"].detail.startswith(without["K-4"].detail)


# --- the guard of the memory (word version 3, E-670, D-345) ----------------------------------------------------------
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_a_missing_guard_of_the_memory_fails_protected_gaming_mode(mode):
    """KI-385: before, nothing said whether an administrator could look into a game."""
    said = enforcement_ok(" ".join(T.ARGV)) if mode == "remote" else None      # locally T.appraise() gives the same
    was, before = T.appraise(mode=mode, words=boot(), rt=said)
    c, v = T.appraise(mode=mode, words=boot(changed(guard="off")), rt=said)
    assert was["PM-2"].status == PASS and before["state"] == "met", before
    assert (c["PM-2"].status, c["PM-2"].basis, c["K-13"].status) == (FAIL, "measured", FAIL)
    assert (v["state"], v["failing"]) == ("not_met", ["PM-2"]), v
    assert "an administrator's too" in c["PM-2"].detail and "report it to TGOS" in c["PM-2"].remediation
    assert "the guard of the memory of programs missing" in c["K-13"].detail and c["K-13"].evidence["facts"]["memory_guard"] is False


@pytest.mark.parametrize("report", [None, "nonsense"])
def test_a_missing_guard_counts_whatever_the_attester_leaves_out(report):
    """PM-2 is n/a remotely for an agent that reports nothing; the measured word needs no report."""
    was, _ = T.appraise(words=boot(), rt={"protected_enforcement": report})
    c, v = T.appraise(words=boot(changed(guard="off")), rt={"protected_enforcement": report})
    assert was["PM-2"].status in (NA, UNKNOWN) and (c["PM-2"].status, v["state"]) == (FAIL, "not_met") and "PM-2" in v["failing"]


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_the_records_mark_is_enough_for_the_guard(mode):
    """D-331: an initrd that writes the record is enough; its deployment need not be proven or listed (0.1.9 and 0.1.10 are so)."""
    said = enforcement_ok(" ".join(T.ARGV)) if mode == "remote" else None
    for guard, failing in (("on", []), ("off", ["PM-2"])):
        word = HEALTHY_POSTURE if guard == "on" else changed(guard="off")
        c, v = T.appraise(mode=mode, words=boot(word), rt=said, pins=False, entry={"records_state": True})
        assert v["failing"] == failing and "pins_deployment" not in [k for k, on in c["K-10"].evidence["matched"].items() if on is True], (v, c["K-10"].evidence)


def test_a_guard_that_is_in_proves_nothing_else_of_pm2():
    """PM-2 asks for more (the lock on CAP_SYS_RAWIO, the units, the sysctls): the word only takes a pass away."""
    c, _ = T.appraise(words=boot())
    was, _ = T.appraise(words=boot(HEALTHY_POSTURE_V2))
    assert (c["PM-2"].status, c["PM-2"].basis, c["PM-2"].detail) == (was["PM-2"].status, was["PM-2"].basis, was["PM-2"].detail)
    assert "PM-2" not in c["K-13"].evidence["requirements"] and "the guard of the memory of programs in" in c["K-13"].detail


def test_the_word_of_0_1_9_and_0_1_10_is_read_as_before():
    c, v = T.appraise(words=boot(HEALTHY_POSTURE_V2))
    assert v["state"] == "met" and c["K-13"].status == PASS and "memory_guard" not in c["K-13"].evidence["facts"] and "the guard" not in c["K-13"].detail
    assert the_five(c) == {name: (PASS, "measured") for name in STATES}


def test_a_pm2_that_fails_already_keeps_its_own_remedy():
    lifted = enforcement_ok(" ".join(T.ARGV)) | {"dmesg_restrict": 0}
    lifted["sysctl_values"]["kernel/dmesg_restrict"] = "0"
    was, _ = T.appraise(words=boot(), rt=lifted)
    c, _ = T.appraise(words=boot(changed(guard="off")), rt=lifted)
    assert was["PM-2"].status == c["PM-2"].status == FAIL and c["PM-2"].remediation == was["PM-2"].remediation


# --- a pass that no longer needs the report -------------------------------------------------------------------------
def test_a_healthy_state_takes_the_attesters_report_out_of_the_pass():
    before, _ = on_the_report()
    c, v = T.appraise(words=boot())
    assert before["K-5"].basis == before["IO-1"].basis == "measured+attester-reported"
    assert all(NOT_PROVEN[name] in before[name].detail and NOT_PROVEN[name] not in c[name].detail for name in ("K-5", "IO-1"))
    assert the_five(c) == {name: (PASS, "measured") for name in STATES}
    assert "appears later" in c["IO-1"].detail and "  " not in c["IO-1"].detail and "  " not in c["K-5"].detail
    assert (before["IO-1"].evidence["hardware_state_basis"], c["IO-1"].evidence["hardware_state_basis"]) == ("attester-reported", "measured")
    assert all("does not rest on the attester's report" in c[name].detail and c[name].evidence["measured_state"] == "shown"
               for name in STATES)
    assert v["state"] == "met"


def test_locally_a_healthy_state_changes_no_words():
    """Root is trusted in every local check, so nothing becomes stronger there."""
    before, _ = on_the_report(mode="local")
    c, _ = T.appraise(mode="local", words=boot())
    assert [(c[n].status, c[n].basis, c[n].detail) for n in STATES] == [(before[n].status, before[n].basis, before[n].detail) for n in STATES]


@pytest.mark.parametrize("rt, check", [
    ({"lockdown": "none"}, "K-3"), ({"kexec_load_disabled": 0}, "K-4"), ({"lsm": ["selinux"]}, "K-5"),
    ({"lsm": []}, "K-5"), ({"iommu_groups": 0}, "IO-1"), ({"tainted": 1 << 13}, "K-2"), ({"lockdown": "confidentiality"}, "K-3")])
def test_a_healthy_state_never_turns_a_failure_or_an_unknown_into_a_pass(rt, check):
    before, _ = on_the_report(rt=rt)
    c, v = T.appraise(words=boot(), rt=rt)
    assert before[check].status in (FAIL, UNKNOWN)
    assert (c[check].status, c[check].basis, c[check].detail) == (before[check].status, before[check].basis, before[check].detail)
    assert v["state"] == "not_met"


def test_baseline_1_takes_the_new_basis():
    """tests/test_baseline.py pins version 1: "measured" is one of its bases."""
    assert {cr.check for cr in baseline.V1.criteria} >= set(STATES)
    assert all("measured" in cr.bases for cr in baseline.V1.criteria if cr.check in STATES)


def test_the_evidence_is_the_same_after_json():
    c, _ = T.appraise(words=boot(changed(kexec_load_disabled="0", lsm="?")))
    d = c["K-13"].to_dict()
    assert json.loads(json.dumps(d)) == d and set(d["evidence"]["requirements"]) == set(STATES)


# --- where the state shows neither ----------------------------------------------------------------------------------
@pytest.mark.parametrize("fields, not_shown", [
    ({"lockdown": "?"}, {"K-2", "K-3"}), ({"kexec_load_disabled": "?"}, {"K-4"}), ({"no_group": "0200:1"}, {"IO-1"}),
    ({"lockdown": "confidentiality"}, {"K-3"})])
def test_a_state_that_was_not_read_or_that_the_check_does_not_name_leaves_it_as_it_was(fields, not_shown):
    before, _ = on_the_report()
    c, v = T.appraise(words=boot(changed(**fields)))
    assert {n for n in STATES if c[n].evidence["measured_state"] == "not shown"} == not_shown and v["state"] == "met"
    assert all(c[n].evidence["measured_state"] == "shown" and c[n].basis == "measured" for n in set(STATES) - not_shown)
    assert all((c[n].status, c[n].basis) == (before[n].status, before[n].basis) for n in not_shown)
    assert all(c[n].detail == before[n].detail for n in not_shown - {"IO-1"})          # IO-1 says what is open (test_own_report.py)


@pytest.mark.parametrize("fields, unknown, field", [
    ({"lsm": "?"}, "K-5", "the security modules"), ({"iommus": "?"}, "IO-1", "the IOMMUs"), ({"groups": "?", "identity": "?"}, "IO-1", "the IOMMU groups")])
def test_where_the_initrd_could_not_read_the_state_the_pcs_own_word_does_not_fill_the_gap(fields, unknown, field):
    """D-331. Until then the check stayed a pass on the report. Locally nothing changes: a PC's own root is trusted there."""
    c, v = T.appraise(words=boot(changed(**fields)))
    assert (c[unknown].status, c[unknown].evidence["measured_state"]) == (UNKNOWN, "no record"), c[unknown].detail
    assert f"its record does not show it: the initrd could not read {field}" in c[unknown].detail and c[unknown].remediation == REMEDIATION["no_record"]
    assert (v["state"], v["failing"], v["unverified"]) == ("not_met", [], [unknown])
    c, v = T.appraise(mode="local", words=boot(changed(**fields)))
    assert c[unknown].status == PASS and v["state"] == "met"


@pytest.mark.parametrize("word", [apu(driver="-", drm="0"), apu(drm="0"), apu(kernel="?"), apu(mem_encrypt="?"),
                                  APU_74.replace("identity=1002.0300.1022.ivhd.f.amdgpu.1", "identity=?")],
                         ids=["no driver", "no card", "kernel ?", "encryption ?", "identity ?"])
def test_an_apus_gpu_that_the_word_does_not_prove_leaves_io1_on_the_report(word):
    """Review RS476-6. A device that only claims to be AMD's GPU must not give IO-1 the basis `measured`."""
    c, v = T.appraise(words=boot(word))
    assert (c["IO-1"].status, c["IO-1"].basis, c["IO-1"].evidence["measured_state"]) == (PASS, "measured+attester-reported", "not shown")
    assert c["K-5"].basis == "measured" and v["state"] == "met"


def test_unread_signatures_leave_k2_open():
    c, _ = T.appraise(words=boot(changed(lockdown="none", sig_enforce="?")))
    assert c["K-2"].evidence["measured_state"] == "not shown" and c["K-2"].status == PASS and c["K-3"].status == FAIL


def test_an_unknown_that_the_word_contradicts_fails():
    c, _ = T.appraise(words=boot(changed(lsm="lockdown,selinux")), rt={"lsm": []})
    assert (c["K-5"].status, c["K-5"].basis) == (FAIL, "measured")


def test_a_reported_failure_that_the_tpm_shows_too_is_measured():
    rt, words = {"lockdown": "none"}, boot(changed(lockdown="none", sig_enforce="Y"))
    before, _ = on_the_report(rt={"iommu_groups": 0})
    c, _ = T.appraise(words=boot(changed(iommus="0", groups="none")), rt={"iommu_groups": 0})
    assert before["IO-1"].basis == "runtime" and (c["IO-1"].status, c["IO-1"].basis) == (FAIL, "measured")
    assert T.appraise(words=words, rt=rt)[0]["K-3"].status == FAIL


@pytest.mark.parametrize("seal", ["mismatch", "missing", "no-ima-evidence"])
def test_a_word_that_rests_on_an_unverified_k10_decides_nothing(monkeypatch, seal):
    """Review RS476-1, INV-06: the rules at the end of evaluate() take K-10 back, and PCR 11 proves nothing without it."""
    real = T.EvalContext
    monkeypatch.setattr(T, "EvalContext", lambda **kw: real(**{**kw, "boot_seal": seal}))
    for word in (HEALTHY_POSTURE, changed(kexec_load_disabled="0")):
        before, _ = on_the_report()
        c, v = T.appraise(words=boot(word))
        assert c["K-10"].status == UNKNOWN and [(c[n].status, c[n].basis, c[n].detail) for n in STATES] == [
            (before[n].status, before[n].basis, before[n].detail) for n in STATES]
        assert "K-4" not in v["failing"] and c["IO-1"].evidence["hardware_state_basis"] == "attester-reported"


def test_lazy_flushing_is_io2s_warning_and_no_passthrough():
    """IO-1 asks for an IOMMU without passthrough. iommu.strict is IO-2's, which EAC v2 does not name and the verdict does not
    count; TGOS baseline 1 needs it to pass (review RS476-8)."""
    c, v = T.appraise(words=boot(changed(groups="DMA-FQ:6")))
    assert c["K-13"].status == FAIL and (c["IO-1"].status, c["IO-1"].basis) == (PASS, "measured") and v["state"] == "met"
    assert (c["IO-2"].status, c["IO-2"].basis) == (WARN, "measured") and "flushes lazily" in c["IO-2"].detail
    assert baseline.judge(list(c.values()))["state"] == "not_met"
    argv = [a for a in T.ARGV if a != "iommu.strict=1"]
    was, _ = on_the_report(argv=argv)
    c, _ = T.appraise(argv=argv, words=boot(changed(groups="DMA-FQ:6")))
    assert was["IO-2"].status == c["IO-2"].status == WARN and c["IO-2"].remediation == was["IO-2"].remediation


@pytest.mark.parametrize("words, kw", [
    (boot(None), {}), (boot(HEALTHY_POSTURE_V1.replace("lockdown=integrity", "lockdown=none")), {}),
    (boot("tgos-posture:unreadable"), {}), (boot(HEALTHY_POSTURE.replace(":v3;", ":v4;").replace("guard=on", "guard=off")), {}),
    (boot(changed(lockdown="none")), {"pcr11": None}),
    (boot(changed(lockdown="none")), {"log": None}),
    (["enter-initrd", T.PIN, "leave-initrd", changed(lockdown="none"), "sysinit", "ready"], {}),
], ids=["no word", "version 1", "unreadable", "a later version", "PCR 11 not bound", "no log",
        "a word that came after the initrd"])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_a_word_that_k13_does_not_read_contradicts_nothing_and_backs_no_report(words, kw, mode):
    """The initrd that started records the state, so a record that cannot be read is a gap, and the PC's own word does not fill it
    (D-331; until then nothing changed here). The checks that the measured line decides stay as they are."""
    before, _ = on_the_report(mode=mode)
    c, v = T.appraise(mode=mode, words=words, **kw)
    gone = {"K-5", "IO-1"} if mode == "remote" else set()
    assert {n: s for n, s in the_five(c).items() if n not in gone} == {n: s for n, s in the_five(before).items() if n not in gone}
    assert all("measured_state" not in c[name].evidence for name in STATES if name not in gone)
    assert all(c[n].status == UNKNOWN and "no such record could be read" in c[n].detail for n in gone)
    assert (v["state"], v["failing"], v["unverified"]) == (("not_met", [], ["K-5", "IO-1"]) if gone else ("met", [], []))


def test_without_the_lock_on_group_types_io1_is_unknown():
    """An unpinned word that comes before D-129's check says nothing of the lock, so a group's type could have been changed."""
    c, _ = T.appraise(words=boot(pin="tgos-deployment:unpinned:something-new"))
    assert c["K-13"].status == FAIL and c["IO-1"].status == UNKNOWN and "D-129's lock held" in c["IO-1"].detail
    assert c["K-3"].evidence["measured_state"] == "shown" and c["IO-2"].evidence["measured_state"] == "not shown"


def test_the_gpu_of_an_apu_stays_exempted():
    rt = {"iommu_groups": 6, "iommu_domain_types": ["DMA"] * 6}
    c, v = T.appraise(words=boot(APU_74), rt=rt)
    assert (c["IO-1"].status, c["IO-1"].basis) == (PASS, "measured") and v["state"] == "met"


@pytest.mark.parametrize("rt", [{}, {"iommu_groups": None, "iommu_domain_types": [], "dmar_or_ivrs_present": None},
                                {"iommu_groups": 0, "iommu_domain_types": []}], ids=["healthy", "nothing", "no groups"])
def test_a_handheld_that_the_verifiers_policy_exempts_is_exempted_whatever_it_reports(rt):
    c, v = T.appraise(words=boot(changed(iommus="0", groups="none")), rt=rt, treat_as_handheld=True)
    assert c["IO-1"].status == NA and v["state"] == "met", c["IO-1"].detail
    assert c["IO-1"].detail.startswith("Handheld exemption applied") and "no IOMMU was running" in c["IO-1"].detail
    assert c["IO-1"].evidence["measured_state"] == "contradicted"


# --- the table ------------------------------------------------------------------------------------------------------
def test_each_check_that_the_state_decides_is_counted_and_each_shortfall_has_one_place():
    assert set(STATES) - set(VERDICT_CHECKS) == {"IO-2"}
    for word in [HEALTHY_POSTURE, APU_74, *(changed(**f) for _, f, _ in CONTRADICTED), changed(no_group="0200:1"), changed(guard="off"),
                 changed(groups="DMA-FQ:6"), changed(lockdown="?", lsm="?", kexec_load_disabled="?", iommus="?")]:
        for locked in (True, False):
            f = ps.judge(ps.parse(word), locked)
            assert {t for ts in f.short.values() for t in ts} <= set(f.bad)
            assert set(f.short) | set(f.open) <= {*STATES, "PM-2"}
            assert {t for ts in f.open.values() for t in ts if t.startswith("the initrd could not read ")} == {
                "the initrd could not read " + t for t in f.unread}
            assert all(f.shows(n) != bool(f.short.get(n) or f.open.get(n)) for n in STATES)
