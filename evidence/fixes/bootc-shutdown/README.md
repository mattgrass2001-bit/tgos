# A shutdown during an update on the bootc path no longer lets a skipped version start once more (E-173, D-086; but see KI-116)

**Level: UNIT, and two VIRTUAL runs of the case at a real shutdown (below): the first found [KI-116](../../../docs/known-issues.md), the
second, with its fix on `dev`, passed (E-201, [record](../updates-back/e201/README.md)).**
Nothing here ran on a PC. What the change rests on was read in the upstream sources
([source.txt](source.txt)).

## The gap (KI-55, left open by D-061)

`tgos-failed-updates after` runs when the daily update (`uupd`) or Bazzite's updater app (`uupd-manual`) stops. If that run loaded a
version that is on the list of skipped versions (a version that failed greenboot's health check here, or one a person left with
`ujust tgos-updates back`), `after` removes it again with rpm-ostree's service. At a shutdown, D-061 has `after` wait for that service.

On a PC without local rpm-ostree changes, uupd updates with `bootc upgrade`, inside its own process, and rpm-ostree's service is not
used. The service ends 60 s after its last use, and systemd refuses to start it while the PC shuts down (inferred from systemd's source, not
seen). So when the PC shut down after
bootc had loaded a listed version and while uupd still ran its other parts, `after` could not ask what was loaded. ostree then wrote the
version into the boot menu, and it started once more. For a version a person left, a note (D-085, review S-4 of E-170) kept the skip.

## The fix

When rpm-ostree's service cannot be asked at a shutdown and it is not running (`systemctl is-active rpm-ostreed.service` says
`inactive` or `failed`):

1. `after` asks bootc: `bootc status --format=json`, `.status.staged`. bootc reads ostree itself and needs no service; uupd reads the
   same field to see what it loaded. Nothing loaded: nothing to do.
2. If the loaded deployment's digest is on the list, and it was not loaded before the update (by hand, to try it once more), `after`
   writes D-085's note and runs `ostree admin lock-finalization`. The note is written also when the lock holds: until a VM has shown the
   lock at a real shutdown, a person's skip must not end if the version starts after all (review, L2). ostree writes a loaded deployment into the boot menu when `ostree-finalize-staged.service`
   stops, which is after the updater; with its finalization locked, it writes nothing, and the next start runs what would have started
   without the update. ostree removes the deployment's files at its next cleanup.
3. The lock is checked. bootc is asked again: the same deployment must still be loaded; if another one was loaded in the meantime, the
   lock may have landed on it, so it is taken back (`--unlock`) and the check fails (review, L1). Then bootc's `downloadOnly` (newer
   bootc) must say locked; an older bootc does not say it, and then ostree's mark `/run/ostree/staged-deployment-locked` counts (the
   command writes it). If bootc cannot be asked again, the mark counts. The journal says, at warning level, that the version does not
   start and why.
4. Every command has a time limit (bootc 30 s, ostree 60 s, because it takes ostree's lock and waits for it). All of them together end
   within 230 s, inside the updaters' `TimeoutStopSec=600` (review, L3; a test adds them up).

As before (the journal says what may happen, and D-085's note is written):

- bootc cannot tell: an error, a loaded deployment with local rpm-ostree changes (bootc shows it as "incompatible", without an image),
  or anything that is not a whole digest.
- rpm-ostree's service still runs or its state cannot be read: it may still load an update after bootc was asked.
- The lock cannot be set or checked. Then the journal says, as an error, that the version starts next.
- rpm-ostree's service is `activating`, `deactivating`, `reloading` or says nothing: only `inactive` and `failed` count as ended.

Tests in `tests/test_failed_updates.py` (the stand-in PC now also answers `bootc status` and `ostree admin lock-finalization` as read in
their sources): `test_at_a_shutdown_on_the_bootc_path_a_listed_version_is_kept_out_of_the_boot_menu`,
`test_an_older_bootc_without_download_only_is_checked_by_ostrees_mark`, `test_a_listed_version_that_cannot_be_kept_out_is_said_and_noted`,
`test_at_a_shutdown_on_the_bootc_path_other_versions_and_none_are_left_alone`,
`test_at_a_shutdown_on_the_bootc_path_a_listed_version_loaded_before_stays`, `test_at_a_shutdown_on_the_bootc_path_a_person_s_skip_holds`,
`test_at_a_shutdown_on_the_bootc_path_a_replaced_change_is_named`, `test_a_loaded_deployment_that_bootc_does_not_name_cannot_be_told`,
`test_bootc_is_asked_only_when_rpm_ostrees_service_has_surely_ended`, `test_if_rpm_ostrees_service_ended_during_the_wait_bootc_is_asked`;
`test_if_another_version_is_loaded_before_the_lock_it_is_unlocked_and_said`, `test_a_service_that_is_not_surely_ended_is_not_passed_over`,
`test_at_a_shutdown_on_the_bootc_path_the_waits_end_within_the_stop_timeout`, `test_a_lock_command_that_cannot_be_run_is_said_and_noted`,
`test_a_loaded_version_that_is_gone_after_the_lock_counts_as_kept_out`; three earlier tests now name the case they are about (bootc
cannot tell, or the service still runs).

## Review

An independent review (Sonnet) re-read the upstream sources and planted 19 faults of its own. It found no high or medium point; its low
points are handled ([review.md](review.md) has the report and a table). VM case 7 had a review of its own, with one medium point (the
journal of the start before must be kept on disk), fixed with the rest ([review-lab-case7.md](review-lab-case7.md)).

## Evidence

- [old-code.txt](old-code.txt): the shutdown tests on the program before (the code of PR 66) and after. Of the 33 cases, 20 fail before
  and all pass after. The 13 that pass before check what did not change (the service still runs or its state is unknown, no shutdown).
  Some of the 20 are "cannot tell" cases, whose behaviour is the old one; they fail there on the journal's new words only.
- [mutants.py](mutants.py), [mutants.txt](mutants.txt): 24 planted faults in the change, seven of them after the reviewer's own that
  survived; every one is caught. That is these faults, not every possible one.
- E-087's, E-170's and E-172's fault scripts run again on the changed program: all their faults are still caught (E-170's B35 is
  equivalent, as before); E-087's M26 had to move ([e087-mutants-again.txt](e087-mutants-again.txt),
  [e170-mutants-again.txt](e170-mutants-again.txt), [e172-mutants-again.txt](e172-mutants-again.txt)).
- [source.txt](source.txt): where each fact about ostree, bootc, uupd, systemd and rpm-ostree was read.

## Not shown

- At a real shutdown in a VM it was seen once (VIRTUAL, case 7 of E-170's lab run on 2026-12-15,
  [record](../updates-back/README.md#the-lab-run-virtual-2026-12-15)): the VM had no local rpm-ostree changes, bootc loaded the skipped
  version, rpm-ostree's service had ended and the updater still ran when the VM restarted. TGOS asked bootc and locked the
  finalization, and ostree logged `Not finalizing; deployment is locked for finalization`; the next start ran the older version. But
  that start then made the skipped version the next start: greenboot's own shutdown unit had stored the locked deployment's digest, and
  greenboot took the start of the older version for a failed one and ran `bootc rollback` (seen in the VM's
  [journal](../updates-back/greenboot-journal.txt); [KI-116](../../../docs/known-issues.md), high,
  fixed on `dev` by E-178 and D-089, and in a second VM run the case passed: E-201, VIRTUAL, [record](../updates-back/e201/README.md); [analysis](../updates-back/lab-run-analysis.md#case-7-a-product-defect-severity-high)). On a PC: **[UNTESTED]**.
- Which bootc and ostree versions the base ships. The lock needs ostree 2023.8 or later; Fedora's current releases have later versions.
  A bootc without `downloadOnly` is covered by ostree's mark.
- How often the gap happened: it needs a shutdown while uupd still runs after bootc has loaded a listed version (uupd's other parts,
  Flatpaks for example; their order in uupd was not read).
