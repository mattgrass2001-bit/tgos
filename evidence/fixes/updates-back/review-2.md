# Second independent review of E-170 / D-085 (`ujust tgos-updates back`)

Branch claude/project-thread-28iwsi, fixes in 5409b51. Reviewer did not write the change.
Scratch probes in /tmp/review2/. Repository not modified.

## Findings

No blocker or high finding. Three medium ones (S-1, S-3, S-4) make the guide and the program's own words promise more than the code does; S-3 can leave a PC held on an old version while it says updates go on. Per-finding status of R-1..R-9 at the end.

### S-1 (medium): the "busy" refusal does not see bootc's update, the usual update path; set-default then waits for bootc's lock and acts on a stale index

**What I saw.** `plan()` (image/files/usr/libexec/tgos/tgos-failed-updates:283-284) and back-now's second look (l.392-396) refuse only
when `rpm-ostree status --json` reports a `transaction`. On a PC without local rpm-ostree changes, uupd runs `bootc upgrade` in its own
process (docs/decisions.md D-060 l.1399, D-036): rpm-ostreed has no transaction then, so `transaction` is null for the whole update. bootc
holds ostree's sysroot lock for the whole command (bootc `crates/lib/src/store/mod.rs` l.695 `SysrootLock::new_from_sysroot`, taken in
`get_storage()`, cli.rs l.1299), and `ostree admin` waits for that lock before it loads the deployment list (ostree `ot-main.c` l.562-573,
`ot-admin-functions.c` `ot_admin_sysroot_lock`, async wait). So `ostree admin set-default i` (l.399) waits up to 120 s for bootc, then
applies the index `i` computed before bootc staged its update. Probe `test_s1_bootc_update_during_back_now_...` (/tmp/review2/test_probes.py):
`[0.1.9 booted, 0.1.8]`, bootc stages 0.1.10 while set-default waits: index 1 is now the running 0.1.9, so set-default keeps 0.1.9 first
and silently drops the just-loaded 0.1.10; the person reads "0.1.8 could not be made the next start. The next start runs 0.1.9; the list
... was not changed" (rc 1), with no word about 0.1.10. Nothing destructive (the check after the call catches it, and 0.1.10 comes again
the next day), but the guide's promise does not hold. Related: the second look checks only `transaction` and that the older entry is
there, not that the loaded deployment is still the one `plan()` saw; probe `test_s1b_...`: a 0.1.10 loaded between back-now's first and
second look is dropped and the person reads "Done." (window of milliseconds on the rpm-ostree path).

**Documents that overclaim:** docs/install-and-recovery.md:522 "It changes nothing, and says why, while an update is being loaded";
docs/decisions.md:1727 "while rpm-ostree works" plus :1755 "An update that rpm-ostree starts between the last status and the `ostree`
call can still move the index" (on the bootc path the window is the whole download, not the gap between two calls).

**Fix.** (a) Refuse also while `uupd.service` or `uupd-manual.service` is active (`systemctl is-active --quiet uupd.service
uupd-manual.service`; `bootc-fetch-apply-updates.service` too, although its timer is off), in `plan()` and in the second look; (b) in the
second look run `plan()` again on the fresh status and require the same bad digest, good checksum and `drop`; (c) after a failed check or a
caught exception also name a loaded update that went away; (d) D-085 and the guide: say that bootc's update is seen through uupd's unit,
not through rpm-ostree. Test: the stand-in's set-default first applies a pending "bootc" stage (as the probe does) - fails today.

### S-2 (low): two updater runs at once can undo `back`, because the idempotent cleanup became a positional set-default

**What I saw.** `after()` now calls `drop_loaded(deps)` with the list read by `settled()` (l.224, l.236), and in the state that `back`
without a restart leaves (`[0.1.9' loaded, 0.1.8, 0.1.9 running]`) that is `ostree admin set-default 1` (l.273). `rpm-ostree cleanup -p`,
used before, did nothing when run twice; set-default N does something else the second time. The project knows the two updaters can run at
once (tests/test_failed_updates.py `test_both_updaters_at_once_keep_their_own_note`; tgos-update-kargs l.242 handles "removed by the other
updater"). If both `after` runs read the status before either acts, the second `set-default 1` lands on `[0.1.8, 0.1.9 running]` and
moves 0.1.9 back to the top: `back` is undone and the journal says "It was removed again". Probe `test_s2_...` reproduces it with the
stand-in. Rare (both units must stop within the same second), hence low.

**Fix.** In `drop_loaded()` read the status again immediately before the call, act only if a loaded deployment is still there, and take
the index by the checksum of the wanted next start in that fresh list; better, serialise `after` with an `flock` on a file in /run/tgos as
tgos-update-kargs does with `kargs.lock`. Test: two `after` runs on one snapshot (as the probe) end with 0.1.8 first.

### S-3 (medium): `back` to a deployment that follows another address: "Updates go on" is false, and the skip may not apply

**What I saw.** `plan()` compares only TGOS numbers (l.298-303); it never compares `container-image-reference` of the two versions, and
the next start's origin decides what every later update loads. Three ordinary states from the project's own flows:
- after `ujust tgos-updates hold` in 0.1.6 and later `ujust tgos-updates` (guide: "follow all new tested versions again"), the boot menu
  is `[0.1.8@tgos:stable running, 0.1.6@tgos:0.1.6]` (shape seen in evidence/M4/0.1.7/helper.txt l.76-89). `back` makes the held 0.1.6
  the next start and says "Updates go on: the next version that is published is loaded as usual" (l.354) and again after "Done" (l.426):
  the PC then follows `tgos:0.1.6` and gets no later version, security fixes included - the very harm D-085 wants to avoid (probe
  `test_s3_...`, output shows the sentence and the held address).
- right after `ujust tgos-updates dev`: `[0.1.8@tgos-dev running, 0.1.7@tgos:stable]`: `back` quietly takes the PC off the developer
  builds (probe `test_s3b_...`).
- `ujust tgos-updates nvidia` on 0.1.7 when stable is 0.1.8: `[0.1.8 nvidia running, 0.1.7 desktop]`: `back` goes to the desktop image,
  lists the NVIDIA digest, and the next daily update loads 0.1.8 of the desktop image (another digest, not listed): the version left is
  back the next day (probe `test_s3c_...`).
The question shows the two addresses inside `name()`, but nothing says what changes; a newcomer will not read `tgos:0.1.6` as "updates stop". The closing advice "To try it once more later, run in 0.1.6: sudo bootc upgrade" (l.426-427) does nothing on a held address either.

**Fix.** In `plan()`, when the two references differ (compare them without the `ostree-image-signed:docker://` transport), refuse with
the reason ("0.1.6 follows ghcr.io/.../tgos:0.1.6, a held version: after back no later version would come. Use `ujust tgos-updates hold`
/ `desktop` / `nvidia` / `dev` instead") - or at least drop "Updates go on" and name the address that updates will follow. Tests for the
three states; all fail today. Guide §6 and D-085: name the limit.

### S-4 (medium): D-036's known shutdown gap on the bootc path ends a person's skip for good, and the journal promises greenboot will act

**What I saw.** KI-55 (docs/known-issues.md:30) and D-061 keep one gap open: on the bootc path, a shutdown while uupd still runs (bootc has
staged the version and uupd has not ended yet; whether uupd runs other modules after the system one was not read) lets the listed version start once more, because rpm-ostree's service cannot be
asked at that point; `after()` logs "If it is one of them, it starts once more, and greenboot takes it back again" (l.214-215). For a
greenboot entry that is right. For a `"by": "user"` entry it is not: the version left by choice passes greenboot's health check (that is
why the person used `back`), it starts as the next start, and `record()` (l.156-161) then removes the entry ("started healthy now;
updates load it again"). From then on the daily update keeps it. Probe `test_s4_...`: listed `[(BAD, "user")]` -> shutdown gap ->
restart -> record -> list empty. D-085 and the guide say the entry ends only after `sudo bootc upgrade` by hand (docs/decisions.md D-085
"comes off when it starts as the next start (after `sudo bootc upgrade` by hand in the older one)"; install-and-recovery.md:525).

**Fix.** When `after()` gives up at a shutdown with a listed digest, write a marker (for example `/var/lib/tgos/unchecked-load` with the
digest); in `record()`, a `"by": "user"` entry whose version starts as the next start stays listed when that marker names it, and the
journal says to run `ujust tgos-updates back` again (which works from that state). At least: a user-entry-specific journal sentence, and
the limit in D-085 and KI-55. Test: the probe's sequence ends with the entry still listed.

### S-5 (low): mutants that survive the new tests

Four planted faults beyond the 28 survive (/tmp/review2/mutants2.py, same method as the project's script; repository untouched):
- N1 `other` = the OLDEST other entry instead of the next older (`reversed(rest[1:])`, l.295): no test has three distinct images with the
  running one first, so going back past 0.1.8 to an old pinned 0.1.7 is not pinned. Fix: a test `[0.1.9 running, 0.1.8, 0.1.7 pinned]`
  that expects 0.1.8.
- N2 the second look without its "older entry still there" check (l.394): `next()` at l.397 then raises StopIteration and the person sees
  `back-now: StopIteration()`. Fix: test with the entry gone between the two looks (and give `next()` a default and a sentence).
- N3 `TimeoutExpired` not caught at l.400: untested; the person would see `back-now: TimeoutExpired(...)`. Fix: a stand-in set-default
  that raises TimeoutExpired. Also: after a timeout, ostree may have finished just before the kill; read the status and say the real next
  start in that branch as well (l.401 does not).
- N4 `TGOS_VERSION` without the `$` anchor (l.248): equivalent on the test data; nit. A test with `45.20261207-tgos.0.1.8.1` or a suffix.
(N7, a person's entry ending when `deps[0]` is a loaded copy, also survives but is equivalent at greenboot time; nit.)

### S-6 (low): R-4's message paths not fully plain
- l.395 prints "rpm-ostree is busy right now" also when rpm-ostree is not busy but the older entry vanished; say "the boot menu changed".
- The `except` at l.400 says "could not change the order" without reading the status again (see N3).

### S-7 (nit): "An update is loaded" for a loaded change of the running version
`[0.1.8' loaded (kernel parameter change of the running 0.1.8), 0.1.8 running, 0.1.9]` (for example after `ujust tgos-restore-parameters`)
is refused with "An update is loaded for the next start: 45.20261207-tgos.0.1.8 ... Restart the computer first: it may fix the trouble"
(l.310-312; probe `test_s5_kargs_change_of_the_running_version_called_an_update`). It is no update. Fix: when the loaded deployment has the good version's digest, say "a change of the
version you run (a kernel parameter?) is loaded for the next start; restart first, then run back again".

### S-8 (nit): documents
- docs/status.md:129 "each of its three cases": the fix removed the three cases ("running", "menu", "queued"). Say "the states of D-085
  (the newer runs, the older runs from the boot menu, the older starts next)".
- docs/known-issues.md:30 (KI-55) "`hold` is needed only where `back` cannot tell which version is newer": `back` also points to `hold`
  when the older version is itself listed and when the list cannot be written, and (S-3) where the two follow other addresses.
- docs/install-and-recovery.md:519 and the question l.354 "the next version that is published is loaded as usual": not true in S-3.
- The guide (l.516-525) and the rollback helper do not say that `back` looks at only two versions (D-085 does); a person who wants to go
  two versions back is refused or offered the wrong pair. One sentence would do.

## R-1 to R-9: does the fix close the finding?

| Finding | Status | Why |
|---|---|---|
| R-1 going forward | **closed** | `plan()` takes the running version and "the other one that matters" and always leaves the higher TGOS number. Re-probed the five states of R-1 (greenboot's way back, GRUB fallback, hold/rollback, back twice before and after the restart) and the menu/newer-runs states: all keep 0.1.8 and list 0.1.9 (`test_r1_never_forward`). The 22 tests of the fix that matter fail on the first draft `b3e8732` (run in /tmp with `TGOS_TEST_IMAGE_FILES`). Residual: which "older entry" is chosen is not pinned (S-5, N1). |
| R-2 commit time | **closed** | The version string is `${BAZZITE_VERSION}-tgos.${TGOS_VERSION}` (lab/image-build.sh l.63-74), written as `org.opencontainers.image.version` and `version` (image/Containerfile l.61-78), which ostree-ext makes the commit's `version`; rpm-ostree copies it into a layered commit (rpm-ostree `rpmostree-core.cxx`, "copy the version tag"), so it holds on the owner's rpm-ostree path too. Real strings `45.20261125-tgos.0.1.6`, `45.20261207-tgos.0.1.7` (evidence/M4/0.1.7/helper.txt) match. Developer builds all carry `__version__` 0.1.8 (src/tgos/__init__.py on `dev`), so `back` refuses between two of them: disclosed in D-085 and the guide. Stock Bazzite: refused. |
| R-3 cleanup removes the good version | **closed** for one run; **new fault S-2** for two runs at once | Read: `ostree_sysroot_get_deployments` puts the staged deployment at index 0 (ostree `ostree-sysroot.c` l.1412-1413), rpm-ostree's status lists that array in order (`rpmostreed-sysroot.cxx` l.190-200), `set-default` moves entry N to the top (`ot-admin-builtin-set-default.c`), `write_deployments` drops a staged deployment that is not first, removes its directory, `/run/ostree/staged-deployment` and the finalization lock (`ostree-sysroot-deploy.c` l.2843-2893), then `ostree_sysroot_cleanup` prunes. So `set-default <index of the first non-staged entry>` keeps the order and drops only the staged one: right. No finalization is triggered; `ostree-finalize-staged` then finds nothing at shutdown; greenboot's `set-rollback-trigger` is an `ExecStop` ordered before finalization and finds no staged deployment, so no false "GRUB fallback" at the next start. D-036's path for greenboot's own way back is unchanged (running first: `cleanup -p`, probe `test_r3_after_in_greenboots_state_still_uses_cleanup`). The stand-in's cleanup is rpm-ostree's `rpmostree_syscore_filter_deployments` (pinned kept). |
| R-4 index shift / plain messages | **partly** | rpm-ostree transactions are refused and the status is re-read; the result is checked and nothing is listed on a mismatch. Not covered: bootc's update, which is no rpm-ostree transaction but holds ostree's lock (S-1); the second look does not re-check the loaded deployment (S-1b); TimeoutExpired untested and its message does not read the real next start (S-5 N3, S-6). |
| R-5 system settings | **closed** | The question (l.354-355) and the guide (install-and-recovery.md l.523-525) say it. |
| R-6 test quality | **closed** for its list | `python3 -I evidence/fixes/updates-back/mutants.py`: 28 of 28 caught, reproduced; repository unchanged afterwards. Four further survivors (S-5). The stand-in does not model ostree's lock waits or deployment origins (addresses), which is why S-1 to S-3 pass the suite. |
| R-7 documents | **mostly closed** | The boot-menu advice now matches the code, the retry is run in the version gone back to, KI-55 and the record are corrected. New overclaims: S-1 ("while an update is being loaded"), S-3 ("updates go on"), S-4 (when a person's skip ends), S-8. |
| R-8 pkexec 127 | **closed** | Own sentence (l.370-371), tested. |
| R-9 KNOWN whitelists the file | **closed** (accepted) | KNOWN's text now says what the program does; `test_the_build_check_sees_its_one_way_back_and_knows_it` pins that the only such command in the file is `ostree admin set-default`. |

## Other checks that found nothing wrong

- `record()`'s `"by": "user"` rule: kept when the version runs from the boot menu, removed when it runs as the next start; greenboot's own
  entries still end at any healthy start (test kills M05). greenboot 0.16.7 detects a "GRUB fallback" only when `next_deployment_id` is
  set (set at shutdown by `set-rollback-trigger` only if a staged deployment exists, cleared after a healthy check, main.rs l.318-343,
  l.458-462, l.596-609), so a later start of the left version from the boot menu is not made permanent by greenboot. Gap: S-4.
- back-now's order: plan from a fresh status as root, compare with the question's digest/checksum, re-read, set-default, check the new
  order and that nothing is loaded, then write the list. The list is never written when the order was not changed as planned; the order
  is changed without the list only when the write fails, and the person is told to use `hold` (tested).
- Argument handling and root: unchanged from the first review's reading (full digest and 64-hex checksum only, root required, acts only
  if they match a fresh plan).
- Whole suite: `3534 passed, 52 skipped` (same as evidence/fixes/updates-back/whole-suite.txt); the two files of this change: 268 passed.

## Scratch files (outside the repository)
- /tmp/review2/test_probes.py: 13 probes, each asserting the fault or the closure it shows (run line in its docstring).
- /tmp/review2/mutants2.py: N1-N9 (N5, N6, N9 are controls).
- /tmp/review2/first-draft/: `b3e8732`'s image/files, for running the current tests against the first draft.
- /tmp/review2/src-*/: ostree, rpm-ostree, bootc, greenboot-rs sources read (ostree, rpm-ostree and bootc at `main`; greenboot-rs at v0.16.7).

## Verdict

not ready

## How each finding was handled (by the author, after the second review)

| Finding | Done |
|---|---|
| S-1 | `plan()` also refuses while `uupd.service`, `uupd-manual.service` or `bootc-fetch-apply-updates.service` is active (`systemctl is-active`; a state that cannot be read counts as running). Right before the `ostree` call, `back-now` reads the status and runs `plan()` again, and acts only on the same plan. Tests for each unit, an update loaded between the two looks, and a plan that changed. D-085 and the guide say "while an update runs". |
| S-2 | `drop_loaded()` reads the status itself right before it acts and does nothing without a loaded update; `after` takes an exclusive `flock` on `/run/tgos/after.lock`. Tests: two `after` runs on one status, and the lock held while `after` acts. |
| S-3 | `plan()` refuses when the two versions follow different addresses (the image reference without its transport), and names both; tests for a held version, the developer builds and the other image. |
| S-4 | When `after` gives up at a shutdown (it cannot ask rpm-ostree, or rpm-ostree still works after 120 s), it writes `/var/lib/tgos/failed-updates.unchecked`; the next `record` reads and removes it, and a person's entry whose version then starts as the next start stays listed, once. The journal line says so for such entries. Test of the whole sequence. |
| S-5 | Tests for N1 (the next older version, not the oldest), N2 (the entry gone between the looks: the plan's own sentence, no `StopIteration`), N3 (a timeout, said with what starts next), N4 (only exact TGOS numbers). [mutants.txt](mutants.txt): 40 of 41 caught; B35 is equivalent. |
| S-6 | A failed or timed-out `ostree` call and an unexpected result name what starts next now (`now_starts()`), including a loaded update. |
| S-7 | A loaded change of the kept version is called that ("A change of 0.1.8 is loaded"), not an update. |
| S-8 | status.md, KI-55 and the guide corrected (two versions only; when `hold` is still needed). |
