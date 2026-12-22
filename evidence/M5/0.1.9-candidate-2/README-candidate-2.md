# 0.1.9 candidate 2 (b31e299): the release run as a rehearsal (VIRTUAL, 2026-12-22)

Kept apart from candidate 3's records. [release-run.log](release-run.log) is the run at `b31e299`
(`bash lab/release-all.sh --from m6-protected-0.1.8`, the lab on the development PC, the container at 18 GiB for the day). It
ended in step 2: the security suite's P-04 stopped with a harness error, `KeyError: 'clock'` ([judged-suite.txt](judged-suite.txt),
[suite.log](suite.log)). PR 237 (E-382, D-184) took the TPM clock out of the signed result, and P-04 still reads it. Steps 3 to 6
did not run. Every other stage of steps 1 and 2 passed ([summary.txt](summary.txt)).

The first attempt at `604381e` stopped at step 1's unit tests on two test faults that `b31e299` corrected:
[release-run-attempt-1.log](release-run-attempt-1.log), [unit-tests-attempt-1.txt](unit-tests-attempt-1.txt).
Step 1's records are in [../../M4/0.1.9-candidate-2/](../../M4/0.1.9-candidate-2/), the tgos-dev stages' in
[../../M6/tgos-dev-0.1.9-candidate-2/](../../M6/tgos-dev-0.1.9-candidate-2/), and step 6's checks on a VM beside the run in
[checks/](checks/).
