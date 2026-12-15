# Independent review of E-216 (KI-41)

A reviewer agent (Sonnet) that did not write the change read the new text against `src/tgos/policy/checks.py`,
`src/tgos/verifier/service.py`, `src/tgos/dashboard/model.py` and INV-04, and planted one variant in a copy of `src/`.
Its report, shortened to its findings; line numbers are those of the reviewed working tree.

Answers:

1. PM-2 is the only check whose basis is exactly `attester-reported`: the only assignment in `src/` is
   `basis = "attester-reported" if remote else "runtime"` (`checks.py:683`). Other remote rows use
   `measured+attester-reported`, which has its own legend entry.
2. The verdict counts a PM-2 PASS the same as n/a: `SATISFIED = (PASS, WARN, NA)` (`checks.py:34`), and `eac_v2_verdict`
   tests membership in that set. INV-04 says the same.
3. Platform facts with this basis are display only: `PLATFORM_NOTE` (`service.py:92-94`); the dashboard only appends
   "(attester-reported)" to them (`model.py:957-960`).
4. No other dashboard or verifier text says an attester-reported value never passes.
5. The test fails on the old sentence, but it rejected only two literal phrases.

Findings and what was done:

| ID | Severity | Finding | Done |
|---|---|---|---|
| RL-1 | medium | A reworded denial ("Such a value cannot make a check pass, except one check ...") passed the test (planted in a copy of `src/`: 1 passed). | The test now rejects any sentence that denies a pass in other words (`never`, `cannot`, `can't`, `not able to`, ... followed by `make`, `yield`, `give` or `let` ... `pass`), and requires one sentence that names PM-2 with "passes" and one that says what the verdict counts it as. Planted faults F2 and F5 check it. |
| RL-2 | low | "the verdict counts it the same as no report (n/a)" could be read as "not applicable" only. | Text now says "(n/a, which the verdict accepts too)". |
| RL-3 | low | INV-04's title still says "never make a check pass" although its details name the PM-2 exception. | The title in the table and the rule's first line now name the exception. |
