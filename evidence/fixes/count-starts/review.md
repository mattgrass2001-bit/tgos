# Independent review of E-224 (count the first start of a staged update, KI-10)

Reviewer: independent, did not write the change. Inputs: the change's diff, repository copy <copy>.
All checks below use stand-ins (Python tests, reading greenboot sources); no real GRUB or systemd was run.

## Findings (written as found)

Baseline: `cd <copy> && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_failed_updates.py tests/test_unfinalized_trigger.py tests/test_login_notice.py` -> 350 passed in 3.1 s.

### Checked and found sound (no finding)

- systemd list semantics (from systemd's documented behaviour, not run here): ExecStop= lines of a drop-in are appended after the unit
  file's own, and run one after the other. A failed command without "-" ends the step, so a failed greenboot ExecStop= skips `arm`:
  then no count, the safe side. Needs a VM to see it, as everything about systemd here.
- Stop order: the trigger unit is `After=ostree-finalize-staged.service`, so at shutdown it stops before ostree's finalization runs
  (reverse order). `arm` sees the state before ostree writes. Matches the saved units of v0.16.4/6/7.
- PCR 8: the counting branch at the first start of every update adds `[ 3 = 0 -o 3 = -1 ]`, `decrement boot_counter`,
  `save_env boot_counter`, and at the end of the count `set default=1`, `set boot_counter=-1`. `src/tgos/policy/measured.py`
  `_pcr8_grammar` only flags kernel loads, foreign boots and command-line-like bodies (first char `/` or `(`, or `BOOT_IMAGE=`). None of
  these match. An earlier independent test already ran exactly these variants against the verifier with verdict met_on_virtual_tpm
  (`evidence/fixes/round4b/prover/falsefail/ff_grubvariants-current.txt`, V1 and V2). No finding.
- `record`'s CAME_BACK line is not logged in greenboot's GrubFallback branch (handle_motd only writes /etc/motd.d, handler.rs:190), so
  `said` stays empty at the end of the count and `ended` can be true. `set_boot_status(true)` (which unsets boot_counter) runs after
  `run_green()` in all three main.rs, so `boot_counter=-1` is still in grubenv when green.d runs `record`. Sound.
- Races at shutdown that leave a count on an update that is not written (uupd's `after` locks finalization in parallel: uupd and the
  trigger unit have no ordering between them; ostree finalization fails; rpm-ostree replaces the staged deployment while greenboot
  already wrote its trigger): in each case the next start runs the default deployment with the trigger and `tgos_counted` naming
  something else, and `unfinalized` clears trigger and count together (`ours`). Covered by
  `test_a_counted_update_that_was_not_written_into_the_boot_menu_loses_its_count_with_the_trigger`.

### F1 (high, for "ready"): the records the change refers to are not there

- `20-tgos-count-starts.conf`, `build.sh:170-177` and the script cite D-112 and E-224. `docs/decisions.md` has no D-112
  (`grep -n D-112 docs/decisions.md`: nothing), `DEVELOPMENT.md` has no E-224 row, and KI-10 (`docs/known-issues.md:72`) still says
  the counter is "described there and not built". The diff touches no document.
- `evidence/fixes/count-starts/` has `mutants.py` and `old-code.txt`, but no `mutants.txt`: the result of the planted faults is not
  recorded, so "the tests catch them" has no evidence yet.
- The change alters a behaviour that documents mark as verified (F2). CLAUDE.md: a choice gets a decision record, every experiment
  a row, status.md and the documents that repeat the state get updated, untested instructions get **[UNTESTED]**.
- Suggested fix: add D-112 (with the costs in F2, F3, F4, F6), the E-224 row (THEORETICAL/UNIT: no VM run), KI-10's new text,
  status.md, the "four starts" places (F2), and `mutants.txt`. Mark the whole chain shutdown -> GRUB count -> previous version ->
  `record` as **[UNTESTED]** until a lab case with a first start that never reaches `multi-user.target` has run.

### F2 (medium): a failed health check now brings the old version back after three starts, not four

- Read in `v0.16.7-main.rs` health_check (the same in 0.16.4 and 0.16.6): on a failed check, `get_boot_counter()` is `Some(counter)`
  when a counter exists. With `arm`'s count, GRUB has already lowered 3 to 2 at the first start, so greenboot logs "Boot counter is 2,
  rebooting" (no "First health check failure"). At the third start the counter is 0, and greenboot goes back (`Some(_)` branch).
- Reviewer's scratch model (`<scratch>/sim.py`, case 1): without `arm`, NEW starts 4 times; with `arm`, 3 times.
- Documents that say "four starts" and would be wrong: `docs/known-issues.md:72`, `docs/architecture.md:551`,
  `docs/install-and-recovery.md:582`, `docs/protected-gaming-mode.md:346` (marked **[VERIFIED, virtual]**, E-052/E-057; that run
  no longer describes the image), `docs/decisions.md:1019`, `docs/vendor-submission.md:201`, `docs/brief-coverage.md`,
  `src/tgos/verifier/service.py`, and the module docstring of `tgos-failed-updates` itself (line 4: "at four starts"). Neither
  the drop-in nor `arm`'s docstring mentions that greenboot's own count for a failed check gets shorter.
- `lab/updates-back-test.sh` case 8 waits for a healthy start rather than counting, so it should still pass (not run).
- Suggested fix: say it in D-112 and in `arm`'s docstring, update those documents, and move the "[VERIFIED, virtual]" claim back to
  "[UNTESTED]" for the new count until the lab's fallback case has run on an image with `arm`.

### F3 (medium): where greenboot's check never finishes, `arm` makes the PC stay on an old version for good, silently

- Before the change, a PC on which greenboot's check never ends (health-check unit masked while the trigger unit stays enabled; a
  required check that waits forever; greenboot-healthcheck is Type=oneshot, so systemd gives it no start timeout by default) only lost
  greenboot's protection. With `arm`, every update counts down to the end: GRUB starts entry 1 and sets `boot_counter=-1`. Only a
  passing check clears `-1` (`set_boot_status(true)`), and none comes, so `boot_counter=-1`, `boot_success=0` stay, and GRUB starts
  entry 1 at every later start. ostree writes each later update as entry 0 with the running version as entry 1, so no update ever
  starts again. `arm` skips because a counter exists. `record` never runs (green.d runs only after a passing check), so there is no
  list entry, no journal line from TGOS and no notice.
- Reviewer's scratch model, case 4: `NEW, NEW, NEW, OLD, OLD, OLD, ...` with two further updates staged; env ends at
  `boot_counter=-1, boot_success=0`.
- Whether such PCs exist is not known (not tried). `systemctl disable greenboot-healthcheck` also disables the trigger unit
  (`Also=`), so that common way is safe; `mask` is not.
- Suggested fix: count only where greenboot's check has passed in this very start, for example a marker in /run that the green.d hook
  (`record`, which runs only after a passing check) writes and `arm` requires. (`boot_success=1` in grubenv at shutdown is weaker: on
  PCs with fact 2's glued `save_env` it can be left from an older start.) Add a test for "no passing check in this start: nothing
  counted".

### F4 (low): an update with the same greenboot id as the running version is counted, but the count protects only one start

- greenboot's id is the image digest on the bootc path and the ostree checksum on the rpm-ostree path (`handler.rs`
  `get_bootc_deployment_id`, `get_rpm_ostree_deployment_id`). A staged deployment that changes only kernel arguments
  (`rpm-ostree kargs`, bootc kargs) has the same id as the running one. `arm` counts it all the same (nothing compares the trigger
  with the running id, and no `arm` test has a trigger that names the running deployment).
- If it hangs: after the count GRUB starts entry 1 once, greenboot sees `booted == expected` (NormalBoot, no GRUB line), the old
  entry's check passes and clears the count, and the next start is the hanging entry again, now with no count, at every restart.
  `record` sees no GRUB line: no list entry, no notice. Scratch model case 3: `NEW, NEW, NEW, OLD, NEW, NEW, ...`.
- Not worse than before the change (it hung at every start before), but `arm`'s docstring says "When the count ends, GRUB starts the
  previous version, and `record` puts the version on the list", which is not true here.
- Suggested fix: name the limit in the docstring, D-112 and KI-10, and pin it with a test (or skip the count when the trigger names
  the running id, and log why).

### F5 (low): `count_ended()` trusts any `boot_counter=-1`, which can be stale

- `-1` stays in grubenv until a check passes. If the old version's check fails in the start where the count ended (any transient
  required-check failure), greenboot finds `Some(-1)`, no trigger (its GrubFallback step cleared it) and stops with "manual
  intervention required" (main.rs, `Some(_)` branch). From then on GRUB starts entry 1 at every start, which after greenboot's forced
  swap is the update that hung. Scratch model case 5: `NEW, NEW, NEW, OLD(check fails), NEW, NEW, ...`. Same end as before the
  change (hang at every start), so no regression, but the protection is lost.
- In that state, if the daily update stages a newer version (arm skips: a counter exists), the next start runs entry 1 (the
  running version), greenboot logs the GRUB line for the newer version, `boot_counter` is still `-1`, and `record` lists the newer
  version with "why": "count" and tells the person it "did not finish starting, several times in a row". It never started.
- Similar: if greenboot's forced rollback fails at the end of the count, `failed_one` is None and the notice
  (`count_ended_unlisted`) says "this PC runs <old> again", while the next start is the update again, without a count.
- Suggested fix: count an end only when `tgos_counted` names the version left (digest on the bootc path, checksum on the rpm-ostree
  path); otherwise treat the start as before (`not_started`). A test with a stale `-1` and another trigger.

### F6 (low): the cost of a false "did not finish" is not written in the code

- A version that works but whose first N starts end before greenboot's check finishes (power cut, switching off at the login
  screen, a slow check) is left, put on the list with "why": "count", and skipped by the daily update until the next version.
  Listing on "no check finished" is weaker evidence than listing on a failed check, and the notice says "did not finish starting,
  several times in a row" as a fact. The old record (`evidence/fixes/boot-counting/README.md`, "A way to close the gap") names this
  cost; the drop-in, `arm`'s docstring and the build comment do not.
- Starts of Windows do not count: TGOS starts Windows through the firmware (`efibootmgr --bootnext`, install-and-recovery.md:101), so
  GRUB does not run. Each pass through GRUB does count, also the "UEFI Firmware Settings" entry and TGOS's key entry, which end in a
  restart.
- Suggested fix: state the cost in the drop-in and in `arm`'s docstring, and in D-112.

### F7 (low): `attempts()` is not greenboot's reading of the setting, though it says so

- greenboot: `max_reboot = get_int(...) as u16` (main.rs GreenbootConfig): 0 stays 0, 100 stays 100, -1 becomes 65535. `attempts()`
  uses 3 for anything outside 1..99. The docstring says "as greenboot reads it". Untested edges (our planted faults R2 "10..99 read as
  3" and R9 "last of a duplicated key wins" both pass all 350 tests). The INI parser greenboot uses (config crate) was not compared
  for quotes and inline comments.
- Suggested fix: say "like greenboot, except ..." and test 10 and 99.

### F8 (low): claims that the saved sources do not support

- Drop-in and `edit_env` docstring: "in the same unit and so in its mount namespace (PrivateMounts=yes)". As far as we know, systemd
  sets up the private mount namespace for each executed command of a unit separately (only PrivateTmp's directories and network/IPC
  namespaces are shared). `arm` does not depend on it (it reads /proc/mounts itself and remounts), so this is wording, but it is a
  claim no source here shows. Needs a VM to settle.
- Drop-in: "as greenboot's shell version did". No source of the shell version is saved; cite it or drop it.
- `count_ended()` docstring: "greenboot clears it only after its check passed". greenboot also unsets `boot_counter` in its
  exhausted branch after "Rollback successful" (main.rs). That is the failed-check path, where green.d does not run, so `record`
  is not affected; the sentence is still not exact.
- Drop-in: "ExecStop= lines run one after the other: greenboot's own first, then this one". True only when greenboot's step
  succeeds: a failure ends the step and `arm` does not run (safe, but say it).

### F9 (low): the build checks the unit file, not the unit systemd will run

- `build.sh:173-177` greps `/usr/lib/systemd/system/greenboot-set-rollback-trigger.service`. A drop-in from the base that sorts after
  `20-tgos-count-starts.conf` with `ExecStop=` (empty, which resets the list) would drop `arm` without failing the build.
- Suggested fix: also check that `greenboot-set-rollback-trigger.service.d/` in /usr/lib and /etc holds no other file that sets
  `ExecStop=`.

### F10 (low): test gaps found with planted faults

Our own planted faults (`<scratch>/mut.py`, each in a fresh copy of the repository without evidence/ apart from the sources
the tests read):

| Fault | Result |
|---|---|
| R1 any `tgos_counted` counts as ours (id not compared) | caught |
| R2 a setting of 10..99 read as 3 | MISSED |
| R3 `arm` counts over a stuck `-1` | caught |
| R5 `unfinalized` clears the count at the end of the count | caught |
| R6 `tgos_counted` written with another value | caught |
| R7 `arm` writes `boot_success=0` only when it was `1` | MISSED (every `arm` test starts from `boot_success=1`; nearly equivalent in practice, since at shutdown `boot_success` is `1` or a counter exists, except where greenboot never ran: F3) |
| R8 an end counts only with `tgos_counted` present | caught |
| R9 the last of a duplicated setting wins | MISSED |
| R10 the name is removed only while a trigger exists | caught |
| R4 control: no change | passes, as it must |

No test models greenboot's failure path with a count that `arm` started (F2), the same-id case (F4) or a stale `-1` (F5).

### More checked, no finding

- TGOS's boot menu block (`src/tgos/bootentries.py` render_block) runs after `08_greenboot.cfg` (custom.cfg after blscfg). A pending
  one-shot `next_entry` (`tgos mode general`) overrides GRUB's `set default=1` at the start where the count ends, after GRUB has
  saved `boot_counter=-1`. That start then runs the update in General mode; greenboot sees the trigger's deployment, and either its
  check passes (count cleared) or the next start runs entry 1. One extra start, no harm. The key entry's `fallback` is not set
  while greenboot's `fallback=1` is in grubenv (already KI-115).
- `ujust tgos-updates back` uses `ostree admin set-default`, which drops a staged update, so `arm` has nothing to count. If `back`
  runs while a count is still pending, the next start runs the old version as the default with the trigger and `tgos_counted` naming
  the update: `unfinalized` now clears both, where before E-224 a set counter meant "left to greenboot" and greenboot's forced swap
  (KI-116). An improvement.
- bootc's `rollbackQueued` (status.rs: rollback = first non-staged, non-booted deployment; queued when its index is below the
  booted one) makes `default` False at the start where GRUB ran entry 1, so `unfinalized` leaves trigger and count to greenboot
  there. That is what `test_at_the_end_of_the_count_greenboot_makes_the_previous_version_the_next_start` assumes. Read from memory
  of bootc's source, not from a saved copy.
- The version that ran `arm` is the version GRUB falls back to (entry 1), so the `record` that sees the end of the count is always
  E-224's own code; a rollback never lands on a version without it (except rpm-ostree's pinned-third case, already known).
- Windows starts through the firmware (`efibootmgr --bootnext`), not through GRUB, so it does not use up the count.
- Personal-data scan of the diff and of `evidence/fixes/count-starts/` (CLAUDE.md rule 4 pattern plus `/mnt/c/Users`): nothing.

### Needs a VM (cannot be shown with stand-ins)

- That systemd runs the drop-in's ExecStop= after greenboot's, at a real shutdown, on greenboot 0.16.6 (0.1.8's base): there the
  trigger unit has no `Conflicts=final.target`; our reading is that it is stopped through `RequiresMountsFor=/boot` when /boot
  is unmounted (the lab saw greenboot 0.16.4's trigger written, README fact 5, so it is stopped somehow).
- The whole chain: a new version whose first start never reaches `multi-user.target`, three restarts, the previous version at the
  fourth, `record`'s list entry and the notice. And the failed-check case with three starts instead of four (F2).
- The stop time of the trigger unit with `arm` against the unit's TimeoutStopSec (Bazzite may lower DefaultTimeoutStopSec).
- Whether Bazzite ships Fedora's `grub-boot-success.timer` (`grub2-set-bootflag boot_success` two minutes into a desktop session):
  it would set `boot_success=1` and stop GRUB's count in any start that reaches a desktop for two minutes. Harmless for the hang
  case, but it changes what "a start that passes" means. Nothing in the repository mentions it.
- soft-reboot or kexec into the staged update: GRUB does not run, so the count stays at N, and greenboot's check in the new userspace
  clears it. Should be harmless.
- The real PC's `grub.cfg` (fact 2, and whether it has `08_greenboot.cfg` at all): without the fragment GRUB never counts, and the
  change does nothing there.

## Summary

The code does what it says on the main path, read against greenboot 0.16.4/6/7: `arm` writes greenboot's own variables at the
right moment, `unfinalized` keeps greenboot's count and clears only TGOS's own one, the build guards the unit lines it relies on,
and the 54 new tests are careful (our ten planted faults: six caught, three missed on edges, one control). PCR 8 is not affected in a
way the verifier refuses. What is missing is mostly the record and some guards: no D-112, no E-224 row, no KI-10 update, no
mutants output (F1); a verified "four starts" claim that the change makes wrong (F2); no guard for PCs where greenboot's check never
finishes, where the count would keep the PC on an old version for good without a word (F3); and smaller gaps (F4 to F10). Nothing
was run on systemd or GRUB; every behaviour claim above is THEORETICAL or UNIT.

Verdict: not ready
Findings: F1 high (D-112, E-224 row, KI-10, status, mutants.txt missing); F2 medium (failed check now 3 starts, verified "four starts" docs wrong); F3 medium (check that never finishes -> stuck on old version silently); F4 low (same-id update: count protects one start); F5 low (stale boot_counter=-1 can list a version that never started); F6 low (false "did not finish" cost not in code); F7 low (attempts() not greenboot's parse); F8 low (unsupported wording); F9 low (build checks file, not merged unit); F10 low (test gaps R2, R7, R9).
