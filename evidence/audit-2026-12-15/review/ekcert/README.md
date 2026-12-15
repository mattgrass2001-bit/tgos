# Independent review of the EK certificate fix (EK-1 to EK-5), 2026-12-15

Level: **UNIT**. A reviewer who did not write the fix tried to break it in a cloud container (Python 3.13.18,
cryptography 50.0.1, pytest 9.1.1), without a VM, a lab or a TPM. Claims below about real vendors' certificates and
hierarchies (the DCP DICE program and its licensees, Intel's Nova Lake PTT, how DICE Embedded CAs are profiled) come
from memory and from the names in `data/tpm-roots`; they are **THEORETICAL**.

**What was reviewed:** the first round's fix of the audit findings EK-1 to EK-5 on `local/fix-ekcert` (commits `daf1dcd`
and `bf78d36`): [`src/tgos/tpm/ekcert.py`](../../../../src/tgos/tpm/ekcert.py), its tests
[`tests/test_audit_ekcert.py`](../../../../tests/test_audit_ekcert.py) and its record
[`fixes/ekcert.md`](../../fixes/ekcert.md). The reviewer worked in a checkout of `bf78d36` (called "the review tree" in
the scripts).

**Verdict:** needs fixes. The second round's fixes and their tests are in the record's section
[Independent review and second round](../../fixes/ekcert.md#independent-review-and-second-round).

## Findings

| Id | Severity | Where (in `bf78d36`) | What | State |
|---|---|---|---|---|
| RE-1 | high; critical if the premise is real (THEORETICAL) | `ekcert.py:694-718`, `:816` | No EKU chaining. A DICE Embedded CA certificate (`cA=TRUE`, `keyCertSign`, EKU `tcg-dice-kp-eca` only, TcbInfo not critical) under a physical anchor can issue a perfect EK certificate for any key: `trust=physical`, TPM-1 PASS, `met`. `intel/DCP_DICE_Global_RootCA.cer` is a physical anchor; any DCP licensee's DICE SubCA would chain to it, and Intel's stored DICE hierarchy (`DICE_CSME_NVL_P_*`, by its name Nova Lake) is under it. That a real ECA's key can be used this way is not shown. | Fixed (UNIT), with a residual |
| RE-2 | low | `ekcert.py:707` | Any non-empty `2.23.133.2.1` value counted as "a TCG subjectAltName naming a TPM maker" for the no-EKU leniency. | Fixed (UNIT) |
| RE-3 | low | `tests/test_round4_protocol.py:63` | The new filter hid every problem that starts with "EK certificate", also "could not be checked" (the last-resort handler) and "extensions unreadable". Three asserts checked only `chain_problems(res) == []`. | Fixed (UNIT) |
| RE-4 | medium; false refusals, THEORETICAL | `ekcert.py:738` | An intermediate that expired after it issued the EK certificate is fatal, while an expired EK certificate is only a warning. `IFX_TPM_EK_Intermediate_CA_02` expires on 2026-12-21. | Fixed (UNIT) as D-043 |
| RE-5 | high; older than the fix | `ekcert.py:518-531` (`_oid`) | Decoding is quadratic in the length of one sub-identifier. A leaf whose EKU holds one OID of 760,000 bytes made one `create_session` request of about 1 MB cost 44 s of CPU, before any signature check. | Fixed (UNIT) |

**Test gaps.** The reviewer planted 20 faults in a copy of the fixed `ekcert.py` ([`mutants.py`](mutants.py),
[output](mutants-output.txt)). No test of the whole suite caught M6 (any TCG subjectAltName attribute replaces the
EKU), M9 (the validity of a pinned non-strict intermediate ignored), M10 (an intermediate without BasicConstraints) and
M11 (an intermediate with `cA=FALSE` accepted as an issuer: an extracted EK key could issue EK certificates)
([full-M6](full-M6.txt), [full-M9](full-M9.txt), [full-M10](full-M10.txt)). M14 (no signature check from the leaf to an
intermediate) was caught only by a test about path lengths ([full-M14](full-M14.txt)). The reviewer's `test_ok_kill_*`
tests kill M9, M11 and M14 ([kill-results](kill-results.txt)). M10 is equivalent: the next check, "is not a CA", refuses
the same certificate.

**Measured, not findings:**

- [`measure_walk_cpu.py`](measure_walk_cpu.py) ([output](walk-cpu-output.txt)): the worst walk the reviewer built, 16
  chain certificates with the same name and RSA-3072 keys with a 3,071-bit public exponent, cost 0.52 s of CPU on the
  fixed code in either order (0.03 s and 0.53 s on the code before the fix). The fix verifies every candidate at each
  step. The limit of 16 certificates is the verifier's.
- [`expiry_survey.py`](expiry_survey.py) ([output](expiry-survey-output.txt)): the stored intermediates by `notAfter`:
  1 expired on 2026-12-15, 41 more expire by the end of 2030 (the first, `IFX_TPM_EK_Intermediate_CA_02`, on
  2026-12-21), 42 more by the end of 2035, 257 later.

## Files

Kept as they ran, except that absolute paths are replaced by paths relative to the repository's root and the scratch
directories of `measure_long_oid.py --session` now come from the system's temporary directory. Not kept: the
reviewer's scratch copies (`pristine/`, a copy of `bf78d36`'s `src` and `data`; `old/`, the same of `e091fe0`; `mut/`,
the mutants) and the temporary state directories.

- [`test_review_ekcert.py`](test_review_ekcert.py) with [`conftest.py`](conftest.py): the reviewer's tests. A
  `test_re*` test is a finding; a `test_ok_*` test is a control or a kill test. On `bf78d36`: 6 failed, 12 passed
  ([output](review-tests-output.txt)).
- [`measure_long_oid.py`](measure_long_oid.py) ([output](long-oid-output.txt)): RE-5, the CPU of one leaf whose EKU
  holds one long OID, through `validate_ek_certificate` and through `Verifier.create_session`.
- [`mutants.py`](mutants.py) ([output](mutants-output.txt)), [`kill-results.txt`](kill-results.txt) and the four
  `full-M*.txt`: the planted faults. `mutants.py` needs the scratch copy `pristine/src` of `bf78d36`, which is not kept.
- [`measure_walk_cpu.py`](measure_walk_cpu.py), [`expiry_survey.py`](expiry_survey.py): above.

Run the tests from the repository's root:
`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/review/ekcert/`. On the second
round's code 16 pass and 2 fail, both on purpose: D-043 makes an intermediate that expired after it issued its child a
warning. `test_re4_info_the_stored_infineon_intermediate_02_expires_on_2026_12_21` calls `_strict_issuer_problems`
without the new `child_not_before` argument, and `test_ok_kill_m9_an_expired_pinned_non_strict_intermediate_is_refused`
expects a refusal for an intermediate that was valid at its child's `notBefore`. Their ported versions in
`tests/test_audit_ekcert.py` test the new rule (`test_re4_the_stored_infineon_intermediates_*`,
`test_kill_m9_the_validity_of_a_pinned_non_strict_intermediate_is_checked`).
