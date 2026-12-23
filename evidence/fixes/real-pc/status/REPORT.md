> Written on 2026-12-11 (the brief, or the part's report); only words about who did what changed since. Paths in it are relative to the repository's root. The state of 0.1.8 is in [docs/status.md](../../../../docs/status.md), and what is still open is in [docs/known-issues.md](../../../../docs/known-issues.md).

# Report for "status" (0.1.8 work, 2026-12-11)
The part's own report, as it was handed in: converted to Markdown, paths made relative to the repository, and words about who did what changed. **Not checked by the independent test** (it stopped early). See [docs/status.md](../../../../docs/status.md) and [docs/known-issues.md](../../../../docs/known-issues.md).

## Summary

The status check of the start now waits for the boot splash process itself, not only for the units that end it. It waits for the processes that tgos-protected-hardening recorded at the capability drop of this start, until PM-2's own scan no longer counts them. It waits only during the start, 15 s at most, and the journal says for which process and how long. PM-2 is unchanged: a process that stays still gives not_met.

In a lab VM whose real plymouthd ended 1 s late, 0.1.7's helper said not_met, like the real PC. The new helper waited 0.99 s and said met_on_virtual_tpm. 54 more starts in two series with the new helper were right as well.

The certificate warning is gone from the screen and the journal. TGOS no longer reads the certificates of the firmware's trusted list (db), because nobody used the names it collected. Where a certificate decides something, only this one warning is silenced, and a certificate that the library refuses makes SB-2, SB-3 or K-1 fail.

14 new tests all fail on 0.1.7's code, and the whole suite passes (1956 passed, 4 skipped). Both faults are documented from the real PC (PHYSICAL), but the repair is shown only in a VM (VIRTUAL). Two of about 80 VM starts did not come up, for reasons that lie before the status check; see "open".

## Proven (by the author of the change)

- PHYSICAL (read from this PC's journal, real-pc.txt): both faults on the real PC. The process ended 0.19 s after the units, and the snapshot said not_met. The certificate warning appeared at both checks.
- VIRTUAL (strace.txt): the cause. plymouthd closes its connections, so both units are over, and then exits with the graphics card still open. The kernel closes the card while the process ends: 0.01 to 0.1 s in the VM.
- VIRTUAL (2-old-slow.txt, 3-new-slow.txt): the same 1 s delay gives not_met with 0.1.7's helper, and met_on_virtual_tpm after a wait of 0.99 s with the new one. strace held the real plymouthd at its last system call for this.
- VIRTUAL (4-new-stays.txt): a process that stays, and a zombie, are waited for 15.02 s and then fail PM-2 as before. The login screen came after 6 s, multi-user.target after 21 s.
- VIRTUAL (6-new-late.txt, 8-new-general.txt): it still waits in a start of more than five minutes, and waits for nothing in General mode.
- VIRTUAL (9-series.txt, 10-restarts.txt): 54 starts with the final helper, all met_on_virtual_tpm.
- Zombie: its /proc status still lists the capabilities, and PM-2's scan counts it. The helper therefore waits until the parent has collected it (unit test with a real zombie, and 4-new-stays.txt).
- Junk, another boot id, a reused pid, no file, the time limit and the uptime limit: unit tests with real processes and PM-2's real scan. A fault inside the wait never costs the snapshot.
- VIRTUAL (7-screen.txt): no certificate warning on the screen with a serial-0 certificate in db, and all 22 checks are the same with the old and the new file.
- Unit tests with an imitation of the announced library change: a vendor certificate in db changes no verdict; such an authority or enrolled key fails closed (SB-2, SB-3 or K-1).
- Found and repaired: a certificate that loads, but whose key or name the library cannot read, ended the whole check without a verdict (two of the new tests fail on 0.1.7 with exactly that exception).
- tests-fail-on-old.txt and mutations.txt: the 14 new tests fail on 0.1.7's code, and 36 of 36 changes to the new code are noticed.
- unit-verify.txt: systemd-analyze verify accepts the unit; only its comments differ from 0.1.7's.

## Not proven

- The repair on the real PC. Only its first start of 0.1.8 can show it.
- A start of a built 0.1.8 image. In the VM the two changed Python files lay over those of the 0.1.7 image (bind mount for tgos-status.service only).
- A disk that is really encrypted. The late passphrase was imitated by a pause of 200 s before the capability drop.
- A library release that really raises the exception. The tests imitate it as the warning announces it.
- The cause of the one hang at the boot splash (08:27 UTC). It did not happen again in about 70 later starts, and there is no record except the note in the README.

## Open

- Hang at the splash (08:27 UTC, image 0.1.7, lab load 69): the splash turned for 20 minutes without network, disk reads or a journal on the disk. A reset helped. The cause is unknown. One guess, not shown: PID 1 at its early re-execution, which only Protected Gaming Mode does. If anybody sees a start stop there again, please keep that VM.
- Emergency mode on a very slow disk: the hardening runs before udev, and systemd gives /boot 45 s. In one start the hardening ended 35 s after the jobs began (normally it takes 0.25 s). The root account is locked, so the user only sees 'Press Enter to continue', which worked. udev alone also exceeded its 45 s there, so General mode might have failed too. Open decision: a longer device time limit for /boot and /boot/efi, or leave it.
- We extended the brief's uptime limit: after 180 s the helper still waits while systemd itself says that it is starting the system. A slow disk or a late passphrase makes starts longer than three minutes.
- If a process really stays, multi-user.target comes 15 s later. The login screen does not wait.
- PM-2 counts zombies. That is strict and we left it so; the helper waits for them.
- A holder that was not recorded at the drop (for example a later child of a recorded process) is counted by PM-2 but not waited for. None was seen. 'tgos status' and 'tgos attest' started by hand do not wait.
- The same library warning could still come from other places if a TPM certificate had such a serial number: src/tgos/agent/agent.py:113 and src/tgos/tpm/ekcert.py (305-320, 535, 564). We did not touch them: not this part's files, and not seen on the real PC.
- Lab: at 05:09 CST we copied our own reports out (reading only) before we had seen the note LAB-IS-BEING-REPAIRED.txt. Our VM status-boot and our big files are deleted. The small raw files, with the full journal of the emergency start (it contains ids of the VM's disk), are still in /srv/tgos-lab/work/status.
- Others who wrote to the lab's disk shortly before 04:51:50 CST should check those files.

## Needs from others (documents, lab scripts, release test)

- **file:** DEVELOPMENT.md; **change:** New log row with the next free number (log_text). Line 290: take the status check out of 'Faults that the real PC showed, to be fixed in the next version'. Lines 342-343: the wish 'the first status check must not say not_met because of the boot splash' is done in 0.1.8 (VIRTUAL), open on the real PC.
- **file:** evidence/physical/first-start-2026-12-10.md; **change:** The comments in measured.py and tests/test_certificate_reading.py point to E-064 for the certificate warning, but neither this record nor its journal.txt mentions it. Add it as a third fault: the library warns at every check about a trusted certificate whose serial number is not positive (lines in ../fixes/real-pc/status/real-pc.txt). Faults 1 and 3: repaired in 0.1.8, shown in a VM so far, with a link to ../fixes/real-pc/status/README.md.
- **file:** README.md; **change:** Lines 66-67: 'a fault of TGOS, to be fixed in the next version' becomes 'a fault of 0.1.7, repaired in 0.1.8 (shown in a virtual machine so far, [record](evidence/fixes/real-pc/status/README.md))'.
- **file:** docs/threat-model.md; **change:** Lines 251-254 (R2): since 0.1.8 the check of the start waits for the end of the processes recorded at the drop, 15 s at most; one that stays still fails PM-2 (VIRTUAL, link). 0.1.7 waited only for the units that end the splash. Remove 'To be fixed in the next version'. Lines 436-437: add that this was 0.1.7.
- **file:** docs/protected-gaming-mode.md; **change:** Lines 121-123: 'TGOS's own check during the start can come too early ... To be fixed in the next version' becomes: up to 0.1.7 it could come too early, as on the one physical PC; since 0.1.8 it waits for the end of the splash, 15 s at most (VIRTUAL, link). A 'tgos status' typed while the splash still runs does not wait.
- **file:** docs/final-report.md; **change:** Lines 189-190: move the status check out of the list 'to be fixed in the next version' and say that it is repaired in 0.1.8 (VIRTUAL). Lines 15 and 89 mention the same fault.
- **file:** docs/architecture.md; **change:** Lines 610-611: 'a fault of TGOS, to be fixed in the next version' becomes 'a fault of 0.1.7, repaired in 0.1.8 (shown in a VM so far)'.
- **file:** docs/vendor-submission.md; **change:** Line 420: 'to be fixed in the next version' becomes 'repaired in 0.1.8 (shown in a virtual machine so far)'. Line 16 mentions the same fault.
- **file:** docs/brief-coverage.md; **change:** Line 43: 'a fault of TGOS that is still to be fixed' becomes 'a fault of 0.1.7, repaired in 0.1.8 (shown in a VM so far)'.
- **file:** docs/requirements-matrix.md; **change:** Line 197 (TGOS-PM-2): 'To be fixed in the next version.' becomes 'Since 0.1.8 that check waits for the end of the splash ([evidence](../evidence/fixes/real-pc/status/README.md)) [virtual].'
- **file:** docs/install-and-recovery.md; **change:** Lines 271-273: the cause 'that check can come a moment before the boot splash ends' holds for 0.1.7 and older. From 0.1.8 on, a PM-2 that fails in the dashboard right after the start is a finding: `journalctl -b -u tgos-status` names the process. Line 583: the same.
- **file:** docs/physical-validation.md; **change:** Lines 171-173: 'TGOS's own check during the start can hit that moment' holds up to 0.1.7. New step for the first start of 0.1.8: do not press Refresh; `journalctl -b -u tgos-status` should say 'waited 0.x s for the end of processes ...: PID:plymouthd' (or nothing, if the splash was gone in time), no CryptographyDeprecationWarning, and the dashboard should show MET.
- **file:** evidence/README.md; **change:** An index line for fixes/real-pc/status: the status check of the start and the certificate warning, 0.1.8, VIRTUAL, with the lines of the real PC (PHYSICAL).

## Files changed

- src/tgos/dashboard/helper.py
- src/tgos/policy/measured.py
- packaging/dashboard/tgos-status.service
- packaging/dashboard/README.md
- tests/test_dashboard_helper.py
- tests/test_dashboard_packaging.py
- tests/test_certificate_reading.py
- evidence/fixes/real-pc/status/

## Proposed DEVELOPMENT.md row

**0.1.8: the check of the start waits for the boot splash itself, and the certificate warning is gone (VIRTUAL).** Both faults come from the first start on the real PC (E-064, PHYSICAL, [its journal](evidence/fixes/real-pc/status/real-pc.txt)).

(a) The dashboard said NOT MET after an honest start. PM-2 counts processes from before the capability drop, and the check waited only for the units that end the splash. plymouthd closes its connections, so the units are over, and then exits with the graphics card still open. The kernel closes the card while the process ends: 0.19 s on the real PC, 0.01 to 0.1 s in the VM ([strace](evidence/fixes/real-pc/status/strace.txt)). The helper now waits for the processes that tgos-protected-hardening recorded in this start, until PM-2's own scan no longer counts them: only during the start, 15 s at most, and the journal says for what and how long. PM-2 is unchanged.

(b) `tgos status` printed a warning of the cryptography library, because the firmware trusts a certificate whose serial number is not positive. The certificates of `db` are no longer read, because nobody used their names. Where a certificate decides something, only this one warning is silenced, and one that the library refuses makes SB-2, SB-3 or K-1 fail.

**Result:** [record](evidence/fixes/real-pc/status/README.md). One lab VM with the image of 0.1.7, the changed files laid over the installed ones. With the real plymouthd held for 1 s, 0.1.7's helper says `not_met` like the real PC; the new one waits 0.99 s and says `met_on_virtual_tpm`. A process that stays: 15 s, then `not_met`. 54 more starts in two series were right. With a test certificate (serial number 0) in db the warning is gone and all 22 checks are the same. 14 new tests, all 14 fail on 0.1.7's code; 36 single changes to the new code are all noticed; whole suite 1956 passed, 4 skipped.

**Notes:** Found on the way: a certificate whose key or name the library cannot read ended the whole check without a verdict; it now fails closed. Not shown: the real PC, a built 0.1.8 image, a really encrypted disk. Two of about 80 VM starts did not come up while the lab was overloaded, both before the status check runs: one hung at the splash for 20 minutes (cause unknown, not seen again in about 70 starts), one ended in emergency mode, because `/boot` has 45 s to appear and the hardening, which runs before udev, ended 35 s after the jobs began ([journal](evidence/fixes/real-pc/status/11-emergency.txt)). The lab's disk failed at 04:51:50 CST. The reports were read back after the repair and agree with what had been printed before the failure.

## Evidence

- `evidence/fixes/real-pc/status/README.md`: The overview: both faults, causes, repairs, all starts in a table, the two starts that went wrong, what is not shown
- `evidence/fixes/real-pc/status/real-pc.txt`: PHYSICAL: the journal of the first real PC with both faults (units over at 11.887 s, check began at 11.898 s, plymouthd gone at 12.078 s, not_met; the certificate warning at both checks)
- `evidence/fixes/real-pc/status/2-old-slow.txt`: VIRTUAL: 0.1.7's helper, the splash ends 1 s late: not_met, PM-2 names plymouthd, the dashboard says NOT MET
- `evidence/fixes/real-pc/status/3-new-slow.txt`: VIRTUAL: the new helper, the same delay: waited 0.99 s, met_on_virtual_tpm, the login screen does not wait
- `evidence/fixes/real-pc/status/4-new-stays.txt`: VIRTUAL: a process that stays, and a zombie: 15.02 s, gave up, not_met; both are named in the journal
- `evidence/fixes/real-pc/status/6-new-late.txt`: VIRTUAL: a start of more than five minutes (200 s pause before the capability drop): it still waits
- `evidence/fixes/real-pc/status/7-screen.txt`: VIRTUAL: sudo tgos status with a serial-0 certificate in db: the warning with 0.1.7's file, none with the new one, all 22 checks the same
- `evidence/fixes/real-pc/status/9-series.txt`: VIRTUAL: 12 starts in a row, every second one with the late splash, all met_on_virtual_tpm
- `evidence/fixes/real-pc/status/10-restarts.txt`: VIRTUAL: 42 starts without and with limits on processor and disk, all met_on_virtual_tpm, none needed the wait; its last line is the start that ended in emergency mode
- `evidence/fixes/real-pc/status/11-emergency.txt`: VIRTUAL: the journal of the start that ended in emergency mode on the overloaded disk (screen: emergency.png in the same folder)
- `evidence/fixes/real-pc/status/strace.txt`: VIRTUAL: why the units are over first: plymouthd exits with the graphics card still open
- `evidence/fixes/real-pc/status/tests-fail-on-old.txt`: With the code of 0.1.7: 14 failed (the 14 new tests), 24 passed; with the new code 38 passed
- `evidence/fixes/real-pc/status/mutations.txt`: 36 single changes to the new code, each noticed by a test
- `evidence/fixes/real-pc/status/unit-tests.txt`: The whole suite at 11:20 UTC with all sections' work in the tree: 1956 passed, 4 skipped