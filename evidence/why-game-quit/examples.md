# What a player reads: examples

Made up for the tests, not seen on a PC (UNIT). `tests/test_why_game.py` compares this file with what the code writes; after a change of a sentence, write it again with
`PYTHONPATH=src:tests python3 -c 'import test_why_game as t; t.EXAMPLES.write_text(t.examples())'` and read what changed. The notice shows the title and the first paragraph.

## Call of Duty closes without a word, on a PC that passes everything

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds
====================================
2026-12-16 05:03

Most likely reason: its anti-cheat, RICOCHET, runs on Windows only, so the game doesn't let Linux PCs in. This PC passed all 15 of TGOS's own security checks. No setting on this PC will get the game to let you in.

Why it closed
-------------
  TGOS's list of games says: RICOCHET is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS doesn't know it yet.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game to Linux players.

Security checks of this PC
--------------------------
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
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: RICOCHET. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  This PC has Secure Boot: yes. This PC has a TPM 2.0: yes. The publisher asks this of Windows PCs. As far as TGOS knows, meeting it makes no difference for the game on Linux.
```

## The same with Secure Boot off

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds
====================================
2026-12-16 05:03

Most likely reason: its anti-cheat, RICOCHET, runs on Windows only, so the game doesn't let Linux PCs in. This PC passed 12 of TGOS's own 15 security checks; 1 failed (Secure Boot) and 2 couldn't be proven because of that. No setting on this PC will get the game to let you in.

Why it closed
-------------
  TGOS's list of games says: RICOCHET is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS doesn't know it yet.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game to Linux players.
  On Windows its publisher asks for Secure Boot, for the whole game or for a part of it (see below), and TGOS's own check of it fails on this PC. If what you play there needs it: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.

Security checks of this PC
--------------------------
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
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
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: RICOCHET. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  This PC has Secure Boot: no. This PC has a TPM 2.0: yes. The publisher asks this of Windows PCs. As far as TGOS knows, meeting it makes no difference for the game on Linux.
```

## The same with a crash record

Reason from: recorded. Saved, with a notice.

```
Call of Duty crashed after 40 seconds
=====================================
2026-12-16 05:04

The system recorded a crash of the game (a memory error). Whatever caused it, the game doesn't open on Linux: its anti-cheat, RICOCHET, runs on Windows only, so the game doesn't let Linux PCs in. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  The system's list of crashes has an entry for this game: a memory error (signal 11).
  An anti-cheat that turns a PC away usually closes the game without a crash. TGOS found no message from RICOCHET, so it can't rule it out.
  Whatever caused it, the game doesn't open on Linux: its anti-cheat, RICOCHET, runs on Windows only, so the game doesn't let Linux PCs in.
  How sure this is: the crash is recorded. What caused it isn't known.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game to Linux players.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:24, after 40 seconds.
  The system recorded a crash of the game (signal 11).
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: RICOCHET. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  This PC has Secure Boot: yes. This PC has a TPM 2.0: yes. The publisher asks this of Windows PCs. As far as TGOS knows, meeting it makes no difference for the game on Linux.
```

## Fortnite, and Epic's launcher found Secure Boot off

Reason from: found. Saved, with a notice.

```
Fortnite closed after 14 seconds: this PC doesn't meet Easy Anti-Cheat's requirements
=====================================================================================
2026-12-16 05:03

Epic's launcher checked this PC for Easy Anti-Cheat and found: Secure Boot is off. That's the most likely reason. This PC passed 12 of TGOS's own 15 security checks; 1 failed (Secure Boot) and 2 couldn't be proven because of that.

Why it closed
-------------
  Before this start, Epic's launcher wrote what doesn't fit Easy Anti-Cheat for Linux on this PC: Secure Boot is off (in its log: SecureBoot).
  So the game may have been turned away.
  How sure this is: what the launcher found is written down. That the game closed because of it is likely, not proven: the game itself didn't say why.

What you can do
---------------
  Secure Boot is off or not set up: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.

Security checks of this PC
--------------------------
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  (12 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Epic's launcher found a problem for Easy Anti-Cheat on this PC: Secure Boot is off.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## Fortnite in General mode

Reason from: found. Saved, with a notice.

```
Fortnite closed after 14 seconds: TGOS is in General mode
=========================================================
2026-12-16 05:03

Its anti-cheat needs protections that are off in General mode. That's the most likely reason. Restart the PC: the normal start is Protected Gaming Mode. Then start the game again. This PC passed 10 of TGOS's own 14 security checks; 3 failed (the memory protection IOMMU, the kernel lock and the lock against swapping the kernel) and 1 had no clear result.

Why it closed
-------------
  Before this start, Epic's launcher wrote what doesn't fit Easy Anti-Cheat for Linux on this PC: the kernel lockdown isn't set in the start options, kexec isn't switched off in the start options, the BPF guard is missing and the memory protection IOMMU lets everything through (in its log: Lockdown, KexecEnabled, BpfLsm, IommuPassthrough).
  TGOS's own check of the guard for kernel programs passed, so Epic's launcher and TGOS disagree.
  This start of the PC is General mode, which switches some of these protections off.
  So the game may have been turned away.
  How sure this is: what the launcher found is written down. That the game closed because of it is likely, not proven: the game itself didn't say why.

What you can do
---------------
  Restart the PC: the normal start is Protected Gaming Mode. Then start the game again.

Security checks of this PC
--------------------------
  ✘ Failed: The start options don't lock the kernel against changes (lockdown) (K-3). What to do: Restart into Protected Gaming Mode, the default start of TGOS (adds lockdown=integrity), or add lockdown=integrity to the kernel command line.
  ✘ Failed: The start options don't forbid swapping the kernel while the PC runs (kexec) (K-4). What to do: Restart into Protected Gaming Mode, the default start of TGOS (adds sysctl.kernel.kexec_load_disabled=1).
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Restart into Protected Gaming Mode, the default start of TGOS (adds intel_iommu=on iommu.passthrough=0 iommu.strict=1).
  ? Not clear: "The system's start files are those of a published TGOS version" (K-10). What to do: Restart into Protected Gaming Mode, the default start of TGOS.
  (10 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Epic's launcher found a problem for Easy Anti-Cheat on this PC: the kernel lockdown isn't set in the start options, kexec isn't switched off in the start options, the BPF guard is missing and the memory protection IOMMU lets everything through.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## Fortnite, and Epic's launcher and TGOS disagree

Reason from: found. Saved, with a notice.

```
Fortnite closed after 14 seconds: this PC doesn't meet Easy Anti-Cheat's requirements
=====================================================================================
2026-12-16 05:03

Epic's launcher checked this PC for Easy Anti-Cheat and found: the memory protection IOMMU is off and "SomethingNew". That's the most likely reason. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Before this start, Epic's launcher wrote what doesn't fit Easy Anti-Cheat for Linux on this PC: the memory protection IOMMU is off and "SomethingNew" (in its log: IommuDisabled, SomethingNew).
  TGOS's own check of the memory protection IOMMU passed, so Epic's launcher and TGOS disagree.
  So the game may have been turned away.
  How sure this is: what the launcher found is written down. That the game closed because of it is likely, not proven: the game itself didn't say why.

What you can do
---------------
  TGOS's own checks found nothing to repair. Restart the PC and start the game once more. If it stays like this, ask the game's support, and quote the words above.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Epic's launcher found a problem for Easy Anti-Cheat on this PC: the memory protection IOMMU is off and "SomethingNew".
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## Fortnite, and Epic's servers refuse the PC (the line was never seen in this form)

Reason from: said. Saved, with a notice.

```
Fortnite: Epic's servers don't let you play online right now
============================================================
2026-12-16 05:08

Fortnite wrote: "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes". This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Fortnite wrote: "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes".
  Going by its wording, that's an answer from Epic's servers about requirements that aren't met. It doesn't name them, and TGOS hasn't seen this line on a real PC before.
  How sure this is: the message is quoted from the log. What it means is TGOS's own reading of it.

What you can do
---------------
  TGOS's own checks found nothing to repair. Restart the PC and start the game once more. If it stays like this, ask the game's support, and quote the words above.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:08:44, after 5 minutes.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding in the last three minutes before the end.
  Fortnite wrote: "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes".
  Epic's launcher found nothing missing for Easy Anti-Cheat on this PC (it doesn't look at the Secure Boot keys).
```

## Easy Anti-Cheat's requirements, without a word of the launcher

Reason from: likely. Saved, with a notice.

```
Game X closed after 100 seconds: this PC doesn't meet all of Easy Anti-Cheat's requirements
===========================================================================================
2026-12-16 05:05

Easy Anti-Cheat for Linux asks for more than this PC has. What fails here: the memory protection IOMMU. That's the most likely reason. This PC passed 13 of TGOS's own 15 security checks; 2 failed (the memory protection IOMMU and the start files). If you closed the game yourself, that's the reason.

Why it closed
-------------
  Epic publishes what Easy Anti-Cheat for Linux asks for, and TGOS checks the same things. These checks fail on this PC: the memory protection IOMMU.
  So the game may have been turned away.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Devices could read the PC's memory freely (the IOMMU is off or passes everything through): Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart. If Windows with BitLocker is on this PC, have its recovery key ready first.

Security checks of this PC
--------------------------
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ✘ Failed: The system's start files aren't those of a published TGOS version (K-10). What to do: Boot an unchanged TGOS release (shortened here).
  (13 lines: Passed)
  K-10: TGOS's own demand. No anti-cheat is known to ask for it.
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:05:24, after 100 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## In a virtual machine

Reason from: likely. Saved, with a notice.

```
Game X closed after 14 seconds: this is a virtual machine
=========================================================
2026-12-16 05:03

Easy Anti-Cheat doesn't support virtual machines. That's the most likely reason. This virtual machine passed all 15 of TGOS's own security checks.

Why it closed
-------------
  This is a virtual machine. Easy Anti-Cheat doesn't support virtual machines.
  So the game may have been turned away.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Play it on a real PC. TGOS never pretends to be one.

Security checks of this PC
--------------------------
  This is a virtual machine. The results describe the virtual machine, not a real PC, and anti-cheats may refuse virtual machines.
  ✔ Passed, with a warning: A TPM 2.0 answers, but nothing shows that it's a real chip (TPM-1)
  (14 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## Steam's tool for the anti-cheat is missing

Reason from: likely. Saved, with a notice.

```
Game X closed after 14 seconds: a part of its anti-cheat is missing
===================================================================
2026-12-16 05:03

This game needs Steam's free tool "Proton EasyAntiCheat Runtime", and TGOS doesn't find it in your Steam library. That's the most likely reason. In Steam, open your Library, search for "Proton EasyAntiCheat Runtime" and install it. Then start the game again. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Easy Anti-Cheat runs on Linux through Steam's tool "Proton EasyAntiCheat Runtime". TGOS doesn't find it in your Steam library.
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  In Steam, open your Library, search for "Proton EasyAntiCheat Runtime" and install it. Then start the game again.
  If that doesn't help, start it once more. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
```

## Easy Anti-Cheat found no Linux version

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat didn't start
============================================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204). It found no Linux version of itself for this game. Most likely the game's publisher hasn't turned Linux on, or has turned it off. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "No anti-cheat module has been found for this game and platform." (number 204).
  It found no Linux version of itself for this game. Most likely the game's publisher hasn't turned Linux on, or has turned it off.
  Epic publishes no list of these numbers. The meaning is from reports of other players and developers.
  How sure this is: the message is quoted from the log. What it means is TGOS's own reading of it.

What you can do
---------------
  TGOS's list says that this game's publisher had turned Linux on. That may have changed: see the game's news.
  Play it on Windows. Only the publisher can open the game to Linux players.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
```

## Easy Anti-Cheat could not load

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat didn't start
============================================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "Failed to load the anti-cheat module." (number 206). Its Linux part couldn't be loaded. The number doesn't say why. This PC passed 14 of TGOS's own 15 security checks; 1 failed (the memory protection IOMMU).

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "Failed to load the anti-cheat module." (number 206).
  Its Linux part couldn't be loaded. The number doesn't say why.
  It can be a requirement of the game that this PC doesn't meet, or a problem with Proton.
  Epic publishes no list of these numbers. The meaning is from reports of other players and developers.
  How sure this is: the message is quoted from the log. What it means is TGOS's own reading of it.

What you can do
---------------
  Start the game once more and read the message in the small window that opens: for games with the new Easy Anti-Cheat for Linux it names the requirement.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart. If Windows with BitLocker is on this PC, have its recovery key ready first.
  (14 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Easy Anti-Cheat wrote: "Failed to load the anti-cheat module." (number 206).
```

## Easy Anti-Cheat could not load, and Epic's launcher had found Secure Boot off

Reason from: said. Saved, with a notice.

```
Fortnite closed after 14 seconds: Easy Anti-Cheat didn't start
==============================================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "Failed to load the anti-cheat module." (number 206). Its Linux part couldn't be loaded. The number doesn't say why. Most likely reason: before this start, Epic's launcher found this problem for Easy Anti-Cheat on this PC: Secure Boot is off. This PC passed 12 of TGOS's own 15 security checks; 1 failed (Secure Boot) and 2 couldn't be proven because of that.

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "Failed to load the anti-cheat module." (number 206).
  Its Linux part couldn't be loaded. The number doesn't say why.
  Most likely reason: before this start, Epic's launcher found this problem for Easy Anti-Cheat on this PC: Secure Boot is off.
  Epic publishes no list of these numbers. The meaning is from reports of other players and developers.
  How sure this is: the message is quoted from the log. What it means is TGOS's own reading of it.

What you can do
---------------
  Secure Boot is off or not set up: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
  Start the game once more and read the message in the small window that opens: for games with the new Easy Anti-Cheat for Linux it names the requirement.

Security checks of this PC
--------------------------
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  (12 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Easy Anti-Cheat wrote: "Failed to load the anti-cheat module." (number 206).
  Epic's launcher found a problem for Easy Anti-Cheat on this PC: Secure Boot is off.
```

## Easy Anti-Cheat didn't reach its server

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat didn't reach its server
=======================================================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505). It started the game without protection, which online servers don't accept. Most likely that's a network problem, not a failed security check of this PC.

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505).
  It started the game without protection, which online servers don't accept. Most likely that's a network problem, not a failed security check of this PC.
  Epic publishes no list of these numbers. The meaning is from reports of other players and developers.
  How sure this is: the message is quoted from the log. What it means is TGOS's own reading of it.

What you can do
---------------
  Check the internet connection, and try turning off any VPN, ad blocker or DNS filter. Then start the game again.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505).
```

## A crash after Easy Anti-Cheat had started

Reason from: recorded. Saved, with a notice.

```
Game X crashed after 70 seconds
===============================
2026-12-16 05:04

The system recorded a crash of the game (a memory error). Easy Anti-Cheat itself had started without a problem. That looks like an ordinary crash, not like a failed security check. This PC passed 14 of TGOS's own 15 security checks; 1 failed (the memory protection IOMMU).

Why it closed
-------------
  The system's list of crashes has an entry for this game: a memory error (signal 11).
  Easy Anti-Cheat's log says that it was loaded into the game, so it had let the game start.
  How sure this is: the crash is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart. If Windows with BitLocker is on this PC, have its recovery key ready first.
  (14 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:54, after 70 seconds.
  The system recorded a crash of the game (signal 11).
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Easy Anti-Cheat wrote: "Easy Anti-Cheat successfully loaded in-game" (number 301).
```

## A crash on a PC that also misses a requirement

Reason from: recorded. Saved, with a notice.

```
Game X crashed after 70 seconds
===============================
2026-12-16 05:04

The system recorded a crash of the game (the program gave up by itself). That looks like an ordinary crash, not like a failed security check. Apart from the crash: this PC doesn't meet all that Easy Anti-Cheat asks for. What fails here: the memory protection IOMMU. This PC passed 14 of TGOS's own 15 security checks; 1 failed (the memory protection IOMMU).

Why it closed
-------------
  The system's list of crashes has an entry for this game: the program gave up by itself (signal 6).
  An anti-cheat that turns a PC away usually closes the game without a crash. TGOS found no message from Easy Anti-Cheat, so it can't rule it out.
  Apart from the crash: this PC doesn't meet all that Easy Anti-Cheat asks for. What fails here: the memory protection IOMMU.
  How sure this is: the crash is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.
  Devices could read the PC's memory freely (the IOMMU is off or passes everything through): Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart. If Windows with BitLocker is on this PC, have its recovery key ready first.

Security checks of this PC
--------------------------
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart. If Windows with BitLocker is on this PC, have its recovery key ready first.
  (14 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:54, after 70 seconds.
  The system recorded a crash of the game (signal 6).
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## A crash at the end of an evening

Reason from: recorded. Saved, no notice.

```
Game X crashed at its end, after 3 hours
========================================
2026-12-16 08:03

The system recorded a crash of the game (a memory error). That looks like an ordinary crash, not like a failed security check. Some games crash while they close: then nothing is wrong. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  The system's list of crashes has an entry for this game: a memory error (signal 11).
  An anti-cheat that turns a PC away usually closes the game without a crash. TGOS found no message from Easy Anti-Cheat, so it can't rule it out.
  How sure this is: the crash is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 08:03:44, after 3 hours.
  The system recorded a crash of the game (signal 11).
  TGOS found no line of the graphics driver that says that the card stopped responding in the last three minutes before the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## An error code

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error
============================================
2026-12-16 05:03

It ended with the code 139, which usually stands for a memory error. That looks like a crash, but TGOS can't rule out its anti-cheat (Easy Anti-Cheat). This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  It ended with the code 139, which usually stands for a memory error. A game that closes normally ends with code 0.
  TGOS found no message from its anti-cheat (Easy Anti-Cheat).
  How sure this is: the code is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  The launcher noted that the game ended with code 139. A game that closes normally ends with code 0.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## An error after Easy Anti-Cheat had started

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error
============================================
2026-12-16 05:03

It ended with the error code 1. That looks more like a crash than like a failed security check. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  It ended with the error code 1. A game that closes normally ends with code 0.
  Easy Anti-Cheat wrote that it had loaded into the game.
  How sure this is: the code is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  The launcher noted that the game ended with code 1. A game that closes normally ends with code 0.
  Easy Anti-Cheat wrote: "Easy Anti-Cheat successfully loaded in-game" (number 301).
```

## A program that couldn't be started

Reason from: recorded. Saved, no notice.

```
"Game X" closed right away with an error
========================================
2026-12-16 05:03

Its program couldn't be started (code 127): a file is missing, or Proton isn't installed. TGOS has no result of its own security checks since the PC was started.

Why it closed
-------------
  Its program couldn't be started (code 127): a file is missing, or Proton isn't installed. So this wasn't a security check: the game itself didn't run yet.
  How sure this is: the code is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let the launcher check the game's files, if it offers that, or install the game again.

Security checks of this PC
--------------------------
  TGOS has no result of its own security checks since the PC was started. For the checks of now, open the TGOS Security Dashboard, or run: ujust tgos-status

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:45, right away.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  The launcher noted that the game ended with code 127. A game that closes normally ends with code 0.
  TGOS doesn't know whether this game has an anti-cheat: its list of games doesn't name one, and TGOS found no files of one that it knows.
```

## Call of Duty, and Proton is missing

Reason from: recorded. Saved, with a notice.

```
Call of Duty closed right away with an error
============================================
2026-12-16 05:03

Its program couldn't be started (code 127): a file is missing, or Proton isn't installed. Whatever caused it, the game doesn't open on Linux: its anti-cheat, RICOCHET, runs on Windows only, so the game doesn't let Linux PCs in. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Its program couldn't be started (code 127): a file is missing, or Proton isn't installed. So this wasn't a security check: the game itself didn't run yet.
  Whatever caused it, the game doesn't open on Linux: its anti-cheat, RICOCHET, runs on Windows only, so the game doesn't let Linux PCs in.
  How sure this is: the code is recorded. What caused it isn't known.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game to Linux players.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:45, right away.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  The launcher noted that the game ended with code 127. A game that closes normally ends with code 0.
  Its anti-cheat: RICOCHET. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  This PC has Secure Boot: yes. This PC has a TPM 2.0: yes. The publisher asks this of Windows PCs. As far as TGOS knows, meeting it makes no difference for the game on Linux.
```

## No reason found

Reason from: unknown. Saved, with a notice.

```
Game X closed after 14 seconds, and didn't say why
==================================================
2026-12-16 05:03

TGOS found no message from its anti-cheat (Easy Anti-Cheat), and found no recorded crash. This PC passed all 15 of TGOS's own security checks. If you closed the game yourself, that's the reason.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS doesn't know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## No reason found, for a game whose launcher runs in a Flatpak

Reason from: unknown. Saved, with a notice.

```
Game X closed after 14 seconds, and didn't say why
==================================================
2026-12-16 05:03

Easy Anti-Cheat wrote that it had loaded into the game, and TGOS couldn't look into the system's list of crashes. This PC passed all 15 of TGOS's own security checks. If you closed the game yourself, that's the reason.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS doesn't know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  TGOS can't match the system's list of crashes to a game whose launcher runs in a Flatpak.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Easy Anti-Cheat wrote: "Easy Anti-Cheat successfully loaded in-game" (number 301).
```

## No reason found, for a game that TGOS doesn't know

Reason from: unknown. Saved, no notice.

```
"Game X" closed after 14 seconds, and didn't say why
====================================================
2026-12-16 05:03

TGOS doesn't know of an anti-cheat in this game, and TGOS couldn't look into the system's list of crashes. This PC passed 14 of TGOS's own 15 security checks; 1 had no clear result. If you closed the game yourself, that's the reason.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS doesn't know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  ? Not clear: "Only signed drivers can be loaded" (K-2)
  (14 lines: Passed)
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  TGOS couldn't read the system's list of crashes.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  TGOS doesn't know whether this game has an anti-cheat: its list of games doesn't name one, and TGOS found no files of one that it knows.
```

## A game with a story mode and closed online play

Reason from: unknown. Saved, with a notice.

```
Game X closed after 14 seconds, and didn't say why
==================================================
2026-12-16 05:03

TGOS found no message from its anti-cheat (BattlEye), and found no recorded crash. Only its online play is closed on Linux: its publisher hasn't turned on BattlEye for Linux. Its story mode isn't affected. If you closed the game yourself, that's the reason.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  Only its online play is closed on Linux: its publisher hasn't turned on BattlEye for Linux. Its story mode isn't affected.
  How sure this is: TGOS doesn't know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: BattlEye. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## The same, with an error code

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error
============================================
2026-12-16 05:03

It ended with the error code 5. That looks like a crash, but TGOS can't rule out its anti-cheat (BattlEye). Only its online play is closed on Linux: its publisher hasn't turned on BattlEye for Linux. Its story mode isn't affected.

Why it closed
-------------
  It ended with the error code 5. A game that closes normally ends with code 0.
  TGOS found no message from its anti-cheat (BattlEye).
  Only its online play is closed on Linux: its publisher hasn't turned on BattlEye for Linux. Its story mode isn't affected.
  How sure this is: the code is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  The launcher noted that the game ended with code 5. A game that closes normally ends with code 0.
  Its anti-cheat: BattlEye. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## A game that only asks for Secure Boot in a part of it (on Windows)

Reason from: known. Saved, with a notice.

```
Rust closed after 14 seconds
============================
2026-12-16 05:03

Most likely reason: its publisher hasn't turned on Easy Anti-Cheat for Linux. This PC passed 12 of TGOS's own 15 security checks; 1 failed (Secure Boot) and 2 couldn't be proven because of that. No setting on this PC will get the game to let you in.

Why it closed
-------------
  TGOS's list of games says: Easy Anti-Cheat could run on Linux, but the publisher hasn't turned it on for this game. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS doesn't know it yet.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game to Linux players.
  On Windows its publisher asks for Secure Boot, for the whole game or for a part of it (see below), and TGOS's own check of it fails on this PC. If what you play there needs it: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.

Security checks of this PC
--------------------------
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  (12 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.

What its publisher asks for
---------------------------
  Facepunch Studios (update SHIPSHAPE), 2026-03-05: 'Servers can now opt-in to requiring TPM and Secure Boot enabled for players to connect to them. This allows EAC to work better but not all players have it set up.' Only servers with the 'Secure' tag ask for it.
  This PC has Secure Boot: no. This PC has a TPM 2.0: yes. The publisher asks this of Windows PCs. As far as TGOS knows, meeting it makes no difference for the game on Linux.
  Facepunch Studios (update LIVESTOCK), 2026-10-01: 'Our desired end goal is still to make it global for all servers in Rust, but we still have some ways to go for adoption'.
```

## A game that was seen to run on SteamOS only

Reason from: known. Saved, with a notice.

```
Game X closed after 100 seconds
===============================
2026-12-16 05:05

Most likely reason: on Linux, BattlEye was seen to let it run only on Valve's SteamOS. This PC passed all 15 of TGOS's own security checks. If you closed the game yourself, that's the reason.

Why it closed
-------------
  TGOS's list of games says: On Linux, BattlEye was seen to let this game run only on Valve's SteamOS (Steam Deck, Steam Machine). TGOS isn't SteamOS and doesn't say it is; only the publisher can open the game for other Linux systems. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS doesn't know it yet.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game to Linux players.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:05:24, after 100 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: BattlEye. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## Call of Duty after a reset of the firmware: TPM, Secure Boot and IOMMU are off

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds
====================================
2026-12-16 05:03

Most likely reason: its anti-cheat, RICOCHET, runs on Windows only, so the game doesn't let Linux PCs in. This PC passed 1 of TGOS's own 14 security checks; 3 failed (Secure Boot, the TPM security chip and the memory protection IOMMU) and 10 couldn't be proven because of those. No setting on this PC will get the game to let you in.

Why it closed
-------------
  TGOS's list of games says: RICOCHET is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS doesn't know it yet.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game to Linux players.
  On Windows its publisher asks for Secure Boot, for the whole game or for a part of it (see below), and TGOS's own check of it fails on this PC. If what you play there needs it: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
  On Windows its publisher asks for a TPM 2.0, for the whole game or for a part of it (see below), and TGOS's own check of it fails on this PC. If what you play there needs it: Enable the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) in firmware setup. If Windows with BitLocker is on this PC, have its recovery key ready first.

Security checks of this PC
--------------------------
  ✘ Failed: No working TPM 2.0 security chip was found (TPM-1). What to do: Enable the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) in firmware setup. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart. The measured kernel command line is not available, so this cannot be judged here: solve MB-1 and MB-2 first. If Windows with BitLocker is on this PC, have its recovery key ready first.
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
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: RICOCHET. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  This PC has Secure Boot: no. This PC has a TPM 2.0: no. The publisher asks this of Windows PCs. As far as TGOS knows, meeting it makes no difference for the game on Linux.
```

## General mode, and Secure Boot off as well

Reason from: likely. Saved, with a notice.

```
Game X closed after 14 seconds: TGOS is in General mode
=======================================================
2026-12-16 05:03

Its anti-cheat needs protections that are off in General mode. That's the most likely reason. Restart the PC: the normal start is Protected Gaming Mode. Then start the game again. A restart alone doesn't repair Secure Boot: the report says what does. This PC passed 6 of TGOS's own 14 security checks; 5 failed (Secure Boot, the memory protection IOMMU, the kernel lock, the lock against swapping the kernel and more) and 3 couldn't be proven because of those.

Why it closed
-------------
  Epic publishes what Easy Anti-Cheat for Linux asks for, and TGOS checks the same things. These checks fail on this PC: Secure Boot, the memory protection IOMMU, the kernel lock, the lock against swapping the kernel and the lock against unsigned drivers.
  This start of the PC is General mode, which switches some of these protections off.
  So the game may have been turned away.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Restart the PC: the normal start is Protected Gaming Mode. Then start the game again.
  Secure Boot is off or not set up: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.

Security checks of this PC
--------------------------
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ✘ Failed: Unsigned drivers can be loaded, or one is loaded (K-2). What to do: Restart into Protected Gaming Mode, the default start of TGOS (adds lockdown=integrity), or add lockdown=integrity to the kernel command line.
  ✘ Failed: The start options don't lock the kernel against changes (lockdown) (K-3). What to do: Restart into Protected Gaming Mode, the default start of TGOS (adds lockdown=integrity), or add lockdown=integrity to the kernel command line.
  ✘ Failed: The start options don't forbid swapping the kernel while the PC runs (kexec) (K-4). What to do: Restart into Protected Gaming Mode, the default start of TGOS (adds sysctl.kernel.kexec_load_disabled=1).
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Restart into Protected Gaming Mode, the default start of TGOS (adds intel_iommu=on iommu.passthrough=0 iommu.strict=1).
  ? Not proven, because with Secure Boot off nothing can prove it: "Only software signed with well-known keys started the PC" (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's kernel is signed with a well-known key" (K-1)
  ? Not proven, because with Secure Boot off nothing can prove it: "The system's start files are those of a published TGOS version" (K-10)
  (6 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## The game ran before the PC was restarted

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds
====================================
2026-12-16 05:03

Most likely reason: its anti-cheat, RICOCHET, runs on Windows only, so the game doesn't let Linux PCs in. The PC was restarted since then, so TGOS has no result of its own security checks from that time. No setting on this PC will get the game to let you in.

Why it closed
-------------
  TGOS's list of games says: RICOCHET is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS doesn't know it yet.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game to Linux players.

Security checks of this PC
--------------------------
  The PC was restarted since then, so TGOS has no result of its own security checks from that time. For the checks of now, open the TGOS Security Dashboard, or run: ujust tgos-status

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: RICOCHET. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  The publisher asks this of Windows PCs. As far as TGOS knows, meeting it makes no difference for the game on Linux.
```

## The launcher found something, and TGOS has no result

Reason from: found. Saved, with a notice.

```
Game X closed after 14 seconds: this PC doesn't meet Easy Anti-Cheat's requirements
===================================================================================
2026-12-16 05:03

Epic's launcher checked this PC for Easy Anti-Cheat and found: Secure Boot is off. That's the most likely reason. TGOS has no result of its own security checks since the PC was started.

Why it closed
-------------
  Before this start, Epic's launcher wrote what doesn't fit Easy Anti-Cheat for Linux on this PC: Secure Boot is off (in its log: SecureBoot).
  So the game may have been turned away.
  How sure this is: what the launcher found is written down. That the game closed because of it is likely, not proven: the game itself didn't say why.

What you can do
---------------
  Open the TGOS Security Dashboard, or run: ujust tgos-status. It says what to do about this: Secure Boot is off.

Security checks of this PC
--------------------------
  TGOS has no result of its own security checks since the PC was started. For the checks of now, open the TGOS Security Dashboard, or run: ujust tgos-status

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Epic's launcher found a problem for Easy Anti-Cheat on this PC: Secure Boot is off.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## The PC's clock was changed while the game ran

Reason from: said. Saved, with a notice.

```
Game X closed: Easy Anti-Cheat didn't start
===========================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204). It found no Linux version of itself for this game. Most likely the game's publisher hasn't turned Linux on, or has turned it off. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "No anti-cheat module has been found for this game and platform." (number 204).
  It found no Linux version of itself for this game. Most likely the game's publisher hasn't turned Linux on, or has turned it off.
  Epic publishes no list of these numbers. The meaning is from reports of other players and developers.
  How sure this is: the message is quoted from the log. What it means is TGOS's own reading of it.

What you can do
---------------
  TGOS's list says that this game's publisher had turned Linux on. That may have changed: see the game's news.
  Play it on Windows. Only the publisher can open the game to Linux players.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44. The PC's clock was changed while it ran, so TGOS doesn't know how long that was.
  So TGOS didn't look for a crash in the system's list either.
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
```

## The third short start in a row

Reason from: unknown. Saved, no notice.

```
"Game X" closed after 72 seconds, and didn't say why
====================================================
2026-12-16 05:04

TGOS doesn't know of an anti-cheat in this game, and TGOS found no recorded crash. That was 3 short starts in a row. This PC passed all 15 of TGOS's own security checks. If you closed the game yourself, that's the reason.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS doesn't know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:56, after 72 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  TGOS doesn't know whether this game has an anti-cheat: its list of games doesn't name one, and TGOS found no files of one that it knows.
```

## A process of the game crashed before its end

Reason from: unknown. Saved, with a notice.

```
Game X closed after 50 seconds, after one of its processes had crashed
======================================================================
2026-12-16 05:04

The system recorded the crash after 2 seconds. TGOS can't tell whether it ended the game. TGOS found no message from its anti-cheat (Easy Anti-Cheat). This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  One of the game's processes crashed after 2 seconds, and the game was gone after 50 seconds. A window that reports a crash can keep a crashed game open for a while. But it can also have been a helper that the game doesn't need.
  How sure this is: TGOS doesn't know the reason.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:34, after 50 seconds.
  One of its processes crashed at 05:03:46, before the end. The system recorded no crash at the end.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## A number of Easy Anti-Cheat's that TGOS doesn't know

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat wrote an unknown message
========================================================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "Something else." (number 999). TGOS doesn't know what this number means. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "Something else." (number 999).
  TGOS doesn't know what this number means.
  How sure this is: the message is quoted from the log. What it means is TGOS's own reading of it.

What you can do
---------------
  Start the game once more. If it happens every time, look the message up on the game's support pages.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Easy Anti-Cheat wrote: "Something else." (number 999).
```

## A game with EA Javelin

Reason from: known. Saved, with a notice.

```
Game X closed after 14 seconds
==============================
2026-12-16 05:03

Most likely reason: its anti-cheat, Javelin, runs on Windows only, so the game doesn't let Linux PCs in. This PC passed all 15 of TGOS's own security checks. No setting on this PC will get the game to let you in.

Why it closed
-------------
  TGOS's list of games says: Javelin is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS doesn't know it yet.
  If a small window said "Wine, Proton, and Steam Deck are not supported by this application!", that was the game's own answer: it doesn't let Linux in.
  How sure this is: likely, not proven. The game itself didn't say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game to Linux players.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: Javelin. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## A game with Valve's own anti-cheat

Reason from: unknown. Saved, no notice.

```
Game X closed after 14 seconds, and didn't say why
==================================================
2026-12-16 05:03

Its anti-cheat is Valve's own (VAC), which runs on Linux. TGOS knows of no case where it keeps a game from starting, and found no recorded crash. This PC passed all 15 of TGOS's own security checks. If you closed the game yourself, that's the reason.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS doesn't know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat is Valve's own (VAC), which runs on Linux. TGOS knows of no case where it keeps a game from starting.
```

## Epic's launcher names a signal

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error
============================================
2026-12-16 05:03

Its launcher wrote that signal 11 ended it (a memory error). That looks like a crash, but TGOS can't rule out its anti-cheat (Easy Anti-Cheat). This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Its launcher wrote that signal 11 ended it (a memory error). A game that closes normally ends with code 0.
  TGOS found no message from its anti-cheat (Easy Anti-Cheat).
  How sure this is: the signal is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let the launcher check the game's files, if it offers that, or install the game again.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  The launcher wrote that signal 11 ended it.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## A crash an hour after Easy Anti-Cheat had not reached its server

Reason from: recorded. Saved, no notice.

```
Game X crashed at its end, after 67 minutes
===========================================
2026-12-16 06:10

The system recorded a crash of the game (a memory error). That looks like an ordinary crash, not like a failed security check. Some games crash while they close: then nothing is wrong. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  The system's list of crashes has an entry for this game: a memory error (signal 11).
  An anti-cheat that turns a PC away usually closes the game without a crash. Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client". Whether that has to do with the crash isn't known.
  How sure this is: the crash is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 06:10:24, after 67 minutes.
  The system recorded a crash of the game (signal 11).
  TGOS found no line of the graphics driver that says that the card stopped responding in the last three minutes before the end.
  Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505).
```

## The graphics card stopped responding, and the driver named the game

Reason from: recorded. Saved, with a notice.

```
Game X closed after 50 minutes: the graphics card had stopped responding
========================================================================
2026-12-16 05:53

12 seconds before the end the graphics card stopped responding, and the driver restarted the part of it that had stopped. The program whose work was stopped loses its picture then, and most games close or freeze. That's the most likely reason, and no sign of a failed security check. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  12 seconds before the end of the game the graphics card stopped responding, and the driver restarted the part of it that had stopped. The program whose work was stopped loses its picture then, and most games close or freeze.
  At 05:53:32 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "Ring gfx_0.0.0 reset succeeded".
  It named the program whose work it stopped: "game.exe". That was the game. That's no proof of a fault in it: the game, the driver or the card itself can be the cause.
  The system also recorded a crash of the game (signal 6). Programs often crash when they lose the card.
  That the game closed because of it is likely, not proven: the game itself didn't say why.
  How sure this is: the stop of the graphics card is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. This can happen once in a while on any system, and you don't need to fix anything.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. To turn it off in the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. If Windows with BitLocker is on this PC, have its recovery key ready first.
  Another Proton version can help: the game's Properties, Compatibility.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:53:44, after 50 minutes.
  The system recorded a crash of the game (signal 6).
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## The whole graphics card had to be restarted

Reason from: recorded. Saved, with a notice.

```
Game X closed after 5 minutes: the graphics card had stopped responding
=======================================================================
2026-12-16 05:08

20 seconds before the end the graphics card stopped responding, and the driver restarted it. Every open program loses its picture then, and most games close or freeze. That's the most likely reason, and no sign of a failed security check. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  20 seconds before the end of the game the graphics card stopped responding, and the driver restarted it. Every open program loses its picture then, and most games close or freeze.
  At 05:08:24 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "GPU reset(1) succeeded!".
  It named the program whose work it stopped: "kwin_wayland". That's no proof of a fault in it: the game, the driver or the card itself can be the cause.
  That the game closed because of it is likely, not proven: the game itself didn't say why.
  How sure this is: the stop of the graphics card is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. This can happen once in a while on any system, and you don't need to fix anything.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. To turn it off in the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. If Windows with BitLocker is on this PC, have its recovery key ready first.
  Another Proton version can help: the game's Properties, Compatibility.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:08:44, after 5 minutes.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  The launcher noted that the game ended with code 1. A game that closes normally ends with code 0.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## The graphics card did not come back

Reason from: recorded. Saved, with a notice.

```
"Game X" closed after 50 minutes: the graphics card had stopped responding
==========================================================================
2026-12-16 05:53

90 seconds before the end the graphics card stopped responding, and the driver couldn't restart it. Every open program can lose its picture then, and most games close or freeze. That's the most likely reason, and no sign of a failed security check. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  90 seconds before the end of the game the graphics card stopped responding, and the driver couldn't restart it. Every open program can lose its picture then, and most games close or freeze.
  At 05:52:14 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "GPU Recovery Failed: -110".
  It named the program whose work it stopped: "game.exe". That's no proof of a fault in it: the game, the driver or the card itself can be the cause.
  That the game closed because of it is likely, not proven: the game itself didn't say why.
  How sure this is: the stop of the graphics card is recorded. What caused it isn't known.

What you can do
---------------
  Restart the PC before you play again. If the screen stays black, hold the left Ctrl, left Alt and Delete keys down together for five seconds, once, and wait two minutes: the PC should close everything and restart. Pressed again, the keys restart it at once, and what's not saved is lost. If they do nothing, hold the power button.
  Start the game again after that.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. To turn it off in the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. If Windows with BitLocker is on this PC, have its recovery key ready first.
  Another Proton version can help: the game's Properties, Compatibility.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:53:44, after 50 minutes.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  The launcher noted that the game ended with code 137. A game that closes normally ends with code 0.
  TGOS doesn't know whether this game has an anti-cheat: its list of games doesn't name one, and TGOS found no files of one that it knows.
```

## Only a browser's work was stopped

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error
============================================
2026-12-16 05:03

It ended with the error code 1. That looks like a crash, but TGOS can't rule out its anti-cheat (Easy Anti-Cheat). This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  It ended with the error code 1. A game that closes normally ends with code 0.
  TGOS found no message from its anti-cheat (Easy Anti-Cheat).
  How sure this is: the code is recorded. What caused it isn't known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  At 05:03:47 the graphics card had stopped responding, and the driver restarted the part of it that had stopped. It had stopped the work of "firefox". TGOS sees no sign that this ended the game.
  The launcher noted that the game ended with code 1. A game that closes normally ends with code 0.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
```

## Fortnite closed in order after half a minute

Reason from: unknown. Saved, with a notice.

```
Fortnite closed after 30 seconds, and didn't say why
====================================================
2026-12-16 05:04

TGOS found no message from its anti-cheat (Easy Anti-Cheat), and found no recorded crash. This PC passed all 15 of TGOS's own security checks. If you closed the game yourself, that's the reason.

Why it closed
-------------
  TGOS found no reason. Its own log says that it shut down normally, so it didn't crash. It may have shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS doesn't know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let the launcher check the game's files, if it offers that, or install the game again.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:14, after 30 seconds.
  Its own log says that it shut down normally. A process that was left over crashed at 05:53:34.
  TGOS found no line of the graphics driver that says that the card stopped responding before the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message from it that it can read. Anti-cheats often don't say which check failed.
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
  The log doesn't show what caused it.

What you can do
---------------
  If Game X is frozen, close it with Alt+F4 and start it again. If it doesn't close, press Stop in Steam, or say yes if the system asks whether to end it. The same goes for any other program that froze or closed.
  This can happen once in a while on any system, and you don't need to fix anything.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. To turn it off in the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. If Windows with BitLocker is on this PC, have its recovery key ready first.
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
  The log doesn't show what caused it.

What you can do
---------------
  Save what you can in other programs.
  Restart the PC before you play again. If the screen stays black, hold the left Ctrl, left Alt and Delete keys down together for five seconds, once, and wait two minutes: the PC should close everything and restart. Pressed again, the keys restart it at once, and what's not saved is lost. If they do nothing, hold the power button.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. To turn it off in the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. If Windows with BitLocker is on this PC, have its recovery key ready first.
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
  The log doesn't show what caused it.

What you can do
---------------
  This can happen once in a while on any system, and you don't need to fix anything.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. To turn it off in the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. If Windows with BitLocker is on this PC, have its recovery key ready first.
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

That was on December 16 at 05:08. The restart gave the card a fresh start, so you can play as usual. If the screen ever stays black, hold the left Ctrl, left Alt and Delete keys down together for five seconds, once. The PC should restart within two minutes.

What happened
-------------
  On December 16 at 05:08 the graphics card stopped responding, and the driver couldn't restart it. Soon after that the PC was restarted or switched off.
  After a stop like that, the screen can stay black even though the rest of the PC still works. The next start begins from scratch, so the problem doesn't carry over.
  The log doesn't show what caused it.

What you can do
---------------
  If the screen ever stays black, hold the left Ctrl, left Alt and Delete keys down together for five seconds, once, and wait two minutes: the PC should close everything and restart. Pressed again, the keys restart it at once, and what's not saved is lost. If they do nothing, hold the power button.
  If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the cause too. To turn it off in the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. If Windows with BitLocker is on this PC, have its recovery key ready first.
  If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back.

Details
-------
  At 05:08:24 the graphics driver (amdgpu) wrote: "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102".
  Its last line about it: "GPU Recovery Failed: -110".
  The driver named the program whose work it stopped. Its name isn't shown here, because the program can have been another person's.
```
