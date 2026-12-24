# A card waits until the PC is unlocked (E-550; D-271; KI-318)

2026-12-23, for the version after 0.1.10.

## What the base does

Bazzite has a comfort from the Steam Deck: an SD card with games is ready as soon as it is in. Two udev rules start a script of root for it: `99-steamos-automount.rules` for every SD card (`mmcblk*`), and
`99-framework-steam-automount.rules` for every other disk (`sd*`) with the name `steamgames`. The script looks that the card came within the last 30 seconds, has `fsck` repair it, and has it mounted. Nobody is
asked, and nobody has to be there: it also happens at the login screen and while the screen is locked.

When a disk is mounted, the kernel reads the structures of its file system. These parts of the kernel are written for disks that they wrote themselves. A developer of XFS put it this way in 2018:
"There's little we can do to prevent people from exploiting flaws in the filesystem's on-disk format" ([report](https://lwn.net/Articles/755593/)). [E-484](../closed-modules/disks/README.md) closed the rare file
systems. ext4, btrfs, f2fs, FAT and exFAT have to stay open.

So somebody with a prepared card and a minute at a locked PC reaches the kernel past the lock screen. It counts most on a PC whose disk is encrypted: switched off, such a PC gives nothing away, and while it runs only the lock screen stands
between a stranger and the open disk. GNOME stopped mounting while the screen is locked [in 2011](https://mail.gnome.org/archives/commits-list/2011-February/msg07402.html), after a talk had shown the way. Bazzite's script is newer and
does not ask.

## What was done

`/usr/libexec/tgos/tgos-wait-for-unlock` waits until the session at the PC's own screen is a person's and is not locked. It asks systemd's `logind`, whose `LockedHint` Plasma's lock screen sets. The login screen counts
as locked, and so do a session that is just ending and no answer. `logind` forgets the hint when it is started again, and Plasma sends it only once, when it locks. So the program also looks whether Plasma's lock screen
(`kscreenlocker_greet`) runs for that person. When the card is pulled out, the waiting ends.

`image/build/card-wait.py` puts one line into the base's `block-device-event.sh`, after the check of the 30 seconds and before the repair and the mount. The build stops when one of the base's five files for this (three
scripts, two udev rules) is not exactly the one that we read, when another file starts one of the scripts or is a link to one, or when another udev rule names a mount.

The repair and the mount begin about two seconds after the PC is unlocked or somebody has logged in, without a question. With the screen open nothing changes. What does change: a card that is in at the start used to be
ready before the login, and now comes after it. A program that starts with the session and looks for its games at once may look too early **[UNTESTED]** with Steam.

## What this does not do

- A lock screen that is neither Plasma's nor tells `logind` is not seen. The base has only Plasma. Its edition for the desktop has no session with Steam's Game Mode.
- Whoever has the PC log in by itself and lock the screen at once (Plasma's `LockOnStart`) has a moment between the two at which nothing says "locked". A card that is in at the start can be mounted then. Read in KDE's source, not tried.
- Plasma can mount disks by itself ("Automount" in the System Settings, off by default). By its source it does not ask whether the screen is locked. Whoever switches it on is not protected by this change.
- A person with two sessions of which one is locked waits in the other one too, until both are open.
- The step at the build finds a rule by the word "mount". A program with another name that mounts would pass.
- The kernel still reads the partition table of a disk that is plugged in. udev and udisks read its name and kind in programs, but for btrfs a rule of systemd (`64-btrfs.rules`) has the kernel read the first block of the file
  system, also while the screen is locked. And `mdadm` and LVM still put a disk together that says it is a part of a RAID or a volume group.
- The drivers for USB devices themselves worked while the screen was locked. Since [E-552](../usb-while-locked/README.md) new USB devices wait too, except keyboards, mice and hubs.
- A card that was put in while the PC was locked and stays in is mounted when its owner comes back. Whoever finds an unknown card in the PC should pull it out before unlocking.
- Two disks that wait are let go at the same moment. The base's script lets only one work at a time and gives up after 20 seconds, so a long repair of the first can cost the second its mount. It is the same for two disks
  that are plugged in together with the screen open.
- Another disk that gets the same name within two seconds, while the first one's start waits, is mounted in its place after the unlocking. The base starts nothing for it as long as the first start runs, so without this it would
  not be mounted at all. The base's rules ask for the kind and the name of a disk only when they start, so a USB stick without the name `steamgames` can come in this way. Somebody has unlocked the PC by then.
- `ublue-os-media-automount.service` mounts the partitions of built-in disks at each start, before the login. It leaves out what `lsblk` calls `HOTPLUG`, and that says 0 for a USB disk when the mainboard does not say what its port is for
  ([seen in a VM](../windows-on-a-built-in-disk/README.md) on 2026-12-24). On such a PC a USB disk with ext4 or btrfs and a name that is in at the start is mounted before the login.

## Seen

| What | Level | How |
|---|---|---|
| The program waits at a locked screen, at the login screen, with nobody there, with no answer or a late one, and when only Plasma's lock screen says that the PC is locked; it ends when the screen is open or the card is gone | UNIT, with stand-ins for `loginctl` and `pgrep` | `tests/test_card_wait.py` |
| The build's step changes the base's own script by this one line, and stops at any change to the five files, at another file that starts one of the scripts and at another rule that names a mount | UNIT; and once on the unpacked base 45.20261221 | `tests/test_card_wait.py` |
| A card that is in at the start is not mounted at the login screen, and is once somebody has logged in. A disk with games that is plugged in while the screen is locked is seen and not mounted, also when `logind` has started again and has forgotten the lock, and is mounted after the unlocking. A disk that is pulled out leaves no program waiting | VIRTUAL (developer build) | [17 of 17 checks](vm/this-build.txt). [The published 0.1.9](vm/published-0.1.9.txt) fails 4 of them: it mounts both at once |

The VM case is `a-card-waits-until-the-pc-is-unlocked` in `lab/edge-cases.py`. Its SD card is QEMU's, its disk with games a USB disk that is plugged in and pulled out while the VM runs. No real card reader was tried **[UNTESTED]**.

## Review

An independent reviewer read the change, ran the program and the build's step against changed copies of the base, and compared the texts with the sources. The way itself held: the values that `loginctl` gives, the names of the
classes and the place after the check of the 30 seconds are right. What was found and changed:

- The build's step looked for four lines in the base's script and passed over other changes, for example a second start of the same program through a variable. It compares whole files now.
- After a restart of `logind` a locked PC counted as open. The program looks for Plasma's lock screen too, and the VM case does it.
- A session that is ending still counted as active.
- This page said that udev and udisks read a new disk "in programs, not in the kernel". For btrfs that is wrong.
- Six planted faults passed the tests, among them a wait of 200 seconds instead of 2 and a question to `loginctl` without a time limit. Each fails a test now. We planted 26 faults
  in the program, the step and `udev-check.py` (for D-272), and the tests notice every one.

One proposal was not taken: to stop waiting when another disk has got the same name. The list above says why.

A second reader looked at the changed program and found no way that opens a card on a locked PC in normal use. The scripts' common file was not compared yet, the VM case did not look whether a disk is mounted again after `logind`'s
new start, and five limits were missing in the list above. All of it was changed.
