# Errors that the file system counts on a disk (E-790)

For version 0.9. Decision: [D-395](../../docs/decisions.md#d-395). Known issue: [KI-425](../../docs/known-issues.md#platform-limitations).

btrfs checks each block that it reads and counts, for each disk, the errors that it met. Up to 0.1.10 nobody looked at the counts. Before a notice could go by them, three questions needed an answer.

## 1. Do the counts rise on a PC whose disk is fine?

[KI-279](../../docs/known-issues.md#platform-limitations) is a fault of the kernel by which fs-verity calls good files corrupt now and then. If it raised the counts, the notice would send people to buy a disk that they don't need.

**It does not.** We read the source of Linux 7.3.9, the kernel of 0.1.10. `btrfs_dev_stat_inc_and_print()` and `btrfs_dev_stat_inc()` are called for:

| Where | What happened | Count |
|---|---|---|
| `fs/btrfs/bio.c` | the disk answered a read or a write with an error; reading ahead does not count | `read_errs`, `write_errs`, `flush_errs` |
| `fs/btrfs/inode.c` | the checksum of a block of data does not fit | `corruption_errs` |
| `fs/btrfs/scrub.c` | a scrub, which reads the whole disk, found one of these | all but `flush_errs` |
| `fs/btrfs/disk-io.c` | the super block could not be written | `write_errs`, `flush_errs` |

fs-verity's error is in `fs/verity/verify.c` and `fs/btrfs/verity.c`; neither touches a count. In this folder's neighbours 40 recorded logs have the line "FILE CORRUPTED", and none of them has a line of btrfs with its counts.

**Limits that follow from the source:**

- Damage in btrfs's own lists (metadata) is written to the kernel's log on an ordinary read, but it is counted only by a scrub.
- A program that reads past the cache and changes its buffer during the read, as some programs for virtual machines do, makes a checksum fail although the disk is fine. For writing btrfs prevents it with a copy.

## 2. What do the numbers mean, and who may read them?

[`counts.sh`](counts.sh) makes a file system in a file, damages six bytes and reads. [Its output](counts.txt), from a container with Linux 6.18:

- Mounting and reading another file count nothing. Reading the damaged file counts 3, reading it again 2 more, a scrub 1. So the number says that there was an error, not how many files are damaged.
- The counts stay after the file system is unmounted and mounted again, and also after the damaged file is deleted.
- Every account can read them in `/sys`. The command `btrfs device stats` needs an administrator.

## 3. Does the notice come?

- **UNIT:** `tests/test_disk_errors.py`, with made-up `/sys` trees of the same layout: each kind once, once a week when it goes on, after a restart, with counts that somebody set back, with a wrong clock, a damaged note, a home folder that cannot be written, an encrypted disk, two disks in one file system, a disk image, a disk
  that was unplugged. `tests/test_together_notices.py` holds the length, and that no notice names a person, a folder or a serial number.
- **VIRTUAL:** VMRESULT

Not shown: a real disk with errors **[UNTESTED]**, and the notice behind a real game.
