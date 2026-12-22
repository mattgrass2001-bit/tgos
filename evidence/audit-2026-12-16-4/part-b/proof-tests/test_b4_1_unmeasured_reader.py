"""B4-1: K-10 passes when GRUB's one 'initrd' command opened nothing and GRUB's menu code, which runs no measured command,
read the published initrd after the kernel; the kernel then starts without an initrd.

The rule of KI-147 (bootfiles.initrd_command_problem) rests on one premise: after the kernel's command line, every file
that GRUB opens (and so measures into PCR 9) is opened by a command that GRUB measured into PCR 8. Then "exactly one
command after kernel_cmdline, an 'initrd' with N file-name arguments" plus "PCR 9 after the kernel holds exactly the N
published digests" means that this 'initrd' command opened the published files. The premise does not hold in Fedora 45's
GRUB (rhboot fedora-45; files read in /tmp/grub-src unless marked otherwise):

1. grub-core/normal/menu.c grub_menu_execute_entry(): a submenu entry runs its script, and when the script's last command
   failed there is no implicit `boot` (`if (err == GRUB_ERR_NONE && grub_loader_is_loaded ())`); then the nested menu is
   shown (`if (entry->submenu) ... grub_show_menu (menu, 1, auto_boot)`). run_menu() draws it with menu_init() whenever
   `timeout` is not 0 (the submenu's own script can set it, after the `timeout=0` that auto-boot sets before the script).
2. menu.c menu_init(): with a fullscreen terminal (gfxterm) and the variable `theme` set it calls grub_gfxmenu_try_hook().
   gfxmenu (grub-core/gfxmenu/gfxmenu.c, theme_loader.c; NOT in /tmp/grub-src, read from memory: THEORETICAL) opens the
   theme file with grub_file_open(theme, GRUB_FILE_TYPE_THEME) and retries on every draw when the last load failed.
   grub_file_open() runs the verifiers filter (kern/verifiers.c grub_verifiers_open, in /tmp/grub-src as verifiers.c),
   whose TPM verifier (commands/tpm.c) measures the whole file into PCR 9 under its name. No PCR 8 command is measured
   for this: it is menu code, not a script command. A binary file is no theme; the load fails after the measurement.
3. The nested menu's default entry runs when the timeout ends. Its body `for x in $nothing; do true; done` runs no
   command line, so nothing is measured (script/execute.c grub_script_execute_cmdfor(): zero words, zero iterations,
   result 0; grub_verify_string() is called only in grub_script_execute_cmdline()). The entry returns 0, the loader of
   the earlier `linux` is still set, and menu.c runs `boot` through grub_command_execute(), which is not measured either
   (the genuine vector shows no `boot` in PCR 8).
4. loader/i386/efi/linux.c grub_cmd_initrd(): a file that cannot be opened makes the command fail before anything is
   measured or loaded (`files[i] = grub_file_open (...); if (! files[i]) goto fail;`, params->ramdisk_* stay 0), so the
   kernel starts with no initrd at all.

What the owner writes (custom.cfg, which TGOS's grub.cfg sources; or the theme from grubenv, which its grub.cfg loads):

    terminal_output gfxterm
    submenu "TGOS" {
        set theme=<the published initrd, renamed on /boot>
        set timeout_style=menu
        set timeout=1
        menuentry go { for x in $nothing; do true; done }
        linux <the published kernel> <the protected command line>
        initrd <the published initrd's path, where nothing is now>
    }

PCR 8 after kernel_cmdline then holds exactly one command, `initrd <path>`; PCR 9 holds the published kernel once and,
after it, exactly the published initrd's digest (from the theme load). Everything before `linux` is free for K-10.

Three forms of the same boot are tested:
- `relabelled`: what a remote attester controlled by the owner sends. PCR 9's label (not digest-bound) is set to the path
  of the 'initrd' command. The log then differs from the genuine 0.1.8 log ONLY by PCR 8 commands before `linux`.
- `http`: no relabelling at all, the firmware's own log: the initrd and the theme name the same file on the owner's HTTP
  server (`http` and `efinet` are built into Fedora's signed GRUB: from memory, THEORETICAL), which answers the first
  request with 404 and the second with the published initrd. The PCR 9 label then equals the 'initrd' argument.
- `firmware-log`: the firmware's own log with a disk path: the PCR 9 label names the renamed file. K-10 still passes;
  only the label-based boot-path consistency (not digest-bound) notices.

Correct behaviour asserted: K-10 must not pass, and the verdict must not be `met`, for a boot on which no file was given
to the kernel as its initrd. THEORETICAL on GRUB's side as marked above; UNIT on the policy's side.
"""
from __future__ import annotations

import pytest

import _common as C

LOG = C.raw()
LINUX = C.find(LOG, lambda e: e.pcr == 8 and e.data.startswith(b"grub_cmd: linux "))
LOAD_VIDEO = C.find(LOG, lambda e: e.pcr == 8 and e.data.startswith(b"grub_cmd: load_video"))
INITRD_CMD = C.find(LOG, lambda e: e.pcr == 8 and e.data.startswith(b"grub_cmd: initrd "))
PUBLISHED = C.ev(LOG, INITRD_CMD).data.rstrip(b"\x00").decode()[len("grub_cmd: initrd "):]
RENAMED = PUBLISHED.rsplit("/", 1)[0] + "/theme.img"           # where the owner moved the published file on /boot
HTTP = "(http,192.0.2.1)/tgos/initramfs.img"                    # documentation address (RFC 5737)
GO = "menuentry go {\n\tfor x in $nothing; do true; done\n}"


def submenu_boot(initrd_arg: str, theme: str, pcr9_label: str, net: bool = False) -> bytes:
    """The measured log of the boot described in the module docstring, built from the genuine 0.1.8 log."""
    body = [f"set theme={theme}", "set timeout_style=menu", "set timeout=1", GO]
    pre = (["net_add_addr lan efinet0 192.0.2.2"] if net else []) + ["terminal_output gfxterm",
           "submenu TGOS --id tgos-protected {\n\t" + "\n\t".join(body) + "\n\tlinux ...\n\tinitrd ...\n}"] + body
    log = C.S.rewrite(LOG, insert_before={LOAD_VIDEO: b"".join(C.ipl8(b) for b in pre)},
                      replace={INITRD_CMD: C.ipl8("initrd " + initrd_arg)})
    return C.pcr9_relabel(log, C.tcg.parse(log).by_pcr(9)[-1].index, pcr9_label)   # indices moved: find it again


FORMS = {
    "relabelled": dict(initrd_arg=PUBLISHED, theme=RENAMED, pcr9_label=PUBLISHED),
    "http": dict(initrd_arg=HTTP, theme=HTTP, pcr9_label=HTTP, net=True),
    "firmware-log": dict(initrd_arg=PUBLISHED, theme=RENAMED, pcr9_label=RENAMED),
}


# --- controls (pass on 5d3df91) ----------------------------------------------------------------------------------------
def test_control_the_genuine_018_boot_passes_k10_and_is_met():
    checks, verdict, mb = C.local(LOG)
    assert checks["K-10"].status == "pass" and verdict["state"] == "met", (checks["K-10"].detail, verdict)
    assert mb.after_kernel_commands == ["initrd " + PUBLISHED]


def test_control_the_attack_log_has_the_shape_k10_asks_for():
    """The PCR 8 commands after the kernel's command line and the PCR 9 digests after the kernel are those of the
    genuine boot: only commands before `linux` differ."""
    mb_g = C.local(LOG)[2]
    for name, kw in FORMS.items():
        mb = C.local(submenu_boot(**kw))[2]
        assert mb.after_kernel_commands == ["initrd " + kw["initrd_arg"]], name
        assert [d for _, d in mb.pcr9_digests][-2:] == [d for _, d in mb_g.pcr9_digests][-2:], name
        assert mb.kernel_loads == 1 and mb.kernel_cmdline.raw == mb_g.kernel_cmdline.raw, name


def test_control_a_measured_reader_after_the_initrd_is_refused():
    """B-3 as fixed by KI-147: the same reader as a measured command (`cat`) is refused. Only the unmeasured one
    passes."""
    log = submenu_boot(**FORMS["relabelled"])
    last9 = C.tcg.parse(log).by_pcr(9)[-1].index
    log = C.S.rewrite(log, insert_before={last9: C.ipl8(f"cat {RENAMED}")})
    checks, verdict, _ = C.local(log)
    assert checks["K-10"].status == "fail" and verdict["state"] != "met", checks["K-10"].detail


# --- the finding (fail on 5d3df91) -------------------------------------------------------------------------------------
@pytest.mark.parametrize("form", list(FORMS))
def test_b4_1_initrd_that_opened_nothing_then_menu_reads_published_must_not_pass_k10(form):
    checks, verdict, _ = C.local(submenu_boot(**FORMS[form]))
    assert checks["K-10"].status != "pass", (form, checks["K-10"].detail, verdict)


@pytest.mark.parametrize("form", ["relabelled", "http"])
def test_b4_1_verdict_must_not_be_met(form):
    checks, verdict, _ = C.local(submenu_boot(**FORMS[form]))
    assert verdict["state"] != "met", (form, verdict, {k: c.status for k, c in checks.items() if c.status != "pass"})


def test_b4_1_through_the_real_verifier(vfy):  # noqa: F811
    """The REAL Verifier (SimTPM quote, IMA boot_aggregate sealing the log, the vector's virtual anchor) on the log a
    remote attester sends for this boot."""
    good = honest(vfy, C.V018, LOG)
    assert C.S.by_id(good)["K-10"]["status"] == "pass" and verdict_of(good)["state"] == "met_on_virtual_tpm"  # control
    res = honest(vfy, C.V018, submenu_boot(**FORMS["relabelled"]))
    assert C.S.by_id(res)["K-10"]["status"] != "pass", C.S.by_id(res)["K-10"]["detail"]
    assert verdict_of(res)["state"] not in ("met", "met_on_virtual_tpm"), verdict_of(res)


from test_bootpath_r4 import honest, vfy  # noqa: E402,F401  (module fixture: SimTPM + the real Verifier)
from test_bootpath_r4 import verdict as verdict_of  # noqa: E402
