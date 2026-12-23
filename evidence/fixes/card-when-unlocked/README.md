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
as locked, and so does no answer. When the card is pulled out, the waiting ends.

`image/build/card-wait.py` puts one line into the base's `block-device-event.sh`, after the check of the 30 seconds and before the repair and the mount. The build stops when that script no longer looks as it did when
we read it, or when another file starts the program that mounts.

Nothing is lost: the card is mounted at most two seconds after the PC is unlocked or somebody has logged in, without a question. With the screen open nothing changes. In Game Mode there is no lock screen of
Plasma, so nothing changes there either.

## What this does not do

- **The lock of Steam's Game Mode (a PIN) is not seen.** Steam does not tell `logind` about it, as far as we know **[UNTESTED]**.
- The kernel still reads the partition table of a disk that is plugged in, udev and udisks read its name and kind (in programs, not in the kernel), and `mdadm` and LVM still put a disk together that says it is a part of a RAID or a volume group.
- The drivers for USB devices themselves work while the screen is locked. A keyboard has to.
- A card that was put in while the PC was locked and stays in is mounted when its owner comes back. Whoever finds an unknown card in the PC should pull it out before unlocking.
- `ublue-os-media-automount.service` mounts the partitions of built-in disks at each start, before the login. It leaves out what can be unplugged.

## Seen

| What | Level | How |
|---|---|---|
| The program waits at a locked screen, at the login screen, with nobody there and with no answer; it ends when the screen is open or the card is gone | UNIT, with a stand-in for `loginctl` | `tests/test_card_wait.py` |
| The build's step changes the base's own script by this one line, and stops at four kinds of change to it and at another file that mounts | UNIT; and once on the unpacked base 45.20261221 | `tests/test_card_wait.py` |
| @@SEEN550@@ | | |

The VM case is `a-card-waits-until-the-pc-is-unlocked` in `lab/edge-cases.py`. Its SD card is QEMU's, its disk with games a USB disk that is plugged in and pulled out while the VM runs. No real card reader was tried **[UNTESTED]**.
