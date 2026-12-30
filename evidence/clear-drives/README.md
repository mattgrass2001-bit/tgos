# Drives in Files and on the desktop: what was seen where (E-1128 to E-1132, 2026-12-29)

What it is: [packaging/look](../../packaging/look/README.md) (the list) and [image](../../image/README.md) (names, icons, formatting). Why: [D-590](../../docs/decisions.md#d-590), [D-591](../../docs/decisions.md#d-591), [D-592](../../docs/decisions.md#d-592) and [D-593](../../docs/decisions.md#d-593).

**In short:** Files lists the drives that a person owns, each once, with a plain name and its free space. A drive that can be taken out has an icon on the desktop for as long as it is plugged in. It opens the drive and ejects it. The menu of every drive that TGOS does not run from has "Format…".

![The list of drives in Files](list.webp)

![Drives on the desktop with the menu of one, the drive open in Files, and the window that names the program that keeps it from being ejected](icons.webp)

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests: `tests/test_drive_names.py`, `tests/test_drives_on_the_desktop.py`, `tests/test_drives_format.py`, `tests/test_look_devices.py`, `tests/test_look_build.py` | the names from a made-up `/sys`; what `tgos-drives` puts on the desktop, asks udisks and refuses. 25 faults were planted one by one in an earlier state of it, and each one made a test fail | UNIT |
| A container | the pinned base's own files (Bazzite 45.20261221) with the look and the compiled parts, KWin 6.8.4 with a virtual screen, `plasmashell` and Files as an ordinary account, automated input. The drives are made up: [`tools/udisks.py`](tools/udisks.py) answers in the place of udisks | UNIT: nothing started, no drive, no graphics card |
| A container | the base's own udisks 2.12, udev, polkit and `solid-hardware6`, and `tgos-drives` as an ordinary account, on files that stand for drives (loop devices). [16 checks](udisks-2.12.txt): opening, ejecting while files are still being written, a drive that another program or another account has open, one Btrfs on two drives, files that are dropped on an icon, and [66 more](udisks-2.12-format.txt) of formatting. The kernel there has no FAT and no exFAT: a folder stands in for those | UNIT |
| A whole virtual PC | the image of this change with real udisks, udev, SELinux and file systems, on sticks, a card and disks that QEMU makes: the cases `drives-that-come-and-go` and `a-drive-is-formatted` in `lab/edge-cases.py` ([E-1130](#a-whole-virtual-pc-e-1130)) | VIRTUAL |
| A real PC with real drives | not yet | |

## The list (E-1128)

| Before | Now |
|---|---|
| "/", the system's partition under its label, TGOS's start partition, "931.5 GiB Internal Drive" | "2 TB SSD" and the other drives, each with its free space and a bar |
| a stick whose only partition is a start partition was nowhere | it is there under its label |
| "28.9 GiB Removable Media" | "32 GB USB", the size that is printed on it |

- A partition of Windows with files stays in the list, as "Windows" when it has no label. Start, reserved and recovery partitions are in no list, and Disks shows them as before.
- The card at the bar for a new drive and the list behind it say the same: "31 GB free of 31 GB", where KDE's said "28.9 GiB".
- A press on the SSD opens the home folder. The windows for opening and saving have the same list.
- Looked at in dark and light, in German and Arabic, and at 125 % and 200 %: every line is whole.
- **Speed**, measured with [`bench/uiperf.py`](../../bench/uiperf.py) and [`tools/drives.json`](tools/drives.json), drawn by the processor, five rounds: the line under the pointer changes with the first picture after 4 ms (worst 6 ms), and a
  press on a drive shows after 12 ms (worst 18 ms). The folder is there after 150 ms (worst 162 ms). The limit is 100 ms for the first picture.
- Opening Files takes 400 to 450 ms of processor time with the changed library and 400 to 440 ms with the base's own, and 44.2 MB of memory with both (four rounds each).

## The icons (E-1129)

| Tried | Seen |
|---|---|
| A drive is plugged in, and pulled out | its icon was there after 274 to 281 ms and gone after 271 to 288 ms (five rounds). 250 ms of that are a pause on purpose, for drives with several partitions |
| Two presses on the icon | the drive is mounted and opens in Files. The icon alone mounts nothing |
| Files dropped on the icon, also one called `50% [x] ü.txt` | they are copied onto the drive |
| "Eject" while a program uses the drive | the window names the program and offers "Eject" again; the drive stays open |
| "Eject" while files are still being written | the window says so and waits. Then it says that the drive can be taken out, and the icon goes |
| Mounting fails | the window says why in plain words and offers to try again |
| A blank drive | it has an icon, and its window says why nothing opens |

## Small faults of the list, repaired (E-1131)

A search for edge cases in the first version of the list found these. Each was seen before and is gone now, by unit tests or in the session:

| Before | Now |
|---|---|
| The second disk of a TGOS that lies on two disks stood in the list as a closed drive | it is in no list |
| Two equal sticks, or two SSDs with Windows, had the same words, and for up to a minute the second one had the free space of the first | the second line has the model until the drive is open, and each has its own free space |
| An open encrypted drive had its size as its name | it has the name that somebody gave it in Disks, in the list and on the desktop |
| A wrong password closed the question, and the reason stood at the end of a long technical line | "Incorrect password, please try again." |
| With letters of 16 points and more the lines ran into each other | they grow with the letters |
| A drive that is mounted in another account's private folder opened the own home folder. With Home on another drive, the system's drive had no free space | each line opens and measures its own drive |
| One drive that does not answer hid the free space of those after it | it holds up only itself |
| A stick called RECOVERY was not in the list, and neither was the system's drive for somebody who had hidden its old name | both are there |
| A small partition alone on a large disk had the size of the disk, a card reader that hangs on USB inside was "USB", RAID and LVM had technical names | "12 GB HDD", "128 GB SD", "4 TB RAID" |
| The card at the bar and "Send To" had other names than Files, and System Monitor lost one of two equal disks | the same names everywhere, and both disks |

Left: a partition that Windows named in another language than English ([KI-744](../../docs/known-issues.md)), and the question of KDE's wallet that comes before the one for a drive's password ([the help page](../../docs/when-something-goes-wrong.md) has a line about it).

## "Format…" (E-1132)

![The menu of a drive in Files, the question for a USB drive, and the dialog of Disks for a volume of a hard disk](format.webp)

| Tried | Seen |
|---|---|
| The menu of each drive in Files | the SSD that TGOS runs from has no "Format…"; a hard disk and two sticks have it |
| "Format…" for a stick with a small start partition | the question names it, its size and what is on it. Cancel has the focus. Afterward all of the stick is one empty exFAT partition, and it opens |
| A closed drive | it is opened for the question, and closed again |
| A drive with the folder that `tools/update-keys.py` makes | the question is "Format the drive with the TGOS update key?". The folder is not opened |
| A program has a file on it open, also while the question is there | nothing is written, and the window names the program |
| Another stick in its place, or a new partition on it, while the question is there | nothing is written |
| Another stick in its place while udisks waits during formatting, as it does for 20 seconds with a stick that was once part of a RAID | the second stick stays as it is, and the window says that the first was taken out |
| The second disk of a Btrfs that something uses, swap, a line in `/etc/fstab`, a mount of the administrator or of another account | refused, with the reason |
| A volume of a hard disk | Disks opens with its dialog for this partition. Its last page says that all data on the volume will be lost |
| A disk with Windows or a start partition, built in | refused |

Reviews of earlier versions, which were in no build, found five faults that could have deleted files without a clear question. They are repaired, and each repair has a unit test.

## A whole virtual PC (E-1130)

**First run, 2026-12-29:** 42 of 46 checks passed. Real udisks, udev, SELinux and file systems, a system disk, three built-in disks and up to three USB sticks (made-up drives of QEMU). The four that failed:

| Failed | Cause | Now |
|---|---|---|
| After a wrong password for an encrypted stick, "Try Again" closed the window and no new question came (two checks) | `tgos-drives` started itself a second time and ended. It runs as a unit of systemd, which stops everything in a unit with its first process | the same process goes on with the second try (`os.execv`) |
| The copy that has to be whole on a stick that was pulled out was never written | a mistake in the case | the case writes it, and compares the sums of three files |
| "Format…" in the menu of a drive in Files was not found | a mistake in the case: it looked at the icon on the desktop, and a screen reader hears nothing of a menu of Files | the case uses the mouse and the keys |

The pictures showed one more: Bazzite's notice "Unsupported filesystem" lay over the drive that TGOS had just formatted ([D-593](../../docs/decisions.md#d-593)).

**Second run, the same day, with the repairs:** [`drives-that-come-and-go`](vm/drives-that-come-and-go.txt) passed with 28 of 28 checks: icons that come and go, a file dropped on one, "Eject" with and without a program in the way, everything on the stick that was
taken out in that moment, a blank stick, an encrypted one with a wrong and then the right password, a card in a built-in reader, and a PC that was cut off with a stick in it.

**Fourth run, the same day:** [`a-drive-is-formatted`](vm/a-drive-is-formatted.txt) passed with 19 of 19 checks.

![The menu of a 4 GB USB drive in Files on the virtual PC, and the question that "Format…" asks](format-vm.webp)

- "Format…" is offered for each drive beside the system's own. It goes from all of a disk as soon as the system's Btrfs spreads to it, and both disks of the system are refused, also when the program is started by hand.
- The menu of the system's drive in Files has no such entry. The one of a stick has it, and the question names the drive, its size and what is on it. Enter is "Cancel".
- A stick that a program reads from is not formatted. Then all of it was one empty exFAT partition: 4,291,821,568 of 4,294,967,296 bytes.
- The checksums of the other disks and of the other stick were the same before and after.
- A disk with another system is refused, Disks asks about the one partition of a built-in disk, the drive with the key of the updates is named, and another stick in the place of the one that the question was about stays as it is.
- SELinux stopped nothing, and no program crashed.

The third run had failed one check of these: the notice of [D-593](../../docs/decisions.md#d-593) still came, because the change asked `lsblk` for `HOTPLUG`, which says 0 for this USB drive. It asks for the drive's `SUBSYSTEMS` now, and in the fourth run no notice came.

## Not shown

A real PC with real drives. A virtual stick takes every file at once, never breaks, and has no switch against writing. CDs, phones and cameras have no icon ([KI-744](../../docs/known-issues.md)).
