"""Unit tests for the M6 suite's Protected Gaming Mode enforcement verdict (N-08a, tests/system/securitysuite).

The probe runs in a lab VM; these tests pin how its output is judged: only a kernel refusal errno counts as a
refusal, the runtime Yama ptrace_scope must be >= 1, and the attach to the caller's own child is checked against
the scope the kernel reports (permitted at scope 1, the measured value per D-006; refused from scope 2 upwards).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "system"))

from securitysuite import cases  # noqa: E402


def probe_set(scope, own_child="allowed", own_errno="", overrides=None):
    probes = [{"id": i, "outcome": "refused", "errno": "EPERM", "detail": ""} for i in cases.PROTECTED_REFUSALS]
    probes.append({"id": cases.PTRACE_OWN_CHILD, "outcome": own_child, "errno": own_errno, "detail": ""})
    for p in probes:
        if overrides and p["id"] in overrides:
            p.update(overrides[p["id"]])
    ctx = {} if scope is None else {"ptrace_scope": str(scope)}
    return {"context": ctx, "probes": probes}


def problems(res):
    return cases.protected_refusal_problems(res)[0]


def test_scope1_own_child_allowed_is_by_design():
    probs, notes, caught = cases.protected_refusal_problems(probe_set(1))
    assert probs == []
    assert any("D-006" in n for n in notes)
    assert len(caught) == len(cases.PROTECTED_REFUSALS)


def test_scope1_non_descendant_attach_allowed_fails():
    res = probe_set(1, overrides={"ptrace-same-user": {"outcome": "allowed", "errno": ""}})
    assert any(p.startswith("ptrace-same-user: allowed") for p in problems(res))


def test_scope0_at_runtime_fails_even_if_probes_look_refused():
    assert any("ptrace_scope=0" in p for p in problems(probe_set(0)))


def test_unreadable_scope_fails():
    assert any("could not be read" in p for p in problems(probe_set(None)))


def test_scope2_requires_own_child_refusal():
    assert any(p.startswith(cases.PTRACE_OWN_CHILD) for p in problems(probe_set(2, "allowed")))
    assert problems(probe_set(2, "refused", "EPERM")) == []


def test_harness_error_is_not_a_refusal():
    res = probe_set(1, overrides={"ptrace-same-user": {"outcome": "refused", "errno": "HARNESS"}})
    assert any("not a kernel refusal" in p for p in problems(res))
    res = probe_set(1, overrides={"bpf-unpriv-prog-load": {"outcome": "error", "errno": "HARNESS"}})
    assert any(p.startswith("bpf-unpriv-prog-load: error") for p in problems(res))


def test_unexpected_errno_is_not_a_refusal():
    res = probe_set(1, overrides={"module-unsigned": {"outcome": "refused", "errno": "ENOENT"}})
    assert any("ENOENT" in p for p in problems(res))


def test_missing_probe_fails():
    res = probe_set(1)
    res["probes"] = [p for p in res["probes"] if p["id"] != "kexec_load"]
    assert "kexec_load: probe missing" in problems(res)


def test_skipped_module_probe_is_not_a_failure():
    res = probe_set(1, overrides={"module-rogue-signed": {"outcome": "skipped", "errno": ""}})
    assert problems(res) == []
