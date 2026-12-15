# Independent review of the fuzz harness (E-218)

Scratch scripts: seedcheck.py, http_probe.py and ima_met.py are kept next to this report (paths made relative to the repository root; dist.py and runner.py were throwaway). No repo file was changed.

## Findings

**RF-1 (high for the claim): the "changed IMA list is never met" oracle is false on correct code.**
`_bound_parts_changed` / the docstring ("evidence whose ... IMA list was changed is never met") assume every byte of the
IMA list is bound by the quote. PCR 10 only binds the SHA-1 template digests and the template data. The template NAME is
not bound, and `ima.parse` accepts unknown template names (only known ones get a field-count check, ima.py ~l.215).
Evidence: `python3 ima_met.py`, which sends 400 byte-mutated copies of the genuine ima.bin to a live
verifier, gives `MET 372` and `MET 383`. The mutated entries carried the names `b'i\x00\x00\x00\x02g'` and
`b'im\x00\x00\x00\x02'` instead of `ima-ng`, and the verdict was `met_on_virtual_tpm`. With seed 5, 1 of 120 IMA
mutations is met (http_probe.py). In t_http that is an AssertionError, so a longer campaign or another seed reports a
false "finding", and the fixed seed passes only by luck (5 `met` outcomes, all with unchanged bound parts).
Today the policy reads IMA only for the PCR 10 replay and the boot_aggregate seal, so there is no verdict impact. But
the sentence in the claim and in the docstring is untrue, and a future check that reads file measurements would inherit
the gap.
Fix: reword the contract to "the quote message, the quote signature, or any IMA field the quote binds (pcr, template
digest, template data)". Compare parsed entries `(pcr, digest, hash_input)` instead of raw base64. Separately, consider
making `ima.parse` refuse unknown template names, or record a known issue that the name is unbound.

**RF-2 (medium): two of the planted-fault catches (F2, F8) depend on the seed.** I ran the whole target set for 5 other seeds
(a to e) against each faulty copy (seedcheck.py). The value is the input number of the first failure; a missing target
means it never failed.
- F2 (event log bounds check and struct.error net): caught for seeds a (eventlog #178) and d (#668), and missed for seeds b, c and e.
- F8 (AK signature unchecked): missed for seed c. For the others it is caught only by `http`, at input 4 to 29 of 150.
- F4 (IMA bounds) is caught within 3 inputs; F5 and F10 are fine.
- F1, F3, F6, F7 were caught for all 5 seeds.
So "caught 9 of 9" holds for the fixed seeds only. The headline claim should say so, or the tests should be made robust.
Fix: for F2 add a deterministic boundary test (truncate each genuine log at every offset in the header and the first few
records, plus a field set to 0xFFFFFFFF). For F8 add a direct test: flip one byte of the quote signature, expect 400.
Raise HTTP_REQUESTS or make the signature byte-flip path a fixed share of the requests.

**RF-3 (medium): some byte-level targets barely get past the first check.** Distributions at the fixed seeds:
`ima` parsed 28 of 3000, `variable_data` parsed 2 of 3000, `signature_lists` 228 of 3000. The assertion for these is
only `parsed > 0` (written as `sum > sum(refused)`), so it passes with 2 parsed inputs. `structured_ima` and
`structured_siglists` compensate for ima and signature_lists, but nothing structure-aware exists for `parse_variable_data`.
`http` has only 5 `met_on_virtual_tpm` outcomes in 150 and none with a changed bound part (the met oracle never saw a
true positive), and 42 of 150 are session requests that are almost always 400.
Fix: assert minimum parsed ratios per target (for example `parsed >= 5 %` for the structured ones), add a
structured variable_data mutator, and add a positive control: feed the oracle one known-bad pair and show it fires.

**RF-4 (low): determinism is claimed but not exact.** `SimTPM` generates fresh RSA keys and certificates on every run,
so the EK certificate, AK and quote bytes differ per run. The module docstring says each run is "reproducible from its
seed", and the failure message names only the seed. Across 3 runs the outcome counts were identical, because key sizes
and DER lengths are fixed, but a rare key-dependent byte (a leading zero in a signature, a serial) can change a
mutation's effect. Fix: say "reproducible given the same keys", or save the keys, or use a fixed key fixture. Also
`tempfile.mkdtemp(prefix="tgos-fuzz-ek-")` and the LiveVerifier's `mkdtemp` in campaign.py are never removed
(/tmp leak; use `tmp_path_factory` or `atexit` cleanup).

**RF-5 (low): F9 "masked" is correct for the current code.** I read `Evidence.from_dict`, `_field`, `_bytes` and
`strict_b64decode`. Every type confusion becomes a ValueError: `_field` checks the type; `int(k)` and `bytes.fromhex(v)`
are wrapped by `except (TypeError, ValueError)` and re-raised as ValueError; `strict_b64decode` raises
`binascii.Error` or a ValueError (a non-ASCII str gives UnicodeEncodeError, a ValueError subclass). Nothing raises
TypeError or KeyError. The wording "no input reaches" is a proof by reading, not by fuzz: say that. The test will go
red if someone later lets a TypeError out of `from_dict`, which is the point of keeping the clause.

**RF-6 (low): dangling reference.** The docstring of tests/test_fuzz_regression.py cites
`evidence/fixes/parser-fuzz/planted-faults.txt`. Only planted-faults.py exists. Commit it or fix the reference. Also, the claim says "no slow input": campaign.py prints only the slowest
input and nothing asserts a time bound, so "no slow input" has no oracle (the 60 s HTTP timeout is the only limit).
Add a per-input limit, for example 2 s for the byte targets, flagged as a finding.

**RF-7 (low):** `fuzzing.py` imports test modules (`test_verdict_r4`, `test_ima_seal`) as a library; a rename breaks the campaign.

## Checked and fine
- 14 passed in 5.1 s; outcome counts identical in 3 runs.
- No time, git, subprocess or network use in tests/fuzzing.py or the test file (only loopback on port 0). Module caches
  (`_EK`, `_LOGS`, `_IMA_LOGS`) are filled once and not mutated afterwards. The module-scope `live` fixture is shared by
  two tests; each uses its own fresh sessions, and the limits are raised, so there is no order dependence found.
- `ima_contract`: the serialise-back check and the SHA-1 check are correct for violations (zero digest skipped) and
  legacy entries (it hashes `hash_input`, as the parser does). No false positive in the roughly 25 000 inputs I ran.
- The EK last-resort-net check matches the real message (`"EK certificate could not be checked: ..."`, ekcert.py:912).
- Privacy scan with the CLAUDE.md regex over tests/fuzzing.py, tests/test_fuzz_regression.py and evidence/fixes/parser-fuzz/*:
  no matches. The EK data are simulated (`tgos test EK CA`), and the seeds are the existing lab vectors.
- planted-faults.py: each edit text is checked unique; the control run F0 passes.
