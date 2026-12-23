# The update that was gone after a restart (KI-284)

VIRTUAL, on the developer build of 0.1.10 (`9fc421af`, tag `g9fc421a`), 2026-12-23. Seen in three starts of lab VMs. The cause is a flaw of the kernel that a killed program sets off; the
program is repaired in 0.1.10, the kernel is not.

## What was seen

A lab VM on a GitHub machine had just been installed. It loaded its first update while `tgos-verity-migrate` went through the files of the system (the work that every PC does once,
two minutes after the first start), and was restarted as a person restarts a PC. It came up in the version it had before, which was the only one in the boot menu
([output](the-start-that-lost-it.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51228708127)). In that output "start -2" is the start that loaded the update:

- the walk through the files began at 121 s, the update was loaded at 183 s, and the restart came right after that;
- the journal of that start ends at 183 s, without a line of the shutdown;
- the next start was up about 75 seconds after the order to restart. In the second repeat below it took 45 to 47 seconds until the next start had passed its check: 9 or 10 until the kernel ended the old
  start, the rest for the firmware and the next start.

ostree writes a loaded update into the boot menu during the shutdown, and that did not happen. The console of that moment was not kept, so this start itself does not say why. The third
repeat below does.

## The cause

`tgos-verity-migrate` switches fs-verity on for each file of the repository, about 170,000 of them, once on every PC. At a restart systemd ended it with SIGTERM, which killed it in the
middle of a file. The kernel then has to undo the half-done file, and on btrfs that can need room in the metadata which has to be made first. It waits for that room only in a program that
is not being killed. In one that is, it gives up with "interrupted" (`-EINTR`), takes that for an error of the file system, and makes the whole file system read-only:

```
BTRFS: error (device vda3) in rollback_verity:467: errno=-4 unknown (failed to drop verity items in rollback 608510)
BTRFS info (device vda3 state E): forced readonly
BTRFS error (device vda3 state E): failed to rollback verity items: -EINTR
fs-verity (vda3, inode 608510): btrfs_end_enable_verity() failed with err -4
```

From then on nothing is written: not the journal, not what other programs had just saved, and not the update's entry in the boot menu. The file system itself stays whole, and the next start
mounts it as it was a few seconds before. In the source of Linux 7.3.9 the way is `rollback_verity` and `drop_verity_items` in `fs/btrfs/verity.c`, and `wait_reserve_ticket` in `fs/btrfs/space-info.c`,
which waits `TASK_KILLABLE`. 7.3.6, the kernel of 0.1.8 and 0.1.9, and 7.3.10 have the same lines, and so has the development version of 2026-12-23. The program came with 0.1.9 ([D-115](../../../../docs/decisions.md#d-115)).

A kernel from kernel.org without any patch does the same (VIRTUAL): in a small VM with Linux 7.3.9 a program that is killed again and again while it switches fs-verity on made the file system read-only in 10 of 17 rounds of at
most a minute. With a trial patch it did so in none of 13 ([results](../../../../docs/upstream/patches/btrfs-verity-2026-12-23/results.txt), [draft of the report](../../../../docs/upstream/btrfs-verity-rollback-killed.md), not sent).

**The repair (VIRTUAL in a small VM, UNIT for the whole program):** the program ends only between two files. SIGTERM sets a mark, the walk stops after the file it is at, and the next start does
the rest. ostree's `post-copy`, which does the same work for what is left, does not hear the signal. systemd waits up to 15 minutes; the base's own limit is 15 seconds. A `post-copy` that has to do every file took
7.6 minutes in a VM (E-231).

In the small VM a program that is stopped at random moments works on a btrfs with little room for metadata, while three others make and remove files:

| What was stopped | Signal | Stopped | Read-only afterwards |
|---|---|---|---|
| The walk as it was in 0.1.9 ([output](stopped-walk-vm/before.txt)) | SIGTERM | 147 | **38** |
| The repaired walk ([output](stopped-walk-vm/after.txt)) | SIGTERM | 97 | 0 |
| The repaired walk ([script](stopped-walk-vm/four-kinds.py), [output](stopped-walk-vm/four-kinds.txt), a second review's run, all kinds in turn on one file system) | SIGTERM | 28, 26 of them inside the kernel's call | 0 |
| The same | SIGKILL | 28, all inside the call | **7** |
| A stand-in for ostree that loads an update: write a file, switch fs-verity on, give it its name | SIGTERM | 28, 14 of them inside the call | **9** |

The run of the last three rows was ended after 112 of its rounds, because the disk of the machine was full. How often this happens there says nothing about a PC: the small VM is made to have no room.

Two reviews tried to break the repair. They found no way in which the program harms the file system without SIGKILL: with the base's own systemd in a container a restart waited for a file that took 20 seconds and for a
`post-copy` of 25, and only then ostree wrote the update into the boot menu. A third way was looked at: `systemd-oomd`, which ends programs when memory is short, ended the program with SIGKILL in a VM whose limit was lowered to 15 %; at the base's own limit of 80 % it did nothing, although the
VM had no memory left. The unit asks it to choose another program now. Their smaller points are worked in (24 faults put into the program and its unit on purpose are all noticed by the tests).

## The attempts to see it again

The case `an-ordinary-restart-right-after-the-first-update` in `lab/edge-cases.py` goes back to the state right after the installation for each round, loads the update during the walk
and restarts the VM. The kernel sends everything to the console, and the VM is stopped where the watchdog would reset it, so that a crash can be read.

| Attempt | Rounds | Result |
|---|---|---|
| [First repeat](first-repeat-rounds.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51239402532) | 14 | The update ran after each restart, a file written before it was there, and the shutdown's journal was whole. The old start ended 9 or 10 s after the order to restart. The restarts came later in the walk than the one above: 256 to 280 s after its beginning, twice after its end |
| [Second repeat](second-repeat-rounds.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51243599110) | 32, with two restarts each | The update ran after all 64 restarts, the file was there, and the journal of each start ended with its last line, "Journal stopped". The first restart came during the walk, about four minutes after its beginning, and the old start ended 9 or 10 s after the order. The second one came within seconds of the beginning of the walk in the update's own first start, which ended after 3 s |
| [Third repeat](third-repeat-rounds.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51266004995) | 32, with two restarts each | **The update was gone after 2 of the 64 restarts**, both times after the first one, which ends the walk. The file that was written right before the restart was gone too. In round 9 the restart came 4 s after the update was loaded, and the kernel ended the old start after 3 s; its first message is not in the record. In round 18, 1 s after, `post-copy` was at work and the shutdown took 66 s. In every other round the first restart came early in the walk. GitHub ended the job at its limit of six hours, in round 33 |
| [Fourth repeat](fourth-repeat-rounds.txt), **with the repair**, on four machines, [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51339403712) | 88, with two restarts each | **The update ran after all 176 restarts**, the file was there, and no journal was cut off. At each of the 88 first restarts the program was at work: 60 times among the files, 28 times in ostree's `post-copy`. The old start ended 7 to 19 s after the order, 9 in the middle |
| A small VM with the same kernel, without KVM ([script](small-vm/init.py), [start](small-vm/run.py), [counts](small-vm/counts.txt)) | 1,072 | fs-verity is switched on for files on btrfs while others are written, the programs are killed, and the file system is taken away and mounted again. No crash, no hang, no error of btrfs |

On the repaired build two more cases ran on another machine, both passed ([run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51339403712)). In [the first](repaired-build/an-update-while-the-files-get-fs-verity.txt) the service was
stopped while an update was being loaded: it ended between two files ("stopped early: the PC shuts down, or the service was stopped, the next start does the rest"), the update ran after the restart, and the next start did the rest. At that moment the walk was among files that had fs-verity
already, so this does not show a stop inside the kernel's call; the small VM does. In [the second](repaired-build/others-while-the-files-get-fs-verity.txt) the walk gave 173,458 files fs-verity in 427 s, and a login in that time took 0.19 s in the middle and 2.0 s at worst.

How much the fourth repeat says: at the rate of the third one (2 of 32 first restarts) 88 rounds would all pass by chance once in about 300 times, at the rate of the three repeats together (2 of 78) once in ten times. The small VM, which shows the fault within
minutes without the repair, stays the main proof.

The rounds of the first two repeats stand as "FAILED" in their output, because the case counted two lines of the journal that stand there twice ("4 of 2", "3 of 1"). The count is corrected.

About 14 other VMs of the same day took their first update with the timing of the start above, and all kept it.

## What it means for a PC

The PC starts the version that it had, without what was written in the last seconds before the restart. The daily update loads the new version again by itself. It can happen with 0.1.9 on
a file system with btrfs, which is what the installer makes: when the PC is restarted or shut down while the walk runs. That is once on a PC, two minutes into the first start with 0.1.9 or later; on the
development PC the walk took 35 s (E-492, PHYSICAL). It was not seen on a real PC.

## What is left (KI-285)

**ostree switches fs-verity on for every new file of an update too, while it loads it, and can be killed there.** Since 0.1.9 the repository asks for that ([D-115](../../../../docs/decisions.md#d-115)). The base's own
`bootc`, which loaded a container image into such a repository in a small VM with the base's kernel and systemd, was stopped 57 times with `systemctl stop` while it worked: **once the file system was read-only** ([output](real-bootc/console.txt), [the unit](real-bootc/units/pull.service), [what it did](real-bootc/part-pull.py);
VIRTUAL, with little room for metadata made on purpose). SIGTERM kills `bootc` at once; what `rpm-ostreed` does was not tried. The stand-in for ostree above did it in 9 of 28 stops, because it does nothing but write files. So a restart, or
Ctrl+C, while an update is being loaded can do the same harm. It was never seen on a whole PC, neither in a VM nor on a real one. (Later, on 2026-12-23: seen on whole PCs in VMs, and closed for 0.9, [E-620](../../../fixes/update-stopped/README.md).) The loading takes a few minutes, for most of which it downloads and unpacks, and it comes back
with every update.

At a restart the PC loses what is written during the shutdown itself, and an older update that was waiting; the daily update loads the new one again. After Ctrl+C the PC can write nothing until it is restarted.

The next version is to close this too. The cure belongs into the kernel: undoing a half-done file must not end in the middle because its program is being killed.
