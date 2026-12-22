# The walk leaves the disk to others (E-487, D-238; KI-270)

2026-12-22, for the version after 0.1.9.

After an update `tgos-verity-migrate` gives every file of the system fs-verity. Since E-269 it syncs its filesystem after every 64 MiB that it wrote. The measurement after a failed release run (E-490, `vm-update-path/` beside this folder) showed what that does on a slow disk:
the work took 631 s, 546 s of them in 72 syncs, and a login meanwhile took 3.2 s at the median and 45.8 s at worst instead of 0.24 s. Whatever another program wants on the disk for good (`fsync`) waits behind such a sync. The unit's idle I/O class does nothing
under the scheduler `none`.

## What was done

Only the pacing in `tgos-verity-migrate` changed:

1. **A rest after each sync**, as long as the sync took, 20 s at most. So others have the disk at least half of the time. After the last sync there is no rest.
2. **Portions that fit the disk.** They begin at 8 MiB instead of 64. A sync that took less than a quarter of a second doubles the next portion, up to the old 64 MiB. One that took longer than half a second makes the next portion smaller in the same measure, down to
   8 MiB.
3. The line in the journal also says how large the portions were, how long the longest sync took, and how long the walk rested.

A PC whose disk writes 64 MiB in a quarter of a second is back at the old portions after three syncs, and rests a few seconds in all. On a slow disk the work takes about twice as long, or a little more. It has no deadline: until it is done, a start of Protected Gaming Mode is not pinned
(K-11), as before. A restart or a shutdown stops it at any time, and the next start goes on where the filesystem had got to.

The cost: each sync writes the changed leaves of btrfs's trees again, so smaller portions write more in all.

## Seen

| What | Level | How |
|---|---|---|
| With a disk that writes 8.4 MiB a second no sync takes longer than 1 s, and the rests add up to the syncs; with one that writes 1,000 MiB a second the portions reach 64 MiB and the rests stay under 5 s | UNIT, with a made-up clock | `tests/test_verity_migrate.py` |
| The same walk with the old and the new program, on a whole PC whose disk writes 15 MB/s | VIRTUAL | below |

Both ran on 2026-12-22 in VMs on GitHub's machines, once each, with the image of that day's developer build. The new one had this branch's program in it. The case copies a quarter of the system's files beforehand, so that there is work, limits the disk to 15 MB/s, and lets another program write and sync a few bytes five times a second while somebody logs in every two seconds.

| | Old program ([output](vm/walk-old.txt)) | New program ([output](vm/walk-new.txt)) |
|---|---|---|
| Files that got fs-verity | 42,875 | 42,876 |
| The walk | 45 s | 102 s |
| Its syncs | 3, together 20.9 s | 21, together 41.2 s, the longest 2.8 s |
| Its rests | none | 39.5 s |
| Another program's write: 9 of 10 within, worst | 0.41 s, **7.01 s** | 0.33 s, **0.85 s** |
| A login: 9 of 10 within, worst | 1.75 s, **8.04 s** | 0.86 s, **1.48 s** |

Before the walk a login took 0.16 s and a write no time that shows. So the walk still can be felt on such a disk, but it no longer holds others up for seconds. It took a little more than twice as long. The portions stayed at 8 MiB, the smallest. The old program had only three syncs here, against 72 in the release run's walk over all files of a version, so its worst case here is milder than there.

## Not shown

A PC's own disk, a game that loads while the walk runs, and why the restart in the release run took 165 s (a sync cannot be interrupted, and a shorter one ends sooner; that this was the cause is a guess).
