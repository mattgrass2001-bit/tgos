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

The second round (tests test_rc*, test_debug_unit_*) comes from the independent review of that fix
(evidence/audit-2026-12-15/review/cmdline/), which read the readers' sources: kmod 34 ends an option at every C space character
(RC-1), dracut-getarg splits with the kernel's isspace(), 0xA0 included (RC-2), systemd reads /proc/cmdline with its trailing
newline (RC-4), and systemd.wants=debug-shell.service starts the same root shell as systemd.debug_shell (found before the fix).
The RC-3 tests pass on the first fix: they pin branches whose planted faults the first tests did not catch.
"""
from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from tgos.eventlog import tcg
from tgos.policy import cmdline as kcmd
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, WARN
from test_cmdline_semantics import PROTECTED, STOCK_ARGV, appraise, clean, grub_cmdline, without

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


def assert_uncounted(argv: list[str], mode: str = "remote", status: str = PASS):
    _, c, v = appraise(argv, mode)
    assert c["K-6"].status == status and clean(argv, v), (c["K-6"].status, c["K-6"].detail[:400], v["failing"])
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
    assert_uncounted(UNMARKED + argv)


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
    assert_uncounted(UNMARKED + tail, status=status)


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
    ("a.b=1\xa0c.d=2", [("a", "b=1\xa0c.d=2")]),                           # 0xA0 does not separate (kmod 34: only the
    ("a.b=1\nc.d=2", [("a", "b=1"), ("c", "d=2")]),                        # C space characters; review RC-1)
    ("-- u.v=w -- x.y", [("u", "v=w"), ("x", "y")]),                       # no '--' stop
    ("a-b.c-d=1", [("a_b", "c-d=1")]),                                      # underscores() in the module name
    ("a[x-y].b=1 a].b=1 a[.b=1", [("a[x-y]", "b=1")]),                     # ... except inside [...]; a stray ] or [: ignored
    ("modprobe.blacklist=a,b x.y=\"1", []),                                 # a blacklist is no option; an unclosed quote
])
def test_kmod_kcmdline_port(line, options):
    assert kcmd.kmod_kcmdline(line) == options


def test_kmod_options_are_read_by_the_kernels_module_parameter_parser():
    cmd = kcmd.parse(b"BOOT_IMAGE=/vmlinuz root=x -- vfio.enable_unsafe_noiommu_mode=\"1\" kvm.a=1\xa0nx_huge_pages=off")
    assert ("vfio.enable_unsafe_noiommu_mode", "1", "vfio.enable_unsafe_noiommu_mode=1") in cmd.kmod_tokens
    assert kcmd.kmod_kcmdline(cmd.proc.decode("latin-1"))[-1] == ("kvm", "a=1\xa0nx_huge_pages=off")   # one option for kmod,
    assert ("kvm.nx_huge_pages", "off", "kvm.nx_huge_pages=off") in cmd.kmod_tokens      # but the loader splits at 0xA0


@pytest.mark.parametrize("line, args", [
    ("a -- b \"c d\" e=\"1 2\"", [("a", None), ("--", None), ("b", None), ("c d", None), ("e", "1 2")]),
    ("a\xa0b c", [("a", None), ("b", None), ("c", None)]),  # kernel_isspace(): 0xA0 separates, as in the kernel (RC-2)
    (" \t\v\fa\rb\n", [("a", None), ("b", None)]),
    ("a \"b\t\n\t c", [("a", None), ("b c ", None)]),              # getcmdline(): lines stripped, joined, a space at the end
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


# --- Independent review, second round (evidence/audit-2026-12-15/review/cmdline/) ------------------------------------------
# The expected readings below are those of the readers' sources (kmod 34 libkmod/libkmod-config.c, dracut-ng 111 src/util/util.c,
# systemd 262 src/basic/extract-word.c, src/basic/proc-cmdline.c, src/debug-generator/debug-generator.c), read on 2026-12-15.

NBSP = "\xc2\xa0"          # U+00A0 as UTF-8, one character per byte (appraise() measures the line as latin-1)


@pytest.mark.parametrize("line, options", [
    ("a=b\tc.d=1", [("c", "d=1")]),                       # each of \t \v \f \r ends a word in kmod 34 (the same since v30)
    ("a.b.c\vc.d=1", [("c", "d=1")]),
    ("a\"b\"\fc.d=1", [("c", "d=1")]),
    ("a.b=1\rc.d=1", [("a", "b=1"), ("c", "d=1")]),
    ("a.b=\"1\t2\" c.d=1", [("a", "b=\"1\t2\""), ("c", "d=1")]),   # ... except inside a quoted value
])
def test_rc1_kmod_port_ends_an_option_at_every_c_space(line, options):
    assert kcmd.kmod_kcmdline(line) == options


@pytest.mark.parametrize("sep", ["\t", "\v", "\f", "\r"])
@pytest.mark.parametrize("word", MODULE_WORDS)
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_rc1_module_option_after_dashes_behind_a_c_space_fails_k6(word, sep, mode):
    """GRUB keeps a tab (or \\v \\f \\r) inside one 'linux' argument and does not quote it (only a space makes it quote). kmod 34
    ends the option there and reads the next one. K-6 passed and the verdict was met."""
    assert_fails(UNMARKED + ["--", "x=1" + sep + word], mode, reader="modprobe's reading")


@pytest.mark.parametrize("word", ["char-major-10-232.nx_huge_pages=off", "char-major-10-196.disable_denylist=1"])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_rc1_alias_option_behind_a_tab_before_dashes_fails_k6(word, mode):
    """No '--' needed: the kernel reads the alias word as an unknown module's parameter, and kmod 34 gives it to kvm or vfio_pci."""
    assert_fails(UNMARKED + ["x=1\t" + word], mode, reader="alias")


@pytest.mark.parametrize("word", ["virtio_mmio.device=4K@0xfeb00000:5", "kgdboc.kgdboc=ttyS0"])
def test_rc1_other_module_options_behind_a_tab_fail_k6(word):
    assert k6(UNMARKED + ["--", word]).gating                                  # control: counted when written plainly
    assert any("modprobe's reading" in f for f in k6(UNMARKED + ["--", "x=1\t" + word]).gating)


@pytest.mark.parametrize("word", ["rd.break", "rd.shell", "rd.break=pre-pivot"])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_rc2_dracut_word_after_a_second_dashes_behind_nbsp_fails_k6(word, mode):
    """After a second '--' only the user-space readings see words. dracut-getarg splits 'x<NBSP>rd.break' (kernel_isspace() in
    src/util/util.c, 0xA0 included); systemd and a shell do not. K-6 passed and the verdict was met."""
    assert_fails(UNMARKED + ["--", "--", "x" + NBSP + word], mode, reader="dracut-getarg's reading")


def test_rc4_systemd_reads_proc_cmdline_with_its_trailing_newline():
    """read_full_file() keeps /proc/cmdline's newline, so an unclosed quote takes it into the last word (EXTRACT_RELAX):
    systemd.debug_shell=0<NL> is no boolean, and systemd-debug-generator then turns the shell on (r < 0: arg_debug_shell = true).
    Not shown to be reachable through GRUB (every quote GRUB writes brings a backslash into the same systemd word)."""
    cmd = kcmd.parse('BOOT_IMAGE=/k a "systemd.debug_shell=0', strip_image=False)
    assert ("systemd.debug_shell", "0\n") in {(k, v) for k, v, _, _ in cmd.userspace_tokens}
    assert any(f.startswith("systemd.debug_shell=0\n (in systemd's reading") for f in kcmd.k6_findings(cmd).gating)


def test_rc4_dracut_reads_proc_cmdline_as_getcmdline_joins_it():
    """The same detail for dracut: getcmdline() puts a space after the last line of /proc/cmdline, so an unclosed quote at the end
    takes it into the value. rd.shell="0 is rd.shell=0 for the kernel (off), but '0 ' for dracut, which getargbool() takes as
    true. Not reachable through GRUB as far as found (GRUB escapes every quote of an argument, and its own quotes are balanced)."""
    cmd = kcmd.parse('BOOT_IMAGE=/k a rd.shell="0', strip_image=False)
    assert ("rd.shell", "0") in cmd.params and kcmd.k6_findings(dataclasses.replace(cmd, proc=b"")).gating == []
    assert any(f.startswith("rd.shell=0  (in dracut-getarg's reading") for f in kcmd.k6_findings(cmd).gating)


@pytest.mark.parametrize("word", ["systemd.debug-shell=1", "rd.systemd.debug-shell"])
def test_rc3_dash_spelling_of_a_hidden_systemd_word_is_counted(word):
    """proc_cmdline_key_streq() takes '-' for '_' (systemd 262 debug-generator.c). Catches planted fault M6 (names not normalized)."""
    found = k6(UNMARKED + ["p='\"'", word, "'\"'"]).gating
    assert any(f.startswith(word + " (in systemd") for f in found), found


def test_rc3_module_option_after_dashes_counts_although_the_kernel_saw_the_same_name_with_a_safe_value():
    """module_option_findings() skips only what the kernel judged with the same VALUE. Catches M16."""
    found = k6(UNMARKED + ["vfio.enable_unsafe_noiommu_mode=0", "--", "vfio.enable_unsafe_noiommu_mode=1"]).gating
    assert any("modprobe's reading" in f for f in found), found


@pytest.mark.parametrize("word", ["char-major-4-64.kgdboc=ttyS0", "serial8250.kgdbwait"])
def test_rc3_kgdb_option_for_another_module_name_is_counted(word):
    """The kgdb alias branch of module_option_findings(). Catches M7."""
    found = k6(UNMARKED + [word]).gating
    assert any("kgdb module" in f for f in found), found


def test_rc3_virtio_mmio_device_for_another_module_name_is_counted():
    """The virtio_mmio alias branch. Catches M8."""
    found = k6(UNMARKED + ["platform-virtio-mmio.device=4K@0xfeb00000:5"]).gating
    assert any("virtio_mmio" in f and "alias" in f for f in found), found


@pytest.mark.parametrize("word", DEBUG_WORDS + ["rd.break", "rd.shell", "init=/bin/sh", "systemd.wants=debug-shell.service"])
def test_rc3_a_word_the_kernel_counted_is_not_counted_again_in_a_user_space_reading(word):
    """A plain line keeps exactly the findings of the kernel's reading: userspace_findings() skips what the kernel judged.
    Catches the reviewer's planted fault M5 (the skip removed: every such word reported twice)."""
    cmd = kcmd.parse(grub_cmdline(UNMARKED + [word]))
    assert kcmd.k6_findings(cmd) == kcmd.k6_findings(dataclasses.replace(cmd, proc=b""))


def test_rc3_protected_line_names_a_unit_word_that_only_a_user_space_reading_sees():
    """On the protected entry the clean-line rule fails any quote, and unit_control_params() names the unit word it hides.
    Catches M11 (the user-space words not read there)."""
    found = kcmd.k6_findings(kcmd.parse(grub_cmdline(STOCK_ARGV + PROTECTED + ["p='\"'", "systemd.unit=emergency.target",
                                                                                 "'\"'"]))).gating
    assert any(f.startswith("systemd.unit=emergency.target: ") and "protected entry" in f for f in found), found


# --- The debug units: systemd.wants=debug-shell.service is systemd.debug_shell by another name (found by the review) --------

DEBUG_UNIT_WORDS = ["systemd.wants=debug-shell.service", "rd.systemd.wants=debug-shell.service",
                    "systemd.unit=debug-shell.service", "rd.systemd.unit=debug-shell.service",
                    "systemd.wants=debug-shell",                              # unit_name_mangle() appends .service
                    "systemd.wants=breakpoint-pre-switch-root.service",       # what systemd.break=pre-switch-root adds
                    "rd.systemd.wants=breakpoint-pre-udev.service"]


@pytest.mark.parametrize("word", DEBUG_UNIT_WORDS)
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_debug_unit_word_fails_k6_on_every_line(word, mode):
    """systemd-debug-generator adds every systemd.wants= unit to the boot (rd.systemd.wants= in the initrd), and systemd.debug_shell
    and systemd.break do nothing else than add debug-shell.service or a breakpoint-*.service unit the same way. systemd.unit=
    makes the unit the boot's default unit. Off the protected entry these words were not judged: K-6 passed and the verdict was met."""
    assert_fails(UNMARKED + [word], mode)


@pytest.mark.parametrize("tail, reader", [
    (["--", "systemd.wants=debug-shell.service"], ""),                       # after '--': for init and systemd, not the kernel
    (["p='\"'", "systemd.wants=debug-shell.service", "'\"'"], "systemd's reading"),
    (["--", "--unit=debug-shell.service"], ""),                              # init's argv: systemd --unit= (PID 1)
    (["--", "--un", "debug-shell.service"], ""),                             # getopt_long: a unique prefix, a separate argument
])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_debug_unit_word_hidden_from_the_kernel_fails_k6(tail, reader, mode):
    assert_fails(UNMARKED + tail, mode, reader=reader)


@pytest.mark.parametrize("tail", [["systemd.wants=sshd.service"], ["systemd.unit=multi-user.target"],
                                  ["systemd.mask=debug-shell.service"],      # masking it is no shell
                                  ["systemd.wants=debug_shell.service"],      # unit names are exact: no such unit
                                  ["--", "--unit=graphical.target"], ["--", "--user", "debug-shell.service"]])
def test_debug_unit_control_other_units_stay_uncounted(tail):
    assert_uncounted(UNMARKED + tail)
