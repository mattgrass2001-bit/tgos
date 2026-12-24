"""E-470 (D-215): TGOS baseline 1, a fixed and numbered set of criteria in every signed result, and
`tgos verify-result --require-baseline 1`.

The EAC v2 verdict takes n/a and warnings, and its list grows when TGOS counts a new check (D-009). Baseline 1 needs
each of its checks passed on a basis the TPM binds, on the protected start of a published TGOS release, and its criteria
never change. A relying party can ask for it by number, and `tgos verify-result` judges the signed checks itself as well,
so a verifier that signs `met` over checks that do not meet it is refused.

UNIT: the real Verifier on the genuine protected boot vector with a simulated TPM (VIRTUAL vectors), whose CA is put in
the trust set as a physical or a virtual anchor; results signed by a test key. FAILS before E-470 (no module
tgos.policy.baseline, no verdict tgos_baseline_v1, no option --require-baseline).
"""
from __future__ import annotations

import base64
import copy
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import test_ima_seal as seal
from pm2_support import enforcement_ok
from test_protocol_hardening import QNTPM
from tgos import cli
from tgos.agent import agent
from tgos.tpm import ekcert
from tgos.verifier import service

ROOT = Path(__file__).resolve().parent.parent
KEY = Ed25519PrivateKey.generate()
PUB = base64.b64encode(KEY.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()

# Baseline 1 as released. A change here is a new version, never an edit (D-215).
V1 = [("TPM-1", ("pass", "warn"), ("tpm",)), ("MB-1", ("pass",), None), ("MB-2", ("pass",), None),
      ("SB-1", ("pass",), None), ("SB-2", ("pass", "warn"), None), ("SB-3", ("pass",), None), ("SB-4", ("pass",), None),
      ("K-1", ("pass",), None), ("K-2", ("pass",), None), ("K-3", ("pass",), None), ("K-4", ("pass",), None),
      ("K-5", ("pass",), None), ("IO-1", ("pass",), None), ("IO-2", ("pass",), None), ("K-6", ("pass", "warn"), None),
      ("K-8", ("pass",), None), ("PM-1", ("pass",), None), ("PM-2", ("pass",), ("attester-reported",)),
      ("K-10", ("pass",), None)]
TPM_BOUND = ("measured", "tpm", "measured+attester-reported")


def baseline_module():
    from tgos.policy import baseline
    return baseline


@pytest.fixture(autouse=True)
def _no_config(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "no-attestation.conf")   # no VERIFIER_PUBLIC_KEY from the host


def appraise(tmp_path: Path, anchor: str = "physical", report: bool = True, name: str = "v",
             **runtime) -> tuple[service.Verifier, dict]:
    """The real Verifier on the genuine protected boot; the TPM's CA is a `anchor` trust anchor. With `report` the attester
    reports PM-2's enforcement facts as an honest protected start does."""
    tpm = QNTPM(tmp_path / f"{name}-tpm")
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, anchor, label="tgos-test-anchor")
    v = service.Verifier(trust, seal.WK, tmp_path / f"{name}-state")
    log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
    rt = {**seal.protected_runtime(body), **(enforcement_ok(body) if report else {}),
          "virtualization": "none" if anchor == "physical" else "kvm"}      # a PC, or a lab VM, as each reports itself
    rt.update(runtime)
    signed = v.appraise(*seal.evidence_body((tpm, v), "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=rt, certify=True))
    return v, signed


def check(cid: str, status: str = "pass", basis: str = "measured") -> dict:
    return {"id": cid, "title": cid, "status": status, "basis": basis, "detail": "", "remediation": "", "requirement": "",
            "evidence": {}}


def meeting() -> list[dict]:
    """Checks that meet baseline 1, each on the basis a remote result gives it."""
    bases = {"TPM-1": "tpm", "K-5": "measured+attester-reported", "IO-1": "measured+attester-reported",
             "PM-2": "attester-reported"}
    return [check(c, "pass", bases.get(c, "measured")) for c, _, _ in V1] + [check("K-11", "fail"), check("K-7", "unknown",
                                                                                                          "runtime")]


def write(tmp_path: Path, res: dict, key: Ed25519PrivateKey = KEY, name: str = "result.json") -> str:
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    signed = {"result": res, "signature": base64.b64encode(key.sign(service.canonical(res))).decode(),
              "verifier_public_key": base64.b64encode(pub).decode(), "signature_alg": "Ed25519(canonical-json)"}
    f = tmp_path / name
    f.write_text(json.dumps(signed))
    return str(f)


JUDGED = object()


def result(checks: list[dict], baseline_state=JUDGED, **extra) -> dict:
    """A current result signed by KEY whose baseline 1 is judged on `checks`, or says `baseline_state`."""
    b = baseline_module()
    now = int(time.time())
    v1 = b.judge(checks, b.V1)
    if baseline_state is not JUDGED:
        v1["state"] = baseline_state
    r = {"format": "tgos-attestation-result/1", "session_id": "s1", "issued_at": now, "expires_at": now + 600,
         "subject": {"ak_name": "000b" + "11" * 32, "ek_pseudonym": "22" * 16, "ek_pseudonym_bound": True},
         "relying_party_challenge": None, "checks": checks, "attestation_key": {"proof": "certified"},
         "verdicts": {"eac_linux_v2_platform_requirements": {"state": "met"}, "hardware_trust": "physical",
                      "tgos_baseline_v1": v1}}
    r.update(extra)
    return r


def run(capsys, path: str, *args: str) -> tuple[int, str]:
    code = cli.main(["verify-result", path, *args])
    out = capsys.readouterr()
    return code, out.out + out.err


# === 1. the definition =================================================================================================
def test_baseline_1_is_as_released_and_never_edited():
    b = baseline_module()
    assert sorted(b.BASELINES) == [1] and b.BASELINES[1] is b.V1 and b.V1.key == "tgos_baseline_v1"
    got = [(c.check, c.allowed, c.bases) for c in b.V1.criteria]
    assert got == [(c, allowed, bases or TPM_BOUND) for c, allowed, bases in V1]
    assert b.TPM_BOUND_BASES == TPM_BOUND and cli.TPM_BOUND_BASES is b.TPM_BOUND_BASES    # one definition (D-128)


def test_baseline_1s_reports_are_as_released():
    b = baseline_module()
    assert [(r.check, r.refused, r.bases) for r in b.V1.reports] == [
        ("MB-3", ("fail",), None), ("K-7", ("fail",), None), ("CPU-1", ("fail",), None),
        ("VIRT-1", ("warn", "fail"), ("runtime", "attester-reported"))]


def test_baseline_1_holds_every_check_of_the_eac_v2_verdict_and_four_more():
    from tgos.policy.checks import VERDICT_CHECKS
    b = baseline_module()
    ids = [c.check for c in b.V1.criteria]
    assert set(VERDICT_CHECKS) <= set(ids) and len(ids) == len(set(ids))
    assert sorted(set(ids) - set(VERDICT_CHECKS)) == ["IO-2", "K-8", "PM-1", "SB-4"]
    # what D-215 leaves out: shown and not counted, or only the attester's word
    assert not set(ids) & {"K-11", "K-12", "K-13", "K-14", "K-15", "SB-5", "K-7", "K-9", "CPU-1", "MB-3", "VIRT-1"}


def test_the_module_needs_nothing_beyond_the_standard_library():
    """verify-result's import stays light: no cryptography, no policy checks behind the baseline."""
    code = ("import sys; import tgos.policy.baseline; "
            "bad = [m for m in sys.modules if m.split('.')[0] in ('cryptography',) or m.startswith('tgos.policy.checks')]; "
            "print(bad); raise SystemExit(1 if bad else 0)")
    out = subprocess.run([sys.executable, "-c", code], env={"PYTHONPATH": str(ROOT / "src")}, capture_output=True,
                         text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr


# === 2. the real verifier ==============================================================================================
def test_a_protected_start_on_a_physical_tpm_meets_baseline_1(tmp_path):
    _, signed = appraise(tmp_path)
    r = signed["result"]
    v1 = r["verdicts"]["tgos_baseline_v1"]
    assert v1["state"] == "met" and v1["missing"] == [] and v1["reasons"] == [], v1
    assert v1["name"] == "tgos-baseline" and v1["version"] == 1 and v1["criteria"] == [c for c, _, _ in V1]
    assert r["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "met"
    ids = [c["id"] for c in r["checks"]]
    assert all(ids.count(c) == 1 for c, _, _ in V1)                # the verifier makes every criterion once
    assert service.verify_result_signature(signed, signed["verifier_public_key"])


def test_a_virtual_tpm_gives_met_on_virtual_tpm_and_never_met(tmp_path, capsys):
    v, signed = appraise(tmp_path, anchor="virtual")
    v1 = signed["result"]["verdicts"]["tgos_baseline_v1"]
    assert v1["state"] == "met_on_virtual_tpm" and v1["missing"] == [], v1
    path = tmp_path / "virtual.json"
    path.write_text(json.dumps(signed))
    code, out = run(capsys, str(path), "--public-key", v.public_key_b64, "--require-baseline", "1")
    assert code == 1 and "TGOS baseline 1 is 'met_on_virtual_tpm'" in out, out


def test_without_the_enforcement_report_the_verdict_is_met_and_the_baseline_is_not(tmp_path):
    """The verdict takes PM-2's n/a (an agent that reports nothing); the baseline needs PM-2 passed."""
    _, signed = appraise(tmp_path, report=False)
    r = signed["result"]
    assert r["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "met"
    v1 = r["verdicts"]["tgos_baseline_v1"]
    assert v1["state"] == "not_met" and v1["missing"] == ["PM-2"], v1
    assert v1["reasons"] == ["PM-2 is 'n/a', and the baseline needs pass"]


@pytest.mark.parametrize("report, check", [
    ({"proc_cmdline": "BOOT_IMAGE=/vmlinuz root=UUID=x ro"}, "MB-3"),       # another command line than the measured one
    ({"selinux": "permissive"}, "K-7"),
    ({"cpu_flags": ["fpu", "sse2"]}, "CPU-1"),                                # no SMEP, SMAP or UMIP
    ({"cpu_flags": []}, "CPU-1"),                                              # none of the flags that the agent reports (KI-549)
    ({"cpu_flags": ["smap", "umip"]}, "CPU-1"), ({"cpu_flags": ["smep", "umip"]}, "CPU-1"), ({"cpu_flags": ["umip"]}, "CPU-1"),
    ({"virtualization": "kvm"}, "VIRT-1"),                                    # a hypervisor, on a physical TPM's anchor
])
def test_a_failure_that_the_attester_reports_keeps_the_baseline_from_met(tmp_path, report, check):
    """Review RB-1: an attester's report can add a failure (D-023); the verifier signed met over such failures before."""
    _, signed = appraise(tmp_path, **report)
    r = signed["result"]
    found = [c for c in r["checks"] if c["id"] == check]
    assert len(found) == 1 and found[0]["status"] in ("fail", "warn") and found[0]["basis"] == "runtime", found
    if check == "CPU-1":                       # a server can read what is missing, and so can the player (D-469)
        gone = [f for f in ("smep", "smap", "umip") if f not in report["cpu_flags"]]
        assert found[0]["evidence"] == {"missing": gone} and f"missing: {', '.join(gone)}" in found[0]["detail"] and "SMEP and SMAP" in found[0]["remediation"], found
    v1 = r["verdicts"]["tgos_baseline_v1"]
    assert v1["state"] == "not_met" and check in v1["missing"], v1
    assert any(x.startswith(f"{check} is {found[0]['status']} on the basis 'runtime'") for x in v1["reasons"]), v1


@pytest.mark.parametrize("flags, missing, status", [
    ("fpu vme sse2 sse4_2 aes xsave avx vmx", ["smep", "smap", "umip"], "fail"), ("fpu sse2 avx smep erms", ["smap", "umip"], "fail"),
    ("fpu sse2 avx2 smep smap", ["umip"], "warn"), ("fpu sse2 avx2 smep smap umip", [], "pass")])
def test_what_the_agent_reads_of_the_processor_is_what_the_check_names(tmp_path, flags, missing, status):
    """From /proc/cpuinfo to the check. A processor without any of the flags that the agent sends got no CPU-1 at all (KI-549)."""
    from tgos.policy import checks
    from tgos.policy.wellknown import WellKnownKeys
    from tgos.status import collectors
    (tmp_path / "proc").mkdir()
    for text, wanted in ((f"processor\t: 0\nvendor_id\t: GenuineIntel\nflags\t\t: {flags}\n\n", True), ("", False)):
        (tmp_path / "proc/cpuinfo").write_text(text)
        runtime = collectors.collect_runtime(root=str(tmp_path))
        found = [(c.status, c.evidence["missing"]) for c in checks.evaluate(None, runtime, WellKnownKeys.load(), checks.EvalContext(mode="local")) if c.id == "CPU-1"]
        assert found == ([(status, missing)] if wanted else []), text


def test_a_processor_that_never_had_umip_meets_the_baseline(tmp_path):
    """D-469: Ryzen 1000 and 2000, and Intel's desktop chips up to the 10th generation. The result names it."""
    _, signed = appraise(tmp_path, cpu_flags=["fpu", "smep", "smap"])
    r = signed["result"]
    cpu = next(c for c in r["checks"] if c["id"] == "CPU-1")
    assert cpu["status"] == "warn" and cpu["evidence"] == {"missing": ["umip"]} and "missing: umip" in cpu["detail"] and not cpu["remediation"], cpu
    assert "(attester-reported, not TPM-bound)" in cpu["detail"], "it is the PC's own word"
    assert r["verdicts"]["tgos_baseline_v1"]["state"] == "met" and r["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "met"


def test_a_maker_that_wants_umip_can_still_insist(tmp_path):
    """The signed check says in `evidence.missing` what isn't there, so a game server's own rule can refuse it."""
    from tgos import session

    def with_umip(result: dict) -> list[str]:
        cpu = [c for c in result["checks"] if c["id"] == "CPU-1"]
        return session.strict_rules()(result) + ([] if len(cpu) == 1 and cpu[0]["evidence"].get("missing") == [] else ["no UMIP"])
    for flags, wanted in ((["smep", "smap"], ["no UMIP"]), (["smep", "smap", "umip"], [])):
        _, signed = appraise(tmp_path, cpu_flags=flags)
        assert with_umip(signed["result"]) == session.strict_rules()(signed["result"]) + wanted
        assert not [p for p in session.strict_rules()(signed["result"]) if "CPU-1" in p]


@pytest.mark.parametrize("flags", [["smep", "smap"], ["smep", "umip"], ["smap", "umip"]])
def test_a_start_option_that_clears_processor_features_is_no_old_processor(tmp_path, monkeypatch, flags):
    honest = seal.protected_args()
    monkeypatch.setattr(seal, "protected_args", lambda: honest + " clearcpuid=umip")
    _, signed = appraise(tmp_path, cpu_flags=flags)
    r = signed["result"]
    cpu = next(c for c in r["checks"] if c["id"] == "CPU-1")
    assert cpu["status"] == "fail" and "clearcpuid= on the start line" in cpu["detail"], cpu
    assert next(c for c in r["checks"] if c["id"] == "K-6")["status"] == "fail" and r["verdicts"]["tgos_baseline_v1"]["state"] == "not_met"


@pytest.mark.parametrize("words, flags, named", [
    (["--", "clearcpuid=umip"], ["smep", "smap"], True), (['x="y clearcpuid=umip z"'], ["smep", "smap"], True), (["xclearcpuid=umip"], ["smep", "smap"], False),
    (["clearcpuid=304"], ["smep", "smap", "umip"], False)], ids=["after --", "in quotes", "control: another word", "control: nothing is missing"])
def test_the_kernel_reads_the_option_on_the_whole_line(words, flags, named):
    """arch/x86/lib/cmdline.c knows no quotes and no "--". Where nothing is missing, K-6 alone refuses the option."""
    import test_cmdline_semantics as cs
    from tgos.eventlog import tcg
    from tgos.evidence import REQUIRED_BOUND_PCRS
    from tgos.policy import checks, measured
    from tgos.policy.wellknown import WellKnownKeys
    mb = measured.interpret(tcg.parse(cs.log_for(cs.STOCK_ARGV + words)), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    runtime = checks.RuntimeState(**dict(cs.CLEAN_RUNTIME, cpu_flags=flags))
    cpu = next(c for c in checks.evaluate(mb, runtime, WellKnownKeys.load(), checks.EvalContext(mode="local", log_bound=True)) if c.id == "CPU-1")
    assert ("clearcpuid= on the start line" in cpu.detail) == named and (cpu.status == checks.FAIL) == named == ("clearcpuid=" in cpu.remediation), (cpu.status, cpu.detail)


@pytest.mark.parametrize("word", ["clearcpuid=umip", "clearcpuid=514", "clearcpuid=smep", "nosmep", "nosmap"])
def test_control_a_start_option_that_takes_a_protection_away_fails_on_the_measured_line(word):
    from tgos.policy import cmdline
    found = cmdline.k6_findings(cmdline.parse(f"BOOT_IMAGE=/vmlinuz root=UUID=x ro tgos.mode=protected {word}"))
    assert any(word.split("=")[0] in f for f in found.gating), found


def test_an_opened_sysctl_fails_pm2_and_so_the_baseline(tmp_path):
    """K-9 is no report of the baseline (it also warns on a value not reported); on a protected start the values it reads
    are measured sysctls, and PM-2 fails when one is changed."""
    _, signed = appraise(tmp_path, ptrace_scope=0)
    v1 = signed["result"]["verdicts"]["tgos_baseline_v1"]
    assert v1["state"] == "not_met" and "PM-2" in v1["missing"] and "K-9" not in v1["missing"], v1


def test_the_reports_a_pc_gives_when_nothing_is_wrong_do_not_count(tmp_path):
    """On an honest start the attester-only checks are unknown remotely (they cannot pass), and that is no failure."""
    _, signed = appraise(tmp_path, selinux="enforcing", cpu_flags=["smep", "smap", "umip"], ptrace_scope=1)
    by = {c["id"]: c["status"] for c in signed["result"]["checks"]}
    assert {by.get(c) for c in ("MB-3", "K-7", "CPU-1", "VIRT-1")} <= {"unknown", None}, by
    assert signed["result"]["verdicts"]["tgos_baseline_v1"]["state"] == "met"


def test_the_eac_v2_verdict_and_the_exit_codes_do_not_change(tmp_path):
    from tgos.policy.checks import Check, eac_v2_verdict
    _, signed = appraise(tmp_path, report=False)
    r = signed["result"]
    checks = [Check(**c) for c in r["checks"]]
    assert r["verdicts"]["eac_linux_v2_platform_requirements"] == eac_v2_verdict(checks)
    assert set(r["verdicts"]) == {"eac_linux_v2_platform_requirements", "hardware_trust", "tgos_baseline_v1"}


# === 3. judge() ========================================================================================================
def test_checks_that_meet_baseline_1_meet_it():
    b = baseline_module()
    assert b.judge(meeting())["state"] == "met"
    assert b.judge([b_ for b_ in meeting()][::-1])["state"] == "met"                  # order does not matter


@pytest.mark.parametrize("cid", [c for c, _, _ in V1])
@pytest.mark.parametrize("status", ["n/a", "warn", "fail", "unknown", "PASS", "", None, 1])
def test_each_criterion_needs_its_own_states(cid, status):
    b = baseline_module()
    checks = [dict(c, status=status) if c["id"] == cid else c for c in meeting()]
    allowed = dict((c, a) for c, a, _ in V1)[cid]
    v = b.judge(checks)
    if status in allowed:
        assert v["state"] == ("met_on_virtual_tpm" if cid == "TPM-1" else "met"), v
    else:
        assert v["state"] == "not_met" and v["missing"] == [cid], v


@pytest.mark.parametrize("cid", [c for c, _, _ in V1])
@pytest.mark.parametrize("basis", ["runtime", "attester-reported", "measured+runtime", "reference", "measured", "tpm",
                                   "measured+attester-reported", "", None])
def test_each_criterion_needs_a_basis_that_the_tpm_binds(cid, basis):
    """PM-2 is the attester's word in every remote result; every other pass must rest on what the TPM binds."""
    b = baseline_module()
    checks = [dict(c, basis=basis) if c["id"] == cid else c for c in meeting()]
    bases = dict((c, x) for c, _, x in V1)[cid] or TPM_BOUND
    v = b.judge(checks)
    assert (v["state"] == "met") == (basis in bases), (cid, basis, v)


@pytest.mark.parametrize("cid", [c for c, _, _ in V1])
def test_a_criterion_that_is_missing_or_twice_in_the_result_is_not_met(cid):
    b = baseline_module()
    without = [c for c in meeting() if c["id"] != cid]
    assert b.judge(without)["missing"] == [cid]
    assert b.judge(without)["reasons"] == [f"{cid} not in the result"]
    twice = meeting() + [check(cid, "pass", next(c["basis"] for c in meeting() if c["id"] == cid))]
    assert b.judge(twice)["missing"] == [cid] and b.judge(twice)["reasons"] == [f"{cid} in the result 2 times"]


@pytest.mark.parametrize("cid", ["MB-3", "K-7", "CPU-1"])
@pytest.mark.parametrize("status, basis, met", [("fail", "runtime", False), ("fail", "attester-reported", False),
                                                ("fail", "measured", False), ("unknown", "runtime", True),
                                                ("warn", "runtime", True), ("n/a", "runtime", True)])
def test_a_report_counts_only_as_a_failure(cid, status, basis, met):
    b = baseline_module()
    base = [c for c in meeting() if c["id"] != cid]
    v = b.judge(base + [check(cid, status, basis)])
    assert (v["state"] == "met") == met, v
    assert b.judge(base)["state"] == "met"                                             # absent: no failure
    twice = b.judge(base + [check(cid, "unknown", "runtime")] * 2)
    assert twice["missing"] == [cid] and twice["reasons"] == [f"{cid} in the result 2 times"]


@pytest.mark.parametrize("status, basis, met", [("warn", "runtime", False), ("warn", "attester-reported", False),
                                                ("fail", "runtime", False), ("unknown", "runtime", True),
                                                ("warn", "tpm", True)])
def test_virt1_counts_when_the_attester_says_hypervisor(status, basis, met):
    """VIRT-1's warning on the basis tpm is a virtual TPM, which TPM-1 already turns into met_on_virtual_tpm."""
    b = baseline_module()
    assert (b.judge(meeting() + [check("VIRT-1", status, basis)])["state"] == "met") == met


@pytest.mark.parametrize("evidence, met", [({}, True), ({"platform_key": {"test_key": "", "not_read": ""}}, True),
                                           ({"platform_key": {"not_read": "it is not a valid signature list"}}, False),
                                           ({"platform_key": "x"}, True), ("x", True), (None, True)])
def test_sb1_needs_the_platform_key_read_for_the_test_key_check(evidence, met):
    """Review RB-6: SB-1 passes when the platform key could not be read for the PKfail check; the baseline does not."""
    b = baseline_module()
    v = b.judge([dict(c, evidence=evidence) if c["id"] == "SB-1" else c for c in meeting()])
    assert (v["state"] == "met") == met, v
    if not met:
        assert v["reasons"] == ["SB-1 is pass with evidence.platform_key.not_read set, which the baseline needs empty"]


@pytest.mark.parametrize("ident", [1, None, ["MB-1"], {"x": 1}, True])
def test_a_check_whose_id_is_not_text_is_not_a_check(ident):
    """Review RB-9: an id of another type neither counts nor breaks the judgement."""
    b = baseline_module()
    assert b.judge(meeting() + [dict(check("MB-1"), id=ident)])["state"] == "met"
    assert b.judge([dict(c, id=ident) if c["id"] == "MB-1" else c for c in meeting()])["missing"] == ["MB-1"]


def test_the_signed_note_says_what_baseline_1_is():
    b = baseline_module()
    note = b.judge(meeting())["note"]
    assert note.startswith("TGOS baseline 1 (D-215)") and "K-11" in note and "SPDM" in note and "Not an anti-cheat" in note


@pytest.mark.parametrize("checks", [None, {}, "checks", 1, [None, 1, "x", [], {"status": "pass"}]])
def test_what_is_not_a_list_of_checks_meets_nothing(checks):
    b = baseline_module()
    v = b.judge(checks)
    assert v["state"] == "not_met" and v["missing"] == [c for c, _, _ in V1]


def test_a_test_platform_key_fails_the_baseline_and_not_the_verdict():
    """SB-1 warns for a known test platform key (PKfail, D-117): the verdict takes it, the baseline does not."""
    b = baseline_module()
    v = b.judge([dict(c, status="warn") if c["id"] == "SB-1" else c for c in meeting()])
    assert v["missing"] == ["SB-1"]


def test_a_general_start_or_a_start_of_no_tgos_release_never_meets_baseline_1():
    b = baseline_module()
    general = [dict(c, status="warn") if c["id"] == "PM-1" else dict(c, status="n/a") if c["id"] in ("PM-2", "K-10")
               else c for c in meeting()]
    assert b.judge(general)["missing"] == ["PM-1", "PM-2", "K-10"]


def test_a_reason_shows_a_long_or_strange_value_short():
    b = baseline_module()
    v = b.judge([dict(c, status="x" * 500, basis="y" * 500) if c["id"] == "MB-1" else c for c in meeting()])
    assert len(v["reasons"]) == 1 and len(v["reasons"][0]) < 120 and "..." in v["reasons"][0]


def test_check_objects_are_judged_like_their_dicts():
    from tgos.policy.checks import Check
    b = baseline_module()
    assert b.judge([Check(**c) for c in meeting()]) == b.judge(meeting())


# === 4. tgos verify-result --require-baseline ==========================================================================
def test_a_result_that_meets_baseline_1_passes_the_requirement(tmp_path, capsys):
    code, out = run(capsys, write(tmp_path, result(meeting())), "--public-key", PUB, "--require-baseline", "1")
    assert code == 0 and "required: TGOS baseline 1 met" in out, out


def test_the_real_verifiers_result_passes_the_requirement(tmp_path, capsys):
    v, signed = appraise(tmp_path)
    path = tmp_path / "real.json"
    path.write_text(json.dumps(signed))
    code, out = run(capsys, str(path), "--public-key", v.public_key_b64, "--require-baseline", "1")
    assert code == 0, out


def test_a_result_without_the_baseline_is_refused(tmp_path, capsys):
    """A verifier older than 0.1.9 signs no baseline: the requirement cannot hold, whatever its checks say."""
    res = result(meeting())
    del res["verdicts"]["tgos_baseline_v1"]
    code, out = run(capsys, write(tmp_path, res), "--public-key", PUB, "--require-baseline", "1")
    assert code == 1 and "carries no TGOS baseline 1" in out, out


@pytest.mark.parametrize("state", ["not_met", "met_on_virtual_tpm", "MET", "", None])
def test_a_signed_state_other_than_met_is_refused(tmp_path, capsys, state):
    code, out = run(capsys, write(tmp_path, result(meeting(), baseline_state=state)), "--public-key", PUB,
                    "--require-baseline", "1")
    assert code == 1 and "TGOS baseline 1 is" in out, out


def test_a_verifier_that_signs_met_over_checks_that_do_not_meet_it_is_refused(tmp_path, capsys):
    checks = [dict(c, status="warn") if c["id"] == "IO-2" else c for c in meeting()]
    code, out = run(capsys, write(tmp_path, result(checks, baseline_state="met")), "--public-key", PUB,
                    "--require-baseline", "1")
    assert code == 1 and "its signed checks do not meet it: IO-2 is 'warn'" in out, out


MISSING = object()


@pytest.mark.parametrize("version", [2, 0, True, 1.0, "1", None, MISSING])
def test_a_signed_baseline_of_another_version_under_this_key_is_refused(tmp_path, capsys, version):
    """Review RB-7: true and 1.0 equal 1 in Python, and the version is an integer in JSON."""
    res = result(meeting())
    if version is MISSING:
        del res["verdicts"]["tgos_baseline_v1"]["version"]
    else:
        res["verdicts"]["tgos_baseline_v1"]["version"] = version
    code, out = run(capsys, write(tmp_path, res), "--public-key", PUB, "--require-baseline", "1")
    assert code == 1 and "names the version" in out, out


@pytest.mark.parametrize("trust", ["virtual", "untrusted", "", None, MISSING])
def test_the_requirement_needs_a_physical_tpm_whatever_the_baseline_says(tmp_path, capsys, trust):
    """Review RB-2: the honest verifier never signs met with another hardware_trust; the requirement asks anyway."""
    res = result(meeting())
    if trust is MISSING:
        del res["verdicts"]["hardware_trust"]
    else:
        res["verdicts"]["hardware_trust"] = trust
    code, out = run(capsys, write(tmp_path, res), "--public-key", PUB, "--require-baseline", "1")
    assert code == 1 and "needs 'physical'" in out, out


def test_a_verifier_that_signs_met_over_a_virtual_tpm_is_refused(tmp_path, capsys):
    """Review RB-3: the checks judged anew must give met itself, not met_on_virtual_tpm."""
    checks = [dict(c, status="warn") if c["id"] == "TPM-1" else c for c in meeting()]
    code, out = run(capsys, write(tmp_path, result(checks, baseline_state="met")), "--public-key", PUB,
                    "--require-baseline", "1")
    assert code == 1 and "its signed checks do not meet it" in out, out


def test_the_requirement_does_not_replace_the_pinned_key_or_the_signature(tmp_path, capsys):
    path = write(tmp_path, result(meeting()))
    assert run(capsys, path, "--require-baseline", "1")[0] == 5                               # nothing pinned
    forged = write(tmp_path, result(meeting()), Ed25519PrivateKey.generate(), "forged.json")
    assert run(capsys, forged, "--public-key", PUB, "--require-baseline", "1")[0] == 1       # another key


@pytest.mark.parametrize("value", ["", "0", "01", "2", "-1", "1.0", "v1", "one", " 1", "99999", "\u0661", "\uff11", "1\n"])
def test_a_baseline_this_tgos_does_not_know_is_unusable_input(tmp_path, capsys, value):
    code, out = run(capsys, write(tmp_path, result(meeting())), "--public-key", PUB, f"--require-baseline={value}")
    assert code == 2 and "--require-baseline" in out, out


def test_a_baseline_needs_the_tpms_word_on_its_key(tmp_path, capsys):
    """Baseline 1 asks for a physical TPM, and without the key proof (D-365) nothing shows that the key is in one."""
    path = write(tmp_path, result(meeting(), attestation_key={"proof": "missing"}))
    code, out = run(capsys, path, "--public-key", PUB, "--require-baseline", "1")
    assert code == 1 and "--require-baseline needs a key that the TPM certified, and attestation_key.proof is 'missing'" in out, out


def test_the_requirement_combines_with_the_others(tmp_path, capsys):
    checks = [dict(c, status="warn") if c["id"] == "SB-4" else c for c in meeting()]
    code, out = run(capsys, write(tmp_path, result(checks)), "--public-key", PUB, "--require-met", "--require-pass",
                    "K-10", "--require-baseline", "1")
    assert code == 1 and "TGOS baseline 1 is 'not_met'" in out and "SB-4" in out and "--require-met" not in out, out


# === 5. what tgos attest prints ========================================================================================
def test_tgos_attest_names_each_baseline_and_what_is_missing(tmp_path):
    _, signed = appraise(tmp_path, report=False)
    assert cli._baseline_lines(signed["result"]) == ["", "TGOS baseline 1: 'not_met' (missing: PM-2)"]
    _, signed = appraise(tmp_path, name="w")
    assert cli._baseline_lines(signed["result"]) == ["", "TGOS baseline 1: 'met'"]
    assert cli._baseline_lines({"verdicts": {"eac_linux_v2_platform_requirements": {"state": "met"}}}) == []
    odd = {"verdicts": {"tgos_baseline_v1": "x", "tgos_baseline_v9": {"version": 9, "state": "met",
                                                                       "missing": ["A" * 99, "\x1b]0;x\x07K-1"]}}}
    assert cli._baseline_lines(odd) == ["", "TGOS baseline None: None",
                                        "TGOS baseline 9: 'met' (missing: AAAAAAAAAAAA, ??0???K-1)"]   # RB-10: no ESC


def test_a_copy_of_the_result_is_judged_the_same(tmp_path):
    """judge() reads and never changes the checks."""
    b = baseline_module()
    _, signed = appraise(tmp_path)
    checks = signed["result"]["checks"]
    before = copy.deepcopy(checks)
    assert b.judge(checks)["state"] == "met" and checks == before


def test_tgos_attest_prints_the_baselines_and_keeps_the_verdicts_exit_code(tmp_path, monkeypatch, capsys):
    _, signed = appraise(tmp_path, report=False)              # the verdict met, baseline 1 not met
    signed = dict(signed, agent_check="authenticated", authenticated=True)
    monkeypatch.setattr(agent, "attest", lambda *a, **kw: signed)
    code = cli.main(["attest", "--verifier", "https://verifier.invalid"])
    out = capsys.readouterr().out
    assert "\nTGOS baseline 1: 'not_met' (missing: PM-2)\n" in out, out
    assert code == 0                                           # the EAC v2 verdict's exit code (met), as before
