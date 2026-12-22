# Review of E-269 (write-back pacing of the fs-verity walk)

Verdict: no HIGH finding. The logic is correct as far as I could break it. The evidence that pacing shortens a remount wait is not there yet.
Ran: tests/test_verity_migrate.py 60 passed; planted_faults.py 17/17 caught (on a copy). Kernel here 6.18.44, no fs-verity. Loop filesystems unmounted and removed.
P = image/files/usr/libexec/tgos/tgos-verity-migrate

## Findings

**M1 (MEDIUM, evidence) The stand-in's probe paces the unpaced arm.** evidence/fixes/verity-pacing/tools/pace_standin.py, `prober()`: `mount -o remount,rw` every 1 s syncs the filesystem (that is what it times), in BOTH arms. So "unpaced" never holds more than ~1 s of dirty data.
Ran (my own variant, 100k objects, no remounts): unpaced Dirty max 125 MiB (300-byte xattr) and 428 MiB (3000-byte), paced 63-73. With the 1 s probe the unpaced arm showed 62-69 (300-byte), the same as paced.
standin.json: all remounts, both arms, are <= 0.26 s. The stall was not reproduced. It supports "lower peak Dirty" (145 -> 62 MiB, and more strongly without the probe). It does not support "shorter remount wait" beyond 0.2 -> 0.1 s.
Fix: take peak Dirty from runs without a probe; probe in separate runs with one remount at a few fixed points; state that the 18.6 s stall was not reproduced.

**M2 (MEDIUM, cost not stated) Pacing about doubles the metadata written.** P `PACE_BYTES`. Each commit makes leaves clean; objects come in hash order, so later objects COW the same leaves again.
Ran (/sys/block/loopN/stat, no probe, includes final sync): 300-byte: 256 -> 488 MiB; 3000-byte: 865 -> 1679 MiB; walk 7.3-8.9 s -> 7.4-10.2 s (100k-object runs; noisy). A stand-in, not verity; the real ratio is unknown.
It is a one-off walk, so I would accept it, but measure and record it. A larger PACE_BYTES (64 MiB) is the lever.

**L1 (LOW) Another writer on the same btrfs (game download into /var on the system disk).** P `Pacer.tick`. syncfs flushes and waits for all of its data, not only the walk's. Dirty stays above 128 MiB, so the walk syncs about every PACE_GAP for as long as that lasts.
Ran with a separate ~100 MiB/s writer: peak Dirty 819-1052 MiB unpaced, 168-176 paced (the walk forces the download out); walk 7.5->11.5 s and 9.0->9.3 s. Not a hang: at least 1 s of walking between Dirty-triggered syncs. On a slow disk with seconds per sync the walk becomes sync-bound (time x (1+T)).
Writers on ANOTHER disk: only a small commit of our fs about once a second; harmless (reasoned, not run).
Optional fix: gap = max(PACE_GAP, 4 * duration of the last sync).

**L2 (LOW) The journal cannot show which trigger fired.** P summary line in `main`. On 7.3.6, "synced N times" looks the same if write_bytes counted nothing and only Dirty fired. Count the two triggers separately (or print bytes counted).

**L3 (LOW) Test gaps** (planted by me, all MISSED): the "pacing turned off" text in main's line; the errno from syncfs replaced by EBADF; `base` reset only after own-bytes syncs, not after Dirty-triggered ones. Also untested: a walk that ends with `stop:` or OSError still reports syncs. ("use_errno off" and "gap also blocks own bytes" are caught.)

**L4 (LOW) Wording.** tests/test_verity_migrate.py, last docstring: "a remount's sync waited 18.6 s". E-231 step 11 B1: the profile SWITCH took 18.6 s and contains several `bootc` calls (answered at 128.15, 139.13, 146.90 s); that the D-state mount was bootc's is "likely, not shown". The code comment has it right.

**L5 (LOW) Record.** No E-269 row in DEVELOPMENT.md and no stand-in output under evidence/fixes/verity-pacing/ in this copy (CLAUDE.md "Record it"). Perhaps still to come.

Minor: the last <32 MiB stays dirty into post-copy, which holds the sysroot lock; one final `sync` after the walk would start post-copy clean.

## Checked and sound
- Logic: look every 64th object; own-bytes trigger ignores the gap; Dirty trigger obeys it, measured from the END of the last sync; base re-read after each sync (so commit-time COW by this task is not counted again); first failure turns pacing off; `finally` fills the counts on every exit; None readers never sync on that path. ticks cover skipped objects too. No new exception path on glibc.
- /proc/self/io, v6.18 source: verity.c write_key_bytes (also used by btrfs_write_merkle_tree_block) -> btrfs_insert_empty_item -> COW in the caller -> set_extent_buffer_dirty -> btrfs_meta_folio_set_dirty -> btree_dirty_folio -> __folio_mark_dirty -> folio_account_dirtied -> task_io_account_write. Sound. Counted only on clean->dirty, never subtracted when a block is freed. Not counted: blocks dirtied by other tasks (probably delayed inode items and delayed refs run by workers; not traced). Dirty fallback covers them only above 128 MiB.
- btree_writepages skips periodic write-back, and background write-back below its metadata threshold, so these pages do wait for a commit: syncing is the right tool.
- syncfs: writeback_inodes_sb + sync_inodes_sb + btrfs_sync_fs (waits ordered extents, commits). The commit waits for current transaction writers and pauses scrub, as every commit does. ostree's flock does not matter. No unbounded wait found.
- syncfs holds s_umount for read; a remount arriving meanwhile waits for it, then does its own sync. No worse than before, where the remount did all of it.
- Sandbox: syncfs on a directory fd and ctypes.CDLL(None) need no capability or writable path; nothing in the unit's settings blocks them (read, not run under systemd).

## Lab VM case (7.3.6, btrfs, fs-verity)
Paired runs from one snapshot, paced vs PACE disabled, at least 3 each (A1 and B1 differed with the same code).
1. No probe: peak and median Dirty, walk and post-copy time, syncs by trigger, sync_s, sectors written on vda.
2. Separate runs: profile switches at 2-3 fixed times; time EACH `mount`/bootc call, not only the switch; keep D-state stacks. Do not remount every second.
3. One run with a writer on /var.
E-231 showed Writeback < 2 MB and `rq_qos_wait` while Dirty was 355 MB, so throttled write-back and the walk's reads may be part of the 18.6 s, not only the volume. Only this run can tell.

## Unsure
Behaviour on 7.3.6; real verity's dirty pattern (my stand-ins use xattrs); slow disks; MemoryHigh interaction (not tested).
