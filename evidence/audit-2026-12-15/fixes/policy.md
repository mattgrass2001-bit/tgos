# Policy fixes for the audit of 2026-12-15: SB-1, SB-2, SB-3, SB-4, LOG-1, CMD-3

Branch `local/fix-policy`, based on `e091fe0` (dev `37794b8` plus the audit record). The findings are in
[../README.md](../README.md). This record covers only the policy part: `src/tgos/policy/checks.py`,
`src/tgos/policy/measured.py`, `src/tgos/policy/wellknown.py`, `src/tgos/eventlog/uefi.py` and
`data/wellknown-keys/index.json`. Other parts fix `cmdline.py` (CMD-1, CMD-2), `tpm/`, `verifier/`, `cli.py` and
`agent/`.

**Level: UNIT.** Everything below was run with Python 3.13.18 in a development container, on recorded lab logs
(VIRTUAL) and on logs and lists that the tests build. Nothing was run on the development PC or in the lab. Where a
reason rests on how shim or the firmware behaves, and that behaviour was taken from memory of their source code and
not re-read or observed, it is marked **THEORETICAL**.

## Summary

| Finding | State | Change | Tests (in [tests/test_audit_policy.py](../../../tests/test_audit_policy.py)) |
|---|---|---|---|
| SB-1 (high) | Fixed | Every PCR 7 event that `interpret()` skips goes to `pcr7_unexplained`, so SB-2 and K-1 fail | `test_sb1_*` (5 tests, 10 cases) |
| SB-2 (medium) | Fixed in K-1 | After shim's `SbatLevel`, K-1 accepts only a key with the role `shim-vendor`, `mok` or `kernel-signer` | `test_sb2_*` (4 tests, 6 cases) |
| SB-3 (low) | Fixed | A bound `MokListRT` that cannot be parsed makes SB-3 FAIL with the reason | `test_sb3_*` (2 tests) |
| SB-4 (medium) | Fixed | A `shim-vendor-db` leaf passes SB-3 only if the shim build that ran carries it | `test_sb4_*` (5 tests, 9 cases) |
| LOG-1 (medium) | Fixed | At most 4096 entries are read; SB-3 names at most 32 and counts the rest | `test_log1_*` (4 tests) |
| CMD-3 (low) | Fixed | Only `pass`, `warn` and `n/a` satisfy the verdict | `test_cmd3_*` (8 cases) |

The new file has 47 tests. On the old code ([policy-tests-on-old.txt](policy-tests-on-old.txt), `src/` and `data/` as
at `e091fe0`), 36 fail and 11 pass. The 11 that pass are controls: each one's name or id starts with `control`. On
the fixed code ([policy-tests-on-new.txt](policy-tests-on-new.txt)) all 47 pass.

The whole suite on the fixed tree: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/` gives
`2141 passed, 50 skipped in 68.98s`.

## SB-1: a relabelled PCR 7 authority

**Before.** The event type is not covered by the digest. `interpret()` skipped four kinds of PCR 7 event and only
recorded an MB-2 anomaly: an `EV_SEPARATOR` with data other than zero, a second PCR 7 separator, a configuration event
after the separator, and a second configuration event with the same name. An authority relabelled as one of these
was not read as an authority. SB-2 passed and named only the well-known authorities.

**Change.** [src/tgos/policy/measured.py](../../../src/tgos/policy/measured.py):

- lines 282-292: a PCR 7 separator with data other than zero, or one that is not the first, is added to
  `pcr7_unexplained`;
- lines 296-306: a configuration event after the separator, and a second configuration event of the same name, are
  added to `pcr7_unexplained`;
- lines 392-401: the same for an SPDM device policy (`devdb`) after the separator or a second one. A device authority
  relabelled as a late policy was hidden in the same way: SB-2 gave `pass` instead of `warn`.

The existing rule in [checks.py](../../../src/tgos/policy/checks.py) (SB-2 at line 836, K-1 at line 1001) makes SB-2
and K-1 fail when `pcr7_unexplained` is not empty, and names the events.

**Why this rule and not a broader one.** A broader rule would make SB-2 fail on any MB-2 anomaly. But many anomalies
concern PCR 4, 8, 9 or 14 and cannot hide a PCR 7 authority. In the recorded logs, 4 fail MB-2 and pass SB-2; a
rule tied to MB-2 would change them. The narrow rule covers exactly what was skipped: every PCR 7 event that is read under
its logged type and then ignored. Over the 106 recorded logs it skips no event (scan below), so no result changes.

**Tests.** `test_sb1_an_authority_relabelled_as_configuration_or_separator_fails_sb2` (2 cases),
`test_sb1_the_real_verifier_signs_an_sb2_failure_for_a_relabelled_authority` (2),
`test_sb1_firmware_debug_mode_relabelled_as_a_separator_fails_sb2` (control and relabelled),
`test_sb1_an_authority_before_the_separator_relabelled_as_a_duplicate_db_configuration_fails_sb2` (control and
relabelled), `test_sb1_a_device_authority_relabelled_as_a_late_device_policy_is_not_hidden` (control and relabelled),
and the control `test_control_the_owners_own_kernel_key_fails_sb2_under_its_genuine_type`.

**After.** Each relabelled case fails SB-2 and K-1, locally and in the signed result of the real verifier.

**Not covered.** Two cases remain, both THEORETICAL and absent from every recorded log:

- An authority before the separator, relabelled as the first configuration event of its name, is still taken as
  configuration. A firmware authority is named `db`. Every recorded log measures a `db` configuration event (106 of
  106), so a relabelled `db` authority is always the second `db` event, which now fails. The TCG PC Client Platform
  Firmware Profile puts the PCR 7 separator before every authority. In the recorded logs, 0 of 376 authority events
  come before the first PCR 7 separator.
- A device authority before the separator, relabelled as the first `devdb` policy. It changes only a disclosure: SB-2
  names device authorities as `warn`, which already satisfies the verdict.

## SB-2: a kernel verified by a firmware `db` CA

**Before.** K-1 accepted any well-known authority after shim started. A kernel that shim verified with Microsoft's
UEFI CA, through the firmware's `db`, passed K-1 and gave `met_on_virtual_tpm`. So did a kernel verified by the Option
ROM CA. These CAs sign shims, UEFI programs and option ROMs, never a Linux kernel.

**Change.**

- [src/tgos/policy/wellknown.py](../../../src/tgos/policy/wellknown.py) line 58: `KERNEL_PATH_ROLES = {"shim-vendor",
  "mok", "kernel-signer"}`; line 271: `WellKnownKeys.is_kernel_path_key()`.
- [src/tgos/policy/checks.py](../../../src/tgos/policy/checks.py) lines 957-961: every certificate authority after
  shim's `SbatLevel` that is a known key must have one of these roles. Lines 991-1000: otherwise K-1 fails and names
  the key, its PCR 7 index, the variable it was logged as and its roles.
- [data/wellknown-keys/index.json](../../../data/wellknown-keys/index.json), `semantics.roles`: the text now says this,
  and that K-1 ignores an `option-rom` key only before shim starts (review policy-9).

SB-2 itself is unchanged. It asks whether every boot-path authority is well-known, and Microsoft's UEFI CA is
well-known. The role belongs to K-1, which judges the boot path.

**Why it is safe for honest boots.** In the recorded logs every authority after `SbatLevel` is logged as `MokListRT`
and has the role `shim-vendor` (96 logs) or `mok`, `kernel-signer` and `module-signer` (76 of them also have this one).
10 logs have none: 9 with Secure Boot off, and the fixture `fc45-moksbstate-mokpolicy01`, whose name says that
shim's `MokSBState` was set; it fails K-1 already. See the `facts:` lines of [scan-after.txt](scan-after.txt).

**THEORETICAL.** shim checks the firmware's `db` as well as its own lists, and logs the authority it used through
`tpm_measure_variable()`. Its list of what it has already logged holds only its own measurements, so it logs a `db`
CA again after `SbatLevel`, even if the firmware logged the same CA for shim. If shim did not log it again, the log
would show nothing after `SbatLevel` for the kernel, and K-1 could not see the CA. A firmware that loads an option ROM
after shim starts would now fail K-1. No recorded log does that. It fails closed.

**Tests.** `test_sb2_k1_fails_when_shim_verified_the_kernel_with_a_firmware_db_ca` (Microsoft UEFI CA 2011, Microsoft
UEFI CA 2023, Microsoft Option ROM CA), `test_sb2_the_real_verifier_gives_not_met_for_a_kernel_verified_by_microsofts_uefi_ca`,
`test_sb2_the_real_verifier_gives_not_met_for_a_kernel_verified_by_the_option_rom_ca`,
`test_sb2_the_kernel_path_roles_follow_the_index`.

**After.** K-1 fails and the verifier signs `not_met` (before: `met_on_virtual_tpm`). The auditors' proof test
`test_finding_sb2_kernel_verified_by_microsoft_uefi_ca_via_db_must_fail_k1` passes.

## SB-3: a bound `MokListRT` that cannot be parsed

**Before.** `mok_certificates()` raised `UEFIParseError` out of `evaluate()` for a bound list with trailing bytes. No
signed result was produced.

**Change.** [src/tgos/policy/checks.py](../../../src/tgos/policy/checks.py) lines 882-894: the error is caught. SB-3
fails and says why: the list is bound to PCR 14 but cannot be read, so its entries are not shown to be well-known. The
evidence gets the key `unreadable`. The docstring of `mok_certificates()` (measured.py line 747) says what it raises.

**Tests.** `test_sb3_a_bound_moklist_with_trailing_bytes_fails_sb3_with_the_reason`,
`test_sb3_the_real_verifier_signs_not_met_for_a_bound_moklist_it_cannot_read`.

**After.** SB-3 fails with the parser's reason; the verifier signs `not_met`.

## SB-4: a `shim-vendor-db` leaf enrolled as a MOK

**Before.** SB-3 accepted every leaf with the role `shim-vendor-db` as "shim built-in vendor_db entry", whichever shim
ran. A Fedora shim boot with AlmaLinux's public vendor_db leaf enrolled as a MOK passed SB-3.

**What shim does (THEORETICAL, from memory of shim's `mok.c`, not re-read).** shim rebuilds `MokListRT` at every start
from the `MokList` variable plus what its own binary carries: `vendor_cert`, wrapped in an `EFI_SIGNATURE_LIST` with
shim's owner GUID, and `vendor_db`, added as it is ("wholesale"). It measures the result into PCR 14 as `MokList`.
TGOS binds `MokListRT` to that measurement by SHA-256. So an entry that the running shim does not carry came from
`MokList`, that is, it was enrolled.

**The data that ties them.** It exists. `tools/refvalues.py` reads each shim binary's `.vendor_cert` section and
records every certificate, from `vendor_cert` and from `vendor_db`, as `vendor_certs[].spki_sha256` in
[data/reference/shim-allowlist.json](../../../data/reference/shim-allowlist.json). All 20 entries (16 builds) have it.

**Change.**

- [src/tgos/policy/wellknown.py](../../../src/tgos/policy/wellknown.py): `ShimBuild.vendor_spki` (line 78) and
  `ShimBuild.carries()` (line 84). The loader (line 141, `_vendor_spki()` at line 186) refuses a `vendor_certs` that
  is not a list or an entry without a valid `spki_sha256`. `ShimAllowlist` (lines 108-118) refuses one build listed
  with two different sets.
- [src/tgos/policy/checks.py](../../../src/tgos/policy/checks.py) lines 896-917: a leaf is accepted only if the first
  PCR 4 application is an allowlisted shim that carries it. That is the shim K-1 requires. Otherwise SB-3 fails, and
  the listing says why: the first application is not an allowlisted shim, or the allowlist records no vendor
  certificates for it (fails closed), or the shim that ran does not carry it.
- [tests/test_boot_path.py](../../../tests/test_boot_path.py): `_alma_boot()` now puts AlmaLinux's shim into PCR 4.
  Before, the vector's Fedora shim stayed there: a boot that cannot happen. Its two AlmaLinux tests pass on the old and
  the new code.

**Tests.** `test_sb4_a_vendor_db_leaf_that_the_shim_that_ran_does_not_carry_fails_sb3`,
`test_sb4_the_real_verifier_names_the_enrolled_vendor_db_leaf`,
`test_sb4_without_data_that_ties_the_leaf_to_the_shim_that_ran_sb3_fails_closed` (2 cases),
`test_sb4_the_shim_allowlist_records_each_builds_vendor_certificates`,
`test_sb4_the_loader_refuses_malformed_or_conflicting_vendor_certificates` (4 cases), and the control
`test_control_the_shim_that_carries_the_leaf_mirrors_it_and_sb3_accepts_it`.

**After.** The enrolled leaf fails SB-3 and is named. AlmaLinux's own shim with its own vendor_db still passes SB-3.

**Not covered.** A boot whose first application is not the allowlisted shim now also fails SB-3 for a vendor_db leaf.
K-1 fails for such a boot anyway. No AlmaLinux boot was recorded; the AlmaLinux case rests on the built vectors.

## LOG-1: an unbounded `MokListRT`

**Before.** A bound `MokListRT` was parsed entry by entry without a limit. 100000 minimal entries (1.6 MB) built 100000
objects, used 39.7 MB of heap and gave a 1.1 MB SB-3 detail and a 2.4 MB signed result
([log1-measure.txt](log1-measure.txt)).

**Change.** [src/tgos/eventlog/uefi.py](../../../src/tgos/eventlog/uefi.py):

- line 96: `MAX_SIGNATURE_ENTRIES = 4096`; line 99: `SignatureListTooLong`, a `UEFIParseError`;
- line 108: `_signature_list_headers()` checks every header and counts the entries before any entry is read;
- line 132: `count_signature_entries()` counts from the headers only; line 139: `parse_signature_lists()` builds
  entries only after the headers passed.

**Why 4096.** The recorded `MokListRT`s hold 1 or 2 entries. AlmaLinux's shim adds 3 vendor_db entries. The largest
recorded signature database is the lab VMs' `dbx` (`tests/vectors/*/mok/dbx`) with 445 entries; the largest recorded
shim `vendor_dbx` has 379. 4096 is about nine times the largest and leaves room for many enrolled keys and hashes.
The limit also applies to `tools/wellknown_keys.py`, which reads `db`, `dbx` and shim vendor lists; every list in the
repository is below it.

Beyond the limit, SB-3 fails: "N entries in MokListRT (bound to PCR 14): more than the 4096 that TGOS reads. Its
entries cannot be judged, so they are not shown to be well-known." [checks.py](../../../src/tgos/policy/checks.py)
line 33 sets `SB3_LISTED = 32`: SB-3 names the first 32 entries and adds "and N more" (lines 919-920). The evidence
keeps the first 32 of `not_well_known` and `shim_vendor_db`, and the full count in the new key `not_well_known_count`.
The `devdb` policy in PCR 7 is counted from the headers only (measured.py lines 404-409).

**Tests.** `test_log1_the_parser_reads_at_most_4096_entries_and_builds_none_beyond` (counts the objects built),
`test_log1_the_real_verifier_answers_a_huge_bound_moklist_with_a_short_signed_failure` (checks sizes),
`test_log1_the_sb3_listing_names_the_first_32_entries_and_counts_the_rest`,
`test_log1_a_huge_devdb_policy_is_counted_without_building_its_entries`. None measures time or memory.

**After.** With 100000 entries: 0 entries built, 6.2 MB of heap (3.9 times the list's size), a 152-byte
detail, a 15143-byte signed result, 0.04 s. With 1500000 entries (24 MB): 0 built, 95.8 MB of heap,
0.26 s. The heap figures come from `tracemalloc` in [log1_measure.py](log1_measure.py); they are not a test. The
verifier's limit on the request size is not part of this fix.

**A change in every result.** The new SB-3 evidence key `not_well_known_count` adds 27 bytes to each signed result
(13697 to 13724 bytes for the genuine vector).

## CMD-3: the verdict counted unknown statuses as satisfied

**Before.** `eac_v2_verdict()` treated every status other than `fail` and `unknown` as satisfied: `"error"`, `""`,
`None`, `"PASS"`. No code writes such a status today.

**Change.** [src/tgos/policy/checks.py](../../../src/tgos/policy/checks.py) line 32: `SATISFIED = (PASS, WARN, NA)`.
Lines 1544-1545: a check whose status is not `fail` and not in `SATISFIED` is listed as `unverified`, and the verdict
is `not_met`.

**Tests.** `test_cmd3_only_pass_warn_and_na_satisfy_the_verdict` (`"error"`, `""`, `None`, `"Fail"`, `"PASS"`,
`"pass "`, `0`, `"warning"`) and the control `test_control_the_known_states_keep_their_meaning` (5 cases).

## Before and after over the recorded logs

[policy_scan.py](policy_scan.py) evaluates every recorded event log: 6 under `tests/vectors/`, 3 under
`tests/fixtures/eventlogs/`, 94 under `evidence/M6/` and 3 evidence files under `evidence/fixes/`. All are lab VM logs
(VIRTUAL); the repository holds no event log from the development PC. For each log it prints MB-1, MB-2, SB-1, SB-2,
SB-3, K-1 (status and a hash of the detail) and the verdict, with a virtual TPM and a good quote.

```
python3 -I evidence/audit-2026-12-15/fixes/policy_scan.py OLD_TREE . > scan-before.txt   # src/ and data/ as at e091fe0
python3 -I evidence/audit-2026-12-15/fixes/policy_scan.py . . > scan-after.txt
```

[scan-before.txt](scan-before.txt) and [scan-after.txt](scan-after.txt) are byte-identical: 106 logs, 11
`met_on_virtual_tpm`, 95 `not_met`. No status and no detail changed, so there is no difference to explain. The facts
behind this: no recorded log has a PCR 7 event that the policy skips (SB-1); every authority after `SbatLevel` has a
kernel-path role (SB-2); no recorded `MokListRT` holds a `shim-vendor-db` leaf (SB-4); every bound `MokListRT` parses
and holds at most 2 entries (SB-3, LOG-1). The scan was run again after the last code change and gave the same output.

## The auditors' proof tests

[proof-tests-on-fix.txt](proof-tests-on-fix.txt): the unchanged proof tests in `proof-tests/measured/`,
`proof-tests/eventlog/` and the CMD-3 cases in `proof-tests/checks/` pass on the fixed tree, 16 of 16: SB-1 (6 cases),
SB-2, SB-3 (2), SB-4, LOG-1 and CMD-3 (5). The other 16 cases of `proof-tests/checks/test_cmd_userspace_views.py` are
CMD-1 and CMD-2. They test `cmdline.py`, which another part fixes; on this branch they still fail.

## What is not shown

- Nothing here ran on real hardware or in the lab. The fixes are not in an image.
- shim's mirroring of `vendor_cert` and `vendor_db` into `MokListRT`, and shim logging a `db` CA again after
  `SbatLevel`, are THEORETICAL: taken from memory of shim's source, not re-read or observed in a log.
- No recorded log contains a relabelled authority, a kernel verified by a `db` CA, an enrolled vendor_db leaf or an
  oversized `MokListRT`. These cases are built by the tests.
- The two SB-1 cases under "Not covered" remain.

## Document changes needed (not made here)

- `docs/security-invariants.md`: INV-11 (K-1 accepts only `shim-vendor`, `mok` or `kernel-signer` after `SbatLevel`;
  SB-2 and K-1 fail on every skipped PCR 7 event; SB-3 accepts a vendor_db leaf only from the shim that ran, through
  `vendor_certs` in the shim allowlist), INV-20 (at most 4096 entries or lists read from `MokListRT` and `devdb`; SB-3
  names at most 32 entries), INV-21 (an unreadable bound `MokListRT` makes SB-3 fail with the reason), INV-02 (only
  `pass`, `warn` and `n/a` satisfy the verdict). Each with the test names above.
- `evidence/audit-2026-12-15/README.md`: the State column of SB-1, SB-2, SB-3, SB-4, LOG-1 and CMD-3.
- `docs/attestation-protocol.md`, the K-1 list (line 429 onwards): the role rule after `SbatLevel`.
- `docs/threat-model.md`: the SB-2 and SB-3 rows, and row D of review policy-9 (line 113): an `option-rom` authority
  still never counts as a boot CA, and after `SbatLevel` it now makes K-1 fail.
- `docs/known-issues.md` (the SB-1 residuals, if kept), `docs/status.md` (the 0.1.8 list), and a new row in
  `DEVELOPMENT.md` section 4.
- Readers of the signed result: SB-3's evidence has the new key `not_well_known_count`, and its lists hold at most 32
  names.
