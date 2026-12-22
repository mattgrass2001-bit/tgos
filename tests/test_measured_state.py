"""D-219 (E-476): the security state that TGOS's initrd measured into PCR 11 decides the checks that ask for it.

Until then a remote verifier saw what the measured command line asked for (K-2 to K-5, IO-1) and the attester's report of
what came of it, and a report can only add a failure (D-023): a PC whose IOMMU is off in the firmware, and whose root says
that it is on, passed IO-1 (KI-30). The published initrd reads the state before anything of the PC's own runs and measures
it (K-13, D-180). Where K-13 reads a word of version 2, a state that contradicts one of these checks fails it, and a state
that meets it takes the attester's report out of the pass."""
from __future__ import annotations

import pytest
import test_deployment_pin as T
from test_pin_initrd_scripts import HEALTHY_POSTURE, HEALTHY_POSTURE_V1
from test_posture import APU_74

from tgos.policy import baseline
from tgos.policy import posture as ps
from tgos.policy.checks import FAIL, IO1_NOT_PROVABLE, NA, PASS, UNKNOWN, VERDICT_CHECKS

STATES = ps.STATE_CHECKS


def boot(word: str | None = HEALTHY_POSTURE, pin: str = T.PIN) -> list[str]:
    return ["enter-initrd", *([word] if word else []), pin, "leave-initrd", "sysinit", "ready"]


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
    before, was = T.appraise(mode=mode, words=boot(HEALTHY_POSTURE_V1))
    c, v = T.appraise(mode=mode, words=boot(changed(**fields)))
    assert before[check].status == PASS and was["state"] == "met", was
    assert (c[check].status, c[check].basis) == (FAIL, "measured") and why in c[check].detail, c[check].detail
    assert "measured by the initrd, K-13" in c[check].detail and c[check].remediation
    assert (v["state"], v["failing"]) == ("not_met", [check]), v
    assert c[check].evidence["measured_state"] == "contradicted"
    assert all(c[name].status == PASS for name in STATES if name != check)


def test_no_lockdown_and_no_enforced_signatures_fail_both_checks():
    """sig_enforce is N on a healthy start too: lockdown refuses unsigned modules there (module_sig_check())."""
    assert "sig_enforce=N" in HEALTHY_POSTURE
    c, v = T.appraise(words=boot(changed(lockdown="none")))
    assert v["failing"] == ["K-2", "K-3"], v
    assert "module signatures were not enforced" in c["K-2"].detail


def test_an_iommu_that_is_off_says_where_to_turn_it_on():
    c, _ = T.appraise(words=boot(changed(iommus="0", groups="none")))
    assert "firmware setup" in c["IO-1"].remediation
    c, _ = T.appraise(words=boot(changed(kexec_load_disabled="0")))
    assert "Restart into Protected Gaming Mode" in c["K-4"].remediation


def test_a_check_that_fails_already_keeps_its_own_reason_and_remedy():
    argv = [a for a in T.ARGV if a != "sysctl.kernel.kexec_load_disabled=1"]
    without, _ = T.appraise(argv=argv, words=boot(HEALTHY_POSTURE_V1))
    c, _ = T.appraise(argv=argv, words=boot(changed(kexec_load_disabled="0")))
    assert without["K-4"].status == c["K-4"].status == FAIL
    assert c["K-4"].remediation == without["K-4"].remediation and c["K-4"].detail.startswith(without["K-4"].detail)


# --- a pass that no longer needs the report -------------------------------------------------------------------------
def test_a_healthy_state_takes_the_attesters_report_out_of_the_pass():
    before, _ = T.appraise(words=boot(HEALTHY_POSTURE_V1))
    c, v = T.appraise(words=boot())
    assert before["K-5"].basis == before["IO-1"].basis == "measured+attester-reported" and IO1_NOT_PROVABLE in before["IO-1"].detail
    assert the_five(c) == {name: (PASS, "measured") for name in STATES}
    assert IO1_NOT_PROVABLE not in c["IO-1"].detail
    assert (before["IO-1"].evidence["hardware_state_basis"], c["IO-1"].evidence["hardware_state_basis"]) == ("attester-reported", "measured")
    assert all("does not rest on the attester's report" in c[name].detail and c[name].evidence["measured_state"] == "shown"
               for name in STATES)
    assert v["state"] == "met"


def test_locally_a_healthy_state_changes_no_words():
    """Root is trusted in every local check, so nothing becomes stronger there."""
    before, _ = T.appraise(mode="local", words=boot(HEALTHY_POSTURE_V1))
    c, _ = T.appraise(mode="local", words=boot())
    assert [(c[n].status, c[n].basis, c[n].detail) for n in STATES] == [(before[n].status, before[n].basis, before[n].detail) for n in STATES]


@pytest.mark.parametrize("rt, check", [
    ({"lockdown": "none"}, "K-3"), ({"kexec_load_disabled": 0}, "K-4"), ({"lsm": ["selinux"]}, "K-5"),
    ({"lsm": []}, "K-5"), ({"iommu_groups": 0}, "IO-1"), ({"tainted": 1 << 13}, "K-2")])
def test_a_healthy_state_never_turns_a_failure_or_an_unknown_into_a_pass(rt, check):
    before, _ = T.appraise(words=boot(HEALTHY_POSTURE_V1), rt=rt)
    c, v = T.appraise(words=boot(), rt=rt)
    assert before[check].status in (FAIL, UNKNOWN)
    assert (c[check].status, c[check].basis, c[check].detail) == (before[check].status, before[check].basis, before[check].detail)
    assert v["state"] == "not_met"


def test_baseline_1_takes_the_new_basis():
    """tests/test_baseline.py pins version 1: "measured" is one of its bases."""
    assert {cr.check for cr in baseline.V1.criteria} >= set(STATES)
    assert all("measured" in cr.bases for cr in baseline.V1.criteria if cr.check in STATES)


# --- where the state shows neither ----------------------------------------------------------------------------------
@pytest.mark.parametrize("fields, check", [
    ({"lockdown": "?"}, "K-3"), ({"kexec_load_disabled": "?"}, "K-4"), ({"lsm": "?"}, "K-5"), ({"iommus": "?"}, "IO-1"),
    ({"groups": "?", "identity": "?"}, "IO-1"), ({"no_group": "?"}, "IO-1"), ({"no_group": "0200:1"}, "IO-1"),
    ({"groups": "DMA:5,unmanaged:1"}, "IO-1")])
def test_a_state_that_was_not_read_or_that_the_check_does_not_name_leaves_it_as_it_was(fields, check):
    before, _ = T.appraise(words=boot(HEALTHY_POSTURE_V1))
    c, v = T.appraise(words=boot(changed(**fields)))
    assert (c[check].status, c[check].basis, c[check].detail) == (before[check].status, before[check].basis, before[check].detail)
    assert c[check].evidence["measured_state"] == "not shown" and v["state"] == "met"
    assert all(c[name].basis == "measured" for name in STATES if name != check)


def test_lazy_flushing_is_no_passthrough():
    """IO-1 asks for an IOMMU without passthrough. iommu.strict is IO-2's (EAC v2 does not name it): K-13 fails, IO-1 does not."""
    c, v = T.appraise(words=boot(changed(groups="DMA-FQ:6")))
    assert c["K-13"].status == FAIL and c["IO-1"].status == PASS and v["state"] == "met"


@pytest.mark.parametrize("words, kw", [
    (boot(None), {}), (boot(HEALTHY_POSTURE_V1.replace("lockdown=integrity", "lockdown=none")), {}),
    (boot("tgos-posture:unreadable"), {}), (boot("tgos-posture:v3;lockdown=none"), {}),
    (boot(changed(lockdown="none")), {"pins": False}), (boot(changed(lockdown="none")), {"pcr11": None}),
    (boot(changed(lockdown="none")), {"log": None}),
    (["enter-initrd", T.PIN, "leave-initrd", changed(lockdown="none"), "sysinit", "ready"], {}),
], ids=["no word", "version 1", "unreadable", "a later version", "an initrd not shown to measure", "PCR 11 not bound", "no log",
        "a word that came after the initrd"])
def test_a_word_that_k13_does_not_read_decides_nothing(words, kw):
    before, was = T.appraise(words=boot(None))
    c, v = T.appraise(words=words, **kw)
    assert the_five(c) == the_five(before) and v["state"] == was["state"] == "met"
    assert all("measured_state" not in c[name].evidence for name in STATES)


def test_without_the_lock_on_group_types_io1_keeps_resting_on_the_report():
    """An unpinned word that comes before D-129's check says nothing of the lock."""
    c, _ = T.appraise(words=boot(pin="tgos-deployment:unpinned:something-new"))
    assert c["K-13"].status == FAIL and c["IO-1"].basis == "measured+attester-reported" and c["IO-1"].status == PASS
    assert c["K-3"].evidence["measured_state"] == "shown" and c["IO-1"].evidence["measured_state"] == "not shown"


def test_the_gpu_of_an_apu_stays_exempted():
    rt = {"iommu_groups": 6, "iommu_domain_types": ["DMA"] * 6}
    c, v = T.appraise(words=boot(APU_74), rt=rt)
    assert (c["IO-1"].status, c["IO-1"].basis) == (PASS, "measured") and v["state"] == "met"


def test_a_handheld_that_the_verifiers_policy_exempts_stays_exempted():
    c, v = T.appraise(words=boot(changed(iommus="0", groups="none")), rt={"iommu_groups": 0}, treat_as_handheld=True)
    assert c["IO-1"].status == NA and v["state"] == "met"


# --- the table ------------------------------------------------------------------------------------------------------
def test_each_check_that_the_state_decides_is_counted_and_each_shortfall_has_one_place():
    assert set(STATES) <= set(VERDICT_CHECKS)
    for word in [HEALTHY_POSTURE, APU_74, *(changed(**f) for _, f, _ in CONTRADICTED), changed(no_group="0200:1"),
                 changed(groups="DMA-FQ:6"), changed(lockdown="?", lsm="?", kexec_load_disabled="?", iommus="?")]:
        for locked in (True, False):
            f = ps.judge(ps.parse(word), locked)
            assert {t for ts in f.short.values() for t in ts} <= set(f.bad)
            assert set(f.short) | set(f.open) <= set(STATES)
            assert len([t for ts in f.open.values() for t in ts if t.startswith("the initrd could not read ")]) == len(f.unread)
            assert all(f.shows(n) != bool(f.short.get(n) or f.open.get(n)) for n in STATES)
