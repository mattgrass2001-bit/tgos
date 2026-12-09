"""Offline regression tests for defects found by the M6 security suite (fast; collected by `pytest tests/`).

The suite itself (tests/system/securitysuite) needs the lab VMs and is run with lab/suite/run-suite.sh; these tests
pin the src/tgos fixes it motivated so they cannot silently regress.
"""
from __future__ import annotations

import base64
import copy
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tgos.policy.wellknown import WellKnownKeys
from tgos.tpm.ekcert import TrustStore
from tgos.verifier import service


def _signed(tmp_path: Path) -> tuple[dict, str]:
    v = service.Verifier(TrustStore(), WellKnownKeys.load(), tmp_path)
    result = {"format": "tgos-attestation-result/1", "verdicts": {"hardware_trust": "virtual",
              "eac_linux_v2_platform_requirements": {"state": "met_on_virtual_tpm"}}}
    signed = {"result": result, "signature": base64.b64encode(v.key.sign(service.canonical(result))).decode(),
              "verifier_public_key": v.public_key_b64, "signature_alg": "Ed25519(canonical-json)"}
    return signed, v.public_key_b64


def _resign(signed: dict) -> dict:
    forged = copy.deepcopy(signed)
    forged["result"]["verdicts"]["hardware_trust"] = "physical"
    k = Ed25519PrivateKey.generate()
    forged["signature"] = base64.b64encode(k.sign(service.canonical(forged["result"]))).decode()
    forged["verifier_public_key"] = base64.b64encode(
        k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    return forged


def test_genuine_result_verifies_with_and_without_pinned_key(tmp_path):
    signed, key = _signed(tmp_path)
    assert service.verify_result_signature(signed)
    assert service.verify_result_signature(signed, expected_public_key=key)
    assert service.verify_result_signature(signed, expected_public_key=base64.b64decode(key))


def test_edited_result_fails(tmp_path):
    signed, key = _signed(tmp_path)
    edited = json.loads(json.dumps(signed))
    edited["result"]["verdicts"]["hardware_trust"] = "physical"
    assert not service.verify_result_signature(edited)
    assert not service.verify_result_signature(edited, expected_public_key=key)


def test_resigned_forgery_is_rejected_only_with_a_pinned_key(tmp_path):
    """N-09h: an attacker re-signs an edited result with their own key and embeds that key."""
    signed, key = _signed(tmp_path)
    forged = _resign(signed)
    assert service.verify_result_signature(forged)                       # embedded key: integrity only
    assert not service.verify_result_signature(forged, expected_public_key=key)


def test_malformed_pinned_key_never_verifies(tmp_path):
    signed, _ = _signed(tmp_path)
    assert not service.verify_result_signature(signed, expected_public_key="not base64!!")


# --- measured facts from an unbound event log; unknown EAC checks ------------------------------------------------
VM = Path(__file__).resolve().parents[1] / "vectors" / "fc45-generic"
PROTECTED_ARGS = ("lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on "
                  "amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 tgos.mode=protected")


def _protected_case(log_bound: bool):
    from tgos.eventlog import tcg
    from tgos.policy import cmdline as kcmd
    from tgos.policy import measured
    from tgos.policy.checks import EvalContext, RuntimeState
    mb = measured.interpret(tcg.parse((VM / "eventlog.bin").read_bytes()))
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw + " " + PROTECTED_ARGS)
    mv = {n: (VM / "mok" / n).read_bytes() for n in ("MokListRT", "MokListXRT", "MokListTrustedRT")}
    ctx = EvalContext(mode="local", log_bound=log_bound, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)
    rt = RuntimeState(kernel_release="7.2.11-300.fc45.x86_64", lockdown="integrity", lsm=["lockdown", "yama", "bpf"],
                      sig_enforce=True, kexec_load_disabled=1, tainted=0, iommu_groups=6, iommu_domain_types=["DMA"] * 6,
                      dmar_or_ivrs_present=True, selinux="enforcing", ptrace_scope=2, unprivileged_bpf_disabled=1,
                      kptr_restrict=1, perf_event_paranoid=2, randomize_va_space=2, secure_boot_efivar=1,
                      setup_mode_efivar=0, tpm_present=True, tpm_version=2, eventlog_present=True,
                      virtualization="kvm", cpu_vendor="GenuineIntel", cpu_flags=["smep", "smap", "umip"])
    # Round 4 (D-009): locally a protected boot also reports its runtime enforcement; PM-2 counts in the verdict.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pm2_support import enforcement_ok
    for name, value in enforcement_ok(mb.kernel_cmdline.raw).items():
        setattr(rt, name, value)
    return mb, rt, ctx


def test_bound_protected_case_is_met():
    from tgos.policy.checks import eac_v2_verdict, evaluate
    mb, rt, ctx = _protected_case(log_bound=True)
    v = eac_v2_verdict(evaluate(mb, rt, WellKnownKeys.load(), ctx))
    # runtime virtualization=kvm: the local TPM is emulated, so the best local verdict is met_on_virtual_tpm (review agent-4)
    assert v["state"] == "met_on_virtual_tpm" and v["unverified"] == []


def test_measured_checks_are_unverified_when_the_log_is_not_bound():
    """N-09c: a self-consistent forged log must not yield 'pass (measured)' rows, only MB-1 fail + unknowns."""
    from tgos.policy.checks import FAIL, PASS, UNKNOWN, eac_v2_verdict, evaluate
    mb, rt, ctx = _protected_case(log_bound=False)
    checks = {c.id: c for c in evaluate(mb, rt, WellKnownKeys.load(), ctx)}
    assert checks["MB-1"].status == FAIL
    for i in ("MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-3", "K-4", "IO-1", "PM-1", "K-6"):
        assert checks[i].status == UNKNOWN and checks[i].detail.startswith("UNVERIFIED"), (i, checks[i].status)
    assert all(c.status != PASS for c in checks.values() if c.basis.startswith("measured"))
    assert checks["K-7"].status == PASS            # runtime-basis rows are left alone (they never claimed 'measured')
    v = eac_v2_verdict(list(checks.values()))
    assert v["state"] == "not_met" and "MB-1" in v["failing"] and "K-3" in v["unverified"]


def test_unknown_eac_check_never_yields_met():
    """K-5 is 'unknown' when the active LSM list is unreadable and lsm= is not on the measured command line."""
    from tgos.policy.checks import UNKNOWN, eac_v2_verdict, evaluate
    mb, rt, ctx = _protected_case(log_bound=True)
    rt.lsm = []
    checks = evaluate(mb, rt, WellKnownKeys.load(), ctx)
    assert {c.id: c for c in checks}["K-5"].status == UNKNOWN
    v = eac_v2_verdict(checks)
    assert v["state"] == "not_met" and v["failing"] == [] and v["unverified"] == ["K-5"]


def _without_intel_iommu(mode: str, vendor: str):
    from tgos.policy import cmdline as kcmd
    from tgos.policy.checks import eac_v2_verdict, evaluate
    mb, rt, ctx = _protected_case(log_bound=True)
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw.replace(" intel_iommu=on", ""))
    assert "intel_iommu" not in mb.kernel_cmdline.raw
    ctx.mode = mode
    if mode == "remote":
        ctx.tpm_trust, ctx.ek_ok, ctx.ak_bound, ctx.quote_ok = "virtual", True, True, True
    rt.cpu_vendor = vendor
    checks = evaluate(mb, rt, WellKnownKeys.load(), ctx)
    return {c.id: c for c in checks}["IO-1"], eac_v2_verdict(checks)


def test_remote_io1_does_not_trust_the_attester_reported_cpu_vendor():
    """N-09i: an Intel boot without intel_iommu=on whose attester claims an AMD CPU (and DMA-translated IOMMU groups)
    was appraised met_on_virtual_tpm. The measured requirement must not depend on attester-reported data."""
    for vendor in ("AuthenticAMD", "GenuineIntel", ""):
        io1, verdict = _without_intel_iommu("remote", vendor)
        assert io1.status == "fail" and "intel_iommu=on missing" in io1.detail, (vendor, io1.detail)
        assert verdict["state"] == "not_met" and "IO-1" in verdict["failing"]


def test_local_io1_on_amd_does_not_need_intel_iommu():
    """Local evaluation reads the vendor from the machine itself; an AMD system is not asked for intel_iommu=on."""
    io1, _ = _without_intel_iommu("local", "AuthenticAMD")
    assert io1.status == "pass", io1.detail
    io1, _ = _without_intel_iommu("local", "GenuineIntel")
    assert io1.status == "fail"


def _passthrough_case(mode: str, chassis: int):
    from tgos.policy import cmdline as kcmd
    from tgos.policy.checks import eac_v2_verdict, evaluate
    mb, rt, ctx = _protected_case(log_bound=True)
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw + " iommu.passthrough=1")
    rt.iommu_domain_types = ["identity"] * 6
    rt.chassis_type = chassis
    ctx.mode = mode
    if mode == "remote":
        ctx.tpm_trust, ctx.ek_ok, ctx.ak_bound, ctx.quote_ok = "virtual", True, True, True
    checks = evaluate(mb, rt, WellKnownKeys.load(), ctx)
    return {c.id: c for c in checks}["IO-1"], eac_v2_verdict(checks)


def test_remote_attester_cannot_claim_the_handheld_exemption():
    """N-09j: a measured iommu.passthrough=1 boot whose attester claimed a tablet chassis (0x1E) got IO-1 'n/a' and
    the verdict met_on_virtual_tpm. The SMBIOS chassis type is attester-reported and must not grant an exemption."""
    io1, verdict = _passthrough_case("remote", 0x1E)
    assert io1.status == "fail" and "handheld exemption not applied" in io1.detail, io1.detail
    assert verdict["state"] == "not_met" and "IO-1" in verdict["failing"]


def test_local_handheld_exemption_and_explicit_verifier_policy_still_work():
    io1, _ = _passthrough_case("local", 0x1E)          # the machine evaluating itself
    assert io1.status == "n/a"
    from tgos.policy import cmdline as kcmd
    from tgos.policy.checks import evaluate
    mb, rt, ctx = _protected_case(log_bound=True)
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw + " iommu.passthrough=1")
    ctx.mode, ctx.treat_as_handheld = "remote", True     # relying-party policy, not attester data
    ctx.tpm_trust, ctx.ek_ok, ctx.ak_bound, ctx.quote_ok = "virtual", True, True, True
    ctx.boot_seal = "ok"  # remote measured rows need a verified IMA boot_aggregate seal (review eventlog-1)
    assert {c.id: c for c in evaluate(mb, rt, WellKnownKeys.load(), ctx)}["IO-1"].status == "n/a"


def test_k3_detail_does_not_blame_secure_boot_for_an_overridden_lockdown():
    """N-04: 'lockdown=integrity ... lockdown=none' keeps the kernel at [integrity] (the kernel rejects 'none' as a
    malformed early option). Since review policy-10 K-3 evaluates the effective (highest valid) level like the kernel
    and passes; its detail names the ignored value and must not claim the lockdown came from Secure Boot."""
    from tgos.policy import cmdline as kcmd
    from tgos.policy.checks import PASS, evaluate
    mb, rt, ctx = _protected_case(log_bound=True)
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw + " lockdown=none")
    k3 = {c.id: c for c in evaluate(mb, rt, WellKnownKeys.load(), ctx)}["K-3"]
    assert k3.status == PASS and "effective lockdown=integrity" in k3.detail
    assert "Ignored by the kernel: lockdown=none" in k3.detail and "implicit" not in k3.detail
