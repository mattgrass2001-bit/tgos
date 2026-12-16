# E-238: the verifier accepts only RSA attestation keys (TPM-Fail)

Level: UNIT, in a cloud container, 2026-12-16. Decision: [D-120](../../../docs/decisions.md#d-120).

## The gap

TPM-Fail (Moghimi, Sunar, Eisenbarth, Heninger, USENIX Security 2020, <https://tpm.fail/>): the ECDSA and ECSchnorr
signing of Intel's firmware TPM (CVE-2019-11090) and of an STMicroelectronics TPM chip (ST33, CVE-2019-16863) takes a
time that depends on the secret nonce, and the authors recovered the private key from the timings (Intel's fTPM: 4 to 20
minutes by a local program, as they report). `check_attestation_key` accepted an elliptic-curve AK with a fixed ECDSA
scheme. On such a TPM a cheat could make an ECDSA AK, let the verifier bind it to the EK by credential activation, recover
its private key and then sign quotes of any PCR values. TGOS has no source that maps the firmware version a TPM reports
to the fix ([D-048](../../../docs/decisions.md#d-048) (6), [KI-71](../../../docs/known-issues.md)).

## The change

- `src/tgos/tpm/structures.py` `check_attestation_key`: an AK that is not RSA is refused (`ECC_AK_PROBLEM`, which names
  TPM-Fail and D-120); the fixed scheme must be RSASSA or RSAPSS. The RSA length check sits in the branch after the type
  check.
- Nothing else: `create_session` and `verify_quote` already call `check_attestation_key`, and `_admit` requires the
  evidence's AK to be the session's. The ECDSA branch of `quote.verify_signature` is no longer reached by `verify_quote`.

## Checks

- `tests/test_ak_ecc_refused.py`: 13 tests. A simulated TPM (`test_ima_seal.SimTPM`) with an ECDSA P-256 AK: its quote's
  signature verifies, `verify_quote` refuses it, and the real `Verifier` refuses the session. ECC AKs with ECSchnorr,
  ECDAA or no fixed scheme are refused too. Controls: RSASSA and RSAPSS AKs pass; RSA AKs with no, RSAES or OAEP scheme
  and a 1024-bit RSA AK are still refused; every stored vector's AK is RSA and passes; the RSA simulated TPM still opens
  a session.
- On the code before (`96148a5`): 6 fail, 7 controls pass ([output](tests-on-old-code.txt)).
- Planted faults: 7 of 7 caught ([output](planted-faults.txt), [runner](tools/planted_faults.py)).
- The 10 AK public areas stored in the repository (vectors and lab evidence) are all RSA and pass the new check.
- Whole suite, link check and privacy scan: see the pull request.

## Independent review (Sonnet)

No bypass found: every consumer of an AK goes through `check_attestation_key`, and the evidence step must carry the
session's AK. Findings and what was done:

- **RV38-1 (medium, records):** `docs/attestation-protocol.md` still listed ECDSA; D-120 and E-238 were not written yet.
  **Done:** protocol §3.2, INV-09, the threat model's TPM-Fail row, KI-71, D-048 (6), D-120, E-238.
  `research/R4-tpm-measured-boot.md` and old review probes stay as history.
- **RV38-2 (low):** no test for an RSA AK without RSASSA or RSAPSS. **Done:** controls for no scheme, RSAES and OAEP.
- **RV38-3 (low):** no test that evidence with another AK is refused. **Not added:** `_admit` compares the AK bytes, and
  a session for an ECC AK is never created.
- **RV38-4 (low, wording):** "the verifier cannot tell a fixed TPM" was too strong (the quote carries the TPM's own
  firmware version). **Changed** to "TGOS has no source that maps a TPM's reported firmware version to the fix"; the
  timings are given as the authors report them; ECSchnorr is named.
- **RV38-5 (note):** an ECC EK stays accepted: credential activation with it is ECDH, not a signature. Recorded in D-120.
- **RV38-6 (note):** an ECC AK gets an error at session start, like the other AK refusals. Recorded in D-120.

## Not shown

No real TPM with an elliptic-curve AK was used, and no timing attack was tried.
