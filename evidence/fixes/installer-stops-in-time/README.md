# The installer stops before it writes, not after

2026-12-24, for version 0.9 (E-872). Decision: [D-442](../../../docs/decisions.md#d-442). Known issues: KI-508, KI-509 and KI-510 in [the list](../../../docs/known-issues.md). Three faults of the installer that a check of every step found. A review found eight more things in the repairs; they are in
[Review](#review), and the page below says how it is now.

## What Anaconda 45.30 does by itself

- **Text mode marks "Use All Space".** Whoever presses only "c" (continue) on the pages for the disk plans to erase it, with Windows on it. The graphical installer marks nothing of the kind: its page for the disk sets the plan to
  "only free space" when it is left. Nobody has to ask for text mode: Anaconda changes to it when its graphical display does not start.
- **It asks for 500 MB of free space.** That number is fixed in its code for systems that come as a container. With a gap of 5 GB it goes on, makes its partitions, and the copy stops when the disk is full. A TGOS on the disk takes
  12 GB ([0.1.8](../../M5/0.1.8/iso-by-hand/first-update.txt)).
- **It installs on a PC that started the stick the old BIOS way (CSM).** Such a TGOS has no Secure Boot, so it never meets the requirements of an anti-cheat, and nothing said so before the installation.

## What was done

| Fault | Repair | Where |
|---|---|---|
| Text mode | `clearpart --none` in the installer's defaults. Text mode then marks "Use Free Space" | `lab/iso-interactive-finish.sh` |
| Too little room | Anaconda's own two rules for the size of a partition. With less than 27.5 GiB for `/`, or 700 MiB for a `/boot` of its own, the installation cannot begin. With less than 40 GiB Anaconda warns, and it can. The check runs after the pages for the disk and before the first write, in both modes, for "Automatic", "Custom" and with encryption | `image/installer/product/etc/anaconda/conf.d/90-tgos.conf` |
| The old BIOS way, stick from our ISO | The stick has two boot menus. The one for BIOS says what to do in place of the entries that install. Enter restarts the PC, but not one from before the words. The one for UEFI is as it was | `lab/iso-interactive-finish.sh`, `image/installer/product/usr/share/anaconda/tgos-needs-uefi.txt` |
| The old BIOS way, stick with a boot menu of its own | A program that puts several ISOs on one stick can start the installer without our menu. The first script in the installer's defaults looks for `/sys/firmware/efi` and shows the same words when it is missing. Anaconda runs it before it opens a page or looks for disks, in both modes. Enter works as above | the same two files |

**Why the line for text mode is not in `image/installer/interactive.ks`:** the unattended ISO of the lab and `lab/install-cases.py` put that file after their own `clearpart --all`, and the last `clearpart` counts. The script that
finishes the ISO writes the line into the defaults, and still refuses every `clearpart` in the text that it gets.

**Why 27.5 GiB and 40 GiB:** one version takes 12 GB on the disk. An update beside it takes as much again if every file in it is new; that is an estimate, no such update was measured. Together they are 24 GB, and Steam comes on the first
start: below 27.5 GiB the installation cannot begin. The number was 28 GiB in the runs on this page. That refused a TGOS with exactly 30 GB (27.94 GiB) for `/`, which this page promised to let through; "32 GB" disks (27.2 GiB) are refused as before. 40 GiB is what Bazzite asks for and what the guide's table says. It is only a warning, because a TGOS with a smaller `/` and a partition of its own for `/home` could not be
installed again otherwise without losing `/home`. Anaconda also makes `/boot` (2 GiB) and, on a disk without one, an EFI partition (about 600 MiB). So the installation needs about 30 GiB of free space beside Windows, and from 42 GiB on
no warning comes; on an empty disk it is 31 and 43 GiB. A disk sold as "64 GB" leaves 55 GiB for `/`. One sold as "32 GB" leaves 27 GiB and is refused.

## What this does not do

- Anaconda's words are its own: "Your / partition size is lower than required 27.5 GiB." and "Your / partition is less than 40 GiB which is lower than recommended for a normal TGOS install." In text mode they stand above the list of pages, and "b" (begin the installation) answers "Please complete all spokes before continuing". The
  graphical installer, by its source, shows "Error checking storage configuration" below "Installation Destination", keeps "Begin Installation" off, and opens the sentence from the bar at the bottom of the page.
- The graphical window "Installation Options" still says that about 600 MiB are needed, because the 500 MB are in Anaconda's code and not in a setting. It opens when there is not even that much free space.
- So a disk that may be erased, but has between 600 MiB and 30 GiB of free space, gets no such window and no button "Reclaim space" in the graphical installer, only the error. The way out, by the source: open "Installation Destination"
  again, tick "Free up space by removing or shrinking existing partitions" and press Done. The window with "Delete all" comes then. No text of the installer says so.
- With nothing free at all, text mode says "Not enough free space on selected disks." It does not name the way out: "Use All Space" (it erases the disk), another disk, or a smaller Windows partition.
- In text mode the first "c" on "Partitioning Options" now says "Reverting previous configuration. This may take a moment..." and looks for the disks once more, although nobody has set anything. Anaconda does that when the plan
  has any other value than its own first one. The marked disk stays marked, and nothing is lost but the moment.
- With "LVM Thin Provisioning" in text mode, about 52 to 54 GiB of free space are refused although 51 GiB are taken: Anaconda gives `/home` a share from there on. With "Standard Partition" two gaps are refused that have 50 GiB together and of which the larger one is below about 43 GiB. Btrfs, the scheme that is marked, takes the same disks.
- With "Custom" a btrfs that is kept counts with its whole size, also when it is nearly full (KI-510).
- "Use All Space" can still be chosen in text mode, and it erases the disk without another question.
- A disk with a file system and no partition table counts as full. Text mode says "No usable disks selected." for it. "Use All Space" takes it, by the source. In the graphical installer nothing changes there.
- `inst.rescue` still works on a PC that started the old way. The stick's BIOS menu no longer offers "Rescue"; the UEFI menu does.
- An Enter that is held down for more than two seconds after the words are there still restarts the PC from the stick's BIOS menu. In the installer the two seconds begin only when no key comes anymore.
- The unattended ISO of the lab has none of this.

## Seen

VIRTUAL means here a VM in software emulation (QEMU 8.2.2, no KVM). Its installer is the real Anaconda 45.30 of Fedora 45 with TGOS's files, started from a small system of our own. The last row is
the finished ISO, on GitHub's machines with KVM.

| What | Level | How |
|---|---|---|
| Without a `clearpart` line text mode marks "Use All Space", with `clearpart --none` "Use Free Space", with a later `clearpart --all` again "Use All Space" | UNIT, Anaconda's own parser and page | [plans.txt](plans.txt), the first lines |
| Before: gaps of 5 and 20 GiB and an empty "32 GB" disk pass Anaconda's check. Now all three are an error, encrypted or not. Gaps of 30 GiB (not encrypted) and 35 GiB and an empty disk of 42 GiB get a warning. Gaps of 42 GiB (not encrypted) and 45 GiB, the lab's disk of 44 GiB and an empty "64 GB" disk get neither. "Use Free Space" removes none of Windows' four partitions, "Use All Space" removes all four | UNIT, Anaconda's own partitioning and check | [plans.txt](plans.txt) |
| "Custom" with 30000 MiB for `/` and a `/home` of its own, and a "64 GB" disk with "Standard Partition", "LVM" or "LVM Thin Provisioning" (Anaconda gives a third of it to `/home`): a warning. With 40 GiB as an error they were refused | UNIT, the same | [plans.txt](plans.txt) |
| Text mode with only the marked answers: "Use Free Space" is marked. No free space: "Not enough free space on selected disks." NTFS without a partition table: "No usable disks selected." A disk without a partition table: accepted, and written to only after "b". The refused disks were not written to | VIRTUAL, before the review | [text-mode.txt](text-mode.txt) |
| Windows and 5 or 20 GiB of free space, text mode: "Your / partition size is lower than required 28 GiB.", and "b" does not begin, although a user exists. With 35 GiB the warning about 40 GiB comes, and "b" leads to TGOS's page, the last one before the installation. Every byte of the three disks is as before | VIRTUAL, the case `too-little-free-space` | [too-little-free-space.txt](too-little-free-space.txt) |
| Text mode on a disk with Windows' three partitions and 70 GiB of free space, only the marked answers, and a user: the installer makes `/boot` and `/` in the free space. Windows' partitions have the same number, kind and place, every byte of the reserved one and of the big one (NTFS) is as before, and so are Windows' files on the EFI partition that both share | VIRTUAL, the case `text-mode-next-to-windows` up to the copy, on a small medium that holds no TGOS | [next-to-windows.txt](next-to-windows.txt) |
| The BIOS boot menu shows the words on 80 x 25 signs, as a USB stick and as a DVD, and Enter restarts the PC. With Enter pressed again and again from the start of the PC on, it still waits (7 of 7 starts; the menu before the review restarted the PC in 3 of 3). Before, it offered "Install TGOS" and began by itself after 60 seconds | VIRTUAL, SeaBIOS and GRUB 2.12 | [boot-menu.txt](boot-menu.txt) |
| The installer started the old BIOS way without that menu, in both modes: it shows the words before any page and waits, although Enter was pressed 691 and 694 times before them. The next Enter restarts the PC. The disk is as before | VIRTUAL, the case `started-the-old-bios-way`, on a small medium; what a helper of ours changed is in the file | [started-the-old-bios-way.txt](started-the-old-bios-way.txt) |
| The medium in the unit tests: the BIOS menu and the defaults have these texts, the UEFI menu loses only `inst.ks=`, and a rescue is not stopped | UNIT | `tests/test_interactive_iso.py`, `tests/test_installer.py` |
| **The finished ISO of commit `895f6843`, 2026-12-29:** 31 of 31 checks in three cases. Text mode beside a Windows marks "Use Free Space", refuses the login name that the system uses, installs, and the installed TGOS still runs four minutes after its start; Windows' partitions, every byte of its big one and its files on the EFI partition are as before. With 5 and 20 GB of free space the installation does not begin, with 35 GB it warns and could begin, and every byte of the disk is as before. Started the old BIOS way, from the stick's menu and without it, it says what to do, waits, and writes nothing | VIRTUAL, KVM, the whole medium | [finished-stick.txt](finished-stick.txt) |

**The graphical installer was not seen with this change.** In our small system its display did not start, and Anaconda changed to text mode by itself. Its source was read: three places in Anaconda look at the value that the line sets, the
page for the disk of text mode, the one of the graphical installer and the partitioning itself. The graphical page sets the same value ("only free space") by itself each time it is left. Which disk is marked, and whether the page counts
as answered, does not depend on it. The rule for the size is in the check that both modes share.

Anaconda gives the EFI partition that it shares with Windows the name "EFI System Partition" in the partition table, as it did before. Windows does not go by that name.

The cases for the finished ISO are `text-mode-next-to-windows`, `too-little-free-space` and `started-the-old-bios-way` in `lab/install-cases.py`. The second and the third ran first to their end on the small medium, the first as far as the
table says; it got two repairs by it: TGOS's page comes in two parts on a small console, and the name of the EFI partition may change. All three passed on the finished ISO on 2026-12-29. No real PC was tried **[UNTESTED]**.

## Review

A second look at the first version, on the same day, tried to break it. We checked each finding again. All eight held, one of them with another cause.

| Found | What is different now |
|---|---|
| One Enter from before the words, for example a second press in the firmware's boot menu, restarted the PC as soon as they were there. That was so in the stick's menu and in the installer, and nobody could read them | Both throw away what was pressed before the words. The case in the lab presses Enter all the time until they come |
| 40 GiB as an error refused installations that worked: a TGOS with 30 GB for `/` over itself with its `/home` kept, and a "64 GB" disk with LVM or standard partitions. The lab's own case 11.10 had been enlarged for it | An error below 28 GiB, a warning below 40 GiB. Case 11.10 is as it was |
| The case `started-the-old-bios-way` had passed only with the lab's IOMMU turned off by a helper of ours, and this page did not say so. With the IOMMU QEMU had ended with a segmentation fault | A start the old BIOS way has no IOMMU in the lab, and `LAB_IOMMU=off` turns it off for the rest. The case ran again without that helper's part. The cause is not SeaBIOS: QEMU 8.2.2 ended the same way in one of six starts with UEFI. We have seen it only in software emulation, and GitHub's machines have KVM |
| The unit tests did not notice 11 of 26 faults that were planted, among them an installer that does not wait for Enter, and a comparison of Windows' partitions that compares nothing | The installer's stop runs in the test on a terminal of its own, and the comparison runs with real programs on small disks. 29 planted faults, the eleven among them, are all noticed |
| In the graphical installer nothing names the way out for a disk that may be erased and has some free space | Said above, under "What this does not do" |
| Text mode looks for the disks a second time, and the record had left that line out | Said above and in the record |
| The words had no end for a PC without UEFI | They have a fourth step |
| Two places gave two sizes for an update, neither with a measurement | One size, and it is called an estimate |

The installer was also started the old BIOS way on a normal screen, without a serial console, where the graphical installer would open next, once in the review and once more with the repair (VIRTUAL). Enter was pressed one time while
"Starting installer, one moment..." stood there. The words were complete, no page opened, and 40 seconds later the PC still waited; before the repair it was restarting by then
([record](started-the-old-bios-way.txt), at the end).

The runs for the review showed one more fault in the new cases. In software emulation the serial port sometimes sends a letter twice ("Usser creation"), and a case then waited for a page that was there already. The cases read such a line now.
