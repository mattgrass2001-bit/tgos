# Why a start waited for `/dev/zram0` (E-590, KI-232)

**The compressed memory was never the fault. Those starts belonged to updates whose files did not all have fs-verity yet, and that is [KI-254](../verity-mark/README.md), fixed in 0.1.9.**
`/dev/zram0` was only the name on the screen: `systemd-udevd`, which reports every new device to systemd, could not be started, and systemd waited for the report. Level: VIRTUAL, with
two steps read in the source. No released version was affected, because the fault came with [D-115](../../../docs/decisions.md#d-115) on `dev` and went before 0.1.9.

## What was known

| When | Build | What |
|---|---|---|
| 2026-12-22, 09:37 UTC (E-413) | `dev-g0349400` | The first start of an update waited for `dev-zram0.device`, 14 min 50 s when the lab gave up ([output](../../edge-cases-1.0/vm/the-worst-possible-tuesday-1.txt)). The lab's limit for a device is 15 minutes; a PC's is 90 s |
| 2026-12-22, 10:18 UTC | `dev-g0c2a0a4` | The same, at the first start of an update after the case "a month without the internet" ([extract](second-sighting.txt)). It was found on 2026-12-23, in the logs of the 76 lab runs of those two days, and had not been recorded |
| 2026-12-22 (E-421) | `dev-gfec1ff4` | 764 starts, none waited. All were starts of one version that had started before |

So it was not a matter of one start in several hundred. Both were the first start of an update that was loaded while `tgos-verity-migrate` went through the files, on builds from before
[D-214](../../../docs/decisions.md#d-214).

## The chain

1. `tgos-verity-migrate` gives the files of a new PC fs-verity, from two minutes after a start on. In those builds it went through ostree's objects by name, and a name is a hash, so
   which files are done at a given moment is a matter of chance. A restart stops it.
2. An update that is loaded meanwhile gets an image with fs-verity, and the initramfs then required fs-verity for every file. A file without it cannot be opened: "Input/output error".
3. `libblkid.so.1` is such a file, and in these builds its name, `ed24...`, comes late. `libmount.so.1` needs it (`readelf -d`), and systemd loads `libmount` when it needs it. When that
   fails, systemd 262.2 answers "Operation not supported" (`dlopen_verbose()` in `src/basic/dlfcn-util.c`, called from `src/shared/mount-util.c`; read, not traced).
4. `systemd-udevd.service` has `PrivateMounts=yes` and `ProtectHostname=yes`, for which systemd sets up mounts. Seen on the console, five times in a row, then systemd gives up:
   `systemd-udevd.service: Failed to set up mount namespacing: /proc/sys/kernel/domainname: Operation not supported`.
5. `zram-generator` has already made the unit for the compressed memory, and it waits for `dev-zram0.device`. Nobody reports the device, although it
   is there.

## Shown in VMs

The case `an-update-during-the-first-walk` repeats what happened, on the build of E-413. Nothing is made by hand but the moment: a PC right after its installation starts, two minutes later
the walk begins, and the lab holds it (`SIGSTOP`) at a chosen place, as a slower disk would. An update is loaded, and the PC restarts. Two machines, six rounds each, with the same
result in every round ([1](first-walk-1.txt), [2](first-walk-2.txt)):

| The walk was held at | First file without | What the update's first start did, on both machines |
|---|---|---|
| 40 % | `6682...`, `6681...` | No wait. A login after 193 to 195 s, where a start that is well needs less than 40. That is as in KI-254: the update fails, the PC restarts by itself, and after a few starts the version before runs. Which version ran was not recorded in this case; below, in the same state, it was the version before |
| 60 % | `9934...`, `9935...` | The same |
| 72 % | `b792...`, `b799...` | Neither a login nor an emergency shell in 200 s, and no wait is named: more services fail, and systemd says nothing more |
| **75 %** | `bf8e...`, `bf9a...` | **Waits for `/dev/zram0`**, still after 60 s when the watch ended. `systemd-udevd` does not start |
| **76 %** | `c225...`, `c217...` | **The same** |
| **90 %** | `e5fd...`, `e608...` | **The same**, and it waits for the serial console `ttyS0` too |

The 90 % round was a test of step 3. In the first version of the case the rules of udev were taken for the cause (`99-systemd.rules`, `c5f1...`), and with that no wait was expected at 90 %. The
name of `libblkid` said the opposite, before the outputs of these two machines were read.

The case `a-start-whose-files-have-no-fs-verity-yet` puts the files into a chosen state and marks the update as an update from before D-214 behaved: fs-verity is required, whatever the files have.
Twelve states on the same build, with no walk beside them ([output](places.txt)). All 172,252 files have fs-verity but for those named:

| Files without fs-verity | Waited for `/dev/zram0` | How the start went on |
|---|---|---|
| names from `c0` on (43,004) | **82 s and more** | neither a login nor an emergency shell in 331 s |
| names from `c0` on, but `99-systemd.rules` has it | **82 s and more** | the same |
| names from `d0` on (32,267) | **81 s and more** | the same |
| names from `e0` on (21,518) | **80 s and more**, and for `ttyS0` | the same |
| only `99-systemd.rules` | **90 s**, and 88 s for `ttyS0` | emergency mode after 109 s. `systemd-udevd` runs here, but without this file it does not tell systemd of the devices |
| only `libblkid.so.1` | no | emergency mode after 24 s. `systemd-udevd` cannot be started here either |
| names from `b8` on (48,219) | no | neither a login nor an emergency shell in 331 s: the start stops before that point |
| names from `b0` on (53,606) | no | kernel panic: PID 1 cannot load `libgcc_s` |
| names from `80` on (86,289) | no | a login after 166 s, of the version before |
| names from `f0` on (10,722) | no | a login after 199 s, of the version before |
| names from `fe` on (1,319) | no | the login after 35 s |
| none | no | the login after 33 s |

"And more", because a start says nothing more after that moment, and systemd gives a device 90 s.

Two of the twelve did not go as we had predicted from steps 2 to 5: a wait was expected with only `libblkid` missing, and from `b8` on. So `libblkid` alone keeps `systemd-udevd` from starting, but it does
not alone make a PC wait. EMERGENCY

## With the fix

Since D-214 a start requires fs-verity only when the deployment has the mark that a whole walk leaves. On the developer build `dev-gf0f295d` (version 0.1.10) five starts in the same
states ended at the login 37 to 39 s after the restart, with compressed memory where it was looked at, and none waited:

- the walk stopped at `c0`, 43,449 of 173,528 files without fs-verity; and all files with it but `99-systemd.rules` ([output](fixed-stopped-walk.txt));
- the walk held at 75 %, 40 % and 72 % ([output](fixed-first-walk.txt)). This build goes through the files by inode (D-238), so other files are missing at the same share.

Nothing was changed in the image for KI-232. The settings of the compressed memory are as they were.

## Not shown

- That the two starts of 2026-12-22 themselves went this way. They left only the end of the console, the line about `/dev/zram0`. What fits: both were the first start of an update that
  was loaded during the walk; only `dev-zram0.device` is named, as at 75 % and 76 %; and by the times of the lab's lines the walk had had four and a half minutes, in two parts, while a
  whole walk took 256 and 275 s on the machines of 2026-12-23 (a straight line through the five shares; nothing else ran beside it there).
- A real PC. This was seen only in VMs.
- KI-23, a hang at the boot splash while 0.1.8 was made. It is older than D-115, so it is something else.
- Whether a device can be missed in another way. In systemd's source `systemd-udevd` seems to lose an event when a worker is told to end before it has read it (`on_worker_exit()`). That was
  read only, and no start showed it.

## Two runs that count for nothing

The cases needed two repairs before they showed what they are for, and their outputs from before are not kept. In the first run every file had fs-verity already when the case began, a login prompt was never
recognised, and a wait of a few seconds counted as one. In the second the case asked `systemctl` to stop three units, one of which the older build does not have; systemd 262's `systemctl` then
stops none, and the PC's own walk went on beside the case. The rounds of `an-update-during-the-first-walk` are not touched by that: the walk was held by its own command there.

## Files

- `first-walk-1.txt`, `first-walk-2.txt`: `an-update-during-the-first-walk` on `dev-g0349400`, run 51308994442, commit `7ee388b5`. The lines marked FAILED are the fault that this case is for.
- `places.txt`: `a-start-whose-files-have-no-fs-verity-yet` on the same build, run 51327311230, commit `4f128c4d`. FAILED marks the two states that were predicted wrongly.
- `fixed-stopped-walk.txt`, `fixed-first-walk.txt`: the same machine run on `dev-gf0f295d`.
- `second-sighting.txt`: from the log of run 51025491686, job "clock"; colours taken out, the lines of other cases left out.
- The cases are in `lab/edge-cases.py` (search for KI-232), their tests in `tests/test_edge_cases_lab.py`.
