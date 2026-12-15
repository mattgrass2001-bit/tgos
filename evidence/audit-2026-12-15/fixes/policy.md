# Policy fixes for the audit of 2026-12-15: SB-1, SB-2, SB-3, SB-4, LOG-1, CMD-3

Branch `local/fix-policy`, based on `e091fe0` (dev `37794b8` plus the audit record). The findings are in
[../README.md](../README.md). This record covers only the policy part: `src/tgos/policy/checks.py`,
`src/tgos/policy/measured.py`, `src/tgos/policy/wellknown.py`, `src/tgos/eventlog/uefi.py` and
`data/wellknown-keys/index.json`. Other parts fix `cmdline.py` (CMD-1, CMD-2), `tpm/`, `verifier/`, `cli.py` and
`agent/`.

Line numbers are those of the branch after the second round (the last section).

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

An independent review then found two more residuals and four test gaps. The second round fixes them and adds 40 tests
(the file now has 87; the whole suite gives `2181 passed, 50 skipped`): see
[Independent review and second round](#independent-review-and-second-round).

## SB-1: a relabelled PCR 7 authority

**Before.** The event type is not covered by the digest. `interpret()` skipped four kinds of PCR 7 event and only
recorded an MB-2 anomaly: an `EV_SEPARATOR` with data other than zero, a second PCR 7 separator, a configuration event
after the separator, and a second configuration event with the same name. An authority relabelled as one of these
was not read as an authority. SB-2 passed and named only the well-known authorities.

**Change.** [src/tgos/policy/measured.py](../../../src/tgos/policy/measured.py):

- lines 303-313: a PCR 7 separator with data other than zero, or one that is not the first, is added to
  `pcr7_unexplained`;
- lines 317-327: a configuration event after the separator, and a second configuration event of the same name, are
  added to `pcr7_unexplained`;
- lines 433-442: the same for an SPDM device policy (`devdb`) after the separator or a second one. A device authority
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
  106), so a relabelled `db` authority is always the second `db` event, which now fails. In the recorded logs, 0 of
  376 authority events come before the first PCR 7 separator. (The first round said here that the TCG PC Client
  Platform Firmware Profile puts the PCR 7 separator before every authority. That was from memory and too strong: an
  option ROM's authority may come before it. The second round narrowed this case to `db`; see the last section.)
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
evidence gets the key `unreadable`. The docstring of `mok_certificates()` (measured.py line 788) says what it raises.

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
The `devdb` policy in PCR 7 is counted from the headers only (measured.py lines 445-450).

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
- The two SB-1 cases under "Not covered" remain. The second round narrowed the first one (last section).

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

## Independent review and second round

An independent reviewer, who did not write the first round, tried to break it at `2dd667d`. Their tests, scripts and
outputs are in [../review/policy/](../review/policy/README.md). Verdict: needs fixes (small). They found two residuals,
RP-1 and RP-2, and four planted faults that the first round's tests did not notice. All are fixed here. **Level: UNIT**,
as above: nothing ran on real hardware or in the lab.

| Finding | State | Change | Tests (in [tests/test_audit_policy.py](../../../tests/test_audit_policy.py)) |
|---|---|---|---|
| RP-1 (medium, THEORETICAL) | Fixed | Also unexplained: a PCR 7 configuration event for a variable that firmware does not measure, shim's `SbatLevel` before the PCR 7 separator, and a log without a PCR 7 separator | `test_rp1_*` (6 tests, 13 cases) and a control |
| RP-2 (low) | Fixed | Every certificate subject and issuer is cut to 256 characters, with its length | `test_rp2_*` (3 tests, 5 cases) |
| Test gaps (mutants M4, M6, M10, M15) | Fixed | The reviewer's `test_holds_*` tests, ported, and one more for M4 | `test_holds_*` (11 tests, 21 cases) |

### RP-1: a relabelled authority before a late PCR 7 separator

**Before.** `interpret()` takes a configuration event before the PCR 7 separator as configuration. It reads
`SecureBoot`, `PK`, `KEK`, `db` and `dbx` and ignored any other name. The first round made a configuration event after
the separator, or a second one of the same name, unexplained. If firmware measures the PCR 7 separator late or never,
shim's kernel authority relabelled as configuration is "before the separator" and the first event named `MokListRT`.
It was read and ignored. In the reviewer's case Microsoft UEFI CA 2011 was enrolled as a MOK and verified the kernel.
Relabelled, it let SB-2, SB-3, K-1 and MB-2 pass, and the real verifier signed `met_on_virtual_tpm`
([policy-review-tests-before.txt](policy-review-tests-before.txt)). No firmware is known to measure the separator so
late.

**What firmware measures.** Read on 2026-12-15:

- EDK2 ([TCG Trusted Boot Chain in EDK II](https://tianocore-docs.github.io/edk2-TrustedBootChain/draft/3_TCG_Trusted_Boot_Chain_in_EDKII.html),
  and `MdeModulePkg/Universal/Variable/RuntimeDxe/Measurement.c`, `mVariableType`): `SecureBoot`, `PK`, `KEK`, `db`
  and `dbx` always (an empty entry when absent), `dbt` and `dbr` when present. The PCR 7 separator follows them at
  once, before ReadyToBoot: it "must be between secure boot policy configuration measurement and image verification
  authority measurement". When one of them is written later, EDK2 measures it again; the first round already makes
  such an event after the separator unexplained.
- U-Boot (`lib/efi_loader/efi_tcg2.c`, `secure_variables`): the same seven names, with PCR 7. `DeployedMode` and
  `AuditMode` go to PCR 1.
- The TCG PC Client PFP: not re-read. The copy that was fetched ended before section 3.3.4. Its list is taken from
  memory.
- The recorded logs (106, all VIRTUAL): exactly `SecureBoot`, `PK`, `KEK`, `db` and `dbx`, once each. Each has a PCR 7
  separator, and each has shim's `SbatLevel` after it.

**Change.** [src/tgos/policy/measured.py](../../../src/tgos/policy/measured.py):

- line 171, `PCR7_CONFIGURATION`; lines 329-336: a configuration event for any other variable is an MB-2 anomaly and
  goes to `pcr7_unexplained`, wherever the separator is. This is the reviewer's sketch
  ([rp1-fix-sketch.patch](../review/policy/rp1-fix-sketch.patch)). shim logs its authorities as `MokListRT`, `Shim`,
  `vendor_db`, `SbatLevel`, `MokSBState` (seen in the fixture `fc45-moksbstate-mokpolicy01`) and `db`. Only `db` is a
  firmware name, and a second `db` configuration event already fails.
- lines 355-361: shim's first `SbatLevel` before the PCR 7 separator is an anomaly and unexplained. Firmware measures
  the separator before any boot application runs, so a separator after shim's first PCR 7 measurement is late or
  relabelled, and configuration can no longer be told from authorities.
- lines 396-400: a log with PCR 7 events but no PCR 7 separator: an anomaly, and unexplained ("no PCR 7 separator").

SB-2 and K-1 fail on these through the existing rule ([checks.py](../../../src/tgos/policy/checks.py) lines 836 and
1001); MB-2 fails on the anomalies.

**Why not "every authority before the separator is unexplained".** The reviewer suggested it and found that it breaks
two tests in [tests/test_boot_path.py](../../../tests/test_boot_path.py):
`test_option_rom_authority_warns_and_is_excluded_from_k1[before the PCR 7 separator]` and
`test_missing_firmware_db_authority_fails_k1_and_dedup_is_handled`. They break on purpose. Reviews policy-5 and
policy-9 allowed firmware to verify a device's option ROM before it measures the PCR 7 separator. The `db` authority logged then can be
the only one for that CA, because firmware logs each authority once. [docs/requirements-matrix.md](../../../docs/requirements-matrix.md)
(EAC-3) says the same. A user's public report on ASUS's ROG forum
([thread](https://rog-forum.asus.com/t5/intel-700-600-series/tpm-pcr7-binding-fails-due-to-firmware-breaking-tcg-spec/td-p/919252))
shows such a log on a physical board: a `db` authority (an image hash) before the PCR 7 separator, Windows' authority
after it. It was not checked here. EDK2 and all 106 recorded logs put the separator before every authority, so the
broad rule would pass every recorded log. It would also fail firmware like that, and only physical logs can show how
common it is. The rule chosen requires the separator only before shim, and every firmware described above measures it
before the first boot application. An option ROM's authority before the separator keeps its WARN: the two tests pass.

**Tests.** `test_rp1_an_own_mok_relabelled_as_configuration_fails_sb2_without_an_early_separator` (the separator after
the kernel authority, or none), `test_rp1_a_kernel_verified_by_microsofts_uefi_ca_as_a_mok_is_not_hidden_by_relabelling`
(the same two),
`test_rp1_the_real_verifier_signs_not_met_for_microsofts_uefi_ca_relabelled_before_a_late_separator`,
`test_rp1_a_configuration_event_for_a_variable_firmware_does_not_measure_fails_sb2` (`MokListRT`, `Shim`,
`vendor_db`, `SbatLevel`, with the separator where firmware put it: the name rule alone),
`test_rp1_a_pcr7_separator_after_shims_sbatlevel_or_none_fails_sb2_and_k1` (3 cases, nothing relabelled: the separator
rules alone), `test_rp1_a_log_without_a_pcr7_separator_fails_sb2_also_without_shims_sbatlevel`, and the control
`test_control_the_secure_boot_variables_that_firmware_measures_stay_configuration` (`dbt` and `dbr` before the
separator change nothing).

**After.** Each case fails SB-2 and K-1. The real verifier signs `not_met` where it signed `met_on_virtual_tpm`.

**Not covered (THEORETICAL).** A `db` authority relabelled as the first `db` configuration event still reads as
configuration. That needs firmware that measures no `db` configuration and measures the separator after the option
ROMs; EDK2, U-Boot and every recorded log measure `db`. Firmware that measures another variable as PCR 7
configuration, or the separator after the first boot application, would now give `not_met`: it fails closed. None is
known.

### RP-2: subjects of any length in SB-2, SB-3 and K-1

**Before.** SB-3 named at most 32 entries, each at full length. SB-2 (its detail and the evidence keys `unknown`,
`option_rom` and `spdm_device_authorities`), K-1 (`db_authorities`) and the verifier's `boot.authorities` also name
subjects. [rp2_measure.py](rp2_measure.py) ([rp2-measure.txt](rp2-measure.txt)) measured it on `2dd667d`:

- 30 `MokListRT` certificates whose subjects have about 190,000 characters each (6.4 MB): an SB-3 detail of 5,760,961
  characters, 5,760,940 bytes of SB-3 evidence and a signed result of 11,535,362 bytes;
- one PCR 7 authority with such a subject: an SB-2 detail of 192,147 characters, or 192,410 bytes of K-1 evidence for
  a certificate that carries Microsoft's key.

**Change.** [src/tgos/policy/measured.py](../../../src/tgos/policy/measured.py) line 174, `TEXT_LIMIT = 256`; line
240, `cut()`; line 277: a certificate's subject and issuer are cut where the authority is built, to 256 characters
followed by "… [N characters]". SB-2, SB-3, K-1, the SPDM disclosure and the verifier's `boot.authorities` all read
them from there. No decision reads a subject: keys are matched by the SHA-256 of their public key. Why 256: the longest
subject among the well-known keys has 189 characters (AlmaLinux's SSL.com EV code-signing leaf), the longest in the
recorded logs and MOK lists 106. Variable names need no cut: the event log parser refuses names longer than 1024
characters ([src/tgos/eventlog/uefi.py](../../../src/tgos/eventlog/uefi.py) line 69).

**Tests.** `test_rp2_the_sb3_listing_cuts_each_name`,
`test_rp2_the_real_verifier_signs_a_short_result_for_a_moklist_of_long_names`,
`test_rp2_sb2_and_k1_cut_long_certificate_subjects` (an unknown certificate, a certificate with Microsoft's key, an
SPDM device authority).

**After.** SB-3 detail 8,521 characters, evidence 8,650 bytes, signed result 30,782 bytes (the genuine boot's: 13,465,
unchanged). SB-2 detail 399 or 751 characters, K-1 evidence 667 bytes.

**Not covered.** Other texts can still be as long as the event that carries them, but not longer: MB-2's evidence
lists every anomaly, SB-4 names the first line of `SbatLevel`, and the verifier's `boot.sbat_level` holds all of it.
These are older code and outside the review's findings.

### The test gaps

The reviewer planted 20 faults ([mutants.txt](../review/policy/mutants.txt)); the first round's tests caught 16. The
reviewer's `test_holds_*` tests catch M6, M10 and M15, none catches M4
([mutants-reviewer-tests.txt](../review/policy/mutants-reviewer-tests.txt)). All of them are ported, with three
changes: the case `EV_NO_ACTION`, which asserted nothing (`or True`), now asserts that PCR 7's replay differs (MB-1
fails); the 4096-certificate test no longer measures time; some names are shorter. One test is new for M4:
`test_holds_a_lone_pcr7_separator_with_data_other_than_zero_fails_sb2`.

### Before and after

- On `2dd667d` ([policy-review-tests-before.txt](policy-review-tests-before.txt); `src/` and `data/` exported with
  `git archive`): 18 failed, every `test_rp1_*` and `test_rp2_*` case; 22 passed, the 21 `test_holds_*` cases and the
  control. The `test_holds_*` pass by design: they are attempts that the first round already stopped.
- On the second round ([policy-review-tests-after.txt](policy-review-tests-after.txt)): the 40 pass;
  `tests/test_audit_policy.py` (now 87 tests) and `tests/test_boot_path.py`: 120 passed, 1 skipped (it needs the
  AlmaLinux package of the lab). The reviewer's own tests, unchanged: their 7 `test_rp*` cases fail, because they
  assert the residuals, and their 20 `test_holds_*` cases pass.
- The whole suite, `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/`: `2181 passed, 50
  skipped in 70.93s`.
- [policy_scan.py](policy_scan.py) on `2dd667d` and on the second round's tree: both outputs are byte-identical to
  [scan-after.txt](scan-after.txt) (SHA-256 `ae84be6c59454d5aa639c22df8c6d6538bdbf781562654e2dbdfc76930e80108`). No
  status and no detail changed, so there is nothing to explain.
- Mutants ([policy-review-mutants.txt](policy-review-mutants.txt), [policy_review_mutants.py](policy_review_mutants.py)):
  the reviewer's 20 are all caught (first round: 16), and so are 5 more planted in the second round's changes (R1 to
  R5).

### Document changes needed beyond the first round's list (not made here)

- `docs/security-invariants.md`, INV-11: SB-2 and K-1 also fail on a PCR 7 configuration event for a variable other
  than `SecureBoot`, `PK`, `KEK`, `db`, `dbx`, `dbt` and `dbr`, on shim's `SbatLevel` before the PCR 7 separator, and
  on a log without a PCR 7 separator (`test_rp1_*`). INV-20: certificate subjects and issuers are cut to 256
  characters (`test_rp2_*`).
- `docs/requirements-matrix.md`, SBVAR (line 81): the PCR 7 separator must come before shim's `SbatLevel`; an option
  ROM's authority may come before it; no other configuration variable.
- `docs/threat-model.md`, row "T: relabel measurements" (line 143): the separator rules and the name rule.
- `docs/attestation-protocol.md` and readers of the signed result: a subject or issuer in SB-2, SB-3, K-1 and
  `boot.authorities` may end with "… [N characters]".
- `docs/known-issues.md`: the narrowed SB-1 residual (a relabelled `db` authority on firmware without `db`
  configuration), if kept, and the texts under RP-2 "Not covered".
- `evidence/audit-2026-12-15/README.md`: a link to the review; and the `DEVELOPMENT.md` section 4 row of this work:
  the review and the second round.
