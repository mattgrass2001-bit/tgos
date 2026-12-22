# Review of wip/bootupd-2023 (E-472, D-217, KI-260)

Read bootupd v0.3.2 source (src/efi.rs, filetree.rs, bootupd.rs; copies in /tmp/scratch472/bootupd_*.rs). Nothing was run against a real bootupd.
tests/test_boot_loader_update.py passes. tests/test_linkcheck.py fails (RB472-3). No blocker found.

Checked without findings: bash quoting, globbing, arrays, mapfile/find status, regex; build.sh lines under `set -euo pipefail`; drop-in order
(`30-...` sorts before `migrate-...`, so ExecStart is [tgos-boot-loader-update, bootupctl migrate-static-grub-config]); links in the payload
(bootupd bails on symlinks too); EFI/BOOT handling.

## RB472-1 (should fix) image/files/usr/libexec/tgos/tgos-boot-loader-update:46-53
bootupd's removals come from its state file, not from the partition: `currentf.diff(&updatef)` (efi.rs run_update, filetree.rs diff_impl). Every
tracked file that the update lacks is removed, in any folder. The script looks for shim files only in the folders the update brings.
Case: the state tracks `centos/shimx64.efi` (system first installed from another vendor), the update brings only `fedora` and `BOOT`, all byte-equal.
The script passes the flag and bootupd removes the centos shim, which a boot entry may name. Probe /tmp/scratch472/probe.sh: with an extra
EFI/centos/shimx64.efi the flag is passed. Rare.
Fix: read `/boot/bootupd-state.json` (installed.EFI.filetree.children) and pass the flag only when the update brings every tracked path; unreadable
state: plain update. Add a test.

## RB472-2 (should fix) src/tgos/policy/checks.py:1955-1961
SB-5 judges any system, but the text says "TGOS's start-up service bootloader-update.service still updates GRUB ... `sudo systemctl restart ...`
runs it now". On TGOS 0.1.8 and earlier (which warn SB-5 today, as the 0.1.8 vector shows), Bazzite or another distribution there is no D-217; the
restart runs `bootupctl update` and is refused. It also is [UNTESTED], and "when the shim stays the same" leaves out MokManager, fallback, CSV and
the need for a mounted /boot/efi.
Fix: "From TGOS 0.1.9, ... [UNTESTED] ... when every boot file except GRUB stays the same"; better, say it only where the version is known to have it.

## RB472-3 (should fix) evidence/boot-loaders/e472/README.md
Missing. DEVELOPMENT.md, docs/decisions.md, docs/known-issues.md and docs/status.md link to it: 4 broken links, test_the_main_documents_have_no_broken_link
fails. The DEVELOPMENT.md row cites the record for planted faults and the review, and says 56 tests; 58 are collected now. old-code-new-tests.txt
(54 failed, 2 passed) covers 56; rerun it.

## RB472-4 (should fix) image/build/build.sh:198-203
Only drop-ins sorting after 30-tgos-update.conf are checked. TGOS's empty `ExecStart=` also drops every command from drop-ins sorting before it.
Case: the base renames migrate-static-grub-config.conf to 10-migrate.conf: the migration silently stops running and the build passes
(/tmp/scratch472/probe2.sh).
Fix: fail when a drop-in sorting before 30- has any `ExecStart=`, or assert the exact expected list of ExecStart lines. Add a test.

## RB472-5 (should fix) docs/known-issues.md:132 (KI-260, last sentence)
"The release thread's hand-off (step 6.2) runs the case". Step 6.2 updates a lab VM and only records whether db holds the certificate; KI-73 says the
lab's OVMF lists hold all seven certificates, so the skip path on a db without the 2023 certificate would not be exercised. Nothing planned tries it.
Fix: say that, or add a lab step with a db without Microsoft UEFI CA 2023.

## RB472-6 (nit) docs/decisions.md D-217, Consequences, second bullet
"(bootupd updates each), only the one at /boot/efi is compared" is wrong for the case the flag is passed: with /boot/efi mounted, ensure_mounted_esp
returns /boot/efi for every ESP (get_mounted_esp is tried before mounting the device), so bootupd writes only there. Related: bootupd takes /boot/efi
only if it is a vfat mount, else /efi or /boot; the script checks `mountpoint` only (script:16). A `stat -f -c %T` == msdos check would match it.

## RB472-7 (nit) script:42
The GRUB exemption assumes shim starts GRUB. With own Secure Boot keys, firmware may start a self-signed EFI/fedora/grubx64.efi directly while the
shim files are untouched and db lacks the 2023 certificate: the flag is passed and Fedora's GRUB replaces it, which that db may refuse. Before, bootupd's
refusal protected it. Fix: record it in D-217, or pass the flag only if the started boot entry (BootCurrent) is a shim.

## RB472-8 (nit) src/tgos/policy/measured.py:265-266
"as bootupd counts it (it compares the whole certificate)", but sbcerts.microsoft_cert strips padding (test "also padded"), while secureboot.rs uses
`.contains(&MICROSOFT_DB_UEFI_2023)` on the list's entries. Unless bootupd's EfiSigDB strips padding (not checked, it is an external crate), a padded
db entry makes bootupd refuse while SB-5 says nothing. Fix: correct the comment, or compare `entry.data` exactly here.

## RB472-9 (nit) claims
- D-217 Context: "TGOS 0.1.9 brings GRUB 2.12-84.fc45 ... and keeps shim 16.1-7": no image carries it yet (status.md). Say "is expected to".
- KI-260 and SB-5 give the fwupdmgr / Windows Update advice without [UNTESTED] (KI-73 marks the same advice). "Windows Update adds it on most PCs" has
  no linked evidence.

## RB472-10 (nit) missing tests / checks
- bootupctl's non-zero exit reaches the unit (the fake always exits 0; run() asserts 0).
- An unreadable or uncomparable file (cmp fails) gives plain update.
- RB472-1 and RB472-4 cases; SB-5 text for a system without D-217.
- build.sh does not check `type cmp mountpoint find grep`: a missing one would silently turn the fix off (compare `type chattr lsattr`).
