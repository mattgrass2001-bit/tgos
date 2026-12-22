# E-269: the fs-verity walk syncs its filesystem as it goes

**Level: UNIT.** Seen in a cloud container (kernel 6.18.44, which has no fs-verity) on `dev` at `a9793fa`. The stand-in
below runs on btrfs with extended attributes in place of Merkle trees. *Later:* it ran once in a lab VM
(VIRTUAL, [vm/](vm/README.md)); not on a PC **[UNTESTED]**. Since D-238 the walk goes by inode, rests after
each sync and fits its portions to the disk ([rests/](rests/README.md)); what is below describes E-269.

## Why

In E-231 step 11 (lab VM, VIRTUAL), `tgos-verity-migrate` walked the deployment's objects and left up to 445 MB dirty (run B1; 355 MB in run A2, corrected by the lab's records review). A
power-profile switch during the walk took 18.6 s. TuneD calls bootc, which remounts `/sysroot`, and the remount waited in
its sync for that write-back. The walk already runs in the I/O class idle, which does nothing under the `none` scheduler.

On btrfs, switching fs-verity on writes the object's Merkle tree into the filesystem's metadata, and that waits for the
next transaction commit. A sync from someone else then has to write all of it first.

## Change

`image/files/usr/libexec/tgos/tgos-verity-migrate`:

- A `Pacer` looks every 64 objects (`PACE_EVERY`). It syncs the walk's filesystem (`syncfs(2)` on the objects directory)
  when:
  - the walk has dirtied 64 MiB since the last sync (`PACE_BYTES`, its own `write_bytes` in `/proc/self/io`);
  - or the system's `Dirty` is 128 MiB or more (`PACE_DIRTY`). This happens at most once a second, or once in four times
    as long as the last sync took, so another writer on the same filesystem cannot keep the walk syncing.
- It syncs once more at the end of the walk, so that `ostree admin post-copy`, which holds the sysroot lock, starts clean.
- A sync that fails turns the pacing off, and the walk goes on.
- The log line says how many syncs there were and why, and how long they took.

`/proc/self/io`'s `write_bytes` counts pages when they are dirtied, metadata included. Checked on btrfs:
81 MiB of extended attributes raised `write_bytes` by 123 MiB and `Dirty` by 124 MiB
([write-bytes.txt](write-bytes.txt), [tools/write_bytes_check.py](tools/write_bytes_check.py)).

## Results

[tools/pace_standin.py](tools/pace_standin.py) makes a fresh 8 GB btrfs loop filesystem with 100,000 objects (1.1 GB; sizes
from a log-normal draw with a median of about 5 KB, at most 4 MiB). Each object is read whole, as the kernel reads it to build the tree, and then gets a
3000-byte extended attribute, which btrfs keeps as a metadata item. Three rounds; in each, paced and unpaced runs
alternate in order ([standin.json](standin.json)).

Quiet runs (nothing else running; `Dirty` sampled every 0.2 s; device writes from `/sys/block/loopN/stat`, including the
unmount):

| | unpaced (3 runs) | paced (3 runs) |
|---|---|---|
| peak `Dirty` | 692-727 MiB | 106-126 MiB |
| median `Dirty` | 161-173 MiB | 36-41 MiB |
| walk | 9.6-10.6 s | 9.7-11.9 s |
| written to the device | 912-918 MiB | 1178-1183 MiB |
| syncs | none | 8 for its own bytes, 1 at the end, 1.5-1.8 s in all |

Runs with three remounts (when a quarter, half and three quarters of the objects are done; each remount syncs the
filesystem first, as bootc's did):

| | unpaced | paced |
|---|---|---|
| each remount | 0.38-0.48 s | 0.11-0.24 s |
| peak `Dirty` | 213-262 MiB | 114-130 MiB |

- The pacing keeps `Dirty` about six times lower, and a remount takes about a third as long.
- It costs about 30% more writes to the device, and the walk took up to 2.4 s longer (of about 10 s).
- The 18.6 s wait of E-231 was not reproduced: the stand-in's remounts took under 0.5 s even unpaced.

The first stand-in ([standin-first-1s-probe.json](standin-first-1s-probe.json)) remounted every second and used a 32 MiB
limit. The review (M1) showed that those remounts paced the unpaced runs too. The runs above replace it.

Tests: `tests/test_verity_migrate.py` has 65 tests. The whole suite: 7300 passed, 68 skipped ([suite.txt](suite.txt)). On the code before the change, 17 of them fail
([old-code-new-tests.txt](old-code-new-tests.txt)). Planted faults: 24 of 24 caught ([planted-faults.txt](planted-faults.txt),
[tools/planted_faults.py](tools/planted_faults.py)).

## Review

An independent review (Sonnet) found no HIGH problem ([review/REPORT.md](review/REPORT.md); its scripts are next to it).

- M1: the first stand-in's probe paced the unpaced runs. Fixed: quiet runs, and runs with three remounts.
- M2: pacing writes more. Recorded above; `PACE_BYTES` went from 32 to 64 MiB.
- L1: the gap after a slow sync now grows to four times its length. Done.
- L2: syncs are counted by reason. Done.
- L3: tests for the gaps. Done.
- L4: wording. Done.
- L5: records. Done.
- The final sync before post-copy was added.

## Not shown

- fs-verity itself: the container's kernel has none, so extended attributes stand in for Merkle trees.
- The walk on a real deployment in a VM, with a power-profile switch during it. *Later:* run once in a lab VM on 2026-12-22
  (VIRTUAL, [vm/](vm/README.md)): switches of at most 2.07 s, the walk 130.8 s instead of 69.1 s; one run each, so whether
  the pacing made the switches faster is not shown.
- The effect on a PC's SSD and on the time to first login.
- What the extra commits cost other programs that write to the same filesystem during the walk (on Bazzite `/var` shares
  it, so a Steam download does). Each sync commits the whole filesystem, so they meet more, shorter commit waits (the
  release thread's review note; recorded under D-115).
