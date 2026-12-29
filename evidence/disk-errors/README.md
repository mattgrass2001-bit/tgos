# Errors that the file system counts on a disk (E-790)

For version 0.9. Decision: [D-395](../../docs/decisions.md#d-395). Known issue: [KI-425](../../docs/known-issues.md#platform-limitations).

btrfs checks what it reads and counts, for each disk, the errors that it met. Up to 0.1.10 nobody looked at the counts. Before a notice could go by them, three questions needed an answer.

## 1. Do the counts rise on a PC whose disk is fine?

[KI-279](../../docs/known-issues.md#platform-limitations) was a fault of Linux 7.2 to 7.3.7 (0.1.8 and 0.1.9) by which fs-verity called good files corrupt now and then. If it had raised the counts, the notice would send people to buy a disk that they don't need, because the counts of that time are still there.

**It did not.** 24 recorded logs of VMs with those kernels have the line "FILE CORRUPTED!" of that fault, and none of them has a line of btrfs with its counts. The source says why. We read Linux 7.3.9, the kernel of 0.1.10. `btrfs_dev_stat_inc_and_print()` and `btrfs_dev_stat_inc()` are called for:

| Where | What happened | Count |
|---|---|---|
| `fs/btrfs/bio.c` | the disk answered a read or a write with an error; reading ahead does not count | `read_errs`, `write_errs`, `flush_errs` |
| `fs/btrfs/inode.c` | the checksum of a block of data does not fit | `corruption_errs` |
| `fs/btrfs/scrub.c` | a scrub, which reads the whole disk, met a read error, a wrong checksum of data, or a block that is older or newer than it should be | all but `flush_errs` |
| `fs/btrfs/disk-io.c` | the super block could not be written | `write_errs`, `flush_errs` |

fs-verity's error is in `fs/verity/verify.c` and `fs/btrfs/verity.c`; neither touches a count.

**Limits:**

- Damage in btrfs's own lists (metadata) is written to the kernel's log, but it raises no count, neither when it is read nor in a scrub (section 2).
- Files with the attribute C (no copy-on-write) have no checksums, so damage in them is neither noticed nor counted (section 2). TGOS gives this attribute to `~/.cache`, and to Steam's folders `downloading` and `temp` on a card with btrfs.
- A program that reads past the cache and changes its buffer during the read, as some programs for virtual machines do, makes a checksum fail although the disk is fine. For writing btrfs prevents it with a copy.
- A disk that disappears while the PC runs is not told of: Linux 7.3.9 shuts its file system down without making it read-only, no program can be loaded from it anymore, and a disk that btrfs calls missing is skipped, also when a second disk still has a copy (read in the source).

## 2. What do the numbers mean, and who may read them?

[`counts.sh`](counts.sh) makes a file system in a file, damages six bytes and reads. [Its output](counts.txt), from a container with Linux 6.18:

- Mounting and reading another file count nothing. Reading the damaged file counts 3, reading it again 2 more, a scrub 1. So the number says that there was an error, not how many files are damaged.
- The counts stay after the file system is unmounted and mounted again, and also after the damaged file is deleted.
- Every account can read them in `/sys`. The command `btrfs device stats` needs an administrator.
- A damaged file with the attribute C is read without an error, and nothing is counted.
- A damaged block of btrfs's own lists: some names cannot be listed anymore, and a scrub reports it. Nothing is counted.

## 3. Does the notice come?

- **UNIT:** `tests/test_disk_errors.py`, with made-up `/sys` trees of the same layout: each kind once, once a week at most, what was counted in the quiet week not told after it, after a restart, with counts that somebody set back, with a wrong clock, a damaged note, a home folder that cannot be written, an encrypted disk, two disks in one file system, one of two encrypted disks that is gone, a disk image, a disk
  that was unplugged. `tests/test_together_notices.py` holds the length, and that no notice names a person, a folder or a serial number.
- **VIRTUAL:** a whole PC in QEMU/KVM with the image's own Plasma, on GitHub's machines, 2026-12-24. Each file is what its case said, one line for each check.

| Case | What happens | File | Checks |
|---|---|---|---|
| `a-disk-that-had-errors-is-told-of` | A second disk is healthy, and nothing is said. Six bytes of a file on it are damaged by hand, and reading the file brings one notice. Reading it again counts again, and neither that nor a restart brings another. Then the home folder lies on a third disk, and that disk stops taking data (a device-mapper table that answers with errors). btrfs counts 17 errors and makes the folder read-only by itself; "TGOS can't save your files right now" and "The disk vdc couldn't save some data" come, each once | [checks](vm/a-disk-that-had-errors-is-told-of.txt), pictures: [damaged data](vm/a-disk-with-damaged-data.png), [no more data](vm/a-disk-that-takes-no-more-data.png) | 15 of 15 |
| `a-disk-with-read-errors` (3.9) | 4,000 places of the system's disk fail once each. btrfs counts 96 read errors, and the program names the disk. Here the program was started by hand and `notify-send` was a stand-in, so this shows the detection and the words, not the desktop. It ran on the commit before the last repairs of the program's note | [checks](vm/a-disk-with-read-errors.txt) | 6 of 6 |

Three runs before that failed because of the case itself, and each taught something. The kernel's emergency key that makes file systems read-only does nothing to btrfs. Since libnotify 0.8.4 `notify-send` hands its icon on among the hints, so the case, which looked for the titles by their icon, heard nothing although the notice was on the screen. And a file system that is frozen while its disk goes
becomes read-only at the thaw without an error that it counts (`btrfs_unfreeze()` of Linux 7.3.9 reads the super block again): then only the urgent notice comes, and that is right.

Not shown: a real disk with errors **[UNTESTED]**, and the notice behind a real game.

## 4. One notice and one order when a disk stops saving

E-876, changed on the day of section 3, before version 0.9 (case MX-01 of the [edge cases](../../docs/edge-cases.md)).

When a disk refuses new data, btrfs counts write errors and makes the file system read-only. The program then said two things at once: "Restart the PC now, then copy your important files to another disk" and "Copy your important files to another disk now". A disk that refuses new data may not start the PC again, so the copy comes first.

**Now there is one notice.** Title: "TGOS can't save your files right now". Body:

> What you do now isn't saved. First copy your important files to another disk. Then, or if your folders don't open, restart the PC. If it doesn't start, a USB stick with the TGOS installer is the way to your files. The help page on the dashboard's Updates page says more.

- What btrfs counted for the file system of the home folder brings no notice of its own before the restart. The program asks the kernel for the id of that file system (`BTRFS_IOC_FS_INFO`) and starts no other program for it, because a disk that fails may not give one out anymore.
- An ordinary notice that still waits for the end of a game is taken back.
- A home folder on ext4, for a person who chose the partitions, is seen too. Since Linux 6.15 an ext4 that gave up is no longer called read-only by the kernel; only its own options have the word `emergency_ro` or `shutdown`.
- Errors of another disk are told as ever, so that nobody copies files to it.

| Level | What was tried |
|---|---|
| UNIT | `tests/test_disk_errors.py`: write errors, a home folder that is read-only, and a second disk with a read error at the same time: one urgent notice with the order copy, restart, stick, and one about the second disk. After the restart the counts that btrfs could still save are told |
| Real btrfs, no whole PC | A file system in a file whose store ran full, in a container with Linux 6.18: btrfs made it read-only, the id that the program got is the one in `/sys/fs/btrfs`, and two runs of the program brought one notice. The files that had been saved before could be read |
| Real ext4, no whole PC | The same container: after an error that was set off by hand (`trigger_fs_error`) `statvfs()` still says that the file system can be written to, a new file is refused, and the program sees that it stopped |
| VIRTUAL, the whole image | The home folder lies on a disk that takes no more data: btrfs counts 10 errors and makes it read-only, and the one urgent notice comes and no second one. The player's file can still be copied to another disk. After a restart an ordinary mount of the disk fails, and the command of the help page opens it, with the file where the page says. 17 of 18 checks passed ([log](vm/a-disk-that-takes-no-more-data-one-notice.txt)). The one that failed asked whether the notice is on the screen in the moment in which it was sent. The picture that the case took a third of a second later has it, whole ([the notice](vm/one-notice.png)). In a second run on 2026-12-29 (commit 895f6843) the case asked each second, for 46 seconds, what a screen reader finds on the desktop, and got no notice at all, although the picture taken right after that has it as before. The other 17 checks passed again ([log](vm/a-disk-that-takes-no-more-data-second-run.txt)). Why the case's screen reader found nothing in that session isn't known yet; in the case `the-notices-of-the-look` it finds the desktop's notices, urgent ones too |

## 5. An SSD that loses its connection

Changed on the same day (case RR-05 of the edge cases, from public reports). An NVMe SSD can drop off the PC's bus when its power saving and the mainboard's do not get on. The kernel then writes "controller is down; will reset", and btrfs counts read or write errors although the SSD is fine. In
[one report](https://discussion.fedoraproject.org/t/nvme-i-o-timeouts-and-dropouts/201330) ten seconds without power brought it back, and a newer BIOS ended it. The notice named only a failing disk, and the help page said to replace it.

Now the notice for such an SSD says "The disk may be failing, or it loses its connection." The help page still puts the copy of the files first. Then it says to take the PC off the power for ten seconds and to install the newest BIOS and firmware before the SSD is replaced. UNIT for the words of the
notice (`tests/test_disk_errors.py`). No SSD that does this was tried **[UNTESTED]**, and TGOS does not look for the kernel's lines.
