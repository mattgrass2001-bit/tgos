# Independent review of the verifier fix (audit of 2026-12-15)

- **Reviewed:** the fix of TPM-1/VER-1, TPM-2/VER-2, TPM-3, VER-3, VER-4 and VER-5 at commit `7b6fa2d` (branch
  `local/fix-verifier`), described in [fixes/verifier.md](../../fixes/verifier.md). The reviewer did not write it. The
  reviewer worked in an integration tree that also held the other fix branches of the audit. There, the six changed
  files (`structures.py`, `quote.py`, `service.py`, `cli.py`, `agent.py`, `evidence.py`) and
  `tests/test_audit_verifier.py` were the same as in `7b6fa2d`.
- **Level: UNIT.** A cloud container (Python 3.13.18, cryptography 50.0.1). No VM, no lab, no TPM.
- **Verdict:** needs fixes, all low; the core of the fix holds. Low means, as in the [audit](../../README.md#findings),
  that no finding changes a verdict.

## Findings

| Id | Severity | Where (at `7b6fa2d`) | What | State |
|---|---|---|---|---|
| RV-1 | low (VER-4 incomplete) | `agent.py:318` (`check_result_shape`), crash at `cli.py:19` | An unauthenticated (self-signed) verifier answer with `"\ud800"` in a printed text field passed the shape check. `tgos attest` then died with `UnicodeEncodeError` and exit code 1 ("not met"). The answer was already saved (`agent.py:395`), so every later `tgos status` exited 1 too. | fixed in the second round |
| RV-2 | low (VER-5 incomplete) | `evidence.py:94` (`strict_json_loads`) | Attester text with an unpaired surrogate (`runtime.kernel_release`, `os_id`, `virtualization`, `lockdown`, `selinux`, `cpu_vendor`) was signed back. That is not I-JSON (RFC 7493 section 2.1), and a Go relying party's signature check fails on it. | fixed in the second round |
| RV-3 | low | `service.py:762` (`verify_result_signature`) | `b64decode(validate=True)` checks only the alphabet. A signature text changed in its unused low bits still verified: 16 spellings of one signature. | fixed in the second round |
| RV-4 | low (test gaps) | `tests/test_audit_verifier.py` | Planted faults B (the last matching prefix instead of the shortest), C (the digest algorithm ignored), E (NaN and Infinity literals accepted) and F (an unusable PCR value read as PCR 10's reset state) passed the whole suite; so did I (the left-out PCR matched by index only). | tests ported; all 10 planted faults are now caught by `tests/test_audit_verifier.py` |

How each one was fixed, and the tests: [fixes/verifier.md, "Independent review and second
round"](../../fixes/verifier.md#independent-review-and-second-round).

## What the reviewer's files show

- **Reviewer's tests on the reviewed code:** 14 failed, 425 passed ([output](reviewer-tests-on-review.txt)). The 14
  failures are RV-1 (7), RV-2 (6) and RV-3 (1).
- **Equivalence of the new IMA prefix search:** `test_rv_equivalence.py` compares `quote.first_matching_pcr_value` with
  a copy of the old search in 400 random cases, and `test_rv_bind_old_vs_new.py` runs the real `bind_ima_pcr10` of
  `e091fe0` and of the fixed tree over 1,500 random quotes (`bind_cases.py`). Both passed on the reviewed code.
- **Pseudonyms (TPM-2):** `test_rv_pseudonym.py` checks that every encoding of one RSA or ECC key (TPM2B or bare,
  exponent 0 or 65537, a leading zero byte, policy, attribute and scheme bytes) gives one pseudonym, and that 120 other
  keys never share one. It passed.
- **CPU inside INV-20's limits:** [cpu_probe.txt](cpu_probe.txt) ([script](cpu_probe.py)): the most expensive hostile
  body the reviewer found cost 2.52 s of CPU (60,000 PCR 7 authority events in 28 MiB); 300,000 IMA entries cost
  0.95 s. Single runs, not lab measurements.
- **Planted faults:** [my_mutants.txt](my_mutants.txt) ([script](my_mutants.py)): of 10 faults, 4 were caught by
  `tests/test_audit_verifier.py` (A, G, H, J), D only by the whole suite, and B, C, E, F and I by nothing in `tests/`.
  The reviewer's equivalence tests caught B, C, D, F and I, but not E.
- **Inputs the reviewer listed:** [old_run.txt](old_run.txt) (the record's tests on `e091fe0`: 51 failed, 16
  passed, as recorded), [quote_files.txt](quote_files.txt) (the six vector quotes) and [ev_json.txt](ev_json.txt) (50
  stored attest and status files under `evidence/M5`).

After the second round: the reviewer's tests give 1 failed, 438 passed ([output](../../fixes/reviewer-tests-second-round.txt)).
The one failure is expected: `test_rv_the_saved_unauthenticated_answer_then_crashes_tgos_status` first asserts that
`tgos attest` saved the answer, and the fix refuses that answer and saves nothing. All 10 planted faults are caught by
`tests/test_audit_verifier.py` ([output](../../fixes/reviewer-mutants-second-round.txt)).

## Running the files

From the repository's root. Some tests start Python in a temporary directory, so `PYTHONPATH` must be absolute:

```
PYTHONPATH=$PWD/src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/review/verifier/
python3 evidence/audit-2026-12-15/review/verifier/my_mutants.py
```

`test_rv_bind_old_vs_new.py` needs the `src/` of `e091fe0` in `old_src/` next to it, which is not kept:
`mkdir -p evidence/audit-2026-12-15/review/verifier/old_src && git archive e091fe0 src | tar -x -C evidence/audit-2026-12-15/review/verifier/old_src`.
Delete it afterwards.

## Changes to the files

The files are kept as the reviewer wrote them, with these changes only: absolute paths of the reviewer's container
(the review tree, the reviewer's working directory) are replaced by paths relative to the repository's root (found from
`__file__`), a fixed `/tmp` working directory by `tempfile.gettempdir()`, and `my_mutants.py` builds its mutated copies
in a new temporary directory. The mutated copies (`mut/`), the old source (`old_src/`) and Python caches are not kept.
