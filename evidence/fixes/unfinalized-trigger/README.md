# greenboot's trigger for an update that never reached the boot menu (KI-116, D-089, E-178)

UNIT: written and tested in a cloud container on 2026-12-15, with stand-ins for `grub2-editenv`, bootc, rpm-ostree and `mount`. The fault
itself was seen in a VM (case 7 of E-170's lab run, VIRTUAL). *Since then the fix was seen in a VM too:* case 7 of the second lab
run passed (E-201, VIRTUAL, [record](../updates-back/e201/README.md)), and on the rpm-ostree path the fix held as well (E-202,
VIRTUAL, [record](../rpmostree-shutdown/README.md)). Not on a PC.

## The fault

The independent review of E-177 found it in greenboot's source ([review](../boot-counting/review.md), F2), and case 7 of E-170's lab
run then saw it ([record](../updates-back/README.md#the-lab-run-virtual-2026-12-15), [journal](../updates-back/greenboot-journal.txt),
where it was first filed as KI-94):

1. At a shutdown on the bootc path, `tgos-failed-updates after` keeps a listed version out of the boot menu with
   `ostree admin lock-finalization` (E-173, D-086).
2. greenboot 0.16.4 to 0.16.7 still writes its trigger at that shutdown: `greenboot_next_deployment_id` (the locked update) and
   `fallback=1`. It does that for any staged deployment and does not look at the lock ([record of E-177](../boot-counting/README.md),
   fact 5, checked by `counting-source.py`). The lab's journal: "Setting rollback trigger for deployment: sha256:fe1bff…" (0.1.9), then
   ostree's "Not finalizing".
3. At the next start the old default runs. greenboot sees another deployment than the trigger's, takes the start for GRUB's fallback,
   and makes it permanent with bootc's own way back, which swaps the first two entries (fact 6). The running version was the default one
   already, so the boot menu's other entry becomes the next start. In the lab that was 0.1.9, the version that `back` had left: the
   boot menu read `0.1.9 | *0.1.8`.

The same state follows `bootc upgrade --download-only`, a finalization that failed, and, read in the source, D-061's removal of a loaded
listed version at a shutdown on the rpm-ostree path, in 0.1.8 too: `after` waits for rpm-ostree and then runs
`rpm-ostree cleanup --pending`, and nothing orders greenboot's trigger unit after it (in the lab's journal, on the bootc path, the
trigger ran about a second before `after`). There `rpm-ostree rollback` puts the other entry first; after greenboot's own way back that
entry is the failed version itself. THEORETICAL. *Later (E-202, VIRTUAL, [record](../rpmostree-shutdown/README.md)):* seen on 0.1.8
with a package layered; `dev` with this fix kept the older version. greenboot's `main` (unreleased, read on 2026-12-15, `sources/main-2026-12-15-main.rs` in
the E-177 record) handles the case itself: `BootState::UnfinalizedUpdate`, when the running deployment is the default one.

## The change

- `image/files/usr/libexec/tgos/tgos-failed-updates`: a new command, `unfinalized`. If `/run/ostree-booted` exists and GRUB's
  environment holds a `greenboot_next_deployment_id`, it names the running deployment as greenboot does: the image digest where bootc names
  the running image, otherwise rpm-ostree's checksum (greenboot's `detect_os_deployment`, `get_bootc_deployment_id`,
  `get_rpm_ostree_deployment_id`). If that differs from the trigger and the running deployment is the default one, it clears
  `greenboot_next_deployment_id` and `fallback` with `grub2-editenv`. It decides "default" as greenboot's `main` does
  (`is_booted_default`): on bootc, `rollbackQueued` is false (bootc sets it when the other deployment sorts ahead of the running one,
  `crates/lib/src/status.rs`, `get_status`); on rpm-ostree, the first entry that is not a loaded update is the running one. While
  greenboot counts failed starts (`boot_counter` is set) it leaves the trigger, because greenboot goes back at the end of the count only
  while the trigger is set. A read-only `/boot` (the last `/boot` line of `/proc/mounts`, as greenboot 0.16.7 reads it) is made writable
  with greenboot's own commands and read-only again afterwards. Anything it cannot tell leaves the trigger as it is; a failing command is
  logged, and greenboot then does what it did before. It says that it cleared the trigger only after the write.
- The same program: `reply()` flushes the echoed answer, and `back` flushes before it starts pkexec, so that a log shows the answer right
  after the question (E-170's lab run, case 1, [analysis](../updates-back/lab-run-analysis.md#case-1-a-product-defect-severity-low)).
- `image/files/usr/lib/systemd/system/greenboot-healthcheck.service.d/20-tgos-unfinalized.conf`: `ExecStartPre=-` of greenboot's health
  check, so it runs before greenboot reads the trigger and never stops the check; ordered after `tgos-bootentries.service`, whose
  `tgos mode --boot-sync` may rewrite GRUB's environment at the start.
- `image/build/build.sh`: the build stops if greenboot's unit loses `PrivateMounts=yes` or if `grub2-editenv` is missing.
- `lab/updates-back-test.sh`, case 7: after the restart it reads greenboot's journal (TGOS's line there; no "GRUB kernel fallback
  detected"), restarts once more and checks that the older version still runs and the newer one is still on the list. Not run with the
  fix.

## Tests

- `tests/test_unfinalized_trigger.py`: 36 tests. A small model of greenboot 0.16.x's decision shows the effect: without the step the
  start after this one runs the other entry (after `back`, the version that was left), with it the running one. Further tests compare the
  program's paths and variable names with greenboot's saved source.
- `tests/test_failed_updates.py`: two new tests for the order of the echoed answer; one runs a real subprocess, as the lab-run analysis
  proposed. The rest of the file passes unchanged.
- On the old program (`dev` before this change), 32 of the 38 new tests fail ([output](old-code.txt)). The 6 that pass are controls:
  the model without the step, a real GRUB fallback on the rpm-ostree path, an update that started (both paths), a failed write, and an
  extra argument.
- [mutants.py](mutants.py): 26 planted faults in the program and the drop-in, all caught ([output](mutants.txt)).
- `image/build/rollback-check.py` passes on a copy of `image/files`. It had refused the first text of the program, which named bootc's
  way back as a command.

## Review

An independent review of the first version ([review](review.md)) said "not ready" for one medium point and seven low ones. What was
changed:

- F1 (medium): the clear also switched off greenboot's way back at the end of a count. Now a start with `boot_counter` set is left to
  greenboot (a test fails on the first version). The journal line no longer says for sure that the update was not written: after a
  change of path (`rpm-ostree reset`) the same deployment is named another way.
- F2: the last `/boot` line counts. F3: a test compares the real paths with greenboot's source. F4: a test that a failed write is not
  reported as a clear. F5: the outputs are written again. F6: the wording about the mount namespace is corrected (D-089). F7: case 7's
  comment is corrected and its check that passed either way is gone. F8: the drop-in is ordered after `tgos-bootentries.service`.

## Not shown

- A PC with the fix. In a VM it ran once: case 7 of `lab/updates-back-test.sh` and case 1's answer passed (E-201, VIRTUAL,
  [record](../updates-back/e201/README.md)).
- *Seen since:* the rpm-ostree path at a shutdown (E-202, VIRTUAL, [record](../rpmostree-shutdown/README.md)): on 0.1.8 greenboot made the
  failed version the default again; `dev` with the fix kept the older version.
- A PC with deployments of two stateroots: bootc compares only deployments of the running one's stateroot, as greenboot's `main` does.
