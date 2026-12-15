# Review of 4be0fa6 (dbx compared with Microsoft's list, D-081 / E-106)

Reviewer: independent, read-only on /tmp/review/repo. Scratch work in /tmp/review/scratch/ (scripts/, mut/, dl/).
Environment: cloud container, Python 3.13.18 (also 3.11.18 for part of the tests). All results are UNIT-level. No real PC and no VM was used.

## Verdict: needs_fixes

The parser, the bounds, the dashboard's validation and the "shown only" rule hold up: I found no crash and no effect on any verdict or exit code.
But the comparison uses the wrong baseline. Microsoft marks 154 of the 445 x64 hashes `"isOptional": "true"`, and its own current signed
dbx updates leave them out. So on a PC that has every standard update from Microsoft, the change shows a WARN that its advice cannot clear.
Several user-facing sentences also state inferences or untried advice as fact.

## Findings

### 1. HIGH: Microsoft's optional revocations are counted as required, so fully updated PCs get a WARN that cannot be cleared
`tools/gen-dbx-list.py:33-36` drops the JSON's `isOptional` field. `src/tgos/status/sbcerts.py:401-415` (DBX-OLD) and
`tools/check-windows-pc.py:264-267` then treat all 445 hashes as hashes "Microsoft has revoked" that a Windows update would install.

Evidence:
- The fixture (byte-identical to upstream 81b51ff) marks exactly 154 x64 entries as optional: 151 Windows boot managers from 2023-05-01
  (signed under Windows Production PCA 2011, "Black Lotus ...") and 3 Canonical GRUB binaries from 2020-07-01.
  `Counter({('true','2023-05-01'): 151, ('true','2020-07-01'): 3})`
- Microsoft's current signed updates at the same commit (`PostSignedObjects/SignedByKEK2023/dbx_x64.efiauth2`, and
  `SignedByKEK2011/dbx_x64_Legacy/dbx_x64_Legacy.efiauth2` plus its two single-hash files) hold 291 hashes. That is the 445 minus exactly those
  154. Microsoft's `scripts/information/signed_binaries_information.md` calls these files "Purely hash based revocations". Only the
  obsolete `PostSignedObjects/DBX/amd64/DBXUpdate.bin` (443 hashes) contains the optional ones.
- I fed that payload to `describe()` (script `/tmp/review/scratch/scripts/scenario.py`):
  `dbx: 291 of the 445 revocations ...; missing: 3 added 2020-07-01, 151 added 2023-05-01`, followed by `[WARN] ... lacks 154 of the 445 boot programs
  that Microsoft has revoked ... still start here while Secure Boot is on ... Microsoft delivers updates of dbx through Windows Update ...`.
  The pre-check's closing then says "keep Windows up to date". Neither Windows Update nor fwupd would add those 154 hashes.
- I added Microsoft's optional `DBXUpdate2024.bin` (it revokes PCA 2011). The same WARN still says the 151 PCA-2011-signed boot managers
  "still start here", while DBX-PCA-2011, in the same output, says they no longer start.
- The lab's OVMF dbx holds all 445, so no test covers this realistic case.

Suggested fix: carry `isOptional` into dbxlist.py. Count and show optional hashes apart from the others, with no WARN for them. Treat
PCA-2011-signed hashes as covered when dbx revokes windows-2011. Add Microsoft's `dbx_x64.efiauth2` payload as a test vector.

### 2. MEDIUM: DBX-OLD says dbx "is empty" when it is not
`src/tgos/status/sbcerts.py:404`: `what = "is empty, so it refuses none of the" if lacking == DBX_KNOWN`. The check `lacking == DBX_KNOWN` is
also true when dbx holds only other entries or revoked certificates. The summary clause (`dbx_clause`) makes that distinction; the note does not.
`/tmp/review/scratch/scripts/empty_note.py`:
```
== PCA 2011 cert only
  line: dbx: none of the 445 revocations ...; revokes Microsoft Windows Production PCA 2011
   DBX-PCA-2011 info The firmware's dbx revokes Microsoft Windows Production PCA 2011, ...
   DBX-OLD warn The firmware's dbx, ... is empty, so it refuses none of the 445 ...
== 3 OEM hashes
  line: dbx: none of the 445 revocations ...; 3 other entries
   DBX-OLD warn The firmware's dbx, ... is empty, ...
```
`test_a_dbx_with_only_other_entries` checks the line and the summary but not the note's text.

### 3. MEDIUM: "does not start here" is an inference from EDK2's source, stated as a fact and not tried
`sbcerts.py:383-387` (DBX-UEFI-CA) and `tools/check-windows-pc.py:261-263` ("so TGOS does not start here while Secure Boot is on").
- The EDK2 reading is correct. At 873230250d, `DxeImageVerificationLib.c` L1976-1983 loops over every WIN_CERTIFICATE and `break`s with
  `IsVerified = FALSE` when `IsForbiddenByDbx` matches any one of them. The pinned anchor lines are right.
- TGOS's shim really carries two separate WIN_CERTIFICATE entries (`test_tgos_shim_carries_a_signature_under_each_certificate`), so EDK2's
  logic applies to it.
- But "here" means this PC's firmware. The project's own research (`research/R5-secure-boot-chain.md:93,421`) cites Microsoft's guidance
  that some firmware checks only one of several signatures. Nothing was tried, not even in the lab's OVMF with UEFI CA 2011 put into dbx.
  The note should say it is inferred, or be marked [UNTESTED]. An OVMF run would give VIRTUAL evidence.
- "and nor do the shims of most other Linux systems" is unverified. After a revocation of UEFI CA 2023, shims signed only under 2011
  still start.

### 4. MEDIUM: untried advice that can stop Windows from starting: "Restoring the factory keys ... brings back the maker's lists"
`sbcerts.py:386-387` and `tools/check-windows-pc.py:262-263`. Restoring factory keys also removes what Windows Update wrote: Windows UEFI CA 2023
in db, KEK 2K CA 2023, and Microsoft's dbx updates.
- If Windows already starts with a boot manager signed under the 2023 CA, and the factory db lacks that CA, Windows no longer starts.
  Microsoft's `PostSignedObjects/Readme.md` warns of the mirror case: applying DBX2024 without the DB update means "the system will not boot".
- If the maker's default dbx itself revokes the CA, the advice does not help at all.
- The appended BitLocker sentence does not cover any of this. The advice is not marked [UNTESTED], and in the pre-check it is the only action
  offered. This project's rule 5 is about exactly this owner's dual-boot PC.

### 5. MEDIUM: the records are missing (expected for a WIP commit, but they block a merge)
- The code cites "decision D-081", but `docs/decisions.md` has no D-081 (`grep -rn "D-081\|E-106" --include=*.md .` finds nothing).
- No E-106 row in DEVELOPMENT.md, no `evidence/secureboot-dbx/README.md` with VIRTUAL/UNIT levels and [UNTESTED] advice, and no update of
  docs/status.md.
- `docs/known-issues.md:84` (KI-73) still says "Not covered: dbx".
- KI-73 should gain the new limits: revocations stored as EFI_CERT_X509_SHA256 (TBS-hash) entries are counted as "other" and never named,
  although EDK2 honours them; an x86-64 kernel on 32-bit UEFI is compared with the x64 list (finding 12).

### 6. LOW: DBX-PCA-2011 makes a claim about db when db is empty or unreadable
`sbcerts.py:389`: `lost = readable["db"] and "windows-2023" not in have["db"]`.
- An empty db gives `warn` and "The firmware's db lacks Windows UEFI CA 2023, so no Windows boot manager starts here". The test at
  `tests/test_secure_boot_dbx.py:248` asserts this, but its comment says the opposite: "db empty: nothing known of it, so no claim that
  Windows cannot start". The D-080 notes skip empty stores (`not empty["db"]`).
- An unreadable db gives `info` with "Windows starts with a boot manager signed under Windows UEFI CA 2023", although db was never read.
- The mutant `lost = "windows-2023" not in have["db"]` (readable ignored) passes every test.

### 7. LOW: inaccurate or unhedged update advice in DBX-OLD (`sbcerts.py:412-414`)
- "Each needs one of Microsoft's keys in the firmware's KEK" also covers "a BIOS update may bring one", which is wrong: the firmware maker
  writes its own dbx without Microsoft's KEK.
- "fwupd offers them" is unhedged. The UEFI-CA-2023 note says "where it offers one". fwupd ships Microsoft's hash-only updates, so it would not
  clear finding 1 either.
- None of this advice was tried (see finding 5).

### 8. LOW: "Microsoft's list of 2026-12-01" is the date of an unrelated commit
`tools/gen-dbx-list.py:21` sets `COMMIT_DATE = "2026-12-01"`. The pinned commit 81b51ff is "pip: bump edk2-pytool-library ...".
The JSON last changed on 2026-10-20 (586ca94, SVNs only), and its x64 hashes on 2026-09-01 (92b433e). The date appears in every line and
note as the list's date. Wording such as "Microsoft's list as of 2026-12-01" would be accurate.

### 9. LOW: "as Microsoft's fix of the BlackLotus flaw (CVE-2023-24932) does in its last step" (`sbcerts.py:391-392`)
Microsoft's repository ships the PCA 2011 revocation together with the SVN floors (DBXUpdate2024.bin, "PCA 2011 and SVN value"), and also
ships a separate DBXUpdateSVN.bin. To my knowledge KB5025885 lists the SVN update as a later step; I could not check this, because
support.microsoft.com is not reachable from here. The cited source `MS_KB` is the certificate-expiry KB, not KB5025885. The JSON's own
"Revoked due to CVE-2023-24932" does support the CVE link.

### 10. LOW: the dashboard ignores the status file's `dbx_known` and `dbx_list_date`
`src/tgos/dashboard/model.py:1281-1293` rebuilds the line with its own `LIST_DATE` and `DBX_KNOWN`. A status written by a tgos with another
list could show, for example, "all 447 revocations in Microsoft's list of <newer date>" while the dbx was compared with only 445. Real risk
is low: /run/tgos is rebuilt at every start, so this needs `--status-file` or a version mismatch. A one-line fix is to compare `dbx_list_date`
with `LIST_DATE` and treat a difference as an odd status.

### 11. LOW: wording
- The line and DBX-OLD say "for 64-bit PCs" (`sbcerts.py:223,410`), but the list is for 64-bit x86 PCs only; Microsoft has an aarch64 list
  too. The error text (`:257`) gets this right.
- On non-x86 machines the line says "dbx: not read: ..." although dbx was read and only not compared.
- DBX-REVOKED (`:399`) says "what is signed only under it does not start". Under the any-signature rule that DBX-UEFI-CA cites, anything
  that carries a signature under it is refused.

### 12. LOW: an x86-64 kernel on 32-bit UEFI is compared with the x64 list
`platform.machine()` is "x86_64" there, but the firmware's dbx holds ia32 hashes, so the result is "lacks 445" plus a WARN. This is rare on
gaming PCs. `/sys/firmware/efi/fw_platform_size` tells the two apart.

### 13. LOW: test gaps
Mutation run (`/tmp/review/scratch/scripts/mutate.py`, 22 planted faults, one at a time): 18 caught, 2 equivalent (dropping
`len(entry.data) == 32`; checking certificates before hashes), 2 missed:
- `lost` ignoring `readable` (finding 6);
- adding `"i686"` to `X64_MACHINES`: only `"i686\n" * 20` is tested.

Also:
- The DBX-OLD note reaches 781 characters (two dates, three-digit count). The dashboard cuts notes at 800 (`_notes`), so a slightly longer
  wording would silently drop the BitLocker sentence. No test pins this.
- No test covers `isOptional` (finding 1) or the note text of finding 2.

## Checked and found sound
- The fixture JSON and License.txt are byte-identical to microsoft/secureboot_objects@81b51ff. Upstream `main` was 81b51ff on
  2026-12-15.
- `gen-dbx-list.py --check` reports `dbxlist.py is current` with `--json` and also after downloading. The tests tie
  JSON_SHA256, the fixture, dbxlist.py and the per-date counts together. A duplicate hash across two dates would fail
  `len(ALL) == len(set(ALL))`.
- The parser bound: `DBX_MAX_ENTRIES = MAX_VARIABLE // 16` cannot be reached by a variable that `read_variable` accepts. A larger dbx in the
  Windows log fails with "cannot be read" before any entry is built. A hash counts whatever its owner, duplicates are not counted twice, and
  other SignatureSizes and list types count as "other".
- Fuzzing (`/tmp/review/scratch/scripts/fuzz.py`): 20,000 mutated, truncated and odd dbx values, machine values, virtualization values,
  Secure Boot states and setup states. `describe()` never raised. The dashboard's rebuilt line always equalled the status line. No
  non-printable character reached a line except from caller-supplied error strings, and the callers pass fixed texts. The dashboard strips
  `\x1b` and caps lines at 300 characters (tested).
- "Shown only": the diff touches nothing in src/tgos/policy, data/ or the verifier (0 diff lines). The `tgos status` exit code is unchanged
  (tested), and the pre-check adds INFO lines only, never a FIX.
- Python 3.11: sbcerts and the pre-check import, and the 48 sbcerts/dbx tests that do not import the dashboard pass. On 3.11 the dashboard
  model and `test_secure_boot_dbx.py` fail to import, because of `src/tgos/policy/checks.py:385` (an f-string that needs 3.12). That line is
  older than this change.
- `git diff f8dd068 4be0fa6` passes the personal-data grep from CLAUDE.md with no hits.
