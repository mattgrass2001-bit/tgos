# A crash of the whole system while the PC is used (E-520, E-521)

For the version after 0.1.10. Decisions: [D-250](../../../docs/decisions.md#d-250) and [D-251](../../../docs/decisions.md#d-251).
Everything here is **VIRTUAL** or **UNIT**. No PC was crashed, and what real firmware does is not known ([KI-301](../../../docs/known-issues.md)).

## What was there before

Read in the base image (Bazzite 45.20261207, kernel 7.3.6) and run in QEMU with that kernel:

- After a healthy start `kernel.panic` is 0: a panic leaves the PC on the crash screen until somebody holds the power button.
- The kernel can keep the end of its log in the firmware (`efi_pstore`). It is built in and switched off (`CONFIG_EFI_VARS_PSTORE_DEFAULT_DISABLE=y`). Writing `N` to
  `/sys/module/efi_pstore/parameters/pstore_disable` switches it on in a running system.
- systemd-pstore is enabled in the base. It copies a dump and deletes it without waiting until the copy is on the disk.
- efivarfs shows a dump to every user of the PC (mode 0644).

## Small systems (E-520)

[lab/cloud/crash-lab.sh](../../../lab/cloud/crash-lab.sh): the base's kernel, systemd and firmware interface in QEMU without KVM, with TGOS's own programs and units, a stand-in
for greenboot's target, a btrfs disk, and no SELinux. The crash is the kernel's own SysRq function. The logs hold what each start said. They were made with commit `4ae342ac`, the
code after the review below.

| Case | Seen | Log |
|---|---|---|
| `loop`: three crashes in a row, each a few seconds after the health check | Each restarted the PC after 10 s, and each next start had one more report. In the fourth start nothing was armed (`kernel.panic` 0, store off). After an ordinary restart it was armed again. | [loop.log](small-systems/loop.log) |
| `shutdown`: a crash while an ordinary service stops at the shutdown | `kernel.panic` was 0 again, so the PC did not restart. The next start's report says "This PC crashed while it was shutting down", without a notice, and the start does not count towards the three. | [shutdown.log](small-systems/shutdown.log) |
| `full`: a crash, then a full disk | The next start kept the dump in the firmware and armed nothing. The start after there was room had the report. | [full.log](small-systems/full.log) |
| `busy`: no crash; the PC is switched off while 278 MB still wait for a disk that writes 100 MB/s | The note about the shutdown came in time. The next start has no report. | [busy.log](small-systems/busy.log) |
| `hang`: no crash; the program that looks for a crash never ends | Its time limit ended it, nothing was armed in that start, and the shutdown was noted all the same. The next start has no report. | [hang.log](small-systems/hang.log) |

With four of these systems and the unit tests at once on one machine, the program did not end within its 20 s in one start of `loop`. That start said "no: the crash of an earlier
start could not be read" and armed nothing, as D-250 wants it. The run in the table was made alone.

