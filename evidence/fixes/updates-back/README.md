# `ujust tgos-updates back`: going back from a bad update without stopping updates (E-170, D-085)

**Level: UNIT.** Nothing here ran on a PC or in a VM. rpm-ostree, ostree, journalctl and pkexec are stand-ins in the tests.

## The problem a newcomer had

When a new version caused trouble, the guide's way back had three steps that a newcomer has to know: start the previous version from the
boot menu (the entries with `ostree:1`), run `ujust tgos-updates hold`, restart ([install-and-recovery.md](../../../docs/install-and-recovery.md)
§6 before this change). Bazzite's own rollback button (the Bazzite Portal, `brh`) only explains this way in TGOS. And `hold` stops every
later version too, security fixes included, until the person remembers to run `ujust tgos-updates`. A person who only chose the older
entry in the boot menu got the bad version again from the next daily update: greenboot does not note a choice in the boot menu (D-036).

## What changed (on `dev`)

- `image/files/usr/libexec/tgos/tgos-failed-updates back`, started by `ujust tgos-updates back`. It reads `rpm-ostree status --json` and
  looks at two versions: the running one, and the one that starts next if that is another, else the next older entry with another image.
  The newer TGOS version (by the number in `version`, `45.YYYYMMDD-tgos.X.Y.Z`) is left and the older one kept; it never goes forward.
  It names both and asks. Then it runs itself again through `pkexec` (`back-now BAD-DIGEST GOOD-CHECKSUM`), which checks that nothing
  changed, puts the older version first with `ostree admin set-default` if it is not first yet (this also drops a loaded copy of the
  newer one: ostree drops a loaded deployment that is not first), checks the result, and puts the newer version on the list of
  `tgos-failed-updates` (`"by": "user"`). The daily update and the updater app then remove it when they load it (D-036); the next version
  that is published is loaded as usual. If the older version runs, no restart is needed.
- It refuses, and changes nothing, when it cannot tell what to do: an update runs (an rpm-ostree transaction, or the unit `uupd`,
  `uupd-manual` or `bootc-fetch-apply-updates`), no other version, the next start is the same image with other kernel parameters, another
  update (or a change of the kept version) is loaded for the next start, the two versions follow different addresses, the TGOS numbers
  are equal or missing (two developer builds of one version, or stock Bazzite), the older version is on the list itself, or there is no
  digest. Right before the `ostree` call it plans again and acts only on the same plan.
- A version that a person left stays skipped when it is started once from the boot menu; it comes off the list when it starts as the next
  start, which happens after `sudo bootc upgrade` (or `sudo rpm-ostree upgrade`) by hand in the older version. Entries from greenboot keep
  their rule.
- The daily update's removal of a listed version (`after`) uses `rpm-ostree cleanup --pending` only when the running version starts next,
  as before; otherwise the same `ostree admin set-default`, because rpm-ostree's cleanup removes every deployment before the running one.
  The removal reads the status right before, and `after` runs one at a time (`flock` on `/run/tgos/after.lock`).
- When `after` cannot check an update at a shutdown (KI-55's gap on the bootc path), it leaves a note
  (`/var/lib/tgos/failed-updates.unchecked`); at the next start a person's entry stays listed although its version starts next, once.
  Since E-173 (D-086) `after` checks such an update with bootc and keeps a listed version out of the boot menu; the note is left only
  when bootc cannot tell either.
- Bazzite's rollback helper (`brh`, the Portal) and the terminal tip now name `ujust tgos-updates back`.
- `image/build/rollback-check.py` lists the program as TGOS's own place that changes the next start; another program with the same
  command still stops the build (test).

## Review

An independent reviewer found the first draft not ready ([review.md](review.md)): it could go forward to a newer version (R-1), it told
versions apart by the commit time, which TGOS images take from their Bazzite base (R-2), and rpm-ostree's cleanup could remove the older
version too (R-3). A second review of the fixes ([review-2.md](review-2.md)) found R-1 to R-3 closed and new points: bootc's update is
no rpm-ostree transaction (S-1), two `after` runs at once (S-2), going back to another address (S-3), and KI-55's shutdown gap ending a
person's skip (S-4). The tables at the end of both reviews say how each finding was handled.

## Tests

- `tests/test_failed_updates.py` (the `back` section) and `tests/test_update_source.py` (the recipe hands over to the program before it
  reads anything; the helper's and the tip's text; the build check).
- [old-code.txt](old-code.txt): the tests fail on dev's image files (count in the file). The new tests that pass there are the wrong
  calls (the old program refuses them as well), the test that shows the old behaviour (a choice in the boot menu is not noted, and the
  update loads the version again) and the test that greenboot's entries still end at a healthy start.
- [mutants.py](mutants.py): 41 planted faults; 40 are caught by at least one test, and the last (B35) changes nothing in effect
  ([mutants.txt](mutants.txt)). `evidence/fixes/failed-updates/mutants.py` (E-087's) runs again with two patterns moved, and all its
  faults are caught.
- Whole suite on this branch: [whole-suite.txt](whole-suite.txt).
- The VM test looks for the program's own words. `tests/test_failed_updates.py` runs its cases (six, a seventh for E-173 and an eighth for E-087's
  way back, both added on 2026-12-15) in the same order with the stand-in and
  checks, command by command, that the program says each of them in that output (and not the words it must not say);
  [vm-test-check.txt](vm-test-check.txt) puts nine faults into the lab test as it was then (cases 1 to 6), and the check fails on eight; the one it lets pass is a
  sentence that the program also says in that output.

## Not shown

- A VIRTUAL run: a VM with two TGOS versions, `ujust tgos-updates back` in each case, a restart, and the daily update afterwards. The test is written,
  [lab/updates-back-test.sh](../../../lab/updates-back-test.sh) (eight cases, with the real rpm-ostree, ostree, GRUB, greenboot and `uupd`; the seventh is a
  shutdown during the daily update, for E-173; the eighth is greenboot's own way back from a failing version, for E-087), and nobody has
  run it yet **[UNTESTED]**. It needs an image with `back` (0.1.8's candidate 4 has none); its evidence goes to `vm.txt` here. An
  independent review of the test found no blocker and nine smaller points, all handled ([review-lab.md](review-lab.md)).
- What rpm-ostree really shows for two TGOS versions (`rpm-ostree status --json | jq '.deployments[] | [.version, .timestamp]'`), and that rpm-ostree's cleanup and ostree's set-default behave as read in their sources and as the stand-in does.
- That `pkexec` asks for the password as expected when started from `ujust` in Konsole, and that `ostree admin set-default` takes the
  index as the tests assume when the other version has local rpm-ostree changes (read in ostree's source; `ujust tgos-updates` has used the
  same call since 0.1.7, E-057).
