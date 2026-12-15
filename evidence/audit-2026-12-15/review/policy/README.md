# Independent review of the policy fixes (audit of 2026-12-15)

**Level: UNIT.** A cloud container (Python 3.13.18, cryptography 50.0.1), recorded lab logs (VIRTUAL) and logs that the
tests build. No VM, no lab, no TPM, no real hardware.

## What was reviewed

The first round of the policy fixes on branch `local/fix-policy` at `2dd667d`: SB-1, SB-2, SB-3, SB-4, LOG-1 and CMD-3
in `src/tgos/policy/checks.py`, `measured.py`, `wellknown.py`, `src/tgos/eventlog/uefi.py` and
`data/wellknown-keys/index.json`. The record is [../../fixes/policy.md](../../fixes/policy.md). The reviewer did not
write the fix. They tried to break it with crafted logs on the genuine vector `tests/vectors/tgos-dev-protected`, the
real `evaluate()` and the real `Verifier`. They also planted 20 faults in the fixed code (mutants) to see whether the
fix's tests notice them, and re-ran the fix's scan over the recorded logs.

**Verdict: needs fixes (small).**

## Findings

| Id | Severity | Where (at `2dd667d`) | What | Tests | State |
|---|---|---|---|---|---|
| RP-1 | medium, THEORETICAL (no firmware is known to do this) | `src/tgos/policy/measured.py:307` | If firmware measures the PCR 7 separator after shim's authorities, or never, shim's kernel authority relabelled as `EV_EFI_VARIABLE_DRIVER_CONFIG` is the first configuration event named `MokListRT`. It was read and skipped without a trace, against the record's "every skipped PCR 7 event is unexplained". With Microsoft UEFI CA 2011 enrolled as a MOK, SB-2, SB-3, K-1 and MB-2 all passed and the real Verifier signed `met_on_virtual_tpm`. | `test_rp1_*` in [test_rp_sb1_sb2.py](test_rp_sb1_sb2.py) | Fixed in the second round |
| RP-2 | low | `src/tgos/policy/checks.py:914-924` | SB-3 names at most 32 entries, but each at full length. 30 certificates with subjects of about 190,000 characters gave a 5.8 MB SB-3 detail and an 11.5 MB signed result from a 6.4 MB `MokListRT`. SB-2 and K-1 also name subjects of any length (older code). | `test_rp2_*` in [test_rp_sb3_sb4_log1.py](test_rp_sb3_sb4_log1.py) | Fixed in the second round |
| Test gaps | - | `tests/test_audit_policy.py` | The first round's tests missed 4 of 20 planted faults: M4 (a lone separator with data other than zero is not unexplained), M6 (a second SPDM `devdb` policy is not unexplained), M10 (the role rule only for authorities logged as `db`), M15 (no cap on the number of signature lists). The reviewer's `test_holds_*` tests catch M6, M10 and M15; none catches M4. | `test_holds_*` | Ported; a test for M4 added |

The `test_holds_*` tests are attempts that the first round already stopped: relabelling the kernel authority as any
other type, relabelling the genuine separator away, Microsoft's UEFI CA enrolled as a MOK, a firmware `db` authority
after shim, a second `SbatLevel`, a second `devdb` policy, 4096 empty lists, 4096 certificates, AlmaLinux's shim as a
later application, and the verdict with a missing check. They pass on `2dd667d` by design.

The reviewer's scan of every recorded log ([scan-old.txt](scan-old.txt), [scan-new.txt](scan-new.txt)) is identical
to the record's `scan-before.txt` and `scan-after.txt`. Their sketch of a fix for RP-1
([rp1-fix-sketch.patch](rp1-fix-sketch.patch)) left that scan unchanged ([scan-fixrp1.txt](scan-fixrp1.txt)).

The second round, with what was changed, the tests on the old and new code and the mutant count, is in
[../../fixes/policy.md, "Independent review and second round"](../../fixes/policy.md#independent-review-and-second-round).

## Files

The reviewer's files, as they ran them, except that absolute paths are replaced by paths relative to the repository's
root. In `mutants.py` the default tree is `.` and the scratch folder is `mut/` here; both are resolved to absolute
paths, so that the copies' `src/` is found from the tree's own folder. The reviewer's scratch copies (`mut/`, `old/`,
`oldtree/`, `fixrp1/`) are not kept.

| File | What |
|---|---|
| [conftest.py](conftest.py) | Puts the repository's `tests/` on the import path, for the helpers of `tests/test_audit_policy.py` |
| [test_rp_sb1_sb2.py](test_rp_sb1_sb2.py) | RP-1 and the SB-1/SB-2 attempts that the fix stops |
| [test_rp_sb3_sb4_log1.py](test_rp_sb3_sb4_log1.py) | RP-2 and the SB-3, SB-4, LOG-1 and CMD-3 attempts |
| [reviewer-tests-on-review-tree.txt](reviewer-tests-on-review-tree.txt) | Those tests on `2dd667d`: 27 passed. The `test_rp*` tests assert the residual, so passing shows it |
| [audit-tests-on-old.txt](audit-tests-on-old.txt) | The fix's own tests on the code before the fix: 36 failed, 11 passed (the controls), as the record says |
| [mutants.py](mutants.py), [mutants.txt](mutants.txt) | 20 planted faults; the fix's tests caught 16 |
| [mutants-reviewer-tests.txt](mutants-reviewer-tests.txt) | The 4 missed faults against the reviewer's tests: M6, M10 and M15 caught, M4 not |
| [rp1-fix-sketch.patch](rp1-fix-sketch.patch) | The reviewer's sketch for RP-1: a configuration event whose name firmware does not measure is unexplained |
| [scan-old.txt](scan-old.txt), [scan-new.txt](scan-new.txt), [scan-fixrp1.txt](scan-fixrp1.txt) | `../../fixes/policy_scan.py` on the code before the fix, on `2dd667d`, and on `2dd667d` with the sketch |
| [raw_logs.txt](raw_logs.txt) | The repository's files that hold or name event logs, as the reviewer listed them to check the scan's coverage |

Run from the repository's root:

```
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/review/policy/
python3 -I evidence/audit-2026-12-15/review/policy/mutants.py .
```

On the second round's code, the reviewer's `test_rp1_*` and `test_rp2_*` fail, because they assert the residuals that
are now fixed, and the `test_holds_*` pass
([../../fixes/policy-review-tests-after.txt](../../fixes/policy-review-tests-after.txt), last part). `mutants.py` writes
its copies into `mut/` here; delete it after the run.
