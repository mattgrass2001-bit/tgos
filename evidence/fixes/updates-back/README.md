# `ujust tgos-updates back`: going back from a bad update without stopping updates (E-170, D-085)

**Level: UNIT, and two VIRTUAL runs: the first with 3 of 84 checks failed (below), the second, with E-178's fixes, 88 of 88 (E-201,
[record](e201/README.md)).** Nothing here ran on a PC. In the tests rpm-ostree, ostree,
journalctl and pkexec are stand-ins; the lab run used the real ones in a VM.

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

## The lab run (VIRTUAL, 2026-12-15)

*Numbering:* the run and its review filed case 7's defect as KI-94. It is the same defect as KI-116, which reached `dev` from E-177
while the records were written, so the records now name KI-116; the files written during the run and its review keep the old number as written.

`lab/updates-back-test.sh --from m6-protected-0.1.8` ran once in the lab on the development PC, with `dev` at `0a90a9e` and an image
built from it there (`localhost/tgos:dev`, [dev-image-build.txt](dev-image-build.txt)). The versions are that image under the lab labels
`0.1.8` and `0.1.9` (and `0.1.10` for case 8), served signed from the lab's registry at one address. Output: [vm.txt](vm.txt); the run's
log: [vm-run.log](vm-run.log). **Result: FAIL, 81 checks ok and 3 failed.**

What it showed, in one VM with the real rpm-ostree, ostree, GRUB, greenboot, `uupd` and `bootc`:

- The test gives the newer image a creation time one day earlier, as a later version on an older base has. rpm-ostree showed each
  image's creation time as its commit time (vm.txt, the lines before case 1; the older one's is the Bazzite base's date,
  [dev-image-build.txt](dev-image-build.txt)), so going by the time would go the wrong way, as D-085 assumed. That real TGOS versions
  are dated so is not shown here.
- Cases 1 to 6 passed, except one check of case 1 (below). `back` named both versions, changed nothing on "no", made the older version
  start next as root, put the newer one on the list, and the restart ran the older version with its own `/etc`, in Protected Gaming Mode,
  `met_on_virtual_tpm`. While the daily update ran, `back` refused; the update then loaded 0.1.9 again and TGOS removed it (case 2). A
  start from the boot menu, a version tried again by hand that comes off the list at its healthy start, and `back` from the older
  version started from the boot menu (cases 4 to 6) all did what the unit tests say.
- Case 7 (E-173, D-086): the VM was restarted while `uupd` still ran, after bootc had loaded the skipped 0.1.9 and rpm-ostree's
  service had ended. TGOS asked bootc and locked the finalization, and ostree logged `Not finalizing; deployment is locked for
  finalization`: it wrote nothing into the boot menu, and the next start ran 0.1.8. This is D-086's lock at a real shutdown, for the
  first time (VIRTUAL). But see the second failure below.
- Case 8 (E-087): a version `0.1.10` that fails a lab-only health check started four times, greenboot went back to 0.1.8 by itself,
  TGOS noted it, and the next daily update's reload of 0.1.10 was removed.

The three failed checks. Three analysts (one for each) and a fourth who tried to refute them read the code and the log, without
starting a VM ([lab-run-analysis.md](lab-run-analysis.md)):

1. **Case 1, low.** Run over ssh as the person, the answer `y` came after pkexec's error line instead of right after the question.
   `tgos-failed-updates` echoes an answer from a pipe with `print(answer)` without a flush, and pkexec writes at once to the same
   stream. Only the order of lines in a captured log is wrong; nothing changed, as it should when pkexec cannot ask. The fix is
   `print(answer, flush=True)`; [case1-order-repro.py](case1-order-repro.py) is a test that fails on the old code. Fixed on `dev` by
   E-178 (that flush, and one before pkexec starts; `tests/test_failed_updates.py`). In the second lab run (E-201, VIRTUAL,
   [record](e201/README.md)) the answer came right after the question.
2. **Case 7, high ([KI-116](../../../docs/known-issues.md)).** After the locked shutdown the boot menu read `0.1.9 | *0.1.8`: 0.1.8 ran,
   but the skipped 0.1.9 was first, so it would start next. The cause, found by the analysts in greenboot's source and then seen in the VM's kept journal: greenboot's own shutdown unit,
   `greenboot-set-rollback-trigger.service`, stores the loaded deployment's digest in grubenv without asking whether it is locked. At
   the next start greenboot sees another deployment booted than the one it stored, takes that for a failed start (`GrubFallback`) and
   runs `bootc rollback`, which puts the old 0.1.9 entry first. TGOS's note (D-085) is used up at that start; from the code, the start after
   it runs 0.1.9 and takes it off the list, so `back` is undone without a warning (the run went on to case 8 instead). The journal ([greenboot-journal.txt](greenboot-journal.txt), read afterwards from the VM as the test left it, with
   [greenboot-journal.sh](greenboot-journal.sh); greenboot 0.16.6): at the shutdown `Setting rollback trigger for deployment:
   sha256:fe1bff…` (0.1.9) before ostree's `Not finalizing`; at the next start `GRUB kernel fallback detected: expected deployment
   sha256:fe1bff…, booted sha256:281381…`, `Making GRUB fallback permanent by rolling back to the currently booted deployment` and
   bootc's `Next boot: rollback deployment`. greenboot meant to keep the running version, but that version was already first, so
   `bootc rollback` put the other one first. The fix the analysts propose is in
   [lab-run-analysis.md](lab-run-analysis.md). Fixed on `dev` another way by E-178 and
   [D-089](../../../docs/decisions.md#d-089) (greenboot's trigger is cleared before its check; [record](../unfinalized-trigger/README.md)),
   and seen in the second lab run (E-201, VIRTUAL, [record](e201/README.md)): the boot menu stayed `*0.1.8 | 0.1.9`, TGOS cleared
   greenboot's trigger, and after one more restart 0.1.8 still ran with 0.1.9 on the list. Released 0.1.8 has neither the lock nor `back`.
   The same greenboot step can follow the removal at a shutdown on the rpm-ostree path (`after` removes a loaded listed version with
   `rpm-ostree cleanup --pending`, and greenboot's trigger stops at the same time, as the journal shows), in 0.1.8 too: read in the
   source by E-178, and seen in a VM since (E-202, VIRTUAL, [record](../rpmostree-shutdown/README.md)): on 0.1.8 the failed version
   became the default again after greenboot's forced way back; `dev` with D-089 kept the older version ([KI-116](../../../docs/known-issues.md)).
3. **Case 8, one check.** The daily update loaded 0.1.10 in front of `0.1.9 | *0.1.8`, the order case 7 left, so the check that 0.1.8
   comes right behind it failed. This is case 7's fault seen a second time; every check of case 8's own behaviour passed.

A review of these records (three reviewers, each followed by an agent that tried to refute its findings) found 35 points, all
confirmed and handled ([review-lab-run.md](review-lab-run.md)). Most were sentences elsewhere that still said the test had not run;
one turned "0.1.8 is not affected" into "not examined".

## Not shown

- *Done since:* a second lab run after the fixes for case 1 and case 7, with the start after case 7's first one. All 88 checks
  passed (E-201, VIRTUAL, [record](e201/README.md)).
- Whether rpm-ostree's cleanup and ostree's set-default behave as read in their sources in every case; the lab run saw only the cases above.
- That `pkexec` asks for the password as expected when started from `ujust` in Konsole, and that `ostree admin set-default` takes the
  index as the tests assume when the other version has local rpm-ostree changes (read in ostree's source; `ujust tgos-updates` has used the
  same call since 0.1.7, E-057).
