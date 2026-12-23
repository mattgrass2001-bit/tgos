# Independent review of E-179 (UNIT and THEORETICAL)

A reviewer who did not write the change read it and tried to break it, on 2026-12-15, in a cloud container with stand-ins (no VM, no PC). Its report follows as written, with scratch paths removed. Every finding was handled before the pull request: see [README.md](README.md#e-179-a-stop-signal-while-the-restart-is-queued).

---

# Review of E-179 (restart(): stop signals held while `systemctl reboot` runs)

**Verdict: not ready.** One medium finding: two planted faults in the new code survive the new tests, and one of them loses the series. The code itself did what it was designed to do in every live case I ran, so closing the medium test gap makes it ready. The low findings can be fixed or accepted.

Base: origin/dev 7a83cd3, plus the uncommitted change in `lab/suite/physical_restarts.py`, `tests/test_physical_restarts.py` and
`evidence/fixes/restart-tests/mutants.py` (with `mutants.txt` and `old-code-e179.txt`). Everything was seen in a cloud container with stand-ins (no systemd, no PC, no VM), and nothing here was seen on real hardware.

Scratch work is under a scratch folder outside the repository (not kept):
- `live/`: a stand-in `systemctl` (a shell script), `driver.py` and `run.py`. These run the real `restart()` in a child process that has its own process group. The child gets `start()`'s handlers (or Python's defaults for `boot()`), and the 120 s wait is cut to 3 s. Real signals then go to the Python process, to the stand-in `systemctl`, or to the whole group (which is how Ctrl+C arrives).
- `mut/`: my own planted faults.
- `systemd-src/` and `cpython-src/`: source files I read (systemd v257, CPython 3.13).

## Findings

### 1. medium: two planted faults in the new paths survive the tests, and one of them loses the series
Where: `tests/test_physical_restarts.py`, `test_ctrl_c_while_the_restart_is_queued_is_ignored` and `queue()`.
- **What is untested:**
  - A real Ctrl+C goes to the whole foreground process group, so `systemctl reboot` also dies (rc -2), and `stopping()` then makes the decision. The Ctrl+C test only uses `rc=0`.
  - No test holds two signals.
- **How I showed it:** I copied the repository to a scratch folder and ran the test file against each fault.
  - Fault A: `queued = not p.returncode or (stopping() and signal.SIGINT not in HELD)`. A Ctrl+C with a stopping system then runs the cleanup. Result: **70 passed**.
  - Fault B: `for n in HELD[:1]:` in the queued branch, so only the first held signal is looked at. Result: **70 passed**.
- **Fault B loses the series in a live run:** `run.py start py:SIGINT:reboot,py:SIGTERM:reboot 2 0 running` (Ctrl+C, then the shutdown's SIGTERM, both while `systemctl reboot` runs).
  - Real code: `exit=-15`, no cleanup.
  - Fault B: it waits, then `CLEANUP RuntimeError` (on the PC, `rmtree(HOME)` while the restart goes on).
- **Fix:**
  - Parametrize the Ctrl+C test over `(0, "running")` and `(-2, "stopping")`.
  - Add a case with `SIGINT`, then `SIGTERM` held, expecting `ended == [SIGTERM]` and the series kept.
  - Add the two faults to `mutants.py`.

### 2. low: Ctrl+C or a closed terminal still kills the `systemctl` children, and then the series can still be lost
Where: `lab/suite/physical_restarts.py`, `restart()` and `stopping()`.
- **The mechanism:** `hold` is a caught handler, so the children get the default dispositions at exec (seen live). A terminal's SIGINT, or its SIGHUP, kills `systemctl reboot` and `systemctl is-system-running` as well as Python. So the decision rests on `stopping()`, and that can be wrong in two ways.
- **(a) `systemctl is-system-running` is killed too:** a second Ctrl+C or a hangup while it runs. Its output is then empty, `stopping()` returns False, and the cleanup runs although the reboot is queued.
  - Shown live: `run.py start group:SIGINT:reboot,group:SIGINT:isr 2 0 stopping 2` gives `CLEANUP KeyboardInterrupt`.
  - Shown live: `group:SIGTERM:reboot,group:SIGHUP:isr ... stopping` gives `CLEANUP SystemExit: stopped by signal 15`.
  - On the PC the window is the few milliseconds that `systemctl is-system-running` runs. The shutdown's own SIGTERM/SIGHUP pass over the cgroup can only hit that child if it is forked while systemd's kill loop still runs (inferred, microseconds).
- **(b) logind has accepted the reboot but PID 1 has no job yet:** `systemctl reboot` is killed in that moment.
  - Read in systemd v257 `src/login/logind-dbus.c`. With a delay inhibitor, `bus_manager_shutdown_or_sleep_now_or_later()` sets `delayed_action` and replies at once. `StartUnit(reboot.target)` comes up to `InhibitDelayMaxSec` later (5 s by default).
  - Until then, `manager_state()` (`src/core/manager.c`) says `running`. So a Ctrl+C or hangup that kills `systemctl` after logind accepted gives cleanup plus restart, which is the old lost-series outcome.
  - Without a delay inhibitor the window is the few ms of logind's `StartUnit` call.
  - The shutdown's own SIGTERM is not affected: it is only sent after the job exists, so `stopping()` is right for it.
- **Fix:**
  - Start both children in their own process group (`subprocess.run(..., process_group=0)`, Python 3.11 or later). Terminal signals then reach only Python, and `systemctl reboot` lives to give its real exit code.
  - Prototype in `mut/fix`:
    - `group:SIGINT:reboot 2 0 running`: rc 0, counted as queued, waits.
    - `group:SIGINT:reboot,group:SIGINT:isr 2 1 stopping 2`: waits.
    - `group:SIGINT:reboot 2 1 running`: `KeyboardInterrupt` cleanup, as it should be.
  - Optionally also ask logind's `PreparingForShutdown`, which is true from logind's acceptance on, delayed or not.
  - I also tried blocking the signals in the child instead (`preexec_fn` + `pthread_sigmask`). The mask does reach an exec'd program (`SigBlk 0x4003` seen), but I could not check whether `systemctl` keeps it, so I do not recommend that route without a check.

### 3. low: the tests raise real signals in pytest's own process, so a regression kills the whole test run
Where: `tests/test_physical_restarts.py`, `queue()` (`signal.raise_signal(sig)`) and the not-queued re-raise.
- **What goes wrong:** if the code under test leaves SIGTERM or SIGHUP at `SIG_DFL`, pytest itself dies. It prints no summary, and with the usual `tests/ bench/tests/` command the rest of the suite does not run either.
- **How I showed it:** fault `before = {s: signal.signal(s, signal.SIG_DFL) ...}` gives `...................................F` and pytest exit 143.
- Two lines of the new `evidence/fixes/restart-tests/mutants.txt` end in such a progress line ("S1: no handler for a closed terminal" and "E-179: the handlers gone before the restart is queued"). They count as caught only because the exit code is non-zero, and the file does not say why.
- **Fix:** in the `pr` fixture, set SIGTERM and SIGHUP to a handler that raises a test exception (for example "a real signal reached a default handler") for the length of the test. Or run the signal cases in a child process, as `test_ending_quietly_...` already does.

### 4. low: the docstrings say "a restart is under way", but `stopping` means any shutdown
Where: `stopping()` docstring, `restart()` docstring ("A system that is stopping counts as queued").
- **What systemd does:** `manager_state()` returns `MANAGER_STOPPING` when `shutdown.target` is active or has a start job. `systemd-reboot.service`, `systemd-poweroff.service` and `systemd-soft-reboot.service` all `Requires=shutdown.target`. So a power-off, halt, kexec or soft-reboot that someone else started also counts as "queued".
- **What happens then (read in the code):**
  - logind refuses our Reboot with `OPERATION_IN_PROGRESS` while another action is under way (`logind-dbus.c`, about line 2290). So "the person chose power off" gives rc not 0 and `stopping`. The series is kept and the PC powers off.
  - At the next power-on, `boot()` either continues or ends the series by `LIMIT`. If `select(PLAN[n+1])` had chosen a changed entry, that entry starts once and S2 handles it.
  - That is the same state as a power-off one second after a successful `systemctl reboot`, which the guide already covers ("switch the PC off and on again: the tests go on").
  - In `boot()` this is better than before: the old code ran `finish()` while the power-off went on.
- No bad state found. Fix the wording to "systemd is shutting down (a restart, or a power-off that someone else started)", and say what that means for the next start.

### 5. low: after the restart is queued, Ctrl+C does nothing for up to 120 s, and the program says nothing about it
Where: `restart()`, queued branch (`SIGINT` set to `SIG_IGN`).
- **When it matters:** only if rc 0 comes but no restart follows. `logind-dbus.c` `manager_dispatch_delayed()` logs "Error during inhibitor-delayed operation (already returned success to client)". This is rare.
- **What goes wrong:** before E-179, a Ctrl+C in that window ran the cleanup. Now it is ignored, and the remaining ways out (closing the terminal, `kill`) end the program without the cleanup. That part is the same as before for SIGTERM and SIGHUP. The service stays enabled until the next start, where it continues or ends by `LIMIT`. Nothing is left in a changed start, because `PLAN[0]` is ordinary.
- Shown live: `py:SIGINT:wait` is ignored, then after the wait `CLEANUP RuntimeError`.
- **Fix (optional):** print one line after the restart is queued, for example "Ctrl+C no longer stops it; if the PC has not restarted in two minutes, the program cleans up by itself".

### 6. low: the records still describe the old L2 choice
- `evidence/fixes/restart-tests/README.md` row L2 still says "The stop signals go back to the default ... only after `systemctl reboot` returned 0".
- Finding 2 of the rehearsal README still says "**Not changed here.**".
- `HANDOFF-restart-tests.md` step 4 still asks whether to keep L2.
- No E-179 row exists in `DEVELOPMENT.md`.
- **Fix:** update these with the change (CLAUDE.md, "Record it").

### Pre-existing, not caused by E-179 (for the record)
- `systemctl reboot` turns itself into a soft-reboot when `/run/nextroot` is a mount point (`systemctl-logind.c`, `SD_LOGIND_SOFT_REBOOT_IF_NEXTROOT_SET_UP`). After a soft-reboot `boot_id` is the same, so `boot()` returns "not restarted yet" and the series stalls, with the module traces of N-08a still there. This is unlikely on ostree, because `start()` refuses a staged deployment.
- `leave()` catches only `OSError` and `RuntimeError`. A SIGINT to the service while its `systemctl reboot` runs (not realistic for a service) leaves the login locked. The behaviour is the same as before E-179.

## Checked and found fine
- **Test runs:**
  - The worktree's tests: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_physical_restarts.py` gives 70 passed.
  - The new tests against the old `physical_restarts.py` (origin/dev) give 19 failed, 51 passed, which matches `old-code-e179.txt`.
- **Live runs with real signals, real code**, as `run.py MODE SIGNALS REBOOT_SLEEP REBOOT_RC SYSTEM`:

  | Case | Result |
  |---|---|
  | start, group SIGINT during reboot, running | `KeyboardInterrupt` cleanup |
  | start, group SIGINT, stopping | waits, no cleanup |
  | start, group SIGINT, stopping, then SIGTERM while waiting | exit -15, no cleanup |
  | start, group SIGTERM, stopping | exit -15, no cleanup |
  | start, group SIGTERM, running | `stopped()` cleanup |
  | start, SIGTERM or SIGHUP to Python only, rc 0 | exit -15 or -1, no cleanup |
  | start, group SIGHUP, running | cleanup |
  | boot, group SIGTERM, stopping or running | exit -15 |

  The old code with the same signals: cleanup in both cases I ran (`group SIGTERM ... stopping`, `py SIGTERM ... rc 0`). The change does close the rehearsal's inferred mechanism.
- **systemd:**
  - `stopping` is a sound sign for the shutdown's own SIGTERM. PID 1 queues `reboot.target`, which pulls `shutdown.target`, in one transaction, and only that transaction sends the stop signal. So `is-system-running` already says `stopping` when the shutdown kills `systemctl` or Python.
  - Read in `manager.c` `manager_state()`, `units/reboot.target` and `units/systemd-reboot.service`.
  - That root's `systemctl` reaches PID 1 over its private socket during the shutdown is from memory, not read.
- **CPython 3.13:**
  - `signal.signal()` runs pending Python handlers before it changes a handler (`Modules/signalmodule.c`, "Check for pending signals before changing signal handler"). So a signal that tripped while `hold` was in place is recorded, not lost.
  - The remaining window, between that check and `PyOS_setsig`, is a few instructions. A signal lost there prints "Signal N ignored due to race condition", and the shutdown's SIGKILL follows anyway.
  - PEP 475: a held signal during the `subprocess.run` wait does not interrupt `systemctl`, which completes. Seen live: SIGTERM to Python only, then rc 0 and `end_quietly`.
  - `hold` returns no exception, so `subprocess.run` no longer `kill()`s `systemctl reboot` when a signal comes, as the old `stopped()` did through `run()`'s `except: process.kill()`.
  - `raise_signal()` runs the handler at once (`KeyboardInterrupt` or `SystemExit` from the `finally`, which replaces any exception in flight). With `SIG_DFL` it ends the process, and the subprocess test covers that.
- **Order of handler changes:** a signal between the three `signal.signal(s, hold)` calls runs `stopped()` before any reboot command, which is correct. A second signal inside the `finally` is either held and seen by the `HELD` loop or `if HELD`, or handled by the handler that was just put back. A signal during the restore loop that raises leaves a handler as `hold`, but `start()`'s except branch then sets everything to `SIG_IGN`.
- **`boot()` and `leave()`:**
  - With Python's defaults, every outcome is the same as before, except that a non-zero `systemctl reboot` while stopping now keeps the series. That is better (finding 4).
  - `HELD.clear()` matters there: a queued restart with only SIGINT held, then `RuntimeError`, `finish()` and `leave()`. The test for it is valid.
- **The other new tests:** each fails on the old code. `test_ending_quietly_...` runs in a child process (safe), `test_stopping_...` covers timeout and OSError, and the fixture puts all three handlers back after each test.
- **Planted faults:** the 14 E-179 faults in `mutants.py` are applied and caught. I re-ran one: pytest was killed, as finding 3 says.
