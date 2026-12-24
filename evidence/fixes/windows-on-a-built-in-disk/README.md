# Windows on a built-in eMMC disk is left alone (E-870; D-440; KI-505)

2026-12-24, for version 0.9.

## What the base does

Bazzite has root repair and mount an SD card as soon as it is in ([the page about D-271](../card-when-unlocked/README.md) has the scripts). Its udev rule asks for the name `mmcblk*`. A built-in **eMMC** disk, which small laptops, tablets and
mini PCs have in the place of an SSD, has the same kind of name, because it speaks the same language as an SD card. Nothing in the rule or in the two scripts asks which of the two it is. So at each start the scripts also ran for every partition
of such a disk that has a file system:

- **Windows' partition.** `ntfsfix` empties the journal of NTFS and marks the volume as damaged. Windows needs that journal when it is asleep, and it is asleep after every normal shutdown: "Fast Startup" is on by default. A Windows that wakes up goes on with
  what it had in memory, on a disk that somebody has changed meanwhile. That is how files get lost. After `ntfsfix` the driver still saw the sleeping Windows and mounted its partition read-only, so nothing else was written there.
- **An EFI partition that is not mounted**, such as Windows' own when TGOS starts from another disk. It was checked with `fsck.vfat -y` and mounted so that every program of the person could write there.
- **Another Linux that is not running.** `fsck -y` ran on its partitions, and the top folder of an ext4 file system became writable for everybody (`chmod 777`). TGOS's own partitions are mounted before that. `fsck.ext4` and `udisks` refuse those, but `fsck.vfat` does not: with TGOS on an SD card or an eMMC disk it ran on TGOS's own mounted EFI partition.

An encrypted Windows (BitLocker) was safe: the scripts don't know that kind of partition. So were PCs whose disks are all SSDs or hard disks: their names begin with `nvme` or `sd`. For `sd*` the base has a second rule, which asks for the name
`steamgames`; a built-in disk with that name went the same way.

SD cards and USB disks with NTFS were hit too, when Windows had been put to sleep with them plugged in.

## What was done

1. `tgos-wait-for-unlock`, which TGOS puts into the base's script in front of the repair and the mount (D-271), first looks at what the disk is. It goes on only for an SD card (the kernel says `SD` in `/sys/block/<disk>/device/type`; eMMC is `MMC`)
   and for a disk at a USB port (its path in `/sys` names the port). Any other disk is neither repaired nor mounted here, also when the kernel gives no answer.
2. `image/build/card-wait.py` takes `ntfsfix` out of the base's second script. The driver that mounts NTFS next (`lowntfs-3g`) looks for a sleeping Windows by itself. When there is one it mounts the disk read-only and writes nothing.
   The build stops when the base's script no longer has exactly this one `ntfsfix`.

For an SD card or a USB disk with ext4, btrfs or f2fs nothing changes. (For FAT and exFAT, and for a built-in disk with the name `steamgames`, [D-443](../damaged-cards/README.md) came right after this.)

## What changes for people

- A built-in eMMC disk no longer opens by itself. It opens with a click in the file manager **[UNTESTED]**, as Windows' partition on an SSD does.
- A card or USB disk with NTFS that a sleeping Windows still uses can be read, and not written to, until Windows was shut down completely (Shift and "Shut down"). Before, a card without a sleeping Windows' own memory file on it could be written to,
  at the price of what Windows had not saved.
- The same holds for one that was pulled out of a running Windows without "Eject". The driver's source (`libntfs-3g/volume.c`) says that Windows leaves the same mark in both cases, version 2.0 of the journal, "when access to the file system is
  terminated abruptly by unplugging or power cut, so mounting is also rejected after such an event". The way out is to plug it into Windows once more and eject it there **[UNTESTED]**. If that Windows is gone for good, one `sudo ntfsfix` of the card by hand ends it (tried on a made-up volume).
- A card with NTFS that is pulled out while TGOS writes many files to it may not open any more, because its two copies of the first entries can differ then. Before, `ntfsfix` made them equal at the next start. Nothing is lost, and since E-875 a notice says who can repair the card: Windows, or the app Disks.
- A Steam library on a partition of its own on a built-in eMMC disk is missing after each start until the drive is opened in the file manager, because the base's service for built-in drives skips such disks.

## What this does not do

- It does not repair what an earlier version did. `ntfsfix`'s manual says that it schedules a check by Windows for its next start.
- A disk that is opened by hand in the file manager was not looked at here. KDE's file manager mounts through `udisks`, without `ntfsfix`.
- `ujust` recipes and programs that a person starts to repair a disk are left as they are.
- A SATA disk with the name `steamgames` that is not at USB (built in, at eSATA, or in a Thunderbolt case) and has NTFS, exFAT, FAT or f2fs is not mounted by this script any more. It opens with a click **[UNTESTED]**. With ext4 or btrfs it is mounted as before
  ([D-443](../damaged-cards/README.md)).
- That service still mounts the named ext4 and btrfs partitions of built-in SSDs and hard disks at each start. It touches neither NTFS nor FAT.
- A system that is installed on an SD card is still treated as a card. Its partitions that are mounted already are left alone (E-875).
- An old MMC card, the kind from before SD, counts as built in, because the kernel gives both the same type.

## Seen

| What | Level | How |
|---|---|---|
| The program goes on for an SD card and for a USB disk, also behind a hub, and ends for eMMC, SATA, a disk without a kind and one that is not there, with the screen open and locked | UNIT, with a made-up `/sys` | `tests/test_card_wait.py`; 14 of these tests fail on the old program |
| The build's step takes exactly the one line with `ntfsfix` out, other file systems are still checked, and it stops when there is none, another one or one more | UNIT; and on the unpacked base 45.20261221 | `tests/test_card_wait.py` |
| **The base alone:** root ran `ntfsfix` on a sleeping Windows on an eMMC disk ("Windows is hibernated, refused to mount", then "Going to empty the journal ($LogFile)... OK"). The EFI partition and an ext4 partition of that disk were mounted so that every program of the person writes there. An SD card and a SATA disk that a sleeping Windows still used were writable. All seven disks had changed | VIRTUAL, a small VM with the base's own kernel, systemd, udev, udisks and scripts and an emulated eMMC disk; a stand-in says that somebody is logged in | [published](vm/published.txt), [the program](vm/run.py) |
| **With the change:** the eMMC disk and the SATA disk are the same, byte for byte, and not mounted. The SD card of the sleeping Windows is mounted read-only and is the same too. The other cards and the USB disk open as before; one of them has the open journal of an older Windows (version 1.1), which the driver closes by itself | VIRTUAL, the same VM | [this version](vm/this-version.txt) |
| In a whole PC with a desktop: an SD card with ext4 and a USB disk with the name `steamgames` open as before, after the login and after the unlocking. The card of a sleeping Windows is read-only, and after three starts, one of them with a login, nothing on it has changed | VIRTUAL, the whole image built from this change, with KVM | [19 of 19 checks](vm/whole-pc-this-build.txt). [The published 0.1.10](vm/whole-pc-0.1.10.txt) fails 6: it mounts that card writable and changes it, and it does not wait for the login or the unlocking (D-271) |

The sleeping Windows is made up: `lab/sleeping_windows.py` writes the two marks into an empty NTFS volume by which a Windows that is asleep is known (`hiberfil.sys` with its first letters, and version 2.0 of the journal), and
`tests/test_sleeping_windows.py` asks the NTFS driver whether it sees them. No real eMMC disk and no real Windows were tried **[UNTESTED]**, and no file was seen to be lost.

Without KVM the small VM is slow, so the base's own waits are longer in it: 1200 seconds instead of 30 for "the disk came just now", 900 instead of 20 for the next disk, and 900 instead of 120 for udev. Eleven units that are not needed here are switched off. In two earlier runs, with 20 seconds, only one partition was
mounted (reported, not recorded).

## Review

An independent review read the change, ran both programs on copies of the base's scripts, mounted made-up volumes with the base's mount options, and planted 23 faults. A second reader compared the corrections and this page with the outputs. What was found and changed:

- The first runs in the VM did not show what this page said, because the base's script gave up after 20 seconds. They were done again.
- This page said that the driver handles any journal that is not clean by itself. For the journal of Windows 8 and later that is wrong: such a disk becomes read-only.
- It also said that built-in disks are never mounted by themselves, and that TGOS's own partitions were changed. The first is not so for ext4 and btrfs on SSDs, and the second was not so.
- A path that only begins like a USB port (`usb4_port1`) counted as USB.
- Two planted faults passed the tests: a USB port with a number above 9, and a second `ntfsfix`. Each fails a test now.
- This page and [D-440](../../../docs/decisions.md#d-440) said that nothing repairs NTFS by itself. The driver still closes the open journal of an older Windows when it mounts a disk.

After the change was on the developer branch, four readers attacked it once more ([their record](../../edge-case-rounds/attack-1-built-in-disks.md)). They found no way in which root still changes a built-in disk with Windows. Two gaps and ten smaller points came out of it. The sentences above about the card that
does not open, the library, the EFI partition and the three starts are from there. The build now also stops when another file of the base starts `ntfsfix` or names `remove_hiberfile`, and `vm/run.py` ends with an error when its VM did not run.
