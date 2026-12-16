"""RA4-4: test gaps in tests/test_audit4_boot.py (wip/audit4-fixes 5691277). These PASS on 5691277. Under each of two
planted faults that all of the branch's K-10 tests survive (tests/test_audit4_boot.py, test_k10_initrd_command.py,
test_boot_files.py: 125 passed), one of them FAILS:
- "disk-only": the same-device rule compares only the disk name, so `(hd0,gpt5)/x` passes for a kernel on `(hd0,gpt3)`.
- "refuse-no-device": the rule also refuses a kernel and an initrd that are both named on $root (`/boot/...`).
No reader is known today that the first fault would let through: GRUB's filesystem autoload would open
`$prefix/x86_64-efi/<fs>.mod` inside the `initrd` command for a partition with an unknown filesystem, but Fedora 45's
kern/dl.c grub_dl_load_file() returns before grub_file_open() when Secure Boot is enabled. So these only pin the rule
as written. On 5d3df91 they fail (no `kernel_image` parameter)."""
from __future__ import annotations

import pytest

import test_audit4_boot as T
from tgos.policy import bootfiles

KERNEL = "(hd0,gpt3)/boot/ostree/x/vmlinuz"


@pytest.mark.parametrize("arg", ["(hd0,gpt5)/x", "(hd0)/x", "(hd0,gpt3,msdos1)/x", "(hd0,gpt30)/x"])
def test_gap_another_partition_of_the_kernels_disk_is_refused(arg):
    assert bootfiles.initrd_command_problem([f"initrd {arg}"], 1, kernel_image=KERNEL) != ""


def test_gap_k10_refuses_an_initrd_on_another_partition_of_the_kernels_disk():
    other = T.PUBLISHED.replace("(hd0,gpt3)", "(hd0,gpt5)", 1)
    checks, verdict, _ = T.local(T.S.rewrite(T.LOG, replace={T.INITRD_CMD: T.ipl8("initrd " + other)}))
    assert checks["K-10"].status == "fail" and verdict["state"] != "met", checks["K-10"].detail


def test_gap_both_root_relative_is_accepted():
    """Control for a fault that refuses every name without a device: a kernel and an initrd both on $root."""
    assert bootfiles.initrd_command_problem(["initrd /boot/ostree/x/initramfs.img"], 1,
                                            kernel_image="/boot/ostree/x/vmlinuz") == ""
