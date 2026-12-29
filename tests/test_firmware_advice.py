"""Every advice of `tgos status` (and of the dashboard, which shows the same text) that names firmware setup warns about
BitLocker once, at its end (E-134).

Changing Secure Boot, the TPM, the IOMMU or the PCR banks in firmware setup can make Windows ask for its BitLocker recovery key at
its next start, and many PCs have that encryption on without their owner knowing (Windows Home calls it "Device encryption").
The guide says so before its firmware steps (docs/install-and-recovery.md section 1). Before E-134 only 2 of the 10 fixed
advices that name firmware setup said it too (sha256_bank, pcrs_unreadable; log_mismatch says it and "the firmware's setup"),
while the commonest ones of a new PC did not: Secure Boot off (SB-1), no TPM (TPM-1) and the IOMMU off in firmware (IO-1)."""
from __future__ import annotations

import re

import pytest

from tgos.policy import checks, measured
from tgos.policy.checks import FAIL, EvalContext, RuntimeState, evaluate
from tgos.policy.wellknown import WellKnownKeys

WK = WellKnownKeys.load()
NOTE = "With BitLocker or an encrypted disk, have the recovery key or passphrase ready first."     # checks.BITLOCKER_NOTE, as the guide says it


def firmware_texts() -> dict[str, str]:
    """Every fixed advice text that the checks can give: checks.REMEDIATION and the boot-path texts of measured.py."""
    texts = {f"REMEDIATION[{k}]": v for k, v in checks.REMEDIATION.items()}
    texts |= {name: v for name, v in vars(measured).items() if name.startswith("_R_") and isinstance(v, str)}
    return texts


def a_new_pc(**change) -> dict[str, checks.Check]:
    """`tgos status` without root on a PC whose firmware is not set up: Secure Boot off, no TPM, no IOMMU."""
    rt = RuntimeState(**({"secure_boot_efivar": 0, "setup_mode_efivar": 0, "tpm_present": False, "dmar_or_ivrs_present": False,
                          "iommu_groups": 0, "virtualization": "none"} | change))
    return {c.id: c for c in evaluate(None, rt, WK, EvalContext(mode="local"))}


def test_the_commonest_firmware_faults_of_a_new_pc_warn_about_bitlocker_once():
    by = a_new_pc()
    for cid in ("SB-1", "TPM-1", "IO-1"):
        c = by[cid]
        assert c.status == FAIL and "firmware setup" in c.remediation, (cid, c.status, c.remediation)
        assert c.remediation.count("BitLocker") == 1 and c.remediation.endswith(NOTE), (cid, c.remediation)


def test_an_advice_that_already_warns_is_not_warned_twice():
    assert checks.BITLOCKER_NOTE == NOTE
    for name, text in firmware_texts().items():
        out = checks.with_bitlocker_note(text)
        assert out.count("BitLocker") <= 1, name
        if "firmware setup" in text.lower():
            assert "BitLocker" in out and "recovery key" in out, name
        else:
            assert out == text, name                       # advice without firmware setup is left as it is
    assert checks.with_bitlocker_note(checks.with_bitlocker_note(checks.REMEDIATION["tpm"])) == checks.with_bitlocker_note(checks.REMEDIATION["tpm"])
    assert checks.with_bitlocker_note("") == ""
    assert checks.with_bitlocker_note("Open Firmware Setup.") == f"Open Firmware Setup. {NOTE}"          # in any case
    assert checks.with_bitlocker_note("Have the bitlocker key. Open firmware setup.") == "Have the bitlocker key. Open firmware setup."


def test_thirteen_fixed_advices_name_firmware_setup_and_two_warned_before():
    """The counts of the record (E-134): if a text is added or changed, the record must be read again. E-213 (D-107)
    added the eleventh, REMEDIATION[log_gap]; D-460 the twelfth, REMEDIATION[tpm_silent]. evaluate() gives them the
    warning like the others. The thirteenth is REMEDIATION[bios_start] (IN-12), which gets it in without_uefi()."""
    named = sorted(n for n, t in firmware_texts().items() if "firmware setup" in t.lower())
    assert named == ["REMEDIATION[bios_start]", "REMEDIATION[fw_dma]", "REMEDIATION[iommu]", "REMEDIATION[iommu_fw]", "REMEDIATION[log_gap]", "REMEDIATION[no_log]",
                     "REMEDIATION[pcrs_unreadable]", "REMEDIATION[secureboot]", "REMEDIATION[sha256_bank]", "REMEDIATION[tpm]",
                     "REMEDIATION[tpm_silent]", "_R_DEBUG_MODE", "_R_PRESHIM"], named
    assert sorted(n for n in named if "BitLocker" in firmware_texts()[n]) == ["REMEDIATION[pcrs_unreadable]", "REMEDIATION[sha256_bank]"]


def test_no_check_of_any_kind_says_it_twice():
    """IO-1 joins several advices (the firmware's IOMMU, its DMA protection, kernel parameters): the warning stays one."""
    for change in ({}, {"secure_boot_efivar": 1, "tpm_present": True, "tpm_version": 2}, {"dmar_or_ivrs_present": True, "iommu_groups": 12}):
        for c in a_new_pc(**change).values():
            assert c.remediation.count("BitLocker") <= 1, (c.id, c.remediation)
            if re.search("firmware setup", c.remediation, re.I):
                assert "BitLocker" in c.remediation, (c.id, c.remediation)


@pytest.mark.parametrize("key", ["secureboot", "tpm", "tpm_silent", "iommu", "iommu_fw", "no_log", "fw_dma"])
def test_these_advices_lacked_the_warning(key):
    """The fixed texts themselves stay short; evaluate() adds the warning. These had none before E-134, and the one of D-460 is as short."""
    assert "BitLocker" not in checks.REMEDIATION[key] and "firmware setup" in checks.REMEDIATION[key]
    assert checks.with_bitlocker_note(checks.REMEDIATION[key]).endswith(NOTE)
