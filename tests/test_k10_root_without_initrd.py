"""KI-150 (E-253, D-125): K-10 passed for a boot whose kernel GRUB started without the published initrd, through a third
unmeasured reader in GRUB, and the kernel could then run a program of the owner's choice. UNIT on the policy's side; the
GRUB and kernel behaviour is read in the sources named below (THEORETICAL: not run on any GRUB or kernel).

The third reader (a search of Fedora 45's signed GRUB, rhboot/grub2 branch fedora-45 at 4f81722a, after KI-149):
GRUB's `for` loop assigns its variable without measuring anything. grub-core/script/execute.c
grub_script_execute_cmdfor() calls grub_script_env_set() for each word; only grub_script_execute_cmdline() calls
grub_verify_string(). Setting a variable runs its write hook (kern/env.c grub_env_set()). Four hooks open files:
`prefix` (normal/main.c read_lists_hook(): $prefix/x86_64-efi/command.lst, fs.lst, crypto.lst, terminal.lst, then
gettext's $prefix/locale/$lang.mo), `lang`, `locale_dir` and `secondary_locale_dir` (gettext/gettext.c: <dir>/<lang>.mo,
.mo.gz, .gmo). GRUB's TPM verifier measures every file it opens into PCR 9 (commands/tpm.c grub_tpm_verify_init() sets
no skip flag; kern/efi/sb.c lets module lists and catalogs through to it). So the published initrd's bytes, saved as
<dir>/x86_64-efi/command.lst, reach PCR 9 with no command in PCR 8, in normal mode, with the text console: neither of
D-124's words (`gfxterm`, `normal_exit`) is needed. An entry such as

    linux <the published kernel> <the protected command line>
    initrd <the published initrd's directory>/missing.img      (fails: opens nothing, measures nothing)
    for prefix in <dir>; do for x in; do true; done; done   (no command line runs; returns 0)

returns 0, so normal/menu.c boots the loaded kernel through the unmeasured `boot`, with no initrd. PCR 8 after the
kernel's command line holds exactly one `initrd` command naming one file on the kernel's device; PCR 9 holds the
published kernel and, after it, exactly the published initrd's digest. K-10 passed.

What the kernel then does is what decides the risk, and that does not depend on how GRUB was led there:
- With `root=UUID=...` (TGOS's entries) the kernel cannot mount its root file system without user space: Linux 7.3
  block/early-lookup.c early_lookup_bdev() knows PARTUUID=, PARTLABEL=, /dev/<name> and device numbers, and
  init/do_mounts.c parse_root_device() /dev/nfs, /dev/cifs, /dev/ram, mtd and ubi; "UUID=..." is none of them, so
  mount_root() fails and the kernel panics before any program runs. Nothing is left to answer a challenge.
- With `root=PARTUUID=<root partition>` (or /dev/nvme0n1p3, ...) the kernel mounts the file system itself and runs its
  /sbin/init, a program of the owner's choice, with PCRs that K-10 accepted. K-6 did not judge root=.
- `rootfstype=` naming a file system without a device (tmpfs, virtiofs, 9p, nfs) makes mount_root() try it with the
  root= text as its source (mount_nodev_root()).
- On x86 the kernel takes its initrd from physical memory named by `initrd=ADDR,SIZE` or `initrdmem=ADDR,SIZE` when the
  boot loader passed none (arch/x86/kernel/setup.c get_ramdisk_image(), init/do_mounts_initrd.c): a buffer that GRUB
  read before `linux` (measured then, but K-10 reads PCR 9 only after the kernel). K-6 did not count these words (the
  boot-files review suggested it, RB-5).

Fix (D-125): K-10 fails unless the measured command line names its root only as `root=UUID=` or `root=LABEL=` (every
occurrence), `rootfstype=` names only btrfs, xfs or ext4, and neither `initrd=` nor `initrdmem=` is given. Then a kernel
that GRUB starts without its initrd stops before user space, whichever GRUB path started it (KI-147's RK-3 and RA4-3,
KI-149, this one, and any not yet found). The for-loop log with TGOS's own `root=UUID=` still passes K-10; no quote can
come from that boot (test_residual_...).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import test_ima_seal as S
from test_audit4_boot import (INITRD_CMD, KCMD, LINUX, LOAD_VIDEO, LOG, PUBLISHED, V018, event_text, ipl8, local,
                              pcr9_relabel)
from test_bootpath_r4 import honest, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from test_bootpath_r4 import verdict as verdict_of
from tgos.eventlog import tcg
from tgos.policy import bootfiles, measured
from tgos.policy import cmdline as kcmd

DIR = PUBLISHED.rsplit("/", 1)[0]
MISSING = DIR + "/missing.img"                      # on the kernel's device; nothing there, so `initrd` fails
LISTS = DIR + "/x"                                  # x86_64-efi/command.lst there: the published initrd
ROOT_UUID = re.search(r"root=UUID=\S+", event_text(KCMD, "kernel_cmdline: ")).group(0)
ENTRY = ("menuentry TGOS --id tgos-protected {\n\tlinux ...\n\tinitrd " + MISSING
         + f"\n\tfor prefix in {LISTS}; do for x in; do true; done; done\n}}")


def kernel_line(root: str | None = ROOT_UUID, extra: str = "") -> tuple[str, str]:
    """The genuine `linux` command and kernel command line, with root= replaced (None: removed) and words added."""
    linux_b, kcmd_b = event_text(LINUX, "grub_cmd: "), event_text(KCMD, "kernel_cmdline: ")
    out = []
    for s in (linux_b, kcmd_b):
        s = s.replace(ROOT_UUID, root, 1) if root is not None else s.replace(" " + ROOT_UUID, "", 1)
        out.append(f"{s} {extra}".rstrip())
    return out[0], out[1]


def boot(root: str | None = ROOT_UUID, extra: str = "", for_loop: bool = True, label: str | None = None) -> bytes:
    """The measured log of a 0.1.8 protected boot with another command line; with `for_loop`, the boot of the module
    docstring (a failing `initrd`, the published initrd read through the `prefix` hook). `label`: PCR 9's file name for
    the last record (not digest-bound; default: what GRUB writes, the command.lst path)."""
    linux_b, kcmd_b = kernel_line(root, extra)
    replace = {LINUX: ipl8(linux_b), KCMD: ipl8(kcmd_b, prefix="kernel_cmdline: ")}
    insert = {}
    if for_loop:
        replace[INITRD_CMD] = ipl8("initrd " + MISSING)
        insert = {LOAD_VIDEO: ipl8(ENTRY)}
    log = S.rewrite(LOG, insert_before=insert, replace=replace)
    if for_loop:
        log = pcr9_relabel(log, tcg.parse(log).by_pcr(9)[-1].index, label or LISTS + "/x86_64-efi/command.lst")
    return log


KERNEL_MOUNTS = {                                   # root= forms the kernel resolves itself (Linux 7.3)
    "partuuid": "PARTUUID=4f68bce3-e8cd-4db1-96e7-fbcaf984b709",
    "partuuid-offset": "PARTUUID=4f68bce3-e8cd-4db1-96e7-fbcaf984b709/PARTNROFF=1",
    "partlabel": "PARTLABEL=root",
    "dev-name": "/dev/nvme0n1p3",
    "dev-disk-by": "/dev/disk/by-partuuid/4f68bce3-e8cd-4db1-96e7-fbcaf984b709",
    "major-minor": "259:3",
    "hex-devnum": "10303",
    "nfs": "/dev/nfs",
    "cifs": "/dev/cifs",
    "ram": "/dev/ram",
    "mtd": "mtd0",
    "ubi": "ubi0:rootfs",
    "empty": "",
}


# --- controls ---------------------------------------------------------------------------------------------------------
def test_control_the_genuine_boot_passes_k10():
    checks, verdict, mb = local(LOG)
    assert checks["K-10"].status == "pass" and verdict["state"] == "met", (checks["K-10"].detail, verdict)
    assert mb.kernel_cmdline.all("root") == [ROOT_UUID[len("root="):]]


def test_control_the_attack_log_has_k10s_shape_and_names_no_unmeasured_path():
    """Only the `initrd` argument and commands before `linux` differ from the genuine boot; PCR 9 after the kernel holds
    the published initrd's digest; no PCR 8 word of D-124."""
    mb_g = local(LOG)[2]
    for root in (ROOT_UUID, "root=" + KERNEL_MOUNTS["partuuid"]):
        mb = local(boot(root))[2]
        assert mb.after_kernel_commands == ["initrd " + MISSING], root
        assert [d for _, d in mb.pcr9_digests][-2:] == [d for _, d in mb_g.pcr9_digests][-2:], root
        assert mb.unmeasured_paths == [] and mb.kernel_loads == 1, root


@pytest.mark.parametrize("cmd", ["root=LABEL=fedora", "rootfstype=btrfs", "rootfstype=xfs,ext4",
                                 "-- root=/dev/nvme0n1p3", "-- initrdmem=0x10000000,0x4000000",
                                 "rd.root=/dev/nvme0n1p3", "noinitrd"])
def test_control_command_lines_that_need_the_initrd_pass_k10(cmd):
    """root=LABEL= needs user space too; block file systems need a device; words after `--` are init's, not the
    kernel's; other words are K-6's concern. On the genuine boot (the `initrd` command loaded the published file)."""
    root = ROOT_UUID
    if cmd.startswith("root="):
        root, cmd = cmd, ""
    checks, _, mb = local(boot(root, cmd, for_loop=False))
    assert checks["K-10"].status == "pass", (cmd, checks["K-10"].detail)


# --- the finding (fail on 750f390) ----------------------------------------------------------------------------------
@pytest.mark.parametrize("form", list(KERNEL_MOUNTS))
def test_ki150_for_loop_boot_with_a_root_the_kernel_mounts_must_not_pass_k10(form):
    checks, verdict, _ = local(boot("root=" + KERNEL_MOUNTS[form]))
    assert checks["K-10"].status != "pass", (form, checks["K-10"].detail)
    assert verdict["state"] != "met", (form, verdict)


@pytest.mark.parametrize("label", [None, MISSING])
def test_ki150_both_labels_must_not_pass_k10(label):
    """GRUB's own log (the label names command.lst) and a log relabelled by the owner's attester (the label names the
    `initrd` argument): the label is not digest-bound and K-10 does not read it."""
    checks, _, _ = local(boot("root=" + KERNEL_MOUNTS["partuuid"], label=label))
    assert checks["K-10"].status != "pass", checks["K-10"].detail


def test_ki150_no_root_word_must_not_pass_k10():
    checks, _, _ = local(boot(None))
    assert checks["K-10"].status != "pass", checks["K-10"].detail


@pytest.mark.parametrize("extra", ["root=/dev/nvme0n1p3", "root=PARTLABEL=root"])
def test_ki150_a_later_root_word_wins_in_the_kernel_and_must_not_pass_k10(extra):
    """init/do_mounts.c root_dev_setup() copies each root= over the last; the kernel's next_arg() removes quotes."""
    checks, _, _ = local(boot(ROOT_UUID, extra))
    assert checks["K-10"].status != "pass", (extra, checks["K-10"].detail)


@pytest.mark.parametrize("fstype", ["tmpfs", "ramfs", "virtiofs", "9p", "nfs", "btrfs,tmpfs", ""])
def test_ki150_rootfstype_without_a_device_must_not_pass_k10(fstype):
    checks, _, _ = local(boot(ROOT_UUID, f"rootfstype={fstype}"))
    assert checks["K-10"].status != "pass", (fstype, checks["K-10"].detail)


@pytest.mark.parametrize("word", ["initrdmem=0x10000000,0x4000000", "initrd=0x10000000,64M", "initrdmem=256M,64M"])
def test_ki150_an_initrd_in_physical_memory_must_not_pass_k10(word):
    """With TGOS's root=UUID= the owner's initrd from memory mounts the real root: only the word itself shows it."""
    checks, verdict, _ = local(boot(ROOT_UUID, word))
    assert checks["K-10"].status != "pass", (word, checks["K-10"].detail)
    assert verdict["state"] != "met", (word, verdict)


@pytest.mark.parametrize("word", ["initrdmem=0x10000000,0x4000000", "root=/dev/nvme0n1p3"])
def test_ki150_even_with_the_published_initrd_loaded_the_words_fail_k10(word):
    """The rule does not depend on finding the GRUB path: the genuine boot with these words fails as well."""
    root = word if word.startswith("root=") else ROOT_UUID
    checks, _, _ = local(boot(root, "" if word.startswith("root=") else word, for_loop=False))
    assert checks["K-10"].status != "pass", (word, checks["K-10"].detail)


def test_ki150_through_the_real_verifier(vfy):  # noqa: F811
    good = honest(vfy, V018, LOG)
    assert S.by_id(good)["K-10"]["status"] == "pass"                                   # control
    res = honest(vfy, V018, boot("root=" + KERNEL_MOUNTS["partuuid"], label=MISSING))
    assert S.by_id(res)["K-10"]["status"] != "pass", S.by_id(res)["K-10"]["detail"]
    assert verdict_of(res)["state"] not in ("met", "met_on_virtual_tpm"), verdict_of(res)


# --- the rule itself --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("line,ok", [
    ("root=UUID=0123 rw", True), ("root=LABEL=x", True), ("root=UUID=a root=UUID=b", True),
    ("root=UUID=a rootfstype=btrfs", True), ("root=UUID=a -- root=/dev/sda3 initrd=0x1,0x2", True),
    ("root=UUID=a root-=x", True),
    ("root=uuid=0123", False), ("root=PARTUUID=0123", False), ("rw", False), ("root", False),
    ("root=UUID=a root=/dev/sda3", False), ('root=UUID=a "root=/dev/sda3"', False), ("root=/dev/sda3 root=UUID=a", False),
    ("root=UUID=a rootfstype=", False), ("root=UUID=a rootfstype=tmpfs", False),
    ("root=UUID=a initrd", False), ("root=UUID=a initrdmem=1,2", False), ("root=UUID=a initrd=\\EFI\\x.img", False),
])
def test_rule_initrd_bypass_problems(line, ok):
    probs = bootfiles.initrd_bypass_problems(kcmd.parse(line, strip_image=False))
    assert (probs == []) == ok, (line, probs)


def test_a_grub_boot_without_a_known_command_line_does_not_pass():
    """Review RK5-2: the rule cannot be skipped by leaving the command line out."""
    mb = local(LOG)[2]
    from tgos.policy.wellknown import WellKnownKeys
    wk = WellKnownKeys.load()
    path = measured.tgos_boot_path(mb, wk.shims, measured.grub_allowlist_for(wk))
    args = (mb.pcr9_digests, path.kernel.sha256, bootfiles.boot_files_for(wk), list(mb.after_kernel_commands),
            list(mb.unmeasured_paths), mb.kernel_image)
    assert bootfiles.boot_files_finding(*args, kernel_cmdline=mb.kernel_cmdline).ok                     # control
    f = bootfiles.boot_files_finding(*args)
    assert not f.ok and "command line is not known" in f.problems[0], f.problems


def test_residual_for_loop_boot_with_tgos_root_still_passes_k10():
    """What K-10 cannot see (KI-150): GRUB started the kernel without an initrd. With root=UUID= that kernel stops at
    "VFS: Unable to mount root fs" before any program runs, so no quote of this boot exists. If this starts to fail,
    the policy learned something new about the boot: then update KI-150."""
    checks, _, _ = local(boot(ROOT_UUID))
    assert checks["K-10"].status == "pass", checks["K-10"].detail


def test_the_genuine_vectors_name_a_root_only_the_initrd_mounts():
    """Every recorded boot that K-10 judges (tgos.mode=protected) passes the rule: no false failure on TGOS's own
    lines."""
    seen = 0
    for d in sorted((Path(__file__).resolve().parent / "vectors").iterdir()):
        f = d / "eventlog.bin"
        if not f.is_file():
            continue
        mb = measured.interpret(tcg.parse(f.read_bytes()))
        if mb.kernel_cmdline is None or not mb.kernel_cmdline.protected:
            continue
        seen += 1
        assert bootfiles.initrd_bypass_problems(mb.kernel_cmdline) == [], d.name
    assert seen >= 2
