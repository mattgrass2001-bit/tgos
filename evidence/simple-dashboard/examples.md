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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## Secure Boot is off

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Secure Boot is off or not set up (SB-1)
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS does not start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  ? 2 more checks have no proof yet
      The reason: with Secure Boot off nothing can prove it. Solve that first, then check again. The Advanced view names them.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.
  The blue screen: It comes once, right after the restart, and it is not a crash. Take a photo of these lines before you restart. On each of its first three screens press the down arrow once, then Enter: that chooses Enroll MOK, Continue and Yes. Then type universalblue and press Enter, and press Enter once more for Reboot. Nothing is shown while you type, and the keys are those of a US keyboard: on a French one, press Q for the letter a. If no blue screen comes, the key is usually there already. If you left the blue screen without choosing Enroll MOK, run the command again first.
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.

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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## Secure Boot and the IOMMU are off

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
2 things need your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Secure Boot is off or not set up (SB-1)
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS does not start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: If Windows is on this PC, its BitLocker recovery key comes first here too. Turn on the memory protection in the BIOS settings: it is called VT-d, AMD-Vi or IOMMU. Then restart.
  ? 2 more checks have no proof yet
      The reason: with Secure Boot off nothing can prove it. Solve that first, then check again. The Advanced view names them.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.
  The blue screen: It comes once, right after the restart, and it is not a crash. Take a photo of these lines before you restart. On each of its first three screens press the down arrow once, then Enter: that chooses Enroll MOK, Continue and Yes. Then type universalblue and press Enter, and press Enter once more for Reboot. Nothing is shown while you type, and the keys are those of a US keyboard: on a French one, press Q for the letter a. If no blue screen comes, the key is usually there already. If you left the blue screen without choosing Enroll MOK, run the command again first.
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.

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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## After a reset of the BIOS

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
3 things need your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Secure Boot is off or not set up (SB-1)
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS does not start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.
  ✘ No working TPM 2.0 security chip was found (TPM-1)
      What to do: If Windows is on this PC, its BitLocker recovery key comes first here too. Turn on the TPM 2.0 in the BIOS settings. It is also called Intel PTT or AMD fTPM.
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: If Windows is on this PC, its BitLocker recovery key comes first here too. Turn on the memory protection in the BIOS settings: it is called VT-d, AMD-Vi or IOMMU. Then restart. TGOS can check this only when the security chip (TPM) works.
  ? 10 more checks have no proof yet
      The reason: without the security chip (TPM) nothing can prove it. Solve that first, then check again. The Advanced view names them.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.
  The blue screen: It comes once, right after the restart, and it is not a crash. Take a photo of these lines before you restart. On each of its first three screens press the down arrow once, then Enter: that chooses Enroll MOK, Continue and Yes. Then type universalblue and press Enter, and press Enter once more for Reboot. Nothing is shown while you type, and the keys are those of a US keyboard: on a French one, press Q for the letter a. If no blue screen comes, the key is usually there already. If you left the blue screen without choosing Enroll MOK, run the command again first.
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ? The system's core (kernel)
      It could not be checked: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ? Protected Gaming Mode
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
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! The memory protection is not in its strictest setting (IO-2)
      For a short moment a device could still reach memory that it had to give back.
      What to do: Restart into Protected Gaming Mode: it uses the strictest setting.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
```

## General mode, IOMMU off in the BIOS

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
In this mode 2 protections are off, so it does not meet the security requirements, and games that check them may refuse to start. 1 thing needs your attention: see below. Then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn on the memory protection in the BIOS settings: it is called VT-d, AMD-Vi or IOMMU. Then restart into Protected Gaming Mode, the normal start of TGOS.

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
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! The memory protection is not in its strictest setting (IO-2)
      For a short moment a device could still reach memory that it had to give back.
      What to do: Restart into Protected Gaming Mode: it uses the strictest setting.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
```

## Start options were lost

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
3 things need your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: The normal start of TGOS has lost a protection setting, and a restart alone does not bring it back. In Konsole, run `ujust tgos-restore-parameters`. Then restart.
  ✘ The start options do not lock the kernel against changes (K-3)
      What to do: the same step as above.
  ✘ The start options do not forbid swapping the kernel while the PC runs (K-4)
      What to do: the same step as above.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
  ? Security fixes of the kernel (K-15)
      TGOS cannot say whether this kernel has every published security fix. The Advanced view's details say why. It does not change this PC's result. What to do: install TGOS's updates when they come.
```

## No marker of TGOS

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
5 things need your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ! The PC did not start in Protected Gaming Mode (PM-1)
      What to do: Restart the PC in the normal way. If this comes back, the normal start of TGOS has lost a protection setting: in Konsole, run `ujust tgos-restore-parameters`. Then restart.
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: the same step as above.
  ✘ The start options do not lock the kernel against changes (K-3)
      What to do: the same step as above.
  ✘ The start options do not forbid swapping the kernel while the PC runs (K-4)
      What to do: the same step as above.
  ? Could not be checked: "The system's start files are those of a published TGOS version" (K-10)
      What to do: the same step as above.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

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
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! The memory protection is not in its strictest setting (IO-2)
      For a short moment a device could still reach memory that it had to give back.
      What to do: Restart the PC in the normal way. If this comes back, the normal start of TGOS has lost a protection setting: in Konsole, run `ujust tgos-restore-parameters`. Then restart.
  ? Security fixes of the kernel (K-15)
      TGOS cannot say whether this kernel has every published security fix. The Advanced view's details say why. It does not change this PC's result. What to do: install TGOS's updates when they come.
```

## An unsigned driver

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ A driver without a valid signature was loaded (K-2)
      What to do: A driver without a valid signature was loaded since the PC started. Think of what you installed last that brings a driver of its own. In Konsole, `grep -l E /sys/module/*/taint` names such a driver while it is loaded. Remove it, or the program that loads it. Then restart.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
  ? Security fixes of the kernel (K-15)
      TGOS cannot say whether this kernel has every published security fix. The Advanced view's details say why. It does not change this PC's result. What to do: install TGOS's updates when they come.
```

## A start option was added

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
2 things need your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: A start option was added to TGOS that weakens the protection. In Konsole, run `sudo rpm-ostree kargs --delete=iommu=pt`. Then restart.
  ✘ A start option weakens the protection (K-6)
      Only TGOS asks for this: no anti-cheat is known to.
      What to do: the same step as above.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
  ? Security fixes of the kernel (K-15)
      TGOS cannot say whether this kernel has every published security fix. The Advanced view's details say why. It does not change this PC's result. What to do: install TGOS's updates when they come.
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
      It belongs to a virtual machine, so it says nothing about a real PC.
  ✔ The system's core (kernel)
      It is signed, and locked against changes while the PC runs.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## General mode, with a tweak for games

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
In this mode 3 protections are off, so it does not meet the security requirements, and games that check them may refuse to start. 1 thing needs your attention: see below. Then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ A start option weakens the protection (K-6)
      Only TGOS asks for this: no anti-cheat is known to.
      What to do: A start option was added to TGOS that weakens the protection. In Konsole, run `sudo rpm-ostree kargs --delete=mitigations=off`. Then restart.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It is not fully protected in General mode.
  ! Protected Gaming Mode
      It is off: this is General mode.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! The memory protection is not in its strictest setting (IO-2)
      For a short moment a device could still reach memory that it had to give back.
      What to do: Restart into Protected Gaming Mode: it uses the strictest setting.
  ? Security fixes of the kernel (K-15)
      TGOS cannot say whether this kernel has every published security fix. The Advanced view's details say why. It does not change this PC's result. What to do: install TGOS's updates when they come.
```

## General mode, with an unsigned driver

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
In this mode 3 protections are off, so it does not meet the security requirements, and games that check them may refuse to start. 1 thing needs your attention: see below. Then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ A driver without a valid signature was loaded (K-2)
      What to do: A driver without a valid signature was loaded since the PC started. Think of what you installed last that brings a driver of its own. In Konsole, `grep -l E /sys/module/*/taint` names such a driver while it is loaded. Remove it, or the program that loads it. Then restart.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It is not fully protected in General mode.
  ! Protected Gaming Mode
      It is off: this is General mode.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! The memory protection is not in its strictest setting (IO-2)
      For a short moment a device could still reach memory that it had to give back.
      What to do: Restart into Protected Gaming Mode: it uses the strictest setting.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
```

## A key was added to Secure Boot

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ A key was added to Secure Boot that TGOS does not know (SB-3)
      Its name: CN=My driver key.
      What to do: Remove the key that TGOS does not know, and only that one: without the keys of Fedora and Universal Blue, TGOS does not start with Secure Boot on. You, or a program such as a driver's installer, added it. In Konsole, `mokutil --export` saves all added keys as files, and `sudo mokutil --delete FILE` marks one for removal. The guide shows how to find the right file, and what to do on the blue screen: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#73-removing-an-extra-secure-boot-key-sb-3

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## The added keys cannot be read

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The keys that were added to Secure Boot could not be read (SB-3)
      What to do: Restart the PC in the normal way. If this comes back, report it to TGOS. Add what `sudo tgos status --json` prints in Konsole. Do not delete a key because of this.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## SELinux was switched off by a start option

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. They are what Epic publishes for Easy Anti-Cheat on Linux, and 3 more that only TGOS asks for. This is TGOS's result, not Epic's: whether a game runs here is still decided by its publisher. The page Games says more.
Last checked 20 s ago.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✔ Security chip (TPM)
      It is there, and it recorded how this PC started.
  ! The system's core (kernel)
      It is signed, and locked against changes while the PC runs. There is a note about it on this page.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ SELinux, the guard between programs, is not active (K-7)
      Somebody switched it off. A program that was taken over could then do more harm.
      What to do: If the start option selinux=0 or enforcing=0 was added to TGOS, `sudo rpm-ostree kargs --delete=NAME` in Konsole removes it. If not, write `SELINUX=enforcing` in the file /etc/selinux/config. Then restart. Files that were written while it was off may need new labels.
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! A start option was added to TGOS (K-6)
      It does not count in the result. The Advanced view names it and says what it does.
      What to do: If you do not need it, `sudo rpm-ostree kargs --delete=NAME` in Konsole removes it. Then restart.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
  ? Security fixes of the kernel (K-15)
      TGOS cannot say whether this kernel has every published security fix. The Advanced view's details say why. It does not change this PC's result. What to do: install TGOS's updates when they come.
```

## A start option with quotation marks

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
2 things need your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start has gaps (MB-2)
      What to do: A start option with quotation marks was added to TGOS, and Protected Gaming Mode allows none. In Konsole, run `sudo rpm-ostree kargs --delete='acpi_osi="!Windows 2020"'`. Then restart. If the option made something on this PC work, that no longer works in Protected Gaming Mode.
  ✘ A start option weakens the protection (K-6)
      Only TGOS asks for this: no anti-cheat is known to.
      What to do: the same step as above.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
  ? Security fixes of the kernel (K-15)
      TGOS cannot say whether this kernel has every published security fix. The Advanced view's details say why. It does not change this PC's result. What to do: install TGOS's updates when they come.
```

## An unsigned driver, and no security chip

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
2 things need your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ No working TPM 2.0 security chip was found (TPM-1)
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn on the TPM 2.0 in the BIOS settings. It is also called Intel PTT or AMD fTPM.
  ✘ A driver without a valid signature was loaded (K-2)
      What to do: A driver without a valid signature was loaded since the PC started. Think of what you installed last that brings a driver of its own. In Konsole, `grep -l E /sys/module/*/taint` names such a driver while it is loaded. Remove it, or the program that loads it. Then restart. TGOS can check this only when the security chip (TPM) works.
  ? 9 more checks have no proof yet
      The reason: without the security chip (TPM) nothing can prove it. Solve that first, then check again. The Advanced view names them.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.

What was checked
  ? Secure Boot
      It could not be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ? Protected Gaming Mode
      TGOS cannot tell whether it is on.
```

## One check gave no answer

The Advanced view says: NOT MET.

```
✘ This PC could not be checked completely
1 thing needs your attention: see below. What is not proven counts as not met. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ? Could not be checked: "The guard for small kernel programs is active" (K-5)
      In technical words: Measured (TPM-bound): lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe requests bpf. Active LSMs lockdown,bpf (reported by the running kernel) - the running kernel confirms the BPF LSM is active. A measured lsm= proves the request only: the kernel enables bpf only if it was built with CONFIG_BPF_LSM=y (lsm_order_parse() silently skips names that are not built in), and kernel build options are not measured (threat-model R14).
      What to do: Press "Check now". If this stays, restart the PC.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## Warnings about the hardware

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. They are what Epic publishes for Easy Anti-Cheat on Linux, and 3 more that only TGOS asks for. This is TGOS's result, not Epic's: whether a game runs here is still decided by its publisher. The page Games says more.
Last checked 20 s ago.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ! The security chip has a weak key
      With enough computing power somebody could make software pass as this chip (ROCA), so an anti-cheat may refuse it. No update repairs a key that was made at the factory.
      What to do: Ask the maker of the PC or of the chip for a replacement.
  ! The security chip's firmware has a known flaw
      It can give away a secret key by how long it takes to answer (TPM-Fail).
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Get the update of the TPM's firmware from the PC's maker.
  ! This BIOS is missing a security fix
      The maker names this kind of board: a device in the PC could read and change memory before the system starts. Riot's Vanguard may ask for the update before VALORANT starts.
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Install the newest BIOS from the support page of the PC's or board's maker. Then turn on the setting that the Advanced view names.
  ! The PC's list of blocked start programs is out of date
      Old start programs with known flaws can still run here with Secure Boot on, and malware could use them.
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Windows Update brings it on most PCs that also run Windows. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Konsole. If that offers nothing, there is no such update for this PC yet. A newer BIOS can bring it too.
  ! A newer key for Secure Boot updates is missing
      Without it, this PC may no longer get security updates for Secure Boot.
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Windows Update brings it on many PCs that also run Windows. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Konsole. If that offers nothing, there is no such update for this PC yet. A newer BIOS can bring it too.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## The record does not match the security chip

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start is missing, or does not match the security chip (MB-1)
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, the PC's own firmware has a fault: install the newest BIOS. On an AMD PC that offers both, choose "AMD fTPM" and not "Pluton" in the BIOS settings.
  ? 12 more checks have no proof yet
      The reason: without the record of the start nothing can prove it. Solve that first, then check again. The Advanced view names them.

How to do it
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.

What was checked
  ? Secure Boot
      It could not be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ? The system's core (kernel)
      It could not be checked: see above.
  ? Memory protection
      It could not be checked: see above.
  ? Protected Gaming Mode
      TGOS cannot tell whether it is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
  ? 5 other checks have no proof either
      The reason is the same record of the start. The Advanced view names them.
```

## General mode, and the record does not match

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
In this mode 3 protections are off, so it does not meet the security requirements, and games that check them may refuse to start. 1 thing needs your attention: see below. Then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start is missing, or does not match the security chip (MB-1)
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, the PC's own firmware has a fault: install the newest BIOS. On an AMD PC that offers both, choose "AMD fTPM" and not "Pluton" in the BIOS settings.
  ? 9 more checks have no proof yet
      The reason: without the record of the start nothing can prove it. Solve that first, then check again. The Advanced view names them.

How to do it
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.

What was checked
  ? Secure Boot
      It could not be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✘ The system's core (kernel)
      It is not fully protected in General mode.
  ✘ Memory protection
      It is not fully protected in General mode.
  ! Protected Gaming Mode
      It is off: this is General mode.

Good to know
  ? 9 other checks have no proof either
      The reason is the same record of the start. The Advanced view names them.
```

## The record was changed after the start

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start has gaps (MB-2)
      What to do: Restart the PC in the normal way. If this comes back, TGOS cannot rule out that a program changed the record after the start. Report it to TGOS. Add what `sudo tgos status --json` prints in Konsole.
  ? 11 more checks have no proof yet
      The reason: the record of the start has gaps, so it proves nothing. Solve that first, then check again. The Advanced view names them.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ? Secure Boot
      It could not be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ? The system's core (kernel)
      It could not be checked: see above.
  ? Memory protection
      It could not be checked: see above.
  ? Protected Gaming Mode
      TGOS cannot tell whether it is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
  ? 5 other checks have no proof either
      The reason is the same record of the start. The Advanced view names them.
```

## General mode, and the record was changed

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
In this mode 3 protections are off, so it does not meet the security requirements, and games that check them may refuse to start. 1 thing needs your attention: see below. Then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start has gaps (MB-2)
      What to do: Restart the PC in the normal way. If this comes back, TGOS cannot rule out that a program changed the record after the start. Report it to TGOS. Add what `sudo tgos status --json` prints in Konsole.
  ? 7 more checks have no proof yet
      The reason: the record of the start has gaps, so it proves nothing. Solve that first, then check again. The Advanced view names them.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ? Secure Boot
      It could not be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✘ The system's core (kernel)
      It is not fully protected in General mode.
  ✘ Memory protection
      It is not fully protected in General mode.
  ! Protected Gaming Mode
      It is off: this is General mode.

Good to know
  ? 9 other checks have no proof either
      The reason is the same record of the start. The Advanced view names them.
```

## The record was not sealed

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start has gaps (MB-2)
      What to do: Restart the PC in the normal way. If this comes back, TGOS cannot seal the record when the system starts. A start option that was added can be the reason: `sudo rpm-ostree kargs --delete=NAME` in Konsole removes it, with the option in place of NAME. Then restart. If that does not help, report it to TGOS. Add what `sudo tgos status --json` prints in Konsole.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✔ Secure Boot
      It is on, and only software signed with well-known keys started this PC.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✔ The system's core (kernel)
      It is signed, and locked against changes while the PC runs.
  ✔ Memory protection
      It is on: devices cannot read the PC's memory freely.
  ✔ Protected Gaming Mode
      It is on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## The firmware shows Secure Boot as on and checks nothing

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The system's kernel was not checked with a well-known key (K-1)
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Start TGOS through its own boot menu, with Secure Boot on. The PC's firmware has to enforce it. If you do that already, the firmware may show Secure Boot as on and check nothing, as some boards of MSI do. In the BIOS settings, "Image Execution Policy: Deny Execute" or "Secure Boot Preset: Maximum Security" is reported to help. TGOS has not tried that.

How to do it
  The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.

What was checked
  ✔ Secure Boot
      It is on.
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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## Several keys were added to Secure Boot

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Keys were added to Secure Boot that TGOS does not know (SB-3)
      Their names: CN=My driver key; CN=Another key.
      What to do: Remove the keys that are named here, and only those: without the keys of Fedora and Universal Blue, TGOS does not start with Secure Boot on. You, or a program such as a driver's installer, added them. In Konsole, `mokutil --export` saves all added keys as files, and `sudo mokutil --delete FILE` marks one for removal. The guide shows how to find the right files, and what to do on the blue screen: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#73-removing-an-extra-secure-boot-key-sb-3

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## More keys were added than TGOS reads

The Advanced view says: NOT MET.

```
✘ This PC does not meet the security requirements
1 thing needs your attention: see below. Until then, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ TGOS could not judge the keys that were added to Secure Boot (SB-3)
      In technical words: 4097 entries in MokListRT (bound to PCR 14): more than the 4096 that TGOS reads. Its entries cannot be judged, so they are not shown to be well-known.
      What to do: Remove added keys that you do not need, but never those of Fedora and Universal Blue: without the keys of Fedora and Universal Blue, TGOS does not start with Secure Boot on. You, or a program such as a driver's installer, added them. In Konsole, `mokutil --export` saves all added keys as files, and `sudo mokutil --delete FILE` marks one for removal. The guide shows how to find the right files, and what to do on the blue screen: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#73-removing-an-extra-secure-boot-key-sb-3

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## An old result

The Advanced view says: MET (when last measured).

```
! This PC met the security requirements when it was last checked
The last security check is old. Something may have changed since then. Check now to see how it is today.
[Check now]
Last checked 66 min ago.

What was checked
  ! Secure Boot
      It is on, and only software signed with well-known keys started this PC. That was so when it was last checked.
  ! Security chip (TPM)
      It is there, and it recorded how this PC started. That was so when it was last checked.
  ! The system's core (kernel)
      It is signed, and locked against changes while the PC runs. That was so when it was last checked.
  ! Memory protection
      It is on: devices cannot read the PC's memory freely. That was so when it was last checked.
  ! Protected Gaming Mode
      It is on. That was so when it was last checked.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```

## Not checked yet

The Advanced view says: NO DATA.

```
? This PC has not been checked yet
Press "Check now". It takes a few seconds.
[Check now]
```

## The lists of Secure Boot are old

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. They are what Epic publishes for Easy Anti-Cheat on Linux, and 3 more that only TGOS asks for. This is TGOS's result, not Epic's: whether a game runs here is still decided by its publisher. The page Games says more.
Last checked 20 s ago.

How to do it
  The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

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
      TGOS could not prove from the PC's security chip (TPM) which system files were started. The Advanced view's details say what was missing. It does not change this PC's result. You do not need to do anything.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) lacks published security fixes. This is a real gap: somebody who already controls this PC, or has its disk in their hands, could use it to start changed software without these checks noticing. It does not change this PC's result. What to do: install TGOS's updates when they come. If this note stays after an update, the Advanced view's details say how to look further.
  ! Security fixes of the kernel (K-15)
      Newer versions of the kernel, the innermost part of the system, have security fixes that this PC does not have yet. That is normal for some days after each new kernel. It matters when it lasts: a harmful program could use such a flaw. The first of these fixes came out on 2026-11-30. It does not change this PC's result. What to do: install TGOS's updates when they come.
  ! The PC's list of blocked start programs is out of date
      Old start programs with known flaws can still run here with Secure Boot on, and malware could use them.
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Windows Update brings it on most PCs that also run Windows. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Konsole. If that offers nothing, there is no such update for this PC yet. A newer BIOS can bring it too.
  ! A newer key for Secure Boot updates is missing
      Without it, this PC may no longer get security updates for Secure Boot.
      What to do: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Windows Update brings it on many PCs that also run Windows. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Konsole. If that offers nothing, there is no such update for this PC yet. A newer BIOS can bring it too.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS could not compare the loaded kernel modules with its own list. It does not change this PC's result. You do not need to do anything.
  ? Security settings recorded while the PC started (K-13)
      TGOS could not read this record. The settings themselves are also judged by other checks. It does not change this PC's result. You do not need to do anything.
  ? Changes to the system's own settings (K-14)
      TGOS could not tell whether the system's settings were changed. The Advanced view's details say why. It does not change this PC's result. You do not need to do anything.
```
