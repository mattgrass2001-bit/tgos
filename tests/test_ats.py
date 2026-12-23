"""D-333 (E-645, KI-374): a card must not send ready-made addresses, which the IOMMU does not check (ATS).

On an AMD PC amd_iommu=force_isolation refuses them. Every version of TGOS has it on the protected line, and IO-1 did not ask for it."""
from __future__ import annotations

import pytest
import test_deployment_pin as T

from tgos import bootentries
from tgos.policy.checks import FAIL, PASS

WORD = "amd_iommu=force_isolation"
WITHOUT = [w for w in T.ARGV if w != WORD]
INTEL, AMD, SILENT = {"cpu_vendor": "GenuineIntel"}, {"cpu_vendor": "AuthenticAMD"}, {"cpu_vendor": None}
OPEN = "a card in an Intel PC sends no ready-made addresses"


@pytest.mark.parametrize("vendor, mode, passes", [(AMD, "remote", False), (INTEL, "remote", False), (SILENT, "remote", False),
                                                  (AMD, "local", False), (SILENT, "local", False), (INTEL, "local", True)])
def test_a_line_without_the_word_fails_unless_a_pc_judges_itself_and_has_an_intel_processor(vendor, mode, passes):
    """Remotely the processor is the PC's own word, so it does not help."""
    c, v = T.appraise(WITHOUT, mode, rt=vendor, pins=False)
    k = c["IO-1"]
    assert k.status == (PASS if passes else FAIL) and (v["state"] == "met") is passes      # nothing else is wrong with this start
    assert passes or (k.basis == "measured" and WORD + " missing" in k.detail and "tgos-restore-parameters" in k.remediation), k.remediation


@pytest.mark.parametrize("words", [["amd_iommu=on"], ["amd_iommu"], ["amd_iommu=isolation"], ["amd_iommu=FORCE_ISOLATION"], ["force_isolation"], ["--", WORD]])
def test_what_only_looks_like_the_word_does_not_count(words):
    assert WORD + " missing" in T.appraise(WITHOUT + words, rt=AMD, pins=False)[0]["IO-1"].detail


@pytest.mark.parametrize("vendor, mode, told", [(AMD, "remote", True), (INTEL, "remote", True), (INTEL, "local", True), (SILENT, "local", True), (AMD, "local", False)])
def test_the_protected_line_passes_and_says_what_it_leaves_open(vendor, mode, told):
    c, v = T.appraise(T.ARGV, mode, rt=vendor, pins=False)
    assert c["IO-1"].status == PASS and v["state"] == "met" and (OPEN in c["IO-1"].detail) is told, c["IO-1"].detail


def test_the_protected_line_has_the_word_and_not_the_one_that_some_intel_graphics_cannot_take():
    """pci=noats takes ATS from a device whose firmware says that it needs it, and such a PC can then fail to start (D-333)."""
    tokens = bootentries.load_canonical().tokens
    assert WORD in tokens and not [w for w in tokens if w.startswith("pci=")]
