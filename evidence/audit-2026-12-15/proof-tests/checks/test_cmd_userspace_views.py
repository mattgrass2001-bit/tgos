"""Audit CMD (checks.py / cmdline.py): K-6 reads the measured line only as the KERNEL tokenises it, but several of the words it counts
on EVERY line (cmdline.DANGEROUS, D-009) are applied by user space, which reads /proc/cmdline with its own rules:

  CMD-1  systemd (proc_cmdline_strv: strv_split_full(..., EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE)) treats a single
         quote as a quote and a backslash as a plain character; the kernel (lib/cmdline.c next_arg) knows only double quotes.
         GRUB escapes a literal ' and " in a 'linux' argument as \\' and \\". So the GRUB arguments  p='"'  systemd.debug_shell=1  '"'
         are measured as  p=\\'\\"\\' systemd.debug_shell=1 \\'\\"\\'  : the kernel (and TGOS's exact port) reads ONE parameter p, while
         systemd reads three words, the middle one systemd.debug_shell=1 (a root shell on tty9 from systemd-debug-generator).
  CMD-2  kmod (libkmod-config.c kmod_config_parse_kcmdline) applies 'module.param=value' words for LOADABLE modules from the whole
         /proc/cmdline and has no '--' stop. TGOS counts vfio.enable_unsafe_noiommu_mode=1, vfio_pci.disable_denylist=1,
         kvm.nx_huge_pages=off and kvm_intel.vmentry_l1d_flush=never before '--' (the kernel itself ignores them there too:
         'unused module parameter'), but after '--' it only looks for the dracut/systemd words of cmdline._USERSPACE.

Both are THEORETICAL as far as the user-space reader is concerned (systemd 262 / kmod 34 behaviour from memory of their sources).
The protected entry is not affected: its clean-line rule forbids quote characters and '--'. On any other line PM-2 is n/a, so K-6 is
the only check that judges these words, and the verdict is 'met'.

Run from the repository root:  PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/proof-tests/checks/
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[0]
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[4] / "tests"))          # pm2_support, test_cmdline_semantics (appraise: the real evaluate())

from test_cmdline_semantics import STOCK_ARGV, appraise, grub_cmdline, without   # noqa: E402
from tgos.policy import cmdline as kcmd                                            # noqa: E402

UNMARKED = STOCK_ARGV + without("tgos.mode")         # TGOS's protected parameters, without the marker: an ordinary line


# --- the user-space readers (ports from memory, used only to show what they read) ------------------------------------------

def systemd_words(line: str) -> list[str]:
    """systemd src/basic/extract-word.c extract_first_word() with EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE and the
    separators WHITESPACE (" \\t\\n\\r"): ' and " both open a quote that the same character closes; with RETAIN_ESCAPE a backslash is
    an ordinary character (it neither escapes nor is dropped); RELAX ends an unterminated quote at the end of the string."""
    ws, out, i, n = " \t\n\r", [], 0, len(line)
    while True:
        while i < n and line[i] in ws:
            i += 1
        if i >= n:
            return out
        word, quote = [], None
        while i < n:
            c = line[i]
            if quote:
                if c == quote:
                    quote = None
                else:
                    word.append(c)
            elif c in "'\"":
                quote = c
            elif c in ws:
                break
            else:
                word.append(c)
            i += 1
        out.append("".join(word))


def kmod_options(line: str) -> list[tuple[str, str, str]]:
    """kmod libkmod/libkmod-config.c kmod_config_parse_kcmdline() (state machine, from memory): (module, param, value) for every
    'module.param=value' word of /proc/cmdline. Words end at ' ' outside double quotes; there is no '--' stop."""
    out, state, mod, i = [], "MOD", "", 0
    param = value = ""
    quoted = False
    for c in line + "\0":
        if c == '"':
            quoted = not quoted
            if state != "VALUE":
                state = "IGNORE" if not (quoted and state == "MOD" and mod == "") else state
            continue
        if c in " \0\n":
            if quoted and state == "VALUE":
                value += c
                continue
            if quoted:
                state = "IGNORE"
                continue
            if state == "VALUE":
                out.append((mod.replace("-", "_"), param, value))
            state, mod, param, value = "MOD", "", "", ""
            continue
        if state == "MOD":
            if c == ".":
                state = "PARAM"
            elif c == "=":
                state = "IGNORE"
            else:
                mod += c
        elif state == "PARAM":
            if c == "=":
                state = "VALUE"
            elif c == ".":
                state = "IGNORE"
            else:
                param += c
        elif state == "VALUE":
            value += c
    return out


def proc_cmdline(mb) -> str:
    """What the kernel exposes as /proc/cmdline: GRUB's "BOOT_IMAGE=" + the measured string."""
    return "BOOT_IMAGE=" + mb.kernel_cmdline.data.decode("latin-1")


# --- CMD-1 --------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("word", ["systemd.debug_shell=1", "systemd.debug_shell", "rd.systemd.debug_shell=1",
                                  "systemd.break=pre-switch-root"])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_cmd1_k6_counts_a_debug_shell_that_systemd_reads_between_single_quotes(word, mode):
    # The plain word fails K-6 and the verdict on this very line (D-009: counted on every line) ...
    _, c_plain, v_plain = appraise(UNMARKED + [word], mode)
    assert c_plain["K-6"].status == "fail" and v_plain["state"] == "not_met"
    # ... and GRUB measures the three arguments below with backslash-escaped quotes:
    argv = UNMARKED + ["p='\"'", word, "'\"'"]
    mb, c, v = appraise(argv, mode)
    assert grub_cmdline(["p='\"'", word, "'\"'"]) in mb.kernel_cmdline.raw
    # the kernel (TGOS's exact port) reads one parameter 'p' that swallows the word ...
    assert all(k != kcmd._normalise_key(word.split("=")[0]) for k, _ in mb.kernel_cmdline.params)
    # ... while systemd, which applies the word, reads it on its own:
    assert word in systemd_words(proc_cmdline(mb))
    # Secure behaviour: what systemd applies counts, as it does when written plainly.
    assert c["K-6"].status == "fail", (c["K-6"].status, c["K-6"].detail[:300])
    assert v["state"] == "not_met", v


# --- CMD-2 --------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("word", ["vfio.enable_unsafe_noiommu_mode=1", "vfio_pci.disable_denylist=1", "kvm.nx_huge_pages=off",
                                  "kvm_intel.vmentry_l1d_flush=never"])
@pytest.mark.parametrize("mode", ["remote", "local"])
def test_cmd2_k6_counts_a_module_parameter_that_kmod_applies_after_dashes(word, mode):
    mod, _, rest = word.partition(".")
    param, _, value = rest.partition("=")
    # Before '--' the word fails K-6 and the verdict (the kernel ignores it there as well: these are loadable modules' parameters,
    # which only modprobe applies, from /proc/cmdline) ...
    _, c_plain, v_plain = appraise(UNMARKED + [word], mode)
    assert c_plain["K-6"].status == "fail" and v_plain["state"] == "not_met"
    # ... after '--' kmod still applies it, because it reads the whole /proc/cmdline:
    mb, c, v = appraise(UNMARKED + ["--", word], mode)
    assert mb.kernel_cmdline.dashes and word in mb.kernel_cmdline.init_args
    assert (mod, param, value) in kmod_options(proc_cmdline(mb))
    # Secure behaviour: the same word counts wherever kmod applies it.
    assert c["K-6"].status == "fail", (c["K-6"].status, c["K-6"].detail[:300])
    assert v["state"] == "not_met", v


# --- CMD-3 (low, robustness) ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("status", ["error", "PASS ", "", None, "Fail"])
def test_cmd3_verdict_counts_only_known_satisfied_states(status):
    """eac_v2_verdict() lists FAIL and UNKNOWN as not satisfied and takes EVERY other value as satisfied. No producer writes another
    value today, but a future 'error' row (or a typo) would then count as met. Fail closed: only pass, warn and n/a may satisfy."""
    from tgos.policy.checks import NA, PASS, VERDICT_CHECKS, Check, eac_v2_verdict
    checks = [Check(i, i, PASS if i != "PM-2" else NA, "measured", "") for i in VERDICT_CHECKS]
    checks[VERDICT_CHECKS.index("K-6")].status = status
    assert eac_v2_verdict(checks)["state"] == "not_met"
