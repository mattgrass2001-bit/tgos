"""PM-2: a measured sysctl whose running value nobody reports is not "in force".

checks.sysctl_drift counts it ("not shown in force. Fail closed"). With only a value that differs counted (`if bad:` for `if not haves or bad:`), an attester that leaves the value
out got PASS, and no test noticed: the tests of an incomplete report leave out other facts, and the test of drift reports another value."""
from __future__ import annotations

import pytest

import pm2_support as P
import test_ima_seal as S
import test_verdict_r4 as V
from test_ima_seal import harness  # noqa: F401
from tgos.policy.checks import FAIL, PASS, UNKNOWN

PATH, NAME = "kernel/yama/ptrace_scope", "the running value of sysctl.kernel.yama.ptrace_scope"


@pytest.mark.parametrize("reported", [True, False], ids=["control-reported", "left-out"])
def test_locally_a_value_that_was_not_collected_fails(reported):
    fields = P.enforcement_ok(" ".join(V.PROTECTED_ARGV))
    values = {k: v for k, v in fields["sysctl_values"].items() if reported or k != PATH}
    assert len(fields["sysctl_values"]) - len(values) == (not reported)
    _, c, v = V.local_pm2(sysctl_values=values, **({} if reported else {"ptrace_scope": None}))
    assert c["PM-2"].status == (PASS if reported else FAIL), c["PM-2"].detail
    assert (f"not collected: {NAME}" in c["PM-2"].detail) is not reported and ("PM-2" in v["failing"]) is not reported


@pytest.mark.parametrize("reported", [True, False], ids=["control-reported", "left-out"])
def test_remotely_a_value_that_the_attester_leaves_out_is_unknown(harness, reported):  # noqa: F811
    runtime = dict(V.runtime_txt(), **P.enforcement_ok(V._body()))
    assert PATH in runtime["sysctl_values"]
    runtime["sysctl_values"] = {k: v for k, v in runtime["sysctl_values"].items() if reported or k != PATH}
    res = V.appraise_vector(harness, runtime=runtime)
    pm2 = S.by_id(res)["PM-2"]
    assert pm2["status"] == (PASS if reported else UNKNOWN), pm2["detail"]
    assert (f"not reported: {NAME}" in pm2["detail"]) is not reported
    assert (V.verdict(res)["state"], V.verdict(res)["unverified"]) == (("met_on_virtual_tpm", []) if reported else ("not_met", ["PM-2"]))
