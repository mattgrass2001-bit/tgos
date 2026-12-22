# The walk writes less and leaves the disk to others (E-487, D-238; KI-270)

2026-12-22, for 0.1.10.

After an update `tgos-verity-migrate` gives every file of the system fs-verity. Since E-269 it syncs its filesystem after every 64 MiB that it wrote. The measurement after a failed release run (E-490, `vm-update-path/` beside this folder) showed what that does on a slow disk:
the work took 631 s, 546 s of them in 72 syncs, and a login meanwhile took 3.2 s at the median and 45.8 s at worst instead of 0.24 s. Whatever another program wants on the disk for good (`fsync`) waits behind such a sync. The unit's idle I/O class does nothing
under the scheduler `none`, which these VMs have. (Bazzite 45.20261221 gives SSDs the scheduler `kyber`, by `usr/lib/udev/rules.d`; what the class does there was not tried.)

## What was done

Only `tgos-verity-migrate` changed:

1. **It goes through the files in the order of their inodes.** This is the main change. btrfs keeps a file's Merkle tree beside its inode, in leaves of 16 KiB that many files share, and writes whole leaves. The files' names are hashes, so in the
   order of the names each file lies in another leaf, and every sync writes one leaf for a few hundred bytes. Neighbours by inode share a leaf.
2. **A rest after each sync**, as long as the sync took, 20 s at most. After the last sync there is no rest. The limit is there because the walk must end some day: a sync that takes minutes says that somebody else fills the disk.
3. **Portions that fit the disk.** They begin at 8 MiB instead of 64. A sync of its own data that took less than a quarter of a second doubles the next portion, up to the old 64 MiB. One that took longer than half a second makes the next portion smaller in the same
   measure, down to 8 MiB.
4. The line in the journal also says how large the portions were, how long the longest sync took, and how long the walk rested.

The work has no deadline: until it is done, a start of Protected Gaming Mode is not pinned (K-11), as before. A restart or a shutdown stops it between two syncs or in a rest, and the next start goes on where the filesystem had got to.

## Seen in whole VMs (VIRTUAL)

Four VMs on GitHub's machines on 2026-12-22 (VIRTUAL, one run each), with the image of that day's developer build and one of four programs in it. The case `others-while-the-files-get-fs-verity` copies all files of the system in a mixed order, so that there is about as much work as after a
new installation, limits the disk to 15 MB/s, and lets another program write and sync a few bytes five times a second while somebody logs in every two seconds.

| | Old program ([output](vm/all-old.txt)) | Rests and portions, by inode, before the second review ([output](vm/all-inode-order.txt)) | The final program ([output](vm/final.txt)) |
|---|---|---|---|
| Files that got fs-verity | 172,266 | 172,269 | 172,270 |
| The walk wrote into the filesystem (`write_bytes`; the disk gets more) | 4,353 MiB | 675 MiB | **659 MiB** |
| The walk | 813 s | 422 s | **354 s** |
| Its syncs | 64, together 709 s | 66, together 137 s, the longest 3.5 s | 66, together 132 s, the longest 3.1 s |
| Its rests | none | 136 s | 131 s |
| Another program's write: median, 9 of 10 within, worst | 0.25 s, 0.43 s, **10.8 s** | 0.00 s, 0.25 s, 2.0 s | 0.00 s, 0.28 s, **1.0 s** |
| A login: median, 9 of 10 within, worst | 1.22 s, 1.66 s, **10.4 s** | 0.19 s, 1.20 s, 2.5 s | 0.18 s, 1.32 s, **2.2 s** |

During the final program's walk the disk itself took 2,053 MiB, from everybody: btrfs's second copy of its trees, the other program's syncs, the logins. (The runs before did not count this.)

The fourth VM had the rests and the portions, but still went by name. After 50 minutes, the lab's limit, its walk had not ended, and the lab then has no numbers of it ([output](vm/all-rests.txt)). So the rests without the new order would have made the work
much longer.

Before the walk a login took 0.16 to 0.18 s at the median. So the walk can still be felt on such a disk. Its portions stayed at 8 MiB, the smallest, and one sync still took 2.0 s on average: the half second that the program aims at is out of reach there.

An earlier version of the case copied a quarter of the files and compared the old program with the rests and portions alone: a login took 8.0 s at worst with the [old one](vm/walk-old.txt) and 1.5 s with the [new one](vm/walk-new.txt), and the walk 45 and 102 s. The old
program needed only 3 syncs there, perhaps because the copies were new and lay close together.

## Seen beside it

| What | Level | How |
|---|---|---|
| 40,000 files on a small btrfs with one copy of its trees: by name 1,494 MiB reached the device in 125 syncs, by inode 160 MiB in 18, and by inode inside each folder of the repository 1,483 MiB, which gains nothing | a stand-in in a container | [output](order-standin.txt), [tool](tools/order_standin.py) |
| The same with portions of 64 MiB: 666 MiB by name, 149 MiB by inode | the same | the same |
| With a made-up disk that writes 8.4 MiB a second, and exactly what the walk wrote, no sync takes longer than 1 s, and the rests add up to the syncs; with one that writes 1,000 MiB a second the portions reach 64 MiB and the rests stay under 5 s | UNIT, with a made-up clock | `tests/test_verity_migrate.py` |
| On a disk where every sync costs 0.3 s by itself, as a hard disk may, the portions stay at 8 MiB and the walk of 4,608 MiB takes about 440 s, half of them rests. By inode it is about a sixth of that data | the same | the same |

## Not shown

A PC's own disk, a hard disk, portions that grow or shrink on any disk but the made-up one, a game that loads while the walk runs, a system whose repository has grown over many updates, and why the restart in the release run took 165 s (a sync cannot be interrupted, and a shorter one ends sooner; that this was the cause is a guess).

## Review

Another agent (Opus 5.6) reviewed the first version, which had the rests and the portions only, on 2026-12-22. It found that the order of the names was what made the syncs large, which led to the main change above. It also found that a sync for the system's own unwritten data
changed the size of the portions, though it says nothing about them; that a comparison over a quarter of the files, new copies of them, was milder than a real walk; that the lab counted a walk that ended with an error as finished; and that the text promised more for a PC's
disk than was measured. All of it was changed.

A second one looked at the new order the same day. The order loses nothing that the mark of a deployment relies on, and it needs 53 MiB of memory for 200,000 files and 159 MiB for 600,000. It found that one folder that cannot be read kept all files from the walk; now it
costs only its own files, and no deployment is marked. A test that had once covered this no longer did; a new one does. And this record called what the walk wrote into the filesystem what the disk wrote.
