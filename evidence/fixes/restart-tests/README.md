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

The report: [review.md](review.md) (an independent agent, UNIT and THEORETICAL, no VM). Verdict "not ready": no blocker or high
point, four medium ones.

| | What changed |
|---|---|
| M1 | `ALL_PLAN` holds every start and `plan_for()` leaves N-03d out on a processor that is not Intel's; the tests use `ALL_PLAN`, so they pass on AMD runners too, and one test covers the AMD plan |
| M2 | This record, the review's own report ([review.md](review.md)) and DEVELOPMENT.md E-175; the stale links in the hand-off fixed |
| M3 | An update during the series leaves the unit enabled in the deployment before it (its `/etc` is its own). `ConditionPathExists=` on the program's copy in the shared `/var` makes such a unit do nothing (no lock of the login, no stop of the update timer). `start()` also refuses while `uupd-manual.service` (Bazzite's updater app) is starting or `rpm-ostree status` shows a transaction |
| M4 | The tests' stand-in for `systemctl reboot` now ends the program (a `BaseException`) and notes what is there at that moment; the whole unit text is compared; one case for each path that ends the series |
| L1 | The `try` of `start()` begins right after the earlier result is renamed (`start_files()` is inside it) |
| L2 | The stop signals go back to the default inside `restart()`, only after `systemctl reboot` returned 0 |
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
