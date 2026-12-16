"""RA4-1: GRUB's rescue mode runs commands that are never measured into PCR 8, and the measured command `normal_exit`
reaches it. The fix for B4-1 (D-124: K-10 fails when a PCR 8 command names gfxterm) rests on "gfxterm is selected only
by a measured command", and KI-147's rule rests on "after the kernel's command line every file is read by a measured
command". Rescue mode breaks both.

Read in Fedora 45 GRUB (rhboot fedora-45). /tmp/grub-src/rescue_parser.c; and, fetched from raw.githubusercontent.com
into /tmp/rv-dl: grub-core/kern/rescue_reader.c, kern/main.c, normal/main.c, normal/menu.c, commands/terminal.c.
1. normal/main.c registers `normal_exit` ("Exit from normal mode.") with grub_register_command(). It only raises
   grub_normal_exit_level and returns GRUB_ERR_NONE, so the rest of the script still runs. menu.c run_menu() and
   grub_show_menu() return when the level is raised, grub_cmdline_run() breaks at once, grub_enter_normal_mode()
   returns, and kern/main.c grub_main() calls grub_rescue_run().
2. kern/rescue_reader.c grub_rescue_run() hands each typed line to kern/rescue_parser.c grub_rescue_parse_line(), which
   runs `(cmd->func) (cmd, n - 1, &args[1])` (or grub_env_set() for name=value). It never calls grub_verify_string():
   only script/execute.c grub_script_execute_cmdline() measures commands. Rescue mode is shut only by --disable-cli in
   the image or a key-protector unlock (grub_is_cli_disabled / grub_is_cli_need_auth); neither is known to apply to
   Fedora's signed grubx64.efi (THEORETICAL).
3. Every command registered with grub_register_command() or grub_register_extcmd() runs there: `terminal_output`
   (commands/terminal.c), `load_env` (commands/loadenv.c, an extcmd), `boot`, `initrd`, `normal`. Files they open are
   still measured into PCR 9 by the verifiers (kern/file.c, kern/verifiers.c), with no PCR 8 command. `load_env -f F`
   opens F as GRUB_FILE_TYPE_LOADENV (shim_lock skips it, the TPM verifier measures the whole file) and then fails to
   parse a non-envblk file; the genuine 0.1.8 log shows `load_env -f` measuring grubenv into PCR 9 (#61), so this
   reader is in TGOS's GRUB.

Form A (gfxterm hidden): at the menu 'c', `normal_exit` (measured, no word gfxterm); at `grub rescue>`:
`terminal_output gfxterm`, `theme=<renamed published initrd>`, `normal` (none measured). The configuration runs again,
with the owner's custom.cfg holding the B4-1 submenu without `terminal_output gfxterm` and `set theme`.

Form B (no gfxterm at all): an owner's entry whose body is `normal_exit; linux <published kernel> <protected line>;
initrd <a path where nothing is>`, chosen by hand at the menu (an auto-booted entry would run TGOS's fallback entry,
whose commands are measured). The `initrd` fails before it measures anything, so menu.c does not boot; the raised exit
level ends normal mode (run_menu, grub_show_menu, grub_cmdline_run return); at `grub rescue>`:
`load_env -f <renamed published initrd>` (PCR 9 only) and `boot` (nothing). The kernel starts with no initrd. With the kernel and the initrd both named on the owner's HTTP server (404, then 200), the
same-device rule (B4-2 fix) holds and the firmware's own log needs no relabelling.

Expected (correct) behaviour: K-10 must not pass and the verdict must not be `met`. UNIT on the policy's side,
THEORETICAL on GRUB's side (no GRUB was run; that Fedora's signed grubx64.efi is built without --disable-cli, and that
`http`, `efinet` (form B over HTTP) and `gfxterm`, `gfxmenu` (form A) are built into it, is from memory). FAIL on
wip/audit4-fixes 5691277 (and on 5d3df91)."""
from __future__ import annotations

import pytest

import test_audit4_boot as T
import test_ima_seal as S
from test_bootpath_r4 import honest, vfy  # noqa: F401
from test_bootpath_r4 import verdict as verdict_of
from tgos.eventlog import tcg

LOG = T.LOG
CONFIG_FIRST, CONFIG_LAST = 38, 90          # the genuine first pass of the configuration (PCR 8 and PCR 9 records)
KCMD = T.find(LOG, lambda e: e.pcr == 8 and e.data.startswith(b"kernel_cmdline: "))
KFILE = [e.index for e in tcg.parse(LOG).by_pcr(9)][-2]           # the kernel file's PCR 9 record
HTTP_K = "(http,192.0.2.1)/tgos/vmlinuz"
HTTP_I = "(http,192.0.2.1)/tgos/initramfs.img"


def body(index: int, prefix: str) -> str:
    return T.ev(LOG, index).data.rstrip(b"\x00").decode()[len(prefix):]


def config_pass_again() -> bytes:
    recs = {i: LOG[a:b] for i, a, b in S.records(LOG)}
    pcrs = {e.index: e.pcr for e in tcg.parse(LOG).events}
    return b"".join(recs[i] for i in range(CONFIG_FIRST, CONFIG_LAST + 1) if pcrs.get(i) in (8, 9))


def form_a(initrd_arg: str, theme: str, pcr9_label: str, net: bool = False) -> bytes:
    """gfxterm and theme set at the rescue prompt; then the configuration again, with the B4-1 submenu."""
    del theme
    sub = ["set timeout_style=menu", "set timeout=1", T.GO]
    tail = ((["net_add_addr lan efinet0 192.0.2.2"] if net else [])
            + ["submenu TGOS --id tgos-protected {\n\t" + "\n\t".join(sub) + "\n\tlinux ...\n\tinitrd ...\n}"] + sub)
    ins = T.ipl8("normal_exit") + config_pass_again() + b"".join(T.ipl8(b) for b in tail)
    log = S.rewrite(LOG, insert_before={T.LOAD_VIDEO: ins}, replace={T.INITRD_CMD: T.ipl8("initrd " + initrd_arg)})
    return T.pcr9_relabel(log, tcg.parse(log).by_pcr(9)[-1].index, pcr9_label)


FORMS_A = {k: v for k, v in T.FORMS.items() if k != "http"}       # the http form is refused by the B4-2 device rule


def form_b(http: bool, relabel: bool) -> bytes:
    """normal_exit inside the owner's entry before `linux`; a failing `initrd`; rescue-mode `load_env -f` and `boot`."""
    linux_b, kcmd_b = body(T.LINUX, "grub_cmd: "), body(KCMD, "kernel_cmdline: ")
    image = kcmd_b.split(" ", 1)[0]
    replace = {}
    pre = [T.ipl8("normal_exit")]
    if http:
        pre.insert(0, T.ipl8("net_add_addr lan efinet0 192.0.2.2"))
        replace[T.LINUX] = T.ipl8(linux_b.replace(image, HTTP_K, 1))
        replace[KCMD] = T.ipl8(kcmd_b.replace(image, HTTP_K, 1), prefix="kernel_cmdline: ")
        initrd_arg = HTTP_I
    else:
        initrd_arg = T.PUBLISHED
    replace[T.INITRD_CMD] = T.ipl8("initrd " + initrd_arg)
    log = S.rewrite(LOG, insert_before={T.LOAD_VIDEO: b"".join(pre)}, replace=replace)
    if http:
        log = T.pcr9_relabel(log, [e.index for e in tcg.parse(log).by_pcr(9)][-2], HTTP_K)
    label = initrd_arg if (http or relabel) else T.RENAMED
    return T.pcr9_relabel(log, tcg.parse(log).by_pcr(9)[-1].index, label)


FORMS_B = {"disk-relabelled": dict(http=False, relabel=True), "disk-firmware-log": dict(http=False, relabel=False),
           "http-firmware-log": dict(http=True, relabel=False)}


def test_control_the_attack_logs_name_no_graphical_terminal_and_have_k10s_shape():
    mb_g = T.local(LOG)[2]
    logs = {f"A-{k}": form_a(**v) for k, v in FORMS_A.items()} | {f"B-{k}": form_b(**v) for k, v in FORMS_B.items()}
    for name, log in logs.items():
        mb = T.local(log)[2]
        assert not any("gfxterm" in (e.data.split(b"\x00")[0].decode(errors="replace")).split(" ")
                       for e in tcg.parse(log).events if e.pcr == 8), name
        assert len(mb.after_kernel_commands) == 1 and mb.after_kernel_commands[0].startswith("initrd "), name
        assert [d for _, d in mb.pcr9_digests][-2:] == [d for _, d in mb_g.pcr9_digests][-2:], name
        assert mb.kernel_loads == 1, name


def test_control_the_http_form_of_b4_1_is_refused_by_the_same_device_rule():
    checks, verdict, _ = T.local(form_a(**T.FORMS["http"]))
    assert checks["K-10"].status == "fail" and verdict["state"] != "met", checks["K-10"].detail


@pytest.mark.parametrize("form", list(FORMS_A))
def test_ra4_1a_gfxterm_selected_in_rescue_mode_must_not_pass_k10(form):
    checks, verdict, _ = T.local(form_a(**FORMS_A[form]))
    assert checks["K-10"].status != "pass", (form, checks["K-10"].detail, verdict)


@pytest.mark.parametrize("form", list(FORMS_B))
def test_ra4_1b_rescue_mode_reader_and_boot_must_not_pass_k10(form):
    checks, verdict, _ = T.local(form_b(**FORMS_B[form]))
    assert checks["K-10"].status != "pass", (form, checks["K-10"].detail, verdict)


@pytest.mark.parametrize("log", [pytest.param(lambda: form_a(**FORMS_A["relabelled"]), id="A-relabelled"),
                                 pytest.param(lambda: form_b(**FORMS_B["disk-relabelled"]), id="B-disk-relabelled"),
                                 pytest.param(lambda: form_b(**FORMS_B["http-firmware-log"]), id="B-http-firmware-log")])
def test_ra4_1_verdict_must_not_be_met(log):
    checks, verdict, _ = T.local(log())
    assert verdict["state"] != "met", (verdict, {k: c.status for k, c in checks.items() if c.status != "pass"})


@pytest.mark.parametrize("log", [pytest.param(lambda: form_a(**FORMS_A["relabelled"]), id="A-relabelled"),
                                 pytest.param(lambda: form_b(**FORMS_B["http-firmware-log"]), id="B-http-firmware-log")])
def test_ra4_1_through_the_real_verifier(vfy, log):  # noqa: F811
    good = honest(vfy, T.V018, LOG)
    assert S.by_id(good)["K-10"]["status"] == "pass" and verdict_of(good)["state"] == "met_on_virtual_tpm"  # control
    res = honest(vfy, T.V018, log())
    assert S.by_id(res)["K-10"]["status"] != "pass", S.by_id(res)["K-10"]["detail"]
    assert verdict_of(res)["state"] not in ("met", "met_on_virtual_tpm"), verdict_of(res)
