# The firmware's dbx compared with Microsoft's list of revocations (E-106, D-081, KI-74)

2026-12-15, **UNIT**, with the lab's logs as **VIRTUAL** data. Made in a cloud container without firmware, a TPM, Windows or GTK, on `dev`
after PR 56. No real PC's dbx was read.

## What was built

dbx is the firmware's list of boot programs and certificates that Secure Boot refuses. `src/tgos/status/sbcerts.py` (the module of the
2023 certificates, D-080) now also reads dbx and compares it with Microsoft's own list for 64-bit x86 PCs:

- **Microsoft's list.** `src/tgos/status/dbxlist.py` is made by `tools/gen-dbx-list.py` from
  `PreSignedObjects/DBX/dbx_info_msft_latest.json` in `microsoft/secureboot_objects`, commit `81b51ff1a4bc` (dated 2026-12-01; still the
  head of `main` on 2026-12-15; its x64 hashes last changed on 2026-09-01). The generator refuses a file with another SHA-256, so the data
  changes only on purpose. A copy of the file, and of Microsoft's licence (BSD-2-Clause-Patent), is in `tests/fixtures/secureboot-dbx/`; a
  test checks that the module is exactly what the generator makes of it.
- **Required and optional.** The list has 445 Authenticode hashes for x64. It marks 154 of them `"isOptional": "true"`: 151 Windows boot
  managers signed under Windows Production PCA 2011 and three Canonical GRUB files. Microsoft's signed dbx update for x64 under the 2023
  KEK (`PostSignedObjects/SignedByKEK2023/dbx_x64.efiauth2`, also in the fixtures) holds exactly the other 291 (a test reads it). So a
  missing one of the 291 is a warning (`DBX-OLD`), the optional ones are only counted, and a PC with Microsoft's standard update and
  nothing else gets no warning (a test). Microsoft revokes the PCA 2011 boot managers as a whole with its optional update, which puts the
  certificate itself into dbx; that is the note `DBX-PCA-2011`.
- **Certificates in dbx.** A Microsoft certificate in dbx is named, by its exact bytes. Microsoft UEFI CA 2011 or 2023 in dbx is a warning
  (`DBX-UEFI-CA`): in EDK2's source (DxeImageVerificationLib.c, commit `873230250d05`, lines 1976-1983, `edk2-dbx-rule.txt`) an image
  is refused as soon as any one of its signatures is forbidden by dbx, and TGOS's shim carries one signature under each of the two CAs.
  Windows Production PCA 2011 in dbx is information, or a warning when db is read and lacks Windows UEFI CA 2023. Other Microsoft
  certificates are information (`DBX-REVOKED`).
- **Other entries** (the maker's hashes, Windows' version floors, anything else) are counted, never named.
- **Where.** `tgos status` (a `dbx:` line, a clause in the summary, the notes, and the JSON fields `dbx_*` of `secure_boot_certs`), the
  dashboard's card (the line is rebuilt from checked fields; a status compared with another list is not shown), and the Windows pre-check
  (from the measurement log of this start, plus a closing sentence). Only on 64-bit x86 firmware: on another processor, or on 32-bit UEFI
  under a 64-bit kernel (`/sys/firmware/efi/fw_platform_size`), the line says "not compared". No notes inside a virtual machine. Nothing of
  it changes a check, the verdict or an exit code.

## Files

- `edk2-dbx-rule.txt`: the lines of EDK2 that the warning about the UEFI CAs rests on, with the file's SHA-256.
- `lab-logs.py` and `lab-logs.txt`: the dbx of all 91 measurement logs in `tests/vectors/` and `evidence/`. 82 hold all 291 and all 154
  optional ones, nothing else; 9 (Secure Boot off, no keys) have an empty dbx. The six dbx files of the lab VMs
  (`tests/vectors/*/mok/dbx`) hold the same 445 (a test).
- `tests-on-old-code.txt`: `tests/test_secure_boot_dbx.py` (first version, 62 tests) on `dev` before the change: 59 fail; the three that
  pass check only data or that setup mode says nothing about dbx.
- `review-REPORT.md`: the independent review (needs_fixes, 13 findings). All were fixed: the optional revocations (finding 1, high) are kept
  apart; "is empty" is said only of an empty dbx; the texts about EDK2 and about restoring the factory keys now say that they were read or
  inferred and not tried; the note about PCA 2011 claims nothing about a db that was not read; "64-bit x86"; "not compared"; the list's
  date is "as of"; the dashboard refuses a status of another list; 32-bit UEFI is not compared; and tests for each.
- `planted-faults.py` and `planted-faults.txt`: 37 faults planted one at a time in a copy, after the fixes; the tests catch 37 of 37.
- `unit-tests.txt`: the whole suite after the change.

## Not shown

- Any real PC's dbx, on Linux or Windows.
- Whether Windows Update, `fwupdmgr update` or a BIOS update fills a dbx on a TGOS PC **[UNTESTED]**.
- Whether a real firmware refuses TGOS's shim when one of its two CAs is in dbx: read in EDK2's source, not tried, not even in the lab's
  OVMF **[UNTESTED]**. Microsoft has written that some firmware checks only one of several signatures (`research/R5-secure-boot-chain.md`).
- What restoring the factory keys does to a PC that Windows Update has changed (inferred, **[UNTESTED]**).
- Revocations stored as `EFI_CERT_X509_SHA256` entries (a certificate's TBS hash): counted as other entries, never named (KI-74).
