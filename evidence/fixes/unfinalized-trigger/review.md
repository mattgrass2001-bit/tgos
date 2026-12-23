<!-- The independent reviewer's report on E-178 (first version of the change, commit dcc2fa9), copied as it was written, with local paths replaced and words about who did the work changed. What was changed for each finding is in README.md. -->

# Independent review of KI-116 / D-089 / E-178 (commit dcc2fa9)

Reviewer: independent, 2026-12-15, cloud container. Nothing in the repository was changed. Copies and fetched sources are under
(the reviewer's scratch folder, not kept) Upstream sources fetched on 2026-12-15 are in (the reviewer's scratch folder, not kept)

Commands run (all from the repository unless said):

- `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_unfinalized_trigger.py tests/test_failed_updates.py` -> 177 passed.
- `python3 -I evidence/fixes/unfinalized-trigger/mutants.py` -> 20 of 20 caught (each run now shows 29 tests, see F5).
- The whole suite `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/` -> 4601 passed, 53 skipped.
- `python3 image/build/rollback-check.py --root (the reviewer's scratch folder, not kept)` -> exit 0.
- Reviewer's planted faults: `(the reviewer's scratch folder, not kept)`, `my_mutants2.py`, output `my_mutants.txt`;
  probe for F1: `(the reviewer's scratch folder, not kept)`.

## Findings

(written as the review goes; severities: blocker / high / medium / low)

### F1 (medium: rare, but it turns greenboot's own way back off): clearing the trigger during greenboot's counting run

- **Place:** `image/files/usr/libexec/tgos/tgos-failed-updates`, `unfinalized()` (around line 498-519 of the committed file, the
  `clear_trigger()` call); `tests/test_unfinalized_trigger.py::test_only_the_two_variables_of_the_trigger_are_cleared`, which sets
  `boot_counter=2, boot_success=0` and asserts the clear, so the test fixes this behaviour in place.
- **What is wrong:** `greenboot_next_deployment_id` has two jobs in greenboot 0.16.4 to 0.16.7, and the change and its records see only
  the first one. (1) GRUB-fallback detection at the first start (`detect_grub_fallback`). (2) It is the condition for greenboot's
  normal way back after the counter runs out: at counter 0, a failed check rolls back only when the id (or the legacy trigger) is set,
  otherwise it logs "Boot counter exhausted but no ... set - manual intervention required" and stops
  (`evidence/fixes/boot-counting/sources/v0.16.7-main.rs` lines 494-528, `v0.16.4-main.rs` lines 393-428). The id normally stays set
  through the whole counting run because only a passing check clears it. The 0.1.8 lab run agrees that the way back happens in
  the 4th start of the failing version itself (counter 0), i.e. through this path, not through GRUB's `default=1`: four starts of
  the new version, the 4th ending with a restart (`evidence/M5/0.1.8/fallback.txt`, "start -4" to "start -1"); the record's lines are
  trimmed, so greenboot's "Rollback successful" itself is not in it.
  If an unfinalized staged deployment X exists at the shutdown of a start in a counting run (the failing version B is running and is the
  default), greenboot's trigger unit overwrites the id with X. At the next start `unfinalized` sees id X != B and B default, and
  clears it. greenboot then counts down without an id, and at counter 0 it does not go back ("manual intervention required"). After a
  restart by hand GRUB starts entry 1 once (counter -1), its check passes and clears the counter, and B is still the default: the cycle
  repeats. Without the step greenboot 0.16.x would swap B and A at once (GrubFallback), which in this sub-case is the wanted direction.
  How X can get there, and how likely it is: the daily update cannot do it, because TGOS orders `uupd.service` (and
  `uupd-manual.service`) `After=greenboot-healthcheck.service` (`image/files/usr/lib/systemd/system/uupd.service.d/20-tgos-failed-updates.conf`),
  and greenboot queues the restart before its unit ends, so an updater never starts in a start whose check fails. What is left: a person
  or another program that stages an update during such a start (`bootc upgrade --download-only`, `rpm-ostree upgrade
  --lock-finalization`), or a finalization that fails at that shutdown. So the likelihood is very low; the impact, when it happens, is
  that greenboot never takes the failing version back and the PC needs a person (in every round of four starts the last one stops
  with "manual intervention required", and a restart by hand starts the older version once).
  A second, smaller case of the same kind: greenboot names the staged deployment at the shutdown by the running deployment's manager.
  After `rpm-ostree reset` (local changes removed) the update is named by rpm-ostree checksum at the shutdown and by image digest at
  the next start, so the update that did start and is the default has id != name; `unfinalized` clears it (better than greenboot's
  forced swap, which would undo the reset, but greenboot can then no longer take that update back after four failed checks), and its
  journal line then says something untrue ("the update ... was not written into the boot menu at the last shutdown"). bootc's status
  names both (`booted.image.imageDigest` and `booted.ostree.checksum`), so this case can be told apart.
- **Evidence:** reviewer's probe `(the reviewer's scratch folder, not kept)` (uses the committed test helpers):
  env `{greenboot_next_deployment_id: X, fallback: 1, boot_counter: 2, boot_success: 0}`, deployments `[B booted, A]` ->
  after `unfinalized`: `{boot_success: 0, boot_counter: 2}` (id gone, counter kept), logged "the update ... was not written into the
  boot menu". greenboot's `main` (unreleased, `(the reviewer's scratch folder, not kept)` lines 355-381 and 472-479) has the same
  behaviour, so "as greenboot's main does" is true, but it inherits this weakness.
- **Suggested fix:** leave the trigger to greenboot when `boot_counter` is set (a counting run is in progress: the running deployment
  has already failed a check, so greenboot's swap goes the right way), and log that; turn the committed test into the opposite
  assertion and add a test for it. Alternatively, during a counting run replace the id with greenboot's name of the running deployment
  and clear only `fallback`, so that greenboot's counter path keeps its trigger. In either case, D-089 "Consequences" and KI-116
  should say that the id is also greenboot's condition for its way back after four failed checks, and what the step does to it.

### F2 (low): `/boot`'s state is not read the way greenboot 0.16.7 reads it, and the docstring says it is

- **Place:** `image/files/usr/libexec/tgos/tgos-failed-updates`, `boot_writable()` (docstring: "greenboot reads /proc/mounts the same
  way (src/lib/mount.rs)"); `tests/test_unfinalized_trigger.py::test_an_option_that_only_contains_ro_is_not_read_as_read_only`
  (comment "greenboot's own test is `contains("rw") && !contains("ro")`"); `mutants.py` fault "reads ro as a part of any option, as
  greenboot does".
- **What is wrong:** three differences from greenboot:
  1. TGOS takes the **first** `/boot` line of `/proc/mounts`. greenboot 0.16.7 takes the **last** one, on purpose: "Later entries are
     mounted on top of earlier ones (e.g. an automounted /boot is listed as autofs first, then the real filesystem), so the last /boot
     entry is the effective one" (`evidence/fixes/boot-counting/sources/v0.16.7-mount.rs` lines 23-34; 0.16.4/0.16.6 take the first).
     With an automounted `/boot` (systemd-gpt-auto / XBOOTLDR), TGOS sees the autofs line (always `rw`), does not remount, and the
     write fails when the real `/boot` is read-only; then greenboot 0.16.7 does its forced swap and KI-116 stays.
  2. The "contains" comment is true only for 0.16.4 to 0.16.6; 0.16.7 compares whole options (`any(option == "rw")`).
  3. With no `/boot` line, greenboot fails (`MountInfoError`) and writes nothing; TGOS writes without a remount (harmless: only
     reached when grubenv was readable and listed a trigger).
- **Evidence:** reviewer's planted fault R4 (read the last `/boot` line instead of the first) passes all 177 tests
  (`(the reviewer's scratch folder, not kept)`): nothing tests more than one `/boot` line. The lab VMs never remounted: greenboot logged
  "Initial /boot mount state: rw" in every recorded start (`evidence/M5/0.1.8/layered-update/layered-update.txt` line 474 and the
  fallback records), so this path is UNIT only.
- **Impact:** low. TGOS is installed by Anaconda, which writes `/boot` into `/etc/fstab` (one line in `/proc/mounts`).
- **Suggested fix:** take the last `/boot` line, as 0.16.7 does; correct the docstring and the test comment (name the versions); add a
  test with an autofs line followed by a read-only ext4 line.

### F3 (low): the paths of two constants are never tested; a wrong one disables the fix silently

- **Place:** `tgos-failed-updates` `OSTREE_BOOTED = Path("/run/ostree-booted")`, `MOUNTS = Path("/proc/mounts")`; the test fixture
  `fu` replaces both (`monkeypatch.setattr(m, "OSTREE_BOOTED", ...)`, `... "MOUNTS" ...`).
- **What is wrong:** a typo in either path passes every test. With a wrong `OSTREE_BOOTED` the step returns 0 at every start and does
  nothing, without a word in the journal; with a wrong `MOUNTS` every clear fails (FileNotFoundError, logged at priority 3). Only the
  lab's case 7, which has not run, would see it. (`GRUBENV` is covered: the stand-in matches the exact `grub2-editenv` command.)
- **Evidence:** planted faults R1 (`/run/ostree-booted.no`) and R2 (`/proc/mount`): 177 passed each
  (`(the reviewer's scratch folder, not kept)`).
- **Suggested fix:** one test that the module's constants are greenboot's paths (`/run/ostree-booted` from `handler.rs`
  `detect_os_deployment`, `/proc/mounts` from `mount.rs` `MOUNT_INFO_PATH`, `/boot/grub2/grubenv` from `grub.rs` `GRUB_PATH`).

### F4 (low): no test that the "cleared" line is written only after a successful write

- **Place:** `unfinalized()`, the `log(4, "the update ... was not written into the boot menu ...")` after `clear_trigger()`;
  `test_boot_is_made_read_only_again_when_the_write_fails` checks the remount but not the journal.
- **What is wrong:** the order is right today, but a change that logs before writing is not caught. The lab case relies on this line
  (`says "$o" "was not written into the boot menu at the last shutdown"`) as proof that TGOS cleared the trigger.
- **Evidence:** planted fault R3b (log first, then `clear_trigger()`): 177 passed.
- **Suggested fix:** in the failed-write test, assert that no logged line says "is cleared" and that the last line has priority 3.

### F5 (low): the committed mutant output is not from the committed tests

- **Place:** `evidence/fixes/unfinalized-trigger/mutants.txt`, cited by the README ("20 planted faults ... all caught (output)") and
  by E-178.
- **What is wrong:** every line of the committed output totals 28 tests (e.g. "5 failed, 23 passed"); the committed test file has 29
  (`--collect-only`: 29; `old-code.txt`: 24 + 5 = 29). The output was made before the last test was added.
- **Evidence:** re-run on dcc2fa9: `python3 -I evidence/fixes/unfinalized-trigger/mutants.py` -> 20 of 20 caught, each with 29 tests
  ("5 failed, 24 passed", ...). The result holds; the file is stale.
- **Suggested fix:** run it again and commit the new output.

### F6 (low): "the unit's own mount namespace" overstates what PrivateMounts= gives

- **Place:** the drop-in's comment ("ExecStartPre= runs in this unit's own mount namespace (PrivateMounts=yes), where greenboot itself
  makes /boot writable for a moment"), `clear_trigger()`'s docstring, D-089 ("inside the unit's own mount namespace"), the build check's
  message ("would remount /boot for the whole PC").
- **What is wrong:** (a) systemd sets up a new private mount namespace for each command it starts (`exec_invoke` ->
  `apply_mount_namespace` for every command, `src/core/exec-invoke.c` line ~5618 on systemd `main`; `ExecSharedRuntime` keeps only
  network, IPC and user namespaces, `src/core/execute.h` lines 135-141), so the step and greenboot do not share one; nothing depends on
  that, because the trigger is on disk. (b) `mount -o remount,rw /boot` without `bind` changes the filesystem's superblock, which all
  namespaces share; the later `remount,bind,ro` restores only the per-mount flag in the private namespace. So after the step the ext4
  superblock of `/boot` stays writable, and the host's `/boot` stays read-only only through its own per-mount flag. greenboot's
  `with_boot_rw` does exactly the same at every start (`set_boot_status`), so the step adds no new exposure.
- **Suggested fix:** wording only: "in a private mount namespace (PrivateMounts=yes: systemd gives each command of the unit its own),
  as greenboot does; like greenboot's, the remount leaves the filesystem itself writable, and only the per-mount flag is restored".

### F7 (low): case 7's new comment says the wrong version would start, and one new check does not tell fix from fault

- **Place:** `lab/updates-back-test.sh` case 7, lines ~377-386.
- **What is wrong:** (a) "the start after this one would run neither": in case 7 the boot menu is `A | B` and the locked update is a
  second copy of B, so greenboot's swap without the fix makes **B**, the newer version that `back` left, the next start. (b)
  `says "$o" "greenboot trigger: none"` passes with and without the fix: greenboot clears both variables after its forced rollback
  (`v0.16.7-main.rs` lines 399-408) and the id after a passing check. The checks that do tell are the TGOS line, the
  `lacks "GRUB kernel fallback detected"`, the existing `expect_state` right after the restart and the new one after the next restart.
  That is enough to see fault and fix; only the comment and the label of the "none" check overclaim.
- **Suggested fix:** "...the start after this one would run the newer version, which `back` left"; label the "none" check as a
  consistency check, not as proof of the fix.

### F8 (low): a second writer of grubenv at the same time (pre-existing class, slightly wider)

- **Place:** the drop-in (no ordering) vs `tgos-bootentries.service` (`ExecStart=/usr/bin/tgos mode --boot-sync`, `After=local-fs.target`).
- **What is wrong:** `tgos mode --boot-sync` reads grubenv and later replaces the whole file with its copy (`src/tgos/mode.py`
  `boot_sync`, `write_grubenv`: temp file + rename). Nothing orders it against greenboot's health check. If it reads before the step
  clears and writes after, the trigger comes back and greenboot does the forced swap (KI-116 again). It writes only in a General-mode
  start in which GRUB could not clear `next_entry`, so the chance is tiny; greenboot's own writes have the same race today.
- **Suggested fix:** optional: `After=tgos-bootentries.service` in the drop-in's `[Unit]` (the check then waits for that unit, at most
  its 2 min timeout), or note the race in D-089.

## Checked and found right

- **Order and failure handling.** `ExecStartPre=` finishes before `ExecStart=`; greenboot reads its trigger only in `ExecStart=`
  (`health-check`), so the step always runs first. The `-` prefix keeps a failing step from stopping the check (exit 1 on any
  exception, logged at priority 3). The drop-in directory name is right, and the test pins the exact line (`+` or `ExecStartPost=`
  are caught).
- **Timing.** `greenboot-healthcheck.service` is `Type=oneshot` without `TimeoutStartSec=` (no start timeout). The step is bounded by
  its own timeouts: on the bootc path at most 10 + 30 + 10 + 10 + 10 = 70 s, on the rpm-ostree path 100 s; normally well under a second.
  `multi-user.target` and `boot-complete.target` wait for the check (a target is ordered after what it wants), so the step adds at most
  these times to that wait (the display manager's own ordering was not read). greenboot itself calls bootc several times without any
  timeout. No risk of a blocked boot.
- **Naming as greenboot does.** bootc path when `status.booted.image` is not null (greenboot: `.filter(|v| !v.is_null())`), id =
  `booted.image.imageDigest`; greenboot asks `bootc status --booted --json`, TGOS `bootc status --format=json`, and `--booted` only
  filters slots after the same `get_host()` (`(the reviewer's scratch folder, not kept)` lines 529-541), so the field and its
  failures are the same. rpm-ostree path: the booted deployment's `checksum`. Only differences: greenboot trims the stored value
  (`grub.rs` `get_grub_str_var`), TGOS does not (planted fault R5 survives; greenboot never writes whitespace there).
- **"Default" as greenboot's `main` decides it** (`(the reviewer's scratch folder, not kept)` `is_booted_default`,
  `parse_bootc_booted_is_default`, `parse_rpm_ostree_booted_is_default`): bootc `!rollbackQueued`, refused when not a boolean;
  rpm-ostree: the first deployment that is not staged is the booted one. bootc 1.17.1, which the lab records show
  (`evidence/M5/0.1.8/github-update/tgos-iso-bootc-status.txt`, `"rollbackQueued":false`), computes it as
  `rollback.index() < booted.index()` among deployments of the running stateroot with the staged one removed (tag v1.17.1
  `crates/lib/src/status.rs` lines 351-363), and always serializes it (`spec.rs`: `#[serde(default)] pub rollback_queued: bool`).
- **Cases left to greenboot, as they must be:** a real GRUB fallback and a menu choice of entry 1 (the running deployment sorts after
  the default: `rollbackQueued` true / not the first entry); a menu choice of a pinned entry further down (bootc's rollback slot is the
  default one, index 0, so queued is true); KI-115's untrusted new kernel (entry 1 starts). A staged deployment present at that start is
  skipped on both paths. A deployment of another stateroot first in the menu is decided as greenboot's `main` decides it (documented
  in D-089). The cross-path case (`rpm-ostree reset` between shutdown and start) is cleared instead of greenboot's wrong forced swap;
  see F1 for what that costs.
- **The case it fixes is hit.** At the start after D-086's lock (or `--download-only`, or a failed finalization) the old default runs,
  bootc reports `rollbackQueued:false`, the id differs, and the step clears both variables before greenboot reads them. greenboot
  0.16.4 to 0.16.7 then takes `NormalBoot` (`detect_grub_fallback` returns false without an id). A staged deployment does not survive
  the restart (ostree keeps its state in `/run/ostree/staged-deployment`), so the next start is not affected.
- **Journal words.** The step's lines contain neither "FALLBACK BOOT DETECTED!" nor "GRUB kernel fallback detected" (what `record`
  reads) nor "Rollback successful" (what greenboot's `check_previous_rollback` reads in the previous start's journal). A side effect
  in TGOS's favour: after greenboot's own counter-path way back, a stale trigger written at that reboot is cleared and greenboot can
  still reach `PreviousRollback`, so `record` notes the failed version (greenboot's `main` would not).
- **TPM, verifier, anti-cheat.** The step uses no TPM and changes nothing measured in the running start. Clearing `fallback` gives the
  next start the same grubenv as greenboot's own clear (both branches of greenboot clear it), so PCR 8 sees the usual
  `[ -z  ]` / `set fallback=tgos-enroll-key` of TGOS's block, and KI-115's key entry is GRUB's fallback again. grubenv's content is
  measured into PCR 9 (`load_env -f` without `--skip-sig`; event log line 807 of the 0.1.8 vectors), but it changes at every start
  anyway (`boot_success`), and the verifier uses PCR 9 labels for consistency only (`src/tgos/policy/measured.py` line 41). Nothing an
  anti-cheat sees changes.
- **/boot remount** uses greenboot's own two commands (`remount,rw`, then `remount,bind,ro`) and restores read-only in a `finally`;
  see F2 and F6 for the differences.
- **Build checks.** `PrivateMounts=yes` is a line of `greenboot-healthcheck.service` at the three saved tags (v0.16.4, v0.16.6, v0.16.7), and
  `grub2-editenv` is needed by greenboot too. `python3 image/build/rollback-check.py --root (the reviewer's scratch folder, not kept)`:
  "only TGOS's helpers and 2 read recipes roll back, rebase or switch, and only 4 read places can take kernel parameters away", exit 0.
- **Tests.** `tests/test_unfinalized_trigger.py` + `tests/test_failed_updates.py`: 177 passed. Against the old program (HEAD~1's
  `image/files`): 24 failed, 5 passed, as `old-code.txt` says. The author's 20 planted faults: all caught on re-run. The whole suite:
  4601 passed, 53 skipped (`tests/ bench/tests/`, 192 s). The stand-in's bootc JSON computes `rollbackQueued` the way bootc does.
  Reviewer's planted faults (`(the reviewer's scratch folder, not kept)`): caught R7 (F1's guard: one test asserts the clear during a counting run),
  R10 (`remount,ro`), R11, R12, R13, R17 (`+` prefix), R19; survived R1, R2 (F3), R3b (F4), R4 (F2), R5, R8, R9, R20 (equivalent or
  harmless).
- **Lab case 7** sees both fault and fix: `reboot_wait` waits for `systemctl is-system-running --wait`, so greenboot's check has run
  before `expect_state "*$A | $B"`; without the fix that check shows `B | *A`. The new lines add the step's journal line, the absence
  of greenboot's fallback line and one more restart (F7 for two wording points).
- **Records.** UNIT is stated everywhere; "not run" for the VM case; the THEORETICAL KI-116 text is kept. No personal data in the diff
  (CLAUDE.md rule 4 grep: no hits), `tools/linkcheck.py` on the changed documents: 0 broken links. D-086 now points to D-089.

## Verdict

**Not ready**, for F1 alone: the step also clears greenboot's trigger while greenboot is counting failed starts of the running
version, and the trigger is greenboot's condition for its own way back at counter 0, so a failing version can stay the default for
good. It is rare (TGOS's updaters wait for greenboot's check, so only a hand-made or failed staging at such a start reaches it), but
the committed test asserts the behaviour and no record names the cost. A guard on `boot_counter` (or rewriting the id to greenboot's
name of the running deployment during a counting run), a test that fails on the committed code, and one sentence in D-089 and KI-116
would close it; if greenboot `main`'s exact behaviour is preferred, the sentence alone, with the risk named, would do.
F2 to F8 are low and can be fixed with it. The main fix (KI-116) is correct, mirrors greenboot's `main`, and is well tested.
