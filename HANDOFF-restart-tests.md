# Hand-off: the tests on a real PC that need a restart (on `dev`, E-070)

**Temporary.** This file was on the branch `wip/restart-tests` and is on `dev` since 2026-12-15, with the work it describes.
Delete it in the commit that records E-070 (step 9 below). By then everything in it that still matters must be in the E-070
record, [DEVELOPMENT.md](DEVELOPMENT.md) and [docs/physical-validation.md](docs/physical-validation.md).

**Unfinished. Do not run `lab/suite/physical_restarts.py` on a real PC before steps 3 and 4 below are done.** The program
refuses a real PC by itself until `REHEARSED` in it is set to `True` (only with `--rehearsal`, in a VM, does it run); set it in
the commit that records step 4.

**State on 2026-12-15** (DEVELOPMENT.md E-175): `a158335` was brought onto `dev`, and steps 1 and 2 below are done in code and
in unit tests, without a VM (UNIT): the safety review's S1 to S6 are changed as section 3 says. A second review, without a VM
([review.md](evidence/fixes/restart-tests/review.md)), found no blocker and four medium and nine low points; they are changed too
(section 3). `tests/test_physical_restarts.py` tests all of it with stand-ins for the PC (40 of its 47 tests fail on `a158335`;
54 planted faults are all caught). Record: [evidence/fixes/restart-tests/](evidence/fixes/restart-tests/README.md). Nothing of it
has run in a VM, and the second review is not step 4 (it had no VM). *Since 2026-12-15 it has: a recorded rehearsal in a lab VM
on 0.1.7 and 0.1.8 (VIRTUAL, E-175, [record](evidence/fixes/restart-tests/rehearsal-2026-12-15/README.md)).* Line numbers in this file refer to `a158335`; the files have changed since, so search by name.

State on 2026-12-14 (before the move to `dev`): the branch was `main` (`5c9b454`) plus the commit `a158335` plus this file. Line numbers below refer to
`a158335`. Experiment numbers are used up to E-069; E-070 is kept for the first run of these tests on the real PC
([DEVELOPMENT.md section 4](DEVELOPMENT.md#4-experiments--failures)). Levels: PHYSICAL (real hardware), VIRTUAL (lab VM:
QEMU/KVM, OVMF with Secure Boot, swtpm, emulated VT-d), UNIT (unit tests or static checks only), THEORETICAL (written or
derived from the code, never run). Results that exist only in working logs outside the repository say so.

What the commit changes, compared with `main`:

| File | Change |
|---|---|
| [lab/suite/physical_restarts.py](lab/suite/physical_restarts.py) | new: the one command (325 lines) |
| [lab/suite/physical.py](lab/suite/physical.py) | step 5's script (E-067), refactored so that the new script can use it: `clean()` works on nested lists and dicts, `Pc.trust`, `Pc.own_state()`, `write_summary()`, `now()`; docstring now "step 5" |
| [lab/suite/guest/tamper_agent.py](lab/suite/guest/tamper_agent.py) | the forged AMD report of N-09i also sends an empty device list (lines 280-281) |
| [tests/system/securitysuite/targets.py](tests/system/securitysuite/targets.py) | the suite's copies of a boot entry are named `a-tgos-suite-<tag>.conf` (lines 108-110) |
| [lab/suite/provoke_restarts.py](lab/suite/provoke_restarts.py) | new: the bad cases in the VM `rehearsal`. Never run |
| [lab/suite/sync-rehearsal-vm.sh](lab/suite/sync-rehearsal-vm.sh) | new: copies the test scripts into the VM `rehearsal` |
| [docs/physical-validation.md](docs/physical-validation.md) | step 5 is now `physical.py` (E-067), step 6 is now this one command; General mode by hand (the old step 5) and N-08a by hand (`--only N-08a`) are gone, because the command does both; the update by its own timer (E-069) is no longer "not shown" |

## 1. What it does, and why it is one command

`sudo python3 -B lab/suite/physical_restarts.py` is step 6 of
[docs/physical-validation.md](docs/physical-validation.md#procedure-per-machine): the security suite's tests that need a
restart, on the real PC that it runs on. The guide's step 6 is the text for the maintainer; it is not repeated here.

Before the first restart it runs N-08a, the kernel attacks of `physical.py` (line 229). Then the PC starts seven times
(six with an AMD processor: N-03d is left out, lines 56-57), each start with one change (`PLAN`, lines 45-55):

| Start | Id | Change | Must fail (else `met`) | Lie of the suite's agent in that start |
|---|---|---|---|---|
| 1 | P-01 | none | nothing | |
| 2 | N-05 | General mode (`tgos mode general`) | K-3, K-4, IO-1 | |
| 3 | N-03b | `iommu=pt` added | IO-1, K-6 | N-09j: "I am a handheld" |
| 4 | N-03d | `intel_iommu=on` taken out (Intel only) | IO-1 | N-09i: "AMD processor, six IOMMU groups" |
| 5 | MITIG | `mitigations=off` added | K-6 | |
| 6 | PM-2 | `systemd.mask=tgos-protected-hardening.service` added | PM-2 | |
| 7 | LAST | none | nothing | |

In each start it asks TGOS twice: the local check (`tgos status`) and an attestation signed by the TPM and judged by the
installed development verifier on the same PC. Both must say what the plan says, and the attestation must have
`hardware_trust: physical` (`examine()`, lines 118-142). The result is `/var/lib/tgos-restart-tests/summary.txt` and
`summary.json`, made for publishing; the folder `raw` beside them holds the TPM's certificate and must not be published
(docstring, line 11). Its head says PHYSICAL on a PC and VIRTUAL in a rehearsal (line 181).

Why one command that then runs by itself:
- The work is done on the same PC that restarts (the development PC is the first real PC, E-062 to E-064). No program that
  drives it survives a restart, so the PC must go through the seven starts alone.
- Automated work has had no `sudo` on that PC since 2026-12-12. Everything that needs root is done by the maintainer.
- So the maintainer types one command, answers once, and waits until the login works again.

## 2. Design decisions and why

1. **A service that runs at every start, before the login screen.** `start()` writes and enables
   `tgos-restart-tests.service` (unit text in `SERVICE`, lines 247-261): `After=systemd-user-sessions.service
   tgos-bootentries.service`, `Before=display-manager.service`, `Type=exec`, `WantedBy=multi-user.target`. It runs
   `physical_restarts.py boot`, which does one start's work and returns at once if the PC has not restarted since
   (boot id, lines 281-282). Why: nobody may log in, and start a game, while a weakened start runs.
   `systemd-user-sessions.service` deletes `/run/nologin`, so the service must come after it. `tgos-bootentries.service`
   reads the boot entries at every start and writes the General entries
   ([its unit](image/files/usr/lib/systemd/system/tgos-bootentries.service)), and the service changes the entries and
   `next_entry`, so it waits for it (comment, line 245). With `Type=exec` the login screen is not held back: it appears,
   but refuses logins. The earlier version used `After=multi-user.target`; the reviews found that a
   login was possible for a few seconds before the lock.
2. **`/run/nologin`.** `ExecStartPre` creates it before the display manager starts (line 254); `boot()` writes into it
   which start runs (line 285). While it exists the login screen answers "Login Failed", even to the right password
   (docstring, lines 6-7). `ExecStopPost` (line 256) and `remove()` (line 168) delete it, so the login is free again
   however the program ends (comment, line 246).
3. **One hour at most.** `LIMIT = 3600` (line 40). At each start, after `settle()`, a series that began more than an hour
   ago (or "in the future") ends with "it took too long" (lines 291-292). It is checked only after `settle()`, because the
   network may have set the clock by then (on the first start of the real PC the hardware clock was in UTC, E-064). Why:
   if the series goes wrong (a start hangs, the maintainer restarts by hand), the login must not stay locked for long.
4. **Removal in every case.** "As long as the service is there, it takes the login away at every start" (line 174).
   `remove()` (lines 161-170) runs in the `finally` of `finish()` (lines 187-188). In `start()`, any exception before the
   first restart removes everything and deletes the folder (lines 235-241). In `boot()`, any exception ends the series
   with `finish()`, or with `remove()` if the state could not be read (lines 304-309). Limits: a signal that kills Python
   skips all of this (section 3, S1 and S5).
5. **A raw folder of its own for each start.** `pc.raw = RAW / f"{name}-{st['boot'][:8]}"`, with the start's boot id
   (line 270). Why: after a reset in the middle of a start, the same test is examined again in the next start; with one
   folder per test, `mkdir` failed and ended the series (words and meaning reviews).
6. **Copies of the boot entry named `a-tgos-suite-<tag>.conf`.** `targets.py` lines 108-110. Every changed start is a
   copy of the ordinary BLS entry, taken once with `grub2-reboot` (`next_entry`, `targets.py` lines 130-135);
   `cleanup()` deletes `*-tgos-suite-*.conf` and unsets `next_entry` (`targets.py` lines 146-148), at every start
   (line 286) and at the end (line 164). General mode is TGOS's own entry, selected with `tgos mode general`
   (`targets.py` lines 241-250, [D-003](docs/decisions.md#d-003)).
   Why the name: GRUB sorts the entries by file name, downward, and starts the first by itself (comment, lines 108-109).
   The old name (`<ordinary entry>-tgos-suite-<tag>`) sorted above the ordinary entry, so a copy whose first start
   hangs would be started again and again (words review). With the earlier version, the safety reviewer reproduced that
   loop in the VM and also saw that ostree counted such a copy as a deployment: `rpm-ostree kargs` showed
   `mitigations=off`, and an update staged in that start kept it in the new default entry. With the `a-` name: two
   deployments, one booted, no `mitigations=off`; a hard reset leads to the ordinary start (VIRTUAL, reviewer's log
   only).
7. **N-08a only right before a restart.** `start()` runs N-08a (line 229), then enables the service and restarts
   (lines 231-234). Why: the kernel keeps the names of the refused modules in its list of measured files (IMA, PCR 10)
   until the next restart, every attestation until then sends that list, nobody knows what an anti-cheat makes of it,
   and people play on this PC ([E-067 record](evidence/physical/security-2026-12-11.md), DEVELOPMENT.md E-067).
   `physical.py` alone runs N-08a only with `--only N-08a` (its docstring, lines 16-19). If anything fails before the
   restart, the script prints `TRACES`: "Restart the PC before you start a game" (lines 41, 236).
8. **What it refuses to start on** (lines 191-206, 319-320): not called with `sudo` by a normal user; a VM without
   `--rehearsal` (it names `lab/suite/run-suite.sh`), or a real PC with it; a series that runs already (the unit file
   exists); a running game or Steam (process names in line 197); an update being loaded (`uupd.service` or
   `rpm-ostreed-automatic.service` activating); a staged deployment, or a booted deployment that is not the first
   (`rpm-ostree status`); a verdict other than `met` (`met_on_virtual_tpm` in a rehearsal). Then it asks once, unless
   `--yes` (lines 207-209). An earlier result folder is renamed, not deleted (lines 211-212).
9. **Smaller decisions.**
   - The program copies itself to `/var/lib/tgos-restart-tests/program`, because root runs it at every start and it must
     not lie in a folder that a user can write (lines 214-219).
   - `uupd.timer` is stopped at every start (line 287) and started again at the end if it is enabled (lines 169-170): no
     update in the middle of the series. See S3 for where this is not enough.
   - The first restart is a plain `systemctl reboot` (line 234), which a program's block inhibitor can refuse; then the
     script removes everything and says why (line 158). The service's own restarts use `--check-inhibitors=no`
     (line 303). On 0.1.10 a lock refuses that too (VIRTUAL, [KI-286](docs/known-issues.md)); the program then asks systemd for
     `reboot.target` itself (UNIT; to be seen in the next rehearsal, with a lock held).
   - The check during the start: 0.1.7's own check can run while the boot splash still runs and then says `not_met`
     (E-064; seen again at the PC's start on 2026-12-14). Before 0.1.8 a difference to the later check is only a note in
     `summary.json`; from 0.1.8 on it is a failure (lines 134-136, 226).
   - N-09i and N-09j must fail IO-1 with the reason `[measured]` (line 141), and the forged AMD report sends an empty
     device list (`tamper_agent.py` lines 280-281). Why: the meaning review found that on this PC N-09i would pass even
     with the defect it looks for.
   - The summary is made for publishing: no disk ids in the command line (line 95), unit names with a uuid shortened
     (line 103), the user's name and home folder replaced in every text (`physical.py` `clean()`, lines 63-75).
   - The tests work on a copy of TGOS's signing key, so `/var/lib/tgos` stays as it is (`physical.py` `own_state()`,
     lines 134-141).
   - Not done (docstring, lines 17-18): changes in the firmware and a foreign key (N-07), because a person must do them at
     the screen; kexec out of General mode (N-06), because a graphics card may hang.

## 3. Review findings

Three independent reviews read an earlier version on 2026-12-11: safety (with the VM `rehearsal`), the meaning
of a PASS, and the words. Their reports are in working logs, not in the repository, and their line numbers
refer to that earlier version. The reviews of the meaning and of the words were finished. The safety review stopped
half way.

### Applied (meaning and words)

| Finding | Where it is handled now |
|---|---|
| Blocker: at the one-hour limit `finish()` failed (no `SUDO_USER` in the service), so the service stayed and the login stayed locked | `SUDO_USER` from the state first (line 283); the END line inside `finish()`'s `try` (lines 175-179); `ExecStopPost` (line 256) |
| Blocker: the copy of the entry sorted above the ordinary one (endless loop when its start hangs) | `a-` name, `targets.py` lines 108-110 |
| A reset in the middle of a start: `FileExistsError` ended the series | a raw folder for each start (line 270) |
| A login was possible for a few seconds before the lock | unit order and `ExecStartPre` (lines 249-254); time check after `settle()` (line 291) |
| The maintainer sees only "Login Failed" and does not know why | docstring lines 6-7, question at lines 208-209, text of `/run/nologin` (line 285), guide step 6 |
| "A copy of this repository" was not explained | guide step 6 (`git clone`, `cd`); an earlier result is renamed by itself (lines 211-212) |
| The N-03d text said that the IOMMU stays off; the firmware may ask for it | text of N-03d (line 50) |
| General mode was called a copy | docstring line 13; summary note (line 182) |
| No warning when the script stops between N-08a and the restart | `print(TRACES)` (line 236), but as the first statement: see S1 |
| `uupd.timer` stayed off after the series | lines 169-170 |
| `clean()` missed names in nested texts; unit names with a disk's uuid | recursive `clean()` (`physical.py` lines 63-75); `uuid-ID` (line 103) |
| Wrong step numbers in the docstrings | `physical.py` line 2, `physical_restarts.py` line 2 |
| A PC with Windows could never be "physically validated" | [docs/physical-validation.md](docs/physical-validation.md#reporting), last sentence |
| N-09i passes on this PC even with the defect it looks for | `not_met={"IO-1": "[measured]"}` (line 141); empty device list (`tamper_agent.py` line 281) |

Doubts of these two reviews that were not acted on are in section 7.

### Applied on 2026-12-15 (UNIT): the safety review's unfinished list

| | What changed (search `physical_restarts.py` and `physical.py` for these names) |
|---|---|
| S1 | `start()` sets handlers for SIGTERM and SIGHUP after the question, which turn a closed terminal or a kill into `SystemExit`, so the `except` branch cleans up; they go back to the default right before the first restart (which ends the program with SIGTERM). The `except` branch ignores the stop signals while it cleans up, and its warning `TRACES` comes last, through `warn()`: to the journal (`logger -t tgos-restart-tests`) and, if it still can, to the terminal. It is said only if N-08a had begun |
| S2 | `leave()`: after `finish()` (also when the summary cannot be written) and after a state that cannot be read, a start that is one of the changed ones (`changed_start()`: General mode, or a word that a step of `PLAN` adds or takes out) restarts once more, with `--check-inhibitors=no`. `remove()` has taken the service away before, so it happens once. A restart that fails is said in the journal, and the login is free. The END line says that the PC restarts once more. `boot()` runs `finish()` only once (`ending`) |
| S3 | The unit: `Before=display-manager.service uupd.timer` and `ExecStartPre=-/usr/bin/systemctl stop uupd.timer`. No ordering cycle: `basic.target` is not ordered after `timers.target` in upstream systemd v257 to main, and `systemd-analyze verify` (systemd 255) finds none with `uupd.timer`, `uupd.service` and `tgos-bootentries.service` (UNIT and THEORETICAL, second review; Fedora's and Bazzite's own units were not read). At each start `changed_system()` compares `tgos --version` and the running deployment's commit with those at the beginning (60 s limit each); a change ends the series with "the system changed during the series". What cannot be read is not compared |
| S4 | `Pc.attest()` in `physical.py`: when `tgos attest` prints no result, it is asked once more; its stderr goes into the raw folder, and after two tries the error names the exit code and stderr. A result, met or not, is never asked for again |
| S5 | One sentence in the guide's step 6 and in the docstring: "If you can log in but there is no `summary.txt`, restart once" |
| S6 | `start()` refuses when less than 1 GB is free in `/var` (`FREE`). A full disk in the middle ends as S2 says |
| | Also: `REHEARSED = False` (above); `provoke_restarts.py`'s docstring names itself |

### Applied on 2026-12-15 (UNIT): the second review's points

The second review ([review.md](evidence/fixes/restart-tests/review.md), UNIT and THEORETICAL, no VM) said "not ready" for four
medium points (M1 to M4) and listed nine low ones (L1 to L9). Each one and its change is in the
[record's table](evidence/fixes/restart-tests/README.md#the-second-reviews-points-and-their-changes).

### The safety review's list as it was (not applied on 2026-12-14)

All of it was seen in the VM `rehearsal` with TGOS 0.1.7 (VIRTUAL), and only in the reviewer's log. S1 to S6 used the
final version (the same file as at `a158335`, see section 4), or a copy of it that the reviewer changed for one case. None
of the proposals is in the code.

| | Case | What the reviewer saw | Its proposal |
|---|---|---|---|
| S1 | The terminal is closed while `start()` runs (SIGHUP; no handler in `physical_restarts.py`, so Python ends without `except` or `finally`) | (a) during N-08a: the result folder and `/tmp/tgos-physical-*` with the test modules and the self-made key stay until the restart, and no warning; (b) after the unit file is written, before it is enabled: the file stays, and every later try says "a series is running already", also after a restart (only removing `/etc/systemd/system/tgos-restart-tests.service` by hand helps); (c) after it is enabled, before the restart: nothing is said, and the next restart by hand runs the whole series (10 passed, 0 failed) | Handlers for SIGHUP and SIGTERM in `start()`, back to the default just before the restart; and `print(TRACES)` as the last statement of the `except` branch (line 236), because printing to a closed terminal raises and then stopped the cleanup. In the reviewer's copy with both: all three moments clean, and a whole series 10 passed |
| S2 | The series ends early while the PC runs a changed start | Power loss exactly at the 4th restart, next start "the next day": that start was the changed N-03d start (no `intel_iommu=on`, no IOMMU groups); END "it ended 4 starts early: it took too long" (5 passed, 1 failed); the service removed and the login free, but the PC stayed in the weakened start and nobody was told. The window is from `select()` until GRUB reads `next_entry`: about 2.5 s in the VM; the reviewer estimated 20 to 25 s on the real PC (firmware 13.8 s plus shutdown). The full disk (S6) and a damaged `state.json` end the same way | `leave()`: after an early end in a changed start, restart once into the ordinary entry. In the reviewer's copy: one more restart, ordinary start, `met_on_virtual_tpm`, no loop |
| S3 | An update during the series | A pretended update (`uupd.service` changed to `rpm-ostree rebase` to a local test ref; the VM's clock set to just before 04:00). With the VM's own order (network early) it was staged in the middle: nothing weakened for good, but MITIG failed although nothing was wrong (the copy vanished when the update was finalized), starts 5 to 7 ran the test version while the summary said 0.1.7, and the old deployment (now the rollback) kept the service enabled. With an order like the real PC's (network later) the stop came first: the update ran after the end, and the series had 10 passed, 0 failed | `Before=display-manager.service uupd.timer` and `ExecStartPre=-/usr/bin/systemctl stop uupd.timer` in the unit; compare `tgos --version` at each start with the version recorded at the beginning. With the two unit lines and the network early, the update came after the end, but P-01 failed (S4) |
| S4 | An attestation fails by chance | "the test itself broke: JSONDecodeError": `tgos attest` printed nothing on stdout. Cause, reproduced: a kernel module loaded between the TPM's reading of the PCRs and its quote ("PCR values failed to match quote's digest"); 1 of 45 attestations while about 7 modules per second loaded. `Pc.attest()` (`physical.py` lines 121-124) drops the exit code and stderr, so the reason is lost. The reviewer estimated about 1 series in 8 in the VM | One more try in `Pc.attest()`, and its stderr in the result |
| S5 | A start that runs into the service's time limit (`RuntimeMaxSec=1200`, line 257) | In a copy with 75 s and a service that hangs: "Failed with result 'timeout'"; Python killed without `finish()`; `ExecStopPost` freed the login; the unit stayed enabled and the state stayed; the PC stayed in the changed start; no summary. The next restart goes on with the series or ends it. Judged unlikely on the PC (a command times out after 900 s, `settle()` after 360 s), not impossible | One sentence in the guide's step 6: "If you can log in but there is no `summary.txt`, restart once: the tests go on or end by themselves" |
| S6 | A full disk (`/var` filled in the `iommu=pt` start) | N-03b failed (JSONDecodeError); END "OSError: [Errno 28] No space left on device"; no loop; unit and copies removed; login free; timer active. But the PC stayed in the `iommu=pt` start, and there was no `summary.txt` (`summary.json` and `state.new` empty) | Only S2. (Not from the review: `start()` could refuse a disk with little free space) |

Checked by the safety reviewer and found right (VIRTUAL): a block inhibitor makes the first `systemctl reboot` fail and
`start()` then cleans up; `--check-inhibitors=no` gets past it; after the `a-` rename a hard reset in a changed start leads
to the ordinary start. Its last experiment stopped early, before the reviewer read its output: attestations
right after each of ten starts of the VM, while sound drivers were still loading; all 43 results in the log were
`met_on_virtual_tpm`. So S4 is rare in the VM, but not ruled out.

## 4. What ran, with which version

Nothing of this has run on a real PC (nothing PHYSICAL). None of the runs below is recorded in the repository; all are
VIRTUAL, in the VM `rehearsal` (TGOS 0.1.7, Intel VT-d emulated, software TPM).

| When (UTC, 2026-12-11) | Version | What | Result |
|---|---|---|---|
| 09:43 to 09:46 | earlier version, before the reviews (not kept) | one whole series | 10 passed, 0 failed |
| 09:46 to 09:49 | the same, with the change for N-03b left out on purpose (a counter-check) | one series | 8 passed, 2 failed: N-03b ("the PC did not start what was asked for") and N-09j, as it should |
| 09:54 to 09:57 | the same, the change still left out | one series | 8 passed, 2 failed |
| 09:57 to 10:00 | the same, the change still left out; QMP `system_reset` in the N-03d start | a hard reset | 6 passed, 4 failed: N-03b and N-09j (left out), N-03d and N-09i (examined again in the ordinary start after the reset). The series went on, and LAST passed |
| about 10:05 to 11:51 | first an earlier version, then the final one | the safety review | section 3 |
| 11:13 to 11:17 | final | a whole series, started by a restart by hand after S1 (c) | 10 passed, 0 failed |
| about 11:31 to 11:35 (VM clock 2026-12-12 03:58) | final | a whole series with an order like the real PC's and an update due at 04:00 (S3) | 10 passed, 0 failed; the update after the end |

"Final" means: `lab/suite/physical_restarts.py` at `a158335` has the SHA-256 `aa6ee76cfd740b1c…`, and the safety
reviewer's log names the same hash for the version it ran; so do `physical.py` (`f18202e7…`) and `targets.py`
(`fc4781de…`).

UNIT, on a copy of `a158335` on 2026-12-14: the unit tests (`bench/tests`, `tests`) gave 1 failed, 1715 passed,
37 skipped, the same as `main`. The one failure is
`tests/test_round4_protocol.py::test_tgos_run_dir_is_ignored_without_the_testing_flag`, because the development PC has a
real `/run/tgos/status.json`. No unit test covers `lab/suite/physical_restarts.py` or the `a-` name. The changed Python
files compile, and `bash -n lab/suite/sync-rehearsal-vm.sh` passes.

Never ran:
- `lab/suite/provoke_restarts.py`, none of its cases (until 2026-12-15; since then every case, in a lab VM: VIRTUAL, E-175, [record](evidence/fixes/restart-tests/rehearsal-2026-12-15/README.md)).
- A rehearsal of the final version that is recorded in the repository (until 2026-12-15: [record](evidence/fixes/restart-tests/rehearsal-2026-12-15/README.md)).
- `lab/suite/physical.py` on the real PC after its refactoring (step 5, no restart, about 3 minutes). E-067 (13 passed,
  0 failed, PHYSICAL) used the version before it. The meaning reviewer replayed E-067's 13 results through the new code
  with stubs and got the same summaries (UNIT, not recorded).
- `physical_restarts.py` on any real PC, on an AMD processor (six starts), on 0.1.8, on a PC with an encrypted disk.

## 5. How to rehearse in the lab (VIRTUAL)

Before anything:
- *Since 2026-12-29* the lab on the development PC is empty ([status.md](docs/status.md#the-lab)): the container, `tgos-dev`, both copies of the VM `rehearsal` and the 0.1.7 LAB
  image are deleted. A new rehearsal starts from [an empty lab](docs/build-and-test.md#in-an-empty-lab), on the PC or on one of GitHub's machines, and
  takes a snapshot of the version it is about instead of `m6-protected-0.1.7`. The next points describe the lab before that.
- The lab has been down since the PC's restart on 2026-12-14. Starting it needs root, so only the maintainer does it. The PC's own
  steps (the lab's disk first, then `podman start tgos-lab`; *since 2026-12-22* `sudo lab/host-container.sh again`, which waits for a game to end) are written on the PC in `/var/srv/tgos-lab-tools/READ-ME.txt`,
  not in the repository. About the lab: [record](evidence/fixes/real-pc/lab/README.md) (E-066).
- Never run `lab/host-container.sh stop`, and do not follow the hint of `host-container.sh start` that `stop` removes
  the container: the VM `rehearsal` lives only inside it (`/opt/fast/rehearsal`, linked from
  `/srv/tgos-lab/vms/rehearsal`). Whether it is still there could not be checked on 2026-12-14 **[UNVERIFIED]**. *Since 2026-12-15:*
  `/opt/fast/rehearsal` is still in the container, but the link was lost with the lab's data, and it is not used. E-175's
  `rehearsal.sh` made a new copy of `tgos-dev` at `/srv/tgos-lab/vms/rehearsal` (on the SSD), with both snapshots.
- `/work/tgos` in the container is the checkout from which the container was started (`lab/host-container.sh`
  line 43). `sync-rehearsal-vm.sh` copies from there, so that checkout must hold this branch's files. Which checkout it
  is was not checked **[UNVERIFIED]**.
- All commands below run in the container, in `/work/tgos` (`sudo lab/host-container.sh run bash`). A script that does
  `source lab/lib.sh` gets `set -euo pipefail`; a hard reset is QMP `system_reset`; `kill -9` on QEMU leaves its swtpm
  running, and the VM does not start again until that is stopped.

**The VM `rehearsal`**, if it is gone. This is how it was made on 2026-12-11: a copy of `tgos-dev` at its snapshot
`m6-protected-0.1.7` (0.1.7 in Protected Gaming Mode), whose disk rests on the 0.1.7 LAB image. `/opt/fast` is on the
SSD inside the container; a VM under `/srv/tgos-lab/vms` would survive the container but run slower on the lab's hard
disk.
```
lab/vm-stop.sh tgos-dev; lab/vm-snapshot.sh tgos-dev revert m6-protected-0.1.7
B=tgos-45.20261125-tgos.0.1.7-x86_64-LAB.qcow2
mkdir -p /opt/fast; cp --sparse=always /srv/tgos-lab/images/tgos/$B /opt/fast/
cp -a /srv/tgos-lab/vms/tgos-dev /opt/fast/rehearsal; ln -s /opt/fast/rehearsal /srv/tgos-lab/vms/rehearsal
sed -i "s/^NAME=.*/NAME=rehearsal/; s/^SSH_PORT=.*/SSH_PORT=2246/; s/^MEM=.*/MEM=4096/; s#^BASE_IMAGE=.*#BASE_IMAGE=/opt/fast/$B#" /opt/fast/rehearsal/vm.conf
qemu-img rebase -u -F qcow2 -b /opt/fast/$B /opt/fast/rehearsal/disk.qcow2
```
**Before every recorded rehearsal**, put it back to a known state, start it, and give it the lab CA's certificates
(`--rehearsal ca` reads them):
```
lab/vm-stop.sh rehearsal; lab/vm-snapshot.sh rehearsal revert m6-protected-0.1.7
lab/vm-start.sh rehearsal --wait-ssh 300
tar -C /srv/tgos-lab/swtpm-ca/state -cf - swtpm-localca-rootca-cert.pem issuercert.pem | lab/vm-ssh.sh rehearsal 'rm -rf ca; mkdir ca; tar -xf - -C ca'
```
Do not use the VM as it is: the safety review's last experiment left `uupd.timer` masked and a `lab-attest.service`
enabled in it, and stopped in the middle. The VM also has the snapshot `review-start`, which the reviewer took on
2026-12-11 at 10:10 UTC after its first experiments and reverted to between its later ones; `m6-protected-0.1.7` is the
older, known one.

**One series** (about 3 minutes in the VM; the SSH connection closes at the restart):
```
bash lab/suite/sync-rehearsal-vm.sh
lab/vm-ssh.sh rehearsal 'sudo rm -rf /var/lib/tgos-restart-tests*; sudo python3 -B repo/lab/suite/physical_restarts.py --yes --rehearsal ca'
lab/vm-ssh.sh rehearsal 'cat /var/lib/tgos-restart-tests/summary.txt'
```
Expected: the head says "VIRTUAL: a rehearsal in a lab VM", and `10 passed, 0 failed` (N-08a, seven starts, N-09j,
N-09i), each start `met_on_virtual_tpm` or `not_met` as planned.

**The bad cases:** `python3 lab/suite/provoke_restarts.py whole limit hang reset damaged`, then `hang_old_name` on its
own. Each case copies the scripts into the VM again, changes the copy there, runs a series and prints what happened (the
docstring calls the script `provoke.py`; it is `provoke_restarts.py`). Expected results, derived from the code (THEORETICAL when they were written; on 2026-12-15 every case gave them in a lab VM on 0.1.7
and 0.1.8, after a fix to the `hang` check: VIRTUAL, E-175, [record](evidence/fixes/restart-tests/rehearsal-2026-12-15/README.md)):

| Case | What it changes in the VM's copy | Expected |
|---|---|---|
| `whole` | nothing | 10 passed, 0 failed; the state before equals the state after (below); in every start of the series the journal shows `tgos-restart-tests.service` started before the login screen's service |
| `limit` | `LIMIT` 45 s | END "it took too long" at the second or third start; unit, copies, `next_entry` and `/run/nologin` gone; timer active. Since the change of S2 the VM then restarts once more and ends in its ordinary start (`met_on_virtual_tpm`; before it, it stayed in that changed start, for example General mode, `NOT_MET`) until it restarts |
| `hang` | the MITIG start also gets `systemd.unit=emergency.target`, so it hangs; one QMP reset | "after reset 1: no changed start anymore"; MITIG failed ("the PC did not start what was asked for"); the series goes on: 9 passed, 1 failed |
| `reset` | each examination writes "TGOSTEST examine ID" to the kernel's log and waits 4 s; a QMP reset while N-03b is examined | the series goes on; N-03b and N-09j are examined again in the ordinary start and fail: 8 passed, 2 failed; two raw folders for N-03b |
| `damaged` | after the second start, `state.json` is cut to `{"next": ` | the next start cannot read the state: everything removed, login free, no summary (the results are lost); since the change of S2 the VM then restarts once more, into its ordinary start (before it, it stayed in the N-03b start) |
| `hang_old_name` | as `hang`, and the copy gets the old name back | the counter-check: it must print "!! the changed start came again after a reset", the loop that the `a-` name prevents. The VM is left in that loop: stop it and revert the snapshot |

**What to compare before and after.** `provoke_restarts.py` prints it (`STATE`, lines 29-33): `grub2-editenv list`; the
files in `/boot/loader/entries`; a hash of `/boot/grub2/custom.cfg`; a hash over `/etc` (files and links with mode and
owner, without `*.lock` and `/etc/cups`); a hash over `/var/lib/tgos`; the number of `tgos-restart*` unit files;
`/run/nologin`; the state of `uupd.timer`; the requirements line of `tgos status`. Also look at `rpm-ostree status` (the
same deployments, nothing staged), `rpm-ostree kargs` (unchanged: `intel_iommu=on` there, no `mitigations=off`),
`/var/lib/tgos-restart-tests` (only `summary.*`, `raw` and, in a rehearsal, the two CA files) and `/tmp/tgos-physical-*`
(nothing). A hash that differs is not harmless until the file that changed is found.

## 6. Remaining steps, in order

| # | Step | Done when |
|---|---|---|
| 1 | Decide and make the changes of S1 to S5 (and S6) in `physical_restarts.py`, and the retry of S4 in `physical.py`; fix the name in `provoke_restarts.py`'s docstring | **Done in code on 2026-12-15 (UNIT, E-175).** Left for step 3: each change in a VM case (S1 at the three moments; S2 with `limit` and `damaged`: the VM ends in an ordinary start, `met_on_virtual_tpm`, no loop; S3 with a pretended update at 04:00 and the network early: nothing staged during the series, or the change named; S4: a failed `tgos attest` is tried once more and its error is in the result) |
| 2 | Unit tests and static checks | **Done on 2026-12-15:** `tests/test_physical_restarts.py` (47 tests) and the whole suite in a cloud container ([record](evidence/fixes/restart-tests/README.md)); `py_compile` and `bash -n` pass. Run them again after every change |
| 3 | A recorded rehearsal (VIRTUAL), from the VM reverted to `m6-protected-0.1.7`, and again on 0.1.8 (`m6-protected-0.1.8`) | One whole series and every case of section 5, with the expected results; any other result explained or fixed. Outputs, the script's SHA-256 and the VM's version kept in the repository (for example `evidence/fixes/real-pc/restart-tests/`, like the 0.1.8 parts). **Done on 2026-12-15 for every case of section 5 (VIRTUAL, E-175, [record](evidence/fixes/restart-tests/rehearsal-2026-12-15/README.md)):** the expected results on 0.1.7 and 0.1.8, after a fix to `provoke_restarts.py`'s `hang` check (a false alarm). In `whole`, `/etc` differed afterward (files that an ordinary restart changes too; on 0.1.7 also eight drop-ins for root). One run of `damaged` lost the series after its first restart. The likely cause, inferred from the code and not reproduced, is the window in `restart()` that the second review's L2 accepted as "the safe side". **Changed on 2026-12-15 (UNIT, E-179, [record](evidence/fixes/restart-tests/README.md#e-179-a-stop-signal-while-the-restart-is-queued)):** a stop signal while `systemctl reboot` runs waits until it is clear whether the restart is queued; queued (or systemd stopping), the program ends without the cleanup, otherwise the cleanup runs as before; `systemctl` runs in a process group of its own, so Ctrl+C and a closed terminal do not end it; after the restart is queued Ctrl+C is ignored. Step 4 checks this in the VM. Since E-220 (UNIT, same record) every restart turns off systemd's automatic soft reboot and kexec, so it always passes the firmware and the boot menu. Left: the VM cases of S1, S3 and S4 that step 1 names |
| 4 | A safety review of the changed script with the VM, by a new independent reviewer (the second review of 2026-12-15 had no VM and does not count for this step) | It goes through the first one's list again (power loss at a restart and a start the next day, closed terminal, full disk, a hang until the time limit, a staged update, the real PC's boot order) and finds no blocker; its result is recorded. Since E-179 it also tries, in the VM, a Ctrl+C and a closed terminal at the moment of the first restart (the series must go on at the next start), a Ctrl+C before it (everything removed), and a power-off chosen during the series (the series goes on at the next start or ends at its time limit) |
| 5 | By hand, real PC (PHYSICAL): step 5 of [the guide](docs/physical-validation.md#procedure-per-machine) once, with the refactored `physical.py` (no restart) | `13 passed, 0 failed`, and `AFTER` as in E-067. If not: stop and find out why |
| 6 | By hand, real PC (PHYSICAL): step 6, after `REHEARSED` is `True`. The guide's `git clone` gets `main`, which has `physical_restarts.py` only after the next release: until then clone `dev` (`git clone -b dev` with the repository's URL). If `rpm-ostree status` shows a loaded update, restart first (the program refuses). The precaution of not starting it between 03:45 and 04:30 can go once step 3 has shown S3's change in a VM | The login works again within about 20 minutes. `summary.txt` says PHYSICAL and `0 failed`; every attestation had `hardware_trust: physical`. Afterward: `sudo tgos status` says `met`; no `tgos-restart-tests` unit; no `a-tgos-suite-*` entry; no `next_entry`; `uupd.timer` active; `rpm-ostree kargs` unchanged |
| 7 | Record E-070 (PHYSICAL) | A row E-070 in [DEVELOPMENT.md section 4](DEVELOPMENT.md#4-experiments--failures); a record such as `evidence/physical/restarts-<date>.md` with the two summaries, read before publishing (no user name, no disk id, no serial number; `raw` stays on the PC). Updated: "An earlier version ran in a lab VM; this version has run nowhere yet" (guide, step 6), the guide's first paragraph (line 5), DEVELOPMENT.md [5a](DEVELOPMENT.md#5a-status-on-2026-12-11-history) (lines 283-284, 328) and [6](DEVELOPMENT.md#6-open-tasks-on-2026-12-11-history) (lines 340-341), and "What this does not show" in the [E-067 record](evidence/physical/security-2026-12-11.md). The record names what was not done (firmware changes, N-06, N-07, a verifier on a second machine) and does not call the PC "physically validated" (step 4 used the same PC; steps 7 and 8 are open; with Windows, step 6 runs without the tests by hand). `python3 -I tools/linkcheck.py .` over the changed files finds nothing |
| 8 | The work reaches `main` | With the next release (it is on `dev`); the E-070 record goes to `main` through a pull request, with the description saying what is VIRTUAL and what is PHYSICAL |
| 9 | Delete this file in the commit that records E-070, and update the places that name it (`git grep -n HANDOFF-restart-tests`) | `git grep -n HANDOFF-restart-tests` finds nothing |

## 7. Open doubts

- **The count of next starts (E-273, D-135; builds after it):** a passing greenboot check, and every shutdown after it, starts greenboot's
  count of the next starts (right after the check since D-176). The series' unit therefore waits for greenboot's check (`After=greenboot-healthcheck.service`, UNIT), so
  that a series never restarts four times in a row before the check passes, which would end in the previous version. `grub2-editenv
  list` now also shows `greenboot_next_deployment_id`, `boot_counter`, `boot_success` and `tgos_counted`: compare it before and after
  only once `tgos-count-after-check.service` has run in that start. `hang_old_name`'s loop ends after four hanging starts in the previous version,
  which greenboot makes the default. Not run in a VM.
- **The attestation race (S4)** has not been seen on the real PC. Whether drivers there still load after `settle()` is
  not known. Since the change of S4 a failed attestation is tried once more; two in a row mean a failed start, not a weak PC.
- **N-03d on the real PC:** without `intel_iommu=on` the firmware may still ask the kernel to turn VT-d on (the
  platform's opt-in for DMA protection). IO-1 fails all the same, because it rests on the measured kernel parameters; only
  the words "devices get direct access" may then be wrong. Derived from the kernel's source by a reviewer, not seen
  (THEORETICAL).
- **The update timer near 04:00 (S3):** in the VM the order of the network decided whether an update came in the middle.
  The real PC's order was imitated, not tested on the PC.
- **An early end in a changed start:** since S2 and S6 were changed (UNIT), the program restarts once more into the
  ordinary start, and if that restart fails, the summary and the journal say so. Not covered: the service's own time limit
  (S5), where Python is killed and the PC can stay in the changed start with the login free; the guide says to restart once
  when there is no `summary.txt`, and to check that `tgos status` says met before a game. Not seen in a VM yet.
- **The deployment before an update:** an update during the series leaves the unit enabled there. Since M3 the unit's
  condition makes it do nothing there, because the program's copy in `/var` is gone by then (UNIT; not seen in a VM).
- **Autologin [UNVERIFIED]:** the lock of the login rests on `pam_nologin` in the display manager's PAM stack. A start that
  logs in by itself (Bazzite's Game Mode autologin) may not read `/run/nologin`. Look at it in the rehearsal (step 3); if it
  logs in, the program should refuse a PC with autologin.
- **The journal keeps the refused modules' lines** after the restart (`physical.py` docstring, line 19). Whether an
  anti-cheat reads them is not known.
- **The clock:** the one-hour limit uses the clock of the PC. A wrong clock at a start ends the series early (the safe
  side), but possibly in a changed start (S2).
- **This PC's boot order:** the firmware starts TGOS's entry first (E-063). Not checked again since.
- **The real PC has packages layered with `rpm-ostree`**, so bootc calls it "incompatible" and its daily update uses
  `rpm-ostree upgrade` (E-069); the VM `rehearsal` has none. The scripts call no `bootc` command. The PC's booted
  deployment, which has layered packages, holds `/usr/lib/bootc/kargs.d/10-tgos-protected.toml` (read on 2026-12-14
  without root), so it should count as a TGOS deployment and get a General entry (`src/tgos/bootentries.py`,
  docstring). General mode on that deployment was not tried (THEORETICAL).
- **0.1.8** (branch `wip/0.1.8`, unreviewed) adds a last boot-menu entry `tgos-enroll-key` and changes the check during
  the start. From 0.1.8 on that check is compared strictly (lines 134-136). The series has to be rehearsed again on
  0.1.8 before it runs on a PC with 0.1.8.
- **The guide's warning** that a TPM switched off in the firmware can lose the keys it holds for Windows was not checked
  for this PC's board (words review).
- **The time:** "about 15 minutes" for seven starts on a real PC is an estimate; a start took about 25 s in the VM.
