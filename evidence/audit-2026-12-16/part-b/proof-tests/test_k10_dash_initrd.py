"""B-2: K-10's count rule does not count an `initrd` argument that starts with '-'.

measured._initrd_files() drops every argument of GRUB's `initrd` command that starts with '-', as if it were an
option. GRUB's `initrd` command (grub-core/loader/linux.c grub_initrd_init, called by every x86 `initrd`/`initrdefi`
loader; THEORETICAL: read from memory, not run, and Fedora's patched GRUB not checked) takes no options: it opens every
argument as a file, in order, and the TPM verifier measures each file into PCR 9 when it is opened. With
`initrd <published initrd> -x` GRUB opens and measures the published initrd, then fails to open `-x`, closes
everything and the `initrd` command fails. GRUB then prints the error, waits for a key and boots the kernel with no
initrd at all (the familiar "file not found ... Press any key to continue" followed by a boot without initramfs).

The measurements are then exactly those of the genuine boot (PCR 9: kernel, published initrd), PCR 8 holds the measured
command `initrd <path> -x`, and the policy counts one file, so K-10 passes while no code of the published initrd ran.
Same consequence as B-1, a different spelling.

Correct behaviour asserted: an `initrd` command with an argument that GRUB would treat as a further file (here one that
starts with '-') must not let K-10 pass.
"""
from __future__ import annotations

import _common as C

LOG = C.raw()
INITRD_CMD = C.find(LOG, lambda e: e.pcr == 8 and e.data.startswith(b"grub_cmd: initrd "))
PATH = C.ev(LOG, INITRD_CMD).data.rstrip(b"\x00").decode()[len("grub_cmd: initrd "):]


def _with_initrd_args(args: str) -> bytes:
    return C.S.rewrite(LOG, replace={INITRD_CMD: C.ipl8("initrd " + args)})


def test_control_a_second_plain_path_is_counted_and_fails_k10():
    """A second plain argument (which GRUB would also fail to open) is counted: 2 files != 1, K-10 fails."""
    checks, verdict, mb = C.local(_with_initrd_args(f"{PATH} /x"))
    assert mb.initrd_images == [PATH, "/x"]
    assert checks["K-10"].status == "fail"
    assert verdict["state"] != "met"


def test_dash_argument_after_the_published_initrd_must_not_pass_k10():
    checks, verdict, mb = C.local(_with_initrd_args(f"{PATH} -x"))
    assert mb.initrd_images == [PATH]          # the policy drops '-x' as if it were an option
    assert checks["K-10"].status != "pass", checks["K-10"].detail
    assert verdict["state"] != "met", verdict
