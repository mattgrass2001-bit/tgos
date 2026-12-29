# Starting, recovery and going back: the cases of round 13

2026-12-24 to 2026-12-29, E-990 to E-997. Issues [KI-600 to KI-609](../../docs/known-issues.md), decisions [D-495](../../docs/decisions.md#d-495) to [D-499](../../docs/decisions.md#d-499).

**The question.** Round 13 of the edge-case search combined things that go wrong together, and round 14 read public reports of other systems. Nine of the cases found are about a start, the way back or the
rescue stick (MX-02, 04, 06, 07, 18, 23, 26, 27, 30) and one is about the update system's store (RR-09). Is each cause what the code says, and does each repair do what it should, without costing anybody a file or an account?

| File | What it is |
|---|---|
| [accounts.sh](accounts.sh), [output](accounts-with-the-bases-programs.txt) | accounts that come along to the version before (KI-601), with the base's own `useradd`, `usermod`, `chage`, `chpasswd` and `groupadd` |
| [labels.sh](labels.sh), [output](labels-with-the-bases-programs.txt) | labels after SELinux was off (KI-605), with the base's own policy, `find` and `restorecon` |
| [damaged-disk.sh](damaged-disk.sh), [output](a-damaged-disk-in-the-container.txt) | `tgos-files`, the program on the installer stick, with a real btrfs disk whose root list is damaged (KI-606) |
| [update-store.sh](update-store.sh), [small-registry.py](small-registry.py), [output](update-store-with-the-bases-programs.txt) | `ujust tgos-updates repair` (KI-609), with the base's own ostree, bootc and skopeo, a small registry, a store with sixteen kinds of damage, and one that isn't damaged |

**What the four show (UNIT: the base's programs in a container, no whole PC).**

- **Accounts.** Going back as up to 0.1.10, the second of two new accounts got the number of the lost one and read its private file. With `take_along` all seven accounts are back with their numbers, groups, numbers for
  containers and the same lines in `/etc/shadow`, the locked one and the one that ran out too. A run that ends half-way is finished at the next start; a number that belongs to somebody else is told; the three commands
  of the help page give an account made again by hand its files. A second review found five cases more, and the script shows them since then; with the program from before, each of them went wrong in the same script. (1) An account that is deleted in an older version picked in the boot
  menu stays deleted when that version is kept. (2) An account whose shell came with a package gets `/bin/bash`. (3) When the power goes in the middle of `useradd`, the next start finishes the account, and the one that ran out is locked until its end date is
  set. (4) Two builds of one version count by the order in which they came onto the PC. With the base's own ostree that order stays readable after the boot menu is turned around and a version is pinned. (5) An account whose main group is the image's `users` comes along also when
  that group stands in the newer version's `/etc/group`. A look at those repairs found one more, which the script shows as well: `kid` was deleted in the newer version and made again, with another number. The older version's `kid` could not open the folder, and
  nothing said so. It is named now, and the second command of the help page gives the folder back.
- **Labels.** Only files without a label got one. Labels that a person set on purpose (`samba_share_t`, `public_content_rw_t`) stayed, also beside a file with brackets in its name, which `restorecon` takes for a pattern (found in the second review). Without room for the note on the second half the first note stays, and the next start does both. The first half has all that a login reads; people's folders come in the background.
- **The stick.** The ordinary mount refuses the disk, `tgos-files` reads it, copies the folders and leaves the disk byte for byte as it was. A second review found 14 faults, and the output is from the repaired program (2026-12-29). The worst one:
  opening an ext4 disk with `ro,noload` was not enough. On a disk whose journal waited and whose deleted files were still open when the PC went off, the kernel freed those files, and afterward the disk didn't mount and `e2fsck -p` stopped with an
  error. The output shows both: the program now sets the disk to read-only first, and not one byte changes. It also shows ext2, a folder of 4000 photos whose list has a damaged block, a drive that is too small, a disk with films only, an encrypted
  home folder, and a disk inside the PC. A look at the repaired program found two things worth changing at once. A picture of 3 MB with one bad spot was in the copy up to that spot only; now 4096 bytes are empty, and the rest is as it was saved. And a home folder
  that somebody had copied out of an encrypted one, with its links, was called encrypted and left out; it is copied now.
- **The update system's store.** With a record gone or damaged, bootc gives no answer, and `bootc switch`, which was thought to be the way out, stops at the same record. With a list of a folder gone, bootc answers, and the next
  update stops. After the repair all of them answer, load the next version and pass `ostree fsck`. Another version stays when it is whole. Writing this test showed that an earlier form of the program cost bootc its
  notes on a whole other version, so that it gave no answer again: repaired. A second review found more faults, which the last cases show. (1) ostree takes a folder's list without content for an empty folder and reports nothing. The
  program said "Done" with such a list, the next version came with 0 of the 2 files of that folder, and ostree tidied files away that the running version uses. It now removes every list and record whose content doesn't fit its name (SHA-256) before it
  loads the version again. (2) When one of three versions was damaged, it removed the whole one too. (3) It removed the other version before it loaded the running one again. `ostree admin undeploy` tidies the store, and with the running version's
  record and a layer's gone it deleted 3 of that version's 11 files, which came back only with the load. Now a version goes only after the load, and all 11 files are there at every moment, also when the load breaks off.
  (4) When only rpm-ostree stopped, for a reason outside the store, every other version went. Now none does, and the program names the way back. (5) On a PC without damage a load that broke off left bootc without an
  answer, because the program had deleted the notes on every layer. Now only the notes of damaged layers go. (6) After the repair nothing counted the starts of the next update until the next restart; one that never starts would
  have stayed for good. The repair now notes this start as a good one when its check has passed.
  A plain update with an empty list still loses that folder: only the repair looks for it. No fault of a disk that leaves one behind was seen.
  A look at those repairs found more, and the script shows seven of them since then. (7) In the older version the repair removed the newer one with the account `kid`, which was made there. The account comes along now. (8) GRUB's count, which TGOS keeps in a start
  without an answer, stood at its end after such a repair, and GRUB would have opened the firmware's settings at every start. It is gone after the next step of TGOS. (9) Some damaged records crash `ostree admin status` and bootc. The program goes on without them.
  (10) A damaged `.origin` file beside another version's folder stops ostree and bootc. It goes. (11) rpm-ostree's own notes on the images below added packages (`rpmostree/base/N`) stopped the repair for good. (12) When TGOS's note named a second build with the same number, the program
  said to run it again, forever. It names the way out now. (13) That way out has to work in 0.1.10 too, which has no repair: `ostree admin undeploy` alone, as first proposed, left a note behind that stopped the next update, so a second command removes it.

