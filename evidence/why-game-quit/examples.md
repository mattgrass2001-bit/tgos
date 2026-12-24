# What a player reads: examples

Made up for the tests, not seen on a PC (UNIT). `tests/test_why_game.py` compares this file with what the code writes; after a change of a sentence, write it again with
`PYTHONPATH=src:tests python3 -c 'import test_why_game as t; t.EXAMPLES.write_text(t.examples())'` and read what changed. The notice shows the title and the first paragraph.

## Call of Duty closes without a word, on a PC that passes everything

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds: it doesn't support Linux
==============================================================
2026-12-16 05:03

Its anti-cheat, RICOCHET, only runs on Windows. That's most likely why the game closed. No setting on this PC changes that. To play it, use Windows.

Details
-------
  The game didn't say why it closed. The reason is from TGOS's list of games, last checked on December 22, 2026.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  ✔ Passed: The PC has a TPM 2.0 security chip (TPM-1)
  ✔ Passed: The start of the PC was recorded in the security chip (MB-1)
  ✔ Passed: The record names every part that started the PC (MB-2)
  ✔ Passed: Secure Boot is on (SB-1)
  ✔ Passed: Only software signed with well-known keys started the PC (SB-2)
  ✔ Passed: No unknown keys were added to Secure Boot (SB-3)
  ✔ Passed: The system's kernel is signed with a well-known key (K-1)
  ✔ Passed: Only signed drivers can be loaded (K-2)
  ✔ Passed: The kernel is locked against changes from the start (lockdown) (K-3)
  ✔ Passed: The kernel can't be swapped while the PC runs (kexec is off from the start) (K-4)
  ✔ Passed: The guard for small kernel programs is active (BPF LSM) (K-5)
  ✔ Passed: Devices can't read the PC's memory freely (IOMMU) (IO-1)
  ✔ Passed: No start option weakens the protection (K-6)
  ✔ Passed: Protected Gaming Mode is in force (PM-2)
  ✔ Passed: The system's start files are those of a published TGOS version (K-10)
  Measured at 04:48 on 2026-12-16.
```

## The same with Secure Boot off

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds: it doesn't support Linux
==============================================================
2026-12-16 05:03

Its anti-cheat, RICOCHET, only runs on Windows. That's most likely why the game closed. No setting on this PC changes that. To play it, use Windows.

What you can do
---------------
  On Windows, this game (or a part of it) also needs Secure Boot. That's off or missing on this PC. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

Details
-------
  The game didn't say why it closed. The reason is from TGOS's list of games, last checked on December 22, 2026.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Secure Boot is off or not set up (SB-1).
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  ✔ Passed: The PC has a TPM 2.0 security chip (TPM-1)
  ✔ Passed: The start of the PC was recorded in the security chip (MB-1)
  ✔ Passed: The record names every part that started the PC (MB-2)
  ✔ Passed: No unknown keys were added to Secure Boot (SB-3)
  ✔ Passed: Only signed drivers can be loaded (K-2)
  ✔ Passed: The kernel is locked against changes from the start (lockdown) (K-3)
  ✔ Passed: The kernel can't be swapped while the PC runs (kexec is off from the start) (K-4)
  ✔ Passed: The guard for small kernel programs is active (BPF LSM) (K-5)
  ✔ Passed: Devices can't read the PC's memory freely (IOMMU) (IO-1)
  ✔ Passed: No start option weakens the protection (K-6)
  ✔ Passed: Protected Gaming Mode is in force (PM-2)
  ✔ Passed: The system's start files are those of a published TGOS version (K-10)
  Measured at 04:48 on 2026-12-16.
```

## The same with a crash record

Reason from: recorded. Saved, with a notice.

```
Call of Duty crashed after 40 seconds
=====================================
2026-12-16 05:04

The game doesn't support Linux anyway. Its anti-cheat, RICOCHET, only runs on Windows. No setting on this PC changes that. To play it, use Windows.

Details
-------
  The system recorded the crash (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 05:04:24.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Fortnite, and Epic's launcher found Secure Boot off

Reason from: found. Saved, with a notice.

```
Fortnite closed after 14 seconds: its anti-cheat needs Secure Boot
==================================================================
2026-12-16 05:03

Secure Boot isn't on. That's most likely why the game closed. You can turn it on yourself, but read the steps first: the order matters.

What you can do
---------------
  How to turn on Secure Boot: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

Details
-------
  The game didn't say why it closed. Epic's launcher had checked this PC just before, and wrote: SecureBoot.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Secure Boot is off or not set up (SB-1).
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  (12 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Fortnite in General mode

Reason from: found. Saved, with a notice.

```
Fortnite closed after 14 seconds: TGOS is in General mode
=========================================================
2026-12-16 05:03

General mode switches off protections that Easy Anti-Cheat needs. That's most likely why the game closed. Restart the PC to get back to Protected Gaming Mode. Then start the game again.

Details
-------
  The game didn't say why it closed. Epic's launcher had checked this PC just before, and wrote: Lockdown, KexecEnabled, BpfLsm, IommuPassthrough.
  TGOS's own check of the guard for system programs passed.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: The start options don't lock the kernel against changes (lockdown) (K-3).
  ✘ Failed: The start options don't forbid swapping the kernel while the PC runs (kexec) (K-4).
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1).
  ? Not clear: "The system's start files are those of a published TGOS version" (K-10)
  (10 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Fortnite, and Epic's launcher and TGOS disagree

Reason from: found. Saved, with a notice.

```
Fortnite closed after 14 seconds: this PC isn't fully set up for its anti-cheat
===============================================================================
2026-12-16 05:03

Epic's launcher found a problem with the memory protection (IOMMU) and "SomethingNew" on this PC. That's most likely why the game closed. TGOS doesn't check all of that yet: look for an update on the Updates page, or ask Epic's support.

What you can do
---------------
  The Updates page of the TGOS Security Dashboard says whether there's a newer TGOS. If it doesn't help, ask Epic's support about "SomethingNew", and send them the words that are quoted below.

Details
-------
  The game didn't say why it closed. Epic's launcher had checked this PC just before, and wrote: IommuDisabled, SomethingNew.
  TGOS's own check of the memory protection (IOMMU) passed.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Fortnite, and Epic's servers refuse the PC (the line was never seen in this form)

Reason from: said. Saved, with a notice.

```
Fortnite: Epic's servers are blocking online play
=================================================
2026-12-16 05:08

Fortnite's log says that 2 requirements are missing, but not which. Restart the PC and start the game again. If that doesn't help, ask Epic's support.

What you can do
---------------
  When you ask Epic's support, send them the line that Fortnite wrote. It's under Details.

Details
-------
  Fortnite wrote: "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes".
  It ran from 05:03:44 to 05:08:44 (5 minutes).
  Before the start, Epic's launcher found nothing missing on this PC. It doesn't look at the Secure Boot keys.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Easy Anti-Cheat's requirements, without a word of the launcher

Reason from: likely. Saved, with a notice.

```
Game X closed: its anti-cheat needs the memory protection (IOMMU)
=================================================================
2026-12-16 05:05

The memory protection (IOMMU) isn't on. That's most likely why the game closed. You can turn it on yourself, but read the steps first: the order matters. If you closed it yourself, ignore this.

What you can do
---------------
  How to turn on the memory protection (IOMMU): If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart.
  To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

Details
-------
  The game didn't say why it closed. Epic publishes what Easy Anti-Cheat needs on Linux, and TGOS checks for the same things.
  It ran from 05:03:44 to 05:05:24 (100 seconds).
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1).
  ✘ Failed: The system's start files aren't those of a published TGOS version (K-10). What to do: Boot an unchanged TGOS release (shortened here).
  (13 lines: Passed)
  Only TGOS asks for this: K-10.
  Measured at 04:48 on 2026-12-16.
```

## In a virtual machine

Reason from: likely. Saved, with a notice.

```
Game X closed after 14 seconds: its anti-cheat doesn't support virtual machines
===============================================================================
2026-12-16 05:03

TGOS is running in a virtual machine. That's most likely why the game closed. To play it, use a real PC.

Details
-------
  The game didn't say why it closed. Epic publishes what Easy Anti-Cheat needs on Linux, and TGOS checks for the same things.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  The results below describe the virtual machine, not a real PC.
  ✔ Passed, with a warning: A TPM 2.0 answers, but nothing shows that it's a real chip (TPM-1)
  (14 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Steam's tool for the anti-cheat is missing

Reason from: likely. Saved, with a notice.

```
Game X closed after 14 seconds: a part of its anti-cheat is missing
===================================================================
2026-12-16 05:03

It needs a free tool from Steam that isn't installed. That's most likely why the game closed. In your Steam Library, search for "Proton EasyAntiCheat Runtime" and install it. Then start the game again.

Details
-------
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Easy Anti-Cheat found no Linux version

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: its anti-cheat isn't set up for Linux
=====================================================================
2026-12-16 05:03

Easy Anti-Cheat found no Linux version of itself in this game. Most likely the publisher has turned Linux support off again. No setting on this PC changes that. To play it, use Windows.

What you can do
---------------
  Look at the game's news: Linux support may be off for now, or for good.

Details
-------
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
  Epic doesn't publish what these numbers mean. The explanation above is from reports of other players.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Easy Anti-Cheat could not load

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat couldn't load
=============================================================
2026-12-16 05:03

Easy Anti-Cheat's Linux part didn't load. Start the game again. If a small window opens, read it: it can say what's missing.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  Easy Anti-Cheat wrote: "Failed to load the anti-cheat module." (number 206).
  Epic doesn't publish what these numbers mean. The explanation above is from reports of other players.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart.
  (14 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Easy Anti-Cheat could not load, and Epic's launcher had found Secure Boot off

Reason from: said. Saved, with a notice.

```
Fortnite closed after 14 seconds: Easy Anti-Cheat couldn't load
===============================================================
2026-12-16 05:03

Easy Anti-Cheat's Linux part didn't load. Secure Boot isn't on. That's most likely why the game closed. You can fix that yourself, step by step.

What you can do
---------------
  How to turn on Secure Boot: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

Details
-------
  Easy Anti-Cheat wrote: "Failed to load the anti-cheat module." (number 206).
  Epic doesn't publish what these numbers mean. The explanation above is from reports of other players.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Secure Boot is off or not set up (SB-1).
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  (12 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Easy Anti-Cheat didn't reach its server

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat couldn't reach its server
=========================================================================
2026-12-16 05:03

Online play doesn't work without it. That's most likely a network problem. Check your internet connection, and turn off any VPN or ad blocker. Then start the game again.

Details
-------
  Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505).
  Epic doesn't publish what these numbers mean. The explanation above is from reports of other players.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A crash after Easy Anti-Cheat had started

Reason from: recorded. Saved, with a notice.

```
Game X crashed after 70 seconds
===============================
2026-12-16 05:04

Easy Anti-Cheat had already let it start, so this looks like an ordinary crash. Start it again. If it keeps crashing, check the game's files in Steam. If you were just closing it, nothing's wrong: some games crash on the way out.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  The system recorded the crash (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 05:04:54.
  Easy Anti-Cheat wrote: "Easy Anti-Cheat successfully loaded in-game" (number 301).
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart.
  (14 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A crash on a PC that also misses a requirement

Reason from: recorded. Saved, with a notice.

```
Game X crashed after 70 seconds
===============================
2026-12-16 05:04

Start it again. If it keeps crashing, check the game's files in Steam. If you were just closing it, nothing's wrong: some games crash on the way out. Also: the memory protection (IOMMU) isn't on. Easy Anti-Cheat needs that.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.
  How to turn on the memory protection (IOMMU): If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart.
  To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

Details
-------
  The system recorded the crash (signal 6: the program gave up by itself).
  It ran from 05:03:44 to 05:04:54.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1).
  (14 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A crash at the end of an evening

Reason from: recorded. Saved, with a notice.

```
Game X crashed after 3 hours
============================
2026-12-16 08:03

If you were just closing it, nothing's wrong: some games crash on the way out. If not, start it again, and if it keeps crashing, check the game's files in Steam.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  The system recorded the crash (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 08:03:44.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## An error code

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error (code 139)
=======================================================
2026-12-16 05:03

That code usually means a crash. Start it again. If it keeps happening, check the game's files in Steam.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.

Details
-------
  It ran from 05:03:44 to 05:03:58.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## An error after Easy Anti-Cheat had started

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error (code 1)
=====================================================
2026-12-16 05:03

Easy Anti-Cheat had already let it start. Start it again. If it keeps happening, check the game's files in Steam. If you closed it yourself, nothing's wrong.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  Windows games can crash without leaving a record.
  It ran from 05:03:44 to 05:03:58.
  Easy Anti-Cheat wrote: "Easy Anti-Cheat successfully loaded in-game" (number 301).
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The PC's memory was full, and the system closed the game

Reason from: recorded. Saved, with a notice.

```
"Game X" closed after 2 hours: the PC ran out of memory
=======================================================
2026-12-16 07:03

The PC's memory (RAM) was full, so the system closed the game to keep the rest running. Before you play again, close programs you don't need, web browsers first.

What you can do
---------------
  To see which programs use the most memory, open System Monitor from the app menu.
  If it still happens, turn down the texture quality in the game's settings. That needs less memory.

Details
-------
  The system closed the game at 07:03:43. It was using 14.0 GB of memory.
  It ran from 05:03:44 to 07:03:44.
  Its launcher noted the code 137. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The memory was full, and the system had closed another program

Reason from: likely. Saved, no notice.

```
Game X closed after 8 minutes: the PC's memory was full
=======================================================
2026-12-16 05:11

50 seconds before that, the system had to close "python3" because the PC's memory (RAM) was full. That's most likely why the game closed. Before you play again, close programs you don't need, web browsers first.

What you can do
---------------
  To see which programs use the most memory, open System Monitor from the app menu.
  If it still happens, turn down the texture quality in the game's settings. That needs less memory.

Details
-------
  The system closed "python3" at 05:11:00. It was using 26.0 GB of memory.
  It ran from 05:03:44 to 05:11:50.
  Its launcher noted the code 1. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The same, and the game ended without an error

Reason from: likely. Saved, with a notice.

```
"Game X" closed after 50 seconds: the PC's memory was full
==========================================================
2026-12-16 05:04

10 seconds before that, the system had to close another program because the PC's memory (RAM) was full. That can be why the game closed. Before you play again, close programs you don't need, web browsers first. If you closed it yourself, ignore this.

What you can do
---------------
  To see which programs use the most memory, open System Monitor from the app menu.
  If it still happens, turn down the texture quality in the game's settings. That needs less memory.

Details
-------
  The system closed another program at 05:04:24.
  It ran from 05:03:44 to 05:04:34.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The drive with the game is gone

Reason from: likely. Saved, with a notice.

```
"Game X" closed after 40 minutes: its drive is gone
===================================================
2026-12-16 05:43

The drive with this game isn't there any more. That's most likely why the game closed. Plug it in again, or restart the PC if it's a built-in drive. Then restart Steam and start the game.

What you can do
---------------
  If the drive disappears again, try another cable or USB port. A built-in drive that disappears may be failing: copy your saved games and files to another one.

Details
-------
  Steam's list still has this game on a drive that isn't there.
  It ran from 05:03:44 to 05:43:44.
  Its launcher noted the code 135. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The PC had just woken up

Reason from: likely. Saved, with a notice.

```
"Game X" crashed 20 seconds after the PC woke up
================================================
2026-12-16 13:06

Some games can't go on after the PC has slept. That's most likely why the game closed. Start it again. Next time, save and close the game before the PC sleeps. If you were just closing it, nothing's wrong.

Details
-------
  The PC woke up at 13:05:44.
  The system recorded the crash (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 13:06:04 (8 hours).
  Its launcher noted the code 139. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A crash of a game without an anti-cheat

Reason from: recorded. Saved, with a notice.

```
"Game X" crashed after 40 seconds
=================================
2026-12-16 05:04

Start it again. If it keeps crashing, check the game's files in Steam. If you were just closing it, nothing's wrong: some games crash on the way out.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  The system recorded the crash (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 05:04:24.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A program that couldn't be started

Reason from: recorded. Saved, with a notice.

```
"Game X" couldn't start
=======================
2026-12-16 05:03

A file that it needs is most likely missing or damaged. Start it again. If that doesn't help, install the game again.

What you can do
---------------
  If you use mods, switch them off first: they're often the reason, and installing the game again can remove them.

Details
-------
  It ran from 05:03:44 to 05:03:45 (1 second).
  Its launcher noted the code 127. A normal end is 0.
```

## The same for a game made for Linux

Reason from: recorded. Saved, with a notice.

```
"Game X" couldn't start
=======================
2026-12-16 05:03

A file that it needs is most likely missing or damaged. Start it again. If that doesn't help, check the game's files in Steam.

What you can do
---------------
  This is the game's Linux version. To use its Windows version instead, open the game's Properties > Compatibility in Steam and choose a Proton version.
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.

Details
-------
  It ran from 05:03:44 to 05:03:45 (1 second).
  Its launcher noted the code 127. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The same for a program that was added to Steam by hand

Reason from: recorded. Saved, with a notice.

```
A game that you added to Steam couldn't start
=============================================
2026-12-16 05:03

A file that it needs is most likely missing or damaged, or Proton isn't installed. Start it again. If that doesn't help, install the game again.

What you can do
---------------
  In Steam, open the game's Properties > Shortcut and check that its program is still in that place.
  Check that Proton is there: search for "Proton" in your Steam Library. If no version is installed, install one.
  If you use mods, switch them off first: they're often the reason, and installing the game again can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  It ran from 05:03:44 to 05:03:45 (1 second).
  Its launcher noted the code 127. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Call of Duty, and Proton is missing

Reason from: recorded. Saved, with a notice.

```
Call of Duty couldn't start
===========================
2026-12-16 05:03

A file that it needs is most likely missing or damaged, or Proton isn't installed. The game doesn't support Linux anyway. Its anti-cheat, RICOCHET, only runs on Windows. No setting on this PC changes that. To play it, use Windows.

Details
-------
  It ran from 05:03:44 to 05:03:45 (1 second).
  Its launcher noted the code 127. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## No reason found

Reason from: unknown. Saved, with a notice.

```
Game X closed after 14 seconds without saying why
=================================================
2026-12-16 05:03

It left no error and no crash report. Start it again and watch for a message in the game's own window. If you closed it yourself, ignore this.

What you can do
---------------
  If there's no message, check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  Windows games can crash without leaving a record.
  It ran from 05:03:44 to 05:03:58.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## No reason found, and the system's list of crashes can't be read

Reason from: unknown. Saved, with a notice.

```
Game X closed after 14 seconds without saying why
=================================================
2026-12-16 05:03

It left no error. Start it again and watch for a message in the game's own window. If you closed it yourself, ignore this.

What you can do
---------------
  If there's no message, check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  It ran from 05:03:44 to 05:03:58.
  TGOS couldn't read the system's list of crashes.
  Easy Anti-Cheat wrote: "Easy Anti-Cheat successfully loaded in-game" (number 301).
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## No reason found, for a game that TGOS doesn't know

Reason from: unknown. Saved, no notice.

```
"Game X" closed after 14 seconds without saying why
===================================================
2026-12-16 05:03

It left no error. Start it again and watch for a message in the game's own window. If you closed it yourself, ignore this.

What you can do
---------------
  If there's no message, check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  It ran from 05:03:44 to 05:03:58.
  TGOS couldn't read the system's list of crashes.
  These are TGOS's own security checks of this PC, not the game's.
  ? Not clear: "Only signed drivers can be loaded" (K-2)
  (14 lines: Passed)
```

## A game with a story mode and closed online play

Reason from: unknown. Saved, with a notice.

```
Game X closed after 14 seconds without saying why
=================================================
2026-12-16 05:03

It left no error and no crash report. Start it again and watch for a message in the game's own window. If you closed it yourself, ignore this. Its online play is blocked on Linux, but its story mode isn't.

What you can do
---------------
  If there's no message, check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  Windows games can crash without leaving a record.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The same, with an error code

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error (code 5)
=====================================================
2026-12-16 05:03

Start it again. If it keeps happening, check the game's files in Steam. If you closed it yourself, nothing's wrong. Its online play is blocked on Linux, but its story mode isn't.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  Windows games can crash without leaving a record.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A game that only asks for Secure Boot in a part of it (on Windows)

Reason from: known. Saved, with a notice.

```
Rust closed after 14 seconds: it doesn't support Linux
======================================================
2026-12-16 05:03

The publisher hasn't turned on Linux support for its anti-cheat, Easy Anti-Cheat. That's most likely why the game closed. No setting on this PC changes that. To play it, use Windows.

What you can do
---------------
  On Windows, this game (or a part of it) also needs Secure Boot. That's off or missing on this PC. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

Details
-------
  The game didn't say why it closed. The reason is from TGOS's list of games, last checked on December 22, 2026.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Secure Boot is off or not set up (SB-1).
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  (12 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A game that was seen to run on SteamOS only

Reason from: known. Saved, with a notice.

```
Game X closed after 100 seconds: on Linux it only runs on SteamOS
=================================================================
2026-12-16 05:05

On Linux, its anti-cheat (BattlEye) has only let it run on SteamOS, Valve's own system. That's most likely why the game closed. To play it, use Windows. If you closed it yourself, ignore this.

Details
-------
  The game didn't say why it closed. The reason is from TGOS's list of games, last checked on December 22, 2026.
  TGOS and SteamOS are two different systems.
  It ran from 05:03:44 to 05:05:24.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Call of Duty after a reset of the firmware: TPM, Secure Boot and IOMMU are off

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds: it doesn't support Linux
==============================================================
2026-12-16 05:03

Its anti-cheat, RICOCHET, only runs on Windows. That's most likely why the game closed. No setting on this PC changes that. To play it, use Windows.

What you can do
---------------
  On Windows, this game (or a part of it) also needs Secure Boot. That's off or missing on this PC. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  On Windows, this game (or a part of it) also needs a security chip (TPM 2.0). That's off or missing on this PC. If this PC also has Windows, get its BitLocker recovery key first here too. Turn on the TPM 2.0 in the BIOS settings. It's also called Intel PTT or AMD fTPM.
  To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

Details
-------
  The game didn't say why it closed. The reason is from TGOS's list of games, last checked on December 22, 2026.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: No working TPM 2.0 security chip was found (TPM-1).
  ✘ Failed: Secure Boot is off or not set up (SB-1).
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: If this PC also has Windows, get its BitLocker recovery key first here too. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart. TGOS can only check this once the security chip (TPM) works.
  ? Not proven, because without the security chip (TPM) nothing can prove it: "The start of the PC was recorded in the security chip" (MB-1)
  ? Not proven, because without the security chip (TPM) nothing can prove it: "Only signed drivers can be loaded" (K-2)
  ? Not proven, because without the security chip (TPM) nothing can prove it: "The kernel is locked against changes from the start (lockdown)" (K-3)
  ? Not proven, because without the security chip (TPM) nothing can prove it: "The kernel can't be swapped while the PC runs (kexec is off from the start)" (K-4)
  ? Not proven, because without the security chip (TPM) nothing can prove it: "The record names every part that started the PC" (MB-2)
  ? Not proven, because without the security chip (TPM) nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because without the security chip (TPM) nothing can prove it: "No unknown keys were added to Secure Boot" (SB-3)
  ? Not proven, because without the security chip (TPM) nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  ? Not proven, because without the security chip (TPM) nothing can prove it: "No start option weakens the protection" (K-6)
  ? Not proven, because without the security chip (TPM) nothing can prove it: "The system's start files are those of a published TGOS version" (K-10)
  (1 line: Passed)
  Measured at 04:48 on 2026-12-16.
```

## General mode, and Secure Boot off as well

Reason from: likely. Saved, with a notice.

```
Game X closed after 14 seconds: TGOS is in General mode
=======================================================
2026-12-16 05:03

General mode switches off protections that Easy Anti-Cheat needs. That's most likely why the game closed. Restart the PC to get back to Protected Gaming Mode. Then start the game again. A restart doesn't fix Secure Boot: read the steps.

What you can do
---------------
  How to turn on Secure Boot: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

Details
-------
  The game didn't say why it closed. Epic publishes what Easy Anti-Cheat needs on Linux, and TGOS checks for the same things.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Secure Boot is off or not set up (SB-1).
  ✘ Failed: Unsigned drivers can be loaded, or one is loaded (K-2).
  ✘ Failed: The start options don't lock the kernel against changes (lockdown) (K-3).
  ✘ Failed: The start options don't forbid swapping the kernel while the PC runs (kexec) (K-4).
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1).
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's start files are those of a published TGOS version" (K-10)
  (6 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The game ran before the PC was restarted

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds: it doesn't support Linux
==============================================================
2026-12-16 05:03

Its anti-cheat, RICOCHET, only runs on Windows. That's most likely why the game closed. No setting on this PC changes that. To play it, use Windows.

Details
-------
  The game didn't say why it closed. The reason is from TGOS's list of games, last checked on December 22, 2026.
  It ran from 05:03:44 to 05:03:58.
  The PC was restarted after that, so there are no security checks from then.
```

## The launcher found something, and TGOS has no result

Reason from: found. Saved, with a notice.

```
Game X closed after 14 seconds: its anti-cheat needs Secure Boot
================================================================
2026-12-16 05:03

Secure Boot isn't on. That's most likely why the game closed. Open the TGOS Security Dashboard and press "Check now". The Overview page then says what to do.

Details
-------
  The game didn't say why it closed. Epic's launcher had checked this PC just before, and wrote: SecureBoot.
  It ran from 05:03:44 to 05:03:58.
```

## The PC's clock was changed while the game ran

Reason from: said. Saved, with a notice.

```
Game X closed: its anti-cheat isn't set up for Linux
====================================================
2026-12-16 05:03

Easy Anti-Cheat found no Linux version of itself in this game. Most likely the publisher has turned Linux support off again. No setting on this PC changes that. To play it, use Windows.

What you can do
---------------
  Look at the game's news: Linux support may be off for now, or for good.

Details
-------
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
  Epic doesn't publish what these numbers mean. The explanation above is from reports of other players.
  It started at 05:03:44. The PC's clock changed while it ran, so there's no telling how long it ran or whether it crashed.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The third short start in a row

Reason from: unknown. Saved, no notice.

```
"Game X" closed after 72 seconds without saying why
===================================================
2026-12-16 05:04

That's 3 times in a row. It left no error and no crash report. Start it again and watch for a message in the game's own window. If you closed it yourself, ignore this.

What you can do
---------------
  If there's no message, check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  Windows games can crash without leaving a record.
  It ran from 05:03:44 to 05:04:56.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A process of the game crashed before its end

Reason from: unknown. Saved, with a notice.

```
Game X closed after 50 seconds: a part of it had crashed
========================================================
2026-12-16 05:04

That can be why the game closed. Start it again. If it keeps happening, check the game's files in Steam.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  It ran from 05:03:44 to 05:04:34.
  One of its processes crashed at 05:03:46. That can also have been a helper that the game doesn't need.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A number of Easy Anti-Cheat's that TGOS doesn't know

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat reported a problem
==================================================================
2026-12-16 05:03

It wrote: "Something else". Start the game again. If it keeps happening, search for that message on the game's support pages.

Details
-------
  The number of that message is 999.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A game with EA Javelin

Reason from: known. Saved, with a notice.

```
Game X closed after 14 seconds: it doesn't support Linux
========================================================
2026-12-16 05:03

Its anti-cheat, Javelin, only runs on Windows. That's most likely why the game closed. No setting on this PC changes that. To play it, use Windows.

Details
-------
  The game didn't say why it closed. The reason is from TGOS's list of games, last checked on December 22, 2026.
  Did a small window say "Wine, Proton, and Steam Deck are not supported by this application!"? That was the game: it doesn't let Linux in.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A game with Valve's own anti-cheat

Reason from: unknown. Saved, no notice.

```
Game X closed after 14 seconds without saying why
=================================================
2026-12-16 05:03

It left no error and no crash report. Start it again and watch for a message in the game's own window. If you closed it yourself, ignore this.

What you can do
---------------
  If there's no message, check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  Windows games can crash without leaving a record.
  It ran from 05:03:44 to 05:03:58.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Epic's launcher names a signal

Reason from: recorded. Saved, with a notice.

```
Game X crashed after 14 seconds
===============================
2026-12-16 05:03

This looks like an ordinary crash, not like a failed security check. Start it again. If it keeps crashing, install the game again.

What you can do
---------------
  If you use mods, switch them off first: they're often the reason, and installing the game again can remove them.

Details
-------
  The game's launcher recorded the crash (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 05:03:58.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A crash an hour after Easy Anti-Cheat had not reached its server

Reason from: recorded. Saved, with a notice.

```
Game X crashed after 67 minutes
===============================
2026-12-16 06:10

If you were just closing it, nothing's wrong: some games crash on the way out. If not, start it again, and if it keeps crashing, check the game's files in Steam.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  The system recorded the crash (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 06:10:24.
  Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505).
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The graphics card stopped responding, and the driver named the game

Reason from: recorded. Saved, with a notice.

```
Game X closed after 50 minutes: the graphics card stopped responding
====================================================================
2026-12-16 05:53

12 seconds before that, the card stopped responding, and the driver restarted the part of it that had stopped. That's most likely why the game closed. Start it again: this can happen once in a while, and you don't need to fix anything.

What you can do
---------------
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. You can turn it off in the BIOS settings. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  At 05:53:32 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "Ring gfx_0.0.0 reset succeeded".
  It named the program whose work it stopped: "game.exe". That was the game. That's no proof of a fault in it: the game, the driver or the card itself can be the cause.
  The system also recorded a crash of the game (signal 6). Games often crash when they lose the card.
  It ran from 05:03:44 to 05:53:44.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The whole graphics card had to be restarted

Reason from: recorded. Saved, with a notice.

```
Game X closed after 5 minutes: the graphics card stopped responding
===================================================================
2026-12-16 05:08

20 seconds before that, the card stopped responding, and the driver restarted it. That's most likely why the game closed. Start it again: this can happen once in a while, and you don't need to fix anything.

What you can do
---------------
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. You can turn it off in the BIOS settings. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  At 05:08:24 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "GPU reset(1) succeeded!".
  It named the program whose work it stopped: "kwin_wayland". That's no proof of a fault in it: the game, the driver or the card itself can be the cause.
  It ran from 05:03:44 to 05:08:44.
  Its launcher noted the code 1. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The graphics card did not come back

Reason from: recorded. Saved, with a notice.

```
"Game X" closed after 50 minutes: the graphics card stopped responding
======================================================================
2026-12-16 05:53

90 seconds before that, the card stopped responding, and the driver couldn't restart it. That's most likely why the game closed. Restart the PC before you play again.

What you can do
---------------
  If the screen stays black, hold the left Ctrl, left Alt and Delete keys down together for five seconds, once, and wait two minutes: the PC should close everything and restart. Pressed again, the keys restart it at once, and what's not saved is lost. If they do nothing, hold the power button.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. You can turn it off in the BIOS settings. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  At 05:52:14 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "GPU Recovery Failed: -110".
  It named the program whose work it stopped: "game.exe". That's no proof of a fault in it: the game, the driver or the card itself can be the cause.
  It ran from 05:03:44 to 05:53:44.
  Its launcher noted the code 137. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Only a browser's work was stopped

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error (code 1)
=====================================================
2026-12-16 05:03

Start it again. If it keeps happening, check the game's files in Steam. If you closed it yourself, nothing's wrong.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  Windows games can crash without leaving a record.
  It ran from 05:03:44 to 05:03:58.
  At 05:03:47 the graphics card stopped responding, and the driver restarted the part of it that had stopped. That hit "firefox", not the game.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Fortnite closed in order after half a minute

Reason from: unknown. Saved, with a notice.

```
Fortnite closed after 30 seconds
================================
2026-12-16 05:04

It shut down normally, by its own log. Start it again and watch for a message in the game's own window. If you closed it yourself, ignore this.

What you can do
---------------
  If there's no message, install the game again.
  If you use mods, switch them off first: they're often the reason, and installing the game again can remove them.

Details
-------
  It ran from 05:03:44 to 05:04:14.
  A process that was left over crashed at 05:53:34.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The part of the desktop that shows the game crashed

Reason from: recorded. Saved, with a notice.

```
Game X closed after 50 minutes: a part of the desktop crashed
=============================================================
2026-12-16 05:53

2 seconds before that, the part of the desktop that shows Steam and most games (Xwayland) crashed, and the game lost its window. The desktop starts it again by itself, so just start the game again. If it keeps happening, restart the PC.

What you can do
---------------
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  The system recorded that crash at 05:53:42.
  It ran from 05:03:44 to 05:53:44.
  Its launcher noted the code 1. A normal end is 0.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The game crashed while it was cleaning up, after its work

Reason from: recorded. Saved, no notice.

```
Game X crashed while it was closing
===================================
2026-12-16 05:05

The game had already finished when it hit an error, so there's nothing you need to do. If it closed while you were playing, start it again. If it keeps happening, check the game's files in Steam.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  The system recorded the crash (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 05:05:14 (90 seconds).
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The program around the game crashed, which a player puts there

Reason from: recorded. Saved, with a notice.

```
Game X closed after 90 seconds: "gamescope-wl" crashed
======================================================
2026-12-16 05:05

"gamescope-wl", which runs around the game, crashed and took the game with it. If you were just closing it, nothing's wrong. If not, start it again. If it keeps happening, try it without that: in Steam, open the game's Properties > General and look at its launch options.

Details
-------
  The system recorded the crash of "gamescope-wl" (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 05:05:14.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The rest of a game that had crashed was stopped with Steam's button

Reason from: recorded. Saved, no notice.

```
Game X closed after 11 minutes: a part of it had crashed
========================================================
2026-12-16 05:14

What was left of it was closed after that. Start it again. If it keeps happening, check the game's files in Steam.

What you can do
---------------
  How to check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  It ran from 05:03:44 to 05:14:24.
  One of its processes crashed at 05:10:24. That can also have been a helper that the game doesn't need.
  Its launcher noted the code 143. A normal end is 0.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Steam's log has no exit code, and the PC records no crashes

Reason from: unknown. Saved, with a notice.

```
Game X closed after 40 seconds without saying why
=================================================
2026-12-16 05:04

Start it again and watch for a message in the game's own window. If you closed it yourself, ignore this.

What you can do
---------------
  If there's no message, check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Steam, open the game's Properties > Compatibility.

Details
-------
  It ran from 05:03:44 to 05:04:24.
  Recording crashes is switched off on this PC.
  Steam didn't write down how it ended.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A game of Heroic's crashed

Reason from: recorded. Saved, with a notice.

```
"Game X" crashed after 40 seconds
=================================
2026-12-16 05:04

Start it again. If it keeps crashing, check the game's files in Heroic. If you were just closing it, nothing's wrong: some games crash on the way out.

What you can do
---------------
  How to check the game's files: in Heroic, open the game's page, then the menu with the three dots, and pick Verify and Repair. If you use mods, switch them off first: they're often the reason, and this check can remove them.

Details
-------
  The game's launcher recorded the crash (signal 11: the program used a wrong memory address).
  It ran from 05:03:44 to 05:04:24.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The same for a Windows game that was added by hand: Wine wrote it down

Reason from: recorded. Saved, with a notice.

```
"Game X" crashed after 40 seconds
=================================
2026-12-16 05:04

Start it again. If it keeps crashing, install the game again. If you were just closing it, nothing's wrong: some games crash on the way out.

What you can do
---------------
  If you use mods, switch them off first: they're often the reason, and installing the game again can remove them.
  Still no luck? Try another Proton version: in Heroic, open the game's Settings and pick another Wine Version.

Details
-------
  Wine, which runs Windows games here, wrote about Quail.exe: "Unhandled page fault on read access to 0000000000000008 at address 0000000140001534".
  It was started at 05:03:44 and ended at 05:04:24. That includes the time that Heroic needed to get it ready.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The same after two hours

Reason from: recorded. Saved, no notice.

```
"Game X" closed after 2 hours: Quail.exe had crashed
====================================================
2026-12-16 07:03

If you were just closing it, nothing's wrong: some games crash on the way out. If not, start it again, and if it keeps crashing, check the game's files in Heroic.

What you can do
---------------
  How to check the game's files: in Heroic, open the game's page, then the menu with the three dots, and pick Verify and Repair. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Heroic, open the game's Settings and pick another Wine Version.

Details
-------
  Wine, which runs Windows games here, wrote about Quail.exe: "Unhandled page fault on read access to 0000000000000008 at address 0000000140001534".
  It was started at 05:03:44 and ended at 07:03:44. That includes the time that Heroic needed to get it ready.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A helper of a Windows game crashed, and the game went on

Reason from: unknown. Saved, no notice.

```
"Game X" closed after 100 seconds: a part of it had crashed
===========================================================
2026-12-16 05:05

That can be why the game closed. Start it again. If it keeps happening, check the game's files in Heroic. If you closed it yourself, ignore this.

What you can do
---------------
  How to check the game's files: in Heroic, open the game's page, then the menu with the three dots, and pick Verify and Repair. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Heroic, open the game's Settings and pick another Wine Version.

Details
-------
  It was started at 05:03:44 and ended at 05:05:24. That includes the time that Heroic needed to get it ready.
  Wine, which runs Windows games here, wrote about helper.exe: "Unhandled page fault on read access to 0000000000000008 at address 0000000140001534". That can also have been a helper that the game doesn't need.
  Heroic doesn't note whether a game ended with an error.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Heroic didn't start the game, and showed that in a window

Reason from: said. Saved, no notice.

```
"Game X" couldn't start
=======================
2026-12-16 05:03

Heroic didn't start the game. It wrote: "Mangohud is enabled, but `mangohud` executable could not be found on $PATH. Make sure to install Mangohud's flatpak package with runtime 26.08 and restart Heroic". Fix that in Heroic, then start the game again.

Details
-------
  That was at 05:03:44.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## Heroic's tool for Epic's games didn't start the game

Reason from: said. Saved, with a notice.

```
"Game X" couldn't start
=======================
2026-12-16 05:03

Heroic didn't start the game. It wrote: "Game is out of date, please update or launch with update check skipping!". Fix that in Heroic, then start the game again.

Details
-------
  That was at 05:03:44.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## The same, because the player is signed out of Epic in Heroic

Reason from: said. Saved, no notice.

```
"Game X" couldn't start
=======================
2026-12-16 05:03

Heroic didn't start the game. It wrote: "No saved credentials". That means that you're signed out of Epic there. Sign in to Epic again in Heroic, then start the game.

Details
-------
  That was at 05:03:44.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A signal ended a game of Heroic's, and TGOS doesn't know the word for it in the PC's language

Reason from: recorded. Saved, no notice.

```
"Game X" closed after 40 seconds: it crashed, or something ended it
===================================================================
2026-12-16 05:04

Heroic's log of the game doesn't say which. Start it again. If it keeps happening, check the game's files in Heroic. If you closed it yourself, nothing's wrong.

What you can do
---------------
  How to check the game's files: in Heroic, open the game's page, then the menu with the three dots, and pick Verify and Repair. If you use mods, switch them off first: they're often the reason, and this check can remove them.

Details
-------
  It ran from 05:03:44 to 05:04:24.
  Heroic doesn't note whether a game ended with an error.
  These are TGOS's own security checks of this PC, not the game's.
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A game of Heroic's that TGOS's list says needs Windows

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds: it doesn't support Linux
==============================================================
2026-12-16 05:03

Its anti-cheat, RICOCHET, only runs on Windows. That's most likely why the game closed. No setting on this PC changes that. To play it, use Windows.

What you can do
---------------
  On Windows, this game (or a part of it) also needs Secure Boot. That's off or missing on this PC. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

Details
-------
  The game didn't say why it closed. The reason is from TGOS's list of games, last checked on December 22, 2026.
  It was started at 05:03:44 and ended at 05:03:58. That includes the time that Heroic needed to get it ready.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Secure Boot is off or not set up (SB-1).
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  (12 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## A game of Heroic's with an anti-cheat, and nothing is written down

Reason from: unknown. Saved, no notice.

```
Game X closed after 14 seconds without saying why
=================================================
2026-12-16 05:03

It left no crash report. Start it again and watch for a message in the game's own window. If you closed it yourself, ignore this.

What you can do
---------------
  If there's no message, check the game's files: in Heroic, open the game's page, then the menu with the three dots, and pick Verify and Repair. If you use mods, switch them off first: they're often the reason, and this check can remove them.
  Still no luck? Try another Proton version: in Heroic, open the game's Settings and pick another Wine Version.

Details
-------
  Windows games can crash without leaving a record.
  It was started at 05:03:44 and ended at 05:03:58. That includes the time that Heroic needed to get it ready.
  Heroic doesn't note whether a game ended with an error.
  Easy Anti-Cheat left no message for this start.
  These are TGOS's own security checks of this PC, not the game's. One that failed is only the reason if the text above says so.
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  (12 lines: Passed)
  Measured at 04:48 on 2026-12-16.
```

## While a game runs: the graphics card was restarted (a notice over the game)

Reason from: recorded. Saved, with a notice.

```
The graphics card stopped responding
====================================
2026-12-16 05:08

That was at 05:08, while Game X was running, and the driver restarted the part of it that had stopped. If the game is frozen, close it with Alt+F4 and start it again. Otherwise just keep playing.

What happened
-------------
  The graphics card stopped responding at 05:08, while Game X was running, and the driver restarted the part of it that had stopped. The program whose work was stopped loses its picture then, and most games close or freeze.

What you can do
---------------
  If Game X is frozen, close it with Alt+F4 and start it again. If it doesn't close, press Stop in Steam, or say yes if the system asks whether to end it. The same goes for any other program that froze or closed.
  This can happen once in a while on any system, and you don't need to fix anything.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. You can turn it off in the BIOS settings. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  At 05:08:24 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "Ring gfx_0.0.0 reset succeeded".
  It named the program whose work it stopped: "game.exe". That's no proof of a fault in it: the game, the driver or the card itself can be the cause.
```

## While a game runs: the graphics card did not come back

Reason from: recorded. Saved, with a notice.

```
The graphics card stopped responding
====================================
2026-12-16 05:08

That was at 05:08, while Game X was running, and the driver couldn't restart it. Save what you can, and restart the PC.

What happened
-------------
  The graphics card stopped responding at 05:08, while Game X was running, and the driver couldn't restart it. Every open program can lose its picture then, and most games close or freeze.

What you can do
---------------
  Save what you can in other programs.
  Restart the PC before you play again. If the screen stays black, hold the left Ctrl, left Alt and Delete keys down together for five seconds, once, and wait two minutes: the PC should close everything and restart. Pressed again, the keys restart it at once, and what's not saved is lost. If they do nothing, hold the power button.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. You can turn it off in the BIOS settings. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  At 05:08:24 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "GPU Recovery Failed: -110".
  It named the program whose work it stopped: "game.exe". That's no proof of a fault in it: the game, the driver or the card itself can be the cause.
```

## At the next login: the desktop had ended

Reason from: recorded. Saved, with a notice.

```
The graphics card stopped responding before this login
======================================================
2026-12-16 05:08

That was at 05:08, and the driver restarted it. That can be why the desktop closed. It's working again, so just open your programs again.

What happened
-------------
  At 05:08 the graphics card stopped responding, and the driver restarted it. Every open program loses its picture then, and most games close or freeze.
  The desktop needs the card too. If it can't go on after that, it ends, and the login screen comes back.

What you can do
---------------
  This can happen once in a while on any system, and you don't need to fix anything.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. You can turn it off in the BIOS settings. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  At 05:08:24 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "GPU reset(1) succeeded!".
  The driver named the program whose work it stopped. Its name isn't shown here, because the program can have been another person's.
```

## At the next login: the PC was restarted after that

Reason from: recorded. Saved, with a notice.

```
The graphics card stopped responding before the PC was restarted
================================================================
2026-12-16 05:08

That was on December 16 at 05:08. The restart gave the card a fresh start, so just play on. If the screen ever stays black, hold the left Ctrl, left Alt and Delete keys down together for five seconds, once. The PC should restart within two minutes.

What happened
-------------
  On December 16 at 05:08 the graphics card stopped responding, and the driver couldn't restart it. Soon after that the PC was restarted or switched off.
  After a stop like that, the screen can stay black even though the rest of the PC still works. The next start begins from scratch, for the card too.

What you can do
---------------
  If the screen ever stays black, hold the left Ctrl, left Alt and Delete keys down together for five seconds, once, and wait two minutes: the PC should close everything and restart. Pressed again, the keys restart it at once, and what's not saved is lost. If they do nothing, hold the power button.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. You can turn it off in the BIOS settings. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  At 05:08:24 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "GPU Recovery Failed: -110".
  The driver named the program whose work it stopped. Its name isn't shown here, because the program can have been another person's.
```

## Any program that crashes (from here on: programs, not games)

```
Kate crashed
============
2026-12-16 05:04

It hit an error at 05:04 and had to stop. Start it again. If it keeps crashing, restart the PC. If you were just closing it, nothing's wrong.

What you can do
---------------
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.
  To report it to the people who make the program, send them what's under Details.

Details
-------
  05:04:34: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kate".
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## The same program on a third day: the last notice about it

```
Kate crashed
============
2026-12-16 05:04

It hit an error at 05:04 and had to stop. Start it again. If it keeps crashing, restart the PC. For the next two weeks, crashes like this only show up under Problems.

What you can do
---------------
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.
  To report it to the people who make the program, send them what's under Details.

Details
-------
  05:04:34: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kate".
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## A program that had finished, and crashed while it cleaned up (saved, no notice)

```
Kate crashed while closing
==========================
2026-12-16 05:04

It had already finished when it hit an error at 05:04, so there's nothing you need to do. If it closed while you were using it, start it again. If it keeps happening, restart the PC.

What you can do
---------------
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.
  To report it to the people who make the program, send them what's under Details.

Details
-------
  05:04:34: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kate".
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## The same program again, inside the graphics driver, with its last words

```
Kate crashed again
==================
2026-12-16 05:04

It hit an error inside the graphics driver at 05:04 and had to stop. That's the second time in a day. Start it again. If it keeps crashing, restart the PC. If you were just closing it, nothing's wrong.

What you can do
---------------
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.
  To report it to the people who make the program, send them what's under Details.

Details
-------
  05:04:34: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kate".
  The crash was in "libgallium-26.1.4.so", a part of the graphics driver.
  Before it crashed, it wrote: "terminate called after throwing an instance of 'std::bad_alloc'".
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## A game that a launcher started which TGOS doesn't know

```
"Celeste.bin.x86_64" crashed
============================
2026-12-16 05:04

Lutris had started it. It hit an error at 05:04 and had to stop. Start it again. If it keeps crashing, look for an update of it, or install it again. If you were just closing it, nothing's wrong.

What you can do
---------------
  To report it to the people who make the program, send them what's under Details.

Details
-------
  05:04:34: the system recorded its crash (signal 11: the program used a wrong memory address).
  The file that crashed: "~/Games/Celeste/Celeste.bin.x86_64".
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## A program, and the graphics card had stopped responding

```
Kate crashed: the graphics card stopped responding
==================================================
2026-12-16 05:04

Just before that, the card stopped responding, and the driver restarted it. That's most likely why it crashed. Start it again: this can happen once in a while, and you don't need to fix anything.

What you can do
---------------
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. You can turn it off in the BIOS settings. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  05:04:34: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kate".
  At 05:08:24 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "GPU reset(1) succeeded!".
  It named the program whose work it stopped: "kwin_wayland". That's no proof of a fault in it: the game, the driver or the card itself can be the cause.
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## A program, and the PC's memory was full

```
Kate crashed: the PC's memory was full
======================================
2026-12-16 05:04

Just before that, the system had to close "chrome" because the PC's memory (RAM) was full. That's most likely why it crashed. Before you start it again, close programs you don't need, web browsers first.

What you can do
---------------
  To see which programs use the most memory, open System Monitor from the app menu.

Details
-------
  05:04:34: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kate".
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## A program, and the PC had just woken up

```
Kate crashed right after the PC woke up
=======================================
2026-12-16 05:04

Some programs can't go on after the PC has slept. That's most likely why it crashed. Just start it again.

What you can do
---------------
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.
  To report it to the people who make the program, send them what's under Details.

Details
-------
  05:04:34: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kate".
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## A program, and the disk is full

```
Kate crashed: the disk is full
==============================
2026-12-16 05:04

There's no room left on the disk. That's most likely why it crashed. Make some room, for example by uninstalling a game you don't play. Then start it again.

Details
-------
  05:04:34: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kate".
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## Two programs within seconds

```
Kate and "My tool" crashed
==========================
2026-12-16 05:04

Kate and "My tool" crashed within seconds of each other, at 05:04. That can have one common cause, such as the desktop or the graphics driver. Start them again. If it keeps happening, restart the PC.

What you can do
---------------
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  05:04:34: the system recorded the crash of Kate (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kate".
  05:04:35: the system recorded the crash of "My tool" (signal 11: the program used a wrong memory address).
  The technical record: run coredumpctl info 4000 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## The desktop, and what went with it

```
The desktop crashed and came back
=================================
2026-12-16 05:04

The program that draws all windows (KWin) crashed at 05:04, and the system started it again. Kate and "My tool" went with it. Start them again, and check that your last changes were saved.

What you can do
---------------
  If it keeps happening, restart the PC.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  05:04:36: the system recorded the crash of kwin_wayland (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/kwin_wayland".
  05:04:34: the system recorded the crash of Kate (signal 6: the program gave up by itself).
  05:04:35: the system recorded the crash of "My tool" (signal 11: the program used a wrong memory address).
  The technical record: run coredumpctl info 4002 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## The part of the desktop that shows Steam and games

```
A part of the desktop crashed: Steam and games may have closed
==============================================================
2026-12-16 05:04

The part that shows Steam, most games and some other programs (Xwayland) crashed at 05:04. Programs that use it close with it. Just start them again.

What you can do
---------------
  If it keeps happening, restart the PC.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  05:04:36: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/Xwayland".
  The technical record: run coredumpctl info 4002 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```

## The taskbar

```
The taskbar crashed and came back
=================================
2026-12-16 05:04

The program behind the taskbar and the wallpaper crashed at 05:04, and the system started it again. Your open programs keep running, so there's nothing you need to do.

What you can do
---------------
  If it keeps happening, restart the PC.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  05:04:36: the system recorded its crash (signal 6: the program gave up by itself).
  The file that crashed: "/usr/bin/plasmashell".
  The technical record: run coredumpctl info 4002 in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.
```
