# `tgos verify-result --require-min-release VERSION` (E-266, D-131)

UNIT, in a cloud container, on `dev` at `ea38a34`, then on `866747a`. Also on the real verifier's signed results for the
genuine 0.1.8 boot vectors (a simulated TPM; the vectors are VIRTUAL). Nothing here ran on real hardware.

## What changed

K-10 accepts the kernel and initrd of every published TGOS release that is not withdrawn
([D-106](../../../docs/decisions.md#d-106)). A PC started from an older release's files passes, also after a newer
release fixed a hole in that kernel. A relying party can now set a floor
([D-131](../../../docs/decisions.md#d-131)):

- K-10 is in the result exactly once, with the status `pass`, on a basis the TPM binds (`measured`, `tpm` or
  `measured+attester-reported`, as `--require-pass` in [D-128](../../../docs/decisions.md#d-128)).
- At least one name in K-10's signed `evidence.matched.releases` is VERSION or later. A name is `N.N.N`: ASCII digits,
  at most four per part, no leading zeros. Names are compared as numbers, so 0.1.10 is later than 0.1.9. Any other name
  (a local build, `dev`, a typo) counts for nothing.
- A VERSION that is not such a name is exit 2. A floor that is not met is exit 1.
- The floor is read after the pinned key, the signature and the lifetime, like the other requirements.
- It does not ask for the TPM. Without `--require-met`, the output says so.

Code: `src/tgos/cli.py` (`RELEASE`, `_release`, `_release_floor_problem`, `_requirement_problems`, `cmd_verify_result`).
Tests: [tests/test_verify_result_release.py](../../../tests/test_verify_result_release.py) (70).

## Results

| What | Result | File |
|---|---|---|
| The new tests on `dev` `ea38a34`, before the change | 70 failed (the option does not exist; the planted faults show each rule is tested for its own reason) | [old-code-new-tests.txt](old-code-new-tests.txt) |
| Faults planted in the change ([tools/planted_faults.py](tools/planted_faults.py)) | 17 of 17 caught (the first run missed "any Unicode digit accepted"; a test with a full-width digit was added) | [planted-faults.txt](planted-faults.txt) |
| The whole unit-test suite, after the review's fixes | see the file | [suite.txt](suite.txt) |
| The published list's entry that 0.1.6 and 0.1.7 shipped | counts as 0.1.7: a floor of 0.1.7 passes, 0.1.8 is refused | in the tests |
| The real verifier, 0.1.8 protected boot | K-10 names 0.1.8: a floor of 0.1.8 passes, 0.1.9 is refused | in the tests |
| The real verifier, 0.1.8 General boot | K-10 is `n/a` there, so every floor is refused | in the tests |

## Independent review

A reviewer that did not write the change (Sonnet) read it and tried to break it: [review/REPORT.md](review/REPORT.md).
It found no way to make a result pass a floor it should not, and no high finding.

| Finding | What | Answer |
|---|---|---|
| RM-1, medium | "any listed release at or above the floor" is easy to over-read: the floor is about the files that started the PC, not the userland; and it is only as right as the verifier's list | Kept, because K-10 proves files: refusing files that 0.1.8 and 0.1.9 both shipped would refuse 0.1.9 itself. The help, the protocol text and D-131's consequences now say both points |
| RM-2, medium | Every accepted case listed the latest name last or alone | Tests with the latest name first, a refused list in reverse order, junk next to a good name. Planted fault "the last listed name counts" is caught |
| RM-3, medium | Records missing | D-131, E-266, status, protocol, threat model (R10, BYOVK and rollback rows), protected-gaming-mode exit codes, this README. Numbers from this thread's fifth block (E-250..269, D-125..134) |
| RM-4, low | Only the basis `measured` was tested | `tpm` and `measured+attester-reported` accepted, `attester-reported`, `runtime`, a missing and a list basis refused |
| RM-5, low | `--require-pass K-10` with the floor and a K-10 twice prints two similar lines | Left as is: both lines are true, and the result is refused |
| RM-6, low | The "older than" line printed every name; a direct caller with a bad floor got a `TypeError` | The line names the latest 3 names and "(and N older)"; `_release_floor_problem` returns a refusal for a bad floor |

## Not shown

- A real PC's result, and a real verifier's result for an entry that several releases shipped (the published list's
  0.1.6/0.1.7 entry is tested with its names only).
- The floor names the files that started the PC, not the system on it. That is K-11's, which is shown and not counted
  ([D-121](../../../docs/decisions.md#d-121)).
