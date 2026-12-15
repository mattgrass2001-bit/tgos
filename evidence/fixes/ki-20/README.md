# KI-20: the dashboard test that failed on every PC that runs TGOS (2026-12-15, UNIT)

`DEVELOPMENT.md` E-080. Done in a cloud container as root, without a VM, a lab or a TPM, on `dev` at `37794b8`.

**The fault.** `tests/test_round4_protocol.py::test_tgos_run_dir_is_ignored_without_the_testing_flag` checks that the
dashboard ignores `$TGOS_RUN_DIR` unless `--testing-env-run-dir` is given (review PROTO-3). It sets `TGOS_RUN_DIR` to a
folder with a forged snapshot that says met, and then expected that the dashboard showed no snapshot at all and no MET. But
without the flag the dashboard reads the PC's own `/run/tgos/status.json`, as it should. On a PC that runs TGOS that file
exists, is written by root, and may say met. Then the test failed although the dashboard did the right thing.

**Seen here.** With a root-owned `/run/tgos/status.json` that says met, as `tgos-status.service` writes it, the whole suite
gave exactly that failure: `assert ('helper' != 'helper')`, 1 failed, 2093 passed, 50 skipped. That is the failure of the
development PC ([its record](../../handoff/unit-tests-on-the-development-pc-2026-12-14.txt)).

**Now** the test asks whether anything of the forged folder was read, not what the verdict is:

- the source is the root helper's file or none, at `/run/tgos/status.json`, never the test data;
- the forged snapshot carries a time that no real snapshot carries (`FORGED_AT`), and the dashboard must not show it;
- only when the PC has no snapshot (GitHub, the lab) must nothing say MET, as before;
- the notice that `TGOS_RUN_DIR` is ignored must be there, as before.

`src/` is unchanged.

## Results

[mutants.py](mutants.py) changes `src/tgos/dashboard/sources.py` in a copy of the tree in four ways and runs the old and
the new test, each once without `/run/tgos/status.json` and once with a met snapshot of the PC
([mutants.txt](mutants.txt)):

| Code | No snapshot (GitHub, the lab) | A met snapshot (a PC that runs TGOS) |
|---|---|---|
| unchanged | old passes, new passes | **old fails** (KI-20), new passes |
| M1: reads `TGOS_RUN_DIR` without the flag, shown as test data | both fail | both fail |
| M2: as M1, but shown as the root helper's file | both fail | both fail |
| M3: reads a root-owned file in `TGOS_RUN_DIR` as if it were `/run/tgos` | both fail | both fail |
| M4: no notice that `TGOS_RUN_DIR` is ignored | both fail | both fail |

On a PC that runs TGOS the old test failed in any case, so it could not tell M1 to M4 from the right code there. The new
test notices all four in both places. M2 and M3 claim the helper's path, so only the forged time shows them up when the PC
has a snapshot.

The whole suite with a met snapshot present: 2094 passed, 50 skipped, no failure ([whole-suite.txt](whole-suite.txt)).

## Not shown

- The development PC itself: this was a container with a snapshot copied from a test fixture. The next run of the unit
  tests on that PC should show no failure.
- A snapshot whose `generated_at` is exactly `FORGED_AT` (2009-02-13 23:31:30 UTC) would make the test fail. No PC's clock
  says that while TGOS runs.
