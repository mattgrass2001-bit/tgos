# P-04 alone with candidate 4's code (eae9c50b), before the full run's step 2 (VIRTUAL, 2026-12-22)

The security suite's P-04 had stopped candidate 2's run with `KeyError: 'clock'` (D-184 took the TPM clock out of the signed result).
Candidate 4 reads it from the lab verifier's audit log. This is P-04 alone with candidate 4's code
(`lab/suite/run-suite.sh --target tgos-bootc --vm tgos-dev --only P-04`, [p04-alone.sh](p04-alone.sh)), on `tgos-dev` reverted to
candidate 2's snapshot `m6-protected-0.1.9`, against the lab verifier on 8080 as it ran then (candidate 2's frozen code), at
16:10–16:16 UTC: **PASS** ([p04-alone.log](p04-alone.log), [security-report.json](security-report.json)). The full run's own suite is the
record that counts.
