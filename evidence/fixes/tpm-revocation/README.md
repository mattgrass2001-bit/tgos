# E-237: the verifier refuses TPM certificates that their makers revoked

UNIT, in a cloud container, 2026-12-16. Decision: [D-119](../../../docs/decisions.md#d-119). Gaps:
[KI-145](../../../docs/known-issues.md).

## The gap

The verifier checked no revocation. The stated defence against a TPM CA whose key leaked was to take the CA out of
`data/tpm-roots` (D-043, threat model 4.2). That does not stop a TPM that sends a copy of the CA in its own chain (the
NV indices `0x01C00100` onwards): the anchor above it still issues it. `tests/test_tpm_revocation.py::
test_a_revoked_ca_the_tpm_sends_is_refused_too` shows both halves: without a list, the removed CA sent by the TPM gives
`ok=True, trust=physical`.

## What the makers' CRLs say (2026-12-16)

122 CRLs were fetched ([raw files, addresses](../../fetched/tpm-crls-2026-12-16/README.md)) and 119 stored:

| Issuer | CRLs | Entries | Stored certificates hit |
|---|---|---|---|
| Microsoft TPM Root Certificate Authority 2014 | 1 | 178 (120 `cessation_of_operation` in 2024, 58 `superseded` in 2017 and 2026) | none: the 7 stored `Microsoft TPM Endorsement Key Service` CAs are not on it |
| Nationz TPM Root CA | 1 | 3 (2022-05-04, no reason) | `EkMfrCA001.crt`, `EkMfrCA002.crt`, `EkMfrCA003.crt` (serials `0x1000` to `0x1002`) |
| Infineon OPTIGA ECC Root CA | 1 | 1 (`superseded`, 2017) | none |
| 116 other CRLs (Infineon, Intel, AMD, Microsoft Pluton, ST, NSING, Nations) | 116 | 0 | none |

The three Nationz CAs were re-issued on the same day under the same keys (`EkMfrCA00n_2.crt`, serials `0x1003` to `0x1005`,
valid to 2042; the first ones carried a certificate policy and ran to 2037). The keys were not revoked, only the first
certificates. The chain walk uses the renewed copy, so no real path changes.

None of the 85 CRLs of issuing CAs revokes an EK certificate. Several CRLs were past their next update when fetched
(Nationz: 2023; NSING and Nations: 2024).

## What changed

- `src/tgos/tpm/ekcert.py`:
  - `Revocations` reads `revoked.json` (format `tgos-tpm-revocations/1`, at most 4 MiB). Any defect becomes a problem
    on every EK certificate.
  - `TrustStore.add_dir` loads the list of the trust set that covers the directory (next to `index.json`).
  - `TrustStore.revoked` checks the EK certificate, every candidate issuer (strict, TPM-sent, pinned non-strict) and
    every strict anchor (`dropped_anchors`).
  - An entry hits a certificate when it has the certificate's serial number, its key verifies the certificate's
    signature, and its issuer name (when it has one) is the certificate's issuer, as DER or as text.
  - `LenientIntermediate.serial` is read from the signed TBS.
  - Every pinned non-strict copy that issues a certificate is a candidate.
- `src/tgos/cli.py`: the verifier says at start whether it has a list, how many entries it holds, and which anchors it
  does not use.
- `tools/tpm_roots.py add-crl`: see [data/tpm-roots/README.md](../../../data/tpm-roots/README.md).
- `data/tpm-roots/revoked.json`: the list, rebuilt byte for byte by a test from the fetched files.

## Checks

- `tests/test_tpm_revocation.py`: 38 tests, throw-away keys for the behaviour, the real list for the stored data.
- On the code before (`src/` and `tools/` of `c5b2f4d`): 34 fail, 4 controls pass
  ([output](tests-on-old-code.txt)).
- Planted faults: 28 of 28 caught ([output](planted-faults.txt), [runner](tools/planted_faults.py)).
- Whole suite, link check and privacy scan: see the pull request.

## Independent review (Sonnet, read the code of `81e8f02`)

No way to get a false `ok=True` for a revoked certificate was found. Findings and what was done:

- **RV37-1 (medium):** entries matched by key and serial only. AMD keeps CAs of two names under one key, each with its
  own serials and CRL, so a revocation by one would refuse the other's certificates. **Fixed:** an entry is bound to the
  CRL's issuer name when a stored CA of that exact name holds the key. Where none does, the key alone decides (fails
  closed). This covers AMD's 10 per-product CRLs (they leave out `OU=IT`) and the DCP DICE root's CRL; all 12 are empty.
  A name in another ASN.1 string type still matches as text.
- **RV37-2 (low):** a deeply nested list raised `RecursionError` past the handler and stopped the verifier. **Fixed:**
  any exception while reading is a problem.
- **RV37-3 (low):** an Ed25519 issuer key loaded but never matched. **Fixed:** the verifier and `add-crl` accept only
  RSA and EC issuer keys.
- **RV37-4 (medium, coverage):** Intel's On-Die CA CRL is not read. **Recorded** as [KI-145](../../../docs/known-issues.md)
  with AMD's HTTP 400.
- **RV37-5 (low):** the list is not pinned in `index.json`; deleting it switches revocation off. **Not changed:** the
  import rewrites `index.json`, and the image's `/usr` is read only. The verifier says at start that it has no list.
  Recorded in D-119.
- **RV37-6 (low):** only the first pinned non-strict copy was tried. **Fixed**, with a test.
- **RV37-7 (info):** anchors were never checked, and the file was written in place. **Fixed:** a strict anchor that the
  list names is not used, and `add-crl` writes a temporary file and renames it. Entries of another address under the
  same key stay (by design: another CRL). A CRL past its next update is still stored, and the tool says so.

## Not shown

No real EK certificate under a revoked CA was checked (none is known). Lenient anchors are not checked against the list
(they have no strict certificate to verify).
