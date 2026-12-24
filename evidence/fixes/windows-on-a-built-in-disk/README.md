# Windows on a built-in eMMC disk is left alone (E-870; D-440; KI-505)

2026-12-24, for version 0.9.

## What the base does

Bazzite has root repair and mount an SD card as soon as it is in ([the page about D-271](../card-when-unlocked/README.md) has the scripts). Its udev rule asks for the name `mmcblk*`. A built-in **eMMC** disk, which small laptops, tablets and
mini PCs have in the place of an SSD, has the same kind of name, because it speaks the same language as an SD card. Nothing in the rule or in the two scripts asks which of the two it is. So at each start the scripts also ran for every partition
of such a disk that has a file system:

- **Windows' partition.** `ntfsfix` empties the journal of NTFS and marks the volume as damaged. Windows needs that journal when it is asleep, and it is asleep after every normal shutdown: "Fast Startup" is on by default. A Windows that wakes up goes on with
  what it had in memory, on a disk that somebody has changed meanwhile. That is how files get lost. After `ntfsfix` the driver still saw the sleeping Windows and mounted its partition read-only, so nothing else was written there.
- **An EFI partition that is not mounted**, such as Windows' own when TGOS starts from another disk. It was checked with `fsck.vfat -y` and mounted so that every program of the person could write there.
- **Another Linux that is not running.** `fsck -y` ran on its partitions, and the top folder of an ext4 file system became writable for everybody (`chmod 777`). TGOS's own partitions are mounted before that, and `fsck.ext4` and `udisks` refuse those.

An encrypted Windows (BitLocker) was safe: the scripts don't know that kind of partition. So were PCs whose disks are all SSDs or hard disks: their names begin with `nvme` or `sd`. For `sd*` the base has a second rule, which asks for the name
`steamgames`; a built-in disk with that name went the same way.

SD cards and USB disks with NTFS were hit too, when Windows had been put to sleep with them plugged in.

## What was done

1. `tgos-wait-for-unlock`, which TGOS puts into the base's script in front of the repair and the mount (D-271), first looks at what the disk is. It goes on only for an SD card (the kernel says `SD` in `/sys/block/<disk>/device/type`; eMMC is `MMC`)
   and for a disk at a USB port (its path in `/sys` names the port). Any other disk is neither repaired nor mounted here, also when the kernel gives no answer.
2. `image/build/card-wait.py` takes `ntfsfix` out of the base's second script. The driver that mounts NTFS next (`lowntfs-3g`) looks for a sleeping Windows by itself. When there is one it mounts the disk read-only and writes nothing.
   The build stops when the base's script no longer has exactly this one `ntfsfix`.

For an SD card or a USB disk with ext4, btrfs, f2fs, FAT or exFAT nothing changes.

## What changes for people

- A built-in eMMC disk no longer opens by itself. It opens with a click in the file manager, as Windows' partition on an SSD always did.
- A card or USB disk with NTFS that a sleeping Windows still uses can be read, and not written to, until Windows was shut down completely (Shift and "Shut down"). Before, a card without a sleeping Windows' own memory file on it could be written to,
  at the price of what Windows had not saved.
- The same holds for one that was pulled out of a running Windows without "Eject". Windows 8 and later leave the same mark in both cases (version 2.0 of the journal), so the driver cannot tell them apart. The way out is to plug it into Windows once
  more and eject it there.

## What this does not do

- It does not repair what an earlier version did. `ntfsfix`'s manual says that it schedules a check by Windows for its next start.
- A disk that is opened by hand in the file manager was not looked at here. KDE's file manager mounts through `udisks`, without `ntfsfix`.
- `ujust` recipes and programs that a person starts to repair a disk are left as they are.
- A SATA disk with the name `steamgames` that is not at USB (built in, at eSATA, or in a Thunderbolt case) is not mounted by this script any more. With ext4 or btrfs the base's service for built-in drives (`ublue-os-media-automount.service`) mounts it at the
  next start. With NTFS, exFAT, FAT or f2fs it opens with a click.
- That service still mounts the named ext4 and btrfs partitions of built-in SSDs and hard disks at each start. It touches neither NTFS nor FAT.
- A system that is installed on an SD card is still treated as a card.
- An old MMC card, the kind from before SD, counts as built in, because the kernel gives both the same type.

