# A test platform key (PKfail) in SB-1 (E-235)

**Level: UNIT.** The logs are the test vectors' genuine logs with the PK configuration event's contents replaced and its
digests recomputed. No real PC with a test platform key was measured, and AMI's test key itself was not available: the
SHA-1 path was tested with another certificate's hash put on the list.

## Why

fwupd's HSI report flags a platform key (PK) that is a known test key (attribute `org.fwupd.hsi.Uefi.Pk`), and TGOS did
not read the PK's contents: SB-1 only asked whether a PK is set. The comparison of fwupd's attributes with TGOS's
checks named this as the one gap TGOS can close with TPM-bound evidence ([note](../../../research/fwupd-hsi.md), E-234).
Binarly found boards that shipped with such keys, and the private key of one of them is public ("PKfail", 2024,
[BRLY-2024-005](https://binarly.io/advisories/brly-2024-005), [CERT VU#455367](https://kb.cert.org/vuls/id/455367)).

## What changed

- `src/tgos/policy/measured.py`: `pk_test_key()` reads the PK's EFI_SIGNATURE_LISTs from the first PK configuration
  event before the PCR 7 separator (its data is bound to its digest). The rule is fwupd's
  (`plugins/uefi-boot/fu-uefi-boot-pk-device.c` at fwupd `c2466cbc`):
  - `DO NOT TRUST` or `DO NOT SHIP` in a certificate's subject or issuer;
  - AMI's test key, SHA-1 `a773113bafaf5129aa83fd0912e95da4fa555f91` of an entry's data after its owner GUID, in an entry
    of any type (fwupd compares the checksum of every entry).
  - TGOS is broader in two ways, both only able to add a warning: it matches the words in any case of their ASCII letters
    (fwupd matches them as written), and it searches the bytes of an entry that is not a readable certificate.
  - At most 16 entries are read. A PK that is not a signature list or has more entries is "not checked", never a finding.
  - New fields `MeasuredBoot.pk_test_key` and `MeasuredBoot.pk_unread`.
- `src/tgos/policy/checks.py`: SB-1 is a WARN when `pk_test_key` is set and SB-1 would pass. A FAIL stays a FAIL. The
  detail names the entry, the remediation asks for the board maker's firmware update, and the evidence has
  `platform_key.test_key` and `platform_key.not_read`. Why a WARN: [D-117](../../../docs/decisions.md#d-117).
- `src/tgos/dashboard/model.py`: the Secure Boot tile's warning line names the test key.
- `tests/test_audit_policy.py`: two LOG-1 tests counted every signature entry that `interpret()` builds and expected 0.
  It now builds the genuine PK's one entry; they expect that one (`PK_ENTRIES`), so any entry of their huge list still
  fails them.

## Results

- `tests/test_pk_test_key.py`, 35 tests: 34 fail on the old code. The one that passes checks the test's own log
  builder ([tests-on-old-code.txt](tests-on-old-code.txt)). All 35 pass on the new code.
- Planted faults: 24 of 24 caught ([planted-faults.txt](planted-faults.txt), [tool](tools/planted_faults.py)). Among
  them: a FAIL instead of a WARN, a WARN that hides a FAIL, a WARN for an unreadable PK, issuer not read, the second word
  dropped, Unicode case rules, control characters shown, a later or duplicate PK event read.
- All eight genuine vectors (Red Hat's OVMF PK) read as "no test key", and SB-1 is unchanged on them.
- The whole unit test suite passes (see the pull request's CI).

## Independent review

A reviewer who did not write the change (Sonnet) found no blocker and no change to any verdict. What was fixed:

1. A certificate name with control characters (terminal escapes, line breaks) reached the detail. Now they are shown as
   `?`. Test `test_control_characters_in_a_name_are_not_shown`.
2. For an entry that is not a readable certificate, the detail showed its first bytes. Now it says only that the bytes
   contain the word. Test `test_raw_bytes_are_not_shown`.
3. `str.upper()` turns the long s and the dotless i into ASCII S and I, so `do not truſt` matched. Now only ASCII letters
   are upper-cased. Test `test_unicode_case_rules_do_not_make_a_match`.
4. The remediation said that anyone who can write firmware variables can sign new keys. It now says that the private key
   has been published, so anyone with administrator rights on any system on the PC could enrol new keys with it.
5. D-117 now says that its "uses show elsewhere" argument is reasoned from the code, not tried against an attack, and
   names what the rule misses (other spellings, a UTF-16 name inside an unreadable entry, leaked production keys).

Also checked by the reviewer and left as is: a 30 MB entry takes 0.1 s, every certificate parse is inside an exception
handler, and the size of an entry is bounded only by the log's size, as before.

## Limits

- The rule finds keys that name themselves test keys and one key by hash. A leaked production key, or a test key named
  otherwise, is not found.
- The runtime-only SB-1 (no measured log) does not read the PK.
- No firmware with a test PK was measured; the first real log with one should become a test vector.
