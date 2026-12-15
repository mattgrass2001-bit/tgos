# Fix of the audit findings EK-1 to EK-5 (the EK certificate check)

Level: **UNIT**. Everything here ran in a cloud container (Python 3.13.18, cryptography 50.0.1, pytest 9.1.1) without a
VM, a lab or a TPM. Base: `e091fe0` (`dev` `37794b8` plus the [audit record](../README.md)). Branch:
`local/fix-ekcert`, not pushed. The findings are in the [audit's table](../README.md#findings). The code is
[`src/tgos/tpm/ekcert.py`](../../../src/tgos/tpm/ekcert.py); line numbers below are those of the first round's file
(`bf78d36`), until the section [Independent review and second round](#independent-review-and-second-round).

## Summary

| Id | State | Change | Tests in [`tests/test_audit_ekcert.py`](../../../tests/test_audit_ekcert.py) |
|---|---|---|---|
| EK-1 | Fixed | The leaf must be an EK certificate: the EK purpose in its EKU, or (without an EKU) a TCG subjectAltName naming a TPM maker; not a CA; no `keyCertSign` or `cRLSign`. These are problems now, not warnings. The [second round](#independent-review-and-second-round) adds EKU chaining (RE-1) and the vendor registry (RE-2). | `test_ek1_*` (6 functions, 9 cases) |
| EK-2 | Fixed | Every intermediate must be within its validity period. Changed in the [second round](#independent-review-and-second-round) (D-043). | `test_ek2_*` (4 cases) |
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
  "EK certificate" (`LEAF_PROBLEM`, line 63); the second round narrowed it
  ([RE-3](#re-3-the-walk-filter-of-the-round-4-tests)). The tamper test flipped a byte that is the keyUsage critical
  BOOLEAN's tag. The new reader refuses that byte earlier, with a different message. `_flip_in_tbs` (line 147) now
  flips the last byte of the serial number. The old position is a new case, `_flip_in_extensions` (lines 156 and 171).
  On the old code only that new case fails.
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
The second round did this ([RE-1](#re-1-eku-chaining)).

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
  the 36 AMD fTPM ICAs; chains through the expired Infineon intermediate are now refused (the second round changed
  this: [D-043](#re-4-an-intermediate-that-expired-after-it-issued-d-043)).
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

## Independent review and second round

Level: **UNIT**, the same container as above. A reviewer who did not write the first round tried to break it at
`bf78d36`: [review/ekcert/README.md](../review/ekcert/README.md), with the reviewer's tests, scripts and outputs.
Verdict: needs fixes. Five findings (RE-1 to RE-5) and four planted faults that no test caught. Line numbers below are
those of the second round's `ekcert.py`.

| Id | State | Change | Tests in [`tests/test_audit_ekcert.py`](../../../tests/test_audit_ekcert.py) |
|---|---|---|---|
| RE-1 | Fixed, with a residual | EKU chaining: an intermediate (strict or pinned non-strict) that has an EKU must name `tcg-kp-EKCertificate` or `anyExtendedKeyUsage`. | `test_re1_*` (3 functions) |
| RE-2 | Fixed | The no-EKU leniency needs a TPM manufacturer from `TPM_MANUFACTURERS`, not any value. | `test_re2_*` (3 cases) |
| RE-3 | Fixed | `tests/test_round4_protocol.py` filters only the leaf-profile and key-mismatch problems, and checks the anchor. | `test_re3_*` (4 cases) |
| RE-4 | Fixed as D-043 | An intermediate that expired after it issued the certificate below it gives a warning, not a refusal. | `test_re4_*` (4 functions, 5 cases) |
| RE-5 | Fixed | `_oid` reads at most 64 bytes and sub-identifiers of at most 19 bytes; `_key_usage` reads only the nine named bits. | `test_re5_*` (2 functions, 5 cases) |

New tests: 26 functions, 45 cases. On `bf78d36` 20 fail and 25 pass ([before](ekcert-review-tests-before.txt)): every
`test_re*` case fails; the 19 `test_control_*` and 6 `test_kill_*` cases pass on purpose. A `test_kill_*` test guards a
fault the reviewer planted that no earlier test caught. On the new code all 101 tests of the file pass
([after](ekcert-review-tests-after.txt)). The whole suite: 2196 passed, 50 skipped.

### RE-1: EKU chaining

**Before:** EK-1 judged only the leaf. A CA whose EKU restricts its key to other purposes could issue a certificate with
the full EK profile. The reviewer's case is a DICE Embedded CA (ECA): `cA=TRUE`, `keyCertSign`, the EKU
`tcg-dice-kp-eca` (`2.23.133.5.4.100.12`) only, its TcbInfo not critical. Its key belongs to the firmware layer it
certifies. Under a physical anchor the leaf it issued gave `trust=physical`, TPM-1 PASS and `met`.

**After:** `_issuer_problems` (`ekcert.py:769-775`) refuses an intermediate whose EKU names neither
`tcg-kp-EKCertificate` (`2.23.133.8.1`) nor `anyExtendedKeyUsage` (`2.5.29.37.0`). The strict intermediate's EKU is read
in `_strict_issuer_problems` (`ekcert.py:799`), the pinned non-strict one's in `parse_lenient_intermediate`
(`ekcert.py:343`, new field `LenientIntermediate.eku`, `ekcert.py:283`) and passed in the walk (`ekcert.py:877`). An
intermediate without an EKU is not restricted (RFC 5280 4.2.1.12). The 199 stored CA certificates with an EKU all name
`2.23.133.8.1` ([chain check](ekcert-chain-check-round2-new.txt), part 4), so no stored path changes.

**Tests:** `test_re1_a_dice_embedded_ca_cannot_issue_an_ek_certificate`,
`test_re1_e2e_an_ek_certificate_from_a_dice_embedded_ca_never_gives_met` (the real `Verifier`: no `met`),
`test_re1_a_pinned_non_strict_intermediate_without_the_ek_purpose_cannot_issue`. Controls:
`test_control_eku_chaining_lets_an_ek_issuing_ca_issue` (the EK purpose, `anyExtendedKeyUsage`, the EK purpose with
Pluton's `1.3.6.1.4.1.311.122.2`, no EKU), `test_control_re1_a_dice_ca_that_marks_its_tcbinfo_critical_is_refused`.

**Not closed here:** a DICE CA that carries no EKU and marks no DICE extension critical looks like any EK issuing CA. It
still issued: `test_control_re1_residual_a_dice_ca_without_any_eku_still_issues` passed on purpose. *Later (E-210,
[D-105](../../../docs/decisions.md#d-105), [record](../../fixes/ki62-dice-layer-ca/README.md)):* a CA that carries DICE
evidence needs the EK purpose or a chain that ends at one of Intel's own anchors; that test became
`test_ki62_re1_residual_a_dice_ca_without_any_eku_cannot_issue`. A CA with neither an EKU nor DICE evidence still
issues. The two ways to narrow it that were considered here:

- Refuse every CA in the path that carries a TCG DICE extension (`2.23.133.5.4.*`), critical or not. No stored CA
  carries one. But the per-device certificates of a DICE-based PTT are not stored and may well carry TcbInfo, so this
  could refuse genuine chains. THEORETICAL either way.
- Anchor the DICE hierarchy at Intel's SubCA instead of DCP's global root. This is feasible with `data/tpm-roots`:
  `physical/intel/Intel_DICE_SubCA_CAID343_1_001.cer` is already an anchor, it is the only stored certificate that names
  `DCP DICE Global Root CA` as its issuer, and the walk checks the anchors first at every step, so both copied
  `DICE_CSME_NVL_P_*` paths end at the SubCA, not at the DCP root ([chain check](ekcert-chain-check-round2-new.txt)).
  Removing `physical/intel/DCP_DICE_Global_RootCA.cer` would change no stored path and would refuse every other DCP
  licensee's SubCA that a TPM sends. It is not done here, because it is not small: `tools/tpm_roots.py
  import-trustedtpm` writes `physical/` and `index.json` from Microsoft's package, which holds the DCP root, so the next
  refresh brings it back unless the tool gets an exclusion list; the anchor count (52) is written in
  `data/tpm-roots/README.md` and in documents; and it would refuse a genuine DICE TPM of another licensee, which Windows
  accepts (from memory, THEORETICAL). It needs a decision record: the exclusion list in `tools/tpm_roots.py`, a test
  that the DCP root is no anchor, and the documents' counts. It does not help against an ECA under Intel's own SubCA.

**Risk this accepts:** if a real DICE-based TPM (Intel's Nova Lake PTT, say) has its EK certificate issued by a CA whose
EKU names DICE purposes only, TGOS refuses it: TPM-1 fails, `not_met`, never a false `met`. Whether such chains exist is
not known; none is stored or was seen. A PHYSICAL check on such a PC would show it.

### RE-2: the TPM maker of the no-EKU leniency

**Before:** any non-empty `2.23.133.2.1` value counted as "naming a TPM maker". **After:** `_names_a_tpm_maker`
(`ekcert.py:715`, used at `:735`) needs the value, without `id:` and in capitals, to be a key of `TPM_MANUFACTURERS`,
the table the result's `manufacturer` already comes from. Anything else is the existing problem "neither the
tcg-kp-EKCertificate EKU ... nor a TCG subjectAltName naming a TPM manufacturer of the TCG vendor registry".

**Tests:** `test_re2_a_manufacturer_outside_the_tcg_registry_does_not_replace_the_ek_eku` ("not a TPM maker",
`id:00000000`, `id:`); `test_kill_m6_a_tcg_subjectaltname_without_the_manufacturer_does_not_replace_the_ek_eku`; the
control of the first round, `test_control_a_leaf_without_eku_but_with_the_tpm_san_is_still_accepted` (Intel's id).

**Not closed:** a real TPM maker missing from `TPM_MANUFACTURERS` whose EK certificate has no EKU is now refused. The
table holds 21 entries; the TCG vendor registry has more (from memory). An EK certificate with the EK EKU is not
affected.

### RE-3: the walk filter of the round-4 tests

**Before:** `chain_problems` in `tests/test_round4_protocol.py` dropped every problem that starts with "EK certificate",
also "EK certificate could not be checked" (the last-resort handler) and "EK certificate extensions unreadable". Three
asserts checked only `chain_problems(res) == []`.

**After:** `LEAF_PROBLEMS` (line 64) lists the five expected leaf problems (key mismatch, a CA, `keyCertSign`, an EKU
without the EK purpose, neither EKU nor TPM subjectAltName); nothing else is filtered. The three asserts (lines 200,
217, 220) also check `res.anchor == ONDIE_ROOT_LABEL`.

**Tests:** `test_re3_the_round4_walk_filter_hides_only_the_leaf_profile_and_the_key_mismatch` (4 cases).

### RE-4: an intermediate that expired after it issued (D-043)

**Before:** an intermediate outside its period now was refused, while an EK certificate outside its own dates was only a
warning. `IFX_TPM_EK_Intermediate_CA_01` expired on 2025-10-20 and `IFX_TPM_EK_Intermediate_CA_02` expires on
2026-12-21: TPMs whose EK certificates they issued were refused from then on.

**After** (`_issuer_problems`, `ekcert.py:776-790`; the child's `notBefore` is taken at `ekcert.py:868`, the warnings of
the chosen issuer are kept at `ekcert.py:883`):

- valid now: used, as before (RFC 5280 6.1.3 (a)(2)). The child's dates are not compared, so a renewed copy of a CA
  with a later `notBefore` than its older EK certificates is still used.
- not yet valid now: refused, as before.
- expired, and the certificate it issued (its child, not the EK certificate) has its `notBefore` inside the
  intermediate's period: a warning, "expired on ...; it was valid on ..., the notBefore of the certificate it issued".
- expired, and the child's `notBefore` lies outside that period: refused.

The same rule holds for pinned non-strict intermediates. Anchors are unchanged: an anchor outside its period is
refused (`IFX_TPM_RootCert_008`, expired 2018-11-20).

**Risk this accepts:** a leaked key of an expired intermediate can sign a certificate dated back into the intermediate's
period, and TGOS accepts it with a warning. The first round refused it; `e091fe0` accepted it without a warning (it did
not check the dates of strict intermediates). The EK certificate's own dates were already only a warning, for the same
reason: TPMs outlive their certificates. TGOS has no trusted time of issuance and checks no revocation, so a leaked CA
key, expired or not, signs whatever dates it likes; the period of an expired CA bounds only the dates its certificates
claim. The defence against a leaked CA key is to take it out of `data/tpm-roots`.

**Tests:** `test_re4_an_intermediate_that_expired_after_it_issued_the_ek_certificate_gives_a_warning` (from the TPM and
from the store), `test_re4_each_intermediate_is_judged_at_the_not_before_of_the_certificate_it_issued` (a top CA that
expired after it issued the middle CA, which issued the EK certificate yesterday),
`test_re4_a_pinned_non_strict_intermediate_that_expired_after_it_issued_gives_a_warning`,
`test_re4_the_stored_infineon_intermediates_are_judged_at_the_not_before_of_their_child` (the real CA_01 and CA_02 on
2026-12-22: a child of 2015 gives a warning, a child of 2026-12-22 is refused). Controls:
`test_control_re4_an_expired_ek_certificate_is_only_a_warning`,
`test_control_re4_a_certificate_dated_outside_its_expired_issuers_period_is_refused` (after it expired, before it
existed), `test_kill_m9_the_validity_of_a_pinned_non_strict_intermediate_is_checked` (expired before it issued, not yet
valid). The first round's `test_ek2_*` tests pass unchanged: their EK certificate is dated after the CA expired.

### RE-5: an OBJECT IDENTIFIER in bounded time

**Before:** `_oid` shifted a growing integer once per byte of a sub-identifier: quadratic in its length. The leaf is
read before any signature check. A 200 kB leaf whose EKU holds one OID cost 2.9 s of CPU here; the reviewer measured 44
s for one 1 MB `create_session` request.

**After:**

- `_oid` (`ekcert.py:528-550`) raises `ValueError` for an OID over 64 content bytes or a sub-identifier over 19 bytes;
  the reader turns it into a problem ("EK certificate extensions unreadable: OBJECT IDENTIFIER of 200002 bytes ...").
  The brief asked for 9 bytes per sub-identifier. 19 is used because the library reads arcs of up to 128 bits, and a
  UUID OID (ITU-T X.667, `2.25.<128-bit arc>`) needs 19 bytes; the 64-byte cap bounds the work either way. The library
  itself refuses OIDs over 63 bytes. The longest OID in the stored trust set and the vectors has 12 bytes, its longest
  sub-identifier 3 ([chain check](ekcert-chain-check-round2-new.txt), part 4).
- `_key_usage` (`ekcert.py:641`) reads only the nine named bits. It was linear, but at eight steps per byte: 0.2 s for a
  200 kB keyUsage.
- [`ekcert_der_cost.py`](ekcert_der_cost.py) ([output](ekcert-der-cost.txt)) measures eight shapes of hostile leaf at
  100 and 200 kB on `bf78d36` and on the new code: one long OID in the EKU or in a subjectAltName attribute type, many
  short EKU OIDs, many TCG subjectAltName attributes, one long attribute value, many extensions, a long keyUsage, a long
  issuer name. On the new code every one is linear (lines and CPU double) or bounded (unchanged); each took under 0.05
  s at 200 kB. `_der_element` does a bounded amount of work per element, `_children` walks without recursion, and the
  walk's names are the library's.

The verifier's cap on the size of `ek_certificate` is outside this fix (`service.py`).

**Tests:** `test_re5_a_long_object_identifier_in_the_unsigned_leaf_is_refused_cheaply` (EKU, subjectAltName): it counts
the lines of `ekcert.py` that run, which does not depend on the machine (under 5,000; `bf78d36` ran 600,934 and
600,998), and keeps a CPU bound of 2 s as a second guard only. `test_re5_oid_refuses_more_than_it_needs_to_read` (3
cases). Controls: `test_control_oid_reads_every_identifier_the_library_reads` (a UUID OID, a 63-byte OID, and 64 bytes
for `_oid`), `test_control_a_long_extension_id_is_refused_cheaply_by_the_library` (the library refuses it at load).

### Planted faults

The reviewer's kill tests are ported: `test_kill_m10_m11_an_end_entity_certificate_cannot_issue`,
`test_kill_m14_a_leaf_not_signed_by_the_intermediate_it_names_is_refused`, and for M9 a version for D-043
(`test_kill_m9_...`, above). The reviewer's other controls are ported as `test_control_*`: an EKU marked critical
without the EK purpose, a same-name CA with a foreign key, `anyExtendedKeyUsage` next to the EK purpose, and 1,500
seeded changes each to a TPM-supplied intermediate's extensions and to the whole intermediate (no exception past the
targeted handling, no `ok`).

[`ekcert_mutants.py`](ekcert_mutants.py) ([output](ekcert-mutants.txt)) plants the reviewer's 20 faults (M3, M4, M6 and
M20 rewritten for the code they touch now) and 10 in the second round's code (N1 to N10) in a copy of the new
`ekcert.py`, and runs `tests/test_audit_ekcert.py` and the other tests that cover `ekcert`. 29 of 30 are killed. The one
left, M10 (an intermediate without BasicConstraints), is equivalent: the next check, "is not a CA", refuses the same
certificate. On `bf78d36` the reviewer's run killed 15 of 20 (not M6, M9, M10, M11, M20; M14 only by a path-length
control). M6, M9, M11 and M20 are now killed by second-round tests, M14 also by its kill test.
`tests/test_audit_ekcert.py` alone kills all 29; the other tests alone kill 8.

### Chain check, three versions

[`ekcert_chain_check.py`](ekcert_chain_check.py) on `e091fe0` ([output](ekcert-chain-check-round2-e091fe0.txt)),
`bf78d36` ([output](ekcert-chain-check-round2-bf78d36.txt)) and the new code
([output](ekcert-chain-check-round2-new.txt)). Part 4 now also prints the sizes of every OID; it uses the script's own
reader, so it is the same on all three.

- Vectors: all 6 `ok`, `trust=virtual`, on all three. Trust set: 52 anchors (14 lenient), 334 strict intermediates, 7
  usable pinned non-strict intermediates, nothing skipped, on all three.
- Copied paths: `e091fe0` 305 `ok`, 36 refused; `bf78d36` and the new code 304 `ok`, 37 refused.
- `e091fe0` to `bf78d36`: `IFX_TPM_EK_Intermediate_CA_01` is refused as expired (EK-2).
- `bf78d36` to the new code: one line differs, the reason for the same refusal. The copied EK certificate is dated
  yesterday, after CA_01 expired, so D-043 still refuses it, now with "the certificate it issued is dated outside that
  period". EKU chaining, the vendor registry and the OID bounds refuse no stored path. The copied paths cannot show
  D-043's warning; `test_re4_the_stored_infineon_intermediates_*` shows it with the real CA_01 and CA_02.

### The reviewer's tests on the new code

From the repository's root, `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider
evidence/audit-2026-12-15/review/ekcert/`: 16 passed, 2 failed, both on purpose (D-043). The two are explained in the
[review's README](../review/ekcert/README.md#files).

### What D-043 should say

- **Decision:** an intermediate CA of an EK certificate path is used if it is valid now, or if it was valid at the
  `notBefore` of the certificate it signed and has expired since. The second case gives a warning. An intermediate that
  is not yet valid, or that expired before the `notBefore` of the certificate it signed, is refused. Pinned non-strict
  intermediates follow the same rule. Anchors keep the rule "valid now" (a separate choice; it refuses the chains of
  `IFX_TPM_RootCert_008`).
- **Why:** TPMs outlive the CAs that certified them, as they outlive their EK certificates, whose dates were already
  only a warning. `IFX_TPM_EK_Intermediate_CA_01` expired on 2025-10-20 and `_CA_02` expires on 2026-12-21; with
  RFC 5280's rule ("valid now") every TPM certified by them is refused from then on.
- **Risk accepted:** a leaked key of an expired intermediate can issue a certificate dated back into its period, and it
  is accepted with a warning. Without a trusted time of issuance and without revocation (TGOS checks none), dates never
  bounded what a leaked key can sign; the defence is to take the CA out of `data/tpm-roots`.
- **Rejected:** RFC 5280's rule for intermediates (the first round: false refusals); no check of an intermediate's dates
  at all (`e091fe0`, for strict intermediates: a CA not yet valid, or a child dated outside its issuer's period, was
  accepted).
- **Tests:** the `test_re4_*`, `test_control_re4_*` and `test_kill_m9_*` tests in `tests/test_audit_ekcert.py`; the
  first round's `test_ek2_*`.

### Document changes needed, in addition to the first round's list

- [`docs/attestation-protocol.md`](../../../docs/attestation-protocol.md): EKU chaining; the date rule of D-043; the
  no-EKU leniency needs a maker from `TPM_MANUFACTURERS`.
- [`docs/security-invariants.md`](../../../docs/security-invariants.md): INV-08 (EKU chaining, D-043, the new tests);
  INV-20 or INV-21 (the unsigned EK certificate is read in bounded time, `test_re5_*`).
- [`docs/decisions.md`](../../../docs/decisions.md): D-043; a record on whether to anchor DICE at Intel's SubCA instead
  of DCP's root (above), if the project wants it.
- [`docs/known-issues.md`](../../../docs/known-issues.md): the RE-1 residual (a DICE CA without an EKU); EKU chaining
  may refuse a genuine DICE-based PTT chain (a PHYSICAL check on such a PC is needed); an EK certificate without an EKU
  from a maker missing in `TPM_MANUFACTURERS` is refused; the first round's "chains through the expired Infineon
  intermediate are now refused" becomes "refused only for certificates dated after it expired".
- [`docs/threat-model.md`](../../../docs/threat-model.md) section 4.2: a leaked key of an expired intermediate (D-043).
- [`data/tpm-roots/README.md`](../../../data/tpm-roots/README.md): EKU chaining and D-043 among the checks on
  intermediates.
- [The audit's README](../README.md): a pointer to the review; [`evidence/README.md`](../../README.md) does not list the
  audit's folder yet.

### How to repeat the second round

From the repository's root:

```
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_audit_ekcert.py tests/test_round4_protocol.py
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/review/ekcert/
python3 evidence/audit-2026-12-15/fixes/ekcert_chain_check.py [SRC]
python3 evidence/audit-2026-12-15/fixes/ekcert_der_cost.py [SRC]
python3 evidence/audit-2026-12-15/fixes/ekcert_mutants.py
```

`SRC` is the `src` directory of the code to check (default: `src`); for the old code, extract it with
`git archive <commit> src | tar -x -C <directory>`.
