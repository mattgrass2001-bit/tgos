"""What is said about memory protection is no more than what is known (E-646, D-331). The policy engine and the dashboard's model, in one
process. The first three failed on the code before E-646; the last one holds what D-331 decided."""
from __future__ import annotations

import pytest

import test_deployment_pin as T
from test_measured_state import boot, changed
from test_own_report import RECORDS
from test_pin_initrd_scripts import HEALTHY_POSTURE_V1
from tgos.dashboard import model as M
from tgos.dashboard import simple
from tgos.policy.checks import eac_v2_verdict

ON = {"iommu_groups": 6, "iommu_domain_types": ["DMA"] * 6, "dmar_or_ivrs_present": True}
NOTHING_READ = {"iommu_groups": None, "iommu_domain_types": None, "dmar_or_ivrs_present": None}
OFF = {"iommu_groups": 0, "iommu_domain_types": [], "dmar_or_ivrs_present": False}


def page(checks: dict):
    rows = [c.to_dict() for c in checks.values()]
    status = {"checks": rows, "verdict": eac_v2_verdict(list(checks.values())), "meta": {"generated_at": 1_000.0}}      # measured now: nothing old is green (D-373)
    return simple.build(M.build_model(M.Inputs(status=status, status_source="helper", now=1_000.0)))


def memory(checks: dict):
    return next(x for x in page(checks).parts if x.title == "Memory protection")


def test_the_simple_page_says_it_is_on_only_when_something_showed_it():
    """The local check read nothing about the IOMMU: no groups, no table of the firmware. Only the command line asks for it."""
    read, _ = T.appraise(mode="local", rt=ON)
    assert memory(read).look == "pass" and memory(read).text.startswith("It is on")
    off, _ = T.appraise(mode="local", rt=OFF)
    assert memory(off).look == "fail" and off["IO-1"].status == "fail"
    for nothing in (NOTHING_READ, NOTHING_READ | {"dmar_or_ivrs_present": True}):
        unread, v = T.appraise(mode="local", rt=nothing)
        assert unread["IO-1"].status == "unknown" and "could not be read" in unread["IO-1"].detail and v["unverified"] == ["IO-1"]
        assert not memory(unread).text.startswith("It is on") and memory(unread).look != "pass", memory(unread)


def test_io1_does_not_deny_a_measurement_that_k13_shows_in_the_same_result():
    """A word of version 1 does not decide IO-1. K-13 still shows its IOMMU groups."""
    c, _ = T.appraise(words=boot(HEALTHY_POSTURE_V1), rt=ON)
    assert "with groups 3 DMA" in c["K-13"].detail and c["IO-1"].basis == "measured+attester-reported"      # the control
    assert "no TPM measurement" not in c["IO-1"].detail and "only the record of TGOS's initrd (K-13)" in c["IO-1"].detail


def test_io2_does_not_call_the_invalidation_strict_where_no_iommu_runs():
    c, _ = T.appraise(words=boot(), rt=ON)
    assert c["IO-2"].status == "pass" and "strict invalidation" in c["IO-2"].detail                          # the control
    c, _ = T.appraise(words=boot(changed(iommus="0", groups="none")), rt=ON)
    assert c["IO-1"].status == "fail" and "no IOMMU was running" in c["IO-1"].detail
    assert c["IO-2"].status == "warn" and "no IOMMU was running" in c["IO-2"].detail and c["IO-2"].remediation == c["IO-1"].remediation


@pytest.mark.parametrize("log", ["words", None], ids=["log sent", "log left out"])
def test_a_pc_whose_iommu_was_off_gains_nothing_by_leaving_the_log_out(log):
    """The initrd recorded that no IOMMU ran, and the PC reports six groups. PCR 11 in the quote is the same in both cases."""
    c, v = T.appraise(words=boot(changed(iommus="0", groups="none")), rt=ON, log=log, pins=False, entry=RECORDS)
    assert c["K-10"].status == "pass" and v["state"] == "not_met" and c["IO-1"].status == ("fail" if log else "unknown")
