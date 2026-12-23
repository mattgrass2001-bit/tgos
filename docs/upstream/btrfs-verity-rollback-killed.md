# btrfs: a program that is killed while it enables fs-verity can make the whole file system read-only

**Status: a report with a reproducer and a trial patch, not sent.** Two web searches on 2026-12-23 found no report of it. The archive of the
`linux-btrfs` list was not searched by hand. It would go to `linux-btrfs@vger.kernel.org`, with `fsverity@lists.linux.dev` in Cc; check both in `MAINTAINERS` before.

## The fault, in short

`FS_IOC_ENABLE_VERITY` can be interrupted by a fatal signal: `build_merkle_tree()` in `fs/verity/enable.c` looks for one and gives up. btrfs then has to remove what
it has written, in `rollback_verity()` (`fs/btrfs/verity.c`), and any error there counts as an error of the file system:

```c
ret = btrfs_drop_verity_items(inode);
if (ret) {
        btrfs_handle_fs_error(root->fs_info, ret,
                        "failed to drop verity items in rollback %llu",
```

`drop_verity_items()` starts a transaction for each item. When the metadata has no room at that moment, `start_transaction()` waits for a ticket in `wait_reserve_ticket()`
(`fs/btrfs/space-info.c`), in the state `TASK_KILLABLE`. The task has a fatal signal pending, which is why it is in the rollback at all. So the wait ends at once with `-EINTR`, and
the file system goes read-only. Nothing was wrong with it.

`start_verity_cleanup_trans()` already takes room from the global reserve so that a cleanup does not fail with `-ENOSPC`. It does not cover `-EINTR`.

The same code is in 7.3.6, 7.3.9 and 7.3.10, and the way is the same on `master` of 2026-12-23.

**Who is affected:** whoever enables fs-verity on btrfs and can be killed meanwhile. ostree does it for every file of an update where its repository asks for it
(`ex-integrity.fsverity`), and `systemctl reboot` sends SIGTERM to what is still running, whose default action is fatal. Then nothing that is written during the shutdown reaches the disk: the journal, the
boot loader entry of the new version, whatever other programs save on their way out.

## What was seen

VIRTUAL, E-508. A PC in a VM (4 processors, 7.3.9 with Bazzite's patches) that was restarted while a program enabled fs-verity for about 170,000 files. In 2 of 64 restarts the new version was gone
([record](../../evidence/M4/0.1.10/lost-update/README.md)):

```text
BTRFS: error (device vda3) in rollback_verity:467: errno=-4 unknown (failed to drop verity items in rollback 608510)
BTRFS info (device vda3 state E): forced readonly
BTRFS error (device vda3 state E): failed to rollback verity items: -EINTR
fs-verity (vda3, inode 608510): btrfs_end_enable_verity() failed with err -4
```

VIRTUAL, E-620, the same kernel, without the trial patch below. Whole PCs in VMs with a btrfs of 44 GB, on which the real programs load an update of the system (`bootc upgrade`, `rpm-ostree`, and `uupd`, which starts `bootc`). Each was ended while the kernel built the Merkle tree of a
file of 1 GB, by `systemctl stop`, as Ctrl+C does it, or by a restart, while three other programs made and removed small files. With about 60 MB of room for metadata, the global reserve not counted, the file system went read-only in 23 of 24 tries. With 1.3 GB: in none of 50.
The little room was made on purpose, by filling the disk once and then writing some 200,000 small files or more ([record](../../evidence/fixes/update-stopped/README.md), [output](../../evidence/fixes/update-stopped/before-little-room.txt)):

```text
fs-verity (vda3, inode 2041663): Error -4 writing Merkle tree block 137
fs-verity (vda3, inode 2041663): Error -4 building Merkle tree
BTRFS: error (device vda3) in rollback_verity:467: errno=-4 unknown (failed to drop verity items in rollback 2041663)
BTRFS info (device vda3 state E): forced readonly
```

The next mount cleans up: `btrfs_orphan_cleanup()` removes the half-done file's items.

## Reproducer

[btrfs-verity-kill.py](patches/btrfs-verity-2026-12-23/btrfs-verity-kill.py): a btrfs of 1 GB whose block groups are all given out, three programs that make and remove small files, and one that enables fs-verity and is killed after 0.3 to 2 seconds.

VIRTUAL, on Linux 7.3.9 from kernel.org without any patch, in a small VM without KVM ([results](patches/btrfs-verity-2026-12-23/results.txt)): in 10 of 17 rounds of at most a minute each,
the file system went read-only, after 1 to 50 kills. A round begins with an emptied file system.
The kernel has [these options](patches/btrfs-verity-2026-12-23/kernel-config-fragment) on top of `tinyconfig`, and [vm-init.py](patches/btrfs-verity-2026-12-23/vm-init.py) is the VM's only program besides the reproducer.

## A trial patch

[The patch](patches/btrfs-verity-2026-12-23/0001-btrfs-do-not-let-a-fatal-signal-fail-the-rollback-of-verity.patch) tries again when the reservation ends with `-EINTR`, with
`BTRFS_RESERVE_FLUSH_EVICT`. That mode makes room in the caller's own context and does not wait killably; the eviction of an inode uses it too.

With it, the same kernel in the same VM stayed writable in all 13 rounds (20 minutes together), through 608 kills. 207 of them ended the ioctl halfway ("Error -4 building Merkle tree"), against 185 of 603 without the patch.
**Not shown:** the patch on a real PC, on a full kernel, with quotas, or with btrfs' own tests (`fstests`). Whether the makers would rather make the wait itself unkillable for a rollback is theirs to say.

**In TGOS:** `tgos-verity-migrate` ends only between two files since 0.1.10 (KI-284). In 0.9 ostree does not switch fs-verity on any more, so only this program does (KI-285, [D-320](../decisions.md#d-320)).
