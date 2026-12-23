"""The review's findings as tests. RS_ROOT names the checkout (default /tmp/rev476):
    cd $RS_ROOT && PYTHONPATH=src:tests python3 -m pytest -q -p no:cacheprovider -c /dev/null --rootdir=. -p conftest /tmp/review476/test_rs476.py"""
import pytest
import test_deployment_pin as T
from test_measured_state import STATES, boot, changed
from test_pin_initrd_scripts import HEALTHY_POSTURE, HEALTHY_POSTURE_V1
from test_posture import APU_74, apu
from tgos.policy.checks import FAIL, IO1_NOT_PROVABLE, NA, PASS, UNKNOWN


def seal(monkeypatch, state):
    real = T.EvalContext
    monkeypatch.setattr(T, "EvalContext", lambda **kw: real(**{**kw, "boot_seal": state}))


@pytest.mark.parametrize("state", ["mismatch", "missing", "no-ima-evidence"])
def test_1_a_word_that_rests_on_an_unverified_k10_decides_nothing(monkeypatch, state):
    seal(monkeypatch, state)
    before, _ = T.appraise(words=boot(HEALTHY_POSTURE_V1))
    c, v = T.appraise(words=boot(changed(kexec_load_disabled="0")))
    assert c["K-10"].status == UNKNOWN
    assert c["K-4"].status == before["K-4"].status == UNKNOWN and "K-4" not in v["failing"], c["K-4"].detail


@pytest.mark.parametrize("state", ["mismatch", "missing"])
def test_1b_an_unverified_check_does_not_speak_of_its_pass(monkeypatch, state):
    seal(monkeypatch, state)
    c, _ = T.appraise(words=boot())
    assert c["IO-1"].status == UNKNOWN and "the pass does not rest" not in c["IO-1"].detail
    assert c["IO-1"].evidence["hardware_state_basis"] == "attester-reported"


@pytest.mark.parametrize("rt", [{}, {"iommu_groups": None, "iommu_domain_types": [], "dmar_or_ivrs_present": None},
                                {"iommu_groups": 0, "iommu_domain_types": []}])
def test_2_the_verifiers_exemption_of_a_handheld_does_not_depend_on_the_report(rt):
    c, v = T.appraise(words=boot(changed(iommus="0", groups="none")), rt=rt, treat_as_handheld=True)
    assert c["IO-1"].status != FAIL and v["state"] == "met", c["IO-1"].detail


def test_3_measured_confidentiality_does_not_show_what_k3_asks_for():
    honest, _ = T.appraise(words=boot(changed(lockdown="confidentiality")), rt={"lockdown": "confidentiality"})
    c, _ = T.appraise(words=boot(changed(lockdown="confidentiality")))
    assert honest["K-3"].status == UNKNOWN
    assert c["K-3"].evidence["measured_state"] != "shown" and "measured this state" not in c["K-3"].detail


def test_4_io1s_failure_by_the_measurement_does_not_say_that_none_exists():
    c, _ = T.appraise(words=boot(changed(iommus="0", groups="none")))
    assert c["IO-1"].status == FAIL and "no TPM measurement records the IOMMU state" not in c["IO-1"].detail


# what no test of the checkout notices (f_mutants.py)
@pytest.mark.parametrize("w", [apu(driver="-", drm="0"), apu(drm="0"), apu(kernel="?"), apu(mem_encrypt="?"),
                               APU_74[:APU_74.index(";identity=")] + ";identity=?"], ids=["no driver", "no card", "kernel ?", "encryption ?", "identity ?"])
def test_5_an_apu_that_the_word_does_not_prove_leaves_io1_on_the_report(w):
    c, v = T.appraise(words=boot(w))
    assert (c["IO-1"].status, c["IO-1"].basis, c["IO-1"].evidence["measured_state"]) == (PASS, "measured+attester-reported", "not shown")
    assert c["K-5"].basis == "measured" and v["state"] == "met"


def test_5b_unread_signatures_leave_k2_open():
    c, _ = T.appraise(words=boot(changed(lockdown="none", sig_enforce="?")))
    assert c["K-2"].evidence["measured_state"] == "not shown" and c["K-3"].status == FAIL


def test_5c_an_unknown_that_the_word_contradicts_fails():
    c, _ = T.appraise(words=boot(changed(lsm="lockdown,selinux")), rt={"lsm": []})
    assert (c["K-5"].status, c["K-5"].basis) == (FAIL, "measured")
