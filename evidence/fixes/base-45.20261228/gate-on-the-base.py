#!/usr/bin/env python3
"""The two steps of the image build's gate for the list of boot files (image/build/build.sh, section 8b), run on an unpacked image
without a build:  python3 -I -B gate-on-the-base.py CHECKOUT ROOT IMAGE

CHECKOUT is this repository, ROOT the unpacked image (tools/unpack-base.py), IMAGE `tgos` or `tgos-nvidia`. Prints what the first step
would add to the image's own copy of the list, and what the second step finds before and after that. Changes nothing."""
import hashlib
import sys
from pathlib import Path

checkout, root, image = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(checkout / "src"))
from tgos.policy.bootfiles import BootFilesList, _entry, check_image_root, own_initramfs_entries  # noqa: E402

path = checkout / "data/reference/boot-files.json"
listed = BootFilesList.load(path)
print(f"list: data/reference/boot-files.json, {len(listed)} entries, SHA-256 {hashlib.sha256(path.read_bytes()).hexdigest()}, skipped {listed.skipped}")
new = own_initramfs_entries(root, image, listed, "the base", "0.9.0")
for e in new:
    print(f"step 1, own entry for {image}: kernel {e['kernel_version']}, initramfs {e['initrd'][0]['sha256']}, releases {e['releases']}, "
          f"records_state {e['records_state']}")
if not new:
    print(f"step 1, own entry for {image}: none")
print(f"step 2 without the own entry: {check_image_root(root, image, listed)}")
print(f"step 2 with the own entry: {check_image_root(root, image, BootFilesList(listed.entries + [_entry(e) for e in new], 'with the own entry'))}")
