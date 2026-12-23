# E-225 review: tools/first-start-report.py

Reviewer: independent (did not write the change). Worktree <copy> at a9362c0.
Status: done. Scratch work: <scratch> (harness h/, planted faults mut/, outputs x1..x9); GRUB source <download>.

## Findings

### F1 (medium) Escaped unit names leak disk UUIDs and disk serial numbers, and the search says "ready to commit"

Where: tools/first-start-report.py:438-454 (check_system writes every failed unit's name to report.md and raw/system.txt),
scrubber at :161-178, search at :181-189.

What: systemd escapes "-" as "\x2d" in unit names. A failed unit of a disk is named like
`systemd-fsck@dev-disk-by\x2duuid-1b2c3d4e\x2d0000\x2d...service` or `dev-disk-by\x2did-ata\x2dSamsung_SSD_..._S6PUNX0R123456\x2dpart3.swap`.
Neither the UUID rule nor the disk-id rule nor PRIVATE matches these forms. A failed fsck, swap or mount of a disk is common on a
dual-boot gaming PC (an fstab line for a second disk or for the Windows game library that is missing or dirty).

How shown: <scratch>/h/exp1.py (the tests' made-up PC, one answer changed: three failed units). Result: the disk serial
`S6PUNX0R123456` and the UUID's hex digits are in report.md and raw/system.txt, and the report ends "Yes: the search of CLAUDE.md
rule 4 and for this PC's names found nothing." The mount unit `run-media-<user>-GamesDisk.mount` also keeps the disk's label (a
detail of a private setup; only the user name part is replaced).

Fix: unescape unit names before scrubbing (replace `\x2d` by `-`, or run them through the same rules both ways), and add
`\\x2d` forms to PRIVATE (for example `(ata|wwn|nvme|usb|scsi)(-|\\x2d)` and a UUID pattern with `(-|\\x2d)`). Simpler and safer:
report only the number of failed units and the unit types (or the names of units that come from the image, such as `tgos-*`,
`greenboot-*`, `uupd*`), and keep the full list out of the folder. Add a test with an escaped by-uuid and by-id unit.

### F2 (medium) "Status check during the start" passes on a snapshot taken by the dashboard's Refresh

Where: tools/first-start-report.py:282-289 (check_status_at_start takes the first "wrote ... verdict" line of the whole boot).

What: tgos-status.service runs at the start and again whenever the dashboard's Refresh starts it (packaging/dashboard/README.md,
tgos-dashboard-trigger). If the start's own run wrote nothing (it failed, it was not started, it timed out) and someone then
pressed Refresh, the first "wrote" line of the boot is the Refresh's, and the row says PASS. The roadmap asks for the opposite:
the status check during the start, and "the dashboard says MET without Refresh" (docs/roadmap.md task 2, task 3).

How shown: <scratch>/h/exp2.py. The unit's journal: start at 11.5 s, a traceback, "Failed with result 'exit-code'", then
a second start at 612 s that wrote "verdict met". Result: `PASS  Status check during the start: first snapshot at 614.0 s:
verdict met`.

Fix: split the unit's journal into runs (systemd's "Starting tgos-status.service" lines, or `_SYSTEMD_INVOCATION_ID` in the
JSON output) and judge only the first run: PASS only when the first run wrote "verdict met". A first run without a "wrote"
line is FAIL (or NOT SEEN when there is no run at all). Name later runs as INFO ("refreshed N times"). Add a test with this
journal.

### F3 (medium) The title claims "First start" and "PHYSICAL" without evidence for either

Where: tools/first-start-report.py:468 (the heading of report.md).

What: the heading is always "# First start of TGOS <v> on a real PC (PHYSICAL, ...)". The tool never checks that the PC is not a
virtual machine, and never checks that this start is the first start of the running deployment. CLAUDE.md rule 2: every result
says PHYSICAL or VIRTUAL, and nothing is claimed without evidence. Two plausible ways this goes wrong:
- someone tries the tool in the lab VM before it is run on the PC (a careful tester would): the folder says PHYSICAL;
- the PC is restarted once more (or the update's first start hangs and it is started again) before the tool runs: the folder says
  "First start", and "A new version started" still passes, because it only compares the running entry with the other entry.

How shown: <scratch>/h/exp3.py (verdicts met_on_virtual_tpm, as in the lab): the heading still reads "on a real PC
(PHYSICAL, ...)". The first-start part is THEORETICAL (read: check_version, report()).

Fix: read the virtualization (`systemd-detect-virt`, read-only, or `meta.virtualization` of /run/tgos/status.json, or the TPM
kind in `tgos status --json`'s `tpm`) and write VIRTUAL, PHYSICAL or "unknown" from it. For the first start, either say only
"a start of TGOS <v>" in the heading, or count the earlier boots of the same deployment, for example by reading the previous
boot's kernel command line (`journalctl -b -1 -k -g "Command line:" -o cat`, read-only) and comparing its `ostree=` path with
/proc/cmdline, and report it as a row (PASS when the previous boot ran another deployment, NOT SEEN when the journal does not
say).

### F4 (low) The final chown follows symbolic links, and OUTDIR may be a link: a program of the same user can get root to chown any file

Where: tools/first-start-report.py:496 (an existing empty OUTDIR is taken, links followed), :501-502 (mkdir exist_ok, chmod
follows the link), :508 and :510 (write_text and open("a") follow links), :514-517 (`os.chown(p, ...)` for every path that
`out.rglob("*")` finds, following links).

What: the folder is usually in a folder the user owns (the default is the current folder, for example the repository checkout).
Its name is predictable (first-start-<version>-<date>). A program running as the user can (a) put a link with that name to an
empty folder of its own before the run, or (b) rename the folder the tool made and put its own in its place between the writes
and the chown. Either way root then runs chown on paths the program chose. The docstring also invites an existing empty OUTDIR,
which the user owns, so (b) needs no rename there. The result: a root-owned file outside OUTDIR becomes the user's. This breaks
"writes nothing outside OUTDIR". It needs a hostile program already running as the user, and that user can use sudo anyway,
hence low; KI-98 shows that the project counts "a program of the same user".

How shown: <scratch>/h/exp4.py, with SUDO_UID=4242 and a stand-in for a racing program (a link planted in raw/ while the
tool searches). Results: OUTDIR given as a link to another empty folder: report.md and raw/ are written in the target, and the
target becomes mode 0700, owner 4242. The planted link raw/planted -> a root-owned file: that file's owner is 4242 afterwards.

Fix: refuse an OUTDIR that is a link (`out.is_symlink()`, and check the parents with `os.path.realpath`); create it with
`os.mkdir` (no exist_ok) or, for an existing empty folder, open it with O_NOFOLLOW|O_DIRECTORY and work through the directory fd;
create each file with O_CREAT|O_EXCL|O_NOFOLLOW; chown only the paths the tool created, by fd (`os.fchown`) or with
`follow_symlinks=False`; append the "Ready to commit?" part before writing report.md instead of re-opening it.

### F5 (low) greenboot's row ignores the unit's result and GRUB's boot_success; a check that is still running is a FAIL

Where: tools/first-start-report.py:350-380 (check_greenboot). `show` (Result, ActiveState) and `env` (boot_success,
boot_counter) are read and printed, but the verdict uses only the journal's "health-check passed" and "fallback ... detected".

What: (a) greenboot 0.16.x logs "greenboot health-check passed." before it writes boot_success=1
(evidence/fixes/boot-counting/sources/v0.16.6-main.rs:349-364: `with_boot_rw(|| set_boot_status(true))?`). If that write
fails, the unit fails, boot_success stays 0 and GRUB goes on counting this start as a failed one, yet the row says PASS.
(b) A health check that has not finished yet (ActiveState=activating; wanted checks can take minutes) gives FAIL "no 'health-check
passed' line", where NOT SEEN is right.

How shown: <scratch>/h/exp5.py. (a) Result=exit-code, ActiveState=failed, the "passed" line, then an error,
boot_success=0, boot_counter=1: the row is PASS. (b) ActiveState=activating, one "running required check" line: the row is FAIL.

Fix: PASS only with the "passed" line, no fallback line, Result=success, ActiveState=active and boot_success=1 (and no
boot_counter left). ActiveState=activating gives NOT SEEN ("still running; run the report again later").

### F6 (low) `grub2-editenv /boot/grub2/grubenv list` writes GRUB's environment when the file is missing

Where: tools/first-start-report.py:61 (READ_ONLY) and :353.

What: Fedora's grub2-editenv opens the file for `list` through `open_envblk_file`, which creates the file when it cannot open
it ("/* Create the file implicitly. */", util/grub-editenv.c:135-144 of rhboot/grub2 branch fedora-40, fetched to
<download>/grub-editenv.c). So on a PC where /boot/grub2 exists but grubenv does not (or is a dangling link to the EFI
partition), the "read-only" command writes a new GRUB environment. On the development PC the file should exist, so this is
THEORETICAL there, but it is the one command in READ_ONLY that can write, and the brief says "never write GRUB's environment".

How shown: read (the source above). Not run: there is no grub2-editenv in this container.

Fix: read /boot/grub2/grubenv directly (pc.data, at most 1 KiB plus a margin; the format is "key=value" lines after the
"# GRUB Environment Block" line, padded with '#'), and drop grub2-editenv from READ_ONLY. That also makes it testable with files.

### F7 (low) The event-log row fails when the firmware gives no log area (LAML 0), and when the log is longer than LAML

Where: tools/first-start-report.py:398-418 (laml, check_event_log).

What: Linux's drivers/char/tpm/eventlog/acpi.c treats a TPM2 table whose LAML or LASA is 0 as "no log area" (-ENODEV). The tool
reads LAML 0 and says FAIL "-54,507 bytes left". LAML is also only the minimum length: a complete log that is longer than LAML has
fitted, so "room <= 0" alone does not show an overflow (on EDK2-based firmware the area is exactly PcdTcgLogAreaMinLen, so the
check is right there).

How shown: <scratch>/h/exp6.py (LAML 0, LASA 0): `FAIL | event log 54,507 bytes; the firmware's minimum log area (LAML)
0 bytes; -54,507 bytes left.`

Fix: LAML 0 or LASA 0 -> NOT SEEN ("the ACPI TPM2 table names no log area"), as for a short table. For room <= 0, say "the log is
not shorter than the minimum area the firmware announces" and use MB-1 of `tgos status` (replay equals the TPM's PCRs) as the
sign of a truncated log; keep FAIL only when MB-1 fails too, or call the row INFO with the numbers.

### F8 (low) Two commands start units, and tpm2_getcap does not pin the TPM device

Where: tools/first-start-report.py:26 (docstring "It starts and stops nothing"), :54, :63, :66.

What: `rpm-ostree status` starts rpm-ostreed.service and `timedatectl show` starts systemd-timedated.service by D-Bus activation
when they are not running (both stop by themselves when idle). That is harmless, but the docstring's "starts and stops nothing"
is not exact. `tpm2_getcap` runs without `-T`: tpm2-tss's loader tries the tabrmd TCTI before device:/dev/tpmrm0, so on a PC
with tpm2-abrmd installed (for example as a locally layered package) it starts tpm2-abrmd.service, which then holds /dev/tpm0.
Every other caller in the project pins `TPM2TOOLS_TCTI=device:/dev/tpmrm0` (src/tgos/agent/agent.py:40,
src/tgos/dashboard/helper.py:60, lab/suite/physical.py:434). THEORETICAL (read only).

Fix: run `tpm2_getcap -T device:/dev/tpmrm0 properties-fixed`. Say in the docstring that rpm-ostree and timedatectl may start
their own D-Bus services; or read LocalRTC from /etc/adjtime (third line) instead of timedatectl.

### F9 (low) The TPM's reset counter is kept, where earlier PHYSICAL evidence cut it

Where: tools/first-start-report.py:257-263 (`_trim` removes only last_attestation and last_attestation_check) and :276
(raw/status-file.json).

What: /run/tgos/status.json has `meta.tpm_clock.reset_count` (src/tgos/dashboard/helper.py:57-75, 110): how many times this TPM
was reset since it was last cleared, a long-lived per-TPM number. The project's earlier PHYSICAL evidence of the same PC cut it
(evidence/physical/first-start-2026-12-10/status-after-login.json: `"reset_count": "(cut)"`; attest-protected.cleaned.json:
`quote.clock.reset_count (cut)`, next to the EK pseudonym "(cut: names this TPM)"). The new tool keeps it, and neither the scrubber
nor the search looks for it. Not one of rule 4's named kinds, so low, but inconsistent with how the project treated it.

How shown: <scratch>/h (the made-up status file with reset_count 4711): raw/status-file.json line 44 is
`"reset_count": 4711`.

Fix: in `_trim`, replace `meta.tpm_clock.reset_count` with "(cut)" as the earlier evidence did (keep restart_count, which is 0
after a clean start and says something useful). Add it to the test of what is never stored.

### F10 (medium) Test gaps: 16 of our 18 planted faults pass all 61 tests, among them the final privacy search and the real greenboot lines

Where: tests/test_first_start_report.py (all of it); harness evidence/fixes/first-start-report/mutants.py.

How shown: <scratch>/mut/mymutants.py copies the tool and its tests to <scratch>/mut/w-N, plants one fault each and
runs the 61 tests. Missed (the tests still pass):
- greenboot: a line with "fallback" counts as a fallback even without "detected". At a good first start after an update greenboot
  0.16.4 and 0.16.6 log "Kernel booted successfully, disarming GRUB fallback before healthchecks" (sources v0.16.4-main.rs:332,
  v0.16.6-main.rs:332; KI-115: greenboot sets fallback=1 when an update is loaded). That fault would turn the real first
  start into FAIL, and no test uses this line.
- greenboot: "fallback" searched case-sensitively. The real line "FALLBACK BOOT DETECTED! Default ... deployment has been rolled
  back." (previous-boot rollback) is then missed and the row PASSes. No test uses this line.
- the final search (PRIVATE): its parts for certificates, MAC addresses, e-mail addresses and home folders can each be deleted.
  Only the wwn-/ata- part is tested. The search is the last guard before "ready to commit".
- the EK certificate's serial number (unique per TPM) can be added to the TPM row; the "not stored" test looks only for the
  certificate's base64 and hex.
- /etc/hostname is never read (the fixture's file is empty), and an FQDN's first label is never tested.
- a journal MESSAGE that is a byte array (journalctl's form for non-UTF-8) is not decoded: untested.
- `all` -> `any` for the AMD display devices' power/control: the fixture has one AMD display device.
- "did not wait ..." lines, and which run's "waited" line is shown: untested.
- SUDO_UID: the chown is never run by the tests (it needs pc.root == /), so "the folder belongs to the person who ran sudo" is
  unproven; the terminal output is not scrubbed and no test notices if scrub() is dropped there.
- the other entry taken from the end of the list instead of the start (it matters with pinned older deployments): the
  fixtures never have more than two entries that are not staged.
Caught: the status file's boot id, an empty name.

Fix: add tests with the real greenboot lines ("disarming GRUB fallback" -> PASS; "FALLBACK BOOT DETECTED!" -> FAIL), one test per
PRIVATE part with text that the scrubber leaves (for example "/home/" alone, an upper/lower-case mix, a certificate header without
an end line), an EK certificate with a known serial that must not appear, a /etc/hostname with an FQDN, a MESSAGE byte array,
two AMD display devices, and a chown test with a stand-in for os.chown. Add these as planted faults in mutants.py.

### F11 (low) The warning row fails when someone has looked for the warning with sudo

Where: tools/first-start-report.py:292-303 (check_warning counts every journal line that contains the word).

What: sudo writes each command it runs to the journal. If someone at the PC (or a guide they follow) checks KI-02 by hand first, as the
roadmap's task 2 asks, with `sudo journalctl -b -g CryptographyDeprecationWarning`, sudo's line names the word, and the row
says FAIL "1 of N lines". The real warning has Python's form "<file>:<line>: CryptographyDeprecationWarning: <text>".

How shown: <scratch>/h/exp8.py: one sudo line, no warning. Result: `FAIL | 1 of 2 lines of this start's journal`;
raw/cryptography-warning.txt holds the sudo line.

Fix: match the warning's own form (`: CryptographyDeprecationWarning: `), or read `-o json` and leave out lines whose `_COMM` is
sudo (or count only TGOS's units' lines, `_SYSTEMD_UNIT=tgos-*`). Add a test with the sudo line.

### F12 (low) Names are replaced in the tool's own words too: a host or user named like a common word rewrites the report

Where: tools/first-start-report.py:507-508 (scrub() runs over report.md as a whole, headings and table included), :142-158.

What: every name from names() is replaced as a whole word, case-blind, in every file, including the text that the tool wrote
itself. A host called "pc" (or "pc.lan") or a user called "linux" turns the heading into "First start of TGOS 0.1.8 on a real
user" and "the PC's names" into "the user's names", and "from Linux" in a journal line into "from user". A name equal to
"pass", "fail", "met" or "on" would rewrite the result column or "power/control on". Nothing private leaks; the evidence text is
changed. A name of 1 or 2 letters makes this likely.

How shown: <scratch>/h/exp7.py (host "pc.lan", user "linux"): the heading reads "on a real user (PHYSICAL, ...)".

Fix: scrub only the text read from the PC (the raw outputs and the `seen` parts) before the report is put together, never the
tool's fixed words; and for names shorter than 3 letters, or that are common words, let the search flag them instead of replacing
them.

### F13 (low) The graphics row fails on every PC that does not need the rule

Where: tools/first-start-report.py:330-347 (check_gpu).

What: the row is PASS only when the rule said "switched off for this boot" and every AMD display device reads "on". On a desktop
whose card uses BACO, on a laptop, or with an AMD APU next to an AMD card, the rule rightly says "runtime power management
unchanged: ..." and the row is FAIL. For the development PC (ATPX, E-120) the row is right. But the docstring presents the tool as a
report of "a real PC's first start", and task 4 (more PCs) will want the same report; there the row would claim a fault that is
not one.

How shown: <scratch>/h/exp9.py (rule line "unchanged: amdgpu uses BACO ...", power/control auto): `FAIL | the rule's
line "switched off for this boot" is missing; ...`.

Fix: decide per AMD display device from the rule's own line for that slot: "switched off" -> its power/control must be "on";
"unchanged" with a reason other than the "already 'suspended'" warning -> INFO ("not needed here: <reason>"); the warning, or no
line at all for an amdgpu card -> FAIL. Or say in the docstring that the row is written for PCs with ATPX.

## Smaller notes (not findings)

- `read_ek_certificate` inserts `_src()` into sys.path; when neither /usr/lib/tgos/src nor the repository's src exists, that is
  "", which makes root import `tgos` and then `cryptography` from the current folder. Not the case on a TGOS PC (the image has
  /usr/lib/tgos/src). Guard: skip the import when `_src()` is "".
- `report()` runs every command (tgos status, the TPM reads) before OUTDIR is checked; a refused OUTDIR means a second full run.
  Check OUTDIR first.
- Run as root without sudo (`su -`): no SUDO_UID, so the folder stays root's, mode 0700. An OUTDIR on a FAT stick: chmod/chown
  raise and the run stops with a traceback after some files are written.
- The disk-id scrub misses some by-id forms (`usb-Generic-_SD...`, `scsi-35000c5...`, `mmc-...`), and MD/LVM UUID forms; PRIVATE
  matches only lower-case MAC addresses and only `ata-`/`wwn-`. Today these forms reach the folder only through F1's unit names
  (or an unusual kernel command line).
- The docstring's TPM list ("only TPM2_GetCapability, NV_ReadPublic, NV_Read") leaves out the PCR reads that `tgos status`
  makes through sysfs (the kernel sends TPM2_PCR_Read). Harmless; say it.
- The change has no DEVELOPMENT.md row, no mention in docs/physical-validation.md or the roadmap yet (wip branch).
- The rule-4 scan of the diff hits only made-up test data (MAC a4:bb:6d:12:34:56, the Samsung-like serial ending 123456,
  example.com, /var/home/<made-up user>) and the patterns themselves. The image address with the project's public GitHub account
  name is allowed by rule 4.

## Checked and found sound

- Only reads, as far as the commands go: every command is a fixed tuple in READ_ONLY, and `PC.sh` refuses anything else with an
  explicit raise (not `assert`, so `-O` does not remove it). `systemctl show`, `systemctl --failed`, `systemd-analyze time`,
  `journalctl` and `rpm-ostree status` are read-only (apart from F6 and F8).
- `tgos status --json` (src/tgos/cli.py:95-138) writes nothing: it reads the event log, PCRs through sysfs, DMI, EFI variables and
  the saved attestation; it does not write /run/tgos/status.json (the dashboard helper does that, not this command).
- `tgos bootentries status --json` writes nothing: `status()` (src/tgos/bootentries.py:1065-1123) reads custom.cfg and the BLS
  entries, and `sync_key_file(..., dry_run=True)` (:892-950) opens no directory, takes no lock and reads the key file with
  O_NOFOLLOW|O_NONBLOCK; remount and writes exist only in regenerate/remove.
- The TPM: `ekroca.read_certificate` sends NV_ReadPublic, then NV_Read only when the index has AUTHREAD and NO_DA, with an empty
  password session: no DA counter, no lockout; no object, session or persistent handle is created. The installed 0.1.8 copy of
  ekroca.py and tpminfo.py is identical to this tree (`git diff v0.1.8 -- src/tgos/status/ekroca.py src/tgos/status/tpminfo.py`
  is empty). The certificate itself is not stored; issuer and subject only (for this PC's Intel PTT the chain names were already
  published in attest-protected.cleaned.json).
- No attestation is run; the saved attestation (`last_attestation`, `last_attestation_check`, with the EK pseudonym) is removed
  from both stored status files.
- rpm-ostree: the staged deployment is listed first and is left out of the entries; booted must be the first remaining entry;
  the same reading as image/files/usr/libexec/tgos/tgos-failed-updates. Layered packages are counted, never named; no other output
  carries them.
- The first "wrote ... EAC v2 local verdict X" line and its regex match the helper's real line (src/tgos/dashboard/helper.py:224),
  including "; error:" and met_on_virtual_tpm. The dashboard file's boot id is compared with /proc's.
- greenboot lines: "greenboot health-check passed." and the fallback lines ("GRUB kernel fallback detected ...", "FALLBACK BOOT
  DETECTED!") are matched correctly today, and "Kernel booted successfully, disarming GRUB fallback ..." is correctly not taken
  for a fallback (but untested, F10). Checked against v0.16.4/v0.16.6 sources and the lab journal
  evidence/fixes/updates-back/greenboot-journal.txt.
- The GPU rule's line: the substring "switched off for this boot" is in the rule's real message
  (image/files/usr/libexec/tgos/tgos-gpu-runtime-pm, note()), and journald gives kmsg lines with LOG_USER facility a
  SYSLOG_IDENTIFIER, so `journalctl -k -t tgos-gpu-runtime-pm` finds it.
- ACPI TPM2 table: LAML at offset 64 (4 bytes) and LASA at 68 (8 bytes), table length >= 76: matches the TCG ACPI layout and
  Linux's acpi.c (struct acpi_table_tpm2 is 52 bytes, then 12 bytes of start-method parameters). The log size is the whole
  securityfs file.
- Robustness: a missing program gives (None, "", error) and NOT SEEN rows (run in this container: every row NOT SEEN or INFO, exit
  1, the folder written); a timeout is caught; output that is not UTF-8 is decoded with replacement; a MESSAGE byte array and a
  null MESSAGE (journalctl's form for fields over 4 KiB) are handled.
- Privacy, real outputs: the journal's JSON fields (_HOSTNAME, _BOOT_ID, _MACHINE_ID) are dropped, only MESSAGE and the monotonic
  time are kept; the whole boot journal is not stored, only up to 20 warning lines. Not real risks with these sources, as far as we
  can see: the machine-id (ostree BLS ids are ostree-N-..., not the machine-id), IP addresses, SSIDs and NetworkManager connection
  names, the GECOS real name, Windows user names and Windows paths, the board's serial (boardinfo reads no serial), TPM serials
  (properties-fixed has none). Real risks: F1 (escaped unit names), F9 (the TPM reset counter); over-replacement: F12.
- The tests: 61 pass (`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_first_start_report.py`), and the change's
  harness reproduces "53 of 53 caught". The worktree stayed clean.

## Verdict

Verdict: not ready
- F1 (medium) escaped unit names (`\x2d`) of failed disk units carry disk UUIDs and serial numbers into report.md and raw/system.txt, and the search says "ready to commit".
- F2 (medium) the start's status row passes on a snapshot written by the dashboard's Refresh when the start's own run wrote nothing.
- F3 (medium) the heading always says "First start" and "PHYSICAL"; neither is checked (a lab VM run is labelled PHYSICAL).
- F4 (low) chown follows symbolic links and a linked OUTDIR is taken: a program of the same user can get root to chown any file.
- F5 (low) greenboot's row ignores the unit's Result and boot_success (wrong PASS), and a running check is FAIL instead of NOT SEEN.
- F6 (low) `grub2-editenv ... list` creates GRUB's environment when the file is missing (Fedora's grub-editenv source).
- F7 (low) event-log row: LAML 0 (no log area) gives FAIL; a log longer than the minimum LAML is not by itself an overflow.
- F8 (low) rpm-ostree and timedatectl start their D-Bus services; tpm2_getcap does not pin device:/dev/tpmrm0 (may start tpm2-abrmd).
- F9 (low) the TPM reset counter (meta.tpm_clock.reset_count) is stored; earlier PHYSICAL evidence cut it.
- F10 (medium) test gaps: 16 of 18 extra planted faults pass, including deleting most of the final privacy search and the real greenboot lines.
- F11 (low) a sudo audit line that names CryptographyDeprecationWarning makes the warning row FAIL.
- F12 (low) names are replaced in the tool's own words too (a host "pc" makes "on a real user").
- F13 (low) the graphics row FAILs on every PC that does not need the ATPX rule.
