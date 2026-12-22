# E-470: TGOS baseline 1, a fixed and numbered set of criteria in every signed result (D-215)

UNIT, in a cloud container on `dev` after E-382 (`da74819`), 2026-12-22. Simulated TPMs and the genuine protected boot
vector (VIRTUAL vectors); no TPM, no PC and no VM was used. One offline reading of results saved on the development PC
(PHYSICAL data, judged by this code; below).

## Question

The anti-cheat trust gap's rank 5 and the research report's part B ask for "a fixed criteria set ('TGOS baseline vN')
with a yes/no answer and the list of missing items". The signed verdict says what Epic publishes for EAC v2 (D-009), takes
`n/a` and warnings, and grows when TGOS counts a check. Can a result carry a named list that keeps its meaning from release
to release, that a relying party can ask for in one option, and that `tgos verify-result` can check without trusting the
verifier's own answer alone?

## What was built

- `src/tgos/policy/baseline.py` (standard library only): `V1`, 19 criteria with the states and bases that meet each, four
  reports (attester-reported checks whose failure counts), `judge()` and `verdicts()`. A released version never changes;
  `tests/test_baseline.py` pins version 1.
- `src/tgos/verifier/service.py`: the result's `verdicts` carries `tgos_baseline_v1` beside the EAC v2 verdict and
  `hardware_trust`, judged on the same checks. Nothing else in the result changes.
- `src/tgos/cli.py`:
  - `tgos verify-result --require-baseline N`: the signed state `met`, the signed version N as an integer,
    `hardware_trust` `physical`, and `met` again when this program judges the signed checks itself. A number it does not
    know is unusable input (exit 2).
  - `tgos attest` prints one line per baseline, with the missing check ids cleaned for a terminal. Its exit code stays the
    verdict's.
  - `TPM_BOUND_BASES` has one definition, in the baseline module.

Baseline 1, in short (the whole definition is [D-215](../../../docs/decisions.md#d-215)):

| Part | What it needs |
|---|---|
| The verdict's 15 checks, and SB-4, IO-2, K-8, PM-1 | in the result once, `pass`, on `measured`, `tpm` or `measured+attester-reported` |
| Exceptions | TPM-1 may warn (a virtual TPM, then `met_on_virtual_tpm`); SB-2 may warn about a device's option ROM or SPDM authentication; K-6 may warn about words that cannot weaken the start; PM-2 on `attester-reported`; SB-1 with the platform key read for the PKfail check |
| Reports | MB-3, K-7, CPU-1 not `fail`; VIRT-1 not `warn` or `fail` on the attester's word |
| Left out | K-11, K-12, K-13, SB-5 (shown and not counted); K-9 (PM-2 covers its values on a protected start) |

## Evidence

- `tests/test_baseline.py`: 441 tests pass, and all 441 fail on `dev` before E-470 ([old-code.txt](old-code.txt)).
- The real verifier on the genuine protected boot with a simulated TPM: a physical anchor gives `met`; a virtual anchor
  `met_on_virtual_tpm`, which `--require-baseline 1` refuses; without the attester's Protected Gaming Mode report the
  verdict is `met` and the baseline is not (PM-2 `n/a`); each of a changed running command line, SELinux permissive,
  no SMEP/SMAP/UMIP and a reported hypervisor makes it `not_met`; a changed measured sysctl does through PM-2.
- 51 of 51 planted faults caught ([planted-faults.txt](planted-faults.txt), tool [tools/planted_faults.py](tools/planted_faults.py)).
- Saved results judged offline by this code ([saved-results.txt](saved-results.txt), tool
  [tools/judge_saved.py](tools/judge_saved.py)). It reads the checks and not the signature:
  - the development PC's protected start of 0.1.8 attested by `dev`'s verifier
    ([E-282](../../physical/attest-dev-2026-12-16/attest-protected.cleaned.json), PHYSICAL, Intel PTT): **met**;
  - the PC's first starts of 0.1.7 and 0.1.8 attested by the released verifiers: `not_met`, only because those
    verifiers had no K-10.

  So an honest protected start on a real PC meets baseline 1 by its checks. No verifier with E-470 has appraised a real
  PC.
- The whole unit suite: 9,367 passed, 112 skipped ([suite.txt](suite.txt)).

## Review

An independent review (Sonnet, [review.md](review.md), its scripts in [review-tests/](review-tests/)) made ten points.

| Point | What | Taken |
|---|---|---|
| RB-1, high | The verifier signed `met` while its own MB-3, K-7 and CPU-1 failed and VIRT-1 warned on the attester's word | Yes: the four reports. K-9 not, see D-215 |
| RB-2 | `--require-baseline` passed with `hardware_trust` `virtual` or absent if the checks said met | Yes |
| RB-3 | A planted change that let a signed `met` over TPM-1 `warn` pass survived | Yes: test |
| RB-4 | "Published TGOS release" overclaimed: K-10 covers the kernel and initrd only | Yes: the texts name K-10, K-11 and SB-5 |
| RB-5 | Only the ids and states are fixed; a check's lists and limits move | Yes: written in D-215 and the module |
| RB-6 | SB-1 passes when the platform key could not be read for the test-key check | Yes: SB-1 needs it read |
| RB-7 | A signed version `true` or `1.0` was taken for 1 | Yes |
| RB-8 | The note named only option ROMs for SB-2 | Yes |
| RB-9 | Four planted changes survived (missing version, an id that is not text, digits of other scripts, an empty note) | Yes: tests, and faults in the tool |
| RB-10 | `tgos attest` printed the missing ids raw | Yes: only A-Z, 0-9 and `-` |

## Not shown

- No verifier with E-470 has appraised a real PC or a lab VM **[UNTESTED]**.
- No vendor or publisher has said it accepts baseline 1, or any other.
- Older verifiers sign no baseline; `--require-baseline` refuses their results.
