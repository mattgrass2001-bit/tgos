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
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn on the memory protection in the BIOS settings: it is called VT-d, AMD-Vi or IOMMU. Then restart into Protected Gaming Mode, the normal start of TGOS.

**iommu_fw**

- Engine: Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn on the memory protection in the BIOS settings: it is called VT-d, AMD-Vi or IOMMU. Then restart.

**fw_dma**

- Engine: The firmware reports its DMA protection disabled or lowered on this boot: enable 'Kernel DMA Protection' / 'Pre-boot DMA Protection' (and VT-d / AMD-Vi) in firmware setup. The kernel parameters are not the cause.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. The PC's firmware says that its own memory protection is off. Turn on "Kernel DMA Protection" or "Pre-boot DMA Protection" in the BIOS settings, and VT-d or AMD-Vi.

**no_cmdline**

- Engine: The measured kernel command line is not available, so this cannot be judged here: solve MB-1 and MB-2 first.
- Simple: TGOS can check this only when the problem with the record of the PC's start is solved.

**sha256_bank**

- Engine: The TPM works, but the firmware's measurement log has no SHA-256 values. Enable the SHA-256 PCR bank in firmware setup (under TPM, Security Device or Trusted Computing) or update the firmware. If Windows with BitLocker is on this PC, have its recovery key ready first.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. The security chip works, but the PC's firmware does not record the start in the form that is needed. Turn on the "SHA-256 PCR bank" in the BIOS settings (under TPM, Security Device or Trusted Computing), or install the newest BIOS.

**key_proof_missing**

- Engine: Update TGOS on the PC being checked to version 0.9 or newer: only then does it send the proof that this verifier asks for. No firmware setting is needed.
- Simple: Update TGOS on the PC that is checked to version 0.9 or newer. No other setting has to be changed.

**key_proof_failed**

- Engine: Check this PC again. If it fails again, update TGOS and install the newest BIOS from the maker of the board or PC. If it still fails, report the TPM model and the detail to the verifier's operator.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Check this PC again. If it fails again, update TGOS, and install the newest BIOS from the maker of the board or PC. If it still fails, tell the people who run the check the name of the security chip and what is written here.

**no_log**

- Engine: The system has no measurement log of this start (without root it cannot be read: run tgos status with sudo). If this kernel was started by kexec, a fast restart that leaves the firmware out, restart the PC fully. Otherwise the firmware hands over no log: check that the TPM is enabled in firmware setup and that the PC starts in UEFI mode, not CSM or legacy, then update the firmware.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Shut the PC down fully and start it again. If this stays: check in the BIOS settings that the TPM is on and that the PC starts in UEFI mode, not CSM or Legacy. Then install the newest BIOS.

**log_mismatch**

- Engine: Restart once, without using the firmware's setup or boot menu. If the same PCR differs after every restart, the log of this PC's own firmware is incomplete, which is a firmware bug: update the firmware, and on an AMD PC that offers both choose the AMD fTPM instead of Pluton. If Windows with BitLocker is on this PC, have its recovery key ready first.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, the PC's own firmware has a fault: install the newest BIOS. On an AMD PC that offers both, choose "AMD fTPM" and not "Pluton" in the BIOS settings.

**log_gap**

- Engine: Restart once, without using the firmware's setup or boot menu. If the same PCR differs after every restart, this PC's firmware most likely leaves measurements out of the log it hands to the system. Update the firmware, and on an AMD PC that offers both choose the AMD fTPM instead of Pluton in firmware setup; report it to the PC's maker. MB-1 cannot pass while the log does not replay, because Epic's requirement asks for a log that replays against the TPM (D-107).
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Restart once, without opening the BIOS settings or a boot menu. If this comes back after every restart, the PC's own firmware most likely leaves something out of the record. Install the newest BIOS. On an AMD PC that offers both, choose "AMD fTPM" and not "Pluton" in the BIOS settings. Report it to the PC's maker.

**pcrs_unreadable**

- Engine: The TPM's SHA-256 PCR values cannot be read: check in firmware setup that the TPM is enabled and that its SHA-256 PCR bank is active, then restart. If Windows with BitLocker is on this PC, have its recovery key ready first.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Check in the BIOS settings that the TPM is on, and its "SHA-256 PCR bank" too. Then restart.

**unsigned_module**

- Engine: A kernel module without a valid signature was loaded since this start. Remove the driver or program that loads it, then restart.
- Simple: A driver without a valid signature was loaded since the PC started. Think of what you installed last that brings a driver of its own. In Konsole, `grep -l E /sys/module/*/taint` names such a driver while it is loaded. Remove it, or the program that loads it. Then restart.

**secureboot**

- Engine: Enable Secure Boot in firmware setup (standard/Microsoft keys). Do not leave the platform in Setup Mode. TGOS and Bazzite start with Secure Boot on only if their kernel key is enrolled: run ujust enroll-secure-boot-key first, restart and confirm it on the blue screen.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. In Konsole, run `ujust enroll-secure-boot-key`. Restart, and confirm the key on the blue screen. Without this step TGOS does not start with Secure Boot on. Only then turn on Secure Boot in the BIOS settings, with the standard (Microsoft) keys.

**pk_test_key**

- Engine: The firmware's platform key is a test key (PKfail). The private key of such test keys has been published, so anyone with administrator rights on any system on this PC could enrol new Secure Boot keys with it. Install the board maker's firmware update that replaces the platform key (fwupd may offer one), or ask the maker for one. The verdict does not count this warning: a boot component verified by a key enrolled that way fails SB-2 and K-1.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. The main key of this PC's Secure Boot is a test key that has been published. With it, somebody who has administrator rights on this PC could add Secure Boot keys of their own. Install the newest BIOS from the board's maker, or ask the maker for one that replaces this key. Until then the result stays the same: TGOS would notice a start with such a key.

**tpm**

- Engine: Enable the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) in firmware setup.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn on the TPM 2.0 in the BIOS settings. It is also called Intel PTT or AMD fTPM.

**no_mark_general**

- Engine: Restart into Protected Gaming Mode, the default start of TGOS.
- Simple: Restart into Protected Gaming Mode, the normal start of TGOS.

**no_mark**

- Engine: Restart into Protected Gaming Mode, the default start of TGOS. If this was the default start of TGOS, its boot entry has lost the protected parameters: run ujust tgos-restore-parameters, then restart. On another system this verifier has no list to compare with, so it cannot say that the start is known.
- Simple: Restart the PC in the normal way. If this comes back, the normal start of TGOS has lost a protection setting: in Konsole, run `ujust tgos-restore-parameters`. Then restart.

**no_record**

- Engine: Update TGOS to the newest version, restart into Protected Gaming Mode and attest again: the start of version 0.1.9 and later writes this state into the TPM's record. If this stays, report it to TGOS.
- Simple: Install TGOS's updates and restart in the normal way. Then have the PC checked once more. If this stays, report it to TGOS.

**no_import_word**

- Engine: The default boot entry has lost systemd.import_credentials=no: run ujust tgos-restore-parameters, restart into Protected Gaming Mode and attest again.
- Simple: The normal start of TGOS has lost a protection setting, and a restart alone does not bring it back. In Konsole, run `ujust tgos-restore-parameters`. Then restart.

**old_grub**

- Engine: Make sure the EFI partition holds that GRUB: `sudo bootupctl status` shows the build there, and `sudo bootupctl update` copies the running version's GRUB to it. On another distribution, install its GRUB update and update the EFI partition's copy the same way.
- Simple: In Konsole, `sudo bootupctl update` puts the newer boot program in the place that the PC starts from, and `sudo bootupctl status` shows which one is there. Then restart.

**a sentence of one check**

- Engine: This PC's firmware db (as the TPM measured it) lacks Microsoft UEFI CA 2023. While Secure Boot is on, bootupd 0.3.2 then refuses `bootupctl update`, because a new shim that only that certificate signed would not start here, and it writes no new GRUB either (KI-260). From the TGOS version that carries D-217 on, bootloader-update.service still updates GRUB at the next start when every other boot file stays the same [UNTESTED]; on older versions and on other systems nothing updates it here until db holds the certificate. Windows Update adds it on many PCs that also run Windows, a firmware update from the PC's maker may add it, and fwupd can install Microsoft's signed update of db (`fwupdmgr refresh`, then `fwupdmgr update`) where it offers one [UNTESTED].
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. If that changes nothing: this PC's firmware lacks a newer Secure Boot certificate, and the new boot program may need it. Windows Update brings it on many PCs that also run Windows. In TGOS, `fwupdmgr refresh` and then `fwupdmgr update` in Konsole can bring it, and so can a newer BIOS.

**mok**

- Engine: Remove Machine Owner Keys that are not on the well-known list (mokutil --export writes the enrolled keys as files; sudo mokutil --delete FILE, restart, confirm on the blue screen), or move personal keys to the firmware db.
- Simple: Remove the key that TGOS does not know, and only that one: without the keys of Fedora and Universal Blue, TGOS does not start with Secure Boot on. You, or a program such as a driver's installer, added it. In Konsole, `mokutil --export` saves all added keys as files, and `sudo mokutil --delete FILE` marks one for removal. The guide shows how to find the right file, and what to do on the blue screen: https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#73-removing-an-extra-secure-boot-key-sb-3

**mok_unread**

- Engine: The list of the enrolled Machine Owner Keys could not be read or checked, so nothing shows that all of them are well-known. Delete no key because of this. Restart once in the normal way; if this comes back, report it to TGOS with the output of sudo tgos status --json.
- Simple: Restart the PC in the normal way. If this comes back, report it to TGOS. Add what `sudo tgos status --json` prints in Konsole. Do not delete a key because of this.

**bpf**

- Engine: Use a kernel built with CONFIG_BPF_LSM=y and include 'bpf' in CONFIG_LSM or lsm=.
- Simple: Use TGOS's own kernel. If you added the start option lsm= yourself, remove it.

**measured**

- Engine: Boot through the distribution's Microsoft-signed shim and an allowlisted GRUB build, with TPM measurements enabled (TGOS accepts only shim -> GRUB -> kernel); the detail says what failed.
- Simple: Start TGOS in the normal way, without a boot menu or start program of your own. If this stays, run `sudo bootupctl update` in Konsole, then restart.

**tamper**

- Engine: Reboot cleanly into the intended entry; extra PCR extensions after boot are treated as tampering.
- Simple: Restart the PC in the normal way. If this comes back, TGOS cannot rule out that a program changed the record after the start. Report it to TGOS. Add what `sudo tgos status --json` prints in Konsole.

**tamper, no seal**

- Engine: Reboot cleanly into the intended entry; extra PCR extensions after boot are treated as tampering. The kernel must run IMA with the TPM (its first measurement, boot_aggregate, seals PCRs 0-9).
- Simple: Restart the PC in the normal way. If this comes back, TGOS cannot seal the record when the system starts. A start option that was added can be the reason: `sudo rpm-ostree kargs --delete=NAME` in Konsole removes it, with the option in place of NAME. Then restart. If that does not help, report it to TGOS. Add what `sudo tgos status --json` prints in Konsole.

**STATE_NOT_IN_EFFECT**

- Engine: The measured command line asks for this state, and the kernel did not have it when TGOS's initrd looked. No setting of yours does that: restart, and report it to TGOS if it stays.
- Simple: Restart the PC in the normal way. No setting of yours causes this. If this comes back, report it to TGOS.

**BITLOCKER_NOTE**

- Engine: If Windows with BitLocker is on this PC, have its recovery key ready first.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards.

**_R_ACTION_ON_PATH**

- Engine: An application on the boot path returned to the firmware and the firmware started another boot option. Reboot; if it repeats, restore the boot loader (`sudo bootupctl update`) and check the firmware boot order.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Restart. If this comes back, run `sudo bootupctl update` in Konsole, and check in the BIOS settings that TGOS is the first in the boot order.

**_R_BOOT_ATTEMPT**

- Engine: Reboot cleanly into a TGOS boot menu entry. A firmware boot-attempt marker after the first boot application means that an application returned to the firmware and another boot option ran, or that PCR 4 was extended after boot (treated as tampering). If it repeats, restore the boot loader (`sudo bootupctl update`) and check the firmware boot order.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Restart. If this comes back, run `sudo bootupctl update` in Konsole, and check in the BIOS settings that TGOS is the first in the boot order.

**_R_AFTER_KERNEL**

- Engine: Reboot cleanly into a TGOS boot menu entry. PCR 4 measurements after the kernel's are post-boot extensions (treated as tampering) or a second boot attempt; if this repeats on a clean boot, find the software that extends PCR 4 after boot.
- Simple: Restart the PC in the normal way. If this comes back, TGOS cannot rule out that a program changed the record after the start. Report it to TGOS. Add what `sudo tgos status --json` prints in Konsole.

**_R_ANOMALY**

- Engine: Reboot cleanly into a TGOS boot menu entry. The event log shows measurements that the boot components never make in that place (extended after boot, relabelled, duplicated or out of order); a boot whose log shows them is treated as tampering. If it repeats on a clean boot, report the event log (`sudo tgos status --json`) as a TGOS issue.
- Simple: Restart the PC in the normal way. If this comes back, report it to TGOS. Add what `sudo tgos status --json` prints in Konsole.

**_R_MOK_MISSING**

- Engine: shim's PCR 14 measurements of MokList/MokListX are missing although shim started GRUB: the event log is incomplete or was altered (shim stops a Secure Boot boot when it cannot measure them). Reboot cleanly into TGOS; if it repeats, report the event log.
- Simple: Restart the PC in the normal way. If this comes back, report it to TGOS.

**_R_PCR9**

- Engine: The PCR 9 log does not match a GRUB boot of the measured kernel. Reboot cleanly through TGOS's GRUB menu; if it repeats, the event log does not belong to this boot.
- Simple: Restart the PC in the normal way. If this comes back, report it to TGOS.

**_R_DEBUG_MODE**

- Engine: Turn the firmware's debugger / debug mode off in firmware setup: Secure Boot guarantees do not hold while it is on.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Turn off the debug mode in the BIOS settings. While it is on, Secure Boot protects nothing.

**_R_PATH**

- Engine: Boot a TGOS boot menu entry: GRUB must load the kernel itself (shim verifies it) and nothing else may be started on the way. If the ESP's boot files are damaged, `sudo bootupctl update` restores them.
- Simple: Start TGOS in the normal way, without a boot menu or start program of your own. If this stays, run `sudo bootupctl update` in Konsole, then restart.

**_R_DIRECT**

- Engine: Boot TGOS through its boot menu (shim -> GRUB -> kernel). A kernel or UKI that shim starts directly from a firmware boot entry with load options (GRUB skipped) is not accepted: make the firmware's TGOS boot entry start \EFI\fedora\shimx64.efi without load options (`sudo bootupctl update` restores TGOS's entry).
- Simple: Start TGOS in the normal way, without a boot menu or start program of your own. If this stays, run `sudo bootupctl update` in Konsole, then restart.

**_R_NOT_GRUB**

- Engine: Boot TGOS through its GRUB boot menu entries: GRUB must load the kernel with one 'linux' command, paired with its kernel command line in PCR 8; a kernel started any other way is not accepted.
- Simple: Start TGOS through its own boot menu.

**_R_GRUB_UNLISTED**

- Engine: The ESP holds a GRUB build (its Authenticode SHA-256 is named in the detail) that this appraiser's GRUB allowlist does not list. bootupd updates the ESP's GRUB but never downgrades it, so after a rollback (bootc rollback, an older entry in the boot menu, greenboot's fallback) the ESP keeps the newer GRUB, which the older deployment's allowlist does not know. Local status (TGOS 0.1.2 and later) also accepts the builds listed by every installed TGOS deployment and by /etc/tgos/grub-allowlist.d/*.json: boot the newest deployment or update TGOS so that a deployment that lists the build is installed. A remote verifier needs the build in its data/reference/grub-allowlist.json. Only ever list a build that tools/refvalues.py add-grub verified from the signed grub2-efi package.
- Simple: This can happen after going back to an older version. Start the newest installed version again, or install TGOS's updates.

**_R_MOKMANAGER**

- Engine: shim ran MokManager on this boot because a MOK request was pending (mokutil --import, --delete, --password, --disable-validation and similar), and TGOS does not list that MokManager build. Reboot once: MokManager deletes the request variables when it runs, so the next boot goes from shim straight to GRUB. If it appears on every boot, something re-creates the request: check `mokutil --list-new` and `mokutil --list-delete`, and withdraw it with `sudo mokutil --revoke-import` / `sudo mokutil --revoke-delete`.
- Simple: Restart once. If this comes back at every start, a request to change the Secure Boot keys is still waiting. In Konsole, `sudo mokutil --revoke-import` and `sudo mokutil --revoke-delete` withdraw it.

**_R_PRESHIM**

- Engine: Boot TGOS directly: start it from its own firmware boot entry (first in the boot order), not through firmware setup or the one-time boot menu - if you used one, reboot once without it. If this happens on every boot, a boot option earlier in the boot order runs and returns to the firmware (for example removable media or a network boot loader): remove it or move TGOS before it. If the detail shows a path Fv(...)/FvFile(...) on every boot, the program comes from this PC's own firmware, for example the Absolute/Computrace agent of business laptops: look for it in firmware setup under Security and disable it; if that is not possible, this PC cannot meet the requirement. What ran before shim cannot be identified from PCR 4, so such a boot is not accepted.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. Restart once, without opening the BIOS settings or a boot menu. If this comes back at every start, another program starts before TGOS, for example from a USB stick or the network. Remove it, or put TGOS first in the boot order. On some business laptops the PC's own firmware starts one (Absolute or Computrace): turn it off in the BIOS settings, under Security. If that is not possible, this PC cannot meet the requirements.

**_R_REVOKED**

- Engine: A program or driver that Microsoft revoked in dbx was measured on this boot (the detail names its PCR, its event and its Authenticode SHA-256). shim measures an image before it checks it (shim 16.1 verify.c), and firmware may too, so it either ran because this PC's dbx lacks the revocation, or it was refused and the firmware went on to the next boot option. Boot TGOS's own entry (shim -> GRUB -> kernel; `sudo bootupctl update` restores its boot files), take the revoked program out of the boot order and the ESP (for PCR 2: the device or the driver that the firmware loaded), and bring the firmware's dbx up to date (`fwupdmgr update`, Windows Update or a firmware update). If the detail says that an allowlist lists it, that allowlist is out of date and the entry must be removed from it.
- Simple: If Windows is on this PC, first get its BitLocker recovery key (usually at https://aka.ms/myrecoverykey): Windows may ask for it afterwards. A start program or driver that Microsoft has blocked took part in this start. The Advanced view names it. Take it out of the boot order, or remove the device that brings it. Then run `sudo bootupctl update` and `fwupdmgr update` in Konsole, and restart.

**_R_SHIM_VALIDATION**

- Engine: Re-enable shim's image validation: `sudo mokutil --enable-validation`, confirm it in MokManager on the next boot, then boot TGOS.
- Simple: In Konsole, run `sudo mokutil --enable-validation`. Then restart and confirm it on the blue screen.

**a sentence of one check**

- Engine: Boot the distribution-signed kernel through the distribution's Microsoft-signed shim and TGOS's GRUB (the boot menu entries) with Secure Boot enabled and enforced by the firmware; a kernel or UKI started from a firmware boot entry is not accepted.
- Simple: Start TGOS through its own boot menu, with Secure Boot on. The PC's firmware has to enforce it.

**a sentence of one check**

- Engine: Boot only components signed by well-known keys (see Epic's list); custom-signed boot paths are fine for the general boot entry but not for protected play.
- Simple: Start TGOS with its own start files. Files that were signed with a key of your own do not count here.

**a sentence of one check**

- Engine: Use exactly lockdown=integrity (not confidentiality) on the protected entry.
- Simple: The start option lockdown=confidentiality was added to TGOS. It has to be lockdown=integrity.

**a sentence of one check**

- Engine: Remove the listed parameters from the default (Protected Gaming Mode) boot entry with sudo rpm-ostree kargs --delete=<parameter>, then reboot.
- Simple: A start option was added to TGOS that weakens the protection. The Advanced view names it. In Konsole, `sudo rpm-ostree kargs --delete=NAME` removes it. Then restart.

**a sentence of one check**

- Engine: Boot an unchanged TGOS release in Protected Gaming Mode. An initramfs built on this PC is not the release's: `rpm-ostree initramfs --disable` (and `rpm-ostree initramfs-etc --untrack-all`), then reboot. An encrypted disk that opens with the TPM needs none (KI-135); have its passphrase ready all the same. Name the root file system by UUID (root=UUID=..., as TGOS's installer does) and leave out initrd=, initrdmem= and a rootfstype= other than btrfs, xfs or ext4 (D-125). A verifier must know the release: update its TGOS package (data/reference/boot-files.json).
- Simple: Use an unchanged TGOS version. If this PC builds start files of its own, stop that in Konsole: run `rpm-ostree initramfs --disable`, then `rpm-ostree initramfs-etc --untrack-all`, then restart. If your disk is encrypted, have its passphrase ready first. The Advanced view says more.

**a sentence of one check**

- Engine: plymouthd (the boot splash) started before the capability drop and normally exits when the login screen appears: run tgos status again after logging in.
- Simple: The start of the PC was not finished yet. Press "Check now".

**a sentence of one check**

- Engine: Restore the measured sysctl values: sudo systemctl restart tgos-protected-sysctl.service, or reboot.
- Simple: A program changed a protection setting after the start. Restart the PC: that sets it again.

**a sentence of one check**

- Engine: Update TGOS: tgos 0.1.2 or later writes the boot_id this check needs, then reboot.
- Simple: Install TGOS's updates, then restart.

**_R_DBX_MISSING** stays as the engine writes it: This appraiser has no copy of Microsoft's dbx list (src/tgos/status/dbxlist.py is empty), so it cannot tell a revoked boot program from another. Reinstall TGOS or the verifier, or regenerate the list with tools/gen-dbx-list.py.

**_R_MOKPOLICY** stays as the engine writes it: shim logged its MokPolicy variable into PCR 14 in a form TGOS cannot accept (the detail says why). TGOS accepts MokPolicy 0x00 or 0x01 (MOK_POLICY_REQUIRE_NX) directly after shim's MokListTrusted measurement, from a listed shim build that logs it there. MokPolicy is a boot-services-only UEFI variable (GUID 605dab50-e046-4300-abb6-3dd810dd8b23) that mokutil cannot change: remove it, or set it to 0 or 1, with the tool that set it, e.g. from the UEFI shell `dmpstore -d MokPolicy -guid 605dab50-e046-4300-abb6-3dd810dd8b23`. If the detail says it is in place of MokListTrusted, shim did not measure MokListTrusted because the MokListTrusted variable exists (`mokutil --untrust-mok`); `sudo mokutil --trust-mok` (confirmed in MokManager on the next boot) makes shim measure it again, and also lets the kernel trust your enrolled MOK keys again.

**ek_chain** stays as the engine writes it: Not a firmware setting: the TPM is enabled and works (the AK is bound to it and the quote verified), but this verifier could not complete its EK certificate chain - a gap in the verifier's trust store. Report the TPM model and the chain problem shown in the detail to the verifier's operator.

**ek_mismatch** stays as the engine writes it: The EK certificate presented does not belong to this TPM, so the TPM's identity cannot be established; no firmware setting changes that. Present the TPM's own EK certificate (tpm2_getekcertificate) or report the TPM model to the verifier's operator.

## Advice with something of this PC in it

- Engine (a pattern): `The default boot entry has lost [^\n]+?, and a restart does not bring it back: run ujust tgos-restore-parameters \(or sudo rpm-ostree kargs [^()]*\), then restart\.`
- Simple: The normal start of TGOS has lost a protection setting, and a restart alone does not bring it back. In Konsole, run `ujust tgos-restore-parameters`. Then restart.

- Engine (a pattern): `The boot entry that was started does not have [^\n]+?\. If it was the default start of TGOS: run ujust tgos-restore-parameters \(or sudo rpm-ostree kargs [^()]*\), then restart\. On another distribution, add [^\n]+? to the kernel command line\.`
- Simple: Restart the PC in the normal way. If this comes back, the normal start of TGOS has lost a protection setting: in Konsole, run `ujust tgos-restore-parameters`. Then restart.

- Engine (a pattern): `This start carries no TGOS marker\. If it was the default start of TGOS, its boot entry has lost the protected parameters: run ujust tgos-restore-parameters, then restart\.`
- Simple: Restart the PC in the normal way. If this comes back, the normal start of TGOS has lost a protection setting: in Konsole, run `ujust tgos-restore-parameters`. Then restart.

- Engine (a pattern): `Once an update of this system carries a GRUB with these fixes \(the list names [^()\n]+\), install it\.`
- Simple: Install TGOS's updates.

- Engine (a pattern): `Remove [^\n:]+? from the default boot entry: (?P<cmd>sudo rpm-ostree kargs [^\n]+?), then reboot\.`
- Simple: A start option was added to TGOS that weakens the protection. In Konsole, run `{cmd}`. Then restart.

- Engine (a pattern): `Remove [^\n:]+? from TGOS's boot entries: (?P<cmd>sudo rpm-ostree kargs [^\n]+?) \(spelled as 'rpm-ostree kargs' lists it\), then reboot\. TGOS never sets these parameters and the protected entry needs none of them\.`
- Simple: A start option was added to TGOS that weakens the protection. In Konsole, run `{cmd}`. Then restart.

- Engine (a pattern): `The parameter [^\n]+? needs quotes, and a protected start must not have any: [^\n]+? Remove it with (?P<cmd>sudo rpm-ostree kargs [^\n]+?), then reboot\. What it was for, such as a laptop workaround, then does not work in Protected Gaming Mode\.`
- Simple: A start option with quotation marks was added to TGOS, and Protected Gaming Mode allows none. In Konsole, run `{cmd}`. Then restart. If the option made something on this PC work, that no longer works in Protected Gaming Mode.

- Engine (a pattern): `Unmask the units \((?P<cmd>sudo systemctl unmask [^;)\n]+); remove any systemd\.mask= from the kernel command line\) and reboot into Protected Gaming Mode\.`
- Simple: A part of Protected Gaming Mode was switched off on this PC. In Konsole, run `{cmd}`. If the start option systemd.mask= was added, remove it. Then restart.

- Engine (a pattern): `Reboot into Protected Gaming Mode and check `systemctl status [^`\n]+` and `journalctl -b -u tgos-protected-hardening\.service`\.`
- Simple: Restart the PC in the normal way. If this comes back, report it to TGOS.

## Checks that do not change the result

**SB-4, warn: The PC's list of withdrawn start programs is old** Start programs with known flaws may still run. Install TGOS's updates, and run `fwupdmgr update` in Konsole.

**IO-2, warn: The memory protection is not in its strictest setting** For a short moment a device could still reach memory that it had to give back.

**K-7, fail: SELinux, the guard between programs, is not active** Somebody switched it off. A program that was taken over could then do more harm. If the start option selinux=0 or enforcing=0 was added to TGOS, `sudo rpm-ostree kargs --delete=NAME` in Konsole removes it. If not, write `SELINUX=enforcing` in the file /etc/selinux/config. Then restart. Files that were written while it was off may need new labels.

**K-8, fail: Programs lie at predictable places in memory** That makes attacks on them easier. If you added the start options nokaslr or norandmaps, or changed kernel.randomize_va_space, undo that. Then restart.

**K-9, warn: Programs can see more of each other than they should** A limit on what programs may read of each other and of the system is not set. Protected Gaming Mode sets these limits. If you are in it, restart.

**CPU-1, fail: A protection of the processor is missing** The processor does not have it, or it is switched off. If you added the start options nosmep or nosmap, remove them.

**SB-2, warn: A device was checked with a key of its own kind** At the start, the PC checked a device, for example a graphics card, with a key that is not one for starting systems. The start of TGOS itself is in order, so TGOS does not count it. Epic has not said whether it accepts that.

**K-6, warn: A start option was added to TGOS** It does not count in the result. The Advanced view names it and says what it does. If you do not need it, `sudo rpm-ostree kargs --delete=NAME` in Konsole removes it. Then restart.

## Warnings about the hardware

**SOFTWARE-TPM: The security chip looks like a software one** It names a maker (IBM) whose code imitated chips use. That is a sign of a virtual machine, so TGOS does not count it as a real chip.

**AMD-FTPM-ATTEST: The security chip's firmware has a known problem** On Windows it can fail when a game checks it, and the game may then turn off features such as ranked play. Whether it also fails on Linux is not known. Install the newest BIOS from the support page of the PC's or board's maker.

**INTC-302-303: The security chip's firmware may be too old for a game** Activision says that it may need an update for Call of Duty. Install the newest BIOS from the support page of the PC's or board's maker.

**ST-TPM-FAIL: The security chip's firmware has a known flaw** It can give away a secret key by how long it takes to answer (TPM-Fail). Get the update of the TPM's firmware from the PC's maker.

**TPM-REF-CODE: The security chip is missing a security fix** Two flaws of the chip's program became known in August 2026. Somebody with administrator rights on this PC could make the chip vouch for a key that is not in it, so an anti-cheat may refuse this PC. Install the newest BIOS from the support page of the PC's or board's maker. If there is no newer one yet, look again later.

**TPM-REF-CODE-ME: The security chip is missing a security fix** Two flaws of the chip's program became known in August 2026. Somebody with administrator rights on this PC could make the chip vouch for a key that is not in it, so an anti-cheat may refuse this PC. On the support page of the PC's or board's maker, look for the newest BIOS and for an update of "Intel ME" or "CSME", and install what is newer than what the PC has. If there is nothing yet, look again later.

**TPM-REF-CODE-CHIP: The security chip is missing a security fix** Two flaws of the chip's program became known in August 2026. Somebody with administrator rights on this PC could make the chip vouch for a key that is not in it, so an anti-cheat may refuse this PC. Get the update of the TPM's firmware from the PC's or board's maker. If there is none yet, look again later.

**ROCA: The security chip has a weak key** With enough computing power somebody could make software pass as this chip (ROCA), so an anti-cheat may refuse it. No update repairs a key that was made at the factory. Ask the maker of the PC or of the chip for a replacement.

**PREBOOT-DMA: This BIOS is missing a security fix** The maker names this kind of board: a device in the PC could read and change memory before the system starts. Riot's Vanguard may ask for the update before VALORANT starts. Install the newest BIOS from the support page of the PC's or board's maker. Then turn on the setting that the Advanced view names.

**THIRD-PARTY-CA: This PC lets only Windows start with Secure Boot on** TGOS would not start then. In the BIOS settings, look for "Allow Microsoft 3rd Party UEFI CA" or a similar name, and turn it on.

**UEFI-CA-2023: A newer Secure Boot certificate is missing** TGOS starts today. A future version may not start on this PC while Secure Boot is on. Windows Update brings it on most PCs that also run Windows. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Konsole. If that offers nothing, there is no such update for this PC yet. A newer BIOS can bring it too.

**KEK-2023: A newer key for Secure Boot updates is missing** Without it, this PC may no longer get security updates for Secure Boot. Windows Update brings it on many PCs that also run Windows. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Konsole. If that offers nothing, there is no such update for this PC yet. A newer BIOS can bring it too.

**DBX-UEFI-CA: This PC's firmware may refuse to start TGOS** Its list of blocked programs names a certificate that TGOS's start is signed with. With Secure Boot on, TGOS may not start. The Advanced view says what can be done, and what speaks against it.

**DBX-PCA-2011: Windows may not start on this PC with Secure Boot on** The PC blocks the old signature of Windows' start program and does not know the new one. TGOS is not affected. The Advanced view says more.

**DBX-OLD: The PC's list of blocked start programs is out of date** Old start programs with known flaws can still run here with Secure Boot on, and malware could use them. Windows Update brings it on most PCs that also run Windows. In TGOS, run `fwupdmgr refresh` and then `fwupdmgr update` in Konsole. If that offers nothing, there is no such update for this PC yet. A newer BIOS can bring it too.

## Titles, modes and games

- protected: Protected Gaming Mode

- general: General mode

- protected: The PC then starts in Protected Gaming Mode, the mode for games that check the PC's security.

- general: General mode is for work on the system itself. Games that check the PC's security may refuse to start in it. It lasts for one start: the next restart brings Protected Gaming Mode back.

- general: It is off: this is General mode.

- unmarked: It is off: the PC did not start in it.

- verified: Played on TGOS

- open: Opened for Linux, not tried by TGOS

- pending: Not on Linux yet

- windows: Windows only

- unknown: Not known

- verified: A whole match was played on a TGOS PC and recorded.

- open: The publisher has opened a way to play it on Linux. TGOS has no record of a whole match.

- pending: The anti-cheat could run on Linux, but the publisher has not turned it on, or only for Valve's SteamOS. Play these games on Windows.

- windows: The anti-cheat runs on Windows only.

- unknown: What TGOS found is missing or does not agree, so TGOS makes no claim.

- verified: pass

- open: unknown

- pending: fail

- windows: fail

- unknown: unknown

- Secure Boot: SB-1, SB-2, SB-3: It is on, and only software signed with well-known keys started this PC.

- Security chip (TPM): TPM-1, MB-1, MB-2: It is there, and it recorded how this PC started.

- The system's core (kernel): K-1, K-2, K-3, K-4, K-5, K-6, K-10: It is signed, and locked against changes while the PC runs.

- Memory protection: IO-1: It is on: devices cannot read the PC's memory freely.

- Protected Gaming Mode: PM-2: It is on.

- A driver without a valid signature was loaded

- The keys that were added to Secure Boot could not be read

- The PC started with an old boot program that has known security holes

- It shows whether this PC meets the security requirements, as TGOS measured it on this PC. That is not a decision of an anti-cheat's maker or of a game's publisher.

- Whether a game with anti-cheat runs on Linux is decided by its publisher. This page says what TGOS knows about each game. It is no promise that a game lets you play. Proton, which some lines name, is the part of Steam that runs Windows games on Linux.

- Restart into Protected Gaming Mode: it uses the strictest setting.

- Restart the PC in the normal way. If this comes back, the normal start of TGOS has lost a protection setting: in Konsole, run `ujust tgos-restore-parameters`. Then restart.

## How to do it, and when it did not work

- The commands: Open the program Konsole (the dark icon with the sign > in the bar at the bottom), type the command and press Enter. If it asks for your password, nothing is shown while you type it.

- The blue screen: It comes once, right after the restart, and it is not a crash. Take a photo of these lines before you restart. On each of its first three screens press the down arrow once, then Enter: that chooses Enroll MOK, Continue and Yes. Then type universalblue and press Enter, and press Enter once more for Reboot. Nothing is shown while you type, and the keys are those of a US keyboard: on a French one, press Q for the letter a. If no blue screen comes, the key is usually there already. If you left the blue screen without choosing Enroll MOK, run the command again first.

- The blue screen: It comes once, right after the restart, and it is not a crash. The command asks for a password of 8 to 16 characters first: choose one and write it down. When the blue screen comes, press a key within 10 seconds, or the request is dropped. Choose "Change Secure Boot state" with the arrow keys. It asks for three characters of your password by their numbers: type each one and press Enter. At the question "Enable Secure Boot" press the down arrow once for Yes, then Enter, and Enter once more for Reboot. The keys are those of a US keyboard.

- The BIOS settings: They are the PC's own settings (also called firmware setup). Restart the PC and press Del or F2 again and again right after it starts. Some PCs use another key: the manual names it.

- If you do that already, the firmware may show Secure Boot as on and check nothing, as some boards of MSI do. In the BIOS settings, "Image Execution Policy: Deny Execute" or "Secure Boot Preset: Maximum Security" is reported to help. TGOS has not tried that.

- Remove the keys that are named here, and only those:

- Remove added keys that you do not need, but never those of Fedora and Universal Blue:

- The check did not finish. Restart the PC and try again. If this comes back, report it to TGOS.

- Changing the mode did not finish. Restart the PC in the normal way. Then this window shows in which mode it started.

- Changing the mode did not finish. Restart the PC and try again. If this comes back, report it to TGOS.

- The question for the password was cancelled, so nothing was done.

- The system did not allow it. Only somebody who is signed in at this PC itself may do this.

- The system did not allow it. It needs the password of an administrator of this PC. Try again, and type it carefully.

- The PC did not restart: another program does not allow it right now, for example because it installs new firmware. Do not switch the PC off. Wait until that is finished, then try again. Nothing was changed.

- The PC did not restart: another program does not allow it right now, for example because it installs new firmware. Do not switch the PC off. Wait until that is finished, then try again. General mode stays chosen for the next start. If you do not want that, run `sudo tgos mode protected` in Konsole.

- The PC restarts now.
