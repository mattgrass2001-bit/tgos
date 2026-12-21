# dev's unit tests failed from 2026-12-18 on: test CAs judged on a fixed fetch date (E-267)

UNIT, in a cloud container, on `dev` at `866747a`, 2026-12-21. A change to a test only; no code that ships changed.

## What was wrong

`tools/tpm_roots.py add-intermediate` judges a CA by the verifier's issuer rules on its fetch date (`--fetched`, review RI-2
of E-232), and the verifier judges an EK certificate on the day it runs. The end-to-end tests of
[tests/test_tpm_intermediates_supplementary.py](../../../tests/test_tpm_intermediates_supplementary.py) (E-232) passed the
fixed fetch date 2026-12-16 but made their throw-away CAs valid from "yesterday" (`now - 1 day`). From 2026-12-18 on such a
CA started after its fetch date, the tool refused it as "not currently valid", and 15 tests failed. CI was green when
E-232 merged on 2026-12-16, and every unit-test run of `dev` from 2026-12-18 would have failed.

Two more tests would have failed later, the same way: the refusal of a CA outside its dates (`now - 900` to `now - 400`
days contains 2026-12-16 from 2028-01-20 on) and RI-4's expired anchor (`now - 10` days, valid on the fetch date from
2026-12-27 on).

## The change

The throw-away certificates are dated from the fixed fetch date (`FETCHED_AT`, 2026-12-16): they start one day before it
and end 3650 days after the run, so the tool and the verifier both accept them on any day until then. The refusal cases
are placed against the fetch date too. The real stored CAs keep their real fetch date, and the check that they are still
valid today under the issuer rules (`test_each_is_issued_by_the_stored_anchor_it_names`) is unchanged: that one should fail when a
real CA expires.

## Results

| What | Result | File |
|---|---|---|
| The file on simulated dates, before and after ([tools/travel_plugin.py](tools/travel_plugin.py), `time-machine`) | before: 77 passed on 2026-12-16, 15 failed on 2026-12-21 and 2027-06-01; after: 77 passed on six dates from 2026-12-16 to 2030-12-01 | [date-runs.txt](date-runs.txt) |
| The whole suite, after, as if it were 2027-06-01 | 13 failed, 6991 passed, 67 skipped. All 13 are `tests/test_installer.py`'s clock tests: they run the installer's shell script, whose `date` reads the real clock, so a simulated clock 161 days ahead gives a chip off by 161 days. Not a date trap; they pass on the real date | below |
| The whole suite, after, on the real date | see the PR's unit-test run | |

No independent review: the change moves dates in one test file and is shown by the date runs.
