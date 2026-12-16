# E-225: a read-only report of a PC's first start of a new version

`tools/first-start-report.py` checks, in one run after the login, what roadmap task 2 ("On the real PC, at its first start of
0.1.8") and task 3 (the first change of version on a real PC) ask for by hand, and writes a folder that can be committed as
evidence. The release thread asked for these checks for the development PC's restart into 0.1.8 (E-148). Level: **UNIT**.
It had not run at a first start when this was written. *Later, 2026-12-15:* two read-only runs on the development PC before its first start of 0.1.8, with 0.1.7
running (E-205, PHYSICAL, read-only, [baseline](baseline-0.1.7/README.md)). *Later, 2026-12-16:* it ran at the development PC's first start of 0.1.8,
exit 0 ([E-280](../../physical/first-start-0.1.8-2026-12-16/README.md), PHYSICAL).

## How to run it

On the PC, in the start that should be checked, after the login, from a copy of this repository:

```
sudo python3 -I tools/first-start-report.py
```

*On `dev` since E-228:* `--ek-template` also makes the agent's transient endorsement key once and records only its template and
whether D-123's check accepts it ([record](../first-start-ek-template/README.md)). Without it, the report stays as described here.

It writes `first-start-<version>-<UTC date>/` in the current folder (or the empty folder given as its one argument): `report.md`
and `raw/`. Only the person who ran `sudo` can read the folder. The last section of `report.md` says whether the folder is ready
to commit. Read the files before they are committed anyway: the search is a guard, not a proof (see "Limits").

Exit status: 0 every check PASS or INFO; 1 a check FAIL or NOT SEEN; 2 not root, or the folder not usable; 3 the search found
something that looks private.

## The checks

| Row | PASS when | Otherwise |
|---|---|---|
| A new version started | the running deployment is the default entry, and its TGOS version is newer than the other entry's (the one after it, not a pinned one) | FAIL when the running version is not the default; NOT SEEN without a newer version |
| First start of this version | the previous start of Linux (its `Command line:` in the journal) ran other boot files (the checksum in `ostree=`) | NOT SEEN |
| Status check during the start | the first run of `tgos-status.service` in this start wrote a snapshot with the verdict `met`; later runs (the dashboard's Refresh) are counted, not judged | FAIL; NOT SEEN without a run |
| No CryptographyDeprecationWarning (KI-02) | no line of Python's form `<file>:<line>: CryptographyDeprecationWarning: ` in this start's journal | FAIL; NOT SEEN for an empty journal |
| sudo tgos status now | exit 0 and `met` | FAIL; NOT SEEN without JSON |
| Graphics card kept powered (KI-80) | per AMD display device that `amdgpu` drives: the rule said "switched off for this boot" and `power/control` is `on`; "unchanged" is INFO (not needed on that PC); no `amdgpu.runpm=0` on the command line | FAIL for `runpm=0`, a card left on `auto`, or a card that powered down before the rule; NOT SEEN for a card without a line |
| greenboot's health check | "health-check passed", no fallback line, `Result=success`, `ActiveState=active`, `boot_success=1` and no `boot_counter` in `/boot/grub2/grubenv` | FAIL; NOT SEEN while the check still runs or without lines |
| Boot entries and key file | `tgos bootentries status --json` exits 0, the General block is up to date, the key file `current` | FAIL; NOT SEEN without JSON |
| Event log fits the firmware's log area | the log is shorter than LAML of the ACPI TPM2 table | INFO when longer but MB-1 passes (LAML is a minimum); FAIL when MB-1 does not pass; NOT SEEN without a log area |
| TPM (shown only) | always INFO: `tpm2_getcap properties-fixed` and the EK certificate's issuer | |
| Start of the system | no failed unit | FAIL; NOT SEEN when `systemctl` does not answer |

The system row also names the clock chip's setting (`/etc/adjtime`), the daily update's timer and the installer's clock log
`/root/tgos-ks-clock.log` (KI-51), and the greenboot row names whether `grub.cfg` has greenboot's counting lines and the glued
`save_env boot_success###` line (E-177).

## What it does to the PC

Only the commands in `READ_ONLY` run; any other command is refused before it runs (`PC.sh`). `rpm-ostree status` may start
rpm-ostree's daemon through D-Bus, which stops by itself. GRUB's environment is read as a file, because `grub2-editenv` creates a
missing one. The TPM gets reads only, through `/dev/tpmrm0`: `tgos status`'s PCR reads, `tpm2_getcap`, and the EK certificate's
NV index read by `src/tgos/status/ekroca.py` (only when the index is exempt from the dictionary-attack counter). No handle is
created and nothing is attested. Task 3's attestation stays a separate step.

## What is replaced before anything is written

Only text read from the PC: its network names and its people's user names (three letters or longer, from `/etc/hostname`, the
kernel, `/etc/passwd` and `SUDO_USER`), home folders, UUIDs, MAC addresses, disk ids (also in systemd's `\x2d` form),
e-mail addresses, certificates, and the TPM's reset count. Local rpm-ostree changes are counted, never named. The saved attestation
is left out of the status files. The EK certificate and its serial number are never written. Failed units are named only when
they are the image's own (their names can carry disk ids and folder names). Then every file is searched for the kinds of
CLAUDE.md rule 4's pattern and for the names; a hit names the file and line, never the text.

## Tests and planted faults

- 142 tests in `tests/test_first_start_report.py`, on a made-up PC (files under a temporary folder, commands answered by a
  stand-in). On the old code (dev at 9054bc3) the file cannot be collected: the tool is new ([old-code.txt](old-code.txt)).
- 118 planted faults, every one caught ([mutants.txt](mutants.txt), harness [mutants.py](mutants.py)); among them one for each
  gap that the review found in the first 61 tests.
- A run in the cloud container (not a TGOS system, `systemd-detect-virt` says docker): every row NOT SEEN or INFO, exit 1, the
  heading "VIRTUAL, docker", the folder written with mode 0700.

## The review

An independent review (Opus) of the first version said "not ready": 3 medium, 10 low ([review.md](review.md)). The answers:

| Finding | Answer |
|---|---|
| F1 (medium) escaped unit names keep disk UUIDs and serial numbers | `\x2d` is unescaped before the other rules run; the search knows the escaped form; only the image's own failed units are named, the others are counted |
| F2 (medium) a Refresh snapshot passes the start's row | the unit's journal is read as JSON and split by invocation id; only the first run is judged |
| F3 (medium) "PHYSICAL" and "first start" are not checked | the heading's level comes from `systemd-detect-virt`; a new row compares the boot files with the previous start's |
| F4 (low) a linked folder, and `chown` that follows links | a linked folder is refused; files are made through directory handles with `O_NOFOLLOW` and `O_EXCL` and given away with `fchown` |
| F5 (low) greenboot's unit result and `boot_success` ignored | all are needed for PASS; a check that still runs is NOT SEEN |
| F6 (low) `grub2-editenv` can create GRUB's environment | read as a file |
| F7 (low) LAML is a minimum | past LAML with MB-1 passing is INFO; a 0 LAML or LASA is NOT SEEN |
| F8 (low) `tpm2_getcap` without a fixed device; rpm-ostree's daemon | `-T device:/dev/tpmrm0`; the daemon is named in the tool's text |
| F9 (low) the TPM's reset count | cut |
| F10 (medium) test gaps | 142 tests and 118 planted faults, including each of the review's |
| F11 (low) a sudo line counts as the warning | only Python's form of the warning counts |
| F12 (low) names replaced in the tool's own words | the heading, row names and results are never changed; only text read from the PC, and only names of three letters or longer |
| F13 (low) the graphics row fails where the rule is not needed | judged per device; "unchanged" and a card that `amdgpu` does not drive are INFO |

Found while answering: a spaced `save_env boot_success ###` (a comment) was taken for the glued line, and a PASS on one card hid
NOT SEEN on another. Both fixed, with tests and planted faults. The answers were not reviewed again.

## Limits

- **Not shown on a PC or in a VM.** The lines it looks for come from the sources (greenboot 0.16.4 and 0.16.6, the GPU rule
  `image/files/usr/libexec/tgos/tgos-gpu-runtime-pm`, `src/tgos/dashboard/helper.py`) and from earlier lab journals, not from a run
  of this tool. **[UNTESTED]** until its first run on the development PC. *Later:* its first runs, on 0.1.7 before the restart
  (E-205), gave the rows 0.1.7 should give; the rows of a first start are still not shown.
- A name in a form no rule knows (a serial number in a log line, a Wi-Fi network's name, a name of one or two letters) is not
  replaced and may not be found by the search. A user named like an ordinary word ("linux") changes that word in the text read
  from the PC.
- The first-start row needs the previous start in the journal (Bazzite keeps it on disk).
