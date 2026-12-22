"""Policy honesty, round 3: each check says what it proved and on which basis (review verifier-1, verifier-5, policy-3).

Genuine data: tests/vectors/fc45-generic (Fedora 45, shim -> GRUB, OVMF Secure Boot, swtpm vTPM) and fc45-uki. Protected
boots are built from the genuine GRUB vector the way tests/test_ima_seal.py and the round-2 prover build them (GRUB's two
PCR 8 measurements redone with recomputed digests, IMA boot_aggregate and PCR 10 consistent with the log), and the
end-to-end tests drive the REAL Verifier with a simulated TPM whose EK chains to a VIRTUAL test anchor.

Sources checked for the behaviour relied on here (2026-12-03):
  * Microsoft "Kernel DMA Protection for OEMs": on every boot where VT-d/AMD-Vi or Kernel DMA Protection is disabled or
    lowered, firmware MUST extend EV_EFI_ACTION "DMA Protection Disabled" into PCR 7. TCG PFP 1.06 r52 defines no DMA
    event (Table 30 lists every EV_EFI_ACTION string; PCR 7 otherwise carries Secure Boot variables/authorities,
    "UEFI Debug Mode" and SPDM device events).
  * lib/kstrtox.c kstrtobool(): 'o[nNfF]' since v4.6 (a81a5a17d44b), 't'/'f' since v5.19 (0d6ea3ac94ca), 'e'/'d' since
    v6.16 (ae5b3500856f). drivers/iommu/iommu.c: iommu.passthrough and iommu.strict are early_params read with
    kstrtobool(); init/main.c do_early_param() only warns when a handler rejects a value.
  * security/lsm_init.c lsm_order_parse(): names in lsm= that are not built in are skipped silently.
  * security/yama/yama_lsm.c: scope 1 honours PR_SET_PTRACER exceptions, scope 2 requires CAP_SYS_PTRACE for every attach.
"""
from __future__ import annotations

import pytest

import test_cmdline_semantics as cs          # genuine GRUB vector with GRUB's PCR 8 measurements redone for any argv
import test_ima_seal as seal                 # real Verifier + simulated TPM (virtual EK anchor), log surgery helpers
import test_round4c as r4c                    # _tsv, _reviewed_or_judged, counted, PROTECTED, GENERAL (no import cycle: it does not import this file)
from test_ima_seal import harness            # noqa: F401  (module fixture: SimTPM + Verifier)
from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import cmdline as kcmd
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, UNKNOWN, WARN, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys
from pm2_support import enforcement_ok

WK = WellKnownKeys.load()
DMA = b"DMA Protection Disabled"
PROTECTED_ARGV = cs.STOCK_ARGV + cs.PROTECTED


# --- helpers ---------------------------------------------------------------------------------------------------------
def with_pcr7_action(log_bytes: bytes, data: bytes, payload: bytes | None = None, etype: int = tcg.EV_EFI_ACTION) -> bytes:
    """Insert a PCR 7 event just before the PCR 7 separator, where firmware measures it (before enabling DMA)."""
    sep = next(e.index for e in tcg.parse(log_bytes).by_pcr(7) if e.type == tcg.EV_SEPARATOR)
    return seal.rewrite(log_bytes, insert_before={sep: seal.tcg_event(7, etype, data, payload)})


def booted(log_bytes: bytes) -> tuple[bytes, dict[int, bytes]]:
    """The IMA list and TPM PCRs of a platform that really booted `log_bytes` (boot_aggregate consistent)."""
    ima_bytes = seal.ima_with_boot_aggregate(seal.raw_ima("fc45-generic"), seal.aggregate(log_bytes))
    pcrs = seal.quoted_pcrs("fc45-generic")
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return ima_bytes, pcrs


def evaluate_log(log_bytes: bytes, mode: str = "remote", trust: str = "physical", **runtime):
    """Appraise a (digest-consistent) log like the verifier after quote, replay and seal verified."""
    log = tcg.parse(log_bytes)
    mb = measured.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS))
    common = dict(log_bound=True, mok_binding=measured.bind_mok_variables(mb, cs.MOK), mok_variables=cs.MOK,
                  boot_seal="ok")
    ctx = (EvalContext(mode="remote", tpm_trust=trust, ek_ok=True, ak_bound=True, quote_ok=True, **common)
           if mode == "remote" else EvalContext(mode="local", **common))
    # D-009: locally an honest protected boot also reports its runtime enforcement (PM-2 counts in the verdict).
    facts = enforcement_ok(mb.kernel_cmdline.raw) if mode == "local" and mb.kernel_cmdline is not None else {}
    checks = evaluate(mb, RuntimeState(**dict(cs.CLEAN_RUNTIME, **dict(facts, **runtime))), WK, ctx)
    return mb, {c.id: c for c in checks}, eac_v2_verdict(checks)


def with_value(argv: list[str], token: str, replacement: str | None) -> list[str]:
    out = [a for a in argv if a != token]
    return out + ([replacement] if replacement is not None else [])


# === 1. verifier-1 (D): firmware 'DMA Protection Disabled' fails IO-1 ==============================================
@pytest.mark.parametrize("mode", ["remote", "local"])
@pytest.mark.parametrize("data, payload", [(DMA, None), (DMA + b"\x00", None), (DMA + b"\x00", DMA)],
                         ids=["no-nul", "nul-hashed", "nul-logged-only"])
def test_firmware_dma_protection_disabled_event_fails_io1(mode, data, payload):
    """The attester's runtime claims DMAR + 6 translated IOMMU groups (CLEAN_RUNTIME); the measured PCR 7 statement of
    the firmware wins. Before round 3 this was a note only: IO-1 PASS, verdict met (exp7, v1_io1 D)."""
    log_bytes = with_pcr7_action(cs.log_for(PROTECTED_ARGV), data, payload)
    mb, c, v = evaluate_log(log_bytes, mode)
    assert tcg.check_all(tcg.parse(log_bytes)) == [] and mb.anomalies == [] and mb.pcr7_unexplained == []
    io1 = c["IO-1"]
    assert io1.status == FAIL and io1.basis == "measured", (io1.status, io1.basis, io1.detail)
    assert "[measured] the firmware measured 'DMA Protection Disabled' into PCR 7" in io1.detail
    assert io1.evidence["firmware_dma_protection_disabled"] is True
    assert v["state"] == "not_met" and v["failing"] == ["IO-1"], v
    _, c, v = evaluate_log(cs.log_for(PROTECTED_ARGV), mode)        # control: the same boot without the event
    assert c["IO-1"].status == PASS and v["state"] == "met"


def test_dma_event_fails_io1_without_a_measured_command_line():
    """shim -> UKI boot (no PCR 8 command line) whose firmware disabled DMA protection: IO-1 is emitted and fails."""
    log_bytes = with_pcr7_action(seal.raw_log("fc45-uki"), DMA)
    _, c, v = evaluate_log(log_bytes, "remote", iommu_groups=None)
    assert c["IO-1"].status == FAIL and "DMA Protection Disabled" in c["IO-1"].detail and v["state"] == "not_met"


@pytest.mark.parametrize("label, etype", [
    (b"UEFI Debug Mode", tcg.EV_EFI_ACTION),            # other known action text, digest of the DMA string
    (b"DMA Protection Enabled", tcg.EV_EFI_ACTION),     # unknown action text
    (DMA, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG),            # event type relabelled
    (DMA, tcg.EV_EFI_VARIABLE_AUTHORITY),
])
def test_relabelling_the_dma_event_does_not_hide_it(label, etype):
    """Root rewrites the uploaded log so that the firmware's DMA event reads as something else: the digest stays (it is
    in PCR 7), so the relabelled event is unbound or unexplained and the boot cannot pass."""
    log_bytes = with_pcr7_action(cs.log_for(PROTECTED_ARGV), label, DMA, etype)
    for mode in ("remote", "local"):
        mb, c, v = evaluate_log(log_bytes, mode)
        assert v["state"] == "not_met" and (mb.unbound_events or mb.pcr7_unexplained or mb.anomalies), (mode, v)


@pytest.mark.parametrize("hide", ["drop", "no-action"])
def test_e2e_dropping_the_dma_event_breaks_the_quote(harness, hide):
    """End to end: the TPM's PCR 7 contains the firmware's DMA event; the attester uploads a log without it (dropped, or
    retyped EV_NO_ACTION, which is never extended). The replay no longer matches the quote: MB-1 fails."""
    real = with_pcr7_action(seal.protected_boot()[0], DMA)
    ima_bytes, pcrs = booted(real)
    idx = next(e.index for e in tcg.parse(real).by_pcr(7) if e.type == tcg.EV_EFI_ACTION and e.text() == DMA.decode())
    forged = seal.rewrite(real, {idx: None if hide == "drop" else seal.tcg_event(7, tcg.EV_NO_ACTION, DMA)})
    body = seal.protected_boot()[3]
    res = seal.appraise(harness, "fc45-generic", forged, pcrs, ima_bytes, runtime=seal.protected_runtime(body))
    c = seal.by_id(res)
    assert not res["quote"]["ok"] and c["MB-1"]["status"] == FAIL and seal.state(res) == "not_met"


def test_e2e_real_verifier_dma_event_and_control(harness):
    """exp7 / v1_io1 D through the real Verifier: genuine-vector protected boot, sealed, attester claiming DMAR and six
    translated groups. With the firmware event: not_met on IO-1 alone. Without it: met_on_virtual_tpm."""
    log_bytes, _, _, body = seal.protected_boot()
    dma_log = with_pcr7_action(log_bytes, DMA)
    ima_bytes, pcrs = booted(dma_log)
    res = seal.appraise(harness, "fc45-generic", dma_log, pcrs, ima_bytes, runtime=seal.protected_runtime(body))
    c = seal.by_id(res)
    assert res["boot"]["boot_seal"]["state"] == "ok" and res["quote"]["ok"]
    assert c["IO-1"]["status"] == FAIL and c["IO-1"]["basis"] == "measured" and "DMA Protection Disabled" in c["IO-1"]["detail"]
    assert res["verdicts"]["eac_linux_v2_platform_requirements"]["failing"] == ["IO-1"] and seal.state(res) == "not_met"
    ima_bytes, pcrs = booted(log_bytes)
    res = seal.appraise(harness, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=seal.protected_runtime(body))
    assert seal.state(res) == "met_on_virtual_tpm" and seal.by_id(res)["IO-1"]["status"] == PASS


# === 2. verifier-1: the remote IO-1 basis is honest; runtime facts only add failures ==============================
def test_remote_io1_pass_names_its_basis():
    _, c, v = cs.appraise(PROTECTED_ARGV, "remote")
    io1 = c["IO-1"]
    assert io1.status == PASS and io1.basis == "measured+attester-reported", (io1.basis, io1.detail)
    assert io1.detail.startswith("Measured (TPM-bound): the kernel command line requests DMA remapping")
    assert "attester-reported and not TPM-bound (it can only add failures): 6 IOMMU groups" in io1.detail
    assert "Not provable remotely: that the hardware IOMMU is active" in io1.detail
    assert io1.evidence["hardware_state_basis"] == "attester-reported" and v["state"] == "met"


def test_remote_io1_without_runtime_facts_passes_on_the_measured_request_and_says_so():
    """vfy_agent v1 (3): runtime IOMMU fields omitted. Decision: still a pass (the measured request is all a quote can
    prove; forged fields would pass too), but never 'IOMMU active: None groups'."""
    _, c, v = cs.appraise(PROTECTED_ARGV, "remote", iommu_groups=None, iommu_domain_types=[], dmar_or_ivrs_present=None)
    io1 = c["IO-1"]
    assert io1.status == PASS and io1.basis == "measured+attester-reported" and v["state"] == "met"
    assert "IOMMU groups not reported, DMAR/IVRS presence not reported" in io1.detail
    assert "IOMMU active" not in io1.detail and "None groups" not in io1.detail


@pytest.mark.parametrize("runtime, why", [
    (dict(iommu_groups=0, iommu_domain_types=[]), "no IOMMU groups: DMA remapping inactive"),
    (dict(iommu_domain_types=["identity"] + ["DMA"] * 5), "1 IOMMU groups in identity"),
    (dict(dmar_or_ivrs_present=False), "firmware exposes no DMAR/IVRS table"),
])
def test_attester_reported_iommu_state_can_only_add_failures(runtime, why):
    _, c, v = cs.appraise(PROTECTED_ARGV, "remote", **runtime)
    io1 = c["IO-1"]
    assert io1.status == FAIL and io1.basis == "runtime" and f"[attester-reported, not TPM-bound] {why}" in io1.detail
    assert v["state"] == "not_met"
    _, c, _ = cs.appraise(PROTECTED_ARGV, "local", **runtime)
    assert c["IO-1"].status == FAIL and f"[runtime] {why}" in c["IO-1"].detail


def test_local_io1_pass_basis_is_measured_plus_runtime():
    _, c, _ = cs.appraise(PROTECTED_ARGV, "local")
    assert c["IO-1"].status == PASS and c["IO-1"].basis == "measured+runtime"
    assert "IOMMU state reported by this machine's running kernel: 6 IOMMU groups" in c["IO-1"].detail


def test_malformed_attester_iommu_values_do_not_crash_the_verifier():
    _, c, v = cs.appraise(PROTECTED_ARGV, "remote", iommu_domain_types=7, dmar_or_ivrs_present=["x"])
    assert c["IO-1"].status == PASS and "DMAR/IVRS value unrecognised" in c["IO-1"].detail


# === 3. verifier-5 residual: K-5 proves the request; VIRT-1 always emitted remotely ================================
def test_k5_remote_pass_says_the_measured_lsm_is_only_the_request():
    _, c, _ = cs.appraise(PROTECTED_ARGV, "remote")
    k5 = c["K-5"]
    assert k5.status == PASS and k5.basis == "measured+attester-reported", (k5.basis, k5.detail)
    for s in ("requests bpf", "attester-reported, not TPM-bound", "not proof that this kernel was built with "
              "CONFIG_BPF_LSM", "proves the request only", "threat-model R14"):
        assert s in k5.detail, (s, k5.detail)
    _, c, _ = cs.appraise(PROTECTED_ARGV, "local")
    assert c["K-5"].basis == "measured+runtime" and "running kernel confirms the BPF LSM is active" in c["K-5"].detail


def test_k5_attester_report_can_only_add_a_failure():
    """v5 K5-c: measured lsm=...,bpf on a kernel without CONFIG_BPF_LSM. An honest attester reports no bpf: FAIL. A
    lying one is labelled for what it is (previous test); one that reports nothing gets UNKNOWN."""
    _, c, v = cs.appraise(PROTECTED_ARGV, "remote", lsm=["lockdown", "capability", "yama", "selinux", "landlock"])
    assert c["K-5"].status == FAIL and c["K-5"].basis == "runtime" and "CONFIG_BPF_LSM" in c["K-5"].detail
    assert v["state"] == "not_met"
    _, c, v = cs.appraise(PROTECTED_ARGV, "remote", lsm=[])
    assert c["K-5"].status == UNKNOWN and "whether the kernel enabled it is unknown" in c["K-5"].detail
    assert v["state"] == "not_met" and "K-5" in v["unverified"]


def test_k5_attester_lsm_report_must_be_a_list():
    """Attester JSON is untyped: a string 'lockdown,bpf' used to satisfy `'bpf' in rt.lsm` as a substring."""
    _, c, _ = cs.appraise(PROTECTED_ARGV, "remote", lsm="lockdown,capability,yama,bpf")
    assert c["K-5"].status == UNKNOWN and "not reported" in c["K-5"].detail


def test_k5_ignores_lsm_on_a_malformed_command_line():
    """A malformed measured line has no certain kernel view (policy-1): its lsm= may not pass K-5 remotely."""
    log = tcg.parse(cs.log_for(PROTECTED_ARGV + ["tgos.note=\xff"]))
    mb = measured.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS))
    assert mb.kernel_cmdline.malformed
    ctx = EvalContext(mode="remote", tpm_trust="physical", ek_ok=True, ak_bound=True, quote_ok=True, log_bound=True,
                      mok_binding=measured.bind_mok_variables(mb, cs.MOK), mok_variables=cs.MOK, boot_seal="ok")
    k5 = {c.id: c for c in evaluate(mb, RuntimeState(**cs.CLEAN_RUNTIME), WK, ctx)}["K-5"]
    assert k5.status == UNKNOWN and "malformed" in k5.detail


@pytest.mark.parametrize("trust, virt, status, basis, text", [
    ("virtual", "none", WARN, "tpm", "contradicted by the virtual TPM"),       # the attester lies: the EK chain wins
    ("virtual", "kvm", WARN, "tpm", "VIRTUAL TPM"),
    ("physical", "kvm", WARN, "runtime", "Running under kvm (attester-reported, not TPM-bound"),
    ("physical", "none", UNKNOWN, "runtime", "not proof of bare metal"),     # a claim, never proven absence
    ("physical", "", UNKNOWN, "runtime", "virtualization 'not reported'"),
    ("physical", "unknown", UNKNOWN, "runtime", "virtualization 'unknown'"),
])
def test_virt1_is_always_emitted_in_remote_attestation(trust, virt, status, basis, text):
    _, c, _ = evaluate_log(cs.log_for(PROTECTED_ARGV), "remote", trust=trust, virtualization=virt)
    assert "VIRT-1" in c, "VIRT-1 missing"
    v1 = c["VIRT-1"]
    assert v1.status == status and v1.basis == basis and text in v1.detail, (v1.status, v1.basis, v1.detail)
    if trust == "virtual":
        assert v1.detail.startswith("VIRTUAL TPM") and v1.evidence["virtual_tpm"] is True


def test_virt1_local_contract_is_unchanged():
    """Locally the row still appears only when the running system reports virtualization: the dashboard
    (dashboard/model.py build_platform) treats any VIRT-1 row as a virtual platform."""
    assert "VIRT-1" not in cs.appraise(PROTECTED_ARGV, "local")[1]
    v1 = cs.appraise(PROTECTED_ARGV, "local", virtualization="kvm")[1]["VIRT-1"]
    assert v1.status == WARN and v1.detail.startswith("Running under kvm.")


def test_e2e_virtual_tpm_is_disclosed_whatever_the_attester_says(harness):
    log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
    rt = dict(seal.protected_runtime(body), virtualization="none")
    res = seal.appraise(harness, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=rt)
    c = seal.by_id(res)
    assert res["verdicts"]["hardware_trust"] == "virtual" and seal.state(res) == "met_on_virtual_tpm"
    assert c["VIRT-1"]["status"] == WARN and c["VIRT-1"]["detail"].startswith("VIRTUAL TPM")
    assert "VIRTUAL" in c["TPM-1"]["detail"] and c["TPM-1"]["status"] == WARN


# === 4. policy-3 follow-up: kstrtobool spellings of iommu.passthrough / iommu.strict =============================
PASSTHROUGH_OFF = ["0", "n", "N", "no", "No", "NO", "off", "Off", "OFF", "oFf"]
STRICT_ON = ["1", "y", "Y", "yes", "Yes", "YES", "on", "On", "ON"]


@pytest.mark.parametrize("value", PASSTHROUGH_OFF)
def test_iommu_passthrough_accepts_every_word_the_kernel_reads_as_false(value):
    argv = with_value(PROTECTED_ARGV, "iommu.passthrough=0", f"iommu.passthrough={value}")
    for mode in ("remote", "local"):
        _, c, v = cs.appraise(argv, mode)
        assert c["IO-1"].status == PASS and v["state"] == "met", (mode, value, c["IO-1"].detail)
    assert kcmd.passthrough_disabled(kcmd.parse("(hd0)/vmlinuz " + " ".join(argv[1:])))


@pytest.mark.parametrize("value", STRICT_ON)
def test_iommu_strict_accepts_every_word_the_kernel_reads_as_true(value):
    argv = with_value(PROTECTED_ARGV, "iommu.strict=1", f"iommu.strict={value}")
    for mode in ("remote", "local"):
        _, c, v = cs.appraise(argv, mode)
        assert c["IO-1"].status == PASS and c["IO-2"].status == PASS and v["state"] == "met", (mode, value)


@pytest.mark.parametrize("value", [
    "false", "False", "f", "F", "disable", "disabled", "d", "D",      # version-dependent (v5.19 / v6.16)
    "0x", "0x1", "00", "01", "0,1", "off,pt", "no,pt", "nope", "nonsense", "of", "o", "",   # malformed
    "1", "on", "y", "yes", "true", "enable",                            # passthrough ON
])
def test_iommu_passthrough_rejects_ambiguous_or_malformed_values(value):
    argv = with_value(PROTECTED_ARGV, "iommu.passthrough=0", f"iommu.passthrough={value}")
    _, c, v = cs.appraise(argv)
    assert c["IO-1"].status == FAIL and "IOMMU parameters other than" in c["IO-1"].detail and v["state"] == "not_met"
    assert cs.appraise(argv, "local")[1]["IO-1"].status == FAIL


@pytest.mark.parametrize("value", ["true", "t", "T", "enable", "enabled", "e", "1,0", "10", "yes,no", "on,off", "",
                                   "o", "0", "off", "n", "false"])
def test_iommu_strict_rejects_ambiguous_malformed_or_lazy_values(value):
    argv = with_value(PROTECTED_ARGV, "iommu.strict=1", f"iommu.strict={value}")
    _, c, v = cs.appraise(argv)
    assert c["IO-1"].status == FAIL and v["state"] == "not_met", (value, c["IO-1"].detail)


def test_bare_iommu_booleans_are_rejected():
    for token, name in (("iommu.passthrough=0", "iommu.passthrough"), ("iommu.strict=1", "iommu.strict")):
        _, c, _ = cs.appraise(with_value(PROTECTED_ARGV, token, name))
        assert c["IO-1"].status == FAIL


def test_bool_words_read_the_same_on_every_kernel_version():
    for word, value in kcmd.BOOL_WORDS.items():
        for spelled in {word, word.upper(), word.capitalize()}:
            assert kcmd.bool_word(spelled) is value
            assert kcmd.kstrtobool(spelled) is value and kcmd.kstrtobool(spelled, portable=True) is value
    for v in ("true", "False", "t", "F", "enabled", "Disable", "e", "D"):     # newer kernels only
        assert kcmd.kstrtobool(v) is not None and kcmd.kstrtobool(v, portable=True) is None and kcmd.bool_word(v) is None


@pytest.mark.parametrize("values, status, text", [
    (["true"], WARN, "unproven"),                    # ignored before v5.19: the build default (often lazy) stays
    (["1", "false"], WARN, "unproven"),              # strict before v5.19, lazy since
    (["false", "1"], PASS, "strict"),                # the last value every kernel accepts is 1
    (["1", "bogus"], PASS, "strict"),                # rejected by every kernel: the previous value stays
    (["0"], WARN, "lazy or kernel default"),
])
def test_io2_version_dependent_values_leave_strict_mode_unproven(values, status, text):
    argv = [a for a in cs.without("tgos.mode") if a != "iommu.strict=1"] + [f"iommu.strict={v}" for v in values]
    io2 = cs.appraise(cs.STOCK_ARGV + argv)[1]["IO-2"]
    assert io2.status == status and text in io2.detail, (values, io2.detail)


def test_k2_does_not_count_version_dependent_sig_enforce_values():
    argv = cs.STOCK_ARGV + [a for a in cs.without("lockdown") if not a.startswith("module.sig_enforce")]
    _, c, _ = cs.appraise(argv + ["module.sig_enforce=true"])
    assert c["K-2"].status == FAIL and "Not counted: module.sig_enforce=true" in c["K-2"].detail
    assert "only on kernels new enough" in c["K-6"].detail


# === 5. K-9: ptrace_scope 1 is the protected setting (D-006) =====================================================
def test_k9_passes_at_ptrace_scope_1_and_says_why_2_is_not_required():
    _, c, _ = cs.appraise(PROTECTED_ARGV, "local")
    k9 = c["K-9"]
    assert k9.status == PASS, k9.detail
    for s in ("ptrace_scope=1", "Scope 2 (CAP_SYS_PTRACE for every attach) is not required", "PR_SET_PTRACER",
              "D-006", "sysctl.kernel.yama.ptrace_scope=1", "Running values (runtime)"):
        assert s in k9.detail, (s, k9.detail)
    # runtime facts never pass remotely (round 4: with every K-9 value reported; an older agent's report lacks
    # dmesg_restrict, which K-9 now names as not reported)
    k9 = cs.appraise(PROTECTED_ARGV, "remote", dmesg_restrict=1, ldisc_autoload=0)[1]["K-9"]
    assert k9.status == UNKNOWN and "attester-reported" in k9.detail
    k9 = cs.appraise(PROTECTED_ARGV, "remote")[1]["K-9"]
    assert k9.status == WARN and "dmesg_restrict not reported" in k9.detail
    # K-9 asks for scope >= 1 ...
    no_measured_scope = [a for a in PROTECTED_ARGV if not a.startswith("sysctl.kernel.yama.ptrace_scope")]
    assert cs.appraise(no_measured_scope, "local", ptrace_scope=2)[1]["K-9"].status == PASS
    # ... but a running value other than the measured one is drift (IMG-2), even a stricter one
    k9 = cs.appraise(PROTECTED_ARGV, "local", ptrace_scope=2)[1]["K-9"]
    assert k9.status == WARN and "sysctl.kernel.yama.ptrace_scope: measured 1, running 2" in k9.detail, k9.detail


def test_k9_never_claims_values_it_was_not_given():
    k9 = cs.appraise(PROTECTED_ARGV, "local", unprivileged_bpf_disabled=None, perf_event_paranoid="2")[1]["K-9"]
    assert k9.status == WARN and "unprivileged_bpf_disabled not reported" in k9.detail
    assert "perf_event_paranoid not reported" in k9.detail and "unprivileged BPF off" not in k9.detail
    k9 = cs.appraise(PROTECTED_ARGV, "local", ptrace_scope=0)[1]["K-9"]
    assert k9.status == WARN and "ptrace_scope=0" in k9.detail and "Scope 2" not in k9.detail


# === 6. genuine vectors keep their verdicts ======================================================================
@pytest.mark.parametrize("vm", seal.VMS)
def test_e2e_genuine_vectors_stay_not_met_and_disclose_the_virtual_tpm(harness, vm):
    rt = {"virtualization": "none"}                      # even a false bare-metal claim cannot hide the vTPM
    res = seal.appraise(harness, vm, seal.raw_log(vm), seal.quoted_pcrs(vm), seal.raw_ima(vm), runtime=rt)
    c = seal.by_id(res)
    assert res["boot"]["boot_seal"]["state"] == "ok" and seal.state(res) == "not_met"
    assert c["VIRT-1"]["status"] == WARN and c["VIRT-1"]["basis"] == "tpm"
    if vm == "fc45-generic":                               # stock general boot: the documented IOMMU gap
        assert c["IO-1"]["status"] == FAIL and c["IO-1"]["basis"] == "measured"


def test_e2e_protected_boot_is_met_on_virtual_tpm_with_honest_bases(harness):
    log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
    res = seal.appraise(harness, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=seal.protected_runtime(body))
    c = seal.by_id(res)
    assert seal.state(res) == "met_on_virtual_tpm", [(x["id"], x["status"]) for x in res["checks"]]
    assert c["IO-1"]["basis"] == c["K-5"]["basis"] == "measured+attester-reported"
    assert c["VIRT-1"]["status"] == WARN and c["TPM-1"]["status"] == WARN


def _tgos_runtime(vm: str) -> dict:
    """What the lead captured on the TGOS VM (runtime.txt: kernel, /proc/cmdline, lockdown, LSMs) - nothing else."""
    lines = (seal.VEC / vm / "runtime.txt").read_text().splitlines()
    return {"kernel_release": lines[0], "proc_cmdline": lines[1], "lsm": lines[3].split(","),
            "lockdown": next((w.strip("[]") for w in lines[2].split() if w.startswith("[")), None)}


@pytest.mark.parametrize("vm, expected", [("tgos-dev-protected", "met_on_virtual_tpm"), ("tgos-dev-general", "not_met"),
                                          ("tgos-0.1.8-protected", "met_on_virtual_tpm"), ("tgos-0.1.8-general", "not_met")])
def test_e2e_genuine_tgos_image_vectors_keep_their_verdicts(harness, vm, expected):
    """The real TGOS/Bazzite image (shim 16.1-7 -> GRUB 2.12-83.fc45 -> kernel 7.3.5-ogc3.1.fc45 in 0.1.1, 7.3.6-ogc4.1.fc45
    in 0.1.8) in the lab VM tgos-dev,
    vTPM: the protected boot passes on its measured parameters (no runtime IOMMU facts were captured, so IO-1 says the
    hardware state was not reported), the general boot does not, and both disclose the virtual TPM."""
    if not (seal.VEC / vm / "eventlog.bin").exists():
        pytest.skip(f"{vm} vector not captured")
    for rt in (_tgos_runtime(vm), dict(_tgos_runtime(vm), virtualization="none")):
        res = seal.appraise(harness, vm, seal.raw_log(vm), seal.quoted_pcrs(vm), seal.raw_ima(vm), runtime=rt)
        c = seal.by_id(res)
        assert res["boot"]["boot_seal"]["state"] == "ok" and seal.state(res) == expected, \
            [(x["id"], x["status"], x["detail"][:100]) for x in res["checks"] if x["status"] not in (PASS, WARN)]
        assert c["VIRT-1"]["status"] == WARN and c["VIRT-1"]["basis"] == "tpm"
        if expected == "met_on_virtual_tpm":
            assert c["IO-1"]["basis"] == "measured+attester-reported" and "IOMMU groups not reported" in c["IO-1"]["detail"]
            assert c["K-5"]["basis"] == "measured+attester-reported"
        else:
            assert c["IO-1"]["status"] == FAIL and c["IO-1"]["basis"] == "measured"


# === kernel section (0.1.8): every fixture of every kernel version is accounted for by the policy =====================
# These loop over EVERY kernel and image fixture (test_round4c does too since the 0.1.8 work), so a new kernel (7.3.6) and the new base's keys
# (0.1.8) are judged by the same policy. tests/test_examined_kernels.py makes sure every kernel of a tested release has its fixtures (D-127).
FIXK = __import__("pathlib").Path(__file__).resolve().parent / "fixtures" / "kernel"
EARLY_FIXTURES = sorted(FIXK.glob("early-words-*.tsv"))
EFFECT_FIXTURES = sorted(FIXK.glob("param-effects-*.tsv"))
USER_FIXTURES = sorted(FIXK.glob("userspace-keys-*.tsv"))
_KEY_FORMS = ("", "=1", "=x", "=always", "=reboot", "=/x", "=emergency.target", "=4K@0xfe000000:5")      # the last reaches virtio_mmio.device


@pytest.mark.parametrize("fx", EARLY_FIXTURES, ids=lambda p: p.name)
def test_every_early_word_of_every_kernel_is_counted_judged_or_reviewed(fx):
    """Across kernel versions: every early (x86) command-line word of EVERY kernel fixture is counted by K-6, judged by another check, or
    reviewed-harmless. A future kernel whose early words gain an unaccounted entry fails here."""
    missed = [(part, word) for part, lookup, word, *_ in r4c._tsv(fx)
              if r4c._reviewed_or_judged(word) is None and word.split("=", 1)[0] not in ("console", "earlyprintk", "earlycon", "acpi")]
    assert missed == [], f"{fx.name}: early words neither counted, judged nor reviewed: {missed}"


@pytest.mark.parametrize("fx", EFFECT_FIXTURES, ids=lambda p: p.name)
def test_every_param_effect_of_every_kernel_is_rejected_or_reasoned(fx):
    """Every word a sweep found to change a protection is rejected by the real policy on the protected line (verdict not met), or carries a
    non-empty reason. Keeps the fixture from drifting away from the policy on either kernel."""
    rows = r4c._tsv(fx)
    assert len(rows) > 20, fx.name
    for word, _changed, decision, *_ in rows:
        if decision == "rejected":
            assert cs.appraise(cs.STOCK_ARGV + cs.PROTECTED + [word], "remote")[2]["failing"], f"{fx.name}: {word} says rejected but the policy accepts it"
        else:
            assert decision.startswith("accepted:") and decision[len("accepted:"):].strip(), f"{fx.name}: {word} carries no reason: {decision!r}"


@pytest.mark.parametrize("fx", USER_FIXTURES, ids=lambda p: p.name)
def test_every_userspace_key_of_every_image_has_a_decision(fx):
    """Every user-space command-line key of EVERY image fixture is 'counted' (and the policy really counts it) or carries a reason. 0.1.8 adds
    virtio_mmio.device=counted; this fails on the pre-0.1.8 policy, which had no rule for it."""
    rows = r4c._tsv(fx)
    assert len(rows) > 200, fx.name
    for key, why, *_ in rows:
        if why == "counted":
            assert any(r4c.counted(r4c.PROTECTED + [key + v]) for v in _KEY_FORMS), f"{fx.name}: {key} says counted but the policy does not count it"
        else:
            assert why.strip(), f"{fx.name}: {key} carries no reason"
