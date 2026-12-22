# One identity per TPM, and the cost of a session request (KI-148, D-123, E-246)

Level: **UNIT** (a cloud container, Python 3.13). The real verifier runs; the TPM's key operations are simulated (the
repository's `SimTPM` and the third audit's simulated TPM with three certified EKs). No TPM, VM or PC was used.

## The findings

The third audit's TPM side ([part A](../../audit-2026-12-16/part-a/findings.md)) found no critical or high fault and three
smaller ones:

- **A-1 (medium): one TPM, several identities.** `subject.ek_pseudonym` is an HMAC of the EK's public key. A TPM has one
  certified EK per TCG template its maker provisioned, and the verifier took RSA and ECC EKs. The development PC's Intel
  PTT holds three ([chain](../../physical/intel-ptt-ek-chain.md), PHYSICAL), so its owner could present three unrelated
  pseudonyms, each `met` with physical trust, and evade a ban by pseudonym. The protocol said "One TPM therefore has one
  pseudonym".
- **A-2 (low): CPU per request.** The EK chain walk tried, at each of its six steps, every pool certificate named like the
  current issuer, and checked its signature first. A self-issued CA among the request's 16 `ek_chain` certificates was
  walked again at every step, and an RSA key may have a public exponent of about 3,060 bits, which made each check about
  5 ms instead of 0.04 ms in the auditor's run: 96 checks, about 0.5 s of CPU, for one 30 KB request without a TPM. (The
  review below counted the 96 checks but could not reproduce the slow exponent in its container.) A malformed challenge was
  refused only after that, and no session was created, so the per-address session limit did not apply.
- **A-3 (low): AK size.** `check_attestation_key` compared the declared keyBits with 2048. A 1024-bit modulus written as
  256 bytes with leading zeros passed. No TPM makes such a key; the check itself was wrong.

## The fix

- **A-1, [D-123](../../../docs/decisions.md#d-123):** `structures.check_endorsement_key()` accepts only the TCG EK
  Credential Profile's RSA 2048 template L-1, field by field (objectAttributes 0x000300B2, authPolicy
  PolicySecret(TPM_RH_ENDORSEMENT), nameAlg SHA-256, AES-128-CFB, no scheme, keyBits 2048, the exponent written as 0, a
  2048-bit modulus). `create_session` refuses any other EK before any other work. A TPM derives a primary key from its
  endorsement seed and the whole template, so it has one key of this template, with one certificate index (0x01C00002).
  The high-range RSA 2048 template H-1 (certificate at 0x01C00012) is refused: it sets userWithAuth (0x000300F2) and has
  PolicyB as its authPolicy (TCG EK Credential Profile 2.6, Tables 2 and 4). TGOS's agent recreates exactly the L-1 key
  (`tpm2_createek -G rsa` without `-t` uses the default L-1 template, tpm2-tools `tools/tpm2_createek.c`), and all eight
  EKs of the genuine lab vectors (VIRTUAL) are it. On the development PC's Intel PTT that key matched the maker's RSA
  certificate and gave `met` before this change (PHYSICAL, E-142 and E-146), but no EK public area of a real TPM is
  recorded, and the new check has not run on one: **[UNTESTED]** on real hardware.
- **A-2:** `create_session` checks the challenge before the EK chain. The walk skips a candidate that is already on the
  path. A TPM-supplied chain certificate whose RSA key has an exponent other than 65537 or more than 4096 bits is ignored
  with a warning (`ekcert._slow_key`); every RSA key of the 404 certificates in `data/tpm-roots` that load strictly has
  65537 and 2048 or 4096 bits (181 keys: 127 of 2048 and 54 of 4096 bits; the rest are ECC). The 21 files that load only
  leniently were not counted. The rule also drops a TPM-supplied CA certificate with a small legal exponent such as 3 or
  17; none is among the stored ones, and the stored copies are used, not the TPM's.
- **A-3:** the AK's modulus must itself be at least 2048 bits long.

## Tests

- [`tests/test_tpm_identity.py`](../../../tests/test_tpm_identity.py), 25 tests. A-1: the RSA L-1 EK gives `met`, physical
  trust and a stable pseudonym; the same TPM's ECC P-256 and P-384 EKs get no session; ten non-L-1 RSA areas are
  refused, among them the exact H-1 template and its attributes or policy alone; all recorded lab EKs pass. A-2: a malformed challenge costs no signature check; 16 self-issued CAs cost at
  most two checks each; costly keys are ignored; the stored roots pass the rule. A-3: a padded 1024-bit AK is refused.
  Against `src/` of `dev` at b67d0fe, before the fix: 21 failed, 4 passed (the controls and the H-1 constants;
  [output](tests-on-old-code.txt)).
- Changed: `tests/test_audit_verifier.py::test_tpm2_report_mode_bytes_that_nothing_checks_mint_no_new_pseudonym`. Its EK
  variants (another policy, other attributes, an explicit exponent) now get no session, instead of the same pseudonym.
- Planted faults: [tools/planted_faults.py](tools/planted_faults.py), 13 faults after a control run that passes; 13 of 13
  caught ([planted-faults.txt](planted-faults.txt)).

## Review

An independent reviewer (review RT; [report](review/REPORT.md), probes in [review/](review/)) found no critical or high
point, two medium and four low:

- **RT-1 (medium):** the reviewer, working offline from memory, thought the high-range template H-1 had the same fields
  as L-1, so a TPM certifying both would keep two pseudonyms. The TCG EK Credential Profile 2.6 says otherwise: H-1 sets
  userWithAuth and has PolicyB as its authPolicy (Table 4; L-1 is Table 2). Both are in the public area, so the
  comparison tells them apart. Tests now plant the exact H-1 area, its attributes alone and its policy alone; the D-123
  text says why H-1 is refused.
- **RT-2 (medium):** every recorded EK is VIRTUAL (swtpm). D-123, E-246 and this record now say that real hardware is
  **[UNTESTED]**, and why TGOS's agent is not affected (by construction, from the tpm2-tools source).
- **RT-3 (low):** the residual cost was given as "up to 32" checks; measured, 16 distinct CAs with one name cost 81
  (below).
- **RT-4 (low):** a comment in `structures.py` still said that an ECC EK is accepted; corrected. The ECC branch of
  `credential.make_credential` is no longer reached from the verifier; it stays for other callers.
- **RT-5 (low):** "none is known" now says that only one physical TPM has been looked at.
- **RT-6 (low):** the cost-rule figures cover only the certificates that load strictly, the rule drops small legal
  exponents, and the 5 ms figure is the auditor's; all three are said above.

## What is left

- A TPM whose maker certified no L-1 RSA EK cannot attest, and a TPM with only ECC EK certificates would be refused. No
  such TPM is known, but only one physical TPM (the development PC's Intel PTT) has been looked at (D-123, Consequences).
- The first attestation of a real TPM after this change should record the EK's template fields (not its modulus, which
  identifies the TPM) as PHYSICAL evidence.
- With exponent 65537, 16 crafted chain certificates that share one issuer name still cost 81 signature checks per
  request (the review's measurement: 0.004 s with RSA 2048 keys, up to 0.07 s with Brainpool-512).
