# E-472: a GRUB update reaches the EFI partition where db lacks Microsoft UEFI CA 2023 (D-217, KI-260)

Made in a cloud container on `dev` after E-470 (8a7ca19d), 2026-12-22. Everything here is **UNIT** or read in source and in
the published image. No PC and no lab VM has run `tgos-boot-loader-update`, and bootupd itself did not run here: its program
needs OpenSSL 4 (`libssl.so.4`), which the container lacks.

## Why

bootupd 0.3.2 refuses every `bootupctl update` while Secure Boot is on and the firmware's db lacks Microsoft UEFI CA 2023
([its source](../e381/bootupd-0.3.2-update-gate.txt)). It refuses the whole update, not only a new shim. TGOS 0.1.9 is to bring
GRUB 2.12-84.fc45 with 16 security fixes ([D-183](../../../docs/decisions.md#d-183)) and keep shim 16.1-7, so on such a PC GRUB
would never reach the EFI partition, `bootloader-update.service` would fail at every start, and SB-5 would warn for good
([KI-260](../../../docs/known-issues.md)). The release thread found the gate while it read the 0.1.9 update path.

## What was read

- [tgos-0.1.8/efi-payload.txt](tgos-0.1.8/efi-payload.txt): what TGOS 0.1.8's published image
  (`ghcr.io/mattgrass2001-bit/tgos@sha256:f02beaea...`, every layer checked against its digest) holds in `usr/lib/efi`,
  `usr/lib/bootupd` and bootupd's unit, made with [tools/fetch_efi.py](tools/fetch_efi.py). The update is
  `shim/16.1-7/EFI/{BOOT,fedora}/...` and `grub2/1:2.12-83.fc45/EFI/fedora/grub{x64,ia32}.efi`. `shim.efi`, `shimx64.efi` and
  `shimia32.efi` are hard links of the `BOOT` files (the listing writes `link->`; a second read of layer 202 showed tar's hard
  links).
- [tgos-0.1.8/bootloader-update.service](tgos-0.1.8/bootloader-update.service) and
  [migrate-static-grub-config.conf](tgos-0.1.8/migrate-static-grub-config.conf): the base runs `bootupctl update`, then
  `bootupctl migrate-static-grub-config`. [EFI.json](tgos-0.1.8/EFI.json) names the versions.
- [tgos-0.1.8/bootupd-strings.txt](tgos-0.1.8/bootupd-strings.txt): the image's bootupd has `--skip-ms-2023-cert-check` and
  the refusal's text.
- [bootupd-0.3.2-source/](bootupd-0.3.2-source/SOURCES.txt) (THEORETICAL, read): `efi.rs` (`ESP_MOUNTS` = `boot/efi`, `efi`,
  `boot`; a FAT mount there is used for every EFI partition; `run_update`), `filetree.rs` (`diff_impl`: each path that the state
  tracks and the update lacks is removed; `get_dest_efi_path`), `model.rs` (`/boot/bootupd-state.json`), `sha512string.rs`
  (`sha512:<hex>`).

## What was built

- `image/files/usr/libexec/tgos/tgos-boot-loader-update` runs in place of `bootupctl update`
  (`bootloader-update.service.d/30-tgos-update.conf`). It passes `--skip-ms-2023-cert-check` only when the update changes nothing
  but the GRUB that bootupd itself wrote. The rules are listed in [D-217](../../../docs/decisions.md#d-217). Otherwise it runs
  `bootupctl update` as before.
- `image/build/build.sh` fails when the base's unit changes, when a drop-in's command would be dropped or would drop TGOS's, when
  bootupctl lacks the option, or when a tool the program needs is missing.
- `src/tgos/policy/measured.py` reads whether the measured db holds Microsoft UEFI CA 2023 (by its bytes, as D-080 counts it).
  `src/tgos/policy/checks.py`: where Secure Boot is on and db lacks it, SB-5's advice says why `bootupctl update` refuses, which
  TGOS version still updates GRUB, and how the certificate gets into db. SB-5 stays shown and not counted.

## Results

- `tests/test_boot_loader_update.py`: 102 tests pass (101 of them also ran on the old code, `old-code-new-tests.txt`). They run the script with stand-ins for bootupctl, mountpoint, stat, find
  and cmp, on an EFI partition and an update laid out as 0.1.8's, with bootupd's state as it would be after installing 0.1.8.
  They read the unit's commands against the base's unit, run build.sh's checks on the base's files, and judge SB-5 on the genuine
  0.1.8 log with its db changed.
- [old-code-new-tests.txt](old-code-new-tests.txt): on `dev` before the change, the tests fail except two: the layout fact and
  the unchanged verdict.
- [planted-faults-run1.txt](planted-faults-run1.txt): 34 of 36 faults caught before the review; tests were added for the two
  missed ones (two versions of a component, a file that two components bring). [planted-faults.txt](planted-faults.txt) is the
  run after the review, with faults for its rules ([tools/planted_faults.py](tools/planted_faults.py)): see its last line. A
  run before it missed nine faults: six got tests (an update without GRUB, where only the state's rules decide; a file of GRUB's
  component that is no GRUB program; a missing tool in the build). Three were dropped as equivalent, since a second rule of the
  script catches the same case and no test can tell them apart; the tool names them and why.
- [review/review.md](review/review.md): an independent review (Sonnet) found no blocker. Its points were taken:
  - **RB472-1:** bootupd removes each path its state tracks that the update lacks, in any folder. The script now reads the state
    and skips the check only when the update brings every tracked path. Tests: `test_a_path_the_state_tracks_...`,
    `test_a_state_that_cannot_be_read_is_left_to_bootupd`.
  - **RB472-2:** SB-5 judges any system. Its advice now names the TGOS version that carries D-217, says that older versions and
    other systems keep the refusal, and marks both pieces of advice [UNTESTED].
  - **RB472-3:** this record was missing; the counts are updated.
  - **RB472-4:** a drop-in before TGOS's with a command (the base renaming its migration drop-in) would have been dropped
    without a word. The build now refuses it.
  - **RB472-5:** KI-260 named a lab step that does not try the case: the lab VM's db holds the certificate (KI-73). KI-260 now
    says that, and names the edge-case lab's case with a db without it.
  - **RB472-6:** with a FAT `/boot/efi` bootupd writes only there. D-217 says so, and the script now checks the file system type.
  - **RB472-7:** an owner's own GRUB, which the firmware may start directly, would have been replaced. The GRUB there must now
    have the SHA-512 that bootupd's state records. Test: `test_a_grub_put_there_by_hand_is_left_to_bootupd`.
  - **RB472-8:** the comment claimed bootupd strips padding as sbcerts does; whether it does was not checked, and the comment
    says that now.
  - **RB472-9:** "0.1.9 brings GRUB 2.12-84" became "is to bring"; the Windows Update and fwupd advice is marked [UNTESTED].
  - **RB472-10:** tests for bootupctl's exit status, a failing `cmp`, and a build check of the tools were added.

## Not shown

- No lab VM and no PC ran it **[UNTESTED]**. The lab case that would show it is the edge-case lab's
  `a-firmware-without-the-2023-certificate` (lab/edge-cases.py, on GitHub's machines), on a `dev` build with this change. On
  0.1.8 and an older `dev` build that case showed KI-260 itself (E-369, VIRTUAL,
  [result](../../edge-cases-1.0/vm/a-firmware-without-the-2023-certificate.txt)).
- bootupd's option was read in its program's strings and source, not run.
- Whether `/boot/efi` is mounted when `bootloader-update.service` runs on a TGOS PC: the drop-in asks for it
  (`WantsMountsFor=/boot/efi`); where it is not, bootupd refuses as before.
- A new shim is still refused on such a PC, and the GRUB of that update with it, until db holds the certificate.
- KI-211 (a GRUB that a later SBAT level revokes) is not touched: bootupd's check does not look at it either.
- bootupd's own static GRUB config migration (`bootupctl migrate-static-grub-config`, which the base's
  `migrate-static-grub-config.conf` runs in the same unit after the update) has never run on such a PC: the update before
  it failed at every start. With this decision it runs at the first start of the version that carries it. On an install
  still on the config that `grub2-mkconfig` wrote, that turns on bootupd's static GRUB config for the first time, which
  changes what GRUB runs and measures: K-10's PCR 8 lines, the count of starts (D-176) and the lines of KI-250. Every lab
  VM had the certificate, so all K-10 evidence so far comes after that migration. The lab case
  `a-firmware-without-the-2023-certificate` on a build with this decision must show it **[UNTESTED]**: GRUB 2.12-84 on the
  EFI partition, the migration's journal and `ostree config get sysroot.bootloader`, then K-10 and the count at the next
  protected start. The release thread makes that case a gate before the 0.1.9 tag.
  The release thread's review of the image part found this (2026-12-22).
