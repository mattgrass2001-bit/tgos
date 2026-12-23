# Why a start waited for `/dev/zram0` (E-590, KI-232)

Twice in the lab the first start of an update stood still, and the last line on the screen named `/dev/zram0`, the device of the compressed memory. **The compressed memory was not the
fault. The same wait comes when an update starts before all system files have fs-verity**, the kernel's check that a file is unchanged. Then `systemd-udevd`, the program that tells systemd of
every device, cannot be started, and systemd waits for a device that nobody reports. That is one of the faces of [KI-254](../verity-mark/README.md), which 0.1.9 fixed. No released
version was affected: the fault came with [D-115](../../../docs/decisions.md#d-115) on `dev` and went before 0.1.9. The two starts probably went this way, but they left too little to prove it.

Level: VIRTUAL. What was read in the source instead of seen is marked **(read)**, and what follows from other facts is marked **(inferred)**.

## What was known

| When | Build | What |
|---|---|---|
| 2026-12-22, 09:37 UTC (E-413) | `dev-g0349400` | The first start of an update waited for `dev-zram0.device`, for 14 min 50 s when the lab ended the case ([output](../../edge-cases-1.0/vm/the-worst-possible-tuesday-1.txt)). The lab's limit for a device was 15 minutes there; a PC's is 90 s |
| 2026-12-22, 10:18 UTC | `dev-g0c2a0a4` | The same, for 14 min 44 s, at the end of the case "a month without the internet" ([extract](second-sighting.txt)). It had not been recorded, and was found on 2026-12-23 in the logs of the 76 lab runs of 2026-12-22, 08:53 to 16:52 UTC ([list](lab-runs-2026-12-22.txt)). No other of these logs names a device that was waited for |
| 2026-12-22 (E-421) | `dev-gfec1ff4` | 764 starts of one version that had started before: none waited |

KI-232 said until then that about one start in several hundred waits. That was wrong: starts of a version that has started before never waited. Both that did were the first start of an update, and by
the times in the logs both updates were loaded while `tgos-verity-migrate` went through the files **(inferred)**, on builds from before [D-214](../../../docs/decisions.md#d-214).

## The chain

1. On a new PC the files have no fs-verity. From two minutes after a start `tgos-verity-migrate` gives it to them, one after the other; below this is called the walk. In those builds the walk went by the
   files' names in ostree's store. The names are hashes, so the order is the same on every PC, but it has nothing to do with what a file is for: an important library can come near the end. A
   restart stops the walk.
2. An update that was loaded meanwhile then required fs-verity for every file. A file without it cannot be opened: "Input/output error".
3. `libblkid.so.1` is such a file. Its name begins with `ed24` in this build, so it comes late. `libmount.so.1` needs it, and systemd loads `libmount` to look at mounts and to change them. Seen at the end of such starts,
   when the PC restarts: `systemd-shutdown[1]: Shared library 'libmount.so.1' is not available: libblkid.so.1: cannot open shared object file: Input/output error`. Where systemd cannot load it, it
   answers "Operation not supported" **(read** in systemd 262.2: `dlopen_verbose()` in `src/basic/dlfcn-util.c`, reached from `src/core/namespace.c` through `src/shared/mount-util.c` and `libmount-util.c`**)**.
4. `systemd-udevd.service` gets its own view of the file system (`PrivateMounts=yes`, `ProtectHostname=yes`), and for that systemd needs `libmount`. Seen on the console, four times in a row, then systemd gives up:
   `systemd-udevd.service: Failed to set up mount namespacing: /proc/sys/kernel/domainname: Operation not supported`. That a missing `libblkid` alone keeps `systemd-udevd` from starting was seen
   too ([below](#shown-in-vms-which-files-matter)).
5. `zram-generator` has already made the unit for the compressed memory, and that waits for `dev-zram0.device`. Nobody reports the device, which the kernel should have made by then **(inferred)**.
   Seen after 90 s: `Timed out waiting for device dev-zram0.device - /dev/zram0`.
6. Such a start does not come to a login. `systemd-pcrextend`, which measures each phase of a protected start into the TPM, has no fs-verity either (`f265...`). Seen after the wait:
   `systemd-pcrphase.service: Failed to execute /usr/lib/systemd/systemd-pcrextend: Input/output error`, or the same of `systemd-pcrphase-sysinit.service`. Both units ask for a restart of the PC
   when they fail (`FailureAction=reboot-force`, **read** in the image), and the console says so: `Forcibly rebooting: unit systemd-pc…e.service failed, proceeding in 5s`. GRUB counts the starts, and
   after four of them it starts the version before ([D-112](../../../docs/decisions.md#d-112)). In the VMs that took eight to nine minutes. The update is then listed as failed, as in KI-254
   **(inferred)**.

## Shown in VMs: an update during the walk

The case `an-update-during-the-first-walk` repeats what happened, on the build of E-413. Only the moment is chosen by hand. A newly installed PC starts, and two minutes later the walk begins. When
the chosen share of the files has fs-verity, the lab stops the walk (`SIGSTOP`), an update is loaded, and the PC restarts. Two machines, six rounds each, with the same result on both
([1](first-walk-1.txt), [2](first-walk-2.txt)):

| The walk was held at | First file without | The first 200 s after the restart, on both machines |
|---|---|---|
| 40 % | `6682...`, `6681...` | No wait. A login after 193 to 195 s, where a start that is well needs about 40. That is as in KI-254: the update fails, the PC restarts by itself, and after a few starts the version before runs **(inferred**; the case did not ask which version it was**)** |
| 60 % | `9934...`, `9935...` | The same |
| 72 % | `b792...`, `b799...` | Neither a login nor an emergency shell, and no wait is named |
| **75 %** | `bf8e...`, `bf9a...` | **It waits for `/dev/zram0`.** `systemd-udevd` does not start |
| **76 %** | `c225...`, `c217...` | **The same** |
| **90 %** | `e5fd...`, `e608...` | **The same**, and it waits for the serial console `ttyS0` too |

The outputs say "59 s" to "61 s" for these waits. That is not how long the start waited, but where the lab stopped watching: by then the PC had waited 90 s, had restarted by itself, and
waited again **(inferred** from the later runs, step 6**)**.

The first version of the case took udev's rules (`99-systemd.rules`, `c5f1...`) for the cause. It expected a wait at 72 % and none at 90 %, and both were wrong on both machines. `libblkid`
explains the 90 %.

## Shown in VMs: which files matter

The case `a-start-whose-files-have-no-fs-verity-yet` puts the files into a chosen state and then sets the update's mark by hand, so that its start requires fs-verity although files lack it, as every such
update did before D-214. Nine states on the same build ([output](places.txt)). All 172,252 files have fs-verity but for those named:

| Files without fs-verity | Waited for `/dev/zram0` | How it went on |
|---|---|---|
| names from `c0` on (43,004) | **90 s** at each start | the version before, at the fifth start, after 512 s |
| the same, but `99-systemd.rules` has it | **90 s** | the same, after 511 s |
| names from `d0` on (32,267) | **90 s** | the same, after 496 s |
| names from `e0` on (21,518) | **90 s**, and for `ttyS0` | the same, after 498 s |
| names from `b8` on (48,219) | no wait is named | the same, after 511 s. Each start restarts the PC after 101 s, as at `c0`, so it probably waits too **(inferred)** |
| names from `80` on (86,289) | no | the version before, at the fifth start, after 167 s. Here each start ends early: `Failed to execute /sbin/init, giving up: Input/output error` |
| names from `f0` on (10,722) | no | the same, after 199 s |
| names from `b0` on (53,606) | no | kernel panic: PID 1 cannot load `libgcc_s`. The watch ended there |
| names from `fe` on (1,319) | no | not the same each time: a login at the first start in two runs (after [35 s](earlier-run-1.txt) in one of them), and in two others neither a login nor an emergency shell in 720 s ([1](last-place.txt), [2](last-place-2.txt)) |

And with single files taken away ([output](single-files.txt)):

| The only files without fs-verity | Waited for `/dev/zram0` | How it went on |
|---|---|---|
| `libblkid.so.1` and `emergency.service` | **89 s**, and for `ttyS0` | neither a login nor an emergency shell in 720 s, and no restart |
| `99-systemd.rules` | **89 s**, and for `ttyS0` | emergency mode after 113 s. `systemd-udevd` starts, but without this file it does not tell systemd of the devices **(both inferred)** |
| `libblkid.so.1` | no | emergency mode after 28 s |
| `systemd-pcrextend` | no | the version before, at the fifth start, after 223 s |
| none | no | the update's login after 42 s |

So a missing `libblkid` keeps `systemd-udevd` from starting, but it does not alone make a PC wait: the start goes into emergency mode at once, because nothing can be mounted **(inferred)**. When
`emergency.service` (`ec42...`) cannot be read either, there is no emergency mode to go into **(inferred)**, and the start goes on to wait for the devices. With names from `c0`, `d0` or `e0` on, both
are missing. After the wait those starts reach rescue mode (seen at `c0` and `d0`), and then the PC restarts (step 6).

We did not know that at first. The first version of this case expected a wait with `libblkid` alone and from `b8` on, and was wrong in both ([twelve states](earlier-run-1.txt)). The reason above was
then written down as a prediction (commit `f64d7471`) before the state with both files was tried, and so was the reason for the restarts (`4ecb4dd1`). Both came true
([four states](earlier-run-2.txt), and the tables).

Of the fourteen states in the tables thirteen went on as the case expected. The fourteenth is `fe`. There the case ended with an error, because the PC came to its login but `rpm-ostree` could not
answer. Started twice more, each time on a new machine, the same state came to no login: `systemd-nsresourced`, `systemd-oomd` and `systemd-resolved` were started again and again. Why it differs was not
looked into, for no start waited for `/dev/zram0` there, and the case leaves this state out now.

## With the fix

Since D-214 a start requires fs-verity only when the update has the mark that a whole walk leaves. On the developer build `dev-g825197a` (version 0.1.10) six updates were started with files that had no
fs-verity. All six came to their own login after 34 or 35 s, with no long wait:

- names from `c0` on (43,450 files), only `99-systemd.rules`, and only `libblkid.so.1` and `emergency.service`: the three states that made the old build wait
  ([output](fixed-stopped-walk.txt)). The compressed memory was there each time;
- the walk held at 75 %, 40 % and 72 % ([output](fixed-first-walk.txt)). This build goes through the files in the order of their inodes (D-238), so other files are missing at the same share: 48,164 to
  108,293 of them, but none of the five that the output names.

Nothing was changed in the image for KI-232. The settings of the compressed memory are as they were.

## Not shown

- That the two starts of 2026-12-22 themselves went this way. They left only the end of the console, the line about `/dev/zram0`. Both were the first start of an update that was loaded during the walk, and
  only `dev-zram0.device` is named, as at 75 % and 76 %. But by the times in the logs the walk had had about four and a half minutes, and on the machines of 2026-12-23 a whole walk
  took about four. So it fits only if the walk was slower on 2026-12-22, and that was not measured.
- A real PC. This was seen only in VMs.
- KI-23, a hang at the boot splash while 0.1.8 was made. It is older than D-115, so it is something else.
- Whether a device can be missed in another way. In systemd's source `systemd-udevd` seems to lose an event when a worker is told to end before it has read it (`on_worker_exit()`) **(read)**. No start showed it.

## What counts for nothing

- The whole first run (commits `c7358544` and `40758be7`): every file had fs-verity already when the case began, a login prompt was never recognised, and a wait of a few seconds counted as one.
- In the second run (`7ee388b5`) only the case with the chosen states: it asked `systemctl` to stop three units at once, one of which the older build does not have. systemd 262's `systemctl` then stops none, and
  the PC's own walk went on beside the case. The other outputs of that run are `first-walk-1.txt` and `first-walk-2.txt`; there the walk was held by a command of its own.

These outputs are not kept.

## Files

- `first-walk-1.txt`, `first-walk-2.txt`: `an-update-during-the-first-walk` on `dev-g0349400`, run 51308994442, commit `7ee388b5`.
- `places.txt`, `single-files.txt`: the chosen states on the same build, run 51372862704, commit `4ecb4dd1`. The last state in `places.txt`, `fe`, ended early (above).
- `earlier-run-1.txt` and `earlier-run-2.txt`: twelve and four of these states in two runs before, 51327311230 (`4f128c4d`) and 51352129432 (`7db21049`). The first watched each state for 330 s only and did not
  see that the PC restarts by itself.
- `last-place.txt`, `last-place-2.txt`: the state `fe` again, runs 51398098480 (`a7f0fe8a`) and 51400401091 (`6a4e4463`).
- `fixed-stopped-walk.txt`, `fixed-first-walk.txt`: on `dev-g825197a`, run 51356665833, commit `942595d8`.
- `second-sighting.txt`: from the log of run 51025491686, job "clock", whose first lines name the build `dev-g0c2a0a4`. Colours are taken out, and the lines of other cases are left out.
- `lab-runs-2026-12-22.txt`: the runs that were searched.
- The cases are in `lab/edge-cases.py` (search for KI-232), their tests in `tests/test_edge_cases_lab.py`.

A line that begins with `+++ FAILED` is a failed check of the lab; in `first-walk-1.txt` and `first-walk-2.txt` that is the fault that the case is for, in `places.txt` and
the two files `last-place` it is the state `fe`, and in `earlier-run-1.txt` it is the two wrong expectations. `FAILED` alone on a line is systemd's, for a service.
The outputs call the old build `0.1.8`, because developer builds before 0.1.9 still had that number. The released 0.1.8 does not have the fault.
