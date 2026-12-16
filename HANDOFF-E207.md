# Hand-off: E-207 (PR 123's drop-in for grub-boot-success.service in a lab VM), paused on 2026-12-16 at 03:43 UTC

Paused because the owner needed the PC. Nothing here is a finished record yet.

**Done (VIRTUAL, lab VM `tgos-dev` from the snapshot `m6-protected-0.1.8`):**
- Image `localhost/tgos:pr123-587ee61` built from PR 123's head 587ee61 (not merged) ([e207-build.log](evidence/fixes/boot-success-timer/vm-e207/e207-build.log)); the control is `localhost/tgos:dev-bca03ec`. `localhost/tgos:dev` is the e4595a8 build again (also tagged `dev-e4595a8`).
- The script was reviewed before its first run ([review-script.md](evidence/fixes/boot-success-timer/vm-e207/review-script.md)).
- **Run 1** ([e207-run1.log](evidence/fixes/boot-success-timer/vm-e207/e207-run1.log), [e207-run1.sh](evidence/fixes/boot-success-timer/vm-e207/e207-run1.sh)): RESULT FAIL, 13 of 17, because **the VM's `/boot` is read-only** (`/etc/fstab`: `UUID=... /boot auto ro 0 0`, as `bootc install` writes it), so `grub2-editenv - set boot_success=0` failed. Seen all the same: with the drop-in the timer fired and the journal says "grub-boot-success.service - Mark boot as successful skipped, unmet condition check ConditionPathExists=!/usr/libexec/greenboot/greenboot"; without it, "Finished grub-boot-success.service".
- **Run 2** ([e207-run2-stopped.log](evidence/fixes/boot-success-timer/vm-e207/e207-run2-stopped.log), [e207.sh](evidence/fixes/boot-success-timer/vm-e207/e207.sh)) remounts `/boot` read-write for the cases: **case A (drop-in, /boot rw): all 6 checks ok** (boot_success 0 at the login and still 0 after the timer fired at 03:31:57; the skip line). **Case B (no drop-in, /boot rw): all 6 checks ok** (0 at the login, the service ran at 03:38:40, boot_success=1 after). Case **B-ro** (no drop-in, /boot read-only as installed: does grub2-set-bootflag fail to write?) was stopped during its login by the pause; RESULT says "stopped early". The VM was stopped with boot_success=0 in its grubenv (it is reverted from the snapshot before every use).

**Left:**
1. Run `e207.sh` again (it reverts the VM itself), or only case B-ro, and keep its log.
2. Write the README (VIRTUAL, one run per case; /boot read-only in the VM and on the development PC: E-205's greenboot lines say "Initial /boot mount state: ro"), the E-207 row in DEVELOPMENT.md, the "Not shown" of PR 123's record; independent review; the personal-data scan; then tell the coordinator.
3. Then E-231 (the pinning prototype at d1476ef, HANDOFF-pinning-prototype.md at that commit), then the KI-146 case when the audit thread sends it.
