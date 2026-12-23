# E-476: the state that the initrd measured decides the checks that ask for it (D-219)

Made in a cloud container on `dev` (6525fdd9, later 1dd0c461), 2026-12-22. Everything here is **UNIT**. No PC has started
with it, and no release's initrd is marked `pins_deployment` in `boot-files.json`, so on a released TGOS the change does
nothing yet. It is for the version after 0.1.10.

## Why

A remote verifier saw what the measured command line asked for, and took the state itself from the attester's report
([KI-30](../../../docs/known-issues.md), [D-023](../../../docs/decisions.md#d-023)). So this PC passed IO-1 and got `met`: a genuine TPM, a published
kernel and initrd, the right command line, an IOMMU switched off in the firmware, and a report that says it is on. TGOS's
initrd measures the states into PCR 11 since E-377, version 2 of the word since E-471, and lab VMs have measured both
(VIRTUAL). K-13 showed them. No check that counts read them.

## What was built

- `src/tgos/policy/posture.py`: `judge()` now also sorts what falls short and what stays open by the check that asks for it
  (`PostureFinding.short`, `.open`, `shows()`; `STATE_CHECKS`).
- `src/tgos/policy/checks.py`: `count_measured_state()`, called at the end of `evaluate()`.
  - A measured state that contradicts K-2, K-3, K-4, K-5 or IO-1 fails it, whatever is reported. Lazy flushing gives IO-2 its warning.
  - A measured state that meets the check makes the basis of a remote pass `measured`.
  - No fail, warning or unknown becomes a pass.
- `src/tgos/dashboard/model.py`: the explanation of the basis "measured" names this record too.

The rules and their reasons are in [D-219](../../../docs/decisions.md#d-219).

## Results

- `tests/test_measured_state.py` has 61 tests, and they pass. On `dev`'s code 40 of them fail
  ([old-code-new-tests.txt](old-code-new-tests.txt)). The other 21 hold what must not change: a word that K-13 does not
  read decides nothing, and nothing turns into a pass.
- [planted-faults.txt](planted-faults.txt): 57 of 57 faults put into the code are caught
  ([tools/planted_faults.py](tools/planted_faults.py)). It includes those of the reviewer's faults that matter.
- [random-inputs.txt](random-inputs.txt): 8,000 made-up inputs through the old and the new code (lying reports, broken words,
  wrong places, cut logs, broken seals, weakened lines, both modes). No status and no verdict got better, no other check
  changed, and nothing changed where K-13 read nothing. 384 verdicts got worse, each because the measured state contradicts a check.
- [honest-pcs.txt](honest-pcs.txt): 21 made-up honest PCs keep their verdict, but for two. In one, another driver held an AMD APU's
  GPU in the initrd and `amdgpu` took it later. In the other, the IOMMU had no groups in the initrd and got them later. We
  know no PC that does either.
- The whole test suite: [suite.txt](suite.txt).

## The review

[review.md](review.md) is an independent review of the first version (933dc6b1), with its programs in [review/](review). It found no
input that gives a better status or verdict, and ten points:

| Point | What | Done |
|---|---|---|
| RS476-1 | the count ran before the rules that take K-10 back for an unbound log or a broken seal | it runs after them; three tests |
| RS476-2 | a handheld that the verifier exempts failed, depending on its report | it stays exempted, and the text names the state |
| RS476-3 | K-3 took lockdown `confidentiality` as shown, which its own rule does not accept | it stays open |
| RS476-4 | texts and remedies that were not true | corrected; a test holds each remedy |
| RS476-5 | IO-1's pass did not say that later devices are not covered | it says so |
| RS476-6 | ten changes of the code that no test noticed | tests for the seven that matter; the other three change words or extra evidence only |
| RS476-7 | tuples in the evidence | lists |
| RS476-8 | IO-2 did not hear of lazy flushing | it does |
| RS476-9 | how far it reaches: an older published initrd still passes on the report | recorded in D-219 |
| RS476-10 | documents with the old story | changed with this record |

After these changes the reviewer's random inputs and honest PCs were run again; the two files above are those runs. Nobody else
has reviewed the changes made after the review.

## Not shown

- A start of a PC judged by this code. Two starts of a VM were, on the same day, with an honest report and with one that lies about the IOMMU ([E-477](../e477/README.md), VIRTUAL).
- A real AMD APU on Linux 7.4.
- Devices that appear after the initrd looked, and a device that gives a false class to hide without a group: they stay
  with the attester's report ([D-180](../../../docs/decisions.md#d-180)).
