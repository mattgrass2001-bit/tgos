"""D-330 (E-640, KI-370): a start without TGOS's mark on the measured line gets no yes.

Without `tgos.mode=protected` K-10 did not compare the kernel and the initrd with TGOS's lists and said n/a, and n/a counts as
satisfied. So whoever exchanged the initrd, or started an old signed kernel with known holes, had only to leave the mark out. K-10 is
unknown there now, and an unknown check never counts as met. The real start of TGOS 0.1.7 (tests/vectors/tgos-dev-protected) shows
each case: with the mark K-10 refuses the exchanged file, without it the start is not known."""
from __future__ import annotations

import pytest
import test_cmdline_semantics as cs
import test_deployment_pin as T
import test_ima_seal as S
from test_boot_files import INITRD_EV, OTHER, PROT, honest, raw, redigest
from test_bootpath_r4 import vfy  # noqa: F401

from tgos.policy.checks import FAIL, NA, PASS, REMEDIATION, UNKNOWN, VERDICT_CHECKS

UNMARKED = [w for w in T.ARGV if w != "tgos.mode=protected"]
assert len(UNMARKED) == len(T.ARGV) - 1


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_a_start_that_leaves_the_mark_out_is_not_met_and_only_for_that(mode):
    """The measured line asks for everything that the protected one asks for, and the PC is healthy."""
    marked, good = T.appraise(mode=mode, pins=False)
    c, v = T.appraise(argv=UNMARKED, mode=mode, pins=False)
    assert good["state"] == "met" and marked["K-10"].status == PASS
    assert (c["K-10"].status, c["K-10"].evidence) == (UNKNOWN, {"applies": False})
    assert (v["state"], v["failing"], v["not_evaluated"], v["unverified"]) == ("not_met", [], [], ["K-10"])
    assert c["K-10"].remediation == REMEDIATION["no_mark"] and "does not count as met" in c["K-10"].detail


@pytest.mark.parametrize("word, general", [("tgos.mode=general", True), ("tgos.mode=other", False), ("tgos.mode=", False), ("tgos.mode", False)])
def test_the_word_must_be_the_mark_itself(word, general):
    c, v = T.appraise(argv=UNMARKED + [word], pins=False)
    assert c["K-10"].status == UNKNOWN and v["unverified"] == ["K-10"]
    assert c["K-10"].remediation == REMEDIATION["no_mark_general" if general else "no_mark"]
    assert c["K-10"].detail.startswith("General mode: ") is general


def test_a_stock_distribution_is_judged_by_the_same_rule():
    """Fedora's own start: the judge has no list for it, so it does not know that start either (until now: n/a, and met)."""
    c, v = T.appraise(argv=cs.STOCK_ARGV)
    assert c["K-10"].status == UNKNOWN and "K-10" in v["unverified"] and c["PM-2"].status == NA


def test_without_a_measured_line_nothing_shows_what_started():
    from tgos.policy.checks import boot_files_check
    from tgos.policy.wellknown import WellKnownKeys
    k = boot_files_check(None, None, WellKnownKeys.load())
    assert k.status == UNKNOWN and k.evidence == {"applies": False} and "K-10" in VERDICT_CHECKS


def test_the_real_verifier_says_no_to_an_exchanged_initrd_with_and_without_the_mark(vfy):  # noqa: F811
    """The rows of the report: the exchanged initrd is refused by name with the mark, and the start is unknown without it."""
    for log, status in ((redigest(raw(), INITRD_EV, OTHER), FAIL), (raw(S.VEC / "tgos-dev-general"), UNKNOWN)):
        r = honest(vfy, PROT if status == FAIL else "tgos-dev-general", log)
        c = {x["id"]: x for x in r["checks"]}
        v = r["verdicts"]["eac_linux_v2_platform_requirements"]
        assert c["K-10"]["status"] == status and v["state"] == "not_met", c["K-10"]
        assert ("K-10" in v["failing"], "K-10" in v["unverified"]) == (status == FAIL, status == UNKNOWN)
