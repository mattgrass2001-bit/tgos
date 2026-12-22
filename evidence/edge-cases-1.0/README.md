# Edge cases for 1.0 (E-350 to E-354, D-175, D-176)

The project's owner sent a list of about 145 edge cases on 2026-12-22 that TGOS has to pass before 1.0. The list, the state of each case and the
release criteria are in [docs/release-criteria-1.0.md](../../docs/release-criteria-1.0.md). This folder holds what was tried without the lab.

Level: **UNIT**, with two parts that are **VIRTUAL** (the real GRUB, and the disk password's prompt, both in QEMU without KVM). No TGOS system
was started for this record, and nothing ran on a PC.

## What was found and fixed

| Issue | Fault | Found by |
|---|---|---|
| KI-200 | A result from the reader's future counted as valid: a clock that had gone back to 2001, or a verifier ten years ahead | cases 6.12, 8.5, 11.5 |
| KI-201 | The verifier's sessions followed the wall clock | 7.11, 8.5 |
| KI-202 | A verifier with a full disk ended the connection, or gave a result that stood in no record | 8.7 |
| KI-203 | A silent certificate service of the TPM's maker ended the attestation at the service's time limit, without a word | 6.9 |
| KI-204 | A result stayed current while its TPM no longer answered; a busy TPM was asked once | 6.1, 6.8 |
| KI-205 | An open window of the dashboard never looked again: a result that had expired stayed "valid, 25 s left" | 7.5, 8.2 |
| KI-206 | Nothing was checked again after a sleep | 7.3 |
| KI-207 | A power cut in the start that came back from a broken update brought the broken version back, for good | 1.1 |
| KI-208 | A session that ended with a power cut left no count, so a system damaged by it was started again and again | 1.1, 1.7 |
| KI-209 | Four starts switched off early on a PC with one version ended in the firmware's settings, at every start from then on | 1.12 |
| KI-225 | A damaged GRUB environment stayed damaged, and nothing was counted any more | review |
| KI-226 | Seven of TGOS's programs stopped in the middle of their work when the journal was gone | 7.14 |

## What was tried

| Row | What | Result |
|---|---|---|
| E-350 | `tests/test_edge_attestation.py`: the real agent, verifier (HTTP) and software TPMs in the cases of sections 6, 7, 8 and 11. `tests/test_edge_units.py`: clocks, a full disk, a silent TPM. [versions_and_load.py](tools/versions_and_load.py): TGOS 0.1.6, 0.1.7, 0.1.8 and this tree as agent and verifier in all pairs ([output](out/versions.txt)) | all as wanted |
| E-351 | [open_window.py](tools/open_window.py): the dashboard's window with the real GTK stays open while its result expires, its snapshot grows old and a new one arrives ([before](out/open-window-old.txt), [now](out/open-window-new.txt)). [after_sleep.sh](tools/after_sleep.sh): the real systemd and the real unit around four kinds of sleep ([before](out/after-sleep-old.txt), [now](out/after-sleep-new.txt)). [thirty_dashboards.sh](tools/thirty_dashboards.sh): 30 starts at once ([output](out/thirty-dashboards.txt)) | the window tells the truth within 10 s; one check after each sleep; one window |
| E-352 | [recovery_walk.py](tools/recovery_walk.py): every order of power cuts before each single write, broken versions, choices in the menu, `back`, a second entry of the same image and a full `/boot`, around the real `tgos-failed-updates` ([before](out/recovery-walk-old.txt), [now](out/recovery-walk-new.txt)) | before: 665 of 19,272 states never left a broken version. Now: 4 of 19,676, all from a power cut between the two writes of `ujust tgos-updates back`; from every other state at most 6 starts. With `--wide`, 16,928 more states: 105 are stuck, all with a broken version that a person chose in the boot menu again and again (limits (a) and (e) of [D-176](../../docs/decisions.md#d-176)) |
| | [grub_real.py](tools/grub_real.py): the simulation's GRUB against the base's own GRUB, menu file and kernel in QEMU ([output](out/grub-real.txt)) | see [below](#the-real-grub) |
| | [histories_d176.py](tools/histories_d176.py): E-314's random histories with extra packages, pins and three versions ([output](out/histories.txt)) | the same kinds of history are left as before D-176 |
| | [hibernation_cache.sh](tools/hibernation_cache.sh): what a woken kernel reads of a file that GRUB changed meanwhile ([output](out/hibernation-cache.txt)) | the old value, until `read_afresh` |
| | [faults.py](tools/faults.py): 60 faults, one at a time, in the program and its units ([output](out/faults.txt)) | all found. The first runs of the two versions of the program missed two each, and each of the four got a test |
| | Two independent reviews that ran the program: [review.md](review.md) | seven findings and six, all handled |
| E-353 | [password_prompt.py](tools/password_prompt.py): TGOS's own kernel and initramfs wait at the disk password ([output](out/password-prompt-short.txt)) | see [below](#the-disk-passwords-prompt) |
| E-354 | Everyday cases: [names.sh](tools/names.sh), user names and home folders with accents, spaces and other scripts ([output](out/names.txt)). [timezone.sh](tools/timezone.sh), a new time zone while the daily update is scheduled, with the image's own systemd ([output](out/timezone.txt)). [older_reads_newer.py](tools/older_reads_newer.py), what older versions read of the files that this one writes ([output](out/older-reads-newer.txt)). [released_files.py](tools/released_files.py), a search of both published 0.1.8 images for keys, tokens and lab settings ([output](out/released-files-0.1.8.txt)). Programs without a journal: `tests/test_edge_units.py` | as wanted; the programs without a journal after KI-226 |

**On the code before.** 64 of the 119 new tests that can be loaded there fail, and `tests/test_edge_units.py` asks for names that did not exist
([list](old-code/dev-before.txt)). Of the tests for the seven programs without a journal, 14 of 16 fail. The tests that came with the review fail on
the program as it was at the review ([list](old-code/before-the-review.txt)).

### The real GRUB

240 states of GRUB's environment: one or two entries, a first entry that starts or cannot be loaded, every value of the count, `boot_success` and
`fallback`, and greenboot's fragment with and without a line end. Each was started once. The simulation gives the same entry and the
same environment in all 240 ([output](out/grub-real.txt), two runs).

The first run differed in 29 of 240: 26 times the simulation said "menu" where the real GRUB starts the only other entry, the firmware's settings
(the simulation was corrected, and the walk run again), and three starts did not finish within 45 s.

### The disk password's prompt

TGOS's own kernel and initramfs, started in QEMU with a small encrypted disk, asked for the password, waited, took it, and mounted the file system behind it
5 s later. In the first run the prompt waited for a little over a minute ([output](out/password-prompt-short.txt)). A run that waits for 90 minutes is under way.

GRUB's count goes down once, before the prompt, and nothing behind the prompt has a time limit. So a prompt that waits for hours is one start, and
does not bring the previous version.

### A start without the internet

Read in the pinned base (`/etc/greenboot/greenboot.conf`): the two checks of greenboot that need a network, `01_repository_dns_check.sh` and
`01_update_platforms_check.sh`, are switched off there (`DISABLED_HEALTHCHECKS`). So a PC without the internet passes greenboot's check, and its starts are
not counted as failed. It was not tried in a VM (`a-month-without-the-internet` in `lab/edge-cases.py`).

## Not shown

- **A whole PC, in a VM or real.** The simulation knows greenboot, bootc and rpm-ostree only from their sources and from recorded starts. A cut
  "before a write" is exact there; a real disk can also lose or tear a write. `lab/edge-cases.py` has the VM cases.
- **A broken file system.** A power cut that damages files is only "this version does not start any more" here.
- **Limits that stay**: they are listed in [D-176](../../docs/decisions.md#d-176).
- The random histories leave one kind of history in which `back` refuses, as before (E-314, [KI-180](../../docs/known-issues.md)), and one in
  which every version on the PC is broken: the model drew the number of an installed package twice and broke it the second time.
- Real TPMs. The attestation cases ran with software TPMs, and a verdict there is at best `met_on_virtual_tpm`.
