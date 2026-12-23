# Independent review of E-170 (`ujust tgos-updates back`), commit b3e8732

Reviewer: independent tester (did not write the change). Scope: `git diff origin/dev...HEAD`.

## Findings

### R-1 (blocker): in the "running" case `back` goes FORWARD to a newer version and skips the good one

**What we saw.** `plan()` (image/files/usr/libexec/tgos/tgos-failed-updates:266-271) treats the running version as the one to leave whenever it is the
default, and takes the next deployment with another digest as "the previous version". It never checks that this other version is older or
that it is not already on the list. But the running version is the default with a NEWER version second in at least five ordinary states:

1. greenboot's own way back after failed health checks: `[0.1.8 booted, 0.1.9 (listed)]`;
2. greenboot's GRUB fallback: on the first start after an update, a person who picks the older entry in the menu, or a kernel of the new
   version that panics, makes greenboot 0.16.4-0.16.7 run `handle_rollback(RollbackMode::Forced)` (greenboot-rs v0.16.7 `src/main.rs`
   l.393-412; the repo's own `evidence/fixes/failed-updates/greenboot-source.txt` says "grub_forced ... is made permanent"). The running
   older version is then the default: `[0.1.8 booted, 0.1.9]`. This is exactly the guide's recommended path for "the new version does not
   get as far as the desktop";
3. `back` itself, run a second time (after `back` + restart, or after the "menu" case without a restart: `[0.1.8 booted, 0.1.9]`);
4. `ujust tgos-updates hold` run in the older version (it moves the running one to the top);
5. `bootc rollback`/`rpm-ostree rollback` and a restart.

In all of them `back` prints "You run version 0.1.8 ... The previous version is 0.1.9 ... back makes 0.1.9 start from the next restart on,
and updates do not load 0.1.8 again. Go back to 0.1.9?", and a yes puts the GOOD version on the skip list and makes the bad one (in case 1
the one that failed its health checks four times) the next start. Reproduced with the project's own stand-in (`PC`, `dep`, `at`, `ask`,
`restart` from tests/test_failed_updates.py) in a scratch test outside the repository: all four probes (cases 1, 2, 3a, 3b) end with
`listed == [GOOD]` and `next_start == BAD`, rc 0, "Done. Restart the computer now: 0.1.9 ... starts."

D-085 "Consequences" only admits "a person who runs back in the version that is in fact the good one"; here the person runs it in the good
version exactly as the guide says, and the program itself calls the newer version "the previous version".

**Fix.** In the running case, require that `good` is older than `bad` by a rule that works for TGOS (see R-2), and refuse otherwise
("The other version in the boot menu, 0.1.9, is newer than the one you run. back goes only to an older version. Nothing changed."). Also
refuse (or at least warn) when `good` is on the list. Add tests for the five states above; with today's code they fail.

### R-2 (high): "newer by commit timestamp" does not work for TGOS images; the guide's "menu" path is refused for most real pairs

**What we saw.** rpm-ostree's `"timestamp"` is the ostree commit time. For a container image, ostree-ext's merge commit takes it from the
manifest annotation `org.opencontainers.image.created`, else the config's `created` (bootc `crates/ostree-ext/src/container/store.rs`,
`timestamp_of_manifest_or_config`, used at l.1791). TGOS builds with `--source-date-epoch` = the Bazzite base's date and keeps it on
purpose (image/README.md l.241, lab/image-build.sh l.86, docs/decisions.md l.440-446, DEVELOPMENT.md E-055 and l.267; the label
`org.opencontainers.image.created=${TGOS_RELEASED}` is a config label, which ostree-ext does not read). So:

- every two TGOS versions on one Bazzite base have the SAME timestamp: 0.1.6 and 0.1.7 are both on 45.20261125 (docs/brief-coverage.md),
  and every developer build of one base. plan() then refuses the "menu" and "queued" cases ("Which of the two is newer cannot be told");
  probe with equal times: rc 1. The guide (install-and-recovery.md §6, table in §8) and D-085 promise that `back` run in the older version
  started from the boot menu keeps it; for a same-base pair it never does. The tests use OLD/NEW times 11.6 days apart that TGOS's build
  never produces (tests/test_failed_updates.py l.485).
- when a later TGOS version is built on an OLDER base (the base pinned back after a Bazzite regression), the order flips: probe
  `[0.1.10 default (older base), 0.1.9 booted from the menu (newer base)]` gives case "queued", skips 0.1.9 (the one the person chose to
  keep) and says "Go back to 0.1.10?" / "Done. Restart the computer now: 0.1.10 ... starts." (rc 0).
- on a PC with local rpm-ostree packages the "timestamp" is the local layered commit's time (rpm-ostree `rpmostree-core.cxx` uses
  `ostree_repo_write_commit`, i.e. now), so it orders deployments by when they were made on this PC, not by version.

How sure: read in ostree-ext's source and the project's own build documents; nothing in `lab/image-build.sh` or `.github/workflows/image.yml` adds a manifest annotation `org.opencontainers.image.created`, and no record holds rpm-ostree's numeric `timestamp` of two real TGOS versions. One line in any VM with 0.1.6 and 0.1.7 settles it: `rpm-ostree status --json | jq '.deployments[] | [.version, .timestamp]'`.

**Fix.** Decide "newer" by the TGOS version first: `version` is `45.YYYYMMDD-tgos.X.Y.Z` (evidence/M4/0.1.7/helper.txt) - compare the
`tgos.X.Y.Z` part numerically; fall back to the commit time only for equal versions (developer builds) and refuse when both are equal.
Write the test data with TGOS's real shapes: same timestamp, `45.20261125-tgos.0.1.7` style versions, and a newer version on an older base.
Say in D-085 that the timestamp is the base's date.

### R-3 (blocker): `rpm-ostree cleanup --pending` removes the GOOD version, not only a loaded copy

**What we saw.** The program and its tests assume `rpm-ostree cleanup --pending` removes only a staged deployment (stand-in `PC.run`,
tests/test_failed_updates.py l.83-85; evidence/fixes/updates-back/README.md "removes a loaded copy of the version left"). rpm-ostree removes
EVERY unpinned deployment that comes before the booted one: `rpmostree_syscore_filter_deployments` (rpm-ostree
`src/daemon/rpmostree-sysroot-core.cxx` l.293-317: `if (!found_booted && cleanup_pending) continue;`), called by the cleanup transaction
(`rpmostreed-transaction-types.cxx` l.2186-2198); ostree's own definition of "pending" is the same (`ostree_sysroot_query_deployments_for`).
So whenever the booted deployment is not the first, cleanup also deletes the default deployment. With a stand-in whose cleanup does what
rpm-ostree does (scratch test, outside the repo):

- **back_now, "queued" case with a loaded copy** (`[0.1.9' staged, 0.1.8 default, 0.1.9 booted]`, e.g. `bootc rollback` or an earlier
  `back` without a restart, then any `rpm-ostree kargs`/`install` in 0.1.9 or a layered daily update): the question says "The next start
  runs 0.1.8 already ... A copy of 0.1.9 that is loaded for the next start is removed"; after yes, cleanup deletes 0.1.9' AND 0.1.8, then
  `next(...)` at l.361 has no default and raises StopIteration: the person sees `back-now: StopIteration()`, nothing is listed, and the
  only version left on the disk is the bad one.
- **after() with a "by": "user" entry** (code changed in this commit, l.235-242): `back` in 0.1.9 without a restart leaves `[0.1.8 default,
  0.1.9 booted]` (also: 0.1.9 picked once from the boot menu after `back`, which the guide blesses). On a PC with local rpm-ostree
  packages - the project's own PC is one (docs/status.md, "Daily update started by its timer": the rpm-ostree path) - the daily
  `rpm-ostree upgrade` stages 0.1.9 with updated layered packages (bootc would not: booted unchanged, bootc `cli.rs` l.1705; that rpm-ostree makes a new deployment for newer layered packages on an unchanged base is how layered packages get updates, but we did not run it: THEORETICAL). after() sees
  a listed digest, runs cleanup, and deletes 0.1.9' AND 0.1.8: probe result `deps == [0.1.9 booted]`, journal "It was removed again". The
  person was told "Done. Restart the computer now: 0.1.8 starts"; the restart brings 0.1.9, and 0.1.8 is gone.
- **"menu" case with a loaded copy** (the repo's own test_a_loaded_copy_of_the_version_left_is_removed_first): real cleanup also deletes
  the non-staged 0.1.9, so `set-default 1`, which the test asserts, would never run, and 0.1.9 disappears from the boot menu although
  the guide says it can still be chosen there.

**Fix.** Never use `cleanup --pending` while the booted deployment is not first. To drop only a staged deployment, use ostree's own rule
that a staged deployment that is not first is dropped: `ostree admin set-default N` with N = the index of the wanted next start in the
FULL list (rpm-ostree's list has the staged one first too, ostree `ostree-sysroot.c` l.1412-1413) both moves it to the top and removes the
staged copy (`ostree-sysroot-deploy.c` l.2843-2893); or keep cleanup only for the case `rest[0] is booted`. Same in after(). Give `next()`
a default and a plain message. Make the stand-in's cleanup remove every unpinned deployment before the booted one, as rpm-ostree does, and
add the three states above as tests (they fail today). Correct the record's description of cleanup.

### R-4 (medium): a concurrent update shifts the set-default index; the message then says "Nothing else changed"

**What we saw (question 2).** The index matches when nothing changes in between: ostree's list is staged-first, then the boot entries
in order (`ostree-sysroot.c` l.1408-1419), and rpm-ostree's daemon lists `ostree_sysroot_get_deployments()` in that order
(`rpmostreed-sysroot.cxx` l.190-200); the 0.1.7 harness ran real `ostree admin set-default` followed by real `rpm-ostree status`
(evidence/M4/0.1.7/helper.txt l.76-79). But `ostree admin` locks the sysroot and loads it only after the lock (`ot-main.c` l.562-573), and
rpm-ostreed holds the sysroot lock for a whole transaction (`rpmostreed-transaction.cxx` l.807-817, unlocked at l.568). If the daily
update or the updater app runs while back-now is between l.353 and l.362, set-default waits, then resolves INDEX against a list that now
starts with the new staged deployment: it moves the entry one place earlier to the top, and `ostree_sysroot_write_deployments` silently
deletes the staged update because it is no longer first. Probe: `[0.1.9 booted, 0.1.8]`, 0.1.10 staged during the wait: rc 1, "0.1.8 ...
could not be made the next start. Nothing else changed." while 0.1.10 was deleted (with a third entry in between, the next start even
changes to that one). If the transaction lasts over 120 s the person sees `back-now: TimeoutExpired(...)`; `cleanup --pending` during a
transaction fails with rpm-ostree's "Transaction in progress" shown as `back-now: CalledProcessError(...)`. "Nothing else changed" is also
false after a successful cleanup in the drop case.

**Fix.** In back_now, refuse while `status()["transaction"]` is set ("An update is running; try again when it has finished. Nothing
changed."), read it again right before set-default, and on a failed check print the real next start instead of "Nothing else changed".
Catch TimeoutExpired/CalledProcessError in back_now with a plain sentence.

### R-5 (medium): "Your files and settings are not touched" is not true for system settings

**What we saw.** l.325 tells the person "Your files and settings are not touched." Going back to an existing ostree deployment uses
that deployment's own `/etc`, as it was; nothing changed in `/etc` while the newer version ran is carried back (the 3-way merge happens
only when a new deployment is made). A password changed, a user added, or a Wi-Fi network saved for all users (NetworkManager keeps
those in `/etc/NetworkManager/system-connections`) in the bad version is gone in the previous one. A password changed in 0.1.9 and the
old one asked for at the next login is the kind of surprise that locks a newcomer out.

**Fix.** "Your files in your home folder are not touched. System settings changed since the update (a new password, a Wi-Fi network saved
for all users) are as they were in VERSION." Same sentence in the guide §6.

### R-6 (medium): test quality - 9 of 47 planted faults survive, and the stand-in is wrong where it matters

Mutation run (each fault planted in image/files/usr/libexec/tgos/tgos-failed-updates, both test files run, file restored byte for byte,
sha256 checked; `git status` clean at the end). 38 of 47 killed. Survivors:

| Mutant | Meaning | Severity |
|---|---|---|
| M05 `record`: no `"by" == "user"` check | greenboot's own entries would no longer come off when that version is started healthy from the boot menu (D-036's rule) - the one behaviour of record() that this commit touched for greenboot entries is not pinned | medium |
| M14 `back_now`: no check that the loaded copy is gone after cleanup | a cleanup that does nothing goes on to set-default | low |
| M21 `back`: "Already done" also with a loaded copy | says "Already done" while a copy of the bad version starts next | low |
| M26 / M42 next start counts a staged deployment (record) | equivalent at record time (a staged deployment does not survive a restart), so a nit | nit |
| M31 `back_now`: OSError on save not handled | the message for an unwritable list is untested | low |
| M37 set-default index by digest, not checksum | two deployments of the good image (other kernel parameters) untested in the menu case | low |
| M46 `stamp` accepts any type | equivalent for rpm-ostree's ints | nit |
| M47 cleanup also without a loaded copy | survives only because the stand-in's cleanup is wrong (R-3); with rpm-ostree's rule it deletes deployments | medium (through R-3) |

Stand-in gaps that let R-1 to R-3 through: (a) `PC.run`'s cleanup (R-3); (b) every `back` test uses timestamps 11.6 days apart, while TGOS
images share the base's date (R-2); (c) the GRUB-fallback state is modelled as `[0.1.9 default, 0.1.8 booted]`
(test_without_back_the_daily_update_loads_the_version_again), but greenboot 0.16 makes that choice permanent, so the real state is
`[0.1.8 booted default, 0.1.9]` (R-1); (d) versions are "0.1.9", not "45.YYYYMMDD-tgos.0.1.9". The claim "37 of the new tests fail on dev's
image files" is true but shows only that the feature is new, not that the tests pin it.

**Fix.** Tests for: a greenboot entry started healthy from the boot menu comes off (kills M05); cleanup that leaves the copy (M14); queued
+ listed + loaded copy is not "Already done" (M21); save fails (M31); the good image twice in the menu case (M37). Fix the stand-in as in
(a)-(d) and add the R-1 to R-4 scenarios.

### R-7 (medium): the documents promise what the code does not do

- install-and-recovery.md §6 and the §8 table, protected-gaming-mode.md §6 step 2, and bazzite-rollback-helper all say: if the new version
  does not reach the desktop, choose `ostree:1` in the boot menu and run `back` there, "it keeps that version". On the first start after
  an update greenboot makes that choice permanent, and `back` then proposes the newer version (R-1); on later starts it refuses for every
  pair on one Bazzite base (R-2).
- D-085 "Between two versions it goes by the newer commit time" without saying that TGOS's commit time is the Bazzite base's date, and
  "changes nothing when ... equal ... times" presented as a corner case; for TGOS it is the usual case.
- install-and-recovery.md §6: "Choosing the version you left once in the boot menu does not end the skip; to try it again for good: `sudo
  bootc upgrade` ... then restart." Run in the version left (started from the menu), bootc says "No update available." (booted unchanged,
  bootc `cli.rs` l.1705) and rpm-ostree "No upgrade available."; the restart then brings the previous version again. Say: run it in the
  version you went back to.
- KI-55's new sentence "so `hold` is no longer needed" while the program's own refusal tells the person to use `hold`, and R-2 makes that
  frequent.
- evidence/fixes/updates-back/README.md describes `cleanup --pending` as removing only the loaded copy (R-3).
- The terminal tip says "Run `ujust tgos-updates back` and restart" also where `back` needs no restart; acceptable for a tip, nit.

Nothing claims more than UNIT: E-170, D-085, status.md, KI-55, the guide and the record all say UNIT / unreleased / [UNTESTED], which is
right.

**Fix.** Rewrite these sentences after R-1/R-2 are fixed; until then the guide's boot-menu advice must not point at `back`.

### R-8 (low): pkexec's 127 is not only "password refused"

**What we saw.** l.338-339 maps 126 and 127 to "the password window was closed, or the password was not accepted". pkexec(1) also exits
127 for "an error occurred", e.g. no authentication agent (no GUI agent and no terminal), which a person then reads as a wrong password.
Argument handling is sound: back-now needs root, takes only a full `sha256:` digest and a 64-hex checksum, and acts only if they match a
fresh plan, so a caller who can pass pkexec gains nothing beyond what pkexec already gives; run as root (sudo) it skips pkexec; with stdin
not a terminal the answer is echoed and EOF is "no".

**Fix.** For 127: "Nothing changed: pkexec could not get permission (no password window, or the password was not accepted)."

### R-9 (nit): rollback-check's KNOWN entry whitelists the whole file

`("usr/libexec/tgos/tgos-failed-updates", "")` lets any later `bootc switch`/`rpm-ostree rebase` in that file pass the build check; only
the unit test (`test_the_build_check_sees_its_one_way_back_and_knows_it`) stops it. Acceptable, but the KNOWN text "moves an older version"
is not what the code guarantees (R-1).

## Questions answered

1. plan(): can mark the GOOD version skipped and make the wrong deployment the next start (R-1, R-2 base-moved-back case). Staged-first,
   other kernel parameters, no digest, pinned: handled (pinned ones are just entries; the "previous version" may be an old pinned one,
   which the question names). The tie-breaker "newer by commit timestamp" is not safe for TGOS (R-2).
2. Index: matches rpm-ostree's list with or without a staged deployment; a staged deployment that appears before set-default shifts it
   (R-4).
3. pkexec: R-8; nothing exploitable found.
4. Day by day: back without a restart for days: fine with bootc (nothing is staged while the bad one runs), destructive on the rpm-ostree
   path (R-3). Back, restart, the bad one once from the menu: stays listed (correct), but the documented way to take it again does not work
   from there (R-7), and the rpm-ostree path again hits R-3. Wanting it again: `sudo bootc upgrade` in the good version works (after() keeps
   a version loaded before the update). A newer version: loaded as usual. greenboot's own rollback: entries behave; running `back` after it
   goes forward (R-1).
5. Mutants: R-6.
6. Documents: R-5, R-7.

## Verdict

not ready

## How each finding was handled (by the author, after the review)

| Finding | Done |
|---|---|
| R-1 | `plan()` compares the running version with the other one that matters and always leaves the newer one; tests for greenboot's way back, the GRUB fallback, `hold`/rollback, and `back` run twice (before and after the restart). |
| R-2 | The newer version is the one with the higher TGOS number (`-tgos.X.Y.Z` in rpm-ostree's `version`); equal or missing numbers are refused with the advice to use `hold`. Test data now use TGOS's version strings and one commit time; a test for 0.1.10 on an older base. D-085 says why the commit time was dropped. |
| R-3 | `rpm-ostree cleanup --pending` is used only when the running version is first (`drop_loaded()`, also in `after()`); otherwise `ostree admin set-default` with the index in the whole list drops the loaded copy. The stand-in's cleanup and set-default now do what rpm-ostree and ostree do; tests for the three states of the finding. |
| R-4 | `plan()` refuses while rpm-ostree reports a transaction; `back-now` reads the status again right before the call; a failed or timed-out call and a result that is not the expected one are said in plain words, with the real next start; nothing is listed then. The window between the last status and the call is named in D-085. |
| R-5 | The question and the guide say that system settings are as they were in the older version. |
| R-6 | Tests for M05 (greenboot's entry ends at any healthy start), M14 (a loaded copy left after the move), M21 (listed with a loaded copy is not "Already done"), M31 (the list cannot be written), M37 (the entry is found by its commit). [mutants.py](mutants.py): 28 of 28 planted faults caught ([mutants.txt](mutants.txt)). |
| R-7 | Guide §6 rewritten (the retry runs in the version gone back to; when `hold` is still needed); KI-55's sentence corrected; this record corrected. |
| R-8 | 127 has its own sentence ("pkexec could not get permission ..."). |
| R-9 | The KNOWN text says what the program does; the unit test still pins that the file holds no other such command. |
