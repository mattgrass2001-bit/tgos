# The dashboard's legend for "attester-reported" (E-216, KI-41)

**Level: UNIT.** In a cloud container on `dev`, 2026-12-15.

## What was wrong

The dashboard explains each check's basis in its legend and next to the check. For `attester-reported` it said that a
verifier uses such a value only to add a failure and that it "can never make a check pass". In remote attestation PM-2
(Protected Gaming Mode's runtime enforcement) passes on exactly that basis when the agent reports the enforcement in
force, as the real PC's signed result and `tests/test_verdict_r4.py::test_pm2_remote_reported_ok_passes_attester_reported`
show. [INV-04](../../../docs/security-invariants.md#inv-04) already names PM-2 as its one exception; only the legend was
wrong ([KI-41](../../../docs/known-issues.md)).

## What changed

- `src/tgos/dashboard/model.py`, `BASIS["attester-reported"]`: the text now says that such a value can add a failure,
  that one check, PM-2, passes on it, that this PASS says only that the attester reported nothing wrong, and that the
  verdict counts it the same as no report (n/a). Platform facts with this basis are shown only.
- `docs/security-invariants.md`: INV-04's title names the PM-2 exception (review RL-3).
- Nothing that decides a verdict changed.

## Evidence

- `tests/test_verdict_r4.py::test_the_dashboard_legend_does_not_deny_the_remote_pm2_pass` runs the real verifier on the
  genuine protected vector with an agent report of enforcement in force, takes PM-2's basis from the signed result, and
  reads the dashboard's text for it. It fails on the old code ([tests-on-old-code.txt](tests-on-old-code.txt)).
- [planted-faults.py](planted-faults.py) puts five wrong texts into a copy of `src/` (the old sentence, a denial in other
  words, PM-2 not named, what the pass is worth left out, "not able to"): the test fails on each, and passes on the
  control ([planted-faults.txt](planted-faults.txt)).
- Independent review: [review/REPORT.md](review/REPORT.md) (one medium, two lows; all three done).
