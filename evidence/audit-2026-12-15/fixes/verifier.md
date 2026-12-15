# Fixes for TPM-1/VER-1, TPM-2/VER-2, TPM-3, VER-3, VER-4 and VER-5 (audit of 2026-12-15)

The findings are in the [audit record](../README.md). This file says what was changed, why, which tests show it, and
what is not shown.

- **Level: UNIT.** A cloud container (Python 3.13.18, cryptography 50.0.1). No VM, no lab, no TPM. The TPM's keys and
  signing are simulated (`QNTPM` in `tests/test_protocol_hardening.py`); every parser, verifier, agent and CLI code path
  is the real one.
- **Base:** commit `e091fe0` (dev `37794b8` plus the audit record). Branch `local/fix-verifier`.
- **Files changed:** `src/tgos/tpm/structures.py`, `src/tgos/tpm/quote.py`, `src/tgos/verifier/service.py`,
  `src/tgos/evidence.py`, `src/tgos/agent/agent.py`, `src/tgos/cli.py`. New tests: `tests/test_audit_verifier.py`.
- **Second round:** an independent reviewer tried to break this fix and found four low findings (RV-1 to RV-4). Their
  fixes, the verifier-side bound for RE-5 and a strict `Evidence.from_json` are in
  [Independent review and second round](#independent-review-and-second-round) at the end. The sections before it
  describe the first round (`7b6fa2d`); their line numbers refer to that commit.

## Results in short

| Finding | State | Tests (all in `tests/test_audit_verifier.py`) |
|---|---|---|
| TPM-1 / VER-1 (high) | fixed | `test_tpm1_*` (12 tests with their parameters) |
| TPM-2 / VER-2 (medium) | fixed; every pseudonym changes value once | `test_tpm2_*` (3) |
| TPM-3 (low) | fixed | `test_tpm3_*` (5) |
| VER-3 (low) | fixed | `test_ver3_*` (6) |
| VER-4 (low) | fixed | `test_ver4_*` (17) |
| VER-5 (low) | fixed | `test_ver5_*` (8) |

- **New tests:** 67. On the old code 51 fail and 16 pass. The 16 that pass are the `test_control_*` tests, which pass
  on purpose: they show that honest input still works
  ([old code](verifier-tests-on-old.txt), [fixed code](verifier-tests-on-new.txt): 67 passed).
- **Single-fix mutants:** each of 23 mutants undoes one part of the fix. All 23 are caught by a failing test
  ([output](verifier-mutants.txt), [script](verifier_mutants.py)).
- **Whole suite:** `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/` gives 2161 passed,
  50 skipped in 69 s. On `e091fe0` it gave 2094 passed, 50 skipped. The difference is the 67 new tests.
- **Recorded vectors:** all six vectors in `tests/vectors` give the same verdict, hardware trust, quote state, seal
  state and status for every check before and after the change ([output](vectors-before-after.txt),
  [script](vectors_before_after.py)). The 12 quotes stored in `evidence/` (lab runs, swtpm) all still parse. Each one
  selects SHA-256 PCR 0-15, or 0-15 without 10.
- **Auditors' proof tests** in `proof-tests/tpm/` and `proof-tests/verifier/`, unchanged: 8 of 12 now pass. The other 4
  fail because the fixed verifier refuses the request before the session is used, while those tests expected a signed
  result ([output](verifier-proof-tests-on-new.txt); details under each finding below).

## TPM-1 / VER-1: the PCR selection multiplied the appraisal's work

**What was wrong.** The parser accepted up to 16 selection entries with up to 8 bytes of `pcrSelect` (PCR 0-63).
`bind_ima_pcr10` then rebuilt and hashed the whole selection for every prefix of the IMA list. One request of 13 MB
cost 114.5 s of CPU in this container, against 1.6 s for the agent's selection
([measurement](measure_verifier_cpu.txt)).

**Changes.**

1. `structures.py:157-187` `parse_pcr_selection_list` refuses four things: more entries than the 7 hash algorithms
   in `HASH_ALGS`; an algorithm it cannot name (see TPM-3); the same algorithm twice; and a `sizeofSelect` above
   `PCR_SELECT_MAX` = 3. With at most 3 bytes, no PCR above 23 can be selected. A PC Client TPM has 24 PCRs and refuses
   a larger `sizeofSelect` (`TPM_RC_VALUE`). A TPM does not itself refuse a repeated bank. That refusal rests on the
   agent never asking for one, and on the verifier gaining nothing from it.
2. `quote.py:128, 166-171` `verify_quote` has a new argument `usable_banks`. A quote that selects any other bank fails.
   `service.py:308` `PCR_BANKS` = (`QUOTE_BANK`,), and `evidence.py:30` `QUOTE_BANK` = `"sha256"`. The agent now takes
   its `-l` bank from `QUOTE_BANK` too (`agent.py:197`). `_admit` passes `PCR_BANKS` (`service.py:622`), and so does
   `appraise` (`service.py:668`). The verifier takes PCR values only for SHA-256 (`pcr_values = {"sha256": ...}`), so a
   quote over another bank could never verify. It is now refused before the session is used up, like any other quote
   that is not the session's activation token (HTTP 400, "session left open").
3. `quote.py:96-121` new `first_matching_pcr_value`. It hashes the values before PCR 10 once, then copies that hash
   state for each prefix. So each prefix costs one hash over the prefix value and the values after PCR 10.
   `bind_ima_pcr10` uses it (`service.py:355`). With the limits above, that is at most 32 + 13 × 32 bytes per prefix.
4. `quote.py:60-93` `expected_pcr_digest` and the new search share `_pcr_values_in_order`, which keeps every old check
   (missing value, wrong length: review finding tpm-3). The digest input is built with `b"".join`, not `blob +=`.

**What was checked before narrowing.** The agent asks for `sha256:0-15` (`agent.py` `quote`). tpm2-tools marshals that
with `sizeofSelect` 3. All six recorded vector quotes select SHA-256 PCR 0-15 with `sizeofSelect` 3
(`test_control_every_recorded_quote_parses_and_verifies_with_the_banks_the_verifier_uses`). So do the 12 stored lab
quotes. The lab's tamper agent (`lab/suite/guest/tamper_agent.py`) quotes SHA-256 subsets only. So N-09f (a quote over
PCR 0-7) still gets a signed `not_met`, as before. Nothing in the repository quotes another bank.

**Tests.**

- `test_tpm1_parser_refuses_selections_no_pc_client_tpm_signs`, 5 cases: the audit's 16 × PCR 0-63, `sizeofSelect` 8,
  `sizeofSelect` 4 with only PCR 0, SHA-256 twice, and 8 entries. Each case checks the reason too.
- `test_tpm1_a_quote_with_an_impossible_selection_is_refused_before_the_session_is_used`, 3 cases. After the refusal,
  the TPM's honest evidence for the same session is still appraised.
- `test_tpm1_a_quote_over_a_bank_the_verifier_does_not_use_is_refused_before_the_session_is_used`, 3 cases: SHA-1 with
  SHA-256, SHA-384 alone, SHA-256 with SHA-512.
- `test_tpm1_the_ima_prefix_search_hashes_one_small_block_per_prefix`, 2 cases. This test counts bytes hashed and
  never measures time. On the old code it counted 512 and 768 bytes per prefix; the bound is 192 and 448.
- Controls: `test_control_parser_keeps_reading_selections_a_tpm_signs` (5 cases, multi-bank included) and
  `test_control_the_prefix_search_still_finds_the_shortest_bound_prefix` (4 cases).

**Before and after** ([measurement](measure_verifier_cpu.txt): 300,000 minimal IMA entries, CPU seconds of
`parse_request_json` plus `appraise`, one run each):

| Selection | Old | New |
|---|---|---|
| agent's, SHA-256 PCR 0-15 | 1.6 s, `not_met` | 1.0 s, `not_met` |
| widest that is still accepted, SHA-256 PCR 0-23 | 1.8 s, `not_met` | 1.0 s, `not_met` |
| the audit's, 16 × SHA-256 PCR 0-63 | 114.5 s, `not_met` | 0.1 s, refused, session left open |

**Proof tests.** `test_tpm1_parser_refuses_selections_no_tpm_produces` passes.
`test_tpm1_appraisal_work_does_not_scale_with_an_impossible_pcr_selection` (tpm) and
`test_ver1_appraisal_cost_does_not_grow_with_the_attackers_pcr_selection` (verifier) now end in `VerifierError` ("16
entries, more than the 7 known hash algorithms (session left open)"). Both expected a signed result. INV-21 allows a
refusal, and the refusal is stronger: the prefix search never runs.

## TPM-2 / VER-2: one TPM had several pseudonyms

**What was wrong.** `subject.ek_pseudonym` was an HMAC over the request's `ek_public` bytes. The same EK as
`TPM2B_PUBLIC` and as bare `TPMT_PUBLIC` gave two values. With `qualified_signer="report"`, `authPolicy`, attribute
bytes and an explicit exponent 65537 gave more values. Nothing checks those bytes against the certificate.

**Changes.**

- `service.py:309-311` `EK_PSEUDONYM_LABEL` = `b"tgos-ek-pseudonym-v2\x00"`.
- `service.py:495-504` `Verifier.ek_pseudonym(ek)`: the first 32 hex digits of HMAC-SHA256(pseudonym key,
  `EK_PSEUDONYM_LABEL` ‖ DER SubjectPublicKeyInfo of the EK's public key). It takes a parsed `PublicArea` or the
  marshalled bytes.
- `service.py:567` computes it once in `create_session`, after `make_credential` has used the key. It is stored in
  `Session.ek_pseudonym` (`service.py:297`; the field `ek_public_raw` is gone). The audit record and the signed result
  (`service.py:705`) use that stored value, so nothing can fail after the session is used.
- The result's `subject.note` now says "HMAC of the EK's public key".

**Values change.** Every pseudonym changes value once, also for a verifier that keeps its `ek-pseudonym.key`. These
depend on old values: `tgos verify-result --expect-ek-pseudonym` values that a relying party saved, ban or rate lists
by pseudonym, and the `ek_pseudonym` in a verifier's `audit.jsonl` across the upgrade. No test and no lab script
depends on an old value: `tests/test_review_regressions.py::test_verifier9_result_names_the_tpm_the_challenge_and_an_expiry`
calls `v.ek_pseudonym(tpm.ek_public)`, which still works. The pseudonyms in `evidence/M5`, `evidence/M6` and
`evidence/fixes` are old (version 1) values and stay as recorded.

**Why the key alone is enough.** The certificate check and MakeCredential use only the key, `nameAlg` and the
symmetric definition. Only the TPM that holds that key can activate the credential. With the key as the input, the
other bytes no longer matter for identity.

**Tests:**

- `test_tpm2_one_tpm_has_one_pseudonym_as_tpm2b_public_and_as_bare_tpmt_public` (enforce mode)
- `test_tpm2_report_mode_bytes_that_nothing_checks_mint_no_new_pseudonym`: 5 encodings of one EK. On the old code
  they gave 5 pseudonyms; now they give 1.
- `test_tpm2_the_pseudonym_is_an_hmac_of_the_eks_public_key_with_a_label`: the definition, bytes in versus a parsed
  area, another TPM, and audit records equal to the result.

**Proof tests:** both TPM-2 tests (tpm) and `test_ver2_one_tpm_has_one_ek_pseudonym_whatever_the_encoding` pass.

## TPM-3: an unnamed bank raised after the session was used

**What was wrong.** A quote with an SM3-256 selection passed `_admit`, so the session was used up. Then
`verify_quote` raised `TPMParseError`. The audit says HTTP 500. In fact the front end answered **400**, because
`TPMParseError` is a `ValueError`. Either way the session was gone and no result was signed. Seen on the old code:
"400 unsupported hash algorithm 0x0012", then the honest evidence got "400 unknown, expired or already used session".
On the new code the first request gets 400 "... (session left open)", and the honest evidence then gets a signed
result. This was checked by hand with the HTTP front end; the unit test below drives `appraise` directly.

**Changes.**

- `structures.py:174-175`: the parser refuses an algorithm that is not in `HASH_ALGS`. That covers SM3-256,
  `TPM_ALG_NULL` and unassigned values. `_admit` therefore refuses such a quote before the session is used.
- `quote.py:172-176` (coverage step) and `quote.py:183` (digest step) turn `TPMParseError` into `res.fail(...)`.

**Tests:**

- `test_tpm3_parser_refuses_a_hash_algorithm_it_cannot_name` (3 cases)
- `test_tpm3_a_quote_with_an_sm3_bank_is_refused_before_the_session_is_used`
- `test_tpm3_verify_quote_reports_an_unnamed_bank_instead_of_raising`: the genuine fc45 quote, with an SM3-256 entry
  added to the parsed selection. It covers both steps.

**Proof test.** `test_tpm3_unnamed_bank_in_the_quote_ends_in_a_signed_not_met_not_a_crash` now ends in `VerifierError`
("unsupported hash algorithm 0x0012 (session left open)"). It expected a signed `not_met`. INV-21 allows a refusal.

## VER-3: two `result` keys, lenient signature encoding, no verdict shown

**Changes.**

- `evidence.py:74-104` new `strict_json_loads`. It refuses a key that appears twice in an object, refuses NaN,
  Infinity and non-finite numbers (VER-5), and turns `RecursionError` into `ValueError` (VER-4). It is used in four
  places:
  - `tgos verify-result` (`cli.py:219`): such a file exits 2, "unreadable input";
  - the agent's `_post` (`agent.py:282`): an `AgentError`, so `tgos attest` exits 2;
  - `_load_last_attestation` (`cli.py:50`): the saved result is reported as unreadable;
  - the verifier's `parse_request_json` (`service.py:229`): HTTP 400.
- `service.py:762` `verify_result_signature` decodes the signature with `validate=True`. Before, characters outside the
  base64 alphabet were silently dropped.
- `cli.py:197-205, 253, 258`: `verify-result` prints "signed verdict: ..., hardware_trust: ..." on success and with a
  mismatch. Its exit codes are unchanged: 0 still means "valid signature for the pinned key", whatever the verdict is.

**Tests:**

- `test_ver3_verify_result_refuses_a_file_with_two_result_keys`
- `test_ver3_signature_must_be_strict_base64`
- `test_ver3_verify_result_prints_the_signed_verdict_and_hardware_trust`
- `test_ver3_the_verifier_refuses_a_request_with_duplicate_keys`
- `test_ver3_the_agent_refuses_a_verifier_answer_with_duplicate_keys`
- `test_ver3_and_ver4_a_saved_result_with_duplicate_keys_or_deep_nesting_is_unreadable`

**Cost.** The duplicate-key hook adds about 5 ms to parsing about 900 KB of nested objects. Parsing a 32 MiB number is
as fast as before (about 0.11 s), so it stays linear. These were measured by hand while writing; the figures are not
stored in a file.

**Proof test:** `test_ver3_verify_result_refuses_a_file_with_duplicate_keys` passes.

## VER-4: hostile answers and files ended in exit code 1

**Changes.**

- `agent.py:314-334` `check_result_shape` now checks every field that `cmd_attest` and `_print_checks` print, and that
  each one is text. Those fields are: the verdict's `state`, `note` and `failing` (a list of text); each check's `id`,
  `status`, `title`, `basis` and `detail`; `verifier.name` and `verifier.mode`; `platform.tpm_trust`; and `disclaimer`.
  A result that fails the check is refused before it is saved or printed, so `tgos attest` exits 2.
- Deep nesting: `strict_json_loads` (above), so it exits 2 in `attest` and in `verify-result`.
- `agent.py:39-42` `_run`: `subprocess.TimeoutExpired` becomes an `AgentError`. Before, it escaped, because it is not
  an `OSError`.
- `agent.py:200-211` `quote`: YAML that cannot be read, a document that is not a mapping, or PCR values that cannot be
  read become `AgentError`.
- `agent.py:72-77` `read_ek_chain`: YAML that cannot be read is treated as "no chain", the same as a failed
  `tpm2_getcap`.
- `cli.py:134-136` `cmd_attest`: any other exception from the attestation prints "attestation failed: unexpected ..."
  and exits 2. A traceback would exit 1, which means "not met".

**Tests:**

- `test_ver4_an_unauthenticated_answer_that_cannot_be_printed_exits_2_without_a_traceback`, 8 cases: 5 missing
  fields and 3 type changes.
- `test_ver4_a_deeply_nested_verifier_answer_exits_2`
- `test_ver4_verify_result_turns_a_deeply_nested_file_into_exit_2`
- `test_ver4_a_tpm2_tools_timeout_is_an_agent_error_and_exit_2`
- `test_ver4_unreadable_tpm2_quote_output_is_an_agent_error_and_exit_2` (2 cases)
- `test_ver4_unreadable_nv_index_list_means_no_chain_not_a_crash`
- `test_ver4_an_unexpected_error_in_attest_exits_2_not_1` (3 cases)
- Control: `test_control_a_printable_unauthenticated_answer_still_exits_5`

**Proof tests:** `test_ver4a_*`, `test_ver4b_*` and `test_ver4c_*` pass.

## VER-5: `1e999` was signed back as `Infinity`

**Changes.**

- `evidence.py:83-88`: `parse_float` refuses a non-finite number, so `parse_request_json` refuses `1e999` with HTTP 400.
- `service.py:301-304`: `canonical` uses `allow_nan=False`. `service.py:849`: `_send` uses it too. A non-finite value
  can now only end in an error, never in non-standard JSON.
- `service.py:633-641`: `appraise` serialises the evidence before `_consume`, not after. An in-process caller's
  `float('inf')` is therefore refused with the session left open. Peak memory is unchanged: the serialised copy is
  freed before the appraisal builds its own objects, as before.

**Tests:**

- `test_ver5_the_verifier_refuses_a_number_that_overflows_to_infinity` (3 cases)
- `test_ver5_canonical_json_refuses_non_finite_numbers`
- `test_ver5_an_in_process_body_with_infinity_is_refused_before_the_session_is_used`
- `test_ver5_a_signed_result_over_the_wire_is_strict_json`
- `test_ver5_the_http_answer_is_standard_json_even_if_a_result_were_not`

**Proof test.** `test_ver5_signed_results_are_standard_json_whatever_the_attester_reports` now fails at its own
`parse_request_json` call with `VerifierError` ("number 1e999 is not finite"). That is the fix the finding asked for.
The proof test assumed the parser would accept the body.

## Other changes in behaviour

- A quote with an impossible selection, an unnamed bank, or a bank other than SHA-256 is now refused with HTTP 400
  (session left open) and is not signed. Before, it got a signed `not_met`, or an error after the session was used up.
- `service._no_constant` is kept as an alias, so that `evidence/fixes/round4b/protocol/ds1_json_loads_shapes.py` still
  runs.
- Agent error texts changed: "verifier answer is not usable JSON: ..." and "verifier result is malformed (... missing
  or not text)". No test or lab script matches the old texts.

## What is not shown

- Nothing ran on a real TPM, in a VM, or through the lab suite. It is not shown that a physical TPM's quote (for
  example the Intel PTT of E-064) uses `sizeofSelect` 3. That rests on tpm2-tools marshalling `sha256:0-15` that way,
  and on the TPM specification. No physical quote is stored in the repository to check.
- The CPU figures are single runs in one container. They are not averaged and not lab measurements.
- The HTTP behaviour of TPM-3 (400, and the session left open) was checked by hand. The unit tests drive `appraise`
  directly.
- Load from several addresses, and a verifier whose two appraisal slots are held by honest 300,000-entry lists
  (1.0 s each), were not tried.
- The agent still reads a verifier's answer without a size limit (`_post`, `resp.read()`). A hostile verifier can send
  a very large body. That is not part of these findings and was not changed.

## Changes needed outside this file scope

- `src/tgos/dashboard/sources.py` (`read_json`, `read_root_json`) reads `latest.json` with plain `json.loads`. It keeps
  the last of two duplicate keys, and a `RecursionError` escapes (only `JSONDecodeError` is caught). The file is
  root-only, so the risk is low. Using `evidence.strict_json_loads` there and catching `ValueError` would match the CLI.
- `src/tgos/evidence.py` `Evidence.from_json` (used by tools and tests, not by the verifier) still uses plain
  `json.loads`. This could be changed later; it was left alone to keep this change small. *Done in the second round.*
- `evidence/audit-2026-12-15/README.md`: in the findings table, set the state of TPM-1/VER-1, TPM-2/VER-2, TPM-3,
  VER-3, VER-4 and VER-5 to fixed, with a link to this file.

## Document changes needed (not made here)

- **docs/security-invariants.md**
  - **INV-20** gains a CPU bound. Text: "the parser refuses PCR selections no PC Client TPM signs (`sizeofSelect` above
    3, a bank twice, an unknown hash algorithm, more entries than hash algorithms), the verifier refuses quotes over
    banks other than SHA-256 before the session is used, and the IMA prefix search costs one hash of at most
    32 + 13 × 32 bytes per prefix (300,000 entries: 1.0 s CPU, UNIT)". Add `quote.py` `first_matching_pcr_value` and
    `structures.py` `parse_pcr_selection_list` to "Enforced in", and the `test_tpm1_*` tests to "Tests".
  - **INV-07** Details: the quote must also select only the SHA-256 bank with a valid selection, and a quote that does
    not is refused before the session is used. Add `test_tpm1_a_quote_over_a_bank_*` and `test_tpm3_a_quote_with_*`.
  - **INV-10**: `verify-result` and the agent refuse duplicate keys; the signature must be strict base64;
    `verify-result` prints the signed verdict. Add the `test_ver3_*` tests.
  - **INV-19**: the pseudonym is an HMAC of the EK's public key (DER SubjectPublicKeyInfo) with a label (version 2).
    Add the `test_tpm2_*` tests.
  - **INV-21**: add `evidence.strict_json_loads` and `quote.verify_quote` to "Enforced in", and add the `test_tpm3_*`,
    `test_ver4_*` and `test_ver5_*` tests.
- **docs/attestation-protocol.md**
  - §5.2 "Who the result is about": the exact pseudonym definition (label `tgos-ek-pseudonym-v2` NUL, DER
    SubjectPublicKeyInfo, HMAC-SHA256, first 32 hex digits). Say that values changed with this version, and what that
    means for `--expect-ek-pseudonym` values saved earlier.
  - §5.1 admission: a fourth condition, that the quote selects only SHA-256 with `sizeofSelect` at most 3, no bank
    twice, and known algorithms.
  - §6 "PCR selection": the same rule.
  - §2.1 limits: the selection limits.
  - Requests must be strict JSON: no duplicate keys, no non-finite numbers.
  - The `tgos verify-result` example output now ends with the signed verdict and `hardware_trust`.
- **docs/protected-gaming-mode.md**, exit-code table: `tgos attest` exits 2 for a verifier answer it cannot show, and
  for any unexpected error; `verify-result` exits 2 for duplicate keys or deep nesting.
- **docs/threat-model.md**
  - §4.5: the CPU amplification by the PCR selection is closed.
  - The row "I: link a player across sessions via the EK": the pseudonym is over the EK's key.
- **DEVELOPMENT.md** section 4: a row for this work, with the next free number (E-080 by CLAUDE.md when this was
  written; other audit fixes running in parallel may take numbers first). Link this file.
- **docs/status.md**: mention the fixed findings where it lists 0.1.8's state.

## Independent review and second round

An independent reviewer, who did not write the fix, tried to break it at `7b6fa2d`
([files, verdict and findings](../review/verifier/README.md)). Verdict: needs fixes, all low; the core holds. This
second round fixes RV-1 to RV-3 and ports the reviewer's tests that close RV-4. It also adds the verifier's side of
RE-5, a finding of another reviewer (high, older than this fix), and makes `Evidence.from_json` strict, which the
first round left open.

- **Level: UNIT.** The same container as above. No VM, no lab, no TPM.
- **Base:** `7b6fa2d`. **Files changed:** `src/tgos/evidence.py`, `src/tgos/verifier/service.py`,
  `src/tgos/agent/agent.py`, `src/tgos/cli.py`. New tests: the second part of `tests/test_audit_verifier.py` (from
  "Second round" on). Not touched: `src/tgos/tpm/ekcert.py` (RE-5's OID decoding is fixed there separately) and
  `src/tgos/dashboard/` (see the end of this section).

### Results in short

| Finding | State | Tests (all in `tests/test_audit_verifier.py`) |
|---|---|---|
| RV-1 (low) | fixed | `test_rv1_*` (9 with their parameters) |
| RV-2 (low) | fixed | `test_rv2_*` (16) |
| RV-3 (low) | fixed | `test_rv3_*` (4) |
| RV-4 (low, test gaps) | closed: all 10 planted faults are caught | `test_rv4_*` (18) |
| RE-5 (high), the verifier's side | bounded: a certificate over 16 KiB is refused before anything is parsed | `test_re5_*` (1) |
| `Evidence.from_json` read leniently | fixed | `test_evidence_from_json_*` (5) |

- **New tests:** 55, two of them `test_control_*`. On `7b6fa2d`, 35 fail and 20 pass. The 20 are the 18 `test_rv4_*`,
  which pass by design (the code was right, but no test held it), and the 2 controls
  ([on 7b6fa2d](verifier-review-tests-before.txt), [fixed](verifier-review-tests-after.txt): 122 passed).
- **Single-fix mutants:** 36, the first round's 23 and 13 new ones. All are caught
  ([output](verifier-mutants-review.txt), [script](verifier_mutants.py)). The VER-3 mutant now names the new decoder.
- **The reviewer's planted faults:** all 10 are caught by `tests/test_audit_verifier.py`. Before, it caught 4 (A, G, H,
  J), and B, C, E, F and I passed the whole suite ([output](reviewer-mutants-second-round.txt)).
- **The reviewer's own tests:** 438 passed, 1 failed ([output](reviewer-tests-second-round.txt)). The failure is
  expected: that test first asserts that `tgos attest` saved the answer with the surrogate, and the fix saves nothing.
- **Whole suite:** `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/` gives 2216 passed,
  50 skipped in 71 s. On `7b6fa2d` it gave 2161 passed, 50 skipped. The difference is the 55 new tests.
- **Recorded vectors:** all six give the same output with the `src/` of `e091fe0`, of `7b6fa2d` and of this round
  ([output](vectors-before-after-review.txt)).
- **Stored files:** all 1,258 JSON files under `evidence/` that `json.loads` reads are read by `strict_json_loads` too,
  and the same 242 of the 252 stored signed results verify with their embedded key as on `7b6fa2d`
  ([output](stored-results-check.txt), [script](stored_results_check.py)).
- **Auditors' proof tests:** the same 10 of 58 pass as on `7b6fa2d`; for TPM and verifier it is still 8 of 12.

### RV-1: an unpaired surrogate crashed the printing (exit code 1)

**What was wrong.** A self-signed answer with `"\ud800"` (sent as ASCII JSON) in a printed field passed
`check_result_shape`, which checks only that each field is text. `tgos attest` saved it and then died while printing
with `UnicodeEncodeError`: a traceback, exit code 1, "not met". Every later `tgos status` printed the saved verifier name
and died the same way. `tgos verify-result` did so for such a file signed by a pinned key.

**Changes.**

- `evidence.py:95-115` new `refuse_unpaired_surrogates`: a ValueError if any string in the document, key or value,
  holds a surrogate code point. Read from JSON that means an unpaired surrogate, as an escape or as a surrogate's own
  UTF-8 bytes (`json.loads` reads bytes with `surrogatepass`). A valid escaped pair is joined by the parser into one
  character and passes. The walk does not recurse; it searches only strings that are not ASCII (`str.isascii()` is
  free).
- `evidence.py:129` `strict_json_loads` calls it. So the agent's `_post` refuses such an answer (`AgentError`, exit 2,
  nothing saved), `_load_last_attestation` reports a file saved by `7b6fa2d` as "last attestation unreadable
  (ValueError)", and `verify-result` exits 2.
- `cli.py:274-285` new `_print_without_encoding_errors`, called first in `main`: stdout writes text it cannot encode as
  a backslash escape (`errors="backslashreplace"`). Python's stderr does that already. So no other path can turn
  output into exit code 1.

**Tests:** `test_rv1_an_unauthenticated_answer_with_an_unpaired_surrogate_exits_2_and_is_not_saved` (the reviewer's 6
fields), `test_rv1_a_saved_answer_with_an_unpaired_surrogate_does_not_crash_tgos_status`,
`test_rv1_verify_result_refuses_a_file_with_an_unpaired_surrogate`, `test_rv1_printing_never_ends_in_an_encoding_error`.
They replace stdout with a UTF-8 stream that fails on such text, as a pipe does; pytest's own capture would hide the
error. The reviewer's tests ran `tgos attest` in its own process instead.

### RV-2: an unpaired surrogate in attester text was signed back

**What was wrong.** RFC 7493 (I-JSON) section 2.1 forbids unpaired surrogates. The request was ASCII, so the pre-scan and
`strict_json_loads` accepted `"\ud800"` in `runtime.kernel_release` and other fields, and the signed result carried it.
The reviewer notes that Go's `encoding/json` reads it as U+FFFD and Rust's `serde_json` refuses it, so a relying party
in those languages cannot check the signature. That was not run here.

**Changes.**

- `strict_json_loads` (above): `parse_request_json` refuses such a request with HTTP 400 before the session is used.
- `service.py:306-311` `canonical` calls `refuse_unpaired_surrogates` too. An in-process caller's body with such text is
  refused with the session left open (`appraise` serialises the evidence before `_consume`, VER-5), and no result with
  it can be signed. The output of `canonical` is unchanged for every other input: it still escapes non-ASCII, and a
  character outside the BMP is still written as an escaped pair.
- **Cost** ([measurement](measure_review_fixes.txt), [script](measure_review_fixes.py), one run each): the walk takes
  0.013-0.016 s for 18,000 lists of 12 short strings (1.7-1.9 MiB, near the evidence limits on containers and items)
  and nothing measurable for 300,000 IMA entries (one long ASCII string). `parse_request_json` takes 0.04-0.11 s for
  these bodies.

**Tests:** `test_rv2_an_unpaired_surrogate_in_attester_text_is_refused_before_the_session_is_used` (the reviewer's 7
fields; the session is then used by the honest evidence), `test_rv2_strict_json_refuses_unpaired_surrogates_anywhere`
(7 cases: a value, a key, nested, a reversed pair, a high surrogate alone, raw UTF-8 bytes, a Python string),
`test_rv2_canonical_json_refuses_unpaired_surrogates`,
`test_rv2_an_in_process_body_with_an_unpaired_surrogate_is_refused_before_the_session_is_used`. Control:
`test_control_paired_surrogates_and_other_text_still_read`.

### RV-3: base64 with more than one spelling

**What was wrong.** `b64decode(validate=True)` checks only the alphabet. The low bits of the last character before the
`=` padding carry no data, so an Ed25519 signature (64 bytes, 88 characters) had 16 accepted spellings. The same holds
for the verifier's key (32 bytes, 4 spellings).

**Changes.**

- `evidence.py:137-153` new `strict_b64decode`: base64 as `base64.b64encode` writes it, and nothing else
  (`binascii.Error`, a `ValueError`). Every group of 4 characters but the last stands for exactly 3 bytes, so it
  compares the last group with how `b64encode` writes the last bytes. That copies nothing large: 0.018 s for the 12.2 MiB
  IMA list of the measurement above, against 0.022 s for `validate=True` alone.
  `test_rv3_strict_base64_accepts_exactly_what_b64encode_writes` checks it against the definition for all 22,222 texts
  of up to 8 characters over 10 characters that matter.
- Used for the signature, the embedded key and the pinned key in `verify_result_signature` (`service.py:766-773`), for
  the agent's pinned key in `check_pinned_key` (`agent.py:260`), in `unb64` (every base64 field of a session request,
  and the verifier's `credential` in the agent), and in `Evidence._bytes` (every base64 field of the evidence).
  The rule covers every field, not only the signed and pinned ones, because one rule is easier to check, it costs
  nothing, and honest clients write base64 with `b64encode`.
- **Behaviour.** A request with a base64 field in another spelling gets HTTP 400 (for evidence, with the session left
  open). A pinned key in another spelling: `tgos attest` refuses it before any TPM work (exit 2), and `tgos status` and
  `verify-result` treat it like any key that does not verify (`verify-result` exits 1, as for any other malformed
  `--public-key`). The verifier prints its key with `b64encode`, so a key copied from it is never affected.

**Tests:** `test_rv3_the_signature_and_the_keys_have_one_spelling`, `test_rv3_the_agent_refuses_a_pinned_key_in_another_spelling`,
`test_rv3_the_verifier_reads_every_base64_field_in_its_one_spelling`, `test_rv3_strict_base64_accepts_exactly_what_b64encode_writes`.

### RV-4: properties no test held

The reviewer planted 10 faults; B, C, E, F and I passed the whole suite. The ported tests:

- `test_rv4_the_shortest_prefix_is_bound_when_entries_for_another_pcr_follow` (B, the last match instead of the first).
- `test_rv4_the_prefix_search_hashes_with_the_quote_signatures_algorithm` (C; SHA-256, SHA-384, SHA-512).
- `test_rv4_duplicate_keys_are_refused_at_any_depth_and_in_any_spelling` (5) and
  `test_rv4_non_standard_numbers_constants_trailing_data_and_huge_integers_are_refused` (8; E, the NaN and Infinity
  literals). Control: `test_control_finite_extremes_and_big_integers_within_the_digit_limit_still_read`.
- `test_rv4_bind_ima_pcr10_agrees_with_the_old_per_prefix_digest_on_1500_accepted_quotes` (F and I, and B, C and D too).
  The reviewer's version ran `e091fe0`'s code from a second source tree. This one compares the real `bind_ima_pcr10`
  with a transcription of `e091fe0`'s inside the test: the whole selection is put together and hashed again for every
  prefix. The 1,500 cases are the reviewer's generator (`bind_cases.py`); more than 300 of them bind a real prefix.

### RE-5: one huge OID in the EK certificate (the verifier's side)

**What was wrong** (another reviewer's finding, older than this fix). A leaf EK certificate holding one 760,000-byte
OID, in one session request of about 1 MB, cost 44 s of CPU in `ekcert`'s OID decoding, before any signature check and
outside the appraisal slots. The chain certificates were already limited to 16 KiB each; the EK certificate was not.

**Change.** `service.py:57` `MAX_CERTIFICATE` = 16 KiB. `create_session` (`service.py:540-549`) now checks the sizes of
the EK certificate and of each `ek_chain` certificate first, after base64 decoding and before anything in the request is
parsed: "ek_certificate too large (... bytes, at most 16384)". The comment on the session body limit already assumed
"a 16 KiB EK certificate". Real EK certificates are 1-2 KB.

**Bound.** `ekcert._oid` (unchanged here) takes 0.019 s for one OID of 16 KiB, 0.31 s for 64 KiB and 5.3 s for 256 KiB
([measurement](measure_review_fixes.txt)): it grows with the square of the size. A session request can still carry 17
certificates of 16 KiB. If every one of them reached `_oid` with one 16 KiB OID, that would be about 0.3 s. That
estimate was not measured end to end. A 760,005-byte certificate is now refused in 0.001 s.

**Test:** `test_re5_an_ek_certificate_over_16_kib_is_refused_before_it_is_parsed`: an EK certificate, a chain
certificate, and an EK certificate with unusable keys, each 16,386 bytes, are refused and never reach
`ekcert.validate_ek_certificate`. Controls in the same test: the TPM's own certificate and one of exactly 16,384 bytes
still reach it.

### `Evidence.from_json`

`evidence.py:213` reads with `strict_json_loads`. It is the public reader of an attester's evidence: tools and
harnesses read stored evidence with it (`evidence/fixes/prover2-reruns/harness/live_counterfactual.py`), and its
docstring promises a `ValueError` for every malformation. Before, the last of two keys won, `1e999` became infinity, and
deep nesting raised `RecursionError`. **Test:** `test_evidence_from_json_reads_as_strictly_as_the_verifier` (5 cases).

### What is not shown (second round)

- Nothing ran on a real TPM, in a VM or through the lab suite. No Go or Rust relying party was run.
- The stdout change was tested with a strict UTF-8 stand-in for stdout. A real terminal with a non-UTF-8 encoding was
  not tried.
- The 44 s of RE-5 is the other reviewer's figure. Here only `ekcert._oid` was timed, once per size.
- The CPU figures are single runs in one container.

### Changes needed outside this file scope (second round)

- `src/tgos/dashboard/sources.py` (`read_json`, `read_root_json`), in addition to the first round's item: with
  `evidence.strict_json_loads` and `ValueError` caught, a `latest.json` that `7b6fa2d` saved with an unpaired surrogate
  would be reported as unreadable, as `tgos status` now does. How the dashboard shows such a file today was not tested.
- `src/tgos/dashboard/model.py` `_b64` reads the embedded and the pinned key with `validate=True` only. Using
  `evidence.strict_b64decode` would make the dashboard read the pinned key as the agent, `tgos status` and
  `verify-result` do. (`verify_result_signature`, which the dashboard calls, is already strict.)
- `evidence/audit-2026-12-15/README.md`: RE-5 is not in its findings table; whoever records the other reviewer's
  findings should link this section for the verifier's side.

### Document changes needed beyond the first round's list (not made here)

- **docs/security-invariants.md**
  - **INV-20** Rule: "the EK certificate and each `ek_chain` certificate are at most 16 KiB and are refused before the
    session request is parsed". Add `Verifier.create_session` to "Enforced in" and
    `test_re5_an_ek_certificate_over_16_kib_is_refused_before_it_is_parsed` to "Tests".
  - **INV-21**: JSON from another party with an unpaired surrogate is refused (`evidence.refuse_unpaired_surrogates`
    in `strict_json_loads` and `service.canonical`), and base64 is read in its one spelling (`evidence.strict_b64decode`).
    Add both functions to "Enforced in", and the `test_rv2_*`, `test_rv3_*`, `test_rv4_*` and
    `test_evidence_from_json_*` tests to "Tests".
  - **INV-10** Details: the signature, the embedded key and the pinned key must be base64 in its one spelling; the agent
    refuses a pinned key in another spelling before any TPM work; the agent refuses an answer that is not I-JSON;
    printing never turns into exit code 1 (`cli.main`). Add the `test_rv1_*` and `test_rv3_*` tests.
- **docs/attestation-protocol.md**
  - §2.1 limits: the EK certificate and each chain certificate at most 16 KiB.
  - The first round's "requests must be strict JSON" gains: no unpaired surrogates (I-JSON, RFC 7493 section 2.1), and
    every base64 field exactly as `base64.b64encode` writes it (standard alphabet, `=` padding, unused bits zero).
  - §7b: the agent refuses a verifier answer that is not I-JSON (exit 2), and a pinned key in another base64 spelling.
- **docs/protected-gaming-mode.md**, exit-code table: `tgos attest` exits 2 for an answer with an unpaired surrogate and
  for a pinned key in another base64 spelling; `verify-result` exits 2 for a file with an unpaired surrogate.
- **docs/threat-model.md** §4.5: the verifier bounds each certificate in a session request to 16 KiB (RE-5); the OID
  decoding itself is fixed in `ekcert.py`.
- **DEVELOPMENT.md** section 4: the row for this work covers the second round too, or gets a second row; link this
  section and [the review](../review/verifier/README.md).
