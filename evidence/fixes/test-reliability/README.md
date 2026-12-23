# Two unit-test faults that had nothing to do with the code under test (2026-12-15, UNIT)

`DEVELOPMENT.md` E-131. This is a change to the tests only. It was made and run in a cloud container on `dev` at `3b825ae`, then
moved onto `11e64de`. The tests it changes and the dashboard helper are the same in both. An independent review (a second reviewer)
found it sound. Its three notes are taken in: the timing that is left, a folder that can be entered but not read, and the commit
the logs name.

## The dashboard helper's wait was judged by the clock

`tests/test_dashboard_helper.py` checks that `tgos-dashboard-helper status` waits for processes that still held CAP_SYS_RAWIO when
the capability was dropped (E-064). Whether the helper had waited was judged by how long the run took. A run that took more than
0.25 s had to report a wait. On GitHub's runner one run took 4.4 s for an empty result file and did not wait once (job of
2026-12-15, `tests/test_dashboard_helper.py:266`: `took=4.418909434, said=[]`), so the test failed. A busy machine can stall any
run like that.

**Now.** The fixture gives the helper its own view of `time` and counts its pauses (`slept`, each `WAIT_STEP` = 0.1 s). "It waited"
means at least one pause. "It stopped when the process ended, not at the 5 s limit" means pauses that add up to less than 3 s.
A stall makes the pauses fewer, never more. Wall-clock times are checked only from below, or against the 30 s that a process
which stays alive lives. One timing is left: the processes that should end do so 0.2 to 1 s after they start. A stall of that
length before the helper's first look finds them gone, and the tests that expect a wait fail. The independent review showed this
with a 1.0 s stall at that point. It is not the stall that CI had. The time module of the test and of its threads is no longer changed.

[dashboard-check.txt](dashboard-check.txt), made by [dashboard-check.py](dashboard-check.py), runs the 11 tests of the wait:

- `stall` uses [stall.py](stall.py), which makes reading an empty result file take 1.5 s. This replays the CI failure. The old
  file fails, and the new one passes.
- W1 to W4 are four wrong helpers: one never waits, one waits to the limit after the process ended, one counts a result of another
  start, and one does not give up at the limit. Each is still noticed.

## Lab-only tests stopped where the lab's folders belong to root

Three test files read files that only the lab has, under `/srv/tgos-lab`:

- AlmaLinux's shim in `tests/test_boot_path.py`;
- unpacked GRUB packages in `tests/test_bootpath_anchor.py`;
- the TGOS kernels in `tests/test_round4c.py`.

They asked `Path.exists()` whether those files were there. On the development PC outside the lab, `/srv/tgos-lab` exists and parts
of it belong to root. For a normal user, pathlib in Python 3.13 and earlier then raises PermissionError instead of answering. Two
files stopped while pytest collected them, and the third failed two tests.

**Now.** `tests/lab_files.py` has `readable(path)`. It is true only for a file that this user can read, or a folder that it can
list and enter, and it never raises. The three files use it, so their lab-only tests are skipped there, as KI-21 intends.
`tests/test_lab_files.py` tests it with stand-ins for a refused `stat` and `access`, because root can read anything.

[lab-paths.txt](lab-paths.txt), made by [lab-paths.sh](lab-paths.sh), replays the failure. Root makes the lab's folders mode 700,
both with `/srv/tgos-lab` itself mode 755 and with it mode 700. They live on a tmpfs over `/srv` in a mount namespace of their own,
so a real lab is never touched. The tests then run as `nobody`:

- The three old files: 2 errors while pytest collected them.
- This change: 178 passed and 5 skipped.

Run alone, the old `tests/test_round4c.py` failed 2 tests the same way.

## Not shown

- These runs were not repeated on the development PC itself.
- `readable()` looks only at the folder or file it is given. A lab folder that this user can enter but whose files it cannot read
  would still fail its test. The lab does not set up its files that way.
- No check stops a new test from reading a lab path with `Path.exists()` again. `tests/test_lab_files.py` checks only the four
  places that are known.
