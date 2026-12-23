# Steam's folders on an SD card, made without following a link (E-600; D-300; KI-345)

2026-12-23, for the version after 0.1.10.

## Why

Bazzite mounts an SD card for games by itself, and also a disk with the name `steamgames`. Its script (`/usr/libexec/hwsupport/steamos-automount.sh`) runs as root and goes on after the mount:

- On a card with **btrfs** it makes `steamapps/downloading` and `steamapps/temp` as subvolumes without copy-on-write, and gives them to the first account. A note in the script calls this a workaround for a fault of Steam's with compression.
- On a card with **FAT, exFAT or NTFS** it can show Proton's folder from the person's home. This is off by default. An administrator turns it on in `/etc/default/steamos-btrfs`.

Root did this by the names of the folders. What lies on the card was written by whoever had it before, or by any program of the person, and the script trusted it. We read this in the script of base 45.20261221. We did not try what a card made for it could do.

## What was done

`tgos-card-folders` does the same work without trusting what lies on the card. It opens each folder by its name in the open folder before it, and refuses `steamapps` when it is a link or when something else is mounted there. The owner, the flag and the mount are set on the open folder. What it makes or deletes is named only inside an open folder of
the card, and it follows no link there. The folder in the person's home is made and opened with the person's rights.

As before, a `downloading` or `temp` that is a subvolume stays as it is, and anything else with one of these names is deleted and made anew. That includes an ordinary folder with what lies in it, and a link, but not what the link leads to.

Two things are better than before. A subvolume that stayed root's, because the card was pulled out in between, is given to the first account the next time. And a card that compresses everything by a setting of its own gets its folders too: `btrfs` refuses the flag on a folder that compresses, so that setting is taken from these two.

`image/build/card-folders.py` puts the program in the place of the base's lines. It stops the build when these lines are others, or when the script would still name something below the mount.

## What was seen

| What | Where | Output |
|---|---|---|
| Real file systems in image files: a new btrfs card, the same card again, a card from another PC with ordinary folders of root, a run that did not come to its end, a link in the place of either folder, another mount there, and Proton's folder with an ext4 card. 12 of 12 | UNIT, as root in a cloud container (Linux 6.18) | [output](on-real-file-systems.txt), [script](on-real-file-systems.sh) |
| Unit tests of the program and of the build's step, 46. All 48 planted faults are noticed | UNIT | `tests/test_card_folders.py` |
| The case `steams-folders-are-made-on-an-sd-card` with the whole image and an emulated card, with btrfs and then FAT: the folders are made and belong to the first account, what lies in them is kept, Proton's folder shows up on the FAT card, and all goes with the card. The published 0.1.9 passes the same checks: for an honest card nothing has changed | VIRTUAL, on GitHub's machines with KVM: 12 of 12 | [this build](vm/this-build.txt), [0.1.9](vm/0.1.9.txt) |

## What a person can lose

- A card on which somebody made `steamapps` itself a link, to another folder on the same card, gets no new folders any more. The old lines followed it. Steam's workaround is then missing on that card, and the journal says so.

## What was not shown

- No real card, and no Steam. That Steam uses the folders as before follows from their being the same: name, kind, flag and owner.
- What a card made for it could do with the old lines. That was read, not tried.
- The kernel still reads the card's file system, and `fsck` still runs on it as root before the mount. A fault in either is not closed by this.

A reader who had not written the change compared the old lines and the new program side by side, on new, full, read-only and foreign cards. The folders came out the same. They found the two cases above in which both left a folder of root behind, a check of the VM case that could have passed for a wrong reason, and sentences here that said too much. All of it is worked in.
