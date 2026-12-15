# `ujust tgos-updates back`: going back from a bad update without stopping updates (E-170, D-085)

**Level: UNIT.** Nothing here ran on a PC or in a VM. rpm-ostree, ostree, journalctl and pkexec are stand-ins in the tests.

## The problem a newcomer had

When a new version caused trouble, the guide's way back had three steps that a newcomer has to know: start the previous version from the
boot menu (the entries with `ostree:1`), run `ujust tgos-updates hold`, restart ([install-and-recovery.md](../../../docs/install-and-recovery.md)
§6 before this change). Bazzite's own rollback button (the Bazzite Portal, `brh`) only explains this way in TGOS. And `hold` stops every
later version too, security fixes included, until the person remembers to run `ujust tgos-updates`. A person who only chose the older
entry in the boot menu got the bad version again from the next daily update: greenboot does not note a choice in the boot menu (D-036).

## What changed (on `dev`)

- `image/files/usr/libexec/tgos/tgos-failed-updates back`, started by `ujust tgos-updates back`. It reads `rpm-ostree status --json`,
  names the version the person runs and the one it would go back to, and asks. Then it runs itself again through `pkexec`
  (`back-now BAD-DIGEST GOOD-CHECKSUM`), which checks that the boot menu is still the same, removes a loaded copy of the version left
  (`rpm-ostree cleanup --pending`), makes the other version the next start (`ostree admin set-default`, as `ujust tgos-updates` does for
  the running one), and puts the version left on the list of `tgos-failed-updates` (`"by": "user"`). The daily update and the updater
  app then remove it when they load it (D-036); the next version that is published is loaded as usual.
- Three cases: run in the version that causes trouble (the previous version starts after a restart); run in an older version started
  from the boot menu (it stays, no restart); run after a rollback that was queued already (only the skip is added).
- It refuses, and changes nothing, when it cannot tell what to do: no other version, the other entry is the same image with other kernel
  parameters, another update is loaded for the next start (restart into it first), the two versions' times cannot be compared, or the
  version has no digest.
- A version that a person left stays skipped when it is started once from the boot menu; it comes off the list when it starts as the next
  start, which happens after `sudo bootc upgrade` (or `sudo rpm-ostree upgrade`) by hand. Entries from greenboot keep their rule.
- Bazzite's rollback helper (`brh`, the Portal) and the terminal tip now name `ujust tgos-updates back`.
- `image/build/rollback-check.py` lists the program as TGOS's own place that changes the next start; another program with the same
  command still stops the build (test).

## Tests

- `tests/test_failed_updates.py` (the `back` section) and `tests/test_update_source.py` (the recipe hands over to the program before it
  reads anything; the helper's and the tip's text; the build check).
- [old-code.txt](old-code.txt): 37 of the tests fail on dev's image files. The new tests that pass there are the wrong calls (the old
  program refuses them as well) and the test that shows the old behaviour (a choice in the boot menu is not noted, and the update loads
  the version again).
- Whole suite on this branch: [whole-suite.txt](whole-suite.txt).

## Not shown

- A VIRTUAL run: a VM with two TGOS versions, `ujust tgos-updates back` in each case, a restart, and the daily update afterwards.
- That `pkexec` asks for the password as expected when started from `ujust` in Konsole, and that `ostree admin set-default` takes the
  index as the tests assume when the other version has local rpm-ostree changes (read in ostree's source; `ujust tgos-updates` has used the
  same call since 0.1.7, E-057).
