# A firmware log that does not replay in a PCR the policy never reads (E-213, D-107)

Roadmap task 7, review finding HW-1, risk R13, known issue KI-18. Done on `dev` on 2026-12-15 for 0.1.9 (unreleased) in a
cloud container: no VM, no PC. Level: UNIT. Every gap below was made by removing events from the genuine lab boot
(`tests/vectors/fc45-generic`, a VIRTUAL boot, edited into a Protected Gaming Mode boot by `tests/test_ima_seal.py`). No
PC with a SHA-256 log that does not replay was seen. Decision: [D-107](../../../docs/decisions.md#d-107). Tests:
`tests/test_firmware_log_gap.py`.

## What the public logs show

[public-logs.py](public-logs.py) runs TGOS's parser and replay (`src/tgos/eventlog/tcg.py`) on public logs whose PCR values
are published with them; its output is [public-logs.txt](public-logs.txt). Sources: google/go-eventlog at `79ce21cd`
(`tpmeventlog/replay_test.go`, `testdata/eventlogs/tpm/`) and google/go-attestation at `2546dec3`
(`attest/testdata/ebs_event_missing_eventlog`, `TestEBSVerifyWorkaround`). The logs were not copied into this repository;
the output gives each file's SHA-256.

- go-attestation's log of the known case, Exit Boot Services missing in PCR 5, is a SHA-1 log in the old TCG 1.2 format.
  TGOS refuses it ("SHA1-only (legacy) logs are not supported"), so it is `not_met` for HW-2 before any replay. Its PCR 5
  replay equals the test's value only after the two Exit Boot Services events are added. Linux reads the firmware's final
  events table, where those events are, only for a crypto-agile log (`drivers/firmware/efi/libstub/tpm.c`,
  `efi_retrieve_eventlog`, read on 2026-12-15), so a TCG 1.2 log always lacks them.
- Twelve SHA-256 logs of go-eventlog with published PCR values replay completely: three named as a workstation, a laptop
  and a server host (two with start-up locality 3), and nine cloud VMs. The development PC's log replays completely too
  (E-053, E-064).
- Reports without a log: fwupd issue 10745 (HP ProBook 440 G11, 2026) and Launchpad 2047374 (a Gigabyte board with Pluton,
  2023) say that PCR 0 alone differs; the cause is undecided (fwupd's maintainers name the TPM, the firmware or fwupd's own
  handling of `EV_NO_ACTION`). A board with Boot Guard fails PCR 7 (Matthew Garrett, "Reconstructing an invalid TPM event
  log"); a Framework Laptop 13 (BIOS 3.20) hands over an empty log. Those two fail a PCR the policy reads.
- Canonical's secboot at `dde118cd` (`efi/preinstall/check_tcglog.go`) checks the log per PCR and ignores a mismatch in a
  PCR that its policy does not use ("mandatory" PCRs).

## What changed

- `src/tgos/policy/measured.py`: `POLICY_PCRS = (2, 4, 7, 8, 9, 14)`, the firmware-log PCRs the policy reads (PCR 2 for
  the dbx check of D-078).
- `src/tgos/policy/checks.py`: `EvalContext.log_gap`; `gap_excused()`; MB-1 still fails, with a text that names the PCRs
  and calls a firmware that leaves events out the most likely cause; the cascade that made every other measured check
  UNKNOWN is skipped when the gap is excused; `GAP_UNPROVABLE` (MB-2, K-1) can then fail but not pass; the advice
  `log_gap`.
- `src/tgos/eventlog/ima.py`: `check_boot_aggregate(tpm_pcrs=...)` compares the seal with the TPM's own PCR 0 to 9; the
  seal gets a field `tpm_pcr0_9` and keeps the replay's hash in `replayed_pcr0_9`.
- `src/tgos/status/collectors.py`: local status sets `log_gap` when every policy PCR replays, and then seals against the
  PCR values it read.
- `src/tgos/verifier/service.py`: when the quote fails only on the PCR digest, a second try uses the attester's values for
  the unread PCRs (PCR 0, 1, 3, 5, 6); the policy PCRs come from the replay and PCR 10 from the IMA list. The gap is
  accepted only if no policy PCR differs.
- `tests/test_firmware_advice.py`: the new advice is the eleventh that names firmware setup (E-134's count).

## Tests on the old code

[tests-on-old-code.txt](tests-on-old-code.txt): `tests/test_firmware_log_gap.py` on `src/` and `data/` of `dev` `eefc5ba`
(exported with `git archive`): 36 fail, 19 pass. The passing ones are controls (gaps in a policy PCR, a missing seal, an
unreadable PCR, a forged nonce) that behave the same before and after.

## Planted faults

[planted-faults.py](planted-faults.py) applies each fault to a copy of `src/` and runs the tests:
[planted-faults.txt](planted-faults.txt). 20 of 22 are caught. Not caught: F16 (the second try without the nonce check:
`verify_quote` checks the nonce itself, and the verifier refuses a quote over another nonce before it appraises) and F17
(the verifier accepts a gap in a policy PCR: the second try takes every policy PCR from the replay, so such a gap cannot
verify). Both cannot change a result; F18 removes F17's guard and the replay together and is caught.

## Independent review

A reviewer who did not write the change tried to break it: [review/REPORT.md](review/REPORT.md), its tests
[review/test_review_firmware_log_gap.py](review/test_review_firmware_log_gap.py), and a run of its cases on the old and the
new code ([review/rg1-old-vs-new.txt](review/rg1-old-vs-new.txt)). No case changed the verdict from `not_met`.

| Id | Severity | Finding | What was done |
|---|---|---|---|
| RG-1 | medium | MB-2 and K-1 read an error separator, a second separator and an event that contradicts its digest from every PCR. Leaving such an event out of an unread PCR made it an excused gap, and MB-2 and K-1 passed | Fixed: with an excused gap, MB-2 and K-1 can fail but not pass (`GAP_UNPROVABLE`); a test checks that no other check reads those facts |
| RG-2 | low | MB-1's text and advice stated as fact that the firmware left the events out, that nothing at all changed after the start, and that restarting does not help | Fixed: "most likely cause", "PCR 0-9 did not change", and remotely "this log came from the attester" |
| RG-3 | low | Two remote tests never reached the second quote try | Fixed: the tests record the verifier's quote checks and show that the second try ran and failed |
| RG-4 | low | The signed seal's `replayed_pcr0_9` held the TPM's hash | Fixed: `replayed_pcr0_9` is the replay's, `tpm_pcr0_9` the TPM's |
| RG-5 | low | D-107, INV-06, KI-18, R13 and roadmap task 7 were not written | Written with this change |
| RG-6 | low | When root extends an unread PCR after boot and sends the whole log, the quote now verifies and TPM-1 no longer fails | Kept: the quote is genuine. The seal then does not hold, so nothing is excused; recorded in D-107 and tested |

After the fixes the reviewer's tests give 51 passed, 1 failed ([review-tests-after-fixes.txt](review-tests-after-fixes.txt)).
The failing one, `test_rg4_the_seal_field_replayed_pcr0_9_is_the_replay`, starts by asserting the old content of the
field ("what it holds now"), which the fix changed; its second assertion, the safe behaviour, is in
`tests/test_firmware_log_gap.py::test_remote_a_gap_the_policy_never_reads_keeps_every_other_result`.

## What is not shown

- A real PC with a SHA-256 log that does not replay. If one is found, its log and `tgos status` output belong here.
- Whether Epic's service accepts a PC whose log does not replay. Until it says so, MB-1 stays strict (D-107).
- The text of MB-1 and its advice on a real PC.
