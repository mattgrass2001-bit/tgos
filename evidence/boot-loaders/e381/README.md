# E-381: Fedora's GRUB security update on TGOS's GRUB list; SB-5 names the fixes a listed GRUB lacks

Decision [D-183](../../../docs/decisions.md#d-183). Requirement `TGOS-SB-5`. Known issue KI-211. Level: **UNIT**. Done in
a cloud container on `dev` after E-380 (base `ca72ef4f`), on 2026-12-22. Nothing here ran on a PC or in a lab VM.

## What was found

- On 2026-12-08 the GRUB 2.18~rc1 announcement named 16 CVEs ([announcement.txt](announcement.txt)). For two of them,
  CVE-2026-136524 (dyncmd) and CVE-2026-136678 (XFS), it says that they run code under Secure Boot.
- Fedora ported the fixes to GRUB 2.12 as grub2-2.12-84.fc45, a security update of type "high", stable on 2026-12-21
  01:06 UTC ([fedora-update.txt](fedora-update.txt)). The 16 CVE ids in its notes are the announcement's 16.
- `data/reference/grub-allowlist.json` listed only 2.12-81 and 2.12-83. An image built on a base with 2.12-84 would fail
  the build's "shim and GRUB builds are in the reference lists" step. A PC whose EFI partition got 2.12-84 would fail
  K-1 and MB-2.
- Fedora's GRUB declares SBAT generation `grub,5`, in 2.12-84 too, and so do Fedora's sources for f45 and rawhide.
  shim's published levels from `2025112400` on revoke `grub` below 6, and the newest below 7 ([sbat.txt](sbat.txt)).
  That is KI-211.

## What changed

1. **The 2.12-84 entry.** The package was fetched from Fedora's koji, signed copy. Then
   [tools/rpm_verify_unpack.py](tools/rpm_verify_unpack.py) did four things:
   - read the RPM header;
   - verified the header's OpenPGP signature with `gpgv` against only the Fedora 45 primary key;
   - checked the payload's SHA-256;
   - unpacked the payload's files (regular files and directories only, no links).

   The key is byte-identical to the one in Fedora's `fedora-repos` sources, and its fingerprint is the one Fedora's
   key page lists ([key-check.txt](key-check.txt)). The tool's output is in [package-check.txt](package-check.txt).
   `tools/refvalues.py add-grub` then added the build ([add-grub.txt](add-grub.txt)): it is signed under
   `fedora-secure-boot-ca-20200709`, and `verify-grub --root` over the unpacked files gives "3 allowlisted GRUB
   builds" and "OK".
2. **`lacks_fixes`.** 2.12-81 and 2.12-83 now name FEDORA-2026-42f7acc23b, its 16 CVE ids, the day 2026-12-08, and
   2.12-84 as the build with the fixes ([grub-lacks-fixes.txt](grub-lacks-fixes.txt)). These come from three code
   changes:
   - the new command `tools/refvalues.py grub-lacks-fixes`;
   - `verify-grub`, which checks the field;
   - `measured.grub_flaws()`, which reads it with bounds (16 advisories, 64 CVE ids each, printable lines, ASCII digits,
     https with a host).
3. **SB-5** (`checks.grub_fixes_check`) reads the GRUB in the TPM-bound PCR 4 boot path:

   | Result | When |
   |---|---|
   | WARN | the GRUB lacks fixes |
   | PASS | the GRUB lacks none |
   | n/a | no listed GRUB |
   | UNKNOWN | another installed list names fixes for it in a form this version cannot read |

   SB-5 is not in `VERDICT_CHECKS`. The dashboard shows it with the Secure Boot checks.
4. **Local appraisal joins every installed deployment's list and `/etc/tgos/grub-allowlist.d`.** The fixes a build
   lacks are joined from all of them, the CVE ids of one advisory too. An extra list whose field cannot be read keeps
   its builds for K-1.

## Results

| What | Result | File |
|---|---|---|
| `tests/test_grub_fixes.py` on the change | 65 passed | `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_grub_fixes.py` |
| The same tests on `ca72ef4f` (E-381's evidence files copied in) | 62 failed, 3 passed. The 3 check facts that held before | [old-code.txt](old-code.txt) |
| Planted faults ([tool](tools/planted_faults.py)) | 40 of 40 caught | [planted-faults.txt](planted-faults.txt) |
| Genuine vectors | `fc45-generic` (2.12-81), `tgos-0.1.8-protected` and `tgos-dev-protected` (2.12-83) give SB-5 WARN; `fc45-uki` gives n/a; the verdict and every other check are the same with and without the field | tests |
| The real verifier (SimTPM, genuine 0.1.8 protected log) | the signed result holds SB-5 WARN; state `met_on_virtual_tpm` | `test_the_real_verifier_shows_sb5_in_its_signed_result` |
| The whole suite | 8790 passed, 112 skipped | [suite.txt](suite.txt) |

## Review

An independent reviewer (another model, given the change and not this record) read it and reported nine points. All
were taken.

| Point | Finding | What was done |
|---|---|---|
| RG81-1 | An extra list with a field this code cannot read was skipped as a whole, so its builds could fall out of K-1 after a rollback | Such a list keeps its builds; the build records the list (`fixes_unread`), and SB-5 says so (UNKNOWN when nothing else is known) |
| RG81-2 | `add-grub` run again for a listed build dropped `lacks_fixes` | It keeps the field; test |
| RG81-3 | The join kept the first list's CVEs for an advisory that a later list names with more | CVE ids of one advisory are joined, within the bound; test |
| RG81-4 | The remediation said to update, while no TGOS version carries 2.12-84 | It says nothing is needed for the verdict, and to install an update once one carries the fixed GRUB |
| RG81-5 | Many drop-ins could make SB-5's evidence large | At most 8 advisories and 20 CVE ids each are listed, with `advisory_count` |
| RG81-6 | No source for the day 2026-12-08 or for the key file | [announcement.txt](announcement.txt), [key-check.txt](key-check.txt) |
| RG81-7 | Documents still said 2 GRUB builds, and lacked SB-5 | build-and-test, requirements matrix, architecture, status, threat model, the reference README, the Protected Gaming Mode guide |
| RG81-8 | Tests missing: unbound log, the verifier, a revised advisory, builds named only by extra lists, `add-grub`, another package's version | Added |
| RG81-9 | Non-ASCII digits, DEL and bidi characters, lone surrogates, `https://` without a host, a non-object item in `grub-lacks-fixes` | All refused; tests |

## Not shown

- No TGOS image carries 2.12-84 yet. So no start has booted it, no SB-5 PASS was seen outside the unit tests, and the
  bootupd copy of a new GRUB to the EFI partition was not watched.
- KI-211 is a risk from published data. No PC with a newer `SbatLevel` was tried.
- Nothing marks the next GRUB fix by itself: whoever lists a fixed build must run `grub-lacks-fixes`.
- The shim list has no such field.
