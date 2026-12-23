> Kept as written on 2026-12-15, apart from words about who did the work, by an independent tester that did not write the code. It ran in a cloud container without VMs, a lab or a TPM, so its results are UNIT or THEORETICAL. Paths to logs and scripts are relative to this folder; other paths are relative to the repository's root. What was fixed after it is recorded in HANDOFF-0.1.8.md and the experiment log.

# Result of the independent test: part "menu" of TGOS 0.1.8 (2026-12-15)

Independent tester. We did not write this code. Tree: branch `claude/project-thread-thmbd0` (HEAD `bb04c6c`), compared with
`5c9b454` (0.1.7). Everything here is **UNIT** (tests, scripts, real files, real mounts and GRUB 2.12's own emulator in this
container) or **THEORETICAL** (read in the sources of GRUB 2.12 and shim 15.8). Nothing here is VIRTUAL or PHYSICAL. Raw output
is in `logs/`, our scripts in `tools/`.

## 1. Verdict

**needs_fixes.**

The boot-menu entry does what the change's author says, and it does not change a verdict. We added its four PCR 8 events to five real
GRUB boot logs: every check and every verdict stayed the same, with no anomaly. The policy reads only the first word of a PCR 8
command, and none of the new commands is a kernel load, a command line or a second boot loader. GRUB's own parser accepts the
block. In GRUB's emulator the fallback, the one-shot General mode, a GRUB password and the one-hour time limit behave as
described. The change's 27 planted faults are all caught again.

Four things should be fixed before release. The steps on the screen and in the guide never ask the person to check the key
before it is enrolled (medium). An Esc pressed a moment too early makes the steps flash past for about one second (low). The
key-file write trusts whatever already sits at its fixed names and is not safe when two runs overlap (low). The automatic
fallback depends on Fedora-only GRUB behaviour that no unit test can see, and the guide's new §7.2 has no evidence link (low).

## 2. Findings

### F1. medium: the steps never ask the person to check the key before it is enrolled

- **Where:** `src/tgos/bootentries.py:123-137` (`KEY_HELP`, what GRUB prints); `docs/install-and-recovery.md:223-226` (§2 step 5,
  "Without the password") and `:657-660` (§7.2, steps 1-3).
- **Problem:** The person is told to take whatever `TGOS-KERNEL-KEY.cer` lies on the EFI partition and to choose
  Continue, Yes, Reboot. MokManager's own screen says "Remember to make sure it is a genuine key before Enrolling it" (shim
  `MokManager.c:2067`; the change's README, screen 4). It offers "View key 0", which shows `[Subject]` and a SHA-1
  `[Fingerprint]` (shim `MokManager.c:424-446`, `570-590`). TGOS's steps skip that check.
  On a PC with Windows, the EFI partition is shared, and an administrator on Windows can replace the file. TGOS does not repair
  it, because TGOS cannot start while the key is missing. TGOS also does not repair it when the partition is full or when a
  directory has the temporary name (F3).
  A wrong key enrolled this way is trusted by shim for every program that shim starts on this PC. SB-3 then fails, so TGOS's own
  verdict stays correct (`not_met`), but the PC keeps trusting the key until somebody removes it.
  A person at the keyboard gains no new power: in 0.1.7 GRUB's command line could already start MokManager (§3, point d). The
  risk is that TGOS's own instructions teach an honest person to skip the check.
- **Proof:**
  `grep -n "View key" src/tgos/bootentries.py docs/install-and-recovery.md` finds nothing. In `src/shim-15.8`,
  `grep -n genuine MokManager.c` prints `2067: L"Remember to make sure it is a genuine key before Enrolling it",`.
  A different certificate stays on the partition (UNIT, real tmpfs mount, `logs/keyfile-cases.txt`):
  `full-with-other` gives `'state': 'failed', 'note': '[Errno 28] No space left on device'` and then
  `key file is the image's cert: False | still the other cert: True`.
  The earlier independent test saw MokManager enrol a foreign certificate in a VM (HANDOFF §3, **[UNVERIFIED]**). We could not repeat that
  here because there is no VM.
- **Fix:**
  1. In `KEY_HELP`, replace step 4 with two lines (14 lines in all, within the change's limit):
     `"  4. TGOS-KERNEL-KEY.cer, then View key 0: go on only if it shows"` and
     `"     CN=ublue kernel and [Fingerprint] 2b e9 91 e3 b1 b5 40 70 f4 3d ..."`.
     The `[Fingerprint]` line is the SHA-1 of the image's certificate (`data/wellknown-keys/universal-blue-ksign-20240711.pem`,
     whose DER SHA-256 `4e5c6847…` is the image's `akmods-ublue.der`). Show all ten bytes of MokManager's first row: a shorter
     prefix can be brute-forced, because MokManager does not check the certificate's self-signature. Better still, compute the
     text from `kernel_certificate()` when the block is written, so that it stays right after a key change. With this change
     `tests/test_bootentries.py` still passes (our copy: `fixed2`, diff in `logs/sketch-key-text-and-drain.diff`).
  2. In the guide (§2 step 5 "Without the password", §7.2 step 2), add: "Choose **View key 0** first. Go on only if
     `[Subject]` shows `CN=ublue kernel` and `[Fingerprint]` shows `2b e9 91 e3 b1 b5 40 70 f4 3d` /
     `80 bb 13 eb c6 57 e5 a3 78 0d`. Otherwise press Esc and choose Continue boot". The guide is read on another device. An
     attacker who can write the EFI partition can also change what GRUB prints, but not the guide.
  3. The installer's page should get the same check (installer part; HANDOFF §7 asks for a decision).

### F2. low: an Esc pressed a moment too early makes the steps flash past

- **Where:** `src/tgos/bootentries.py:533-535` (`if ! sleep --interruptible 3600` and the `until` loop after it).
- **Problem:** GRUB's `sleep --interruptible` takes keys that were pressed before the entry started. GRUB's "Press any key to
  continue..." consumes only one key, and during "Falling back to ..." GRUB sleeps 2.5 s without reading keys
  (`grub-core/normal/menu.c:62-75`, `:833-840`). A second Esc, or an Esc during that pause, is still waiting when the entry
  starts. The entry then prints the steps and starts MokManager about one second later, which clears the screen. The change's
  case `esc-three-times` pressed Esc only after the text was on the screen (`evidence/fixes/real-pc/menu/cases.txt`), so this
  case was not covered. It can be recovered: "Continue boot" restarts the PC, and the entry comes again.
- **Proof (UNIT, `grub-emu` 2.12, the generated block, `fallback` set to the entry's number because upstream GRUB takes only
  numbers; see F5):** Esc twice at "Press any key to continue..." (`logs/emu-3-esc-twice.txt`):
  `8.12 out '"bad shim signature": this PC ...` / `8.21 out 'Opening the blue screen ...'` /
  `9.21 out 'CHAINLOADER-CALLED .../EFI/fedora/mmx64.efi'`.
  Esc once during "Falling back to" (`logs/emu-4-esc-at-falling-back.txt`): text at 8.02 s, "Opening the blue screen" at 8.12 s,
  chainloader at 9.12 s. Nobody can read or photograph 13 lines in one second.
- **Fix:** first empty the keyboard buffer, then wait for a new Esc. Add one line before the wait:
  `"\tuntil sleep --interruptible 1; do true; done",`. Tested in the same emulator: with Esc twice the text stayed until a new Esc
  8 s later (text at 8.11 s, new Esc at 16.14 s, chainloader at 17.24 s; `logs/emu-5-fixed-esc-twice.txt`). With Esc during the
  pause the result was the same (`logs/emu-6-fixed-esc-at-falling-back.txt`). `grub-script-check` accepts it. Only the expected
  call lists of `test_key_entry_waits_for_esc_and_ends_in_a_restart` need one more `sleep 1` at the front.

### F3. low: the key-file write trusts whatever sits at its fixed names

- **Where:** `src/tgos/bootentries.py:763` (one fixed temporary name `TGOS-KERNEL-KEY.tmp`), `:773` (`path.read_bytes()`),
  `:783-787` (`open(tmp, "wb")`, `os.replace`).
- **Problem and proof (UNIT, real tmpfs mounted at `<boot>/efi`, `logs/keyfile-cases.txt`):**
  - A symbolic link at the temporary name is followed. The certificate is written into the file that the link points to, and the
    link itself is then renamed to `TGOS-KERNEL-KEY.cer`: `victim now: b'0\x82\x05\x96ublue kernel ubl' len 1434 (was
    b'precious data\n')`, `ESP: [('TGOS-KERNEL-KEY.cer', 'lrwxrwxrwx', 32)]`.
  - A directory at the temporary name blocks every later write, so an old or foreign certificate stays for good:
    `'state': 'failed', 'note': "[Errno 21] Is a directory: '.../TGOS-KERNEL-KEY.tmp'"`, twice, then
    `key file is the image's cert: False`.
  - A full partition keeps a different certificate (see F1).
  - A FIFO at the key's name blocks the read for ever: `sync_key_file still running after 10.0s: True`. In the units that
    costs 2 minutes (`TimeoutStartSec=2min` and `TimeoutStopSec=2min`). `tgos mode general`, `tgos mode status` and
    `tgos bootentries status` also call it and have no time limit.
  - A directory at the key's name: `failed`, every run (GRUB's `[ -f ]` then hides the entry, so that case is safe).

  `tgos bootentries status` exits 0 even when the file is DIFFERENT (by design, see the test), so nobody notices.
  The EFI partition is FAT on real PCs, and FAT has no links and no FIFOs: `ln -s` on a FAT32 image mounted with `fusefat` gave
  "Function not implemented". The partition is also writable only by root (or an administrator on Windows). So these are
  hardening faults, not a privilege escalation.
- **Fix (sketch tested in `fixed`, diff in `logs/sketch-sync_key_file.diff`):**
  - Read the target with `os.open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)`. Then `os.fstat` and require
    `stat.S_ISREG`, otherwise report `failed`. Read at most `len(want) + 1` bytes.
  - Write through `tempfile.mkstemp(prefix=".TGOS-KERNEL-KEY.", suffix=".tmp", dir=esp)`. That is a random name opened with
    `O_CREAT | O_EXCL | O_NOFOLLOW` and mode 0600, so an existing link or directory is never used. Then `write`, `os.fsync`,
    `os.replace(tmp, path)` and `os.fsync` of the directory. On any error, `os.unlink(tmp)`.
  - Before writing, remove left-over temporary files (`TGOS-KERNEL-KEY.tmp` and `.TGOS-KERNEL-KEY.*.tmp`), but only when
    `os.lstat` shows a regular file. Never follow a link, and never remove a directory.
  - On `ENOSPC`, if the old file is a regular file that differs, unlink it and try once more. A wrong key file is worse than
    none, because without the file GRUB hides the entry.
  - Make a DIFFERENT file visible to the release test (the open `lab/image-runtime-checks.sh` change from the change's
    "needs"), or give `status` a non-zero exit code for it.

  With the sketch the same attacks give: victim unchanged, `written` despite the directory, `written` on the full partition (the
  foreign certificate is gone), and `failed ... is not a regular file` for the FIFO, at once (`logs/keyfile-cases-sketch.txt`).
  Three cases of `test_a_key_file_that_cannot_be_written_never_fails_the_service` then need changes. The two "damaged" cases
  monkeypatch `Path.read_bytes`, which the sketch no longer calls. The "full, an older file" case expects the old file to stay.

### F4. low: two runs at the same time can leave an empty key file

- **Where:** `src/tgos/bootentries.py:757-799`. A second caller is `tgos mode general` (dashboard, `ujust tgos-mode`), which runs
  `regenerate` (`src/tgos/mode.py:207`) and can overlap with `tgos-bootentries.service` or a hand-run `regenerate`.
- **Problem:** both runs open the same temporary name with `O_TRUNC`. One run renames the file while the other has just
  truncated it, so for a moment the key file is empty under its final name. A power cut at that moment leaves an empty key
  file, which GRUB's `[ -f ]` still accepts.
- **Proof (UNIT, `logs/keyfile-cases.txt`, case `concurrent`):** three writer threads, one thread deleting the file to force
  writes, one reader, 20 s: `contents seen at the key file's name: {'absent': 785978, 'CERT': 3660, 'OTHER len=0': 347}`, and
  2524 runs ended in `failed` (`[Errno 2] No such file or directory: '.../TGOS-KERNEL-KEY.tmp' -> '.../TGOS-KERNEL-KEY.cer'`).
  The last file was right.
- **Fix:** hold `fcntl.flock(dfd, fcntl.LOCK_EX)` on an `O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC` descriptor of the
  EFI directory for the whole read-compare-write, and use the random temporary name of F3. With both, the same run saw no empty
  file and no failed run: `{'absent': 807657, 'CERT': 37875}`, `runs not written/current: 0` (`logs/keyfile-cases-sketch.txt`).

### F5. low: the automatic fallback rests on two Fedora-only GRUB behaviours that no unit test can see

- **Where:** `src/tgos/bootentries.py:542` (`set fallback=tgos-enroll-key`), `:524` (`"${fw_path}${cmdpath}"`). The docstring at
  `:62-63` cites upstream's `grub-core/normal/menu.c` as the reason that the fallback works.
- **Problem:** upstream GRUB 2.12 reads `fallback` only as entry numbers. A name makes it give up
  (`normal/menu.c` `get_and_remove_first_entry_number`: `grub_strtoul`, otherwise `grub_env_unset (name)` and `-1`). So the
  automatic opening of the entry works only with Fedora's patched GRUB. The change's author saw it work there (VIRTUAL). Upstream also
  sets `cmdpath` (`kern/main.c:133-140`), Fedora `fw_path`. If a later GRUB set both, the path would read
  `(hd0,gpt1)/EFI/fedora(hd0,gpt1)/EFI/fedora` and the entry would vanish without a message. Both failures are silent and safe,
  because they lead back to 0.1.7's dead end, not to a wrong verdict. The bash model in `tests/test_bootentries.py` cannot catch
  either of them.
- **Proof (UNIT, `grub-emu` 2.12 with the unchanged block, `logs/emu-1-fallback-by-id.screens.txt`):** after the default entry
  fails, the emulator prints `Failed to boot both default and fallback entries.` and never opens `tgos-enroll-key`.
- **Fix:** correct the docstring (name Fedora's patch, not upstream's code). Put the change's planned release-VM step
  (`lab/image-install-test.sh`: a start with the key missing must open the entry by itself) into the release checklist, so that a
  GRUB update that loses either behaviour is caught. Optionally make the path independent of which variable is set:
  `if [ -n "${cmdpath}" ]; then set tgos_efi="${cmdpath}"; else set tgos_efi="${fw_path}"; fi`. That costs two more measured
  commands, which the policy ignores like the others.

### F6. low: the new §7.2 text has no evidence link and no level

- **Where:** `docs/install-and-recovery.md:653-660`.
- **Problem:** "Since 0.1.8 the boot menu leads back to the blue screen ..." and its three steps carry neither a record link nor
  a level. CLAUDE.md rule 2 asks for both. The change's proposed text had `**[VERIFIED, virtual]**` and a link to
  `evidence/fixes/real-pc/menu/README.md`, and both were dropped. Its sentence "If the same message comes again after that, the
  kernel file is damaged: choose the previous version" is missing too.
- **Proof:** `sed -n 648,664p docs/install-and-recovery.md` has no `evidence/` link and no `VERIFIED`/`UNTESTED` marker. The
  change's text is in `evidence/fixes/real-pc/menu/REPORT.md`, "Needs from others".
- **Fix:** add `**[VERIFIED, virtual]** ([record](../evidence/fixes/real-pc/menu/README.md))` and the sentence about the damaged
  kernel. Add the check of F1 in the same edit.

## 3. HANDOFF section 3, the "menu" points

| Point | Answer |
|---|---|
| A person can be led to enrol a wrong key; `KEY_HELP`, §2 step 5 and §7.2 have no check | **Confirmed** (THEORETICAL for what MokManager then does; UNIT for a foreign file staying on the partition). The text is unchanged at `src/tgos/bootentries.py:123-137` and in the guide; MokManager itself warns (shim `MokManager.c:2067`). See F1 for the fix with the fingerprint. The VM result of the earlier independent test was not repeated (no VM here). |
| The steps flash past after Esc twice at "Press any key", or once at "Falling back" | **Confirmed** (UNIT, grub-emu): about 0.1 s until "Opening the blue screen", about 1.1 s until MokManager. Fix with one drain loop, shown working in the same emulator (F2). |
| `sync_key_file`: right file for no file / another certificate | **Confirmed** on tmpfs (another certificate replaced). Lower-case name, DOS read-only attribute and a 20 MB file were **not repeated**: the kernel here cannot mount vfat, and `fusefat` would not overwrite files. |
| Old file stays with a directory at the temporary name, and on a full partition with another certificate | **Confirmed** (UNIT, tmpfs; F3, F1). |
| A directory with the key's name stays | **Confirmed**: `failed` at every run; GRUB's `[ -f ]` then hides the entry. |
| The unit still succeeds then | **Confirmed** by the change's tests (exit 0, `NOT WRITTEN` in the journal); by design. |
| `/boot/efi` as a symbolic link: nothing written | **Confirmed**: `'state': 'none', 'note': 'no EFI partition is mounted at ...'` (`os.path.ismount` is false for a link). Safe; it only matters on setups that do not mount the partition at `/boot/efi` itself. |
| On tmpfs a link at the temporary name is followed | **Confirmed**, and worse than reported: the link itself also ends up as `TGOS-KERNEL-KEY.cer` (F3). FAT has no links. |
| Concurrent runs: failures, last file right | **Confirmed**, plus an empty key file visible under its final name 347 times (F4). |
| 0.1.7: MokManager could be started from GRUB's command line (`chainloader`, `boot`) | **Confirmed, THEORETICAL**: in GRUB 2.12 `chainloader` is registered with plain `grub_register_command` (`loader/efi/chainloader.c:436`), not the lockdown variant, and the command line asks for a password only when `superusers` is set. Not run here. Upstream sets `cmdpath` (`kern/main.c:133-140`); that Fedora's GRUB sets only `fw_path` we could not read (no Fedora source here). |
| 12 of 12 small-VM cases pass; 27 planted faults caught | VM cases **not testable** here. Faults **repeated**: 27 of 27 caught (`logs/mutations.txt`). New tests on 0.1.7's code: 39 failed, 32 passed, as the change's author said (`logs/tests-on-old-code.txt`). |
| `tests/test_bootentries.py` alone misses the fault "old block's menu time lost (`set timeout=0`)", which `tests/test_hands_on.py` catches | **Confirmed**: with that fault, `test_bootentries.py` gives 71 passed and `test_hands_on.py` 7 failed (`logs/timeout0-fault.txt`). Our own extra faults: dropping the directory `fsync` after the rename is also not caught (durability, hard to unit-test); dropping the file `fsync`, writing in place, waiting not at all, and removing `WantsMountsFor` from the boot unit are caught. |
| Noted: the event log grows by about 1.4 KB | **Confirmed**: 4 events, 1,422 bytes (53,085 → 54,507 bytes on `tgos-dev-protected`; `logs/verdicts-with-new-events.txt`). Not a finding, but worth one look on the real PC: EDK2's default event-log area is 64 KiB (`PcdTcgLogAreaMinLen`). If a firmware's area fills up, PCRs and log no longer match and MB-1 fails at every start. The real PC's log has about as many events as the VM's (its kernel is PCR 4 event 87, the VM's 89). *Needs physical*: size of `/sys/kernel/security/tpm0/binary_bios_measurements` with 0.1.8. |

Other attack points of Appendix A:

- **Verdict of a normal boot (K-6, MB-2, K-1, PM):** unchanged. The four new PCR 8 bodies (`[ y = y -a -f ... ]`,
  `menuentry TGOS does not start: ...`, `[ -z  ]`, `set fallback=tgos-enroll-key`) were inserted into five real GRUB logs:
  `tgos-dev-protected` stays `met_on_virtual_tpm`, the other four stay `not_met`, all checks are equal, and there are no anomalies
  (`logs/verdicts-with-new-events.txt`, UNIT). By reading `src/tgos/policy/measured.py:566-610`: only the first word of a PCR 8
  body counts (`linux*`, `chainloader`/`exit`/…, or a body that starts with `/`, `(` or `BOOT_IMAGE=`). GRUB measures expanded
  words (`script/execute.c:949-967`), so the new bodies start with `[`, `menuentry` or `set`. No PCR 8 reference values exist.
  The event-log and verdict test files pass, apart from 3 tests that fail the same way on `5c9b454` (Python 3.14 and
  `tools/refvalues.py`).
- **Fallback loop, hidden failures:** `fallback` is consumed on use (`normal/menu.c`), so there is no loop within one start.
  After the time limit the menu comes back with no countdown, because GRUB unsets `timeout` after any entry (`menu.c:328`;
  emulator: `logs/emu-2-unattended.screens.txt`). GRUB's errors stay above the text. The text's last lines cover other errors.
- **One-shot General mode:** works. `next_entry=tgos-general-0` makes General the default, and when it fails the key entry
  follows (`logs/emu-9-next-entry.screens.txt`). In the emulator `save_env` cannot write to the host disk; that part is 0.1.7
  code and was not judged.
- **GRUB password:** the entry asks for it (`Enter username:`), also when it is opened as the fallback. A wrong password leads
  back to the menu (`logs/emu-7-password-unattended.screens.txt`, `logs/emu-8-password-wrong.txt`).
- **Unattended restart:** no regression. With 0.1.7 a failed start ends in the menu with no time limit. With 0.1.8 it ends there
  after one hour, or, with a GRUB password, at `Enter username:`, which has no time limit (`normal/auth.c:158-167`,
  `grub_getkey`). Neither ever restarted by itself. Greenboot's counter (`set default=1` at 0) is not touched by the block.
- **Easier for someone at the keyboard to enrol a wrong key?** Not for an attacker (point d above), and a GRUB password guards
  both ways. Easier for an honest person, which is the goal, so the text has to protect them (F1).

## 4. Tested and not tested

**Tested (UNIT unless marked):**

- `tests/test_bootentries.py`: 71 passed on the new code (with `grub-script-check` installed, so the parser test ran). On 0.1.7's
  `bootentries.py` and units: 39 failed, 32 passed.
- The change's 27 faults, plus 6 of our own (`logs/mutations.txt`).
- Event-log and verdict files: `test_bootentries`, `test_bootpath_r4`, `test_bootpath_r4b`, `test_verdict_r4`,
  `test_verdict_r4b`, `test_policy`, `test_ima_seal`, `test_mode`, `test_hands_on`: 653 passed, 3 failed, 2 skipped. The 3 also
  fail on `5c9b454` (`logs/eventlog-tests.txt`).
- The four new events in five real boot logs with the real verifier (above).
- `grub-script-check` 2.12 on the generated `custom.cfg` (exit 0) and on our two fixed versions.
- `grub-emu` 2.12 (Ubuntu 24.04 package) driven through a pseudo terminal with timed keys. Covered: unattended with the time
  limit, Esc twice, Esc during "Falling back", both again with the fix, GRUB password unattended and wrong, `next_entry`, and
  fallback by name. In place of the real things: a stub `chainloader` function, `lockdown=y` set by hand, `fw_path` on the host
  disk, and `fallback` as a number (upstream does not take names).
- `sync_key_file` on real tmpfs mounts (symlink, directory and FIFO at both names, a full 64 KiB partition, `/boot/efi` as a
  link, concurrency) and the same attacks on our sketched fix. A FAT32 image through `fusefat`: no symbolic links possible.
- Read: GRUB 2.12 (`sleep.c`, `term.c`, `normal/menu.c`, `normal/auth.c`, `script/execute.c`, `kern/main.c`, `fs/fshelp.c`,
  `loader/efi/chainloader.c`), shim 15.8 `MokManager.c` and `lib/console.c` (THEORETICAL), and the policy's PCR 8 grammar.

**Not tested:**

- Anything in a VM or on real hardware: OVMF, Fedora's patched GRUB, the real shim 16.1 MokManager, a real enrolment, a
  foreign key really enrolled, real FAT through the kernel's vfat driver, the units under systemd 258, and greenboot's counter.
  A VM would have to repeat F1 (foreign file enrolled), F2 (early Esc) and F5 (fallback by name, `fw_path`). Real hardware would
  have to show the event-log size and keyboard buffering on real firmware.
- Shift or F4 also interrupt `sleep --interruptible` (`kern/term.c:142-160`). A stuck Shift key would therefore start MokManager
  at once, and after its 10 s the PC would restart, over and over (THEORETICAL; the emulator reports no Shift state).
- Rollback to 0.1.7 and leaving TGOS with the new block (the change has them at UNIT level only).
- The installer's page and the "Reset MOK" sentence in §2 step 5 (installer part).
- The change's other open documentation and lab changes (architecture, threat model R9, `lab/image-runtime-checks.sh`,
  `lab/image-install-test.sh`). HANDOFF §6 already lists them as open, and they are still not done in this tree.
