#!/usr/bin/env python3
"""The two steps of the image build's gate for the list of boot files (image/build/build.sh, section 8b), run on an unpacked tree
with a kernel that the list does not hold, once without and once with a file that names the kernel (D-572):
    python3 -I -B gate-with-a-named-kernel.py CHECKOUT ROOT IMAGE BASE_KERNELS

CHECKOUT is this repository, ROOT a tree with usr/lib/modules/VERSION/{vmlinuz,config,initramfs.img}, IMAGE `tgos` or `tgos-nvidia`,
BASE_KERNELS a file of the form tgos-base-kernels/1. Prints what the first step would add to the image's own copy of the list, and
what the second step finds. Changes nothing."""
import hashlib
import sys
from pathlib import Path

checkout, root, image, beside = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
sys.path.insert(0, str(checkout / "src"))
from tgos.policy.bootfiles import BootFilesList, _entry, check_image_root, load_base_kernels, own_initramfs_entries  # noqa: E402

path = checkout / "data/reference/boot-files.json"
listed = BootFilesList.load(path)
print(f"list: data/reference/boot-files.json, {len(listed)} entries, SHA-256 {hashlib.sha256(path.read_bytes()).hexdigest()}, skipped {listed.skipped}")
kernels, problems = load_base_kernels(beside)
print(f"beside it: {len(kernels)} kernel(s) of a base, problems {problems}: " + ", ".join(f"{k.image} {k.kernel_version}" for k in kernels))
for words, named in (("without the name", ()), ("with the name", kernels)):
    new = own_initramfs_entries(root, image, listed, "the base", "0.9.0", base_kernels=named)
    print(f"-- {words}")
    for e in new:
        print(f"step 1, own entry for {image}: kernel {e['kernel_version']}, vmlinuz {e['vmlinuz_sha256']}, releases {e['releases']}, "
              f"records_state {e['records_state']}")
    if not new:
        print(f"step 1, own entry for {image}: none")
    print(f"step 2: {check_image_root(root, image, BootFilesList(listed.entries + [_entry(e) for e in new], 'the list'))}")
