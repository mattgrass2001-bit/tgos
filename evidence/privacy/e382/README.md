# E-382: signed results carry no TPM clock, counter, boot digest or EK subject (D-184, TGOS-PRIV-1)

UNIT, in a cloud container on `dev` after E-381, 2026-12-22. Simulated TPMs; no TPM, no PC and no VM was used.

## Question

Since E-380 two verifiers' results name two AKs, and each verifier names the TPM by its own pseudonym. Did a signed
result still carry values that are the same for one PC at every verifier and differ between PCs of one build, so that two
relying parties could link a player's results through them? Can they go without losing a check, a reader or a use that a
relying party has?

## What was found

A result carried, signed:

- `quote.clock`: the quote's whole `TPMS_CLOCK_INFO`, the TPM's clock (milliseconds since it was last cleared) and its
  reset and restart counters. An AK in the endorsement hierarchy does not hide them.
- `boot.boot_seal`: `boot_aggregate`, `replayed_pcr0_9` and, with a log gap (D-107), `tpm_pcr0_9`, digests over PCR 0 to
  9 that stay the same from start to start while the firmware and its settings do.
- `platform.ek_chain`: the subject of the EK certificate and of every CA certificate on the path, also those that only
  the TPM supplied (review RL-2). The simulated TPM's EK subject is empty; a maker may write a serial number there.

The result that `tgos attest` saves (`latest.json`) and prints with `--json` is what a player gives a relying party for
`tgos verify-result`, with the agent's unsigned annotations.

## What was built

- `src/tgos/verifier/service.py`:
  - no `quote.clock` in the result; `quote.counters_tag` in its place, `Verifier.counters_tag()`: the first 32 hex digits
    of HMAC-SHA-256 with the verifier's pseudonym key over `tgos-tpm-counters-v1`, a NUL byte, the TPM's pseudonym and the
    reset and restart counters. It is the same in one verifier's results of one start and changes with a TPM reset or
    restart, so a relying party still sees a reset or a resume between two of its results (threat model, S3-resume PCR
    reset); two verifiers' tags differ.
  - `seal_for_result()`: the seal's `state`, `detail`, `algorithm` and `ima_entries_bound`.
  - the audit record `appraised` keeps the whole seal (`boot_seal`) and the quote's clock (`quote_clock`).
  - `platform.ek_chain` is `EKCertResult.chain_shown`.
- `src/tgos/agent/agent.py` `for_relying_party()` and `src/tgos/cli.py`: `tgos attest --json` prints the signed result
  with `agent_check`, `authenticated` and `verifier_url`, without `boot_id` and `received_at`.
- `src/tgos/tpm/ekcert.py` `shown_chain()`: "EK certificate (its subject is not shown, D-184)", then each CA certificate by
  its subject when the same certificate is in the verifier's trust set, else "a CA certificate that the TPM supplied ...",
  then the anchor as before.
- `src/tgos/dashboard/model.py`: a comment only. It compared the signed reset counter with this start's; a result
  without one is judged by the `boot_id` that the agent saved, as `tgos status` always did.
- `lab/suite/physical.py` `tpm_clock()`: P-04 checks that the TPM's clock goes on between two attestations. It reads the
  clock from the audit record of the verifier it started, else from the signed result of a verifier before E-382.
- `lab/guest/append-attack-uki.py` prints the seal's bound entries, no digests.
- `tests/test_firmware_log_gap.py` (RG-4) and `tests/test_fuzz_regression.py` read the seal's digests from the audit
  record now.

## Results

- `tests/test_result_linkers.py`: 16 tests pass. On the old code (dev `21165e9d`) 13 fail; the three that pass are guards
  (the build-wide exceptions are seen; the dashboard judges a result without a counter by `boot_id`, twice)
  ([old-code.txt](old-code.txt)).
- The main test compares two simulated PCs of one build, each appraised by two verifiers: the second PC has its own EK
  and AK, another clock and other counters, and another platform configuration flag in PCR 1, so other digests over PCR
  0 to 9. No value of the result that differs between the PCs is the same at both verifiers. On the old code it finds
  `boot.boot_seal.boot_aggregate`, `boot.boot_seal.replayed_pcr0_9`, `quote.clock.clock`, `quote.clock.reset_count`
  and `quote.clock.restart_count`.
- A second test looks for long hex texts and large numbers that two verifiers see the same; only the build's values are
  allowed (the kernel's line with its ostree boot checksum, digests of the build's boot files, the dbx list's source).
- The saved `latest.json` and the printed `--json` hold no clock and no counter; the printed one has no `boot_id` and no
  `received_at`, and its signature still checks. An EK certificate with a serial number in
  its subject leaves no trace in the result. The tag is one for one start and changes with a reset or a restart.
- [planted-faults.txt](planted-faults.txt): 38 of 38 planted faults caught ([tools/planted_faults.py](tools/planted_faults.py)),
  among them the six that the review planted against the first version's tests (a part of a digest, base64, the clock in
  hex, seconds or minutes, a UUID-shaped digest), which all passed those tests.
- The whole unit suite: see [suite.txt](suite.txt).

## Review

An independent reviewer (Sonnet, "review this change") read the first version, which kept the reset counter and had the
agent save its quote's clock next to the result. Eight points ([review.md](review.md), the reviewer's own tests in
[review-tests/](review-tests/)):

- **RL-1 (taken):** the agent's unsigned `quote_clock` put the clock back into the file a relying party gets. Removed;
  P-04 reads the verifier's audit record. The reviewer also named the unsigned `boot_id` next to the result, the same at
  every verifier during one start: `tgos attest --json` no longer prints it or `received_at`; `latest.json` keeps both
  for `tgos status` and the dashboard (recorded in D-184).
- **RL-2 (taken):** `platform.ek_chain` copied the EK certificate's subject and those of CA certificates the TPM supplied.
  Only the trust set's own CAs are named now.
- **RL-3 (taken):** the first tests looked for values by their shape and missed short or re-encoded ones (six faults).
  The main test is now the comparison of two PCs; the six faults are in the fault tool.
- **RL-4 (taken):** the reset counter was the strongest linker left, and the dashboard has `boot_id`. Dropped; the tag
  keeps the one use a relying party had (seeing a reset or resume), without a value that is the same at every verifier.
- **RL-5 (recorded):** what results still show that one PC has: a count of IMA entries, the words a user added to the
  kernel's line, the user's own MOK certificates, unknown modules, processes, devices and device paths where checks show
  them; listed in D-184.
- **RL-6 (recorded):** only against parties that receive results; a verifier's operator gets the whole evidence.
- **RL-7 (recorded):** `quote.tpm_firmware` stays: a relying party can refuse a TPM firmware with a known flaw.
- **RL-8 (taken):** the documents: protocol §5 (the result, and what `tgos status` and the dashboard compare) and §12,
  INV-19's gaps, the threat model's rows I and S3-resume, `TGOS-PRIV-1`, D-182's consequence, status, the attestation
  step of the physical validation, and these records.

## Not shown

- No run on a TPM or in a lab VM **[UNTESTED]**: that a real TPM's quote gives a tag that changes after a resume from
  sleep, and P-04 with an installed version that has this change.
- A relying party that read `quote.clock` or the seal's digests finds them no more. Nothing in TGOS read them but the
  dashboard's reset counter and the lab's P-04.
- The dashboard's freshness for a new result rests on the unsigned `boot_id` that root saved.
