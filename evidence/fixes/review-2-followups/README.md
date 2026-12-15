# Two findings of the second final review of 0.1.8, fixed on `dev` (E-171, E-172)

**Level: UNIT.** Nothing here ran in a VM or on a PC. The second final review (2026-12-15, [B.md](../real-pc/final-review-2/B.md)) recorded both as
low; they were left open for the release and are fixed on `dev` after it.

## KI-93: a folder under the installer's temporary name (E-171)

The interactive installer copies the kernel key to the EFI partition as `TGOS-KERNEL-KEY.cer.new` and renames it to `TGOS-KERNEL-KEY.cer`
(`image/installer/interactive.ks`). If a **folder** of the temporary name was already there, `cp` copied the key into it and `mv -T` renamed
the folder to the key's name: a folder with a copy inside where MokManager looks for the key file, on the partition that Windows shares.

- Fix: `cp -T`, which refuses to write into a folder. The folder stays as it was, the installer prints its warning, and TGOS writes the key
  file at its first start (`tgos bootentries regenerate`), as for every other failed copy. An older key file under the key's name is
  removed, as before.
- On the way out the installer removes a leftover temporary **file** only, so a folder there puts no `rm` error in its log (review, F-1).
- Test: `tests/test_installer.py::test_a_folder_under_the_temporary_name_is_left_alone` (no key file before, and an older key file before). The
  test also checks that the log has no `rm` complaint.

## KI-92: a change loaded by hand that the update replaced (E-172)

A person runs `sudo rpm-ostree install foo` (or changes a kernel parameter) and does not restart. The daily update then loads a version that
is on the list of skipped versions (D-036, D-085). Only one deployment can be loaded, and rpm-ostree builds the update on the loaded change,
so `tgos-failed-updates after` removed the person's change together with the update. The journal said only that the version was removed.

- Not changed: the skipped version is still removed. Nothing can bring the replaced deployment back: it was a deployment of its own, and the
  update took its place. The program never stops an update.
- Fix: `before` first removes an earlier run's note, then notes in `/run/tgos` the digest of what is loaded for the next start and, as a
  second line in JSON, that deployment: its version and address, the local rpm-ostree changes that the running version does not have
  (packages, packages from local files, removals, replacements from local files or from a repository, initramfs settings), and what kind
  of thing it was. If the update replaced it and `after` really removed the update, a second journal line (a warning) names it and says
  what to do, by kind:
  - **a change by hand** (the running version's image with a change of its own): make it again (`sudo rpm-ostree install NAME`,
    `sudo rpm-ostree kargs ...`), then restart. rpm-ostree's JSON has no kernel parameters, so a change of parameters is named by its
    version only.
  - **another address** (a switch with `ujust tgos-updates`, for example to dev or nvidia): run that command again.
  - **another version at the same address** (an update that an earlier run loaded): the next version that is published is loaded as
    usual. Changes of its own are named, with the advice to make them again.
- "The running version" is the deployment that rpm-ostree marks as booted, also when it was started from the boot menu and is not the
  first entry.
- Tests in `tests/test_failed_updates.py`: `test_a_change_loaded_by_hand_that_the_update_replaced_is_named`,
  `test_a_kernel_parameter_loaded_by_hand_is_named_by_its_version`, `test_with_nothing_loaded_before_the_update_only_the_removal_is_said`,
  `test_the_own_changes_are_counted_against_the_version_that_runs_not_the_first_entry`, `test_an_update_that_an_earlier_run_loaded_is_named_as_such`,
  `test_a_loaded_switch_to_another_address_is_named_as_such`, `test_a_before_that_fails_leaves_no_note_of_an_earlier_run`,
  `test_a_removal_that_does_not_work_names_no_replaced_change`, `test_an_old_note_of_one_line_or_a_broken_second_line_names_nothing`,
  `test_the_own_changes_are_those_the_running_version_does_not_have`.

## Review

An independent review (Sonnet, of the first version of the change) found no blocker and no medium finding; it suggested how to make the
advice fit what was loaded, and four more tests. [review.md](review.md) has its report and how each finding was handled.

## Evidence

- [old-code.txt](old-code.txt): 11 of the 13 new test cases fail on `dev` at 621d39e and pass after the fixes; the two that pass on the old
  code check that nothing is named when the removal fails or the note is old or broken (the old code names nothing at all).
- [mutants.py](mutants.py), [mutants.txt](mutants.txt): 19 planted faults in the KI-92 change; every one is caught.
- E-087's and E-170's fault scripts run again on the changed program: all their faults are still caught (E-170's B35 is equivalent, as
  before), and only E-087's M12 had to move to the new note ([e087-mutants-again.txt](e087-mutants-again.txt),
  [e170-mutants-again.txt](e170-mutants-again.txt)).

## Not shown

- What a person sees: the journal line is the only place that names the replaced deployment. Nobody reads it unless they look for why a
  package or a switch is missing after the restart.
- That rpm-ostree really builds the update on a loaded change and counts own changes against the booted deployment (read in its source,
  and in the review's stand-in, B-2), and the installer's `cp -T` on a real FAT32 EFI partition.
- A kernel parameter changed by hand is named only by its version: the line does not say which parameter.
