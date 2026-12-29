# Drives in Files and on the desktop: what was seen where (E-1128 and E-1129, 2026-12-29)

What it is: [packaging/look](../../packaging/look/README.md) (the list) and [image](../../image/README.md) (names, icons, erasing). Why: [D-590 to D-592](../../docs/decisions.md#d-590).

**In short:** Files lists the drives that a person owns, each once, with a plain name and its free space. A drive that can be taken out has an icon on the desktop for as long as it is plugged in. A stick that a PC starts from can be opened, and
erased for ordinary use after a question.

![The list of drives in Files](list.webp)

![A boot stick on the desktop, open in Files, and the question before it is erased](erase.webp)

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests: `tests/test_drive_names.py`, `tests/test_drives_on_the_desktop.py`, `tests/test_look_devices.py`, `tests/test_look_build.py` | the names from a made-up `/sys`; what `tgos-drives` puts on the desktop, asks udisks and refuses. 25 faults were planted in `tgos-drives` one by one, and each one made a test fail | UNIT |
| A container | the pinned base's own files (Bazzite 45.20261221) with the look and the compiled parts, KWin 6.8.4 with a virtual screen, `plasmashell` and Files as an ordinary account, automated input. The drives are made up: [`tools/udisks.py`](tools/udisks.py) answers in the place of udisks | UNIT: nothing started, no drive, no graphics card |
| A whole virtual PC | not yet. The case is `drives-that-come-and-go` in `lab/edge-cases.py`, with real udisks, udev and file systems on made-up sticks and a card | |
| A real PC with real drives | not yet | |

## The list (E-1128)

| Before | Now |
|---|---|
| "/", the system's partition under its label, TGOS's start partition, "931.5 GiB Internal Drive" | "2 TB SSD" and the other drives, each with its free space and a bar |
| a stick whose only partition is a start partition was nowhere | it is there under its label |
| "28.9 GiB Removable Media" | "32 GB USB", the size that is printed on it |

- A partition of Windows with files stays in the list, as "Windows" when it has no label. Start, reserved and recovery partitions are in no list, and KDE Partition Manager shows them as before.
- The card at the bar for a new drive and the list behind it say the same: "31 GB free of 31 GB", where KDE's said "28.9 GiB".
- A press on the SSD opens the home folder. The windows for opening and saving have the same list.
- Looked at in dark and light, in German and Arabic, and at 125 % and 200 %: every line is whole.
- **Speed**, measured with [`bench/uiperf.py`](../../bench/uiperf.py) and [`tools/drives.json`](tools/drives.json), drawn by the processor, five rounds: the line under the pointer changes with the first picture after 4 ms (worst 6 ms), and a
  press on a drive shows after 12 ms (worst 18 ms). The folder is there after 150 ms (worst 162 ms). The limit is 100 ms for the first picture.
- Opening Files takes 400 to 450 ms of processor time with the changed library and 400 to 440 ms with the base's own, and 44.2 MB of memory with both (four rounds each).

## The icons and erasing (E-1129)

| Tried | Seen |
|---|---|
| A drive is plugged in, and pulled out | its icon was there after 274 to 281 ms and gone after 271 to 288 ms (five rounds). 250 ms of that are a pause on purpose, for drives with several partitions |
| Two presses on the icon | the drive is mounted and opens in Files. The icon alone mounts nothing |
| Files dropped on the icon, also one called `50% [x] ü.txt` | they are copied onto the drive |
| A boot stick | it opens, and a notice says that files fit on 1.1 of its 32 GB and offers "Erase and Set Up…" |
| "Erase…" in the icon's menu, in Files' menu and in that notice | one window asks. It names the drive, every partition on it that has files, and how much is on those that are open. Enter is "Cancel" |
| "Erase" | the drive has one empty exFAT partition and opens in Files; its icon has the new name |
| A program has a file open on it | nothing is erased, and the window names the program |
| The disk with the system, a drive that was pulled out while the question was open | refused |
| "Eject" while a program uses the drive | the window names the program; after "Eject" worked, the icon goes |
| Mounting fails | the window says why in plain words and offers to try again. It does not offer to erase |
| A blank drive | it has an icon, and its window says why nothing opens |

## Not shown

A whole PC, virtual or real. With made-up drives, nothing of this shows that the real udisks erases a drive without an administrator's password, that udev starts the program, that SELinux lets it work, or how an encrypted drive asks for its
password. The case for the virtual PC asks all of that. CDs, phones and cameras have no icon ([KI-744](../../docs/known-issues.md)).
