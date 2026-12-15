# Independent review of E-217 (D-108, the verifier's disk use)

A reviewer agent (Sonnet) that did not write the change read the diff and `tests/test_verifier_disk.py`, ran the tests,
a probe script and the command line, and tried to break the claim that the state directory stays under about
`STORE_LIMIT + (AUDIT_KEEP + 1) * AUDIT_LIMIT` bytes. Its findings, shortened; line numbers are those of the reviewed
working tree.

| ID | Severity | Finding | Done |
|---|---|---|---|
| RD-1 | low/medium | The `session_created` audit record wrote `ek_problems` whole. Those texts quote client data (a certificate's issuer, an exception's text), and a session request may have 1 MiB, so one line could be about 1 MiB. Bounded, but the claimed bound left it out. | Every audit field is cut (`_audit_value`: 300 characters, 10 list items, two levels of objects). A line that would take `audit.jsonl` past the limit rotates it first, so no file passes the limit. Test `test_one_audit_line_stays_small_whatever_a_client_sent`; faults F21, F22. |
| RD-2 | low | The signed result is written after the evidence and can push it out (seen at a limit of 90 and 95 KiB); the audit still said `evidence_stored: true`. | The audit record now says what is kept after both writes (`evidence_stored`, `result_stored`). Test `test_a_result_that_pushes_out_its_own_evidence_is_recorded_truthfully`; fault F17. |
| RD-3 | low | An `unlink` that fails with anything but `FileNotFoundError` left the file on disk but no longer counted, and the appraisal failed with `500`. Files that others add are counted only from the next start. | A file that cannot be removed stays counted (as the oldest) and the next oldest goes; if no room can be made, nothing is written. The other point is documented (D-108). Tests `test_a_file_that_cannot_be_removed_stays_counted_and_the_next_oldest_goes`, `test_nothing_is_written_when_no_room_can_be_made`; faults F18 to F20. |
| RD-4 | low | `tgos verifier --store-limit 0` (or a negative value) ended in a traceback. | An argparse type: exit 2 with "must be at least 1". Test `test_a_bad_store_limit_on_the_command_line_is_a_usage_error`; fault F23. |
| RD-5 | low | A signed result larger than the limit was silently not kept. | `result_stored` in the audit record; the command line takes the limit in MiB, so it is at least 1 MiB there. |
| RD-6 | low, as before | A failed write (a full disk) after `_consume` answers `500` with the session already used. | Not changed: the session must be used before the evidence is written (verifier-10); recorded in D-108's consequences. |

Checked and found sound by the reviewer: the order of the rotation (`.2` to `.3`, `.1` to `.2`, then the current file),
missing files and `AUDIT_KEEP` 0; no deadlock (`ResultStore.lock` never nests with the verifier's lock); every other
audit field was already cut (`path` 200, `reason` 300) and `busy` is written at most every 10 s; no other write to the
state directory than the two key files (once), `results/` and the audit log; symlinks and directories in `results/` are
neither counted nor removed at the start; a body written twice is counted once; a failed write leaves no partial file;
the start costs one `scandir`, one `stat` per file and a sort; the tests and lab scripts that read `results/` or
`audit.jsonl` are not affected at the default limits. Weak points it named in the tests (the HTTP test's slack, the size
bound taken from one file) were tightened: every audit file must now stay under the limit itself.
