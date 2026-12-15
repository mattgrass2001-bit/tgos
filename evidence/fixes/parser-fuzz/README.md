# Fuzzing the parsers, the policy, the verifier's front end (E-218) and `tgos verify-result` (E-219)

**Level: UNIT.** In a cloud container on `dev`, 2026-12-15. Threat model section 4.5, "D: parser is the attack surface",
which said "fuzzing/hardening is future work".

## What was done

Everything the verifier and `tgos status` read from an attester was fed mutated input: the TCG event log, the IMA
measurement list, EFI signature lists, `UEFI_VARIABLE_DATA`, image-load events, TPM public areas, quote messages
(`TPMS_ATTEST`), signatures, EK certificates, the attester's runtime report, and session and evidence requests sent
over HTTP to the real verifier. No third-party fuzzer is used. The mutations are plain Python, seeded from the genuine
lab vectors in `tests/vectors`, so every run can be repeated from its seed.

- [`tests/fuzzing.py`](../../../tests/fuzzing.py) holds the mutators and the targets. Each target states its contract:
  - a parser raises only its own error type;
  - what the event-log parser accepts goes through `measured.interpret`, `checks.evaluate` (remote and local) and
    `eac_v2_verdict` without an exception;
  - what the IMA parser accepts serialises back to the same bytes. Every non-violation entry's digest is SHA-1 of its
    data, and every field fits. The fuzz module checks this with its own code;
  - `validate_ek_certificate` answers every input without reaching its last-resort `except Exception` net;
  - the verifier never answers a mutated request with a 5xx other than 503, and it signs a result for any runtime report;
  - evidence with a changed quote message or signature is never `met`, and neither is evidence whose IMA list no longer
    starts with the measured entries.

  Besides byte-level mutation, three generators keep the framing, so the input gets past the first length checks:
  - event logs with their digests recomputed;
  - IMA lists with their template digests recomputed;
  - signature lists with boundary values in their size fields.
- [`tests/test_fuzz_regression.py`](../../../tests/test_fuzz_regression.py) has 17 tests that run in every unit run
  (about 7 s). They use fixed seeds and a fixed number of inputs, and each target must get a set share of its inputs past
  the parser. It also has fixed cases:
  - every genuine event log cut inside each record (7,980 cuts) is refused;
  - one changed byte of the quote's signature or message is refused (`400`);
  - one changed byte of a measured IMA entry gives `not_met`;
  - IMA template names are renamed (KI-136, below).
- [`campaign.py`](campaign.py) runs the same targets for longer. An escaping exception, a broken contract, or an input
  slower than 1 s is a finding.

## Results

- The campaign gave **no findings**: no exception outside a parser's own error type, no 5xx, no input slower than 1 s,
  and no `met` with a changed quote or measured IMA entry. It ran 90 s per target over 14 targets, 40,758,765 inputs in
  all ([campaign.txt](campaign.txt); the verifier's request log lines are filtered out). Some of those inputs:
  - 36,078 altered event logs, every one parsed and taken through the whole policy;
  - 476,288 re-framed IMA lists;
  - 10,838 runtime reports appraised;
  - 13,045 HTTP requests, of which 718 were `met_on_virtual_tpm`, each with its quote and measured IMA entries
    unchanged.

  The slowest single input took 30 ms.
- Before this record, about 14 million byte-mutated parser inputs, 94,396 altered event logs through the whole policy,
  41,190 altered runtime reports and about 37,000 HTTP requests were run during exploration. They found nothing either.
  That run was not kept; the campaign above is the record.
- **The fuzz tests catch planted faults.** [planted-faults.py](planted-faults.py) removes one guard at a time in a copy
  of `src/`: a bounds check in the TPM `Reader`, the event-log parser, the signature-list parser and the IMA parser; the
  IMA template digest check; the type checks on the attester's `lsm` list and `/proc/cmdline`; the AK signature check of
  the quote; the EK certificate's extension reader. **9 of 9 are caught**, and the control passes
  ([planted-faults.txt](planted-faults.txt)). One more fault, F9, removes `TypeError` from the clause in
  `Verifier._admit` that turns a malformed evidence body into a refusal. No test catches it, as expected:
  `Evidence.from_dict` type-checks every field and raises only `ValueError`. The review confirmed that by reading the
  code, not by fuzzing (RF-5). In the exploration, 5,000 mutated evidence bodies gave 3,800 `ValueError` and 1,200
  accepted, nothing else.
- Since these are new tests of unchanged code, "fails on the code before" is shown by the planted faults instead.

## Found on the way: the IMA template name is not TPM-bound (KI-136)

The kernel's template digest is SHA-1 of the template data. The template name is outside it, so an entry with another
name replays to the same PCR 10. [ima-template-renames.py](ima-template-renames.py) sends the honest evidence with the
first or the last entry renamed ([output](ima-template-renames.txt)):

- the last entry renamed to anything (`x`, or `n-ng|d-ng`, which swaps how its two fields are read) is still
  `met_on_virtual_tpm`;
- the first entry, `boot_aggregate`, is read by the seal. A rename either leaves it as it was, with the same
  boot_aggregate (`ima-ngv2`, `d-ng|n-ng`, `d-ngv2|n-ng`), or makes the seal `missing` and the verdict `not_met`.

No check reads an IMA entry's fields for a verdict except the seal's first entry, so no verdict changes. The test
`test_a_renamed_ima_template_changes_nothing_the_tpm_binds` keeps that true. A future check that reads file
measurements must not take the field layout from the name.

## Review

An independent review (Sonnet) tried to break the harness ([report](review/REPORT.md), its scripts in [review/](review/)).
Every finding was dealt with:

- **RF-1 (high for the claim):** the "changed IMA list is never met" contract was wrong on correct code, because a
  renamed entry is still met. The contract now compares what PCR 10 binds: each entry's PCR, template digest and template
  data, for the entries the quote covers. The name is recorded as KI-136, and two tests pin the behaviour. Separately,
  the met check got a positive control.
- **RF-2 (medium):** two faults were caught only for some seeds: F2, the event-log bounds check, and F8, the quote's
  signature check. Each is now caught by a fixed test that does not depend on a seed: the record cuts, and the
  changed-byte quotes.
- **RF-3 (medium):** some targets barely got past the first check. The `UEFI_VARIABLE_DATA` seeds were MOK lists (2 of
  3,000 inputs parsed). They are now the event log's variable events (1,513 of 3,000), and the signature lists also come
  from the measured PK, KEK, db and dbx. Every target now has a minimum share past the parser. The structure-aware IMA
  generator covers the IMA digest check (384 of 1,500 parsed; byte-level mutation gets 28 of 3,000 past it).
- **RF-4 (low):** the simulated TPM makes new keys each run, so the EK certificate and quote bytes differ between runs.
  The outcome counts did not differ in the reviewer's three runs. Left as is. The temporary directories are now
  removed.
- **RF-5 (low):** the F9 claim rests on reading the code. That is now said above.
- **RF-6 (low):** `planted-faults.txt` did not exist yet, and nothing bounded "slow". Both are fixed: the file is here,
  and the campaign treats an input over 1 s as a finding.
- **RF-7 (low):** `tests/fuzzing.py` imports two test modules (`test_verdict_r4`, `test_ima_seal`) for their genuine boot
  and simulated TPM. A rename of either breaks the import loudly. Left as is.

## The relying party's side: `tgos verify-result` (E-219)

A signed result is made by the verifier, but it reaches a relying party through the attesting PC, which can change it.
`tgos verify-result` is therefore a reader of attacker-controlled input too. Its target, `t_verify_result`, takes one
genuine result of the real verifier, made with a relying-party challenge, and checks it with every expectation pinned:
the verifier's key, the challenge, the AK name and the EK pseudonym. The inputs are:

- the result's bytes changed (45 %);
- a JSON value changed (25 %);
- a JSON value changed, then re-signed with the attacker's own key, which is put in the file (15 %);
- a JSON value changed, then signed again with the verifier's own key (15 %). This stands in for any result the verifier
  could have signed. Here the lifetime and the expectations decide.

The contract has three parts:

- Exit 0 only when the signed part, the signature and the key are the genuine ones, in their one spelling, with no key
  twice.
- For a result the verifier signed, exit 0 exactly when the documented rules hold. Those rules are written out again in
  `acceptable`, not taken from the code.
- Everything else gives 1 or 2, never an exception.

Fields outside the signed part (`signature_alg`, extra top-level keys) are not read, so a change there may still exit 0.

Fixed cases, which do not depend on a seed:

- a changed verdict, and the same re-signed with the attacker's key;
- a second `"result"` key, in either order (audit VER-3);
- the 15 other base64 spellings of the signature (review RV-3);
- nesting too deep for the parser (VER-4);
- a result the verifier did sign that is expired, has no valid `expires_at` or has it as text, a lifetime over 24 h or
  of 0 s, or another or no challenge, AK, EK or subject;
- an empty expectation;
- no key pinned (exit 5).

Results:

- 600 fuzzed results in every unit run.
- A 90 s campaign of 51,579 inputs found nothing ([campaign.txt](campaign.txt), last part). Of those inputs, 4,765 were
  signed again by the verifier, and verify-result agreed with the written rules on each.
- The planted faults F11 to F18 are caught ([planted-faults.txt](planted-faults.txt)). They remove, one at a time:
  - the Ed25519 check;
  - the comparison with the pinned key;
  - the refusal of a key twice;
  - the canonical base64 check;
  - the depth guard;
  - the empty-expectation check;
  - the expiry check;
  - the lifetime check.

  In all, **17 of 17** planted faults are caught.

**The review found a real bug (KI-137, fixed).** The independent review ([report](review-verify-result/REPORT.md))
found that `--challenge ""`, `--expect-ak-name ""` and `--expect-ek-pseudonym ""` were skipped. The code tested each
option for truth instead of presence, so a result of any session with a valid signature exited 0. A relying party
whose script passes an empty variable would accept somebody else's result.

`src/tgos/cli.py` now treats an empty or blank value as unusable input (exit 2). The new test fails on the code before
([output](verify-result-empty-expectation-on-old-code.txt)).

The review's other findings:

- **RF-2 (medium):** the lifetime and expectation branches were not reached by the fuzz tests, because the signature
  fails first. Fixed: the fixed cases above, and the "signed again" inputs.
- **RF-3 (low):** the docstring now says that unsigned fields are not read.
- **RF-4 (low):** the genuine re-sign branch was added.
- **RF-5:** not a finding. The fixed cases are not vacuous.

The reviewer also planted six faults (G1 to G6) in the lifetime, expectation and no-key paths. Each one now has a
fixed case written for it. F17 and F18 are two of these faults and were run here; the other four were not run again.

## What this does not show

- Mutation fuzzing from genuine seeds explores near those seeds. It is not coverage-guided, and it proves nothing about
  inputs far from them.
- The runs were in a cloud container (UNIT), not on the lab or the development PC.
- The HTTP front end was fuzzed through its handler on a loopback port. Slow or partial connections are a separate
  topic (P-SESS, threat model section 4.5).
