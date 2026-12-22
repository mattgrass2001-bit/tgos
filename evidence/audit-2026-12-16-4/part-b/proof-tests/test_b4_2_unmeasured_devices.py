"""B4-2: K-10 accepts 'initrd' arguments on the `(proc)` and `(memdisk)` devices, which GRUB opens without measuring.

bootfiles.py (PLAIN_PATH_START, review RK-2) accepts any argument that starts with '/' or '(' because "PCR 9 binds what
was read". For two devices that is false: kern/verifiers.c grub_verifiers_open() (/tmp/grub-src/verifiers.c) returns the
file unverified, so the TPM verifier never sees it and nothing goes into PCR 9, when

    io->device->disk->dev->id == GRUB_DISK_DEVICE_MEMDISK_ID || ... == GRUB_DISK_DEVICE_PROCFS_ID

So `initrd (proc)/<file>` loads a file that no PCR records, and the command succeeds. On its own this changes no verdict
today: every release boots one file, and PCR 9 must then show the published digest after the kernel, which needs a
second reader of the published file that PCR 8 does not show (B4-1's menu/theme reader, reached here through GRUB's
command line: `linux ...`, `initrd (proc)/x`, Esc back to the menu, which loads the theme, then an entry without a
measured command). Whether Fedora's signed grubx64.efi has a memdisk, and which (proc) files it registers (cryptodisk's
`luks_script` in upstream), was not checked: THEORETICAL.

Correct behaviour asserted: an argument on a device whose files GRUB does not measure is refused like any other argument
that PCR 9 cannot bind.
"""
from __future__ import annotations

import pytest

import _common as C


@pytest.mark.parametrize("arg", ["(proc)/luks_script", "(memdisk)/initrd.img"])
def test_b4_2_an_initrd_argument_on_an_unmeasured_device_is_refused(arg):
    assert C.bootfiles.initrd_command_problem([f"initrd {arg}"], 1) != ""


def test_control_a_disk_path_is_accepted():
    assert C.bootfiles.initrd_command_problem(["initrd (hd0,gpt3)/boot/ostree/x/initramfs.img"], 1) == ""
