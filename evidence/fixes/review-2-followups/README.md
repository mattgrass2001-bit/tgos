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
- Test: `tests/test_installer.py::test_a_folder_under_the_temporary_name_is_left_alone` (no key file before, and an older key file before).

## KI-92: a change loaded by hand that the update replaced (E-172)

A person runs `sudo rpm-ostree install foo` (or changes a kernel parameter) and does not restart. The daily update then loads a version that
is on the list of skipped versions (D-036, D-085). Only one deployment can be loaded, and rpm-ostree builds the update on the loaded change,
so `tgos-failed-updates after` removed the person's change together with the update. The journal said only that the version was removed.

- Not changed: the skipped version is still removed. Nothing can bring the replaced change back: it was a deployment of its own, and the
  update took its place. The program never stops an update.
- Fix: `before` notes, in a second line of its note in `/run/tgos`, what is loaded for the next start in words: the version and the local
  rpm-ostree changes that the running version does not have (packages, packages from local files, removals, replacements, initramfs
  settings). rpm-ostree's JSON has no kernel parameters, so a change of parameters is named by its version only. If the update replaced
  something and `after` removes the update, a second journal line names it and says how to make it again (`sudo rpm-ostree install
  NAME`, `sudo rpm-ostree kargs ...`), then restart.
- Tests in `tests/test_failed_updates.py`: `test_a_change_loaded_by_hand_that_the_update_replaced_is_named`,
  `test_a_kernel_parameter_loaded_by_hand_is_named_by_its_version`, `test_with_nothing_loaded_before_the_update_only_the_removal_is_said`,
  `test_the_own_changes_are_those_the_running_version_does_not_have`.

## Evidence

- [old-code.txt](old-code.txt): the six new tests fail on `dev` at 621d39e and pass after the fixes; the two whole test files pass.
- [mutants.py](mutants.py), [mutants.txt](mutants.txt): nine planted faults in the KI-92 change; every one is caught.
- E-087's and E-170's fault scripts run again on the changed program: all their faults are still caught, and only E-087's M12 had to move
  to the new note ([e087-mutants-again.txt](e087-mutants-again.txt), [e170-mutants-again.txt](e170-mutants-again.txt)).

## Not shown

- What a person sees: the journal line is the only place that names the change. Nobody reads it unless they look for why a package is
  missing after the restart.
- That rpm-ostree really builds the update on a loaded change (read in its source and in the review's stand-in, B-2), and the installer's
  `cp -T` on a real FAT32 EFI partition.
