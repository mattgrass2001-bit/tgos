# A shutdown during the daily update on rpm-ostree's path: 0.1.8 makes the failed version the default again, `dev` does not (E-202, VIRTUAL, 2026-12-15)

**Released 0.1.8 has KI-116 on rpm-ostree's path, and the fix on `dev` (D-089) holds there.** The setup: a PC with a package added by
`rpm-ostree install`, a version that greenboot took back after failed health checks, and a shutdown while the daily update has just
loaded that version again.
- **On 0.1.8:** greenboot's shutdown unit named the loaded version as the next start, and TGOS's `after` hook removed it from rpm-ostree
  a moment later. At the next start greenboot took the running version for GRUB's fallback and ran `rpm-ostree rollback`, which put the
  failed version first. The start after it ran the failed version. It failed its check, and greenboot restarted it by itself until
  its counter ran out (four failed starts by greenboot's source and the run's timing; the run did not list them, E-203's run did: four). Then greenboot gave
  up with "manual intervention required - no rollback trigger". When the test stopped the VM, the failed version ran and was the
  default. Later restarts were not watched. From greenboot's GRUB fragment (THEORETICAL): the next restart starts the older version
  once, because the counter is at 0, and the restart after it the failed version again.
- **On `dev` at `ca69862`:** the same race happened in the second try. TGOS cleared greenboot's trigger before greenboot's check,
  greenboot did not take the start for a fallback, and the older version kept running over two more starts.

**Level: VIRTUAL**, in the development PC's lab. Nothing ran on a PC. Two runs of each image; the first was spoiled by the test itself
(below).

## The test

[lab/rpmostree-shutdown-test.sh](../../../lab/rpmostree-shutdown-test.sh) `--from m6-protected-0.1.8 IMAGE`, run by
[e202.sh](e202.sh) for `localhost/tgos:0.1.8` (the lab's build of 0.1.8 from its release run, `16637ba2…`) and then for
`localhost/tgos:dev` (`dev` at `ca69862`, with D-089's drop-in, `839f0b6e…`; E-201's image).

It makes two images from IMAGE, `older` (its own version) and `failing` (the next TGOS number, a day later). It serves them signed at
one lab address and reverts `tgos-dev` to `m6-protected-0.1.8`. Then:
1. The VM follows the address and gets `cowsay` layered, so bootc refuses it and uupd takes rpm-ostree's path.
2. The daily update loads the failing version. A lab-only health check fails in it (known by the image digest rpm-ostree names), greenboot
   goes back after four starts, and TGOS notes the version (D-036).
3. Control: the daily update loads it again and TGOS removes it at once (KI-55's fix on this path).
4. The case: the daily update loads it again; the lab holds the updater after its own command (a drop-in in `/run`), so that TGOS's
   `after` hook runs only at the shutdown; the VM restarts. Greenboot's unit and TGOS's cleanup are not ordered at the shutdown,
   so which one reads the deployments first is a race. The test tries up to four times, until greenboot's unit names the loaded
   deployment. Then it watches the next two starts.

With a layered package greenboot 0.16.6 works as on rpm-ostree ("System detected as rpm-ostree (status.booted.image is null or
absent)"). It names the loaded deployment by rpm-ostree's checksum, not by the image digest, and the test reads that checksum too.

The script was reviewed before its first run: seven findings, all confirmed and changed ([review-script.md](review-script.md)). The
records were reviewed after the runs ([review.md](review.md)). It is not changed in
`lab/updates-back-test.sh`, which the updates thread also edits.

## Run 1 (both images): the test read the wrong part of the journal

[run1/](run1/) ([e202-run1.log](run1/e202-run1.log)). The test cut the journal of the shutdown at the line "Stopping uupd.service".
systemd writes no such line when it stops a oneshot unit that is still starting, so the excerpt was empty. Both images ended in
RESULT: FAIL ("no 'It was removed again'", "the race was not reproduced") for that reason alone. All the steps before it passed on both.

The VM's own journal of the `dev` run's shutdown, read afterwards ([dev-shutdown-journal.txt](run1/dev-shutdown-journal.txt), with
[e202-journal.sh](run1/e202-journal.sh)), shows what happened:
- at 19:18:24.442 greenboot's unit asked rpm-ostree;
- at 19:18:24.460 it logged "Setting rollback trigger for deployment: a34d5f71…", the loaded checksum;
- at 19:18:24.473 TGOS's `after` began rpm-ostree's cleanup, and at 19:18:28.759 it logged "It was removed again";
- at the next start TGOS logged "greenboot's trigger names a34d5f713ce3ac3b484 as the next start, but 63f8856f12ddb0e3f08 runs and is the
  boot menu's first entry: the update was not written into the boot menu at the last shutdown", and greenboot's check passed without a
  fallback.

The 0.1.8 run's journal was lost when the VM was reverted for the `dev` run. The test now reads the journal of the shutdown from the
moment of the restart on, and tries the race up to four times.

## Run 2

[e202-run2.log](e202-run2.log), [0.1.8/vm.txt](0.1.8/vm.txt), [dev/vm.txt](dev/vm.txt).

| | 0.1.8 | `dev` (`ca69862`) |
|---|---|---|
| Steps 1 to 3 | all passed: `cowsay` layered, uupd on rpm-ostree's path, greenboot's way back from the failing version (four failed starts), TGOS's note, and the control removal | the same |
| The race (step 4) | in the first try: greenboot "Setting rollback trigger for deployment: 13895ad7…" at 19:42:38.572, TGOS's cleanup begun at 19:42:38.602, "It was removed again" at 19:42:42.390; ostree "No deployment staged for finalization" | first try: greenboot read after the cleanup (no trigger); second try: the race happened |
| The next start | greenboot: "GRUB kernel fallback detected: expected deployment 13895ad7…, booted 0a73a89e…", "Deployment manager 'rpm-ostree' detected, attempting rollback", "Rollback to previous deployment completed successfully". The VM ran 0.1.8, but the boot menu read `0.1.9 \| *0.1.8` | TGOS: "... was not written into the boot menu at the last shutdown"; no "GRUB kernel fallback detected"; boot menu `*0.1.8 \| 0.1.9` |
| The start after it | the failing 0.1.9 ran and failed its health check; greenboot restarted it until its counter ran out (four starts by its source; the run did not list them), then "Boot counter exhausted but no rollback trigger set ... - manual intervention required", grubenv `boot_counter=0`; boot menu `*0.1.9 \| 0.1.8` when the test stopped the VM | 0.1.8 ran |
| Result | RESULT: FAIL (5 checks: the trigger was not cleared, greenboot took the start for a fallback, the boot menu, the start after it, the last start) | RESULT: PASS (29 checks) |

On 0.1.8 the failed version stayed on TGOS's list (`0.1.9#948098366320/greenboot`) the whole time. The list only keeps updates from
loading it. It cannot stop greenboot's own `rpm-ostree rollback`.

## What it means for a PC with 0.1.8 and an added package

This needs three things together: a version that greenboot took back, and that `stable` still names (KI-55); a daily update that
loads it again; and a shutdown or restart while the updater still runs after that. Then greenboot's unit has to win a race of a few
tens of milliseconds. In the lab it won in 5 of 7 tries (E-202: 3 of 5, lost run 1 on 0.1.8, read from its next start, where
greenboot saw no fallback on an image without the fix, and the first try of run 2 on `dev`; E-203: 2 of 2). If all of that happens, the failed version becomes the
default again after the next restart, and greenboot no longer takes it back: it reports a failed health check and asks for manual
intervention. The way out is the one the guide gives for 0.1.8: start the previous version from the boot menu, run
`ujust tgos-updates hold`, and restart. `hold` drops packages added with rpm-ostree, and asks first. E-202 did not try it; E-203
did, in a VM, and it worked ([record](0.1.8-guide/README.md)). The development PC has an added package, so once it runs 0.1.8 it is on this path. The fix helps
only once the PC runs a version that has it: if that version is the one that fails its health check, greenboot returns the PC to
0.1.8, which is still exposed.

## Not shown

- A PC (PHYSICAL).
- *Shown since:* 0.1.8's way out of this state (E-203, VIRTUAL, [record](0.1.8-guide/README.md)).
- What later restarts do after greenboot gave up (from greenboot's GRUB fragment above, not run).
- How often greenboot's unit wins the race on real hardware. In the lab it won 5 of 7 tries (with E-203's two).
- A version that a person left with `back` (only on `dev`) on this path. The fix does not depend on which list named the version.
- The NVIDIA image.

## 0.1.10 (2026-12-23, VIRTUAL, E-505, E-506 and E-509)

On 0.1.10's base TGOS's cleanup was faster than greenboot in twelve tries of twelve: four each with [candidate 2](../../M4/0.1.10/second-trial/rpmostree-shutdown.txt),
[candidate 3](0.1.10/first-run-no-answer.txt) and [candidate 4](0.1.10/candidate-4-first-run-no-answer.txt), the image that is released. The failed version was removed each time, but the case was not
answered. A later run of candidate 3 had the other order in its second try and passed with 29 checks ([candidate-3.txt](0.1.10/candidate-3.txt)).

A later run of candidate 4 ([vm.txt](0.1.10/vm.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51375687652)) answers it too, and ends as failed for another reason:

- **Try 1: the failed version was not removed at the shutdown and started again.** Four starts failed their check, and greenboot went back to the older version by itself. That is [KI-283](../../../docs/known-issues.md), which 0.1.8 and 0.1.9
  have too and which is repaired for the version after 0.1.10. The journal of that shutdown is not in the output, so its reason is not known here. Try 2 fell into those starts and says nothing.
- **Try 3: the order that the case asks about.** From the third try on the lab holds TGOS's cleanup back until greenboot has named a version. greenboot named the loaded version, TGOS removed it and cleared
  greenboot's trigger at the next start, and the older version ran in that start and in the one after it. All checks of this part passed.
