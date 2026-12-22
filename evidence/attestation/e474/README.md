# E-474: the independent checker binds each firmware event's data to its digest

Record of E-474, a later step of [D-218](../../../docs/decisions.md#d-218), 2026-12-22. Level: **UNIT**. It ran in the same
cloud container as [E-473](../e473/README.md) (Ubuntu 24.04.5, Python 3.13.18, tpm2-tools 5.6, swtpm 0.7.3, OpenSSL 3.0.13), on
`dev` after E-473. The logs are the lab vectors in `tests/vectors` (made in lab VMs, so VIRTUAL by origin) and logs changed
from them.

## Why

E-473's checker replayed the firmware log's digests with `tpm2_eventlog` and read no event data. A PCR replays the same
whatever the data says, so a log whose SecureBoot variable says on, while the TPM measured off, passed. A vendor that reads
Secure Boot's state, db and dbx, or GRUB's commands from `tpm2_eventlog`'s output needs that data bound to the digests.

## What changed

`tools/check-evidence-files.py` (no TGOS code still):

- `firmware_events` reads the crypto-agile log itself (TCG PC Client PFP 10.2): the Spec ID event, every event's digests and
  data, the startup locality, and the sha256 replay of PCRs 0-23. Its replay of PCRs 0-9 and 14 must equal
  `tpm2_eventlog`'s ("firmware log, two readers").
- `event_data_fits` hashes the data of each event whose digest covers it, by the rules of TGOS's `tcg.check_event_data`:
  separators; EV_ACTION and EV_EFI_ACTION, with or without the trailing NUL; UEFI variable driver-config and authority events
  and the SPDM policy and authority events (the whole UEFI_VARIABLE_DATA); GRUB's EV_IPL events in PCR 8, the text after
  `grub_cmd: `, `kernel_cmdline: `, `module_cmdline: ` or `grub_kernel_cmdline `. Every digest that `hashlib` can compute
  must fit.
- From the review: an algorithm whose declared digest size is not its own, an event with no digest or two of one algorithm,
  a Secure Boot variable (SecureBoot, PK, KEK, db, dbx, dbt, dbr, SetupMode, AuditMode, DeployedMode) under a type whose
  digest does not cover its data, a PCR 8 event that fits no rule, and events for PCRs above 23 fail. Events for PCRs 16 to
  23, which the quote does not cover, are named and not counted.
- The data that no digest covers stays unchecked: a loaded image (its digest is the image's Authenticode hash), and the data
  TGOS's agent withholds (D-181), which `without_private_data` replaces with placeholders. Those never fail.

## Results

- `tests/test_evidence_files.py` (185 tests) and `tests/test_firmware_log_privacy.py` (120): all 305 pass.
- The checker's reading of every vector's log, whole and without private data, equals TGOS's: the same replay of all 24
  PCRs and the same verdict for every event (`test_the_checkers_own_reading_of_the_log_agrees_with_tgos`). No vector has an
  unchecked PCR 8 event or an event above PCR 15, so the new failures do not hit them.
- A changed SecureBoot variable, db or dbx entry, separator, firmware action, GRUB command or kernel command line, each with
  its old digest, fails "firmware event data" while "firmware log" still passes.
- A startup locality of 3 starts PCR 0 at `00…03` in this tool, in TGOS and in `tpm2_eventlog` alike.
- On the E-473 checker 22 of the new tests fail ([tests-on-the-e473-checker.txt](tests-on-the-e473-checker.txt)); the 8 tests
  of the review fail on the reviewed commit `4be27a90` ([review-tests-on-4be27a90.txt](review-tests-on-4be27a90.txt)).
- Whole suite on `a5696828`: 10022 passed, 69 skipped.
- Planted faults: the 18 of E-474 (`E-474: ...` in [../e473/tools/planted_faults.py](../e473/tools/planted_faults.py)) are all
  caught; the whole list, with E-473's: [planted-faults.txt](planted-faults.txt) (78 of 78 caught).

## Review

An independent review ("review this change", Sonnet, 2026-12-22) of `4be27a90`: [review.md](review.md).

| Finding | What was done |
|---|---|
| RD-1 blocker: the digest sizes came from the log's own Spec ID event, while `tpm2_eventlog` uses fixed sizes. A declared SM3 size of 2048 made `tpm2_eventlog` read a forged SecureBoot value (`00`) from the same event whose real data (`01`) fits its digests; exit 0 | Each declared size must be the algorithm's own; unknown algorithms, events without digests and two digests of one algorithm fail. Test: the review's log. TGOS's own parser already refused it ("implausible digest size") |
| RD-2: an event's type and GRUB's prefix are not in any digest; changing them switched the check off | A Secure Boot variable under an uncovered type, and a PCR 8 event that fits no rule, fail. Tests: SecureBoot as EV_EFI_VARIABLE_BOOT, `kernel_cmdline:` with a tab, a GRUB command as EV_EVENT_TAG |
| RD-3: a self-consistent event for an unquoted PCR raised the count | Only events in PCRs 0-9 and 14 are counted; PCRs 16-23 are named in a NOTE, PCRs above 23 fail |
| RD-4: the GRUB case flipped the trailing NUL; no test gave a log the two readers read differently | The GRUB and kernel command line cases change a byte of the text; RD-1's log is a test |
| RD-5 note: possible false failures | Kept, as in TGOS's verifier: an error separator (its digest covers `00000001`, its data is error information) and an authority event that a firmware measures as the signature data only would fail. No real-hardware sample of either; recorded under "Not shown" |

## Not shown

- Not seen on a real PC's firmware log. A firmware with an error separator or an authority event measured as signature data
  only would fail here, as it would in TGOS's verifier (`check_event_data`).
- That `tpm2_eventlog` reads a log with a wrong declared digest size differently from TGOS was seen once, in the review's
  run (VIRTUAL). It is not reported to tpm2-tools; it could go to [docs/upstream](../../../docs/upstream/README.md) as a draft.
- The data of loaded images and of withheld events is not checked: no digest covers it.

## Files

- [review.md](review.md): the review.
- [tests-on-the-e473-checker.txt](tests-on-the-e473-checker.txt), [review-tests-on-4be27a90.txt](review-tests-on-4be27a90.txt).
- [planted-faults.txt](planted-faults.txt): the run of every planted fault of E-473 and E-474.
