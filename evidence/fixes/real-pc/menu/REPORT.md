> Written on 2026-12-11 (the brief, or the part's report); only words about who did what changed since. Paths in it are relative to the repository's root. The state of 0.1.8 is in [docs/status.md](../../../../docs/status.md), and what is still open is in [docs/known-issues.md](../../../../docs/known-issues.md).

# Report for "menu" (0.1.8 work, 2026-12-11)
The part's own report, as it was handed in: converted to Markdown, paths made relative to the repository, and words about who did what changed. **Not checked by the independent test** (it stopped early). See [docs/status.md](../../../../docs/status.md) and [docs/known-issues.md](../../../../docs/known-issues.md).

## Summary

When a PC with Secure Boot does not trust the key of the TGOS kernel, it no longer ends in the dead end of E-063. GRUB now opens a new last entry of the boot menu by itself, "TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel", which says in a few lines what to do; Esc then opens shim's blue key screen. There, "Enroll key from disk" takes the key from TGOS-KERNEL-KEY.cer on the EFI partition, without a password and with Secure Boot on. `tgos bootentries regenerate` writes the entry and keeps that file equal to the image's certificate at every start and shutdown, also on PCs installed before 0.1.8; if the file cannot be written, the service still succeeds. The entry is there only under Secure Boot and while MokManager and the key file are there; it is never the default, leaves an owner's own fallback alone, and asks for a GRUB password if one is set. Everything was shown in VMs only (VIRTUAL). One VM went through the whole story: 0.1.7's dead end, an update, the entry coming by itself, the key enrolled with the keyboard, TGOS starting, and met_on_virtual_tpm in `tgos status` and in remote attestation. That update was the 0.1.7 image plus this section's three files, not the real 0.1.8 image. A normal start now has four more events in PCR 8 and no other change; all 23 checks give the same result as without the new lines, and the policy engine needed no change. 19 single cases in a small VM passed with the boot files of 0.1.7 and again with those of the 0.1.8 image now in the lab. All 71 tests in tests/test_bootentries.py pass, 34 of them new; 39 fail on the old code, and all 27 faults that were put in one at a time are caught. The whole suite gave 1918 passed, 4 skipped. Not shown: a real PC, a start of the whole 0.1.8 image, and its installer. The guide still describes only the way with Secure Boot off; the new text is under "needs". The part's two lab VMs and its scratch folder in the lab are deleted.

## Proven (by the author of the change)

- VIRTUAL, VM from the 0.1.7 LAB qcow2, Secure Boot on, key not enrolled: 0.1.7 ends in the error and then in a menu without a way out (pictures/0.1.7-error.png, pictures/0.1.7-menu-again.png).
- VIRTUAL, same VM after a bootc update to 0.1.7 plus this part's three files: without any key press GRUB falls back to tgos-enroll-key and shows the steps; Esc starts MokManager; the key is enrolled from disk with the keyboard and without a password; the PC restarts and TGOS starts (pictures 1 to 8).
- VIRTUAL, the system after that: mokutil --list-enrolled shows the Universal Blue kernel key, tgos status says MET_ON_VIRTUAL_TPM (after-enrolment.txt).
- VIRTUAL, remote attestation against the lab verifier: met_on_virtual_tpm. A comparison start without the new lines gave the same verdict and the same 23 checks; the only difference was 51 instead of 47 events in PCR 8, with PCR 0-7, 9 and 14 the same apart from the content of custom.cfg itself (attestation.txt).
- VIRTUAL, the entry chosen by hand although the key is there, then Continue boot: the PC restarts and the next start measures like any other (pictures/by-hand.png, attestation.txt).
- VIRTUAL, Secure Boot off: no entry and no fallback, TGOS starts (pictures/secure-boot-off.png, case not-secure).
- VIRTUAL, small VM with the image's own shim, MokManager, GRUB and kernel: GRUB password (wrong one back to the menu, right one shows the text), missing key file, missing MokManager, time over, missed ten-second countdown, repeated Esc, next_entry, the owner's own fallback, greenboot's counter at 2 and 0, damaged kernel, EFI partition without a name, NVMe, two disks, 80x25 text screen. All 19 cases passed with the boot files of 0.1.7 and again with those of localhost/tgos:0.1.8-wip (cases.txt; the judge script rejects five spoiled texts).
- VIRTUAL, the real unit on the real EFI partition: a different file is replaced, a deleted one is written again at shutdown, read-only and full give one journal line and a successful unit, the old file stays whole, no other file changes, nothing lands in /boot without an EFI partition (update-and-key-file.txt).
- General mode once and back works as before in the VM (after-enrolment.txt).
- Unit tests in the lab container: 71 passed with the new code; with bootentries.py and the units of HEAD (0.1.7) 39 failed and 32 passed. Of the 34 new tests 32 fail there; the other two guard unchanged behaviour on a PC without an EFI partition (tests.txt).
- 27 of 27 single faults put into the new code are caught by the tests (tests.txt, part 3).
- Inside localhost/tgos:0.1.8-wip and localhost/tgos:0.1.7: all 71 tests pass, GRUB's own parser accepts the block and rejects three broken copies, systemd-analyze verify accepts both units (tests.txt, parts 4 and 5).
- localhost/tgos:0.1.8-wip already holds exactly this part's final bootentries.py and both units (compared byte for byte in the image).
- Rollback: 0.1.7's program turns a custom.cfg of 0.1.8 into exactly its own file and the other way round; the owner's lines stay (tests.txt, part 7).
- Whole suite on the shared tree at 10:40 UTC: 1918 passed, 4 skipped, none failed, with the other sections' work in progress included.

## Not proven

- Nothing of this ran on a real PC, and no other firmware than OVMF was tried.
- The whole 0.1.8 image was not started and its ISO was not installed by this section. The test system was 0.1.7 plus one layer with this part's three files; from the 0.1.8 image only shim, MokManager, GRUB and the kernel ran.
- The GRUB password, the missing files, two disks, NVMe and the 80x25 screen were tried only in the small VM. Success there means that the TGOS kernel starts a small test program, not the whole system.
- Leaving TGOS (bootc switch to stock Bazzite) with the new block was checked by unit tests only, not in a VM. The existing release test for leaving covers it once it runs with 0.1.8.
- The update in the VM was made with Secure Boot off, because 0.1.7 does not start there without the key. Later starts with the new code ran with Secure Boot on.
- The raw event log of the comparison start (without the new lines) was overwritten by a mistake in our own script. Only the comparison printed while that start was running is kept; attestation.txt says so.
- How Anaconda names an EFI partition that it formats itself was not checked. A plain mkfs.vfat gives no name, and the disk then shows as a path that begins with PciRoot; both forms were tried. On the first real PC Windows' partition is called SYSTEM (read with lsblk).
- That the entry's commands could already be typed on GRUB's command line in 0.1.7 is concluded, not tried.

## Open

- Different from the brief: when the time limit (one hour) is over, the boot menu comes back instead of MokManager. MokManager gives up after ten seconds and the PC would restart for ever. Esc opens MokManager.
- Different from the brief: $cmdpath is always empty in Fedora's GRUB, so the block uses ${fw_path}${cmdpath}.
- A PC that stands at the dead end with 0.1.7 is not helped: the entry and the key file exist only after 0.1.8 has run once or was installed. The old way with Secure Boot off has to stay in the guide.
- If somebody presses a key in GRUB's menu, GRUB switches the automatic fallback off. Then only the title of the entry leads the person there.
- The text must also fit other faults: a damaged kernel file gives the same 'bad shim signature'. The last lines of the text are for that case and say to choose another entry.
- A failed start after an update costs one of greenboot's attempts, as in 0.1.7.
- Root could replace the key file by another certificate. A person at the keyboard would still have to confirm it, and SB-3 would fail; mokutil --import already allows as much.
- Read in the source of shim 16.1, not seen: if one disk in MokManager's list cannot be opened, the list can open the wrong disk. The text says what to do when the file is not there.
- When Fedora ships a shim with the NX flag, try this entry again in a VM: today's shim 16.1-7 and MokManager do not have it.
- Not built on purpose: letting GRUB try the older system before this entry. It would change the running version without telling anybody.
- The cheapest proof on a real PC is the next fresh installation of 0.1.8: choose Continue boot on the blue screen on purpose and follow the steps that the PC then shows.
- In the VM with Secure Boot off systemd-modules-load.service failed, with 0.1.7 as well. It does not come from this section and we did not examine it.
- Lab runs of several sections left __pycache__ folders that belong to root in src/tgos and lab (ignored by git). we did not touch them because they are not clearly this part's; one chown at the end would do.
- log_text uses paths relative to the tree, because it is meant for DEVELOPMENT.md, where home paths are not allowed.

## Needs from others (documents, lab scripts, release test)

- **file:** docs/install-and-recovery.md; **change:** Section 7.2 (line 623), put this before the present text:

The PC does not trust the key of the TGOS kernel, for example because the question on the blue screen was missed, because Secure Boot was off during the installation and is on now, or after a firmware reset. General mode does not help, because it uses the same kernel.

**Since 0.1.8 the PC shows the way out by itself** ([picture](../evidence/fixes/real-pc/menu/pictures/1-the-entry-opens-by-itself.png)). Secure Boot stays on, and no password is needed. If you see the boot menu instead, choose its last entry, "TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel".

1. Take a photo of the steps on the screen, then press **Esc** once.
2. On the blue screen, press any key within 10 seconds. Too late? The PC restarts and shows the steps again.
3. Choose with the arrow keys and Enter. Go by the names; the order can differ:

   | Title of the screen | Choose |
   |---|---|
   | Perform MOK management | **Enroll key from disk** |
   | Select Key (a list of disks) | the disk with the boot files. It has a name such as `SYSTEM`, or shows as a long line that begins with `PciRoot` ([picture](../evidence/fixes/real-pc/menu/pictures/disk-without-a-name.png)). If the next list has no TGOS-KERNEL-KEY.cer: Esc, **Enroll key from disk** again, another disk |
   | Select Key (a list of files) | **TGOS-KERNEL-KEY.cer** |
   | [Enroll MOK] | **Continue** |
   | Enroll the key(s)? | **Yes** |
   | Perform MOK management | **Reboot** |

If the same message comes again after that, the kernel file is damaged: choose the previous version (`ostree:1`) in the boot menu, if there is one. **[VERIFIED, virtual]** ([record](../evidence/fixes/real-pc/menu/README.md))

**If the PC does not show that** (0.1.7 and older, or the key file is missing), turn Secure Boot off for a while: [then the present paragraph from "The way out" on, and its five steps, unchanged]
- **file:** docs/install-and-recovery.md; **change:** Other places in the same file. (1) Lines 210-211: after 'TGOS then does not start' write 'Since 0.1.8 the PC then shows the way back to this blue screen by itself (section 7.2).' (2) Lines 214-215 and line 575 (Secure Boot was off during the installation): 'Turn Secure Boot on and follow the steps that the PC then shows (section 7.2). With 0.1.7 and older do the second part of section 7.2 from step 2 on first, or TGOS will not start.' (3) Line 560, the row about bad shim signature: 'Follow the steps that the PC shows (since 0.1.8), or section 7.2.' (4) Section 5, table of the boot menu (after line 350), one more row: 'TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel | Not a system: the way back to the blue screen about the kernel's key (section 7.2). Since 0.1.8, only with Secure Boot on. Opened by mistake it does no harm: Continue boot on the blue screen restarts the PC'. (5) Section 7.1, 'What stays', next to the enrolled key: 'The file TGOS-KERNEL-KEY.cer on the EFI partition (since 0.1.8). It is the public certificate of the same key; you can delete it.'
- **file:** docs/architecture.md; **change:** After line 210 (the bullet about tgos-bootentries.service) one more bullet: '**The way back to the key screen.** The same block ends with the entry `tgos-enroll-key`. It is not a system: it says what to do when the PC does not trust the kernel's key ("bad shim signature") and starts shim's MokManager. GRUB opens it by itself when the automatic start fails (`fallback`), never instead of it, and shows it only under Secure Boot and while MokManager and the key file are on the EFI partition. A GRUB password, if one is set, is asked for. The two services also keep `/boot/efi/TGOS-KERNEL-KEY.cer` equal to the certificate in the image that starts next. A normal start measures four more commands in PCR 8; a start that opened the key screen ends in a restart and never reaches TGOS ([evidence](../evidence/fixes/real-pc/menu/README.md)).'
- **file:** docs/protected-gaming-mode.md; **change:** Line 259, after 'shows the entries': 'The block ends with one entry that is not a system, `tgos-enroll-key`, the way back to the key screen (install-and-recovery.md section 7.2).' Line 272, after 'you confirm it in MokManager at the first boot': 'If that question was missed, the boot menu leads back to MokManager since 0.1.8 (install-and-recovery.md section 7.2).'
- **file:** docs/physical-validation.md; **change:** Lines 74-75: 'If that step was missed, GRUB refuses the kernel ("bad shim signature"), and since 0.1.8 the PC itself shows how to enroll the key from disk: follow it, or install-and-recovery.md section 7.2.'
- **file:** docs/threat-model.md; **change:** R9 (lines 333-339), one addition: 'Since 0.1.8 TGOS's boot menu has an entry that starts MokManager, and the public certificate of the Universal Blue key lies on the EFI partition for it. It still needs a person at the PC, MokManager asks before it adds a key, a GRUB password (if one is set) is asked for first, and SB-3 fails for every key that does not belong.'
- **file:** lab/image-runtime-checks.sh; **change:** bootentries_check (line 113): the exit code of `tgos bootentries status` does not cover the key file, on purpose. Add a verdict that the output has a line beginning with '  tgos-enroll-key: ' and the line '/boot/efi/TGOS-KERNEL-KEY.cer: up to date'. This change has not been written or run.
- **file:** lab/image-install-test.sh; **change:** Release test of the finished 0.1.8, in this script or by hand: one start in a VM with Secure Boot on where the blue screen is missed on purpose (Continue boot). Expected: the entry opens by itself and the key can be enrolled from disk. This closes the gap that this section never started the whole 0.1.8 image or its installer.
- **file:** lab/image-build.sh; **change:** Optional. Line 177 prints chosen lines of tgos-bootentries-finalize.service: add WantsMountsFor to the list in the grep, because the unit now has WantsMountsFor=/boot/efi.
- **file:** image/installer/product/usr/share/anaconda/addons/org_tgos_kernel_key/gui/spokes/kernel_key.py; **change:** Optional (section installer). Names and source of the key file already agree with this part's. One sentence could go beside 'Write this down now': 'If you miss the question, the PC shows afterwards how to get back to the blue screen.'
- **file:** image/README.md; **change:** Optional. The entry, the key file and the boot menu are described already. Only the list of tests (lines 261-262) could add 'the key entry and the key file' to tests/test_bootentries.py.

## Files changed

- src/tgos/bootentries.py
- image/files/usr/lib/systemd/system/tgos-bootentries.service
- image/files/usr/lib/systemd/system/tgos-bootentries-finalize.service
- tests/test_bootentries.py
- evidence/fixes/real-pc/menu

## Proposed DEVELOPMENT.md row

**A way back to the blue screen about the kernel's key (VIRTUAL).** On a PC that does not trust the key of the TGOS kernel (E-063) nothing in the boot menu led back to the blue screen. TGOS's part of the boot menu now ends with the entry "TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel". GRUB opens it by itself when the automatic start fails; it says what to do, and Esc starts shim's MokManager. `tgos bootentries regenerate` (every start, every shutdown) keeps the public key as `TGOS-KERNEL-KEY.cer` on the EFI partition, also on PCs installed before 0.1.8; "Enroll key from disk" takes it there without a password ([record](evidence/fixes/real-pc/menu/README.md)) | **Works in a VM with Secure Boot on and without the key:** after an update from 0.1.7 the entry came by itself, the key was enrolled from disk with the keyboard, TGOS started, and `tgos status` and remote attestation said met_on_virtual_tpm ([after the enrolment](evidence/fixes/real-pc/menu/after-enrolment.txt), [attestation](evidence/fixes/real-pc/menu/attestation.txt)). A normal start has four more events in PCR 8; all 23 checks are the same as without the new lines, and the policy engine was not changed. 19 single cases in a small VM, among them a GRUB password, missing files, two disks and Secure Boot off, passed with the boot files of 0.1.7 and with those of the 0.1.8 image in the lab ([texts](evidence/fixes/real-pc/menu/cases.txt)). 34 new unit tests; 39 of the 71 in the file fail on the old code, and 27 of 27 faults put in are caught ([tests](evidence/fixes/real-pc/menu/tests.txt)) | Found on the way: Fedora's GRUB never sets `cmdpath`, the folder is in `fw_path`. MokManager gives up after ten seconds, so when nobody is there for an hour the menu comes back and not MokManager; otherwise the PC would restart for ever. A second Esc would close MokManager at once, so the entry waits until no more key comes. **Not shown:** a real PC, a start of the whole 0.1.8 image (the test system was 0.1.7 plus the three changed files), its installer. The raw event log of the comparison start was lost by a mistake; the comparison printed at that time is kept.

## Evidence

- `evidence/fixes/real-pc/menu/README.md`: The record: the whole way in the VM, what every MokManager screen says word for word, the 19 single cases, the measurements, what differs from the plan, the limits
- `evidence/fixes/real-pc/menu/pictures/0.1.7-error.png`: 0.1.7 without the key: bad shim signature; 0.1.7-menu-again.png beside it shows the menu without a way out
- `evidence/fixes/real-pc/menu/pictures/1-the-entry-opens-by-itself.png`: New code: GRUB falls back to the entry by itself and prints the steps. Pictures 2 to 8 beside it are the MokManager screens up to Reboot
- `evidence/fixes/real-pc/menu/after-enrolment.txt`: The running system after the enrolment: mokutil lists the key, tgos status says MET_ON_VIRTUAL_TPM, tgos bootentries status; General mode once and back
- `evidence/fixes/real-pc/menu/attestation.txt`: Remote attestation against the lab verifier: met_on_virtual_tpm, and the comparison with a start without the new lines (four more PCR 8 events, same checks, same verdict)
- `evidence/fixes/real-pc/menu/update-and-key-file.txt`: The update from 0.1.7, the first start of the new code, and the real unit with the key file missing, different, read-only, full, unmounted and without an EFI partition
- `evidence/fixes/real-pc/menu/cases.txt`: The screen texts of the 19 single cases with the boot files of the 0.1.8 image in the lab, the judge's result and the checksums of the boot files
- `evidence/fixes/real-pc/menu/tests.txt`: 71 passed with the new code, 39 failed with the code of 0.1.7, 27 of 27 faults caught, the same tests with GRUB's parser and systemd-analyze verify inside both images, the whole suite, the rollback check
- `evidence/fixes/real-pc/menu/tools`: The scripts that repeat the single cases, the key file conditions, the faults and the comparison of measurements