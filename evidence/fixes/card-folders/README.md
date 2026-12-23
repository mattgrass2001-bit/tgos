# Steam's folders on an SD card, made without following a link (E-600; D-300; KI-345)

2026-12-23, for the version after 0.1.10.

## Why

Bazzite mounts an SD card for games by itself, and also a disk with the name `steamgames`. Its script (`/usr/libexec/hwsupport/steamos-automount.sh`) runs as root and goes on after the mount:

- On a card with **btrfs** it makes `steamapps/downloading` and `steamapps/temp` as subvolumes without copy-on-write, and gives them to the first account. A note in the script calls this a workaround for a fault of Steam's with compression.
- On a card with **FAT, exFAT or NTFS** it can show Proton's folder from the person's home. This is off by default. An administrator turns it on in `/etc/default/steamos-btrfs`.

Root did this by the names of the folders. What lies on the card was written by whoever had it before, or by any program of the person, and the script trusted it. We read this in the script of base 45.20261221. We did not try what a card made for it could do.

## What was done

`tgos-card-folders` does the same work without trusting a name on the card. It opens each folder once, by its name in the folder before it, refuses a link and another mount, and then uses the open folder for everything: the subvolume, its flag, its owner and the mount. The folder in the person's home is made and opened with the person's rights.

`image/build/card-folders.py` puts the program in the place of the base's lines. It stops the build when these lines are others, or when the script would still name something below the mount.

## What was seen

| What | Where | Output |
|---|---|---|
| Real file systems in image files: a new btrfs card, the same card again, a card from another PC with ordinary folders of root, a link in the place of either folder, another mount there, and Proton's folder with an ext4 card. 10 of 10 | UNIT, as root in a cloud container (Linux 6.18) | [output](on-real-file-systems.txt), [script](on-real-file-systems.sh) |
| Unit tests of the program and of the build's step, 41 | UNIT | `tests/test_card_folders.py` |
| @@SEEN600@@ | | |

## What was not shown

- No real card, and no Steam. That Steam uses the folders as before follows from their being the same: name, kind, flag and owner.
- What a card made for it could do with the old lines. That was read, not tried.
- The kernel still reads the card's file system, and `fsck` still runs on it as root before the mount. A fault in either is not closed by this.
