# Fixes of the independent test's findings: part "menu" (TGOS 0.1.8, 2026-12-15)

We fixed the findings of the [independent test's result](prover/PROVER.md). We wrote neither the first 0.1.8 code nor the
test's result. Branch `local/fix-menu`, on top of `edd09dc`. Everything here is **UNIT** (tests, real tmpfs mounts and GRUB
2.12's own emulator in an Ubuntu 24.04 container, as root) or **THEORETICAL** (read in the sources of shim 15.8 and 16.1). Nothing
ran in a VM or on a real PC. Raw output is in [fixes/](fixes/), our scripts in [fixes/tools/](fixes/tools/).

| Finding | Severity | Result | Commits |
|---|---|---|---|
| F1 the steps never ask to check the key | medium | **Fixed** (text, guide); the screens themselves not seen | `090ca7f`, `31964ed`, `8416134` |
| F2 an early Esc makes the steps flash past | low | **Fixed** | `6efff82` |
| F3 the key-file write trusts what lies at its names | low | **Fixed** | `c13c6ed` |
| F4 two runs at once can leave an empty key file | low | **Fixed** | `c13c6ed` |
| F5 the fallback by name rests on Fedora's GRUB | low | **Fixed** (the comment); the dependency stays: a release-run check and a known-issues entry are proposed below | `f139233` |
| F6 §7.2 has no evidence link and no level | low | **Fixed** | `090ca7f` |
| HANDOFF §5: no staged update from 7.3.5 to 7.3.6 in the tests | - | **Done** | `a96daf3` |

Tests: [the final `tests/test_bootentries.py` on the old code](fixes/tests-on-the-old-code.txt) (`edd09dc`: 28 failed, 64 passed)
and [on the fixed code](fixes/tests-on-the-new-code.txt) (92 passed). Each new test fails on the old code; the list below names
them. [Fault injection](fixes/mutations.txt): 16 faults put one at a time into the fixed code, 16 caught.

[The whole suite](fixes/whole-suite.txt) (`bench/tests tests`, at `dc7642a` plus this record): 1 failed, 1971 passed, 9 skipped.
The one failure is `tests/test_base_checks.py::test_a_base_without_the_right_signature_never_gets_into_the_storage[image2-...]`:
it expects skopeo's wording `identity "ghcr.io/ublue-os/aurora" is not accepted`, and this container's skopeo says `Signature
for identity ghcr.io/ublue-os/aurora is not accepted`. It fails the same way on `edd09dc` without any of these changes; it
belongs to the base part.

## F1 (medium): the steps never ask the person to check the key

**Change.** `src/tgos/bootentries.py`:

- `KEY_HELP` (lines 142-157) is now a template. Step 4 reads "TGOS-KERNEL-KEY.cer, then View key 0. Go on only if it shows
  [Subject]", then `CN=ublue kernel and [Fingerprint] 2b e9 91 e3 b1 b5 40 70 f4 3d` with the second row
  `80 bb 13 eb c6 57 e5 a3 78 0d` aligned below it, then "Not so? Continue, then No (Esc would say yes), then Continue boot."
  Two blank lines went to make room: the text is 14 lines of at most 79 characters, the limit that the existing test enforces
  for 80 x 25.
- `certificate_subject_cn`, `mokmanager_fingerprint`, `key_help` (lines 539-596) compute the name and the two rows from the
  certificate. `plan` (line 992) takes it from the same place as the key file (`_key_roots`: the default deployment, which starts
  next, then the running system), so the text and the file always belong to one certificate, and a new key of the base changes
  both. MokManager's form, from its source (THEORETICAL, [excerpts](fixes/shim-16.1-excerpts.txt)): `[Subject]` starts with
  `CN=` (`get_x509_name`, CN first); `[Fingerprint]` is the SHA-1 of the whole file, ten bytes a row, each as `%02x ` (lower
  case, a blank after it). The values for the image's certificate agree with `openssl x509 -fingerprint -sha1` on
  `data/wellknown-keys/universal-blue-ksign-20240711.pem` (`2B:E9:91:E3:...:78:0D`), whose DER SHA-256 `4e5c6847...` is the
  image's `akmods-ublue.der` (`data/wellknown-keys/index.json`).
- A name longer than 23 characters, not printable ASCII or not readable is left out; the fingerprint is always shown.
- **Without a usable certificate in the image the block has no key entry and no `fallback`** (`render_block`, line 669; a note
  says why). Our decision, fail closed: without the certificate the text cannot say which key is right, and the key file was not
  written by this image. The General entries stay. This cannot happen with a Bazzite base, which ships the certificate.

**The way out, and a trap found on the way (THEORETICAL).** The tester proposed "press Esc and choose Continue boot". In shim
15.8 and 16.1 that would enroll the key: Esc in the `[Enroll MOK]` list leaves the list like "Continue" (`list_keys`, `rc < 0`),
and Esc at "Enroll the key(s)?" returns -1 from `console_select`, while `mok_enrollment_prompt` stops only on 0 ("No")
(MokManager.c 16.1 line 985, 15.8 line 988). So the text and the guide say "Continue, then No, then Continue boot". Not seen on a
screen.

**Guide** (`docs/install-and-recovery.md`): §2 step 5 "Without the password" (lines 223-231) and §7.2 step 3 (lines 665-678) ask
for "View key 0" and give `CN=ublue kernel` and both rows, say how to say no, and are marked **[UNTESTED]** with a link here.
The guide is read on another device: whoever can change the key file can also change what GRUB prints (through the EFI
partition's `grub.cfg`), but not the guide.

**Tests** (all fail on the old code, [run](fixes/tests-on-the-old-code.txt)):
`test_key_text_asks_to_check_the_key_as_mokmanager_shows_it` (exact lines, rows aligned, rows = SHA-1 of the written key file),
`test_key_text_follows_the_certificate_of_the_next_start` (a new deployment with Fedora's certificate: `CN=fedoraca` and its
rows, the key file follows, `status` says stale until `regenerate`), `test_a_certificate_without_a_readable_name_still_gets_its_fingerprint`,
`test_the_name_is_shown_only_where_it_fits` (4 cases, certificates made with `cryptography`),
`test_the_name_reader_never_fails_on_a_damaged_certificate` (every cut and 3 x 1434 changed bytes; INV-21),
`test_no_key_entry_without_the_images_certificate`, `test_the_guide_names_the_key_that_the_image_writes` (both places of the
guide, the values, "not Esc", the order, the level marks), and the changed `test_key_entry_says_what_to_do_on_one_screen`. The
test fixtures now use the real Universal Blue and Fedora certificates instead of made-up DER.

**Repeated experiment (UNIT, grub-emu 2.12).** The 80 x 25 screen while the text waits, every row:
[new](fixes/emu/emu-new-once.80x25.txt), [old](fixes/emu/emu-old-once.80x25.txt). All 14 lines fit below GRUB's messages. The
emulator's second error takes three rows, Fedora's real one two ([the part's picture](pictures/80x25-text.png)), so on a real
80 x 25 screen one more row of GRUB's errors stays visible. `grub-script-check` accepts the block ([log](fixes/grub-script-check.txt)).

**Not shown.** MokManager's "View key 0" screen itself (no VM here; the part's pictures stop at the `[Enroll MOK]` list), so
the exact look of `[Subject]` and `[Fingerprint]` and the Esc behavior are read in the source only. Fedora's GRUB and its real
error lines. The installer's page (installer part; text proposed below).

## F2 (low): an early Esc makes the steps flash past

**Change.** `src/tgos/bootentries.py` line 615: `until sleep --interruptible 1; do true; done` before the wait (the tester's line),
and the reason in `_key_entry`'s docstring. GRUB's `sleep --interruptible` reads keys while it waits, so the loop uses up every
Esc that was pressed before the text was on the screen and ends after one quiet second.

**Tests.** `test_key_entry_waits_for_esc_and_ends_in_a_restart`: every call list starts with the drain now, and two new cases,
`1 1 0 0` (two early Escs: the text stays, the menu comes back after the time limit, no `chainloader`) and `1 0 1 0` (an early
Esc, then a real one). All 7 cases fail on the old code.

**Repeated experiment (UNIT, grub-emu 2.12, the generated block with `fallback` as a number, as the tester did; transcripts in
[fixes/emu/](fixes/emu/), made with the tester's `drive.py`).**

| Keys | Old block | Fixed block |
|---|---|---|
| Esc twice at "Press any key to continue" ([old](fixes/emu/emu-old-escesc.txt), [new](fixes/emu/emu-new-escesc.txt)) | text at 8.12 s, "Opening the blue screen" 8.23 s, `chainloader` 9.23 s | text at 8.12 s, still there at the end (25 s) |
| the same, then Esc 8 s after the text ([old](fixes/emu/emu-old-escesc-then-esc.txt), [new](fixes/emu/emu-new-escesc-then-esc.txt)) | `chainloader` at 9.21 s, before the new Esc | new Esc 16.15 s, "Opening" 16.25 s, `chainloader` 17.25 s |
| Esc during "Falling back" ([old](fixes/emu/emu-old-escfall.txt), [new](fixes/emu/emu-new-escfall.txt)) | text 8.01 s, "Opening" 8.11 s, `chainloader` 9.11 s | text 8.01 s, still there at the end (20 s) |
| the same, then Esc 8 s after the text ([old](fixes/emu/emu-old-escfall-then-esc.txt), [new](fixes/emu/emu-new-escfall-then-esc.txt)) | `chainloader` 9.11 s | new Esc 16.04 s, `chainloader` 17.14 s |
| Enter, then Esc 3 s after the text ([old](fixes/emu/emu-old-once.txt), [new](fixes/emu/emu-new-once.txt)) | Esc 11.02 s, `chainloader` 12.12 s | the same: Esc 11.02 s, `chainloader` 12.12 s |

The last row shows that the drain does not delay a deliberate Esc. An Esc within the first second after the text appears is used
up, too; the next one works.

**Not shown.** Real firmware's keyboard buffer (the tester: *needs physical*), Fedora's GRUB in a VM.

## F3 (low): the key-file write trusts whatever lies at its fixed names

**Change.** `src/tgos/bootentries.py` lines 842-951:

- `_read_regular`: `os.open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)`, `fstat`, `S_ISREG` or an error ("not a
  regular file; left as it is"), at most `len(want) + 1` bytes. A link at the key file's name is not followed, a FIFO no longer
  blocks, and neither is touched.
- `_write_new`: `tempfile.mkstemp(prefix=".TGOS-KERNEL-KEY.", suffix=".tmp", dir=<EFI>)` (random name, `O_CREAT | O_EXCL |
  O_NOFOLLOW`, mode 0600), `os.write` until done, `fsync`; then `os.replace` and `fsync` of the directory, both through the
  directory's descriptor. On an error the temporary file is removed.
- `_remove_leftovers`: before a write, `TGOS-KERNEL-KEY.tmp` (the old fixed name) and `.TGOS-KERNEL-KEY.*.tmp` are removed only
  when `lstat` shows a regular file. Links and folders stay.
- `ENOSPC` with a different old file (a regular file that is not the image's certificate): the old file is removed, the
  directory synced, and the write tried once more. If that fails as well, the result says so; there is then no key file, and
  GRUB hides the entry. A wrong key file is worse than none.
- `tgos bootentries status` exits **1** when the key file is missing, different or unusable (`KEY_FILE_WRONG`, line 1142; exit
  code at line 1193), and says what to do ("'sudo tgos bootentries regenerate' writes it"). A PC without an EFI partition and a
  user who cannot read it stay at 0. `up_to_date` (what `tgos mode` reads) is unchanged. Our decision: the tester asked for a
  non-zero exit or a release-test check; the exit code does both, because the release test's check d already requires exit 0
  after every restart (`lab/image-runtime-checks.sh` `bootentries_check`, lines 113-119). The units run `regenerate`, which still returns 0 whatever
  happens to the key file; `test_status_exit_code_follows_the_key_file` also checks that both units run `regenerate --quiet`
  and never `status`.

**Tests** (each fails on the old code): `test_nothing_at_the_temporary_names_is_followed_or_used` (link at both temporary name
forms, a folder, a regular leftover; then a folder at the old fixed name), `test_a_full_partition_does_not_keep_a_foreign_key_file`,
`test_something_else_at_the_key_files_name_is_reported_at_once` (FIFO, link, folder; a 5 s limit, and the old code's blocked
thread is released afterward), `test_status_exit_code_follows_the_key_file`, and the changed
`test_a_key_file_that_cannot_be_written_never_fails_the_service` ("full, an older file": the old file is now removed) and
`test_key_file_in_the_journal_status_and_dry_run` (DIFFERENT gives exit 1). The two "damaged" cases now break `os.open` as well,
because the new code no longer calls `Path.read_bytes`.

**Repeated experiment (UNIT, real tmpfs at `<boot>/efi`, the tester's `keyfile.py` with only the scratch folder changed,
plus the case "folder at the key's name" that its log had and its tool not).** [Old code](fixes/keyfile-old.txt),
[fixed code](fixes/keyfile-new.txt):

| Case | Old code | Fixed code |
|---|---|---|
| link at `TGOS-KERNEL-KEY.tmp` | the victim outside the partition overwritten with the certificate, the link renamed to the key's name | victim unchanged, key file a regular file with the certificate, the link left |
| folder at `TGOS-KERNEL-KEY.tmp`, another certificate in the key file | `failed` twice, the other certificate stays | `written`, then `current` |
| 64 KiB partition filled up, another certificate in the key file | `failed`, the other certificate stays | `written` ("the different old file was removed first") |
| FIFO at the key's name | still running after 10 s | `failed ... not a regular file` at once |
| `/boot/efi` a link | `none` | `none` (unchanged) |
| folder at the key's name | `failed` twice | `failed` twice ("not a regular file; left as it is") |

**Not shown.** The kernel here cannot mount vfat, so nothing ran on FAT: not `flock` on a FAT directory, not `mkstemp`'s name
there, not the rename over an existing file (the part's own run saw the old code's rename on real FAT in a VM, VIRTUAL). FAT has no
links and no FIFOs (tester, `fusefat`). No unit runs under systemd here.

## F4 (low): two runs at the same time can leave an empty key file

**Change.** `sync_key_file` holds `fcntl.flock(LOCK_EX)` on an `O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC` descriptor of
the EFI directory from the read to the end of the write (not in `--dry-run`/`status`, which only read; a reader sees the old or
the new file, never a part, because the file is replaced by a rename). With F3's random names a second run can no longer truncate
the first run's file.

**Test.** `test_runs_at_the_same_time_never_show_a_wrong_key_file`: three runs, a deleter and a reader for 1.5 s. On the old
code it saw an empty key file 271 times in 1.5 s and failed ([run](fixes/tests-on-the-old-code.txt)); without the lock alone it failed 5
of 5 times with 458 to 647 failed runs ([faults](fixes/mutations.txt)).

**Repeated experiment (UNIT, the tester's 20 s case on real tmpfs).** Old code: `{'absent': 776484, 'CERT': 4154, 'OTHER len=0':
448}`, 2537 runs failed. Fixed code: `{'absent': 848785, 'CERT': 10383}`, 0 runs failed, no temporary file left
([old](fixes/keyfile-old.txt), [new](fixes/keyfile-new.txt)).

**Not shown.** A power loss during a write (no test can cut power here); the order write, `fsync`, rename, directory `fsync` is
the one `atomic_write` already uses for `custom.cfg`.

## F5 (low): the fallback by name rests on Fedora's GRUB

**Change.** The module docstring (`src/tgos/bootentries.py` lines 62-68) no longer cites upstream's `normal/menu.c` as the reason
that `set fallback=tgos-enroll-key` works. It says that upstream GRUB 2.12 reads `fallback` as numbers only and gives up on an id
without a message, that Fedora's patched GRUB took the id in the lab VMs ([README](README.md), case `missed-request`), and that
the release run checks it. The upstream behavior is the tester's ([log](prover/logs/emu-1-fallback-by-id.screens.txt)); our
emulator runs use a number for the same reason.

Not changed: the path `${fw_path}${cmdpath}`. The tester's optional fix (`if [ -n "${cmdpath}" ] ...`) adds two measured commands
and changes the PCR 8 lines that the verdict tests pin; a GRUB that sets both variables would hide the entry without a message,
which is the same safe dead end as a GRUB that ignores the id. Both are for the release-run check below to catch.

**The check the release run must add** (HANDOFF-0.1.8.md §6 step 8 (a) has the start of it; proposed wording below): on the real
0.1.8 image in the VM, with Secure Boot on and the blue screen missed on purpose ("Continue boot"), the next start must open
"TGOS does not start: bad shim signature? ..." **by itself**, without a key pressed in the menu. If it does not (Fedora's GRUB
dropped the patch, or sets both `fw_path` and `cmdpath`), the release stops. In the same run: "View key 0" must show
`CN=ublue kernel` and the two rows (take a picture), Esc twice at "Press any key to continue" must leave the text on the screen,
and `sudo tgos bootentries status` must exit 0 after the enrollment.

**Test.** None can see this (the bash model and upstream's emulator both differ from Fedora's GRUB). That is why it stays as a
known issue (below).

## F6 (low): §7.2 has no evidence link and no level

**Change.** `docs/install-and-recovery.md` §7.2 (line 660): the mark **[VERIFIED, virtual]** with a link to this
folder's [record](README.md), after the paragraph about the entry; the part's sentence "If the same message comes again after that, the kernel file is
damaged: choose the previous version (`ostree:1`) in the boot menu, if there is one" (lines 680-681); the new step 3 (F1) carries
**[UNTESTED]** and a link here, and so does the new sentence in §2 step 5.

**Test.** `test_the_guide_names_the_key_that_the_image_writes` checks both marks and links; it fails on the old guide.

## HANDOFF-0.1.8.md §5: a staged update from 7.3.5 to 7.3.6

`test_a_staged_update_from_7_3_5_to_7_3_6`: 0.1.7 (kernel `7.3.5-ogc3.1`) runs, the update to 0.1.8 (base 45.20261207, kernel
`7.3.6-ogc4.1`) is deployed but has no BLS entry yet (nothing changes), then it is finalized as ostree does at the shutdown (the
other loader folder, the link switched). The shutdown unit's run gives `tgos-general-0` the 7.3.6 kernel and `tgos-general-1` the
7.3.5 one, the guards name both kernels, the key entry names the certificate of the new deployment, the key file is current, and
`status` is up to date. `test_generated_kargs_d_is_what_bootentries_strips` now runs with both module folders. The new test fails
on the old code only because it checks the new key text.

## What none of this shows

No VM and no real PC ran any of it. Not seen: MokManager's "View key 0" screen, its Esc behavior, Fedora's GRUB with the drain
line, real FAT through the kernel's vfat driver, the units under systemd 258, a power loss during the write. The emulator is
upstream GRUB 2.12 from Ubuntu with a stub `chainloader`, `lockdown=y` set by hand and `fallback` as a number.

## Security invariants

None is weakened. [INV-17](../../../../docs/security-invariants.md#inv-17) (TGOS adds no key to the boot chain): unchanged; the
check makes a wrong key less likely to be enrolled by an honest person. [INV-21](../../../../docs/security-invariants.md#inv-21)
(malformed input fails closed): the hand-written DER reader returns no name on any damage and never raises (tested). No verdict
code changed; the PCR 8 tests (`test_the_new_lines_change_no_verdict`, `test_a_boot_that_ran_the_key_entry_is_still_refused`)
pass with the new body, which is measured as part of the one `menuentry` event.

## Proposed texts

For files that this part must not edit. Still to be decided. Texts in code blocks are written for their target file, so their links
are relative to that file.

### docs/known-issues.md

New row under "Defects in TGOS":

```text
| KI-46 | The boot menu's way back to the key screen depends on Fedora's GRUB: the block sets `fallback=tgos-enroll-key` (an id), which upstream GRUB 2.12 ignores without a message, and it finds MokManager at `${fw_path}${cmdpath}`, which breaks if a GRUB sets both. No unit test can see either (`src/tgos/bootentries.py`, module docstring; [record](../evidence/fixes/real-pc/menu/FIXES.md#f5-low-the-fallback-by-name-rests-on-fedoras-grub)). | 0.1.8 | After such a GRUB update the entry no longer opens by itself, or is hidden, and a PC without the key is back at 0.1.7's dead end: §7.2's way with Secure Boot off. No wrong verdict. | Open; the release run checks that the entry opens by itself (HANDOFF §6 step 8 (a)) |
```

KI-35, add to its list:

```text
the key check with "View key 0" and the way out "Continue, then No" ([install-and-recovery.md](install-and-recovery.md) §2 step 5, §7.2)
```

### HANDOFF-0.1.8.md

- §5, the row "A staged update from 7.3.5 to 7.3.6": state "done (`tests/test_bootentries.py`
  `test_a_staged_update_from_7_3_5_to_7_3_6`; `test_generated_kargs_d_is_what_bootentries_strips` with both module folders)".
- §6 step 8 (a), after "the key is enrolled from disk": "after "View key 0" showed `CN=ublue kernel` and the fingerprint rows
  `2b e9 91 e3 b1 b5 40 70 f4 3d` / `80 bb 13 eb c6 57 e5 a3 78 0d` (a picture of that screen turns the guide's **[UNTESTED]**
  into VIRTUAL). The entry must open **by itself** (a GRUB that ignores `fallback` by id fails here: KI-46). Also: Esc twice at
  "Press any key to continue" leaves the text on the screen; with another certificate as `TGOS-KERNEL-KEY.cer`, "Continue, then
  No" enrolls nothing; after the enrollment `sudo tgos bootentries status` exits 0".
- §7 risk 1: replace "a person can be led to enroll whatever certificate lies in the key file; the steps can flash past after an
  early Esc" by "the key check on the screen and in the guide was read in shim's source, not seen (menu FIXES.md)".
- §7, the question "Should the boot-menu text, the installer's page and the guide ask to check the key": "Done for the boot menu
  and the guide (menu FIXES.md F1); open for the installer's page".

### docs/protected-gaming-mode.md, lines 372-374 (exit codes)

"`tgos bootentries status` returns 1 also when the TGOS block is not up to date, or when `TGOS-KERNEL-KEY.cer` on the EFI partition
is missing, different from the image's certificate or not a regular file. A PC without an EFI partition, or a user who cannot
read it, does not count."

### lab/image-runtime-checks.sh

Line 20: "d  `tgos bootentries status` after every reboot: exit 0 (the General entries match the deployments, and the key file
is the image's certificate)". Line 117, the verdict text: "tgos bootentries status: up to date, key file included (exit 0)". The
menu part's need ("a line '/boot/efi/TGOS-KERNEL-KEY.cer: up to date'") is then covered by the exit code; the check for the
line beginning with `  tgos-enroll-key: ` is still worth adding.

### evidence/fixes/real-pc/menu/README.md

Under "What the screens say", after screen 6: "Since the test's F1 the text asks for "View key 0" first: it should show
`[Subject]` `CN=ublue kernel, O=Universal Blue` and `[Fingerprint]` `2b e9 91 e3 b1 b5 40 70 f4 3d` / `80 bb 13 eb c6 57 e5 a3 78 0d`
(read in shim's source, not seen: [FIXES.md](FIXES.md))." Under "The key file": "Since the test's F3 and F4: one run at a
time, a random temporary name, only a regular file is read, and a different file on a full partition is removed
([FIXES.md](FIXES.md))."

### The installer's page (installer part)

Beside the steps for "Enroll key from disk", the same check: "Choose View key 0. Go on only if it shows CN=ublue kernel and the
fingerprint 2b e9 91 e3 b1 b5 40 70 f4 3d / 80 bb 13 eb c6 57 e5 a3 78 0d. Otherwise choose Continue, then No (not Esc), then
Continue boot." Better computed from `/etc/pki/akmods/certs/akmods-ublue.der` as `tgos.bootentries.key_help` does.

### DEVELOPMENT.md section 4

```text
| E-076 | 2026-12-15 | **The independent test's findings on the way back to the key screen, fixed (UNIT).** The boot menu's text and the guide now ask for "View key 0" and name `CN=ublue kernel` and MokManager's SHA-1 fingerprint rows, computed from the certificate that is also written as the key file; the way out is "Continue, then No", because MokManager takes Esc at "Enroll the key(s)?" as yes (read in shim 15.8 and 16.1, not seen). An early Esc no longer makes the text flash past (one drain line). The key file is read without following links or waiting on FIFOs, written through a random temporary name with one run at a time, and a different file on a full partition is removed; `tgos bootentries status` exits 1 for a wrong key file ([record](evidence/fixes/real-pc/menu/FIXES.md)) | **Fixed at UNIT level.** 92 tests pass; the final test file on the old code: 28 failed. GRUB 2.12's emulator: two early Escs, text still there after 17 s (old: MokManager after 1.1 s). Real tmpfs: link, folder, FIFO, full partition and 20 s of concurrent runs all as intended (old: 448 empty files seen, 2537 runs failed). 16 of 16 planted faults caught. Not shown: any VM or real PC, the "View key 0" screen, Fedora's GRUB, real FAT. The fallback by id still depends on Fedora's GRUB (KI-46, release-run check) |
```

## Needs applied, 2026-12-15

Applied in the documentation step of 0.1.8 (HANDOFF-0.1.8.md §6 step 4), in a cloud container without a VM or a lab. Line
numbers are those after that step. Each changed lab script passed `bash -n`; no lab has run one, so each is **[UNTESTED]**.
Rows that name DEVELOPMENT.md, HANDOFF-0.1.8.md or docs/status.md were applied in the commits right after this one.

From the part's [report](REPORT.md#needs-from-others-documents-lab-scripts-release-test):

| Need | State |
|---|---|
| `docs/install-and-recovery.md` §7.2, the text that opens it | Done, `docs/install-and-recovery.md:667-700`: the three causes and "General mode does not help", the picture, step 1 with the photo and "Too late?", step 2 with the disk's names and the `PciRoot` picture. The report's table became the numbered steps that F1 had written, with the key check (step 3) and the mark of F6. The old way with Secure Boot off follows below them |
| The same file, five other places | Done: (1) `:220-221`; (2) `:238-240` and the row at `:618`; (3) the row at `:602`; (4) the boot menu's table, `:395`; (5) "What stays", `:659-660` |
| `docs/architecture.md`, a bullet on the way back | Done, `docs/architecture.md:219-229`, with the key check (E-076) and KI-46 |
| `docs/protected-gaming-mode.md`, lines 259 and 272 | Done, `docs/protected-gaming-mode.md:260-261` and `:276-278` |
| `docs/physical-validation.md`, lines 74-75 | Done, `docs/physical-validation.md:78-80`, in one step with the installer part's sentence |
| `docs/threat-model.md`, R9 | Done, `docs/threat-model.md:347-351`, with the key check (UNIT, E-076) |
| `lab/image-runtime-checks.sh`, `bootentries_check` | Done, `lab/image-runtime-checks.sh:20-22` and `:115-124`: exit 0, a line that begins with `  tgos-enroll-key: `, and the line `/boot/efi/TGOS-KERNEL-KEY.cer: up to date` (since F3 the exit code covers the key file too; the line check stays, because it also fails when no key-file line is printed at all). Tried with stand-ins for `gssh` and `verdict`: a good output passes; a missing key file, a missing entry and exit 1 each fail (UNIT). **[UNTESTED]** in the lab |
| `lab/image-install-test.sh`, one start where the blue screen is missed on purpose | Deferred to the release run, HANDOFF-0.1.8.md §6 step 8 (a): it needs a built 0.1.8 image and a VM with Secure Boot |
| `lab/image-build.sh:177`, `WantsMountsFor` | Done, `lab/image-build.sh:177` |
| The installer's page, one sentence beside "Write this down now" | Not done: it is code under `image/installer/` (`kernel_key.py`), and F1 asks for the key check on that page too. It needs an Anaconda VM to be shown. Open question in HANDOFF-0.1.8.md §7 |
| `image/README.md`, the list of tests | Done, `image/README.md:269-270` |

From "Proposed texts" above:

| Text | State |
|---|---|
| `docs/known-issues.md`, KI-46 | Done, `docs/known-issues.md:23` |
| `docs/known-issues.md`, KI-35 | Done, `docs/known-issues.md:44` |
| HANDOFF-0.1.8.md §5, §6 step 8 (a), §7 | Done in HANDOFF-0.1.8.md |
| `docs/protected-gaming-mode.md`, exit codes | Done, `docs/protected-gaming-mode.md:379-381` |
| `lab/image-runtime-checks.sh` | Done as in the row above; the header names the key file too |
| `evidence/fixes/real-pc/menu/README.md` | Done, [README.md](README.md) lines 41-43 and 85-86, each marked "Added on 2026-12-15" |
| The installer's page, the key check | Not done: code under `image/installer/`, see above |
| DEVELOPMENT.md section 4 | Done as E-076; the part's row is E-072 |

## After the final review (2026-12-15)

The final review ([REVIEW-2026-12-15.md](../REVIEW-2026-12-15.md)) could not confirm that Fedora's signed GRUB has the command `true`
used by the drain line of F2. The line is now `until sleep --interruptible 1; do echo -n; done` (the block already relies on `echo`).
Repeated in grub-emu 2.12: [Esc twice](fixes/emu/emu-echo-escesc.txt) (the text stays to the end) and
[Esc during "Falling back", then Esc](fixes/emu/emu-echo-escfall-then-esc.txt) (MokManager 1.0 s after the new Esc), as with `true`.
UNIT. Fedora's real GRUB is still a check of the release run.
