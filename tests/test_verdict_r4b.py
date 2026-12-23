"""Round 4b: DV-R02, DV-R04, DV-R04b, DV-R05, DV-R08, P-MM, FF3-6 rest, FF3-8 rest, P-MUT and the DV-R01
wording (evidence/fixes/round4b/lead-brief.md; findings and repros: evidence/fixes/round4/review-summary.md).

Genuine data: tests/vectors/tgos-dev-protected (TGOS 0.1.1) and, review RV18-5, tests/vectors/tgos-0.1.8-protected (TGOS
0.1.8): the `vector` fixture (ids 0.1.1 and 0.1.8) runs every test that builds a case from a protected vector on both. Each
is re-measured exactly as GRUB measures an edited entry (both PCR 8 events, the
IMA boot_aggregate and PCR 10 recomputed - an honest boot of that line), appraised by the REAL Verifier (only the TPM's key
handling is simulated, VIRTUAL anchor), and tests/vectors/fc45-mokmanager. The larger parameter tables run evaluate() on a
GRUB-shaped log of the line (tests/test_cmdline_semantics.py).

The regression tests fail on the pre-round-4b tree (/srv/tgos-lab/snap/pre-r4b-20261204/src) and pass now:
evidence/fixes/round4b/verdict/counterfactual-*.txt. Tests marked [control] guard honest configurations and pass on both
trees. The P-MUT tests also pass on both: each kills a mutation that survived round 4 (V16, V23, V24, V29), shown in
evidence/fixes/round4b/verdict/mutations.txt.
"""
from __future__ import annotations

import shlex
import json

import pytest

import pm2_support as P
import test_bootpath_r4 as B                 # genuine-vector log surgery for the boot-path findings
import test_cmdline_semantics as cs          # genuine GRUB vector with GRUB's PCR 8 measurements redone for any argv
import test_ima_seal as S                    # real Verifier + simulated TPM (virtual EK anchor)
import test_verdict_r4 as R                  # the genuine protected vector, re-measured with words appended
from test_bootpath_r4 import ostree          # noqa: F401  (fixture: a booted ostree system after a rollback)
from test_ima_seal import harness            # noqa: F401  (module fixture: SimTPM + Verifier)
from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import checks, measured
from tgos.policy import cmdline as kcmd
from tgos.policy.checks import FAIL, NA, PASS, UNKNOWN, WARN, EvalContext, RuntimeState, evaluate
from tgos.status import collectors

MARK = "tgos.mode=protected"
PROTECTED_ARGV = cs.STOCK_ARGV + cs.PROTECTED
GENERAL_ARGV = cs.STOCK_ARGV + cs.without("tgos.mode")      # TGOS's kargs without the marker: "judged like any distribution"


@pytest.fixture(params=[pytest.param(B.PROT, id="0.1.1"), pytest.param(B.PROT_018, id="0.1.8")])
def vector(request, monkeypatch):
    """One genuine protected vector: test_verdict_r4's helpers (VM, VEC) and this module's appraise_line read it."""
    monkeypatch.setattr(R, "VM", request.param)
    monkeypatch.setattr(R, "VEC", S.VEC / request.param)
    return request.param


# --- helpers -----------------------------------------------------------------------------------------------------------
def appraise_line(harness, remove=(), append=(), runtime: dict | None = None) -> dict:
    """The REAL Verifier on an honest boot of the genuine protected line with words removed and appended."""
    raw, edits = S.raw_log(R.VM), {}
    body = ""
    for e in tcg.parse(raw).by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        if not text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            continue
        prefix, rest = text.split(": ", 1)
        new = " ".join([w for w in rest.split(" ") if w not in remove] + list(append))
        edits[e.index] = S.tcg_event(8, tcg.EV_IPL, f"{prefix}: {new}".encode() + b"\x00", new.encode())
        if prefix == "kernel_cmdline":
            body = new
    log_bytes = S.rewrite(raw, edits)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(R.VM), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(R.VM)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    rt = dict(R.runtime_txt(), proc_cmdline="BOOT_IMAGE=" + body, **(runtime or {}))
    res = S.appraise(harness, R.VM, log_bytes, pcrs, ima_bytes, runtime=rt)
    assert res["boot"]["boot_seal"]["state"] == "ok"                      # an honest boot of that line: sealed
    return res


def counted(argv: list[str]) -> list[str]:
    return kcmd.k6_findings(kcmd.parse(" ".join(argv))).gating


def evaluator(argv: list[str], mode: str, monkeypatch=None):
    """evaluate() for one line and any runtime values, without re-measuring the line (and, with monkeypatch, without
    re-reading the GRUB allowlist) each time: (**runtime) -> checks."""
    if monkeypatch is not None:
        allow = measured.grub_allowlist_for(S.WK)
        monkeypatch.setattr(measured, "grub_allowlist_for", lambda wk: allow)
    mb = measured.interpret(tcg.parse(cs.log_for(argv)), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    common = dict(log_bound=True, mok_binding=measured.bind_mok_variables(mb, cs.MOK), mok_variables=cs.MOK, boot_seal="ok")
    ctx = (EvalContext(mode="remote", tpm_trust="physical", ek_ok=True, ak_bound=True, quote_ok=True, **common)
           if mode == "remote" else EvalContext(mode="local", **common))
    base = dict(cs.CLEAN_RUNTIME, **P.enforcement_ok(mb.kernel_cmdline.raw))
    return lambda **runtime: {c.id: c for c in evaluate(mb, RuntimeState(**dict(base, **runtime)), S.WK, ctx)}


def assert_counted(argv: list[str], word: str, mode: str = "remote"):
    _, c, v = cs.appraise(argv, mode)
    assert c["K-6"].status == FAIL and v["state"] == "not_met" and "K-6" in v["failing"], (word, mode, c["K-6"].detail)
    assert any(f.startswith(word + ": ") for f in c["K-6"].evidence["counted"]), (word, c["K-6"].evidence["counted"])
    assert "rpm-ostree kargs --delete=" + shlex.quote(word) in c["K-6"].remediation, (word, c["K-6"].remediation)
    return c, v


# === DV-R02: a blacklisted initcall switches a gating property off ===================================================
KEXEC = "initcall_blacklist=kexec_core_sysctl_init"


def test_dv_r02_control_without_the_marker_the_line_is_judged_like_any_distribution(harness, vector):
    """[control] Nothing fails; what TGOS's mark lets the judge compare (K-10) stays open (D-330)."""
    res = appraise_line(harness, remove=[MARK])
    v = R.verdict(res)
    assert (v["state"], v["failing"], v["unverified"]) == ("not_met", [], ["K-10"]) and S.by_id(res)["PM-2"]["status"] == NA


@pytest.mark.parametrize("word", [KEXEC, "initcall-blacklist=kexec_core_sysctl_init",
                                  "initcall_blacklist=acpi_cpufreq_init,kexec_core_sysctl_init"])
def test_dv_r02_blacklisted_kexec_sysctl_registration_fails_k4_and_k6_without_the_marker(harness, word, vector):
    """Round 4 (live, honest agent): kexec stayed enabled - the measured sysctl is 'not found' because the late initcall
    that registers it was skipped - while K-4 passed (the running value is absent) and the verdict was met."""
    res = appraise_line(harness, remove=[MARK], append=[word])           # honest agent: kexec_load_disabled not reported
    c, v = S.by_id(res), R.verdict(res)
    assert c["K-4"]["status"] == FAIL and "registers /proc/sys/kernel/kexec_load_disabled" in c["K-4"]["detail"]
    assert c["K-4"]["evidence"]["initcall_blacklisted"] == ["kexec_core_sysctl_init"]
    assert f"rpm-ostree kargs --delete={word}" in c["K-4"]["remediation"], c["K-4"]["remediation"]      # as written
    assert c["K-6"]["status"] == FAIL and f"rpm-ostree kargs --delete={word}" in c["K-6"]["remediation"]
    assert v["state"] == "not_met" and {"K-4", "K-6"} <= set(v["failing"]), v


def test_dv_r02_local_status_with_the_kexec_sysctl_absent():
    _, c, v = cs.appraise(GENERAL_ARGV + [KEXEC], "local", kexec_load_disabled=None)
    assert c["K-4"].status == FAIL and c["K-6"].status == FAIL and v["state"] == "not_met"
    # even an attester that claims the value 1 cannot pass: the measured line contradicts it
    _, c, _ = cs.appraise(GENERAL_ARGV + [KEXEC], "remote", kexec_load_disabled=1)
    assert c["K-4"].status == FAIL


INITCALLS = ["pci_iommu_init", "iommu_subsys_init", "iommu_dma_init", "printk_late_init", "bpf_syscall_sysctl_init",
             "init_events_core_sysctls", "security_initcall_core", "load_uefi_certs", "ir_dev_scope_init",
             # not security-relevant by name, yet IMA cannot start without it (ima_init_crypto() allocates "sha256")
             "crypto_sha256_mod_init", "some_unknown_driver_init"]


@pytest.mark.parametrize("initcall", INITCALLS)
def test_dv_r02_security_relevant_and_unknown_initcalls_count_on_every_line(initcall):
    word = "initcall_blacklist=" + initcall
    for argv in (GENERAL_ARGV, PROTECTED_ARGV):
        assert_counted(argv + [word], word)
        assert_counted(argv + [word], word, "local")


@pytest.mark.parametrize("word", ["initcall_blacklist=acpi_cpufreq_init", "initcall_blacklist=simpledrm_platform_driver_init",
                                  "initcall-blacklist=sysfb_init,amd_pstate_init", "initcall_blacklist="])
def test_dv_r02_harmless_initcalls_still_pass(word):
    """[control] Honest workarounds (FF3-3) stay accepted on every line."""
    for argv in (GENERAL_ARGV, PROTECTED_ARGV):
        for mode in ("remote", "local"):
            _, c, v = cs.appraise(argv + [word], mode)
            assert c["K-6"].status == PASS and c["K-4"].status == PASS and cs.clean(argv, v), (word, c["K-6"].detail)


@pytest.mark.parametrize("word, why", [("initcall_blacklist=pci_iommu_init", "skips pci_iommu_init"),
                                       ("acpi=off", "starts no IOMMU"),
                                       ("acpi=off acpi=strict", "starts no IOMMU")])
def test_dv_r02_io1_fails_when_the_line_keeps_the_iommu_from_starting(word, why):
    """Review case C2: the attester (root) reports the usual DMA groups, the measured line requests DMA remapping - and
    also keeps the IOMMU driver from ever starting. The request alone is no pass."""
    for argv in (GENERAL_ARGV, PROTECTED_ARGV):
        _, c, v = cs.appraise(argv + word.split(), "remote")             # CLEAN_RUNTIME: 6 DMA groups, DMAR present
        assert c["IO-1"].status == FAIL and c["IO-1"].basis == "measured" and why in c["IO-1"].detail, c["IO-1"].detail
        assert "rpm-ostree kargs --delete=" + word.split()[0] in c["IO-1"].remediation, c["IO-1"].remediation
        assert v["state"] == "not_met" and {"IO-1", "K-6"} <= set(v["failing"])


def test_dv_r02_holds_whatever_the_boot_path_interface_provides(monkeypatch):
    """The classification lives in measured.py: a reduced interface - no blocked_sysctls(), no
    security_initcalls, even no all() - must not open the hole again."""
    real = measured.ima_seal_params

    class Reduced:
        def __init__(self, s):
            self.disables, self.weakens, self.protected_only = s.disables, s.weakens, s.protected_only

    class WithAll(Reduced):                                              # what MB-2's evidence needs
        def all(self):
            return self.disables + self.weakens + self.protected_only

    monkeypatch.delattr(measured, "blocked_sysctls", raising=False)
    monkeypatch.setattr(measured, "ima_seal_params", lambda cmd: WithAll(real(cmd)))
    _, c, v = cs.appraise(GENERAL_ARGV + [KEXEC])
    assert c["K-4"].status == FAIL and c["K-6"].status == FAIL and v["state"] == "not_met"
    monkeypatch.setattr(measured, "ima_seal_params", lambda cmd: Reduced(real(cmd)))
    found = checks._k6_seal_findings(kcmd.parse(" ".join(GENERAL_ARGV + [KEXEC])))
    assert any("kexec_core_sysctl_init" in f for f in found), found


# === DV-R04: PID 1's argv and environment on the protected line ========================================================
PID1_ARGV = ["--unit x", "--unit=rescue.target", "--un x", "--confirm-spawn", "--confirm", "--crash-shell", "--crash-sh",
             "--crash-action freeze", "--service-watchdogs 0", "--default-standard-output=tty", "-x", "--test"]


@pytest.mark.parametrize("extra", ["--unit x", "--confirm-spawn", "--crash-shell", "container=x"])
def test_dv_r04_pid1_words_on_the_genuine_protected_line_are_not_met(harness, extra, vector):
    res = R.appraise_vector(harness, extra, runtime=dict(R.runtime_txt(extra), **P.enforcement_ok(R.remeasure(extra)[3])))
    c, v = S.by_id(res), R.verdict(res)
    assert c["PM-2"]["status"] == PASS                                   # an honest (or lying) agent reports the lock fine
    assert c["K-6"]["status"] == FAIL and v["state"] == "not_met" and v["failing"] == ["K-6"], (extra, v)


@pytest.mark.parametrize("extra", PID1_ARGV)
def test_dv_r04_every_option_word_for_pid1_counts_on_a_protected_line(extra):
    """init/main.c unknown_bootoption(): an unknown dotless word goes to init, and systemd parses PID 1's argv as options
    (unique prefixes and the separate-argument form included). Round 4 counted only the dotted systemd.* spellings."""
    for mode in ("remote", "local"):
        c, _ = assert_counted(PROTECTED_ARGV + extra.split(), extra.split()[0], mode)
        assert "PID 1 option" in c["K-6"].detail


@pytest.mark.parametrize("word", ["container=x", "container=lxc", "CREDENTIALS_DIRECTORY=/x",
                                  "ENCRYPTED_CREDENTIALS_DIRECTORY=/x"])
def test_dv_r04_init_environment_words_that_steer_systemd_count_on_a_protected_line(word):
    """The other half of unknown_bootoption(): an unknown dotless word WITH a value is an environment variable of PID 1.
    $container makes systemd read PID 1's argv instead of /proc/cmdline: root= is not found and the initrd opens a
    password-less emergency shell (live: evidence/fixes/round4b/verdict/live/live-fix4b-vd.txt), and
    ConditionKernelCommandLine=tgos.mode=protected is false; $CREDENTIALS_DIRECTORY is systemd.set_credential= by other
    means."""
    assert_counted(PROTECTED_ARGV + [word], word)


@pytest.mark.parametrize("extra", ["--unit x", "--confirm-spawn", "container=x"])
def test_dv_r04_init_words_are_not_judged_off_protected_lines(extra):
    """[control] As for systemd.unit= (IMG-1): another distribution may steer its own init."""
    _, c, _ = cs.appraise(GENERAL_ARGV + extra.split())
    assert c["K-6"].status == PASS, c["K-6"].detail


def test_dv_r04_words_the_kernel_does_not_hand_to_init_are_not_counted():
    """[control] A name with '.' is an unused module parameter (unknown_bootoption() drops it), and words that do not start
    with '-' are ordinary arguments ('rhgb', 'splash', 'ostree=...')."""
    for word in ("--some.module=1", "rhgb", "splash", "ostree=/ostree/boot.1/default/x/0", "boot=UUID=1-2", "container"):
        assert counted(PROTECTED_ARGV + [word]) == [], word


def test_dv_r04_words_after_a_bare_double_dash_reach_init_too():
    cmd = kcmd.parse(" ".join(PROTECTED_ARGV + ["--", "--unit=emergency.target", "--crash-shell"]))
    k6 = kcmd.k6_findings(cmd).gating
    for word in ("--unit=emergency.target", "--crash-shell"):
        assert any(f.startswith(word + ": ") for f in k6), k6


# === DV-R04b: the equivalents of mitigations=off, efi=noruntime and nokaslr ============================================
# Every CPU-vulnerability switch the TGOS kernel of 0.1.7 (7.3.5-ogc3.1.fc45) registers in arch/x86/kernel/cpu/bugs.c and
# mm/pti.c, read from its own __setup table and machine code: evidence/fixes/round4b/verdict/{kernel_params,handler_strings}.txt.
# The kernel of 0.1.8 (7.3.6-ogc4.1.fc45) has the same parameter table and the same code for these handlers
# (evidence/fixes/real-pc/kernel/tables.log: only init=, rdinit= and reserve_mem= changed).
SWITCHES = ["spectre_v2=off", "spectre_v2_user=off", "spec_store_bypass_disable=off", "spectre_bhi=off", "l1tf=off", "mds=off",
            "tsx_async_abort=off", "mmio_stale_data=off", "reg_file_data_sampling=off", "srbds=off",
            "gather_data_sampling=off", "retbleed=off", "spec_rstack_overflow=off", "indirect_target_selection=off", "tsa=off",
            "vmscape=off", "pti=off", "nopti", "nospectre_v1", "nospectre_v2", "nospec_store_bypass_disable"]
MITIGATIONS = ["mitigations=off,", "mitigations=off,no_cross_thread", "mitigations=offline", "mitigations=auto,no_user_kernel",
               "mitigations=auto,nosmt,no_guest_host,no_guest_guest", "mitigations=,no_cross_thread",
               "mitigations=auto,no_user_kernel,no_user_user,no_guest_host,no_guest_guest,no_cross_thread"]
PARTIAL = ["spectre_v2=retpoline,lfence", "spectre_v2=retpoline,amd", "spectre_bhi=vmexit", "indirect_target_selection=vmexit",
           "spec_rstack_overflow=microcode", "spec_rstack_overflow=ibpb-vmexit", "tsa=user", "tsa=vm"]
OTHERS = ["noefi", "norandmaps", "norandmaps=0", "sysctl.kernel.randomize_va_space=0", "sysctl/kernel/randomize_va_space=0x0",
          "sysctl.kernel.randomize_va_space=1", "retbleed=auto,off", "nopti=1", "spectre-v2=off", "ibt=off", "ibt=warn",
          "kvm.nx_huge_pages=off", "kvm-intel.vmentry_l1d_flush=never", "setcpuid=ibrs_enhanced", "noxsave", "noxsaves",
          "ohci1394_dma=early", "nointremap", "intremap=off", "intremap=no_x2apic_optout,nosid", "debug_core.kgdb_use_con=1",
          "acpi=off"]


@pytest.mark.parametrize("word", SWITCHES + MITIGATIONS + PARTIAL + OTHERS)
def test_dv_r04b_equivalents_count_on_every_line(word):
    """Round 4 counted mitigations=off, efi=noruntime and nokaslr by their exact value, so one other token with the same
    effect was met: the per-mitigation switches, 'off' as the prefix the kernel matches, the attack-vector opt-outs, ..."""
    assert_counted(PROTECTED_ARGV + [word], word)
    assert_counted(GENERAL_ARGV + [word], word, "local")


@pytest.mark.parametrize("extra", ["nopti", "mitigations=off,", "noefi", "norandmaps", "sysctl.kernel.randomize_va_space=0",
                                   "efi=no_disable_early_pci_dma,disable_early_pci_dma", "rodata=off rodata=x",
                                   "mitigations=off mitigations=auto"])
def test_dv_r04b_equivalents_on_the_genuine_protected_line_are_not_met(harness, extra, vector):
    res = R.appraise_vector(harness, extra)
    v = R.verdict(res)
    assert S.by_id(res)["K-6"]["status"] == FAIL and v["state"] == "not_met" and v["failing"] == ["K-6"], (extra, v)


@pytest.mark.parametrize("extra, word", [
    ("rodata=off rodata=x", "rodata=off"), ("rodata=off rodata=full", "rodata=off"),
    ("hardened_usercopy=off hardened_usercopy=x", "hardened_usercopy=off"),
    ("init_on_alloc=0 init_on_alloc=x", "init_on_alloc=0"), ("debugfs=on debugfs=x", "debugfs=on"),
    ("proc_mem.force_override=always proc_mem.force_override=x", "proc_mem.force_override=always"),
    ("mitigations=off mitigations=auto", "mitigations=off"), ("spectre_v2=off spectre_v2=x", "spectre_v2=off"),
    ("efi=no_disable_early_pci_dma,disable_early_pci_dma", "efi=no_disable_early_pci_dma,disable_early_pci_dma"),
])
def test_dv_r04b_a_later_value_the_parser_rejects_does_not_hide_an_earlier_one(extra, word):
    """K-6 judged the LAST value of a parameter. Linux v7.3.5 keeps the previous value when the parser rejects a later one
    (init/main.c set_debug_rodata(), mm/usercopy.c, mm/mm_init.c, fs/debugfs/inode.c, fs/proc/base.c), a later mitigations=auto
    does not restore the vectors 'off' cleared (kernel/cpu.c), and the EFI stub tests no_disable_early_pci_dma after
    disable_early_pci_dma inside one efi= value (libstub/efi-stub-helper.c)."""
    assert_counted(PROTECTED_ARGV + extra.split(), word)


def test_dv_r04b_x86_word_parser_sees_switches_inside_quotes():
    """Kernels up to 6.17 read nospectre_v2, spectre_v2= ... (and nopti/pti= up to 6.6) with the x86 word parser, which knows
    no quoting (arch/x86/lib/cmdline.c): a quoted value does not hide them on the line of a distribution with such a kernel.
    mds= and the others were early_param()s there as well: inside a quoted value they are not applied."""
    def k6(word):
        return kcmd.k6_findings(kcmd.parse(f'/vmlinuz root=UUID=x foo="a {word} b"')).gating
    for word in ("nopti", "nospectre_v2", "spectre_v2=off", "pti=off"):
        assert any(f.startswith(word + ": ") for f in k6(word)), (word, k6(word))
    assert k6("mds=off") == []


HONEST_VALUES = ["mitigations=auto", "mitigations=auto,nosmt", "spectre_v2=on", "spectre_v2=retpoline",
                 "spectre_v2=eibrs,retpoline", "spectre_v2_user=seccomp,ibpb", "spec_store_bypass_disable=prctl",
                 "spectre_bhi=on", "retbleed=auto,nosmt", "l1tf=flush,nosmt", "mds=full,nosmt", "tsx_async_abort=full",
                 "mmio_stale_data=full", "pti=on", "pti=auto", "spec_rstack_overflow=safe-ret",
                 "gather_data_sampling=force", "vmscape=force", "tsa=on", "tsx=on", "nosmt",
                 "sysctl.kernel.randomize_va_space=2", "intremap=no_x2apic_optout", "intremap=on,nopost", "acpi=strict",
                 "acpi_osi=Linux", "kvm.ignore_msrs=1", "kvm.nx_huge_pages=auto", "kvm_intel.vmentry_l1d_flush=cond",
                 "ibt=on", "efi=disable_early_pci_dma", "efi=debug", "rodata=on", "init_on_alloc=1",
                 "hardened_usercopy=on", "nvme.noacpi=1", "pci=noaer", "split_lock_detect=off", "preempt=full",
                 "iomem=relaxed"]


@pytest.mark.parametrize("word", HONEST_VALUES)
def test_dv_r04b_honest_values_do_not_count(word):
    """[control] Values that keep (or strengthen) the protection, and common performance or hardware words."""
    for argv in (PROTECTED_ARGV, GENERAL_ARGV):
        for mode in ("remote", "local"):
            _, c, v = cs.appraise(argv + [word], mode)
            assert c["K-6"].status == PASS and cs.clean(argv, v), (word, mode, c["K-6"].detail, v)


def test_dv_r04b_bazzites_own_kernel_parameters_stay_clean():
    """[control] Every parameter that Bazzite's scripts in both TGOS 0.1.1 images can add (rpm-ostree kargs --append in
    bazzite-hardware-setup and the ujust recipes: evidence/fixes/round4b/verdict/image_kargs.txt)."""
    words = ("hid_apple.fnmode=2 i915.enable_dc=0 kvm.ignore_msrs=1 kvm.report_ignored_msrs=0 pstore.backend=ramoops "
             "reserve_mem=64K:4096:ramoops pcie_aspm.policy=performance pcie_aspm=off pcie_port_pm=off acpi=strict "
             "amdgpu.dcdebugmask=0x410 amdgpu.dcfeaturemask=0x402 bluetooth.disable_ertm=1 "
             "drm.edid_firmware=eDP-1:edid/aokzoea1ar07_edid.bin loglevel=0 modprobe.blacklist=iTCO_wdt "
             "modprobe.blacklist=sp5100_tco modprobe.blacklist=hid_sensor_hub nowatchdog pci=nommconf plymouth.use-simpledrm=0 "
             "tsc=directsync video=eDP-1:panel_orientation=left_side_up").split()
    for mode in ("remote", "local"):
        _, c, v = cs.appraise(PROTECTED_ARGV + words, mode)
        assert c["K-6"].status == PASS and v["state"] == "met", (mode, c["K-6"].detail, v)


def test_dv_r04b_k8_reports_measured_user_space_aslr_switches():
    """K-8 (informational) must not say PASS when the measured line switches user-space ASLR off."""
    for word in ("norandmaps", "sysctl.kernel.randomize_va_space=0"):
        _, c, _ = cs.appraise(PROTECTED_ARGV + [word], "remote", randomize_va_space=None)
        assert c["K-8"].status == FAIL and c["K-8"].basis == "measured" and word in c["K-8"].detail, c["K-8"].detail
    _, c, _ = cs.appraise(PROTECTED_ARGV, "remote")
    assert c["K-8"].status == PASS


# === DV-R05: attester or file junk is judged, never raised =============================================================
def _facts(hard=None, live=None, **changes) -> dict:
    fields = P.enforcement_ok(R.remeasure("")[3])
    rec = fields["protected_enforcement"]
    if hard is not None:
        rec["hardening"]["rawio_holders"] = hard
    if live is not None:
        rec["rawio_holders"], rec["rawio_holders_total"] = live, len(live)
    rec.update(changes)
    return fields


GOOD = {"pid": 467, "comm": "plymouthd"}


@pytest.mark.parametrize("hard, live, status, text", [
    ([{"pid": [467], "comm": "plymouthd"}], [GOOD], FAIL, "467:plymouthd"),                  # review: raised TypeError
    ([GOOD], [{"pid": {"x": 1}, "comm": "plymouthd"}], FAIL, "?:plymouthd (malformed holder record)"),     # review: raised
    ([GOOD], [{"pid": 467, "starttime": [1], "comm": "plymouthd"}], FAIL, "malformed holder record"),
    ([GOOD], [{"pid": True, "comm": "x"}], FAIL, "malformed holder record"),
    ([GOOD], ["467"], FAIL, "?:? (malformed holder record)"),
    ([{"pid": [467]}], [], UNKNOWN, "a malformed holder record"),
    (["467"], [], UNKNOWN, "a malformed holder record"),
    ([{"pid": 467, "starttime": {}}], [], UNKNOWN, "a malformed holder record"),
])
def test_dv_r05_malformed_holder_records_give_a_result(harness, hard, live, status, text, vector):
    res = R.appraise_vector(harness, runtime=dict(R.runtime_txt(), **_facts(hard, live)))
    c, v = S.by_id(res), R.verdict(res)
    assert c["PM-2"]["status"] == status and text in c["PM-2"]["detail"], c["PM-2"]["detail"]
    assert v["state"] == "not_met" and "PM-2" in v["failing"] + v["unverified"]


def test_dv_r05_a_malformed_record_in_the_result_file_fails_locally():
    for hard in ([{"pid": [467]}], ["x"]):
        _, c, v = R.local_pm2({"hardening": dict(P.hardening_file(), rawio_holders=hard)})
        assert c["PM-2"].status == FAIL and "malformed holder record" in c["PM-2"].detail and v["failing"] == ["PM-2"]


JUNK = ["x", "", "\ud800", "9" * 5000, 7, -1, 2 ** 70, 1.5, True, [], ["a"], [1], [[1]], [None], [{"a": 1}], {}, {"a": [1]},
        [{"type": "identity", "devices": [1]}], [{"type": ["identity"], "group": {}, "devices": [{"address": [1]}]}]]


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_dv_r05_no_runtime_field_of_any_json_type_crashes_the_evaluation(mode, monkeypatch):
    """The verifier puts attester JSON into RuntimeState as it is: every field may hold any type (round 4 raised TypeError
    for lockdown, tainted and cpu_flags as well)."""
    judge, raised = evaluator(PROTECTED_ARGV, mode, monkeypatch), []
    assert judge()["PM-2"].status == PASS                                 # the honest values: the harness itself is sound
    for name in RuntimeState.__dataclass_fields__:
        for junk in JUNK:
            try:
                json.dumps([c.to_dict() for c in judge(**{name: junk}).values()])          # the result stays serialisable
            except Exception as exc:  # noqa: BLE001 - every exception is the finding
                raised.append(f"{name}={junk!r:.40}: {type(exc).__name__}: {exc}")
    assert raised == []


@pytest.mark.parametrize("name, junk, check", [("lockdown", ["integrity"], "K-3"), ("lockdown", {"a": 1}, "K-3"),
                                               ("tainted", "0", "K-2"), ("tainted", [0], "K-2"), ("tainted", 1.5, "K-2")])
def test_dv_r05_an_unreadable_running_state_fails_its_check(name, junk, check):
    for mode in ("remote", "local"):
        c = evaluator(PROTECTED_ARGV, mode)(**{name: junk})[check]
        assert c.status == FAIL and "unreadable" in c.detail, (mode, c.detail)


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_dv_r05_no_pm2_fact_of_any_json_type_crashes_or_passes_by_junk(mode):
    cmd, unit = kcmd.parse(" ".join(PROTECTED_ARGV)), P.PM2_UNITS[0]
    fields = dict(cs.CLEAN_RUNTIME, **P.enforcement_ok(" ".join(PROTECTED_ARGV)))
    record = fields["protected_enforcement"]
    judge = lambda rec: checks.protected_enforcement_check(  # noqa: E731
        cmd, RuntimeState(**dict(fields, protected_enforcement=rec)), EvalContext(mode=mode))
    assert judge(record).status == PASS                                   # the honest facts: the harness itself is sound
    # facts PM-2 cannot do without: junk there never passes
    needed = [("boot_id",), ("hardening",), ("hardening", "boot_id"), ("hardening", "result"), ("hardening", "iommu_type_lock"),
              ("hardening", "iommu_type_lock", "active"), ("sysctl",), ("sysctl", "boot_id"), ("sysctl", "result"), ("units",),
              ("units", unit), ("units", unit, "mask_files")]
    others = [(k,) for k in record] + [("hardening", k) for k in record["hardening"]] + [("units", unit, k) for k in
                                                                                         record["units"][unit]]
    for path in needed + [p for p in others if p not in needed]:
        for junk in JUNK:
            rec = json.loads(json.dumps(record))
            node = rec
            for k in path[:-1]:
                node = node[k]
            node[path[-1]] = junk
            c = judge(rec)                                                                 # never raises
            if path in needed and not (path[-1] == "active" and junk is True) and not (path[-1] == "mask_files" and junk == []):
                assert c.status != PASS, (path, junk, c.detail)


def test_dv_r05_deeply_nested_result_files_do_not_abort_tgos_status(tmp_path):
    """A result file is root's, but junk in it must end as a PM-2 failure, not as a crash of `tgos status`."""
    p = tmp_path / "protected-hardening.json"
    for data in (b"[" * 60000, b'{"a": ' + b"[" * 3000 + b"]" * 3000 + b"}", b'{"a":' * 40 + b"1" + b"}" * 40):
        p.write_bytes(data)
        doc, err = collectors._json_file(str(p))
        assert doc is None and err, data[:20]
    p.write_text(json.dumps(P.hardening_file(holders=[GOOD])))
    assert collectors._json_file(str(p)) == (P.hardening_file(holders=[GOOD]), None)


# === DV-R08: the AMD APU iGPU identity exemption =======================================================================
NO_ISOLATION = [a for a in PROTECTED_ARGV if a != "amd_iommu=force_isolation"]


@pytest.mark.parametrize("mode", ["local", "remote"])
@pytest.mark.parametrize("release, exempt", [
    ("7.3.5-ogc3.1.fc45.x86_64", False), ("7.3.6-ogc4.1.fc45.x86_64", False), ("6.17.9-300.fc43.x86_64", False), ("", False),
    ("7.4.0-200.fc45.x86_64", True), ("7.10.1", True), ("8.0.0", True)])
def test_dv_r08_with_force_isolation_the_exemption_follows_the_kernel(mode, release, exempt):
    """Linux up to 7.3 gives PASID-capable devices an identity domain, and amd_iommu=force_isolation (TGOS's protected line)
    suppresses that: an identity iGPU group then contradicts the line. Linux 7.4 (commit bf5bdfd1f8d4) forces the APU's
    GPU into an identity domain whatever force_isolation says: failing IO-1 there would fail every honest AMD APU."""
    _, c, v = cs.appraise(PROTECTED_ARGV, mode, **dict(cs.amd_runtime(cs._igpu()), kernel_release=release))
    if exempt:
        assert c["IO-1"].status == PASS and "since Linux 7.4" in c["IO-1"].detail and v["state"] == "met", c["IO-1"].detail
    else:
        assert c["IO-1"].status == FAIL and "not exempted" in c["IO-1"].detail and v["failing"] == ["IO-1"], c["IO-1"].detail
        assert c["IO-1"].evidence["amd_apu_igpu_exempt"] == []


@pytest.mark.parametrize("release", ["7.3.5-ogc3.1.fc45.x86_64", "7.3.6-ogc4.1.fc45.x86_64", "7.4.0-200.fc45.x86_64"])
def test_dv_r08_without_force_isolation_the_exemption_stays_and_names_the_real_mechanism(release):
    _, c, v = cs.appraise(NO_ISOLATION, "remote", **dict(cs.amd_runtime(cs._igpu()), kernel_release=release))
    assert c["IO-1"].detail.count("[") == c["IO-1"].detail.count("[measured] amd_iommu=force_isolation missing") == 1      # D-333, nothing else
    assert "PASID-capable" in c["IO-1"].detail and "amd_iommu_def_domain_type" in c["IO-1"].detail, c["IO-1"].detail
    assert "quirks_force_identity_mapping" not in c["IO-1"].detail                  # does not exist in the TGOS kernel


def test_dv_r08_other_identity_groups_never_become_exempt_on_newer_kernels():
    """[control] The release only decides whether the iGPU rule applies; every other identity group still fails."""
    dgpu = cs._device("0000:03:00.0", "0x1002", "0x030000", bridge="0000:02:00.0", bridge_vendor="0x1002", driver="amdgpu",
                      iommu="ivhd0")
    _, c, v = cs.appraise(PROTECTED_ARGV, "remote", **dict(cs.amd_runtime(dgpu), kernel_release="7.4.0"))
    assert c["IO-1"].status == FAIL and v["state"] == "not_met"


# === P-MM: MokManager is not GRUB =====================================================================================
def test_p_mm_a_mokmanager_boot_names_grub_and_mokmanager_in_their_places(harness):
    """Genuine fc45-mokmanager: shim #31, MokManager #37, GRUB #38, kernel #104. Round 4 called #37 GRUB."""
    c = S.by_id(B.honest(harness, B.MMV, S.raw_log(B.MMV)))
    for cid in ("MB-2", "K-1"):
        detail = c[cid]["detail"]
        assert c[cid]["status"] == PASS, detail
        assert "MokManager (#37" in detail and "2.12-81.fc45 (#38)" in detail and "kernel (#104)" in detail, (cid, detail)
        assert "2.12-81.fc45 (PCR 4 #37)" not in detail and "#31, #37, #104" not in detail, (cid, detail)


def test_p_mm_an_ordinary_boot_names_shim_grub_and_kernel(harness, vector):
    c = S.by_id(B.honest(harness, vector, S.raw_log(vector)))
    for cid in ("MB-2", "K-1"):
        assert "shim (PCR 4 #31)" in c[cid]["detail"] and "2.12-83.fc45 (#37)" in c[cid]["detail"], c[cid]["detail"]
        assert "MokManager" not in c[cid]["detail"]


# === FF3-6 rest: MB-2's words for a boot path TGOS does not accept ====================================================
TAMPER_WORDS = ("extended after", "does not back", "post-boot PCR extension")


@pytest.mark.parametrize("case", ["setup/boot-menu application (UiApp) before 'Calling'",
                                  "boot option that ran and returned, then TGOS"])
def test_ff3_6_mb2_does_not_frame_firmware_applications_before_shim_as_post_boot_extension(harness, case, vector):
    c = S.by_id(B.honest(harness, vector, B._preshim(case, vector)))["MB-2"]
    assert c["status"] == FAIL and measured.P_PRESHIM in c["detail"] and "Boot TGOS directly" in c["remediation"]
    assert not any(w in c["detail"] for w in TAMPER_WORDS), c["detail"]


def test_ff3_6_mb2_does_not_frame_an_unlisted_mokmanager_as_post_boot_extension(harness):
    raw = S.raw_log(B.MMV)
    other = B.app(tcg.parse(raw).events[37 - 1].data, "ab" * 32)
    c = S.by_id(B.honest(harness, B.MMV, S.rewrite(raw, replace={37: other})))["MB-2"]
    assert c["status"] == FAIL and measured.P_MOKMANAGER in c["detail"] and "Reboot once" in c["remediation"]
    assert not any(w in c["detail"] for w in TAMPER_WORDS), c["detail"]


def test_ff3_6_mb2_does_not_frame_a_rollback_as_post_boot_extension(ostree, vector):       # noqa: F811
    import shutil
    shutil.rmtree(ostree["newer"].parents[3])                        # no installed deployment lists the ESP's newer GRUB
    c = B.local_checks(vector, S.raw_log(vector), ostree["wk"])["MB-2"]
    assert c.status == FAIL and measured.P_GRUB_ROLLBACK in c.detail and "never downgrades" in c.remediation
    assert not any(w in c.detail for w in TAMPER_WORDS), c.detail


# === FF3-8 rest: SB-2 discloses SPDM device authorities ================================================================
def test_ff3_8_sb2_warns_about_spdm_device_authorities_and_the_verdict_stays(harness, vector):
    control = B.honest(harness, vector, S.raw_log(vector))
    assert S.by_id(control)["SB-2"]["status"] == PASS and S.by_id(control)["SB-2"]["remediation"] == ""
    res = B.honest(harness, vector, B._spdm_boot(vm=vector))
    sb2 = S.by_id(res)["SB-2"]
    assert sb2["status"] == WARN and "CN=TGOS test SPDM device CA" in sb2["detail"], sb2["detail"]
    assert "not the boot chain" in sb2["detail"] and "SPDM" in sb2["remediation"] and "option ROM" not in sb2["remediation"]
    assert sb2["evidence"]["spdm_device_authorities"] == ["CN=TGOS test SPDM device CA"]
    assert S.by_id(res)["K-1"]["status"] == PASS and B.same_verdict(res, control)


def test_ff3_8_sb2_discloses_them_even_if_the_warning_function_is_missing_or_fails(monkeypatch, vector):
    def boom(*a, **k):
        raise RuntimeError("x")
    for patch in (lambda: monkeypatch.delattr(measured, "device_authority_warning"),
                  lambda: monkeypatch.setattr(measured, "device_authority_warning", boom, raising=False)):
        patch()
        c = B.local_checks(vector, B._spdm_boot(vm=vector), S.WK)["SB-2"]
        assert c.status == WARN and "1 SPDM device authority in PCR 7" in c.detail, c.detail


# === DV-R01 wording: PM-2 checks drift, K-9 the baseline ===============================================================
def test_dv_r01_pm2_pass_says_as_measured_and_points_to_k9():
    """Decided: a measured line that lowers TGOS's own sysctls is a truthful measurement (K-9 reports it,
    informational). PM-2 must not read as if the values met TGOS's baseline."""
    lowered = PROTECTED_ARGV + ["sysctl.kernel.yama.ptrace_scope=0", "sysctl.kernel.kptr_restrict=0"]
    _, c, v = cs.appraise(lowered, "local", ptrace_scope=0, kptr_restrict=0)
    assert c["PM-2"].status == PASS and v["state"] == "met" and c["K-9"].status == WARN
    assert "measured sysctl values are unchanged since boot (as measured; see K-9 for TGOS's baseline)" in c["PM-2"].detail
    assert "every measured sysctl" not in c["PM-2"].detail


# === P-MUT: mutations that survived round 4 (the code was right, no test held it) ======================================
def test_p_mut_v16_k9_requires_dmesg_restrict_apart_from_drift():
    """V16 lowered K-9's dmesg_restrict requirement to 0. A line that does not measure it shows the requirement itself."""
    argv = [a for a in PROTECTED_ARGV if not a.startswith("sysctl.kernel.dmesg_restrict")]
    _, c, _ = cs.appraise(argv, "local", dmesg_restrict=0)
    assert c["K-9"].evidence["drift"] == [] and c["K-9"].status == WARN, c["K-9"].detail
    assert "dmesg_restrict=0 (kernel log open to unprivileged users)" in c["K-9"].detail
    _, c, _ = cs.appraise(argv, "local", dmesg_restrict=1)
    assert c["K-9"].status == PASS, c["K-9"].detail


def test_p_mut_v23_mb2_and_k1_use_the_boot_path_remediation(harness, monkeypatch, vector):
    """V23 made checks.py ignore measured.boot_problem_remediation(). MB-2 and K-1 must carry ITS text for a problem
    measured.py explains, and pass it the raw problem string."""
    asked = []

    def sentinel(problem):
        asked.append(problem)
        return "SENTINEL remediation" if measured.P_PRESHIM in problem else None
    real = measured.boot_problem_remediation
    raw = B._preshim("boot option that ran and returned, then TGOS", vector)
    c = S.by_id(B.honest(harness, vector, raw))
    expected = checks.with_bitlocker_note(real(next(p for p in c["K-1"]["evidence"]["boot_path"]["problems"] if measured.P_PRESHIM in p)))
    assert expected and c["MB-2"]["remediation"] == expected and c["K-1"]["remediation"] == expected
    monkeypatch.setattr(measured, "boot_problem_remediation", sentinel)
    c = S.by_id(B.honest(harness, vector, raw))
    assert c["MB-2"]["remediation"] == c["K-1"]["remediation"] == "SENTINEL remediation" and asked


def test_p_mut_v24_k6_is_unknown_without_a_measured_command_line(harness):
    """V24 let K-6 pass without a measured kernel command line (genuine fc45-uki: GRUB loaded no kernel)."""
    res = S.appraise(harness, "fc45-uki", S.raw_log("fc45-uki"), S.quoted_pcrs("fc45-uki"), S.raw_ima("fc45-uki"),
                     runtime={"virtualization": "kvm"})
    assert S.by_id(res)["K-6"]["status"] == UNKNOWN and "K-6" in R.verdict(res)["unverified"]
    local = {c.id: c for c in evaluate(None, RuntimeState(), S.WK, EvalContext(mode="local"))}
    assert local["K-6"].status == UNKNOWN


@pytest.mark.parametrize("lock", [{"active": False}, {"active": "yes"}, {}, None, "active"])
def test_p_mut_v29_pm2_requires_the_iommu_type_lock_to_be_reported_active(lock):
    """V29 dropped the requirement that the result file reports the lock active: result 'ok', both bounding sets dropped
    and no live holder are not enough without it."""
    doc = dict(P.hardening_file(), iommu_type_lock=lock)
    assert doc["result"] == "ok"
    _, c, v = R.local_pm2({"hardening": doc})
    assert c["PM-2"].status == FAIL and c["PM-2"].evidence["failures"] == [
        "/run/tgos/protected-hardening.json does not report the IOMMU domain type lock active"], c["PM-2"].evidence
    assert v["failing"] == ["PM-2"]
