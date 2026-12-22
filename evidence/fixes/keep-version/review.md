# The two independent reviews of E-314 and E-315

Both reviewers were given the change and its goal, not the author's conclusions, and tried to break it. Everything here is UNIT.

## First review (of `tgos-keep-version` alone)

It read rpm-ostree, bootc and greenboot in source, and ran the program.

| Finding | What was wrong | What was done |
|---|---|---|
| High 1 | With three entries, greenboot's way back goes wrong: `rpm-ostree rollback` puts the entry after the running one first, so an even older version became the default, and `tgos-failed-updates` could list the wrong one | E-315, D-158: `record` puts the running version first and takes the name of the version that failed from greenboot's line. Rehearsal case 12 |
| High 2 | A person who started 0.1.7 from the boot menu and ran `ujust tgos-updates hold` left 0.1.8 on purpose, but the program pinned 0.1.8 | No newer TGOS version than the running one is kept. Case 9 |
| Medium 1 | On a full disk updates are never loaded, and the program looked at its pin only when one was loaded, so the pin would have kept the disk full | With nothing loaded and less than 5 GiB free (beside ostree's 3 %), the kept version is removed. Case 10 |
| Medium 2 | With a loaded version that has no image name, an earlier pin stayed even when `/boot` had no room | The space is checked there too |
| Medium 3 | A person who pinned the version that TGOS keeps already would have lost it at the next update | The note has the time of ostree's file with the pin: a pin removed and set again is the person's. `ostree admin pin` alone writes nothing there, and the guide says so. Case 11 |
| Medium 4 | `ujust tgos-updates back` stopped at the second entry when that was the running version with a package | It looks past entries of the running image |
| Low | The journal said "leaves this PC" for a version that stays; `back` did not name packages that only the loaded copy has; `hold` said that every other version goes | Texts corrected |

## Second review (of both, after those fixes)

No high finding. The reviewer wrote a model of GRUB, greenboot, bootc, rpm-ostree and ostree and ran the programs' real code on random histories
([tools/histories.py](tools/histories.py)).

| Finding | What was wrong | What was done |
|---|---|---|
| Medium | `put_first` used a place in the list that it had read before. An update loaded meanwhile moves the places, and another version would become the default | It reads the list right before, looks again afterwards, and tries once more |
| Medium | `back` stopped at a version that is itself on the list, although an older good one was there | It prefers a version that is not on the list, and names one when it cannot reach it |
| Medium | A version could be listed although another entry with the same image, without the kernel parameter, works | Nothing is listed while another entry has the same image |
| Medium | The page and `back` did not say how to stay with the running one of two entries of one version | Both name `sudo ostree admin set-default N` |
| Low | A note without a pin took a person's later pin for TGOS's; three texts were not true in rare cases; a test's description named an old rule | Fixed |

The model then found one more case that neither had seen: an older version BEFORE the running one in the boot menu was not kept. It is now, when its TGOS number is lower.
