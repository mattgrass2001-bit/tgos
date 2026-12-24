# What TGOS 0.9 has to pass

0.9 is the version after 0.1.10; where a document says "the version after 0.1.10", it means this one. It is released when everything that the project can test by itself
is tested and passes: every case below is **shown**, and the [release criteria](#release-criteria) hold on the version that is released. Only the seven days without a restart are
measured once, before it, and not repeated ([rule 5](#when-testing-ends)).

The list was set on 2026-12-22 for version 1.0, together with one principle: **test combinations of failures**. A PC may survive a network outage, a full disk and a
failed update one at a time and be beyond recovery when all three happen together. On 2026-12-23 it was divided ([D-199](decisions.md#d-199)). What can be tried in a VM or
in a test, well enough to judge it, is required for 0.9 and stands here. What needs a graphics card, a game, an account or more PCs stays for 1.0:
[release-criteria-1.0.md](release-criteria-1.0.md). 0.9 names those things as not shown.

This page is the home of the list and of each case's state. The evidence is in the records it links to.

## What is left

Every case that is not shown yet is in this table, and nothing else is.

| Cases | What is missing | How it ends |
|---|---|---|
| 5.13 | Seven days without a restart | runs in a VM since 2026-12-22, until about 2026-12-30 |

After that only the [last pass on the version itself](#when-testing-ends) is left, and one look at a real chip before `stable` moves: two attestations of 0.9 on the development PC ([roadmap](roadmap.md) task 15, case 8.13).

## How to read the tables

**Priority:** P0 blocks a release, P1 is high, P2 is additional. The cases of sections 5 and 9 to 11 were given no priority.

**Where a case can be run:**

| Mark | Meaning |
|---|---|
| U | in the unit tests or with real programs on one machine, without a virtual machine |
| V | in a lab VM. Everything that destroys something (power cuts, firmware settings, encryption, interrupted writes) runs only there |

**State:**

| State | Meaning |
|---|---|
| **shown** | tried, with the expected result, at the level given ([levels](status.md#verification-levels)). For a case marked V, UNIT alone is "partly" |
| **partly** | a part was tried; the row says which part is left |
| **to run** | not tried. A case marked V goes into the lab's queue ([what the lab has to run](#what-the-lab-has-to-run)) |
| **open** | tried or read, and TGOS does not do what the case asks. The row names the known issue |

E- numbers are rows of [DEVELOPMENT.md](../DEVELOPMENT.md) section 4, KI- numbers are in [known-issues.md](known-issues.md), D- numbers in
[decisions.md](decisions.md). "Edge record" is [evidence/edge-cases-1.0](../evidence/edge-cases-1.0/README.md).

## 1. Boot, shutdown and recovery

| No. | Pri. | Case | Run | State |
|---|---|---|---|---|
| 1.1 | P0 | Power loss in the first start after an update, and again during the automatic way back | U, V | **shown** (UNIT, E-352): the power cut before every single write of GRUB, greenboot and TGOS, up to three times in a row, ends in a working version. Before D-176 the PC could start the broken version for good (KI-207). GRUB's part was compared with the real GRUB (VIRTUAL, 240 starts). With the image's real programs the power went at every moment from the restart into an update to the end of its first start, for a good one, one that never starts and one that fails its check, and once more in the start after it (UNIT, E-450): the PC always came to a login in a version that works. In a VM the power went at random moments after the restart, up to three times in a row, with an update that works and with one that never starts: each time the PC came back by itself in a version that works (VIRTUAL, E-453, [good](../evidence/update-recovery-edges/out/vm/cuts-with-a-good-update.txt), [broken](../evidence/update-recovery-edges/out/vm/cuts-with-a-broken-update.txt)) |
| 1.2 | P0 | The disk password's prompt waits for six hours. Does the count of starts take the update back? | V | **shown** (VIRTUAL, E-427, [output](../evidence/edge-cases-1.0/out/password-prompt-12-hours.txt)): the prompt of the real kernel and TGOS's initramfs waited twelve hours and took the password. It has no time limit, and nothing behind it has one. The count does not take the update back: GRUB counts a start once, before the prompt (E-353). This was a small encrypted disk without TGOS on it |
| 1.3 | P0 | The previous version does not start either when the way back happens | U, V | **shown** (UNIT, E-352): no order of entries helps; a version chosen in the boot menu that works again stays. After an extra package a third, older version is kept (E-314). With the image's real programs the PC rests in the version that starts, and is healthy again once its check passes (UNIT, E-450). In a VM an update that never starts, and then the version before with a failing check: the PC rests in the version that starts, and is healthy once its check passes (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/neither-version-passes.txt)). A PC with a single version, whose check fails, stays in the system, while 0.1.8 ends on the firmware's page (VIRTUAL, E-363, [output](../evidence/edge-cases-1.0/vm/a-single-version-that-fails-its-check.txt), [0.1.8](../evidence/edge-cases-1.0/vm/a-single-version-that-fails-its-check-0.1.8.txt)) |
| 1.4 | P0 | General mode right after an update, before Protected Gaming Mode ever started | U, V | **shown** (UNIT): the count is about the version, not the mode, and the first protected start is counted too (D-135, D-176). The same with the image's real programs, also for an update that fails its check (UNIT, E-450). The same in a VM, and General mode chosen and taken back before the restart (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/general-right-after-the-update.txt)) |
| 1.5 | P0 | An older version is chosen in the boot menu while the way back is pending | U, V | **shown** (UNIT, E-352, and with the image's real programs, E-450; VIRTUAL for a version chosen during a count, before D-176, E-273). With 0.1.8 as the older version, the choice becomes the default (D-135). VIRTUAL with D-176 and 0.1.8 as the older version, once ([records](../evidence/fixes/count-next-starts/vm-d176/README.md)): the choice became the default. With D-176 in both entries the older version was chosen after two stopped starts of an update; it runs and stays (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/older-version-chosen-while-the-way-back-is-pending.txt)) |
| 1.6 | P0 | A BIOS update resets the firmware settings and the boot order | V | **shown** (VIRTUAL, E-451), with a TGOS update pending in the same restart: the boot entry comes back by itself, and the screen that helps with the kernel's key opens by itself. In 0.1.8 it does not while an update is pending (KI-251). Its first start after that passed its check, and the next restart was an ordinary one |
| 1.7 | P1 | Power loss while the PC shuts down with a loaded update | U, V | **shown** (UNIT, E-352, before every write, and with the image's real programs at every moment of the shutdown, E-450; VIRTUAL for a shutdown during the update, E-202). In a VM the power went at a random moment, 3 to 42 s after the restart was asked for, up to three times in a row, in five rounds: each time the PC came back by itself with a passed check (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/cuts-with-a-good-update.txt)) |
| 1.8 | P1 | The screen that enrolls the kernel's key is cancelled again and again | V | **shown** (VIRTUAL, E-451): cancelled six times in five ways, with an update pending. The help opens again after each, and the seventh time the key was enrolled. The count of starts goes on meanwhile, so the version before starts then |
| 1.9 | P1 | The PC starts without a monitor, which is connected five minutes later | V | **shown** (VIRTUAL, E-429, [output](../evidence/edge-cases-1.0/vm/a-start-without-a-monitor.txt)): the start passes its check without one, the login screen is there when the monitor comes, and a cable pulled later leaves the desktop as it was. How a real graphics card notices a monitor is not in it: 1.0 |
| 1.10 | P1 | The clock chip's battery dies and the clock says 2001 | U, V | **shown** (UNIT for the attestation, E-350). In a VM the clock chip said 2001 and then 2035, and nothing set the clock: both starts passed their check, and `tgos status` and the next update worked (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/wrong-clocks.txt)) |
| 1.12 | P2 | The power button at every stage of the start | V | **shown** (UNIT with the image's real programs, E-450): a power-off at nine moments of an update's first start; the next start is an ordinary one. After four such starts in a row the version before runs, as D-112 says. The button itself, pressed at nine moments of a start (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/power-button-at-every-stage.txt)): in the first 25 s nothing listens to it yet, and the PC goes on; later it shuts down. The next start was an ordinary one each time |

1.11 needs real firmware ([1.0](release-criteria-1.0.md#cases)).

## 2. Updates and packages

| No. | Pri. | Case | Run | State |
|---|---|---|---|---|
| 2.1 | P0 | The internet goes at 99.9 % of an update, then a restart | V | **shown** (UNIT with the image's real programs, E-450): the network goes at 99 % of the last piece, then a restart: the version that ran still runs, and the next daily update arrives. The same in a VM (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/network-goes-at-99-percent.txt)) |
| 2.2 | P0 | The disk is full between the download and the deployment | V | **shown** (UNIT with the image's real programs, E-450): with no room, 50 MB or 700 MB left, and with a disk that fills up between the update and the restart, a version that works runs, and the update arrives once there is room. The person is told (KI-250). In a VM with 0 bytes free the start-up check failed, and after four such starts the PC would leave a good version (VIRTUAL, E-453): fixed (KI-252, KI-253, UNIT, E-454). With the fixes, in a VM with 12 KB free: the check passes, the PC keeps its version, and the update arrives with room again (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/full-disk.txt)). Again with the final check of what SELinux refuses (nothing of it): 22 of 22 checks (VIRTUAL, E-424), and on the developer build of 0.1.10 (VIRTUAL, E-504, [output](../evidence/M4/0.1.10/cases/release-build/full-disk.txt)) |
| 2.3 | P0 | `/boot` is full while the rest has room | U, V | **shown** (UNIT, E-352): with a boot menu that cannot be written, each count still ends in the version that works. With a really full `/boot` and the image's real programs the PC keeps its version (UNIT, E-450); that nobody was told is fixed (KI-250, D-210), and the page Updates names the step (UNIT, E-760). In a VM with a `/boot` without a free byte the same, and with room again the update arrived (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/full-boot-partition.txt)) |
| 2.4 | P0 | An update by hand at the moment when the daily one starts | U, V | **shown** (UNIT with the image's real programs, E-450): the daily update, `bootc upgrade` and `rpm-ostree upgrade` at the same moment end in one loaded update that runs. TGOS's own programs wait for each other (UNIT, E-087). The same in a VM (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/three-updaters-at-once.txt)) |
| 2.5 | P0 | An extra package does not fit the new base | V | **shown** (UNIT with the image's real programs, E-450): the update is refused, the PC keeps its version with the package, and says so; without the package the update arrives. The same in a VM (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/an-extra-package-does-not-fit.txt)) |
| 2.6 | P0 | Five versions are skipped | U, V | **shown**: from 0.1.6, the oldest published version that updates by itself, straight to the newest, and to the one after it (UNIT with the image's real programs, E-450); agents and verifiers from 0.1.6 to now work with each other (UNIT, E-350); one version skipped in a VM (E-145). In VMs 0.1.6 and 0.1.8, with a clock in 2001, went straight to the newest build, which came back from an update that never starts and took the one after it (VIRTUAL, E-453, [0.1.6](../evidence/update-recovery-edges/out/vm/from-0.1.6-to-the-newest.txt), [0.1.8](../evidence/update-recovery-edges/out/vm/from-0.1.8-to-the-newest.txt)). The old versions themselves do not come back from an update that never starts (KI-10): the person chooses the older version in the boot menu, which stays and takes the newest ([0.1.6](../evidence/update-recovery-edges/out/vm/from-0.1.6-one-that-hangs.txt), [0.1.8](../evidence/update-recovery-edges/out/vm/from-0.1.8-one-that-hangs.txt)). 0.1.9 does come back by itself, after four starts (VIRTUAL, E-504, [output](../evidence/M4/0.1.10/cases/release-build/an-old-version-loads-one-that-hangs.txt)). 0.1.8 went straight to the developer build of 0.1.10 in the same way, past 0.1.9 (VIRTUAL, E-504, [to the newest](../evidence/M4/0.1.10/cases/release-build/from-0.1.8-an-old-version-takes-the-newest.txt), [one that hangs](../evidence/M4/0.1.10/cases/release-build/from-0.1.8-an-old-version-loads-one-that-hangs.txt)) |
| 2.7 | P0 | An update writes data that the version before cannot read | U, V | **shown** (UNIT, E-354): 0.1.8 reads the list of failed versions that this tree writes, and 0.1.6 to 0.1.8 verify an attestation that it saved. The two newer notes have no older reader. Data of apps and games is the person's own; no version of TGOS changes it |
| 2.8 | P1 | GitHub cannot be reached for 30 days | U, V | **shown** (UNIT with the image's real programs, E-450): a registry that is down, answers with errors, or is gone with the whole network: each daily update fails and says so, the PC starts as usual, and the first update after that arrives. A failed update is tried again (UNIT, E-327). In a VM the internet was gone while the clock went on 31 days: the PC starts as usual, and the update arrives once the internet is back (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/a-month-without-the-internet.txt)). 30 real days were not waited. After two weeks without an update that worked a notice says why (UNIT, E-760, [D-387](decisions.md#d-387)) |
| 2.9 | P1 | The network changes from one card to another in the middle of a download | V | **shown** (UNIT with the image's real programs, E-450, two network cards): the update went on over the other card some minutes later, and ran after the restart. In a VM it went on over the other card and was loaded six minutes after the change (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/another-network-card-in-the-middle.txt)) |
| 2.10 | P1 | From the NVIDIA edition to the desktop edition with an update pending | V | **shown** (UNIT with the image's real programs, E-450): on the NVIDIA edition with its next update loaded, the desktop edition was asked for: it runs, the NVIDIA version that ran is the way back, and the desktop's updates arrive (VIRTUAL without a pending update, E-041, E-144). The same in a VM (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/to-the-other-edition-with-an-update-pending.txt)), and on 0.1.10's build (E-504, [output](../evidence/M4/0.1.10/cases/release-build/to-the-other-edition-with-an-update-pending.txt)) |
| 2.11 | P1 | A package is installed, removed and installed again before a restart | U, V | **shown** (UNIT: random histories of packages, updates and ways back, E-314, and again with D-176; and with the image's real programs, E-450, case 11.6). In a VM as part of case 11.6 (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/zombie-update.txt)) |
| 2.12 | P1 | Three days of sleep with a loaded update | U, V | **shown** (UNIT: a hibernation with a loaded update keeps the count, E-352; the checks run again after a sleep, E-351). In a VM three sleeps with a loaded update, which then started (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/sleep-with-a-loaded-update.txt)). The sleeps took a minute each, not three days |
| 2.13 | P2 | A release comes out while the one before is being downloaded | V | **shown** (UNIT with the image's real programs, E-450): the newer version arrived whole and ran. The same in a VM (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/a-release-during-a-download.txt)) |

## 3. Hardware and storage

| No. | Pri. | Case | Run | State |
|---|---|---|---|---|
| 3.1 | P0 | Two equal disks during the installation | V | **shown** (VIRTUAL, E-418, [VM](../evidence/edge-cases-1.0/vm/README.md)): the installer marks no disk by itself, and shows each one's free space, and its serial number when the pointer rests on it. An installation on the second leaves every byte of the first as it was, and the PC starts healthy when the two change places. Two different disks: VIRTUAL (E-052) |
| 3.2 | P0 | A shared EFI partition that is nearly full | U, V | **shown** (VIRTUAL, E-365, E-368, [VM](../evidence/edge-cases-1.0/vm/README.md), KI-230): with 3 MB free the installer of 0.1.8 broke off at the very end; the one of 0.1.9 stops before it changes a file there and says how much is missing. A later boot loader that does not fit is put off, and the PC goes on with the one it has. An old Linux's folder on that partition: UNIT, E-226 |
| 3.3 | P0 | The installation stick is pulled out halfway | V | **shown** (VIRTUAL, E-417, [output](../evidence/edge-cases-1.0/vm/the-stick-is-pulled-out.txt)): pulled out after 0.5 GB and after 6 GB, the installer stops with an error, the other disk is byte for byte as before, and the next try works on the half-written disk. The screen shows program errors then; the [installation guide](install-and-recovery.md) says what to do |
| 3.4 | P0 | The drive with the games disappears | V | **shown** (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)), without a game: a drive in `/etc/fstab` goes while a program reads it; the system, `tgos status` and the next start without the drive go on |
| 3.5 | P0 | A Windows with BitLocker on another disk | V | **shown** (VIRTUAL, E-417, [VM](../evidence/edge-cases-1.0/vm/README.md)): an installation on another disk and three starts, one of them in General mode, leave every byte of a disk with a BitLocker partition as it was. Every advice that touches firmware settings warns about BitLocker (UNIT, E-134). Whether Windows asks for its recovery key afterwards needs a Windows, and is not shown |
| 3.6 | P1 | The installation was cloned to a larger disk, and both are connected | V | **shown** (VIRTUAL, E-410, [VM](../evidence/edge-cases-1.0/vm/README.md)), with a flaw that stays (KI-231): the starts and an update work with both disks and then without the copy, but in some starts `/boot` came from the copy. 0.1.9 says so at each login (UNIT, D-195), and 0.9 names both disks by model and size (UNIT, E-760) |
| 3.7 | P1 | A new motherboard with the old TGOS disk | U, V | **shown** (UNIT: another TPM and another board are judged anew, nothing is inherited, E-350; VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md): with another TPM the next start is healthy and is judged anew) |
| 3.8 | P1 | The memory size changes between loading and starting an update | V | **shown** (VIRTUAL, E-411, [VM](../evidence/edge-cases-1.0/vm/README.md)): loaded with 6 GB, started with 3 GB, and back |
| 3.9 | P1 | A disk returns read errors now and then | V | **shown** (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): 4,000 places of the system's disk that fail once each: the PC works on, `tgos status` too, and btrfs counts the errors. The disk check that would warn is UNIT (E-124) and PHYSICAL for good disks (E-340). Nobody is told of btrfs's count ([KI-425](known-issues.md)) |
| 3.10 | P1 | A USB hub with keyboard, mouse, sound and storage goes at once | V | **shown** (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): the hub goes while the stick is written to, and the system goes on, also at the next start without it |
| 3.11 | P1 | 8 GB of memory and no swap | V | **shown** with even less (VIRTUAL, E-411, [VM](../evidence/edge-cases-1.0/vm/README.md)): an update starts with 3 GB of memory, and the next one loads there without swap. No game was run in it |
| 3.12 | P2 | More than ten disks | V | **shown** (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): a healthy start with twelve more disks |

## 4. Graphics and games

The other cases of this section need a graphics card ([1.0](release-criteria-1.0.md#cases)).

| No. | Pri. | Case | Run | State |
|---|---|---|---|---|
| 4.10 | P1 | Two Windows programs run at once, each with another version of Proton | V | **shown** (VIRTUAL, E-429, [output](../evidence/edge-cases-1.0/vm/two-protons-at-once.txt)) with UMU-Proton and GE-Proton at the same moment and programs that draw nothing in 3D. Two games: 1.0 |

## 5. Everyday use

| No. | Case | Run | State |
|---|---|---|---|
| 5.1 | The wireless keyboard's battery is empty at the disk password | V | **shown** (VIRTUAL, E-427): the prompt has no time limit, and after twelve hours without a key it took the password |
| 5.2 | A user name with accents, spaces or other scripts, where supported | U | **shown** (UNIT, E-354): the base refuses such account names (`jürgen`, `max muster`, `юзер`), so nobody can choose one; TGOS's programs work in a home folder with such a name, in three locales |
| 5.3 | Another keyboard layout, and special characters in the disk password | V | **shown** (VIRTUAL, E-367, [VM](../evidence/edge-cases-1.0/vm/README.md)): an encrypted installation from the ISO with a German keyboard starts with its password, which holds special characters, typed by the keys' places. E-361 for the prompt alone: with a German, a French and an American keyboard, in Plymouth's picture and in text, a password with `ä`, `€`, `@` and `é` typed by the keys' places opens the disk; the keys of the wrong layout do not |
| 5.4 | The language is changed after the installation | U, V | **shown** (UNIT: every shell script of TGOS reads other programs' output in one fixed language, and a test keeps it so; VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md): starts in German and in Turkish are healthy, with the same verdict) |
| 5.5 | Two desktop sessions at once | U | **shown** (UNIT, the image's own systemd and Plasma, E-359): both desktops, their TGOS programs and dashboards run side by side, and one goes on when the other logs out. Switching at one screen is 5.6 |
| 5.6 | Another person logs in at the screen while a program of the first one runs in full screen | V | **shown** (VIRTUAL, E-429, [output](../evidence/edge-cases-1.0/vm/another-person-at-the-screen.txt)) with a program drawn in software: it goes on behind the second person's desktop and is there again afterwards. A game on a real card: 1.0 |
| 5.7 | Sleep while a Flatpak is installed | V | **shown** (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): the PC sleeps in the middle of the download of a Flatpak of 40 MB, and it is there with every file afterwards |
| 5.8 | The home folder is full | U, V | **shown** (VIRTUAL, E-366, E-424, E-426, [VM](../evidence/edge-cases-1.0/vm/README.md); UNIT, E-360; KI-229): with 0 bytes free the login screen and the desktop of 0.1.8 did not open. Those of 0.1.9 do, the login screen in 110 of 118 starts; in the other 8 systemd's journal service hung on the full disk (KI-235). With the fix for 0.1.10 (D-198) the login screen opened in 120 of 120, and on the developer build of 0.1.10 in ten of ten; the desktop opened too (VIRTUAL, E-504, [outputs](../evidence/M4/0.1.10/cases/README.md)). A running desktop goes on when the disk becomes full, and every setting is there again once there is room (UNIT). On TGOS the home folder shares one file system with the system, so the whole PC is case 2.2 |
| 5.9 | KDE's compositor restarts behind a full-screen program | U | **shown** with a program drawn in software (UNIT, the image's own Plasma, E-359): another compositor after 0.3 to 0.4 s, three times, in the same session. The X11 program in front ends, and so does the dashboard; both can be opened again. A real graphics card: 1.0 (4.3) |
| 5.10 | Every sound device goes while a program plays and records, and comes back | V | **shown** (VIRTUAL, E-429, [output](../evidence/edge-cases-1.0/vm/the-sound-devices-go.txt)) with programs that stand in for the call: both live through it and use the devices again. A real call: 1.0 |
| 5.11 | Two controllers with the same identifiers | V | **shown** with made-up controllers (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): both are there, the person may read both, and a button belongs to one of them only |
| 5.12 | No internet in the first week | V | **shown** (VIRTUAL, E-456, [output](../evidence/edge-cases-1.0/vm/the-first-week-without-the-internet.txt)): from the installation on, without the internet at seven starts on seven days, and then with it. A PC that had been online before went through a month without it (2.8) |
| 5.13 | Seven days without a restart | V | **partly** (VIRTUAL, E-422, [VM](../evidence/edge-cases-1.0/vm/five-hours-without-a-restart.txt)): five hours with the desktop open, nothing grows but a little memory. The seven days run since 2026-12-22 in a VM that moves from machine to machine ([D-197](decisions.md#d-197), E-425) |
| 5.14 | The time zone changes while an update is scheduled | U | **shown** (UNIT, the image's own systemd, E-354): the timer moves to 4 o'clock of the new zone without a restart |
| 5.15 | A network folder with games that cannot be reached at the start | V | **shown** (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): with an NFS and a Windows share that do not answer, both without `nofail`, the desktop's target is reached after 18 s and the start is healthy. systemd gives the NFS share up after 45 s, in the background (0.1.10's build, [output](../evidence/M4/0.1.10/cases/release-build/a-network-folder-that-is-not-there.txt)) |
| 5.16 | The dashboard is started 30 times at once | U | **shown** (UNIT, real GTK, E-351): one window, one process at the end |

## 6. Secure Boot and TPM

| No. | Pri. | Case | Expected | Run | State |
|---|---|---|---|---|---|
| 6.1 | P0 | The TPM stops answering after a good result | the result no longer counts | U | **shown** (UNIT, E-350; a silent TPM ends the result in `tgos status` and the dashboard, KI-204) |
| 6.2 | P0 | Secure Boot's settings change between two starts | judged anew | U | **shown** (UNIT, E-350; PHYSICAL for one start with Secure Boot on, E-064) |
| 6.3 | P0 | The TPM is cleared or taken over after the installation | validated again | U | **shown** (UNIT, E-350). The development PC's TPM is never cleared |
| 6.4 | P0 | The firmware's log is cut short or unreadable | never a pass | U | **shown** (UNIT, E-350: cut between any two events; earlier E-218, E-247) |
| 6.5 | P0 | A certificate that was trusted is revoked | the documented rule | U | **shown** (UNIT: programs on Microsoft's list, E-155; TPM certificates, E-237) |
| 6.6 | P0 | A firmware update changes the measurements | explained, not trusted by itself | U | **shown** (UNIT, E-350) |
| 6.7 | P0 | A virtual TPM that behaves like a real one | stays classified as virtual | U, V | **shown** for a remote verdict (UNIT, E-350; VIRTUAL in every release run), and for `tgos status` in an ordinary VM with systemd's answer replaced by "none" (VIRTUAL, E-691, [D-355](decisions.md#d-355)); a VM that systemd really misses was not tried. A VM that shows no sign at all is a limit that 0.9 names (KI-42, KI-395), and [1.0](release-criteria-1.0.md#limits-that-09-names) |
| 6.8 | P1 | The TPM is busy during the start | a few tries, and an honest state | U | **shown** (UNIT, E-350, KI-204) |
| 6.9 | P1 | The maker's certificate service is down | the missing check is explained | U | **shown** (UNIT, E-350, KI-203) |
| 6.10 | P1 | Hundreds of enrolled certificates | bounded time and memory | U | **shown** (UNIT, E-350) |
| 6.11 | P1 | The TPM's firmware is updated | read again | U | **shown** (UNIT): the version is read anew at each look, the notes of the old one go and nothing of it stays; versions with known faults are named (E-102). An update that also gives the TPM new keys is a new TPM (3.7) |
| 6.12 | P1 | Certificates cannot be judged because the clock is wrong | the doubt is named | U | **shown** for the PC's clock (UNIT, E-350, KI-200). A verifier cannot tell that its own clock is wrong (D-175) |

## 7. Protected Gaming Mode while it runs

| No. | Pri. | Case | Run | State |
|---|---|---|---|---|
| 7.1 | P0 | The dashboard ends while a game runs | U, V | **shown** (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): the dashboard is killed, and the same units and the same verdict stay. It only reads |
| 7.2 | P0 | A hardening service fails during the start | U, V | **shown** (UNIT, E-350): a protection that failed or was undone makes PM-2 fail in the snapshot, in `tgos status` (exit code 1) and at the verifier. VIRTUAL for single protections (E-023, E-038) |
| 7.3 | P0 | Sleep after a good result | U, V | **shown** (UNIT with the real systemd, E-351: the checks run again after every kind of sleep, KI-206; VIRTUAL, E-414, [VM](../evidence/edge-cases-1.0/vm/README.md): 50 of 50 sleeps, each followed by a new check within seconds). Not after ten checks in the minute before the sleep, nor when a check was running: repaired in the version after 0.1.10 (KI-414, UNIT, E-726). The VM sleeps with suspend-to-idle only |
| 7.4 | P0 | A security service restarts during a game | U, V | **shown** (UNIT, E-350, as 7.2: the next check says what is no longer in force; VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md): the protections' services run again, and an undone setting makes `tgos status` fail) |
| 7.5 | P0 | Settings change while the dashboard shows a good result | U | **shown** (UNIT, E-351, KI-205: an open window looks again every ten seconds) |
| 7.6 | P0 | Checks run while the settings change | U | **shown** (UNIT, E-350): four checks at once, again and again, while a protection goes and comes back: every snapshot that a reader finds is whole, and its verdict is the one of its own checks |
| 7.7 | P0 | A device is plugged in after the DMA check | V | **shown** (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): a PCIe device that is plugged in later is behind the IOMMU with a domain of the kind `DMA` |
| 7.8 | P0 | A check that passed can no longer be made | U | **shown** (UNIT, E-350, E-351: an old or missing answer is never green) |
| 7.9 | P0 | General mode is chosen and then cancelled before the restart | U, V | **shown** (UNIT, E-350, and VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): choosing General and then Protected again leaves GRUB's environment as it was, and the next start is protected |
| 7.10 | P0 | An older version has another policy than the dashboard | U | **shown** by design: the dashboard, the policy and the checks are one image, and a result is kept for one start only (UNIT, E-350: evidence of an earlier start is refused) |
| 7.11 | P1 | The clock jumps in a protected session | U | **shown** (UNIT, E-350, KI-200, KI-201) |
| 7.12 | P1 | Services start in another order because the disk is slow | U, V | **shown** (UNIT: the build refuses an ordering cycle, E-321; disks get 90 s, E-322; VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md): a disk with 8 MB/s makes the start 115 s long, and it is healthy with every protection) |
| 7.13 | P1 | Checks under full load of processor and memory | U | **shown** (UNIT for the verifier and the agent, edge record; VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md): with 32 busy processes and a full memory `tgos status` took a second and gave the same verdict) |
| 7.14 | P1 | The log cannot be written while the enforcement goes on | U, V | **shown** (UNIT, E-354, KI-226: the programs go on without a journal. Before, seven of them stopped in the middle; VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md): the protections' services start again while the journal is stopped) |

## 8. Remote attestation and the verifier

| No. | Pri. | Case | Expected | Run | State |
|---|---|---|---|---|---|
| 8.1 | P0 | The verifier restarts in the middle of a session | ends or starts again safely | U | **shown** (UNIT, E-350) |
| 8.2 | P0 | A result expires while it is on the screen | no longer shown as current | U | **shown** (UNIT, E-350, E-351, KI-205) |
| 8.3 | P0 | The verifier's signing key changes during a session | an explicit change of trust | U | **shown** (UNIT, E-350) |
| 8.4 | P0 | Two PCs behind one public address | independent sessions | U | **shown** (UNIT, E-350) |
| 8.5 | P0 | PC and verifier disagree about the time | a clear failure or doubt | U | **shown** (UNIT, E-350, KI-200, D-175) |
| 8.6 | P0 | The internet goes right after the evidence was sent | trying again is safe | U | **shown** (UNIT, E-350) |
| 8.7 | P0 | The verifier's disk is full | refused, never accepted | U | **shown** (UNIT, E-350, KI-202) |
| 8.8 | P0 | Evidence from an earlier start | refused | U | **shown** (UNIT, E-350) |
| 8.9 | P1 | Incomplete or unknown evidence | refused, no crash | U | **shown** (UNIT, E-350; fuzzed in E-218, E-247) |
| 8.10 | P1 | The revocation data grows old during an outage | the documented rule | U | **shown** (UNIT, E-237: the list is part of the version, and its date is told; D-119) |
| 8.11 | P1 | Agent and verifier of different versions | they agree, or refuse clearly | U | **shown** (UNIT, E-350: 0.1.6, 0.1.7, 0.1.8 and `dev` in all pairs). A verifier of 0.9 refuses a PC with an older TGOS and says to update it (UNIT, E-710, [D-365](decisions.md#d-365)) |
| 8.13 | P0 | The PC's TPM has the flaw CVE-2026-6726 of August 2026, so that it can vouch for a key outside it | not accepted | U | **shown** (UNIT, E-710, [record](../evidence/tpm-reference-code/README.md)): the TPM has to certify its key itself, and a statement of the shape that the TCG describes for such a TPM is refused ([D-365](decisions.md#d-365)). No TPM with a flaw was tried. The new proof on a real chip: [roadmap](roadmap.md) task 15, before `stable` moves to 0.9 |
| 8.14 | P1 | The PC's TPM has the flaw CVE-2026-6727 of August 2026: it gives secrets away by the time it takes | an answer has 30 s | U | **shown** (UNIT, E-710, [D-366](decisions.md#d-366)) that a later answer is refused. That 30 s are too short for an attack is arithmetic: no TPM's time was measured. 0.9 names that limit |

8.12, many real PCs at once, is a limit that 0.9 names ([1.0](release-criteria-1.0.md#limits-that-09-names)).

## 9. Supply chain and releases

| No. | Case | Run | State |
|---|---|---|---|
| 9.1 | An authentic update that is older than the installed version | U, V | **shown** (UNIT; VIRTUAL, E-605, [VM](../evidence/fixes/older-update/vm/this-build.txt)): the daily update asks first and does not load a version with a lower number than the running one. One that comes all the same is removed before the restart, and the person is told ([D-304](decisions.md#d-304), [D-305](decisions.md#d-305), [KI-350](known-issues.md), E-606). Up to 0.1.10 it is accepted (seen in a VM too, E-412). A relying party can refuse old releases (E-266) |
| 9.2 | A correct signature for the other edition | V | **shown** (VIRTUAL, E-037, E-041: a signature counts only for the image name it was made for; both editions are signed under names of their own) |
| 9.3 | The published image is not the tested one | U, V | **shown** (E-055 to E-059: GitHub's build must have the tested digest, or nothing is published) |
| 9.4 | The main signing key is lost | U, V | **shown** (UNIT, E-355; VIRTUAL with test keys, E-412, [VM](../evidence/edge-cases-1.0/vm/README.md)): the daily update takes a version signed with the spare alone, and the next one after it too ([D-177](decisions.md#d-177)) |
| 9.5 | The spare key is used for the first time | U, V | **shown**, as 9.4. The real keys are the maintainer's, and none was used. 0.9 is planned to ship new ones ([D-360](decisions.md#d-360), [guide](update-keys.md)) |
| 9.6 | A key is revoked while an update that it signed is loaded | U, V | **shown** (UNIT, E-355; VIRTUAL with test keys, E-412, [VM](../evidence/edge-cases-1.0/vm/README.md)): the loaded update starts, takes the next one, and from then on the revoked key is refused. An older version that is started again trusts it again ([R8](threat-model.md)) |
| 9.7 | A PC was off during several changes of keys | U, V | **shown** (UNIT, E-355; VIRTUAL with test keys, E-412, [VM](../evidence/edge-cases-1.0/vm/README.md)): after two changes the PC refuses the newest version, unless the old key signed that one too. By its number it still gets the version between, and from there the newest. The rules for a change of keys follow from that ([D-177](decisions.md#d-177)) |
| 9.8 | The registry answers with old data | U, V | **shown** (UNIT, E-355; VIRTUAL with test keys, E-412, [VM](../evidence/edge-cases-1.0/vm/README.md)): an older version signed with a revoked key is refused, and so is a version without its signature or with another version's; the PC then takes the right answer. An older version signed with a key that the PC trusts is accepted up to 0.1.10, and not loaded by the version after it (KI-350, as 9.1). That version leaves an older one out before `bootc` looks at its signature, so the case takes this question away for the revoked key (VIRTUAL, E-736, [output](../evidence/together/vm/the-registry-answers-with-old-or-wrong-data.txt)). Half a manifest: UNIT only |
| 9.9 | GitHub fails halfway through publishing | V | **shown**: images are signed together only after both were built, and PCs follow a version only after a second, separate run (the scripts against a local registry, E-054, E-055). A PC that meets a version without its signature refuses it and takes the next good one (VIRTUAL, E-412) |
| 9.10 | The desktop edition is published, the NVIDIA one is not | V | **shown**, as 9.9. A PC follows the address of its own edition only (9.2), so the one without a new version stays as it is |
| 9.11 | A release holds a development credential or a lab setting | U | **shown** for 0.1.8 (UNIT, E-354, [output](../evidence/edge-cases-1.0/out/released-files-0.1.8.txt)): every file that TGOS adds to the base was searched in both published editions, and no key, token, password or lab setting was found. The tool runs again on each release |
| 9.12 | A new installation from an ISO that is several versions old | V | **shown** for the oldest ISO there is, 0.1.8 (VIRTUAL, E-415, [VM](../evidence/edge-cases-1.0/vm/README.md)): installed from the published files, it takes today's developer build, signed with the real keys, and two starts are healthy. An ISO several versions old does not exist yet |
| 9.13 | The lab's build and GitHub's build differ | U | **shown** (E-055, E-059: then nothing is published) |
| 9.14 | The release server is gone for good, and the PC goes back to Bazzite | V | **shown** (VIRTUAL, E-039, E-144). Bazzite's images are on GitHub's registry too. If GitHub itself is gone, a Bazzite installer is the way, which is no work of TGOS's |

## 10. Anti-cheat and real games

Every case of this section needs a real game, an account or a graphics card ([1.0](release-criteria-1.0.md#cases)). One is the
project's own work: comparing the cost of TGOS with stock Bazzite (VIRTUAL, E-040), which has a harness for real games
([game-performance-measurement.md](game-performance-measurement.md)).

## 11. Combinations

| No. | Case | Run | State |
|---|---|---|---|
| 11.1 | **The forgotten computer:** six months offline, a wrong clock, expired data, missed versions, a new signing key | U, V | **shown** (UNIT with the image's real programs, E-450, with test keys): after one change of the signing key the PC takes the new version with its spare key; a version from after a second change is refused until the one in between has brought that key (as E-355 says). Skipped versions are 2.6. The attestation's part is UNIT, E-350. A wrong clock in a start is 1.10. In VMs: 0.1.6 with a clock in 2001 goes straight to the newest build (2.6), a month without the internet (2.8), several changes of keys while the PC was off (9.7), each VIRTUAL. Not all in one PC |
| 11.2 | **The ship of Theseus:** network card, memory, disk and at last the board are replaced, one per start | V | **shown** (VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md)): another network card, less memory, another disk controller and another TPM, one at each start: every start healthy, every verdict anew. The graphics card stays |
| 11.3 | **Two identical computers:** a cloned disk in a second PC of the same kind | U, V | **shown** (UNIT, E-350: two PCs with the same disk are two identities, and neither takes the other's result). In a VM the copy of a disk ran in a second PC at the same time: for the verifier they are two PCs, the saved result does not count in the copy (it counts only in the start that saved it, on any PC), and both take the same update (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/two-identical-computers.txt)) |
| 11.4 | **The worst possible Tuesday:** many failures in one moment | U, V | **shown** but for the graphics card's part, which is for 1.0 (UNIT for the attestation's side, E-350; VIRTUAL, E-413, [VM](../evidence/edge-cases-1.0/vm/README.md)): five times an update came while the disk was nearly full and the memory busy, the PC slept in the middle against the updater's lock, the network went, and then the power: the version before started healthy each time, and the next good update arrived. In an earlier run one start waited for a device, probably because of KI-254, which 0.1.9 fixed (KI-232, E-590: shown on the same build, not for this start itself). On the base of 0.1.10 the same five rounds passed (E-504, [output](../evidence/M4/0.1.10/cases/release-build/the-worst-possible-tuesday.txt)) |
| 11.5 | **The time traveler:** years ahead, then the right date again | U, V | **shown** (UNIT, E-350). A PC whose clock says 2035 and then the right date again starts, checks and updates as usual, and its timers are planned again (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/wrong-clocks.txt)) |
| 11.6 | **The zombie update:** load an update, General mode, a package, cancel, an older version, the update again | U, V | **shown** (UNIT, random histories, E-314; this very order with the image's real programs, E-450). The same order in a VM (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/zombie-update.txt)) |
| 11.7 | **The infinitely patient user:** hours at every prompt | V | **shown** (VIRTUAL): the prompt of the disk password waited twelve hours, as 1.2 (E-427). The boot menu, the login screen and the screen for the kernel's key waited five hours each (E-428, E-457, [boot menu](../evidence/edge-cases-1.0/vm/hours-at-the-boot-menu.txt), [login screen](../evidence/edge-cases-1.0/vm/hours-at-the-login-screen.txt), [key](../evidence/edge-cases-1.0/vm/hours-at-the-screen-for-the-key.txt)), and all went on as usual afterwards. Five and not twelve, because one job on GitHub's machines ends after 355 minutes |
| 11.8 | **The perfectly secure brick:** a real firmware update makes the PC fail its verdict | U, V | **shown** (UNIT, E-350: the failing check says why, and General mode is untouched by it; VIRTUAL, E-362, [VM](../evidence/edge-cases-1.0/vm/README.md): a firmware that forgot its keys and Secure Boot: the PC starts, `tgos status` names Secure Boot, and all is as before when it is on again) |
| 11.9 | **The abandoned distribution:** GitHub and the verifier are gone | V | **shown** (VIRTUAL, E-039, E-144: back to Bazzite with files kept, while GitHub's registry answers; without any answer the PC keeps working: UNIT, E-450, and in a VM for a month by its clock, VIRTUAL, E-453, case 2.8) |
| 11.10 | **The clean reinstall that is not clean:** home, firmware entries, keys and game drives are kept | V | **shown** (VIRTUAL, E-452): firmware entries and the enrolled key of an earlier installation do not stand in the way: the PC repairs its boot entry and starts TGOS without the key screen. Leftovers of another Linux are PHYSICAL (E-062, E-063). A second installation over the first, with `/home` kept: the file at home and the disk with games are as before, and the PC starts in Protected Gaming Mode (VIRTUAL, E-416, [output](../evidence/edge-cases-1.0/vm/installed-again-over-itself.txt)) |

## 12. New since 0.1.10

What was added for 0.9, and what can go wrong with it. The hardening of 0.9 has a VM case for each of its parts too (`lab/edge-cases.py list`, the cases with a KI- number).

| No. | Pri. | Case | Run | State |
|---|---|---|---|---|
| 12.1 | P0 | The whole system crashes: once, three times in a row, before the health check, during a shutdown, with a full disk, with a loaded update, with a firmware without room, and while the report hangs | V | **shown** (VIRTUAL, E-521, [record](../evidence/fixes/mid-game-crashes/README.md)): the PC restarts by itself, keeps a report and tells the player, and three crashes in a row do not end in a loop. The messages have other words since E-760 (UNIT); in a VM: E-761. Real firmware: 1.0 (KI-301) |
| 12.2 | P1 | The graphics card stops during a game and comes back, or the screen stays dead | V | **shown** but for the card (VIRTUAL, E-582, E-741, [record](../evidence/fixes/graphics-hangs/README.md#in-a-whole-virtual-pc-e-582-virtual)): with the driver's lines written by hand the messages are on the screen, and three keys restart the PC in order. Since E-760 the message waits for the driver's last word (UNIT, [D-385](decisions.md#d-385)). A card that really hangs: 1.0 |
| 12.3 | P0 | Another program takes all the memory while a game runs | V | **shown** (VIRTUAL, with stand-ins for the game: E-561, E-562, [log](../evidence/fixes/memory-shortage/whole-pc-14.txt)): the game goes on, and the program that takes the memory is ended ([D-280](decisions.md#d-280)). Its longest stop was 25 to 425 ms, before the change 352 ms to 1.1 s. It can still stutter in the first seconds of a shortage and in one that stays; in one of 40 rounds, with this version and the ones on the way to it, KDE's window manager stood still for a second (KI-328). One of the 97 checks of the log failed, and the game did not notice it ([why](../evidence/fixes/memory-shortage/README.md#what-it-changes)) |
| 12.4 | P0 | A device is plugged in while the PC is locked: USB, SD card, card reader, PCI Express | V | **shown** (VIRTUAL, E-550, E-552 to E-555, [USB](../evidence/fixes/usb-while-locked/README.md), [PCI](../evidence/fixes/pci-while-locked/README.md), [cards](../evidence/fixes/cards-while-locked/README.md)): it waits until somebody unlocks the PC, also after a sleep, and works then. Keyboards and mice work at once. Two limits: after a sleep that began in the moment of the locking it may have its driver for a moment ([D-372](decisions.md#d-372)), and a disk at an eSATA socket does not wait ([D-275](decisions.md#d-275)). All of it again on the developer build of b578cfae, also with a program that fails ([D-371](decisions.md#d-371)): shown (VIRTUAL, E-608, [record](../evidence/fixes/locked-pc-moments/README.md#the-bases-own-systemd-and-kernel-e-608)) |
| 12.5 | P0 | The PC is restarted or shut down while an update is being loaded, or while the system's files get their checksums (fs-verity) | V | **shown** in VMs. Power cuts: 1.1, 1.7, 2.2. An ordinary restart while TGOS gives the files their checksums could lose the update that was loaded (KI-284); with the repair none of 176 restarts in VMs did (VIRTUAL, E-508, [record](../evidence/M4/0.1.10/lost-update/README.md)). A restart while the update itself is being loaded could make the disk read-only until the next start (KI-285); with the repair none of 174 stops and restarts in VMs did, 34 of them restarts (VIRTUAL, E-620, [record](../evidence/fixes/update-stopped/README.md)) |
| 12.6 | P1 | The dashboard's simple view says the same as its detailed view, also when a check fails or gives no answer | U | **shown** (UNIT, E-630, [record](../evidence/simple-dashboard/README.md)): the page is compared with the verdict and with every check, for 32 states of a PC from the real policy engine, for every check gone wrong alone in five ways, and for every pair of the counted checks. It names or counts every one that failed or gave no answer, and it is never milder than the verdict. Drawn with real GTK in a container, and seen on the KDE desktop of a virtual PC (VIRTUAL, E-750, E-752); not on a real PC **[UNTESTED]** |
| 12.7 | P1 | A game closes at its start: TGOS says why, and blames no check wrongly | U | **shown** (UNIT, E-530, [record](../evidence/why-game-quit/README.md)). Its second version also ran read-only over the 83 starts in the development PC's logs: it blamed no check wrongly, but seven of its sentences were wrong or misleading. They were repaired, each with a test, and it did not run over those logs again. A start that an anti-cheat really refused: 1.0 (KI-307) |
| 12.8 | P1 | Programs still work with every part of the kernel closed that no game needs: Steam, Windows programs, Flatpak's sandbox, containers, shared networks | V | **shown** (VIRTUAL, E-542, E-661, [programs](../evidence/fixes/kernel-surface/README.md), [networks](../evidence/fixes/closed-modules/firewall/README.md), [guards](../evidence/fixes/kernel-guards/README.md)). Nobody signed in to Steam, and no game and no app from Flatpak was started |

## 13. Several things at once

Parts that are shown one by one above, while something else happens beside them: a question is still open, the PC sleeps, somebody else is logged in. The 24 cases behind these rows, with the test of each, are in
[evidence/together](../evidence/together/README.md) (E-720). UNIT means here: TGOS's own programs, with stand-ins for the desktop, the registry, the kernel's devices and the clock.

| No. | Pri. | Case | Run | State |
|---|---|---|---|---|
| 13.1 | P0 | One version is on the PC twice, or a package, a failed update and an older version meet, while the question of going back is open (01, 04, 12) | U, V | **shown** (UNIT, E-720, E-729, E-730, E-737, [record](../evidence/fixes/way-back/README.md)): a yes holds for exactly the entry and the loaded copy that the question named, or nothing changes. The same with the real ostree and rpm-ostree (VIRTUAL, E-736, [in a VM](../evidence/together/vm/README.md)), and there too a version that never starts beside added packages (12), and a game that refuses the older version after the way back and takes the newer one again (04) (VIRTUAL, E-740) |
| 13.2 | P0 | A check of the PC beside a loaded update, over a sleep, and over a change of the mode (02, 05, 11) | U, V | **shown** (UNIT, E-720, E-726, E-728): the check that began last is the one that counts, one from before a sleep is old, and a check changes nothing of the loaded update. With the real programs and a sleep in the middle of a check (VIRTUAL, E-736, [in a VM](../evidence/together/vm/README.md)); in a VM that is the light sleep, not S3. UNIT only: the change of the mode (11) |
| 13.3 | P0 | An administrator's password is for one change and one person: another account, somebody who is no administrator any more, a request that was withdrawn (03, 17, 22) | U, V | **shown** (UNIT, E-720, E-727, with the real polkit 124): each change asks and names itself, and a withdrawn request is not sent later. With the base's polkit 127, its real password question in a terminal and an account that loses its rights while the window is open (VIRTUAL, E-736, [in a VM](../evidence/together/vm/README.md)). UNIT only: a question that is already open when the other person comes. Plasma's own password window was not used |
| 13.4 | P1 | Two games with different rules ask at once, the rules change while the PC sleeps, and a state is requested, reported or proven (07, 08, 09) | U, V | **shown** (UNIT with a software TPM, E-720, E-735, [D-379](decisions.md#d-379)): two games get two decisions, the stricter rule holds before anything is approved, and the result says what it rests on. Two programs and a check of the PC asked one TPM in the same moment, three times, and each got its own answer (VIRTUAL, E-736, [in a VM](../evidence/together/vm/README.md)). UNIT only: the rules that change over a sleep (08), and requested, reported or proven (09) |
| 13.5 | P1 | A restored backup is older than the withdrawal of a release (10) | U, V | **shown** (UNIT, E-720, E-730): the PC follows what the project offers now, and tells what it skips itself from what was withdrawn. Without the internet nothing changes. An older version that the update address offers is not loaded by itself (VIRTUAL, E-736, [in a VM](../evidence/together/vm/README.md)). A disk from before the withdrawn update stays at its version, and one on which that update was loaded starts it, says that the project offers an older one now, and takes the next (VIRTUAL, E-740) |
| 13.6 | P0 | A dock comes back at a locked PC, and the program that holds new devices back fails (13) | U, V | **shown** (UNIT, E-720, E-724, [D-371](decisions.md#d-371)): keyboards and hubs work, network and disks wait, and a failing program lets nothing in. With a dock of a hub, a keyboard, a network adapter and disks that QEMU plays, and the guard killed at the locked PC (VIRTUAL, E-736, [in a VM](../evidence/together/vm/README.md)). Real docks: 1.0 |
| 13.7 | P1 | A controller holds the lock of the screen off, and leaves (14) | U, V | **shown** (UNIT, E-720, E-725): play holds it off, a controller that lies there or comes back does not, and a screen locked by hand stays locked. The same at Plasma's own lock, there locked by a command, with a controller that the kernel makes up (VIRTUAL, E-740, [in a VM](../evidence/together/vm/README.md)). Real controllers: 1.0 |
| 13.8 | P1 | An open Wi-Fi network has the name of the one at home (15) | U, V | **shown** (UNIT, E-720, E-725): the open one is public, and what is shared at home stays at home. The open one alone (VIRTUAL, E-389, [record](../evidence/fixes/open-wifi/README.md)), and both together with simulated radios: the PC does not join the open one by itself, a program's port is closed to others there, also after a sleep, and it takes the one at home again (VIRTUAL, E-740, [in a VM](../evidence/together/vm/README.md)). Three moments stay in which others get in (E-742, [KI-310](known-issues.md)). Real radios over a sleep: 1.0 |
| 13.9 | P1 | Two people use one PC: a crash, a name or a private field of the other one's game in a message (18 to 21) | U, V | **shown** (UNIT, E-720, E-731, E-732, [D-378](decisions.md#d-378)): messages and reports are about the reader's own games and hold no account name and no home directory. Limit by design: with two desktops at once a message about the graphics card can name the other one's program (KI-419). Two accounts at the same time, each with a stand-in for a game, of which one crashed (VIRTUAL, E-736, [in a VM](../evidence/together/vm/README.md)). UNIT only: a private field and a name in a message (18, 20, 21) |
| 13.10 | P0 | A test says "ok" for another reason than the protection, for another build, or although its machine was missing (06, 23, 24) | U, V | **shown** (UNIT, E-720 to E-723, E-733, E-734, [D-370](decisions.md#d-370)): an attack that was never tried, a run on another build and a VM in place of a real PC do not count. The logs of the released versions were read again: their refusals had the right reasons. The cases and the security suite with the stricter rules ran in VMs (VIRTUAL, E-736, [cases](../evidence/fixes/lab-checks/vm/README.md), [suite](../evidence/fixes/security-suite/README.md)) |

The restart keys that are let go too early (16) belong to 12.2: two keyboards, one that is pulled out while the keys are held, and keys that are held on for longer than needed ([in a VM](../evidence/together/vm/README.md), VIRTUAL, E-736).

## Release criteria

Engineering targets of 2026-12-22, not official certification standards. The two that need people and more hardware are in [1.0's list](release-criteria-1.0.md#release-criteria).

| Requirement | Target | State |
|---|---|---|
| Confirmed P0 defects | 0 unresolved | None is open. Every P0 case above is shown, most of them only in a VM. One known half of a P0 case does not hold 0.9: in a VM that shows no sign of being one, `tgos status` can say `met` (6.7, KI-42). No program on the PC itself can rule that out. A remote verdict does, unless the VM has a real security chip to itself (KI-395), and 0.9 names both ([1.0](release-criteria-1.0.md#limits-that-09-names)) |
| Starts in a row without a fault | 50 | **shown** (VIRTUAL, E-364, [output](../evidence/edge-cases-1.0/vm/fifty-starts.txt)): 50 of 50 protected starts, 36 minutes, each with the expected verdict and no failed unit. Two more VMs did 383 and 381 starts in a row, and none waited or failed (E-421; the verdict was not read there). No real PC did 50 in a row |
| Cycles of update and way back | 10 | **shown** (VIRTUAL, E-453, [output](../evidence/update-recovery-edges/out/vm/ten-updates-and-ways-back.txt)): ten of ten, each update by `bootc upgrade` and each way back by `ujust tgos-updates back`, with a passed check after all 20 restarts. Also with the image's real programs (UNIT, E-450) |
| Cycles of sleep and wake-up | 50 | **shown** (VIRTUAL, E-414, [output](../evidence/edge-cases-1.0/vm/fifty-sleeps.txt)): 50 of 50 without a restart between them, each with the expected verdict. A VM has no graphics card and no S3 sleep; the development PC did five of five (PHYSICAL, E-340) |
| Days without a restart | 7 | Five hours in a VM (VIRTUAL, E-422). Seven days run since 2026-12-22 in a VM that moves from machine to machine ([D-197](decisions.md#d-197)). Not repeated on the version itself, which runs for five hours ([rule 5](#when-testing-ends)) |
| Unexplained false passes of a security check | 0 | None known. Every one that was found is explained and closed ([known-issues.md](known-issues.md)) |
| Supported ways of recovery that fail for good | 0 | None known since D-176 (UNIT, E-352, E-450; VIRTUAL for the cases of section 1, E-453, and for a forgotten key, E-451) |
| An independent build with the same image digest | equal | Shown for each release: the lab's and GitHub's digests are equal, or nothing is published (E-055, E-059, [reproducibility](../evidence/M4/reproducibility.txt)). ISOs are not reproducible (KI-40) |

## When testing ends

A VM can be tried for ever, and at some point the next run only looks for ghosts. These rules say when that point is reached ([D-199](decisions.md#d-199)).

1. **Freeze.** When the table [What is left](#what-is-left) needs no change to the image any more, 0.9 takes repairs only. No new case is added for it after that, except for a fault
   that somebody saw.
2. **One pass on the version itself.** On the image that is to be released, once each: the unit tests, everything that the [three programs](#what-the-lab-has-to-run) list (so the 50 starts,
   the 50 sleeps and the ten updates with their ways back too), the release run ([build-and-test.md](build-and-test.md)), whose pictures of the dashboard are looked at one by one, and 200 restarts for the rare faults: 100 ordinary ones
   (`fifty-starts --rounds 100`), and 100 into an update or right after it (`an-ordinary-restart-right-after-the-first-update`, five times with `--rounds 10`, because a job on GitHub's
   machines ends after 355 minutes), because the faults that cost something so far were there. `lab/edge-cases.py list` adds up to about 56 hours of machine time, the restarts to 11 more,
   and the installations, the keys and the release run come on top: about fifteen hours on six machines. Each output names the image that its PC ran, by digest, edition and build (E-723);
   one of another build does not count.
3. **After a repair** only the cases that it touches run again, and the release run. The 200 restarts run again when it touches how the PC starts, stops or updates.
4. **A fault that was seen once** is looked for in those 200 restarts, and in 20 more runs of its own case. If it does not come back, it goes into [known-issues.md](known-issues.md) with what was seen, and
   the release goes on. Three kinds hold the release until the cause is known: data can be lost, the PC does not start any more, or a security check passes wrongly.
5. **The seven days** are not repeated on the version itself. It runs for five hours with the same measurements ([lab/long-run.py](../lab/long-run.py)); the seven days run again
   only if something grows there that did not grow before.

What this cannot show: a fault that comes less often than in about 3 of 100 restarts can stay unseen (none in 100 leaves that much room, with 95 % confidence), and everything that needs
real hardware. The release notes say so.

## What the lab has to run

Three programs run the cases, each on a VM that is put back to the same state before each case:

| Program | Cases |
|---|---|
| [lab/edge-cases.py](../lab/edge-cases.py) | on an installed PC: power cuts at random moments, full disks, a network that goes at 99 %, wrong clocks, the power button at nine moments, devices that go or come late, other hardware, sleep, 50 starts, 50 sleeps, ten updates with their ways back, the combinations 11.2, 11.4, 11.6 and 11.8 |
| [lab/install-cases.py](../lab/install-cases.py) | with the installer's own ISO on a USB stick: 3.1, 3.2, 3.3, 3.5, 5.3, 5.12, 9.12 and 11.10 |
| [lab/key-cases.py](../lab/key-cases.py) | changes of the update keys, with keys made for it: 9.4 to 9.8, 9.1 |

Each has a `list`. They run on GitHub's machines, without anyone's PC: one line in a file starts them
([The lab on GitHub's machines](build-and-test.md#the-lab-on-githubs-machines)). In the lab the same programs run from a snapshot, for example:

```
lab/edge-cases.py run --from m6-protected-0.1.8 p0
```

`BY_HAND` in `lab/edge-cases.py` names the cases that need another script, and which. A test compares these lists with the tables above, so that no case is
forgotten. The lab on the development PC is shared, so its runs wait their turn, and all VMs together stay under 8 GB.

The update and recovery cases also run without the lab, on a machine without KVM ([lab/cloud](../lab/cloud/README.md), E-450, E-451): in PCs that run the image's real
programs in namespaces (UNIT), and a few in a slow, wholly emulated PC (VIRTUAL). They take over the most tedious part, power cuts at every moment, and do not replace the
VM: Secure Boot, the TPM, SELinux and the desktop are only there.
