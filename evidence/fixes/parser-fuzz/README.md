# Fuzzing the parsers, the policy and the verifier's front end (E-218)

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

## What this does not show

- Mutation fuzzing from genuine seeds explores near those seeds. It is not coverage-guided, and it proves nothing about
  inputs far from them.
- The runs were in a cloud container (UNIT), not on the lab or the development PC.
- The HTTP front end was fuzzed through its handler on a loopback port. Slow or partial connections are a separate
  topic (P-SESS, threat model section 4.5).
