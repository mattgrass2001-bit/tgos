# E-543: the initrd starts what it measured, and nothing over it

**Level: VIRTUAL (developer build).** Known issue: [KI-314](../../../../docs/known-issues.md). Decision: [D-265](../../../../docs/decisions.md#d-265).

## The question

On a start in Protected Gaming Mode TGOS's initrd measures the image that names all system files, and check K-11 takes that for the system that starts. Is it? The files of a system that is mounted can be covered by another mount.

## What was found

By reading, first of all: an agent that reviewed [E-388](../published-0.1.9/README.md) looked for everything that the initrd takes from the PC's own disk.

- **`/etc/fstab`.** systemd's initrd reads this file from the system that it is about to start, for `/usr` and for lines with the option `x-initrd.mount`, and mounts what they ask for below `/sysroot` (`systemd-fstab-generator`, started again by `initrd-parse-etc.service`). TGOS's measurement
  was made by then, and looked at the mount of `/sysroot` alone.
- **ostree's hotfix.** `ostree admin unlock --hotfix` leaves a folder in the deployment, and `ostree-prepare-root` then lays an overlay over `/usr` at each start. Everything that root writes there stays.

Both need root once. Nobody was told anything wrong by it: K-11 is shown and not counted, and no published initrd was marked as one that it may believe.

Looked for and not found in 0.1.9's initrd: extension images (`systemd-sysext`, `systemd-confext`), and another reader of the deployment's `/etc`.

## Seen

| What | Level | How |
|---|---|---|
| The published 0.1.9's initrd starts another `/usr` because a line of `/etc/fstab` asks for it. With one more file in the same initrd, `tgos-own-mounts.conf`, it starts the right one | VIRTUAL, a small VM | QEMU without KVM, the kernel of 0.1.10's base, a disk of 64 MB made for it, without ostree and without a TPM: [before](small-vm-published-0.1.9.txt), [after](small-vm-with-the-setting.txt) |
| The script measures `unpinned:mounted-over` for each place below `/sysroot` that ostree does not mount, and for a second or no mount of the disk; mounts in `/etc`, `/var` and `/boot` change nothing | UNIT | `tests/test_pin_initrd_scripts.py`, with the mount table of a real initrd ([E-231](../../../pinning/E-231/a/initrd-at-pre-switch-root.txt)) |
| The image build stops when the finished initrd's systemd would read something else for the setting | UNIT | `tests/test_initramfs_contents.py` |
| A whole PC, with a line in `/etc/fstab` and with a hotfix | VIRTUAL: 7 of 7 checks with a developer build that has the repair ([output](vm/this-build.txt)); the published 0.1.9 fails 2 of them ([output](vm/published-0.1.9.txt)) | the VM case `what-is-mounted-over-the-measured-system` |

## What this does not show

- A real PC.
- What root mounts over the system after it has started. K-11 says what was started, and nothing about later.
- A PC whose `/etc/fstab` has a line with `x-initrd.mount` for `/var`. The running system mounts it now, as it does without the option; in the lab VM of 0.1.9 whose console is kept it did so already ([console](../../../M5/0.1.9/p04-alone/phases/protected/serial-console.txt)).

## Review

The gap was found by the reviewer of [E-388](../published-0.1.9/README.md), who did not write that change. The repair itself has had no independent review: the one that was started on 2026-12-23 was stopped by a filter of the model before it gave a result. Until somebody who did not write it has read it, it counts as tested and not as reviewed.
