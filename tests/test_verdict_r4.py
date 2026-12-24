"""Round 4: decision D-009 (what gates the verdict) and the findings F1, IMG-1, IMG-2, IMG-3, L4,
FF3-2, FF3-5, FF3-7 and FF3-9 (evidence/fixes/round3/review-summary.md, evidence/fixes/round4/lead-brief.md).

Genuine data: tests/vectors/tgos-dev-protected (the real TGOS 0.1.1 Protected Gaming Mode boot: shim 16.1-7 -> GRUB
2.12-83 -> kernel 7.3.5-ogc3.1, OVMF Secure Boot, swtpm vTPM => VIRTUAL) re-measured exactly as GRUB measures an
edited entry (both PCR 8 events), with the IMA boot_aggregate and PCR 10 recomputed for that boot, and appraised by the
REAL Verifier (only the TPM's key handling is simulated: tests/test_ima_seal.SimTPM). Re-measuring with nothing
appended reproduces the genuine log and IMA list byte for byte (asserted below).

Every test here fails on the pre-round-4 tree (/srv/tgos-lab/snap/pre-r4-20261203/src) and passes now:
evidence/fixes/round4/verdict/counterfactual-pre-r4.txt and unit-suite-final.txt.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

import pm2_support as P
import test_cmdline_semantics as cs          # genuine GRUB vector with GRUB's PCR 8 measurements redone for any argv
import test_ima_seal as S                    # real Verifier + simulated TPM (virtual EK anchor), log surgery helpers
from test_ima_seal import harness            # noqa: F401  (module fixture: SimTPM + Verifier)
from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import checks
from tgos.policy import cmdline as kcmd
from tgos.policy.checks import FAIL, NA, PASS, UNKNOWN, WARN, Check, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys
from tgos.status import collectors

WK = WellKnownKeys.load()
VM = "tgos-dev-protected"
VEC = S.VEC / VM
PROTECTED_ARGV = cs.STOCK_ARGV + cs.PROTECTED
EPIC = ("TPM-1", "MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1")


# --- helpers -----------------------------------------------------------------------------------------------------
def remeasure(extra: str) -> tuple[bytes, bytes, dict[int, bytes], str]:
    """The genuine protected boot with `extra` appended to GRUB's linux line: both PCR 8 events redone as GRUB measures
    them, the IMA boot_aggregate and PCR 10 recomputed - an honest boot of that command line."""
    raw = S.raw_log(VM)
    edits, body = {}, ""
    for e in tcg.parse(raw).by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        if not text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            continue
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        new = text[len(prefix):] + (" " + extra if extra else "")
        edits[e.index] = S.tcg_event(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
        if prefix == "kernel_cmdline: ":
            body = new
    log_bytes = S.rewrite(raw, edits)
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(VM), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(VM)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return log_bytes, ima_bytes, pcrs, body


def runtime_txt(extra: str = "") -> dict:
    kernel, cmdline, lockdown, lsm = (VEC / "runtime.txt").read_text().splitlines()[:4]
    return {"kernel_release": kernel, "proc_cmdline": cmdline + (" " + extra if extra else ""),
            "lockdown": lockdown.split("[", 1)[1].split("]", 1)[0], "lsm": lsm.split(","), "virtualization": "kvm"}


def verdict(res: dict) -> dict:
    return res["verdicts"]["eac_linux_v2_platform_requirements"]


def appraise_vector(harness, extra: str = "", runtime: dict | None = None) -> dict:
    log_bytes, ima_bytes, pcrs, _ = remeasure(extra)
    return S.appraise(harness, VM, log_bytes, pcrs, ima_bytes, runtime=runtime or runtime_txt(extra))


def local_pm2(record_changes: dict | None = None, argv: list[str] | None = None, **runtime):
    """Local appraisal (cs.appraise adds the honest enforcement facts) with the PM-2 record modified."""
    argv = argv or PROTECTED_ARGV
    fields = P.enforcement_ok(" ".join(argv))
    if record_changes:
        fields = P.with_record(fields, **record_changes)
    return cs.appraise(argv, "local", **dict(fields, **runtime))


# === D-009: one definition of what the verdict counts ==============================================================
def test_verdict_counts_epics_twelve_plus_k6_pm2_and_k10():
    assert checks.VERDICT_CHECKS == EPIC + ("K-6", "PM-2", "K-10")
    assert tuple(checks.EAC_V2_CHECKS) == checks.VERDICT_CHECKS          # the former name is the whole set now
    passing = [Check(i, i, PASS, "measured", "") for i in EPIC]
    v = eac_v2_verdict(passing)
    assert v["state"] == "not_met" and v["not_evaluated"] == ["K-6", "PM-2", "K-10"]     # missing means not met
    for note in ("Epic's published", "K-6", "PM-2", "K-10", "Not an Easy Anti-Cheat decision"):
        assert note in v["note"], v["note"]
    assert v["counted_checks"] == list(checks.VERDICT_CHECKS)
    full = passing + [Check("K-6", "", PASS, "measured", ""), Check("PM-2", "", NA, "measured", ""),
                      Check("K-10", "", NA, "measured", "")]
    assert eac_v2_verdict(full)["state"] == "met"
    for gate in ("K-6", "PM-2", "K-10"):
        for status, key in ((FAIL, "failing"), (UNKNOWN, "unverified")):
            v = eac_v2_verdict([c if c.id != gate else Check(gate, "", status, "measured", "") for c in full])
            assert v["state"] == "not_met" and v[key] == [gate], (gate, status, v)
    k6_warn = [c if c.id != "K-6" else Check("K-6", "", WARN, "measured", "") for c in full]
    assert eac_v2_verdict(k6_warn)["state"] == "met"                    # advisory K-6 findings do not count
    for info in ("PM-1", "K-7", "K-8", "K-9", "IO-2", "CPU-1", "VIRT-1", "MB-3"):    # stay informational
        assert eac_v2_verdict(full + [Check(info, "", FAIL, "runtime", "")])["state"] == "met", info


# === F1 / IMG-1: K-6 counts - the genuine protected boot, re-measured, through the real Verifier ===================
def test_remeasure_method_reproduces_the_genuine_vector():
    log0, ima0, pcrs0, _ = remeasure("")
    assert log0 == S.raw_log(VM) and ima0 == S.raw_ima(VM)
    q = S.quoted_pcrs(VM)
    assert pcrs0[8] == q[8] and pcrs0[10] == q[10]


def test_genuine_protected_vector_stays_met_on_virtual_tpm(harness):
    res = appraise_vector(harness)
    c = S.by_id(res)
    assert verdict(res)["state"] == "met_on_virtual_tpm", [(x["id"], x["status"]) for x in res["checks"]]
    assert c["K-6"]["status"] == PASS and c["PM-2"]["status"] == NA      # an agent that reports nothing: n/a
    assert "not reported; cannot be proven remotely" in c["PM-2"]["detail"]


F1_GATING = ["init=/bin/sh", "rdinit=/sbin/evil", "rd.break", "rd.shell", "systemd.debug_shell", "kgdboc=ttyS0,115200",
             "kgdbwait", "mem=4G", "memmap=1M$0x1000", "rodata=off", "efi=no_disable_early_pci_dma", "nokaslr",
             "nosmep", "mitigations=off", "debugfs=on", "proc_mem.force_override=always",
             # IMG-1 (measured variant): unit-control words on the protected line
             "systemd.mask=tgos-protected-hardening.service", "systemd.mask=tgos-protected-sysctl.service",
             "systemd.unit=emergency.target", "systemd.wants=debug-shell.service", "SYSTEMD_SULOGIN_FORCE=1",
             "emergency"]


@pytest.mark.parametrize("extra", F1_GATING)
def test_f1_measured_weakening_or_unit_control_parameter_is_not_met(harness, extra):
    """Review F1 (round 3: 18 parameters gave met_on_virtual_tpm with K-6 FAIL) and IMG-1 part A (systemd.mask=
    tgos-protected-hardening.service gave met_on_virtual_tpm with K-6 PASS)."""
    res = appraise_vector(harness, extra)
    c, v = S.by_id(res), verdict(res)
    assert res["boot"]["boot_seal"]["state"] == "ok"                     # an honest boot of that line: sealed
    assert c["K-6"]["status"] == FAIL and c["K-6"]["basis"] == "measured", c["K-6"]["detail"]
    assert v["state"] == "not_met" and "K-6" in v["failing"], v
    assert c["K-6"]["evidence"]["counted"], c["K-6"]["evidence"]


@pytest.mark.parametrize("extra, why", [
    ("vfio_pci.ids=10de:2484", "VFIO user mapped"),
    ("ima_appraise=off", "ignores ima_appraise"),
])
def test_k6_review_advisory_entries_are_reported_but_not_counted(harness, extra, why):
    """D-009 review of every DANGEROUS entry: vfio_pci.ids (the IOMMU translates, IO-1 counts; the unsafe VFIO modes
    stay counted) and ima_appraise= (no-op under Secure Boot; nothing in the verdict relies on appraisal) are reported
    as a WARN with the reason, and do not count."""
    res = appraise_vector(harness, extra)
    c = S.by_id(res)
    assert c["K-6"]["status"] == WARN and why in c["K-6"]["detail"] and "not counted" in c["K-6"]["detail"]
    assert verdict(res)["state"] == "met_on_virtual_tpm"


# === IMG-1: every spelling of the unit-control / debug words counts on a protected line =============================
IMG1_WORDS = [
    "systemd.mask=tgos-protected-hardening.service", "rd.systemd.mask=tgos-protected-hardening.service",
    "systemd.unit=emergency.target", "rd.systemd.unit=emergency.target", "systemd.wants=debug-shell.service",
    "rd.systemd.wants=debug-shell.service", "systemd.run=/usr/bin/true", "systemd.run_success_action=none",
    "systemd.run-failure-action=none", "systemd.setenv=LD_PRELOAD=/x.so", "rd.systemd.setenv=X=1",
    "systemd.confirm_spawn", "systemd.confirm-spawn=1", "systemd.service_watchdogs=0", "systemd.service-watchdogs=no",
    "systemd.debug_shell", "systemd.debug-shell=tty1", "rd.systemd.debug_shell", "rd.systemd.debug-shell=1",
    "systemd.crash_shell", "systemd.crash-shell=yes", "systemd.crash_chvt=2", "systemd.crash_reboot",
    "systemd.crash_action=reboot", "systemd.set_credential=sysctl.extra:kernel.yama.ptrace_scope=0",
    "systemd.set_credential_binary=systemd.unit-dropin.tgos-protected-hardening.service:W1NlcnZpY2VdCg==",
    "systemd.default_debug_tty=tty1", "systemd.mount-extra=/dev/sdb1:/usr/libexec/tgos", "mount.usr=/dev/sdb1",
    "mount.usrfstype=ext4", "mount.usrflags=rw", "systemd.break=pre-basic", "rd.systemd.break", "rd.cmdline=ask",
    "emergency", "rescue", "single", "s", "S", "1", "-s", "-b", "rd.emergency", "rd.rescue",
    "SYSTEMD_SULOGIN_FORCE=1", "SYSTEMD_UNIT_PATH=/run/x", "LD_PRELOAD=/usr/lib64/libx.so", "LD_LIBRARY_PATH=/tmp",
    "kgdbcon", "kgdboc_earlycon=uart8250,io,0x3f8", "ekgdboc=ttyS0", "kgdbts=V1F100", "kgdboc.kgdboc=ttyS0",
]


@pytest.mark.parametrize("word", IMG1_WORDS)
def test_img1_unit_control_and_debug_words_count_on_a_protected_line(word):
    _, c, v = cs.appraise(PROTECTED_ARGV + [word])
    assert c["K-6"].status == FAIL, (word, c["K-6"].detail)
    assert v["state"] == "not_met" and "K-6" in v["failing"], (word, v)


@pytest.mark.parametrize("word", ["systemd.unit=multi-user.target", "systemd.mask=foo.service", "emergency",
                                  "systemd.wants=sshd.service", "SYSTEMD_SULOGIN_FORCE=1", "mount.usr=/dev/sdb1"])
def test_img1_unit_control_words_are_not_judged_off_protected_lines(word):
    """A distribution may boot with its own systemd.unit=/systemd.mask=: off TGOS protected lines only the words that
    give a shell or a debugger on any system (DANGEROUS) count."""
    general = [a for a in cs.without("tgos.mode")]
    assert not kcmd.parse(" ".join(general + [word])).protected
    _, c, _ = cs.appraise(cs.STOCK_ARGV + general + [word])
    assert c["K-6"].status == PASS, (word, c["K-6"].detail)


HONEST = [
    "quiet", "rhgb", "splash", "console=tty0", "console=ttyS0,115200n8", "3", "plymouth.enable=0", "rd.plymouth=0",
    "systemd.show_status=0", "systemd.log_level=info", "rd.udev.log_level=3", "systemd.firstboot=off",
    "rd.luks.uuid=luks-0f5e3a3e-6c2b-4c7e-9d6c-0a1b2c3d4e5f rd.luks.options=discard",
    "rd.driver.blacklist=nouveau modprobe.blacklist=nouveau nvidia-drm.modeset=1 nvidia-drm.fbdev=1",
    # (the image's build makes modprobe.blacklist= of Bazzite's module_blacklist=hid_sensor_hub, D-243)
    "amdgpu.ppfeaturemask=0xfffd7fff modprobe.blacklist=hid_sensor_hub amdgpu.dcdebugmask=0x410 acpi=strict "
    "tsc=directsync video=eDP-1:panel_orientation=left_side_up plymouth.use-simpledrm=0 loglevel=0 "
    "drm.edid_firmware=eDP-1:edid/aokzoea1ar07_edid.bin",
    "resume=UUID=0f5e3a3e-6c2b-4c7e-9d6c-0a1b2c3d4e5f zswap.enabled=1 preempt=full split_lock_detect=off",
    "amd_pstate=active amd_iommu=on",
]


@pytest.mark.parametrize("extra", HONEST)
def test_honest_protected_lines_keep_k6_and_the_verdict(extra):
    """Bazzite's hardware kargs (bazzite-hardware-setup), the NVIDIA variant's, LUKS, console/quiet/rhgb/splash and
    common user kargs: no false fail from the round-4 K-6 additions (remote and local)."""
    for mode in ("remote", "local"):
        _, c, v = cs.appraise(PROTECTED_ARGV + extra.split(), mode)
        assert c["K-6"].status == PASS and v["state"] == "met", (mode, extra, c["K-6"].detail, v)


@pytest.mark.parametrize("word", ["mitigations=off", "init_on_alloc=0", "clearcpuid=avx512f", "nousershstk",
                                  "hardened_usercopy=off", "memmap=64M$0x12000000", "efi=noruntime", "nokaslr",
                                  "vsyscall=emulate", "vsyscall=emulate vsyscall=none"])
def test_honest_but_weakening_parameters_now_fail_the_verdict(word):
    """Deliberate (listed in false_fail_risks): honest-but-weakening parameters count since K-6 gates the verdict."""
    _, c, v = cs.appraise(PROTECTED_ARGV + word.split())
    assert c["K-6"].status == FAIL and v["state"] == "not_met" and "K-6" in v["failing"], (word, c["K-6"].detail)
    _, c, v = cs.appraise(cs.STOCK_ARGV + cs.without("tgos.mode") + word.split())     # every distribution: same rule
    assert c["K-6"].status == FAIL and v["state"] == "not_met", word


@pytest.mark.parametrize("word, counted", [
    ("vfio.enable_unsafe_noiommu_mode=1", True), ("vfio.enable_unsafe_noiommu_mode", True),
    ("vfio.enable_unsafe_noiommu_mode=0", False), ("vfio_pci.disable_denylist=Y", True),
    ("systemd.debug_shell=off", False), ("systemd.debug_shell=n", False), ("rd.shell=0", False),
    ("rd.shell=false", True),          # dracut's getargbool() knows only 0/no/off: 'false' ENABLES the shell
    ("rd.shell=NO", True), ("selinux=0", False), ("enforcing=0x0", False), ("lockdown=none", False),
    ("rodata=n", True), ("rodata=on", False), ("init_on_alloc=no", True),
    # E-644: xonly is the kernel's default and none is stricter; only emulate clears LASS (vsyscall_setup(), Linux 7.3)
    ("vsyscall=emulate", True), ("vsyscall=xonly", False), ("vsyscall=none", False), ("vsyscall", False),
    ("rodata=full", True),   # arm64's word; a kernel that reads rodata= with kstrtobool() takes 'f' as false (v5.19+)
])
def test_k6_reads_values_like_their_parsers(word, counted):
    k6 = kcmd.k6_findings(kcmd.parse(" ".join(PROTECTED_ARGV + [word])))
    assert bool(k6.gating) == counted, (word, k6)


# === IMG-3: sysctl paths are confined to /proc/sys; odd sysctl words are not clean ====================================
@pytest.mark.parametrize("word, path", [
    ("sysctl..run.example.target", "run/example/target"), ("sysctl//run/example/target", "run/example/target"),
    ("sysctl./run.x", "run/x"), ("sysctl.a..b", "a/b"), ("sysctl/../../etc/x", "etc/x"),
    ("sysctl..sys.kernel.mm.transparent_hugepage.khugepaged.defrag", "sys/kernel/mm/transparent_hugepage/khugepaged/defrag"),
    ("sysctl.kernel.yama.ptrace_scope", "kernel/yama/ptrace_scope"), ("sysctl/kernel/yama/ptrace_scope", "kernel/yama/ptrace_scope"),
    ("sysctl.a.", None), ("sysctl.", None), ("sysctl//", None), ("sysctlx.y", None),
])
def test_img3_sysctl_path_is_relative_and_below_proc_sys(word, path):
    """The kernel opens "sys/<rest, '.' -> '/'>" below its own proc mount; repeated '/' collapse, a trailing one names a
    directory. Round 3 returned '/run/example/target', and Path('/proc/sys') / that left /proc/sys."""
    p = kcmd.sysctl_path(word)
    assert p == path, (word, p)
    if p is not None:
        assert not p.startswith("/") and "" not in p.split("/") and ".." not in p.split("/")
        assert os.path.normpath(Path("/proc/sys") / p).startswith("/proc/sys/")


@pytest.mark.parametrize("word", ["sysctl..run.example.target=1", "sysctl//kernel/yama/ptrace_scope=0",
                                  "sysctl.kernel.yama.ptrace_scope.=1"])
def test_img3_odd_sysctl_word_is_a_clean_line_problem_on_a_protected_line(word):
    _, c, v = cs.appraise(PROTECTED_ARGV + [word])
    assert c["MB-2"].status == FAIL and "not in canonical form" in c["MB-2"].detail, c["MB-2"].detail
    assert c["K-6"].status == FAIL and v["state"] == "not_met"
    assert "rpm-ostree kargs --delete=" + word.split("=")[0] in c["MB-2"].remediation, c["MB-2"].remediation


def test_img3_collector_reads_sysctls_below_proc_sys_only(tmp_path):
    """A sysctl word with an empty component on /proc/cmdline is read where the kernel wrote it (proc/sys/run/...), never
    at /run/... (the round-3 path)."""
    root = tmp_path / "root"
    (root / "proc/sys/run/example").mkdir(parents=True)
    (root / "proc/sys/run/example/target").write_text("inside\n")
    (root / "run/example").mkdir(parents=True)
    (root / "run/example/target").write_text("OUTSIDE\n")
    values = collectors.collect_sysctl_values(b"BOOT_IMAGE=/vmlinuz sysctl..run.example.target=1\n", str(root))
    assert values["run/example/target"] == "inside"
    assert all(not k.startswith("/") for k in values)


# === IMG-2: dmesg_restrict, ldisc_autoload, drift in K-9 ===========================================================
def test_img2_runtime_state_has_dmesg_restrict_and_ldisc_autoload_defaulting_to_not_reported():
    rt = RuntimeState()
    assert rt.dmesg_restrict is None and rt.ldisc_autoload is None and rt.sysctl_values is None
    assert rt.protected_enforcement is None


def test_img2_k9_reports_dmesg_restrict_ldisc_autoload_and_drift():
    _, c, _ = cs.appraise(PROTECTED_ARGV, "local")
    assert c["K-9"].status == PASS, c["K-9"].detail
    _, c, _ = cs.appraise(PROTECTED_ARGV, "local", dmesg_restrict=0)
    assert c["K-9"].status == WARN and "dmesg_restrict=0" in c["K-9"].detail
    _, c, _ = cs.appraise(PROTECTED_ARGV, "local", ldisc_autoload=1)
    assert c["K-9"].status == WARN and "dev.tty.ldisc_autoload=1" in c["K-9"].detail
    # Bazzite's `ujust reisub` restarts systemd-sysctl: yama-ptrace-enable's sysctl.d sets ptrace_scope 0 again
    _, c, _ = cs.appraise(PROTECTED_ARGV, "local", ptrace_scope=0)
    assert c["K-9"].status == WARN and "sysctl.kernel.yama.ptrace_scope: measured 1, running 0" in c["K-9"].detail
    assert c["K-9"].evidence["drift"] == [{"sysctl": "sysctl.kernel.yama.ptrace_scope", "measured": "1", "running": "0"}]


# === PM-2: local (basis runtime) ===================================================================================
def test_pm2_local_honest_protected_boot_passes():
    _, c, v = local_pm2()
    assert c["PM-2"].status == PASS and c["PM-2"].basis == "runtime", c["PM-2"].detail
    assert v["state"] == "met"


@pytest.mark.parametrize("changes, text", [
    ({"hardening": None}, "protected-hardening.json is missing"),
    ({"hardening": P.hardening_file(boot_id=None)}, "older tgos"),
    ({"hardening": P.hardening_file(boot_id="00000000-0000-0000-0000-000000000000")}, "another boot"),
    ({"hardening": P.hardening_file(result="degraded", active=False)}, "reports result 'degraded'"),
    ({"hardening_error": "not valid JSON: Expecting value"}, "unreadable"),
    ({"pid1_capbnd": P.CAPBND_FULL}, "PID 1's capability bounding set still contains CAP_SYS_RAWIO"),
    ({"usermodehelper_bset": P.UMH_FULL}, "usermode-helper bounding set still contains CAP_SYS_RAWIO"),
    ({"rawio_holders": [{"pid": 467, "comm": "plymouthd", "sets": ["CapBnd"]}], "rawio_holders_total": 1}, "467:plymouthd"),
    ({"sysctl": None}, "protected-sysctl.json is missing"),
    ({"units": {u: {"mask_files": ["/etc/systemd/system/" + u + " -> /dev/null"]} for u in P.PM2_UNITS}}, "is masked"),
    ({"units": {u: {"mask_files": [], "load_state": "masked"} for u in P.PM2_UNITS}}, "is masked"),
    ({"units": {u: {"mask_files": [], "active_state": "failed", "result": "exit-code"} for u in P.PM2_UNITS}}, "failed"),
])
def test_pm2_local_fails_when_enforcement_is_not_in_force(changes, text):
    """IMG-1 part B (an /etc mask: no PCR covers it), L4 (a live holder from before the drop), and every other way the
    lock of this boot can be missing. Each names the reason; the verdict is not met."""
    _, c, v = local_pm2(changes)
    assert c["PM-2"].status == FAIL and text in c["PM-2"].detail, c["PM-2"].detail
    assert v["state"] == "not_met" and v["failing"] == ["PM-2"], v
    assert c["PM-2"].remediation


@pytest.mark.parametrize("changes, masked", [
    ({"sysctl": None}, False), ({"hardening": None}, False),
    ({"units": {u: {"mask_files": [], "active_state": "failed", "result": "exit-code"} for u in P.PM2_UNITS}, "sysctl": None}, False),
    ({"units": {u: {"mask_files": [], "load_state": "masked"} for u in P.PM2_UNITS}, "sysctl": None, "hardening": None}, True)])
def test_pm2_a_unit_is_unmasked_only_where_it_is_masked(changes, masked):
    """A missing result file can mean a mask or a failure, so the check says both words. The advice was then to unmask a unit that only had failed: a command that does nothing (E-760)."""
    c = local_pm2(changes)[1]["PM-2"]
    assert ("Unmask the units" in c.remediation) is masked and "Reboot into Protected Gaming Mode" in c.remediation, c.remediation


def test_pm2_local_measured_sysctl_drift_fails_and_names_key_measured_and_running():
    _, c, v = local_pm2(ptrace_scope=0)
    assert c["PM-2"].status == FAIL and v["failing"] == ["PM-2"]
    assert "sysctl.kernel.yama.ptrace_scope: measured 1, running 0" in c["PM-2"].detail, c["PM-2"].detail
    assert "restart tgos-protected-sysctl" in c["PM-2"].remediation


def test_pm2_l4_holder_that_has_exited_does_not_fail_one_still_running_does():
    recorded = [{"pid": 467, "comm": "plymouthd"}]
    _, c, _ = local_pm2({"hardening": P.hardening_file(holders=recorded)})
    assert c["PM-2"].status == PASS and "have exited since: 467:plymouthd" in c["PM-2"].detail, c["PM-2"].detail
    _, c, _ = local_pm2({"hardening": P.hardening_file(holders=recorded),
                         "rawio_holders": [{"pid": 467, "comm": "plymouthd", "sets": ["CapPrm", "CapEff", "CapBnd"]}],
                         "rawio_holders_total": 1})
    assert c["PM-2"].status == FAIL and "467:plymouthd (recorded at the drop)" in c["PM-2"].detail
    assert "login screen" in c["PM-2"].remediation


def test_pm2_l4_a_reused_pid_is_not_taken_for_the_recorded_holder():
    """The image records holders with /proc/PID/stat starttime; a live holder with the same PID but another starttime
    is a different process (still a live holder, so still a failure, but not 'recorded at the drop')."""
    record = {"hardening": P.hardening_file(holders=[{"pid": 467, "comm": "plymouthd", "starttime": 512}]),
              "rawio_holders": [{"pid": 467, "comm": "evil", "starttime": 90210, "sets": ["CapBnd"]}],
              "rawio_holders_total": 1}
    _, c, _ = local_pm2(record)
    assert c["PM-2"].status == FAIL and "467:evil" in c["PM-2"].detail
    assert "recorded at the drop" not in c["PM-2"].detail
    record["rawio_holders"] = [{"pid": 467, "comm": "plymouthd", "starttime": 512, "sets": ["CapBnd"]}]
    _, c, _ = local_pm2(record)
    assert "467:plymouthd (recorded at the drop)" in c["PM-2"].detail


def test_pm2_local_facts_not_collected_fail_closed():
    _, c, v = cs.appraise(PROTECTED_ARGV, "local", protected_enforcement=None)
    assert c["PM-2"].status == FAIL and "not collected" in c["PM-2"].detail and v["state"] == "not_met"
    _, c, _ = local_pm2({"pid1_capbnd": None, "rawio_holders": None})
    assert c["PM-2"].status == FAIL and "not collected: PID 1's capability bounding set" in c["PM-2"].detail


@pytest.mark.parametrize("mode", ["local", "remote"])
def test_pm2_is_not_applicable_off_tgos_protected_boots(mode):
    general = cs.STOCK_ARGV + cs.without("tgos.mode") + ["tgos.mode=general"]
    for argv in (general, cs.STOCK_ARGV + cs.without("tgos.mode")):
        _, c, v = cs.appraise(argv, mode, protected_enforcement=None)
        assert c["PM-2"].status == NA and c["PM-2"].basis == "measured" and "does not apply" in c["PM-2"].detail
        assert "PM-2" not in v["failing"] + v["unverified"] + v["not_evaluated"]


# === PM-2: remote (attester-reported; can only add a failure) - real Verifier, genuine protected vector ===========
def _body() -> str:
    return remeasure("")[3]


def test_pm2_remote_reported_ok_passes_attester_reported(harness):
    res = appraise_vector(harness, runtime=dict(runtime_txt(), **P.enforcement_ok(_body())))
    c = S.by_id(res)
    assert c["PM-2"]["status"] == PASS and c["PM-2"]["basis"] == "attester-reported", c["PM-2"]["detail"]
    assert verdict(res)["state"] == "met_on_virtual_tpm"


def test_the_dashboard_legend_does_not_deny_the_remote_pm2_pass(harness):
    """KI-41: the dashboard explained the basis "attester-reported" as one that can never make a check pass, while the
    remote PM-2 above passes on exactly that basis. The explanation must name that pass and say what it is worth."""
    from tgos.dashboard import model as M
    res = appraise_vector(harness, runtime=dict(runtime_txt(), **P.enforcement_ok(_body())))
    pm2 = S.by_id(res)["PM-2"]
    assert pm2["status"] == PASS
    kind, label, text = M.basis_info(pm2["basis"])
    assert (kind, label) == ("attester", "ATTESTER-REPORTED")
    flat = " ".join(text.lower().split())
    sentences = [s for s in re.split(r"(?<=[.:;])\s+", flat) if s]
    # review of E-216: no sentence may deny a pass in other words either ("cannot make a check pass", ...)
    denial = re.compile(r"\b(never|cannot|can't|can not|not able to|unable to)\b[^.]{0,40}\b(make|yield|give|let)\b"
                        r"[^.]{0,30}\bpass")
    assert not [s for s in sentences if denial.search(s)], text
    # the one check that passes on it is named where the pass is, and what the verdict counts that pass as
    assert any("pm-2" in s and "passes" in s for s in sentences), text
    assert any("counts" in s and "n/a" in s for s in sentences), text
    assert {"kind": "attester", "label": "ATTESTER-REPORTED", "text": text} in [
        {k: b.get(k) for k in ("kind", "label", "text")} for b in M.legend()["basis"]]


@pytest.mark.parametrize("changes, text", [
    ({"units": {u: {"mask_files": ["/etc/systemd/system/" + u + " -> /dev/null"]} for u in P.PM2_UNITS}}, "is masked"),
    ({"pid1_capbnd": P.CAPBND_FULL}, "CAP_SYS_RAWIO"),
    ({"hardening": None}, "is missing"),
])
def test_pm2_remote_reported_failing_fails(harness, changes, text):
    rt = dict(runtime_txt(), **P.with_record(P.enforcement_ok(_body()), **changes))
    res = appraise_vector(harness, runtime=rt)
    c = S.by_id(res)
    assert c["PM-2"]["status"] == FAIL and c["PM-2"]["basis"] == "attester-reported" and text in c["PM-2"]["detail"]
    assert verdict(res)["state"] == "not_met" and verdict(res)["failing"] == ["PM-2"]


def test_pm2_remote_reported_drift_fails(harness):
    rt = dict(runtime_txt(), **P.enforcement_ok(_body()))
    rt["sysctl_values"] = dict(rt["sysctl_values"], **{"kernel/yama/ptrace_scope": "0"})
    res = appraise_vector(harness, runtime=rt)
    c = S.by_id(res)
    assert c["PM-2"]["status"] == FAIL and "measured 1, running 0" in c["PM-2"]["detail"]


@pytest.mark.parametrize("bad", [{"pid1_capbnd": None}, {"units": "masked?"}, {"rawio_holders": "none"}])
def test_pm2_remote_incomplete_report_is_unknown(harness, bad):
    rt = dict(runtime_txt(), **P.with_record(P.enforcement_ok(_body()), **bad))
    res = appraise_vector(harness, runtime=rt)
    c = S.by_id(res)
    assert c["PM-2"]["status"] == UNKNOWN and "not reported" in c["PM-2"]["detail"], c["PM-2"]["detail"]
    assert verdict(res)["state"] == "not_met" and verdict(res)["unverified"] == ["PM-2"]


@pytest.mark.parametrize("junk", ["yes", 1, ["ok"], {"schema": 7, "units": [1, 2], "hardening": "ok"}])
def test_pm2_remote_junk_from_the_attester_never_passes(harness, junk):
    rt = dict(runtime_txt(), **P.enforcement_ok(_body()))
    rt["protected_enforcement"] = junk
    res = appraise_vector(harness, runtime=rt)
    assert S.by_id(res)["PM-2"]["status"] in (FAIL, UNKNOWN) and verdict(res)["state"] == "not_met"


@pytest.mark.parametrize("vm, expected", [("tgos-dev-general", "not_met"), ("fc45-generic", "not_met"),
                                          ("fc45-uki", "not_met"), ("tgos-0.1.8-general", "not_met")])
def test_genuine_non_protected_vectors_keep_their_verdicts_and_pm2_is_na(harness, vm, expected):
    res = S.appraise(harness, vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime={"virtualization": "kvm"})
    assert verdict(res)["state"] == expected
    assert S.by_id(res)["PM-2"]["status"] in (NA, UNKNOWN) and "PM-2" not in verdict(res)["failing"]


# === IMG-1 part B / L4: the collector on a fake root (the unmeasured /etc mask that `tgos status` missed) ==========
def _fake_root(base: Path, masked: bool) -> Path:
    kernel, cmdline, lockdown, lsm = (VEC / "runtime.txt").read_text().splitlines()[:4]
    root = base / ("masked" if masked else "lock-active")
    measured = P.measured_sysctls(kcmd.parse(cmdline))
    files = {"proc/cmdline": cmdline + "\n", "proc/sys/kernel/osrelease": kernel + "\n",
             # as evidence/fixes/round3/review/image/r1_mask_lock_unseen.py's fake root (the genuine VM's values)
             "etc/os-release": 'NAME="TGOS"\nID=tgos\nVERSION_ID="45"\n',
             "sys/kernel/security/lockdown": lockdown + "\n", "sys/kernel/security/lsm": lsm,
             "sys/module/module/parameters/sig_enforce": "Y\n", "proc/sys/kernel/tainted": "0\n",
             "sys/fs/selinux/enforce": "1", "proc/sys/kernel/randomize_va_space": "2\n",
             "sys/firmware/acpi/tables/DMAR": "", "sys/class/tpm/tpm0/tpm_version_major": "2\n",
             "sys/kernel/security/tpm0/binary_bios_measurements": "", "sys/class/dmi/id/chassis_type": "1\n",
             "proc/cpuinfo": "vendor_id\t: GenuineIntel\nflags\t\t: fpu smep smap umip hypervisor\n",
             # round 4: what PM-2 reads
             "proc/sys/kernel/random/boot_id": P.BOOT_ID + "\n",
             "proc/sys/kernel/usermodehelper/bset": (P.UMH_FULL if masked else P.UMH_DROPPED) + "\n",
             "proc/sys/dev/tty/ldisc_autoload": ("1" if masked else "0") + "\n",
             "proc/sys/kernel/yama/ptrace_scope": ("0" if masked else "1") + "\n"}
    for n in range(6):
        files[f"sys/kernel/iommu_groups/{n}/type"] = "DMA\n"
    for path, value in measured.items():
        files.setdefault("proc/sys/" + path, value + "\n")

    def proc(pid: int, comm: str, capbnd: str, flags: int = 0x400100, ns: str = "user:[4026531837]",
             capeff: str = "0000000000000000", tasks: dict | None = None):
        status = (f"Name:\t{comm}\nState:\tS (sleeping)\nCapInh:\t0000000000000000\nCapPrm:\t{capeff}\n"
                  f"CapEff:\t{capeff}\nCapBnd:\t{capbnd}\nCapAmb:\t0000000000000000\n")
        files[f"proc/{pid}/status"] = status
        files[f"proc/{pid}/stat"] = f"{pid} ({comm}) S 1 {pid} {pid} 0 -1 {flags} 0 0 0 0 0 0 0 0 20 0 1 0 100\n"
        links.append((f"proc/{pid}/ns/user", ns))
        for tid, (tcapeff, tns) in (tasks or {}).items():
            files[f"proc/{pid}/task/{tid}/status"] = status.replace(f"CapEff:\t{capeff}", f"CapEff:\t{tcapeff}")
            links.append((f"proc/{pid}/task/{tid}/ns/user", tns))

    links: list[tuple[str, str]] = []
    pid1 = P.CAPBND_FULL if masked else P.CAPBND_DROPPED      # systemd drops it from its own sets too (right_now)
    proc(1, "systemd", pid1, capeff=pid1)
    proc(2, "kthreadd", P.CAPBND_FULL, flags=0x208040, capeff=P.CAPBND_FULL)          # kernel thread: excluded
    proc(900, "bwrap", P.CAPBND_FULL, ns="user:[4026532611]", capeff=P.CAPBND_FULL)    # child user namespace
    proc(3000, "steam", P.CAPBND_DROPPED)                                              # started after the drop
    proc(3100, "game", P.CAPBND_DROPPED, tasks={3100: ("0000000000000000", "user:[4026531837]"),
                                                3101: ("0000000000000000", "user:[4026531837]")})
    if masked:   # what a mask leaves: no result files, a pre-drop holder still running, a thread keeping RAWIO
        proc(467, "plymouthd", P.CAPBND_FULL, capeff=P.CAPBND_FULL)
        proc(1100, "helper", P.CAPBND_DROPPED, tasks={1100: ("0000000000000000", "user:[4026531837]"),
                                                      1101: ("0000000000020000", "user:[4026531837]")})
        links.append(("etc/systemd/system/tgos-protected-hardening.service", "/dev/null"))
    else:
        files["run/tgos/protected-hardening.json"] = json.dumps(P.hardening_file(holders=[{"pid": 467, "comm": "plymouthd"}]))
        files["run/tgos/protected-sysctl.json"] = json.dumps(P.sysctl_file(kcmd.parse(cmdline)))
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    for rel, target in links:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(target, p)
    return root


def test_l4_collector_finds_live_rawio_holders_in_the_initial_user_namespace_only(tmp_path):
    holders, total, err = collectors.rawio_holders(str(_fake_root(tmp_path, masked=True)))
    assert err is None
    # PID 1 (bounding set not dropped: masked), plymouthd (pre-drop), helper (a THREAD kept RAWIO in CapEff); not
    # kthreadd (kernel thread), not bwrap (a child user namespace: no capability in the initial one), not steam/game
    assert [(h["pid"], h["comm"]) for h in holders] == [(1, "systemd"), (467, "plymouthd"), (1100, "helper")], holders
    assert total == 3 and "CapEff" in holders[2]["sets"]
    holders, total, err = collectors.rawio_holders(str(_fake_root(tmp_path, masked=False)))
    assert err is None and holders == [] and total == 0


def _local_status(monkeypatch, root: Path):
    """What `tgos status` evaluates (cli.cmd_status): collect_runtime() on the fake root and the genuine protected
    vector's event log, IMA list, PCRs and MOK variables as the local measured boot."""
    monkeypatch.setattr(collectors, "read_pcrs_sysfs", lambda bank="sha256", pcrs=range(24): S.quoted_pcrs(VM))
    monkeypatch.setattr(collectors, "MOK_DIR", str(VEC / "mok"))
    rt = collectors.collect_runtime(root=str(root))
    rt.virtualization, rt.secure_boot_efivar, rt.setup_mode_efivar = "kvm", 1, 0   # root="/" only: as on the VM
    local = collectors.collect_local_measured_boot(str(VEC / "eventlog.bin"), str(VEC / "ima.bin"))
    found = evaluate(local.measured, rt, WK, local.context)
    return rt, {c.id: c for c in found}, eac_v2_verdict(found)


def test_img1_part_b_local_status_sees_the_unmeasured_mask(monkeypatch, tmp_path):
    """Review IMG-1 part B: `systemctl mask tgos-protected-hardening.service` (an /etc link no PCR covers) gave a
    byte-identical `tgos status` (met_on_virtual_tpm). Now the same genuine measured boot is met only while the lock of
    this boot is in force."""
    rt, c, v = _local_status(monkeypatch, _fake_root(tmp_path, masked=False))
    assert rt.protected_enforcement["schema"] == "tgos-pm2-facts/1" and rt.dmesg_restrict == 1
    assert c["PM-2"].status == PASS, c["PM-2"].detail
    assert "have exited since: 467:plymouthd" in c["PM-2"].detail          # L4: recorded at the drop, gone now
    assert v["state"] == "met_on_virtual_tpm", v
    rt, c, v = _local_status(monkeypatch, _fake_root(tmp_path, masked=True))
    assert c["PM-2"].status == FAIL and v["state"] == "not_met" and v["failing"] == ["PM-2"], v
    for text in ("protected-hardening.json is missing", "PID 1's capability bounding set still contains CAP_SYS_RAWIO",
                 "usermode-helper bounding set", "467:plymouthd", "1100:helper",
                 "tgos-protected-hardening.service is masked (/etc/systemd/system/tgos-protected-hardening.service -> "
                 "/dev/null)", "sysctl.kernel.yama.ptrace_scope: measured 1, running 0"):
        assert text in c["PM-2"].detail, (text, c["PM-2"].detail)
    assert c["K-9"].status == WARN and "dev.tty.ldisc_autoload=1" in c["K-9"].detail


# === FF3-2: TPM-1 remediation when the TPM answered but the EK chain is incomplete ===================================
def test_ff3_2_trust_store_gap_is_not_told_to_enable_the_tpm():
    mb = cs.appraise(PROTECTED_ARGV)[0]
    detail = ("TPM: INTC 0x00000000 (Intel PTT). EK certificate chain not established: no trusted issuer found for "
              "CN=www.intel.com,OU=OnDie CA CSME Intermediate CA")
    base = dict(mode="remote", tpm_trust="untrusted", quote_ok=True, log_bound=True, boot_seal="ok", tpm_detail=detail)
    tpm1 = {c.id: c for c in evaluate(mb, RuntimeState(), WK, EvalContext(ek_ok=False, ak_bound=True, **base))}["TPM-1"]
    assert tpm1.status == FAIL and "trust store" in tpm1.remediation and "Enable the TPM" not in tpm1.remediation
    assert "not a firmware setting" in tpm1.remediation.lower()
    mismatch = dict(base, tpm_detail="TPM: X. EK certificate chain not established: EK certificate public key does not "
                                     "match the TPM's endorsement key")
    tpm1 = {c.id: c for c in evaluate(mb, RuntimeState(), WK, EvalContext(ek_ok=False, ak_bound=True, **mismatch))}["TPM-1"]
    assert "does not belong to this TPM" in tpm1.remediation
    tpm1 = {c.id: c for c in evaluate(mb, RuntimeState(), WK, EvalContext(ek_ok=False, ak_bound=False, **base))}["TPM-1"]
    assert tpm1.remediation == checks.with_bitlocker_note(checks.REMEDIATION["tpm"])   # no AK proof: the TPM may really be off


# === FF3-5: IO-1 remediation for the firmware's own 'DMA Protection Disabled' event ================================
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_ff3_5_firmware_dma_protection_event_gets_a_firmware_remediation(mode):
    import test_policy_honesty as H
    log_bytes = H.with_pcr7_action(cs.log_for(PROTECTED_ARGV), H.DMA)
    _, c, v = H.evaluate_log(log_bytes, mode)
    io1 = c["IO-1"]
    assert io1.status == FAIL and v["state"] == "not_met"
    assert "Kernel DMA Protection" in io1.remediation and "Pre-boot DMA Protection" in io1.remediation
    assert "kernel parameters are not the cause" in io1.remediation, io1.remediation


# === FF3-9: no remediation recommends systemd-boot; MB-2 names what to remove =======================================
def test_ff3_9_no_remediation_recommends_systemd_boot():
    assert "systemd-boot" not in checks.REMEDIATION["measured"]
    cases = [PROTECTED_ARGV + ["sysctl..kernel.yama.ptrace_scope=0"], PROTECTED_ARGV + ["ima_template=ima"],
             PROTECTED_ARGV + ["bootconfig"], PROTECTED_ARGV + ["initcall_blacklist=init_ima"]]
    for argv in cases:
        for mode in ("remote", "local"):
            _, c, _ = cs.appraise(argv, mode)
            for cid in ("MB-1", "MB-2", "K-1", "K-6"):
                assert "systemd-boot" not in c[cid].remediation, (argv[-1], cid, c[cid].remediation)
            assert c["MB-2"].status == FAIL and argv[-1].split("=")[0] in c["MB-2"].remediation, (argv[-1], c["MB-2"].remediation)
