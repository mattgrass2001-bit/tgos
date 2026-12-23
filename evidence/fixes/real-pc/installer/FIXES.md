# Fixes after the installer's independent test (TGOS 0.1.8, 2026-12-15)

Written on the branch `local/fix-statinst` from `edd09dc`, not by the author of the installer code. The
findings are in [prover/PROVER.md](prover/PROVER.md). Every result here is **UNIT**: tests, scripts, real files and
processes in a cloud container without a VM, a lab, a TPM or a real clock chip. Nothing here was seen in a VM or on real
hardware. Paths in the text are relative to the repository's root; links are relative to this file.

| Finding | Severity | State | Commit |
|---|---|---|---|
| F1 the test's `hwclock` accepts calls that the real one refuses | low | **Fixed** | `b935216` |
| F2 a Windows that keeps its chip on UTC gets local time | low | Left open | - |
| F3 a failure after Anaconda's clock step leaves UTC; `%onerror` | low | Left open | - |
| F4 a key file that is not the key stays when the copy fails | low | **Fixed** | `03f25ed` |
| F5 the lab's install test does not show the two new logs | low | **Fixed** (the lab script is **[UNTESTED]** in a lab) | `3787972` |
| F6 "any fault in it is caught" holds for `refresh()` only | low | Left open (fixed later on `dev`, E-174, KI-52) | - |

The new tests on the old code and on the fixed code: [fixes/tests-old-and-new.txt](fixes/tests-old-and-new.txt). On
`edd09dc` the two new tests of F4 and F5 fail and 38 pass; on the fixed tree all 40 pass.
The whole suite once on the fixed tree (status and installer together): 1978 passed, 9 skipped, 1 failed, the base
part's skopeo wording ([../status/fixes/whole-suite.txt](../status/fixes/whole-suite.txt)).

## F1 (low): Fixed

- **Change:** `tests/test_installer.py:54-90`, the stand-in for `hwclock`. It now reads its options as util-linux 2.39
  does: long options may be cut short while they stay unique (`--local` is Anaconda's own call), an unknown option, a
  second function, `--utc` with `--localtime`, and `--noadjfile` without `--utc` or `--localtime` or with `--adjfile` or
  `--update-drift` are refused with util-linux's own messages and exit 1. A refused call never writes the chip. It plays
  only `--systohc`; any other function exits 99, so a test cannot pass on a call that the stand-in does not model.
- **Test:** `test_the_stand_in_for_hwclock_refuses_what_util_linux_refuses` (`tests/test_installer.py:241-257`), 13
  calls. The real `hwclock` of util-linux 2.39.3 was given the same 13 calls with `--test` added (nothing is written).
  It refuses the same 8 while it reads the options, and each of its messages contains the stand-in's. The other 5 pass
  that stage and stop only because this container has no clock chip
  ([fixes/hwclock-util-linux.txt](fixes/hwclock-util-linux.txt)).
- **Before and after:** this finding is about the tests, so the failing run is the tester's planted fault, `clock.ks:48`
  without `--localtime` ([fixes/f1-mutant-without-localtime.txt](fixes/f1-mutant-without-localtime.txt)). The old tests:
  25 passed. The new tests: 5 failed, 35 passed. The unchanged `clock.ks` with the new tests: 40 passed.
- **The tester's experiment repeated (UNIT):** the same planted fault, as above. It is now caught by five tests.
- **Not shown:** that util-linux's later versions refuse the same calls (only 2.39.3 was run). The real chip, chronyd and
  the kernel's 11-minute mode are still stand-ins; only a VM or a real PC can show them.

## F4 (low): Fixed

- **Change:** `image/installer/interactive.ks:59-66`, the `else` branch of the key-file `%post`. When the copy fails, a
  `TGOS-KERNEL-KEY.cer` that is not the key is removed, and the log says so. It is removed only when the key itself is
  there to compare with and the name is a regular file. A folder with that name, other `.cer` files and Windows' files
  are never touched. If the removal fails, the log says that the file is not the key.
- **Test:** `test_a_file_that_is_not_the_key_does_not_stay_when_the_copy_fails` (`tests/test_installer.py:310-353`).
  It makes `cp` or `mv` fail and starts with another file, no file, the right key, no key, and a folder. After each run it
  checks that Windows' files, `OTHER.cer` and `TGOS-KERNEL-KEY.cer.txt` are unchanged and that nothing else appeared.
  Before: fails (the old file stays). After: passes ([fixes/tests-old-and-new.txt](fixes/tests-old-and-new.txt)).
- **The tester's experiment repeated (UNIT):** `prover/attack/keyfile_attacks.sh`, unchanged, against a real FAT32 image
  through fusefat, once with the old and once with the fixed `interactive.ks`
  ([fixes/f4-keyfile-attacks.txt](fixes/f4-keyfile-attacks.txt)). Only case 2 differs (a nearly full partition with an
  old, different key file): the old code leaves `key file: NOT the key`; the fixed code prints
  `TGOS: removed TGOS-KERNEL-KEY.cer from the EFI partition: it was not this key`, and no file of that name is left.
  Windows' files are unchanged in every case. The other seven cases give the same output on both trees.
- **Not shown:** a real EFI partition in the firmware, and the guide's "Enroll key from disk" with no file there (the
  person then finds no `TGOS-KERNEL-KEY.cer`, which is the intended result). The same change in `sync_key_file` belongs to
  the menu part.

## F5 (low): Fixed; the lab script is [UNTESTED] in a lab

- **Change:** `lab/image-install-test.sh:66-68`, in the step "what the installer produced": it prints
  `/root/tgos-ks-clock.log`, `/root/tgos-ks-key-file.log`, `ls -l /boot/efi/TGOS-KERNEL-KEY.cer`, and whether that file
  is the kernel key (`cmp` with `/etc/pki/akmods/certs/akmods-ublue.der`). `bash -n` passes.
- **Test:** `test_the_lab_install_test_shows_what_the_clock_and_key_file_sections_did`
  (`tests/test_installer.py:356-365`). It reads the log names from the kickstart that the lab's ISO gets, so a renamed log
  fails it. Before: fails. After: passes ([fixes/tests-old-and-new.txt](fixes/tests-old-and-new.txt)).
- **The tester's experiment repeated (UNIT):** `grep -n "tgos-ks-" lab/*.sh` now also shows the clock and key-file logs.
- **Not shown:** a run of the script in the lab. Whether `/boot/efi` is mounted on the installed system when the step runs
  is not known; if it is not, the step prints "No such file or directory" for the key file, and the installer's log still
  says what happened.

## F2 (low): Left open

The fix is a choice between a guide line and a change of behaviour (the tester's two options), and the second one cannot be
tested here against a real chip. Proposed known-issues text below, and a guide line.

## F3 (low): Left open

The `%onerror` that the tester proposes runs inside Anaconda's error path, which no test here reaches. A section that
writes the chip there, untested, could do more harm than the gap: run before Anaconda's own clock step, it would write UTC
into a chip that Windows keeps on local time. Proposed known-issues text below.

## F6 (low, THEORETICAL): Left open

*Fixed later on `dev`, after 0.1.8 (E-174, D-087, [record](../../anaconda-flags/README.md)).*

No fault was seen with Anaconda 45.30. A `getattr` fallback changes code that only a VM can test with Anaconda, and the
claim's wording is in the installer's record, which is kept as written. Proposed known-issues text below, and the
rewording, still to be decided.

## Proposed texts

These go into files that this part must not edit. IDs: KI-46 was the next free ID on `edd09dc`; other parts
proposed IDs too, so the numbers were given centrally. Final numbers (2026-12-15): KI-50, KI-51 and KI-52; the experiment row is
E-079.

**docs/known-issues.md, "Defects in TGOS":**

| ID | Problem | Affects | Effect, and what to do | State |
|---|---|---|---|---|
| KI-50 | The installer's clock section writes local time into the clock chip whenever Anaconda found a Windows and the network time is known (`image/installer/clock.ks`, lines 24 and 41-49). It does not notice a Windows that keeps the chip on UTC (`RealTimeIsUniversal=1`), although the chip's time at the start would show it. | The 0.1.8 ISO | Windows is off by the zone's offset until it corrects its clock. TGOS 0.1.7 does the same at its first start with a network (`rtcsync` with `LOCAL`, THEORETICAL), so the end state is not new. Seen only with stand-ins (UNIT, installer test F2). Such a PC: `sudo timedatectl set-local-rtc 0` in TGOS. A fix: write nothing when the network time is known and the chip's time at the start is within 60 s of it. | Open |
| KI-51 | An installation that stops after Anaconda's own clock step (`hwclock --systohc --local`, which writes UTC there) and before TGOS's clock section leaves UTC in the chip of a PC with Windows. Between the two come users, add-ons, initramfs, the realm and bootc-image-builder's own `%post --erroronfail` (`image/installer/clock.ks:19-21`). | The 0.1.8 ISO | Windows shows a wrong time after a failed installation (THEORETICAL, read in Anaconda 45.30; installer test F3). Set Windows' clock again. A fix: a non-fatal `%onerror` in `clock.ks` that runs the clock section only if `/mnt/sysroot/etc/adjtime` already says `LOCAL`; it needs a VM test of Anaconda's error path first. | Open |
| KI-52 | Anaconda catches only `ImportError` while it loads the add-ons' pages (`pyanaconda/core/util.py:772`). Two lines of TGOS's add-ons run when a page is loaded or set up: `postForHub = None if flags.automatedInstall else SummaryHub` (`image/installer/product/usr/share/anaconda/addons/org_tgos_kernel_key/gui/spokes/kernel_key.py:42`) and `completed`, which reads `flags.ksprompt` (both `tui/spokes/` pages). | The 0.1.8 ISO, with an Anaconda other than 45.30 | An Anaconda that renames one of these flags would stop at its start instead of losing the page (THEORETICAL, installer test F6). Not seen with 45.30 (VIRTUAL records). A fix: read the flags with `getattr(flags, "automatedInstall", True)` and `getattr(flags, "ksprompt", False)`. | Open |

**docs/install-and-recovery.md, §3 "The clock", a third bullet after the two that exist** **[UNTESTED]**:

> - **Windows keeps the clock on UTC** (you have set `RealTimeIsUniversal` in Windows): the installer of 0.1.8 puts the
>   clock on local time if it has a network connection. In TGOS run `sudo timedatectl set-local-rtc 0`, then let Windows
>   correct its clock once.

**The installer's record** (`evidence/fixes/real-pc/installer/README.md:95`, table row "spoil the finished installation"):
"any fault in it is caught" becomes "a fault while the page is filled is caught". The record is kept as written, so this
belongs in the HANDOFF or in the experiment row instead.

**HANDOFF-0.1.8.md**, the installer's open points: F1, F4 and F5 fixed (this file); F2, F3 and F6 open as above. The
menu part's `sync_key_file` needs the same rule as F4.

**DEVELOPMENT.md section 4, a proposed row** (in a code block, because its links are relative to the repository's root,
as DEVELOPMENT.md needs them):

```text
| E-079 | 2026-12-15 | **The installer prover's findings fixed (UNIT).** The test's stand-in for `hwclock` now refuses what util-linux 2.39.3 refuses; the key-file `%post` removes a `TGOS-KERNEL-KEY.cer` that is not the key when the copy fails; the lab's install test prints the clock and key-file logs ([fixes](evidence/fixes/real-pc/installer/FIXES.md), [prover](evidence/fixes/real-pc/installer/prover/PROVER.md)) | **F1, F4 and F5 fixed.** The prover's planted fault (no `--localtime`) passed 25 old tests and now fails 5. On a real FAT32 image the old code left a wrong key file on a full partition, the new one removes only that file; Windows' files unchanged in all 8 cases. 2 new tests fail on the old code, 40 of 40 pass on the new | Not shown: a VM, the lab, a real clock chip or EFI partition. F2 (a Windows on UTC), F3 (`%onerror`) and F6 (add-on import faults) stay open as known issues |
```

## Needs applied, 2026-12-15

Applied in the documentation step of 0.1.8 (HANDOFF-0.1.8.md §6 step 4), in a cloud container without a VM or a lab. Line
numbers are those after that step. Each changed lab script passed `bash -n`; no lab has run one, so each is **[UNTESTED]**.
Rows that name DEVELOPMENT.md, HANDOFF-0.1.8.md or docs/status.md were applied in the commits right after this one.

From the part's [report](REPORT.md#needs-from-others-documents-lab-scripts-release-test):

| Need | State |
|---|---|
| `docs/physical-validation.md`, lines 75-77 | Done, `docs/physical-validation.md:76-78`, in one sentence group with the menu part's change; the clock check for a PC with Windows at `:81-83`, **[UNTESTED]** on real hardware |
| `docs/architecture.md`, after line 483, and lines 481-482 | Done, `docs/architecture.md:498-502` ("no ISO with the 0.1.8 image exists yet") and `:496` |
| `docs/final-report.md`, lines 189-193 | Done, `docs/final-report.md:190-194`: each fault "repaired in 0.1.8, shown in a VM so far", with the records of the menu and installer parts |
| DEVELOPMENT.md, the faults in section 5a and the wishes in section 6 | Not done: both sections are records of 2026-12-11 that "are not updated any more" (`DEVELOPMENT.md:185-186` and `:240`). The current state is in `docs/known-issues.md` KI-03, KI-04, KI-05 and KI-07 |
| DEVELOPMENT.md, a new row | Done: E-075 (the part's work, VIRTUAL), E-079 (this file, UNIT) |
| `evidence/physical/first-start-2026-12-10.md`, fault 2 | Done, `:49-50`, a dated note; the record's own sentence is kept |
| `lab/image-install-test.sh`, line 65 | Done by F5 above (`lab/image-install-test.sh:66-68`, `3787972`) |
| The judged result `judged-install.txt` | Done in the judge of step 4, `lab/release-all.sh:97-121`: PASS now also needs the line "TGOS: the kernel key is on the EFI partition as TGOS-KERNEL-KEY.cer" and a line "TGOS: the chip says ... now, as the new system expects it". Both come from `interactive.ks` and `clock.ks`, which the unattended ISO has too (`lab/image-iso.sh:62-63`). Tried on 0.1.7's record `evidence/M5/0.1.7/iso`: FAIL, as it must be, since 0.1.7 writes neither line; on a copy with the two lines added: PASS (UNIT). **[UNTESTED]** in the lab |
| `evidence/README.md`, an index line | Done, `evidence/README.md:28-38` |
| `docs/known-issues.md`, KI-03, KI-04, KI-05 and KI-07 | The move to "repaired in 0.1.8" waits for the release (HANDOFF-0.1.8.md §6 step 12). Now each says what the 0.1.8 work shows and at which level: `docs/known-issues.md:16-18` and `:53`; KI-05 says that `shared-efi.ks` is in both ISOs that the 0.1.8 work builds |
| `docs/status.md`, the installer's row | Done in docs/status.md, the table of 0.1.8 |
| The release test by hand next to a Windows-like disk | Added to HANDOFF-0.1.8.md §6 step 8 |

From "Proposed texts" above:

| Text | State |
|---|---|
| `docs/known-issues.md`, three rows | Done as KI-50, KI-51 and KI-52, `docs/known-issues.md:27-29` |
| `docs/install-and-recovery.md`, §3 "The clock", a third bullet | Done, `docs/install-and-recovery.md:334-336`, **[UNTESTED]**, with KI-50 |
| The installer's record, "any fault in it is caught" | The record is kept as written; the narrower words "a fault while the page is filled is caught" are in E-079 and in HANDOFF-0.1.8.md §3 |
| HANDOFF-0.1.8.md, the installer's open points | Done in HANDOFF-0.1.8.md |
| DEVELOPMENT.md section 4 | Done as E-079 |

## The final review's finding L-1 (2026-12-15)

The final review ([REVIEW-2026-12-15.md](../REVIEW-2026-12-15.md)) found that with a folder named `TGOS-KERNEL-KEY.cer` on the EFI
partition, `mv -f` moved the new file into that folder. **Fixed:** `image/installer/interactive.ks` uses `mv -fT`, which refuses.
Test: `tests/test_installer.py::test_a_folder_under_the_key_name_gets_nothing_moved_into_it`, 1 failed on the code before, 41 of 41
passed after (UNIT). Not shown: a real FAT partition in a VM.
