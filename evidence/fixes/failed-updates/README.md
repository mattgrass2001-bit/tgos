# A version that greenboot took back is not loaded again (2026-12-15, UNIT; seen once in a VM since)

`DEVELOPMENT.md` E-087, decision [D-036](../../../docs/decisions.md#d-036), known issue KI-55. Done in a cloud container without a
VM, a lab or a TPM, on `dev` at `f4b2576`. Everything here was UNIT, and greenboot's behaviour was read in its source. Since then case 8 of E-170's lab run showed the way back
once in a VM (VIRTUAL, below).

**The fault.** greenboot, which Bazzite ships and enables, takes a new version back by itself after it failed its start-up health
check at four starts (VIRTUAL with 0.1.7, [fallback.txt](../../M5/0.1.7/fallback.txt)). The daily update (`uupd`) follows
`stable`, which still names the failed version, so it loads that version again the next day, and after the next restart the PC goes
through the failed starts once more. That repeats every day until the user runs `ujust tgos-updates hold`, which also stops every
later version, security fixes included. The guide said so ([install-and-recovery.md](../../../docs/install-and-recovery.md) §6); no
test had looked at it.

**Now.** `image/files/usr/libexec/tgos/tgos-failed-updates`:

- `record`: greenboot runs it after every healthy start (`/usr/lib/greenboot/green.d/50-tgos-failed-updates`). If greenboot wrote
  in this start that it went back after failed health checks, the digest of the version it left goes on
  `/var/lib/tgos/failed-updates.json`. A listed version that has now started healthy comes off the list.
- `before UNIT` and `after UNIT`: drop-ins of `uupd.service` and `uupd-manual.service` (Bazzite's daily update and its updater app)
  run them around every update, each with its own note (`%N`), because both may run at once. If the update loaded a listed version
  for the next start, `rpm-ostree cleanup --pending` removes it again, and the journal says why. What was loaded before the update
  (by hand, to try it once more) stays. The drop-ins also order the updates after greenboot's check and give them 180 s to stop
  instead of Bazzite's 15 s, because `ExecStopPost=` runs within that time.
- The PC keeps following `stable` and its signature rule. The next version that is published has another digest and is loaded as usual.
- Nothing in it can fail a start or an update: the hook ends with `|| true`, the drop-ins use `-`, and the program catches every error.

**How it knows.** [greenboot-source.txt](greenboot-source.txt), made by [greenboot-source.py](greenboot-source.py) from the tags
v0.16.4 to v0.16.7 of github.com/fedora-iot/greenboot-rs: after its way back from failed health checks greenboot logs "Rollback
successful" and restarts; the next start finds that line in the previous start's journal and logs "FALLBACK BOOT DETECTED! ..."
before it runs `green.d`. The program reads only this start's journal of `greenboot-healthcheck.service` (`journalctl -b 0 -u ...`).
greenboot's other way back, when GRUB started another version than the loaded one, logs "GRUB kernel fallback detected" and never
"Rollback successful". It is not noted, because a choice in the boot menu looks the same; the program only logs it. The version
greenboot left is the next start's second choice after the running one, because greenboot's way back made the running one first. The
base of 0.1.7 has greenboot 0.16.4 and that of 0.1.8 0.16.6 (`evidence/M4/0.1.8/base/logs/compare/userspace.txt`). The image build
stops on any other greenboot version until a person has read it (`image/build/build.sh`).

An independent review (a second reviewer that did not write the change) asked for these points, all taken in: the stop timeout, a note
per updater, not noting GRUB's choice (at first it was noted), ordering after greenboot's check, an exact journal question in the
tests, a priority prefix only where stdout is the journal, and no claim about a uupd setting that the base's uupd 1.5.9 does not have.

## Results

- `tests/test_failed_updates.py`: 37 tests (44 since E-132, below) with a stand-in for `rpm-ostree` and `journalctl` that answers only the exact questions
  the program should ask. The deployments have the keys of rpm-ostree 2026.3's JSON ([helper.txt](../../M4/0.1.7/helper.txt), the
  list of keys). Among them: three days of updates that offer the failed version end with the good one as the next start; without the
  list the failed version starts next (the old behaviour); the next published version is loaded; a version loaded by hand before the
  update stays; both updaters at once; a retry of the update after an error; GRUB's choice is not noted; nothing is noted when the
  running version does not start next; an unreadable list skips nothing; a removal that does not work is reported; a wrong call
  changes nothing; errors never reach greenboot or the updater.
- [mutants.txt](mutants.txt): 22 changes to the program and the drop-in (27 since E-132), each noticed by at least one test. M2 and M3 (a journal
  question without `-b 0` or without the unit) are noticed because the stand-in answers only the exact question; the drop-in
  mutants (M20 to M22) only by the test that reads the drop-in. On `dev` before this change the file fails (the program, the hook and
  the drop-ins are not there). [mutants.py](mutants.py) repeats it.
- The whole suite: see [whole-suite.txt](whole-suite.txt).

## Not shown

- *Seen in the lab since (VIRTUAL; the end of this point).* A real way back with the program in place: a VM where a new version fails greenboot's check under the same address that the PC
  follows, then `uupd.service`, then the next start (VIRTUAL). `lab/image-update-test.sh fallback` cannot show it as it is: it
  moves the VM to another tag (`tgos:0.1.7`), and greenboot's way back restores the old tag, so uupd finds nothing to load there.
  Case 8 of [lab/updates-back-test.sh](../../../lab/updates-back-test.sh) (written on 2026-12-15) does it at one address:
  a third version that fails a lab-only health check, greenboot's way back, TGOS's note, the next daily update and a restart. An
  independent review found no blocker; its five low points are handled ([review-lab-case8.md](review-lab-case8.md)).
  `tests/test_failed_updates.py` runs the case with its stand-in and checks the program's words in it. It ran once
  in the lab on 2026-12-15 (VIRTUAL, E-170's run, [record](../updates-back/README.md#the-lab-run-virtual-2026-12-15)): the
  version started and failed its check four times, greenboot went back to the older version by itself, TGOS noted it, and the next
  daily update's reload was removed. One check failed, because the case began from the boot order that case 7 left ([KI-116](../../../docs/known-issues.md)).
- *Seen in a VM since (VIRTUAL, case 8 of E-170's lab run, greenboot 0.16.6); on a PC not shown:* that greenboot's binary in the base logs these words (only the source was read; building greenboot here was not allowed), and
  that `green.d` runs where it can reach `rpm-ostree status` (D-Bus) during the start.
- A shutdown or restart while an update is running on the bootc path, when rpm-ostree's service is not running: see below.
  (Corrected on 2026-12-15: this said that `ostree-finalize-staged.service` and the update's stop are not ordered. They are,
  through `basic.target`.)
- `ujust update` shows only uupd's own lines (read in Bazzite's source by the reviewer, not seen), so a user who updates that way
  does not see that a version was removed again; the journal of `uupd-manual.service` has it.
- A version that failed for a passing reason (a watchdog restart, for example) is skipped until a newer one is published or the user
  loads it by hand: `sudo bootc upgrade`, or `sudo rpm-ostree upgrade` with local rpm-ostree changes **[UNTESTED]**. If the project
  moves `stable` back to a version that is on a PC's list ([D-028](../../../docs/decisions.md#d-028)), that PC stays where it is.

## A shutdown while the update runs (2026-12-15, E-132, UNIT)

Decision [D-061](../../../docs/decisions.md#d-061). A shutdown stops the updater, and with it its `rpm-ostree upgrade`, but
rpm-ostree's service goes on loading the update without its client. `after` asked once, found nothing loaded yet, and ended. The
service could then finish loading a listed version, and ostree wrote it into the boot menu at the end of the shutdown. Now the
drop-ins order the updaters after `rpm-ostreed.service`, so the service stops only after `after`. During a shutdown, `after` waits
while rpm-ostree names an active transaction, up to 120 s, and then checks as before.

[shutdown-source.txt](shutdown-source.txt), made by [shutdown-source.py](shutdown-source.py), names the line behind each fact:

- ostree writes a loaded update into the boot menu when `ostree-finalize-staged.service` stops. That unit is ordered before
  `basic.target`, and the updaters are ordered after it, so at a shutdown the updater's stop (with `ExecStopPost=`) comes first.
- rpm-ostree cancels a transaction only if its client went away before it started.
- `rpm-ostreed.service` has no ordering against the updaters. It ends by itself 60 s after its last use.
- `rpm-ostree status --json` names the active transaction.

The versions are ostree 2026.4, rpm-ostree 2026.3, uupd 1.5.9 and systemd 262, as in the 0.1.8 base.

Results:

- `tests/test_failed_updates.py` now has 44 tests. In the new ones, the stand-in rpm-ostree finishes loading a listed version a few
  questions after the shutdown began:
  - with the wait, the version is removed again;
  - without it, the version starts next (the old behaviour);
  - without a shutdown, nothing waits;
  - the wait ends after 120 s;
  - without rpm-ostree's service during a shutdown, also when it goes away during the wait, the journal says what may happen;
  - without it outside a shutdown, it is an error as before.
- [mutants.txt](mutants.txt): M23 to M27 change the new parts, and each is noticed. The program of E-087 alone fails 6 of the 44.

An independent review (a second reviewer) found the ordering and the program sound. Its notes are taken in: an error while the
program waits is now handled like one before the wait, and D-061 says that the wait is for any transaction and how long it can
take.

Not shown:

- The order at a real shutdown, in a VM (VIRTUAL). *Seen since on the rpm-ostree path (E-202, VIRTUAL, [record](../rpmostree-shutdown/README.md)):
  at a real shutdown rpm-ostree's service was still running for the removal, and the removal came before ostree's finalization. The
  wait itself was not exercised (rpm-ostree was idle).*
- On the bootc path, `bootc upgrade` runs inside the updater and needs no service. If rpm-ostree's service is not running then, and
  starting it during the shutdown is refused (not read), a listed version that bootc loaded just before the shutdown can still
  start once.
  *Closed on 2026-12-15 by E-173 ([record](../bootc-shutdown/README.md), D-086, UNIT): systemd refuses that start (read in its
  source), and `after` then asks bootc and has ostree keep the version out of the boot menu.* *At a real shutdown in a VM the lock
  held, but greenboot then made the version the next start ([KI-116](../../../docs/known-issues.md), open), so it is not closed.*
  *Fixed on `dev` by E-178 and D-089, and seen to pass in a VM on the bootc path (E-201, VIRTUAL, [record](../updates-back/e201/README.md));
  on the rpm-ostree path, with a package layered, it held in a VM too, and 0.1.8 without it made the failed version the default again (E-202,
  [record](../rpmostree-shutdown/README.md)).*
- A transaction that runs longer than 120 s.

**A removal that was refused (E-503, 2026-12-23).** In one of four tries in a VM the listed version was still loaded after a shutdown and started again
([output](../../M4/0.1.10/first-trial/rpmostree-shutdown.txt), VIRTUAL). [ostree-lock.txt](ostree-lock.txt) has what the sources say about it: rpm-ostree gives up at once while
another program holds ostree's lock, and greenboot's `bootc status` holds it at the same moment of every shutdown. The program now tries again (KI-283, UNIT).

**The same shutdown in a VM, before and after the repair (E-507, 2026-12-23, VIRTUAL).** The case `a-failed-version-comes-again-at-the-shutdown` in `lab/edge-cases.py` takes a PC with an
added package and a version that has failed its four starts there. In each round the daily update loads that version again, and the PC is shut down before the updater has ended: while
bootc is asked all the time, or after rpm-ostree's service has ended by itself, or as an ordinary restart. The lab keeps the updater's service open after its own
work (`sleep`), so that every shutdown comes while it still runs. On a PC the second kind needs an updater that is still busy, for example with other programs, more than a minute after rpm-ostree was last used.

| Build | Rounds | Result |
|---|---|---|
| The developer build of 0.1.10, without the repair ([output](shutdown-in-a-vm/before.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51273912194)) | 2 | Round 1 (bootc asked all the time): removed. **Round 2 (rpm-ostree's service had ended): TGOS could not tell what was loaded, said so in the journal, and the version that had failed started again.** That start did not hang: the lab's version fails only through a kernel parameter, TGOS does not apply parameters during a shutdown (D-060), and so it passed the health check and left the list. The rounds after it had nothing to test |
| The same build with the repair ([output](shutdown-in-a-vm/after.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51284656194)) | 8 | The version stayed out all eight times. In five rounds TGOS removed it. In the three where rpm-ostree's service had ended, ostree kept it out of the boot menu |

So the rest of KI-55 on a PC with added packages was seen, and its repair too. **The refusal that KI-283 is about was not seen:** rpm-ostree was refused ostree's lock 0 times in the six rounds
in which it was asked to remove the version, although bootc was asked without a pause in four of them. The case asks for at least one refusal, so it ends as failed. The new tries after a refusal stay shown by unit tests only.
