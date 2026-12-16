# Audit 3, part A: TPM side and protocol (`dev` at `cd9ac0a`)

Scope: `src/tgos/tpm/ekcert.py`, `quote.py`, `structures.py`, `credential.py`, `src/tgos/status/ekroca.py`,
`src/tgos/verifier/service.py`, `src/tgos/evidence.py`, `src/tgos/cli.py` (`verify-result`, `cmd_verifier`),
`data/tpm-roots/` (`index.json`, `revoked.json`) and `tools/tpm_roots.py add-crl`.

Level of everything here: **UNIT**. A cloud container (Python 3, cryptography 50.0.1), no TPM, no VM, no lab. The real
verifier code runs; only the TPM's key operations are simulated (the repository's `tests/test_ima_seal.py` `SimTPM`, and
an ECC ActivateCredential written for A-1). All certificates are made with throw-away keys.

Proof tests: `/tmp/audit3-A/proof-tests/` (a `conftest.py` that reuses `tests/conftest.py`'s K-10 fixture and the
repository's helpers). Run from the worktree:

```
cd /tmp/wt-audit3 && PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider /tmp/audit3-A/proof-tests/
```

On `cd9ac0a`: **4 failed, 4 passed in 5.49s** (the 4 that pass are the controls;
[output](proof-tests-on-cd9ac0a.txt)).

No critical or high finding. No way was found to get `met`, `met_on_virtual_tpm` or `hardware_trust: physical` for a TPM
that should not have it.

## Findings

Severity as in the first audit: critical = false `met`/`met_on_virtual_tpm`/physical; high = a check passes that should
fail, or the verifier stops for everyone; medium/low = no verdict change.

| Id | Severity | Where | What | How the test shows it | Suggested fix |
|---|---|---|---|---|---|
| A-1 | medium (no verdict change; ban evasion) | `src/tgos/verifier/service.py:644` `Verifier.ek_pseudonym`; `src/tgos/tpm/credential.py:70` (ECC EK accepted); claim in `docs/attestation-protocol.md:306` | **One TPM has one pseudonym per certified EK, not one.** The pseudonym is an HMAC of the EK's public key. A TPM has one certified EK per TCG EK template its maker provisioned, and the verifier accepts RSA and ECC EKs (D-120 keeps ECC EKs). The development PC's Intel PTT stores three EK certificates, RSA-2048 (`0x01C00002`), ECC P-256 (`0x01C0000A`) and ECC P-384 high range (`0x01C00016`), all `ok=True, trust=physical, key matches` ([E-015 record](../wt-audit3/evidence/physical/intel-ptt-ek-chain.md), PHYSICAL for the certificates). So its owner gets three unrelated `ek_pseudonym` values, each with `met` and `hardware_trust: physical`, and a ban by pseudonym (D-041, KI-65) is evaded by switching EK. The protocol document says "One TPM therefore has one pseudonym". Same class as TPM-2/VER-2 of the first audit (medium); that fix closed encodings of one key, not several keys of one TPM. | `test_identity.py::test_a1_one_tpm_has_one_ek_pseudonym_whichever_certified_ek_it_presents`: one simulated TPM with the three EK templates (RSA L-1, ECC P-256 L-2, ECC P-384 H-3), each certified under one throw-away physical anchor, an RSA AK under the presented EK, the qualified signer enforced, a sealed protected boot. All three attestations give `met`/`physical`, with 3 different pseudonyms. Controls: each EK alone gives `met`/`physical`; one EK keeps one pseudonym across sessions and AKs. | Bind identity to one EK per TPM: accept for a session (or at least for the pseudonym) only the EK whose public area is the TCG default template L-1 (RSA 2048: attributes `0x000300B2`, the standard `authPolicy`, AES-128-CFB, `nameAlg` SHA-256, exponent 0), which nearly every PC TPM has certified (the agent already fetches its certificate online when NV lacks it). If ECC EKs must stay, say in the result and the protocol document that a TPM has one pseudonym per certified EK template (up to 3 seen on one PC), and give the EK's template/kind in `subject`, so that a relying party knows a ban must cover all of them. Fix `docs/attestation-protocol.md` §5.2 and the threat-model row on linking. |
| A-2 | low (CPU only; the verifier keeps serving) | `src/tgos/verifier/service.py:704` (chain checked before the challenge, line 712); `src/tgos/tpm/ekcert.py:1085-1102` (walk) | **One unauthenticated session request costs about 500 times an honest one, and a cheap refusal comes after the work.** At each of the 6 walk steps every pool certificate named as the issuer gets a signature check before anything else. The 16 `ek_chain` certificates may all carry that name; one self-issued CA among them makes the walk visit itself again at every step until "certificate chain too long". RSA keys of up to 3,072 bits may have a public exponent of nearly 3,072 bits (OpenSSL bounds it only above 3,072), which makes a check about 5.4 ms instead of 0.04 ms. Measured: 96 checks, 0.50 s CPU for a 30 KB request (honest: 0.5 to 1 ms). With a 1-byte challenge the request is refused only after the walk, no session is created, so `MAX_SESSIONS_PER_CLIENT` never applies; only the connection limits (8 per address, 16 in all) bound it. No TPM needed. With 8 such requests in flight in-process, honest session requests stayed fast (median 0.7 ms, max 26 ms): the crypto runs outside the GIL, so this burns CPU cores rather than stopping the verifier. Not run over HTTP or on the lab's verifier unit (MemoryMax/CPU limits not checked). | `test_session_cost.py::test_a2_a_malformed_challenge_is_refused_before_any_certificate_signature_is_checked` (96 checks, 0.50 s CPU, before refusing a 1-byte challenge) and `::test_a2_one_session_request_costs_a_bounded_number_of_signature_checks` (96 checks for one request, bound 32). Control: an honest request makes at most 2 checks and gets a session. | Check every cheap field (`challenge` type and length, `ek_chain` shape) before `validate_ek_certificate`. In the walk, skip a candidate that is already on the chain (a self-issued loop), try each (child, candidate) pair once, and refuse a client-supplied candidate whose RSA key is above 4,096 bits or whose public exponent is not 65537 (or above 2^32) before verifying with it (every stored CA key uses ordinary sizes: 140 RSA-2048, 54 RSA-4096, the rest EC). Optionally a per-request budget of signature checks. |
| A-3 | low (check is wrong; no attack shown) | `src/tgos/tpm/structures.py:457` `check_attestation_key`, `:372` `parse_public` | **The "RSA AK of at least 2048 bits" rule (INV-09) reads the declared `keyBits`, not the modulus.** `parse_public` only checks that the modulus field has `keyBits/8` bytes. A 1024-bit modulus written as 256 bytes with leading zeros is accepted as a 2048-bit AK by `create_session` and `verify_quote`. No TPM makes such a key, and the AK must be loaded in the TPM for credential activation; the one way to load an owner-chosen key, `TPM2_LoadExternal` of a public-only area, cannot be authorised for `TPM2_ActivateCredential` in the TPM reference code (from memory, not run: THEORETICAL). So this is a wrong check without a shown attack. | `test_ak_size.py::test_a3_a_1024_bit_ak_padded_to_256_bytes_is_refused`: `check_attestation_key` returns no problem for a key whose `public_key().key_size` is 1024. Control: a real 2048-bit AK is accepted. | Compare `public_key().key_size` (or `int.from_bytes(modulus).bit_length()`) with 2048, and refuse a modulus whose top byte is zero (TPM moduli always have the top bit set). |

## Not confirmed (plausible, not reproduced or not reachable)

- **Revocation of non-strict anchors.** `TrustStore.add_file` checks the revocation list only for anchors that
  `cryptography` parses; a non-strict anchor (`_lenient_anchor`, 14 of them, e.g. Intel's On-Die root) is never checked.
  No entry of `revoked.json` names one today, and INV-08 says "a strict anchor that it names is not used", so this is
  documented, not a fault. Worth one line in KI-145.
- **An expired CA whose key leaks later.** D-043 accepts an intermediate that expired after it issued the certificate
  below it. Makers drop expired certificates from their CRLs, so `revoked.json` cannot cover a key that leaks after
  expiry; whoever has it signs a back-dated EK certificate and gets a warning only. Accepted risk of D-043, THEORETICAL.
- **DICE layers under Intel's anchors (D-105) and a CA with neither EKU nor DICE evidence.** Accepted and documented; no
  way for a PC owner to run their own CSME layer was found.
- **Microsoft TPM Root CA 2014 as a physical anchor.** If Microsoft's EK certificate service ever certified keys that
  are not a TPM's EK, or certified virtual TPMs under this root, they would be classed physical. Nothing stored shows
  it; not checked against Microsoft's service (THEORETICAL).
- **ECC EK and TPM-Fail.** D-120 keeps ECC EKs because credential activation is ECDH, not ECDSA. Whether the ECDH of
  the TPMs affected by TPM-Fail leaks the EK through timing was not checked (THEORETICAL).
- **Memory held by open sessions.** A session keeps its `EKCertResult`, whose `chain` and problem strings can reach about
  100 to 200 KB with 16 KiB names and thousands of unknown critical extension OIDs; 1,024 sessions (16 addresses) would
  hold about 100 to 200 MB. Estimated from the code, not measured.

## Checked and sound (attacks tried that failed)

- **Credential binding (INV-09).** The same `PublicArea` is used for the certificate key match (`_same_key`),
  MakeCredential and the pseudonym; the AK name is `nameAlg || H(TPMT_PUBLIC)` of the bytes the TPM must have loaded.
  The EK's `nameAlg`, symmetric bits and point encoding are attacker-chosen but only make the real TPM fail to activate.
  6,000 random mutations of a valid session request (EK, AK, certificate) raised nothing outside
  `VerifierError/ValueError/KeyError/TypeError` (no HTTP 500).
- **TPM structure parsing.** No differential between `parse_public` and the TPM's unmarshalling found for sym def,
  RSA/ECC schemes, KDF, TPM2B detection (a bare TPMT_PUBLIC cannot look size-prefixed); attribute bits match Part 2.
  `parse_attest`'s optional TPM2B wrapper is stripped before the signature check, so the signature covers exactly what
  is parsed. PCR selections: banks, sizes and repeats bounded as in the first audit's fix.
- **Quote checks.** Magic, type, fixed scheme and hash, SHA-256 or stronger, nonce, qualified signer (enforce), usable
  bank, required PCRs, digest-size of every PCR value; `_admit` runs them before `_consume`, which re-checks under the
  lock (two concurrent appraisals of one session: one wins). `derive_nonce` has fixed-length fields, no ambiguity.
- **Replay values.** `tcg.EventLog.replay` returns PCR 0 to 23 always, so `REQUIRED_BOUND_PCRS` never fall back to the
  attester's value; the D-107 retry keeps the replay for every policy PCR and MB-1 still fails (counted). PCR 11 for
  K-11 is used only when the verified quote's digest binds it.
- **Chain walk (INV-08).** Trust comes only from the final anchor; a lenient intermediate ends the walk at the anchor
  that verified it; anchor validity checked; EKU chaining, path length, keyCertSign, validity and unknown critical
  extensions checked for strict, TPM-supplied and pinned non-strict CAs; the Intel 2.23.133.8.12 rule and the DICE rule
  are judged against the final anchor, also through a lenient intermediate. swtpm defaults force `virtual`.
- **ROCA (D-118).** The fingerprint test equals the detector's moduli test; it is applied to the EK (with or without a
  certificate) and to the AK in `create_session` and `verify_quote`. None of the 54 anchors, 364 strict and 7 pinned
  non-strict intermediates has a ROCA key (140 RSA-2048, 54 RSA-4096, 231 EC). `ekroca.py` is display only and never
  raises.
- **Revocation (D-119).** The leaf, every strict candidate (stored or from the TPM), every pinned non-strict candidate
  and every strict anchor are checked; a revoked candidate gives way to a renewed copy under the same key; matching needs
  the serial and the issuer key's signature, so re-encoding a name or serial cannot dodge it (both are signed); a list
  that cannot be read refuses every EK; the list is read before the anchors of `--trust-physical-dir`. `add-crl` verifies
  the CRL with a stored key, refuses delta, indirect and partial CRLs, and replaces entries per (key, URL).
- **ECC AK refusal (D-120)** in both `create_session` and `verify_quote`.
- **Signed result and `verify-result`.** Canonical JSON with strict parsing (duplicate keys, non-finite numbers,
  surrogates refused), one base64 spelling, the pinned key compared before verifying, lifetime checked; a re-encoded
  file (`A` for `A`, `-0` for `0`) canonicalises to the same bytes and shows the same values, so no second reading
  of a signed result was found. Exit 0 of `verify-result` means "valid and current", not `met`, as documented; it prints
  the signed verdict.
- **GIL.** The expensive signature checks of A-2 run outside the GIL: honest session requests kept their latency.
