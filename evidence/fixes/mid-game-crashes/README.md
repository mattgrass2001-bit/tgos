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
for greenboot's target, a btrfs disk, and no SELinux. The crash is the kernel's own SysRq function. The logs hold what each start said.

| Case | Seen | Log |
|---|---|---|
| Three crashes in a row, each a few seconds after the health check | Each restarted the PC after 10 s, and each next start had one more report. In the fourth start nothing was armed (`kernel.panic` 0, store off). After an ordinary restart it was armed again. | [loop.log](small-systems/loop.log) |
| A crash while the PC shuts down | `kernel.panic` was 0 again, so the PC stayed off the way. The next start's report says "This PC crashed while it was shutting down". | [shutdown.log](small-systems/shutdown.log) |
| A crash with a full disk | The next start kept the dump in the firmware and armed nothing. The start after there was room had the report. | [full.log](small-systems/full.log) |
