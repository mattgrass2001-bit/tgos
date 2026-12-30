"""Round 4c: kernel parameters judged by what they DO to a booted TGOS kernel, not only by reading its sources.

1. Words that name a physical memory address the kernel then writes to (review NEW-1 of round 4c's second proof, and the
   trace_instance= and efifb observations of its correction pass). Booted: evidence/fixes/round4c/lead/words_boot.txt.
2. The parameter sweep (evidence/fixes/round4c/lead/param_sweep.py): the TGOS kernel booted once with EVERY name in its own
   parameter tables, in several value forms, on emulated VT-d and on emulated AMD-Vi (VIRTUAL hardware). Every word that made a
   protection disappear is in tests/fixtures/kernel/param-effects-*.tsv, and must be rejected by K-6 or IO-1 on the protected line
   or carry the reason why it is not. That is how nolapic (no local APIC: the IOMMU drivers give up) was found.

The regression tests fail on /srv/tgos-lab/snap/pre-r4c-lead-20261208 and pass now; the ones marked [control] guard honest lines.
"""
from __future__ import annotations

import shlex
import subprocess
import tempfile
from pathlib import Path

import pytest

from test_ima_seal import harness  # noqa: F401  (module fixture: SimTPM + Verifier)
from test_round4c import GENERAL, PROTECTED, assert_counted, assert_not_counted, counted
from tgos.policy import cmdline as kcmd
from tgos.policy.checks import FAIL

import test_cmdline_semantics as cs

FIX = Path(__file__).resolve().parent / "fixtures" / "kernel"


# === 1. a physical memory address from the command line =================================================================
@pytest.mark.parametrize("word", [
    # setup_early_printk() tests 'mmio32' at every byte of the value, not per comma element (NEW-1)
    "earlyprintk=xmmio32,0x10000000", "earlyprintk=.mmio32,0x10000000,nocfg,keep", "earlyprintk=keepmmio32,0x10000000",
    "earlyprintk=x=mmio320x10000000", "earlyprintk=keep:mmio320x10000000", "earlyprintk=mmio32,0x10000000,keep",
    # the registers behind BAR 0 of any PCI device, whatever its class
    "earlyprintk=pciserial,force,0:1f.3,115200", "earlyprintk=vga,pciserialforce,0:2.0"])
def test_earlyprintk_at_a_memory_address_counts(word):
    c, _ = assert_counted(PROTECTED + [word], word)
    assert "memory address" in c["K-6"].detail
    assert_counted(GENERAL + [word], word, "local")


@pytest.mark.parametrize("word", [
    "trace_instance=x@0x10000000:1M", "trace_instance=boot_map^traceoff@0x284500000:12M", "trace_instance=x@4096M:1M,sched:sched_switch"])
def test_trace_buffer_at_a_memory_address_counts(word):
    """enable_instances() maps the address writable, and trace_marker_raw writes root's bytes there; lockdown=integrity
    leaves tracefs open."""
    c, _ = assert_counted(PROTECTED + [word], word)
    assert "trace_marker_raw" in c["K-6"].detail
    assert_counted(GENERAL + [word], word, "local")


def test_trace_instance_hidden_behind_a_tab_counts():
    """A quoted value may hold a tab, and enable_instances() splits the collected values at tabs once more. On a general line a tab alone
    does not count, so only the rule itself can produce this finding."""
    assert any("trace_marker_raw" in f for f in counted([*GENERAL, '"trace_instance=a\tb@0x10000000:1M"']))


@pytest.mark.parametrize("word", ["video=efifb:base:0x10000000", "video=efifb:nowc,base:0x10000000,width:800", "video=efifb:macbook",
                                  "video=macbook", "video=efifb:nowc,mbp82", "video=imac11", "video=efifb:stride:16383,height:16384"])
def test_efifb_at_a_memory_address_counts(word):
    assert_counted(PROTECTED + [word], word)


@pytest.mark.parametrize("word", [
    "trace_instance=foo", "trace_instance=foo,sched:sched_switch", "trace_instance=boot_map@trace", "trace_instance=foo=boot_map",
    "video=efifb:off", "video=efifb:nobgrt", "video=efifb:nowc", "video=efifb:off,vesafb:off", "video=vesafb:off,efifb:off", "video=1920x1080",
    "video=1920x1080@60", "video=hyperv_fb:1920x1080", "video=HDMI-A-1:1920x1080@60", "video=DP-1:2560x1440@144e", "video=eDP-1:d",
    "earlyprintk=vga", "earlyprintk=vga,keep", "earlyprintk=serial,ttyS0,115200,keep", "earlyprintk=pciserial,0:3.0,115200", "earlyprintk=xdbc",
    "reserve_mem=12M:4096:trace"])
def test_words_without_a_memory_address_do_not_count(word):
    """[control] Honest display modes, ordinary early consoles, trace instances in memory the kernel reserved itself."""
    assert_not_counted(PROTECTED + [word], word)


# === 2. the parameter sweep ============================================================================================
# One sweep per kernel: 7.3.5 (0.1.7, E-058) and 7.3.6 (0.1.8). Before the 0.1.8 work only the first file was read here.
EFFECTS = sorted(FIX.glob("param-effects-*.tsv"))


def _effects(path: Path) -> list[list[str]]:
    return [ln.split("\t") for ln in path.read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]


def rejected(word: str) -> list[str]:
    """The gating checks that reject the word on the measured protected line, through the real evaluation (remote mode, with an
    attester that reports a perfect machine: only measured facts can reject anything here)."""
    _, c, v = cs.appraise(PROTECTED + [word], "remote")
    assert (v["state"] == "not_met") == bool(v["failing"]), v
    return v["failing"]


def _report():
    """The tool that makes the tables from a sweep (evidence/fixes/real-pc/kernel/report.py), loaded as a module."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("kernel_report", FIX.parents[2] / "evidence/fixes/real-pc/kernel/report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("states", [("Vulnerable", "Mitigation: IBPB before exit to userspace"), ("Mitigation: IBPB before exit to userspace", "Vulnerable")],
                         ids=["the first machine says Vulnerable", "the second machine says Vulnerable"])
def test_a_state_one_machine_calls_vulnerable_is_not_hidden_by_the_other_machine(states):
    """E-1179: the two machines of a sweep can run on different processors and then give one word two states. The table's maker
    kept only the second machine's state, so a word was 'accepted: ... still active (not 'Vulnerable')' in the table of 7.3.9-ogc1.1
    while the first machine said 'Vulnerable' (vmscape=force). A word without a reason of its own has to stop the run then."""
    report, word = _report(), "a_word_nobody_knows=1"
    sweep = lambda state: {"head": {"kernel": "0.0.0"}, "baseline": {"S": {"vuln_vmscape": "Not affected"}},  # noqa: E731
                           "rows": [{"word": word, "origin": "made up", "diff": {"state": {"vuln_vmscape": state}}}]}
    sweeps = {("000", "intel", "bios"): sweep(states[0]), ("000", "amd", "bios"): sweep(states[1])}
    assert report.classify(sweeps, "000", word)[0].startswith("FINDING")
    both_mitigated = {k: sweep("Mitigation: IBPB before exit to userspace") for k in sweeps}                # [control]
    assert report.classify(both_mitigated, "000", word)[0] == "accepted: " + report.MITIGATION_OK


def test_the_word_that_forces_a_flaw_the_cpu_does_not_have_has_its_own_reason():
    """vmscape=force: 'Not affected' without the word on both machines; with it the kernel looks for the flaw anyway, and a
    processor without IBPB is then called 'Vulnerable' to a flaw it does not have. The newest table says so and does not call it mitigated."""
    rows = {w: (effect, decision) for w, effect, decision in _effects(FIX / "param-effects-7.3.9-ogc2.1.fc45.x86_64.tsv")}
    effect, decision = rows["vmscape=force"]
    assert "Not affected -> Vulnerable" in effect and decision.startswith("accepted: tells the kernel to treat a CPU that does not have the VMSCAPE flaw")
    assert _report().MITIGATION_OK not in decision


@pytest.mark.parametrize("effects", EFFECTS, ids=lambda p: p.name)
def test_no_table_calls_a_word_mitigated_while_one_machine_says_vulnerable(effects):
    """The table of 7.3.9-ogc1.1 had such a line (vmscape=force) until E-1179."""
    wrong = [w for w, effect, decision in _effects(effects) if "still active (not 'Vulnerable')" in decision and "-> Vulnerable" in effect]
    assert wrong == []


@pytest.mark.parametrize("effects", EFFECTS, ids=lambda p: p.name)
def test_every_word_that_lost_a_protection_is_rejected_or_explained(effects):
    rows = _effects(effects)
    assert len(rows) > 40
    open_words = [(w, effect) for w, effect, decision in rows if decision == "rejected" and not rejected(w)]
    assert open_words == [], f"a word that loses a protection passes: {open_words}"
    for word, effect, decision in rows:
        assert decision == "rejected" or decision.startswith("accepted: "), (word, decision)
        if decision != "rejected":
            assert len(decision) > 40, (word, "an accepted loss needs its reason")


@pytest.mark.parametrize("word", ["nolapic", "nolapic=1", "disableapic", "disableapic=1"])
def test_nolapic_keeps_the_iommu_from_starting(word):
    """setup_nolapic() ignores its value. Without a local APIC there is no interrupt for the IOMMU's faults, and intel-iommu gives up:
    'DMAR: No free IRQ vectors', 'DMAR: Initialization failed' - 0 IOMMU groups although the line requests translation."""
    _, c, v = cs.appraise(PROTECTED + [word], "remote")
    assert c["IO-1"].status == FAIL and c["K-6"].status == FAIL and v["state"] == "not_met"
    assert "rpm-ostree kargs --delete=" + shlex.quote(word) in c["IO-1"].remediation, c["IO-1"].remediation
    assert kcmd.iommu_prevented(kcmd.parse("/vmlinuz " + word))


@pytest.mark.parametrize("word", ["nox2apic", "nolapic_timer", "noapictimer", "lapic", "apic=debug", "pci=nomsi", "acpi=noirq", "pci=noacpi",
                                  "possible_cpus=8", "nr_cpus=8"])
def test_words_that_kept_the_iommu_and_interrupt_remapping_do_not_count(word):
    """[control] Booted in the same sweep: DMA and interrupt remapping stay on with these."""
    assert_not_counted(PROTECTED + [word], word)


# === 3. the printed command survives a shell ===========================================================================
@pytest.mark.parametrize("word", ["memmap=64K$0x1000", "trace_instance=boot_map^traceoff@0x284500000:12M", "earlycon=uart,mmio32,0x1000;reboot",
                                  "mem=4G$(touch$IFS/tmp/x)", "init=/bin/sh"])
def test_the_remediation_command_can_be_pasted(word):
    """The shell must hand rpm-ostree exactly the measured word: no expansion, no second command."""
    _, c, _ = cs.appraise(PROTECTED + [word], "remote")
    assert run_in_bash(c["K-6"].remediation.split("boot entry: ", 1)[1].removesuffix(", then reboot.")) == [["rpm-ostree", "kargs", "--delete=" + word]]
    assert kcmd.kargs_delete_command("mitigations=off") == "sudo rpm-ostree kargs --delete=mitigations=off"


def run_in_bash(text: str) -> list[list[str]]:
    """What a real bash makes of a pasted text: the arguments of every 'sudo' call. Fails if anything else ran (the canary) or went wrong."""
    with tempfile.TemporaryDirectory() as d:
        script = 'sudo(){ printf "%s\\0" "$@"; printf "\\n\\0"; }; reboot(){ touch CANARY; }\n' + text + "\n"
        r = subprocess.run(["bash", "-c", script], cwd=d, capture_output=True, text=True, timeout=20)
        assert r.returncode == 0 and not r.stderr and not list(Path(d).iterdir()), (text, r.stderr, list(Path(d).iterdir()))
    return [call.split("\0")[:-1] for call in r.stdout.split("\n\0")[:-1]]


@pytest.mark.parametrize("word", ["initcall_blacklist=ima_init$(touch${IFS}CANARY)", "initcall_blacklist=ima_init`touch${IFS}CANARY`"])
def test_the_mb2_command_can_be_pasted(word):
    """MB-2 builds its own command (measured.boot_problem_remediation): no backticks around it either, because people paste what they see."""
    _, c, _ = cs.appraise(PROTECTED + [word], "remote")
    text = c["MB-2"].remediation
    assert "`" not in text.replace(word, ""), text
    cmd = text[text.index("sudo rpm-ostree"):text.index(" (spelled as")]
    assert ["rpm-ostree", "kargs", "--delete=" + word] in run_in_bash(cmd), text


@pytest.mark.parametrize("word", ["init=a: b", "init=\u00c3\u00a9"])
def test_no_command_for_a_word_that_cannot_be_shown_exactly(word):
    """A word that holds ': ', or bytes that are no ASCII: the general text instead of a command that names another word."""
    _, c, _ = cs.appraise(GENERAL + [word], "remote")
    assert c["K-6"].status == FAIL and "--delete=<parameter>" in c["K-6"].remediation, c["K-6"].remediation
