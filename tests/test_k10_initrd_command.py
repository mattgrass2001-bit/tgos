"""KI-147 (E-245, audit of 2026-12-16, findings B-1 and B-2): K-10 must not pass when the published initrd was measured but
not given to the kernel as its initrd.

GRUB measures every command of its scripts into PCR 8 before it runs it (grub-core/script/execute.c), and every file it
opens into PCR 9. Its 'initrd' command takes no options: it opens each argument as a file and fails as a whole when one
cannot be opened (Fedora 45's x86_64 EFI loader, rhboot/grub2 branch fedora-45, grub-core/loader/i386/efi/linux.c
grub_cmd_initrd). Before this fix K-10 counted the files of GRUB's last 'initrd' command, dropped every argument
starting with '-', and unwrapped 'newc:NAME:PATH' to PATH:

- B-1: `initrd newc:x:<published>`: upstream's loader (grub-core/loader/linux.c grub_initrd_init) puts the file into an
  archive as one file named x, so the kernel does not unpack it as its initrd. Fedora's x86_64 EFI loader, the one TGOS
  starts, opens the whole word as a file name, which fails (review RK-4), so on TGOS this spelling measures nothing.
- B-2: `initrd <published> -x`: GRUB measures the published initrd, fails to open '-x', and the kernel starts without
  an initrd. The policy counted one file.
- B-3 (found while fixing): a failing `initrd (hd0,gpt3)/missing`, then `cat <published>`: PCR 9 holds the published
  digest, the last 'initrd' command names one file, and the kernel starts without an initrd.

K-10 now requires exactly TGOS's shape after the kernel's command line: one 'initrd' command whose arguments are plain
arguments that start like file names, as many as the release boots with (bootfiles.initrd_command_problem). What GRUB
and the kernel do with these commands is read from GRUB's source, not run (THEORETICAL); the tests are UNIT on the
genuine 0.1.8 and dev vectors.
"""
from __future__ import annotations

import hashlib

import pytest

import test_ima_seal as S
from test_boot_files import V018, VEC, PROT, event, local, raw, redigest
from test_bootpath_r4 import honest, verdict, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos.eventlog import tcg
from tgos.policy import bootfiles, measured
from tgos.policy.checks import FAIL, PASS


def ipl8(body: str, prefix: str = "grub_cmd: ") -> bytes:
    """A PCR 8 EV_IPL record as GRUB writes it: the label is not hashed, the digest is SHA-256 of the body."""
    return S.tcg_event(8, tcg.EV_IPL, (prefix + body).encode() + b"\x00", body.encode())


def initrd_index(log: bytes) -> int:
    return next(e.index for e in tcg.parse(log).by_pcr(8) if e.data.startswith(b"grub_cmd: initrd "))


def published(log: bytes) -> str:
    return event(log, initrd_index(log)).data.rstrip(b"\x00").decode()[len("grub_cmd: initrd "):]


def with_initrd(log: bytes, args: str) -> bytes:
    """GRUB's measured 'initrd' command replaced by 'initrd <args>'; PCR 9 keeps the published file's measurement."""
    return S.rewrite(log, replace={initrd_index(log): ipl8("initrd " + args)})


def after_initrd(log: bytes, *bodies: str) -> bytes:
    """Further PCR 8 commands measured after GRUB's 'initrd' command, before the initrd's PCR 9 measurement."""
    i = initrd_index(log)
    nxt = next(e.index for e in tcg.parse(log).events if e.index > i)
    return S.rewrite(log, insert_before={nxt: b"".join(ipl8(b) for b in bodies)})


LOG018 = raw(V018)
LOGDEV = raw()
P018 = published(LOG018)


# --- controls -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("vec", [V018, VEC / PROT], ids=["0.1.8", "dev"])
def test_the_genuine_boots_pass_k10_and_are_met(vec):
    c, v = local(raw(vec), vec=vec)
    assert c["K-10"].status == PASS, c["K-10"].detail
    assert v["state"] == "met", v


def test_the_genuine_boot_has_one_initrd_command_after_the_kernel():
    mb = measured.interpret(tcg.parse(LOG018), bound_pcrs={0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14})
    assert mb.after_kernel_commands == ["initrd " + P018] and mb.initrd_images == [P018]


def test_k10_takes_only_the_initrd_commands_of_x86_64_efi_grub():
    """Review RK-1: 'initrd16' exists only in GRUB's BIOS build; K-10 accepts what Fedora's x86_64 EFI GRUB registers."""
    assert bootfiles.GRUB_INITRD_WORDS == {"initrd", "initrdefi"} <= set(measured.GRUB_INITRD_LOADS)
    c, _ = local(S.rewrite(LOG018, replace={initrd_index(LOG018): ipl8("initrd16 " + P018)}), vec=V018)
    assert c["K-10"].status == FAIL, c["K-10"].detail


# --- B-1: newc ----------------------------------------------------------------------------------------------------------
def test_b1_a_newc_wrapped_published_initrd_fails_k10():
    c, v = local(with_initrd(LOG018, f"newc:x:{P018}"), vec=V018)
    assert c["K-10"].status == FAIL and "'newc:x:" in c["K-10"].detail, c["K-10"].detail
    assert v["state"] == "not_met" and "K-10" in v["failing"], v


def test_b1_through_the_real_verifier(vfy):  # noqa: F811
    good = honest(vfy, "tgos-0.1.8-protected", LOG018)
    assert S.by_id(good)["K-10"]["status"] == PASS                       # control, same harness
    res = honest(vfy, "tgos-0.1.8-protected", with_initrd(LOG018, f"newc:x:{P018}"))
    assert S.by_id(res)["K-10"]["status"] == FAIL, S.by_id(res)["K-10"]["detail"]
    assert verdict(res)["state"] == "not_met", verdict(res)


# --- B-2: an argument starting with '-' -------------------------------------------------------------------------------
@pytest.mark.parametrize("extra", ["-x", "--nounzip", "-"])
def test_b2_a_dash_argument_after_the_published_initrd_fails_k10(extra):
    c, v = local(with_initrd(LOG018, f"{P018} {extra}"), vec=V018)
    assert c["K-10"].status == FAIL and repr(extra) in c["K-10"].detail, c["K-10"].detail
    assert v["state"] == "not_met", v


def test_b2_a_dash_argument_before_the_published_initrd_fails_k10():
    c, _ = local(with_initrd(LOG018, f"-x {P018}"), vec=V018)
    assert c["K-10"].status == FAIL, c["K-10"].detail


@pytest.mark.parametrize("args", [f"{P018} ", f" {P018}", f"{P018}  {P018}"], ids=["trailing", "leading", "double"])
def test_an_empty_argument_fails_k10(args):
    """GRUB joins a command's words with single spaces, so two spaces in a row are an empty word: a file name that
    GRUB cannot open."""
    c, _ = local(with_initrd(LOG018, args), vec=V018)
    assert c["K-10"].status == FAIL, c["K-10"].detail


# --- B-3: a further command after a failing 'initrd' ------------------------------------------------------------------
def b3(relabel: bool) -> bytes:
    log = after_initrd(with_initrd(LOG018, "(hd0,gpt3)/missing.img"), f"cat {P018}")
    if relabel:     # PCR 9's label is not digest-bound: name the file the 'initrd' command asked for (MB-2's path check)
        e = tcg.parse(log).by_pcr(9)[-1]
        log = redigest(log, e.index, e.digests["sha256"].hex() if isinstance(e.digests["sha256"], bytes)
                       else e.digests["sha256"], data=b"(hd0,gpt3)/missing.img\x00")
    return log


@pytest.mark.parametrize("relabel", [False, True], ids=["plain", "relabelled"])
def test_b3_a_failing_initrd_then_another_command_reading_the_published_file_fails_k10(relabel):
    """Before the fix K-10 passed both; with the PCR 9 label renamed, MB-2 and K-1 passed too and the verdict was met."""
    c, v = local(b3(relabel), vec=V018)
    assert c["K-10"].status == FAIL and "2 GRUB command(s)" in c["K-10"].detail, c["K-10"].detail
    assert v["state"] == "not_met" and "K-10" in v["failing"], v


@pytest.mark.parametrize("bodies", [("echo hi",), ("initrd " + "(hd0,gpt3)/missing.img",), ("boot",)],
                         ids=["echo", "second-initrd", "boot"])
def test_any_further_command_after_the_initrd_command_fails_k10(bodies):
    c, _ = local(after_initrd(LOG018, *bodies), vec=V018)
    assert c["K-10"].status == FAIL and "not the one 'initrd' command" in c["K-10"].detail, c["K-10"].detail


def test_an_unknown_pcr8_measurement_after_the_initrd_command_fails_k10():
    """A PCR 8 measurement whose string is in no label (MB-2 names it) is no 'initrd' command either."""
    i = initrd_index(LOG018)
    nxt = next(e.index for e in tcg.parse(LOG018).events if e.index > i)
    rec = S.tcg_event(8, tcg.EV_IPL, b"grub_cmd: echo shown\x00", b"something else was measured")
    c, _ = local(S.rewrite(LOG018, insert_before={nxt: rec}), vec=V018)
    assert c["K-10"].status == FAIL and "an unknown measurement" in c["K-10"].detail, c["K-10"].detail


# --- K-11 rests on K-10 (D-121) -----------------------------------------------------------------------------------------
def test_k11_does_not_pass_when_the_pinning_initrd_was_only_wrapped():
    """With a boot-files entry that pins the deployment, K-11 passes on the genuine sequence; with `newc:x:<initrd>` no code
    of that initrd ran, so the PCR 11 sequence may come from the owner's own PID 1 and K-11 must not pass."""
    import dataclasses

    from tgos.eventlog.systemd_log import Pcr11Log, Pcr11Record
    from tgos.policy import deployment
    from tgos.policy.wellknown import WellKnownKeys
    wk = WellKnownKeys.load()
    lst = bootfiles.BootFilesList.load(bootfiles.DEFAULT_BOOT_FILES)
    wk.bootfiles = bootfiles.BootFilesList([dataclasses.replace(e, pins_deployment=True) for e in lst.entries], "test")
    cfs = hashlib.sha256(b"a published deployment's .ostree.cfs").hexdigest()
    wk.deployments = deployment.DeploymentList([deployment.Deployment("tgos", cfs, ("0.1.9",))], "test")
    value, recs = bytes(32), []
    for w in ["enter-initrd", f"tgos-deployment:composefs-verity:cfs-sha256:{cfs}", "leave-initrd", "sysinit", "ready"]:
        d = hashlib.sha256(w.encode()).hexdigest()
        value = hashlib.sha256(value + bytes.fromhex(d)).digest()
        recs.append(Pcr11Record(d, w))

    import test_boot_files as B
    from tgos.policy.checks import EvalContext, RuntimeState, evaluate

    def k11(log: bytes) -> tuple[str, str]:
        mb = measured.interpret(tcg.parse(log), bound_pcrs=set(B.REQUIRED_BOUND_PCRS), shims=wk.shims)
        mv = {n: (V018 / "mok" / n).read_bytes() for n in S.MOK_NAMES}
        ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv),
                          mok_variables=mv, boot_seal="ok", pcr11=value, pcr11_log=Pcr11Log(tuple(recs)))
        facts = B.enforcement_ok(mb.kernel_cmdline.raw)
        checks = {c.id: c for c in evaluate(mb, RuntimeState(**dict(B.cs.CLEAN_RUNTIME, **facts)), wk, ctx)}
        return checks["K-10"].status, checks["K-11"].status

    at = {label: next(e for e in tcg.parse(LOG018).by_pcr(8) if e.data.startswith(label.encode())) for label in ("grub_cmd: linux ", "kernel_cmdline: ")}
    said = {label: e.data.rstrip(b"\x00").decode().removeprefix(label) + " systemd.import_credentials=no" for label, e in at.items()}
    log = S.rewrite(LOG018, replace={at["grub_cmd: linux "].index: ipl8("linux " + said["grub_cmd: linux "]), at["kernel_cmdline: "].index: ipl8(said["kernel_cmdline: "], "kernel_cmdline: ")})
    assert k11(log) == (PASS, PASS)          # control: 0.1.8's protected line with 0.1.9's word that keeps credentials out (K-11 needs no measured-OS word, D-115 B1)
    assert k11(LOG018)[1] == FAIL            # 0.1.8's own line lets them in (KI-146)
    k10_status, k11_status = k11(with_initrd(log, f"newc:x:{P018}"))
    assert k10_status == FAIL and k11_status != PASS


# --- the rule itself ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("after,files,ok", [
    (["initrd /a.img"], 1, True),
    (["initrd (hd0,gpt3)/a.img (hd0,gpt3)/b.img"], 2, True),
    (["initrdefi /a.img"], 1, True),
    (["initrd16 /a.img"], 1, False),
    (["initrd /a.img"], 2, False),
    (["initrd newc:x:/a.img"], 1, False),
    (["initrd /a.img -x"], 2, False),
    (["initrd"], 0, False),
    ([], 1, False),
    ([None], 1, False),
    (["initrd /a.img", "echo"], 1, False),
    (["cat /a.img"], 1, False),
    (["initrd $x"], 1, False),
])
def test_initrd_command_problem(after, files, ok):
    assert (bootfiles.initrd_command_problem(after, files) == "") is ok
