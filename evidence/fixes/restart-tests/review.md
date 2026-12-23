# Second safety review of lab/suite/physical_restarts.py

The reviewer's report as written, unchanged except for this heading and note and words about who did the work. It read a working copy of `dev` with `a158335`
(the branch `wip/restart-tests`) and the first changes for S1 to S6 (local commit `c15e3ed`; `91e5a12` is `a158335` cherry-picked onto `dev` at `d8fc19f`; neither
was pushed). Line numbers refer to that copy. How each point was handled: [README.md](README.md#the-second-reviews-points-and-their-changes).

Reviewer: independent, 2026-12-15. Level: UNIT and THEORETICAL only (cloud container; no VM, no PC).
Nothing in the repository was changed. Planted faults were made in copies under the review's own scratch folder.

(Written as the review goes; the verdict is at the end.)

## What was run (UNIT and THEORETICAL; nothing in a VM or on a PC)

- `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_physical_restarts.py` in the worktree: **25 passed** (Intel container).
- The same tests against 91e5a12's `physical_restarts.py` and `physical.py`: **21 failed, 4 passed** (the hand-off's "21 of 25" is right).
- `evidence/fixes/restart-tests/mutants.py`: **22 of 22 caught** (the hand-off's claim is right).
- The reviewer's own planted faults (25 more): **19 missed**, list in finding M4.
- Whole suite in a copy: `tests/` and `bench/tests/`: 3956 passed, 52 skipped (Intel container, Python 3.13).
- The tests with `/proc/cpuinfo` treated as AMD: **1 failed** (finding M1).
- systemd: `units/basic.target` read at v257, v258, v259 and main (no `After=timers.target`); `src/core/timer.c` (timer default
  dependencies) and `src/core/job.c` (`job_is_runnable`, `job_compare`) read at main; `uupd.timer` and `uupd.service` read from
  ublue-os/uupd main. `systemd-analyze verify` (systemd 255, the container's own units) over the unit as written, plus `uupd.timer`,
  `uupd.service`, `tgos-bootentries.service` and a stub display manager: no ordering cycle. Control: with a drop-in
  `basic.target After=timers.target` it reports "Found ordering cycle on timers.target/start". So the S3 unit lines make no cycle
  with upstream units (UNIT/THEORETICAL; Fedora's and Bazzite's own units were not read).
- A child process that sends itself SIGHUP during `copytree` and during `tgos --version` in `start()` (finding L1).
- A probe test where a successful reboot ends the program (finding M4): it passes on the change and catches two faults that the
  shipped tests miss.

This review used no VM. It does **not** complete step 4 of the hand-off ("a fresh agent that may use the VM").

## Findings

### Blocker / high

None found in the program's safety logic.

### Medium

**M1. A test fails on an AMD processor, which includes many GitHub-hosted CI runners.**
`tests/test_physical_restarts.py:94` and `:128-129`. `PLAN` is filtered at import by `/proc/cpuinfo`
(`lab/suite/physical_restarts.py:67-68`). The fixture line `[p for p in m.PLAN if p[0] in INTEL_PLAN] if len(m.PLAN) == 7 else m.PLAN`
does nothing on either processor (on Intel it filters a list that is already the Intel list; on AMD it keeps the AMD list). On AMD,
`test_the_time_limit_in_a_changed_start_restarts_into_the_ordinary_one[words3-drop3]` (`intel_iommu=on` taken out) fails, because
`changed_start()` rightly ignores that word when N-03d is not in `PLAN`. Reproduced by treating the CPU as AMD in a copy:
`1 failed, 24 passed`. `.github/workflows/tests.yml` runs `tests/` on `ubuntu-24.04` runners, a share of which have AMD EPYC
processors, so pull requests into `main` will fail at random.
Fix: keep the unfiltered list in the program (for example `ALL_PLAN`, with `PLAN` derived from it), set `m.PLAN = m.ALL_PLAN` in the
fixture, and add one AMD case: with the AMD plan, a start without `intel_iommu=on` is not a changed one (no restart).

**M2. The record that the documents link does not exist; E-175 has no row.**
`HANDOFF-restart-tests.md:14` and `:310`, `docs/status.md:250` link `evidence/fixes/restart-tests/README.md`, which is not in the
commit; `mutants.py`'s docstring names `mutants.txt`, which is not there either. `E-175` is cited in the hand-off, `docs/status.md`,
`docs/known-issues.md` (KI-37) and `docs/roadmap.md`, but DEVELOPMENT.md has no E-175 row. `tools/linkcheck.py` over the changed
documents: 6 broken links (the 3 above, and 3 stale anchors in the hand-off: `DEVELOPMENT.md#d-003--...`, `#5a-status-2026-12-11`,
`#6-remaining-tasks--open-questions`). The hand-off says "an independent review read the change" with no record of that review
in the repository (CLAUDE.md: nothing is done without linked evidence).
Fix: add the README (what ran, where, which Python, the counts above, the mutants' output), the E-175 row, and fix or drop the
anchors; name the review and link its record, or take the sentence out.

**M3. S3 is only partly handled: an update during the series leaves the unit enabled in the other deployment, and now it stops the
update timer there at every start.**
`lab/suite/physical_restarts.py:326-341` (unit), `:373-374`; guide `docs/physical-validation.md` step 6 ("an update that you start
yourself ends them at the next start"). ostree merges `/etc` into a staged deployment when it is finalized at shutdown, so the new
deployment gets the unit; `changed_system()` then ends the series there, and `remove()` removes the unit from the new deployment's
`/etc` only. The old deployment (now the rollback) keeps `tgos-restart-tests.service` enabled. This was in the first review's S3
row ("the old deployment (now the rollback) kept the service enabled") and is not in the "Applied" table. Whenever that deployment
starts (chosen in the boot menu, `rpm-ostree rollback`, or greenboot's automatic rollback), the unit touches `/run/nologin`, runs
the new `ExecStartPre=-/usr/bin/systemctl stop uupd.timer`, and then fails (the program folder in the shared `/var` is gone), at
every start. The daily update is then off on that deployment, silently.
The way in is real: `start()` (`:265`) checks `uupd.service` and `rpm-ostreed-automatic.service`, but not `uupd-manual.service`
(Bazzite's updater app; the image has drop-ins for it) and not an rpm-ostree transaction in progress, so an update the maintainer started
in the updater app shortly before can stage during N-08a or the first start.
Fix: add `ConditionPathExists=/var/lib/tgos-restart-tests/program/lab/suite/physical_restarts.py` to `[Unit]` (without that file
the program cannot run anyway, so this costs nothing, and a stale unit then does nothing); in `start()` also refuse while
`uupd-manual.service` is activating or `rpm-ostree status --json` shows a `transaction`; say in the hand-off that the earlier
deployment keeps the unit after such an end.

**M4. The tests' stand-in for a restart lets code run after the reboot, which never happens on the PC; several faults are missed.**
`tests/test_physical_restarts.py:61-62` (`systemctl reboot` returns 0), `:98` (`time.sleep` patched): `restart()` then always
raises "did not restart", `leave()` takes its failure branch, and whatever comes after the reboot call still runs. So the order
"remove, then reboot" is checked only in `finish()` (`:136-138`), not in `boot()`'s broken-state branch, and the login lock during
`leave()`'s restart is never checked. Planted faults that the 25 tests miss (each in a copy; script in the review's scratch folder):
- broken state: `leave()` before `remove()` (`physical_restarts.py:392-395`);
- `leave()` does not write `/run/nologin` before its restart (`:177`);
- `ending = True` taken out of the `changed_system`, `n >= len(PLAN)` or last-start path (`:370`, `:374`, `:384`) (only the time-limit
  path is covered);
- no `SIG_IGN` while `start()` cleans up (`:311-312`);
- the stop signals reset to `SIG_DFL` before `select(PLAN[0])` instead of after it (`:306-308`);
- `traces = True` from the start (`:298`);
- `booted_commit()` takes the first deployment instead of the booted one (`:199`);
- `remove()` leaves `/run/nologin`, or does not start `uupd.timer` again (`:227-229`);
- free space of `/` instead of `/var`, or `FREE` 1 MB (`:50`, `:270`);
- unit: the two `ExecStartPre` lines swapped; no `RuntimeMaxSec`; no `ExecStopPost`; `Type=oneshot` instead of `exec`;
- S4: a retry after a timeout too; a JSON result asked for again when the exit code is 2.
Fix: let the fake `systemctl reboot` raise a `BaseException` subclass (the program ends there), and assert the state at that moment:
unit gone, `cleanup` done, `disable` done, state gone, `/run/nologin` present. A probe test written that way passes on the change and
catches the first two faults above. Assert the whole unit text against an expected text. Add a case per `ending` path where
`write_summary` raises.

### Low

**L1. S1: a signal between the new handlers and the `try` leaves `/var/lib/tgos-restart-tests` behind.**
`lab/suite/physical_restarts.py:279-297`. The handlers are set at `:279`, but `HOME.mkdir()`, the program copy, the CA files and
`tgos --version` (`:282-297`) come before the `try` at `:299`. Reproduced in a child process: SIGHUP during `copytree` leaves
`home/`, `home/program`, `home/raw`; SIGHUP during `tgos --version` also leaves the two CA files. Ctrl+C there does the same. No unit,
no `next_entry` and no N-08a in that window, and the next run renames the folder, so only a leftover.
Fix: begin the `try` right after the `HOME.rename(...)` (not before it, or the `except` branch's `rmtree(HOME)` would delete the
earlier result).

**L2. S1: between `SIG_DFL` and the queued reboot, a signal still kills the program with the unit enabled (S1 case (c)).**
`:307-309`, `:212-217`. The window is the time to start `systemctl reboot` and for it to queue the job (milliseconds). A signal there
leaves the service enabled without a restart, and the next restart by hand runs the series without a word.
Fix: reset to `SIG_DFL` only after `systemctl reboot` has returned 0 (inside `restart()`, after the return-code check; in `boot()` and
`leave()` there are no handlers, so it changes nothing there). A signal before that then runs the cleanup while the PC shuts down:
the safe side.

**L3. S1: a second signal inside the `except` branch, before the `SIG_IGN` loop, skips the cleanup.**
`:310-312`. A closing terminal can deliver SIGHUP twice (from the kernel to the foreground process group, and relayed by `sudo`).
The window is a few bytecodes. Fix: let the handler set `SIG_IGN` for the stop signals itself before it raises `SystemExit`.

**L4. S2: the login is free for a moment in the changed start, and the update timer is started there, just before `leave()` restarts.**
`:220-229`, `:171-178`. `remove()` deletes `/run/nologin`, then runs `systemctl is-enabled uupd.timer` and
`systemctl start --no-block uupd.timer`; only then does `leave()` write `/run/nologin` again. The display manager is already up
(`Type=exec`). A login in that fraction of a second would be ended by the forced restart. `uupd.timer` has `Persistent=true` and
`RandomizedDelaySec=15m`: if 04:00 was missed it fires 0 to 15 minutes after the start, so there is a small chance that an update
starts seconds before the restart.
Fix: decide `changed_start()` once in `finish()`; when a restart follows, `remove()` keeps `/run/nologin` (with the `leave()` text)
and does not start the timer (it is enabled and starts by itself at the next start).

**L5. S2: when `leave()`'s restart fails, the summary still says the PC restarts once more, and only the journal says otherwise.**
`:239-240`, `:179-181`. The maintainer then logs in to a changed start that the summary calls handled. Fix: append the failure to
`summary.txt`/`summary.json`. In the guide, one sentence covers this, S5 and a timed-out `ExecStartPre`: "Before you start a game,
check that `tgos status` (or the dashboard) says met; if it does not, restart once." Every changed start is `not_met` by design.

**L6. S4: a refusal followed by a good result disappears from the published summary.**
`lab/suite/physical.py:127-135`. `tgos attest` prints JSON on every completed attestation, `not_met` and unauthenticated ones too
(`src/tgos/cli.py:157-174`), so a verdict is never asked for again: right. But every `AgentError` is retried, the verifier's refusals
(HTTP 400, for example a quote that does not match) among them; when the second try gives a result, the first refusal is only in
`raw/<name>.stderr.txt`, which stays private. No real verdict is hidden; one refused attestation can be.
Fix: return the first try's reason with the result and add it to `observed` ("needed a second try: ..."). Consider a short wait
(5 to 10 s) before the retry, because module loads come in bursts and an immediate retry may hit the same burst.

**L7. S3: `changed_system()` can use most of the service's time limit.**
`:186`, `:198`. Both calls use `ph.sh`'s 900 s timeout. `settle()` (up to 360 s) plus a hanging `rpm-ostree status` (900 s) exceeds
`RuntimeMaxSec=1200`, and the start ends on the S5 path (login free, no `leave()`). Fix: `timeout=60` for both.

**L8. Documents say a little more than was shown.**
- `docs/physical-validation.md` step 6, "So far it has run in a lab VM only": only an earlier version has; this one has run nowhere.
- Same step, "The daily update does not run during the tests": derived (THEORETICAL); only `uupd.timer` is stopped, not
  `uupd-manual.service`, and the order was not seen in a start of this version.
- Same step: "If the tests end early while the PC runs one of the changed starts, the PC restarts once more by itself": not when the
  service hits `RuntimeMaxSec` (S5) or the restart fails (L5).
- `HANDOFF-restart-tests.md` section 7, "An early end in a changed start (S2, S5, S6): until fixed, ...": now changed in code
  (S2, S6), not in S5; update the wording.
- Hand-off S3 row: "no ordering cycle ... read in systemd's units": right for upstream v257 to main (checked here, with
  `systemd-analyze`), but name the level (THEORETICAL/UNIT) and say that Fedora's and Bazzite's units were not read.
- The guide does not tell the maintainer where `warn()` writes (`journalctl -t tgos-restart-tests`), nor what to do after closing the
  terminal before the first restart ("restart once before you start a game").

**L9. Test hygiene.**
`tests/test_physical_restarts.py:323` restores `sys.__stdout__`, not the stream that was there before (pytest's); use
`monkeypatch.setattr(sys, "stdout", ...)`. The child test (`:245-300`) would fail if a CI runner had SIGHUP blocked in its signal
mask (inherited across exec; `signal.signal` does not unblock it): add `signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGHUP})`
in the child. `load()` (`:23-29`) and `physical.py`'s import (`sys.path[:0] = [/usr/lib/tgos/src, REPO, GUEST]`) change `sys.path`
for the rest of the test session; on a TGOS PC the installed package comes first. Harmless today (the whole suite passes), fragile.

### Info (checked and found right, or outside this change)

- **S1, `SIG_DFL` before the restart:** right in principle. At shutdown logind's session scopes get SIGTERM and, with
  `SendSIGHUP=yes`, SIGHUP; both are back to default, so the program dies without removing the service. SIGINT keeps Python's
  default: Ctrl+C during the 120 s wait after a queued reboot runs the cleanup while the PC shuts down (series lost, safe side).
- **S1, `SIG_IGN` in the `except` branch:** not unkillable (SIGKILL works). The ignore is inherited by the cleanup's children
  (`systemctl`, the `unshare`/`grub2-editenv` shell, `logger`), which is good against a hang-up sent to the whole process group;
  the side effect is that at a shutdown they wait for SIGKILL. It hides nothing that the program reports.
- **S1, `warn()` through `logger`:** right (util-linux, `/dev/log` to the journal; it survives a hang-up). If `logger` were missing,
  the exception would come after the cleanup.
- **S2, loops:** none found. `leave()` runs only after `remove()` (`finish()`'s `finally`, `boot()`'s broken-state branch), and lands
  in the default entry, which is ordinary: the copies sort last, `tgos mode general` sets only the one-shot `next_entry`
  (`src/tgos/mode.py`), and `cleanup()` unsets it. In an ordinary start `changed_start()` is false. Even if `remove()`'s
  `systemctl disable` timed out, the next start is ordinary and `leave()` does nothing there; the series goes on or ends.
- **S2, ordinary starts and AMD:** an ordinary start of a `met` PC cannot contain `iommu=pt`, `mitigations=off`, the mask, or lack
  `intel_iommu=on` (each fails a check, and `start()` refuses a PC that is not met). On AMD the filtered `PLAN` leaves
  `intel_iommu=on` out of `changed_start()`, and the protected parameters carry `intel_iommu=on` on every x86 PC anyway.
- **S2, `leave()` from `start()`:** not reachable: `start()`'s `except` calls `remove()` only. Running the hidden `boot` action by
  hand in a changed start would restart the PC (root only; info).
- **S2, `ending`:** correct where it is set; `finish()` cannot run twice. Only one of its four paths is tested (M4).
- **S3, the unit:** no ordering cycle (see "What was run"). `uupd.timer` has `After=network-online.target` and, for `OnCalendar`,
  `After=time-set.target time-sync.target`; none of them is after this service. The stop job that `ExecStartPre` queues replaces
  the timer's pending start job and can run at once (`job_compare`: a stop job goes first), so `systemctl stop` does not wait for
  this service's own start job. If it hung anyway, the default start timeout ends the unit, and `ExecStopPost` (also run after a
  failed start) frees the login; the PC then stays in whatever start it is in (the S5 path). `RuntimeMaxSec` does not cover
  `ExecStartPre`.
- **S3, `changed_system()`:** no false "changed" found. A General start boots the default deployment's General entry
  (`tgos-general-0`; `start()` requires the default deployment to be the booted one), so the checksum is the same. With layered
  packages, `checksum` is the layered commit, fixed for the deployment. Possible false "changed", all on the safe side: `tgos
  --version` failing (empty string), or `sudo`'s `secure_path` and systemd's `PATH` finding different `tgos` binaries.
- **S6 and the gate:** a real PC is refused before anything is written (tested); a rehearsal still passes (`virtual` and
  `--rehearsal`). `systemd-detect-virt` also reports containers; `--vm` would stop a toolbox on the real PC from passing with
  `--rehearsal` (it would fail at `rpm-ostree` anyway). The test that asserts `REHEARSED is False` is a useful tripwire.
- **Child-process SIGHUP test:** safe in CI as root (it signals only itself; every PC command is a stub; all files are under the
  test's temporary folder) and deterministic (a signal to itself in a single-threaded process). See L9 for the signal mask.
- **Autologin [UNVERIFIED], not from this change:** the lock rests on `pam_nologin` in the display manager's PAM stack. An autologin
  stack (Bazzite's Steam Game Mode autologin) may not include it. Worth one look in the rehearsal, or a refusal when autologin is set.
- **Not from this change:** when the attestation breaks in the N-03b or N-03d start, `examine()` never runs the attack, and N-09j or
  N-09i is missing from the summary instead of counted as failed.

## Verdict

**Not ready.** The safety logic of S1 to S6 holds up: no blocker or high finding, no restart loop, no ordering cycle. But four medium
findings should be fixed first: a test that fails on AMD runners (M1), the missing record and E-175 row with broken links (M2), the
unit left enabled in the other deployment after an update during the series, where it now stops the update timer (M3), and a test
stand-in that runs code after the reboot (M4). The low findings L1 to L9 are small and can go in the same change. After that: the
VM rehearsal and a second safety review with the VM (hand-off steps 3 and 4), which this review is not.
