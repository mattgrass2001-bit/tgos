"""Fourth audit (2026-12-16), part B: K-10's reading of GRUB's commands after the kernel (KI-147), ported from the
auditor's proof tests (evidence/audit-2026-12-16-4/part-b/). UNIT on the policy's side; the GRUB behaviour is read in
Fedora 45's GRUB source (rhboot fedora-45) as marked.

B4-1 (KI-149): KI-147's rule rests on one premise: after the kernel's command line, every file that GRUB opens is opened
by a command that GRUB measured into PCR 8. GRUB's graphical menu breaks it. With the graphical terminal (gfxterm, the
only fullscreen terminal) and the variable `theme` set, menu_init() (normal/menu.c) calls gfxmenu, which opens the
theme file with grub_file_open() (gfxmenu/theme_loader.c), so the file is measured into PCR 9 with no PCR 8 command. A
submenu whose last command failed shows its nested menu; an entry whose body runs no command line (`for x in $nothing;
do true; done`) then boots the loaded kernel through the implicit, unmeasured `boot`. So: a failing `initrd` (it opens
nothing and measures nothing), the published initrd read as the theme, and the kernel starts with no initrd while K-10
saw exactly the published digest after the kernel. Fix (D-124): K-10 fails when PCR 8 shows the word `gfxterm`.

B4-2: GRUB never verifies or measures files on the `memdisk` and `procfs` devices (kern/verifiers.c), so an `initrd`
argument there loads a file that no PCR records. Fix: such arguments are refused, and every argument must name the
kernel image's device.

The auditor's module text for B4-1 follows.
B4-1: K-10 passes when GRUB's one 'initrd' command opened nothing and GRUB's menu code, which runs no measured command,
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

import struct
from pathlib import Path

import pytest

import test_cmdline_semantics as cs
import test_ima_seal as S
from pm2_support import enforcement_ok
from test_bootpath_r4 import honest, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from test_bootpath_r4 import verdict as verdict_of
from tgos.eventlog import tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import bootfiles, measured
from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys

VEC = Path(__file__).resolve().parent / "vectors"
V018 = "tgos-0.1.8-protected"
WK = WellKnownKeys.load()


def raw(vm: str = V018) -> bytes:
    return (VEC / vm / "eventlog.bin").read_bytes()


def ev(log: bytes, index: int) -> tcg.Event:
    return next(e for e in tcg.parse(log).events if e.index == index)


def find(log: bytes, pred) -> int:
    return next(e.index for e in tcg.parse(log).events if pred(e))


def ipl8(body: str, prefix: str = "grub_cmd: ") -> bytes:
    """A PCR 8 EV_IPL record as GRUB writes it (grub_tpm_verify_string): the label is not hashed, the digest is
    SHA-256 of the body (the expanded words joined by single spaces, grub_script_execute_cmdline)."""
    return S.tcg_event(8, tcg.EV_IPL, (prefix + body).encode() + b"\x00", body.encode())


def pcr9_relabel(log: bytes, index: int, label: str) -> bytes:
    """The PCR 9 record `index` with another file name as its event data. GRUB's PCR 9 label is the name passed to
    grub_file_open(); it is not covered by the digest, so the digest (and PCR 9's replay) stays as it is."""
    e = ev(log, index)
    d = e.digests["sha256"]
    d = d if isinstance(d, bytes) else bytes.fromhex(d)
    s1 = e.digests["sha1"]
    s1 = s1 if isinstance(s1, bytes) else bytes.fromhex(s1)
    data = label.encode() + b"\x00"
    rec = (struct.pack("<III", 9, e.type, 2) + struct.pack("<H", 0x0004) + s1 + struct.pack("<H", 0x000B) + d
           + struct.pack("<I", len(data)) + data)
    return S.rewrite(log, replace={index: rec})


def local(log: bytes, vm: str = V018, wk=WK, bound=REQUIRED_BOUND_PCRS):
    """evaluate() as `tgos status` runs it (as tests/test_boot_files.py local() does): log bound to the local TPM, the
    vector's MOK variables, seal ok, the honest protected-mode enforcement facts. Returns (checks by id, verdict, mb)."""
    mb = measured.interpret(tcg.parse(log), bound_pcrs=set(bound), shims=wk.shims)
    mv = {n: (VEC / vm / "mok" / n).read_bytes() for n in S.MOK_NAMES}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok")
    facts = enforcement_ok(mb.kernel_cmdline.raw) if mb.kernel_cmdline else {}
    checks = evaluate(mb, RuntimeState(**dict(cs.CLEAN_RUNTIME, **facts)), wk, ctx)
    return {c.id: c for c in checks}, eac_v2_verdict(checks), mb


# === B4-1 =================================================================================================================
LOG = raw()
LINUX = find(LOG, lambda e: e.pcr == 8 and e.data.startswith(b"grub_cmd: linux "))
LOAD_VIDEO = find(LOG, lambda e: e.pcr == 8 and e.data.startswith(b"grub_cmd: load_video"))
INITRD_CMD = find(LOG, lambda e: e.pcr == 8 and e.data.startswith(b"grub_cmd: initrd "))
PUBLISHED = ev(LOG, INITRD_CMD).data.rstrip(b"\x00").decode()[len("grub_cmd: initrd "):]
RENAMED = PUBLISHED.rsplit("/", 1)[0] + "/theme.img"           # where the owner moved the published file on /boot
HTTP = "(http,192.0.2.1)/tgos/initramfs.img"                    # documentation address (RFC 5737)
GO = "menuentry go {\n\tfor x in $nothing; do true; done\n}"


def submenu_boot(initrd_arg: str, theme: str, pcr9_label: str, net: bool = False) -> bytes:
    """The measured log of the boot described in the module docstring, built from the genuine 0.1.8 log."""
    body = [f"set theme={theme}", "set timeout_style=menu", "set timeout=1", GO]
    pre = (["net_add_addr lan efinet0 192.0.2.2"] if net else []) + ["terminal_output gfxterm",
           "submenu TGOS --id tgos-protected {\n\t" + "\n\t".join(body) + "\n\tlinux ...\n\tinitrd ...\n}"] + body
    log = S.rewrite(LOG, insert_before={LOAD_VIDEO: b"".join(ipl8(b) for b in pre)},
                      replace={INITRD_CMD: ipl8("initrd " + initrd_arg)})
    return pcr9_relabel(log, tcg.parse(log).by_pcr(9)[-1].index, pcr9_label)   # indices moved: find it again


FORMS = {
    "relabelled": dict(initrd_arg=PUBLISHED, theme=RENAMED, pcr9_label=PUBLISHED),
    "http": dict(initrd_arg=HTTP, theme=HTTP, pcr9_label=HTTP, net=True),
    "firmware-log": dict(initrd_arg=PUBLISHED, theme=RENAMED, pcr9_label=RENAMED),
}


# --- controls (pass on 5d3df91) ----------------------------------------------------------------------------------------
def test_control_the_genuine_018_boot_passes_k10_and_is_met():
    checks, verdict, mb = local(LOG)
    assert checks["K-10"].status == "pass" and verdict["state"] == "met", (checks["K-10"].detail, verdict)
    assert mb.after_kernel_commands == ["initrd " + PUBLISHED]


def test_control_the_attack_log_has_the_shape_k10_asks_for():
    """The PCR 8 commands after the kernel's command line and the PCR 9 digests after the kernel are those of the
    genuine boot: only commands before `linux` differ."""
    mb_g = local(LOG)[2]
    for name, kw in FORMS.items():
        mb = local(submenu_boot(**kw))[2]
        assert mb.after_kernel_commands == ["initrd " + kw["initrd_arg"]], name
        assert [d for _, d in mb.pcr9_digests][-2:] == [d for _, d in mb_g.pcr9_digests][-2:], name
        assert mb.kernel_loads == 1 and mb.kernel_cmdline.raw == mb_g.kernel_cmdline.raw, name


def test_control_a_measured_reader_after_the_initrd_is_refused():
    """B-3 as fixed by KI-147: the same reader as a measured command (`cat`) is refused. Only the unmeasured one
    passes."""
    log = submenu_boot(**FORMS["relabelled"])
    last9 = tcg.parse(log).by_pcr(9)[-1].index
    log = S.rewrite(log, insert_before={last9: ipl8(f"cat {RENAMED}")})
    checks, verdict, _ = local(log)
    assert checks["K-10"].status == "fail" and verdict["state"] != "met", checks["K-10"].detail


# --- the finding (fail on 5d3df91) -------------------------------------------------------------------------------------
@pytest.mark.parametrize("form", list(FORMS))
def test_b4_1_initrd_that_opened_nothing_then_menu_reads_published_must_not_pass_k10(form):
    checks, verdict, _ = local(submenu_boot(**FORMS[form]))
    assert checks["K-10"].status != "pass", (form, checks["K-10"].detail, verdict)


@pytest.mark.parametrize("form", ["relabelled", "http"])
def test_b4_1_verdict_must_not_be_met(form):
    checks, verdict, _ = local(submenu_boot(**FORMS[form]))
    assert verdict["state"] != "met", (form, verdict, {k: c.status for k, c in checks.items() if c.status != "pass"})


def test_b4_1_through_the_real_verifier(vfy):  # noqa: F811
    """The REAL Verifier (SimTPM quote, IMA boot_aggregate sealing the log, the vector's virtual anchor) on the log a
    remote attester sends for this boot."""
    good = honest(vfy, V018, LOG)
    assert S.by_id(good)["K-10"]["status"] == "pass" and verdict_of(good)["state"] == "met_on_virtual_tpm"  # control
    res = honest(vfy, V018, submenu_boot(**FORMS["relabelled"]))
    assert S.by_id(res)["K-10"]["status"] != "pass", S.by_id(res)["K-10"]["detail"]
    assert verdict_of(res)["state"] not in ("met", "met_on_virtual_tpm"), verdict_of(res)




# === B4-1: the graphical terminal, whatever the command that selects it ==========================================

@pytest.mark.parametrize("body", ["terminal_output gfxterm", "terminal_output --append gfxterm",
                                  "terminal_output console gfxterm", "insmod gfxterm"])
def test_b4_1_any_pcr8_command_naming_gfxterm_fails_k10(body):
    """D-124: GRUB's graphical terminal is selected only by a measured command, and its name cannot be hidden in the
    measured, expanded words. The genuine 0.1.8 boot with one such command before `linux` fails K-10. FAILS on 5d3df91."""
    log = S.rewrite(LOG, insert_before={LOAD_VIDEO: ipl8(body)})
    checks, verdict, mb = local(log)
    assert mb.graphical_terminal and checks["K-10"].status == "fail", checks["K-10"].detail
    assert "graphical terminal" in checks["K-10"].detail and verdict["state"] != "met"


@pytest.mark.parametrize("body", ["terminal_output serial", "terminal_output console", "set theme=/x",
                                  "echo gfxterm_background", "set gfxpayload=keep"])
def test_b4_1_control_other_terminals_and_words_pass(body):
    log = S.rewrite(LOG, insert_before={LOAD_VIDEO: ipl8(body)})
    checks, verdict, mb = local(log)
    assert not getattr(mb, "graphical_terminal", []) and checks["K-10"].status == "pass", checks["K-10"].detail
    assert verdict["state"] == "met"


def test_b4_1_the_genuine_vectors_name_no_graphical_terminal():
    """No recorded TGOS or Fedora lab boot selects gfxterm (the Fedora lab boots use `terminal_output serial`)."""
    for vm in sorted(p.name for p in VEC.iterdir() if (p / "eventlog.bin").exists()):
        mb = measured.interpret(tcg.parse((VEC / vm / "eventlog.bin").read_bytes()), bound_pcrs=set(REQUIRED_BOUND_PCRS),
                                shims=WK.shims)
        assert getattr(mb, "graphical_terminal", []) == [], vm


# === B4-2 =================================================================================================================
@pytest.mark.parametrize("arg", ["(proc)/luks_script", "(memdisk)/initrd.img", "(memdisk,msdos1)/initrd.img"])
def test_b4_2_an_initrd_argument_on_an_unmeasured_device_is_refused(arg):
    assert bootfiles.initrd_command_problem([f"initrd {arg}"], 1) != ""


def test_control_a_disk_path_is_accepted():
    assert bootfiles.initrd_command_problem(["initrd (hd0,gpt3)/boot/ostree/x/initramfs.img"], 1) == ""


@pytest.mark.parametrize("arg", ["(memdisk,msdos1)/initrd.img", "(PROC)/x", "(proc", "(hd1,gpt3)/boot/initramfs.img",
                                 "/boot/initramfs.img"])
def test_b4_2_an_argument_not_on_the_kernels_device_is_refused(arg):
    """Every 'initrd' argument must name the kernel image's device: GRUB measures files on another disk too, but the
    published release boots its initrd from the kernel's /boot, and a device name keeps memdisk and procfs out. A path
    without a device is refused when the kernel's has one. FAILS on 5d3df91 for each of these."""
    assert bootfiles.initrd_command_problem([f"initrd {arg}"], 1, kernel_image="(hd0,gpt3)/boot/ostree/x/vmlinuz") != ""


def test_b4_2_control_the_kernels_device_is_accepted():
    assert bootfiles.initrd_command_problem(["initrd (hd0,gpt3)/boot/ostree/x/initramfs.img"], 1,
                                            kernel_image="(hd0,gpt3)/boot/ostree/x/vmlinuz") == ""


def test_b4_2_k10_refuses_the_published_initrd_named_on_another_device():
    """End to end: the genuine 0.1.8 boot whose 'initrd' command names the published file's path on another disk (PCR 9
    still shows the published digest). K-10 compares the argument's device with the kernel image of the paired 'linux'
    command. FAILS on 5d3df91."""
    other = PUBLISHED.replace("(hd0,gpt3)", "(hd1,gpt3)", 1)
    assert other != PUBLISHED
    checks, verdict, mb = local(S.rewrite(LOG, replace={INITRD_CMD: ipl8("initrd " + other)}))
    assert mb.kernel_image.startswith("(hd0,gpt3)/") and mb.after_kernel_commands == ["initrd " + other]
    assert checks["K-10"].status == "fail" and "not on the device" in checks["K-10"].detail, checks["K-10"].detail
    assert verdict["state"] != "met"
