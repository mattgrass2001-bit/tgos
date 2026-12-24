# Windows on a built-in eMMC disk is left alone (E-870; D-440; KI-505)

2026-12-24, for version 0.9. Case IN-04 of [the search for edge cases](../../../docs/known-issues.md) (KI-505).

## What the base does

Bazzite has root repair and mount an SD card as soon as it is in ([the page about D-271](../card-when-unlocked/README.md) has the scripts). Its udev rule asks for the name `mmcblk*`. A built-in **eMMC** disk, which small laptops, tablets and
mini PCs have in the place of an SSD, has the same kind of name, because it speaks the same language as an SD card. Nothing in the rule or in the two scripts asks which of the two it is. So at each start the scripts also ran for every partition
of such a disk that has a file system:

- **Windows' partition.** `ntfsfix` empties the journal of NTFS and marks the volume as damaged. Windows needs that journal when it is asleep, and it is asleep after every normal shutdown: "Fast Startup" is on by default. A Windows that wakes up goes on with
  what it had in memory, on a disk that somebody has changed meanwhile. That is how files get lost.
- **The EFI partition**, from which Windows and TGOS start. It was mounted so that every program of the person could write there.
- **Another Linux, or TGOS itself.** `fsck -y` ran on it, and the top folder of an ext4 file system became writable for everybody (`chmod 777`).

An encrypted Windows (BitLocker) was safe: the scripts don't know that kind of partition. So were PCs whose disks are all SSDs or hard disks: their names begin with `nvme` or `sd`. For `sd*` the base has a second rule, which asks for the name
`steamgames`; a built-in disk with that name went the same way.

SD cards and USB disks with NTFS were hit too, when Windows had been put to sleep with them plugged in.

## What was done

1. `tgos-wait-for-unlock`, which TGOS puts into the base's script in front of the repair and the mount (D-271), first looks at what the disk is. It goes on only for an SD card (the kernel says `SD` in `/sys/block/<disk>/device/type`; eMMC is `MMC`)
   and for a disk at a USB port (its path in `/sys` names the port). Any other disk is neither repaired nor mounted here, also when the kernel gives no answer.
2. `image/build/card-wait.py` takes `ntfsfix` out of the base's second script. The driver that mounts NTFS next (`lowntfs-3g`) looks for a sleeping Windows by itself. When there is one it mounts the disk read-only and writes nothing.
   A journal that Windows left after a crash it handles by itself too, as before. The build stops when the base's script no longer has exactly this one `ntfsfix`.

For an SD card or a USB disk with ext4, btrfs, f2fs, FAT or exFAT nothing changes.

## What changes for people

- A built-in eMMC disk no longer opens by itself. It opens with a click in the file manager, as a built-in Windows disk on an SSD always did.
- A card or USB disk that a sleeping Windows still uses can be read, and not written to, until Windows was shut down completely (Shift and "Shut down"). Before, it could be written to, at the price of what Windows had not saved.

## What this does not do

- It does not repair what an earlier version did. `ntfsfix`'s manual says that it schedules a check by Windows for its next start.
- A disk that is opened by hand in the file manager was not looked at here. KDE's file manager mounts through `udisks`, without `ntfsfix`.
- `ujust` recipes and programs that a person starts to repair a disk are left as they are.
- An external disk at a port that is neither USB nor the card slot (eSATA, or an SSD in a Thunderbolt case) with the name `steamgames` is not mounted by this script any more. Those that the kernel does not call removable are mounted at the next start,
  if they have ext4 or btrfs, by the base's service for built-in drives.
- An old MMC card, the kind from before SD, counts as built in, because the kernel gives both the same type.

