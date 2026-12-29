# What the simple view says for every advice and note

The policy engine's own words, and the plain words that the dashboard's simple view shows for them. `tests/test_dashboard_simple.py` compares this file with the code. After a change, write it again (the command is in the test's docstring) and read each changed pair: does the plain text still say what to do, in the right order, with every warning?

## Advice

**lockdown**

- Engine: Restart into Protected Gaming Mode, the default start of TGOS (adds lockdown=integrity), or add lockdown=integrity to the kernel command line.
- Simple: Restart into Protected Gaming Mode, the normal start of TGOS.

**kexec**

- Engine: Restart into Protected Gaming Mode, the default start of TGOS (adds sysctl.kernel.kexec_load_disabled=1).
- Simple: Restart into Protected Gaming Mode, the normal start of TGOS.

**iommu_restart**

- Engine: Restart into Protected Gaming Mode, the default start of TGOS (adds intel_iommu=on iommu.passthrough=0 iommu.strict=1).
- Simple: Restart into Protected Gaming Mode, the normal start of TGOS.

**iommu**

- Engine: Enable VT-d / AMD-Vi (IOMMU) in firmware setup and restart into Protected Gaming Mode, the default start of TGOS (adds intel_iommu=on iommu.passthrough=0 iommu.strict=1).
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart into Protected Gaming Mode, the normal start of TGOS.

**iommu_fw**

- Engine: Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Turn on the memory protection in the BIOS settings: it's called VT-d, AMD-Vi or IOMMU. Then restart.

**fw_dma**

- Engine: The firmware reports its DMA protection disabled or lowered on this boot: enable 'Kernel DMA Protection' / 'Pre-boot DMA Protection' (and VT-d / AMD-Vi) in firmware setup. The kernel parameters are not the cause.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. The PC's firmware says that its own memory protection is off. Turn on "Kernel DMA Protection" or "Pre-boot DMA Protection" in the BIOS settings, and VT-d or AMD-Vi.

**no_cmdline**

- Engine: The measured kernel command line is not available, so this cannot be judged here: solve MB-1 and MB-2 first.
- Simple: TGOS can only check this once the problem with the record of the PC's start is fixed.

**sha256_bank**

- Engine: The TPM works, but the firmware's measurement log has no SHA-256 values. Enable the SHA-256 PCR bank in firmware setup (under TPM, Security Device or Trusted Computing) or update the firmware. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. The security chip works, but the PC's firmware doesn't record the start in the form that's needed. Turn on the "SHA-256 PCR bank" in the BIOS settings (under TPM, Security Device or Trusted Computing), or install the newest BIOS.

**key_proof_missing**

- Engine: Update TGOS on the PC being checked to version 0.9 or newer: only then does it send the proof that this verifier asks for. No firmware setting is needed.
- Simple: Update TGOS to version 0.9 or newer on the PC that's being checked. You don't need to change anything else.

**key_proof_failed**

- Engine: Check this PC again. If it fails again, update TGOS and install the newest BIOS from the maker of the board or PC. If it still fails, report the TPM model and the detail to the verifier's operator. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Check this PC again. If it fails again, update TGOS, and install the newest BIOS from the maker of the board or PC. If it still fails, tell the people who run the check the name of the security chip and what's written here.

**no_log**

- Engine: The system has no measurement log of this start (without root it cannot be read: run tgos status with sudo). If this kernel was started by kexec, a fast restart that leaves the firmware out, restart the PC fully. Otherwise the firmware hands over no log: check that the TPM is enabled in firmware setup and that the PC starts in UEFI mode, not CSM or legacy, then update the firmware.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Shut the PC down completely and start it again. If that doesn't help, make sure in the BIOS settings that the TPM is on and that the PC starts in UEFI mode, not CSM or Legacy. Then install the newest BIOS.

**log_mismatch**

- Engine: Restart once, without using the firmware's setup or boot menu. If the same PCR differs after every restart, the log of this PC's own firmware is incomplete, which is a firmware bug: update the firmware, and on an AMD PC that offers both choose the AMD fTPM instead of Pluton. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, there's a fault in the PC's own firmware: install the newest BIOS. On an AMD PC that offers both, choose "AMD fTPM" and not "Pluton" in the BIOS settings.

**log_gap**

- Engine: Restart once, without using the firmware's setup or boot menu. If the same PCR differs after every restart, this PC's firmware most likely leaves measurements out of the log it hands to the system. Update the firmware, and on an AMD PC that offers both choose the AMD fTPM instead of Pluton in firmware setup; report it to the PC's maker. MB-1 cannot pass while the log does not replay, because Epic's requirement asks for a log that replays against the TPM (D-107).
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, the PC's own firmware most likely leaves something out of the record. Install the newest BIOS. On an AMD PC that offers both, choose "AMD fTPM" and not "Pluton" in the BIOS settings. Report it to the PC's maker.

**pcrs_unreadable**

- Engine: The TPM's SHA-256 PCR values cannot be read: check in firmware setup that the TPM is enabled and that its SHA-256 PCR bank is active, then restart. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Make sure in the BIOS settings that the TPM is on, and its "SHA-256 PCR bank" too. Then restart.

**unsigned_module**

- Engine: A kernel module without a valid signature was loaded since this start. Remove the driver or program that loads it, then restart.
- Simple: Find out which driver was loaded without a valid signature: think about what you installed lately that comes with its own driver. In Terminal, `grep -l E /sys/module/*/taint` names such a driver while it's loaded. Remove it, or the program that loads it. Then restart.

**secureboot**

- Engine: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS starts with Secure Boot on only if the key of its kernel is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen. Until Secure Boot is on, Protected Gaming Mode does not load some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. In Terminal, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS won't start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys. Until it's on, Protected Gaming Mode doesn't load some drivers, such as NVIDIA's and the Xbox wireless adapter's. General mode does.

**bios_start**

- Engine: This PC started the old BIOS way (CSM, also called Legacy). Secure Boot needs a start by UEFI, and a TGOS that was installed the old way cannot start by UEFI: it has to be installed again. First save your files on another disk, those of Windows too. If a Windows on this PC was installed the old way as well, leave CSM on for now: that Windows does not start without it. On a disk of its own, convert it with Microsoft's mbr2gpt: https://learn.microsoft.com/windows/deployment/mbr-to-gpt. On the same disk as TGOS, mbr2gpt refuses: change nothing, and ask the TGOS project for help first. If there is no such Windows, or once it is converted, turn CSM off in firmware setup, start the PC from the TGOS stick through the entry with UEFI in its name, and install TGOS again.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. This PC started the old way, which the BIOS settings call CSM or Legacy. Secure Boot needs the new way, UEFI, and a TGOS that was installed the old way can't start with it. So TGOS has to be installed again. First save your files on another disk, those of Windows too. If a Windows on this PC was installed the old way as well, leave CSM on for now: that Windows doesn't start without it. If it has a disk of its own, convert it with Microsoft's tool mbr2gpt. Microsoft shows how: https://learn.microsoft.com/windows/deployment/mbr-to-gpt. If it's on the same disk as TGOS, the tool refuses: change nothing, and ask for help first at https://github.com/mattgrass2001-bit/tgos/issues. If there's no such Windows, or once it's converted, turn off CSM in the BIOS settings, start the PC from your TGOS stick and choose its entry with UEFI in its name. The guide shows how to install: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#2-install-from-the-iso

**bios_start_too**

- Engine: This PC started the old BIOS way (CSM, also called Legacy): see SB-1.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. This PC started the old way, which the BIOS settings call CSM or Legacy. Secure Boot needs the new way, UEFI, and a TGOS that was installed the old way can't start with it. So TGOS has to be installed again. First save your files on another disk, those of Windows too. If a Windows on this PC was installed the old way as well, leave CSM on for now: that Windows doesn't start without it. If it has a disk of its own, convert it with Microsoft's tool mbr2gpt. Microsoft shows how: https://learn.microsoft.com/windows/deployment/mbr-to-gpt. If it's on the same disk as TGOS, the tool refuses: change nothing, and ask for help first at https://github.com/mattgrass2001-bit/tgos/issues. If there's no such Windows, or once it's converted, turn off CSM in the BIOS settings, start the PC from your TGOS stick and choose its entry with UEFI in its name. The guide shows how to install: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#2-install-from-the-iso

**pk_test_key**

- Engine: The firmware's platform key is a test key (PKfail). The private key of such test keys has been published, so anyone with administrator rights on any system on this PC could enroll new Secure Boot keys with it. Install the board maker's firmware update that replaces the platform key (fwupd may offer one), or ask the maker for one. The verdict does not count this warning: a boot component verified by a key enrolled that way fails SB-2 and K-1. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. The main key of this PC's Secure Boot is a test key that's publicly known. With it, someone who has administrator rights on this PC could add Secure Boot keys of their own. Install the newest BIOS from the board's maker, or ask the maker for one that replaces this key. Until then the result stays the same: TGOS would notice a start with a key like that.

**tpm**

- Engine: Enable the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) in firmware setup.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Turn on the TPM 2.0 in the BIOS settings. It's also called Intel PTT or AMD fTPM.

**tpm_silent**

- Engine: The firmware names a TPM 2.0 that gives no answer. Shut the PC down completely and start it again. If that does not help, check in firmware setup that the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) is enabled, and install the newest firmware of the board or PC. If the TPM worked before the last update of TGOS, go back to the version before it (on the dashboard's page Updates). If the PC has no TPM 2.0 chip, General mode is the way to use TGOS on it.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. The BIOS says this PC has a security chip (TPM), but it isn't answering. Shut the PC down completely, then start it again. If that doesn't help, make sure in the BIOS settings that the TPM 2.0 is on (it's also called Intel PTT or AMD fTPM), and install the newest BIOS. If the chip worked until the last TGOS update, go back to the version before it, on the Updates page. If the PC has no TPM 2.0 chip, General mode is the way to use TGOS on it.

**sbat**

- Engine: Apply shim/SBAT updates (fwupd / distro updates). With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Install TGOS updates, and run `fwupdmgr update` in Terminal.

**no_mark_general**

- Engine: Restart into Protected Gaming Mode, the default start of TGOS.
- Simple: Restart into Protected Gaming Mode, the normal start of TGOS.

**no_mark**

- Engine: Restart into Protected Gaming Mode, the default start of TGOS. If this was the default start of TGOS, its boot entry has lost the protected parameters: run ujust tgos-restore-parameters, then restart. On another system this verifier has no list to compare with, so it cannot say that the start is known.
- Simple: Restart the PC normally. If this comes back, the normal start of TGOS has lost a protection setting: in Terminal, run `ujust tgos-restore-parameters`. Then restart.

**files_withdrawn**

- Engine: This version of TGOS was withdrawn. Install the TGOS update and restart. If this PC went back to this version from a newer one, `ujust tgos-updates status` names the command that loads the newer one again.
- Simple: Install TGOS updates, then restart. If you went back to this version from a newer one, `ujust tgos-updates status` in Terminal shows the command that loads the newer one again.

**files_unreadable**

- Engine: The start files were not compared: the list of published versions (data/reference/boot-files.json) is missing or has a part that cannot be read. Install the TGOS update and restart. If this stays, the damaged list is the previous version's, and the update after that one replaces it, or a pinned version's: `ostree admin status` shows that one, and with `sudo ostree admin pin --unpin NUMBER` the next update removes it.
- Simple: This says nothing about the files on this PC: the list of TGOS versions that they're compared with is damaged. Install TGOS updates, then restart. If this comes back, the next update after that one replaces the damaged list. If you pinned an older version, the damaged list can be that one's.

**files_not_reached**

- Engine: The start files were not compared, because the way this PC started is not the one that TGOS accepts: MB-2 and K-1 say what stood in the way and what to do. This says nothing about the start files themselves.
- Simple: This says nothing about the start files themselves. What to do stands at the other failed checks: once they pass, TGOS compares the files.

**verifier_files_unreadable**

- Engine: The start files were not compared: the verifier's list of published versions (data/reference/boot-files.json) is missing or has a part that cannot be read. Whoever runs the verifier has to put a whole copy from the TGOS package there. Check again after that.
- Simple: This says nothing about the files on this PC: the service's list of TGOS versions is damaged. Whoever runs the service has to replace it. Check again later.

**verifier_files_part_unreadable**

- Engine: The verifier's list of published versions (data/reference/boot-files.json) has a part that cannot be read, and it may be the one for this start. Whoever runs the verifier has to put a whole copy from the TGOS package there first. If this stays after that, the PC's own files are the reason:
- Simple: The service's list of TGOS versions is damaged in one place. Whoever runs the service has to replace it. If this comes back after that:

**files_part_unreadable**

- Engine: The list of published versions (data/reference/boot-files.json) has a part that cannot be read, and it may be the one for this start. Install the TGOS update and restart. If this stays, the PC's own files are the reason:
- Simple: The list of TGOS versions that this check compares with is damaged in one place. Install TGOS updates, then restart. If this comes back:

**files_not_listed**

- Engine: A verifier whose list is older than the PC's release has to update its TGOS package (data/reference/boot-files.json) first. If its list names the release that the PC runs, the PC's own files are the reason:
- Simple: The service that checked this PC doesn't know these start files. If your TGOS version is new, it may not know that version yet: have the PC checked again later. If it does know your version:

**grub_not_listed**

- Engine: A verifier whose list is older than the PC's release has to update its TGOS package (data/reference/grub-allowlist.json) first. If its list names the GRUB of the release that the PC runs, the PC is the reason:
- Simple: The service that checked this PC doesn't know this boot program. If your TGOS version is new, it may not know that version yet: have the PC checked again later. If it does know your version:

**shim_not_listed**

- Engine: A verifier whose list is older than the PC's release has to update its TGOS package (data/reference/shim-allowlist.json) and start the verifier again first. If its list names the shim of the release that the PC runs, the PC is the reason:
- Simple: The service that checked this PC doesn't know this boot program. If your TGOS version is new, it may not know that version yet: have the PC checked again later. If it does know your version:

**shim_newer**

- Engine: After a return to an older version the EFI partition can hold a newer shim that the older version's list (data/reference/shim-allowlist.json) does not name: boot the newest deployment, or update TGOS. If this PC did not go back, `sudo bootupctl status` shows which build is there, and `sudo bootupctl update` copies the running version's shim and GRUB to it. If this stays after that:
- Simple: This can happen after you go back to an older version. Start the newest installed version again, or install TGOS's updates. If you didn't go back: in Terminal, `sudo bootupctl update` puts this version's boot program where the PC starts from, and `sudo bootupctl status` shows which one is there. Then restart. If this comes back after that:

**no_record**

- Engine: Update TGOS to the newest version, restart into Protected Gaming Mode and attest again: the start of version 0.1.9 and later writes this state into the TPM's record. If this stays, report it to TGOS.
- Simple: Install TGOS updates and restart normally. Then have the PC checked again. If that doesn't help, report it to TGOS.

**no_import_word**

- Engine: The default boot entry has lost systemd.import_credentials=no: run ujust tgos-restore-parameters, restart into Protected Gaming Mode and attest again.
- Simple: The normal start of TGOS has lost a protection setting, and a restart alone doesn't bring it back. In Terminal, run `ujust tgos-restore-parameters`. Then restart.

**old_grub**

- Engine: Make sure the EFI partition holds that GRUB: `sudo bootupctl status` shows the build there, and `sudo bootupctl update` copies the running version's GRUB to it. On another distribution, install its GRUB update and update the EFI partition's copy the same way.
- Simple: In Terminal, `sudo bootupctl update` puts the newer boot program where the PC starts from, and `sudo bootupctl status` shows which one is there. Then restart.

**a sentence of one check**

- Engine: This PC's firmware db (as the TPM measured it) lacks Microsoft UEFI CA 2023. While Secure Boot is on, bootupd 0.3.2 then refuses `bootupctl update`, because a new shim that only that certificate signed would not start here, and it writes no new GRUB either (KI-260). From TGOS 0.1.9 on (D-217), bootloader-update.service still updates GRUB at the next start when every other boot file stays the same; on older versions and on other systems nothing updates it here until db holds the certificate. Windows Update adds it on many PCs that also run Windows, a firmware update from the PC's maker may add it, and fwupd can install Microsoft's signed update of db (`fwupdmgr refresh`, then `fwupdmgr update`) where it offers one. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. If that changes nothing: this PC's firmware lacks a newer Secure Boot certificate, and the new boot program may need it. On many PCs that also run Windows, Windows Update installs it. In TGOS, `fwupdmgr refresh` and then `fwupdmgr update` in Terminal can install it, and a newer BIOS can include it.

**mok**

- Engine: Remove Machine Owner Keys that are not on the well-known list (mokutil --export writes the enrolled keys as files; sudo mokutil --delete FILE, restart, confirm on the blue screen), or move personal keys to the firmware db. If this PC's disk is encrypted, have its passphrase ready first.
- Simple: Remove the key that TGOS doesn't know, and only that one: without the keys of Fedora and Universal Blue, TGOS won't start with Secure Boot on. You, or a program such as a driver's installer, added it. In Terminal, `mokutil --export` saves all added keys as files, and `sudo mokutil --delete FILE` marks one for removal. If this PC's disk is encrypted, have its passphrase ready first: the next start may ask for it. The guide shows how to find the right file, and what to do on the blue screen: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#73-removing-an-extra-secure-boot-key-sb-3

**mok_unread**

- Engine: The list of the enrolled Machine Owner Keys could not be read or checked, so nothing shows that all of them are well-known. Delete no key because of this. Restart once in the normal way; if this comes back, report it to TGOS with the output of sudo tgos status --json.
- Simple: Restart the PC normally. If this comes back, report it to TGOS. Include what `sudo tgos status --json` prints in Terminal. Don't delete a key because of this.

**a sentence of one check**

- Engine: TGOS keeps these drivers blocked through modprobe, so nothing needs to be done about them.
- Simple: 

**a sentence of one check**

- Engine: No list of blocked drivers stops a driver that is part of the kernel itself, so nothing can be done about that with this parameter.
- Simple: 

**a sentence of one check**

- Engine: TGOS keeps the other ones blocked through modprobe, so nothing needs to be done about them.
- Simple: 

**a sentence of one check**

- Engine: Remove the other listed parameters from the default (Protected Gaming Mode) boot entry with sudo rpm-ostree kargs --delete=<parameter>, then reboot.
- Simple: Another start option was added too, and the Advanced view names it. If you don't need it, `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it. Then restart.

**bpf**

- Engine: Use a kernel built with CONFIG_BPF_LSM=y and include 'bpf' in CONFIG_LSM or lsm=.
- Simple: Use TGOS's own kernel. If you added the start option lsm= yourself, remove it.

**measured**

- Engine: Boot through the distribution's Microsoft-signed shim and an allowlisted GRUB build, with TPM measurements enabled (TGOS accepts only shim -> GRUB -> kernel); the detail says what failed.
- Simple: Start TGOS normally, without a boot menu or boot program of your own. If that doesn't help, run `sudo bootupctl update` in Terminal, then restart.

**tamper**

- Engine: Reboot cleanly into the intended entry; extra PCR extensions after boot are treated as tampering.
- Simple: Restart the PC normally. If this comes back, a program may have changed the record after the start. Report it to TGOS. Include what `sudo tgos status --json` prints in Terminal.

**tamper, no seal**

- Engine: Reboot cleanly into the intended entry; extra PCR extensions after boot are treated as tampering. The kernel must run IMA with the TPM (its first measurement, boot_aggregate, seals PCRs 0-9).
- Simple: Restart the PC normally. If this comes back, TGOS can't seal the record when the system starts. A start option that was added can be the reason: `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it, with the option in place of NAME. Then restart. If that doesn't help, report it to TGOS. Include what `sudo tgos status --json` prints in Terminal.

**STATE_NOT_IN_EFFECT**

- Engine: The measured command line asks for this state, and the kernel did not have it when TGOS's initrd looked. No setting of yours does that: restart, and report it to TGOS if it stays.
- Simple: Restart the PC normally. It's nothing you changed. If this comes back, report it to TGOS.

**BITLOCKER_NOTE**

- Engine: With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too.

**_R_ACTION_ON_PATH**

- Engine: An application on the boot path returned to the firmware and the firmware started another boot option. Reboot; if it repeats, restore the boot loader (`sudo bootupctl update`) and check the firmware boot order.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Restart. If this comes back, run `sudo bootupctl update` in Terminal, and make sure in the BIOS settings that TGOS comes first in the boot order.

**_R_BOOT_ATTEMPT**

- Engine: Reboot cleanly into a TGOS boot menu entry. A firmware boot-attempt marker after the first boot application means that an application returned to the firmware and another boot option ran, or that PCR 4 was extended after boot (treated as tampering). If it repeats, restore the boot loader (`sudo bootupctl update`) and check the firmware boot order.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Restart. If this comes back, run `sudo bootupctl update` in Terminal, and make sure in the BIOS settings that TGOS comes first in the boot order.

**_R_AFTER_KERNEL**

- Engine: Reboot cleanly into a TGOS boot menu entry. PCR 4 measurements after the kernel's are post-boot extensions (treated as tampering) or a second boot attempt; if this repeats on a clean boot, find the software that extends PCR 4 after boot.
- Simple: Restart the PC normally. If this comes back, a program may have changed the record after the start. Report it to TGOS. Include what `sudo tgos status --json` prints in Terminal.

**_R_ANOMALY**

- Engine: Reboot cleanly into a TGOS boot menu entry. The event log shows measurements that the boot components never make in that place (extended after boot, relabeled, duplicated or out of order); a boot whose log shows them is treated as tampering. If it repeats on a clean boot, report the event log (`sudo tgos status --json`) as a TGOS issue.
- Simple: Restart the PC normally. If this comes back, report it to TGOS. Include what `sudo tgos status --json` prints in Terminal.

**_R_MOK_MISSING**

- Engine: shim's PCR 14 measurements of MokList/MokListX are missing although shim started GRUB: the event log is incomplete or was altered (shim stops a Secure Boot boot when it cannot measure them). Reboot cleanly into TGOS; if it repeats, report the event log.
- Simple: Restart the PC normally. If this comes back, report it to TGOS.

**_R_PCR9**

- Engine: The PCR 9 log does not match a GRUB boot of the measured kernel. Reboot cleanly through TGOS's GRUB menu; if it repeats, the event log does not belong to this boot.
- Simple: Restart the PC normally. If this comes back, report it to TGOS.

**_R_DEBUG_MODE**

- Engine: Turn the firmware's debugger / debug mode off in firmware setup: Secure Boot guarantees do not hold while it is on.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Turn off the debug mode in the BIOS settings. While it's on, Secure Boot protects nothing.

**_R_PATH**

- Engine: Boot a TGOS boot menu entry: GRUB must load the kernel itself (shim verifies it) and nothing else may be started on the way. If the ESP's boot files are damaged, `sudo bootupctl update` restores them.
- Simple: Start TGOS normally, without a boot menu or boot program of your own. If that doesn't help, run `sudo bootupctl update` in Terminal, then restart.

**_R_DIRECT**

- Engine: Boot TGOS through its boot menu (shim -> GRUB -> kernel). A kernel or UKI that shim starts directly from a firmware boot entry with load options (GRUB skipped) is not accepted: make the firmware's TGOS boot entry start \EFI\fedora\shimx64.efi without load options (`sudo bootupctl update` restores TGOS's entry).
- Simple: Start TGOS normally, without a boot menu or boot program of your own. If that doesn't help, run `sudo bootupctl update` in Terminal, then restart.

**_R_NO_LIST**

- Engine: A list of accepted boot programs (data/reference/shim-allowlist.json or grub-allowlist.json) is missing or empty where this check was made. Without it no PC passes, and that says nothing about this one. At a verifier, whoever runs it has to put a whole copy from the TGOS package there and start the verifier again. If this PC checked itself, install the TGOS update and restart.
- Simple: This says nothing about this PC: the list of accepted boot programs is missing where it was checked. Install TGOS updates, then restart. If a service checked this PC, whoever runs the service has to put the list back.

**_R_NOT_GRUB**

- Engine: Boot TGOS through its GRUB boot menu entries: GRUB must load the kernel with one 'linux' command, paired with its kernel command line in PCR 8; a kernel started any other way is not accepted.
- Simple: Start TGOS through its own boot menu.

**_R_GRUB_UNLISTED**

- Engine: The ESP holds a GRUB build (its Authenticode SHA-256 is named in the detail) that this appraiser's GRUB allowlist does not list. bootupd updates the ESP's GRUB but never downgrades it, so after a rollback (bootc rollback, an older entry in the boot menu, greenboot's fallback) the ESP keeps the newer GRUB, which the older deployment's allowlist does not know. Local status (TGOS 0.1.2 and later) also accepts the builds listed by every installed TGOS deployment and by /etc/tgos/grub-allowlist.d/*.json: boot the newest deployment or update TGOS so that a deployment that lists the build is installed. A remote verifier needs the build in its data/reference/grub-allowlist.json. Only ever list a build that tools/refvalues.py add-grub verified from the signed grub2-efi package.
- Simple: This can happen after you go back to an older version. Start the newest installed version again, or install TGOS's updates.

**_R_MOKMANAGER**

- Engine: shim ran MokManager on this boot because a MOK request was pending (mokutil --import, --delete, --password, --disable-validation and similar), and TGOS does not list that MokManager build. Reboot once: MokManager deletes the request variables when it runs, so the next boot goes from shim straight to GRUB. If it appears on every boot, something re-creates the request: check `mokutil --list-new` and `mokutil --list-delete`, and withdraw it with `sudo mokutil --revoke-import` / `sudo mokutil --revoke-delete`.
- Simple: Restart once. If this comes back at every start, there's still a request waiting to change the Secure Boot keys. In Terminal, `sudo mokutil --revoke-import` and `sudo mokutil --revoke-delete` cancel it.

**_R_PRESHIM**

- Engine: Boot TGOS directly: start it from its own firmware boot entry (first in the boot order), not through firmware setup or the one-time boot menu - if you used one, reboot once without it. If this happens on every boot, a boot option earlier in the boot order runs and returns to the firmware (for example removable media or a network boot loader): remove it or move TGOS before it. If the detail shows a path Fv(...)/FvFile(...) on every boot, the program comes from this PC's own firmware, for example the Absolute/Computrace agent of business laptops: look for it in firmware setup under Security and disable it; if that is not possible, this PC cannot meet the requirement. What ran before shim cannot be identified from PCR 4, so such a boot is not accepted.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. Restart once, without opening the BIOS settings or a boot menu. If this comes back at every start, another program starts before TGOS, for example from a USB stick or the network. Remove it, or put TGOS first in the boot order. On some business laptops the PC's own firmware starts one (Absolute or Computrace): turn it off in the BIOS settings, under Security. If you can't, this PC can't meet the requirements.

**_R_REVOKED**

- Engine: A program or driver that Microsoft revoked in dbx was measured on this boot (the detail names its PCR, its event and its Authenticode SHA-256). shim measures an image before it checks it (shim 16.1 verify.c), and firmware may too, so it either ran because this PC's dbx lacks the revocation, or it was refused and the firmware went on to the next boot option. Boot TGOS's own entry (shim -> GRUB -> kernel; `sudo bootupctl update` restores its boot files), take the revoked program out of the boot order and the ESP (for PCR 2: the device or the driver that the firmware loaded), and bring the firmware's dbx up to date (`fwupdmgr update`, Windows Update or a firmware update). If the detail says that an allowlist lists it, that allowlist is out of date and the entry must be removed from it. With BitLocker or an encrypted disk, have the recovery key or passphrase ready first.
- Simple: If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterward. If TGOS's disk is encrypted, have its passphrase ready too. A boot program or driver that Microsoft has blocked was part of this start. The Advanced view names it. Take it out of the boot order, or remove the device that brings it. Then run `sudo bootupctl update` and `fwupdmgr update` in Terminal, and restart.

**_R_SHIM_VALIDATION**

- Engine: Re-enable shim's image validation: `sudo mokutil --enable-validation`, confirm it in MokManager on the next boot, then boot TGOS. If this PC's disk is encrypted, have its passphrase ready first.
- Simple: If this PC's disk is encrypted, have its passphrase ready first: the next start may ask for it. In Terminal, run `sudo mokutil --enable-validation`. Then restart and confirm it on the blue screen.

**a sentence of one check**

- Engine: Boot the distribution-signed kernel through the distribution's Microsoft-signed shim and TGOS's GRUB (the boot menu entries) with Secure Boot enabled and enforced by the firmware; a kernel or UKI started from a firmware boot entry is not accepted.
- Simple: Start TGOS through its own boot menu, with Secure Boot on. The PC's firmware has to enforce it.

**a sentence of one check**

- Engine: Boot only components signed by well-known keys (see Epic's list); custom-signed boot paths are fine for the general boot entry but not for protected play.
- Simple: Start TGOS with its own start files. Files you signed with your own key don't count here.

**a sentence of one check**

- Engine: Use exactly lockdown=integrity (not confidentiality) on the protected entry.
- Simple: The start option lockdown=confidentiality was added to TGOS. It has to be lockdown=integrity.

**a sentence of one check**

- Engine: Remove the listed parameters from the default (Protected Gaming Mode) boot entry with sudo rpm-ostree kargs --delete=<parameter>, then reboot.
- Simple: A start option was added to TGOS that weakens the protection. The Advanced view names it. In Terminal, `sudo rpm-ostree kargs --delete=NAME` removes it. Then restart.

**a sentence of one check**

- Engine: Boot an unchanged TGOS release in Protected Gaming Mode. An initramfs built on this PC is not the release's: `rpm-ostree initramfs --disable` (and `rpm-ostree initramfs-etc --untrack-all`), then reboot. An encrypted disk that opens with the TPM needs none (KI-135); have its passphrase ready all the same. Name the root file system by UUID (root=UUID=..., as TGOS's installer does) and leave out initrd=, initrdmem= and a rootfstype= other than btrfs, xfs or ext4 (D-125). A verifier must know the release: update its TGOS package (data/reference/boot-files.json).
- Simple: Use an unchanged TGOS version. If this PC builds start files of its own, stop that in Terminal: run `rpm-ostree initramfs --disable`, then `rpm-ostree initramfs-etc --untrack-all`, then restart. If your disk is encrypted, have its passphrase ready first. The Advanced view says more.

**a sentence of one check**

- Engine: plymouthd (the boot splash) started before the capability drop and normally exits when the login screen appears: run tgos status again after logging in.
- Simple: The PC hadn't finished starting yet. Press "Check now".

**a sentence of one check**

- Engine: Restore the measured sysctl values: sudo systemctl restart tgos-protected-sysctl.service, or reboot.
- Simple: A program changed a protection setting after the start. Restart the PC to set it back.

**a sentence of one check**

- Engine: Update TGOS: tgos 0.1.2 or later writes the boot_id this check needs, then reboot.
- Simple: Install TGOS updates, then restart.

**_R_DBX_MISSING** stays as the engine writes it: This appraiser has no copy of Microsoft's dbx list (src/tgos/status/dbxlist.py is empty), so it cannot tell a revoked boot program from another. Reinstall TGOS or the verifier, or regenerate the list with tools/gen-dbx-list.py.

**_R_MOKPOLICY** stays as the engine writes it: shim logged its MokPolicy variable into PCR 14 in a form TGOS cannot accept (the detail says why). TGOS accepts MokPolicy 0x00 or 0x01 (MOK_POLICY_REQUIRE_NX) directly after shim's MokListTrusted measurement, from a listed shim build that logs it there. MokPolicy is a boot-services-only UEFI variable (GUID 605dab50-e046-4300-abb6-3dd810dd8b23) that mokutil cannot change: remove it, or set it to 0 or 1, with the tool that set it, e.g. from the UEFI shell `dmpstore -d MokPolicy -guid 605dab50-e046-4300-abb6-3dd810dd8b23`. If the detail says it is in place of MokListTrusted, shim did not measure MokListTrusted because the MokListTrusted variable exists (`mokutil --untrust-mok`); `sudo mokutil --trust-mok` (confirmed in MokManager on the next boot) makes shim measure it again, and also lets the kernel trust your enrolled MOK keys again. If this PC's disk is encrypted, have its passphrase ready first.

**ek_chain** stays as the engine writes it: Not a firmware setting: the TPM is enabled and works (the AK is bound to it and the quote verified), but this verifier could not complete its EK certificate chain - a gap in the verifier's trust store. Report the TPM model and the chain problem shown in the detail to the verifier's operator.

**ek_mismatch** stays as the engine writes it: The EK certificate presented does not belong to this TPM, so the TPM's identity cannot be established; no firmware setting changes that. Present the TPM's own EK certificate (tpm2_getekcertificate) or report the TPM model to the verifier's operator.

## Advice with something of this PC in it

- Engine (a pattern): `The default boot entry has lost [^\n]+?, and a restart does not bring it back: run ujust tgos-restore-parameters \(or sudo rpm-ostree kargs [^()]*\), then restart\.`
- Simple: The normal start of TGOS has lost a protection setting, and a restart alone doesn't bring it back. In Terminal, run `ujust tgos-restore-parameters`. Then restart.

- Engine (a pattern): `The boot entry that was started does not have [^\n]+?\. If it was the default start of TGOS: run ujust tgos-restore-parameters \(or sudo rpm-ostree kargs [^()]*\), then restart\. On another distribution, add [^\n]+? to the kernel command line\.`
- Simple: Restart the PC normally. If this comes back, the normal start of TGOS has lost a protection setting: in Terminal, run `ujust tgos-restore-parameters`. Then restart.

- Engine (a pattern): `This start carries no TGOS marker\. If it was the default start of TGOS, its boot entry has lost the protected parameters: run ujust tgos-restore-parameters, then restart\.`
- Simple: Restart the PC normally. If this comes back, the normal start of TGOS has lost a protection setting: in Terminal, run `ujust tgos-restore-parameters`. Then restart.

- Engine (a pattern): `Once an update of this system carries a GRUB with these fixes \(the list names [^()\n]+\), install it\.`
- Simple: Install TGOS updates.

- Engine (a pattern): `Remove [^\n:]+? from the default boot entry: (?P<cmd>sudo rpm-ostree kargs [^\n]+?), then reboot\.`
- Simple: A start option was added to TGOS that weakens the protection. In Terminal, run `{cmd}`. Then restart.

- Engine (a pattern): `Remove [^\n:]+? from TGOS's boot entries: (?P<cmd>sudo rpm-ostree kargs [^\n]+?) \(spelled as 'rpm-ostree kargs' lists it\), then reboot\. TGOS never sets these parameters and the protected entry needs none of them\.`
- Simple: A start option was added to TGOS that weakens the protection. In Terminal, run `{cmd}`. Then restart.

- Engine (a pattern): `The kernel reads only the last list of blocked drivers\. Add one that names them all: (?P<cmd>sudo rpm-ostree kargs [^\n]+?), then reboot\.`
- Simple: In Terminal, run `{cmd}`. Then restart.

- Engine (a pattern): `The parameter [^\n]+? needs quotes, and a protected start must not have any: [^\n]+? Remove it with (?P<cmd>sudo rpm-ostree kargs [^\n]+?), then reboot\. What it was for, such as a laptop workaround, then does not work in Protected Gaming Mode\.`
- Simple: A start option with quotation marks was added to TGOS, and Protected Gaming Mode doesn't allow those. In Terminal, run `{cmd}`. Then restart. If you needed the option to make something work on this PC, that won't work in Protected Gaming Mode anymore.

- Engine (a pattern): `Unmask the units \((?P<cmd>sudo systemctl unmask [^;)\n]+); remove any systemd\.mask= from the kernel command line\) and reboot into Protected Gaming Mode\.`
- Simple: A part of Protected Gaming Mode was switched off on this PC. In Terminal, run `{cmd}`. If the start option systemd.mask= was added, remove it. Then restart.

- Engine (a pattern): `Reboot into Protected Gaming Mode and check `systemctl status [^`\n]+` and `journalctl -b -u tgos-protected-hardening\.service`\.`
- Simple: Restart the PC normally. If this comes back, report it to TGOS.

## Checks that do not change the result

**SB-4, warn: The PC's list of withdrawn boot programs is old** Boot programs with known flaws may still run. Install TGOS updates, and run `fwupdmgr update` in Terminal.

**IO-2, warn: The memory protection isn't in its strictest setting** For a brief moment, a device could still reach memory that it already gave back.

**K-7, fail: SELinux isn't active** SELinux limits what each program can access, and someone switched it off. If a program gets taken over, it could do more harm. If the start option selinux=0 or enforcing=0 was added to TGOS, `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it. If not, write `SELINUX=enforcing` in the file /etc/selinux/config. Then restart. Files that were written while it was off may need new labels.

**K-8, fail: Programs sit in predictable places in memory** That makes them easier to attack. If you added the start options nokaslr or norandmaps, or changed kernel.randomize_va_space, undo that. Then restart.

**K-9, warn: Programs can see more of each other than they should** A limit on what programs can read from each other and from the system isn't set. Protected Gaming Mode sets these limits. If you're in it, restart.

**CPU-1, fail: A protection of the processor is missing** The processor doesn't have it, or it's switched off. If you added the start options nosmep, nosmap or clearcpuid, remove them.

**CPU-1, warn: This processor doesn't have one newer protection** It hides where a few of the system's tables are in memory, and many processors from before 2020 don't have it. TGOS doesn't need it: the two protections that count are on.

**SB-2, warn: A device was checked with a different kind of key** While starting up, the PC checked a device, for example a graphics card, with a key that isn't meant for operating systems. TGOS itself started the right way. Epic hasn't said whether it accepts that key.

**K-6, warn: A start option was added to TGOS** The Advanced view names it and says what it does. If you don't need it, `sudo rpm-ostree kargs --delete=NAME` in Terminal removes it. Then restart.

## Warnings about the hardware

**KERNEL-GUARDS: Programs may reach parts of the system that TGOS closes** TGOS keeps parts of the kernel (the core of the system) that no game needs away from ordinary programs. Right now, some of that may not work. Restart the PC normally. If this comes back, report it to TGOS.

**KERNEL-GUARDS-MASKED: Programs may reach parts of the system that TGOS closes** TGOS keeps parts of the kernel (the core of the system) that no game needs away from ordinary programs. Someone switched that off on this PC. If you did that on purpose, nothing. If not, run `sudo systemctl unmask tgos-kernel-guards.service` in Terminal, then restart.

**KERNEL-GUARDS-MASKED-AT-START: Programs may reach parts of the system that TGOS closes** TGOS keeps parts of the kernel (the core of the system) that no game needs away from ordinary programs. Something switched that off for this start of the PC. If you did that on purpose, nothing. If not, run `sudo rpm-ostree kargs --delete-if-present=systemd.mask=tgos-kernel-guards.service` in Terminal, then restart.

**LOCKED-PC: New devices may not wait while the PC is locked** When the PC is locked, TGOS holds back most of what someone plugs in, until you unlock it. Right now, that may not work. Restart the PC normally, into the desktop. If this comes back, report it to TGOS.

**LOCKED-PC-MASKED: New devices may not wait while the PC is locked** When the PC is locked, TGOS holds back most of what someone plugs in, until you unlock it. Someone switched that off on this PC. If you did that on purpose, nothing. If not, run `sudo systemctl unmask tgos-devices-while-locked.service` in Terminal, then restart.

**LOCKED-PC-MASKED-AT-START: New devices may not wait while the PC is locked** When the PC is locked, TGOS holds back most of what someone plugs in, until you unlock it. Something switched that off for this start of the PC. If you did that on purpose, nothing. If not, run `sudo rpm-ostree kargs --delete-if-present=systemd.mask=tgos-devices-while-locked.service` in Terminal, then restart.

**SOFTWARE-TPM: The security chip looks like a software one** It names a maker (IBM) whose code imitated chips use. That's a sign of a virtual machine, so TGOS doesn't count it as a real chip.

**AMD-FTPM-ATTEST: The security chip's firmware has a known problem** On Windows it can fail when a game checks it, and the game may then turn off features such as ranked play. Install the newest BIOS from your PC or board maker's support page.

**INTC-302-303: The security chip's firmware may be too old for a game** Activision says it may need an update for Call of Duty. Install the newest BIOS from your PC or board maker's support page.

**ST-TPM-FAIL: The security chip's firmware has a known flaw** It can give away a secret key by how long it takes to answer (TPM-Fail). Get the TPM's firmware update from the PC's maker.

**TPM-REF-CODE: The security chip is missing a security fix** Two flaws in the chip's software came out in August 2026. Someone with administrator rights on this PC could make the chip vouch for a key that's not in it, so an anti-cheat may turn this PC away. Install the newest BIOS from your PC or board maker's support page. If there isn't a newer one yet, check again later.

**TPM-REF-CODE-ME: The security chip is missing a security fix** Two flaws in the chip's software came out in August 2026. Someone with administrator rights on this PC could make the chip vouch for a key that's not in it, so an anti-cheat may turn this PC away. On your PC or board maker's support page, look for the newest BIOS and for an update of "Intel ME" or "CSME", and install what's newer than what the PC has. If there's nothing yet, check again later.

**TPM-REF-CODE-CHIP: The security chip is missing a security fix** Two flaws in the chip's software came out in August 2026. Someone with administrator rights on this PC could make the chip vouch for a key that's not in it, so an anti-cheat may turn this PC away. Get the TPM's firmware update from your PC or board maker. If there isn't one yet, check again later.

**ROCA: The security chip has a weak key** With enough computing power, someone could make software pass as this chip (ROCA), so an anti-cheat may refuse it. No update can fix a key that was made at the factory. Ask the maker of the PC or of the chip for a replacement.

**PREBOOT-DMA: This BIOS is missing a security fix** The maker lists this kind of board: a device in the PC could read and change memory before the system starts. Riot's Vanguard may ask for the update before VALORANT starts. Install the newest BIOS from your PC or board maker's support page. Then turn on the setting that the Advanced view names.

**THIRD-PARTY-CA: This PC lets only Windows start with Secure Boot on** With that setting, TGOS wouldn't start. In the BIOS settings, look for "Allow Microsoft 3rd Party UEFI CA" or a similar name, and turn it on.

**UEFI-CA-2023: A newer Secure Boot certificate is missing** TGOS starts without it, but a future version may not start on this PC while Secure Boot is on. On most PCs that also run Windows, Windows Update installs it. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Terminal. If that finds nothing, there's no such update for this PC yet. A newer BIOS can include it too.

**KEK-2023: A newer key for Secure Boot updates is missing** Without it, this PC may no longer get security updates for Secure Boot. On many PCs that also run Windows, Windows Update installs it. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Terminal. If that finds nothing, there's no such update for this PC yet. A newer BIOS can include it too.

**DBX-UEFI-CA: This PC's firmware may refuse to start TGOS** Its list of blocked programs names a certificate that TGOS's start is signed with. With Secure Boot on, TGOS may not start. The Advanced view says what you can do, and what the downsides are.

**DBX-PCA-2011: Windows may not start on this PC with Secure Boot on** The PC blocks the old signature of Windows' boot program and doesn't know the new one. TGOS isn't affected. The Advanced view says more.

**DBX-OLD: The PC's list of blocked boot programs is out of date** Old boot programs with known flaws can still run here with Secure Boot on, and malware could use them. On most PCs that also run Windows, Windows Update installs it. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Terminal. If that finds nothing, there's no such update for this PC yet. A newer BIOS can include it too.

## Titles, modes and games

- protected: Protected Gaming Mode

- general: General mode

- protected: Your PC will start in Protected Gaming Mode, the mode for games that check its security.

- general: General mode is for working on the system itself. Games that check your PC's security may refuse to start in it. It only lasts until the next restart, which takes you back to Protected Gaming Mode.

- general: It's off: this is General mode.

- unmarked: It's off: the PC didn't start in it.

- verified: Played on TGOS

- open: Open to Linux

- offline: Online play needs Windows

- pending: Not on Linux yet

- windows: Windows only

- unknown: Not known

- verified: A whole match was played and recorded on a TGOS PC.

- open: The publisher has opened a way to play it on Linux.

- offline: Online play is closed on Linux. The part that each line names doesn't need the anti-cheat.

- pending: The anti-cheat could run on Linux, but the publisher hasn't turned it on, or only for Valve's SteamOS. Play these on Windows.

- windows: The anti-cheat runs on Windows only.

- unknown: The sources are missing or disagree.

- verified: pass

- open: unknown

- offline: unknown

- pending: fail

- windows: fail

- unknown: unknown

- Secure Boot: SB-1, SB-2, SB-3: It's on, and this PC booted using only properly signed software.

- Security chip (TPM): TPM-1, MB-1, MB-2: It's working, and it recorded how this PC started.

- The system's core (kernel): K-1, K-2, K-3, K-4, K-5, K-6, K-10: It's signed and locked against changes.

- Memory protection: IO-1: It's on, so devices can't freely read the PC's memory.

- Protected Gaming Mode: PM-2: It's on.

- A driver without a valid signature was loaded

- The keys that were added to Secure Boot couldn't be read

- The PC started with an old boot program that has known security holes

- This version of TGOS was withdrawn

- The list of TGOS versions that the start files are compared with is damaged

- The system's start files aren't on the list of TGOS versions that they were compared with

- The system's start files weren't compared, because the start before them wasn't accepted

- The boot program isn't on the list of boot programs that it was compared with

- The list of accepted boot programs is missing, so the start couldn't be judged

- It shows whether this PC meets the security requirements: what Epic publishes for Easy Anti-Cheat on Linux, plus a few things that only TGOS asks for. TGOS checks this itself. Whether a game lets you play is up to its publisher and its anti-cheat.

- For games with anti-cheat, the publisher decides whether you can play on Linux. Here's where each one stands. (Proton is the part of Steam that runs Windows games on Linux.)

- Restart into Protected Gaming Mode: it uses the strictest setting.

- Protected Gaming Mode uses the strictest setting.

- Restart the PC normally. If this comes back, the normal start of TGOS has lost a protection setting: in Terminal, run `ujust tgos-restore-parameters`. Then restart.

- If the security chip (TPM) still isn't answering, the PC says so and goes back by itself: to General mode, or to the version before an update.

- The security chip (TPM) didn't record the last start in Protected Gaming Mode. If that happens again, the PC says so and restarts in General mode

- TGOS stays in it until the security chip (TPM) answers.

## How to do it, and when it did not work

- The commands: Run them in Terminal, which is in the start menu. If sudo asks for your password, each character shows as a star. If it says that you aren't in the sudoers file, somebody with an administrator's account on this PC has to do it.

- The blue screen: It's the key setup screen, and it shows up once, right after the restart. Take a photo of these lines before you restart. On each of its first three screens, press the down arrow once, then Enter: that picks Enroll MOK, Continue and Yes. Then type universalblue and press Enter, and press Enter once more for Reboot. You won't see what you type, and the keys are those of a US keyboard: on a French one, press Q for the letter a. If no blue screen shows up, the key is usually there already. If you left the blue screen without choosing Enroll MOK, run the command again first.

- The blue screen: It's the key setup screen, and it shows up once, right after the restart. The command asks for a password of 8 to 16 characters first: pick one and write it down. Nothing shows while you type it. When the blue screen shows up, press a key within 10 seconds, or the request is dropped. Choose "Change Secure Boot state" with the arrow keys. It asks for three characters of your password by their numbers: type each one and press Enter. When it asks "Enable Secure Boot" press the down arrow once for Yes, then Enter, and Enter once more for Reboot. The keys are those of a US keyboard.

- The BIOS settings: Also called firmware setup. Restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.

- If you already do that, the firmware may say that Secure Boot is on without checking anything, like some MSI boards do. On an MSI board, choose "Image Execution Policy: Deny Execute" or "Secure Boot Preset: Maximum Security" in the BIOS settings, whichever it has.

- Remove the keys that are named here, and only those:

- Remove added keys that you don't need, but never those of Fedora and Universal Blue:

- The check didn't finish. Restart the PC and try again. If this comes back, report it to TGOS.

- Changing the mode didn't finish. Restart the PC normally. This window then shows which mode it's in.

- Changing the mode didn't finish. Restart the PC and try again. If this comes back, report it to TGOS.

- You closed the password prompt, so nothing was changed.

- The system didn't allow it. Only someone signed in at this PC itself can do this.

- The system didn't allow it. It needs the password of an administrator on this PC. Try again.

- The PC didn't restart: another program won't allow it right now, for example because it's installing new firmware. Don't switch the PC off. Wait until that's done, then try again. Nothing was changed.

- The normal start of TGOS has lost a protection setting, and a restart alone doesn't bring it back. In Terminal, run `ujust tgos-restore-parameters`. Then restart.

- The next start of this PC is another system, not TGOS. To go back to TGOS, run `sudo bootc rollback` in Terminal. Then restart.

- What's loaded for the next start isn't Protected Gaming Mode. The Updates page shows what it is. If it's TGOS, run `ujust tgos-restore-parameters` in Terminal. Then restart. If it's another system, `sudo rpm-ostree cleanup -p` drops it.

- The PC didn't restart: another program won't allow it right now, for example because it's installing new firmware. Don't switch the PC off. Wait until that's done, then try again. General mode stays chosen for the next start. If you don't want that, run `sudo tgos mode protected` in Terminal.

- Restarting now...
