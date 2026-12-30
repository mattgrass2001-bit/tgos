# What the simple view says: examples

Made by TGOS's real policy from states that were set up for the tests, not seen on a PC (UNIT). `tests/test_dashboard_simple.py` compares this file with what the code writes, and says how to write it again.

## Met, with the newest TGOS

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  - Security fixes of the kernel (K-15)
      Newer security fixes for the kernel (the core of the system) came out on December 19, 2026. You'll get them with a TGOS update.
```

## Met, on the first start after an installation

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  - Proof of which system files were started (K-11)
      TGOS seals its files against changes after an installation. It does that by itself in the first minutes, and your next restart uses the seal.
  - Security fixes of the kernel (K-15)
      Newer security fixes for the kernel (the core of the system) came out on December 19, 2026. You'll get them with a TGOS update.
```

## Met, and the files are not sealed after days

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ! Proof of which system files were started (K-11)
      This start didn't use the seal on the system's files, so a changed file wouldn't be noticed when it's read. TGOS seals them by itself, beginning a few minutes after a start, and a later restart uses the seal. If this note is still here after two more restarts, the Advanced view's details and this command say why: journalctl -b -u tgos-pin-config -u tgos-verity-migrate
  - Security fixes of the kernel (K-15)
      Newer security fixes for the kernel (the core of the system) came out on December 19, 2026. You'll get them with a TGOS update.
```

## Met, and no newer TGOS came for a month

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on December 19, 2026. What to do: install TGOS updates when they come out.
```

## Met, with the record of an old TGOS (0.1.8)

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## Secure Boot is off

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Secure Boot is off or not set up (SB-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. In Terminal, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys. Until it's on, Protected Gaming Mode doesn't load some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does.
  ? 2 more checks have no proof yet
      That's because with Secure Boot off nothing can prove them. Fix that first, then check again. The Advanced view names them.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.
  The blue screen: It's the key setup screen, and it shows up once, right after the restart. Take a photo of these lines before you restart. On each of its first three screens, press the down arrow once, then Enter: that picks Enroll MOK, Continue and Yes. Then type universalblue and press Enter, and press Enter once more for Reboot. You won't see what you type, and the keys are those of a US keyboard: on a French one, press Q for the letter a. If no blue screen shows up, the key is usually there already. If you left the blue screen without choosing Enroll MOK, run the command again first.
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ? The system's core (kernel)
      It couldn't be checked: see above.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## Secure Boot and the IOMMU are off

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
2 things need your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Secure Boot is off or not set up (SB-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. In Terminal, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys. Until it's on, Protected Gaming Mode doesn't load some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does.
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first here too, and keep an encrypted disk's passphrase ready. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart.
  ? 2 more checks have no proof yet
      That's because with Secure Boot off nothing can prove them. Fix that first, then check again. The Advanced view names them.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.
  The blue screen: It's the key setup screen, and it shows up once, right after the restart. Take a photo of these lines before you restart. On each of its first three screens, press the down arrow once, then Enter: that picks Enroll MOK, Continue and Yes. Then type universalblue and press Enter, and press Enter once more for Reboot. You won't see what you type, and the keys are those of a US keyboard: on a French one, press Q for the letter a. If no blue screen shows up, the key is usually there already. If you left the blue screen without choosing Enroll MOK, run the command again first.
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ? The system's core (kernel)
      It couldn't be checked: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## After a reset of the BIOS

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
3 things need your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Secure Boot is off or not set up (SB-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. In Terminal, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys. Until it's on, Protected Gaming Mode doesn't load some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does.
  ✘ No working TPM 2.0 security chip was found (TPM-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first here too, and keep an encrypted disk's passphrase ready. Turn on the TPM 2.0 in the BIOS settings. It's also called Intel PTT or AMD fTPM.
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first here too, and keep an encrypted disk's passphrase ready. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart. TGOS can only check this once the security chip (TPM) works.
  ? 10 more checks have no proof yet
      That's because without the security chip (TPM) nothing can prove them. Fix that first, then check again. The Advanced view names them.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.
  The blue screen: It's the key setup screen, and it shows up once, right after the restart. Take a photo of these lines before you restart. On each of its first three screens, press the down arrow once, then Enter: that picks Enroll MOK, Continue and Yes. Then type universalblue and press Enter, and press Enter once more for Reboot. You won't see what you type, and the keys are those of a US keyboard: on a French one, press Q for the letter a. If no blue screen shows up, the key is usually there already. If you left the blue screen without choosing Enroll MOK, run the command again first.
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ? The system's core (kernel)
      It couldn't be checked: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ? Protected Gaming Mode
      TGOS can't tell whether it's on.
```

## General mode

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
It doesn't meet the security requirements: 3 protections are off in this mode, so some games may refuse to start. Restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It's not fully protected in General mode.
  ✘ Memory protection
      It's not fully protected in General mode.
  ! Protected Gaming Mode
      It's off: this is General mode.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! The memory protection isn't in its strictest setting (IO-2)
      For a brief moment, a device could still reach memory that it already gave back.
      What to do: Restart into Protected Gaming Mode: it uses the strictest setting.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
```

## General mode, because the chip didn't record the start

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
It doesn't meet the security requirements: 3 protections are off in this mode, so some games may refuse to start. The security chip (TPM) didn't record the last start in Protected Gaming Mode. Shut the PC down completely, then switch it on to try again.
[Check now]
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It's not fully protected in General mode.
  ✘ Memory protection
      It's not fully protected in General mode.
  ! Protected Gaming Mode
      It's off: this is General mode.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! The memory protection isn't in its strictest setting (IO-2)
      For a brief moment, a device could still reach memory that it already gave back. Protected Gaming Mode uses the strictest setting.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
```

## General mode, and the chip gives no answer anymore

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
It doesn't meet the security requirements: 3 protections are off in this mode, so some games may refuse to start. 1 thing needs your attention: see below.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ No working TPM 2.0 security chip was found (TPM-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. The BIOS says this PC has a security chip (TPM), but it isn't answering. Shut the PC down completely, then start it again. If that doesn't help, make sure in the BIOS settings that the TPM 2.0 is on (it's also called Intel PTT or AMD fTPM), and install the newest BIOS. If the chip worked until the last TGOS update, go back to the version before it, on the Updates page. If the PC has no TPM 2.0 chip, General mode is the way to use TGOS on it.
  ? 1 more check has no proof yet
      That's because without the security chip (TPM) nothing can prove it. Fix that first, then check again. The Advanced view names it.

How to do it
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✘ The system's core (kernel)
      It's not fully protected in General mode.
  ✘ Memory protection
      It's not fully protected in General mode.
  ! Protected Gaming Mode
      It's off: it can't start without the security chip (TPM).

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! The memory protection isn't in its strictest setting (IO-2)
      For a brief moment, a device could still reach memory that it already gave back. Protected Gaming Mode uses the strictest setting.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
```

## General mode, IOMMU off in the BIOS

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
It doesn't meet the security requirements: 2 protections are off in this mode, so some games may refuse to start. 1 thing needs your attention: see below. Fix that, then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart into Protected Gaming Mode, the normal start of TGOS.

How to do it
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It's not fully protected in General mode.
  ✘ Memory protection
      It needs your attention: see above.
  ! Protected Gaming Mode
      It's off: this is General mode.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! The memory protection isn't in its strictest setting (IO-2)
      For a brief moment, a device could still reach memory that it already gave back.
      What to do: Restart into Protected Gaming Mode: it uses the strictest setting.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
```

## Start options were lost

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
3 things need your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: The normal start of TGOS has lost a protection setting, and a restart alone doesn't bring it back. In Terminal, run `ujust tgos-restore-parameters`. Then restart.
  ✘ The start options don't lock the kernel against changes (K-3)
      What to do: same step as above.
  ✘ The start options don't forbid swapping the kernel while the PC runs (K-4)
      What to do: same step as above.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ? Security fixes of the kernel (K-15)
      TGOS can't say whether this kernel has every published security fix. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## No marker of TGOS

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
5 things need your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ! The PC didn't start in Protected Gaming Mode (PM-1)
      What to do: Restart the PC normally. If this comes back, the normal start of TGOS has lost a protection setting: in Terminal, run `ujust tgos-restore-parameters`. Then restart.
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: same step as above.
  ✘ The start options don't lock the kernel against changes (K-3)
      What to do: same step as above.
  ✘ The start options don't forbid swapping the kernel while the PC runs (K-4)
      What to do: same step as above.
  ? Couldn't be checked: "The system's start files are those of a published TGOS version" (K-10)
      What to do: same step as above.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ! Protected Gaming Mode
      It's off: the PC didn't start in it.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! The memory protection isn't in its strictest setting (IO-2)
      For a brief moment, a device could still reach memory that it already gave back.
      What to do: Restart the PC normally. If this comes back, the normal start of TGOS has lost a protection setting: in Terminal, run `ujust tgos-restore-parameters`. Then restart.
  ? Security fixes of the kernel (K-15)
      TGOS can't say whether this kernel has every published security fix. What to do: install TGOS updates when they come out.
```

## An unsigned driver

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ A driver without a valid signature was loaded (K-2)
      What to do: Find out which driver was loaded without a valid signature: think about what you installed lately that comes with its own driver. In Terminal, `grep -l E /sys/module/*/taint` names such a driver while it's loaded. Remove it, or the program that loads it. Then restart.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ? Security fixes of the kernel (K-15)
      TGOS can't say whether this kernel has every published security fix. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## A start option was added

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
2 things need your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Devices could read the PC's memory freely (IO-1)
      What to do: A start option was added to TGOS that weakens the protection. In Terminal, run `sudo rpm-ostree kargs --delete=iommu=pt`. Then restart.
  ✘ A start option weakens the protection (K-6)
      Only TGOS asks for this.
      What to do: same step as above.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It needs your attention: see above.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ? Security fixes of the kernel (K-15)
      TGOS can't say whether this kernel has every published security fix. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## A virtual machine

The Advanced view says: MET ON VIRTUAL TPM (VIRTUAL MACHINE).

```
(This is a virtual machine. The results describe the virtual machine, not a real PC, and anti-cheats may refuse virtual machines.)
! This virtual machine passed the checks
It passed all 15 security checks that count. That says nothing about a real PC.
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ! Security chip (TPM)
      It belongs to a virtual machine.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## General mode, with a tweak for games

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
It doesn't meet the security requirements: 3 protections are off in this mode, so some games may refuse to start. 1 thing needs your attention: see below. Fix that, then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ A start option weakens the protection (K-6)
      Only TGOS asks for this.
      What to do: A start option was added to TGOS that weakens the protection. In Terminal, run `sudo rpm-ostree kargs --delete=mitigations=off`. Then restart.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It's not fully protected in General mode.
  ! Protected Gaming Mode
      It's off: this is General mode.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! The memory protection isn't in its strictest setting (IO-2)
      For a brief moment, a device could still reach memory that it already gave back.
      What to do: Restart into Protected Gaming Mode: it uses the strictest setting.
  ? Security fixes of the kernel (K-15)
      TGOS can't say whether this kernel has every published security fix. What to do: install TGOS updates when they come out.
```

## General mode, with an unsigned driver

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
It doesn't meet the security requirements: 3 protections are off in this mode, so some games may refuse to start. 1 thing needs your attention: see below. Fix that, then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ A driver without a valid signature was loaded (K-2)
      What to do: Find out which driver was loaded without a valid signature: think about what you installed lately that comes with its own driver. In Terminal, `grep -l E /sys/module/*/taint` names such a driver while it's loaded. Remove it, or the program that loads it. Then restart.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✘ Memory protection
      It's not fully protected in General mode.
  ! Protected Gaming Mode
      It's off: this is General mode.

Good to know
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! The memory protection isn't in its strictest setting (IO-2)
      For a brief moment, a device could still reach memory that it already gave back.
      What to do: Restart into Protected Gaming Mode: it uses the strictest setting.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
```

## A key was added to Secure Boot

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ A key was added to Secure Boot that TGOS doesn't know (SB-3)
      Its name: CN=My driver key.
      What to do: Remove the key that TGOS doesn't know, and only that one: without the keys of Fedora and Universal Blue, TGOS won't start with Secure Boot on. You, or a program such as a driver's installer, added it. In Terminal, `mokutil --export` saves all added keys as files, and `sudo mokutil --delete FILE` marks one for removal. If this PC's disk is encrypted, have its passphrase ready first: the next start may ask for it. The guide shows how to find the right file, and what to do on the blue screen: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#73-removing-an-extra-secure-boot-key-sb-3

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## The added keys cannot be read

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The keys that were added to Secure Boot couldn't be read (SB-3)
      What to do: Restart the PC normally. If this comes back, report it to TGOS. Include what `sudo tgos status --json` prints in Terminal. Don't delete a key because of this.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.
  Reporting it: Go to https://github.com/mattgrass2001-bit/tgos/issues and press "New issue". Write what happened and what it says here. You need a free GitHub account, and everyone can read what you write.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## SELinux was switched off by a start option

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ! The system's core (kernel)
      It's signed and locked against changes. There's a note about it on this page.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ SELinux isn't active (K-7)
      SELinux limits what each program can access, and someone switched it off. If a program gets taken over, it could do more harm.
      What to do: If the start option selinux=0 or enforcing=0 was added to TGOS, `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it. If not, write `SELINUX=enforcing` in the file /etc/selinux/config. Then restart. Files that were written while it was off may need new labels.
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! A start option was added to TGOS (K-6)
      The Advanced view names it and says what it does.
      What to do: If you don't need it, `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it. Then restart.
  ? Security fixes of the kernel (K-15)
      TGOS can't say whether this kernel has every published security fix. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## A start option with quotation marks

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
2 things need your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start has gaps (MB-2)
      What to do: A start option with quotation marks was added to TGOS, and Protected Gaming Mode doesn't allow those. In Terminal, run `sudo rpm-ostree kargs --delete='acpi_osi="!Windows 2020"'`. Then restart. If you needed the option to make something work on this PC, that won't work in Protected Gaming Mode anymore.
  ✘ A start option weakens the protection (K-6)
      Only TGOS asks for this.
      What to do: same step as above.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ? Security fixes of the kernel (K-15)
      TGOS can't say whether this kernel has every published security fix. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## An unsigned driver, and no security chip

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
2 things need your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ No working TPM 2.0 security chip was found (TPM-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Turn on the TPM 2.0 in the BIOS settings. It's also called Intel PTT or AMD fTPM.
  ✘ A driver without a valid signature was loaded (K-2)
      What to do: Find out which driver was loaded without a valid signature: think about what you installed lately that comes with its own driver. In Terminal, `grep -l E /sys/module/*/taint` names such a driver while it's loaded. Remove it, or the program that loads it. Then restart. TGOS can only check this once the security chip (TPM) works.
  ? 9 more checks have no proof yet
      That's because without the security chip (TPM) nothing can prove them. Fix that first, then check again. The Advanced view names them.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ? Secure Boot
      It couldn't be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ? Protected Gaming Mode
      TGOS can't tell whether it's on.
```

## The security chip gives no answer

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ No working TPM 2.0 security chip was found (TPM-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. The BIOS says this PC has a security chip (TPM), but it isn't answering. Shut the PC down completely, then start it again. If that doesn't help, make sure in the BIOS settings that the TPM 2.0 is on (it's also called Intel PTT or AMD fTPM), and install the newest BIOS. If the chip worked until the last TGOS update, go back to the version before it, on the Updates page. If the PC has no TPM 2.0 chip, General mode is the way to use TGOS on it.
  ? 10 more checks have no proof yet
      That's because without the security chip (TPM) nothing can prove them. Fix that first, then check again. The Advanced view names them.

How to do it
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ? Secure Boot
      It couldn't be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ? The system's core (kernel)
      It couldn't be checked: see above.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ! Protected Gaming Mode
      It's off: it can't start without the security chip (TPM).
```

## One check gave no answer

The Advanced view says: NOT MET.

```
✘ This PC couldn't be fully checked
1 thing needs your attention: see below. What isn't proven counts as not met. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ? Couldn't be checked: "The BPF security module is active" (K-5)
      In technical words: Measured (TPM-bound): lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe requests bpf. Active LSMs lockdown,bpf (reported by the running kernel) - the running kernel confirms the BPF LSM is active. A measured lsm= proves the request only: the kernel enables bpf only if it was built with CONFIG_BPF_LSM=y (lsm_order_parse() silently skips names that are not built in), and kernel build options are not measured (threat-model R14).
      What to do: Press "Check now". If that doesn't help, restart the PC.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ? The system's core (kernel)
      It couldn't be checked: see above.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## Warnings about the hardware

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ! The security chip has a weak key
      With enough computing power, someone could make software pass as this chip (ROCA), so an anti-cheat may refuse it. No update can fix a key that was made at the factory.
      What to do: Ask the maker of the PC or of the chip for a replacement.
  ! The security chip's firmware has a known flaw
      It can give away a secret key by how long it takes to answer (TPM-Fail).
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Get the TPM's firmware update from the PC's maker.
  ! This BIOS is missing a security fix
      The maker lists this kind of board: a device in the PC could read and change memory before the system starts. Riot's Vanguard may ask for the update before VALORANT starts.
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Install the newest BIOS from your PC or board maker's support page. Then turn on the setting that the Advanced view names.
  ! The PC's list of blocked boot programs is out of date
      Old boot programs with known flaws can still run here with Secure Boot on, and malware could use them.
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. On most PCs that also run Windows, Windows Update installs it. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Terminal. If that finds nothing, there's no such update for this PC yet. A newer BIOS can include it too.
  ! A newer key for Secure Boot updates is missing
      Without it, this PC may no longer get security updates for Secure Boot.
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. On many PCs that also run Windows, Windows Update installs it. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Terminal. If that finds nothing, there's no such update for this PC yet. A newer BIOS can include it too.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## Protection settings were lost

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ! Protected Gaming Mode
      It's on. But 2 protection settings are missing. There's a note about it on this page.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ! 2 protection settings are missing (PM-1)
      Protected Gaming Mode is on, but this start lacks: the lock on the memory of running programs (proc_mem.force_override=ptrace); the block on a driver that can change the processor's settings (module_blacklist=ryzen_smu).
      What to do: The normal start of TGOS has lost a protection setting, and a restart alone doesn't bring it back. In Terminal, run `ujust tgos-restore-parameters`. Then restart.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## A second list of blocked drivers

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ! The system's core (kernel)
      It's signed and locked against changes. There's a note about it on this page.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Two start options block drivers, and only the last one counts (K-6)
      So the kernel (the core of the system) doesn't block: nouveau.
      What to do: In Terminal, run `sudo rpm-ostree kargs --append=module_blacklist=ryzen_smu,nouveau`. Then restart.
  ? Security fixes of the kernel (K-15)
      TGOS can't say whether this kernel has every published security fix. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## A second list of blocked drivers, which TGOS keeps blocked

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ! The system's core (kernel)
      It's signed and locked against changes. There's a note about it on this page.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Two start options block drivers (K-6)
      The kernel (the core of the system) reads only the last one, so TGOS blocks these itself: nouveau. You don't need to do anything about them.
  ? Security fixes of the kernel (K-15)
      TGOS can't say whether this kernel has every published security fix. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## The record doesn't match the security chip

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start is missing, or doesn't match the security chip (MB-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, there's a fault in the PC's own firmware: install the newest BIOS. On an AMD PC that offers both, choose "AMD fTPM" and not "Pluton" in the BIOS settings.
  ? 12 more checks have no proof yet
      That's because without the record of the start nothing can prove them. Fix that first, then check again. The Advanced view names them.

How to do it
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ? Secure Boot
      It couldn't be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ? The system's core (kernel)
      It couldn't be checked: see above.
  ? Memory protection
      It couldn't be checked: see above.
  ? Protected Gaming Mode
      TGOS can't tell whether it's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS couldn't compare the loaded kernel modules with its own list.
  ? 7 other checks have no proof either
      That's because of the same record of the start. The Advanced view names them.
```

## General mode, and the record does not match

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
It doesn't meet the security requirements: 3 protections are off in this mode, so some games may refuse to start. 1 thing needs your attention: see below. Fix that, then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start is missing, or doesn't match the security chip (MB-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, there's a fault in the PC's own firmware: install the newest BIOS. On an AMD PC that offers both, choose "AMD fTPM" and not "Pluton" in the BIOS settings.
  ? 9 more checks have no proof yet
      That's because without the record of the start nothing can prove them. Fix that first, then check again. The Advanced view names them.

How to do it
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ? Secure Boot
      It couldn't be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✘ The system's core (kernel)
      It's not fully protected in General mode.
  ✘ Memory protection
      It's not fully protected in General mode.
  ! Protected Gaming Mode
      It's off: this is General mode.

Good to know
  ? 9 other checks have no proof either
      That's because of the same record of the start. The Advanced view names them.
```

## The record was changed after the start

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start has gaps (MB-2)
      What to do: Restart the PC normally. If this comes back, a program may have changed the record after the start. Report it to TGOS. Include what `sudo tgos status --json` prints in Terminal.
  ? 11 more checks have no proof yet
      That's because the record of the start has gaps, so it proves nothing. Fix that first, then check again. The Advanced view names them.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.
  Reporting it: Go to https://github.com/mattgrass2001-bit/tgos/issues and press "New issue". Write what happened and what it says here. You need a free GitHub account, and everyone can read what you write.

What was checked
  ? Secure Boot
      It couldn't be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ? The system's core (kernel)
      It couldn't be checked: see above.
  ? Memory protection
      It couldn't be checked: see above.
  ? Protected Gaming Mode
      TGOS can't tell whether it's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ? Kernel modules (drivers) come from this TGOS version (K-12)
      TGOS couldn't compare the loaded kernel modules with its own list.
  ? 7 other checks have no proof either
      That's because of the same record of the start. The Advanced view names them.
```

## General mode, and the record was changed

The Advanced view says: NOT MET.

```
✘ This PC is in General mode
It doesn't meet the security requirements: 3 protections are off in this mode, so some games may refuse to start. 1 thing needs your attention: see below. Fix that, then restart into Protected Gaming Mode to play them.
[Restart into Protected Gaming Mode...]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start has gaps (MB-2)
      What to do: Restart the PC normally. If this comes back, a program may have changed the record after the start. Report it to TGOS. Include what `sudo tgos status --json` prints in Terminal.
  ? 7 more checks have no proof yet
      That's because the record of the start has gaps, so it proves nothing. Fix that first, then check again. The Advanced view names them.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.
  Reporting it: Go to https://github.com/mattgrass2001-bit/tgos/issues and press "New issue". Write what happened and what it says here. You need a free GitHub account, and everyone can read what you write.

What was checked
  ? Secure Boot
      It couldn't be checked: see above.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✘ The system's core (kernel)
      It's not fully protected in General mode.
  ✘ Memory protection
      It's not fully protected in General mode.
  ! Protected Gaming Mode
      It's off: this is General mode.

Good to know
  ? 9 other checks have no proof either
      That's because of the same record of the start. The Advanced view names them.
```

## The record was not sealed

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The record of the PC's start has gaps (MB-2)
      What to do: Restart the PC normally. If this comes back, TGOS can't seal the record when the system starts. A start option that was added can be the reason: `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it, with the option in place of NAME. Then restart. If that doesn't help, report it to TGOS. Include what `sudo tgos status --json` prints in Terminal.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.
  Reporting it: Go to https://github.com/mattgrass2001-bit/tgos/issues and press "New issue". Write what happened and what it says here. You need a free GitHub account, and everyone can read what you write.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✘ Security chip (TPM)
      It needs your attention: see above.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## The firmware shows Secure Boot as on and checks nothing

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ The system's kernel wasn't checked with a well-known key (K-1)
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Start TGOS through its own boot menu, with Secure Boot on. The PC's firmware has to enforce it. If you already do that, the firmware may say that Secure Boot is on without checking anything, like some MSI boards do. On an MSI board, choose "Image Execution Policy: Deny Execute" or "Secure Boot Preset: Maximum Security" in the BIOS settings, whichever it has.

How to do it
  The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

What was checked
  ✔ Secure Boot
      It's on.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✘ The system's core (kernel)
      It needs your attention: see above.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## Several keys were added to Secure Boot

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ Keys were added to Secure Boot that TGOS doesn't know (SB-3)
      Their names: CN=My driver key; CN=Another key.
      What to do: Remove the keys that are named here, and only those: without the keys of Fedora and Universal Blue, TGOS won't start with Secure Boot on. You, or a program such as a driver's installer, added them. In Terminal, `mokutil --export` saves all added keys as files, and `sudo mokutil --delete FILE` marks one for removal. If this PC's disk is encrypted, have its passphrase ready first: the next start may ask for it. The guide shows how to find the right files, and what to do on the blue screen: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#73-removing-an-extra-secure-boot-key-sb-3

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## More keys were added than TGOS reads

The Advanced view says: NOT MET.

```
✘ This PC doesn't meet the security requirements
1 thing needs your attention: see below. Until that's fixed, games that check this may refuse to start.
[Check now]
Last checked 20 s ago.

What needs your attention
  ✘ TGOS couldn't judge the keys that were added to Secure Boot (SB-3)
      In technical words: 4097 entries in MokListRT (bound to PCR 14): more than the 4096 that TGOS reads. Its entries cannot be judged, so they are not shown to be well-known.
      What to do: Remove added keys that you don't need, but never those of Fedora and Universal Blue: without the keys of Fedora and Universal Blue, TGOS won't start with Secure Boot on. You, or a program such as a driver's installer, added them. In Terminal, `mokutil --export` saves all added keys as files, and `sudo mokutil --delete FILE` marks one for removal. If this PC's disk is encrypted, have its passphrase ready first: the next start may ask for it. The guide shows how to find the right files, and what to do on the blue screen: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#73-removing-an-extra-secure-boot-key-sb-3

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✘ Secure Boot
      It needs your attention: see above.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## An old result

The Advanced view says: MET (when last measured).

```
! This PC met the security requirements when it was last checked
The last security check is old. Things may have changed since then. Check now to see where it stands.
[Check now]
Last checked 66 min ago.

What was checked
  ! Secure Boot
      At the last check: It's on, and this PC booted using only properly signed software.
  ! Security chip (TPM)
      At the last check: It's working, and it recorded how this PC started.
  ! The system's core (kernel)
      At the last check: It's signed and locked against changes.
  ! Memory protection
      At the last check: It's on, so devices can't freely read the PC's memory.
  ! Protected Gaming Mode
      At the last check: It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## Not checked yet

The Advanced view says: NO DATA.

```
? This PC hasn't been checked yet
Press "Check now". It takes a few seconds.
[Check now]
```

## The lists of Secure Boot are old

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher.
Last checked 20 s ago.

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ! The PC's list of blocked boot programs is out of date
      Old boot programs with known flaws can still run here with Secure Boot on, and malware could use them.
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. On most PCs that also run Windows, Windows Update installs it. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Terminal. If that finds nothing, there's no such update for this PC yet. A newer BIOS can include it too.
  ! A newer key for Secure Boot updates is missing
      Without it, this PC may no longer get security updates for Secure Boot.
      What to do: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. On many PCs that also run Windows, Windows Update installs it. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Terminal. If that finds nothing, there's no such update for this PC yet. A newer BIOS can include it too.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## An administrator's account has no password

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher. 1 thing needs your attention: see below.
Last checked 20 s ago.

What needs your attention
  ! An administrator account on this PC has no password
      Anyone at this PC, and any program, can change the whole system.
      What to do: Log in to that account, open Terminal, run `passwd` and choose a password. Then press "Check now".

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```

## The account root has no password

The Advanced view says: MET.

```
✔ This PC meets the security requirements
It passed all 15 security checks that count. Whether a game lets you play is still up to its publisher. 1 thing needs your attention: see below.
Last checked 20 s ago.

What needs your attention
  ! The account root on this PC has no password
      Anyone at this PC, and any program, can change the whole system.
      What to do: Open Terminal and run `sudo passwd -l root`. That locks the account, as TGOS comes; nothing needs it. Then press "Check now".

How to do it
  The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

What was checked
  ✔ Secure Boot
      It's on, and this PC booted using only properly signed software.
  ✔ Security chip (TPM)
      It's working, and it recorded how this PC started.
  ✔ The system's core (kernel)
      It's signed and locked against changes.
  ✔ Memory protection
      It's on, so devices can't freely read the PC's memory.
  ✔ Protected Gaming Mode
      It's on.

Good to know
  ✘ Proof of which system files were started (K-11)
      TGOS couldn't prove from the PC's security chip (TPM) which system files were started.
  ! Security fixes of the boot loader (SB-5)
      The boot loader (GRUB) is missing published security fixes. Someone who already controls this PC, or can get at its disk, could use it to start tampered software without these checks noticing. As of January 22, 2027, a PC that starts with it won't meet the security requirements. What to do: restart the PC twice, and install any TGOS update that's waiting. If this note is still here after that, the Advanced view's details say what to check next.
  ! Security fixes of the kernel (K-15)
      This PC is missing security fixes for the kernel (the core of the system), and that matters: a harmful program could use one of the flaws they fix. The first of these fixes came out on November 30, 2026. What to do: install TGOS updates when they come out.
  ? 3 more checks gave no answer
      There's nothing for you to do. The Advanced view names them.
```
