# Review of E-382 (f2127b64 on 21165e9d)

Scratch tests are in /tmp/scratch382/review-tests/. Run all of them from a throwaway worktree of f2127b64 only.

## RL-1 (blocker): the `quote_clock` annotation puts the linker back into the file a relying party gets
- Where: src/tgos/agent/agent.py:659-661 (`result["quote_clock"] = quote_clock(msg)`).
- What: the annotation sits in the same JSON that `tgos attest --json` prints and saves to latest.json (mode 0644). That
  file is what a relying party gets: `tgos verify-result FILE` (docs/attestation-protocol.md ~line 343). `tgos status --json`
  embeds it too (`last_attestation`). So the clock and the restart counter travel with every handed-over result. The
  verifier need not sign them to link two of them. tests/test_result_linkers.py even asserts that latest.json holds CLOCK.
- The annotation is also not needed. Its only reader is p04's third fallback (lab/suite/physical.py:309). p04 starts its
  own verifier from the same installed `tgos` (`Pc.start_verifier`: `tgos verifier ...`). A new verifier writes the clock
  to the audit log, an old one signs it. A new agent with a verifier that does neither does not occur there.
- Fix: remove the annotation, `quote_clock()`, its tests, the three agent planted faults and p04's third fallback. If some
  local reader is really needed, write it to a separate root-only file, never into the envelope. Add a test that neither the
  clock nor the restart counter is anywhere in latest.json or in the `--json` output.
- Related, older, not from this change: the envelope also carries `boot_id` (same for every verifier during one start) and
  `verifier_url`. Record `boot_id` as a linker of the handed-over file, or say that a relying party should get only
  result, signature and key.

## RL-2 (should-fix): `platform.ek_chain` copies the certificate subjects, the EK's own included
- Where: src/tgos/tpm/ekcert.py:1127 and 1175 (`res.chain = [c.subject... for c in chain]`), signed at service.py:985.
- chain[0] is the EK certificate's subject. chain[1..] can be CAs that the TPM itself supplies. Usually the EK subject is
  empty (TCG profile), but nothing enforces or filters it. A serialNumber or CN there is in every verifier's result.
  Shown: review-tests/test_ek_subject.py gives `['2.5.4.5=PC-SERIAL-0042', ...]` in both results (copy it to tests/ and run
  it with pytest; it fails). In a libvirt VM, swtpm_localca can put the VM's name and UUID into the EK subject (from
  memory of swtpm, not checked here). The new test cannot see this: its simulated EK certificate has an empty subject.
  The development PC's Intel on-die CA names in the repository look per product, not per device; per-device subjects in
  DICE-layer CAs are possible and were not checked.
- Fix: in the signed result give the anchor's name (or the names of CAs from the verifier's own store) and drop the leaf's
  subject and TPM-supplied subjects, or blank any subject with a serialNumber. Add the test.

## RL-3 (should-fix): the new tests miss a linking value in any short or re-encoded form
- Where: tests/test_result_linkers.py:35-36 (`HEX` = 24+ hex digits, `BIG` = 2^20), :98-103, :140, :153.
- review-tests/more_planted_faults.py: 6 of 6 MISSED by test_result_linkers.py and test_firmware_log_gap.py:
  16 hex digits of boot_aggregate in the seal's detail (the usual way this code shows digests: `[:16]...`); boot_aggregate
  as base64; the clock in hex; in seconds; in minutes in a check's detail; a UUID-shaped form of the digest (the longest
  hex run is 12).
  Run: `python3 /tmp/scratch382/review-tests/more_planted_faults.py .` (it edits service.py and restores it).
- Fix: make the main test a differential between two PCs of one build instead of a shape filter. Appraise a second
  simulated TPM/PC with another clock, restart count, PCR 0-9 history (and so boot_aggregate), EK and AK at one verifier,
  and require that every leaf that differs is in an explicit allow list (ek_pseudonym, ak_name, qualified_signer,
  session_id, times, reset_count, ...). That catches any encoding. Add these faults to planted_faults.py.
- BUILD_WIDE exempts the whole `boot.measured_kernel_cmdline`. It is not build-wide: users add kernel arguments (for
  example `resume_offset=`). Either say so in the comment or compare its words.

## RL-4 (should-fix): `reset_count` is the strongest linker left, and the reason to sign it is weak
- Where: service.py RESULT_CLOCK_FIELDS; dashboard/model.py:1025-1033.
- It is one long-lived number per TPM, identical at every verifier for the whole boot. Two results with the same value and
  close `issued_at` are very likely one PC. tools/first-start-report.py:275 already cuts it out as identifying.
- A result lives 600 s (RESULT_TTL), and the dashboard already has a `boot_id` fallback (model.py:1035). The signed counter
  only matters for a restart inside 10 minutes. `boot_id` is unsigned, which is the trade-off.
- Fix: drop it from the result and let the dashboard use `boot_id` (the audit log keeps the counter), or keep it and write
  that decision down as the main remaining linker, not as one item of a list.

## RL-5 (should-fix): other per-PC values in a signed result that the record should name (or remove)
Not in the author's list (reset_count, tpm_firmware, maker/model, times):
- `boot.boot_seal.ima_entries_bound`, and the same count in the MB-1 detail ("first N of M IMA measurements"), in K-12's
  `judged`/`files_known`: depends on hardware and on what was loaded; equal at two verifiers asked close together. No
  program reads `ima_entries_bound` from a result except the lab's print in append-attack-uki.py. It could leave the result.
- SB-2/SB-3 details, SB-3 `not_well_known`, `boot.authorities`: subjects of the user's own MOK certificates. A locally
  generated key (akmods, sbctl, DKMS) can carry a host name or a unique CN. This is the worst case: it can be unique and
  stay for years. SB-3 fails for it, but the result is still signed and sent.
- K-12 `unknown` (names and SHA-256 of the user's own modules), PM-2 failures (process ids and names), IO-1 details and
  evidence (device addresses and ids), MB-2 `boot_apps` device paths and event numbers, `measured_kernel_cmdline`
  (user-added arguments; only UUID-like values are hidden).
Fix: list them in D-184 and KI as remaining linkers; do not claim the result no longer names a PC.

## RL-6 (note): the claim must be limited to parties that only receive results
A verifier's operator still gets the EK certificate (a unique identifier, stronger than anything removed here), the quote
with the clock, the PCR values and the event log, and now also an audit line with clock and digests. Two relying parties
that each run a verifier can link a player through those. docs/attestation-protocol.md:718-721 partly says this. Keep it in
the E-382 wording, and in the comment at service.py:1029.

## RL-7 (note): `quote.tpm_firmware`
No code in src, lab, tools or bench reads it from a result. It splits PCs of one build into groups and could leave the
result (into the audit record) unless a relying party is meant to refuse vulnerable firmware by it. If so, say that.
TPM maker and model have a use for a relying party; keeping them is reasonable.

## RL-8 (note): documents not yet changed at f2127b64
The code cites D-184, which decisions.md at this commit does not have. These still say the result carries clock and
digests: docs/attestation-protocol.md:303-306 (example) and 718-719, docs/security-invariants.md:897-900,
docs/threat-model.md:210, the TGOS-PRIV-1 row in docs/requirements-matrix.md:224, KI entry for the linkers, status.md.
(The author is editing these now.)

## Checked and found fine
- Readers of the removed fields: the dashboard reads only `quote.clock.reset_count`, and `_result_shape_problem` only
  needs an object; `verify-result`, `status`, `check_result_shape`, tools/, bench/ and the lab/*.sh scripts (seal `state`
  only) read none of them. Old saved results with the full clock still have the right types.
- Audit record: `boot_seal` has 7 keys (limit 10), digests are 64 characters (SHA-512 would be 128), the fixed detail texts
  are under AUDIT_TEXT=300; only attacker-shaped texts would be cut. A future field past 10 keys would be dropped silently.
- `quote_clock()`: TPMParseError is a ValueError; junk input gives None; it reads the agent's own message; nothing in src
  trusts the annotation (the only problem is RL-1, that it is there).
- p04: None, equal or decreasing clocks fail with a message; `True` is refused; the session filter is right; the "refused"
  record of the same session is skipped. The audit file is only the current one (no rotation in such a run).
- seal_for_result keeps no digest in `detail` today (all texts in eventlog/ima.py and bind_ima_pcr10 checked).
- tests/test_result_linkers.py, test_firmware_log_gap.py, test_fuzz_regression.py, test_dashboard_model.py: 123 passed.
  The changed RG-4 and fuzz assertions are as strong as before (they read the same seal from the audit record).
- Not done: the whole suite, a rerun of the author's 24 planted faults, any VM or real TPM.
