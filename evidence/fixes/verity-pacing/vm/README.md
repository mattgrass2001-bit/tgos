# E-269 in a lab VM: the paced fs-verity walk, with power-profile switches during it (VIRTUAL)

**Level: VIRTUAL.** A new lab VM (`e269-pace`: QEMU with OVMF, Secure Boot on, a software TPM, 6144 MiB, a 64 GB disk),
installed from a LAB unattended ISO of `dev` at `c0e5c10`, built in the lab (its GitHub image run passed; build facts:
[../../status-torn-reads/vm/build/](../../status-torn-reads/vm/build/)). `c0e5c10` contains PR 203 (`929c01c`, E-269). Run on
2026-12-22. Nothing here was seen on a PC. This is the case [../README.md](../README.md) names under "Not shown": E-231 step
11's run B again, with timed profile switches, on a build with this change.

## How it was run

- [caseB.sh](caseB.sh) built the LAB ISO into the lab's image folder (298 s), made the VM, installed it (1,211 s), and
  enrolled the key in MokManager. The ISO was deleted at the end, and the VM is kept, stopped.
- Run P only: the first start with the probes ([e269-watch.sh](e269-watch.sh)). It switches the power profile three times
  through `busctl` during the walk, at about 5, 25 and 45 s into it. Each switch goes to `performance` and back, and is
  timed. The probes also record each `mount` and `bootc` process TuneD starts, D-state stacks and `Dirty`/`Writeback` every
  2 s, and the unit's journal.
- The paired quiet runs (the same ISO and one of the build before, without probes) were left out. They would have needed
  about 1.5 h that the night's other cases needed before 12:00 UTC. So there is no run without the change on the same
  night; the comparison below is with E-231 step 11 run B (2026-12-17, the `e921e7f` build, without pacing).

## Results

[runs/runs.txt](runs/runs.txt), [actions.log](runs/P-watch/1-89235e1aed2c437881d72a2feaee3365/actions.log),
[calls.log](runs/P-watch/1-89235e1aed2c437881d72a2feaee3365/calls.log),
[writeback.log](runs/P-watch/1-89235e1aed2c437881d72a2feaee3365/writeback.log):

| | This run (`c0e5c10`, paced) | E-231 step 11 run B1 (`e921e7f`, not paced) |
|---|---|---|
| first ssh login | 15.3 s | 13.1 s |
| the timer | 120.15 s | 120.1 s |
| the walk | 120.54 s to 251.31 s (**130.8 s**) | 120.5 s to 189.5 s (**69.1 s**) |
| the unit's line | "the walk synced its filesystem 68 times in 68.6 s (67 for its own 64 MiB, 0 for the system's Dirty, 1 at its end)" | (no pacing) |
| objects | 172,241 switched on, 17,482 skipped | 172,209 and 17,480 |
| post-copy | 251.33 s to 254.41 s (about 3 s) | about 4 s |
| peak `Dirty` during the walk | 68,320 kB | up to about 355 MB (E-269's reason) |
| power-profile switches during the walk | 6 calls of 0.68 to 2.07 s (to `performance` 0.68, 1.06, 1.94 s; back 1.12, 2.07, 1.50 s) | to `performance` 1.73 s, back **18.60 s** |
| TuneD's `bootc loader-entries set-options-for-source` calls | 12 calls, each seen for 0.2 to 1.8 s (the probe looks about every 0.2 s) | answers at 128.2, 139.1 and 146.9 s |
| `mount -o remount,rw` | 12 calls, each seen for 0.2 to 1.8 s; 2 samples in D state in `wb_wait_for_completion` | a remount in D state for several seconds (9 samples, `sync_filesystem` → `wb_wait_for_completion`) |

What this shows: with the pacing, a profile switch during the walk took at most 2.07 s instead of 18.6 s, and `Dirty`
stayed under 70 MB. The cost: the walk took 130.8 s instead of 69.1 s, and its syncs took 68.6 s of that. The syncs about
double the walk's time in this VM.

## What this does not show

- Anything on a PC, its SSD, or a game or a download writing to the same filesystem during the walk.
- A run without the change on the same night and the same host. The comparison is with a run five days earlier, on another
  build, with one switch pair at 2.6 s into the walk, not three.
- Whether the longer walk matters to a person: it runs in the background, after the login, without the sysroot lock.
- The update path (E-231's run A). Only the first start after an installation was run.
