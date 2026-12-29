# A card with errors is opened, and nothing on it is changed (E-875; D-443; KI-513, KI-514)

2026-12-24, for version 0.9. It goes on from [Windows on a built-in eMMC disk](../windows-on-a-built-in-disk/README.md) and [a card waits for the unlocked screen](../card-when-unlocked/README.md), which say what the base's scripts for SD cards are.

## What the base does

The scripts run as root when an SD card is put into a built-in slot, or when a disk with the name `steamgames` comes. (A card in a USB reader with another name does not start them.) They ask nobody.

- **A card with FAT or exFAT with an error is "repaired" with `fsck -y`,** which says yes to every question. Such a card comes from a camera, a phone or a console, and an error is there when it was pulled out, or the battery was empty, while a file was written.
  On exFAT a file whose entry has a wrong checksum is deleted, and one whose list of blocks ends too early is cut at that place. FAT cuts such files too. The rest is still on the card before that, and a program that looks for lost files can find it. Then the card was mounted so that it could be written to.
- **The top folder of a card with ext4, btrfs or f2fs is set to `777`** when the person cannot write in it, also when the card holds another system, such as the one of a Raspberry Pi. That stays on the card: from then on every account of that system can rename or replace its `etc` and `usr`. With btrfs, Steam's folders were made on it as well.
- **A card is opened for the first account,** whoever is at the screen. A second person then found a card that is "mounted" and that they could not read, and could not open it another way.

A fourth fault was new, from two changes of ours that are not released: [D-271](../../../docs/decisions.md#d-271) let a built-in disk with the name `steamgames` wait for the login, and [D-440](../../../docs/decisions.md#d-440) left it to the base's other service. Both ways the disk
came to another folder than in version 0.1.10, and Steam's list of drives has the old one.

## What was done

1. **FAT and exFAT:** the base's script calls `tgos-card-check` in the place of `fsck -y`. It runs `fsck.exfat -n` or `fsck.fat -n`, which write nothing, for five minutes at most. When a repair would take something of a file away, the script mounts the card read-only, as it does by itself for the exit code "errors left".
   A notice comes when it is known what became of the mount:

   > **The card NAME has errors**
   >
   > You can read it, and nothing on it was changed. Copy what matters to you to another drive first. Then the app Disks can repair the card: choose it there, and "Repair Filesystem" in the menu of its partition. A repair can delete damaged files.

   When the kernel refuses the card, it begins with "It can't be opened, and nothing on it was changed. The app Disks can repair it". When the person was faster and has opened the card in the file manager, it asks them to save nothing new on it. About a card that was pulled out meanwhile it says nothing.
   Every card that can't be mounted is told of, also when no look found an error, without calling it damaged. For btrfs the notice says not to repair it, because `btrfs check --repair` can make it worse. The [help page](../../../docs/when-something-goes-wrong.md) has a section for these notices.
2. **What counts as harm.** `fsck.exfat -n` says it by its exit code. `fsck.fat -n` ends with 1 for every remark, so the program goes by its words (dosfstools 4.2), without the names of files in them. Harm is also:
   - a damaged first file table with a sound second one. The kernel reads only the first, takes the room of the old files for free, and new files go over them. When the damage is behind the beginning of the table, `fsck` takes the first one for the good one, and a repair cuts the files to 0 bytes. The notice then says not to press the desktop's button "Try to Fix", and leads to the help page, which names PhotoRec, a program for lost files. When `fsck.fat` itself gives up, the notice is the same;
   - an entry that `fsck.exfat` names as an error and leaves out: exfatprogs 1.4.5 ends with 0 all the same, so a line that begins with `ERROR` counts too;
   - a FAT folder whose first block is zeros, the top folder too (room that belongs to no file, and not one file with a name), and a first file table that ends too early where the second one is right (the tables differ, and room belongs to no file). Reviews found that all of them had passed as sound;
   - a look that broke off, for example because the card can't be read. The title is then the same; when the five minutes were over it is "The card NAME couldn't be checked", and the text says how to open it for writing: a very large sound card can take that long.
   The one remark of `fsck.exfat` that is no harm is that an empty file has no chain of blocks: some devices write it so, a repair would take nothing away, and the whole card was read-only for it. More than 4 MB of remarks end the look, and count as harm.
3. **A card that was pulled out while nothing was written to it** is opened as usual, for writing too. It has a mark for that, and sometimes room that belongs to no file. With a file that was just being written it is one with a harmed file: the part that is not in its entry yet would be given up. A file whose entry still has the length 0 is not noticed: nothing on the card points to its data.
4. **An SD card with ext4** has its journal played back (`fsck.ext4 -p -E journal_only`), and then `fsck.ext4 -n` looks at it. Where a repair would take a file away ("Clear?" or "Salvage?") the card is opened read-only, with the same notice ("no file on it was deleted"). Otherwise `fsck.ext4 -p` comes in the place of `fsck.ext4 -y`. At first it was `-p` alone, which ends with 4 at a damaged entry. A review found that it does not do so when a block of the table of entries reads as zeros: it deletes the names of up to 16 files and ends with 1, "repaired". btrfs, f2fs and a disk with the name `steamgames` are checked as before. A card with its lock switch on is opened read-only: `fsck.exfat -n` doesn't notice the switch, and the kernel refused to open such a card for writing. (UNIT.)
5. **The top folder** is opened to everybody, and gets Steam's folders, only when the card is as good as empty or has Steam's games on it.
6. **For another person than the first account** the card stays closed, and they open it in the file manager, without a password. When the first account is at the screen later, it opens by itself then, as soon as the other person has closed it.
7. **Beside a hibernated Linux** nothing is repaired or mounted by itself but an ext4 that was closed properly: that Linux may still have the disk open.
8. **A built-in disk with the name `steamgames`** and ext4 or btrfs is mounted during the start, at the same place as in 0.1.10. One that is plugged in later waits for the unlocked screen.

The build stops when the base's scripts are not the ones that were read, or when one of the lines that are replaced is not there exactly once.

## Seen

| What | Level | How |
|---|---|---|
| **`fsck -y`:** on exFAT it cuts the photo of the card "short" to 4096 bytes and deletes that of the card "entry"; on FAT it cuts both to 512 bytes | UNIT, by hand with the base's programs on made-up cards; the tests run the same with the test PC's, as the control | `tests/test_card_check.py` |
| `tgos-card-check` lets a sound card, one that was pulled out and one with lost room go on, and holds back one with a cut photo, a photo that was being written, a damaged entry, and a damaged first copy of the file table (its beginning, and for FAT another part) or the boot sectors, for FAT and exFAT. No byte of a card changes. The name of a card, or of a file on it, cannot bring words of its own into the notice | UNIT, the same programs (dosfstools 4.2, exfatprogs 1.2.2; the base has 1.4.5, whose exit codes were the same by hand) | `tests/test_card_check.py` |
| The two build steps on the base's real scripts, and what the result does with each kind of card | UNIT | `tests/test_card_wait.py`, `tests/test_card_folders.py` |
| **ext4:** 16 cards, three of them also with the lock switch on. When a block of entries reads as zeros, `fsck.ext4 -p` alone deletes 16 names and ends with 1. The lines that are built in now keep all names, end with 4 and open the card read-only. With each other card both have the same end: sound, pulled out (with and without a journal, with deleted, open and just begun files), entries of 0xFF or noise, a damaged folder, wrong counts | UNIT, by hand with the base's e2fsprogs 1.47.4 and cards that a real kernel (Linux 6.18) wrote on loop devices; the tests run the main case with the test PC's | [ext4-cards.txt](ext4-cards.txt), [the program](ext4-cards.py), `tests/test_card_check.py` |
| **The base alone,** with nine cards that have a damaged file or a damaged beginning. Eight are written to; the ninth, with exFAT, is too damaged at its beginning to be seen as a card with files. Each of the eight is then open for writing. With exFAT one photo is cut to 4096 bytes and one is gone. With FAT two photos are cut to 512 bytes. On the card with damage in the middle of its first table one photo keeps 13312 of 32768 bytes, and two are empty. Everybody may write in the top folder of the card with another system | VIRTUAL, a small VM with the base's own kernel, systemd, udev, udisks and scripts | [published](vm/published.txt), [the program](vm/run.py) |
| **With the change,** the same nine cards. None is written to. Seven are opened read-only, with every photo at its full size in the list, and the two with a damaged beginning stay closed. Eight bring one notice each; the exFAT card that is not seen as one brings none. A card that was only pulled out is opened as usual, the other system's card keeps the rights of its top folder, an empty card can be written to, and the disk with games is at its place | VIRTUAL, the same VM. At its end the program lets the app Disks' own repair loose on two of the cards, which is why the list of changes names these two. The notice about a damaged table was shortened after this run | [this version](vm/this-version.txt) |
| **In a whole PC with a desktop,** the same card with a cut photo is opened read-only and unchanged after four starts, with one notice. The disk with games is mounted before the login, and a second person opens a card without a password. All 13 checks passed; with version 0.1.10 seven of 13 failed, as they had to. The run is of commit b272df29, an early state of this change: the codes 5 to 7, the way with ext4, the lock switch, the notices for closed cards and the wait beside another person's card came later, and are UNIT | VIRTUAL, the whole image built from this change, with KVM | [this version](whole-pc-this-version.txt), [0.1.10](whole-pc-0.1.10.txt), the case `cards-with-errors-and-cards-of-others` of `lab/edge-cases.py` |

## Limits

- The cards are made up by [`lab/damaged_cards.py`](../../../lab/damaged_cards.py): a sound card with one photo, and one fault written into it. Real cards can have several faults at once, or a reader that gives errors itself. No real card was tried **[UNTESTED]**.
- A FAT folder that has lost a later block, and an exFAT folder whose blocks are zeros, are not noticed: the programs say no more of them than of harmless lost room, or nothing. The room of the files stays taken, so nothing is written over them, but a card can look emptier than it is.
- An ext4 card on which a block of entries reads as zeros is opened as usual the first time, because it still has the mark of a sound one. Nothing is deleted. The kernel stops writing on it when it meets the error, and the next time the card is looked at.
- When dosfstools gets other words for a harmed file, a FAT card with it is opened for writing. Nothing is repaired then either.
- A card that is opened by hand in the file manager is not checked by TGOS: `udisks` mounts it without a repair.
- `btrfs`, `f2fs` and a disk with the name `steamgames` keep the base's `fsck -y`. On f2fs it can still delete a damaged file without a question.
- A top folder that an earlier version set to `777` stays so. `sudo chmod 755` on it, while the card is mounted, brings the usual rights back **[UNTESTED]**.
- A card with ext4, btrfs or f2fs that has files on it, but none of Steam's, and whose top folder belongs to root, no longer becomes writable for the person at the top. Its folders have the rights that they were given.
- A Linux that is hibernated into a swap file or an encrypted swap is not seen.
- A card that was opened for the first account stays closed for a second person who comes to the screen later. Taking it out and putting it in again changes that.
- The desktop's button "Try to Fix" stands beside every card, also beside one that a repair makes worse. Only the notice and the help page warn against it.
- A card whose boot sectors or first file table are damaged is not opened, or shows no files, until it is repaired. `fsck -y` brought such a card back from the second copy without being asked, but only when the first sector of the table was the damaged one. With another damaged sector it took the first table for the good one and cut the files to 0 bytes; the repair of the app Disks does the same.
