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

- every text of the forged folder carries a marker (`FORGED_MARK`): the snapshot's checks (title and detail) and its
  `meta` (kernel, OS, boot id), and a forged `attest-last.json`. The whole model the dashboard prints must not contain it;
- the forged snapshot carries a time that no real snapshot carries (`FORGED_AT`), and the dashboard must not show it;
- the source is the root helper's file or none, at `/run/tgos/status.json`, and it is the same source, with the same time,
  as in a run on the same PC without `TGOS_RUN_DIR`;
- only when the PC has no snapshot (GitHub, the lab) must nothing say MET, as before;
- the notice that `TGOS_RUN_DIR` is ignored must be there, and only when the variable is set.

`src/` is unchanged.

## The independent review

The first form of the fix (commit `0dc03e4`) checked only the source's kind, its path and the forged time. An independent
reviewer (a separate agent that had only the code and the diff) showed that a dashboard which took the forged checks but not
the forged time passed it, while the old test had caught that on GitHub and in the lab. The test was then made to look for
the marker everywhere and to compare with a run without the variable (M5 to M8 below).

## Results

[mutants.py](mutants.py) changes `src/tgos/dashboard/sources.py` in a copy of the tree in eight ways and runs three forms
of the test, each once without `/run/tgos/status.json` and once with a met snapshot of the PC
([mutants.txt](mutants.txt)). "old" is `dev` before KI-20, "first" the first fix, "new" the fix after the review. FAIL means
the test noticed the fault.

| Code | No snapshot (GitHub, the lab): old, first, new | A met snapshot (a PC that runs TGOS): old, first, new |
|---|---|---|
| unchanged | pass, pass, pass | **FAIL** (KI-20), pass, pass |
| M1: reads `TGOS_RUN_DIR` without the flag, shown as test data | FAIL, FAIL, FAIL | FAIL, FAIL, FAIL |
| M2: as M1, but shown as the root helper's file | FAIL, FAIL, FAIL | FAIL, FAIL, FAIL |
| M3: reads a root-owned file in `TGOS_RUN_DIR` as if it were `/run/tgos` | FAIL, FAIL, FAIL | FAIL, FAIL, FAIL |
| M4: no notice that `TGOS_RUN_DIR` is ignored | FAIL, FAIL, FAIL | FAIL, FAIL, FAIL |
| M5: merges the forged checks into the PC's snapshot, keeps the PC's `meta` | FAIL, **pass**, FAIL | FAIL, **pass**, FAIL |
| M6: falls back to `TGOS_RUN_DIR` when the PC has no snapshot, as the helper's file, with a new time | FAIL, **pass**, FAIL | FAIL, pass, pass |
| M7: reads `TGOS_RUN_DIR` instead of `/run/tgos`, as the helper's file, with a new time | FAIL, **pass**, FAIL | FAIL, **pass**, FAIL |
| M8: reads `attest-last.json` from `TGOS_RUN_DIR` | **pass**, **pass**, FAIL | FAIL, **pass**, FAIL |

On a PC that runs TGOS the old test failed in any case, so it could not tell M1 to M8 from the right code there. The new
test notices every mutant that reads something of the forged folder, in both places. M6 with a snapshot reads nothing
forged (it only falls back when the PC has none), so passing there is right. M8 was missed by the old test too.

The whole suite, with a met snapshot present and without one: 2094 passed, 50 skipped, no failure each time
([whole-suite.txt](whole-suite.txt)).

## Not shown

- The development PC itself: this was a container with a snapshot copied from a test fixture. The next run of the unit
  tests on that PC should show no failure.
- A snapshot whose `generated_at` is exactly `FORGED_AT` (2009-02-13 23:31:30 UTC) would make the test fail. No PC's clock
  says that while TGOS runs.
- A dashboard that read the forged folder but showed none of its texts and none of its time would pass. The eight mutants
  are the forms that were tried; there may be others.
- The two runs of the test read the PC's snapshot one after the other. If `tgos-status.service` rewrote it in between, the
  times would differ and the test would fail once.
