# The verifier refuses a TPM key with ROCA's weakness (E-236)

**Level: UNIT.** A simulated TPM with real RSA keys of ROCA's form went through the real verifier. No real Infineon TPM
with such a key was read.

## Why

A remote verdict rests on two TPM keys. Credential activation shows that the answer came from whoever holds the
endorsement key's (EK's) private key, and the quote's signature shows that it came from whoever holds the attestation
key's (AK's). Infineon's RSA library made keys whose private key can be computed from the public key (ROCA,
CVE-2017-15361; [the authors' page](https://crocs.fi.muni.cz/public/papers/rsa_ccs17): 140.8 CPU years for a 2048-bit
key, $20,000 to $40,000 on rented machines in 2017). With such a key, software without the TPM can answer the verifier.

`tgos status` warned about such an EK certificate since [D-048](../../../docs/decisions.md#d-048), which proposed the
refusal for the EK checks. The verifier accepted the key: before this change a simulated TPM with a ROCA-form EK got
`met_on_virtual_tpm` on the sealed protected boot of `tests/test_ima_seal.py`
([tests-on-old-code.txt](tests-on-old-code.txt)).

## What changed

- `src/tgos/tpm/structures.py` holds the fingerprint test once: the moduli test of the authors' detector
  (github.com/crocs-muni/roca, `roca/detect.py`, `has_fingerprint_moduli`; 38 primes from 3 to 167, the subgroup that
  65537 generates). `src/tgos/status/ekroca.py` uses it instead of its own copy; its masks still equal the detector's
  constants (`tests/test_firmware_flaws.py`).
- `src/tgos/tpm/ekcert.py`: an RSA EK whose modulus has the fingerprint is a problem of the EK certificate check. The
  TPM's own EK public area is tested, since credential activation encrypts to it. The TPM is then `untrusted`, TPM-1
  fails and the verdict is `not_met`.
- `src/tgos/tpm/structures.py` `check_attestation_key`: an RSA AK with the fingerprint is refused, so the verifier
  refuses the session (and `verify_quote` refuses the quote).
- `src/tgos/verifier/service.py`: a verifier that allows a missing EK certificate still names the weak EK.
- Every maker's key is tested; ECC keys are not affected and not tested. Why: [D-118](../../../docs/decisions.md#d-118).

## Results

- `tests/test_ek_roca_verifier.py`, 17 tests. The keys are real RSA keys: two probable primes of the form
  k*M + (65537^a mod M), with CRT parameters, so the simulated TPM decrypts and signs with them. On the old code 13 fail
  and the 4 controls pass (an ordinary RSA EK is trusted, an ECC EK is not tested, an ordinary AK is accepted, the
  simulated TPM reaches `met_on_virtual_tpm`). All 17 pass on the new code.
- Planted faults: 11 of 11 caught ([planted-faults.txt](planted-faults.txt), [tool](tools/planted_faults.py)), among
  them the EK or AK not tested, a warning instead of a problem, the certificate's key tested instead of the TPM's EK, a
  prime dropped, a wrong generator, the modulus read in the wrong byte order, ECC coordinates read as a modulus.
- The whole unit test suite passes (see the pull request's CI).

## Independent review

A reviewer who did not write the change (Sonnet) found no blocker and no way around the checks: the EK that credential
activation uses is the one tested, `parse_public` refuses a modulus whose length differs from its stated size, every
exception in the EK check ends in `untrusted`, and the evidence must carry the session's own EK and AK. It confirmed the
masks equal the detector's constants. What was fixed:

1. `docs/status.md` still said that ROCA is shown only and never part of the verdict. The row now points to the
   verifier's refusal, and a new row describes it.
2. KI-71 and D-118 said more than was shown. Both now say UNIT and that no real Infineon TPM was read; D-118 names the
   honest TPM that the test refuses by chance (about one in 240 million keys).
3. With a missing EK certificate allowed (development use), the weak EK was not named. It is now, with a test.
4. The AK test now also checks that no session was kept.

## Limits

- Only keys with ROCA's fingerprint are refused. Other weak TPM keys (TPM-Fail, faulTPM) are not detectable from the key.
- Whether Infineon's firmware update replaces a factory EK and its certificate was not checked.
