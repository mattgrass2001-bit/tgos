"""Policy tests: genuine measured-boot data from the lab + controlled variations of it."""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from tgos.eventlog import tcg, uefi
from tgos.policy import cmdline as kcmd
from tgos.policy import measured
from tgos.policy.checks import FAIL, NA, PASS, WARN, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys
from pm2_support import enforcement_ok

VM = Path(__file__).parent / "vectors" / "fc45-generic"
WK = WellKnownKeys.load()

# Runtime facts exactly as probed on the stock Fedora 45 VM (evidence/E-005/fc45-generic-probe.txt)
STOCK_RUNTIME = RuntimeState(
    kernel_release="7.2.11-300.fc45.x86_64", lockdown="integrity",
    lsm="lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm".split(","), sig_enforce=True,
    kexec_load_disabled=0, tainted=0, iommu_groups=0, iommu_domain_types=[], dmar_or_ivrs_present=True,
    selinux="enforcing", ptrace_scope=1, unprivileged_bpf_disabled=2, kptr_restrict=0, perf_event_paranoid=2,
    randomize_va_space=2, secure_boot_efivar=1, setup_mode_efivar=0, tpm_present=True, tpm_version=2,
    eventlog_present=True, virtualization="kvm", cpu_vendor="GenuineIntel", cpu_flags=["smep", "smap", "umip"])

PROTECTED_ARGS = ("lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on "
                  "amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma "
                  "lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe tgos.mode=protected")


def mok_vars():
    d = VM / "mok"
    return {n: (d / n).read_bytes() for n in ("MokListRT", "MokListXRT", "MokListTrustedRT")}


def stock():
    mb = measured.interpret(tcg.parse((VM / "eventlog.bin").read_bytes()))
    mv = mok_vars()
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)
    return mb, ctx


def by_id(checks):
    return {c.id: c for c in checks}


def test_stock_fedora_fails_exactly_the_three_documented_gaps():
    mb, ctx = stock()
    checks = by_id(evaluate(mb, STOCK_RUNTIME, WK, ctx))
    for ok in ("MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "SB-4", "K-1", "K-2", "K-5", "K-7", "K-8", "CPU-1"):
        assert checks[ok].status == PASS, (ok, checks[ok].detail)
    assert checks["TPM-1"].status == WARN  # the probe ran in a KVM guest: emulated TPM
    for bad in ("K-3", "K-4", "IO-1"):
        assert checks[bad].status == FAIL, (bad, checks[bad].detail)
    assert "implicit" in checks["K-3"].detail
    verdict = eac_v2_verdict(list(checks.values()))
    assert verdict["state"] == "not_met" and set(verdict["failing"]) == {"K-3", "K-4", "IO-1"}


def test_authorities_are_named_from_the_wellknown_list():
    mb, ctx = stock()
    sb2 = by_id(evaluate(mb, STOCK_RUNTIME, WK, ctx))["SB-2"]
    assert "Microsoft Corporation UEFI CA 2011" in sb2.detail and "Fedora Secure Boot CA" in sb2.detail


def test_protected_mode_command_line_meets_eac_v2_requirements():
    mb, ctx = stock()
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw + " " + PROTECTED_ARGS)
    rt = copy.deepcopy(STOCK_RUNTIME)
    rt.kexec_load_disabled, rt.iommu_groups, rt.iommu_domain_types = 1, 6, ["DMA-FQ"] * 6
    rt.ptrace_scope, rt.kptr_restrict, rt.perf_event_paranoid = 2, 1, 3
    for name, value in enforcement_ok(mb.kernel_cmdline.raw).items():   # D-009: PM-2 counts, locally from these facts
        setattr(rt, name, value)
    checks = evaluate(mb, rt, WK, ctx)
    c = by_id(checks)
    assert all(c[i].status == PASS for i in ("K-3", "K-4", "IO-1", "IO-2", "PM-1", "PM-2", "K-6", "K-9")), [(i, c[i].detail) for i in c]
    assert eac_v2_verdict(checks)["state"] == "met_on_virtual_tpm"  # local, in a VM: never a plain "met"
    rt_bare = copy.deepcopy(rt)
    rt_bare.virtualization = "none"
    assert eac_v2_verdict(evaluate(mb, rt_bare, WK, ctx))["state"] == "met"  # bare metal, local measurements


def test_lockdown_none_appended_is_ignored_like_the_kernel_does():
    """Review policy-10: lockdown_param() rejects 'none' and lock_kernel_down() never lowers the level, so the kernel
    stays at [integrity] (observed in the lab, M6 N-04). K-3 follows the kernel (it used to fail on the last value);
    K-6 still reports the ineffective token - since round 4 (D-009: K-6 counts in the verdict) as a WARN that does
    not count, because the kernel ignores it and K-3 judges the effective level."""
    mb, ctx = stock()
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw + " " + PROTECTED_ARGS + " lockdown=none")
    c = by_id(evaluate(mb, STOCK_RUNTIME, WK, ctx))
    assert c["K-3"].status == PASS and "Ignored by the kernel: lockdown=none" in c["K-3"].detail
    assert c["K-6"].status == WARN and "lockdown=none" in c["K-6"].detail and "not counted" in c["K-6"].detail
    assert c["K-6"].evidence["counted"] == [] and len(c["K-6"].evidence["not_counted"]) == 1


def test_dangerous_parameters_are_flagged():
    cmd = kcmd.parse("root=/dev/sda iommu=pt nokaslr memmap=1G$4G intel_iommu=on,off init=/bin/sh")
    found = " ".join(kcmd.dangerous_params(cmd))
    for p in ("iommu=pt", "nokaslr", "memmap", "intel_iommu", "init="):
        assert p in found


def _rogue_cert_der() -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "my own MOK")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now).not_valid_after(now + dt.timedelta(days=1)).sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.DER)


def _siglist(der: bytes) -> bytes:
    import struct
    owner = uefi.guid_bytes("605dab50-e046-4300-abb6-3dd810dd8b23")
    sig_size = 16 + len(der)
    return uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + sig_size, 0, sig_size) + owner + der


def test_rogue_mok_enrolled_and_measured_fails():
    mb, ctx = stock()
    rogue_list = ctx.mok_variables["MokListRT"] + _siglist(_rogue_cert_der())
    mb.mok_event_digests["MokList"] = hashlib.sha256(rogue_list).hexdigest()  # what shim would have measured
    mv = dict(ctx.mok_variables, MokListRT=rogue_list)
    ctx2 = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)
    sb3 = by_id(evaluate(mb, STOCK_RUNTIME, WK, ctx2))["SB-3"]
    assert sb3.status == FAIL and "my own MOK" in sb3.evidence["not_well_known"][0]


def test_mok_list_substitution_is_detected():
    mb, ctx = stock()
    mv = dict(ctx.mok_variables, MokListRT=ctx.mok_variables["MokListRT"][:-1] + b"\x00")
    binding = measured.bind_mok_variables(mb, mv)
    assert binding["MokList"] == "mismatch"
    ctx2 = EvalContext(mode="local", log_bound=True, mok_binding=binding, mok_variables=mv)
    assert by_id(evaluate(mb, STOCK_RUNTIME, WK, ctx2))["SB-3"].status == FAIL


def test_secure_boot_off_fails():
    mb, ctx = stock()
    mb.secure_boot = False
    c = by_id(evaluate(mb, STOCK_RUNTIME, WK, ctx))
    assert c["SB-1"].status == FAIL and c["K-1"].status == FAIL


def test_handheld_iommu_not_applicable():
    mb, ctx = stock()
    rt = copy.deepcopy(STOCK_RUNTIME)
    rt.chassis_type = 0x0B
    assert by_id(evaluate(mb, rt, WK, ctx))["IO-1"].status == NA


def test_remote_virtual_tpm_is_never_reported_as_full_pass():
    mb, ctx = stock()
    mb.kernel_cmdline = kcmd.parse(mb.kernel_cmdline.raw + " " + PROTECTED_ARGS)
    rt = copy.deepcopy(STOCK_RUNTIME)
    rt.kexec_load_disabled, rt.iommu_groups, rt.iommu_domain_types = 1, 6, ["DMA"] * 6
    ctx.mode, ctx.ek_ok, ctx.ak_bound, ctx.quote_ok, ctx.tpm_trust = "remote", True, True, True, "virtual"
    ctx.boot_seal = "ok"  # a remote appraisal can only pass with a verified IMA boot_aggregate seal (eventlog-1)
    checks = evaluate(mb, rt, WK, ctx)
    assert by_id(checks)["TPM-1"].status == WARN
    assert eac_v2_verdict(checks)["state"] == "met_on_virtual_tpm"
