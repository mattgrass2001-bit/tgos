"""K-13 (TGOS-MB-4, D-180, E-377): the security state that TGOS's initrd measures into PCR 11 on a protected start.

tgos-measure-deployment reads lockdown, the running security modules, sig_enforce, the IOMMUs and the IOMMU groups' types
once D-129's check has found no process with CAP_SYS_RAWIO, and measures one word before the deployment word. The
verifier's K-11 accepts the word in that one place, and K-13 judges it where K-11's words prove something (K-10 matched a
pinning initrd, K-6 passed, systemd read the protected word, PCR 11 replays). Nothing here has run on a real PC or in a
lab VM: everything is UNIT, with a /sys of the test's own written as Linux v7.3 writes it.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import test_deployment_pin as T
from test_pin_initrd_scripts import (HEALTHY_LSM, HEALTHY_POSTURE, NO_OSTREE, PIN as PIN_DIR, PROTECTED_LINE, fake_proc,
                                     fake_sys, fake_sysroot, run)
from tgos.policy import deployment as dp
from tgos.policy import posture as ps
from tgos.policy.checks import FAIL, NA, PASS, UNKNOWN, VERDICT_CHECKS

SCRIPT = PIN_DIR / "tgos-measure-deployment.sh"


# === 1. The word, as the initrd writes it ===========================================================================
def posture_of(tmp_path: Path, **kw) -> str:
    """The posture word the script measures with a /sys made from `kw` (fake_sys), on a start that is otherwise healthy."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sys_=fake_sys(tmp_path, **kw),
                    sysroot=fake_sysroot(tmp_path), keep_posture=True)
    assert rc == 0 and len(calls) == 2 and calls[1].startswith("tgos-deployment:composefs-verity:"), calls
    return calls[0]


def test_control_a_healthy_start_measures_its_state_before_the_deployment_word(tmp_path):
    word = posture_of(tmp_path)
    assert word == HEALTHY_POSTURE
    p = ps.parse(word)
    assert p is not None and ps.judge(p, rawio_locked=True).bad == [] and ps.judge(p, rawio_locked=True).unread == []


def test_without_a_tpm_in_the_firmware_the_posture_is_graceful_too(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=False, keep_posture=True)
    assert rc == 0 and calls == ["--graceful " + HEALTHY_POSTURE, "--graceful tgos-deployment:unpinned:no-ostree"], calls


def test_with_a_tpm_a_failed_posture_measurement_stops_before_the_deployment_word(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, rc=1, keep_posture=True)
    assert rc == 1 and calls == [HEALTHY_POSTURE], calls


@pytest.mark.parametrize("proc_kw, word", [
    ({"pid1": "000001ffffffffff"}, "tgos-deployment:unpinned:rawio"),
    ({"umh": "4294967295 511"}, "tgos-deployment:unpinned:rawio"),
    ({"others": ((612, "S", 0, "000001ffffffffff"),)}, "tgos-deployment:unpinned:rawio-holder"),
])
def test_where_d129s_lock_did_not_hold_no_posture_is_measured(tmp_path, proc_kw, word):
    """The state is read only after the check: a process that still holds CAP_SYS_RAWIO could change a group's type."""
    proc = fake_proc(tmp_path, **proc_kw)
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, proc=proc, keep_posture=True)
    assert calls == [word], calls


def test_an_unprintable_command_line_measures_no_posture(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE + " x=\x01", tpm2=True, keep_posture=True)
    assert calls == ["tgos-deployment:unpinned:cmdline"], calls


def test_a_start_whose_init_does_not_open_measures_the_posture_and_restarts(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True,
                    sysroot=fake_sysroot(tmp_path, init="missing"), keep_posture=True)
    assert rc != 0 and calls == [HEALTHY_POSTURE, "tgos-deployment:unpinned:init"], calls


@pytest.mark.parametrize("text, level", [
    ("[none] integrity confidentiality\n", "none"), ("none integrity [confidentiality]\n", "confidentiality"),
    (None, "?"), ("", "?"), ("none [ integrity ] confidentiality\n", "?"), ("[sideways]\n", "?")])
def test_the_lockdown_level_is_the_bracketed_one_or_unread(tmp_path, text, level):
    assert f";lockdown={level};" in posture_of(tmp_path, lockdown=text)


@pytest.mark.parametrize("text, lsm", [
    ("capability,selinux,bpf", "capability,selinux,bpf"), (None, "?"), ("", "?"),
    ("capability,selinux;lockdown=integrity", "?"), ("capability selinux", "?"), ("Capability", "?"),
    ("a" * 201, "?"), ("a" * 200, "a" * 200)])
def test_the_security_modules_are_written_only_as_a_plain_list(tmp_path, text, lsm):
    word = posture_of(tmp_path, lsm=text)
    assert f";lsm={lsm};" in word and word.count(";") == 7, word


@pytest.mark.parametrize("text, sig", [("Y\n", "Y"), ("N\n", "N"), (None, "?"), ("1\n", "?"), ("YY\n", "?")])
def test_sig_enforce_is_y_n_or_unread(tmp_path, text, sig):
    assert f";sig_enforce={sig};" in posture_of(tmp_path, sig=text)


@pytest.mark.parametrize("groups, want", [
    ((), "none"), (("identity\n", "DMA\n", "DMA-FQ\n"), "DMA:1,DMA-FQ:1,identity:1"),
    (("unmanaged\n", "unknown\n", "blocked\n", "DMA-FQ\n"), "DMA-FQ:1,blocked:1,unknown:1,unmanaged:1"),
    (("DMA-FQ\n", None), "?"), (("DMA-FQ\n", "weird\n"), "?"), (("DMA DMA-FQ\n",), "?"), (("dma-fq\n",), "?")])
def test_every_group_is_counted_by_its_type_or_the_count_is_unread(tmp_path, groups, want):
    assert f";groups={want};" in posture_of(tmp_path, groups=groups)


@pytest.mark.parametrize("text, kexec", [("1\n", "1"), ("0\n", "0"), (None, "?"), ("2\n", "?"), ("", "?")])
def test_the_kexec_latch_is_read_from_proc_or_unread(tmp_path, text, kexec):
    """No /proc/sys/kernel/kexec_load_disabled at all when the sysctl was never registered (review DV-R02)."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, proc=fake_proc(tmp_path, kexec=text),
                    keep_posture=True)
    assert f";kexec_load_disabled={kexec};" in calls[0], calls


def test_iommus_and_devices_without_a_group_are_counted(tmp_path):
    word = posture_of(tmp_path / "a", iommus=1, groups=("DMA-FQ\n",), pci=(True, False, False))
    assert word.endswith(";iommus=1;groups=DMA-FQ:1;no_group=0300:2"), word
    word = posture_of(tmp_path / "b", iommus=0, groups=(), pci=())
    assert word.endswith(";iommus=0;groups=none;no_group=none"), word


AMD = ((False, "0x060000\n"), True, (False, "0x080600\n"), True, True)     # 00:00.0 host bridge, 00:02.0 the IOMMU


def test_review_rp77_1_an_amd_pcs_iommu_and_host_bridge_without_a_group_are_named_and_accepted(tmp_path):
    """On AMD PCs the IOMMU's own function and often the host bridge have no group: counted by class, not a failure."""
    word = posture_of(tmp_path, pci=AMD)
    assert word.endswith(";no_group=0600:1,0806:1"), word
    f = ps.judge(ps.parse(word), rawio_locked=True)
    assert not f.bad and not f.unread, f.bad


@pytest.mark.parametrize("pci, want", [
    (((False, "0x060000\n"), (False, "0x020000\n"), (False, "0x060000\n")), "0600:2,0200:1"),   # by address, then counted
    (((False, None),), "?"), (((False, "0x0600\n"),), "?"), (((False, "0x06000g\n"),), "?"), (((False, "060000\n"),), "?"),
    (tuple((False, f"0x0{i}0000\n") for i in range(6)), "0000:1,0100:1,0200:1,0300:1,0400:1,0500:1"),
    (tuple((False, f"0x0{i}0000\n") for i in range(7)), "?"),                  # more classes than the word holds
    (((True, None), (True, "junk")), "none"),                                  # a grouped device's class is not read
])
def test_devices_without_a_group_are_counted_by_their_class_or_unread(tmp_path, pci, want):
    assert posture_of(tmp_path, pci=pci).endswith(f";no_group={want}")


def test_review_rp77_3_a_missing_directory_is_unread_not_empty(tmp_path):
    for i, rel in enumerate(("class/iommu", "kernel/iommu_groups", "bus/pci/devices")):
        sys_ = fake_sys(tmp_path / str(i))
        import shutil
        shutil.rmtree(sys_ / rel)
        rc, calls = run(tmp_path / str(i), "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, sys_=sys_, keep_posture=True)
        field = {"class/iommu": "iommus", "kernel/iommu_groups": "groups", "bus/pci/devices": "no_group"}[rel]
        assert f";{field}=?" in calls[0] and calls[0].count("=?") == 1, calls[0]


@pytest.mark.parametrize("fault", ["posture_word() {\n    return 1\n}\n_unused() {", "posture_word() {\n    exit 3\n}\n_unused() {",
                                   "posture_word() {\n    echo half\n    return 1\n}\n_unused() {"])
def test_a_posture_function_that_stops_early_is_measured_as_unreadable_and_the_start_goes_on(tmp_path, fault):
    """The release thread's note: an empty word would make pcrextend refuse it, and every protected start restart."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path),
                    keep_posture=True, change=("posture_word() {", fault))
    assert rc == 0 and calls[0] == "tgos-posture:unreadable" and calls[1].startswith("tgos-deployment:composefs-verity:")
    c, _ = T.appraise(words=["enter-initrd", calls[0], T.PIN, "leave-initrd", "sysinit", "ready"])
    assert c["K-11"].status == PASS and c["K-13"].status == UNKNOWN, c["K-13"].detail


def test_a_system_without_the_directories_is_unread(tmp_path):
    sys_ = tmp_path / "empty-sys"
    sys_.mkdir()
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, sys_=sys_, keep_posture=True)
    assert calls[0] == ("tgos-posture:v1;lockdown=?;lsm=?;sig_enforce=?;kexec_load_disabled=1;iommus=?;groups=?;"
                        "no_group=?"), calls


def test_every_word_the_script_writes_is_one_the_verifier_reads_and_stays_short(tmp_path):
    cases = [{}, {"lockdown": None, "lsm": None, "sig": None}, {"lsm": ",".join(["abcdefghijklmnopqrstuvwxyz"] * 7)[:200]},
             {"groups": ("DMA\n", "DMA-FQ\n", "blocked\n", "identity\n", "unknown\n", "unmanaged\n") * 3000},
             {"groups": ("x\n",)}, {"iommus": 0, "groups": (), "pci": ()},
             {"pci": tuple((False, f"0x{i:02x}{j:02x}00\n") for i in range(3) for j in range(2)) * 5000}]
    for i, kw in enumerate(cases):
        word = posture_of(tmp_path / str(i), **kw)
        assert len(word) <= 512 and ps.parse(word) is not None, word


def test_the_lock_words_after_the_posture_are_the_verifiers_list():
    """posture.AFTER_LOCK must name exactly the unpinned reasons the script measures after the posture word."""
    text = SCRIPT.read_text()
    at = text.index('\nposture=$(posture_word)\n')
    before = set(re.findall(r'measure "tgos-deployment:unpinned:([a-z0-9-]+)"', text[:at]))
    after = set(re.findall(r'measure "tgos-deployment:unpinned:([a-z0-9-]+)"', text[at:]))
    assert after == set(ps.AFTER_LOCK) and before == {"cmdline", "rawio", "rawio-holder"}
    assert set(ps.LOCK_MISSING) == {"rawio", "rawio-holder"}
    assert text.index("if scan || scan; then") < at                      # after D-129's check, every time


# === 2. The verifier's reading ======================================================================================
GOOD = ps.parse(HEALTHY_POSTURE)


@pytest.mark.parametrize("word", [
    HEALTHY_POSTURE.replace("v1", "v2"), HEALTHY_POSTURE + ";x=1", HEALTHY_POSTURE.replace("groups=DMA:3,", "groups=DMA:3,DMA:1,"),
    HEALTHY_POSTURE.replace(f"lsm={HEALTHY_LSM}", "lsm=Selinux"), HEALTHY_POSTURE.replace("no_group=none", "no_group=0"),
    HEALTHY_POSTURE.replace("no_group=none", "no_group=0600:1,0600:1"), HEALTHY_POSTURE.replace("no_group=none", "no_group=06A0:1"),
    HEALTHY_POSTURE.replace("no_group=none", "no_group=" + ",".join(f"0{i}00:1" for i in range(7))), HEALTHY_POSTURE.replace(";sig_enforce=N", ";sig_enforce=1"),
    HEALTHY_POSTURE.replace(";iommus=2", ""), HEALTHY_POSTURE.replace("lockdown=integrity;", "lockdown=integrity;x;"),
    " " + HEALTHY_POSTURE, HEALTHY_POSTURE.replace(";lockdown=integrity;lsm=", ";lsm=" + HEALTHY_LSM + ";lockdown=integrity;lsm=")])
def test_a_word_not_written_by_this_initrd_version_is_not_read(word):
    assert ps.parse(word) is None


def test_control_the_healthy_word_is_read_field_by_field():
    assert GOOD.lockdown == "integrity" and "bpf" in GOOD.lsm and GOOD.sig_enforce == "N" and GOOD.iommus == 2
    assert GOOD.groups == {"DMA": 3, "blocked": 1} and GOOD.no_group == {}


def judged(word: str, locked: bool = True) -> ps.PostureFinding:
    p = ps.parse(word)
    assert p is not None, word
    return ps.judge(p, rawio_locked=locked)


@pytest.mark.parametrize("change, bad", [
    ((",bpf,", ","), "BPF LSM"),
    (("iommus=2;groups=DMA:3,blocked:1", "iommus=0;groups=none"), "no IOMMU"),
    (("groups=DMA:3,blocked:1", "groups=DMA:3,identity:1"), "1 identity"),
    (("groups=DMA:3,blocked:1", "groups=unmanaged:2"), "2 unmanaged"),
    (("groups=DMA:3,blocked:1", "groups=unknown:1,DMA:1"), "1 unknown"),
    (("groups=DMA:3,blocked:1", "groups=none"), "no group"),
    (("groups=DMA:3,blocked:1", "groups=DMA:1,DMA-FQ:2,blocked:1"), "2 DMA-FQ"),     # lazy: iommu.strict not in effect
    (("no_group=none", "no_group=0300:3"), "3 of class 0300"),
    (("no_group=none", "no_group=0806:1,0c03:2"), "2 of class 0c03"),
    (("kexec_load_disabled=1", "kexec_load_disabled=0"), "kexec"),
])
def test_each_state_that_falls_short_is_named(change, bad):
    f = judged(HEALTHY_POSTURE.replace(*change))
    assert len(f.bad) == 1 and bad in f.bad[0] and not f.unread, f.bad


def test_signatures_count_as_enforced_under_lockdown_or_with_sig_enforce():
    """module_sig_check() (kernel/module/signing.c): without sig_enforce, security_locked_down() refuses unsigned ones."""
    assert not judged(HEALTHY_POSTURE).bad
    f = judged(HEALTHY_POSTURE.replace("lockdown=integrity", "lockdown=none").replace("sig_enforce=N", "sig_enforce=Y"))
    assert len(f.bad) == 1 and "not locked down" in f.bad[0], f.bad
    f = judged(HEALTHY_POSTURE.replace("lockdown=integrity", "lockdown=none"))
    assert len(f.bad) == 2 and "signatures" in f.bad[1]
    f = judged(HEALTHY_POSTURE.replace("lockdown=integrity", "lockdown=?"))
    assert not f.bad and f.unread == ["the lockdown level", "whether module signatures are enforced"]
    assert not judged(HEALTHY_POSTURE.replace("sig_enforce=N", "sig_enforce=?")).unread


def test_unread_fields_are_unread_not_bad():
    f = judged("tgos-posture:v1;lockdown=?;lsm=?;sig_enforce=?;kexec_load_disabled=?;iommus=?;groups=?;no_group=?")
    assert not f.bad and len(f.unread) == 7


def test_without_the_lock_the_groups_types_are_not_proven():
    f = judged(HEALTHY_POSTURE, locked=False)
    assert len(f.bad) == 1 and "D-129" in f.bad[0] and f.facts["group_types_locked"] is False


# === 3. K-11 with the posture word ==================================================================================
WITH = ["enter-initrd", HEALTHY_POSTURE, T.PIN, "leave-initrd", "sysinit", "ready"]


def test_k11_reads_the_deployment_word_after_the_posture_word():
    f = T.judged(WITH)
    assert f.ok and f.sequence_ok and f.posture == HEALTHY_POSTURE and f.cfs_sha256 == T.CFS, f.problems


@pytest.mark.parametrize("words", [
    ["enter-initrd", T.PIN, HEALTHY_POSTURE, "leave-initrd", "sysinit", "ready"],
    ["enter-initrd", HEALTHY_POSTURE, HEALTHY_POSTURE, T.PIN, "leave-initrd", "sysinit", "ready"],
    ["enter-initrd", HEALTHY_POSTURE, "leave-initrd", "sysinit", "ready"],
    ["enter-initrd", T.PIN, "leave-initrd", HEALTHY_POSTURE, "sysinit", "ready"],
    ["enter-initrd", T.PIN, "leave-initrd", "sysinit", "ready", HEALTHY_POSTURE],
    [HEALTHY_POSTURE, "enter-initrd", T.PIN, "leave-initrd", "sysinit", "ready"],
    ["enter-initrd", HEALTHY_POSTURE, "tgos-deployment:other", "leave-initrd", "sysinit", "ready"],
    ["enter-initrd", HEALTHY_POSTURE, "something-else", "leave-initrd", "sysinit", "ready"],
])
def test_a_posture_word_anywhere_else_fails_k11(words):
    f = T.judged(words)
    assert not f.ok and not f.sequence_ok and f.posture is None, f.problems


# === 4. K-13 in the appraisal =======================================================================================
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_control_a_protected_start_with_a_healthy_posture_passes_k13(mode):
    c, _ = T.appraise(mode=mode, words=WITH)
    assert c["K-11"].status == PASS and c["K-13"].status == PASS, c["K-13"].detail
    assert c["K-13"].evidence["word"] == HEALTHY_POSTURE and c["K-13"].evidence["facts"]["group_types_locked"] is True
    assert "Shown, not counted" in c["K-13"].detail and not c["K-13"].evidence["counted"]


def test_k13_is_not_counted_in_the_verdict():
    assert "K-13" not in VERDICT_CHECKS
    good, gv = T.appraise(words=WITH)
    bad, bv = T.appraise(words=[w.replace("lockdown=integrity", "lockdown=none") for w in WITH])
    assert good["K-13"].status == PASS and bad["K-13"].status == FAIL
    assert (gv["state"], gv["failing"], gv["unverified"]) == (bv["state"], bv["failing"], bv["unverified"])


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_k13_is_na_off_protected_boots(mode):
    c, _ = T.appraise(T.cs.STOCK_ARGV + [T.MEASURED_OS], mode)
    assert c["K-13"].status == NA and c["K-13"].evidence["applies"] is False


def test_an_initrd_older_than_e377_leaves_k13_unknown_and_k11_unchanged():
    c, _ = T.appraise()
    assert c["K-11"].status == PASS and c["K-13"].status == UNKNOWN and "older than E-377" in c["K-13"].detail


def test_k13_needs_k11s_preconditions():
    c, _ = T.appraise(words=WITH, pins=False)
    assert c["K-13"].status == UNKNOWN and "pins_deployment" in c["K-13"].detail
    c, _ = T.appraise(words=WITH, pcr11=None)
    assert c["K-13"].status == UNKNOWN and "not TPM-bound" in c["K-13"].detail
    c, _ = T.appraise(words=WITH, log=None)
    assert c["K-13"].status == UNKNOWN and "no PCR 11 log" in c["K-13"].detail


def test_k13_judges_the_posture_whether_or_not_the_deployment_is_listed():
    c, _ = T.appraise(words=WITH, reference=T.listing())
    assert c["K-11"].status == FAIL and c["K-13"].status == PASS, c["K-13"].detail


def test_a_word_out_of_place_leaves_k13_unknown():
    c, _ = T.appraise(words=["enter-initrd", T.PIN, HEALTHY_POSTURE, "leave-initrd", "sysinit", "ready"])
    assert c["K-11"].status == FAIL and c["K-13"].status == UNKNOWN


@pytest.mark.parametrize("reason", ["rawio", "rawio-holder"])
def test_a_missing_lock_fails_k13(reason):
    c, _ = T.appraise(words=["enter-initrd", f"tgos-deployment:unpinned:{reason}", "leave-initrd", "sysinit", "ready"])
    assert c["K-13"].status == FAIL and "D-129" in c["K-13"].detail, c["K-13"].detail


def test_a_word_from_before_the_lock_check_leaves_k13_unknown():
    c, _ = T.appraise(words=["enter-initrd", "tgos-deployment:unpinned:cmdline", "leave-initrd", "sysinit", "ready"])
    assert c["K-13"].status == UNKNOWN and "before D-129's check" in c["K-13"].detail, c["K-13"].detail


@pytest.mark.parametrize("reason, status", [("init", PASS), ("no-ostree", PASS), ("rawio", FAIL), ("cmdline", FAIL),
                                            ("future-reason", FAIL)])
def test_a_posture_proves_the_lock_only_with_a_word_from_after_the_check(reason, status):
    words = ["enter-initrd", HEALTHY_POSTURE, f"tgos-deployment:unpinned:{reason}", "leave-initrd", "sysinit", "ready"]
    c, _ = T.appraise(words=words)
    assert c["K-13"].status == status, c["K-13"].detail
    assert c["K-13"].evidence["facts"]["group_types_locked"] is (status == PASS)


def test_a_posture_this_verifier_cannot_read_leaves_k13_unknown():
    c, _ = T.appraise(words=["enter-initrd", "tgos-posture:v2;all=fine", T.PIN, "leave-initrd", "sysinit", "ready"])
    assert c["K-11"].status == PASS and c["K-13"].status == UNKNOWN and "tgos-posture:v1" in c["K-13"].detail


def test_an_unread_field_leaves_k13_unknown_and_a_bad_one_fails_it():
    unread = HEALTHY_POSTURE.replace("groups=DMA:3,blocked:1", "groups=?")
    c, _ = T.appraise(words=[unread if w == HEALTHY_POSTURE else w for w in WITH])
    assert c["K-13"].status == UNKNOWN and "the IOMMU groups" in c["K-13"].detail
    both = unread.replace("no_group=none", "no_group=0200:1")
    c, _ = T.appraise(words=[both if w == HEALTHY_POSTURE else w for w in WITH])
    assert c["K-13"].status == FAIL and "1 of class 0200" in c["K-13"].detail


def test_k13_shows_what_was_measured():
    c, _ = T.appraise(words=WITH)
    d = c["K-13"].detail
    for part in ("lockdown integrity", HEALTHY_LSM, "sig_enforce N", "kexec_load_disabled 1", "2 IOMMU(s)", "3 DMA", "1 blocked",
                 "PCI devices without a group: none", "not covered"):
        assert part in d, (part, d)
    amd = HEALTHY_POSTURE.replace("no_group=none", "no_group=0600:1,0806:1")
    c, _ = T.appraise(words=[amd if w == HEALTHY_POSTURE else w for w in WITH])
    assert c["K-13"].status == PASS and "1 of class 0806 (the IOMMU itself)" in c["K-13"].detail, c["K-13"].detail


@pytest.mark.parametrize("word", ["SYSTEMD_FORCE_MEASURE=0", "systemd.mask=systemd-pcrphase-initrd.service"])
def test_k13_needs_k6(word):
    c, _ = T.appraise(T.ARGV + [word], words=WITH)
    assert c["K-6"].status == FAIL and c["K-13"].status == UNKNOWN and "K-6 does not pass" in c["K-13"].detail


def test_k13_needs_systemds_own_protected_word():
    c, _ = T.appraise(T.cs.STOCK_ARGV + T.UNMARKED + ['x="y tgos.mode=protected"'], words=WITH)
    assert c["K-13"].status == UNKNOWN and "systemd's own reading" in c["K-13"].detail, c["K-13"].detail


def test_review_rp77_5_a_posture_word_without_a_deployment_word_says_so():
    f = T.judged(["enter-initrd", HEALTHY_POSTURE, "leave-initrd", "sysinit", "ready"])
    assert f.problems == ["no TGOS deployment measurement follows the posture word"], f.problems


def test_ki210_no_released_kernel_is_74_or_newer_while_k13_cannot_take_io1s_apu_exemption():
    """KI-210: since Linux 7.4 the AMD IOMMU driver gives the GPU in an APU an identity group whatever
    amd_iommu=force_isolation says. IO-1 exempts that group (RuntimeState.amd_apu_igpu_identity_groups); the posture word
    counts group types and names no device, so K-13 would fail every AMD APU PC. The entries held to D-127's rule (released,
    tested or unnamed; test_examined_kernels.held_to_the_rule) must keep to kernels before 7.4 until the word names the
    devices of identity groups (D-180)."""
    import json
    from test_examined_kernels import LIST, TESTED, _tested_versions, held_to_the_rule
    tested = _tested_versions(json.loads(TESTED.read_text()))
    newer = []
    for e in json.loads(LIST.read_text())["entries"]:
        m = re.match(r"(\d+)\.(\d+)\.", str(e.get("kernel_version")))
        assert m, e.get("kernel_version")
        if held_to_the_rule(e, tested) and (int(m[1]), int(m[2])) >= (7, 4):
            newer.append(f"{e.get('image')} {e['kernel_version']}")
    assert not newer, f"KI-210: K-13 cannot take IO-1's AMD APU exemption on {newer}"
