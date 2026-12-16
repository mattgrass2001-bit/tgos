"""B-1: K-10 accepts the published initrd given to GRUB as a `newc:NAME:PATH` component.

GRUB's `initrd` command (grub-core/loader/linux.c grub_initrd_init, THEORETICAL: read from memory, not run) treats an
argument `newc:NAME:PATH` as "put the file PATH into a new cpio archive under the name NAME": GRUB writes a newc header
for NAME and then the file's bytes. GRUB still opens PATH, so it measures PATH's SHA-256 into PCR 9, and the measured
`initrd` command in PCR 8 names one file. measured._initrd_files() strips `newc:NAME:` and counts PATH, so K-10's PCR 9
rule and its RB-5 count rule (the files in PCR 9 were all given to the kernel AS ITS INITRD) both pass.

But the kernel then unpacks a cpio that holds one regular file NAME whose contents are the published initramfs (still
compressed, never unpacked). The published initrd's /init never runs: with no /init, the kernel mounts root= itself
(init/main.c kernel_init_freeable -> prepare_namespace) and starts /sbin/init from it (THEORETICAL). So K-10 says "the
initrd of tgos 0.1.8" for a boot on which no code of that initrd ran, and K-11's premise ("K-10 matched an initrd that
measures the deployment from the start", D-121) no longer holds.

Correct behaviour asserted: an `initrd` component with the `newc:` prefix (a file that is not given to the kernel as an
initramfs of its own) must not let K-10 pass.
"""
from __future__ import annotations

import _common as C
from tgos.eventlog import tcg

LOG = C.raw()
INITRD_CMD = C.find(LOG, lambda e: e.pcr == 8 and e.data.startswith(b"grub_cmd: initrd "))
PATH = C.ev(LOG, INITRD_CMD).data.rstrip(b"\x00").decode()[len("grub_cmd: initrd "):]


def _with_initrd_args(args: str) -> bytes:
    return C.S.rewrite(LOG, replace={INITRD_CMD: C.ipl8("initrd " + args)})


def test_control_genuine_018_protected_boot_passes_k10_and_is_met():
    checks, verdict, mb = C.local(LOG)
    assert checks["K-10"].status == "pass", checks["K-10"].detail
    assert verdict["state"] == "met"
    assert mb.initrd_images == [PATH]


def test_control_a_second_initrd_file_fails_k10():
    """The existing rule: a second cpio after the published one (an initrd that overrides files) fails."""
    other = C.S.tcg_event(9, tcg.EV_IPL, b"(hd0,gpt3)/evil.img\x00", b"an initrd built on this PC")
    log = C.S.rewrite(_with_initrd_args(f"{PATH} (hd0,gpt3)/evil.img"), insert_before={})
    log = log + other     # GRUB measures the second file right after the first (the last PCR 9 event)
    checks, verdict, _ = C.local(log)
    assert checks["K-10"].status == "fail"


def test_newc_wrapped_published_initrd_must_not_pass_k10():
    log = _with_initrd_args(f"newc:x:{PATH}")
    checks, verdict, mb = C.local(log)
    assert mb.initrd_images == [PATH]          # the policy reads the newc component as the plain file
    # The kernel does not get the published initramfs as its initrd: it gets a cpio holding one file named 'x'.
    assert checks["K-10"].status != "pass", checks["K-10"].detail
    assert verdict["state"] != "met", verdict


def test_newc_wrapped_published_initrd_through_the_real_verifier(tmp_path_factory):
    """Same boot, honest and sealed (the TPM holds the replay of this log, IMA's boot_aggregate seals it), appraised by
    the real Verifier with a virtual-TPM anchor: the result must not be met_on_virtual_tpm with K-10 pass."""
    import test_bootpath_r4 as R
    from tgos.tpm import ekcert
    from tgos.verifier.service import Verifier
    work = tmp_path_factory.mktemp("newc")
    tpm = C.S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    vfy = (tpm, Verifier(trust, C.S.WK, work / "state"))
    good = R.honest(vfy, C.V018, LOG)
    assert C.S.by_id(good)["K-10"]["status"] == "pass"            # control, same harness
    res = R.honest(vfy, C.V018, _with_initrd_args(f"newc:x:{PATH}"))
    k10 = C.S.by_id(res)["K-10"]
    assert k10["status"] != "pass", k10["detail"]
    assert R.verdict(res)["state"] == "not_met", R.verdict(res)


# --- the consequence for K-11 (D-121): its premise is "K-10 matched an initrd that measures the deployment from the start"
def _k11_setup():
    """A WellKnownKeys whose boot-files list marks 0.1.8's initrd as pinning the deployment (what a release with D-115's
    module will carry) and whose deployments list names one composefs digest, and the PCR 11 sequence that the
    attacker's own PID 1 extends when the published initrd never ran."""
    import dataclasses
    import hashlib
    from tgos.eventlog.systemd_log import Pcr11Log, Pcr11Record
    from tgos.policy import bootfiles, deployment
    from tgos.policy.wellknown import WellKnownKeys
    wk = WellKnownKeys.load()
    lst = bootfiles.BootFilesList.load(bootfiles.DEFAULT_BOOT_FILES)
    wk.bootfiles = bootfiles.BootFilesList([dataclasses.replace(e, pins_deployment=True) for e in lst.entries], "test")
    cfs = hashlib.sha256(b"a published deployment's .ostree.cfs").hexdigest()
    wk.deployments = deployment.DeploymentList([deployment.Deployment("tgos", cfs, ("0.1.9",))], "test")
    words = ["enter-initrd", f"tgos-deployment:composefs-verity:cfs-sha256:{cfs}", "leave-initrd", "sysinit", "ready"]
    value = bytes(32)
    recs = []
    for w in words:
        d = hashlib.sha256(w.encode()).hexdigest()
        value = hashlib.sha256(value + bytes.fromhex(d)).digest()
        recs.append(Pcr11Record(d, w))
    return wk, value, Pcr11Log(tuple(recs))


def _measured_os_line(log: bytes) -> bytes:
    """The protected line with systemd.tpm2_measured_os=1 (K-11 needs it), in GRUB's 'linux' command and kernel_cmdline."""
    lin = C.find(log, lambda e: e.pcr == 8 and e.data.startswith(b"grub_cmd: linux "))
    kcl = C.find(log, lambda e: e.pcr == 8 and e.data.startswith(b"kernel_cmdline: "))
    lbody = C.ev(log, lin).data.rstrip(b"\x00").decode()[len("grub_cmd: "):] + " systemd.tpm2_measured_os=1"
    kbody = C.ev(log, kcl).data.rstrip(b"\x00").decode()[len("kernel_cmdline: "):] + " systemd.tpm2_measured_os=1"
    return C.S.rewrite(log, replace={lin: C.ipl8(lbody), kcl: C.ipl8(kbody, "kernel_cmdline: ")})


def test_control_k11_passes_when_the_pinning_initrd_is_given_as_the_initrd():
    wk, pcr11, p11log = _k11_setup()
    checks, _, _ = C.local(_measured_os_line(LOG), wk=wk, pcr11=pcr11, pcr11_log=p11log)
    assert checks["K-10"].status == "pass"
    assert checks["K-11"].status == "pass", checks["K-11"].detail


def test_k11_must_not_pass_when_the_pinning_initrd_was_only_wrapped_as_a_file():
    """With `newc:x:PATH` no code of the pinning initrd runs: PCR 11 is zero when the attacker's PID 1 starts, and it
    extends the whole expected sequence itself (the case D-121 and RV40-1 exclude by requiring K-10's match)."""
    wk, pcr11, p11log = _k11_setup()
    log = _measured_os_line(C.S.rewrite(LOG, replace={INITRD_CMD: C.ipl8(f"initrd newc:x:{PATH}")}))
    checks, _, _ = C.local(log, wk=wk, pcr11=pcr11, pcr11_log=p11log)
    assert checks["K-11"].status != "pass", checks["K-11"].detail
