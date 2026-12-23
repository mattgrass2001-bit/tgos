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

ostree writes a loaded update into the boot menu during the shutdown. So the shutdown broke off before that. A kernel that crashes or hangs there fits, and the VM's watchdog, which
resets a PC that has not answered for a minute. That is a conclusion from the times and from the sources of QEMU 8.2.2 and Linux 7.3.9: nobody saw the crash, and the console of
that moment was not kept. Data was not lost beyond the update, which has to be loaded again. The daily update does that by itself.

## The attempts to see it again

The case `an-ordinary-restart-right-after-the-first-update` in `lab/edge-cases.py` goes back to the state right after the installation for each round, loads the update during the walk
and restarts the VM. The kernel sends everything to the console, and the VM is stopped where the watchdog would reset it, so that a crash can be read.

| Attempt | Rounds | Result |
|---|---|---|
| [First repeat](first-repeat-rounds.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51239402532) | 14 | The update ran after each restart, a file written before it was there, and the shutdown's journal was whole. The old start ended 9 or 10 s after the order to restart. The restarts came later in the walk than the one above: 256 to 280 s after its beginning, twice after its end |
| [Second repeat](second-repeat-rounds.txt), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51243599110) | 32, with two restarts each | The update ran after all 64 restarts, the file was there, and the journal of each start ended with its last line, "Journal stopped". The first restart came during the walk, about four minutes after its beginning, and the old start ended 9 or 10 s after the order. The second one came within seconds of the beginning of the walk in the update's own first start, which ended after 3 s |
| Third repeat, [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51266004995) | 34, with two restarts each | Not finished yet. In every other round the first restart comes as early in the walk as in the start above |
| A small VM with the same kernel, without KVM ([script](small-vm/init.py), [start](small-vm/run.py), [counts](small-vm/counts.txt)) | 1,072 | fs-verity is switched on for files on btrfs while others are written, the programs are killed, and the file system is taken away and mounted again. No crash, no hang, no error of btrfs |

The rounds of the first two repeats stand as "FAILED" in their output, because the case counted two lines of the journal that stand there twice ("4 of 2", "3 of 1"). The count is corrected.

About 14 other VMs of the same day took their first update with the timing of the start above, and all kept it.

## What it means for a PC

The PC starts the version that it had, with everything in it. Whether it can happen on a real PC, or with 0.1.8 and 0.1.9, is not known.
