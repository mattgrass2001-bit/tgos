# The restart tests rehearsed in a lab VM (E-175, VIRTUAL, 2026-12-15)

**Every case of the hand-off's section 5 gave its expected result, on 0.1.7 and on 0.1.8, after one fix to the lab tool. There
is one exception: in `whole`, `/etc` was not the same after the series (finding 3; on 0.1.8 only by files that an ordinary
restart changes too). Two runs went otherwise. One was a false alarm of the lab tool, which is fixed here. The other lost
the series after its first restart. The likely cause, inferred from the code and not reproduced, is a window in `restart()`
that the second review accepted as "the safe side" (finding 2). It is not changed here.** Hand-off: [HANDOFF-restart-tests.md](../../../../HANDOFF-restart-tests.md)
section 5 (what to run and what to expect) and section 6, step 3.

**Level: VIRTUAL.** All of it ran in one lab VM, `rehearsal`, on the development PC's lab. Nothing ran on a PC. The VM is a copy of `tgos-dev`
(4 GiB, 4 processors, software TPM, OVMF with Secure Boot, emulated IOMMU). Before each part it was reverted to one of two snapshots:
- `m6-protected-0.1.7`: TGOS 0.1.7, kernel `7.3.5-ogc3.1`, Protected Gaming Mode.
- `m6-protected-0.1.8`: TGOS 0.1.8, kernel `7.3.6-ogc4.1`.

The scripts came from `dev` at `0a90a9e`; `lab/suite` is the same at this commit's base. Their SHA-256:

| File | SHA-256 |
|---|---|
| `lab/suite/physical_restarts.py` | `4ccff3260ddfba73fc75b1574b558d106b087f5d429dbc13034d10ee90b64506` |
| `lab/suite/physical.py` | `802cf7867f80217ba455ddb2cd181bc8580f6954206b58d64185ae9921bd85ca` |
| `lab/suite/provoke_restarts.py` as on `dev` (the first 0.1.7 part, up to `damaged`) | `22d522544f70e481ebda89b56708ff8f30328c21bccdf127f62d49aff7482fae` |
| `lab/suite/provoke_restarts.py` with the reset fix of this commit (everything after that) | `d1a5a4d97b7281fe2727d458adfc539bf57f5eff214c78db0cdd701695c6c49a` |
| `lab/suite/sync-rehearsal-vm.sh` | `dabaa8eb6642bfcbdb6968ec9ef1bea4ff42fc9d4cbf4cb825f74e894475b54f` |
| `tests/system/securitysuite/targets.py` | `fc4781ded6a454c5ecd2c36bcd86c22a00d792f82eea816ffa8f7746cf948a26` |

## How it ran

These are the lab-side scripts in `/srv/tgos-lab/run`. Copies are kept here.
1. [rehearsal.sh](rehearsal.sh) `SNAPSHOT` makes the VM `rehearsal` from `tgos-dev` if it is missing. It did so on 2026-12-15, because
   the old one went with the lost lab data. Then it runs the hand-off's three steps: one series, then
   `provoke_restarts.py whole limit hang reset damaged`, then `hang_old_name`. The five bad cases run one after another in the
   same VM, without a revert between them.
2. [rehearsal-extra.sh](rehearsal-extra.sh) `SNAPSHOT` lists every file in `/etc` with its hash three times: after a start, after
   an ordinary restart, and after a whole series. It also runs `hang` again with the fix. After its 0.1.7 run and before its 0.1.8
   run, two parts were added: a search of the journal for a session of root, and `damaged` again followed by the restart service's
   journal. So only the 0.1.8 output has them. The copy kept here is the 0.1.8 version.
3. [e175-reset-raw.sh](e175-reset-raw.sh) `m6-protected-0.1.8` runs `reset` once more and lists the raw folders.

[chain-e175.sh](chain-e175.sh) ran, after a journal read for E-170, step 2 for 0.1.7 and then steps 1 and 2 for 0.1.8. The outputs:
- [rehearsal-0.1.7.log](rehearsal-0.1.7.log) and [rehearsal-0.1.8.log](rehearsal-0.1.8.log)
- [extra-0.1.7.log](extra-0.1.7.log) and [extra-0.1.8.log](extra-0.1.8.log)
- [reset-raw-0.1.8.log](reset-raw-0.1.8.log)
- [serial-excerpts.txt](serial-excerpts.txt): the VM's console at the places named below

## Results

| Case | Expected (hand-off section 5) | 0.1.7 | 0.1.8 |
|---|---|---|---|
| One series | `10 passed, 0 failed`; the head says "VIRTUAL: a rehearsal in a lab VM"; each start `met_on_virtual_tpm` or `not_met` as planned | as expected | as expected |
| `whole` | 10 passed, 0 failed; the state after the series equals the state before it; in every start `tgos-restart-tests.service` starts before the login screen | 10 passed, 0 failed. Unchanged: grubenv, boot entries, `custom.cfg`, `/var/lib/tgos`, units, `/run/nologin`, `uupd.timer`, the requirements line. `/etc` changed (finding 3). The service started before `plasmalogin.service` in all 7 starts | the same |
| `limit` | END "it took too long" at the second or third start; unit, copies, `next_entry` and `/run/nologin` gone; timer active; one more restart into the ordinary start, `met_on_virtual_tpm` | END at the second start: "it ended 6 starts early: it took too long; this start was a changed one, so the PC restarts once more, into its ordinary start". After it: units 0, only `ostree-1.conf` and `ostree-2.conf`, grubenv only `boot_success=1`, no `/run/nologin`, timer active, `MET_ON_VIRTUAL_TPM` | the same |
| `hang` | "after reset 1: no changed start any more"; MITIG failed ("the PC did not start what was asked for"); 9 passed, 1 failed | first run: "the changed start came again after a reset", a false alarm of the lab tool (finding 1). With the fix: as expected | as expected, twice |
| `reset` | the series goes on; N-03b and N-09j fail: 8 passed, 2 failed; two raw folders for N-03b | 8 passed, 2 failed (N-03b: "the PC did not start what was asked for"; N-09j); the raw folders were not listed | 8 passed, 2 failed, twice. In the second run ([reset-raw-0.1.8.log](reset-raw-0.1.8.log)) the raw folders were listed: `N-03b-6dd5a3e8` and `N-03b-eb745111`, one for each examination, beside one folder for each other start |
| `damaged` | no summary (the results are lost); everything removed; login free; one more restart into the ordinary start | as expected | first run: ended after 29 s, and the whole result folder was gone (finding 2). Second run: as expected, with the service's own line "The tests ended early in a changed start: the PC restarts once more, into its ordinary start." |
| `hang_old_name` | "!! the changed start came again after a reset": the loop that the `a-` name prevents | as expected; three hung starts in a row on the console | as expected; three hung starts in a row |

At the end of every case that printed its state, the VM was in its ordinary start with `MET_ON_VIRTUAL_TPM`, no units of the tests, and no
`/run/nologin`. That excludes three kinds of run. `hang_old_name` leaves the VM in its loop and it is stopped, as section 5 says. The first 0.1.7 `hang`
run stopped after the false alarm without printing it. The "One series" runs print only their summary.

## Findings

1. **The lab tool's `hang` check gave a false alarm (fixed here).** `provoke_restarts.py` reads the VM's console log through a
   buffer. Its pattern is `emergency mode|Reached target emergency`. It matched the kernel log's line `systemd[1]: Reached target
   emergency.target` and reset the VM. The console's own `[  OK  ] Reached target emergency.target` line does not match, because
   systemd colours the unit's name (the excerpts have the colour codes removed). The same start's later line "You are in
   emergency mode" was still in the buffer after the reset, so the check counted it as a second hung start. It reset the VM again, this time
   during the next start's firmware, and reported a loop. The console shows one hung start, then two resets close together,
   then an ordinary start ([serial-excerpts.txt](serial-excerpts.txt), first part). After this false alarm `hang` did not wait for
   the series' end, so the first run has no summary. The fix: after each reset, `Serial.skip()` forgets what the buffer holds and
   reads from the end of the log. With the fix, `hang` gave the expected result three times. The counter-check
   `hang_old_name` still shows the loop on both versions, with three real hung starts on the console. That shows the fix does
   not hide a loop.
2. **One run lost the series after its first restart (0.1.8, `damaged`, first run). The likely cause is a window in
   `restart()` that the second review accepted.** After N-08a the VM restarted. But the next start had no
   `tgos-restart-tests.service` at all: the console has the login prompt and no line of the service ([serial-excerpts.txt](serial-excerpts.txt),
   third part). After the restart, `/var/lib/tgos-restart-tests` was gone: the folder, its CA files and its raw folder. The state
   was otherwise clean. Only one place in the program removes both the unit and the whole folder: `start()`'s `except` branch
   (`remove()`, then `shutil.rmtree(HOME)`). It runs on a stop signal while the handlers of safety review S1 are in place, on
   Ctrl+C (`KeyboardInterrupt`, SIGINT keeps Python's default the whole time), and on a `RuntimeError` from `restart()`.
   `restart()` puts the default handlers for SIGTERM and SIGHUP back only after `systemctl reboot` has returned 0. So a queued
   restart can still meet the cleanup in three ways:
   - The shutdown sends SIGTERM and SIGHUP to the session's processes before that line. This was `sudo` under ssh here; on a PC
     it is the terminal.
   - The shutdown stops `systemctl` itself before it returns, and `restart()` raises `RuntimeError`.
   - On a PC, a Ctrl+C at any time until the shutdown ends the program. The ssh session here had no terminal, so that is not what
     happened in this run.

   Either way the cleanup runs, and the restart that is already queued goes on. This is inferred from the code and the console.
   It was not reproduced: the VM's journal of that start was lost when the VM was reverted for the next case, and the second
   run did not hit the window. The second review chose this behaviour on purpose (L2 in [../review.md](../review.md): a signal
   before the handlers are reset "runs the cleanup while the PC shuts down: the safe side"; its notes name the Ctrl+C case too). The
   rehearsal shows what that costs. The series is lost, the PC does an ordinary start with nothing of the tests left, and no
   summary says so. The program has already printed its warning about the module traces, and the restart clears them. Nothing
   is left in a changed start. **Not changed here.** *Changed later by E-179 (UNIT, [record](../README.md#e-179-a-stop-signal-while-the-restart-is-queued)):
   the signals are held by a handler that only notes them, rather than blocked, and `systemctl` runs in its own process group.*
   The hand-off's step 4, the safety review with the VM, should decide whether
   to keep L2's trade-off. A change would have to cover all of `STOP_SIGNALS`, and block the signals rather than ignore them: an
   ignored SIGTERM from the shutdown is lost, and the program would then wait for the stop timeout. One way:
   - Call `signal.pthread_sigmask(SIG_BLOCK, ...)` just before `systemctl reboot`; `systemctl` inherits the mask.
   - After a 0 return, or after a non-zero return while `systemctl is-system-running` says `stopping`: set the default handlers,
     then unblock.
   - Otherwise: put `stopped` back, then unblock, so that a pending signal still runs S1's cleanup.
   - `tests/test_physical_restarts.py` asserts L2's present choice, and would change with it.
3. **What changes in `/etc`.** The hash over `/etc` in `provoke_restarts.py`'s state is never the same twice. The file lists
   ([extra-0.1.7.log](extra-0.1.7.log), [extra-0.1.8.log](extra-0.1.8.log)) show why:
   - An ordinary restart without the tests already changes two things. `/etc/mtab`'s hash follows `/proc/self/mounts`, because
     it is a link to it. Java's certificate store `/etc/pki/ca-trust/extracted/java/cacerts` is written anew at each start.
   - On 0.1.8 a whole series changes nothing else.
   - On 0.1.7 a whole series also adds eight files: `/etc/systemd/system.control/user-0.slice.d/50-{CPUWeight,IOWeight,MemoryLow,MemoryMin}.conf`
     and the same four under `user@0.service.d`. These are the drop-ins that `systemctl set-property` writes. Their hashes are the same as those of the
     VM's user (uid 1000), the weights of an active user. The login screen's user (uid 966) has other slice weights and the same
     service ones ([etc-system-control.txt](etc-system-control.txt), the lines of all six file lists). `uresourced` writes such
     drop-ins for a user with an active session. It is installed and enabled in both images: 0.5.4 in 0.1.7, 0.5.6 in 0.1.8. So a
     session of root most likely existed at some point of the 0.1.7 series. Its origin was not searched for on 0.1.7: the journal
     search was added only for the 0.1.8 run. On 0.1.8 that search found no session of root, and these files did not appear. The
     files only give root's slice the weights of an active user.

A review of these records (three reviewers, each followed by an agent that tried to refute its findings) confirmed 15 of 17
findings, and all are handled above ([review.md](review.md)).

## Not shown

- The cases that step 1 of the hand-off leaves to the VM and `provoke_restarts.py` does not have: S1 at its three moments
  (a closed terminal), S3 with a pretended update at 04:00 and the network early, S4 with a failed `tgos attest`. None was run.
- Part of section 5's list of what to compare before and after: `rpm-ostree status` (the same deployments, nothing staged),
  `rpm-ostree kargs` and `/tmp/tgos-physical-*`. `provoke_restarts.py` does not print them. On 0.1.7 `/var/lib/tgos` held no
  file, so its hash (`e3b0c442…`, the hash of nothing) compared nothing there.
- Whether a start that logs in by itself (autologin) honours `/run/nologin`. The VM shows the login screen.
- The safety review with the VM (hand-off step 4). Until it is done, `REHEARSED` stays `False` and the program refuses a real PC.
- Anything on a real PC (E-070).
