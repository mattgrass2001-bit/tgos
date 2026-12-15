# Microsoft's 2023 Secure Boot certificates in the firmware (E-105, D-080, KI-73)

2026-12-15, **UNIT**. Made in a cloud container without firmware, a TPM, Windows or GTK, on `dev` after PR 54. No real PC's lists
were read.

## What was built

`src/tgos/status/sbcerts.py` reads the firmware's PK, KEK, db, `SecureBoot` and `SetupMode` (efivarfs) and names which of Microsoft's
seven Secure Boot certificates are in KEK and db:

| Certificate | Where Microsoft puts it | Expires | SHA-256 of the DER file |
|---|---|---|---|
| Microsoft Corporation KEK CA 2011 | KEK | 2026-06-24 | `a1117f51...02a503` |
| Microsoft Corporation KEK 2K CA 2023 | KEK | 2038-03-02 | `3cd3f030...ac6f9d` |
| Microsoft Windows Production PCA 2011 | db | 2026-10-19 | `e8e95f07...c71961` |
| Windows UEFI CA 2023 | db | 2035-06-13 | `076f1fea...9ae330` |
| Microsoft Corporation UEFI CA 2011 | db | 2026-06-27 | `48e99b99...248507` |
| Microsoft UEFI CA 2023 | db | 2038-06-13 | `f6124e34...dad901` |
| Microsoft Option ROM UEFI CA 2023 | db | 2038-10-26 | `e5be3e64...a8d8f1` |

A certificate counts only when its bytes are exactly Microsoft's file (padding after it is cut by its DER length). Other entries are
counted and never named, because they are the PC maker's or owner's. Warnings: db without Microsoft UEFI CA 2023 (a future shim, signed
only under it, may not start), KEK without KEK 2K CA 2023 (Microsoft's later updates of db and dbx cannot be installed), db with neither
UEFI CA. Information: no Windows UEFI CA 2023, no Option ROM UEFI CA 2023, no Microsoft key in KEK, setup mode, Secure Boot off.
`tgos status` (text and the JSON block `secure_boot_certs`), the dashboard (a card) and the Windows pre-check (INFO lines, from the
firmware's measurement log of this start, and Windows' `UEFICA2023Status` from the registry) show it. Nothing of it changes a check, the
verdict or an exit code.

## Files

- `fetch.py` and its output `fetch-2026-12-15.txt`: the seven files from Microsoft's PKI repository (`www.microsoft.com/pkiops/certs`)
  and from `microsoft/secureboot_objects` at commit `81b51ff1a4bc` (the commit that `data/wellknown-keys/` used), compared with the table
  in the code and with `tests/fixtures/secureboot-certs/`: 21 of 21 equal.
- `tests-on-old-code.txt`: the new tests on `dev` before the change. All 60 in `tests/test_secure_boot_certs.py` fail (the module is new);
  the two text tests in `tests/test_games_library.py` fail.
- `planted-faults.py` and its output `planted-faults.txt`: 37 faults planted one at a time in a copy; the tests catch 37 of 37.
- `unit-tests.txt`: the whole suite after the change.
- `review/REPORT.md`: the independent review (needs_fixes) and what was changed for each finding.

## What the lab's logs show

All 91 measurement logs in `tests/vectors/` and `evidence/` (OVMF of the lab's VMs, VIRTUAL) were read with the code's parser. 82 have
both KEK certificates and one other KEK entry, and all five db certificates; 9 (Secure Boot off) have no keys at all. The Windows pre-check
test reads one of them. Lists without the 2023 certificates were made in the tests.

## TGOS's shim

The test `test_tgos_shim_carries_a_signature_under_each_certificate` reads Fedora 45's `shimx64.efi` 16.1-7 (`tests/fixtures/shim`,
the shim of TGOS's image) and finds two Authenticode signatures: one with a signer under Microsoft Corporation UEFI CA 2011, one under
Microsoft UEFI CA 2023. So it starts on firmware that has either certificate in db. A shim that Microsoft signs after 2026-06-26 carries
only the 2023 signature (Microsoft's signing article, "Update 6/26/26").

## Not shown

- Any real PC's KEK and db, on Linux or Windows; the registry value on a real Windows.
- Whether Windows Update, a BIOS update or `fwupdmgr update` adds the certificates on a TGOS PC **[UNTESTED]**.
- What a card does whose option ROM carries only the 2023 signature (inferred from how Secure Boot works).
- dbx (KI-73).

## Also in this change

From the release review of 0.1.8 (coordinator, 09:38 UTC): the Games page's tooltip for a way of playing through another Steam game
ended mid-sentence; the dashboard's default note and `data/games/anticheat-test-environments.yaml` still said that no Fortnite match was
recorded (E-122 recorded eight). Fixed, with two tests that fail on the old code.
