# Restart tests: the safety reviews' points changed in code (E-175, UNIT)

The tests on a real PC that need a restart (`lab/suite/physical_restarts.py`, roadmap task 1) were on the branch
`wip/restart-tests` (`a158335`) with an unfinished list of six findings of their safety review (S1 to S6). On 2026-12-15 the
work was brought onto `dev`, S1 to S6 were changed in code, a second review without a VM read the change, and its points were
changed too. What is left, in order: [HANDOFF-restart-tests.md](../../../HANDOFF-restart-tests.md), section 6.

**Level: UNIT.** Everything below ran in a cloud container (Linux, Python 3.13.18, Intel processor, as root), with stand-ins for
the PC: no VM, no PC, no real `systemctl`, `rpm-ostree`, GRUB or TPM. Nothing of it has been seen in a start.

## What changed

- `lab/suite/physical_restarts.py`: the changes of S1 to S6 (the hand-off's section 3, "Applied on 2026-12-15") and of the
  second review (table below). `REHEARSED = False`: the program refuses a real PC until the rehearsal in a VM and a review with
  the VM (hand-off steps 3 and 4) are recorded.
- `lab/suite/physical.py`: `Pc.attest()` asks once more, after 5 s, when `tgos attest` gives no result (S4, L6).
- `tests/test_physical_restarts.py`: new, 47 tests. The stand-in for `systemctl reboot` ends the program, as the restart does on
  the PC, and notes what is there at that moment (unit, state, program copy, `/run/nologin`, the commands so far).
- With `a158335` (unchanged here): `tests/system/securitysuite/targets.py` names the suite's copies of a boot entry
  `a-tgos-suite-<tag>.conf`, and `lab/suite/guest/tamper_agent.py` sends an empty device list in the forged AMD report of N-09i.
  A release run's security suite reads both.

## The second review's points and their changes

The report: [review.md](review.md) (an independent reviewer, UNIT and THEORETICAL, no VM). Verdict "not ready": no blocker or high
point, four medium ones.

| | What changed |
|---|---|
| M1 | `ALL_PLAN` holds every start and `plan_for()` leaves N-03d out on a processor that is not Intel's; the tests use `ALL_PLAN`, so they pass on AMD runners too, and one test covers the AMD plan |
| M2 | This record, the review's own report ([review.md](review.md)) and DEVELOPMENT.md E-175; the stale links in the hand-off fixed |
| M3 | An update during the series leaves the unit enabled in the deployment before it (its `/etc` is its own). `ConditionPathExists=` on the program's copy in the shared `/var` makes such a unit do nothing (no lock of the login, no stop of the update timer). `start()` also refuses while `uupd-manual.service` (Bazzite's updater app) is starting or `rpm-ostree status` shows a transaction |
| M4 | The tests' stand-in for `systemctl reboot` now ends the program (a `BaseException`) and notes what is there at that moment; the whole unit text is compared; one case for each path that ends the series |
| L1 | The `try` of `start()` begins right after the earlier result is renamed (`start_files()` is inside it) |
| L2 | The stop signals go back to the default inside `restart()`, only after `systemctl reboot` returned 0. *Changed by E-179 (below): until it is clear whether the restart is queued, a stop signal only waits* |
| L3 | The handler `stopped()` ignores further stop signals before it ends `start()`; the `except` branch ignores them too |
| L4 | `remove(restarting=True)` keeps `/run/nologin` (with the text `LEAVING`) and does not start the update timer when `leave()` restarts right after |
| L5 | A restart that `leave()` cannot make is written to `summary.txt` too, with "before you start a game check that `tgos status` says met" |
| L6 | `Pc.attest()` waits `RETRY_WAIT` (5 s) before the second try and keeps the first try's reason in `retried`; `examine()` puts it into the summary's notes |
| L7 | `tgos --version` and `rpm-ostree status` in `changed_system()` have 60 s limits |
| L8 | The guide's step 6 says that this version has run nowhere yet, marks the claim about the daily update as derived (THEORETICAL), names `journalctl -t tgos-restart-tests`, and says to check that `tgos status` says met before a game and to restart once after a terminal closed before the first restart. The hand-off's S3 row names its level and that Fedora's and Bazzite's units were not read; its section 7 no longer says "until fixed" and names the autologin doubt |
| L9 | The tests use `monkeypatch` for `sys.stdout`, unblock SIGHUP in the child process, and add each folder to `sys.path` only once (`physical.py`'s own import still adds its folders, as before) |
| | Also from the review: `systemd-detect-virt --vm` (a container on the real PC is no VM); when the test of a start breaks, its attack is counted as failed ("not run") instead of missing |

## Results

| What | Result | Output |
|---|---|---|
| `tests/test_physical_restarts.py` on this change | 47 passed | |
| The same, as uid 65534 (a run without root, as on the development PC without `sudo`) | 47 passed | |
| The same tests on the old program (`a158335`'s two files) | 40 failed, 7 passed; the 7 test what the old program already did | [old-code.txt](old-code.txt) |
| Planted faults ([mutants.py](mutants.py)): each one in a copy, then the tests | 58 of 58 caught | [mutants.txt](mutants.txt) |
| The whole suite (`tests/`, `bench/tests/`), on `dev` at `98c0faf` with this change | 4252 passed, 52 skipped | |

The planted faults cover each of S1 to S6, M1, M3, L1 to L7, the gate and the unit's lines, among them the faults that the
second review found unnoticed by the first tests (its M4 list).

Rerun, from the repository's root: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_physical_restarts.py`
and `python3 evidence/fixes/restart-tests/mutants.py` (about one minute).

The numbers above are E-175's. After E-179 the file has 76 tests and `mutants.py` 76 planted faults: see below.

## E-179: a stop signal while the restart is queued

**Level: UNIT.** In a cloud container (Python 3.13.18), with stand-ins for the PC. Nothing of it has run in a VM or on a PC.

**Why.** The lab rehearsal lost a whole series after its first restart ([rehearsal](rehearsal-2026-12-15/README.md), finding 2,
inferred from the code and not reproduced). Before this change, `restart()` set the default handlers for SIGTERM and SIGHUP
only after `systemctl reboot` had returned 0 (L2). A stop signal before that moment, or a `systemctl` that was ended before it
returned, ran `start()`'s cleanup (`remove()` and the removal of the result folder) while the restart went on. The independent
review of this change ([review-e179.md](review-e179.md)) added that a Ctrl+C or a closed terminal goes to the terminal's whole
process group and so ends `systemctl` too.

**What changed** in `lab/suite/physical_restarts.py` (and one argument of `sh()` in `lab/suite/physical.py`):
- While `systemctl reboot` runs, the handler `hold()` only notes SIGINT, SIGTERM and SIGHUP. The signals are held by a handler,
  not blocked: a child keeps a blocked mask, and whether `systemctl` would then still end at the shutdown was not checked.
- The restart counts as queued when `systemctl reboot` returns 0, or when `systemctl is-system-running` says `stopping`
  (new `stopping()`), because the shutdown can end `systemctl` before it says 0. `stopping` means any shutdown, a power-off
  too; the series then goes on at the next start, or ends there at its time limit.
- Queued: SIGTERM and SIGHUP get their default handlers, as before, and a held one ends the program at once through
  `end_quietly()`, without any `except` branch or `finally`. Ctrl+C is ignored from then on, and the program says so, because
  the restart comes all the same.
- Not queued: the earlier handlers come back and the first held signal is raised again, so it does what it did before. In
  `start()` that is the cleanup of S1 (`stopped()`) or Ctrl+C's `KeyboardInterrupt`.
- `systemctl reboot` and `systemctl is-system-running` run in a process group of their own (`sh(..., group=True)`), so a
  Ctrl+C or a closed terminal reaches only the program, which holds it.
- `boot()` and `leave()` use the same `restart()`. In `boot()` a `systemctl reboot` that fails while systemd is stopping no
  longer ends the series through `finish()`.

**The review's points** ([review-e179.md](review-e179.md), verdict "not ready", one medium point, no blocker or high one):

| | What changed |
|---|---|
| 1 (medium) | The Ctrl+C test covers `systemctl` ended with systemd stopping (rc -2 and 1); a new test holds a Ctrl+C and then the shutdown's SIGTERM; both of the review's surviving faults are in `mutants.py` and caught |
| 2 (low) | `systemctl` runs in a process group of its own (above). Not done: asking logind whether a shutdown is being prepared (`PreparingForShutdown`), for the up to 5 s that logind can wait for a delay inhibitor before it starts the restart; with its own process group `systemctl` is no longer ended there by Ctrl+C or a closed terminal |
| 3 (low) | The tests' fixture puts handlers for SIGTERM, SIGHUP and SIGINT in place that raise a test exception, so a fault that leaves a default handler fails its tests instead of ending pytest's whole run; a real signal at a default handler is raised as `Killed` |
| 4 (low) | The docstrings say that `stopping` means any shutdown, and what that means for the next start |
| 5 (low) | After the restart is queued the program prints "The restart is under way: Ctrl+C no longer stops the tests." |
| 6 (low) | This section, the L2 row above, the rehearsal's finding 2, the hand-off's steps 3 and 4, docs/status.md and DEVELOPMENT.md E-179 |
| Older | Not changed by E-179: a `systemctl reboot` becomes a soft reboot when `/run/nextroot` is a mount point, and the boot id then stays the same, so the series would wait (read in systemd's source by the reviewer, THEORETICAL; not expected on ostree). *Changed by E-220 (below).* `leave()` does not catch `KeyboardInterrupt`; it runs only in the service |

Also found while doing this: two of E-175's planted faults ("S2: an unreadable command line counts as ordinary", "L4: the
update timer not started again at the end") broke the program's syntax, so they were caught for the wrong reason. Both are
fixed, and `mutants.py` now refuses a fault that does not compile ("VOID").

**Results**

| What | Result | Output |
|---|---|---|
| `tests/test_physical_restarts.py` with this change | 76 passed (29 new tests, one changed) | |
| The same tests on `dev` 7a83cd3's `physical_restarts.py` and `physical.py` | 25 failed, 51 passed; of the 30 new or changed tests, the 5 that pass check what the old program already did (a signal when no restart is queued, a failed `systemctl`) | [old-code-e179.txt](old-code-e179.txt) |
| Planted faults: 76, among them 19 for E-179 and the rewritten L2 fault | 76 of 76 caught, none void | [mutants.txt](mutants.txt) |
| The whole suite (`tests/`, `bench/tests/`) | see DEVELOPMENT.md E-179 | |

**Not shown.** Any of it in a VM or on a PC: step 4 of the [hand-off](../../../HANDOFF-restart-tests.md) tries it in the VM.
That `systemctl reboot` works from a process group of its own on the PC was not tried (no terminal input is needed as root).

## E-220: a full restart, never a soft reboot or a kexec

**Level: UNIT**, from systemd's source (THEORETICAL for what a real `systemctl` does). Nothing of it has run in a VM or on a PC.

**Why.** Since systemd 255, `systemctl reboot` asks logind for a soft reboot when an OS tree is prepared in `/run/nextroot`
(from 256 only when it is a mount point), and for a kexec when a kexec kernel is loaded (`/sys/kernel/kexec_loaded`; a kdump
crash kernel does not count). ostree's `admin prepare-soft-reboot` and bootc's `upgrade --soft-reboot` prepare `/run/nextroot`
(their documentation, read on 2026-12-15). Neither turn passes the firmware and the boot menu. The series needs both at every
start: the boot menu takes the entry that `select()` chose once, the TPM is reset, and N-08a's traces go. After a soft reboot the
boot id stays the same, so `boot()` would end at once without a word and leave the login locked. Read in systemd's
`src/systemctl/systemctl-logind.c` at the tags v254 to v258 (v254 has neither turn, v255 has both with a switch each) and
`src/login/logind-dbus.c` on `main`.

**What changed.** `restart()` runs `systemctl reboot` with `SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT=1` and `SYSTEMCTL_SKIP_AUTO_KEXEC=1`
(`FULL_RESTART`). The `systemctl` client reads both; logind only acts on the flags the client sends, so nothing else needs them.
`systemctl --force reboot` (systemd's own `systemd-reboot.service`) calls PID 1 directly and sets neither flag.

**The review** ([review-e220.md](review-e220.md), verdict "ready", no blocker or high point):

| | What changed |
|---|---|
| 1 (medium) | This section and DEVELOPMENT.md E-220, marked UNIT; what a real `systemctl` does with the switches is [UNTESTED] |
| 2 (low) | The comment above `FULL_RESTART` says "from 256 only when it is a mount point" and what `boot()` does after a soft reboot. The two tool names were read in ostree's man page `ostree-admin-prepare-soft-reboot` and bootc's `bootc-upgrade` page |
| 3 (low) | Not done: a refusal in `start()` when a kexec kernel is loaded or `/run/nextroot` is mounted. The switches cover every restart that the program asks for; a restart that someone else asks for during the series is outside it, as before |

**Results**

| What | Result | Output |
|---|---|---|
| `tests/test_physical_restarts.py` with this change | 80 passed (4 new) | |
| The new tests on `dev` 7ebaeaa's program | 4 failed, 76 passed | [old-code-e220.txt](old-code-e220.txt) |
| Planted faults: 81, among them 5 for E-220 | 81 of 81 caught, none void | [mutants.txt](mutants.txt) |

## Not shown

- Any start: the order of the unit before the login screen and the update timer, the lock of the login, `leave()`'s extra
  restart, the condition that silences the unit in the deployment before an update, a closed terminal, a full disk, an update
  during the series. Each has a case for the VM rehearsal (hand-off section 5 and step 3, `lab/suite/provoke_restarts.py`).
  *Since 2026-12-15 (VIRTUAL, [rehearsal](rehearsal-2026-12-15/README.md)):* the unit's order before the login screen, `leave()`'s
  extra restart (`limit`, `damaged`), a hang and a reset during the series, and the cases of the hand-off's section 5 were
  seen in a lab VM. Not run there: a closed terminal (S1), an update during the series (S3), a failed attestation (S4), a full
  disk (S6), the unit's condition in the deployment before an update, and a login attempt while the login is locked.
- Whether a start that logs in by itself (autologin) honours `/run/nologin` **[UNVERIFIED]**.
- The real PC (E-070 is kept for that run).
