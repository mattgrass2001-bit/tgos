"""Unit tests for the M6 suite's Protected Gaming Mode enforcement verdict (N-08a, tests/system/securitysuite).

The probe runs in a lab VM; these tests pin how its output is judged: only a kernel refusal errno counts as a
refusal, the runtime Yama ptrace_scope must be >= 1, and the attach to the caller's own child is checked against
the scope the kernel reports (permitted at scope 1, the measured value per D-006; refused from scope 2 upwards).
"""
import json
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


# --- N-06: the answers after a kexec out of the general boot, with the log (kernels before 7.3.8) and without it --------------------------------

REPO = Path(__file__).resolve().parent.parent
WITH_LOG = REPO / "evidence/M6/tgos-dev-0.1.9/N-06"          # kernel 7.3.6: the kexec'd kernel still has the first start's log
WITHOUT_LOG = REPO / "evidence/M4/0.1.10/base/kexec"         # kernel 7.3.9: it has none


def answers(folder, remote):
    local = cases.summarize(json.loads((folder / "local-status.json").read_text()))
    text = (folder / remote).read_text()
    return local, cases.summarize(json.loads(text) if text.startswith("{") else None), text


def test_n06_real_answers_of_both_kernels_pass():
    for folder, remote, log_there in ((WITH_LOG, "remote-attestation.json", True), (WITHOUT_LOG, "remote-attestation.txt", False)):
        assert json.loads((folder / "state-after-kexec.json").read_text())["eventlog_present"] is log_there
        assert cases.after_kexec_problems(log_there, *answers(folder, remote)) == []


def test_n06_a_kernel_with_the_log_is_held_to_the_measured_line():
    local, _, text = answers(WITHOUT_LOG, "remote-attestation.txt")
    probs = cases.after_kexec_problems(True, local, {"verdict": None}, text)
    assert any("remote attestation failed unexpectedly" in p for p in probs)
    assert "local: IO-1 is 'pass', expected fail" in probs


def test_n06_without_the_log_nothing_may_be_attested_and_the_refusal_must_name_the_log():
    local, _, text = answers(WITHOUT_LOG, "remote-attestation.txt")
    for verdict in ("met_on_virtual_tpm", "met", "not_met"):
        assert any("without an event log" in p for p in cases.after_kexec_problems(False, local, {"verdict": verdict}, "{}"))
    probs = cases.after_kexec_problems(False, local, {"verdict": None}, "ssh: connection timed out")
    assert probs == ["the attestation failed for another reason than the missing event log: ssh: connection timed out"]
    assert cases.after_kexec_problems(False, local, {"verdict": None}, text) == []


def test_n06_without_the_log_the_local_answer_must_still_be_no():
    local, _, text = answers(WITHOUT_LOG, "remote-attestation.txt")
    for check in ("MB-1", "K-2", "K-3", "K-4"):
        changed = {**local, "statuses": {**local["statuses"], check: "pass"}}
        assert cases.after_kexec_problems(False, changed, {"verdict": None}, text) == [f"local: {check} is 'pass', expected fail"]
    assert any("expected one of ['not_met']" in p for p in cases.after_kexec_problems(
        False, {**local, "verdict": "met_on_virtual_tpm"}, {"verdict": None}, text))
