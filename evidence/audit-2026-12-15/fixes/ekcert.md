# Fix of the audit findings EK-1 to EK-5 (the EK certificate check)

Level: **UNIT**. Everything here ran in a cloud container (Python 3.13.18, cryptography 50.0.1, pytest 9.1.1) without a
VM, a lab or a TPM. Base: `e091fe0` (`dev` `37794b8` plus the [audit record](../README.md)). Branch:
`local/fix-ekcert`, not pushed. The findings are in the [audit's table](../README.md#findings). The code is
[`src/tgos/tpm/ekcert.py`](../../../src/tgos/tpm/ekcert.py); line numbers below are those of the fixed file.

## Summary

| Id | State | Change | Tests in [`tests/test_audit_ekcert.py`](../../../tests/test_audit_ekcert.py) |
|---|---|---|---|
| EK-1 | Fixed | The leaf must be an EK certificate: the EK purpose in its EKU, or (without an EKU) a TCG subjectAltName naming a TPM maker; not a CA; no `keyCertSign` or `cRLSign`. These are problems now, not warnings. | `test_ek1_*` (6 functions, 9 cases) |
| EK-2 | Fixed | Every intermediate must be within its validity period. | `test_ek2_*` (4 cases) |
| EK-3 | Fixed | `pathLenConstraint` and `keyCertSign` are enforced on every intermediate, strict or pinned non-strict. | `test_ek3_*` (6 functions, 8 cases) |
| EK-4 | Fixed | Every extension of every certificate is read by one strict reader that raises only `ValueError`; that becomes a problem. `validate_ek_certificate` never raises. | `test_ek4_*` (5 functions, 17 cases) |
| EK-5 | Fixed | A critical extension not on a short known list makes the certificate unusable (leaf, strict or pinned non-strict intermediate). | `test_ek5_*` (3 functions, 6 cases) |

New tests: 56. On the old code 44 fail and 12 pass; the 12 that pass are the `test_control_*` tests, which pass on
purpose ([on old](ekcert-tests-on-old.txt)). On the new code all 56 pass ([on new](ekcert-tests-on-new.txt)). The
auditor's [proof tests](../proof-tests/ekcert/test_ek_audit.py), unchanged: 13 failed and 1 passed (their control) on
the old code; 14 passed on the new. The whole suite on the new code:
`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/` gave 2151 passed, 50 skipped (73 s).

## EK-1: the leaf's purpose

**Before** (old `ekcert.py:575-584`): an EKU without `2.23.133.8.1`, a missing EKU, `cA=TRUE` or `keyCertSign` only
added a warning. A DICE alias or TLS client certificate issued under a physical anchor gave TPM-1 PASS and `met`.

**After:** `_leaf_profile_problems` (`ekcert.py:694-718`), called for every leaf at `ekcert.py:777`. It is a problem
when:

- the leaf has an EKU and it lacks `tcg-kp-EKCertificate` (`2.23.133.8.1`). `anyExtendedKeyUsage` alone is not enough.
- the leaf has no EKU and no TCG subjectAltName with a TPM manufacturer (`2.23.133.2.1`).
- the leaf says `cA=TRUE`, or its keyUsage allows `keyCertSign` or `cRLSign`.

A leaf without an EKU but with the TPM manufacturer in its subjectAltName is still accepted, with the old warning. The
TCG EK Credential Profile makes the EKU optional, and older TPMs leave it out. The non-strict leaf (Intel style,
DEFAULT encoded) is judged from its signed TBS by the same reader.

**Why this closes the attack:** a certificate for another purpose under a physical anchor no longer gives
`trust=physical`. The end-to-end test runs the real `Verifier` with a DICE-alias-style leaf and gets no `met`.

**Not closed:** a leaf with no EKU, `cA=FALSE`, no signing key usage and a TCG subjectAltName that names a TPM maker is
still accepted. A real hierarchy that issued such a certificate for a key that is not an EK would pass. No such
certificate is known.

**Tests:** `test_ek1_an_eku_without_the_ek_purpose_is_not_an_ek_certificate`,
`test_ek1_any_extended_key_usage_is_not_the_ek_purpose`,
`test_ek1_a_leaf_without_eku_and_without_the_tpm_san_is_not_an_ek_certificate`,
`test_ek1_a_certificate_signing_key_is_not_an_ek` (4 cases), `test_ek1_a_non_strict_leaf_is_judged_from_its_signed_tbs`,
`test_ek1_e2e_a_dice_alias_style_certificate_never_gives_met`. Controls:
`test_control_a_non_strict_intel_like_ek_certificate_is_accepted`,
`test_control_a_leaf_without_eku_but_with_the_tpm_san_is_still_accepted`,
`test_control_a_genuine_ek_profile_under_a_physical_anchor_is_met`.

## EK-2: an intermediate outside its validity period

**Before** (old `ekcert.py:609-641`): a strictly parsed intermediate was used whatever its dates. Only anchors and
pinned non-strict intermediates were checked.

**After:** `_issuer_problems` (`ekcert.py:721-741`) refuses an intermediate outside its validity period, at
`ekcert.py:738-740`. The walk (`ekcert.py:816-828`) collects every certificate that names the issuer and verifies the
signature. It uses the first one without a problem. So an expired stored copy does not hide a renewed copy that the TPM
sends. The leaf keeps its old rule: outside its dates it is only a warning, because TPMs outlive their EK certificates.

**Tests:** `test_ek2_an_intermediate_outside_its_validity_period_is_not_trusted` (expired or not yet valid; sent by the
TPM or in the store). Control: `test_control_a_renewed_intermediate_is_used_instead_of_its_expired_copy`.

## EK-3: path length and keyCertSign

**Before** (old `ekcert.py:629-641` and `:388`): an intermediate only had to say `cA=TRUE`. `pathLenConstraint` and
`keyUsage` were not read, for strict and for pinned non-strict intermediates.

**After:**

- `_issuer_problems` refuses an intermediate whose `pathLenConstraint` is smaller than the number of CA certificates
  below it (`ekcert.py:734-735`) or whose keyUsage lacks `keyCertSign` (`ekcert.py:736-737`). Without a keyUsage
  extension the key may sign, as RFC 5280 says.
- The count is RFC 5280 6.1.4 (l): self-issued certificates do not count (`ekcert.py:812`). Anchors are a pinned name
  and key; their own constraints are not read (RFC 5280 6.1.1 d). This is unchanged.
- `LenientIntermediate` has new fields `path_length`, `key_usage` and `unknown_critical` (`ekcert.py:278-280`), read
  from the signed TBS in `parse_lenient_intermediate` (`ekcert.py:338`). `verify_lenient` does not use a pinned
  non-strict intermediate without `keyCertSign` (`ekcert.py:416-417`). Its path length is checked in each walk
  (`ekcert.py:823`).

**Tests:** `test_ek3_path_length_constraint_is_enforced`, `test_ek3_path_length_counts_every_ca_below` (3 cases),
`test_ek3_an_intermediate_without_keycertsign_cannot_issue`,
`test_ek3_the_path_length_of_a_pinned_non_strict_intermediate_is_read_from_its_signed_tbs` (the stored STMicro CA 02
has 1, CA 01 has 0, the Intel CSME intermediate has none),
`test_ek3_a_pinned_non_strict_intermediate_without_keycertsign_is_not_used`,
`test_ek3_a_pinned_non_strict_intermediate_keeps_its_path_length`. Controls:
`test_control_path_length_constraints_that_are_met_are_accepted` (3 cases),
`test_control_a_self_issued_ca_does_not_count_against_the_path_length`,
`test_control_a_pinned_non_strict_intermediate_built_here_is_used`. The test of the STMicro path lengths fails on the
old code only because the field did not exist; it guards that the reader finds the real values.

## EK-4: malformed extensions raised exceptions

**Before** (old `ekcert.py:91, 456, 486-506`): a malformed extension in the unsigned leaf raised `IndexError` or
`DuplicateExtension`. `create_session` answered HTTP 500. Other malformed values (an EKU item that is not an OID, an
empty BOOLEAN, a negative path length, a set padding bit in keyUsage) were read without a complaint.

**After:**

- The DER helpers raise `ValueError` on any short input: `_der_element` (`ekcert.py:99`), `_tbs_fields`
  (`ekcert.py:126`), `_oid` (`ekcert.py:518`), `_children` (`ekcert.py:534`).
- One reader, `_extension_list` (`ekcert.py:544`), reads the extensions of every certificate in the path from its TBS
  bytes. It refuses a duplicate extension and a second `[3]` field. The value readers `_basic_constraints`,
  `_key_usage` and `_eku` (`ekcert.py:591-634`) are strict on structure. An explicitly encoded `critical FALSE` is
  accepted, as before.
- `_raw_tcg_attributes` (`ekcert.py:646`) checks its structure. A leaf whose extensions cannot be read gets the problem
  "EK certificate extensions unreadable" (`ekcert.py:779-780`).
- `_load_path_certificate` (`ekcert.py:46`) reads the names and dates once at load time. pyca parses them lazily, and
  a broken issuer name raised later, during the walk.
- `_same_key` (`ekcert.py:466`) treats a key type the library cannot read as "not this EK".
- `validate_ek_certificate` (`ekcert.py:754-762`) has a last-resort handler. Any other exception becomes the problem
  "EK certificate could not be checked". The fuzz test counts that handler as a failure, so it is not used to hide a
  fault.

**Tests:** `test_ek4_malformed_extensions_give_a_result_not_an_exception` (8 cases),
`test_ek4_der_helpers_raise_value_error_on_short_input` (5 cases),
`test_ek4_create_session_answers_rather_than_raising_an_internal_error`,
`test_ek4_no_change_to_an_unsigned_leaf_raises` (600 seeded changes each in the extensions and in the whole
certificate), `test_ek4_an_unsupported_public_key_gives_a_result`. Control:
`test_control_der_helpers_already_refused_a_cut_length_or_content` (2 cases that the old helpers already refused).
Outside the suite, 3 runs of 20,000 changes each gave no exception past the targeted handling and no `ok` result.

## EK-5: unknown critical extensions

**Before:** an unknown critical extension was ignored in the leaf and in intermediates.

**After:** `KNOWN_CRITICAL_EXTENSIONS` (`ekcert.py:499-515`) lists what TGOS reads or knows to restrict nothing:
basicConstraints, keyUsage, extendedKeyUsage, subjectAltName, certificatePolicies (any policy is accepted),
authorityKeyIdentifier, subjectKeyIdentifier, issuerAltName, subjectDirectoryAttributes, authorityInfoAccess and
subjectInfoAccess. Any other extension marked critical is refused: in the leaf (`ekcert.py:699-702`), in a strict
intermediate (`ekcert.py:728-729`) and in a pinned non-strict intermediate (`ekcert.py:418-420`). Refused when
critical, on purpose: nameConstraints, policyConstraints, policyMappings and inhibitAnyPolicy (TGOS does not evaluate
them), cRLDistributionPoints and freshestCRL (TGOS checks no revocation), the TCG DICE extensions and vendor extensions.

**Tests:** `test_ek5_an_unknown_critical_extension_is_refused` (leaf, intermediate, non-strict leaf, intermediate from
the store), `test_ek5_a_pinned_non_strict_intermediate_with_an_unknown_critical_extension_is_not_used`,
`test_ek5_every_critical_extension_of_the_stored_trust_set_and_the_vectors_is_known`. The last one fails on the old
code only because the reader did not exist; it guards that the list covers the stored data. Control:
`test_control_the_critical_extensions_real_tpm_certificates_carry_are_accepted`.

## Other changes

- [`tests/test_round4_protocol.py`](../../../tests/test_round4_protocol.py): its chain tests walk a CA certificate as if
  it were a leaf. Those walks now also get leaf-profile problems, so the filter is now every problem that starts with
  "EK certificate" (`LEAF_PROBLEM`, line 63). The tamper test flipped a byte that is the keyUsage critical BOOLEAN's
  tag. The new reader refuses that byte earlier, with a different message. `_flip_in_tbs` (line 147) now flips the
  last byte of the serial number. The old position is a new case, `_flip_in_extensions` (lines 156 and 171). On the
  old code only that new case fails.
- `_oid` decoded a first arc of more than one byte wrongly. Fixed with EK-4.
- Removed, now unused: `_raw_extensions_from_tbs`, `_raw_is_ca`, `_is_ca_value`, `_raw_eku`.
- `data/tpm-roots/index.json` and its README are unchanged (see "Per-anchor purpose" below).

## What the stored chains carry

[`ekcert_chain_check.py`](ekcert_chain_check.py) surveys 401 certificates with its own DER reader: 52 anchors, 341
intermediates in `data/tpm-roots`, 8 in `tests/vectors` (6 swtpm EK certificates and the lab swtpm CA's 2).

- Marked critical: basicConstraints 401 times, keyUsage 396, certificatePolicies 90, extendedKeyUsage 31,
  subjectAltName 6 (the swtpm EK certificates). Nothing else. All five are on the known list.
- 199 CA certificates carry an EKU. All name `2.23.133.8.1`: 181 alone, 18 (Pluton) also `1.3.6.1.4.1.311.122.2`.
- Outside the validity period on 2026-12-15: 2. `IFX_TPM_RootCert_008` (an anchor, to 2018-11-20; anchors were already
  checked) and `IFX_TPM_EK_Intermediate_CA_01` (an intermediate, to 2025-10-20).
- The swtpm EK certificates carry the EK EKU (not critical), a critical TCG subjectAltName, critical `cA=FALSE` and a
  critical keyUsage of keyEncipherment.
- Intel: the stored `MTP_00003145_ODCA_CA2` issuing CA (2022-06-01 to 2049-12-31) has no path length. The non-strict
  `OnDie_CA_CSME_Intermediate` (2019-04-04 to 2049-12-31) has keyCertSign and cRLSign and no path length. The anchor
  `ODCA_CA2_CSME_Intermediate` is valid 2020-03-04 to 2049-12-31.
- The [run of E-015](../../physical/intel-ptt-ek-chain-run.txt) on the PC's Intel PTT names the maker (`494E5443`),
  model and version of all three EK certificates. Those come from the TCG subjectAltName, so the EKU-less rule of
  EK-1 would accept them. The run shows only the non-strict-DER warning. Whether the code of that run already warned
  about a missing or foreign EKU, the history does not show. So whether these certificates carry the EK EKU is not
  shown here.

The no-EKU rule comes from the TCG profile and from the test SimTPM. No real EK certificate without an EKU is stored.

## Before and after over the stored chains

`python3 evidence/audit-2026-12-15/fixes/ekcert_chain_check.py` runs `validate_ek_certificate` over the vectors, the
trust set as the verifier loads it, and one copied path per stored intermediate. A copied path keeps each stored
certificate's exact TBS and swaps only the key and signature for throw-away EC keys. So every extension, date and name
is the real one, and a fresh EK certificate is issued at the bottom. Output on the [old](ekcert-chain-check-old.txt)
and the [new](ekcert-chain-check-new.txt) code:

- Vectors: all 6 `ok`, `trust=virtual`, on both. Unchanged.
- Trust set: 52 anchors (14 lenient), 334 strict intermediates, 7 usable pinned non-strict intermediates, on both.
- Copied paths: old 305 `ok`, 36 refused; new 304 `ok`, 37 refused. The one difference is
  `IFX_TPM_EK_Intermediate_CA_01`, now refused as expired since 2025-10-20. Every Intel path is still `ok`.

## Per-anchor purpose: not added

The task allowed a per-anchor purpose in `index.json`. It was not added:

- `tools/tpm_roots.py` writes `index.json` again and would drop a field added by hand. That tool is outside this
  fix's files.
- The DICE alias path of EK-1 is closed without it: a leaf without the EK EKU needs the TPM subjectAltName.
- Asking for the EKU only under some anchors (DICE, Pluton, OPTIGA) could refuse real EK certificates that nobody here
  has seen.

A possible follow-up: require the EK EKU in every CA that carries an EKU (EKU chaining). All 199 stored ones name it.

## Side findings

- 36 AMD fTPM ICAs in `intermediates/amd` name the issuer `CN=AMDTPM,...`, and no stored anchor has that name. Their
  paths are refused on the old and the new code. This is a gap in the trust store. It is not fixed here.
- A change to the signature BIT STRING's unused-bits byte gave `ok` in one fuzz run. The library ignores that byte for
  ECDSA, and the signed TBS is unchanged, so nothing false is accepted.

## What is not shown

- No real AMD fTPM chain and no discrete TPM chain (Infineon, STMicro, Nuvoton) was ever seen with these checks. Their
  stored intermediates pass in copied paths only.
- The on-die certificates of the PC's Intel PTT (PTT CA, Kernel CA, ROM CA) and its EK certificates are not stored.
  Their critical extensions, EKU, path lengths, keyUsage and dates are unknown. The PHYSICAL `met` of 2026-12-10
  (E-064) came from the code before this fix (0.1.7). A PHYSICAL re-check on that PC is needed. If one of those
  certificates fails a new check, the check TPM-1 (EK provenance) fails closed: `not_met`, never a false `met`.
- Public forum posts about other Intel CPUs, read during this work and not stored, suggest that Windows accepts such
  on-die chains apart from the missing anchor. One reports an EK certificate with an explicit `critical FALSE`, which
  the reader accepts. This is THEORETICAL for TGOS.
- That a real hierarchy certifies a key its owner can use (the premise of EK-1) is still not shown.

## Document changes needed

These files are outside this fix. Their owners should change them:

- [`docs/attestation-protocol.md`](../../../docs/attestation-protocol.md), steps 3 and 7: the EK profile rule and the
  path checks (validity, path length, keyCertSign, critical extensions).
- [`docs/security-invariants.md`](../../../docs/security-invariants.md): INV-08 (rule and test list: add
  `tests/test_audit_ekcert.py`); INV-21 (never raises: enforced in `ekcert`, with the EK-4 tests).
- [`docs/decisions.md`](../../../docs/decisions.md): a new record, or an amendment to D-005, for the EK purpose rule,
  the known critical extensions, the validity of intermediates, and the rejected per-anchor purpose.
- [`docs/known-issues.md`](../../../docs/known-issues.md): the on-die chain needs a PHYSICAL re-check; no anchor for
  the 36 AMD fTPM ICAs; chains through the expired Infineon intermediate are now refused.
- [`docs/status.md`](../../../docs/status.md): the PHYSICAL TPM-1 result came from the code before this fix.
- [`DEVELOPMENT.md`](../../../DEVELOPMENT.md) section 4: a new E row (the next free number; CLAUDE.md names E-080, and
  other fixes of this audit may take it first).
- [`data/tpm-roots/README.md`](../../../data/tpm-roots/README.md): describe the checks on intermediates.
- [The audit's table](../README.md#findings): EK-1 to EK-5 "Fixed (UNIT)", with a link to this record.

## How to repeat

From the repository's root:

```
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_audit_ekcert.py
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/proof-tests/ekcert/
python3 evidence/audit-2026-12-15/fixes/ekcert_chain_check.py
```

For the old code, put `ekcert.py` of `e091fe0` in place, run the same commands, and restore the file.
