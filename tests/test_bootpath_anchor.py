"""Round 3 boot-path anchor: TGOS's protected policy must hold even when IMA never extended PCR 10 at boot.

Prover residual (prove-result.txt not_closed #1; evidence/fixes/prover2-probe-ima-not-extended-seal-bypass.txt): the IMA
boot_aggregate seal holds only if the kernel's IMA extended PCR 10 at boot. If IMA was kept from initialising
(initcall_blacklist, kdump-mode ima=off, IMA in TPM-bypass), root on a boot whose PCR 8 holds no GRUB command line can
append a well-formed GRUB chain to PCR 8 (and 4, 9) AND extend PCR 10 with a fabricated IMA list whose boot_aggregate
matches the forged log. Every end-to-end attack here runs through the REAL Verifier with the TPM holding exactly what
root can produce and the IMA list fabricated to match (seal 'ok'), so only the round-3 anchors can reject it:
  * PCR 4 (TPM-bound order): exactly shim -> allowlisted GRUB build -> one kernel, no boot attempt after the first;
  * PCR 7 (TPM-bound order): the firmware's 'db' boot-CA authority precedes shim's SbatLevel measurement;
  * the measured command line keeps IMA working (measured.ima_seal_params, checked against Linux v7.3.5);
  * PCR 9 (event labels only): GRUB's file measurements of the kernel and initrd, no Linux EFI-stub tags on that path.
Positive controls (the same fabricated-IMA conditions on a genuine protected boot) stay met_on_virtual_tpm.

Genuine data: tests/vectors/fc45-{generic,uki}; data/reference/grub-allowlist.json (Fedora 45 grub2-efi-x64 2.12-81 /
2.12-83, proven in evidence/fixes/round3/grub-allowlist-build.txt); tests/vectors/tgos-dev-* when the lead captured them.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import struct
import sys
from pathlib import Path

import lab_files
import pytest
import test_ima_seal as S

from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import cmdline as kcmd
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

ROOT = Path(__file__).resolve().parents[1]
VEC = ROOT / "tests" / "vectors"
GRUB_81 = "a1f4e105059c2816e6f1a3a961fb66ae8ad273fe6cbbb04b37053f7b7949ff78"   # Fedora 45 grub2-efi-x64 2.12-81.fc45
GRUB_83 = "f29ae65741d350a1d73be8230dbfda62c6c63bcb00992f9b36931340ab5448be"   # 2.12-83.fc45 (TGOS image payload)
GRUB_CC = "c6ba71eedb8ac9341c874c57f647c3bf05964660faad6c49971162f0fdee79ca"   # 2.12-83.fc45 cc/grubx64-cc.efi (no PCR 8)
LAB_GRUB = Path("/srv/tgos-lab/r3anchor-grub")            # verified RPMs unpacked by the round-3 build (lab only)
FORGED_IMAGE = "(hd0,gpt3)/boot/vmlinuz-7.2.11-300.fc45.x86_64"
FORGED_INITRD = "(hd0,gpt3)/boot/initramfs-7.2.11-300.fc45.x86_64.img"

def _refvalues():
    """tools/refvalues.py, loaded on first use (the end-to-end tests below also run against pre-round-3 code)."""
    spec = importlib.util.spec_from_file_location("refvalues_tool_r3", ROOT / "tools" / "refvalues.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod             # Python 3.13: @dataclass looks its own module up in sys.modules
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def vfy(tmp_path_factory):
    work = tmp_path_factory.mktemp("bootpath-anchor")
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, S.WK, work / "state")


# --- what root can produce when IMA never extended PCR 10 ------------------------------------------------------------
def fabricated_ima(log_bytes: bytes) -> bytes:
    """boot_aggregate = SHA-256(PCR 0..9 replayed from the uploaded log) plus ordinary-looking file measurements; root
    extends the TPM's PCR 10 (still at its reset value) with each entry."""
    out = S.ima_entry("ima-ng", [b"sha256:\x00" + S.aggregate(log_bytes), b"boot_aggregate\x00"])
    for f in (b"/usr/lib/systemd/systemd", b"/usr/lib64/libc.so.6", b"/usr/bin/bash"):
        out += S.ima_entry("ima-ng", [b"sha256:\x00" + hashlib.sha256(f).digest(), f + b"\x00"])
    return out


def tpm_pcrs(vm: str, log_bytes: bytes) -> dict[int, bytes]:
    """The TPM's PCRs: the vector's quoted values, with every replayed PCR exactly as the log under test extends it."""
    pcrs = S.quoted_pcrs(vm)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    return pcrs


def appraise_ima_off(vfy, vm: str, log_bytes: bytes, body: str) -> dict:
    """The real Verifier on `log_bytes` with PCR 10 = replay of a fabricated IMA list: the seal says 'ok'."""
    lst = fabricated_ima(log_bytes)
    pcrs = tpm_pcrs(vm, log_bytes)
    pcrs[10] = ima.parse(lst).replay_prefixes()[-1]
    res = S.appraise(vfy, vm, log_bytes, pcrs, lst, runtime=S.protected_runtime(body))
    assert res["quote"]["ok"] and S.by_id(res)["MB-1"]["status"] == PASS, res["quote"]
    assert res["boot"]["boot_seal"]["state"] == "ok", res["boot"]["boot_seal"]     # the seal no longer protects
    return res


def summary(res: dict) -> str:
    return json.dumps([(c["id"], c["status"], c["detail"][:160]) for c in res["checks"] if c["status"] != PASS])


def forged_grub_chain(body: str, pcr4: bool = True, pcr9: bool = True) -> list[bytes]:
    """A well-formed GRUB kernel load as root appends it: copies of the genuine GRUB vector's PCR 4 GRUB and kernel
    measurements, GRUB's 'linux' command with its paired kernel_cmdline, and GRUB's PCR 9 kernel/initrd file events."""
    gen = S.raw_log("fc45-generic")
    recs = {i: gen[a:b] for i, a, b in S.records(gen)}
    glog = tcg.parse(gen)
    out = [recs[e.index] for e in glog.by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION][1:] if pcr4 else []
    linux = ("linux " + body).encode()
    out += [S.tcg_event(8, tcg.EV_IPL, b"grub_cmd: " + linux + b"\x00", linux),
            S.tcg_event(8, tcg.EV_IPL, b"kernel_cmdline: " + body.encode() + b"\x00", body.encode())]
    initrd = ("initrd " + FORGED_INITRD).encode()
    out += [S.tcg_event(8, tcg.EV_IPL, b"grub_cmd: " + initrd + b"\x00", initrd)]
    if pcr9:
        out += [recs[e.index] for e in glog.by_pcr(9) if e.text() in (FORGED_IMAGE, FORGED_INITRD)]
    return out


def protected_body() -> str:
    return FORGED_IMAGE + " root=UUID=89f8a76e-bfd7-4e60-89f8-b1769a33429a ro console=tty0 console=ttyS0 " + S.protected_args()


def before_ebs(raw: bytes, recs: list[bytes]) -> bytes:
    """Cross-PCR order is not TPM-bound: put root's events before 'Exit Boot Services Invocation'."""
    ebs = next(e for e in tcg.parse(raw).events if e.pcr == 5 and e.text().startswith("Exit Boot Services Invocation"))
    return S.rewrite(raw, insert_before={ebs.index: b"".join(recs)})


def relabel(rec: bytes, etype: int, data: bytes) -> bytes:
    """Change what the digests do not cover (event type and data): replay is unchanged."""
    pcr, _t, count = struct.unpack_from("<III", rec, 0)
    p = 12
    for _ in range(count):
        p += 2 + {0x0004: 20, 0x000B: 32}[struct.unpack_from("<H", rec, p)[0]]
    return struct.pack("<III", pcr, etype, count) + rec[12:p] + struct.pack("<I", len(data)) + data


def image_event(path: str) -> bytes:
    """UEFI_IMAGE_LOAD_EVENT with a file-path device path (display only: not covered by the digest)."""
    fp = path.encode("utf-16-le") + b"\x00\x00"
    dp = bytes([4, 4]) + struct.pack("<H", 4 + len(fp)) + fp + bytes([0x7F, 0xFF, 4, 0])
    return struct.pack("<QQQQ", 0x1000, 0x2000, 0, len(dp)) + dp


def _local(raw: bytes):
    """Local evaluation with the log bound (the TPM holds exactly its replay) and the GRUB vector's MOK variables."""
    mb = measured.interpret(tcg.parse(raw), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    mv = {n: (VEC / "fc45-generic" / "mok" / n).read_bytes() for n in S.MOK_NAMES}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)
    rt = RuntimeState(**{k: v for k, v in S.protected_runtime(mb.kernel_cmdline.raw if mb.kernel_cmdline else "").items()
                         if k in RuntimeState.__dataclass_fields__})
    rt.tpm_present, rt.tpm_version = True, 2           # the local TPM the log is bound to (virtual: kvm)
    from pm2_support import enforcement_ok              # round 4, D-009: PM-2's runtime facts of an honest boot
    for name, value in enforcement_ok(mb.kernel_cmdline.raw if mb.kernel_cmdline else "").items():
        setattr(rt, name, value)
    checks = evaluate(mb, rt, S.WK, ctx)
    return mb, {c.id: c for c in checks}, eac_v2_verdict(checks)["state"]


def assert_rejected_by_anchor(res: dict, *phrases: str) -> None:
    c = S.by_id(res)
    v = res["verdicts"]["eac_linux_v2_platform_requirements"]
    assert v["state"] == "not_met", summary(res)
    assert c["MB-2"]["status"] == FAIL or c["K-1"]["status"] == FAIL, summary(res)
    text = c["MB-2"]["detail"] + " " + c["K-1"]["detail"]
    for ph in phrases:
        assert ph in text, (ph, summary(res))


# === 1. The prover's residual: shim -> kernel/UKI boot + forged GRUB chain + fabricated IMA list =====================
def test_prover_residual_pcr8_pair_on_the_uki_boot_is_rejected_without_the_seal(vfy):
    """ima_disabled_bypass.py: genuine fc45-uki (shim -> signed kernel, PCR 8 empty) + 'grub_cmd: linux' and its
    kernel_cmdline extended into PCR 8 + fabricated IMA list. Before round 3: met_on_virtual_tpm."""
    body = protected_body()
    raw = S.raw_log("fc45-uki")
    res = appraise_ima_off(vfy, "fc45-uki", raw + b"".join(forged_grub_chain(body, pcr4=False, pcr9=False)), body)
    assert res["boot"]["bootloader"] == "grub" and res["boot"]["mode"] == "protected"   # the grammar accepts the pair
    assert_rejected_by_anchor(res, "is not an allowlisted GRUB build", "#37", "LoadOptions")
    k1 = S.by_id(res)["K-1"]
    assert k1["evidence"]["boot_path"]["grub"] is None and "UKI that shim started directly" in k1["detail"]


@pytest.mark.parametrize("where", ["appended", "before-exit-boot-services"])
@pytest.mark.parametrize("tags", ["stub tags left", "stub tags relabelled as GRUB file events"])
def test_full_forged_grub_chain_on_the_uki_boot_is_rejected_by_pcr4(vfy, where, tags):
    """Root also extends PCR 4 with copies of the genuine GRUB and kernel measurements and PCR 9 with GRUB's file
    measurements, and relabels the genuine EFI-stub tags so that PCR 9's labels look like GRUB's. PCR 4's second
    application is still the UKI shim started: appended measurements can never take its place."""
    body = protected_body()
    raw = S.raw_log("fc45-uki")
    if tags.startswith("stub tags relabelled"):
        recs = {i: raw[a:b] for i, a, b in S.records(raw)}
        log = tcg.parse(raw)
        lo, ini = (next(e.index for e in log.by_pcr(9) if e.decoded.get("tag") == t)
                   for t in (tcg.LINUX_LOAD_OPTIONS_EVENT_TAG, tcg.LINUX_INITRD_EVENT_TAG))
        raw = S.rewrite(raw, replace={lo: relabel(recs[lo], tcg.EV_IPL, FORGED_IMAGE.encode() + b"\x00"),
                                      ini: relabel(recs[ini], tcg.EV_IPL, FORGED_INITRD.encode() + b"\x00")})
    chain = forged_grub_chain(body, pcr9=not tags.startswith("stub tags relabelled"))
    log_bytes = raw + b"".join(chain) if where == "appended" else before_ebs(raw, chain)
    res = appraise_ima_off(vfy, "fc45-uki", log_bytes, body)
    assert_rejected_by_anchor(res, "is not an allowlisted GRUB build", "#37")
    assert [a.index for a in measured.interpret(tcg.parse(log_bytes)).boot_apps][:2] == [31, 37]
    if tags.startswith("stub tags relabelled"):     # PCR 9 now looks like GRUB's: only the TPM-bound PCR 4 rule is left
        assert S.by_id(res)["K-1"]["evidence"]["boot_path"]["pcr9_consistency"] == []


def _direct_kernel_boot() -> tuple[bytes, str]:
    """shim -> kernel directly (UEFI boot entry whose LoadOptions name the kernel; GRUB skipped) with an OLD signed kernel
    whose EFI stub measures no LoadOptions (BYOVK): PCR 4 = [shim, kernel], PCR 8 and PCR 9 empty. Built from the GRUB
    vector by dropping GRUB's PCR 4 application and every PCR 8/9 event; shim measures the kernel with its file path."""
    raw = S.raw_log("fc45-generic")
    log = tcg.parse(raw)
    recs = {i: raw[a:b] for i, a, b in S.records(raw)}
    grub_app = [e.index for e in log.by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION][1]
    kernel_app = [e.index for e in log.by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION][2]
    drop = {grub_app} | {e.index for e in log.events if e.pcr in (8, 9)}
    replace: dict[int, bytes | None] = {i: None for i in drop}
    replace[kernel_app] = relabel(recs[kernel_app], tcg.EV_EFI_BOOT_SERVICES_APPLICATION,
                                  image_event("\\EFI\\fedora\\vmlinuz-5.14-old-signed.efi"))
    return S.rewrite(raw, replace=replace), protected_body()


def test_direct_shim_to_old_kernel_boot_plus_forged_chain_is_rejected(vfy):
    """BYOVK: the kernel's LoadOptions (initcall_blacklist=... on the firmware boot entry) are measured nowhere, IMA never
    extends PCR 10, root appends a complete GRUB chain (PCR 4, 8, 9) and fabricates the IMA list."""
    raw, body = _direct_kernel_boot()
    kernel = "a6c6f8826c82bd8c"         # the kernel's Authenticode digest (GRUB vector PCR 4 #103)
    assert [a.sha256[:16] for a in measured.interpret(tcg.parse(raw)).boot_apps] == ["9d5c8223265f3119", kernel]
    res = appraise_ima_off(vfy, "fc45-generic", raw + b"".join(forged_grub_chain(body)), body)
    assert_rejected_by_anchor(res, "is not an allowlisted GRUB build", f"Authenticode SHA-256 {kernel}")
    assert "vmlinuz-5.14-old-signed.efi" in S.by_id(res)["K-1"]["detail"]


def digest_event(pcr: int, etype: int, data: bytes, sha256: bytes) -> bytes:
    """A measurement whose SHA-256 digest is given (e.g. an Authenticode digest shim extended)."""
    return (struct.pack("<III", pcr, etype, 2) + struct.pack("<H", 0x0004) + hashlib.sha1(sha256).digest()
            + struct.pack("<H", 0x000B) + sha256 + struct.pack("<I", len(data)) + data)


def test_fedora_signed_grub_that_measures_no_pcr8_cannot_stand_in_for_tgos_grub(vfy):
    """Fedora 45 also signs grub2-efi-x64-cc's cc/grubx64-cc.efi (2.12-83.fc45, Authenticode GRUB_CC): built with
    --disable-tpm-string-pcr (grub2 patch 0447), it measures files into PCR 9 but NO command or kernel command line into
    PCR 8, and shim loads it (signed under the Fedora CA). Root boots shim -> grubx64-cc.efi -> the TGOS kernel with an
    arbitrary unmeasured command line that also stops IMA, then writes a protected 'linux' line into the empty PCR 8 and
    fabricates the IMA list. Identifying GRUB by its signer (PCR 7) would accept this; the Authenticode allowlist does
    not (evidence/fixes/round3/bootpath-anchor-grub-allowlist-build.txt: add-grub refuses the cc image)."""
    raw = S.raw_log("fc45-generic")
    log = tcg.parse(raw)
    recs = {i: raw[a:b] for i, a, b in S.records(raw)}
    replace: dict[int, bytes | None] = {e.index: None for e in log.by_pcr(8)}            # the cc build measures no strings
    replace[37] = digest_event(4, tcg.EV_EFI_BOOT_SERVICES_APPLICATION, image_event("\\EFI\\fedora\\grubx64.efi"),
                               bytes.fromhex(GRUB_CC))
    boot = S.rewrite(raw, replace=replace)
    assert measured.interpret(tcg.parse(boot)).boot_apps[1].sha256 == GRUB_CC and recs[103]
    body = protected_body()
    res = appraise_ima_off(vfy, "fc45-generic", boot + b"".join(forged_grub_chain(body, pcr4=False, pcr9=False)), body)
    assert_rejected_by_anchor(res, "is not an allowlisted GRUB build", f"Authenticode SHA-256 {GRUB_CC[:16]}")
    assert measured.grub_allowlist().match(GRUB_CC) is None


@pytest.mark.skipif(not lab_files.readable(LAB_GRUB / "cc-x"), reason="grub2-efi-x64-cc package only unpacked in the tgos-lab distro")
def test_grub_builds_that_skip_pcr8_or_shim_are_refused_by_the_tool():
    refvalues = _refvalues()
    cc = next((LAB_GRUB / "cc-x").rglob("grubx64-cc.efi")).read_bytes()
    info = refvalues.describe_grub(cc)
    assert info["authenticode_sha256"] == GRUB_CC and refvalues.vendor_signed(info) == ["fedora-secure-boot-ca-20200709"]
    assert info["refused_objects"] == ["disable_tpm_string_pcr"]                  # Fedora-signed, measures no PCR 8
    found = refvalues.scan_grub(LAB_GRUB / "cc-x")
    assert list(found) == [GRUB_CC] and found[GRUB_CC]["info"]["refused_objects"]
    for e in json.loads(measured.DEFAULT_GRUB_ALLOWLIST.read_text())["entries"]:
        assert e["core_image_objects"] == {"elf": 116, "memdisk": 1, "prefix": 1}


def test_positive_control_genuine_protected_boot_with_fabricated_ima_is_still_met(vfy):
    """Same conditions (IMA never extended PCR 10, root fabricates the list) on a GENUINE protected GRUB boot: nothing is
    forged but the IMA list, so the anchors find nothing and the best verdict remains."""
    log_bytes, _ima, _pcrs, body = S.protected_boot()
    res = appraise_ima_off(vfy, "fc45-generic", log_bytes, body)
    assert S.state(res) == "met_on_virtual_tpm", summary(res)
    c = S.by_id(res)
    assert "Fedora 45 grub2-efi-x64 2.12-81.fc45" in c["K-1"]["detail"] and "before shim's SbatLevel #34" in c["K-1"]["detail"]
    assert c["MB-2"]["evidence"]["boot_path"]["kernel_pcr4_event"] == 103


def test_positive_control_honest_ima_protected_boot_is_met(vfy):
    log_bytes, ima_bytes, pcrs, body = S.protected_boot()
    res = S.appraise(vfy, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=S.protected_runtime(body))
    assert res["boot"]["boot_seal"]["state"] == "ok" and S.state(res) == "met_on_virtual_tpm", summary(res)


# === 2. The measured command line must keep IMA extending PCR 10 ===================================================
def _protected_grub_boot(extra: str) -> tuple[bytes, str]:
    """The genuine GRUB vector as a protected boot whose GRUB 'linux' line also carries `extra` (both PCR 8 events
    recomputed as GRUB computes them)."""
    raw = S.raw_log("fc45-generic")
    log = tcg.parse(raw)
    edits: dict[int, bytes | None] = {}
    body = ""
    for e in log.by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            new = text[len(prefix):] + " " + S.protected_args() + (" " + extra if extra else "")
            edits[e.index] = S.tcg_event(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
            if prefix == "kernel_cmdline: ":
                body = new
    return S.rewrite(raw, edits), body


IMA_DISABLING = ["initcall_blacklist=security_initcall_late", "initcall_blacklist=init_ima",
                 "initcall-blacklist=acpi_cpufreq_init,init_ima", "initcall_blacklist=crb_acpi_driver_init",
                 "elfcorehdr=0x10000000 ima=off", "driver_async_probe=tpm_crb", "driver_async_probe=*"]
# Round 4 (FF3-3): initcall_blacklist=acpi_cpufreq_init (a known-harmless CPU-frequency initcall) is now accepted on the
# protected line (tests/test_bootpath_r4.py); an initcall TGOS does not know to be harmless, or a security-relevant one,
# still fails.
IMA_WEAKENING = ["ima_hash=sha1", "ima_hash=md5", "ima_template=ima", "ima_template_fmt=d|n", "elfcorehdr=0x10000000",
                 "ima=off", "evm=fix", "initcall_blacklist=foo_driver_init", "initcall_blacklist=pci_iommu_init",
                 "initcall_blacklist=acpi_cpufreq_init,kexec_core_sysctl_init", "driver_async_probe=nvme"]


@pytest.mark.parametrize("extra", IMA_DISABLING + IMA_WEAKENING)
def test_protected_line_that_disables_or_weakens_ima_is_rejected(vfy, extra):
    """A GRUB-path protected boot whose measured line keeps IMA from extending PCR 10 (Linux v7.3.5: init_ima runs from
    the LSM late initcall security_initcall_late; kdump-mode ima=off; TPM driver not registered in time) - root then
    fabricates the IMA list. Weakening parameters (SHA-1 boot_aggregate, kdump mode, EVM fix, unexplained initcall or
    probe changes) have no place on the protected entry either. Before round 3 all of these were met_on_virtual_tpm."""
    log_bytes, body = _protected_grub_boot(extra)
    res = appraise_ima_off(vfy, "fc45-generic", log_bytes, body)
    c = S.by_id(res)
    assert S.state(res) == "not_met" and c["MB-2"]["status"] == FAIL and c["K-6"]["status"] == FAIL, summary(res)
    assert "MB-2" in res["verdicts"]["eac_linux_v2_platform_requirements"]["failing"]
    if extra in IMA_DISABLING:
        assert "keeps IMA from extending PCR 10 at boot" in c["MB-2"]["detail"], c["MB-2"]["detail"]
    else:
        assert "protected boot command line not clean" in c["MB-2"]["detail"], c["MB-2"]["detail"]


def test_general_line_disabling_ima_fails_mb2_but_harmless_workarounds_do_not():
    """Without tgos.mode=protected, only parameters that really keep IMA from sealing fail MB-2; an ordinary initcall
    workaround fails nothing (K-6 is reported for IMA/TPM-related ones only)."""
    def checks(extra: str):
        raw = S.raw_log("fc45-generic")
        log = tcg.parse(raw)
        edits = {}
        for e in log.by_pcr(8):
            text = e.data.rstrip(b"\x00").decode()
            prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
            if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
                new = text[len(prefix):] + " " + extra
                edits[e.index] = S.tcg_event(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
        mb = measured.interpret(tcg.parse(S.rewrite(raw, edits)), bound_pcrs=set(REQUIRED_BOUND_PCRS))
        mv = {n: (VEC / "fc45-generic" / "mok" / n).read_bytes() for n in S.MOK_NAMES}
        ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)
        return {c.id: c for c in evaluate(mb, RuntimeState(), S.WK, ctx)}
    c = checks("initcall_blacklist=security_initcall_late")
    assert c["MB-2"].status == FAIL and c["K-6"].status == FAIL and "security_initcall_late" in c["K-6"].detail
    c = checks("initcall_blacklist=acpi_cpufreq_init")
    assert c["MB-2"].status == PASS and c["K-6"].status == PASS and c["K-1"].status == PASS


def test_ima_seal_params_follow_kernel_semantics():
    p = measured.ima_seal_params(kcmd.parse("/vmlinuz initcall-blacklist=foo,init_ima ima_hash=sha256 "
                                            "ima_template=ima-ng ima_template_fmt=d-ng|n-ng ima=on evm=fix"))
    assert len(p.disables) == 1 and "init_ima" in p.disables[0]                 # '-' equals '_' in __setup names
    assert [w.split(":")[0] for w in p.weakens] == ["evm=fix"] and p.protected_only == []
    p = measured.ima_seal_params(kcmd.parse("/vmlinuz ima=off"))                 # ignored outside a kdump kernel ...
    assert p.disables == [] and "ignored without elfcorehdr" in p.weakens[0]
    p = measured.ima_seal_params(kcmd.parse("/vmlinuz elfcorehdr=64M@0x1000000 ima=off"))   # ... honoured with one
    assert len(p.disables) == 1 and "is_kdump_kernel" in p.disables[0] and "kdump capture kernel" in p.weakens[0]
    for ok in ("ima_hash=sha256", "ima_hash=sha512", "ima_template=ima-sig", "ima_template_fmt=d-ngv2|n-ng|sig", "ima=on"):
        assert measured.ima_seal_params(kcmd.parse("/vmlinuz " + ok)).all() == [], ok
    assert measured.ima_seal_params(None).all() == []


# === 3. PCR 7 order: the firmware's db authority must precede shim's SbatLevel =====================================
def _always_execute_with_appended_db_authority() -> tuple[bytes, bytes, str]:
    """Firmware reports SecureBoot=1 but verifies nothing ('Always Execute'): no firmware 'db' authority at boot, while
    shim still measures SbatLevel and its own authority. Root appends a copy of the genuine db authority after boot."""
    raw, body = _protected_grub_boot("")
    recs = {i: raw[a:b] for i, a, b in S.records(raw)}
    db = next(e.index for e in tcg.parse(raw).by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and e.decoded.name == "db")
    honest = S.rewrite(raw, replace={db: None})
    return honest, honest + recs[db], body


def test_db_authority_appended_after_shim_ran_fails_k1_without_the_seal(vfy):
    honest, attacked, body = _always_execute_with_appended_db_authority()
    res = appraise_ima_off(vfy, "fc45-generic", honest, body)
    assert S.by_id(res)["K-1"]["status"] == FAIL and "no well-known boot CA" in S.by_id(res)["K-1"]["detail"]
    res = appraise_ima_off(vfy, "fc45-generic", attacked, body)      # before round 3: met_on_virtual_tpm
    k1 = S.by_id(res)["K-1"]
    assert S.state(res) == "not_met" and k1["status"] == FAIL, summary(res)
    assert "is logged only after shim's SbatLevel measurement (#" in k1["detail"], k1["detail"]
    assert not k1["evidence"]["db_authority_before_shim"]


def test_local_positive_control_clean_protected_boot_is_met():
    """The local helper's baseline: the unmodified protected GRUB boot reaches the best local verdict, so every
    not_met below comes from the anchor under test."""
    raw, _body = _protected_grub_boot("")
    mb, c, verdict = _local(raw)
    assert verdict == "met_on_virtual_tpm" and c["K-1"].status == c["MB-2"].status == c["K-6"].status == PASS


def test_missing_sbatlevel_cannot_order_the_firmware_authority():
    raw, _body = _protected_grub_boot("")
    sbat = next(e.index for e in tcg.parse(raw).by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and e.decoded.name == "SbatLevel")
    mb, c, verdict = _local(S.rewrite(raw, replace={sbat: None}))
    assert c["K-1"].status == FAIL and "SbatLevel measurement is missing" in c["K-1"].detail and verdict == "not_met"


def test_pcr14_positions_shim_always_fills_are_required_on_the_accepted_path():
    """PCR 14 is outside the IMA seal. On the accepted path PCR 4 proves shim 16.1 reached GRUB; shim logs MokList and
    MokListX before starting GRUB and shuts down in Secure Boot mode if it cannot, so neither position can be empty on a
    genuine boot - otherwise root could fill it after boot with a benign list. MokListTrusted stays optional: shim does
    not log it once `mokutil --untrust-mok` created the variable (mok.c MOK_VARIABLE_INVERSE)."""
    raw, _body = _protected_grub_boot("")
    pcr14 = {e.text(): e.index for e in tcg.parse(raw).by_pcr(14)}
    mb, c, verdict = _local(S.rewrite(raw, replace={pcr14["MokListX"]: None, pcr14["MokListTrusted"]: None}))
    assert list(mb.mok_event_digests) == ["MokList"] and mb.anomalies == []        # the grammar alone sees nothing
    assert verdict == "not_met" and c["K-1"].status == FAIL and "PCR 14 measurement of MokListX is missing" in c["K-1"].detail
    mb, c, verdict = _local(S.rewrite(raw, replace={pcr14["MokListTrusted"]: None}))
    assert c["K-1"].status == PASS and verdict == "met_on_virtual_tpm", c["K-1"].detail


# === 4. PCR 4 structure of the accepted path ========================================================================
def _protected_with(extra_pcr4: list[bytes] | None = None, replace: dict[int, bytes | None] | None = None) -> bytes:
    raw, _body = _protected_grub_boot("")
    raw = S.rewrite(raw, replace=replace or {})
    return raw + b"".join(extra_pcr4 or [])


def _action(text: bytes) -> bytes:
    return S.tcg_event(4, tcg.EV_EFI_ACTION, text)


@pytest.mark.parametrize("case", ["returning action", "second boot attempt", "extra application after the kernel",
                                  "kernel slot holds a GRUB build", "no kernel measured", "unknown GRUB build",
                                  "GRUB allowlist missing"])
def test_pcr4_must_be_exactly_shim_grub_kernel(case, monkeypatch, tmp_path):
    raw = S.raw_log("fc45-generic")
    recs = {i: raw[a:b] for i, a, b in S.records(raw)}
    if case == "returning action":
        log_bytes = _protected_with([_action(b"Returning from EFI Application from Boot Option")])
        want = "after the first boot application"
    elif case == "second boot attempt":        # shim -> GRUB returned; the boot manager tried the next option
        log_bytes = _protected_with([_action(b"Returning from EFI Application from Boot Option"),
                                     _action(b"Calling EFI Application from Boot Option"), recs[31], recs[103]])
        want = "another boot attempt followed"
    elif case == "extra application after the kernel":
        log_bytes = _protected_with([S.tcg_event(4, tcg.EV_EFI_BOOT_SERVICES_APPLICATION, b"\x00" * 32, b"extra image")])
        want = "boot application(s) after the kernel GRUB loaded"
    elif case == "kernel slot holds a GRUB build":
        log_bytes = _protected_with(replace={103: recs[37]})
        want = "is a shim/GRUB build, not a kernel"
    elif case == "no kernel measured":
        log_bytes = _protected_with(replace={103: None})
        want = "no PCR 4 measurement of a kernel after GRUB"
    elif case == "unknown GRUB build":
        log_bytes = _protected_with(replace={37: S.tcg_event(4, tcg.EV_EFI_BOOT_SERVICES_APPLICATION,
                                                             image_event("\\EFI\\fedora\\grubx64.efi"),
                                                             b"another distribution's GRUB image")})
        want = "is not an allowlisted GRUB build"
    else:
        missing = measured.GrubAllowlist.load(tmp_path / "absent.json")
        monkeypatch.setattr(measured, "grub_allowlist_for", lambda wk: missing)
        log_bytes = _protected_with()
        want = "allowlist unavailable"
    mb, c, verdict = _local(log_bytes)
    assert verdict == "not_met" and c["K-1"].status == FAIL and c["MB-2"].status == FAIL, (case, c["K-1"].detail)
    assert want in c["K-1"].detail + c["MB-2"].detail, (case, c["K-1"].detail, c["MB-2"].detail)


# === 5. PCR 9 consistency on the GRUB path (labels: catches honest logs of another path) ==========================
@pytest.mark.parametrize("case", ["LoadOptions tag", "initrd tag", "kernel file not measured", "initrd not measured"])
def test_pcr9_must_show_grub_loading_the_kernel_it_names(case):
    raw, _body = _protected_grub_boot("")
    log = tcg.parse(raw)
    recs = {i: raw[a:b] for i, a, b in S.records(raw)}
    uki = S.raw_log("fc45-uki")
    urecs = {i: uki[a:b] for i, a, b in S.records(uki)}
    kernel_file = next(e.index for e in log.by_pcr(9) if e.text() == FORGED_IMAGE)
    initrd_file = next(e.index for e in log.by_pcr(9) if e.text() == FORGED_INITRD)
    if case == "LoadOptions tag":      # the kernel was entered through its PE entry point with LoadOptions
        attacked = S.rewrite(raw, insert_before={initrd_file + 1: urecs[51]})
        want = "LOADED_IMAGE::LoadOptions"
    elif case == "initrd tag":
        attacked = S.rewrite(raw, insert_before={initrd_file + 1: urecs[52]})
        want = "Linux initrd"
    elif case == "kernel file not measured":
        attacked = S.rewrite(raw, replace={kernel_file: relabel(recs[kernel_file], tcg.EV_IPL, b"(hd0,gpt3)/boot/other\x00")})
        want = "do not include the kernel image"
    else:
        attacked = S.rewrite(raw, replace={initrd_file: relabel(recs[initrd_file], tcg.EV_IPL, b"(hd0,gpt3)/boot/other\x00")})
        want = "do not include the initrd"
    mb, c, verdict = _local(attacked)
    assert verdict == "not_met" and c["MB-2"].status == FAIL and c["K-1"].status == FAIL
    assert want in c["K-1"].detail and "PCR 9 event labels, not digest-bound" in c["K-1"].detail, c["K-1"].detail


def test_pcr9_labels_and_pcr8_initrd_are_recorded_from_the_genuine_vector():
    mb = measured.interpret(tcg.parse(S.raw_log("fc45-generic")), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    assert mb.kernel_image == FORGED_IMAGE and mb.initrd_images == [FORGED_INITRD] and mb.pcr9_foreign == []
    bp = measured.tgos_boot_path(mb, S.WK.shims)
    assert bp.ok and bp.grub.version == "2.12-81.fc45" and bp.kernel.index == 103
    uki = measured.interpret(tcg.parse(S.raw_log("fc45-uki")), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    assert [x.split(" (")[0] for x in uki.pcr9_foreign] == ["#51 Linux EFI stub 'LOADED_IMAGE::LoadOptions'",
                                                              "#52 Linux EFI stub 'Linux initrd'"]
    assert not measured.tgos_boot_path(uki, S.WK.shims).ok


def test_initrd_parsing_keeps_every_argument_of_the_last_command():
    # KI-147 (E-245): a 'newc:NAME:PATH' component is kept as written (the kernel does not get PATH as its initrd), and an
    # argument that starts with '-' is one more file (GRUB's 'initrd' takes no options); K-10 refuses both.
    assert measured._initrd_files(["initrd /a.img", "echo x", "initrd newc:early:/b.img /c.img"]) == \
        ["newc:early:/b.img", "/c.img"]
    assert measured._initrd_files(["initrd /a.img -x"]) == ["/a.img", "-x"]
    assert measured._initrd_files(["insmod gzio"]) == []


# === 6. GRUB reference values ====================================================================================
def test_grub_allowlist_holds_the_fedora_builds_tgos_boots():
    allow = measured.grub_allowlist()
    assert len(allow) >= 2 and allow.match(GRUB_81).version == "2.12-81.fc45" and allow.match(GRUB_83).version == "2.12-83.fc45"
    assert _refvalues().verify_grub_allowlist(measured.DEFAULT_GRUB_ALLOWLIST) == []
    doc = json.loads(measured.DEFAULT_GRUB_ALLOWLIST.read_text())
    for e in doc["entries"]:
        assert e["signed_under"] == ["fedora-secure-boot-ca-20200709"] and "grub.rh,2,Red Hat,grub2," in e["sbat"]
        assert e["package_sha256"] and "4f50a6114cd5c6976a7f1179655a4b02f577861e" in e["package_verified"]
    # the genuine vector's second PCR 4 application IS the allowlisted 2.12-81 build (Fedora Cloud 45-1.4 ESP)
    second = [e for e in tcg.parse(S.raw_log("fc45-generic")).by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION][1]
    assert second.digests["sha256"].hex() == GRUB_81
    # no listed GRUB digest is a shim build or a kernel of the vectors (they must never stand in for each other)
    kernels = {e.digests["sha256"].hex() for vm in ("fc45-generic", "fc45-uki")
               for e in tcg.parse(S.raw_log(vm)).by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION}
    assert not ({GRUB_81, GRUB_83} & {b.authenticode_sha256 for b in S.WK.shims.builds})
    assert kernels & {GRUB_81, GRUB_83} == {GRUB_81}


def test_grub_allowlist_loader_fails_closed(tmp_path):
    assert len(measured.GrubAllowlist.load(tmp_path / "absent.json")) == 0
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"format": "tgos-grub-allowlist/1", "entries": [{"authenticode_sha256": "00" * 32}]}))
    with pytest.raises(ValueError):
        measured.GrubAllowlist.load(bad)
    bad.write_text(json.dumps({"format": "other", "entries": []}))
    with pytest.raises(ValueError):
        measured.GrubAllowlist.load(bad)


@pytest.mark.skipif(not lab_files.readable(LAB_GRUB), reason="verified grub2-efi-x64 packages only unpacked in the tgos-lab distro")
def test_grub_allowlist_rehashes_the_verified_packages():
    roots = sorted(LAB_GRUB.glob("x-grub2-efi-x64-*"))
    refvalues = _refvalues()
    assert len(roots) == 2 and refvalues.verify_grub_allowlist(measured.DEFAULT_GRUB_ALLOWLIST, roots) == []
    for r in roots:
        data = next(r.rglob("grubx64.efi")).read_bytes()
        assert refvalues.is_grub(data)
        info = refvalues.describe_grub(data)
        assert refvalues.vendor_signed(info) == ["fedora-secure-boot-ca-20200709"]
        assert info["authenticode_sha256"] in (GRUB_81, GRUB_83)


# === 7. The lead's genuine TGOS vectors (shim 16.1-7 -> GRUB 2.12-83.fc45 -> kernel 7.3.5-ogc3.1.fc45) =============
def _tgos_runtime(vm: str) -> dict:
    """runtime.txt (kernel release, /proc/cmdline, lockdown, active LSMs) - attester-reported, it can only add failures."""
    kernel, cmdline, lockdown, lsm = (VEC / vm / "runtime.txt").read_text().splitlines()[:4]
    level = lockdown.split("[", 1)[1].split("]", 1)[0] if "[" in lockdown else None
    return {"kernel_release": kernel, "proc_cmdline": cmdline, "lockdown": level, "lsm": lsm.split(","),
            "virtualization": "kvm"}


@pytest.mark.parametrize("vm", ["tgos-dev-protected", "tgos-dev-general", "tgos-0.1.8-protected", "tgos-0.1.8-general"])
def test_genuine_tgos_vectors_are_on_the_accepted_path(vfy, vm):
    """The real TGOS image boots exactly shim -> GRUB 2.12-83.fc45 (allowlisted, data/reference/grub-allowlist.json)
    -> one kernel; GRUB enters the kernel through the handover protocol (no EFI-stub tag in PCR 9); the firmware's db
    authority precedes shim's SbatLevel; the protected line keeps IMA working. Verdicts: protected met_on_virtual_tpm,
    general not_met (it lacks the protected parameters), both with the genuine IMA list and seal."""
    d = VEC / vm
    if not (d / "eventlog.bin").exists():
        pytest.skip(f"{vm} not captured")
    mb = measured.interpret(tcg.parse((d / "eventlog.bin").read_bytes()), bound_pcrs=set(REQUIRED_BOUND_PCRS))
    bp = measured.tgos_boot_path(mb, S.WK.shims)
    assert bp.ok and bp.grub.version == "2.12-83.fc45" and len(mb.boot_apps) == 3, (bp.problems, bp.consistency)
    kernel = (d / "runtime.txt").read_text().splitlines()[0]          # 7.3.5-ogc3.1 (0.1.1 on the 0.1.6 base), 7.3.6-ogc4.1 (0.1.8)
    assert mb.anomalies == [] and mb.pcr9_foreign == [] and mb.kernel_image.endswith(f"/vmlinuz-{kernel}")
    assert measured.ima_seal_params(mb.kernel_cmdline).all() == []
    res = S.appraise(vfy, vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime=_tgos_runtime(vm))
    c = S.by_id(res)
    assert res["boot"]["boot_seal"]["state"] == "ok" and c["K-1"]["status"] == PASS and c["MB-2"]["status"] == PASS, summary(res)
    assert "Fedora 45 grub2-efi-x64 2.12-83.fc45" in c["K-1"]["detail"] and "before shim's SbatLevel" in c["K-1"]["detail"]
    assert S.state(res) == ("met_on_virtual_tpm" if vm.endswith("-protected") else "not_met"), summary(res)
