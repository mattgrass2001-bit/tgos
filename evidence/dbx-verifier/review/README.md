# Independent review of the dbx rule (E-155, D-078, KI-111)

2026-12-15, **UNIT**. An independent reviewer read commit `c033cc0` (the change on `dev` `76dd150`), planted faults, and wrote proof
tests. It ran in a cloud container, with no firmware, TPM or real PC. The answers to it are in the
[record's Review section](../README.md#review).

**Verdict: needs fixes (small). No false `met` in the code.**

## Findings

- **RX-1 (medium, a test gap).** "Whatever its logged type" is tested with only three event types
  (`tests/test_dbx_verdict.py`). Planted faults R1 (the scan skips `EV_IPL`, `EV_COMPACT_HASH` and `EV_POST_CODE`) and R2 (PCR 2
  counts only driver and firmware-blob types) give a false `met` or `met_on_virtual_tpm`, and all 33 tests pass. Proof:
  `test_rx_any_logged_type_is_looked_up` (24 cases).
- **RX-2 (low, test gaps).** Planted faults R3 to R8 are missed: `X64_OPTIONAL` in PCR 2; only the first hit recorded; events
  whose data contradicts the digest skipped; hits filed as PCR 9 label consistency; the empty list's remediation removed; the
  generator skipping an unreadable allowlist. Proofs: `test_rx_optional_table_counts_in_pcr2`, `test_rx_every_hit_is_reported`,
  `test_rx_relabelled_as_action_with_contradicting_data_is_still_looked_up`,
  `test_rx_revocation_is_a_tpm_bound_problem_not_a_label`, `test_rx_empty_list_has_its_own_remediation`,
  `test_rx_generator_stops_on_an_unreadable_allowlist`.
- **RX-3 (low).** `tools/gen-dbx-list.py`: an allowlist whose `entries` is not a list, or an entry without
  `authenticode_sha256`, stops with a `TypeError` or `KeyError` traceback, not the tool's message. It still stops.
- **RX-4 (low).** `measured.py` makes one problem per hit, with no cap and the device path whole, and each is repeated in K-1's
  detail, K-1's evidence and MB-2's evidence. 20,000 appended revoked events (a 1.5 MB log) give 33 MB of checks JSON; at the
  100,000-event cap about 165 MB per result ([amp.py](amp.py)). For comparison, older code alone: 20,000 appended firmware
  actions give 19 MB ([amp2.py](amp2.py)).

## Problems in the record

1. "91 logs, 91 PCR 2 drivers, 264 PCR 4 applications" counts duplicates: there are 61 distinct log files, 1 distinct PCR 2
   digest and 7 distinct PCR 4 digests. Twelve event logs embedded as base64 in evidence JSON were not scanned. The reviewer
   scanned them: 64 distinct logs, no hit.
2. The gap in the kernel's place is overstated in the README, E-155 and INV-11. Every entry of Microsoft's list with a named
   signer is under UEFI CA 2011 or PCA 2011, and such a CA logged after shim's SbatLevel already fails K-1 (`wrong_role` in
   `checks.py`). The new coverage is PCR 2 drivers and builds revoked after they were allowlisted.
3. "No change expected" on the physical PC rests on PCR 4 only; its PCR 2 drivers are not in the repository's evidence.
4. D-078's "An honest TGOS boot is not affected" leaves out a revoked program that the firmware measured and then refused; only
   the remediation text mentions it.
5. The two `HfiPcieGen3` entries list BootHole GRUB CVEs in the fixture, so they are likely GRUB-based, not drivers. They should
   not be D-078's PCR 2 example.

## Files

- [test_review_dbx.py](test_review_dbx.py): the proof tests. All pass on `c033cc0`; each pins a property the first tests leave open.
  Ported to `tests/test_dbx_verdict_review.py`.
- [planted.py](planted.py), [planted-faults.txt](planted-faults.txt): faults R1 to R9, each run against the first tests and
  the proof tests. The first tests caught 1 of 9 (R9), the proof tests 8 of 9. The first round's 19 planted faults were re-run
  and all were caught.
- [amp.py](amp.py), [amp2.py](amp2.py): the output-size measurements of RX-4.
- [whole-suite.txt](whole-suite.txt): the reviewer's whole-suite run on `c033cc0`.

Only paths were changed in these files (the review's scratch folders).
