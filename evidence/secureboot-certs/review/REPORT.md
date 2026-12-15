# Independent review of the Secure Boot certificate check (E-105, D-080)

2026-12-15. The reviewer was an independent agent that had not written the code. It read the change (commit 7a857b1 against `dev`
5145914), attacked it with fuzzing and planted faults in a copy, and checked the texts against their sources. It did not
edit the repository. Its verdict: **needs_fixes**. Below, first what was changed for each finding, then its report as it was given.

## What was changed

| # | Finding | Change |
|---|---|---|
| 1 | A false "setup mode": an empty efivarfs (not mounted, for example in a container) and lists missing from the Windows log were read as "no keys" | `read_linux()` reads `SetupMode`, and a directory without the `SecureBoot` variable is "efivarfs is empty or not mounted" (not read). `describe()` claims setup mode only when `SetupMode` says so, or, without it, when PK was read and is empty and Secure Boot is off. The pre-check passes "not in the measurement log of this start" for a variable that is not in the log or fails its digest. A PK-less firmware with lists says "(setup mode: no Platform Key)". Tests for each. |
| 2 | The dual-signature claim cited a file that does not say it | The claim is now tested: `test_tgos_shim_carries_a_signature_under_each_certificate` reads `tests/fixtures/shim/fedora-45-shim-x64-16.1-7.shimx64.efi.gz` (the shim of TGOS's image) and finds two signatures, one under UEFI CA 2011 and one under UEFI CA 2023. `data/wellknown-keys/index.json` records that the second verifies under the 2023 certificate with `sbverify` (the `second_source` of `microsoft-uefi-ca-2023`). The docstring and D-080 cite both. |
| 3 | The KEK advice was wrong ("only the maker can add it"; "only the owner of the Platform Key can") | KEK-2023 now says that the firmware takes a new KEK only when it is signed with its Platform Key, which usually belongs to the maker, and names a BIOS update, Windows Update and fwupd (a KEK update the maker signed). KEK-MICROSOFT now says that Microsoft's signed updates of db and dbx cannot be installed and only the holder of a key in KEK can change them. Adding a KEK in firmware setup is not advised: it is untested here. |
| 4 | "Windows Update adds it" was stated as certain | "on most PCs ..., in stages" (KB5062710: "Most Windows devices will receive the updated certificates automatically"). |
| 5 | The option ROM sentence is not in a cited source | Reworded as how Secure Boot works ("firmware runs only option ROMs signed under a certificate in db"), with "TGOS has not seen such a card"; D-080 and KI-73 call it inferred. |
| 6 | The pre-check's closing sentence could point at lines that were not printed | `assess()` stores the certificates in `facts["sb_certs"]` only when it prints their lines; `closing()` reads that, as it reads the TPM and board blocks. A test with no log, an unusable log, no PCRs and no TPM. |
| 7 | The registry line said the same for every status, and "keep Windows up to date" when Windows already reported `Updated` | The line is worded by status (`Updated`, `InProgress`, `NotStarted`, other). When the status is `Updated` and this start's log lacks a certificate, the line and the closing sentence say to restart and run the check again. Tests for each status. |
| 8 | The records were missing | D-080, E-105, KI-73, rows in `docs/status.md` and `docs/architecture.md`, `docs/requirements-matrix.md` (WIN-1, TGOS-FW-1), `docs/anti-cheat-trust-gap.md`, this folder. |
| 9 | Two docstrings claimed too much | The dashboard's docstring now says that an error text is shown, shortened. `describe()` takes any `stores` and `virtualization` without raising (guarded, tested). |
| 10 | The registry test did not test the cut to 40 characters | It checks that 41 do not appear. |

The reviewer's planted faults that the tests missed (F3 to F7, F20 to F27, F29, F32) each got a test. After the fixes, the faults were
planted again with the code as it now is (`../planted-faults.py`, output `../planted-faults.txt`): 37 of 37 are caught, including five new
ones for the fixes (F6b, F33, F34, F35, F37).

## The reviewer's report

> **Verdict: needs_fixes.** The matching code is sound and the hashes are right. Four user-facing texts claim more than their sources
> say, the "setup mode" result can be false, and the decision record and docs that the code cites are missing. Nothing in the repository
> was edited.
>
> **What held up**
> - **Hashes:** all 7 SHA-256 values in `CERTS` match the fixture files and the files I downloaded myself from
>   www.microsoft.com/pkiops/certs. Re-running `evidence/secureboot-certs/fetch.py` gives "21 of 21 equal to the table". The expiry dates in
>   the docstring match each certificate's notAfter.
> - **Robustness:** 5,000 mutated signature lists made `read_store` raise nothing and report no certificate that was not there. A list of
>   4,096 entries and a single 256 KiB entry were both fast and used little memory. Hash entries, X509_SHA256 entries, a non-zero list
>   header size, duplicate entries and a Microsoft certificate in the wrong store were all handled correctly. 3,000 mutated measurement
>   logs: no exception escaped `assess()` or `closing()`, and the exit status never changed.
> - **Dashboard:** it uses plain `Gtk.Label` (no markup), and the notes are filtered the same way as `build_tpm`/`build_board`.
> - **Other checks:** the module loads with the standard library only (`python3 -S`), the personal-data grep of the diff is clean, and the
>   existing tests pass.
>
> **Findings**
>
> 1. **Medium: false "setup mode".** "Not there" is treated the same as "empty". On Linux, if efivarfs is not mounted (for example in a
>    container), `/sys/firmware/efi/efivars` is still there as an empty directory, so `isdir` passes; the output then says "the firmware
>    has no Secure Boot keys (setup mode)" and adds the NO-KEYS advice. In the Windows pre-check, if the PK, KEK and db entries are missing
>    from the log or fail their digest check, it prints "Secure Boot: on" and then "...so Secure Boot cannot be on". When only PK was
>    deleted, `keys == "none"` drops the "(Secure Boot is off)" suffix and setup mode is never named. Fix: read `SetupMode`, or treat a
>    directory without `SecureBoot-...` as "efivarfs empty or not mounted"; in the pre-check, pass an error text for a variable that is not
>    in the log; claim setup mode only when `secure_boot != "on"`.
> 2. **Medium: the dual-signature claim cites the wrong source.** `data/wellknown-keys/index.json` never says the shim is dual-signed; it
>    only calls Fedora 45's shim-x64-16.1-7 "Microsoft-signed". The only source in the repository is research/R5, which relies on Fedora
>    Magazine. No evidence shows the binary itself. Fix: cite R5 and say the binary was not checked, or check the image's `shimx64.efi`
>    and record the result.
> 3. **Medium: the KEK advice is wrong.** "Only the maker of the PC or board can add it" is not right: fwupd distributes "the
>    vendor-specific `KEK` and the generic Microsoft `db`"; key management in firmware setup can usually add a KEK without a PK signature
>    [UNTESTED]; KEK-MICROSOFT says "only the owner of the firmware's Platform Key can", but KB5062710 says "Any entity with a KEK can
>    update the DB and DBX." Fix: name fwupd and firmware setup, and fix the KEK-MICROSOFT sentence.
> 4. **Low/medium: "Windows Update adds it" is stated as certain.** KB5062710 says "Most Windows devices will receive the updated
>    certificates automatically"; the "act now" post describes a gradual rollout and says PCs with Secure Boot off may not get them. Fix:
>    "on most PCs that run Windows, in stages".
> 5. **Low: the option ROM behaviour is not in any cited source.** Fix: mark the sentence as an inference [UNTESTED].
> 6. **Low: the closing sentence can point at nothing.** `closing()` parses the log again by itself; when `assess()` returned early (for
>    example `pcrs={}`), the closing still says "(the INFO lines above)" though none were printed. Fix: use the result from `assess()`.
> 7. **Low: the registry line.** "Windows writes them into the firmware and they count from the next start on" is printed for every
>    status, including `NotStarted`. When the status is `Updated` but this start's log lacks the certificates, the closing still says
>    "keep Windows up to date". Fix: word the line by status; when `Updated` and the log disagrees, say "restart and run this again".
> 8. **Medium (process): the records are missing.** D-080 is cited but docs/decisions.md has no D-080; no row in DEVELOPMENT.md section
>    4, docs/status.md or docs/architecture.md. Fix: add them, with the level UNIT.
> 9. **Low: two docstrings claim too much.** The dashboard's says "a block cannot put text of its own there", but the error strings are
>    shown (shortened). `describe()` "never raises for odd values", but it raises for a `stores` that is not a dict or an unhashable
>    `virtualization`; no caller can reach this today.
> 10. **Low: a weak test.** `"x"*40 + ". "` is a substring of the uncut text too, so the 40-character cut is not tested.
>
> **Planted faults** (one at a time, against tests/test_secure_boot_certs.py): 17 of 32 caught. Missed: F3 certificate counted in any
> list type, F4 `missing` computed for empty stores, F5 db notes for an empty db, F6 setup mode without the PK check, F7 4-byte efivarfs
> file read as `b""`, F20 duplicates counted as other, F21/F23 dashboard texts not shortened, F22 negative count allowed, F24 `read: 1`
> accepted, F25/F26 closing for any note or for THIRD-PARTY-CA, F27 digest-mismatched log entries used (caught only by
> test_check_windows_pc.py), F29 registry status not cut, F32 pre-check ignores the SecureBoot state.
