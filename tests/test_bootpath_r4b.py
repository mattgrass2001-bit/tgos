"""Round 4b boot path: M1 (shim's MokPolicy in PCR 14), DV-R02 support (which initcalls ima_seal_params knows) and the
memory of a parsed IMA list.

Genuine data (Fedora 45 cloud VM, OVMF Secure Boot + swtpm: VIRTUAL TPM; evidence/fixes/round4b/bootpath/
vm_genuine_boots.{sh,log}; shim-x64 16.1-7, whose state variables were written into the VM's own variable store):
  tests/vectors/fc45-mokpolicy                      MokPolicy = 0x01: shim logs MokPolicy (#36) right after MokListTrusted
  tests/fixtures/eventlogs/fc45-mokpolicy00         MokPolicy = 0x00
  tests/fixtures/eventlogs/fc45-moksbstate-...      MokSBState = 1 (image validation off) and MokPolicy = 0x01
  tests/fixtures/eventlogs/fc45-untrustmok-...      MokListTrusted exists (`mokutil --untrust-mok`) and MokPolicy = 0x01
  tests/fixtures/kernel/initcalls-*.tsv             every initcall of the TGOS kernel (System.map of both 0.1.1 images)
The tests fail on the pre-round-4b tree (/srv/tgos-lab/snap/pre-r4b-20261204) and pass now, except the guards (docstring
'Guard') and the TPM area, which pass on both (evidence/fixes/round4b/bootpath/counterfactual-pre-r4b.txt).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import time
import tracemalloc

import pytest
import test_bootpath_r4 as R4
import test_ima_seal as S

from tgos.eventlog import ima, tcg
from tgos.policy import cmdline as kcmd
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS
from tgos.policy.wellknown import ShimAllowlist, WellKnownKeys
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

ROOT, VEC, PROT, SHIM = R4.ROOT, R4.VEC, R4.PROT, R4.SHIM
MPV = "fc45-mokpolicy"
FIX = ROOT / "tests" / "fixtures"
ALLOWLIST = ROOT / "data" / "reference" / "shim-allowlist.json"
LOG_ORDER = ["MokList", "MokListX", "MokSBState", "MokListTrusted", "MokPolicy"]      # shim 16.1 mok_state_variable_data[]
UBUNTU_154 = "dbffd70a2c43fd2c1931f18b8f8c08c5181db15f996f747dfed34def52fad036"     # 15.4: no MokListTrusted/MokPolicy


@pytest.fixture(scope="module")
def vfy(tmp_path_factory):
    work = tmp_path_factory.mktemp("bootpath-r4b")
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, S.WK, work / "state")


def genuine_log(name: str) -> bytes:
    return gzip.decompress((FIX / "eventlogs" / f"{name}.eventlog.bin.gz").read_bytes())


def shim_file(name: str) -> bytes:
    """A file of the OpenPGP-verified Fedora 45 shim-x64-16.1-7 package."""
    return gzip.decompress((FIX / "shim" / f"fedora-45-shim-x64-16.1-7.{name}.gz").read_bytes())


def pcr14(raw: bytes) -> dict[str, int]:
    return {e.text(): e.index for e in tcg.parse(raw).by_pcr(14)}


def mok_event(label: str, data: bytes, etype: int = tcg.EV_IPL) -> bytes:
    """What shim 16.1 tpm_log_event() logs for a MOK state variable: digest = hash of its data, event data = its name."""
    return S.tcg_event(14, etype, label.encode() + b"\x00", data)


def relabelled(raw: bytes, index: int, label: str) -> bytes:
    """The same measurement (digests untouched) under another name: PCR 14 names are not hashed."""
    rec = R4.recs(raw)[index]
    old = tcg.parse(raw).events[index - 1].data
    assert rec.endswith(old)
    new = label.encode() + b"\x00"
    return S.rewrite(raw, {index: rec[:-len(old) - 4] + len(new).to_bytes(4, "little") + new})


def with_policy(raw: bytes, record: bytes) -> bytes:
    return S.rewrite(raw, insert_before={pcr14(raw)["MokListTrusted"] + 1: record})


# === M1: MokPolicy in PCR 14 ==========================================================================================
def test_m1_genuine_mokpolicy_boot_is_accepted(vfy):
    """Only the checks that a stock Fedora boot fails (fc45-generic) remain."""
    raw = S.raw_log(MPV)
    events = {e.index: e for e in tcg.parse(raw).events}
    order = pcr14(raw)
    assert list(order) == ["MokList", "MokListX", "MokListTrusted", "MokPolicy"] and order["MokPolicy"] == 36
    assert order["MokPolicy"] == order["MokListTrusted"] + 1
    assert events[36].digests["sha256"] == hashlib.sha256((VEC / MPV / "mok" / "MokPolicyRT").read_bytes()).digest()
    mb = R4.interp(raw)
    assert mb.anomalies == [] and mb.mok_policy == 1
    assert any("MokPolicy = 0x01" in n and "REQUIRE_NX" in n for n in mb.notes)
    res, control = R4.honest(vfy, MPV, raw), R4.honest(vfy, "fc45-generic", S.raw_log("fc45-generic"))
    c = S.by_id(res)
    for i in ("MB-2", "SB-1", "SB-2", "SB-3", "K-1"):
        assert c[i]["status"] == PASS, (i, c[i]["detail"])
    assert R4.same_verdict(res, control), (R4.verdict(res), R4.verdict(control))


def test_the_verifier_reads_the_log_with_its_own_shim_list(vfy, monkeypatch):
    """A verifier started with --wellknown has its own shim list. appraise() did not hand it to interpret(), which then used the installed list
    to decide whether the shim that ran logs MokPolicy and how events before the shim are reported (found in the documentation pass, 0.1.3)."""
    from tgos.verifier import service
    seen, real = [], service.mbmod.interpret

    def spy(log, bound_pcrs=None, shims=None):
        seen.append(shims)
        return real(log, bound_pcrs=bound_pcrs, shims=shims)
    monkeypatch.setattr(service.mbmod, "interpret", spy)
    res = R4.honest(vfy, MPV, S.raw_log(MPV))
    assert seen == [vfy[1].wk.shims] and S.by_id(res)["MB-2"]["status"] == PASS


@pytest.mark.parametrize("value", [0, 1])
def test_m1_protected_boot_with_mokpolicy_keeps_its_verdict(vfy, value):
    """The reviewer's case M1 on the genuine TGOS protected boot: not_met before, met_on_virtual_tpm like the control now."""
    raw = with_policy(S.raw_log(PROT), mok_event("MokPolicy", bytes([value])))
    res, control = R4.honest(vfy, PROT, raw), R4.honest(vfy, PROT, S.raw_log(PROT))
    assert R4.verdict(control)["state"] == "met_on_virtual_tpm" and R4.same_verdict(res, control), R4.verdict(res)
    assert R4.interp(raw).mok_policy == value


def test_m1_genuine_zero_policy_is_accepted():
    raw = genuine_log("fc45-mokpolicy00")
    mb = R4.interp(raw)
    assert mb.anomalies == [] and mb.mok_policy == 0 and any("no policy bit set" in n for n in mb.notes)
    c = R4.local_checks(MPV, raw, S.WK)
    assert c["MB-2"].status == PASS and c["K-1"].status == PASS, (c["MB-2"].detail, c["K-1"].detail)


OFF_GRAMMAR = {
    "undefined policy bit": lambda raw: with_policy(raw, mok_event("MokPolicy", b"\x02")),
    "two-byte value (shim ignores it)": lambda raw: with_policy(raw, mok_event("MokPolicy", b"\x01\x00")),
    "another name for the same digest": lambda raw: with_policy(raw, mok_event("MokFoo", b"\x01")),
    "second MokListTrusted": lambda raw: with_policy(raw, mok_event("MokListTrusted", b"\x01")),
    "another event type": lambda raw: with_policy(raw, mok_event("MokPolicy", b"\x01", tcg.EV_POST_CODE)),
    "MokPolicy twice": lambda raw: with_policy(raw, mok_event("MokPolicy", b"\x01") * 2),
    "an extension after MokPolicy": lambda raw: with_policy(raw, mok_event("MokPolicy", b"\x01") + mok_event("x", b"x")),
    "before MokListTrusted": lambda raw: S.rewrite(raw, insert_before={pcr14(raw)["MokListTrusted"]:
                                                                       mok_event("MokPolicy", b"\x01")}),
    "before MokListX": lambda raw: S.rewrite(raw, insert_before={pcr14(raw)["MokListX"]: mok_event("MokPolicy", b"\x00")}),
}


@pytest.mark.parametrize("case", list(OFF_GRAMMAR))
def test_m1_anything_else_in_pcr14_stays_rejected(case):
    """Guard (also rejected before): exactly one MokPolicy, right after MokListTrusted, with a value shim defines."""
    raw = OFF_GRAMMAR[case](S.raw_log(PROT))
    mb = R4.interp(raw)
    assert mb.anomalies, case
    c = R4.local_checks(PROT, raw, S.WK)
    assert c["MB-2"].status == FAIL and c["K-1"].status == FAIL, case


def edited_allowlist(tmp_path, edit, digest: str = SHIM) -> WellKnownKeys:
    doc = json.loads(ALLOWLIST.read_text())
    for e in doc["entries"]:
        if e["authenticode_sha256"] == digest:
            edit(e)
    (tmp_path / "shim.json").write_text(json.dumps(doc))
    wk = WellKnownKeys(S.WK.keys, ShimAllowlist.load(tmp_path / "shim.json"))
    wk.grubs = measured.grub_allowlist()
    return wk


@pytest.mark.parametrize("order", [None, LOG_ORDER[:4], [*LOG_ORDER[:3], "MokPolicy", "MokListTrusted"]])
def test_m1_only_a_shim_build_that_logs_mokpolicy_there_may_log_it(tmp_path, order):
    """The build that ran decides, not the source version: a build whose own table does not log MokPolicy directly after
    MokListTrusted (or is not recorded) cannot have produced the event."""
    raw = with_policy(S.raw_log(PROT), mok_event("MokPolicy", b"\x01"))
    wk = edited_allowlist(tmp_path, lambda e: e.pop("pcr14_log") if order is None else e.update(pcr14_log=order))
    mb = measured.interpret(tcg.parse(raw), shims=wk.shims)
    assert mb.mok_policy is None and len(mb.anomalies) == 1
    assert measured.P_MOKPOLICY in mb.anomalies[0]
    assert "does not log MokPolicy directly after MokListTrusted" in mb.anomalies[0]
    mb = measured.interpret(tcg.parse(raw), shims=ShimAllowlist([]))
    assert mb.mok_policy is None and "no allowlisted shim build ran" in " ".join(mb.anomalies)
    assert measured.interpret(tcg.parse(raw), shims=S.WK.shims).mok_policy == 1                          # the control


def test_m1_disabled_image_validation_cannot_hide_behind_mokpolicy():
    """With MokSBState = 1 shim logs SHA-256(0x01) for MokSBState AND for MokListTrusted. Accepting MokPolicy (the same
    digest again) must not let root relabel [MokSBState, MokListTrusted] as [MokListTrusted, MokPolicy]: shim also measures
    MokSBState into PCR 7, where the digest covers the name (#34 of the genuine log)."""
    raw = genuine_log("fc45-moksbstate-mokpolicy01")
    order = pcr14(raw)
    assert list(order) == LOG_ORDER and order["MokSBState"] == 35
    mb = R4.interp(raw)
    assert any("MokSBState" in a for a in mb.anomalies)
    assert [a.index for a in mb.authorities if a.variable == "MokSBState"] == [34]
    without_policy = S.rewrite(raw, {order["MokPolicy"]: None})               # the same boot without the MokPolicy variable
    attack = relabelled(without_policy, order["MokSBState"], "MokListTrusted")
    attack = relabelled(attack, order["MokListTrusted"], "MokPolicy")
    assert tcg.parse(attack).replay("sha256") == tcg.parse(without_policy).replay("sha256")        # invisible to replay
    assert list(pcr14(attack)) == ["MokList", "MokListX", "MokListTrusted", "MokPolicy"]
    mb = R4.interp(attack)
    assert mb.mok_policy is None
    assert any("MokSBState" in a and "validation is disabled" in a for a in mb.anomalies), mb.anomalies
    c = R4.local_checks(MPV, attack, S.WK)
    assert c["MB-2"].status == FAIL and c["SB-2"].status == FAIL and c["K-1"].status == FAIL
    assert "mokutil --enable-validation" in R4.remediation(next(a for a in mb.anomalies if "MokSBState" in a))


def test_m1_mokpolicy_in_place_of_moklisttrusted_is_rejected_and_explained():
    """Genuine boot after `mokutil --untrust-mok` with MokPolicy set: shim omits MokListTrusted, so MokPolicy takes its
    place. It stays rejected (TGOS accepts it only after MokListTrusted); new are the reason and the remediation."""
    raw = genuine_log("fc45-untrustmok-mokpolicy01")
    assert list(pcr14(raw)) == ["MokList", "MokListX", "MokPolicy"]
    mb = R4.interp(raw)
    assert mb.mok_policy is None and len(mb.anomalies) == 1 and "in place of MokListTrusted" in mb.anomalies[0]
    assert "mokutil --trust-mok" in R4.remediation(mb.anomalies[0])
    assert "post-boot" not in mb.anomalies[0]


def test_m1_the_log_order_is_read_from_the_shim_binary():
    rv = R4._refvalues()
    shim = shim_file("shimx64.efi")
    table = rv.shim_mok_table(shim)
    assert [r["name"] for r in table][:7] == [*LOG_ORDER[:3], "MokDBState", "SbatLevel", "MokListTrusted", "MokPolicy"]
    assert {r["name"]: r["pcr"] for r in table if r["flags"] & rv.MOK_VARIABLE_MEASURE} == {"MokSBState": 14, "SbatLevel": 7}
    assert rv.shim_pcr14_log(shim) == LOG_ORDER == rv.describe_image(shim)["pcr14_log"]
    for other in (shim_file("mmx64.efi"), shim[:65536] * 2):
        with pytest.raises(ValueError):                                        # MokManager and junk have no such table
            rv.shim_pcr14_log(other)
    build = S.WK.shims.match(SHIM)
    assert list(build.pcr14_log) == LOG_ORDER and build.logs_after("MokListTrusted", "MokPolicy")
    assert not build.logs_after("MokListX", "MokListTrusted") and not build.logs_after("MokPolicy", "MokFoo")
    old = S.WK.shims.match(UBUNTU_154)
    assert list(old.pcr14_log) == LOG_ORDER[:3] and not old.logs_after("MokListTrusted", "MokPolicy")
    entries = json.loads(ALLOWLIST.read_text())["entries"]
    assert all(e["pcr14_log"] in (LOG_ORDER, LOG_ORDER[:3]) for e in entries)
    assert rv.verify_allowlist(ALLOWLIST) == []


@pytest.mark.parametrize("bad", ["MokList", [], ["MokList", "MokList"], ["MokList", 14], ["Mok List"]])
def test_m1_malformed_log_orders_are_rejected_by_the_loader(tmp_path, bad):
    with pytest.raises(ValueError):
        edited_allowlist(tmp_path, lambda e: e.update(pcr14_log=bad))


def test_m1_conflicting_log_orders_and_changed_binaries_are_noticed(tmp_path):
    doc = json.loads(ALLOWLIST.read_text())
    same_build = [e for e in doc["entries"] if e["authenticode_sha256"] == SHIM]       # Fedora's package, Bazzite's image
    assert len(same_build) == 2
    same_build[1]["pcr14_log"] = LOG_ORDER[:4]
    (tmp_path / "conflict.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="two PCR 14 log orders"):
        ShimAllowlist.load(tmp_path / "conflict.json")
    same_build[0].pop("pcr14_log")                                               # recorded once: holds for the same binary
    (tmp_path / "once.json").write_text(json.dumps(doc))
    assert list(ShimAllowlist.load(tmp_path / "once.json").match(SHIM).pcr14_log) == LOG_ORDER[:4]
    rv = R4._refvalues()
    path = "usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi"
    (tmp_path / "root" / path).parent.mkdir(parents=True)
    (tmp_path / "root" / path).write_bytes(shim_file("shimx64.efi"))
    assert rv.verify_allowlist(ALLOWLIST, [tmp_path / "root"]) == []
    problems = rv.verify_allowlist(tmp_path / "once.json", [tmp_path / "root"])
    assert len(problems) == 1 and "differs from the allowlist's pcr14_log" in problems[0], problems


# === DV-R02 support: the initcalls ima_seal_params() knows ============================================================
KERNELS = sorted(p.name.removeprefix("initcalls-").removesuffix(".tsv") for p in (FIX / "kernel").glob("initcalls-*.tsv"))


def tgos_initcalls(kernel: str) -> list[tuple[str, str, int, str]]:
    rows = (FIX / "kernel" / f"initcalls-{kernel}.tsv").read_text().splitlines()
    return [(lv, obj, int(line), fn) for lv, obj, line, fn in (r.split("\t") for r in rows if not r.startswith("#"))]


def seal(line: str) -> measured.ImaSealParams:
    return measured.ima_seal_params(kcmd.parse("/vmlinuz " + line))


def counted(p: measured.ImaSealParams) -> list[str]:
    """What counts on a line without tgos.mode=protected for an initcall known to be security-relevant."""
    return p.disables + getattr(p, "security_initcalls", [])


@pytest.mark.parametrize("kernel", KERNELS)
def test_dvr02_every_measured_sysctl_has_its_registering_initcall(kernel):
    """Each sysctl of the protected line, the TGOS kernel initcall that registers it, and a line that blacklists it."""
    kargs = (ROOT / "data" / "protected-kargs.conf").read_text().splitlines()
    keys = [line.split("=")[0].removeprefix("sysctl.") for line in kargs if line.startswith("sysctl.")]
    assert len(keys) == 6 and set(keys) == set(measured.SYSCTL_REGISTRARS)
    names = {fn for *_, fn in tgos_initcalls(kernel)}
    for key in keys:
        registrars = measured.SYSCTL_REGISTRARS[key]
        assert set(registrars) <= names
        for fn in registrars:
            p = seal(f"sysctl.{key}=1 initcall_blacklist={fn}")
            assert p.security_initcalls and p.security_initcalls[0] in p.protected_only, (key, fn)
            assert f"sysctl.{key}=1 is never applied" in p.security_initcalls[0], p.security_initcalls
            assert measured.blocked_sysctls(kcmd.parse(f"/vmlinuz initcall-blacklist=x,{fn}"))[key] == [fn]
    assert [k for k, r in measured.SYSCTL_REGISTRARS.items() if not r] == ["kernel.yama.ptrace_scope"]    # from yama_init()
    assert measured.blocked_sysctls(kcmd.parse("/vmlinuz initcall_blacklist=yama_init")) == {}
    assert measured.blocked_sysctls(None) == {}


# Objects (as the kernel names them in its initcall symbols) whose initcalls EAC-1/5/6/7/8 and the IMA seal depend on.
RELEVANT = {"drivers/iommu and pci-dma (EAC-5)": ("iommu", "iommu_sysfs", "dma_iommu", "irq_remapping", "dmar",
                                                  "virtio_iommu", "pci_dma"),
            "LSMs, lockdown, integrity (EAC-6)": ("lsm_init", "integrity"), "kexec (EAC-7)": ("kexec_core",),
            "BPF (EAC-8)": ("trampoline", "sysfs_btf", "helpers", "btf", "bpf_trace"),
            "keys and certificates (EAC-1)": ("system_keyring", "blacklist", "asymmetric_keys", "x509_key_parser"),
            "TPM (seal)": ("tpm", "tpm_tis", "tpm_crb")}


@pytest.mark.parametrize("kernel", KERNELS)
@pytest.mark.parametrize("area", list(RELEVANT))
def test_dvr02_every_relevant_initcall_of_the_tgos_kernel_is_classified(area, kernel):
    """Completeness against the TGOS kernel's own initcall list, on a line WITHOUT tgos.mode=protected (only the TPM area
    was counted there before)."""
    fns = sorted({fn for _, obj, _, fn in tgos_initcalls(kernel) if obj in RELEVANT[area]})
    assert fns and [fn for fn in fns if not counted(seal(f"initcall_blacklist={fn}"))] == []


@pytest.mark.parametrize("kernel", KERNELS)
def test_dvr02_the_tables_name_real_initcalls_only(kernel):
    """A typo in a table would silently protect nothing: every name is an initcall of the TGOS kernel (acpi_cpufreq_init is
    the init function of a module), and no name is both harmless and security-relevant."""
    names = {fn for *_, fn in tgos_initcalls(kernel)}
    tables = set(measured.IMA_DEPENDENCY_INITCALLS) | set(measured.SECURITY_INITCALLS)
    assert tables <= names and measured.HARMLESS_INITCALLS - names == {"acpi_cpufreq_init"}
    assert not tables & measured.HARMLESS_INITCALLS
    assert not set(measured.IMA_DEPENDENCY_INITCALLS) & set(measured.SECURITY_INITCALLS)


@pytest.mark.parametrize("fn", ["crypto_sha256_mod_init", "crypto_sha1_mod_init", "ecdh_init", "cryptomgr_init",
                                "acpi_init"])
def test_dvr02_initcalls_ima_needs_make_the_seal_fabricable_on_every_line(vfy, fn):
    """Live (vm_genuine_boots.log part I, vm_ima_closure.log, vm_cryptomgr.log): with any of these blacklisted IMA extends
    nothing at boot and PCR 10 stays zero. Root then extends a fabricated list whose boot_aggregate fits, which is what
    honest() simulates here on a stock Fedora line: MB-2 used to pass with 'IMA boot_aggregate seal verified'."""
    extra = f"initcall_blacklist=acpi_cpufreq_init,{fn}"
    p = seal(extra)
    assert len(p.disables) == 1 and f": blacklists {fn} [" in p.disables[0] and not p.protected_only
    res = R4.honest(vfy, "fc45-generic", R4.with_kargs("fc45-generic", extra), extra)
    c = S.by_id(res)
    assert res["boot"]["boot_seal"]["state"] == "ok"                                       # the fabricated seal looks fine
    assert c["MB-2"]["status"] == FAIL and "keeps IMA from extending PCR 10" in c["MB-2"]["detail"], c["MB-2"]["detail"]
    assert c["K-6"]["status"] == FAIL and fn in c["K-6"]["detail"]
    assert f"rpm-ostree kargs --delete={extra}" in R4.remediation(p.disables[0])


@pytest.mark.parametrize("fn", ["algif_aead_init", "af_alg_init", "crypto_authenc_esn_module_init"])
def test_dvr02_the_copy_fail_mitigations_are_harmless_on_every_line(vfy, fn):
    """Red Hat's RHSB-2026-002 tells users whose kernel has AF_ALG built in (as TGOS's has) to boot with one of these three
    against CVE-2026-31431. K-6 now counts unknown initcalls on every line, and a security mitigation must not fail there;
    on the protected line it failed MB-2 and K-6 before."""
    extra = f"initcall_blacklist={fn}"
    p = seal(extra)
    assert all(fn in {f for *_, f in tgos_initcalls(k)} for k in KERNELS) and p.all() == [] and p.security_initcalls == [] and p.ignored
    res, control = R4.honest(vfy, PROT, R4.with_kargs(PROT, extra), extra), R4.honest(vfy, PROT, S.raw_log(PROT))
    assert R4.verdict(control)["state"] == "met_on_virtual_tpm" and R4.same_verdict(res, control), R4.verdict(res)
    assert seal(f"{extra},ecdh_init").disables and seal(f"{extra},kexec_core_sysctl_init").security_initcalls


def test_dvr02_mixed_lists_report_every_kind_and_harmless_ones_stay_harmless():
    p = seal("initcall_blacklist=init_ima,kexec_core_sysctl_init,tpm_init,foo sysctl.kernel.kexec_load_disabled=1")
    assert len(p.disables) == 2 and "init_ima" in p.disables[0] and "tpm_init" in p.disables[1]
    assert len(p.security_initcalls) == 1
    assert ": blacklists kexec_core_sysctl_init [registers kernel.kexec_load_disabled" in p.security_initcalls[0]
    assert p.protected_only == p.security_initcalls                   # 'foo' adds nothing to a line that is already worse
    p = seal("initcall_blacklist=foo_init,pci_iommu_init")
    assert len(p.protected_only) == 2 and len(p.security_initcalls) == 1 and "never applied" not in p.security_initcalls[0]
    assert "pci_iommu_init" in p.security_initcalls[0]
    assert "foo_init - not an initcall TGOS knows to be harmless" in p.protected_only[1]
    for fn in measured.HARMLESS_INITCALLS:
        p = seal(f"initcall_blacklist={fn}")
        assert p.all() == [] and p.security_initcalls == [] and p.ignored


CRAFTED = {"one parameter, 60,000 distinct names": "initcall_blacklist=" + ",".join(f"efi{i}" for i in range(60_000)),
           "one parameter, one name 200,000 times": "initcall_blacklist=" + ",".join(["ima"] * 200_000),
           "20,000 parameters and 20,000 sysctls": " ".join(["initcall_blacklist=kexec_core_sysctl_init"] * 20_000
                                                             + ["sysctl.kernel.kexec_load_disabled=1"] * 20_000)}


@pytest.mark.parametrize("case", list(CRAFTED))
def test_dvr02_a_crafted_line_costs_bounded_time_and_text(case):
    """The measured line is attester data of any length. The kernel keeps 2047 bytes, so more than a few times that is not
    judged in detail but counted. Before, 60,000 distinct names took 6 s (quadratic) and the text grew with the line."""
    cmd = kcmd.parse("/vmlinuz " + CRAFTED[case])
    start = time.process_time()
    p = measured.ima_seal_params(cmd)
    assert time.process_time() - start < 2.0
    assert sum(map(len, p.all())) < 200_000 and any("not judged" in f for f in p.weakens)


def test_dvr02_every_word_the_kernel_keeps_is_judged():
    """A line of the full 2047 bytes is judged to its last word; only the names a finding spells out are limited."""
    tail = " initcall_blacklist=init_ima"
    body = ("root=UUID=1 " + "x" * (2047 - len("BOOT_IMAGE=/vmlinuz ") - len("root=UUID=1 ") - len(tail))) + tail
    p = seal(body)
    assert len("BOOT_IMAGE=/vmlinuz " + body) == 2047 and len(p.disables) == 1 and "init_ima" in p.disables[0]
    p = seal("initcall_blacklist=" + ",".join(f"foo{i}_init" for i in range(40)))
    assert len(p.protected_only) == 1 and "foo39_init" in p.protected_only[0]           # the parameter is quoted in full ...
    assert "foo5_init and 34 more - not an initcall TGOS knows" in p.protected_only[0]   # ... the list of names is not


# === IMA list memory ==================================================================================================
def test_parsed_ima_entries_are_compact_and_say_the_same():
    """The verifier holds up to 300,000 entries per appraisal. 693 live bytes per genuine entry before, 333 now (Python 3.15:
    evidence/fixes/round4b/bootpath/ima_mem.txt); fields, names and digests are unchanged."""
    raw = S.raw_ima(PROT)
    copies = 40
    tracemalloc.start()
    try:
        log = ima.parse(raw * copies)
        live, _ = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(log.entries) == copies * len(ima.parse(raw).entries) > 4000
    assert live / len(log.entries) < 450, live / len(log.entries)
    e = log.entries[0]
    assert not hasattr(e, "__dict__") and all(x.template is e.template for x in log.entries if x.template == e.template)
    with pytest.raises(AttributeError):
        e.note = "x"
    assert e.name == "boot_aggregate" and e.event_digest() == ("sha256", S.aggregate(S.raw_log(PROT)))
    for x in log.entries[:200]:
        joined = b"".join(len(f).to_bytes(4, "little") + f for f in x.fields)
        assert joined == x.hash_input and x.fields[1].rstrip(b"\x00").decode() == x.name
    assert log.replay_prefixes()[0] == bytes(32)


def test_legacy_ima_entries_keep_their_fields():
    """Guard: the legacy 'ima' template hashes a zero-padded name, so its fields cannot be split out of the hash input."""
    d, name = hashlib.sha1(b"x").digest(), b"/usr/bin/x"
    hashed = d + name.ljust(256, b"\x00")
    raw = (10).to_bytes(4, "little") + hashlib.sha1(hashed).digest() + (3).to_bytes(4, "little") + b"ima" + d \
        + len(name).to_bytes(4, "little") + name
    (e,) = ima.parse(raw).entries
    assert list(e.fields) == [d, name] and e.hash_input == hashed
    assert e.name == "/usr/bin/x" and e.event_digest() == ("sha1", d)
