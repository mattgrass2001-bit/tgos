"""Audit 2026-12-15, CMD-1 and CMD-2: K-6 reads the measured line also the way user space reads /proc/cmdline.

K-6 used to read the measured command line only as the kernel splits it (lib/cmdline.c next_arg(): only '"' quotes, no escape,
a bare '--' ends the kernel's parameters). Several words it counts on every line (D-009) are applied by programs that read
/proc/cmdline themselves, with other rules and to its end:

  CMD-1  systemd (extract_first_word() with EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE) takes ' as a quote too. GRUB
         escapes a ' or " in a 'linux' argument with a backslash, so the arguments  p='"'  systemd.debug_shell=1  '"'  are
         measured as  p=\\'\\"\\' systemd.debug_shell=1 \\'\\"\\'  : one parameter p for the kernel, a separate debug-shell word
         for systemd. K-6 passed and the verdict was met.
  CMD-2  kmod (kmod_config_parse_kcmdline()) applies 'module.param=value' options from the whole line, with no '--' stop.
         vfio.enable_unsafe_noiommu_mode=1 after '--' passed K-6 and gave met.

The attacks are replayed on the genuine Fedora 45 GRUB boot with test_cmdline_semantics.appraise() (GRUB's measurements redone,
the real interpret -> evaluate -> verdict). The readers' rules are ports from memory of their sources (systemd 262, dracut 111,
kmod 34): THEORETICAL, see evidence/audit-2026-12-15/fixes/cmdline.md. The tests of the ports (systemd_split, kmod_kcmdline,
dracut_getarg_split, shell_split) name functions the old code does not have, so there they fail with AttributeError.
"""
from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from tgos.eventlog import tcg
from tgos.policy import cmdline as kcmd
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, WARN
from test_cmdline_semantics import PROTECTED, STOCK_ARGV, appraise, grub_cmdline, without

REPO = Path(__file__).resolve().parents[1]
UNMARKED = STOCK_ARGV + without("tgos.mode")         # TGOS's protected parameters without the marker: an ordinary line


def k6(argv: list[str]) -> kcmd.K6Findings:
    """K-6 on the line GRUB measures for these 'linux' arguments."""
    return kcmd.k6_findings(kcmd.parse(grub_cmdline(argv)))


def assert_fails(argv: list[str], mode: str, reader: str = ""):
    """K-6 fails and so does the verdict; with `reader`, a counted finding names that reader, and the kernel's reading alone (the
    line without its /proc/cmdline text, so without the user-space readers) counts nothing."""
    mb, c, v = appraise(argv, mode)
    assert c["K-6"].status == FAIL, (c["K-6"].status, c["K-6"].detail[:400])
    assert v["state"] == "not_met" and "K-6" in v["failing"], v
    if reader:
        assert any(reader in f for f in c["K-6"].evidence["counted"]), c["K-6"].evidence["counted"]
        assert kcmd.k6_findings(dataclasses.replace(mb.kernel_cmdline, proc=b"")).gating == []
    return mb, c


def assert_met(argv: list[str], mode: str = "remote", status: str = PASS):
    _, c, v = appraise(argv, mode)
    assert c["K-6"].status == status and v["state"] == "met", (c["K-6"].status, c["K-6"].detail[:400], v["failing"])
    return c


# --- CMD-1: words systemd and dracut read where the kernel reads none ---------------------------------------------------------

DEBUG_WORDS = ["systemd.debug_shell=1", "systemd.debug_shell", "rd.systemd.debug_shell=1", "systemd.break=pre-switch-root"]


@pytest.mark.parametrize("word", DEBUG_WORDS)
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_cmd1_debug_word_between_single_quotes_fails_k6(word, mode):
    # Written plainly the word fails K-6 (D-009: counted on every line) ...
    _, c_plain, v_plain = appraise(UNMARKED + [word], mode)
    assert c_plain["K-6"].status == FAIL and v_plain["state"] == "not_met"
    # ... and between quote arguments GRUB measures it inside one kernel parameter 'p' ...
    argv = UNMARKED + ["p='\"'", word, "'\"'"]
    mb, c = assert_fails(argv, mode, reader="systemd's reading")
    assert grub_cmdline(["p='\"'", word, "'\"'"]) in mb.kernel_cmdline.raw
    assert all(k != kcmd._normalise_key(word.split("=")[0]) for k, _ in mb.kernel_cmdline.params)
    # ... which systemd reads as three words, the middle one applied: K-6 counts it.
    assert any(f.startswith(word + " (") for f in c["K-6"].evidence["counted"]), c["K-6"].evidence["counted"]


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_cmd1_init_that_systemctl_switch_root_reads_fails_k6(mode):
    """systemctl switch-root (initrd-switch-root.service) takes init= from /proc/cmdline with systemd's rules when it is given no
    init itself: hidden from the kernel by quotes, or after '--', it still chooses the real root's PID 1."""
    assert_fails(UNMARKED + ["p='\"'", "init=/bin/sh", "'\"'"], mode, reader="systemd's reading")
    assert_fails(UNMARKED + ["--", "init=/bin/sh"], mode)


def test_cmd1_older_systemd_reads_a_backslash_as_an_escape():
    """systemd versions differ: one that unescapes backslashes reads GRUB's  x=\\" w y=\\"  as x=", w, y=" - the kernel and the
    systemd 262 reading keep w inside one double-quoted parameter. A word either version sees counts."""
    line = grub_cmdline(["x=\"", "systemd.debug_shell=1", "y=\""])
    assert kcmd.systemd_split(line, retain_escape=False) == ['x="', "systemd.debug_shell=1", 'y="']
    assert "systemd.debug_shell=1" not in kcmd.systemd_split(line)
    found = k6(UNMARKED + ["x=\"", "systemd.debug_shell=1", "y=\""]).gating
    assert any(f.startswith("systemd.debug_shell=1 (") for f in found), found


@pytest.mark.parametrize("word", ["rd.break", "rd.shell=1", "rd.systemd.break=pre-mount", "init=/bin/sh"])
def test_cmd1_word_inside_one_spaced_argument_that_a_shell_splits_off(word):
    """GRUB wraps an argument that contains a space in double quotes: one parameter for the kernel, for systemd and for
    dracut-getarg. Read with the shell's word splitting (dracut's older getarg, scripts that split $CMDLINE), the word stands
    alone. Counted (fail closed)."""
    argv = UNMARKED + [f"p=a {word} b"]
    mb, c, v = appraise(argv)
    assert c["K-6"].status == FAIL and v["state"] == "not_met", c["K-6"].detail[:400]
    assert any("a shell's word splitting" in f for f in c["K-6"].evidence["counted"]), c["K-6"].evidence["counted"]


@pytest.mark.parametrize("tail", [["--", "--", "rd.break"], ["--", "--", "systemd.debug_shell=1"], ["--", "x", "--", "rd.shell"]])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_cmd1_words_after_a_second_dashes_fail_k6(tail, mode):
    """K-6 judged the words after '--' as the kernel hands them to init: up to a second '--'. systemd and dracut read on."""
    assert_fails(UNMARKED + tail, mode)


@pytest.mark.parametrize("argv", [
    ["p=\"systemd.debug_shell=1\""],                       # inside another parameter's value for every reader
    ["systemd.setenv=X=systemd.debug_shell=1"],            # a value, not a word
    ["p='systemd.debug_shell=1 x'"],                       # GRUB double-quotes it: one word for all but the shell, whose
                                                           # words start or end with a quote
    ["--", "systemd.debug_shell=0"],                        # off, wherever it stands
    ["--", "rd.shell=0"],
])
def test_cmd1_control_words_no_reader_applies_stay_uncounted(argv):
    assert_met(UNMARKED + argv)


# --- CMD-2: module options that modprobe applies from the whole line ---------------------------------------------------------

MODULE_WORDS = ["vfio.enable_unsafe_noiommu_mode=1", "vfio_pci.disable_denylist=1", "kvm.nx_huge_pages=off",
                "kvm_intel.vmentry_l1d_flush=never"]


@pytest.mark.parametrize("word", MODULE_WORDS)
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_cmd2_module_option_after_dashes_fails_k6(word, mode):
    _, c_plain, v_plain = appraise(UNMARKED + [word], mode)
    assert c_plain["K-6"].status == FAIL and v_plain["state"] == "not_met"
    mb, c = assert_fails(UNMARKED + ["--", word], mode, reader="modprobe's reading")
    assert mb.kernel_cmdline.dashes and word in mb.kernel_cmdline.init_args


@pytest.mark.parametrize("word", ["kgdboc.kgdboc=ttyS0", "virtio_mmio.device=4K@0xfeb00000:5",
                                  "vfio-pci.disable-denylist=1", "\"vfio.enable_unsafe_noiommu_mode=1 x\""])
def test_cmd2_other_module_options_after_dashes_fail_k6(word):
    """Every counted module parameter, in the spellings kmod accepts ('-' for '_', a leading quote it puts back)."""
    assert k6(UNMARKED + ["--"]).gating == []
    found = kcmd.k6_findings(kcmd.parse(grub_cmdline(UNMARKED) + " -- " + word)).gating
    assert any("modprobe's reading" in f for f in found), found


@pytest.mark.parametrize("word", ["char-major-10-196.enable_unsafe_noiommu_mode=1",          # vfio, on opening /dev/vfio/vfio
                                  "cpu:type:x86,ven0000fam0006mod009A:feature:,0000.vmentry_l1d_flush=never",  # udev, by modalias
                                  "char-major-10-232.nx_huge_pages=off"])                      # kvm, on opening /dev/kvm
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_cmd2_module_option_given_for_an_alias_fails_k6(word, mode):
    """Found while fixing CMD-2. kmod_module_get_options() gives a module the options of its name AND of the alias modprobe was
    asked for (udev loads by modalias, the kernel asks for char-major-*). The kernel reads such a word as an unknown module's
    parameter and ignores it. Counted by the parameter's name, whatever the module part."""
    assert_fails(UNMARKED + [word], mode, reader="alias")


@pytest.mark.parametrize("tail, status", [
    (["--", "vfio.enable_unsafe_noiommu_mode=0"], PASS),
    (["--", "kvm.nx_huge_pages=force"], PASS),
    (["--", "kvm_intel.vmentry_l1d_flush=cond"], PASS),
    (["--", "vfio_pci.ids=10de:1b80"], WARN),           # advisory wherever it stands (IO-1 judges the IOMMU)
    (["pci-stub.ids=10de:1b80"], PASS),                 # another module's 'ids': not vfio_pci's advisory entry
    (["--", "snd_hda_intel.power_save=0"], PASS),
])
def test_cmd2_control_harmless_module_options_stay_uncounted(tail, status):
    assert_met(UNMARKED + tail, status=status)


def test_cmd2_every_counted_module_parameter_is_judged_in_kmods_reading():
    """Keeps the table of module parameters in step with K-6's word tables: every 'module.param' key that K-6 counts is either a
    parameter of a module that modprobe may load or named here as the kernel's own."""
    kernel_own = ("proc_mem.force_override",)                     # an early_param of the kernel, no module's
    dotted = [k for k in {**kcmd.DANGEROUS, **kcmd._OTHER_OFF} if "." in k and not k.startswith(("rd.", "systemd."))]
    assert sorted(k for k in dotted if k not in kernel_own) == sorted(kcmd._MODULE_OPTIONS)


# --- the readers' ports ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("line, words", [
    ("a b\tc\nd\re", ["a", "b", "c", "d", "e"]),
    ("a\vb \fc", ["a\vb", "\fc"]),                            # only space, tab, newline and return separate
    ("  a   b  ", ["a", "b"]),
    ("p='x y' q=\"a b\"", ["p=x y", "q=a b"]),               # both quotes, anywhere in a word
    ("p='\"' \"it's\"", ["p=\"", "it's"]),                    # the other quote character is literal inside
    ("a''b '' \"\"", ["ab", "", ""]),                         # empty quotes: an empty word is kept
    ("a 'b c", ["a", "b c"]),                                 # unbalanced: ends at the end (EXTRACT_RELAX)
    ("a\\ b", ["a\\", "b"]),                                  # a backslash is an ordinary character (RETAIN_ESCAPE)
    ("p=\\'\\\"\\' w \\'\\\"\\'", ["p=\\\\\"\\", "w", "\\\\\"\\"]),
])
def test_systemd_split_port(line, words):
    assert kcmd.systemd_split(line) == words


@pytest.mark.parametrize("line, words", [
    ("a\\ b c", ["a b", "c"]),                                # an escaped separator joins
    ("'a\\'b' c", ["a'b", "c"]),                              # an escaped quote inside quotes stays
    ("a\\", ["a"]),                                           # a trailing backslash is dropped (EXTRACT_RELAX)
    ("p=\\'\\\"\\' w \\'\\\"\\'", ["p='\"'", "w", "'\"'"]),
])
def test_systemd_split_port_without_retain_escape(line, words):
    assert kcmd.systemd_split(line, retain_escape=False) == words


@pytest.mark.parametrize("argv", [["a", "p='\"'", "w", "'\"'"], ["x=\\y", "'", "\""], ["it's", "q=\"1\""]])
def test_older_systemd_reads_grubs_escaped_arguments_back(argv):
    """GRUB escapes \\ ' and "; a systemd that unescapes recovers the 'linux' arguments (that contain no space)."""
    assert kcmd.systemd_split(grub_cmdline(argv), retain_escape=False) == argv


@pytest.mark.parametrize("line, options", [
    ("a.b=c d.e f g=h i.j.k=l", [("a", "b=c"), ("d", "e")]),             # a bare flag counts; '=' before '.' or two '.': no
    ("\"m.n=o p\" q.r=\"s t\"", [("m", "n=\"o p\""), ("q", "r=\"s t\"")]),  # a leading quote is put back before the value
    ("x\"a.b=c\" y.z=1", [("y", "z=1")]),                                  # a quote inside the name: ignored
    ("\"a b.c=1\" d.e=2", [("d", "e=2")]),                                 # a quoted space outside the value: ignored
    ("a.b=1\tc.d=2", [("a", "b=1\tc.d=2")]),                               # only ' ' separates (and the line's end)
    ("a.b=1\nc.d=2", [("a", "b=1"), ("c", "d=2")]),
    ("-- u.v=w -- x.y", [("u", "v=w"), ("x", "y")]),                       # no '--' stop
    ("a-b.c-d=1", [("a_b", "c-d=1")]),                                      # underscores() in the module name
    ("a[x-y].b=1 a].b=1 a[.b=1", [("a[x-y]", "b=1")]),                     # ... except inside [...]; a stray ] or [: ignored
    ("modprobe.blacklist=a,b x.y=\"1", []),                                 # a blacklist is no option; an unclosed quote
])
def test_kmod_kcmdline_port(line, options):
    assert kcmd.kmod_kcmdline(line) == options


def test_kmod_options_are_read_by_the_kernels_module_parameter_parser():
    cmd = kcmd.parse("BOOT_IMAGE=/vmlinuz root=x -- vfio.enable_unsafe_noiommu_mode=\"1\" kvm.a=1\tnx_huge_pages=off")
    assert ("vfio.enable_unsafe_noiommu_mode", "1", "vfio.enable_unsafe_noiommu_mode=1") in cmd.kmod_tokens
    assert ("kvm.nx_huge_pages", "off", "kvm.nx_huge_pages=off") in cmd.kmod_tokens      # the loader splits at a tab


@pytest.mark.parametrize("line, args", [
    ("a -- b \"c d\" e=\"1 2\"", [("a", None), ("--", None), ("b", None), ("c d", None), ("e", "1 2")]),
    ("a\xa0b c", [("a\xa0b", None), ("c", None)]),          # C isspace(): no 0xA0, unlike the kernel
])
def test_dracut_getarg_split_port(line, args):
    assert kcmd.dracut_getarg_split(line) == args


def test_shell_split_port():
    assert kcmd.shell_split(" \"p=a rd.break b\"\t'x'\ny\vz ") == ["\"p=a", "rd.break", "b\"", "'x'", "y\vz"]


@pytest.mark.parametrize("raw, proc", [("root=x ro", b"BOOT_IMAGE=root=x ro"), ("BOOT_IMAGE=/k root=x", b"BOOT_IMAGE=/k root=x"),
                                       (b"(hd0,gpt2)/k a\x00", b"BOOT_IMAGE=(hd0,gpt2)/k a")])
def test_proc_cmdline_is_what_the_kernel_shows(raw, proc):
    assert kcmd.parse(raw).proc == proc
    assert kcmd.parse("root=x", strip_image=False).proc == b"root=x"


# --- honest lines: every reader reads the same words ------------------------------------------------------------------------

def _recorded_lines() -> list[bytes]:
    out = []
    for log in sorted((REPO / "tests" / "vectors").glob("*/eventlog.bin")):
        mb = measured.interpret(tcg.parse(log.read_bytes()))
        if mb.kernel_cmdline is not None:
            out.append(mb.kernel_cmdline.data)
    out.append(grub_cmdline(STOCK_ARGV + PROTECTED).encode())
    out.append(grub_cmdline(UNMARKED).encode())
    return out


@pytest.mark.parametrize("line", _recorded_lines(), ids=lambda b: str(len(b)))
def test_control_honest_lines_read_the_same_with_and_without_the_user_space_readers(line):
    cmd = kcmd.parse(line)
    assert cmd.proc
    assert kcmd.k6_findings(cmd) == kcmd.k6_findings(dataclasses.replace(cmd, proc=b""))
    kernel = {(k, v) for k, v in cmd.params} | {("BOOT_IMAGE", cmd.image)}
    assert {(k, v) for k, v, _, _ in cmd.userspace_tokens} == kernel
