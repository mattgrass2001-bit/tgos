# What a player reads: examples

Made up for the tests, not seen on a PC (UNIT). `tests/test_why_game.py` compares this file with what the code writes; after a change of a sentence, write it again with
`PYTHONPATH=src:tests python3 -c 'import test_why_game as t; t.EXAMPLES.write_text(t.examples())'` and read what changed. The notice shows the title and the first paragraph.

## Call of Duty closes without a word, on a PC that passes everything

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds
====================================
2026-12-16 05:03

Most likely reason: its anti-cheat, RICOCHET, runs on Windows only, so the game does not let Linux PCs in. This PC passed all 15 of TGOS's own security checks. No setting on this PC opens the game.

Why it closed
-------------
  TGOS's list of games says: RICOCHET is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS does not know it yet.
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game for Linux.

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
  ✔ Passed: The kernel cannot be swapped while the PC runs (kexec is off from the start) (K-4)
  ✔ Passed: The guard for small kernel programs is active (BPF LSM) (K-5)
  ✔ Passed: Devices cannot read the PC's memory freely (IOMMU) (IO-1)
  ✔ Passed: No start option weakens the protection (K-6)
  ✔ Passed: Protected Gaming Mode is in force (PM-2)
  ✔ Passed: The system's start files are those of a published TGOS version (K-10)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: RICOCHET. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  This PC has Secure Boot: yes. This PC has a TPM 2.0: yes. A requirement for Windows PCs. Even where a TGOS PC has the same, that does not open the game on Linux: TGOS's game list records no Linux path of the game that asks for them.
```

## The same with Secure Boot off

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds
====================================
2026-12-16 05:03

Most likely reason: its anti-cheat, RICOCHET, runs on Windows only, so the game does not let Linux PCs in. Of TGOS's own 15 security checks of this PC, 10 passed, 5 failed (Secure Boot and what depends on it). No setting on this PC opens the game.

Why it closed
-------------
  TGOS's list of games says: RICOCHET is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS does not know it yet.
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game for Linux.
  On Windows the game asks for Secure Boot too, and TGOS's own check of it fails on this PC. Before you play there: Turn Secure Boot on in the PC's firmware setup.

Security checks of this PC
--------------------------
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Turn Secure Boot on in the PC's firmware setup.
  ? Not proven, because with Secure Boot off nothing can prove it: Only software signed with well-known keys started the PC (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: No unknown keys were added to Secure Boot (SB-3)
  ? Not proven, because with Secure Boot off nothing can prove it: The system's kernel is signed with a well-known key (K-1)
  ? Not proven, because with Secure Boot off nothing can prove it: The system's start files are those of a published TGOS version (K-10)
  ✔ Passed: The PC has a TPM 2.0 security chip (TPM-1)
  ✔ Passed: The start of the PC was recorded in the security chip (MB-1)
  ✔ Passed: The record names every part that started the PC (MB-2)
  ✔ Passed: Only signed drivers can be loaded (K-2)
  ✔ Passed: The kernel is locked against changes from the start (lockdown) (K-3)
  ✔ Passed: The kernel cannot be swapped while the PC runs (kexec is off from the start) (K-4)
  ✔ Passed: The guard for small kernel programs is active (BPF LSM) (K-5)
  ✔ Passed: Devices cannot read the PC's memory freely (IOMMU) (IO-1)
  ✔ Passed: No start option weakens the protection (K-6)
  ✔ Passed: Protected Gaming Mode is in force (PM-2)
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: RICOCHET. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  This PC has Secure Boot: no. This PC has a TPM 2.0: yes. A requirement for Windows PCs. Even where a TGOS PC has the same, that does not open the game on Linux: TGOS's game list records no Linux path of the game that asks for them.
```

## The same with a crash record

Reason from: recorded. Saved, with a notice.

```
Call of Duty crashed after 40 seconds
=====================================
2026-12-16 05:04

The system recorded a crash of the game (a memory error). Whatever caused it, the game does not open on Linux: its anti-cheat, RICOCHET, runs on Windows only, so the game does not let Linux PCs in. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  The system's list of crashes has an entry for this game: a memory error (signal 11).
  An anti-cheat that turns a PC away usually closes the game without a crash. TGOS found no message of RICOCHET, so it cannot rule it out.
  Whatever caused it, the game does not open on Linux: its anti-cheat, RICOCHET, runs on Windows only, so the game does not let Linux PCs in.
  How sure this is: the crash is recorded. What caused it is not known.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game for Linux.
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:24, after 40 seconds.
  The system recorded a crash of the game (signal 11).
  Its anti-cheat: RICOCHET. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  This PC has Secure Boot: yes. This PC has a TPM 2.0: yes. A requirement for Windows PCs. Even where a TGOS PC has the same, that does not open the game on Linux: TGOS's game list records no Linux path of the game that asks for them.
```

## Fortnite, and Epic's launcher found Secure Boot off

Reason from: found. Saved, with a notice.

```
Fortnite closed after 14 seconds: this PC does not meet Easy Anti-Cheat's requirements
======================================================================================
2026-12-16 05:03

Epic's launcher checked this PC for Easy Anti-Cheat and found: Secure Boot is off. That is the most likely reason. Of TGOS's own 15 security checks of this PC, 10 passed, 5 failed (Secure Boot and what depends on it).

Why it closed
-------------
  Before this start, Epic's launcher wrote what Easy Anti-Cheat for Linux misses on this PC: Secure Boot is off (in its log: SecureBoot).
  So the game may have been turned away.
  How sure this is: what the launcher found is written down. That the game closed because of it is likely, not proven: the game itself did not say why.

What you can do
---------------
  Secure Boot is off or not set up: Turn Secure Boot on in the PC's firmware setup.

Security checks of this PC
--------------------------
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Turn Secure Boot on in the PC's firmware setup.
  ? Not proven, because with Secure Boot off nothing can prove it: Only software signed with well-known keys started the PC (SB-2)
  ? Not proven, because with Secure Boot off nothing can prove it: No unknown keys were added to Secure Boot (SB-3)
  ? Not proven, because with Secure Boot off nothing can prove it: The system's kernel is signed with a well-known key (K-1)
  ? Not proven, because with Secure Boot off nothing can prove it: The system's start files are those of a published TGOS version (K-10)
  (10 lines: Passed)
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Epic's launcher found missing for Easy Anti-Cheat: Secure Boot is off.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## Fortnite in General mode

Reason from: found. Saved, with a notice.

```
Fortnite closed after 14 seconds: TGOS is in General mode
=========================================================
2026-12-16 05:03

Its anti-cheat needs protections that are off in General mode. That is the most likely reason. Restart the PC: the normal start is Protected Gaming Mode. Then start the game again. Of TGOS's own 15 security checks of this PC, 10 passed, 5 failed (the memory protection IOMMU, Protected Gaming Mode, the kernel lock, the lock against swapping the kernel and more).

Why it closed
-------------
  Before this start, Epic's launcher wrote what Easy Anti-Cheat for Linux misses on this PC: the kernel lockdown is not set in the start options, kexec is not switched off in the start options, the BPF guard is missing and the memory protection IOMMU lets everything through (in its log: Lockdown, KexecEnabled, BpfLsm, IommuPassthrough).
  This start of the PC is General mode, which switches some of these protections off.
  So the game may have been turned away.
  How sure this is: what the launcher found is written down. That the game closed because of it is likely, not proven: the game itself did not say why.

What you can do
---------------
  Restart the PC: the normal start is Protected Gaming Mode. Then start the game again.

Security checks of this PC
--------------------------
  ✘ Failed: The start options do not lock the kernel against changes (lockdown) (K-3).
  ✘ Failed: The start options do not forbid swapping the kernel while the PC runs (kexec) (K-4).
  ✘ Failed: The guard for small kernel programs is not active (BPF LSM) (K-5).
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Restart into Protected Gaming Mode.
  ✘ Failed: Protected Gaming Mode is not fully in force (PM-2).
  (10 lines: Passed)
  PM-2: TGOS's own demand. No anti-cheat is known to ask for it.
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Epic's launcher found missing for Easy Anti-Cheat: the kernel lockdown is not set in the start options, kexec is not switched off in the start options, the BPF guard is missing and the memory protection IOMMU lets everything through.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## Fortnite, and Epic's launcher and TGOS disagree

Reason from: found. Saved, with a notice.

```
Fortnite closed after 14 seconds: this PC does not meet Easy Anti-Cheat's requirements
======================================================================================
2026-12-16 05:03

Epic's launcher checked this PC for Easy Anti-Cheat and found: the memory protection IOMMU is off and "SomethingNew". That is the most likely reason. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Before this start, Epic's launcher wrote what Easy Anti-Cheat for Linux misses on this PC: the memory protection IOMMU is off and "SomethingNew" (in its log: IommuDisabled, SomethingNew).
  TGOS's own check of the memory protection IOMMU passed, so the two disagree.
  So the game may have been turned away.
  How sure this is: what the launcher found is written down. That the game closed because of it is likely, not proven: the game itself did not say why.

What you can do
---------------
  TGOS's own checks found nothing to repair. Restart the PC and start the game once more. If it stays like this, ask the game's support, and quote the words above.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Epic's launcher found missing for Easy Anti-Cheat: the memory protection IOMMU is off and "SomethingNew".
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## Fortnite, and Epic's servers refuse the PC (the line was never seen in this form)

Reason from: said. Saved, with a notice.

```
Fortnite: Epic's servers do not let you play online right now
=============================================================
2026-12-16 05:08

Fortnite wrote: "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes". This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Fortnite wrote: "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes".
  Read by its words, that is an answer of Epic's servers about requirements that are not met. It does not name them, and TGOS has not seen this line on a real PC before.
  How sure this is: the message is quoted from the log. What it means is as TGOS reads it.

What you can do
---------------
  TGOS's own checks found nothing to repair. Restart the PC and start the game once more. If it stays like this, ask the game's support, and quote the words above.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:08:44, after 5 minutes.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Fortnite wrote: "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes".
  Epic's launcher found nothing missing for Easy Anti-Cheat on this PC (it does not look at the Secure Boot keys).
```

## Easy Anti-Cheat's requirements, without a word of the launcher

Reason from: likely. Saved, with a notice.

```
Game X closed after 100 seconds: 1 security check of this PC fails
==================================================================
2026-12-16 05:05

Easy Anti-Cheat for Linux asks for this too. That is the most likely reason. Of TGOS's own 15 security checks of this PC, 13 passed, 2 failed (the memory protection IOMMU and the start files). If you closed it yourself, nothing is wrong.

Why it closed
-------------
  This PC does not meet all that Epic publishes for Easy Anti-Cheat on Linux: the memory protection IOMMU. TGOS checks the same things.
  So the game may have been turned away.
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  Devices could read the PC's memory freely (the IOMMU is off or passes everything through): Turn the IOMMU on in the PC's firmware setup (Intel VT-d, AMD-Vi).

Security checks of this PC
--------------------------
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Turn the IOMMU on in the PC's firmware setup (Intel VT-d, AMD-Vi).
  ✘ Failed: The system's start files are not those of a published TGOS version (K-10).
  (13 lines: Passed)
  K-10: TGOS's own demand. No anti-cheat is known to ask for it.
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:05:24, after 100 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## In a virtual machine

Reason from: likely. Saved, with a notice.

```
Game X closed after 14 seconds: this is a virtual machine
=========================================================
2026-12-16 05:03

Easy Anti-Cheat does not support virtual machines. That is the most likely reason. This virtual machine passed all 15 of TGOS's own security checks.

Why it closed
-------------
  This is a virtual machine. Easy Anti-Cheat does not support virtual machines.
  So the game may have been turned away.
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  Play it on a real PC: TGOS does not hide that this is a virtual machine.

Security checks of this PC
--------------------------
  This is a virtual machine. The results describe the virtual machine, not a real PC, and anti-cheats may refuse virtual machines.
  ✔ Passed, with a warning: A TPM 2.0 answers, but nothing shows that it is a real chip (TPM-1)
  (14 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## Steam's tool for the anti-cheat is missing

Reason from: likely. Saved, with a notice.

```
Game X closed after 14 seconds: a part of its anti-cheat is missing
===================================================================
2026-12-16 05:03

This game needs Steam's free tool "Proton EasyAntiCheat Runtime", and TGOS does not find it in your Steam library. That is the most likely reason. In Steam, open your Library, search for "Proton EasyAntiCheat Runtime" and install it. Then start the game again. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Easy Anti-Cheat runs on Linux through Steam's tool "Proton EasyAntiCheat Runtime". TGOS does not find it in your Steam library.
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  In Steam, open your Library, search for "Proton EasyAntiCheat Runtime" and install it. Then start the game again.
  If that does not help, start it once more. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
```

## Easy Anti-Cheat found no Linux version

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat did not start
=============================================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204). It found no Linux version of itself for this game. Most likely the game's publisher has not turned Linux on, or has turned it off. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "No anti-cheat module has been found for this game and platform." (number 204).
  It found no Linux version of itself for this game. Most likely the game's publisher has not turned Linux on, or has turned it off.
  Epic publishes no list of these numbers. The meaning is from reports of other players and developers.
  How sure this is: the message is quoted from the log. What it means is as TGOS reads it.

What you can do
---------------
  TGOS's list says that this game's publisher had turned Linux on. That may have changed: see the game's news.
  Play it on Windows. Only the publisher can open the game for Linux.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
```

## Easy Anti-Cheat could not load

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat did not start
=============================================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "Failed to load the anti-cheat module." (number 206). Its Linux part could not be loaded. The number does not say why. Of TGOS's own 15 security checks of this PC, 14 passed, 1 failed (the memory protection IOMMU).

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "Failed to load the anti-cheat module." (number 206).
  Its Linux part could not be loaded. The number does not say why.
  It can be a requirement of the game that this PC does not meet, or a problem with Proton.
  Epic publishes no list of these numbers. The meaning is from reports of other players and developers.
  How sure this is: the message is quoted from the log. What it means is as TGOS reads it.

What you can do
---------------
  Start the game once more and read the message in the small window that opens: for games with the new Easy Anti-Cheat for Linux it names the requirement.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Turn the IOMMU on in the PC's firmware setup (Intel VT-d, AMD-Vi).
  (14 lines: Passed)
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Easy Anti-Cheat wrote: "Failed to load the anti-cheat module." (number 206).
```

## Easy Anti-Cheat did not reach its server

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat did not reach its server
========================================================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505). It started the game without protection, which online servers do not accept. Most likely that is a network problem, not a failed security check of this PC.

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505).
  It started the game without protection, which online servers do not accept. Most likely that is a network problem, not a failed security check of this PC.
  Epic publishes no list of these numbers. The meaning is from reports of other players and developers.
  How sure this is: the message is quoted from the log. What it means is as TGOS reads it.

What you can do
---------------
  Check the internet connection, and turn off a VPN, an ad blocker or a DNS filter for a try. Then start the game again.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505).
```

## A crash after Easy Anti-Cheat had started

Reason from: recorded. Saved, with a notice.

```
Game X crashed after 70 seconds
===============================
2026-12-16 05:04

The system recorded a crash of the game (a memory error). Easy Anti-Cheat itself had started without a problem. That looks like an ordinary crash, not like a failed security check.

Why it closed
-------------
  The system's list of crashes has an entry for this game: a memory error (signal 11).
  Easy Anti-Cheat's log says that it was loaded into the game, so it had let the game start.
  How sure this is: the crash is recorded. What caused it is not known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.
  Devices could read the PC's memory freely (the IOMMU is off or passes everything through): Turn the IOMMU on in the PC's firmware setup (Intel VT-d, AMD-Vi).

Security checks of this PC
--------------------------
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Turn the IOMMU on in the PC's firmware setup (Intel VT-d, AMD-Vi).
  (14 lines: Passed)
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:54, after 70 seconds.
  The system recorded a crash of the game (signal 11).
  Easy Anti-Cheat wrote: "Easy Anti-Cheat successfully loaded in-game" (number 301).
```

## A crash on a PC that also misses a requirement

Reason from: recorded. Saved, with a notice.

```
Game X crashed after 70 seconds
===============================
2026-12-16 05:04

The system recorded a crash of the game (the program gave up by itself). That looks like an ordinary crash, not like a failed security check. Apart from the crash: this PC does not meet all that Easy Anti-Cheat asks for (the memory protection IOMMU).

Why it closed
-------------
  The system's list of crashes has an entry for this game: the program gave up by itself (signal 6).
  An anti-cheat that turns a PC away usually closes the game without a crash. TGOS found no message of Easy Anti-Cheat, so it cannot rule it out.
  Apart from the crash: this PC does not meet all that Easy Anti-Cheat asks for (the memory protection IOMMU).
  How sure this is: the crash is recorded. What caused it is not known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.
  Devices could read the PC's memory freely (the IOMMU is off or passes everything through): Turn the IOMMU on in the PC's firmware setup (Intel VT-d, AMD-Vi).

Security checks of this PC
--------------------------
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Turn the IOMMU on in the PC's firmware setup (Intel VT-d, AMD-Vi).
  (14 lines: Passed)
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:54, after 70 seconds.
  The system recorded a crash of the game (signal 6).
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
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
  An anti-cheat that turns a PC away usually closes the game without a crash. TGOS found no message of Easy Anti-Cheat, so it cannot rule it out.
  How sure this is: the crash is recorded. What caused it is not known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 08:03:44, after 3 hours.
  The system recorded a crash of the game (signal 11).
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## An error code

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error
============================================
2026-12-16 05:03

It ended with the code 139, which usually stands for a memory error. That looks like a crash, but TGOS cannot rule out its anti-cheat (Easy Anti-Cheat). This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  It ended with the code 139, which usually stands for a memory error. A game that is closed as usual ends with 0.
  TGOS found no message of its anti-cheat (Easy Anti-Cheat).
  How sure this is: the code is recorded. What caused it is not known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game.
  The launcher wrote the code 139 for its end. A game that is closed as usual ends with 0.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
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
  It ended with the error code 1. A game that is closed as usual ends with 0.
  Easy Anti-Cheat wrote that it had loaded into the game.
  How sure this is: the code is recorded. What caused it is not known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  The launcher wrote the code 1 for its end. A game that is closed as usual ends with 0.
  Easy Anti-Cheat wrote: "Easy Anti-Cheat successfully loaded in-game" (number 301).
```

## A program that could not be started

Reason from: recorded. Saved, no notice.

```
Game X closed right away with an error
======================================
2026-12-16 05:03

Its program could not be started (code 127): a file is missing, or Proton is not installed. TGOS does not know of an anti-cheat in this game. TGOS has no result of its own security checks since the PC was started.

Why it closed
-------------
  Its program could not be started (code 127): a file is missing, or Proton is not installed. A game that is closed as usual ends with 0.
  TGOS does not know of an anti-cheat in this game.
  How sure this is: the code is recorded. What caused it is not known.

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
  The launcher wrote the code 127 for its end. A game that is closed as usual ends with 0.
  TGOS does not know whether this game has an anti-cheat: its list of games does not name one, and TGOS found no files of one that it knows.
```

## No reason found

Reason from: unknown. Saved, with a notice.

```
Game X closed after 14 seconds, and did not say why
===================================================
2026-12-16 05:03

TGOS found no message of its anti-cheat (Easy Anti-Cheat), and found no recorded crash. This PC passed all 15 of TGOS's own security checks. If you closed it yourself, nothing is wrong.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS does not know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## No reason found, for a game whose launcher runs in a Flatpak

Reason from: unknown. Saved, with a notice.

```
Game X closed after 14 seconds, and did not say why
===================================================
2026-12-16 05:03

Easy Anti-Cheat wrote that it had loaded into the game, and TGOS could not look into the system's list of crashes. This PC passed all 15 of TGOS's own security checks. If you closed it yourself, nothing is wrong.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS does not know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  TGOS cannot match the system's list of crashes to a game whose launcher runs in a Flatpak.
  Easy Anti-Cheat wrote: "Easy Anti-Cheat successfully loaded in-game" (number 301).
```

## No reason found, for a game that TGOS does not know

Reason from: unknown. Saved, no notice.

```
Game X closed after 14 seconds, and did not say why
===================================================
2026-12-16 05:03

TGOS does not know of an anti-cheat in this game, and TGOS could not look into the system's list of crashes. Of TGOS's own 15 security checks of this PC, 14 passed, 1 could not be measured. If you closed it yourself, nothing is wrong.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS does not know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  ? Not measured: Only signed drivers can be loaded (K-2)
  (14 lines: Passed)
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  TGOS could not read the system's list of crashes.
  TGOS does not know whether this game has an anti-cheat: its list of games does not name one, and TGOS found no files of one that it knows.
```

## A game with a story mode and closed online play

Reason from: unknown. Saved, with a notice.

```
Game X closed after 14 seconds, and did not say why
===================================================
2026-12-16 05:03

TGOS found no message of its anti-cheat (BattlEye), and found no recorded crash. Only its online play is closed on Linux: its publisher has not turned on BattlEye for Linux. Its story mode is not affected. If you closed it yourself, nothing is wrong.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  Only its online play is closed on Linux: its publisher has not turned on BattlEye for Linux. Its story mode is not affected.
  How sure this is: TGOS does not know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: BattlEye. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## The same, with an error code

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error
============================================
2026-12-16 05:03

It ended with the error code 5. That looks like a crash, but TGOS cannot rule out its anti-cheat (BattlEye). Only its online play is closed on Linux: its publisher has not turned on BattlEye for Linux. Its story mode is not affected.

Why it closed
-------------
  It ended with the error code 5. A game that is closed as usual ends with 0.
  TGOS found no message of its anti-cheat (BattlEye).
  Only its online play is closed on Linux: its publisher has not turned on BattlEye for Linux. Its story mode is not affected.
  How sure this is: the code is recorded. What caused it is not known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  The launcher wrote the code 5 for its end. A game that is closed as usual ends with 0.
  Its anti-cheat: BattlEye. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## A game that was seen to run on SteamOS only

Reason from: known. Saved, with a notice.

```
Game X closed after 100 seconds
===============================
2026-12-16 05:05

Most likely reason: on Linux, BattlEye was seen to let it run only on Valve's SteamOS. This PC passed all 15 of TGOS's own security checks. If you closed it yourself, nothing is wrong.

Why it closed
-------------
  TGOS's list of games says: On Linux, BattlEye was seen to let this game run only on Valve's SteamOS (Steam Deck, Steam Machine). TGOS is not SteamOS and does not say it is; only the publisher can open the game for other Linux systems. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS does not know it yet.
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game for Linux.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:05:24, after 100 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: BattlEye. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## Call of Duty after a reset of the firmware: TPM, Secure Boot and IOMMU are off

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds
====================================
2026-12-16 05:03

Most likely reason: its anti-cheat, RICOCHET, runs on Windows only, so the game does not let Linux PCs in. Of TGOS's own 13 security checks of this PC, 1 passed, 7 failed (Secure Boot, the TPM security chip, the memory protection IOMMU and what depends on them) and 5 could not be measured. No setting on this PC opens the game.

Why it closed
-------------
  TGOS's list of games says: RICOCHET is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS does not know it yet.
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game for Linux.
  On Windows the game asks for Secure Boot too, and TGOS's own check of it fails on this PC. Before you play there: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
  On Windows the game asks for a TPM 2.0 too, and TGOS's own check of it fails on this PC. Before you play there: Enable the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) in firmware setup. If Windows with BitLocker is on this PC, have its recovery key ready first.

Security checks of this PC
--------------------------
  ✘ Failed: No working TPM 2.0 security chip was found (TPM-1). What to do: Enable the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) in firmware setup. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ✘ Failed: Devices could read the PC's memory freely (the IOMMU is off or passes everything through) (IO-1). What to do: Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart. The measured kernel command line is not available, so this cannot be judged here: solve MB-1 and MB-2 first. If Windows with BitLocker is on this PC, have its recovery key ready first.
  ? Not proven, because without the security chip (TPM) nothing can prove it: The start of the PC was recorded in the security chip (MB-1)
  ? Not proven, because without the security chip (TPM) nothing can prove it: Only signed drivers can be loaded (K-2)
  ? Not proven, because without the security chip (TPM) nothing can prove it: The kernel is locked against changes from the start (lockdown) (K-3)
  ? Not proven, because without the security chip (TPM) nothing can prove it: The kernel cannot be swapped while the PC runs (kexec is off from the start) (K-4)
  ? Not proven, because without the security chip (TPM) nothing can prove it: The record names every part that started the PC (MB-2)
  ? Not proven, because without the security chip (TPM) nothing can prove it: Only software signed with well-known keys started the PC (SB-2)
  ? Not proven, because without the security chip (TPM) nothing can prove it: No unknown keys were added to Secure Boot (SB-3)
  ? Not proven, because without the security chip (TPM) nothing can prove it: The system's kernel is signed with a well-known key (K-1)
  ? Not proven, because without the security chip (TPM) nothing can prove it: No start option weakens the protection (K-6)
  (1 line: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: RICOCHET. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  This PC has Secure Boot: no. This PC has a TPM 2.0: no. A requirement for Windows PCs. Even where a TGOS PC has the same, that does not open the game on Linux: TGOS's game list records no Linux path of the game that asks for them.
```

## General mode, and Secure Boot off as well

Reason from: likely. Saved, with a notice.

```
Game X closed after 14 seconds: TGOS is in General mode
=======================================================
2026-12-16 05:03

Its anti-cheat needs protections that are off in General mode. That is the most likely reason. Restart the PC: the normal start is Protected Gaming Mode. Then start the game again. A restart alone does not repair Secure Boot: the report says what does. Of TGOS's own 15 security checks of this PC, 12 passed, 3 failed (Secure Boot, the kernel lock and the lock against swapping the kernel).

Why it closed
-------------
  This PC does not meet all that Epic publishes for Easy Anti-Cheat on Linux: Secure Boot, the kernel lock and the lock against swapping the kernel. TGOS checks the same things.
  This start of the PC is General mode, which switches some of these protections off.
  So the game may have been turned away.
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  Restart the PC: the normal start is Protected Gaming Mode. Then start the game again.
  Secure Boot is off or not set up: Turn Secure Boot on in the PC's firmware setup.

Security checks of this PC
--------------------------
  ✘ Failed: The start options do not lock the kernel against changes (lockdown) (K-3).
  ✘ Failed: The start options do not forbid swapping the kernel while the PC runs (kexec) (K-4).
  ✘ Failed: Secure Boot is off or not set up (SB-1). What to do: Turn Secure Boot on in the PC's firmware setup.
  (12 lines: Passed)
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## The game ran before the PC was restarted

Reason from: known. Saved, with a notice.

```
Call of Duty closed after 14 seconds
====================================
2026-12-16 05:03

Most likely reason: its anti-cheat, RICOCHET, runs on Windows only, so the game does not let Linux PCs in. The PC was restarted since then, so TGOS has no result of its own security checks from that time. No setting on this PC opens the game.

Why it closed
-------------
  TGOS's list of games says: RICOCHET is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS does not know it yet.
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game for Linux.

Security checks of this PC
--------------------------
  The PC was restarted since then, so TGOS has no result of its own security checks from that time. For the checks of now, open the TGOS Security Dashboard, or run: ujust tgos-status

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: RICOCHET. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.

What its publisher asks for
---------------------------
  The publisher, 2026-06-04: The game needs both on Windows.
  A requirement for Windows PCs. Even where a TGOS PC has the same, that does not open the game on Linux: TGOS's game list records no Linux path of the game that asks for them.
```

## The launcher found something, and TGOS has no result

Reason from: found. Saved, with a notice.

```
Game X closed after 14 seconds: this PC does not meet Easy Anti-Cheat's requirements
====================================================================================
2026-12-16 05:03

Epic's launcher checked this PC for Easy Anti-Cheat and found: Secure Boot is off. That is the most likely reason. TGOS has no result of its own security checks since the PC was started.

Why it closed
-------------
  Before this start, Epic's launcher wrote what Easy Anti-Cheat for Linux misses on this PC: Secure Boot is off (in its log: SecureBoot).
  So the game may have been turned away.
  How sure this is: what the launcher found is written down. That the game closed because of it is likely, not proven: the game itself did not say why.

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
  Epic's launcher found missing for Easy Anti-Cheat: Secure Boot is off.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## The PC's clock was changed while the game ran

Reason from: said. Saved, with a notice.

```
Game X closed: Easy Anti-Cheat did not start
============================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204). It found no Linux version of itself for this game. Most likely the game's publisher has not turned Linux on, or has turned it off. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "No anti-cheat module has been found for this game and platform." (number 204).
  It found no Linux version of itself for this game. Most likely the game's publisher has not turned Linux on, or has turned it off.
  Epic publishes no list of these numbers. The meaning is from reports of other players and developers.
  How sure this is: the message is quoted from the log. What it means is as TGOS reads it.

What you can do
---------------
  TGOS's list says that this game's publisher had turned Linux on. That may have changed: see the game's news.
  Play it on Windows. Only the publisher can open the game for Linux.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44. The PC's clock was changed while it ran, so TGOS does not know how long that was.
  So TGOS did not look for a crash in the system's list either.
  Easy Anti-Cheat wrote: "No anti-cheat module has been found for this game and platform." (number 204).
```

## The third short start in a row

Reason from: unknown. Saved, no notice.

```
Game X closed after 72 seconds, and did not say why
===================================================
2026-12-16 05:04

TGOS does not know of an anti-cheat in this game, and TGOS found no recorded crash. That was 3 short starts in a row. This PC passed all 15 of TGOS's own security checks. If you closed it yourself, nothing is wrong.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS does not know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:56, after 72 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  TGOS does not know whether this game has an anti-cheat: its list of games does not name one, and TGOS found no files of one that it knows.
```

## A process of the game crashed before its end

Reason from: unknown. Saved, with a notice.

```
Game X closed after 50 seconds, after one of its processes had crashed
======================================================================
2026-12-16 05:04

The system recorded the crash after 2 seconds. TGOS cannot tell whether it ended the game. TGOS found no message of its anti-cheat (Easy Anti-Cheat). This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  One of the game's processes crashed after 2 seconds, and the game was gone after 50 seconds. A window that reports a crash can keep a crashed game open for a while. But it can also have been a helper that the game does not need.
  How sure this is: TGOS does not know the reason.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:34, after 50 seconds.
  One of its processes crashed at 05:03:46, before the end. The system recorded no crash at the end.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## A number of Easy Anti-Cheat's that TGOS does not know

Reason from: said. Saved, with a notice.

```
Game X closed after 14 seconds: Easy Anti-Cheat did not start
=============================================================
2026-12-16 05:03

Easy Anti-Cheat wrote: "Something else." (number 999). TGOS does not know what this number means. This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Easy Anti-Cheat's own log says how its start ended: "Something else." (number 999).
  TGOS does not know what this number means.
  How sure this is: the message is quoted from the log. What it means is as TGOS reads it.

What you can do
---------------
  Start the game once more. If it happens every time, look the message up on the game's support pages.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC, not the game's. The game did not tell TGOS the results of its own.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Easy Anti-Cheat wrote: "Something else." (number 999).
```

## A game with EA Javelin

Reason from: known. Saved, with a notice.

```
Game X closed after 14 seconds
==============================
2026-12-16 05:03

Most likely reason: its anti-cheat, Javelin, runs on Windows only, so the game does not let Linux PCs in. This PC passed all 15 of TGOS's own security checks. No setting on this PC opens the game.

Why it closed
-------------
  TGOS's list of games says: Javelin is offered for Windows only: no Linux version of it is known. Play it on Windows.
  That entry was last checked on 2026-12-22. If the publisher has opened the game for Linux since then, TGOS does not know it yet.
  If a small window said "Wine, Proton, and Steam Deck are not supported by this application!", that was the game's own answer: it does not let Linux in.
  How sure this is: likely, not proven. The game itself did not say why.

What you can do
---------------
  Play it on Windows. Only the publisher can open the game for Linux.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: Javelin. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```

## A game with Valve's own anti-cheat

Reason from: unknown. Saved, no notice.

```
Game X closed after 14 seconds, and did not say why
===================================================
2026-12-16 05:03

Its anti-cheat is Valve's own (VAC), which runs on Linux. TGOS knows of no case where it keeps a game from starting, and found no recorded crash. This PC passed all 15 of TGOS's own security checks. If you closed it yourself, nothing is wrong.

Why it closed
-------------
  TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS does not know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat is Valve's own (VAC), which runs on Linux. TGOS knows of no case where it keeps a game from starting.
```

## Epic's launcher names a signal

Reason from: recorded. Saved, with a notice.

```
Game X closed after 14 seconds with an error
============================================
2026-12-16 05:03

Its launcher wrote that signal 11 ended it (a memory error). That looks like a crash, but TGOS cannot rule out its anti-cheat (Easy Anti-Cheat). This PC passed all 15 of TGOS's own security checks.

Why it closed
-------------
  Its launcher wrote that signal 11 ended it (a memory error). A game that is closed as usual ends with 0.
  TGOS found no message of its anti-cheat (Easy Anti-Cheat).
  How sure this is: the signal is recorded. What caused it is not known.

What you can do
---------------
  Start the game again. If it happens every time, let the launcher check the game's files, if it offers that, or install the game again.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:03:58, after 14 seconds.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  The launcher wrote that signal 11 ended it.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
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
  An anti-cheat that turns a PC away usually closes the game without a crash. Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client". Whether that has to do with the crash is not known.
  How sure this is: the crash is recorded. What caused it is not known.

What you can do
---------------
  Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.
  Another Proton version can help: the game's Properties, Compatibility.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 06:10:24, after 67 minutes.
  The system recorded a crash of the game (signal 11).
  Easy Anti-Cheat wrote: "Could not reach the Easy Anti-Cheat CDN, launching with null client" (number 505).
```

## Fortnite closed in order after half a minute

Reason from: unknown. Saved, with a notice.

```
Fortnite closed after 30 seconds, and did not say why
=====================================================
2026-12-16 05:04

TGOS found no message of its anti-cheat (Easy Anti-Cheat), and found no recorded crash. This PC passed all 15 of TGOS's own security checks. If you closed it yourself, nothing is wrong.

Why it closed
-------------
  TGOS found no reason. Its own log says that it shut down in order, so it did not crash. It may have shown its message in a window of its own, or been closed by you.
  How sure this is: TGOS does not know the reason.

What you can do
---------------
  Start it once more and look for a message in the game's own window. If it happens every time, let the launcher check the game's files, if it offers that, or install the game again.

Security checks of this PC
--------------------------
  (15 lines: Passed)
  Measured at 04:48 on 2026-12-16.
  These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these stopped the game.

What TGOS saw
-------------
  It started at 05:03:44 and ended at 05:04:14, after 30 seconds.
  Its own log says that it shut down in order. A process that was left over crashed at 05:53:34.
  The system recorded no crash of the game. A Windows game can crash without such a record.
  Its anti-cheat: Easy Anti-Cheat. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.
```
