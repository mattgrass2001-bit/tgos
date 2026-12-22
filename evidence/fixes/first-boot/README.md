# Install and first start, read as a newcomer (2026-12-15)

What an ordinary gamer meets between "I want to try TGOS" and "my game starts", and where such a person can get stuck. Read
on `dev` at c710df5: [docs/install-and-recovery.md](../../../docs/install-and-recovery.md) sections 1 to 3 and 7, the
installer's files ([image/installer](../../../image/installer)), its page before the restart, the boot menu's way back to
the key, `tgos status`'s advice ([src/tgos/policy/checks.py](../../../src/tgos/policy/checks.py)), the Windows pre-check
([tools/check-windows-pc.py](../../../tools/check-windows-pc.py)) and the dashboard's data. Nothing here was tried on a
PC or in a VM: it is a reading (THEORETICAL), and the fixes are UNIT.

## Where someone gets stuck

| # | Where | What the person meets | State |
|---|---|---|---|
| 1 | Getting TGOS | The installer ISO is not published (D-027: "Only the updates are meant to be public"; *later:* the ISO of 0.1.8 is, since 2026-12-16, [D-100](../../../docs/decisions.md#d-100)). A gamer who finds the project has no way to install it without building the ISO in the lab. A path through stock Bazzite (install Bazzite, then `bootc switch` to TGOS's signed address once) is THEORETICAL: `bootc switch` applies the protected parameters (D-027), Bazzite's installer enrolls the same kernel key, and TGOS writes its General entries and update rule at its start, but nobody has tried it, and that first switch is protected by HTTPS only, as in KI-11 | **Prepared (UNIT), E-136**: [tools/switch-from-bazzite.py](../../../tools/switch-from-bazzite.py) writes TGOS's update rule and keys before `bootc switch`, so the first download is checked too ([guide §2.1](../../../docs/install-and-recovery.md#21-from-an-installed-bazzite-instead-of-the-iso), D-063). Left: a VIRTUAL test of it, written as `lab/bazzite-switch-test.sh` and not run yet; publishing the ISO stays the owner's decision |
| 2 | Firmware setup, PC with Windows | `tgos status` and the dashboard send the person into firmware setup for the commonest faults of a new PC (Secure Boot off: SB-1; no TPM: TPM-1; IOMMU off: IO-1), without a word about BitLocker. Changing those settings can make Windows ask for its recovery key, and many PCs have that encryption on without their owner knowing. Of the 10 fixed advices that name firmware setup, only 2 warned; the guide warns once, in section 1 | **Fixed** (E-134): every advice that names firmware setup ends with the warning, once |
| 3 | Windows pre-check | It warns about BitLocker only when it found something to change, and it cannot tell whether BitLocker is on: without administrator rights Windows offers only an undocumented property of Explorer for that, whose values nobody documents | **Left** on purpose: a guess would be worse than the general warning |
| 4 | Starting Windows | The guide says to use the firmware's one-time boot menu each time. Bazzite's `boot-windows` (it sets the firmware's `BootNext` with `efibootmgr` and restarts) was not mentioned. Its Steam variant, `ujust setup-boot-windows-steam`, lets every administrator account change the firmware's boot entries without a password | **Fixed** in the guide (E-134), section 1; `boot-windows` read in Bazzite's source, **[UNTESTED]** on TGOS |
| 5 | Windows starts instead of TGOS | After a firmware update (and, by reports, some Windows updates) Windows is first again. Section 7 had no row for it; the advice was only under MB-2 | **Fixed** in the guide (E-134): a row in section 7 |
| 6 | Secure Boot off during the installation | The installer queues no key and says so only in `/root/tgos-ks-mok.log`; its page before the restart does not come. TGOS then starts with `NOT_MET` (SB-1) and nothing on the screen says so (row 7) | **Fixed (UNIT), E-137**: with Secure Boot off, the graphical installer's page after "Reboot System" and the text installer's page before the installation say how to turn it on without locking TGOS out: the key first (`ujust enroll-secure-boot-key`, the blue screen), Secure Boot last, with the BitLocker warning ([guide §7.2](../../../docs/install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing)). Before that, only the notice at the first login named SB-1 (row 7), and the boot menu of 0.1.8 (unreleased) leads back to the blue screen if Secure Boot was turned on first. No installer has shown the page yet |
| 7 | After the first login | Bazzite's welcome window and Steam come up. Whether this PC meets the requirements is only in the dashboard, which a newcomer does not know about. A PC with the IOMMU off in firmware (common on Intel boards) is `NOT_MET`, and the first sign is a game that does not start | **Fixed** (E-135, D-062, UNIT): one desktop notice at the login when this start does not meet them, with the failed checks; a click on it opens the dashboard |
| 8 | The blue screen after the installation | The wrong answer is preselected, and the password is not on that screen (E-063) | Fixed in 0.1.8 (E-072, E-075): the page before the restart, the key as a file, the boot menu's way back |
| 9 | The clock with Windows | The installer of 0.1.7 put the clock on UTC (E-064) | Fixed in 0.1.8 (E-075) |
| 10 | Boot files of an old Linux | The installer of 0.1.7 stopped after it had changed the disk (E-062) | Fixed in 0.1.8 (E-075) |
| 11 | An administrator without a password | Possible in the installer of 0.1.7 | Fixed in 0.1.8 (E-075) |
| 12 | The guide itself | Sections 6 and 7 are reached through about 100 lines of test history of 0.1.6 and 0.1.7 in section 6. A newcomer looking for "what do I do" reads past records | **Done**: the records of the update tests and the issues of 0.1.6 moved from §6 to a new [§8](../../../docs/install-and-recovery.md#8-how-updates-were-tested-and-issues-of-old-versions) at the end of the guide, 95 lines; §6 points to it, and §7 follows §6's practical part directly. Three links in other documents now point to §8 |

Rows 8 to 11 are in [../real-pc/installer/README.md](../real-pc/installer/README.md) and
[../real-pc/menu/README.md](../real-pc/menu/README.md).

## What was changed (E-134, UNIT)

- `src/tgos/policy/checks.py`: `BITLOCKER_NOTE` and `with_bitlocker_note()`. `evaluate()` ends every advice that names
  firmware setup, in any case, with "If Windows with BitLocker is on this PC, have its recovery key ready first.", unless it already
  warns. One place, so that advices that IO-1 joins (the IOMMU, the firmware's DMA protection) say it once. The fixed texts
  are unchanged, and so are the texts of `measured.py`; the remote verifier's results get the same ending. `_R_PRESHIM`
  (MB-2, K-1) gets it too: it says to start TGOS "not through firmware setup", and also to switch off an agent such as
  Absolute in firmware setup.
- `tests/test_firmware_advice.py`: 10 tests. The 9 that test the warning fail on c710df5, most of them because the
  function is not there yet; the tenth pins the counts of this record. A
  reviewer planted six faults in `checks.py`; the tests caught five, and the sixth (a match of "firmware setup" in
  lower case only) has a test now. Two older tests compared an advice with its fixed text
  and now compare it with the text plus the ending.
- `docs/install-and-recovery.md`: `boot-windows` in section 1, the warning in section 3 and in section 7's row for SB-1,
  TPM-1 and IO-1, and section 7's row "Windows starts instead of TGOS".

## The notice at the login (E-135, UNIT)

- `src/tgos/dashboard/notice.py`, started as `tgos-dashboard --login-notice` by the XDG autostart entry
  `packaging/dashboard/org.tgos.LoginNotice.desktop` (installed into `/etc/xdg/autostart`). It waits up to 180 s for the
  result that `tgos-status.service` writes for this start, uses it only if root alone could have written it and it names
  this start's boot id, and shows one notice through `org.freedesktop.Notifications` if the verdict is `not_met`: "Not met:
  SB-1 (UEFI Secure Boot enabled), IO-1 (...)", at most four names and "and N more". In General mode it says that a restart
  brings Protected Gaming Mode back. A click on it, or its button where the desktop shows one, opens the dashboard. Nothing for
  `met` and `met_on_virtual_tpm`, or without a trusted result; one notice per start and login, and if the desktop's
  notification service never answers, the next login tries again. Why this way and not another:
  [D-062](../../../docs/decisions.md#d-062).
- `tests/test_login_notice.py`: 13 tests; the module did not exist before. PyGObject and the desktop's notification service
  are not in the test container, so `show` was driven with stand-ins for Gio and GLib that record the calls and send the
  service's signals. An independent review (Sonnet) found three planted faults that the first 11 tests missed (another
  notice's click, another action, a met start using up the mark), and that a notice was lost for good when the desktop's
  service was not ready at the login. All fixed: [notice-mutants.sh](notice-mutants.sh) plants nine faults, and the tests
  catch all nine ([notice-mutants.txt](notice-mutants.txt)). Its other findings are in D-062: wording (a click, not only a
  button; `met_on_virtual_tpm`, not every VM), PyGObject imported inside the guard, plain text for a service without markup.

## Not shown

No PC and no VM ran any of this. The notice was never shown by KDE Plasma's real notification service. `boot-windows` was not run on TGOS; it finds Windows by a firmware entry whose name
  begins with "Windows". Whether a given firmware setting makes a given
Windows ask for its recovery key was not tried; the warning is a precaution, as in the guide.
