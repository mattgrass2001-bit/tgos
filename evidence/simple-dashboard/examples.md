# What the simple view says: examples

Made by TGOS's real policy from states that were set up for the tests, not seen on a PC (UNIT). `tests/test_dashboard_simple.py` compares this file with what the code writes, and says how to write it again.

## Met

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. They are what Epic publishes for Easy Anti-Cheat on Linux, and 3 more that only TGOS asks for. This is TGOS's result, not Epic's: whether a game runs here is still decided by its publisher. The page Games says more.
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It is signed, and locked against changes while the PC runs.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1). It does not change this PC's result. You do not need to do anything.
```

## Secure Boot is off

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check again]
Last checked 20 s ago.

What needs your attention
  ✘ Secure Boot is off or not set up (SB-1)
      What to do: First run `ujust enroll-secure-boot-key` in Konsole, restart, and confirm the key on the blue screen. Without this step TGOS does not start with Secure Boot on. Then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys. If Windows is on this PC, first get its BitLocker recovery key, usually at https://aka.ms/myrecoverykey.
  ? 2 more checks have no proof yet
      The reason: with Secure Boot off nothing can prove it. Solve that first, then check again. What is waiting: the signatures of the start and the signature of the kernel.

How to do it
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.
  The commands: Open the program Konsole, type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ? The system's core (kernel)
      It could not be checked: see above.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1). It does not change this PC's result. You do not need to do anything.
```

## Secure Boot and the IOMMU are off

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
2 things need your attention: see below. Until then, games that check this may refuse to start.
[Check again]
Last checked 20 s ago.

What needs your attention
  ✘ Secure Boot is off or not set up (SB-1)
      What to do: First run `ujust enroll-secure-boot-key` in Konsole, restart, and confirm the key on the blue screen. Without this step TGOS does not start with Secure Boot on. Then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys. If Windows is on this PC, first get its BitLocker recovery key, usually at https://aka.ms/myrecoverykey.
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: Turn on the memory protection in the BIOS settings: it is called VT-d, AMD-Vi or IOMMU. Then restart. If Windows is on this PC, first get its BitLocker recovery key, usually at https://aka.ms/myrecoverykey.
  ? 2 more checks have no proof yet
      The reason: with Secure Boot off nothing can prove it. Solve that first, then check again. What is waiting: the signatures of the start and the signature of the kernel.

How to do it
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.
  The commands: Open the program Konsole, type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ? The system's core (kernel)
      It could not be checked: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1). It does not change this PC's result. You do not need to do anything.
```

## After a reset of the BIOS

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
3 things need your attention: see below. Until then, games that check this may refuse to start.
[Check again]
Last checked 20 s ago.

What needs your attention
  ✘ Secure Boot is off or not set up (SB-1)
      What to do: First run `ujust enroll-secure-boot-key` in Konsole, restart, and confirm the key on the blue screen. Without this step TGOS does not start with Secure Boot on. Then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys. If Windows is on this PC, first get its BitLocker recovery key, usually at https://aka.ms/myrecoverykey.
  ✘ No working TPM 2.0 security chip was found (TPM-1)
      What to do: Turn on the TPM 2.0 in the BIOS settings. It is also called Intel PTT or AMD fTPM. If Windows is on this PC, first get its BitLocker recovery key, usually at https://aka.ms/myrecoverykey.
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: Turn on the memory protection in the BIOS settings: it is called VT-d, AMD-Vi or IOMMU. Then restart. TGOS can check this only when the problem with the record of the PC's start is solved. If Windows is on this PC, first get its BitLocker recovery key, usually at https://aka.ms/myrecoverykey.
  ? 9 more checks have no proof yet
      The reason: without the security chip (TPM) nothing can prove it. Solve that first, then check again. What is waiting: the kernel lock, the lock against swapping the kernel, the lock against unsigned drivers, the added Secure Boot keys, the signatures of the start, the signature of the kernel, the record of the start, gaps in the record of the start and the start options.

How to do it
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.
  The commands: Open the program Konsole, type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ? The system's core (kernel)
      It could not be checked: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ! Protected Gaming Mode
      TGOS cannot tell whether it is on.
```

## General mode

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
In this mode 3 protections are off, so it does not meet the security requirements, and games that check them may refuse to start. Restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It is not fully protected in General mode.
  ✘ Memory protection
      It is not fully protected in General mode.
  ! Protected Gaming Mode
      It is off: this is General mode.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ! The memory protection is not in its strictest setting (IO-2)
      For a short moment a device could still reach memory that it had to give back.
      What to do: Protected Gaming Mode uses the strictest setting.
```

## General mode, IOMMU off in the BIOS

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
In this mode 2 protections are off, so it does not meet the security requirements, and games that check them may refuse to start. Restart into Protected Gaming Mode to play them. Besides that, 1 thing needs your attention: see below.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: Turn on the memory protection in the BIOS settings: it is called VT-d, AMD-Vi or IOMMU. Then restart into Protected Gaming Mode, the normal start of TGOS. If Windows is on this PC, first get its BitLocker recovery key, usually at https://aka.ms/myrecoverykey.

How to do it
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It is not fully protected in General mode.
  ✘ Memory protection
      It needs your attention: see above.
  ! Protected Gaming Mode
      It is off: this is General mode.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ! The memory protection is not in its strictest setting (IO-2)
      For a short moment a device could still reach memory that it had to give back.
      What to do: Protected Gaming Mode uses the strictest setting.
```

## Start options were lost

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
3 things need your attention: see below. Until then, games that check this may refuse to start.
[Check again]
Last checked 20 s ago.

What needs your attention
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: The normal start of TGOS has lost a protection setting, and a restart alone does not bring it back. In Konsole, run `ujust tgos-restore-parameters`. Then restart.
  ✘ The start options do not lock the kernel against changes (K-3)
      What to do: the same step as above.
  ✘ The start options do not forbid swapping the kernel while the PC runs (K-4)
      What to do: the same step as above.

How to do it
  The commands: Open the program Konsole, type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1). It does not change this PC's result. You do not need to do anything.
```

## No marker of TGOS

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
4 things need your attention: see below. Until then, games that check this may refuse to start.
[Check again]
Last checked 20 s ago.

What needs your attention
  ! The PC did not start in Protected Gaming Mode (PM-1)
      What to do: The normal start of TGOS has lost a protection setting, and a restart alone does not bring it back. In Konsole, run `ujust tgos-restore-parameters`. Then restart.
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: the same step as above.
  ✘ The start options do not lock the kernel against changes (K-3)
      What to do: the same step as above.
  ✘ The start options do not forbid swapping the kernel while the PC runs (K-4)
      What to do: the same step as above.

How to do it
  The commands: Open the program Konsole, type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ! Protected Gaming Mode
      It is off: the PC did not start in it.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ! The memory protection is not in its strictest setting (IO-2)
      For a short moment a device could still reach memory that it had to give back.
      What to do: Protected Gaming Mode uses the strictest setting.
```

## An unsigned driver

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check again]
Last checked 20 s ago.

What needs your attention
  ✘ Unsigned drivers can be loaded, or one is loaded (K-2)
      What to do: A driver without a valid signature was loaded since the PC started. Remove that driver, or the program that loads it. Then restart.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1). It does not change this PC's result. You do not need to do anything.
```

## A start option was added

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
2 things need your attention: see below. Until then, games that check this may refuse to start.
[Check again]
Last checked 20 s ago.

What needs your attention
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: A start option was added to TGOS that weakens the protection. In Konsole, run `sudo rpm-ostree kargs --delete=iommu=pt`. Then restart.
  ✘ A start option weakens the protection (K-6)
      Only TGOS asks for this: no anti-cheat is known to.
      What to do: the same step as above.

How to do it
  The commands: Open the program Konsole, type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1). It does not change this PC's result. You do not need to do anything.
```

## A virtual machine

The Advanced view says: MET ON VIRTUAL TPM (VIRTUAL MACHINE).

```
(This is a virtual machine. The results describe the virtual machine, not a real PC, and anti-cheats may refuse virtual machines.)
! This virtual machine passed the checks
It passed all 15 security checks that count. That describes the virtual machine, not a real PC.
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ! Security chip (TPM)
      It is a virtual one, not a real chip.
  ✔ The system's core (kernel)
      It is signed, and locked against changes while the PC runs.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1). It does not change this PC's result. You do not need to do anything.
```

## An old result

The Advanced view says: MET (when last measured).

```
(The result on this page is old: it was measured 66 min ago. Press "Check again".)
! This PC met the security requirements when it was last checked
That result is old, and something may have changed since. Check again to see how it is now.
[Check again]
Last checked 66 min ago.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It is signed, and locked against changes while the PC runs.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1). It does not change this PC's result. You do not need to do anything.
```

## Not checked yet

The Advanced view says: NO DATA.

```
(This PC has not been checked yet. Press "Check again".)
? This PC has not been checked yet
Press "Check again". It takes a few seconds.
[Check again]
```

## The lists of Secure Boot are old

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. They are what Epic publishes for Easy Anti-Cheat on Linux, and 3 more that only TGOS asks for. This is TGOS's result, not Epic's: whether a game runs here is still decided by its publisher. The page Games says more.
Last checked 20 s ago.

How to do it
  The commands: Open the program Konsole, type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It is signed, and locked against changes while the PC runs.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the details say how to look further.
  ! The PC's list of blocked start programs is out of date
      Old start programs with known flaws can still run here with Secure Boot on, and malware could use them.
      What to do: Windows Update brings it on most PCs that also run Windows. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Konsole. A newer BIOS can bring it too. If Windows is on this PC, first get its BitLocker recovery key, usually at https://aka.ms/myrecoverykey.
  ! A newer key for Secure Boot updates is missing
      Without it, this PC may no longer get security updates for Secure Boot.
      What to do: Windows Update brings it on most PCs that also run Windows. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Konsole. A newer BIOS can bring it too. If Windows is on this PC, first get its BitLocker recovery key, usually at https://aka.ms/myrecoverykey.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks (K-3, K-5 and IO-1). It does not change this PC's result. You do not need to do anything.
```
