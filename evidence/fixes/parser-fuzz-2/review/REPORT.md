# Review of b9cf60e (E-247, fuzzing of code added after E-218)

Reviewer probes: /tmp/fuzz2-review/faults.py (fault harness), diff.py (judge versus an independent predicate), e/run.py (larger run of t_tpm_public on a faulted copy).

## Findings

| id | severity | finding |
|---|---|---|
| RF2-1 | medium | The new unit tests miss K-11 faults that are false passes. In a copy, `named[:1]` in the withdrawn test (a withdrawn digest is taken when a second, non-withdrawn entry has the same digest, contradicting "a withdrawal in any list wins") is MISSED. A 16-character-prefix comparison of the digest (an unlisted deployment is taken) is MISSED. Cause: PCR11_REFERENCE has two entries with distinct digests, and the digest variants the generators use (CFS, OTHER_CFS, WITHDRAWN_CFS, zeros, upper-case) share no prefix. The README's "unlisted / withdrawn caught" holds only for the two coarse planted faults. |
| RF2-2 | medium | `judge_contract` is not fully independent of deployment.py: it calls `dp.WORD` for the word grammar. A fault in the regex (`composefs-verity\S*:cfs-sha256:`, so a word with extra text in the mode field matches) is MISSED. The README says the contract is "written from the docstring, not from its code"; this part is shared. |
| RF2-3 | low | The EK oracle is sound, but the unit test is weak against a one-byte fault. With check_endorsement_key comparing only `raw[52:55]` (the last exponent byte ignored), the regression run (1500 and 3000 inputs) is MISSED. Over 300,000 inputs the oracle fires 90 times (about 3e-4 per input), so a single unit run has a ~60% chance of missing it. The campaign (6.3M inputs) would catch it. The README gives no sensitivity figure. |
| RF2-4 | low | from_dict and parse are checked only for "ValueError only" and round trip. These faults are all MISSED: record limit 65 instead of 64 in from_dict; bool accepted for unreadable_records; an error together with records accepted; upper-case hex digest accepted; float `11.0` taken as PCR 11 in parse. The README lists "no input can tell the difference" only for three other changes, so these are plain gaps in the contract, not equivalents. Verdict impact: none shown (K-11 re-checks the digest and words itself). |
| RF2-5 | low | `L1_HEAD` repeats the same constants as structures.py (same values typed again). It is independent in form (built with struct.pack, compared against `pub.raw`), but a wrong reading of the profile would be in both. The "Table 2 of EK Credential Profile 2.6" citation cannot be checked offline. |
| RF2-6 | info | No false pass, no contract exception, no wrong accept or reject found in the code under test (see Q1). The numbers in README, E-247 and the threat model match campaign.txt and planted-faults.txt. |

## Q1 judge_contract

Correct for what it covers. I wrote a separate predicate (pred in diff.py: shortest replaying prefix, strict UTF-8 plain test, exact words, composefs-verity regex, digest equal to the one listed digest). Over 300,000 `structured_pcr11` inputs: judge ok and predicate true 8,105; both false 291,895; no disagreement, and the contract never raised.
Edge cases run by hand through judge and judge_contract: a lone-surrogate word with a matching surrogatepass digest (judge: fail, because strict encode fails; contract is only called on a PASS, so it is not reached), a None word inside the prefix (fail), bound == 0 with PCR 11 zero (fail, "PCR 11 is empty"). None raised. In the contract `words[1]` is read only when `bound >= 3`, and the slice `[:bound - 3]` is reached only after `bound is not None`. So it cannot raise on inputs the generators make. The contract is one-sided: it checks passes only, so a wrong FAIL (a false reject) is never reported. That is acceptable for a security check, but the README's "judged by its rule" could say so. Left unchecked: withdrawal-wins across duplicate entries (RF2-1), the regex grammar (RF2-2). Not in the rule's docstring and not checked: `incomplete` and `truncated` flags (judge ignores them too).

## Q2 L1_HEAD

Exactly the template, 58 bytes: type 0001, nameAlg 000B, attributes 000300B2, authPolicy size 0020 plus 837197674484B3F81A90CC8D46A5D724FD52D76E06520B64F2A1DA1B331469AA, symmetric 0006/0080/0043, scheme 0010, keyBits 0800, exponent 00000000, unique size 0100. Equal byte for byte to the structures.py constants (EK_L1_POLICY, EK_L1_ATTRIBUTES = 0x300B2). `parse_public` strips the TPM2B wrapper (`data = outer.tpm2b()`) and stores the bare TPMT_PUBLIC in `.raw`, and `expect_end` forbids trailing bytes. So the oracle compares the same bytes for wrapped and bare input. `modulus[0] & 0x80` with a 256-byte modulus is the same as bit_length == 2048. The oracle is sound. The profile table itself could not be checked (RF2-5).

## Q3 Regression tests

`pytest tests/test_fuzz_regression.py`: 24 passed in 9.4 s (20 passed in 8.1 s on HEAD~1, so "about 2 s more" is right).
My faults (copy of the tree, fuzz file only):
- CAUGHT: after-leave words in any order (RF-d); EK sym_mode ignored (RF-f); plain check skipped for TGOS words (RF-k); parse keeps a 513-character word (RF-n).
- MISSED: RF2-1 (two faults), RF2-2, RF2-3, RF2-4 (five faults).
So the tests are non-vacuous (they catch 4 of 4 faults aimed at the structure of the rule and the reader's bounds), but not sensitive to single-value or duplicate-entry faults.

## Q4 Claims

All numbers match: inputs sum to 10,879,672; 5 targets x 120 s = 10 minutes; K-11 98,585 of 3,666,668; 754,037 L-1; slowest 26.8 ms; 12 of 12 caught, with the control passing; 24 versus 20 tests. Overclaims: (a) "12 of 12 planted faults caught" is true but the set is chosen by the author and misses the classes in RF2-1 to RF2-4; the threat-model row's `[MITIGATED]` rests on it. (b) "Each new test also checks that it is not vacuous" is true for counts of passes and parses, not for fault sensitivity. (c) "written from the docstring, not from its code" is not wholly true (RF2-2). (d) The README states the limit "a second reading of the same rule", which is honest.

Suggested fixes (not applied): add a list with two entries of the same digest, one withdrawn; add a digest that shares a long prefix with CFS; compute the regex in the contract; add the single-byte exponent areas as fixed seeds for the EK test.
