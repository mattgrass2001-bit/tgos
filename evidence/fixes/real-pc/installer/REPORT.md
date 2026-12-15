> Written on 2026-12-15 by the session that finishes 0.1.8, not by the part's engineer. Paths in it are relative to the repository's root. The state of 0.1.8 is in [docs/status.md](../../../../docs/status.md), and what is still open is in [docs/known-issues.md](../../../../docs/known-issues.md).

# Report for "installer" (0.1.8 work, 2026-12-11)
**The installer's engineer stopped at a usage limit before it wrote a report.** This report was written afterwards, on 2026-12-15, from the engineer's code and its record only:
[README.md](README.md) and the raw files beside it in this folder. It claims nothing that the record does not show. Where the record does not say who or how, this report says so. The independent prover
ran afterwards, on 2026-12-15, without a VM: [prover/PROVER.md](prover/PROVER.md). See [docs/status.md](../../../../docs/status.md) and [docs/known-issues.md](../../../../docs/known-issues.md).

## Summary

The first installation on a real PC (E-062 to E-064) showed four faults of the 0.1.7 installer, and a run in the lab found a fifth. The installer now leaves the PC's clock chip as Windows keeps it
(`image/installer/clock.ks`). It no longer makes an administrator without a password: the graphical page follows a new password rule, and text mode gets a page of its own. After "Reboot System" a
page shows what the blue screen (shim's MokManager) will ask, and the answers; in text mode the same words come before the installation. The kernel's key also lands on the EFI partition as
`TGOS-KERNEL-KEY.cer`, which MokManager's "Enroll key from disk" takes without a password. `shared-efi.ks` was already in both ISOs; it is now shown in the interactive one. An installation in text
mode now starts the desktop (`xconfig --startxonboot`).

Everything was shown in lab VMs (VIRTUAL) with the ISOs of 0.1.7, into which the changed files were put. No ISO with the 0.1.8 image exists, and nothing ran on a real PC. The 25 cases of
`tests/test_installer.py` run the kickstart sections themselves with stand-ins for the chip, `chronyd` and the firmware, and the pages with stand-ins for Anaconda and GTK. They and three changed
tests fail on the old code, and 48 of 48 planted faults were caught.

## Proven (by the engineer)

- VIRTUAL, the fault ([old-chip.txt](old-chip.txt), [old-installer-clock.txt](old-installer-clock.txt), [old-first-start.txt](old-first-start.txt)): the interactive ISO of 0.1.7 wrote UTC into a chip on
  Chicago's time 65 s after the first network answer, again every 11 minutes, and once more in Anaconda's last step. TGOS's first start was six hours ahead for 191 s.
- VIRTUAL, the cause ([README.md](README.md#1-the-clock-chip)): two writers. The kernel writes UTC by itself while `rtcsync` is in `/etc/chrony.conf` (stopping `chronyd` does not end that; setting the
  clock does). Anaconda's `hwclock --systohc --local` writes UTC too, because the installer's own system has no time zone. With the kernel's writing off, the chip went from -6:00 to 0:00 at that step.
  This corrects the record of the real PC, which said that step wrote local time.
- VIRTUAL, the repair ([new-chip.txt](new-chip.txt), [new-installer-clock.txt](new-installer-clock.txt), [new-after-installation.txt](new-after-installation.txt), [new-first-start.txt](new-first-start.txt)):
  with `clock.ks` the chip stayed on -6:00 through 14 minutes of network time. Anaconda's last step still wrote UTC (09:23:15); TGOS's section put local time back 3 s later (09:23:18). The first
  start of TGOS was right; the network corrected it by 2 s.
- VIRTUAL, other cases: the unattended ISO with a chip on Berlin's time ([unattended.txt](unattended.txt)); another time zone in the installer than in the chip ([text-mode.txt](text-mode.txt));
  no network: the chip goes on from Windows' time ([no-network.txt](no-network.txt)); only looking around and "Quit": the chip stays on Windows' time ([another-linux.txt](another-linux.txt), part 1);
  the order of events of the real PC, played by hand: the installer's own clock is wrong for about three minutes, the chip is not touched ([new-order-of-the-real-pc.txt](new-order-of-the-real-pc.txt)).
- VIRTUAL, the password ([01-user-page-of-0.1.7.png](01-user-page-of-0.1.7.png), [02-password-required.png](02-password-required.png)): with 0.1.7 the switch "Require a password" could be turned off and
  the page was complete. Now the switch is on and grey, and "Done", pressed three times, does not leave the page. Anaconda's log names `90-tgos.conf` among the files it read
  ([new-after-installation.txt](new-after-installation.txt)).
- VIRTUAL, the password in text mode ([06-text-mode.png](06-text-mode.png), [text-mode.txt](text-mode.txt)): with "Use password" switched off on Anaconda's page, TGOS's page refused "x" and a password
  that was too short, took a good one, and that one reached `/etc/shadow`.
- VIRTUAL, the page before the restart ([04-page-before-the-restart.png](04-page-before-the-restart.png), [03-a-double-click-stops-here.png](03-a-double-click-stops-here.png)): seen at 1280x800; a double
  click on "Reboot System" stopped on it; "Restart now" works after 5 s. Shown at 09:23:41 ([new-after-installation.txt](new-after-installation.txt)), the PC restarted by itself at 09:53:43
  ([new-chip.txt](new-chip.txt)). With Secure Boot off there is no request, the log says "nothing to say", and the PC restarts two seconds after the click ([no-network.txt](no-network.txt)).
  The unattended ISO showed no page of TGOS ([unattended.txt](unattended.txt)).
- VIRTUAL, the key as a file ([05-the-key-on-the-disk.png](05-the-key-on-the-disk.png), [new-first-start.txt](new-first-start.txt), [README.md](README.md#the-key-as-a-file)): after the blue screen was
  skipped by switching the PC off, "Enroll key from disk", `SYSTEM`, the file, "Continue", "Yes", "Reboot" enrolled the key without a password; TGOS started, `mokutil` listed the key, and
  `tgos status` said `MET_ON_VIRTUAL_TPM`. It also worked at the first blue screen, while the request still waited.
- VIRTUAL, an old Linux's boot files ([new-stale-disk.txt](new-stale-disk.txt), [new-first-start.txt](new-first-start.txt)): with `EFI/fedora/grub.cfg` of a Linux that is gone, the interactive ISO
  replaced the files and installed; TGOS started, and the checksums of Windows' partition and the recovery partition were the same as before. With a Linux that still starts from `EFI/fedora`, the
  installation stopped ([07-another-linux-is-still-there.png](07-another-linux-is-still-there.png), [another-linux.txt](another-linux.txt)), and that Linux, its boot files, Windows and the recovery
  partition kept their checksums.
- VIRTUAL, text mode ([unattended.txt](unattended.txt)): the unattended ISO, which installs in text mode, gives a TGOS that starts its desktop. The run with a person in text mode
  ([text-mode.txt](text-mode.txt)) was made before `xconfig --startxonboot` was added and ended at a text login.
- UNIT ([new-tests-on-the-old-code.txt](new-tests-on-the-old-code.txt)): on the code of `c7d9a44` (where the 0.1.8 work started) all 25 cases of `tests/test_installer.py` fail (14 failed, 11 errors
  because their files are missing), and so do `test_the_defaults_take_the_place_of_the_kickstart_file` and the new
  `test_the_files_for_the_installer_get_the_rights_of_a_system_and_nothing_strange_comes_along` (`tests/test_interactive_iso.py`) and the changed
  `test_the_installer_asks_for_language_keyboard_and_time_zone` (`tests/test_hands_on.py`).
- UNIT ([mutations.txt](mutations.txt), [tools/mutate.py](tools/mutate.py)): 48 faults put into the new files one at a time; every one was noticed by a test.

## Not proven

- A real PC (*needs physical*). The ISOs contained the image of 0.1.7 with the changed files put in by [tools/make-new-iso.sh](tools/make-new-iso.sh) and
  [tools/make-new-unattended.sh](tools/make-new-unattended.sh); `bootc-image-builder` did not run again. No ISO with the 0.1.8 image exists.
- The VMs had no HPET, because with QEMU's HPET `hwclock` cannot read the chip ([hwclock-with-hpet.txt](hwclock-with-hpet.txt)). A real PC has one.
- A clock set by hand in the installer: unit test only (`test_a_clock_that_was_set_by_hand_counts_as_right`).
- If the installation stops between Anaconda's clock step and TGOS's section, UTC stays in the chip (THEORETICAL). Only Anaconda's own steps and the `bootc switch` of `bootc-image-builder` run in
  between.
- The page over RDP; on screens other than 1280x800 inside the installer (800x600 to 3840x2160 were only drawn outside it); in another language (its text is English only); read from a chair.
- That the administrator still needs a password after a person goes back to the user page and changes it (a prover's attack point, not tried).
- An installation by a person in text mode after `xconfig --startxonboot` was added.
- That a person cannot be led to enrol a wrong `TGOS-KERNEL-KEY.cer` (see the menu part, and HANDOFF section 3).
- The automatic installation and a fault inside the page: unit tests with stand-ins for Anaconda (`test_the_page_never_holds_up_a_finished_installation`,
  `test_the_page_comes_after_the_installation_and_its_layout_has_what_the_code_uses`,
  `test_text_mode_says_it_before_the_installation_and_never_waits_without_a_person`), not Anaconda itself.

## Open

- The installer's page and its text-mode words are in English only, in every language of the installer. A decision for the owner (HANDOFF section 7).
- The steps on the page lead through "Enroll MOK" with the password. The way through "Enroll key from disk" is not on the page; it is the menu part's way back.
- Optional, asked by the menu part: one sentence on the page, that the PC shows the way back if the question is missed
  (`image/installer/product/usr/share/anaconda/addons/org_tgos_kernel_key/gui/spokes/kernel_key.py`).
- Anaconda 45.30 in text mode with a network asks "Connect via RDP" or "Use text mode" and stops with an error at either answer. That is Anaconda's own fault, and the 0.1.7 ISO has it too
  ([text-mode.txt](text-mode.txt), first lines). Not repaired.
- The lab's disk failed during the first try without a network (10:51 UTC). That try was thrown away and made again in a new VM ([README.md](README.md#how-it-was-tried)).
- `clock.ks` stops `chronyd` in the installer and sets the clock. The installed TGOS keeps `rtcsync`.

## Needs from others (documents, lab scripts, release test)

Line numbers are those of the tree on 2026-12-15 (`main` merged into the 0.1.8 work); HANDOFF section 4 used those of `35c2bb0`.

- **file:** docs/physical-validation.md; **change:** lines 75-77, after "Confirm it in MokManager at the first reboot (password `universalblue`)." write: "Since 0.1.8 the interactive installer shows the
  questions and the answers on a page after "Reboot System" (in text mode before the installation), and the key also lies on the EFI partition as `TGOS-KERNEL-KEY.cer`
  (a link "record" to `../evidence/fixes/real-pc/installer/README.md#3-the-blue-screen`)." Keep it in one sentence with the menu part's change of the same lines. In the same step, one more check for a PC with
  Windows: after the installation `sudo cat /root/tgos-ks-clock.log` ends with "as the new system expects it", and Windows shows the right time at its next start.
- **file:** docs/architecture.md; **change:** after line 483 ("**[VERIFIED, physical]** (E-063, E-064).") add: "The installer of 0.1.8 adds `image/installer/clock.ks` (the clock chip stays as a Windows
  beside it keeps it), a password rule for users and a page of its own in text mode, a page before the restart with the questions and answers of the blue screen, the kernel's key as
  `TGOS-KERNEL-KEY.cer` on the EFI partition, and `xconfig --startxonboot`. Shown with the 0.1.7 ISOs and the changed files in the lab **[VERIFIED, virtual]** (E-07x,
  a link "record" to `../evidence/fixes/real-pc/installer/README.md`)." Line 481-482 ("the fix, `image/installer/shared-efi.ks`, is not in the 0.1.7 ISO") stays true; add "It is in both ISOs of 0.1.8."
- **file:** docs/final-report.md; **change:** lines 189-193, "Faults that the real PC showed, to be fixed in the next version": the clock (line 191), the password of the kernel key (line 192) and the
  old Linux's GRUB file (line 193) become "repaired in 0.1.8, shown in a VM so far (a link "record" to `../evidence/fixes/real-pc/installer/README.md`)"; line 192 names the menu part's record as well. Line 190
  (the status check) belongs to the status part.
- **file:** DEVELOPMENT.md; **change:** lines 191-193 (on `35c2bb0` lines 290-292), "Faults that the real PC showed, to be fixed in the next version": the clock and the key's password are repaired in
  0.1.8 (VIRTUAL, E-07x); `shared-efi.ks` is in the ISOs of 0.1.8. Lines 246-249 (on `35c2bb0` lines 342-345): the wishes "the kernel key's password must be on the screen", "the clock chip must stay in
  local time" and "TGOS's installer should insist on a password" are done in 0.1.8 (VIRTUAL), open on a real PC. A new log row with the next free number (below).
- **file:** evidence/physical/first-start-2026-12-10.md; **change:** fault 2 (lines 42-46): add "The cause was found later in a lab VM: Anaconda's own `hwclock --systohc --local` writes UTC too,
  because the installer's system has no time zone. Repaired in 0.1.8 (`image/installer/clock.ks`), shown in a VM so far (a link "record" to `../fixes/real-pc/installer/README.md#1-the-clock-chip`)."
  The sentence "as one of its last steps, the local time into the chip" is what the PC's record concluded; keep it, and let the added sentence correct it.
- **file:** lab/image-install-test.sh; **change:** line 65, "--- installer logs": also print `sudo cat /root/tgos-ks-clock.log` and `sudo cat /root/tgos-ks-key-file.log`, and `ls -l
  /boot/efi/TGOS-KERNEL-KEY.cer` with `cmp` against `/etc/pki/akmods/certs/akmods-ublue.der`. The judged result (`judged-install.txt`) should require the line "TGOS: the kernel key is on the EFI
  partition as TGOS-KERNEL-KEY.cer" and a clock line that ends with "as the new system expects it".
- **file:** evidence/README.md; **change:** one index line: "`fixes/real-pc/installer`: the installer after the first real PC (2026-12-11, VIRTUAL, `DEVELOPMENT.md` E-07x): the clock chip, no
  administrator without a password, the page before the restart, the key as a file on the EFI partition, an old Linux's boot files, text mode. `README.md` (the record), `REPORT.md`, the raw logs,
  pictures and `tools/`." (Together with the other parts' folders, which have no line either.)
- **file:** docs/known-issues.md; **change:** at the release: KI-03 (line 16), KI-04 (line 17, together with the menu part) and KI-07 (line 46) move from "on `wip/0.1.8`" to "repaired in 0.1.8,
  VIRTUAL; PHYSICAL open". KI-05 (line 18): `shared-efi.ks` is in the ISOs of 0.1.8.
- **file:** docs/status.md; **change:** line 174, the installer's row: "no report, unfinished" becomes "report written afterwards", and the prover's result once it exists.
- **file:** release test (HANDOFF section 6, step 8): one installation by hand from the interactive ISO of 0.1.8 next to a Windows-like disk ([tools/disk.sh](tools/disk.sh)), with the chip on local time and
  [tools/rtc-watch.py](tools/rtc-watch.py), and one where the blue screen is missed on purpose (the menu part's step).

## Files changed

- image/installer/clock.ks (new)
- image/installer/interactive.ks (`xconfig --startxonboot`, the `%post` for the key file)
- image/installer/product/ (new: `etc/anaconda/conf.d/90-tgos.conf`, the add-ons `org_tgos_kernel_key` and `org_tgos_user_password`)
- lab/image-iso.sh (`clock.ks` in both ISOs)
- lab/iso-interactive-finish.sh (the files of `image/installer/product` into `images/product.img`)
- tests/test_installer.py (new), tests/test_interactive_iso.py, tests/test_hands_on.py
- docs/install-and-recovery.md (the installer's changes since 0.1.8; who wrote these lines is not recorded)
- evidence/fixes/real-pc/installer/

## Proposed DEVELOPMENT.md row

**E-07x | 2026-12-11 | The installer after the first real PC: clock chip, password, the blue screen's answers, the key as a file, text mode (VIRTUAL).** Four faults of the 0.1.7 installer came from
the real PC (E-062 to E-064); a lab run found a fifth. `image/installer/clock.ks` keeps the clock chip as Windows keeps it; a password rule and a page in text mode stop an administrator without a
password; a page after "Reboot System" (text mode: before the installation) shows the blue screen's questions and answers; the kernel's key lies on the EFI partition as `TGOS-KERNEL-KEY.cer`;
`xconfig --startxonboot` starts the desktop after a text-mode installation (record: `evidence/fixes/real-pc/installer/README.md`) | **Works in lab VMs with the ISOs of 0.1.7 and the changed files
put in:** two writers of UTC found, the kernel (`rtcsync`) and Anaconda's own `hwclock --systohc --local`; with `clock.ks` the chip stayed on Windows' time through the installation, also without a
network and when only looking around, and TGOS's first start was right. The password switch is on and grey; in text mode TGOS's page refused a missing and a short password. The page came after
"Reboot System", held a double click, and restarted the PC by itself after 30 minutes; without a request it did not come. The key was enrolled from disk without a password, and `tgos status` said
`met_on_virtual_tpm`. An old Linux's GRUB file no longer stops the interactive ISO; a Linux that still starts from `EFI/fedora` stops it, with nothing changed. 25 new unit tests and 3 changed ones
fail on the old code; 48 of 48 planted faults caught | **Not shown:** a real PC, an ISO with the 0.1.8 image, RDP, other screen sizes inside the installer, other languages (the page is English
only), a person's text-mode installation after the last change, whether a person can be led to enrol a wrong key file. Anaconda's own clock step still writes UTC; TGOS's section corrects it 3 s
later. The engineer stopped before its report; this row was written from its record. Anaconda 45.30's text mode with a network stops with an error (also in 0.1.7).

## Evidence

- `evidence/fixes/real-pc/installer/README.md`: The record: how it was tried, the clock chip, the password, the page and the key file, an old Linux's boot files, text mode, the tests, what is not shown
- `evidence/fixes/real-pc/installer/old-chip.txt`, `new-chip.txt`: The chip, twice a second and at every write, with 0.1.7 and with the change
- `evidence/fixes/real-pc/installer/old-installer-clock.txt`, `new-installer-clock.txt`: The installers' journals, lines about the clock
- `evidence/fixes/real-pc/installer/old-first-start.txt`, `new-first-start.txt`: TGOS's first start after each installer; the second also has the key enrolled from disk and the checksums of Windows' partitions
- `evidence/fixes/real-pc/installer/new-after-installation.txt`: TGOS's installer logs, the configuration files Anaconda read, the page shown
- `evidence/fixes/real-pc/installer/new-order-of-the-real-pc.txt`, `no-network.txt`, `unattended.txt`, `text-mode.txt`, `another-linux.txt`, `new-stale-disk.txt`: the other cases
- `evidence/fixes/real-pc/installer/hwclock-with-hpet.txt`: Why the VMs had no HPET
- `evidence/fixes/real-pc/installer/01-user-page-of-0.1.7.png` to `07-another-linux-is-still-there.png`: The pages
- `evidence/fixes/real-pc/installer/new-tests-on-the-old-code.txt`, `mutations.txt`: The tests on the old code, and the planted faults
- `evidence/fixes/real-pc/installer/tools`: The scripts that made the ISOs, the disk, the VM and the chip's recorder
