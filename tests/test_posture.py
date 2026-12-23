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
from test_pin_initrd_scripts import (APU_GPU, APU_GPU_WORD, HEALTHY_LSM, HEALTHY_POSTURE, HEALTHY_POSTURE_V1, HEALTHY_POSTURE_V2, KERNEL,
                                     CPUINFO, NO_OSTREE, PIN as PIN_DIR, PROTECTED_LINE, _settings, fake_proc, fake_sys, fake_sysroot,
                                     run)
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
    ("a" * 97, "?"), ("a" * 96, "a" * 96)])                          # v2 holds 96 characters (E-471), v1 held 200
def test_the_security_modules_are_written_only_as_a_plain_list(tmp_path, text, lsm):
    word = posture_of(tmp_path, lsm=text)
    assert f";lsm={lsm};" in word and word.count(";") == 11, word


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
    assert ";iommus=1;groups=DMA-FQ:1;no_group=0300:2;" in word, word
    word = posture_of(tmp_path / "b", iommus=0, groups=(), pci=())
    assert ";iommus=0;groups=none;no_group=none;" in word, word


AMD = ((False, "0x060000\n"), True, (False, "0x080600\n"), True, True)     # 00:00.0 host bridge, 00:02.0 the IOMMU


def test_review_rp77_1_an_amd_pcs_iommu_and_host_bridge_without_a_group_are_named_and_accepted(tmp_path):
    """On AMD PCs the IOMMU's own function and often the host bridge have no group: counted by class, not a failure."""
    word = posture_of(tmp_path, pci=AMD)
    assert ";no_group=0600:1,0806:1;" in word, word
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
    assert f";no_group={want};" in posture_of(tmp_path, pci=pci)


def test_review_rp77_3_a_missing_directory_is_unread_not_empty(tmp_path):
    for i, rel in enumerate(("class/iommu", "kernel/iommu_groups", "bus/pci/devices")):
        sys_ = fake_sys(tmp_path / str(i))
        import shutil
        shutil.rmtree(sys_ / rel)
        rc, calls = run(tmp_path / str(i), "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, sys_=sys_, keep_posture=True)
        fields = {"class/iommu": ["iommus"], "kernel/iommu_groups": ["groups", "identity"],
                  "bus/pci/devices": ["no_group"]}[rel]
        assert all(f";{f}=?" in calls[0] for f in fields) and calls[0].count("=?") == len(fields), calls[0]


@pytest.mark.parametrize("fault", ["posture_word() {\n    return 1\n}\n_unused() {", "posture_word() {\n    exit 3\n}\n_unused() {",
                                   "posture_word() {\n    echo half\n    return 1\n}\n_unused() {"])
def test_a_posture_function_that_stops_early_is_measured_as_unreadable_and_the_start_goes_on(tmp_path, fault):
    """The release review's note: an empty word would make pcrextend refuse it, and every protected start restart."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path),
                    keep_posture=True, change=("posture_word() {", fault))
    assert rc == 0 and calls[0] == "tgos-posture:unreadable" and calls[1].startswith("tgos-deployment:composefs-verity:")
    c, _ = T.appraise(words=["enter-initrd", calls[0], T.PIN, "leave-initrd", "sysinit", "ready"])
    assert c["K-11"].status == PASS and c["K-13"].status == UNKNOWN, c["K-13"].detail


@pytest.mark.parametrize("guard, said", [("exit 0", "on"), ("exit 1", "off"), ("kill -9 $$", "off"), (None, "off")],
                         ids=["it holds", "it does not hold", "the check was killed", "no such program"])
def test_v3_the_guard_is_on_only_when_it_was_tried_and_holds(tmp_path, guard, said):
    """D-345: tgos-memory-guard tries what it promises. Whatever goes wrong with it, the start goes on and the word says `off`."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path), keep_posture=True, guard=guard)
    assert rc == 0 and calls[0] == HEALTHY_POSTURE.replace("guard=on", "guard=" + said) and len(calls) == 2, calls
    assert ps.parse(calls[0]).memory_guard is (said == "on")
    assert (ps.NO_GUARD in judged(calls[0]).bad) == (said == "off")


def test_the_guard_is_put_in_first_and_measured_after_it_was_tried():
    unit, service = (_settings(SCRIPT.parent / f"tgos-{name}.service") for name in ("memory-guard", "measure-deployment"))
    assert "ConditionKernelCommandLine=tgos.mode=protected" in unit and "ConditionPathExists=/etc/initrd-release" in unit and "DefaultDependencies=no" in unit
    assert "ExecStart=/usr/libexec/tgos/tgos-memory-guard" in unit and "Type=oneshot" in unit and not any("FailureAction" in x for x in unit)
    after = next(x for x in service if x.startswith("After=")).split("=", 1)[1].split()
    assert "tgos-memory-guard.service" in after and not any("tgos-memory-guard" in x for x in service if x.startswith(("Requires=", "BindsTo=")))
    assert "initrd-switch-root.target" in next(x for x in unit if x.startswith("Before=")).split("=", 1)[1].split()


def test_a_system_without_the_directories_is_unread(tmp_path):
    sys_ = tmp_path / "empty-sys"
    sys_.mkdir()
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, sys_=sys_, keep_posture=True)
    assert calls[0] == ("tgos-posture:v3;lockdown=?;lsm=?;sig_enforce=?;kexec_load_disabled=1;iommus=?;groups=?;"
                        "no_group=?;kernel=7.3.6-ogc4.1.fc45.x86_64;mem_encrypt=0;identity=?;guard=on"), calls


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
    HEALTHY_POSTURE.replace(":v3;", ":v4;"), HEALTHY_POSTURE + ";x=1", HEALTHY_POSTURE_V1 + ";x=1", HEALTHY_POSTURE_V2 + ";x=1",
    HEALTHY_POSTURE.replace(":v3;", ":v2;"), HEALTHY_POSTURE_V2.replace(":v2;", ":v3;"), HEALTHY_POSTURE_V2.replace(":v2;", ":v1;"),
    HEALTHY_POSTURE_V1.replace(":v1;", ":v2;"), HEALTHY_POSTURE.replace("guard=on", "guard=?"), HEALTHY_POSTURE.replace("guard=on", "guard="),
    HEALTHY_POSTURE.replace("groups=DMA:3,", "groups=DMA:3,DMA:1,"),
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
    (("groups=DMA:3,blocked:1", "groups=DMA:3,identity:1"), "1 identity"),                     # v2: with its device
    (("groups=DMA:3,blocked:1", "groups=unmanaged:2"), "2 unmanaged"),
    (("groups=DMA:3,blocked:1", "groups=unknown:1,DMA:1"), "1 unknown"),
    (("groups=DMA:3,blocked:1", "groups=none"), "no group"),
    (("groups=DMA:3,blocked:1", "groups=DMA:1,DMA-FQ:2,blocked:1"), "2 DMA-FQ"),     # lazy: iommu.strict not in effect
    (("no_group=none", "no_group=0300:3"), "3 of class 0300"),
    (("no_group=none", "no_group=0806:1,0c03:2"), "2 of class 0c03"),
    (("kexec_load_disabled=1", "kexec_load_disabled=0"), "kexec"),
])
def test_each_state_that_falls_short_is_named(change, bad):
    word = HEALTHY_POSTURE.replace(*change)
    if "identity:" in word:
        word = word.replace("identity=none", "identity=8086.0200.root.dmar.f.e1000e.0")   # a network card
    f = judged(word)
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
    assert "K-13 itself is shown, not counted (D-180)" in c["K-13"].detail and not c["K-13"].evidence["counted"]


def test_k13_itself_is_not_in_the_verdict():
    """What it says of the states counts in the checks that ask for them (D-219, tests/test_measured_state.py)."""
    assert "K-13" not in VERDICT_CHECKS


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_k13_is_na_off_protected_boots(mode):
    c, _ = T.appraise(T.cs.STOCK_ARGV + [T.MEASURED_OS], mode)
    assert c["K-13"].status == NA and c["K-13"].evidence["applies"] is False


def test_an_initrd_older_than_e377_leaves_k13_unknown_and_k11_unchanged():
    c, _ = T.appraise()
    assert c["K-11"].status == PASS and c["K-13"].status == UNKNOWN and "older than E-377" in c["K-13"].detail


def test_k13_needs_a_record_and_k11s_other_preconditions():
    c, _ = T.appraise(words=WITH, pins=False)
    assert c["K-13"].status == UNKNOWN and "records_state" in c["K-13"].detail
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
    c, _ = T.appraise(words=["enter-initrd", "tgos-posture:v3;all=fine", T.PIN, "leave-initrd", "sysinit", "ready"])
    assert c["K-11"].status == PASS and c["K-13"].status == UNKNOWN and "tgos-posture:v1" in c["K-13"].detail


def test_an_unread_field_leaves_k13_unknown_and_a_bad_one_fails_it():
    unread = HEALTHY_POSTURE.replace("groups=DMA:3,blocked:1", "groups=?").replace("identity=none", "identity=?")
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


def test_ki210_a_kernel_from_74_on_needs_the_word_that_names_identity_devices():
    """KI-210: since Linux 7.4 the AMD IOMMU driver gives the GPU in an APU an identity group whatever
    amd_iommu=force_isolation says. IO-1 exempts that group (RuntimeState.amd_apu_igpu_identity_groups); version 1 of the
    word counted group types and named no device, so K-13 would have failed every AMD APU PC. The entries held to
    D-127's rule (released, tested or unnamed; test_examined_kernels.held_to_the_rule) may name a kernel from 7.4 on only
    while the initrd measures version 2, which names the devices of identity groups (E-471, D-216)."""
    import json
    from test_examined_kernels import LIST, TESTED, _tested_versions, held_to_the_rule
    tested = _tested_versions(json.loads(TESTED.read_text()))
    newer = []
    for e in json.loads(LIST.read_text())["entries"]:
        m = re.match(r"(\d+)\.(\d+)\.", str(e.get("kernel_version")))
        assert m, e.get("kernel_version")
        if held_to_the_rule(e, tested) and (int(m[1]), int(m[2])) >= (7, 4):
            newer.append(f"{e.get('image')} {e['kernel_version']}")
    text = SCRIPT.read_text()
    names = 'echo "tgos-posture:v3;' in text and ";identity=$identity;" in text and "tgos-posture:v3" in ps.WORD_V3.pattern
    assert names or not newer, f"KI-210: K-13 cannot take IO-1's AMD APU exemption on {newer}"


# === 4. Version 2: the kernel, memory encryption and the devices of identity groups (E-471, D-216, KI-210) =========
def v2_of(tmp_path: Path, proc_kw: dict | None = None, **kw) -> str:
    """posture_of() with a /proc of the test's own (fake_proc's osrelease and cpuinfo)."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sys_=fake_sys(tmp_path, **kw),
                    sysroot=fake_sysroot(tmp_path), proc=fake_proc(tmp_path, **(proc_kw or {})), keep_posture=True)
    assert rc == 0 and len(calls) == 2 and calls[1].startswith("tgos-deployment:composefs-verity:"), calls
    return calls[0]


def field(word: str, name: str) -> str:
    return dict(part.split("=", 1) for part in word.split(";")[1:])[name]


IDENT = ("DMA\n", "identity\n", "DMA\n")              # group 1 is the identity group


def identity_of(tmp_path: Path, *devices: dict, proc_kw: dict | None = None) -> str:
    return field(v2_of(tmp_path, proc_kw, groups=IDENT, members={1: list(devices)}), "identity")


@pytest.mark.parametrize("text, kernel", [
    (KERNEL + "\n", KERNEL), ("7.4.0-ogc5.1.fc45.x86_64\n", "7.4.0-ogc5.1.fc45.x86_64"), (None, "?"), ("", "?"),
    ("7.4.0 x\n", "?"), ("7.4.0/x\n", "?"), ("7.4.0;x=1\n", "?"), ("7" * 48 + "\n", "7" * 48), ("7" * 49 + "\n", "?")])
def test_v2_the_kernel_release_is_written_as_the_kernel_says_it_or_unread(tmp_path, text, kernel):
    assert field(v2_of(tmp_path, {"osrelease": text}), "kernel") == kernel


@pytest.mark.parametrize("flags, mem", [
    ("svm smep smap", "0"), ("svm sme smep", "1"), ("sev", "1"), ("svm sev_es sev_snp", "0"), ("smex sevx", "0"),
    ("svm\tsme\tsmep", "1")])
def test_v2_memory_encryption_is_read_from_the_first_flags_line(tmp_path, flags, mem):
    """Only the words sme and sev of the `flags` line count, as IO-1's CPU flags: not sev_es, and not `vmx flags`."""
    assert field(v2_of(tmp_path, {"cpuinfo": CPUINFO.format(flags=flags)}), "mem_encrypt") == mem


@pytest.mark.parametrize("cpuinfo", [None, "", "processor\t: 0\nvendor_id\t: GenuineIntel\n", "vmx flags\t: sme\n"])
def test_v2_without_a_flags_line_memory_encryption_is_unread(tmp_path, cpuinfo):
    assert field(v2_of(tmp_path, {"cpuinfo": cpuinfo}), "mem_encrypt") == "?"


def test_v2_the_gpu_of_an_apu_in_an_identity_group_is_named(tmp_path):
    word = v2_of(tmp_path, groups=IDENT, members={1: [APU_GPU]})
    assert field(word, "groups") == "DMA:2,identity:1" and field(word, "identity") == APU_GPU_WORD, word
    assert ps.parse(word).identity == [[ps.Device("1002", "0300", "1022", "ivhd", "f", "amdgpu", True)]]


@pytest.mark.parametrize("change, named", [
    ({"vendor": "0x8086\n"}, "8086.0300.1022.ivhd.f.amdgpu.1"), ({"vendor": None}, "?.0300.1022.ivhd.f.amdgpu.1"),
    ({"vendor": "0x10020\n"}, "?.0300.1022.ivhd.f.amdgpu.1"), ({"class": "0x038000\n"}, "1002.0380.1022.ivhd.f.amdgpu.1"),
    ({"class": "0x0300\n"}, "1002.?.1022.ivhd.f.amdgpu.1"), ({"class": None}, "1002.?.1022.ivhd.f.amdgpu.1"),
    ({"bridge": None}, "1002.0300.root.ivhd.f.amdgpu.1"), ({"bridge": ("0000:00:08.1", "0x1002\n")},
                                                            "1002.0300.1002.ivhd.f.amdgpu.1"),
    ({"bridge": ("0000:00:08.1", None)}, "1002.0300.root.ivhd.f.amdgpu.1"),     # no PCI device above it: as the agent
    ({"bridge": ("0000:00:08.1", "junk\n")}, "1002.0300.?.ivhd.f.amdgpu.1"),
    ({"iommu": "dmar0"}, "1002.0300.1022.dmar.f.amdgpu.1"), ({"iommu": None}, "1002.0300.1022.-.f.amdgpu.1"),
    ({"iommu": "smmu3"}, "1002.0300.1022.?.f.amdgpu.1"), ({"removable": "removable\n"}, "1002.0300.1022.ivhd.r.amdgpu.1"),
    ({"removable": "unknown\n"}, "1002.0300.1022.ivhd.u.amdgpu.1"), ({"removable": None}, "1002.0300.1022.ivhd.-.amdgpu.1"),
    ({"removable": "maybe\n"}, "1002.0300.1022.ivhd.?.amdgpu.1"), ({"driver": "radeon"}, "1002.0300.1022.ivhd.f.radeon.1"),
    ({"driver": None, "drm": False}, "1002.0300.1022.ivhd.f.-.0"), ({"drm": False}, "1002.0300.1022.ivhd.f.amdgpu.0"),
    ({"driver": "vfio-pci", "drm": False}, "1002.0300.1022.ivhd.f.vfio-pci.0"),
    ({"driver": "a" * 17}, "1002.0300.1022.ivhd.f.?.1"), ({"driver": "Amdgpu"}, "1002.0300.1022.ivhd.f.?.1")])
def test_v2_each_field_of_a_device_is_read_as_io1_reads_it_or_unread(tmp_path, change, named):
    assert identity_of(tmp_path, change) == named


def test_v2_groups_are_separated_by_commas_and_a_groups_devices_by_plus(tmp_path):
    gpu, audio = APU_GPU, {"address": "0000:c4:00.1", "class": "0x040300\n", "driver": "snd_hda_intel", "drm": False}
    word = v2_of(tmp_path, groups=IDENT, members={1: [gpu, audio]})
    assert field(word, "identity") == APU_GPU_WORD + "+1002.0403.1022.ivhd.f.snd_hda_intel.0", word
    word = v2_of(tmp_path / "b", groups=("identity\n", "DMA\n", "identity\n"), members={0: [gpu], 2: [audio]})
    assert field(word, "identity") == APU_GPU_WORD + ",1002.0403.1022.ivhd.f.snd_hda_intel.0", word
    assert ps.parse(word) is not None


def test_v2_more_devices_than_the_word_holds_or_a_group_without_one_are_unread(tmp_path):
    three = [dict(APU_GPU, address=f"0000:c4:00.{i}") for i in range(3)]
    word = v2_of(tmp_path, groups=IDENT, members={1: three})
    assert field(word, "identity") == "?" and ps.parse(word) is not None, word
    word = v2_of(tmp_path / "b", groups=("identity\n", "identity\n", "identity\n"),
                 members={i: [three[i]] for i in range(3)})
    assert field(word, "identity") == "?" and field(word, "groups") == "identity:3", word
    word = v2_of(tmp_path / "c", groups=IDENT)                      # an identity group whose devices/ is empty
    assert field(word, "identity") == "?" and ps.parse(word) is not None, word
    word = v2_of(tmp_path / "d", groups=("DMA\n", None), members={0: [APU_GPU]})   # types unread: devices not named
    assert field(word, "groups") == "?" and field(word, "identity") == "?", word


def test_v2_a_count_over_9999_is_unread_so_the_word_stays_short(tmp_path):
    word = v2_of(tmp_path, groups=("DMA\n",) * 10000)
    assert field(word, "groups") == "?" and field(word, "identity") == "?", word
    word = v2_of(tmp_path / "b", groups=("DMA\n",) * 9999)
    assert field(word, "groups") == "DMA:9999", word
    word = v2_of(tmp_path / "c", pci=((False, "0x020000\n"),) * 10000)
    assert field(word, "no_group") == "?", word


def test_v2_the_longest_word_the_script_can_write_stays_under_512_characters():
    """Each field at the most the script writes (its MAX_ limits): the verifier reads 512 characters of a PCR 11 word."""
    from tgos.eventlog.systemd_log import MAX_WORD
    text = SCRIPT.read_text()
    lim = {k: int(v) for k, v in re.findall(r"^(MAX_[A-Z]+)=([0-9]+)$", text, re.M)}
    assert lim == {"MAX_CLASSES": 6, "MAX_IDENTITY": 2, "MAX_LSM": 96, "MAX_KERNEL": 48, "MAX_COUNT": 9999}
    count = str(lim["MAX_COUNT"])
    device = ".".join(("1002", "0300", "1022", "ivhd", "f", "a" * 16, "1"))
    word = ("tgos-posture:v3;lockdown=confidentiality;lsm=" + ",".join(["a" * 31] * 3)[:lim["MAX_LSM"]].rstrip(",") +
            ";sig_enforce=N;kexec_load_disabled=1;iommus=" + count + ";groups=" +
            ",".join(f"{k}:{count}" for k in ("DMA", "DMA-FQ", "blocked", "identity", "unknown", "unmanaged")) +
            ";no_group=" + ",".join(f"0{i}00:{count}" for i in range(lim["MAX_CLASSES"])) +
            ";kernel=" + "7" * lim["MAX_KERNEL"] + ";mem_encrypt=1;identity=" + device + "+" + device + ";guard=off")
    assert len(",".join(["a" * 31] * 3)[:96].rstrip(",")) == 95
    assert len(word) <= MAX_WORD == 512, len(word)
    longest = word.replace(",".join(["a" * 31] * 3)[:96].rstrip(","), "a" * 96)
    assert len(longest) <= 512, len(longest)


def test_v2_a_long_but_healthy_word_from_the_script_is_read(tmp_path):
    lsm = ",".join(["abcdefghijklmnop"] * 6)[:96].rstrip(",")
    gpu = dict(APU_GPU, driver="a" * 16)
    word = v2_of(tmp_path, {"osrelease": "7.4." + "1" * 44 + "\n"}, lsm=lsm, groups=IDENT,
                 members={1: [gpu, dict(gpu, address="0000:c4:00.1")]},
                 pci=tuple((False, f"0x0{i}0000\n") for i in range(6)))
    assert len(word) <= 512 and ps.parse(word) is not None, (len(word), word)


def waited(tmp_path: Path, members: dict, wait: int = 3, later=None) -> tuple[str, str, float]:
    """The word and the script's output with GPU_WAIT set to `wait` tenths; `later(sys_)` runs 0.2 s after the start."""
    import threading
    import time
    sys_ = fake_sys(tmp_path, groups=IDENT, members=members)
    timer = threading.Timer(0.2, later, (sys_,)) if later else None
    t0 = time.monotonic()
    if timer:
        timer.start()
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sys_=sys_,
                    sysroot=fake_sysroot(tmp_path), keep_posture=True, change=("\nGPU_WAIT=50\n", f"\nGPU_WAIT={wait}\n"))
    took = time.monotonic() - t0
    if timer:
        timer.join()
    assert rc == 0 and len(calls) == 2, calls
    return calls[0], (tmp_path / "output.txt").read_text(), took


def test_v2_the_script_waits_a_bounded_time_for_an_apus_gpu_card(tmp_path):
    """Review RV471-2: an AMD display device in an identity group without a card yet, bound to nothing or to its GPU
    driver, makes the script wait for the card, at most GPU_WAIT tenths of a second; then it reads what is there."""
    for i, dev in enumerate(({"drm": False}, {"drm": False, "driver": None}, {"drm": False, "class": "0x038000\n"})):
        word, out, took = waited(tmp_path / str(i), {1: [dev]})
        assert "waited 300 ms for the GPU driver's card" in out and took >= 0.3, out
        assert field(word, "identity").endswith(".0"), word


def test_v2_a_card_that_comes_during_the_wait_is_read(tmp_path):
    word, out, took = waited(tmp_path, {1: [{"drm": False}]}, wait=50,
                             later=lambda s: (s / "devices/pci0000:00/0000:00:08.1/0000:c4:00.0/drm/card1").mkdir(parents=True))
    assert field(word, "identity") == APU_GPU_WORD and "waited" in out and took < 4, (word, took)


@pytest.mark.parametrize("members", [{}, {1: [APU_GPU]}, {1: [{"drm": False, "driver": "vfio-pci"}]},
                                     {1: [{"drm": False, "vendor": "0x8086\n"}]}, {1: [{"drm": False, "class": "0x040300\n"}]}])
def test_v2_every_other_pc_reads_at_once(tmp_path, members):
    word, out, took = waited(tmp_path, members, wait=50)
    assert "waited" not in out and took < 4, (out, took)


def test_v2_the_wait_comes_after_d129s_check_and_before_the_reading():
    text = SCRIPT.read_text()
    assert text.index("if scan || scan; then") < text.index("while [ \"$waited\" -lt \"$GPU_WAIT\" ] && gpu_pending; do") \
        < text.index("\nposture=$(posture_word)\n")
    assert re.search(r"^GPU_WAIT=50$", text, re.M)                      # five seconds at most


# --- the verifier's reading of version 2 ------------------------------------------------------------------------
APU_74 = (HEALTHY_POSTURE.replace("groups=DMA:3,blocked:1", "groups=DMA:3,blocked:1,identity:1")
          .replace(f"kernel={KERNEL}", "kernel=7.4.0-ogc5.1.fc45.x86_64").replace("identity=none", "identity=" + APU_GPU_WORD))


def test_v2_control_the_word_is_read_field_by_field():
    p = ps.parse(APU_74)
    assert (p.version, p.kernel, p.mem_encrypt, p.groups) == (3, "7.4.0-ogc5.1.fc45.x86_64", "0",
                                                                {"DMA": 3, "blocked": 1, "identity": 1})
    assert [[d.text() for d in g] for g in p.identity] == [[APU_GPU_WORD]]
    v1 = ps.parse(HEALTHY_POSTURE_V1)
    assert (v1.version, v1.kernel, v1.mem_encrypt, v1.identity) == (1, None, "?", None)


@pytest.mark.parametrize("change", [
    ("identity=" + APU_GPU_WORD, "identity=none"),                                 # a group the devices do not name
    ("identity=" + APU_GPU_WORD, f"identity={APU_GPU_WORD},{APU_GPU_WORD}"),       # two groups named, one counted
    ("identity:1", "identity:2"),                                                  # one named, two counted
    ("identity=" + APU_GPU_WORD, f"identity={APU_GPU_WORD}+{APU_GPU_WORD}+{APU_GPU_WORD}"),   # more than it holds
    ("groups=DMA:3,blocked:1,identity:1", "groups=?"),                             # named although not counted
    ("groups=DMA:3,blocked:1,identity:1", "groups=DMA:3"),
    ("identity=" + APU_GPU_WORD, "identity=?;x=1"), ("mem_encrypt=0", "mem_encrypt=2"), ("kernel=7.4.0", "kernel=7.4.0 "),
    ("identity=" + APU_GPU_WORD, "identity=" + APU_GPU_WORD.replace(".1", ".2")),
    ("identity=" + APU_GPU_WORD, "identity=" + APU_GPU_WORD.replace("amdgpu", "AMDGPU")),
    ("identity=" + APU_GPU_WORD, "identity=" + APU_GPU_WORD.replace("ivhd", "ivhd0")),
    (";mem_encrypt=0", ""), (";identity=" + APU_GPU_WORD, ""), (";kernel=7.4.0-ogc5.1.fc45.x86_64", "")])
def test_v2_a_word_whose_identity_devices_do_not_fit_is_not_read(change):
    assert ps.parse(APU_74.replace(*change)) is None


def test_v2_identity_unread_is_read_only_where_identity_groups_were_counted():
    assert ps.parse(APU_74.replace("identity=" + APU_GPU_WORD, "identity=?")).identity is None
    assert ps.parse(HEALTHY_POSTURE.replace("identity=none", "identity=?")) is None
    assert ps.parse(HEALTHY_POSTURE.replace("groups=DMA:3,blocked:1", "groups=?").replace("identity=none", "identity=?"))


def judged2(word: str, isolated: bool = True, mem: bool = False) -> ps.PostureFinding:
    p = ps.parse(word)
    assert p is not None, word
    return ps.judge(p, rawio_locked=True, force_isolation=isolated, mem_encrypt_requested=mem)


def apu(**change) -> str:
    """APU_74 with the device's fields changed (vendor, klass, bridge, iommu, removable, driver, drm) or the word's
    kernel/mem_encrypt."""
    word = APU_74
    if "kernel" in change:
        word = word.replace("kernel=7.4.0-ogc5.1.fc45.x86_64", "kernel=" + change.pop("kernel"))
    if "mem_encrypt" in change:
        word = word.replace("mem_encrypt=0", "mem_encrypt=" + change.pop("mem_encrypt"))
    d = dict(zip(("vendor", "klass", "bridge", "iommu", "removable", "driver", "drm"), APU_GPU_WORD.split(".")), **change)
    return word.replace("identity=" + APU_GPU_WORD, "identity=" + ".".join(d.values()))


def test_v2_control_on_linux_74_the_gpu_of_an_apu_is_exempted_as_io1_exempts_it():
    f = judged2(APU_74)
    assert not f.bad and not f.unread and f.exempt == [APU_GPU_WORD], (f.bad, f.unread)
    assert f.facts["identity_exempt"] == [APU_GPU_WORD] and f.facts["version"] == 3


@pytest.mark.parametrize("change", [
    {"vendor": "8086"}, {"vendor": "?"}, {"klass": "0403"}, {"klass": "?"}, {"bridge": "1002"}, {"bridge": "?"},
    {"iommu": "dmar"}, {"iommu": "-"}, {"iommu": "?"}, {"removable": "r"}, {"driver": "vfio-pci"},
    {"driver": "vfio-pci", "drm": "0"}, {"driver": "?"}, {"driver": "nouveau"}])
def test_v2_a_device_that_is_not_an_apus_gpu_bound_to_its_driver_stays_a_failure(change):
    f = judged2(apu(**change))
    assert f.bad and "1 identity" in f.bad[-1] and not f.exempt, (f.bad, f.unread)


@pytest.mark.parametrize("change", [{"bridge": "root"}, {"bridge": "1022"}, {"klass": "0380"}, {"removable": "u"},
                                    {"removable": "-"}, {"removable": "?"}, {"driver": "radeon"}])
def test_v2_what_io1_accepts_is_accepted(change):
    f = judged2(apu(**change))
    assert not f.bad and not f.unread and len(f.exempt) == 1, (f.bad, f.unread)


@pytest.mark.parametrize("change", [{"drm": "0"}, {"driver": "-", "drm": "0"}, {"driver": "-"}, {"driver": "radeon", "drm": "0"}])
def test_v2_a_gpu_whose_driver_has_not_registered_a_card_is_unread_not_exempted(change):
    """The driver link stands from the start of a probe (drivers/base/dd.c really_probe()): only a registered card
    shows that the GPU driver took the device."""
    f = judged2(apu(**change))
    assert not f.bad and not f.exempt and len(f.unread) == 1 and "registered a card" in f.unread[0], (f.bad, f.unread)


def test_v2_before_linux_74_with_force_isolation_the_gpu_is_translated_so_identity_fails():
    """DV-R08: up to 7.3 amd_iommu=force_isolation keeps the PASID capability from being recorded, and the iGPU is
    translated; an identity iGPU group contradicts the measured line. Without force_isolation IO-1 exempts it."""
    for kernel in ("7.3.6-ogc4.1.fc45.x86_64", "6.17.1", "7.3", "x7.4"):
        f = judged2(apu(kernel=kernel))
        assert len(f.bad) == 2 and "before Linux 7.4" in f.bad[0] and "1 identity" in f.bad[1] and not f.exempt, f.bad
    f = judged2(apu(kernel="7.3.6-ogc4.1.fc45.x86_64"), isolated=False)
    assert not f.bad and f.exempt == [APU_GPU_WORD]
    for kernel in ("7.4", "7.10.2", "8.0.0", "10.1.1-x"):
        assert judged2(apu(kernel=kernel)).exempt == [APU_GPU_WORD], kernel


def test_v2_an_unread_kernel_release_is_unread():
    f = judged2(apu(kernel="?"))
    assert not f.bad and not f.exempt and len(f.unread) == 1 and "kernel's release" in f.unread[0], (f.bad, f.unread)


def test_v2_memory_encryption_rules_the_exemption_out_and_unread_flags_are_unread():
    """With memory encryption the kernel gives the GPU a DMA domain (IO-1: CPU flags sme/sev, or mem_encrypt= on the
    measured line other than off)."""
    for f in (judged2(apu(mem_encrypt="1")), judged2(APU_74, mem=True)):
        assert f.bad and "1 identity" in f.bad[-1] and not f.exempt and f.facts["identity_exemption"] == "memory encryption"
    f = judged2(apu(mem_encrypt="?"))
    assert not f.bad and not f.exempt and len(f.unread) == 1 and "memory encryption" in f.unread[0], (f.bad, f.unread)
    nic = apu(mem_encrypt="?", vendor="8086", klass="0200")
    f = judged2(nic)
    assert f.bad and "1 identity" in f.bad[-1] and not f.unread, (f.bad, f.unread)        # no GPU: the flags don't matter


def test_v2_an_apus_gpu_beside_another_identity_group_exempts_only_the_gpu():
    word = (APU_74.replace("identity:1", "identity:2")
            .replace("identity=" + APU_GPU_WORD, f"identity={APU_GPU_WORD},8086.0200.root.ivhd.f.e1000e.0"))
    f = judged2(word)
    assert f.exempt == [APU_GPU_WORD] and len(f.bad) == 1 and "1 identity" in f.bad[0], f.bad


def test_v2_a_group_of_a_gpu_and_another_function_is_exempted_only_if_both_are_the_apus_gpu():
    """IO-1 exempts a group only if EVERY device in it is the APU's GPU bound to its driver."""
    audio = "1002.0403.1022.ivhd.f.snd_hda_intel.0"
    f = judged2(APU_74.replace("identity=" + APU_GPU_WORD, f"identity={APU_GPU_WORD}+{audio}"))
    assert f.bad and not f.exempt
    two = APU_GPU_WORD + "+" + APU_GPU_WORD.replace("0300", "0380")
    assert judged2(APU_74.replace("identity=" + APU_GPU_WORD, "identity=" + two)).exempt == [two]
    unbound = "1002.0403.1022.ivhd.f.-.0"                 # another function without a driver yet: still no GPU's group
    f = judged2(APU_74.replace("identity=" + APU_GPU_WORD, f"identity={APU_GPU_WORD}+{unbound}"))
    assert f.bad and "1 identity" in f.bad[-1] and not f.exempt and not f.unread, (f.bad, f.unread)


def test_v2_too_many_identity_devices_to_name_leave_one_group_unread_and_the_others_fail():
    """Review RV471-1: a PC with passthrough in effect has many identity groups, more devices than the word names. A PC
    has one integrated GPU, so one group may be it (unread); the others fail, as in IO-1 and in version 1."""
    one_group = APU_74.replace("identity=" + APU_GPU_WORD, "identity=?")          # one group of three devices
    f = judged2(one_group)
    assert not f.bad and len(f.unread) == 1 and "at most two devices" in f.unread[0], (f.bad, f.unread)
    for n in (2, 3, 30):
        f = judged2(one_group.replace("identity:1", f"identity:{n}"))
        assert f.bad and f"{n - 1} identity" in f.bad[-1] and len(f.unread) == 1, (n, f.bad, f.unread)
    f = judged2(one_group.replace("identity:1", "identity:30").replace("kernel=7.4.0-ogc5.1.fc45.x86_64", f"kernel={KERNEL}"))
    assert f.bad and "30 identity" in f.bad[-1], f.bad                    # before 7.4 nothing could be exempted
    f = judged2(one_group.replace("identity:1", "identity:30").replace("mem_encrypt=0", "mem_encrypt=1"))
    assert f.bad and "30 identity" in f.bad[-1] and not f.unread, f.bad    # nor with memory encryption


def test_v2_what_rules_the_exemption_out_is_decided_before_an_unread_kernel():
    """Review RV471-4: memory encryption or another driver fail the group whatever the kernel is."""
    for word in (apu(kernel="?", mem_encrypt="1"), apu(kernel="?", driver="vfio-pci")):
        f = judged2(word)
        assert f.bad and "1 identity" in f.bad[-1] and not f.unread, (word, f.bad, f.unread)
    assert judged2(apu(kernel="?", mem_encrypt="?")).unread                 # both unread: still unread, not bad


def test_v1_words_keep_their_reading_an_identity_group_fails():
    """Version 1 names no device: an identity group fails, with or without force_isolation on the line."""
    word = HEALTHY_POSTURE_V1.replace("groups=DMA:3,blocked:1", "groups=DMA:3,identity:1")
    for isolated in (True, False):
        f = ps.judge(ps.parse(word), rawio_locked=True, force_isolation=isolated)
        assert len(f.bad) == 1 and "1 identity" in f.bad[0] and not f.exempt and not f.unread, (f.bad, f.unread)
        assert "version" not in f.facts
    assert not judged(HEALTHY_POSTURE_V1).bad


@pytest.mark.parametrize("word", [
    "tgos-posture:v1;lockdown=integrity;lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm;sig_enforce=Y;"
    "kexec_load_disabled=1;iommus=1;groups=DMA:6;no_group=none",
    "tgos-posture:v1;lockdown=integrity;lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm;sig_enforce=Y;"
    "kexec_load_disabled=1;iommus=0;groups=none;no_group=?"])
def test_v1_the_words_a_lab_vm_measured_are_still_read(word):
    """E-377's lab VM (VIRTUAL, evidence/posture/e377/vm/README.md): the two version 1 words it measured."""
    p = ps.parse(word)
    assert p is not None and p.version == 1 and p.iommus in (0, 1)


# --- K-13 with version 2 --------------------------------------------------------------------------------------------
def k13(word: str, argv=None):
    c, v = T.appraise(**({"argv": argv} if argv else {}), words=["enter-initrd", word, T.PIN, "leave-initrd", "sysinit",
                                                                   "ready"])
    return c["K-13"], v


def test_k13_passes_an_apu_on_linux_74_and_shows_the_exemption():
    c, _ = k13(APU_74)
    assert c.status == PASS, c.detail
    assert "exempted as an AMD APU's GPU" in c.detail and APU_GPU_WORD in c.detail and "kernel 7.4.0" in c.detail
    assert "Linux 7.4 and later, whatever amd_iommu=force_isolation says" in c.detail
    assert c.evidence["facts"]["identity_exempt"] == [APU_GPU_WORD]


def test_k13_takes_force_isolation_and_mem_encrypt_from_the_measured_line():
    c, _ = k13(apu(kernel=KERNEL))
    assert c.status == FAIL and "before Linux 7.4" in c.detail, c.detail
    argv = [a for a in T.ARGV if a != "amd_iommu=force_isolation"]
    c, _ = k13(apu(kernel=KERNEL), argv=argv)                 # without it, the 7.3 driver identity-maps the GPU itself
    assert c.status == PASS and "exempted as an AMD APU's GPU" in c.detail, c.detail
    assert "without amd_iommu=force_isolation on the measured line" in c.detail and "Linux 7.4 and later" not in c.detail
    c, _ = k13(APU_74, argv=T.ARGV + ["mem_encrypt=on"])
    assert c.status == FAIL and "1 identity" in c.detail, c.detail


def test_an_exempted_apu_keeps_the_verdict_and_another_identity_group_fails_io1():
    good, gv = k13(APU_74)
    bad, bv = k13(apu(vendor="8086"))
    assert good.status == PASS and bad.status == FAIL
    assert gv["state"] == "met" and (bv["state"], bv["failing"]) == ("not_met", ["IO-1"])


# --- the same decision as IO-1 on the same /sys ----------------------------------------------------------------
VARIANTS = [{}, {"vendor": "0x8086\n"}, {"class": "0x040300\n"}, {"class": "0x038000\n"}, {"bridge": None},
            {"bridge": ("0000:00:08.1", "0x1002\n")}, {"bridge": ("0000:00:08.1", None)}, {"iommu": "dmar0"},
            {"iommu": None}, {"removable": "removable\n"}, {"removable": "unknown\n"}, {"removable": None},
            {"driver": "radeon"}, {"driver": "vfio-pci"}, {"driver": None, "drm": False}, {"vendor": None}]


@pytest.mark.parametrize("change", VARIANTS)
@pytest.mark.parametrize("kernel, flags, isolated", [
    ("7.4.0-ogc5.1.fc45.x86_64", "svm smep", True), (KERNEL, "svm smep", True), (KERNEL, "svm smep", False),
    ("7.4.0-ogc5.1.fc45.x86_64", "svm sme smep", True), ("7.4.0-ogc5.1.fc45.x86_64", "svm sev", False)])
def test_k13s_exemption_is_io1s_on_the_same_sys(tmp_path, change, kernel, flags, isolated):
    """The word that the initrd's script writes from a /sys, judged by K-13, against IO-1's own exemption from the
    agent's reading of the same /sys (status/collectors.py iommu_group_identity, RuntimeState). With the GPU's card
    registered both decide the same; K-13 never exempts where IO-1 does not."""
    from tgos.policy.checks import RuntimeState
    from tgos.status.collectors import iommu_group_identity
    word = v2_of(tmp_path, {"osrelease": kernel + "\n", "cpuinfo": CPUINFO.format(flags=flags)}, groups=IDENT,
                 members={1: [change]})
    sys_ = tmp_path / "fakesys"
    rt = RuntimeState(kernel_release=kernel, cpu_flags=flags.split(),
                      iommu_group_devices=[iommu_group_identity(sys_ / "kernel/iommu_groups/1")])
    io1 = bool(rt.amd_apu_igpu_identity_groups()) and rt.igpu_exemption_applies(isolated)
    f = ps.judge(ps.parse(word), rawio_locked=True, force_isolation=isolated)
    assert bool(f.exempt) == io1, (word, f.bad, f.unread, rt.iommu_group_devices)
    if not io1:
        assert f.bad or f.unread, word


NIC = {"address": "0000:03:00.0", "vendor": "0x8086\n", "class": "0x020000\n", "bridge": ("0000:00:1c.0", "0x8086\n"),
       "driver": "e1000e", "drm": False}
AUDIO = {"address": "0000:c4:00.1", "class": "0x040300\n", "driver": "snd_hda_intel", "drm": False}


@pytest.mark.parametrize("groups, members", [
    (("identity\n", "DMA\n", "identity\n"), {0: [APU_GPU], 2: [NIC]}),          # the GPU and a passthrough card
    (("identity\n", "DMA\n", "identity\n"), {0: [NIC], 2: [APU_GPU]}),
    (("identity\n", "DMA\n"), {0: [APU_GPU, AUDIO]}),                         # the GPU shares a group with its audio
    (("identity\n", "identity\n"), {0: [APU_GPU], 1: [dict(APU_GPU, address="0000:c5:00.0", **{"class": "0x038000\n"})]}),
    (("identity\n", "identity\n", "identity\n"), {0: [APU_GPU], 1: [NIC], 2: [AUDIO]}),   # more than the word names
])
@pytest.mark.parametrize("kernel", ["7.4.0-ogc5.1.fc45.x86_64", KERNEL])
def test_k13s_exemption_is_io1s_with_several_groups(tmp_path, groups, members, kernel):
    """Review RV471-5: the same comparison as above with several identity groups and a mixed group. K-13 exempts no more
    groups than IO-1, the groups IO-1 does not exempt fail or stay unknown in K-13, and with more devices than the word
    names one group at most is unknown."""
    from tgos.policy.checks import RuntimeState
    from tgos.status.collectors import iommu_group_identity
    word = v2_of(tmp_path, {"osrelease": kernel + "\n"}, groups=groups, members=members)
    sys_ = tmp_path / "fakesys"
    rt = RuntimeState(kernel_release=kernel, cpu_flags=["svm", "smep"],
                      iommu_group_devices=[iommu_group_identity(sys_ / f"kernel/iommu_groups/{i}") for i in members])
    io1 = len(rt.amd_apu_igpu_identity_groups()) if rt.igpu_exemption_applies(True) else 0
    p = ps.parse(word)
    f = ps.judge(p, rawio_locked=True, force_isolation=True)
    n = p.groups["identity"]
    assert len(f.exempt) <= io1, (word, f.exempt)
    counts = [int(m[1]) for m in (re.search(r"translated: (\d+) identity", b) for b in f.bad) if m]
    failing = counts[0] if counts else 0
    unknown = n - len(f.exempt) - failing
    assert failing >= n - io1 - (1 if p.identity is None else 0) and unknown <= (1 if p.identity is None else n), (word, f.bad)
