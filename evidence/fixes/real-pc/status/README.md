# The status check of the start, and a certificate warning (for 0.1.8, 2026-12-11)

The first real PC showed both faults ([its journal](real-pc.txt), PHYSICAL, E-064). **Everything about the repair is VIRTUAL:** one lab VM with the image of 0.1.7, Secure Boot, a software
TPM, an IOMMU, Protected Gaming Mode and the boot splash switched on as on the real PC. Only the first start of 0.1.8 on the real PC can show it there.

## 1. The check of the start no longer comes too early

**The fault.** PM-2 fails as long as a process from before the capability drop is alive, and the boot splash (`plymouthd`) is one until it ends. TGOS's check waited for the units that end
the splash. On the real PC the process itself ended 0.19 s after them, so the snapshot said `not_met` and stayed on the dashboard.

**The cause.** plymouthd closes its connections, and with that both units are over. Then it exits while the graphics card is still open ([strace.txt](strace.txt)), and the kernel closes the
card during the end of the process. That took 0.19 s on the real PC and takes 0.01 to 0.1 s in the VM.

**Now** the helper waits for the processes themselves: those that `tgos-protected-hardening` recorded at the drop, until PM-2's own scan no longer counts them. It waits only during the
start, 15 s at most, and says so in the journal. PM-2 is unchanged: a process that stays makes it fail, as before.

| Start | Helper | Splash process | Result |
|---|---|---|---|
| [1](1-old-normal.txt) | 0.1.7 | ends normally | `met_on_virtual_tpm`. That is why no VM had shown the fault. (A slow start: the lab's disk was busy) |
| [2](2-old-slow.txt) | 0.1.7 | ends 1 s late | **`not_met`**, PM-2 names `plymouthd`, the dashboard says NOT MET: the fault of the real PC |
| [3](3-new-slow.txt) | new | ends 1 s late | **`met_on_virtual_tpm`**, "waited 0.99 s for the end of ... plymouthd". The login screen does not wait |
| [4](4-new-stays.txt) | new | a process stays, and a zombie | `not_met`, "waited 15.02 s ... gave up". The login screen came after 6 s, `multi-user.target` after 21 s |
| [5](5-new-normal.txt) | new | ends normally | `met_on_virtual_tpm`, nothing to wait for |
| [6](6-new-late.txt) | new | ends 1 s late, in a start that takes 5 minutes | `met_on_virtual_tpm`, it still waits: systemd is still starting the system (a slow disk, or a passphrase typed late) |
| [8](8-new-general.txt) | new | General mode | nothing is dropped, recorded or waited for; `not_met`, as always in this mode |

More starts with the new helper, all `met_on_virtual_tpm`:

- [9-series.txt](9-series.txt): 12 in a row, every second one with the late splash.
- [10-restarts.txt](10-restarts.txt): 42 with the splash as it is: 15 without a limit, 15 with the processor time of one core, 10 with 150 and 2 with 40 disk operations per second. The
  splash was always gone before the helper looked. The last line of the file is the second start of section 4.

How the splash was made late: strace holds the real plymouthd for 1 s at its last system call, so the units are over and the process is not, as on the real PC. The new files lay over the
installed ones for `tgos-status.service` only (a bind mount). The unit was 0.1.7's: only its comments changed ([unit-verify.txt](unit-verify.txt)).

**A zombie** (a process that has ended and that its parent has not collected yet) still lists its capabilities in `/proc`, and PM-2 counts it. So the helper waits until it is gone, too.

## 2. No certificate warning

**The fault.** The real PC's firmware trusts a vendor certificate whose serial number is not positive. The cryptography library warned about it on the screen and in the journal at every
check, and says that a future release will raise an exception.

| Where TGOS reads firmware certificates | Before | Now |
|---|---|---|
| the list of trusted certificates (`db`) | it collected their names, which nobody used | it does not read them. Only a certificate that verified something counts, as before |
| such a certificate, shim's own, and enrolled keys: they decide SB-2, SB-3 and K-1 | the warning | no warning (only this one is silenced, only here). If the library refuses the certificate, the checks fail |

Found on the way: a certificate that loads, but whose key or name the library cannot read, ended the whole check without a verdict. Now SB-2, SB-3 or K-1 fail and say why.

[7-screen.txt](7-screen.txt): `sudo tgos status` in a VM whose firmware also trusts a test certificate with the serial number 0. With 0.1.7's file the warning comes, with the new one it
does not, and all 22 checks say the same.

## 3. Tests

- 14 new tests; with the code of 0.1.7 all 14 fail ([tests-fail-on-old.txt](tests-fail-on-old.txt)). The tests of the wait use real processes and PM-2's real scan.
- 36 single changes to the new code: a test notices each of them ([mutations.txt](mutations.txt)).
- The whole suite with the work of the other sections of 0.1.8 in the same tree: [unit-tests.txt](unit-tests.txt).

## 4. Two starts that did not come up

Two of about 80 starts of this VM went wrong before the splash had ended, so before TGOS's status check runs at all: this change had no part in it. Both times other work kept the lab, above
all its hard disk, very busy.

| Start | Seen | Known |
|---|---|---|
| 08:27 UTC | the splash turned for 20 minutes, without network, disk reads or a journal on the disk | The cause is **unknown**. After a reset the same disk started normally, and it did not happen again in about 70 later starts. There is no record but this text |
| 10:29 UTC | [emergency mode](emergency.png): the root account is locked, "Press Enter to continue" (that worked) | [the journal](11-emergency.txt): systemd gives `/boot` 45 s to appear. udev, which has to find it, starts only after `tgos-protected-hardening`, and that ended 35 s after the jobs began (normally it takes 0.25 s) |

So on a very slow disk a protected start has less time in reserve than one in General mode. Here udev alone also needed more than its own limit of 45 s, so General mode might have failed as well.

## 5. Not shown, and open

- The real PC, and a disk that is really encrypted (start 6 imitates a late passphrase by a pause of 200 s).
- A process that was not recorded at the drop, such as a later child of a recorded one, is counted by PM-2 but not waited for. None was seen.
- `tgos status` and `tgos attest` started by hand do not wait.

The tools are in [tools](tools): `vm-boots.sh` (the VM, its units and the starts 1 to 6), `general.sh`, `screen.sh`, `series.sh`, `restarts.sh`, `serial-zero.py` and `mutate.py`. They expect
to lie in `/srv/tgos-lab/work/status/vm` in the lab, with the two changed files in `../new` and Fedora's strace in `../strace-bin`.
