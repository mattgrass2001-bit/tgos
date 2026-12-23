# The update that was gone after a restart (KI-284)

VIRTUAL, on the developer build of 0.1.10 (`9fc421af`, tag `g9fc421a`), 2026-12-23. Seen once. The cause is not known.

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

**The repair (VIRTUAL in a small VM, UNIT for the whole program):** the program ends only between two files. SIGTERM sets a mark, the walk stops after the file it is at, and the next start does
the rest. ostree's `post-copy`, which does the same work for what is left, does not hear the signal. systemd asks only the program itself and waits up to five minutes; the base's own limit is 15 seconds.

## The attempts to see it again

The case `an-ordinary-restart-right-after-the-first-update` in `lab/edge-cases.py` goes back to the state right after the installation for each round, loads the update during the walk
and restarts the VM. The kernel sends everything to the console, and the VM is stopped where the watchdog would reset it, so that a crash can be read.

| Attempt | Rounds | Result |
|---|---|---|
| [First repeat](first-repeat-rounds.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51239402532) | 14 | The update ran after each restart, a file written before it was there, and the shutdown's journal was whole. The old start ended 9 or 10 s after the order to restart. The restarts came later in the walk than the one above: 256 to 280 s after its beginning, twice after its end |
| [Second repeat](second-repeat-rounds.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51243599110) | 32, with two restarts each | The update ran after all 64 restarts, the file was there, and the journal of each start ended with its last line, "Journal stopped". The first restart came during the walk, about four minutes after its beginning, and the old start ended 9 or 10 s after the order. The second one came within seconds of the beginning of the walk in the update's own first start, which ended after 3 s |
| [Third repeat](third-repeat-rounds.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51266004995) | 32, with two restarts each | **The update was gone after 2 of the 64 restarts**, both times after the first one, which ends the walk. The file that was written right before the restart was gone too. In round 9 the restart came 4 s after the update was loaded, and the kernel ended the old start after 3 s; its first message is not in the record. In round 18, 1 s after, `post-copy` was at work and the shutdown took 66 s. In every other round the first restart came early in the walk. GitHub ended the job at its limit of six hours, in round 33 |
| A small VM with the same kernel, without KVM ([script](small-vm/init.py), [start](small-vm/run.py), [counts](small-vm/counts.txt)) | 1,072 | fs-verity is switched on for files on btrfs while others are written, the programs are killed, and the file system is taken away and mounted again. No crash, no hang, no error of btrfs |

The rounds of the first two repeats stand as "FAILED" in their output, because the case counted two lines of the journal that stand there twice ("4 of 2", "3 of 1"). The count is corrected.

About 14 other VMs of the same day took their first update with the timing of the start above, and all kept it.

## What it means for a PC

The PC starts the version that it had, without what was written in the last seconds before the restart. The daily update loads the new version again by itself. It can happen with 0.1.9 on
a file system with btrfs, which is what the installer makes: when the PC is restarted or shut down while the walk runs. That is once on a PC, two minutes into the first start with 0.1.9 or later; on the
development PC the walk took 35 s (E-492, PHYSICAL). It was not seen on a real PC.

ostree switches fs-verity on for every new file of an update too, so killing `bootc` or `rpm-ostree` in the middle of an update could do the same. KI-285-REST
