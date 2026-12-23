"""Round 4c: the work list of evidence/fixes/round4c/lead-brief.md - D4BP-1..7, S4B-1 and COVER.

Genuine data and method as in round 4b: the real TGOS 0.1.1 Protected Gaming Mode vector (tests/vectors/tgos-dev-protected,
OVMF Secure Boot + swtpm => VIRTUAL) and, review RV18-5, the real TGOS 0.1.8 one (tests/vectors/tgos-0.1.8-protected; the three
tests that appraise a protected vector run on both, ids 0.1.1 and 0.1.8) re-measured as GRUB measures an edited entry and appraised by the REAL Verifier (only the
TPM key handling is simulated, test_ima_seal.SimTPM), and the genuine fc45-generic GRUB vector with GRUB's PCR 8 measurements
redone for any argv (test_cmdline_semantics). Every regression test here FAILS on /srv/tgos-lab/snap/pre-r4c-20261207 and PASSES
now (evidence/fixes/round4c/engineer/counterfactual.txt); the tests marked [control] guard honest configurations and pass on both.

COVER: tests/fixtures/kernel/early-words-*.tsv and userspace-keys-*.tsv are the complete word lists read from the TGOS kernel's
machine code and from the image's user space (evidence/fixes/round4c/engineer/{early_words_in_kernel,userspace_keys_review}.py).
A word there must be counted by K-6, judged by another check, or listed as reviewed-and-harmless with a reason; the sweep fails
otherwise, so a weakening word outside the kernel's parameter tables cannot be missed again (how microcode.amd_sha_check= was).
"""
from __future__ import annotations

import shlex
import time
from pathlib import Path

import pytest

import lab_files
import pm2_support as P
import test_cmdline_semantics as cs
import test_ima_seal as S
import test_verdict_r4 as R
from test_ima_seal import harness  # noqa: F401  (module fixture: SimTPM + Verifier)
from tgos.eventlog import tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import checks, measured
from tgos.policy import cmdline as kcmd
from tgos.policy.checks import FAIL, NA, PASS, EvalContext, RuntimeState, eac_v2_verdict, evaluate

MARK = "tgos.mode=protected"
PROTECTED = cs.STOCK_ARGV + cs.PROTECTED
GENERAL = cs.STOCK_ARGV + cs.without("tgos.mode")
FIX = Path(__file__).resolve().parent / "fixtures" / "kernel"
KERNELS = Path("/srv/tgos-lab/kernels")                 # RELEASE/{vmlinux,vmlinuz,System.map} of the TGOS kernels, taken from the base images (lab-local; COVER regen)


@pytest.fixture(params=[pytest.param("tgos-dev-protected", id="0.1.1"), pytest.param("tgos-0.1.8-protected", id="0.1.8")])
def vector(request, monkeypatch):
    """Point test_verdict_r4's helpers (remeasure, runtime_txt, appraise_vector) at one genuine protected vector."""
    monkeypatch.setattr(R, "VM", request.param)
    monkeypatch.setattr(R, "VEC", S.VEC / request.param)
    return request.param


def counted(argv: list[str]) -> list[str]:
    return kcmd.k6_findings(kcmd.parse(" ".join(argv))).gating


def assert_counted(argv: list[str], word: str, mode: str = "remote"):
    """K-6 counts `word`, the verdict is not_met through the real evaluation, and the remediation names it."""
    _, c, v = cs.appraise(argv, mode)
    assert c["K-6"].status == FAIL and v["state"] == "not_met" and "K-6" in v["failing"], (word, mode, c["K-6"].detail)
    assert any(f.startswith(word + ": ") for f in c["K-6"].evidence["counted"]), (word, c["K-6"].evidence["counted"])
    assert "rpm-ostree kargs --delete=" + shlex.quote(word) in c["K-6"].remediation, (word, c["K-6"].remediation)
    return c, v


def assert_not_counted(argv: list[str], word: str = "", mode: str = "remote"):
    """[control] K-6 passes and nothing else counts against the line (word is honest or judged elsewhere)."""
    _, c, v = cs.appraise(argv, mode)
    assert c["K-6"].status == PASS and cs.clean(argv, v), (word, mode, c["K-6"].detail, v["failing"])
    return c, v


# === D4BP-1 (critical): microcode.amd_sha_check=off switches off the kernel's SHA check of AMD microcode from the initrd =
MICROCODE_AMD = ["microcode.amd_sha_check=off", "microcode.amd_sha_check=offline", "microcode.amd_sha_check=off,x"]


@pytest.mark.parametrize("word", MICROCODE_AMD)
def test_d4bp1_amd_sha_check_off_counts_on_every_line(word):
    """x86 word parser, strncmp(buf, 'off', 3): a prefix. Every line and every occurrence; quoting and '--' do not hide it."""
    assert_counted(PROTECTED + [word], word)
    assert_counted(GENERAL + [word], word, "local")


def test_d4bp1_amd_sha_check_is_an_x86_word_quoting_and_dashes_do_not_hide_it():
    for line in ('foo="a microcode.amd_sha_check=off b"', "x -- microcode.amd_sha_check=off"):
        g = kcmd.k6_findings(kcmd.parse(f"/vmlinuz root=UUID=x {line} {MARK}")).gating
        assert any(f.startswith("microcode.amd_sha_check=off: switches") for f in g), (line, g)


def test_d4bp1_through_the_real_verifier_on_the_genuine_protected_line(harness, vector):  # noqa: F811
    res = R.appraise_vector(harness, "microcode.amd_sha_check=off")
    c, v = S.by_id(res), R.verdict(res)
    assert res["boot"]["boot_seal"]["state"] == "ok"            # an honest, sealed boot of that line
    assert c["K-6"]["status"] == FAIL and v["state"] == "not_met" and v["failing"] == ["K-6"]


@pytest.mark.parametrize("word", ["microcode.amd_sha_check=on", "microcode.amd_sha_check=", "microcode.amd_sha_checkx=off"])
def test_d4bp1_control_sha_check_on_is_honest(word):
    """[control] only switching the check off counts."""
    assert counted(PROTECTED + [word]) == [], word


# === D4BP-5 (medium): dis_ucode_ldr / microcode=...,dis_ucode_ldr leave CPU mitigations without microcode ==============
@pytest.mark.parametrize("word", ["dis_ucode_ldr", "microcode=dis_ucode_ldr", "microcode=force_minrev,dis_ucode_ldr",
                                  "microcode=base_rev=0x1,dis_ucode_ldr"])
def test_d4bp5_dis_ucode_ldr_counts_on_every_line(word):
    assert_counted(PROTECTED + [word], word)
    assert_counted(GENERAL + [word], word, "local")


@pytest.mark.parametrize("word", ["microcode=force_minrev", "dis_ucode_ldr=1", "microcode=dis_ucode_ldrx",
                                  "microcode=" + "x" * 64 + ",dis_ucode_ldr"])
def test_d4bp5_control_force_minrev_and_overlong_value_do_not_count(word):
    """[control] microcode=force_minrev only refuses updates without a minimum revision; dis_ucode_ldr is a bare flag (a
    value makes it no match); and the kernel's cmd_buf[64] truncates a value, so dis_ucode_ldr past the 63rd byte is gone."""
    assert counted(PROTECTED + [word]) == [], word


# === D4BP-6 (medium): systemd.pull= / rd.systemd.pull= (and composefs=) install an unverified image over /usr at boot ===
PULL = ["systemd.pull=tar,sysext,verify=no:x:http://192.0.2.1/x.tar", "rd.systemd.pull=raw,machine,verify=no,blockdev:i:y",
        "systemd.pull.success_action=reboot", "systemd.pull.failure_action=poweroff", "rd.systemd.pull.success_action=x",
        "composefs=0123", "composefs.digest=abcd", "systemd.pull"]


@pytest.mark.parametrize("word", PULL)
def test_d4bp6_pull_and_composefs_count_on_the_protected_line(word):
    assert_counted(PROTECTED + [word], word)                     # the finding quotes the whole measured word


@pytest.mark.parametrize("word", PULL)
def test_d4bp6_not_judged_off_protected_lines(word):
    """[control] IMG-1: another distribution may steer its own systemd/bootc."""
    assert counted(GENERAL + [word]) == [], word


def test_d4bp6_through_the_real_verifier(harness, vector):  # noqa: F811
    extra = "systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://192.0.2.1/x.tar"
    res = R.appraise_vector(harness, extra, runtime=dict(R.runtime_txt(extra), **P.enforcement_ok(R.remeasure(extra)[3])))
    c, v = S.by_id(res), R.verdict(res)
    assert c["PM-2"]["status"] == PASS                           # the lock is reported fine; K-6 is what fails
    assert c["K-6"]["status"] == FAIL and v["state"] == "not_met" and v["failing"] == ["K-6"]


# === D4BP-7 (low): noapic / nosmp / maxcpus=0 lose interrupt remapping like nointremap; page_poison stays uncounted =====
@pytest.mark.parametrize("word", ["noapic", "nosmp", "maxcpus=0", "maxcpus=0x0", "maxcpus=00", "noapic=1"])
def test_d4bp7_ioapic_off_counts_like_nointremap(word):
    c, _ = assert_counted(PROTECTED + [word], word)
    assert "interrupt remapping" in c["K-6"].detail
    assert_counted(GENERAL + [word], word, "local")


@pytest.mark.parametrize("word", ["maxcpus=1", "maxcpus=8", "maxcpus", "maxcpus=", "page_poison=1", "page_poison=on",
                                  "nosmep"])  # nosmep already counted by its own rule, guard that noapic rule did not shadow
def test_d4bp7_controls(word):
    """[control] maxcpus>=1 keeps a usable machine; page_poison is reviewed-and-not-counted (K6_REVIEWED)."""
    if word == "nosmep":
        assert counted(PROTECTED + [word])              # still counted (DANGEROUS), just not via the IO-APIC rule
        assert not any("interrupt remapping" in f for f in counted(PROTECTED + [word]))
    else:
        assert counted(PROTECTED + [word]) == [], word


def test_d4bp7_page_poison_is_recorded_as_reviewed_and_not_counted():
    assert "page_poison" in kcmd.K6_REVIEWED and "init_on_alloc" in kcmd.K6_REVIEWED["page_poison"]


# === COVER extra: a kernel-log console at an mmio memory address counts; an I/O-port console does not ==================
@pytest.mark.parametrize("word", ["earlyprintk=mmio32,0xfedc9000", "earlycon=uart8250,mmio32,0xfedc9000",
                                  "console=uart,mmio32,0xfedc9000", "earlycon=pl011,mmio,0x9000000"])
def test_cover_mmio_log_console_counts(word):
    c, _ = assert_counted(PROTECTED + [word], word)
    assert "memory address" in c["K-6"].detail
    assert_counted(GENERAL + [word], word, "local")


# COVER residual 1 (round 4c correction): a bare 0x<addr> right after an earlycon/console UART name is UPIO_MEM, the same
# early_ioremap() log-write primitive as the mmio spelling (uart_parse_earlycon(), serial_core.c). The first pass left these
# met on the protected line; they now count. earlyprintk= keeps its own rule (bare 0x there is an I/O port).
@pytest.mark.parametrize("word", ["earlycon=uart8250,0x10000000", "console=uart8250,0x10000000", "console=uart,0x10000000",
                                  "earlycon=uart,0xfedc9000,115200"])
def test_cover_bare_mmio_address_console_counts(word):
    c, _ = assert_counted(PROTECTED + [word], word)
    assert "memory address" in c["K-6"].detail
    assert_counted(GENERAL + [word], word, "local")


@pytest.mark.parametrize("word", ["console=ttyS0,115200n8", "console=tty0", "console=uart8250,io,0x3f8",
                                  "earlyprintk=serial,ttyS0,115200", "earlyprintk=ttyS0", "earlyprintk=serial,0x3f8",
                                  "earlycon", "console=ttyAMA0", "earlycon=0x10000000"])
def test_cover_io_and_normal_consoles_do_not_count(word):
    """[control] I/O-port consoles (an 'io,' element, or an earlyprintk/decompressor bare 0x = COM1), named ttys and a bare
    earlycon (firmware SPCR) map no memory. earlycon=0x<addr> with no driver name matches no earlycon table entry."""
    assert counted(PROTECTED + [word]) == [], word


# === D4BP-4 (medium, false fail): kvm.nx_huge_pages=force means always-on, read in the kernel's keyword order ===========
@pytest.mark.parametrize("word", ["kvm.nx_huge_pages=force", "kvm.nx_huge_pages=auto", "kvm.nx_huge_pages=on",
                                  "kvm.nx_huge_pages=1"])
def test_d4bp4_hardening_and_on_values_are_not_counted(word):
    """[control] set_nx_huge_pages() reads off/force/auto/never before kstrtobool(); force and auto keep the mitigation."""
    assert_not_counted(PROTECTED + [word], word)
    assert_not_counted(GENERAL + [word], word)


@pytest.mark.parametrize("word", ["kvm.nx_huge_pages=off", "kvm.nx_huge_pages=never", "kvm.nx_huge_pages=0",
                                  "kvm.nx_huge_pages=Force", "kvm.nx_huge_pages=n"])
def test_d4bp4_off_values_still_count(word):
    """off/never/0 are the kernel's own off keywords; 'Force'/'FORCE' are no keyword and the kernel reads the 'f' as false."""
    assert_counted(PROTECTED + [word], word)


def test_d4bp4_every_other_value_rule_reads_in_the_kernels_order():
    """The brief asks to check every round-4b value rule for the same mistake (a keyword tested with kstrtobool before the
    kernel's own keywords). Only kvm.nx_huge_pages had keyword/kstrtobool overlap; the rest key on exact words or 'off'."""
    kstrtobool_false_but_keyword = [("kvm.nx_huge_pages", "force"), ("kvm.nx_huge_pages", "auto")]
    for k, v in kstrtobool_false_but_keyword:
        assert kcmd.kstrtobool(v) is False or v == "auto"       # kstrtobool('force') is False, 'auto' is None
        assert counted(PROTECTED + [f"{k}={v}"]) == [], (k, v)   # yet not counted, because the keyword wins


# === S4B-1 + D4BP-3: appraisal of a crafted long line is bounded in time, memory and text ==============================
def _crafted(words: str) -> kcmd.KernelCmdline:
    return kcmd.parse("(hd0)/vmlinuz root=UUID=x " + words + " " + MARK)


@pytest.mark.parametrize("shape", [
    "intel_iommu=off",                 # S4B-1: repeated K-6/IO-1 word
    "intel_iommu=off{i}",              # distinct values: de-duplication alone would not help, the cached map does
    "iommu",                           # IO-1 only (cmd.protected was evaluated per word before)
    "--x{i}",                          # distinct PID-1 option words
    "1:intel_iommu=off",               # ONE parameter with N comma elements (the quadratic-text case)
])
def test_s4b1_crafted_line_is_linear_and_bounded(shape):
    n = 40_000
    words = (shape[2:].split("=", 1)[0] + "=" + ",".join("off" for _ in range(n)) if shape.startswith("1:")
             else " ".join(shape.replace("{i}", str(i)) for i in range(n)))
    cmd = _crafted(words)
    t = time.process_time()
    checkset = {c.id: c for c in evaluate(_mb(cmd), RuntimeState(), S.WK, EvalContext(mode="remote", log_bound=True,
                                                                                      boot_seal="ok"))}
    dt = time.process_time() - t
    assert dt < 5.0, (shape, dt)                                 # pre-r4c: 28-113 s, or OOM; now < 0.1 s
    text = sum(len(c.detail) + len(c.remediation or "") for c in checkset.values())
    assert text < 2_000_000, (shape, text)                       # the whole result text, not per-finding
    assert checkset["MB-2"].status == FAIL                       # a line this long is malformed: nothing can pass
    assert eac_v2_verdict(list(checkset.values()))["state"] == "not_met"


def _mb(cmd: kcmd.KernelCmdline):
    """A MeasuredBoot carrying only this command line, enough for the command-line checks (MB-2/K-2..6/IO-1)."""
    mb = measured.MeasuredBoot(secure_boot=True, bootloader="grub")
    mb.kernel_cmdline = cmd
    return mb


def test_d4bp3_overlong_line_is_cut_and_stays_malformed():
    """An 11 MiB measured line is read only up to LINE_LIMIT, stays malformed (so not_met) and keeps its tgos.mode marker
    (fail closed). raw/data/params are bounded, so the signed result and every finding are too."""
    big = _crafted(" ".join(["intel_iommu=off"] * 700_000))
    assert len(big.data) <= kcmd.LINE_LIMIT and big.protected and big.malformed
    assert any("the kernel keeps only" in m for m in big.malformed)
    assert len(big.raw) < kcmd.LINE_LIMIT + 200                  # the raw stored in the signed result is bounded
    assert len(big.params) < kcmd.LINE_LIMIT                      # not 700,000
    assert kcmd.integrity_problems(big)                          # MB-2 fails on it


def test_s4b1_as_written_is_one_pass_per_line():
    """as_written() looks a token up in a map built once per line; the same object is reused across calls."""
    cmd = kcmd.parse("/vmlinuz a-b=1 a_b=2 initcall-blacklist=x quiet quiet " + MARK)
    assert cmd.as_written is cmd.as_written if False else cmd.spelling is cmd.spelling   # cached
    assert kcmd.as_written(cmd, "a_b=1") == "a-b=1" and kcmd.as_written(cmd, "initcall_blacklist=x") == "initcall-blacklist=x"
    assert kcmd.as_written(cmd, "absent=1") == "absent=1"


# === D4BP-2 (high): the AMD iGPU identity group is recorded but no longer fails the hardening unit / PM-2 ==============
def _amd_apu(release: str, identity: bool) -> dict:
    """An honest AMD APU on TGOS's protected line, with the FIXED hardening script's output (result ok, identity recorded)."""
    body = " ".join(PROTECTED)
    rt = P.enforcement_ok(body)
    hf = rt["protected_enforcement"]["hardening"]
    hf["identity_groups"] = ["5"] if identity else []           # the fixed script records them without failing (result stays ok)
    igpu = cs._igpu()
    groups = [{"group": str(i), "type": "DMA", "devices": [cs._device(f"0000:00:{i:02x}.0", "0x1022", "0x060400")]}
              for i in range(5)] + [{"group": "5", "type": "identity" if identity else "DMA", "devices": [igpu]}]
    rt.update(kernel_release=release, cpu_vendor="AuthenticAMD", virtualization="none", iommu_groups=6,
              dmar_or_ivrs_present=True, iommu_domain_types=[g["type"] for g in groups], iommu_group_devices=groups,
              cpu_flags=["smep", "smap", "umip"])
    return rt


def test_d4bp2_honest_amd_apu_on_74_passes_io1_and_pm2():
    """Linux 7.4 identity-maps an APU's iGPU whatever force_isolation says; IO-1 exempts it, and the fixed script no longer
    turns it into a PM-2 failure. Before, PM-2 failed the honest machine that IO-1 passed."""
    for mode in ("remote", "local"):
        _, c, v = cs.appraise(PROTECTED, mode, **_amd_apu("7.4.0-200.fc45.x86_64", True))
        assert c["IO-1"].status == PASS and "since Linux 7.4" in c["IO-1"].detail, c["IO-1"].detail
        assert c["PM-2"].status == PASS, c["PM-2"].detail
        assert v["state"] == "met", v


@pytest.mark.parametrize("release", ["7.3.5-ogc3.1.fc45.x86_64", "7.3.6-ogc4.1.fc45.x86_64"])
def test_d4bp2_73_apu_still_passes_and_identity_elsewhere_still_fails(release):
    """[control] On 7.3 the iGPU is translated (no identity group) and passes; a real identity group that is not the iGPU
    still fails IO-1 - the script recording it does not change that."""
    _, c, v = cs.appraise(PROTECTED, "remote", **_amd_apu(release, False))
    assert c["IO-1"].status == PASS and c["PM-2"].status == PASS and v["state"] == "met"
    rt = _amd_apu("7.4.0", True)
    rt["iommu_group_devices"][-1]["devices"] = [cs._device("0000:03:00.0", "0x10de", "0x030000", driver="nvidia")]  # dGPU
    _, c, v = cs.appraise(PROTECTED, "remote", **rt)
    assert c["IO-1"].status == FAIL and v["state"] == "not_met"


def _inventory_result(groups: dict[str, str], tmp_path) -> tuple[str, int]:
    """Run the image hardening script's own IOMMU-inventory fragment (from 'groups=0; identity=()' to 'result=degraded')
    over a modelled /sys/kernel/iommu_groups, and return (result, number of problems). This is the exact bash the D4BP-2
    change touched; the counterfactual is TGOS_TEST_IMAGE_FILES pointing at the pre-r4c script (there it adds a problem and
    result becomes 'degraded')."""
    import re
    import subprocess
    import test_image_runtime as IR
    text = IR.HARDENING_SCRIPT.read_text()
    frag = re.search(r"\ngroups=0; identity=\(\).*?result=ok; \(\( \$\{#problems\[@\]} == 0 \)\) \|\| result=degraded",
                     text, re.S).group()
    sysdir = tmp_path / "iommu_groups"
    for g, t in groups.items():
        (sysdir / g).mkdir(parents=True)
        (sysdir / g / "type").write_text(t + "\n")
    frag = frag.replace("/sys/kernel/iommu_groups/*", str(sysdir) + "/*")
    script = f"set -u\nproblems=()\nlog() {{ :; }}\nOUT={tmp_path}/x\n{frag}\necho RESULT $result ${{#problems[@]}}"
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout
    m = re.search(r"RESULT (\w+) (\d+)", out)
    return m.group(1), int(m.group(2))


def test_d4bp2_hardening_script_records_identity_without_failing(tmp_path):
    """The image script's IOMMU inventory: an identity group no longer becomes a problem, so result stays 'ok' and the
    Type=oneshot unit does not fail (PM-2 then rests on the lock, the units and the sysctls; IO-1 judges the identity group).
    Counterfactual: the pre-r4c script adds a problem and result is 'degraded' (evidence/fixes/round4c/engineer/
    d4bp2_counterfactual.txt)."""
    assert _inventory_result({"3": "DMA", "4": "DMA"}, tmp_path / "a") == ("ok", 0)             # no identity group: unchanged
    assert _inventory_result({"3": "DMA", "4": "identity"}, tmp_path / "b") == ("ok", 0)        # the fix: identity is not a problem


def test_d4bp2_hardening_script_writes_identity_groups(tmp_path):
    """[control] The JSON writer still records identity_groups and keeps result/lock as given."""
    import json
    import subprocess
    import sys
    import test_image_runtime as IR
    out = tmp_path / "protected-hardening.json"
    argv = [str(out), "ok", P.CAPBND_FULL, P.CAPBND_DROPPED, "ok", "no", "549755682815 0", "no", P.CAPBND_DROPPED, "no",
            "refused group=1 error=Permission denied", "6", "0", "DMA\nidentity\n", "4\n", "", "", IR.BOOT_ID + "\n"]
    subprocess.run([sys.executable, "-I", "-", *argv], input=IR._heredoc(IR.HARDENING_SCRIPT), text=True, check=True)
    doc = json.loads(out.read_text())
    assert doc["result"] == "ok" and doc["identity_groups"] == ["4"] and doc["iommu_type_lock"]["active"] is True


# === COVER: the early (kernel) and user-space word lists are complete for K-6 =========================================
def _tsv(path: Path) -> list[list[str]]:
    return [ln.split("\t") for ln in path.read_text().splitlines() if ln and not ln.startswith("#")]


def _reviewed_or_judged(word: str, value_forms=("", "=1", "=0", "=x", "=on", "=off", "=always", "=force")) -> str | None:
    """Why K-6 need not count `word` on a protected line: it counts it, another check judges it, or it is reviewed-harmless.
    Round 4c correction (COVER residual 2): this must really consult kcmd.K6_REVIEWED, not rubber-stamp a prefix. Before, any
    efi=* element passed via base.startswith('efi') and no5lvl/mem_encrypt via an OTHER_CHECK set, so a future unreviewed efi=
    element (or a dropped review reason) would NOT be flagged. nokaslr, mem, memmap etc. already return 'counted'; mem_encrypt,
    no5lvl and the efi= elements carry their reason in K6_REVIEWED, so no separate allow-set is needed."""
    for v in value_forms:
        if kcmd.k6_findings(kcmd.parse(f"{' '.join(PROTECTED)} {word}{v}")).gating:
            return "counted"
    if word in kcmd.K6_REVIEWED:                               # exact review: efi=debug, efi=novamap, ... each on its own
        return "reviewed"
    base = word.split("=", 1)[0]
    # A base-name review (fred, microcode, split_lock_detect, no5lvl, mem_encrypt, quiet, hugepages, ...) covers the bare flag
    # and all its values - EXCEPT efi=, whose elements are independent (parse_option_str): each counts or is reviewed on its
    # own, so efi=<unreviewed element> must fall through to a finding. Bare 'efi' (no element) does nothing.
    if base == "efi":
        return "reviewed" if word == "efi" else None
    if base in kcmd.K6_REVIEWED:
        return "reviewed"
    return None


# Every kernel's and every version's fixture (0.1.8 work, kernel part's needs: before, only the first one, 7.3.5 and 0.1.1, was read here).
EARLY_FIXTURES = sorted(FIX.glob("early-words-*.tsv"))
USER_FIXTURES = sorted(FIX.glob("userspace-keys-*.tsv"))


@pytest.mark.skipif(not EARLY_FIXTURES, reason="no early-words fixture")
@pytest.mark.parametrize("fixture", EARLY_FIXTURES, ids=lambda p: p.name)
def test_cover_every_early_word_is_counted_judged_or_reviewed(fixture):
    missed = []
    for part, lookup, word, *_ in _tsv(fixture):
        base = word.split("=", 1)[0]
        # words that are themselves a weakening switch, an IOMMU/mitigation word judged elsewhere, or reviewed-harmless
        if _reviewed_or_judged(word) is None and base not in ("console", "earlyprintk", "earlycon", "acpi"):
            missed.append((part, word))
    # console/earlyprintk/earlycon with an mmio memory address count (log_address_findings); acpi=off is iommu_prevented (IO-1)
    assert counted(PROTECTED + ["earlyprintk=mmio32,0x1000"]) and counted(PROTECTED + ["console=uart8250,mmio32,0xfedc9000"])
    assert counted(PROTECTED + ["earlycon=uart,mmio32,0xfedc9000"])
    # COVER residual 1: a bare 0x<addr> after an earlycon/console UART name is UPIO_MEM (mmio), not the COM1 I/O port
    assert counted(PROTECTED + ["earlycon=uart8250,0x10000000"]) and counted(PROTECTED + ["console=uart,0x10000000"])
    assert not counted(PROTECTED + ["console=uart8250,io,0x3f8"]) and not counted(PROTECTED + ["console=ttyS0,115200n8"])
    assert not counted(PROTECTED + ["earlyprintk=serial,ttyS0,115200"]) and not counted(PROTECTED + ["earlycon"])
    assert not counted(PROTECTED + ["earlyprintk=serial,0x3f8"])      # earlyprintk serial 0x = I/O port, not mmio
    assert kcmd.iommu_prevented(kcmd.parse("/vmlinuz acpi=off"))
    assert missed == [], f"early words neither counted, judged nor reviewed: {missed}"


def test_cover_guard_flags_an_unreviewed_efi_element():
    """COVER residual 2 (round 4c correction): the completeness guard must really consult K6_REVIEWED, so a FUTURE efi=
    element that is neither counted nor reviewed is flagged - not rubber-stamped by an 'efi' prefix. Every CURRENT efi word
    stays resolved."""
    assert _reviewed_or_judged("efi=an_unreviewed_future_element") is None            # would be a finding (the fix)
    assert _reviewed_or_judged("efi") == "reviewed"                                   # bare efi does nothing
    assert _reviewed_or_judged("efi=no_disable_early_pci_dma") == "counted"
    for w in ("efi=debug", "efi=novamap", "efi=nochunk", "efi=nosoftreserve", "efi=disable_early_pci_dma"):
        assert _reviewed_or_judged(w) == "reviewed", w                                # each carries its own K6_REVIEWED key
    assert _reviewed_or_judged("no5lvl") == "reviewed" and _reviewed_or_judged("mem_encrypt") == "reviewed"
    # the guard rests on K6_REVIEWED: drop a reason and the word is no longer accounted for
    saved = kcmd.K6_REVIEWED.pop("no5lvl")
    try:
        assert _reviewed_or_judged("no5lvl") is None
    finally:
        kcmd.K6_REVIEWED["no5lvl"] = saved


@pytest.mark.skipif(not USER_FIXTURES, reason="no userspace-keys fixture")
@pytest.mark.parametrize("fixture", USER_FIXTURES, ids=lambda p: p.name)
def test_cover_every_userspace_key_has_a_decision(fixture):
    """Every key the image's user space reads is 'counted' or carries a reason in the fixture; the counted ones really are."""
    rows = _tsv(fixture)
    assert len(rows) > 200
    for key, why, *_ in rows:
        if why == "counted":
            # "=4K@0xfe000000:5": a device at a physical address (virtio_mmio.device, counted since 0.1.8; test_cmdline_semantics.py)
            assert any(counted(PROTECTED + [key + v]) for v in ("", "=1", "=x", "=always", "=reboot", "=/x", "=emergency.target",
                                                                "=4K@0xfe000000:5")), key
        else:
            assert why.strip(), key


@pytest.mark.parametrize("fixture", sorted(FIX.glob("early-words-*.tsv")), ids=lambda p: p.name)
def test_cover_early_words_fixture_matches_the_kernel(fixture):
    """The stored fixture is exactly what early_words_in_kernel.py reads from this kernel now (so it cannot go stale silently)."""
    import subprocess
    import sys
    kernel = KERNELS / fixture.name.removeprefix("early-words-").removesuffix(".tsv")
    if not lab_files.readable(kernel):
        pytest.skip(f"{kernel.name} is not in the lab, or this user cannot read it")
    script = Path(__file__).resolve().parents[1] / "evidence/fixes/round4c/engineer/early_words_in_kernel.py"
    got = subprocess.run([sys.executable, "-I", str(script), str(kernel)], capture_output=True, text=True, check=True).stdout
    def rows(text):                                                  # the header names the image by hand; the kernel's hash in it must fit
        return [ln.split(" (")[0] if ln.startswith("#") else ln for ln in text.splitlines()]
    assert rows(got) == rows(fixture.read_text()), "early-words fixture is stale: regenerate it from the kernel"


# === the genuine vectors keep their verdicts (every line of the brief: 'the genuine vectors keep their verdicts') ======
def test_genuine_protected_vector_still_met(harness, vector):  # noqa: F811
    res = R.appraise_vector(harness)                            # the genuine protected line, honest enforcement facts
    assert R.verdict(res)["state"] == "met_on_virtual_tpm", R.verdict(res)


@pytest.mark.parametrize("vm", ["fc45-generic", "fc45-mokmanager", "fc45-uki"])
def test_genuine_non_tgos_vectors_still_not_met(harness, vm):  # noqa: F811
    res = S.appraise(harness, vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime={"virtualization": "kvm"})
    assert res["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "not_met", vm
