# A version that greenboot took back is not loaded again (2026-12-15, UNIT)

`DEVELOPMENT.md` E-081, decision [D-035](../../../docs/decisions.md#d-035), known issue KI-53. Done in a cloud container without a
VM, a lab or a TPM, on `dev` at `f4b2576`. Everything here is UNIT, and greenboot's behaviour was read in its source, not seen.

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

An independent review (a second agent that did not write the change) asked for these points, all taken in: the stop timeout, a note
per updater, not noting GRUB's choice (at first it was noted), ordering after greenboot's check, an exact journal question in the
tests, a priority prefix only where stdout is the journal, and no claim about a uupd setting that the base's uupd 1.5.9 does not have.

## Results

- `tests/test_failed_updates.py`: 37 tests with a stand-in for `rpm-ostree` and `journalctl` that answers only the exact questions
  the program should ask. The deployments have the keys of rpm-ostree 2026.3's JSON ([helper.txt](../../M4/0.1.7/helper.txt), the
  list of keys). Among them: three days of updates that offer the failed version end with the good one as the next start; without the
  list the failed version starts next (the old behaviour); the next published version is loaded; a version loaded by hand before the
  update stays; both updaters at once; a retry of the update after an error; GRUB's choice is not noted; nothing is noted when the
  running version does not start next; an unreadable list skips nothing; a removal that does not work is reported; a wrong call
  changes nothing; errors never reach greenboot or the updater.
- [mutants.txt](mutants.txt): 22 changes to the program and the drop-in, each noticed by at least one test. M2 and M3 (a journal
  question without `-b 0` or without the unit) are noticed because the stand-in answers only the exact question; the drop-in
  mutants (M20 to M22) only by the test that reads the drop-in. On `dev` before this change the file fails (the program, the hook and
  the drop-ins are not there). [mutants.py](mutants.py) repeats it.
- The whole suite: see [whole-suite.txt](whole-suite.txt).

## Not shown

- A real way back with the program in place: a VM where a new version fails greenboot's check under the same address that the PC
  follows, then `uupd.service`, then the next start (VIRTUAL). `lab/image-update-test.sh fallback` cannot show it as it is: it
  moves the VM to another tag (`tgos:0.1.7`), and greenboot's way back restores the old tag, so uupd finds nothing to load there.
- That greenboot's binary in the base logs these words (only the source was read; building greenboot here was not allowed), and
  that `green.d` runs where it can reach `rpm-ostree status` (D-Bus) during the start.
- A shutdown or restart while an update is running: `ostree-finalize-staged.service` and the update's stop are not ordered, so the
  listed version may start once more, and greenboot then takes it back again.
- `ujust update` shows only uupd's own lines (read in Bazzite's source by the reviewer, not seen), so a user who updates that way
  does not see that a version was removed again; the journal of `uupd-manual.service` has it.
- A version that failed for a passing reason (a watchdog restart, for example) is skipped until a newer one is published or the user
  loads it by hand: `sudo bootc upgrade`, or `sudo rpm-ostree upgrade` with local rpm-ostree changes **[UNTESTED]**. If the project
  moves `stable` back to a version that is on a PC's list ([D-028](../../../docs/decisions.md#d-028)), that PC stays where it is.
