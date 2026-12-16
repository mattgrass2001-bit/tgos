# Fuzzing of the attacker-facing code written after E-218 (E-247)

Level: **UNIT**. This ran in a cloud container with Python 3.13 on `dev` at `de9f3e1`. No TPM, VM or PC was used.

## Why

E-218 ([record](../parser-fuzz/README.md)) fuzzed every parser of attester data, the policy behind the event-log parser,
the verifier's HTTP front end and `tgos verify-result`. The threat model therefore marks "parser is the attack surface"
as mitigated at UNIT level (section 4.5). Three pieces of code that read attester data came later, and none of them was
fuzzed:

- systemd's PCR 11 log. The agent reads it (`eventlog.systemd_log.parse`) and sends it as `Evidence.pcr11_log`. The
  verifier reads it back with `Pcr11Log.from_dict`. K-11 then judges it (`policy.deployment.judge`; E-240, D-121).
- The EK rule of D-123 (`structures.check_endorsement_key`, E-246), and the ROCA test of D-118
  (`structures.rsa_key_has_roca_fingerprint`, E-236). Both run on any public area that parses.
- The `pcr11_log` field in evidence sent over HTTP.

## What was added

The new targets live in [tests/fuzzing.py](../../../tests/fuzzing.py). Each states a contract. An exception that
escapes a target is a finding, and so is a broken contract.

- **`tpm_public` (changed) and `structured-ek` (new).** Every key rule now runs on whatever parses. The EK rule must
  pass a parsed area exactly when that area is template L-1 with a 2048-bit modulus. The template is built byte by byte
  from Table 2 of the TCG EK Credential Profile 2.6 (`L1_HEAD`), not taken from `structures.py`. Both were typed from
  the same reading of that table, which was read from the PDF on 2026-12-16 (its SHA-256 is in
  [D-123](../../../docs/decisions.md#d-123)). The ROCA test must return True or False. `structured-ek` changes one byte
  of a genuine L-1 area: each field byte in turn, or the modulus's first byte.
- **`pcr11_log` (new byte target).** These are mutated systemd logs. The seeds are the genuine-shaped logs of
  `tests/test_deployment_pin.py`, with PCR 15 and NvPCR records between the PCR 11 ones, one log past the 64-record
  limit, and one log with words the reader drops. Contracts:
  - `parse` never raises and keeps its bounds.
  - What `parse` returns is accepted unchanged by `Pcr11Log.from_dict`. A log the agent read must never make the
    agent's own evidence unreadable.
  - `parse` keeps exactly the log's PCR 11 records and counts its unreadable elements. Both are counted again
    independently, so a record with `"pcr": 11.0`, `true` or `"11"` is not PCR 11.
  - K-11's rule is then judged under its contract, with PCR 11 the replay of a random prefix, the honest boot or random
    bytes.
- **`structured-pcr11` (new).** These are sequences of systemd's phase words and TGOS's deployment words. Words are
  reordered, doubled, dropped, or changed (another case, a space, a NUL, a cut). The digest is listed, unlisted,
  withdrawn, one digit away from the listed one, not fs-verity, or followed by extra text. The fuzz list names the
  withdrawn digest twice, once without the withdrawal, because a withdrawal in any entry wins. Some records are not
  plain words: another digest, no digest, or no word, and in 20 % of the TGOS records the log names one deployment
  while the TPM was extended with another's word. PCR 11 replays a random prefix. The contract (`judge_contract`) is
  written from the rule as `deployment.py`'s docstring states it, not from its code, and that includes the word's
  grammar (`PIN_WORD`). A PASS needs all of the following:
  - the shortest record prefix that replays to PCR 11 is plain words;
  - the words are exactly `enter-initrd`, a `composefs-verity` word, `leave-initrd`, then `sysinit` and `ready` or a
    prefix of them;
  - the word's digest is listed and not withdrawn;
  - there is no `tgos-emergency`.
- **`pcr11-dict` (new).** This is the field as an attester sends it. In 70 % of inputs any JSON value is changed. In
  the rest, one value is set at a bound: one record past the limit, an upper-case digest, a flag or count of another
  type, an error next to records, or an empty or over-long word. `from_dict` refuses with `ValueError` only. What it
  accepts must keep the bounds that an agent's own log keeps, and K-11's contract holds for it.
- **`http` (changed).** 30 % of the honest evidence bodies now carry a `pcr11_log` field before they are mutated, so the
  field reaches the real verifier through its HTTP handler.

[tests/test_fuzz_regression.py](../../../tests/test_fuzz_regression.py) runs these targets in every unit run, from fixed
seeds, in about 2.5 s more. It has 24 tests now; it had 20. Each new test also checks that it is not vacuous: some areas
parse as L-1 and some don't, and K-11 gives both PASS and FAIL. The planted faults below measure what the tests catch.
[campaign.py](../parser-fuzz/campaign.py) runs the new targets too.

## Results

- **Campaign:** 16,235,664 inputs and no finding ([campaign.txt](campaign.txt)). That means no exception, no broken
  contract, no 5xx, and no input slower than 1 s. The slowest was 27 ms, an HTTP request.
  - First run: the new and changed targets ran 120 s each from the seed `campaign-e247`, 10,879,672 inputs.
  - Second run, after the review: the four targets the review changed ran 120 s each from `campaign-e247b`, 5,355,992
    inputs. K-11 passed 48,052 of the 3,678,400 structured logs, and 98,306 of the single-byte EK areas parsed as L-1.
- **Planted faults:** [tools/planted_faults.py](tools/planted_faults.py) runs only the new fuzz tests. The control run
  passes, and 25 of 25 faults are caught ([planted-faults.txt](planted-faults.txt)). Twelve are the author's, and 13 are
  the reviewer's (RF-a to RF-n, see below). The author's twelve:
  - three in the EK rule: the policy is ignored, the written exponent is ignored, a short modulus is taken;
  - six in K-11's rule: a record that is not a plain word is taken, composefs without fs-verity is taken, an unlisted
    digest is taken, a withdrawn digest is taken, anything after `leave-initrd` is taken, `enter-initrd` is not needed
    first;
  - three in the log reader: a digest that is not hex is kept, an empty word is kept, one record past the limit is kept.

  The first run missed "an empty word is kept", because byte changes seldom empty a JSON string. A seed with an empty
  word and an over-long word now covers that fault.

## Review

An independent reviewer (review RF2; [report](review/REPORT.md), its fault harness [faults.py](review/faults.py) and
[diff.py](review/diff.py)) found no false pass or contract exception in the code under test. It compared `judge` with a
predicate of its own on 300,000 structured logs: 8,105 passes and 291,895 fails on both sides. All numbers in the records
matched. Its findings were about the tests:

- **RF2-1 (medium):** the tests missed a withdrawal that is checked on the first entry only, and a digest compared by 16
  digits. The fuzz list now names the withdrawn digest twice, and the generator makes a digest one digit away.
- **RF2-2 (medium):** the contract took the word's grammar from `deployment.WORD`. It now has its own (`PIN_WORD`), and
  the generator makes words with text after the mode.
- **RF2-3 (low):** a rule that ignored one byte of the exponent was caught only about once in 3,000 inputs.
  `structured-ek` changes every field byte in turn.
- **RF2-4 (low):** five bounds of the reader and of `from_dict` were not checked. The reader's PCR 11 records are now
  counted independently, and what `from_dict` accepts must keep the bounds. Targeted edits reach each bound.
- **RF2-5 (low):** `L1_HEAD` repeats the constants of `structures.py`. That is said above.

Of the reviewer's 13 planted faults, 4 were caught before these changes and all 13 after
([planted-faults.txt](planted-faults.txt)). One of them, a TGOS word that is not plain (RF-k), was missed once the
generator had changed, by chance of the random stream. 20 % of TGOS records now carry another word's digest.
- **Not planted, because no input can tell the difference (equivalent changes):**
  - dropping K-11's `tgos-emergency` test: the order checks refuse the word anywhere;
  - judging the longest replaying prefix instead of the shortest: the log does not replay to one value twice;
  - lower-casing a digest in the reader: without it, an upper-case digest is dropped, which the contract allows.

## What this does not show

- The fuzzing is mutation from fixed seeds, not coverage-guided, as in E-218.
- K-11's contract is a second reading of the same rule. It catches a change to the code that breaks the rule as written.
  It does not show that the rule is right. Whether D-115's initrd measures what the rule expects needs the lab (E-231).
- The planted faults are the ones the author and the reviewer thought of. A fault outside them can still pass the
  tests.
