# Built-in drives at the start: a second Linux that sleeps, two drives with one name, and a library that is not there

E-871, 2026-12-24, for version 0.9. Decision: [D-441](../../../docs/decisions.md#d-441). Known issues: [KI-506](../../../docs/known-issues.md) and [KI-507](../../../docs/known-issues.md).

## What the base does

Bazzite mounts the built-in drives at each start, before the login: `ublue-os-media-automount.service` runs `/usr/libexec/ublue-os-media-automount.py` as root. It takes every ext4 and btrfs partition with the numbers 1 to 9 on a SATA or NVMe
disk that has a label or a partition name, is not in `/etc/fstab`, and cannot be unplugged. `systemd-mount` mounts each at `/run/media/system/NAME`. TGOS shipped the script unchanged, up to and with 0.1.10. These things went wrong:

- **A second Linux that was hibernated.** Its drives were mounted read-write too. Its memory, which lies in its swap partition, still holds what it had open there. The kernel's documentation (`Documentation/power/swsusp.rst`) warns of
  lost data when anything on a disk is changed between the sleep and the waking. On an ext4 the mount alone changes something: before it the journal is played back, and files that the sleeping system still has open are deleted.
- **Two drives with one name.** `systemd-mount` refuses the second one, because the folder is taken, and the script ended there. The second drive and all after it stayed away at each start.
- **The second disk of a system on two disks.** When TGOS is one btrfs over two disks, `lsblk` shows its places for the first disk only. The script took the second one for a drive that nobody uses and mounted it: the running system's folders
  a second time, writable.
- **A partition with a number above 9** was left out, because the script's patterns have one digit.
- **A drive without a name** is left out, and nothing says that a name is all it needs. A library that was added while the file manager had mounted the drive (`/run/media/PLAYER/NAME`) is at another path after the next start.
  `ujust check-game-drives` said of all three only that the drive has to be mounted. For the first one that advice does the harm.

## What was done

`image/build/built-in-drives.py` puts a few lines into the base's script. The build stops when the script is not exactly the one that we read (SHA-256). Which drives are taken and with which options stays the base's.

- **Each drive for itself.** When `systemd-mount` refuses one, the journal names it, the others go on, and the service counts as failed at the end, as before.
- **A folder for each.** The first drive with a name is mounted as before, at `/run/media/system/NAME`. Another one with that name gets `/run/media/system/NAME-` and the first eight characters of its file system's UUID. The kernel can find
  the drives in another order at the next start, so `/var/lib/tgos/drive-places.json` keeps which UUID has which folder. A drive that is known comes before a new one. If a new drive with the same name replaces the old one, it gets the old one's folder,
  as before. That does not hold for a drive that was in the PC beside the old one, for example while the games were copied: it keeps its longer folder. To give it the short one: another name in the app Disks, a restart, the old name again, and one more restart **[UNTESTED]**. The names are compared as `systemd-mount` makes the folder from them (spaces become `_`). A drive that the desktop has mounted below `/run/media/PLAYER` takes no folder away. Neither does a USB disk that `lsblk` calls built-in,
  because neither the disk nor its socket says that it can be unplugged: the base mounts such a disk at the start, so it gets its folder last, and is not kept in the list.
  One with the name `steamgames` is left out here: the script for cards opens it after the login, at the place that Steam's list has. With that script switched off (`ujust disable-framework-automount`) it is mounted at the start.
- **One folder for a btrfs over several disks.** Each of its disks has the same name and UUID. The base's script mounted it from the first one and ended at the second; now the others are left out, and the journal says so.
- **The running system is no drive.** A btrfs that is mounted at `/`, `/sysroot`, `/var` or `/var/home` is left out on its other disks too. A person's own btrfs over several disks in `/etc/fstab` stays as it was, because a library may have been added at the
  second place.
- **Any number of a partition or a disk** counts (`nvme0n1p10`, `sda11`, `sdaa1`).
- **What a sleeping Linux may use is left alone.** The mark of a hibernated Linux is a swap that `lsblk` calls `swsuspend`, on any disk, also inside LVM, on eMMC storage and on a USB disk. While there is one, every btrfs is left out, and every ext4 that
  says it is in use: from the mount to the clean unmount one with a journal says `needs_recovery`, and one without a journal is not `clean` ([marks.txt](marks.txt)). An ext4 that was unmounted cleanly is mounted. The drives can be on other disks than
  the swap, so the disk plays no part. The journal says why.
- **The other way to the same drive.** Bazzite also repairs (`fsck -y`) and mounts SD cards and every SATA or USB partition with the name `steamgames` as soon as its disk is there. `tgos-wait-for-unlock`, which already stands before that, goes by the same rule while
  a Linux is hibernated ([D-443](../damaged-cards/README.md)).

`ujust check-game-drives` now looks for these causes when a folder of Steam's list is not there:

- **Another library is at the path of Steam's list,** for example after two drives with one name changed places. The check compares the numbers, says so, and names the place of the right one.
- **The library is on a mounted drive that has another place now.** It looks on the mounted drives for a folder with the same end of the path and `steamapps` in it. Nearly every library is called `SteamLibrary`, so that proves nothing. Steam gives each
  library a number (`contentid`) and writes it into its list and into the library's own folder (`libraryfolder.vdf`). With the same number the check names the new path. With another number it is another library, and is not named. Without a number to compare
  the check says that this library *may* be the one. Drives from Windows (NTFS, FAT, exFAT) are never named. If Steam's list has the new path already, the old line is a note and no problem.
- **A second Linux is hibernated** and a drive is not mounted: it says so, says to shut the other Linux down, and warns against opening the drive in the file manager. On a PC that needs longer than 1.5 seconds for the list of its drives it can't know that. It then says so, and gives no advice to open a drive (`tests/test_built_in_drives.py`). For a Linux that no longer exists it names the partition to delete. Until then the
  drive stays away at each start.
- Else today's advice comes first: mount the drive. After it comes what TGOS mounts by itself. **If a built-in ext4 or btrfs partition has no name**, it says how to give it one in the app Disks (GNOME Disks). KDE Partition Manager is not in the base; only
  its icon is. The menu words of Disks were read in the program of the base. **If a built-in drive has no partition**, it says that this one needs a place in `/etc/fstab`.

**Why the base's script was changed and not replaced.** A program of our own would have to repeat the choice of the drives, the mount options and the unit, and `ujust automounting` switches the base's service. The build has to stop at a new
script either way.

## What this does not do

- **A hibernation into a swap file is not seen**, and neither is one into an encrypted swap: no partition has the mark then. We looked at one more sign, an ext4 that says `needs_recovery` and was last mounted at `/` or `/home`. It
  is not reliable ([marks.txt](marks.txt)): a power loss leaves exactly the same marks as a sleep, and the kernel writes the new place only once a file is opened. It would take drives away after a power loss, and those are much more common.
- An ext4 that the other Linux froze for its sleep says nothing ([marks.txt](marks.txt)). Kernels can do that since 2025 (`/sys/power/freeze_filesystems`); it is off unless somebody switches it on. Such a drive is mounted.
- An ext4 that the sleeping Linux has mounted read-only does not say that it is in use, and is mounted.
- Drives in `/etc/fstab` are the player's own choice, and are mounted as before.
- The script's own limits stay: no XFS, NTFS or exFAT, nothing without a partition table.
- **The script looks once.** A swap on a disk that the kernel finds only after that is not seen. In the first try of start 5 the script ran 26 seconds before the kernel had found the eMMC storage, and the open ext4 was mounted. That was in the small VM,
  which starts the service early and is slow. On a PC the service waits until the splash screen has gone (`After=plymouth-quit-wait.service`); that this is always late enough was not shown. A disk that is found later is not mounted either, as before.
- **A drive that is left alone can still be opened with one click in the file manager.** Only the journal and `ujust check-game-drives` warn against it.
- Where only a USB disk that `lsblk` calls built-in was mounted until now, and a built-in drive of the same name was refused, the built-in one gets the plain name. A library on the USB disk then has a new path, once.
- Of two built-in drives with one name, the one that is there and may be opened at the first start of this version gets the plain name for good. When the other one, with Steam's library, is left alone then beside a hibernated Linux, or is not plugged in, its library has a new path from then on, and `ujust check-game-drives` names it.
- When the folder of a second drive is new after the update, its library has to be added to Steam once more. Before, that drive was not mounted at the start at all.
- Two ext4 drives of which one is a copy of the other, block by block, have the same UUID. Which one gets the plain name then depends on the order in which the kernel finds them. A third one is not mounted. Of two such btrfs drives only one is
  mounted, because they look like one file system on two disks. The journal says so each time.
- The check cannot know whether the missing library is on a drive that is not mounted. It says "if your games are on it".
- That Steam keeps the number of a library in both places is from our own knowledge of Steam. No library that Steam made was looked at here **[UNTESTED]**. If it were wrong, the check would say "may be this one", or give today's advice. Two
  copies of one library have the same number; it names both.
- After `ujust automounting disable` nothing is mounted at the start. The check does not ask for that, and still says that a name is enough.
- A library that is added again by its new path can leave its old path in Steam's list. What Steam does with such a line was not tried **[UNTESTED]**. Without the numbers the check goes on calling the old one missing.

## Seen

| What | Level | How |
|---|---|---|
| The changed script with stand-ins for `lsblk`, `findmnt` and `systemd-mount`: two drives with one name, another order, one that is taken out, copies, a USB disk with the same name, a btrfs over three disks, one that is refused, a list that cannot be written; a hibernated Linux on the same and on another disk, on a disk that can be unplugged, in LVM; an ext4 with and without a journal; and the check with made-up lists, mounts and drives | UNIT | `tests/test_built_in_drives.py`. 47 of its 71 tests fail on the code before this change; the others hold what must not change or must not be said |
| A disk named `steamgames` beside a hibernated Linux | UNIT | `tests/test_card_wait.py` |
| The marks of an ext4: mounted, frozen, unmounted, and mounted at another place, and one without a journal | UNIT, on a loop device | [marks.sh](marks.sh), [marks.txt](marks.txt) |
| The base's own kernel, udev, systemd 262 and service in a small VM ([small-vm.py](small-vm.py)). **The base's script** mounts the two ext4 that the hibernated Linux had open, and its btrfs, read-write, and ends at the second drive named Games: that one, the drive Bob's Games and the NVMe drive stay away | VIRTUAL | [runs.txt](runs.txt), start 1 |
| **With this change** nothing of the hibernated Linux is mounted but its ext4 that was unmounted cleanly. Both drives named Games and the drive Bob's Games are mounted. The NVMe drive is btrfs, so it is left alone too. The journal and the check say why, and the check finds the right one of four libraries with the same name. A person without rights gets kind, name and "can be unplugged" of each drive from `lsblk` | VIRTUAL | [runs.txt](runs.txt), start 2 |
| The hibernated Linux is gone and the disks come in another order: both drives named Games are where they were, and the btrfs drive is mounted. The check names the drive without a name and the one without a partition, and knows the old line of a library that is in the list twice | VIRTUAL | [runs.txt](runs.txt), start 3 |
| Only the second of the two is there: it keeps its folder. A btrfs over two disks has one folder | VIRTUAL | [runs.txt](runs.txt), start 4 |
| The hibernated Linux is on built-in eMMC storage: `lsblk` says that it can be unplugged, and its open ext4 on a SATA disk is left alone, when the storage is there before the script looks | VIRTUAL | [runs.txt](runs.txt), start 5 |
| A USB disk that `lsblk` calls built-in has the name of the built-in NVMe drive. The NVMe drive gets the plain name, with the USB disk and without it | VIRTUAL | [runs.txt](runs.txt), starts 6 and 7 |
| The whole image, with Plasma and a real login: three drives, two of them named Games, are mounted and keep their folders after the cables were changed. Beside a hibernated Linux neither its ext4 nor its btrfs is mounted, the three others are, and the journal and the check say why. After that Linux was shut down its drives are mounted too. All 11 checks passed. With version 0.1.10 eight of 11 failed: the service ended at the second drive named Games, so that one and all after it stayed away. In that run it never came to the drives of the hibernated Linux; that the base mounts them was seen in the small VM only | VIRTUAL, with KVM | [this version](whole-pc-this-version.txt), [0.1.10](whole-pc-0.1.10.txt), the case `built-in-drives-at-the-start` of `lab/edge-cases.py` |

Start 5 has two tries in `runs.txt`: for the second one the small VM waits until all disks are there. In the small VM SELinux is off, only the units that the service needs run, and the base is read over the network file system 9p. The kernel starts without the tests of its own encryption (`cryptomgr.notests`): an earlier start without KVM ended in a panic
in one of them, before it had looked at a disk.

No real second Linux was hibernated and woken again: the swap in all of these runs has only the kernel's mark (`S1SUSPEND`), and the open ext4 beside it were copied while they were mounted. The disks are QEMU's. What a real USB socket or eMMC
storage says about being unplugged was not looked at. The click path in the app Disks was read in the program, and not tried on a running TGOS **[UNTESTED]**.

## Review

A second review of the first version of this change found twelve things. Each was checked again, and all of them held. All runs above are from after the repairs.

| Found | Changed |
|---|---|
| The check said "is now at" of any folder with the same last word: a library on a Windows drive, another library, or one that hid the hibernated Linux | It compares Steam's number, says "may be" without one, never names a drive from Windows, and tells of the hibernated Linux first |
| A USB disk with the same name could take a built-in drive's folder for good | USB disks come last and are not kept |
| An open ext4 without a journal was mounted beside a hibernated Linux | Its own mark is read too |
| A Linux that was hibernated on eMMC storage was seen and ignored | The mark counts on every disk |
| A btrfs over several disks got a folder for each disk | One folder; the check counts one file system once |
| With a drive without a name, or a hibernated Linux, the advice to open the right drive was gone | It is said in every text |
| A SATA disk named `steamgames` was still repaired and mounted beside a hibernated Linux | `tgos-wait-for-unlock` says no |
| The check said that a name and ext4 are enough, also of a drive without a partition | It says "a partition", and names such a drive |
| After the advice was followed, the old line in Steam's list was called missing again | It is a note, when the numbers show that it is the same library |
| Paths were printed as for a shell (`'Bob'\''s_Games'`) | They stand in double quotation marks |
| 11 of 31 planted faults were not noticed by the tests | Tests for them, and for the repairs. Of 44 faults planted into the repaired code four were not noticed at first: two were in conditions that did nothing, which are gone, and two in things that have a test now |
| `NOTICE` did not name the base's script in `tests/fixtures/base`, and `runs.txt` had older texts | `NOTICE` has it, and all starts were run again |
