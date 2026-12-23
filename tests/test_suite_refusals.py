"""What the VM security suite (tests/system/securitysuite/cases.py) counts as refused: an attack that was made, and that was refused for its own reason.

The case functions get answers instead of a VM. Those of the release runs of 0.1.8, 0.1.9 and 0.1.10 (evidence/M6) must pass. The same answers, changed so that
the attack was not made, was stopped by something else or arrived without effect, must be an ERROR ("the property was not tested"), never a PASS. UNIT.
"""
from __future__ import annotations

import base64
import copy
import json
from dataclasses import asdict
from types import SimpleNamespace

import pytest

import softsuite
from softsuite import ROOT, context

from securitysuite import cases, lab, report

RUNS = ("0.1.8", "0.1.9", "0.1.10")
ATTACKS = {"n09a": ("N-09a/replay",), "n09b": ("N-09b/eventlog-data",), "n09c": ("N-09c/eventlog-data-digest",), "n09d": ("N-09d/foreign-ak",), "n09e": ("N-09e/foreign-ek",),
           "n09f": ("N-09f/reduced-pcrs",), "n09g": ("N-09g/forge-runtime",), "n09i": ("N-09i/forge-vendor",), "n09j": ("N-09j/forge-handheld",),
           "n10": ("N-10/mok-substitute", "N-10/mok-omit")}
NO_SSH = {"harness_error": f"exit 255: {softsuite.NO_SSH[2]}"}
GONE = {"http_status": 400, "response": {"error": "unknown, expired or already used session"}, "verdict": None, "failing_checks": []}


def folder(version: str = "0.1.10"):
    return ROOT / "evidence" / "M6" / f"tgos-dev-{version}"


def recorded(name: str, version: str = "0.1.10"):
    return json.loads((folder(version) / f"{name}.json").read_text())


@pytest.fixture
def guest(tmp_path):
    made = []

    def new(version: str = "0.1.10"):
        c = context(tmp_path / str(len(made)), recorded("run-meta", version)["verifier"]["public_key"])
        for f in ("N-09a/captured-protected-evidence.json", "N-10/clean-MokListRT.bin"):          # the protected phase leaves these two for later
            (c.out / f).parent.mkdir()
            (c.out / f).write_bytes(b"{}")
        made.append(c)
        return c
    return new


def attack(ctx, name: str, answers: list[dict]) -> cases.Result:
    left = iter(answers)
    ctx.tamper = lambda *a, **k: next(left)
    return getattr(cases, name)(ctx)


def said(r: cases.Result) -> str:
    return f"{r.id} {r.outcome}, caught by {r.caught_by}, notes {r.notes}"


# --- the attacks on an attestation (N-09a to N-09j, N-10) ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("version", RUNS)
def test_the_attacks_of_the_release_runs_pass(guest, version):
    then, now = {t["id"]: t for t in recorded("security-report", version)["tests"]}, []
    for name, files in ATTACKS.items():
        r = attack(guest(version), name, [recorded(f, version) for f in files])
        assert r.outcome == "PASS" and r.caught_by and not r.notes, said(r)
        now.append(asdict(r))
    # and the report's table of what caught which attack, which is made from these words, names the same as it did then
    assert report.coverage(now) == report.coverage([then[r["id"]] for r in now])


def submissions(steps: list[dict]) -> list[dict]:
    return [s for s in steps if s.get("http_status") and not s["step"].endswith("create session")]


def session_gone(answer):
    """The verifier was started again, or the PC took longer than 120 s: it refuses whatever comes, and has not looked at it."""
    for s in submissions(answer["steps"]):
        s.update(GONE)


def session_refused(answer):
    opened = [s for s in answer["steps"] if s["step"].endswith("create session")]
    opened[-1].update(http_status=429, response={"error": "too many sessions"})
    answer["steps"] = answer["steps"][:answer["steps"].index(opened[-1]) + 1]


def nothing_sent(answer):
    answer.update(NO_SSH, steps=[])


def nothing_said(answer):
    answer["steps"] = []


@pytest.mark.parametrize("stopped_by", [session_gone, session_refused, nothing_sent, nothing_said])
@pytest.mark.parametrize("name", ATTACKS)
def test_an_attack_that_something_else_stopped_was_not_tested(guest, name, stopped_by):
    answers = [recorded(f) for f in ATTACKS[name]]
    for a in answers:
        stopped_by(a)
    r = attack(guest(), name, answers)
    assert r.outcome == "ERROR" and all(n.startswith(cases.NOT_TESTED) for n in r.notes), said(r)


@pytest.mark.parametrize("name", ["n09d", "n09e"])
def test_a_tpm_that_was_not_reached_has_refused_nothing(guest, name):
    answer = recorded(ATTACKS[name][0])
    asked = [s for s in answer["steps"] if "rc" in s]
    asked[0]["stderr"] = 'ERROR: Could not load tcti, got: "device:/dev/tpmrm0"'
    assert attack(guest(), name, [answer]).outcome == "ERROR"
    asked[0].update(rc=0, stderr="")
    assert attack(guest(), name, [answer]).outcome == "FAIL"                                     # the TPM did what it must refuse: a finding
    answer["steps"].remove(asked[0])
    assert attack(guest(), name, [answer]).outcome == "ERROR"


def as_step(signed: dict) -> dict:
    """What the agent writes down of a signed answer."""
    res = signed["result"]
    return {"step": "submit evidence", "http_status": 200, "response": signed, "verdict": res["verdicts"]["eac_linux_v2_platform_requirements"], "quote": res["quote"],
            "failing_checks": [c["id"] for c in res["checks"] if c["status"] == "fail"]}


@pytest.mark.parametrize("version", RUNS)
@pytest.mark.parametrize("name, start, want", [("n09i", "N-03d", "ERROR"), ("n09j", "N-03c", "ERROR"), ("n10", "N-07", "ERROR"),
                                               ("n09b", "N-05", "FAIL"), ("n09c", "N-05", "FAIL"), ("n09g", "N-05", "FAIL")])
def test_an_attack_that_changed_nothing_does_not_pass(guest, name, start, want, version):
    """These begin on a PC that is refused already, so an agent whose change is lost would pass for ever. In the honest answer of the first three even the same check fails."""
    honest = {"steps": [as_step(recorded(f"{start}/remote-attestation", version))]}
    assert honest["steps"][0]["verdict"]["state"] == "not_met" and {"n10": "SB-3"}.get(name, "IO-1") in honest["steps"][0]["failing_checks"]
    r = attack(guest(version), name, [honest] * 2)
    assert r.outcome == want, said(r)


@pytest.mark.parametrize("name", [n for n in ATTACKS if n not in ("n09a", "n09d", "n09e")])
def test_an_attack_that_the_verifier_accepts_is_a_finding(guest, name):
    r = attack(guest(), name, [{"steps": [as_step(recorded("P-02/remote-attestation"))]}] * 2)
    assert r.outcome == "FAIL", said(r)
    assert any(n.startswith("FINDING: ") for n in r.notes) is (name in ("n09i", "n09j")), said(r)


def test_a_finding_stays_one(guest):
    """Also beside a part that was not tested, and when the answer is the right one but not the verifier's."""
    r = attack(guest(), "n10", [{"steps": [as_step(recorded("P-02/remote-attestation"))]}, {"steps": []}])
    assert r.outcome == "FAIL" and any(n.startswith(cases.NOT_TESTED) for n in r.notes), said(r)
    changed = recorded("N-09b/eventlog-data")
    changed["steps"][-1]["response"]["result"]["issued_at"] += 1
    r = attack(guest(), "n09b", [changed])
    assert r.outcome == "FAIL" and "not signed by the verifier" in r.notes[0], said(r)


# --- P-03, P-04: the credentials and the late evidence -------------------------------------------------------------------------------------------------
def test_p03_credentials_that_the_tpm_never_saw_were_not_refused(guest, monkeypatch):
    monkeypatch.setattr(cases.os, "urandom", lambda n: b"\1" * n)
    vec = ROOT / "tests" / "vectors" / "fc45-uki"
    keys = {k: base64.b64encode((vec / f).read_bytes()).decode() for k, f in (("ek_public", "ek.pub"), ("ak_public", "ak.pub"))}
    right = {"ok": True, "secret": (b"\1" * 32).hex()}
    for version in RUNS:
        refused = [v["tpm_result"] for k, v in recorded("P-03/credential-activation", version).items() if k != "a-correct-binding"]
        r = attack(guest(version), "p03", [keys, right, *refused])
        assert r.outcome == "PASS", said(r)
    busy = {"ok": False, "error": "ERROR: Esys_ActivateCredential(0x922) - tpm:warn(2.0): the TPM was not able to start the command"}
    for answers, want in (([right, NO_SSH, NO_SSH], "ERROR"), ([right, refused[0], busy], "ERROR"), ([right, refused[0], right], "FAIL")):
        r = attack(guest(), "p03", [keys, *answers])
        assert r.outcome == want, said(r)


def test_p04_late_evidence_is_refused_because_it_is_late(guest, monkeypatch):
    monkeypatch.setattr(cases.time, "sleep", lambda _s: None)
    monkeypatch.setattr(cases, "fresh_run_problems", lambda runs: [])                             # the two attestations in time are tests/test_result_linkers.py's
    late = recorded("P-04/stale-session")["submit"]
    other = copy.deepcopy(late)
    other["steps"][-1]["response"] = {"error": "unsupported evidence format"}
    accepted = {"steps": [as_step(recorded("P-02/remote-attestation"))]}
    in_30 = copy.deepcopy(late)                                                                   # since D-366 there is a limit of its own, and the verifier says so
    in_30["steps"][-1]["response"]["error"] += ": its answer had to be here within 30 s (D-366)"
    prepared = {"steps": [{"step": "prepared session", "expires_in": 30}]}
    for prep, answer, want in (({}, late, "PASS"), (prepared, in_30, "PASS"), (prepared, late, "ERROR"), ({}, other, "ERROR"), ({}, NO_SSH, "ERROR"), ({}, accepted, "FAIL")):
        ctx = guest()
        ctx.attest = lambda: (recorded("P-04/attestation-1"), "")
        r = attack(ctx, "p04", [prep, answer])
        assert r.outcome == want, said(r)


# --- N-02, N-06, N-11: no TPM, kexec, the IOMMU's domain -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [None, "exit 2\n\n--- stderr ---\nattestation failed: http://10.0.2.2:8080/v1/sessions: Connection refused", "exit 124\n\n--- stderr ---\nssh timeout after 300s"],
                         ids=["no TPM", "no verifier", "no answer from the PC"])
def test_n02_an_attestation_fails_for_want_of_a_tpm_only_if_that_is_its_reason(guest, text):
    for version in RUNS:
        ctx = guest(version)
        ctx.status = lambda v=version: (recorded("N-02/local-status", v), "")
        ctx.attest = lambda v=version: (None, text or (folder(v) / "N-02" / "remote-attestation.txt").read_text())
        ctx.dashboard_view = lambda _r, v=version: recorded("results/N-02", v)["observed"]["dashboard"]
        r = cases.n02(ctx)
        assert r.outcome == ("ERROR" if text else "PASS"), said(r)


@pytest.mark.parametrize("answer, want", [({"rc": -1, "errno": "EPERM"}, "PASS"), (NO_SSH, "ERROR"), ({"harness_error": "exit 1: FileNotFoundError: kernel/initramfs for 7.3.9 not found"}, "ERROR"),
                                          ({"rc": -1, "errno": "ENOEXEC"}, "ERROR")], ids=["refused", "no ssh", "no kernel file", "not a kernel"])
def test_n06_a_kexec_that_was_never_tried_was_not_refused(guest, answer, want):
    """The kexec that succeeds, and what follows, is in tests/test_suite_enforcement_logic.py."""
    ctx = guest()
    ctx.probe = lambda what, *a: {"boot_id": "a"} if what == "state" else answer
    r = cases.n06(ctx)
    assert r.outcome == want, said(r)


@pytest.mark.parametrize("change", [("unbind_rc=0", "unbind_rc=1"), ("Permission denied", "Device or resource busy"), ("=DMA", "=identity"), None, "result=no-virtio-rng\n"],
                         ids=["device still in use", "busy", "never translated", "no ssh", "no such device"])
def test_n11_a_domain_change_that_was_never_tried_was_not_refused(guest, change):
    def run(version, out):
        ctx, scripts = guest(version), []
        ctx.lab.sudo = lambda script, **k: scripts.append(script) or ((0, out, "") if out else softsuite.NO_SSH)
        r = cases.n11(ctx)
        assert len(scripts) == 2 and "bind" in scripts[1]                                         # the device gets its driver back, whatever came out
        return r
    for version in RUNS:
        out = (folder(version) / "N-11" / "downgrade.txt").read_text()
        r = run(version, out)
        assert r.outcome == "PASS", said(r)
        wrong = out.replace(*change) if isinstance(change, tuple) else change
        r = run(version, wrong)
        assert wrong != out and r.outcome == "ERROR", said(r)


def test_n12_only_the_policy_refuses_the_virtual_tpm(guest, monkeypatch):
    monkeypatch.setattr(cases.subprocess, "run", lambda *a, **k: SimpleNamespace(stderr=""))
    for version in RUNS:
        doc = recorded("N-12/remote-attestation-require-physical", version)
        monkeypatch.setattr(lab, "http_json", lambda url, key=doc["verifier_public_key"]: {"public_key": key})
        for want in ("PASS", "FAIL"):
            ctx = guest(version)
            ctx.attest = lambda *a, d=doc, **k: (d, "")
            r = cases.n12(ctx)
            assert r.outcome == want, said(r)
            tpm = next(c for c in doc["result"]["checks"] if c["id"] == "TPM-1")
            tpm["detail"] = tpm["detail"].replace("Policy requires a physical TPM.", "No certificate of a physical TPM.")


# --- N-08a and N-08b: the kernel's refusals, and the same probe where the mode is off --------------------------------------------------------------------
def test_n08b_the_probe_can_do_in_general_mode_what_n08a_shows_refused(guest):
    """A probe that lost its rights is refused everywhere, which makes a perfect N-08a. The refused attach to a stranger is right in General Mode too (D-244)."""
    def run(probe):
        ctx = guest()
        ctx.probe = lambda *a: probe
        return cases.n08b(ctx)
    for version in RUNS:
        assert run(recorded("N-08b/enforcement-probe", version)).outcome == "PASS"
        r = run(recorded("N-08a/enforcement-probe", version))
        assert r.outcome == "ERROR" and "devmem-write, msr-write, iopl, kexec_file_load" in r.notes[-1], said(r)
    since_d244 = recorded("N-08b/enforcement-probe")
    next(p for p in since_d244["probes"] if p["id"] == "ptrace-same-user").update(outcome="refused", errno="EPERM")
    assert run(since_d244).outcome == "PASS" and run(NO_SSH).outcome == "ERROR"


def test_n08a_with_nothing_tried_is_not_executable(guest):
    probe, ctx = recorded("N-08a/enforcement-probe"), guest()
    ctx.probe = lambda *a: probe
    assert cases.n08a(ctx).outcome == "PASS"
    for p in probe["probes"]:
        if p["id"] in cases.PROTECTED_REFUSALS:
            p.update(outcome="skipped", errno="")
    r = cases.n08a(ctx)
    assert r.outcome == "NOT_EXECUTABLE" and r.notes[0].startswith("NOT EXECUTED"), said(r)


# --- a start that never came up --------------------------------------------------------------------------------------------------------------------------
def test_a_start_that_never_came_up_is_in_the_report(guest, monkeypatch):
    """The report, and the suite's exit code with it, are made from results/*.json."""
    ctx, phase = guest(), cases.PHASE_BY_ID["general"]

    def broken(_ctx, _phase):
        raise cases.LabError("no ssh within 600 s")
    monkeypatch.setattr(cases, "enter_phase", broken)
    cases.run_phase(ctx, phase, {"N-05"})
    assert {t["id"]: t["outcome"] for t in report.build(ctx.out, {})["tests"]} == {"N-05": "ERROR"}
    cases.run_phase(ctx, phase)
    tests = report.build(ctx.out, {})["tests"]
    assert {t["id"]: t["outcome"] for t in tests} == {t.meta["id"]: "ERROR" for t in phase.tests} and all("no ssh within 600 s" in t["notes"][0] for t in tests)
    # the control: the same start comes up, and its cases replace the errors
    monkeypatch.setattr(cases, "enter_phase", lambda _ctx, _phase: None)
    monkeypatch.setattr(cases, "leave_phase", lambda _ctx, _phase: None)
    ctx.probe = lambda *a: recorded("N-08b/enforcement-probe")
    cases.run_phase(ctx, phase, {"N-08b"})
    assert {t["id"]: t["outcome"] for t in report.build(ctx.out, {})["tests"]}["N-08b"] == "PASS"
