"""Independent review of the CMD-1/CMD-2 fix (commit af00eb9, src/tgos/policy/cmdline.py).

Run from the review tree:  cd <repository root> && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/review/cmdline/

The readers' rules here come from their sources, fetched on 2026-12-15 into evidence/audit-2026-12-15/review/cmdline/src-dl/ (not from memory):
  kmod v34      libkmod/libkmod-config.c kmod_config_parse_kcmdline(): case ' ', '\\n', '\\t', '\\v', '\\f', '\\r' all end a word
                (the same since v30); transcribed in ref_ports.kmod34().
  dracut-ng 111 src/util/util.c (dracut-getarg): next_arg() with kernel_isspace(), the KERNEL's ctype table, 0xA0 included
                (the same in dracut 055 and 059); getcmdline() in modules.d/80base/dracut-lib.sh.
  systemd v262  src/basic/extract-word.c, src/basic/proc-cmdline.c (EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE,
                WHITESPACE " \\t\\n\\r"); /proc/cmdline is read with its trailing newline (read_full_file()).

RC-1 and RC-2 tests assert what K-6 SHOULD do: they FAIL on the fix as committed (each failure is a false 'met' or a port that
disagrees with the reader's source). The RC-3 tests pass on the fix; they show what tests/test_audit_cmdline.py does not pin
(planted faults M6, M7, M8 and M16 in mutants.py survive it).
"""
from __future__ import annotations

import pytest

from ref_ports import dracut111_words, kmod34, systemd262
from test_cmdline_semantics import STOCK_ARGV, appraise, grub_cmdline, without
from tgos.policy import cmdline as kcmd
from tgos.policy.checks import FAIL

UNMARKED = STOCK_ARGV + without("tgos.mode")
NBSP = "\xc2\xa0"          # U+00A0 as UTF-8 (one character per byte: appraise() writes the line as latin-1)


def k6(line: str) -> kcmd.K6Findings:
    return kcmd.k6_findings(kcmd.parse(line))


# --- RC-1 (critical): kmod 34 ends an option at \t \v \f \r too; the port only at ' ' and '\n' ---------------------------------

@pytest.mark.parametrize("line", ["a=b\tc.d=1", "a.b.c\vc.d=1", "a\"b\"\fc.d=1", "a.b=1\rc.d=1"])
def test_rc1_kmod_port_matches_kmod34_separators(line):
    """kmod 34 reads 'c.d=1' as an option of module c after each of these separators; the port reads the whole run as one
    word, which its '=' before the '.', its second '.' or its quote makes it ignore."""
    assert ("c", "d=1") in kmod34(line.encode("latin-1"))
    assert kcmd.kmod_kcmdline(line) == kmod34(line.encode("latin-1"))


@pytest.mark.parametrize("sep", ["\t", "\v", "\f", "\r"])
@pytest.mark.parametrize("word", ["vfio.enable_unsafe_noiommu_mode=1", "vfio_pci.disable_denylist=1", "kvm.nx_huge_pages=off",
                                  "kvm_intel.vmentry_l1d_flush=never"])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_rc1_module_option_after_dashes_behind_a_tab_is_counted(word, sep, mode):
    """GRUB keeps a tab (or \\v \\f \\r) inside one 'linux' argument unquoted (only a space makes it quote). kmod 34 then reads
    the option; K-6 passed and the verdict was met."""
    _, c, v = appraise(UNMARKED + ["--", "x=1" + sep + word], mode)
    assert c["K-6"].status == FAIL and v["state"] == "not_met", (c["K-6"].status, v)


@pytest.mark.parametrize("word", ["char-major-10-232.nx_huge_pages=off", "char-major-10-196.disable_denylist=1"])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_rc1_alias_option_behind_a_tab_before_dashes_is_counted(word, mode):
    """No '--' needed: the kernel reads the alias word as an unknown module's parameter, kmod 34 gives it to kvm/vfio_pci."""
    _, c, v = appraise(UNMARKED + ["x=1\t" + word], mode)
    assert c["K-6"].status == FAIL and v["state"] == "not_met", (c["K-6"].status, v)


@pytest.mark.parametrize("word", ["virtio_mmio.device=4K@0xfeb00000:5", "kgdboc.kgdboc=ttyS0"])
def test_rc1_other_module_options_behind_a_tab_are_counted(word):
    assert k6(grub_cmdline(UNMARKED + ["--", word])).gating                       # control: counted when plain
    assert k6(grub_cmdline(UNMARKED + ["--", "x=1\t" + word])).gating


# --- RC-2 (critical): dracut-getarg splits at 0xA0 (the kernel's isspace); the port uses the C library's ------------------------

def test_rc2_dracut_port_matches_dracut_getarg_isspace():
    line = "a\xa0b c"
    assert dracut111_words(line.encode("latin-1"))[-3:] == [("a", None), ("b", None), ("c", None)]
    assert [w for w in kcmd.dracut_getarg_split(line)] == [("a", None), ("b", None), ("c", None)]


@pytest.mark.parametrize("word", ["rd.break", "rd.shell", "rd.break=pre-pivot"])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_rc2_dracut_word_after_second_dashes_behind_nbsp_is_counted(word, mode):
    """After a second '--' only the user-space readings see words. dracut-getarg splits 'x<NBSP>rd.break' (kernel_isspace);
    systemd, the shell and the port's dracut reading do not. K-6 passed and the verdict was met."""
    _, c, v = appraise(UNMARKED + ["--", "--", "x" + NBSP + word], mode)
    assert c["K-6"].status == FAIL and v["state"] == "not_met", (c["K-6"].status, v)


# --- RC-4 (low): systemd reads /proc/cmdline WITH its trailing newline -------------------------------------------------------

def test_rc4_systemd_port_reads_the_trailing_newline_of_proc_cmdline():
    """An unclosed quote takes the newline into the last word (EXTRACT_RELAX): systemd.debug_shell=0<NL> is no boolean, so
    systemd-debug-generator turns the shell ON (r < 0 -> arg_debug_shell = true, tty '0\\n'); the port reads '0' (off). Not
    reachable through GRUB as far as found (every quote GRUB emits brings a backslash into the same systemd word)."""
    proc = 'BOOT_IMAGE=/k a "systemd.debug_shell=0'
    assert systemd262(proc)[-1] == "systemd.debug_shell=0\n"
    cmd = kcmd.parse(proc, strip_image=False)
    assert ("systemd.debug_shell", "0\n") in {(k, v) for k, v, _, _ in cmd.userspace_tokens}


# --- RC-3 (medium): what tests/test_audit_cmdline.py does not pin (these PASS on the fix; mutants M6/M7/M8/M16 survive it) -----

@pytest.mark.parametrize("word", ["systemd.debug-shell=1", "rd.systemd.debug-shell"])
def test_rc3_dash_spelling_of_a_hidden_systemd_word_is_counted(word):
    """proc_cmdline_key_streq() takes '-' for '_' (systemd v262 debug-generator.c). Survives M6 (names not normalised)."""
    found = k6(grub_cmdline(UNMARKED + ["p='\"'", word, "'\"'"])).gating
    assert any(f.startswith(word + " (in systemd") for f in found), found


def test_rc3_module_option_after_dashes_counts_although_the_kernel_saw_the_same_name_with_a_safe_value():
    """'own' must compare the value too. Survives M16."""
    found = k6(grub_cmdline(UNMARKED + ["vfio.enable_unsafe_noiommu_mode=0", "--", "vfio.enable_unsafe_noiommu_mode=1"])).gating
    assert any("modprobe's reading" in f for f in found), found


@pytest.mark.parametrize("word", ["char-major-4-64.kgdboc=ttyS0", "serial8250.kgdbwait"])
def test_rc3_kgdb_option_for_another_module_name_is_counted(word):
    """The kgdb alias branch of module_option_findings(). Survives M7."""
    found = k6(grub_cmdline(UNMARKED + [word])).gating
    assert any("kgdb module" in f for f in found), found


def test_rc3_virtio_mmio_device_for_another_module_name_is_counted():
    """The virtio_mmio alias branch. Survives M8."""
    found = k6(grub_cmdline(UNMARKED + ["platform-virtio-mmio.device=4K@0xfeb00000:5"])).gating
    assert any("virtio_mmio" in f and "alias" in f for f in found), found
