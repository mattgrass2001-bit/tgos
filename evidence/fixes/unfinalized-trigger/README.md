# greenboot's trigger for an update that never reached the boot menu (KI-116, D-089, E-178)

UNIT: written and tested in a cloud container on 2026-12-15, with stand-ins for `grub2-editenv`, bootc, rpm-ostree and `mount`. Nothing
was run in a VM or on a PC.

## The fault

The independent review of E-177 found it ([review](../boot-counting/review.md), F2), in TGOS's own D-086 on `dev`:

1. At a shutdown on the bootc path, `tgos-failed-updates after` keeps a listed version out of the boot menu with
   `ostree admin lock-finalization` (E-173, D-086).
2. greenboot 0.16.4 to 0.16.7 still writes its trigger at that shutdown: `greenboot_next_deployment_id` (the locked update) and
   `fallback=1`. It does that for any staged deployment and does not look at the lock ([record of E-177](../boot-counting/README.md),
   fact 5, checked by `counting-source.py`).
3. At the next start the old default runs. greenboot sees another deployment than the trigger's, takes the start for GRUB's fallback,
   and makes it permanent with bootc's own way back, which swaps the first two entries (fact 6). The running version was the default
   one already, so the version before it becomes the next start.

The same happens after `bootc upgrade --download-only` and after a finalization that failed. greenboot's `main` (unreleased, read on
2026-12-15, `sources/main-2026-12-15-main.rs` in the E-177 record) handles the case itself: `BootState::UnfinalizedUpdate`, when the
running deployment is the default one.

## The change

- `image/files/usr/libexec/tgos/tgos-failed-updates`: a new command, `unfinalized`. If `/run/ostree-booted` exists and GRUB's
  environment holds a `greenboot_next_deployment_id`, it names the running deployment as greenboot does: the image digest where bootc names
  the running image, otherwise rpm-ostree's checksum (greenboot's `detect_os_deployment`, `get_bootc_deployment_id`,
  `get_rpm_ostree_deployment_id`). If that differs from the trigger and the running deployment is the default one, it clears
  `greenboot_next_deployment_id` and `fallback` with `grub2-editenv`. It decides "default" as greenboot's `main` does
  (`is_booted_default`): on bootc, `rollbackQueued` is false (bootc sets it when the other deployment sorts ahead of the running one,
  `crates/lib/src/status.rs`, `get_status`); on rpm-ostree, the first entry that is not a loaded update is the running one. A read-only
  `/boot` is made writable for the write and read-only again afterwards, as greenboot's `with_boot_rw` does it. Anything it cannot tell
  leaves the trigger as it is; a failing command is logged, and greenboot then does what it did before.
- `image/files/usr/lib/systemd/system/greenboot-healthcheck.service.d/20-tgos-unfinalized.conf`: `ExecStartPre=-` of greenboot's health
  check, so it runs before greenboot reads the trigger, in the unit's own mount namespace, and never stops the check.
- `image/build/build.sh`: the build stops if greenboot's unit loses `PrivateMounts=yes` (then the remount would reach the whole PC), or
  if `grub2-editenv` is missing.
- `lab/updates-back-test.sh`, case 7 (the D-086 shutdown in a VM): it now also reads greenboot's journal and GRUB's environment after the
  restart, and restarts once more to check that the older version still runs. Without the fix, the boot menu after that restart would
  begin with the newer version already, and case 7's existing check of the boot menu would fail. Not run.

## Tests

- `tests/test_unfinalized_trigger.py`: 29 tests. A small model of greenboot 0.16.x's decision shows the effect: without the step the
  start after this one runs the version before the running one (a control that passes on the old code too), with it the running one.
- On the old program (`dev` before this change), 24 of the 29 fail ([output](old-code.txt)). The 5 that pass are controls: the model
  without the step, a real GRUB fallback on the rpm-ostree path, an update that started (both paths), and an extra argument.
- [mutants.py](mutants.py): 20 planted faults in the program and the drop-in, all caught ([output](mutants.txt)). The first run left two
  alive (rpm-ostree's first entry taken even when it is a loaded update; rpm-ostree's deployments named by image digest), and two tests
  were added for them.
- `tests/test_failed_updates.py` passes unchanged. Its build-check test found the words of bootc's and rpm-ostree's way back in the first
  version of the program's text, which `image/build/rollback-check.py` refuses in the image; the text was reworded.

## Not shown

- Any run in a VM or on a PC. The case is written as case 7 of `lab/updates-back-test.sh`.
- Whether the remount of `/boot` behaves on a PC exactly as greenboot's own (it is the same command, in the same unit).
- A PC with deployments of two stateroots: bootc compares only deployments of the running one's stateroot, as greenboot's `main` does.
