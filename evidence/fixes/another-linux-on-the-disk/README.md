# Another Linux on TGOS's disk: its swap, its home folders and its server data

2026-12-24, for version 0.9. The case GM-09 of the search for edge cases ([D-444](../../../docs/decisions.md#d-444), [KI-512](../../../docs/known-issues.md)).

## What the base does

systemd has a program that looks at the partition table of the disk with the running system, at each start: `systemd-gpt-auto-generator`. It goes by the *types* of the partitions. Bazzite ships it, and TGOS did too, up to and with 0.1.10. On a disk with
nobody else's partitions it finds nothing to do, because TGOS's own file systems stand in `/etc/fstab`. When another Linux lies on the same disk, it takes that one's partitions:

| Partition of the other Linux | What the start of TGOS did with it |
|---|---|
| The first swap partition | Switched it on. `swapon` writes a new mark into it, also when it holds a hibernated session. The other Linux then finds no session, starts anew, and what was not saved is lost, as after a power cut |
| Its home folders, if they have the type "Linux home" | Wanted to mount them at `/home`, when no line of `/etc/fstab` does. In this image `/home` is a link to `/var/home`, and systemd refuses to mount on a link. The mount is one that the start needs, so the start ends in emergency mode |
| Its server data, if they have the type "Linux server data" | The same at `/srv` |

[generator.txt](generator.txt) shows what the base's own program writes for a disk that is a file ([generator.sh](generator.sh)): one unit for the swap, and the two mounts, which `local-fs.target` requires.

This happens only when TGOS is not encrypted. With an encrypted TGOS the program doesn't find the partition table behind the encryption (read in the source of systemd 262, by the search that found the case).

## What was done

`image/build/build.sh`, section 7d, switches the program off: its file becomes a link to `/dev/null`. A person's own swap or drive in `/etc/fstab` works as before, and so does the swap in the PC's memory (zram). The initramfs is built before that, so it stays the same file.

Together with [the change to the built-in drives](../built-in-drives/README.md): that one leaves the drives of a hibernated Linux alone, and knows it by the mark in the swap. Without this change the mark on TGOS's own disk was gone before anything could look.

## Seen

| What | Level | How |
|---|---|---|
| The base's program adds the swap with a hibernated session, the home and the server data partition | UNIT: the base's program in a chroot | [generator.txt](generator.txt) |
| A start with the partitions of the types "Linux home" and "Linux server data" ends in an emergency: systemd refuses to mount at `/home` and `/srv` ("Mount path /home is not canonical (contains a symlink)", its words in a container, not kept as a log) | VIRTUAL: version 0.1.10 ends in emergency mode after 26 s | [0.1.10](whole-pc-0.1.10.txt) |
| The build's step: the program is a link to `/dev/null` afterwards, and a base without the program stops the build | UNIT | `tests/test_nothing_by_partition_type.py` |
| In the whole image, the other Linux has its hibernated session after two starts of TGOS, no partition is taken by its type, TGOS starts beside the home folders and the server data in 41 s, and a swap that a person has written into `/etc/fstab` is used. With 0.1.10 the session is gone after the first start | VIRTUAL, with KVM. One check of the run with this version failed by itself: it took a warning of `sfdisk` ("Re-reading the partition table failed") for a part of the answer. The case reads only the answer now | [this version](whole-pc-this-version.txt), [0.1.10](whole-pc-0.1.10.txt), the case `another-linux-on-the-disk-of-tgos` of `lab/edge-cases.py` |

## Not shown

- A real second Linux. The hibernated session is the mark that the kernel leaves in a swap, on an empty swap.
- What happens when a person opens a drive of the hibernated Linux in the file manager: it is mounted, and that can damage it. The other Linux should be shut down, not hibernated, before TGOS starts.
