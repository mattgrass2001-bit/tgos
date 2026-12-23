# Independent review of the changes from 0.1.4 to 0.1.5 (2026-12-08)

Generated from the workflow journal (`wf_0388600f-5d8`): three reviewers who had not written the changes, each followed by a skeptic. The reviewed state is
[changes-0.1.4-to-0.1.5-as-reviewed.diff](changes-0.1.4-to-0.1.5-as-reviewed.diff). Every confirmed finding was fixed before the release was built, with a test where it is about code.

## policy

The verdict logic did not become weaker. In 4,000 identical inputs to 0.1.4 and 0.1.5, only IO-1 changed, and only on lines with iommu=on, iommu=1 or iommu=nopt. We found no way to turn these words into a weaker boot. There is no critical finding.

There is one medium finding. MB-1's new advice is chosen by words in the detail text and picks the wrong text for the verifier's real replay mismatch, for a stale quote, and for a TPM without readable SHA-256 PCRs.

Six low findings remain:
- The undo after a refused restart claims General mode was undone when it had already been armed before.
- 'Protected Gaming Mode in any case' can be false.
- One exception type is not caught in the undo.
- K-2 can never name lockdown=integrity as lost.
- IO-1 still advises enabling VT-d when it is on.
- One text lists iommu=nopt twice.

The restore and delete commands were tried with the real rpm-ostree and work. The boot menu change is sound for measured boot, one-shot selection, greenboot and menu_show_once; this was checked with the image's GRUB configuration and a genuine log, not by booting. All scratch files we wrote in /tmp/rvA were deleted; pytest's own temporary directories under /tmp/pytest-of-root were left.

### POL-1 (medium; skeptic: confirmed, low): src/tgos/policy/checks.py:246-252 (_log_remedy; called at 713 and 717)

MB-1's new advice is picked by words in the detail text, and three real texts get the wrong advice. (a) Remote attestation: for a log that does not replay to the quoted PCRs, the verifier writes 'PCR digest in quote does not match the supplied/replayed PCR values'. That has no 'mismatch', so the HW-2 firmware-bug advice is never shown remotely and the user gets the generic 'Boot through the distribution's shim' text. The text that does contain 'mismatch', 'nonce (extraData) mismatch: stale or replayed quote', tells the user to update the firmware and switch from Pluton to fTPM, which has nothing to do with a stale quote. (b) Local, the TPM exposes no SHA-256 PCRs (inactive bank, the HW-1 cause) but the log has SHA-256 digests: the collector writes 'Replay mismatch in PCR []; unreadable PCR [0, 1, ...]'. The user is told about a PCR that differs and an incomplete firmware log, although nothing differed and the SHA-256 bank is what to check. (c) The log header lists SHA-256 but the events lack it: 'event 1 lacks a sha256 digest' gets the generic shim text, not the SHA-256 bank advice. The docstring says the cause is in the collector's or the verifier's text. Statuses are not affected.

**Shown by:** (a) _log_remedy('PCR digest in quote does not match the supplied/replayed PCR values', True) -> 'Boot through the distribution's Microsoft-signed shim ...'; _log_remedy('nonce (extraData) mismatch: stale or replayed quote', True) -> 'Restart once, without using the firmware's setup ...'. These are the literal strings of src/tgos/tpm/quote.py:130 and :112, which verifier/service.py:670 joins into log_detail. (b) The real collect_local_measured_boot(tests/vectors/fc45-generic/eventlog.bin), run where /sys/class/tpm has no PCRs, then evaluate(): detail 'Replay mismatch in PCR []; unreadable PCR [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14].' -> 'Restart once ... If the same PCR differs after every restart, the log of this PC's own firmware is incomplete ... choose the AMD fTPM instead of Pluton'. (c) The same log with its sha256 digests removed: replay('sha256') raises EventLogError('event 1 lacks a sha256 digest') -> 'Boot through the distribution's Microsoft-signed shim ...'.

**Skeptic:** Partly confirmed by running evaluate() in the tree and in 0.1.4. (b) is new and wrong in 0.1.5: 'Replay mismatch in PCR []; unreadable PCR [0, 1, 2].' now gets the advice about a differing PCR, an incomplete firmware log and Pluton, although nothing differed. (a) The genuine remote replay mismatch, 'PCR digest in quote does not match the supplied/replayed PCR values', contains no 'mismatch', so it still gets the old shim text. The docstring of _log_remedy claims to cover the verifier's text. (c) 'event 1 lacks a sha256 digest' gets the same generic text as 0.1.4, so it is an uncovered case and not a regression. The nonce half of (a) is refuted: VerifierService._admit() already checks the quote with the same nonce and raises VerifierError, so 'nonce (extraData) mismatch' never reaches the log_detail of an appraisal. Severity is low, not medium: no status changes, the detail shows the real cause, the local HW-1 and HW-2 main cases work, and the remaining cases are rare or no worse than 0.1.4.

### MODE-1 (low; skeptic: confirmed, low): src/tgos/mode.py:248-255 (undo_general) and 315

If General mode was already selected before the refused command (first `sudo tgos mode general`, later the dashboard button or `ujust tgos-mode general`), the undo writes the old next_entry=tgos-general-0 back and prints 'the selection of General mode was undone, nothing is changed'. General mode is still armed, so the next ordinary restart goes there. This is the surprise TLO-3 was meant to remove, now with a message that says the opposite.

**Shown by:** grubenv {next_entry: tgos-general-0, boot_success: 1}, systemctl reboot refused, md.main(['general','--reboot',...]): stderr '... the selection of General mode was undone, nothing is changed ...'; grubenv afterwards: b'# GRUB Environment Block\nnext_entry=tgos-general-0\nboot_success=1\n###'.

**Skeptic:** Confirmed with the real md.main(['general','--reboot']) on the test fixture with next_entry=tgos-general-0 set before and the restart refused. stderr says 'the selection of General mode was undone, nothing is changed', but grubenv still has next_entry=tgos-general-0. Restoring the earlier state is defensible, but the new message is false and hides that the next start is General mode.

### MODE-2 (low; skeptic: confirmed, low): src/tgos/mode.py:326

After a refused `tgos mode protected --reboot` the message always says 'the next start is Protected Gaming Mode in any case'. That is false when the default entry is not a protected one (parameters lost, case U2, or stock Bazzite is the default). The same command has just printed a WARNING that says so.

**Shown by:** Fixture system with tgos.mode=protected removed from the BLS entries, restart refused. stdout: 'WARNING: the default boot entry does not carry tgos.mode=protected; Protected Gaming Mode parameters may be missing from this deployment'. stderr: '... the next start is Protected Gaming Mode in any case ...'.

**Skeptic:** Confirmed with the real code. With tgos.mode=protected removed from the boot entries and the restart refused, `protected --reboot` prints the WARNING that the default entry does not carry tgos.mode=protected. It then prints 'the next start is Protected Gaming Mode in any case'. status() for the same fixture says next_boot mode 'unmarked'. The sentence is new in 0.1.5 and contradicts the line before it.

### MODE-3 (low; skeptic: confirmed, low): src/tgos/mode.py:253

undo_general() does not catch subprocess.CalledProcessError, which is what be.remount_rw_private() raises when /boot cannot be made writable. The prepared text 'General mode stays selected ... cancel it with: sudo tgos mode protected' is then lost. The user sees only a mount error, neither that the restart was refused nor that General mode is armed. This needs /boot to become read-only between the selection and the undo (file system error). With a /boot that was read-only from the start, the undo works.

**Shown by:** Real read-only tmpfs as /boot, remounted read-only again when systemctl is called, second remount fails: rc 1, stderr only "error: Command ['mount', '-o', 'remount,rw', ...] returned non-zero exit status 32.", grubenv still has next_entry=tgos-general-0.

**Skeptic:** Confirmed with the real main()/undo_general()/ensure_writable()/remount_rw_private(). Only subprocess.run and is_readonly were simulated, so that /boot turns read-only after the selection and the remount fails. The output is only "error: Command ['mount', '-o', 'remount,rw', ...] returned non-zero exit status 32." and grubenv keeps next_entry=tgos-general-0. The message written for a failed undo is lost, and so is the fact that the restart was refused. It needs a file system error between the two writes, so it is very rare. The handler still misses the exception that remount_rw_private() raises.

### POL-2 (low; skeptic: confirmed, low): src/tgos/policy/checks.py:1019

K-2's list of lost parameters can never contain lockdown=integrity. KernelCmdline.lockdown_level() returns the text 'none', not None, when there is no lockdown=, so `there` is always true. On a default entry that lost both lockdown=integrity and module.sig_enforce=1, K-2 names only module.sig_enforce=1, and the command it prints restores only that one. K-3 names the other, and the ujust recipe restores all, so the user is not stuck.

**Shown by:** appraise(STOCK_ARGV + PROTECTED without lockdown= and module.sig_enforce=, 'local', sig_enforce=False, lockdown='none'): K-2 detail 'effective lockdown=none, module.sig_enforce not enabled', remediation 'The default boot entry has lost module.sig_enforce=1 ... (or sudo rpm-ostree kargs --append-if-missing=module.sig_enforce=1)'. Across 4,000 random cases, no K-2 text listed lockdown=integrity among lost parameters.

**Skeptic:** Confirmed. lockdown_level() returns 'none' (truthy) when there is no lockdown=, so the lockdown=integrity item of the new K-2 list is dead code whenever a command line exists, and without one _restore() returns earlier. With both parameters lost, K-2 names only module.sig_enforce=1, locally and remotely. The effect is small: the printed command is right and enough for K-2, K-3 names lockdown=integrity in the same report, and ujust tgos-restore-parameters restores everything.

### POL-3 (low; skeptic: refuted): src/tgos/policy/checks.py:241-242 (_iommu_remedy)

The docstring says the firmware setup is named only if it may be the cause, but `or not missing` names it whenever no parameter is missing, even if the DMAR/IVRS table is there and the IOMMU has groups. A user with one group in an identity domain is told only 'Enable VT-d / AMD-Vi (IOMMU) in firmware setup', although it is already on. 0.1.4 gave the same useless hint, so this is not a regression, but the new function was written to stop it.

**Shown by:** appraise(STOCK_ARGV + PROTECTED, 'local', iommu_domain_types=['DMA']*5+['identity']) with dmar_or_ivrs_present=True and 6 groups: detail '[runtime] 1 IOMMU groups in identity (passthrough) domains.' -> 'Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart.'

**Skeptic:** The behaviour is as described: one identity group with the DMAR table present gives 'Enable VT-d / AMD-Vi (IOMMU) in firmware setup, then restart.' However, 0.1.4 gave the same firmware hint for the same input, plus an instruction to boot a menu entry that does not exist. It existed before and is not worse, and the reviewer says so too. The detail names the true cause. Only the docstring sentence 'named only if it may be the cause' is too strong.

### POL-4 (low; skeptic: confirmed, low): src/tgos/policy/cmdline.py:445-446, used in checks.py:1161-1162

Cosmetic: the text of allowed words now lists iommu=nopt under 'without effect', and on a line without tgos.mode=protected checks.py still appends ' (or iommu=nopt)'. The user reads it twice, once as 'without effect', although on such a line it is the word that satisfies the passthrough requirement.

**Shown by:** appraise(STOCK_ARGV + ['iommu=pt'], 'local') IO-1 detail: '... and, without effect, amd_iommu=on iommu=on iommu=1 iommu=nopt (or iommu=nopt): iommu=pt ...'

**Skeptic:** Confirmed, cosmetic. On a line without tgos.mode=protected, the IO-1 detail now reads '... and, without effect, amd_iommu=on iommu=on iommu=1 iommu=nopt (or iommu=nopt): iommu=pt ...'. 0.1.4 named iommu=nopt once, so the duplicate is new. 'Without effect' is also wrong for iommu=nopt: the code comment says it has the same effect as iommu.passthrough=0, and on an unprotected line intel_iommu=on iommu=nopt passes IO-1 because of it.

**What held:**

- Status comparison: 4,000 random cases, the same inputs fed to the frozen 0.1.4 source and to the tree in two processes. They covered lines from about 100 words (including quotes, control characters, '--', general/protected/unmarked), damaged runtime values, local and remote mode, unbound and missing logs, all seal states and the five other vectors. Status and basis changed only in IO-1, and only on lines that hold iommu=on, iommu=1 or iommu=nopt. The only details and evidence that changed were IO-1's, the named words in the quote problem of MB-2 and K-6, and K-6's evidence copy of it. No exceptions and no change in the order of checks.
- Turning the three IOMMU words into a weaker boot: comma lists, trailing and leading commas, On/ON/NOPT, IOMMU=on, 01, 2, 1k, noptx, quoted values, repeated words, any order, with iommu=pt/off, iommu.passthrough=1, intel-iommu/amd-iommu spellings, nolapic, acpi=off or initcall_blacklist. Every newly passing line still had iommu.passthrough=0 and only harmless IOMMU words (remote also intel_iommu=on). iommu=on<VT>pt becomes the two words iommu=on and pt, as in the kernel, and a protected line still fails MB-2 on it. IO-2 and K-6 statuses did not change. The TGOS kernel config has CONFIG_GART_IOMMU unset.
- --append-if-missing: its help text and libostree's own function say it does nothing if the key is already there, which would have broken the restore advice for lockdown=none. We ran the real rpm-ostree 2026.3 in a throwaway container with a scratch sysroot: it does append lockdown=integrity behind lockdown=none, so the advice and the recipe work.
- The printed command --delete='acpi_osi="Windows 2020"' really removes the parameter (same rpm-ostree run). Hostile content stays inside shlex quotes and control or non-ASCII bytes are escaped, so it is safe to paste. Values with a backslash or non-ASCII bytes get a command that would not match the entry, but it does no harm.
- Names used in the advice exist: ujust enroll-secure-boot-key and mokutil --export in the 0.1.4 image, ujust tgos-restore-parameters in the tree.
- A started UKI, or a log that is not bound: K-3 and K-4 now point to MB-1 and MB-2. With the data the local collector binds, MB-2 really fails there, so the pointer is right.
- mode.py undo: next_entry set by somebody else ('1'), an empty next_entry= left by GRUB, no next_entry, and a really read-only /boot (private remount) all end with the grubenv as it was. A damaged grubenv is refused before anything changes. With --json, stdout still says 'selected: general' after a refusal, but the exit status is 1, stderr says so, and nothing in the repository uses --json together with --reboot.
- Boot menu time: grub2-script-check accepts the block. In the image, bootupd sets menu/1 first, then come greenboot's set default=1, blscfg, menu_show_once and custom.cfg last, so a requested time other than 1, the one-shot entry and greenboot's fallback are untouched. With the two new PCR 8 measurements ('[ menu = menu -a 1 = 1 ]', 'set timeout=5') added to the genuine tgos-dev-protected log, measured.py reports no anomaly, one kernel load and one command line.
- tests/test_honest_machines.py, test_hands_on.py, test_mode.py and test_bootentries.py: 104 passed.

## image

No critical or medium problem in image/*, the installer fragments or the dashboard. Two low findings, both shown by running the real dashboard code. (1) The new automatic measurement on return can start behind an open 'Restart into ...?' dialog. When it ends it clears the busy state while pkexec is still running, so a second restart request becomes possible. (2) For a snapshot from the future, the banner says the age is not known while the page still says '0 s ago'. The LC_ALL=C change, the three just recipes, the extraction of all 15 parameters, the kickstart Python part, the German kickstart lines and the dashboard's focus logic held. Not tried on a booted system: rpm-ostree kargs (its v2026.3 source was read instead) and real focus changes by a desktop compositor (emulated, because headless cage has no input seat). All scratch files in the WSL distro were deleted and no repository file was changed.

### IMG-DASH-1 (low; skeptic: confirmed, low): src/tgos/dashboard/app.py:285-291 (on_return) together with _run_mode at line 695

The new automatic measurement on return can start while the confirmation dialog 'Restart into General mode?' is open. _run_mode(), which runs after 'Restart now', does not check self.busy; until 0.1.5 it did not have to, because on_mode() checked it before opening the dialog and nothing started in between. Now two commands overlap. The first one to finish, the measurement, calls set_busy(False) while pkexec is still waiting for the password. All buttons and menu actions become usable again, the page is rebuilt, and a second restart request (second pkexec) can be started. Scenario: snapshot older than 15 minutes, the user clicks 'Restart into General', reads 'Save your work first', saves in another program for more than a minute, comes back and clicks 'Restart now' while the measurement runs. Nothing is weakened and the restart itself works, so this is low.

**Shown by:** We ran the real app.py of the tree in the 0.1.4 image (cage headless, fake systemctl taking 1.5 s, fake pkexec taking 3 s, PAGE_OLD_AFTER_SECONDS=3). Headless cage never marks a window active, so is_active() and notify::is-active were emulated, and the dialog response was emitted by the script. Output:
 1.01 DIALOG open
 5.01 on_return -> reload -> on_refresh(interactive=False) -> set_busy(True)
[dashboard] running: systemctl start --no-ask-password tgos-status.service
 5.61 _run_mode ('general',) busy True
[dashboard] running: pkexec /usr/libexec/tgos/tgos-mode general --reboot
 6.65 set_busy(False)   (from the measurement)
 7.51 pkexec still running; busy = False | refresh button sensitive = True | action mode-general enabled = True
 8.01 a second _run_mode -> a second pkexec /usr/libexec/tgos/tgos-mode general --reboot ran in parallel; two 'Boot mode not changed' alerts followed.

**Skeptic:** Confirmed with the real app.py of the tree in the 0.1.4 image (cage headless, libadwaita 1.10). run_command was replaced by timers (1.5 s measurement, 3 s pkexec), PAGE_OLD_AFTER_SECONDS was set to 2, is_active was emulated, and on_return and the dialog response were triggered by script. With the AlertDialog open, on_return() started 'systemctl start --no-ask-password tgos-status.service' (busy True). The 'restart' response then started pkexec in parallel. When the measurement ended, set_busy(False) ran while pkexec was still running: busy False, refresh button sensitive, action mode-general enabled. The focus path is new in 0.1.5. In 0.1.4 only activating the application a second time while the dialog was open could start a measurement then. It stays low: it needs a stale snapshot, a page older than 60 s, and 'Restart now' clicked within the short measurement. The restart itself still works and no check is affected.

### IMG-DASH-2 (low; skeptic: refuted): src/tgos/dashboard/app.py:353 (with src/tgos/dashboard/model.py:996-997)

For the new 'clock was set back' case (ENV-2) the page contradicts itself. The banner says the age of the snapshot is not known, while the verdict card on the same page still says 'measured <a time in the future> UTC (0 s ago)', because fmt_age() clamps a negative age to 0. This is visible while the automatic measurement runs, and stays visible where that measurement is not allowed or is switched off (--no-auto-refresh, inactive or remote session).

**Shown by:** Real code with a snapshot whose generated_at is one hour in the future: stale_reason = 'The clock was set back after the snapshot was taken, so its age is not known.' and the source line = '2026-12-08 17:49:29 UTC (0 s ago)'. fmt_age() computes s = int(max(0, seconds)).

**Skeptic:** The facts are right, but the misleading text is not from this change and is not made worse. The source line (app.py:335 in 0.1.4, 353 now) and fmt_age() with its max(0, ...) clamp are identical in both versions. We ran build_source() of both trees with a snapshot one hour in the future. 0.1.4 gives stale=False, no reason, '0 s'. 0.1.5 gives stale=True, 'The clock was set back after the snapshot was taken, so its age is not known.', '0 s'. So 0.1.4 showed '0 s ago' with no warning at all. 0.1.5 adds the correct warning and, where allowed, an automatic measurement that replaces the snapshot. The leftover '(0 s ago)' in the small dim source line is cosmetic and was there before.

**What held:**

- Hardening script with LC_ALL=C (read, not run as a whole). In the image, bash prints 'Schreibfehler: ...' under de_DE and 'write error: ...' under LC_ALL=C. The self-test runs as a fresh child of PID 1 but executes the same script, so it gets the line too. Process names were already reduced to ASCII with LC_ALL=C, the JSON is written with ASCII escapes, and the Python part gets only ASCII or surrogate-escaped arguments. We found no difference in the result file's format.
- Other readers of translated text in image/files, packaging and src: none found that decides anything. `systemctl show` properties, tpm2-tools output, mokutil and systemd-detect-virt are not translated (there is no German catalogue for mokutil, tpm2 or ostree in the image). Python strerror texts stay English in the command-line tools, because LC_MESSAGES is not set there. We did not trigger the dashboard's systemctl and pkexec error patterns under German; runuser could not open a session in the container.
- 60-custom.just, run with just 1.59.0 and the image's whole justfile (ujust --list, --dry-run and real runs with a fake pkexec). Quoting, $(...), \1 and ${#args[@]} arrive unchanged. tgos-status maps 0, 1 and 3 to success and passes on 2, 126 and 127. SHELL=/usr/bin/bash reaches pkexec, also in the `exec` form. The real pkexec refuses a SHELL outside /etc/shells and accepts /usr/bin/bash.
- sed extracts exactly the 15 parameters that tomllib reads from the image's real 10-tgos-protected.toml, in the same order, including lsm= with its commas. The nvidia-open image has only the same file in kargs.d.
- rpm-ostree kargs --append-if-missing: the help text and libostree's own append_if_missing compare only the KEY (shown with ctypes). rpm-ostree v2026.3, the version in the image, does not use that function: kernel_arg_apply_patching() compares the whole argument with g_strv_contains. A different lsm= or efi= on the entry therefore does not stop the right one from being appended. The option is a string array, so commas are not split. If nothing is missing it changes nothing, and it exits 77 only with --unchanged-exit-77. We read the source; we did not run it on a booted system.
- protected-kargs.ks: We ran the real Python part with fake paths and a fake ostree. On a fresh entry 15+1 parameters are added in one call, a second run adds nothing, with only the bluetooth parameter missing just that one is added, and a failing ostree gives exit 1, so --erroronfail stops the installation as before.
- Bazzite's hardware setup (script read in the image): with bluetooth.disable_ertm=1 on the entry, an ordinary PC has no needed parameter left, so the script does not restart. It still restarts for nomodeset, an hpet or acpi_pm clock source, some Framework models, handhelds and hibernation hardware. That matches the comment's 'ordinary PC'. It runs before systemd-user-sessions, and plymouth-quit and the login screen come directly after that, as on a later start. We found no new PM-2 race for the installation test by reading the units.
- unattended-lab.ks.in plus both appended fragments: parsed without warnings by the installer's own python3-kickstart 3.77 (F45 handler) with lang de_DE.UTF-8, keyboard de-nodeadkeys / 'de (nodeadkeys)' and timezone Europe/Berlin. The locale and the console keymap exist in the image.
- timezone without --utc makes Anaconda write LOCAL to /etc/adjtime, and QEMU's clock is UTC. By that reading the lab VM starts one hour behind until chrony corrects it. We found nothing in the installation or attestation steps that fails because of it: a result stays 'valid' for a clock that is behind.
- Lab scripts that talk to the now German VM (image-install-test, proton-test with proton_dx.py, dashboard-shots, release-all step 5): they evaluate only untranslated output (properties, JSON, exit codes, kernel and audit messages). We found no dependency on a decimal comma or on translated text.
- Dashboard return logic, run with the real GTK/libadwaita of the image and emulated focus changes. There is no loop and no refresh storm: a refused measurement is tried again only after the page is old again. The first start does not measure twice. Focus changes while a command runs are ignored because of busy. The toast appears once per successful measurement. In these runs the scroll position stayed at 900 of 2754 after every rebuild, and the keyboard focus stayed in an open dialog.
- Gio.SubprocessLauncher: spawnv works from PyGObject, pkexec gets SHELL=/usr/bin/bash, and systemctl keeps the user's own SHELL. stdout, stderr and exit codes arrive as before.
- Screenshot mode and --now return early in on_return, so the pictures cannot be rebuilt in between. --status-file and --testing-env-run-dir never start an automatic measurement. We checked these by reading the code, not with a run of dashboard-shots.sh.

## tools

Four real problems, none critical. The one to fix before the 0.1.5 release run is LAB-1: the new 'General-mode entries written again' fact of the leave test always FAILs, because the script cuts each custom.cfg line at 230 characters and the judge looks for a word at the end of a longer line. lab/release-all.sh would stop at step 2.

WIN-1: the Windows check gives the Pluton-to-fTPM and third-party-CA advice without the BitLocker / Device encryption warning. DOC-1: docs/protected-gaming-mode.md promises an automatic return after any update that 'does not come up', but only a failed health check was tested, and the image's own checks do not notice a black screen. WIN-2 (low): every TPM error is reported as a missing SHA-256 bank.

The Windows check otherwise works on this PC, and the fallback script and its judge hold on a real lab log. We found no way to get a false PASS from the new judge code. We did not edit any repository file, and our scratch files are deleted.

### LAB-1 (medium; skeptic: confirmed, medium): lab/release_judge.py:167 (with lab/image-leave-test.sh:65)

The new fact 'back: General-mode entries written again' can never pass on a real run. The judge needs the text tgos.mode=general in the 'back' section, but inspect() prints every line of custom.cfg through `cut -c1-230`. That token is the last word of the long `linux` line (bootentries.py:372 appends it), so it is always cut off. A correct 0.1.5 therefore gets 'leaving TGOS: FAIL', release-test.sh exits 1, and release-all.sh stops after step 2, before the ISOs. The unit test misses this because its hand-written BACK text has a short `linux` line that the script never produces.

**Shown by:** `grep -c tgos.mode=general evidence/M5/0.1.4/leave.txt` gives 0, although the 'before' section is a genuine inspection of a healthy TGOS with both General entries. We ran the real judge_leave on leave.txt with that genuine section appended as the 'back' section, plus rc=0 and the verdict line. Result: 9 facts PASS, 'FAIL  back: General-mode entries written again: TGOS block present', 'RESULT: FAIL (9/10 facts)'.

We also generated custom.cfg with the 0.1.5 bootentries code (fixture of tests/test_bootentries.py) and applied the script's own grep and cut. Token in the file: True. Token after `cut -c1-230`: False. With `cut -c1-2000`: True.

**Skeptic:** Confirmed with the real judge. We took the genuine 'before' section of evidence/M5/0.1.4/leave.txt (a healthy TGOS with both General entries) and appended it as the 'back' section, with rc=0 and the verdict line. Every fact passes except 'back: General-mode entries written again', which is False although its detail says 'TGOS block present'. The cause is in lab/image-leave-test.sh: the custom.cfg lines go through `cut -c1-230`. In the recorded log both `linux` lines are exactly 230 characters long and end inside boot=UUID=. general_options() in src/tgos/bootentries.py appends tgos.mode=general as the last word, so the token never reaches the log (grep count 0 in the whole file). release-test.sh then sets FAILED=1 and exits 1, and release-all.sh (set -euo pipefail) stops before the ISOs. The failure is on the safe side (a false FAIL, never a false PASS), so it is not critical. But the new stage can never pass.

### WIN-1 (medium; skeptic: confirmed, medium): tools/check-windows-pc.py:81-83 and 101-105

The advice that most surely triggers BitLocker recovery is the advice without a BitLocker warning.
(a) 'on an AMD PC that offers both choose the AMD fTPM instead of Pluton' replaces the TPM. Windows then cannot unseal its disk key and asks for the 48-digit recovery key, and the Windows Hello PIN must be set up again.
(b) 'Allow Microsoft 3rd Party UEFI CA' and 'restore the factory keys' change db, KEK or PK. That changes PCR 7, to which BitLocker normally binds on a Secure Boot PC.
The same Pluton advice in src/tgos/policy/checks.py ('log_mismatch') does carry the warning, but this tool is the one that runs on the Windows PC. Many Windows 11 Home PCs also have this encryption on under the name 'Device encryption', so 'If BitLocker is on' in the other two texts does not reach those users. docs/install-and-recovery.md section 1 warns only about Secure Boot settings, not about changing the TPM.

**Shown by:** We ran the real collect() on this PC and changed the facts given to assess().
With PCR 0 different: '... update the firmware, and on an AMD PC that offers both choose the AMD fTPM instead of Pluton.' That is the end of the text, with no BitLocker sentence.
With the CA names removed from db and the digests recomputed: '... Look for 'Allow Microsoft 3rd Party UEFI CA' (or similar) in firmware setup; without it no Linux starts with Secure Boot on.' There is no warning either.
Only the Secure Boot off and SHA-256 bank texts contain 'If BitLocker is on, have its recovery key ready first.' We read the BitLocker effect from the known PCR 7 and TPM binding; we did not change any firmware setting.

**Skeptic:** Confirmed with the real collect() and assess() on this PC. With PCR 0 changed, the advice ends at 'choose the AMD fTPM instead of Pluton.' without any word about BitLocker. Changing to another TPM makes the disk key sealed to the old one unusable, so Windows asks for the recovery key. The same advice in src/tgos/policy/checks.py ('log_mismatch') does carry the BitLocker warning, so its absence here is an oversight in the new tool, which is the one that runs on the Windows PC. The two Secure Boot key texts (third-party CA, factory keys; lines 102-105) have no warning either, although they change what PCR 7 measures. One thing softens this: the last output line points to docs/install-and-recovery.md section 1, which says to have the key ready before changing firmware settings. A person can still act on the printed text alone, and that section does not mention changing the TPM.

### DOC-1 (medium; skeptic: confirmed, medium): docs/protected-gaming-mode.md:273-276

The bold sentence 'After an update that does not come up, the previous version returns by itself [VERIFIED, virtual]' promises more than the script tests and more than the image does. The lab test adds its own required health check that fails on the new version. The delivered image has only one active required check, 02_watchdog.sh, which fails only after a watchdog reset. The DNS check is disabled in greenboot.conf.

An update that a user would call 'does not come up' (black screen, broken graphics driver, the login manager does not start) still reaches multi-user.target and passes the check. Greenboot then marks the start as good, and the system neither restarts nor returns, also not after restarts by hand. The only stated exception is 'hangs before the check', so a person with a black screen waits for something that never happens. The details about the lab run itself (four starts, then back, protected and attested) are true.

**Shown by:** `podman run --rm localhost/tgos:0.1.4`: /usr/lib/greenboot/check/required.d holds 01_repository_dns_check.sh and 02_watchdog.sh, and /etc/greenboot/greenboot.conf has DISABLED_HEALTHCHECKS=("01_repository_dns_check.sh" "01_update_platforms_check.sh"). 02_watchdog.sh exits 0 without a watchdog. greenboot-healthcheck.service is WantedBy=multi-user.target and has no relation to graphical.target.

The lab log /srv/tgos-lab/build/fallback-exp/log.txt shows four 'fail' lines from the lab-only check 50-tgos-lab-fallback.sh, then 0.1.3 'pass'. We did not boot a system with a broken desktop.

**Skeptic:** Confirmed in the image. /etc/greenboot/greenboot.conf disables 01_repository_dns_check.sh and the only wanted check. /etc/greenboot/check/* is empty. The one required check left, 02_watchdog.sh, fails only if a watchdog caused the restart within the grace period of 1 hour after the deployment, and exits 0 without a watchdog. systemd-boot-check-no-failures.service is disabled, and greenboot-healthcheck.service has no relation to graphical.target or the login manager. A new version with a black screen or no login manager that still reaches the health check therefore counts as healthy and does not fall back. The lab test adds its own failing check (50-tgos-lab-fallback.sh), so it proves greenboot's mechanism and not the bold general sentence tagged [VERIFIED, virtual]. The only exception named is a hang before the check. The sentence is new in 0.1.5. The paragraph does say that TGOS adds no check of its own and that the lab failure was on purpose, and step 2 above it gives the manual way back, so the harm is limited to a person relying on a return that does not happen.

### WIN-2 (low; skeptic: confirmed, low): tools/check-windows-pc.py:213-214 (text at 65-68)

Every TPM error code from TPM2_PCR_Read is treated as 'the SHA-256 bank is not in use'. A TPM in failure mode (0x101) or one that is busy (0x922 retry, 0x90A testing) therefore makes the tool state as fact that the SHA-256 registers are not in use. It then tells the person to change the PCR bank in firmware setup, which is wrong advice and can trigger BitLocker recovery. The promised exit status 2 ('the PC could not be read') is not used.

**Shown by:** The real read_pcrs() with an answer of only a header and the code 0x101, 0x922 or 0x90A returns {} each time. assess() then says: 'There is a TPM 2.0, but its SHA-256 registers are not in use. Enable the SHA-256 PCR bank ...'. These were simulated answers; the TPM of this PC answers correctly.

**Skeptic:** Confirmed with the real read_pcrs(). Answers with code 0x101 (failure mode), 0x922 (retry) and 0x90A (testing) all return {}, and assess() then states that the SHA-256 registers are not in use and advises changing the PCR bank. That contradicts the function's docstring ('{} if the bank is not in use') and the documented exit status 2 for a PC that could not be read. It is rare: it needs a failing or busy TPM at that moment, and the text does carry the BitLocker warning. We only simulated the answers, so low is right.

**What held:**

- check-windows-pc.py on this PC (Windows 11, 64-bit Python 3.11, no administrator rights): exit 0, 7 OK and 1 INFO, the same output as evidence/physical/windows-precheck.md. It prints no serial number, user name, path, digest or key, only the graphics adapter names.
- ctypes: all handles are passed as c_void_p objects or byref, HRESULTs fit the default c_int, and the sizes for DISPLAY_DEVICEW, TPM_DEVICE_INFO and TBS_CONTEXT_PARAMS2 are right. The EnumDisplayDevices loop ends and lists both adapters without duplicates. The ACPI table ids have the right byte order (DMAR true, IVRS false on this Intel PC).
- Untrusted log data: 4,000 mutated or truncated copies of this PC's real log (105 KB) through assess() gave no uncaught exception. Huge name, size and path lengths are only clipped slices.
- The db search is by exact variable name, so dbx cannot count as db. Only entries in PCR 7 whose data matches their digest are used, so a truncated or forged db does not count. The names 'Windows UEFI CA 2023' and 'Microsoft Option ROM UEFI CA 2023' do not contain either searched string.
- 'TGOS's shim is signed with both': shimx64.efi of the 0.1.4 image (shim 16.1-7) contains both certificate names, 'Microsoft Corporation UEFI CA 2011' and 'Microsoft UEFI CA 2023'.
- By reading and with changed facts: no TPM, TPM 1.2, a legacy BIOS start, a TPM that answers with fewer than 8 PCRs at a time, and a missing SHA-256 bank give an understandable line and no crash. After fast startup or hibernation the tool asks for the log of the current start (type 0) and compares it with the current PCRs. We could not run Windows 10, a VM or a resumed start.
- Judge on the genuine evidence/M5/0.1.4/leave.txt: FAIL 5/10, because the way back is missing there. It does not skip missing facts.
- Judge fallback on the real lab log (0.1.3 to 0.1.4): PASS 6/6. With the failing starts changed to pass it says FAIL. A run in which the new version never started, or in which the old one did not come back, cannot pass.
- The quoting of the health check through the heredoc and ssh is right: the real log shows the correct version, result and boot id in every line. The wait loop survived four automatic restarts.
- The fallback stage starts again from the --from snapshot after the update stage made its own snapshot. vm-snapshot.sh reverts disk, firmware variables and TPM together, and the later stages revert to m6-protected-VERSION themselves.
- Second restart of the leave test: if ssh still answered from the old system, the judge would see NAME="Bazzite" and say FAIL, never a false PASS.
- Help texts: the sed ranges in release-test.sh, image-update-test.sh, image-leave-test.sh and release-all.sh still print only header comments and include the new stages. bash -n is clean for all lab/*.sh.
- The check for LANG="de_DE.UTF-8" in release-all.sh matches what the installer writes: Anaconda's localization/installation.py in the 0.1.4 ISO writes LANG="{}" with quotes.
- vm-display.py: We read the German key table, the PPM region reader and the until/colour loops and found no error. We did not connect to a VM.
- tests/test_release_judge.py, tests/test_check_windows_pc.py, tests/test_hands_on.py and bench/tests run together in the lab: 86 passed.
