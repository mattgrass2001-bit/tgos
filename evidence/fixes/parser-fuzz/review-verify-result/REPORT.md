# Review: fuzzing of `tgos verify-result`

No repo files changed. Probes are in /tmp/vr-review/probe.py and plant.sh.

## Findings

RF-1 (medium) `verify-result` skips an empty expectation and still exits 0.
- cli.py tests `if want_challenge` / `if want and ...` for truthiness.
- Probe: `--challenge ""`, `--expect-ak-name ""` and `--expect-ek-pseudonym ""` each exit 0 on the genuine result.
- A relying-party script that runs `--expect-ek-pseudonym "$X"` with `$X` empty gets an unchecked "valid".
- The summary line omits the skipped check, but the exit code does not warn.
- Fix: compare with `is not None`, so an empty value is a mismatch or a usage error (exit 2).
  Add a fixed case to the new test.

RF-2 (medium) The expectation and lifetime checks are not exercised by the new tests.
- Reason: with the key pinned, any change to the signed part fails the signature first.
- So the oracle never reaches the `expired`, `invalid`, challenge, AK or EK branches.
- Planted in my copy (new tests = `-k result`):
  - G1: `if lifetime == "expired"` replaced with `if False`. New tests pass (3/3). 385 tests in 8 other files that mention "expired" also pass. I did not run the whole suite.
  - G2: `elif lifetime != "valid"` replaced with `elif False`. New tests pass.
  - G3: challenge check removed. New tests pass. Caught elsewhere by `test_protocol_hardening::test_verify_result_checks_challenge_ak_name_and_ek_pseudonym`.
  - G4: AK/EK check removed. New tests pass. Caught by the same test in `test_protocol_hardening.py`.
  - G5: upper lifetime bound removed. New tests pass.
  - G6: exit 5 changed to exit 0 when no key is pinned. New tests pass (contract says "key pinned", so out of scope). I did not check other tests.
- Fix: the fuzz module holds the real signer (`live.service`). Add a fixed case that signs a result with `issued_at` 700 s ago, one with `expires_at` missing, and one with a lifetime over the maximum, using the genuine key. Each must exit 1.
  Add a mismatch case per expectation (wrong challenge, ak, ek) and a no-key case (exit 5).
  Also mutate the expectation arguments in `t_verify_result` (case, whitespace, wrong value). Exit 0 is allowed only if they equal the genuine ones, case-insensitively for ak and ek.
  The unit test for expiry could instead be in the existing file, but G1 shows none exists.

RF-3 (low) The oracle checks only `canonical(result)`, `signature` and `verifier_public_key`. Everything else is accepted without being flagged.
- Probes, all exit 0: extra top-level keys, `signature_alg:"none"`, a missing `signature_alg`, a UTF-8 BOM, UTF-16 bytes, trailing whitespace, re-indented JSON, `"result"` as the key.
- All are consistent with the contract: the unsigned fields are ignored by the code.
- The BOM and UTF-16 acceptance comes from `json.loads(bytes)`. This is harmless because the signed bytes are re-canonicalised.
- The docstring should say that unsigned fields are not covered. The oracle would not notice if verify-result began to trust one.
- Trailing garbage gives exit 2. A key with a leading space gives exit 1.

RF-4 (low) Mutation power is skewed toward the signature. The 600 mutations give only exit 1 or 2, apart from the genuine and whitespace-equivalent ones.
- The 15 % re-sign branch fails on the key comparison. The equal-key / bad-signature case is covered only by the F11 fixed case.
- Fix: also re-sign with the genuine key after a mutation. That is possible because `live.service` signs. Such a result must be accepted only if the expectations and lifetime still hold, and the oracle needs a matching verdict check. This closes RF-2 too.

RF-5 (low, no action) The duplicate-key fixed cases are not vacuous.
- `forged_first` puts the forged result first and the genuine one last. A last-wins reader (F13) accepts the genuine result and the command exits 0, not 2. A first-wins reader would see the forgery.
- `forged_last` gives exit 1, not 2, under F13. The `== 2` assertion pins the strictness anyway.
- The base64 spellings are the 15 other values of the 4 free low bits of the 86th character. All decode to the same 64 bytes with `b64decode(validate=True)`. F14 is caught only by this test, which is fine.

## Checked and fine

- Timing:
  - The whole module takes 8.7 s (19 tests). The new tests take about 1 s after the fixture.
  - The 600 s expiry cannot be reached mid-module. The result is created once at the first use.
  - A fixed-seed mutation cannot produce a different expiry, because that would break the signature.
- Environment:
  - `/etc/tgos/attestation.conf` is read only when `--public-key` is absent. Every call passes it, or `args=[]` is never used.
  - An empty `--public-key ""` falls back to the conf, or exit 5 here. That is safe.
  - On a real TGOS PC no new test depends on the conf being absent.
- Temp files: `TemporaryDirectory` is cleaned at garbage collection. `ATTACKER_KEY` is a deterministic cached key. No flakiness found.
- False positives:
  - The oracle's own `json.loads` hook compares decoded keys, as strict does.
  - Float spellings such as `1e2` that re-canonicalise the same are accepted by both.
- Faults G7 (embedded key compare dropped) was caught by both new tests. G8 (NaN), G9 (surrogates), G10 (b64 `validate=False`), G11 (non-finite floats) and G12 (canonical `sort_keys` off) are equivalent mutants or unsigned-field only. I checked only that the new tests do not fail. I did not look for a separate test that covers them.
- Privacy: the diff scan pattern from CLAUDE.md found nothing. planted-faults.txt holds only test names.
