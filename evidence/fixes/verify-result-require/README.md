# `tgos verify-result --require-met` and `--require-pass CHECK` (E-261, D-128)

UNIT, in a cloud container, on `dev` at `49fbbd8`. Also on the real verifier's signed results for the genuine 0.1.8 boot
vectors (a simulated TPM; the vectors are VIRTUAL). Nothing here ran on real hardware.

## What changed

`tgos verify-result` exits 0 for any authentic and current result, whatever its verdict. Two options let a relying party
ask for more ([D-128](../../../docs/decisions.md#d-128)):

- `--require-met`: the verdict `met`, with `hardware_trust` `physical`.
- `--require-pass CHECK`, once per check: the check is in the result exactly once, with the status `pass`, on the basis
  `measured`, `tpm` or `measured+attester-reported`. A pass on `attester-reported` (PM-2) or `runtime` does not count
  ([D-023](../../../docs/decisions.md#d-023)).

A requirement that is not met gives exit 1. A `--require-pass` value that is not one check's id gives exit 2. The
requirements are read after the signature, the pinned key and the lifetime. An unchanged TGOS release, started from its
protected entry, on a physical TPM: `--require-met --require-pass PM-1 --require-pass K-10`.

Code: `src/tgos/cli.py` (`_requirement_problems`, `cmd_verify_result`). Tests:
[tests/test_verify_result_require.py](../../../tests/test_verify_result_require.py) (54).

## Results

| What | Result | File |
|---|---|---|
| The new tests on `dev` `49fbbd8`, before the change | 53 failed, 1 passed (the control: without a requirement, exit 0 as before) | [old-code-new-tests.txt](old-code-new-tests.txt) |
| Faults planted in the change ([tools/planted_faults.py](tools/planted_faults.py)) | 15 of 15 caught | [planted-faults.txt](planted-faults.txt) |
| The whole unit-test suite, before the review's fixes | 6774 passed, 67 skipped | [suite.txt](suite.txt) |
| Every test file that calls `verify-result`, after the review's fixes | 481 passed | [after-review-fixes.txt](after-review-fixes.txt) |
| The real verifier, 0.1.8 protected boot | PM-1 and K-10 pass; `--require-met` refused (`met_on_virtual_tpm`); `--require-pass K-11` refused (0.1.8's initrd measures no deployment) | in the tests |
| The real verifier, 0.1.8 General boot | the verdict alone would not show it; `--require-pass PM-1 --require-pass K-10` refused (`warn`, `n/a`) | in the tests |

## Independent review

A reviewer that did not write the change (Sonnet) read it and tried to break it: [REPORT.md](REPORT.md),
[test_review.py](test_review.py) (run from a worktree of the change).

| Finding | What | Answer |
|---|---|---|
| RR-1, medium | `--require-pass PM-1 --require-pass K-10` passes on a result whose TPM is not trusted: K-10 and PM-1 pass on a software TPM's consistent log | Kept as a fact about the checks, made visible: the help, the protocol text and D-128 say that only `--require-met` asks for the TPM, and the output names `hardware_trust` when `--require-pass` comes without it. Test `test_a_pass_says_nothing_about_the_tpm_and_the_output_says_so` |
| RR-2, low | `--require-met` alone does not mean an unchanged release (a General start is `met` too) | Written in D-128 and the protocol text; the documented form uses both |
| RR-3, low | `!r:.40` cut a repr mid-way, which read as a whole value | Fixed: a value longer than 40 characters ends in `...`. Test `test_text_from_the_file_is_short_in_the_output` |

The reviewer found no JSON shape that lets an authentic, current result meet a requirement it should not (duplicate keys
are refused by the strict reader; ids are compared exactly; non-string and look-alike values match nothing) and no
false refusal of a genuine verifier result.

## Not changed

The signed verdict line at the end of the output prints the verifier's own words, unshortened, as before (the verifier
signs them).
