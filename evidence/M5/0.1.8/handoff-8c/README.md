# HANDOFF-0.1.8 step 8 (c): the 7.3.6 kernel and the user space of the built image (2026-12-15)

In the container lab on the development PC, on the images of the release run of efe0650 ([release-run.log](../release-run.log)).
These are file checks on the images; nothing here booted. UNIT level, from the real files of the built images.

## The kernels in the lab

[stage-kernels.sh](stage-kernels.sh) copies `vmlinuz`, `System.map` and `config` of each image's kernel to
`/srv/tgos-lab/kernels/KVER/` and takes `vmlinux` out of `vmlinuz` (the first zstd stream whose content is an ELF file, as the
kernel's `scripts/extract-vmlinux` does). The images were only mounted, read-only. The old lab's copies were lost with its disk
([lab-rebuild-0.1.7](../lab-rebuild-0.1.7/README.md)).

| Kernel | From | Result |
|---|---|---|
| 7.3.6-ogc4.1.fc45.x86_64 | `localhost/tgos:0.1.8` (`4e916cef0426`), the desktop image of the release run | all four SHA-256 sums equal those in [the kernel part's table](../../../fixes/real-pc/kernel/README.md#kernels-compared-sha-256-virtual-lab-copies) |
| 7.3.5-ogc3.1.fc45.x86_64 | the lab's rebuild of 0.1.7 (`fc214f51e497`) | the same |

Record: [stage-kernels.txt](stage-kernels.txt). The `vmlinux` that the kernel part used came out of `vmlinuz` in a way that was not
written down; this way gives the same file.

## The early-words test now runs for 7.3.6

`tests/test_round4c.py::test_cover_early_words_fixture_matches_the_kernel` skips a kernel that is not in `/srv/tgos-lab/kernels`.
With both kernels there it ran for both fixtures, and both passed: the stored lists are exactly what
`evidence/fixes/round4c/engineer/early_words_in_kernel.py` reads from each kernel now. Record:
[early-words-test.txt](early-words-test.txt) (4 passed: the two early-words fixtures and the two user-space-key fixtures).

## The user space's command-line keys, read from the built image

The fixture `tests/fixtures/kernel/userspace-keys-tgos-0.1.8.tsv` was derived (the 0.1.1 list plus the systemd 262.1 to 262.2
change); its header says that a run against the built 0.1.8 image was still to do. That run:
[userspace_keys-0.1.8.sh](userspace_keys-0.1.8.sh) (the round 4c script `evidence/fixes/round4c/engineer/userspace_keys.sh` with
the image `localhost/tgos:0.1.8` in place of `localhost/tgos:dev2`; it runs next to that folder's `userspace_keys_in_image.py`), read-only
container without network. Output: [userspace-keys-of-the-built-image.txt](userspace-keys-of-the-built-image.txt) (systemd 262.2-1,
dracut 111-5, ostree 2026.4-1, bootc 1.17.1-1).

- **Keys:** 263 in the built image, 263 in the fixture, the same set. Against the 0.1.1 run the one new key is
  `virtio_mmio.device`, as the kernel part found.
- **Readers (the fixture's third column):** the same for 262 keys, except that the fixture names the shared library
  `libsystemd-shared-262.1-1.fc45.so` where the image has `262.2-1` (carried over from the 0.1.1 list). For `virtio_mmio.device` the
  image shows only `systemd` as reader, the fixture also names the shared library and the kernel's `virtio_mmio` module. Neither
  changes a decision: the decisions are per key.

## Still open in (c)

The 7.3.6 boot vectors (the counterpart of `tests/vectors/tgos-dev-protected` and `-general`, captured with
`lab/guest/capture-vectors.sh` from a booted 0.1.8 system) are to be captured from the images of the final release run.
