# Round 4: engineers' open items, prover, diff reviews and skeptic verdicts

Generated from the round-4 workflow journal. Paths are relative to the repository root.

## Engineer verdict

**Not closed / notes:**

- By D-008 design, not a defect: removing tgos.mode=protected from the default entry makes PM-2 n/a, and the boot is then judged like any distribution (Epic's 12 + K-6). TGOS's runtime enforcement units do not run then (ConditionKernelCommandLine). Round-3 probe_misc case D therefore stays met_on_virtual_tpm (evidence/fixes/round4/verdict/repro/probe_misc-current.txt). PM-1 (informational) shows WARN 'unmarked'. The lead should state this in the threat model; see doc_changes.
- Remote PM-2 is attester-reported only. A malicious or root-controlled attester can omit the report (giving n/a) or report OK. A remote verifier never sees an /etc mask itself. This is the documented D-008 limit. The TPM-bound part is K-6: a measured systemd.mask= is caught.
- Transient PM-2 FAIL at boot: tgos-status.service (WantedBy=multi-user.target) can take its boot snapshot while plymouthd, which started in the initrd before the capability drop (evidence/M5/tgos-dev-protected.txt), still runs. That FAIL is honest: plymouthd can still write IOMMU group types. It clears once plymouthd exits at the login screen and the snapshot is refreshed. The fix belongs to packaging (protocol engineer): order tgos-status.service After=plymouth-quit-wait.service. Live-tested only without plymouth (the Fedora cloud image has none); the plymouthd case is covered offline (fake root, L4 tests).
- The live validation ran on a Fedora 45 cloud VM (systemd 262-3.fc45, kernel 7.2.11) with the image's CURRENT units and scripts and the current tgos package, not on a TGOS 0.1.2 image. I did not build or install a TGOS VM, because the rules forbid touching podman storage or the lead's VMs. The lead's 0.1.2 image test should re-run lab/image-runtime-checks.sh plus `tgos status` and `tgos attest` on a protected boot.
- Kernel-thread exclusion in the live holder scan is shown only indirectly: on fix4-verdict every kernel thread carries a full CapBnd, yet PM-2 passed. In WSL2 the distro's PID namespace has no kernel threads (evidence/fixes/round4/verdict/userns_holder_check.txt). PF_KTHREAD handling is unit-tested with fake roots.
- K-6 review decisions that the lead may want to revisit, each a one-line move between K6_ADVISORY and the counted set in src/tgos/policy/cmdline.py:
- vfio_pci.ids, ima_appraise=, selinux=0 and enforcing=0 are reported, not counted;
- lockdown=<invalid>, module.sig_enforce=<not enabling> and the kexec look-alike/non-1 values are reported, not counted, because K-3/K-2/K-4 judge those properties;
- proc_mem.force_override=always and debugfs=on still count, although both are the TGOS 0.1.1 kernel's DEFAULTS (CONFIG_PROC_MEM_ALWAYS_FORCE=y, CONFIG_DEBUG_FS_ALLOW_ALL=y). Kernel config is not measured (R14), so on TGOS they are no-ops but count for other kernels.
- F2 (BYOVK, kernel digest not pinned) is not mine and is unchanged (probe_misc case A still met).
- Edits outside my ownership, needed to keep the suite green under D-008: tests/test_boot_path.py (protected_runtime, 2 lines) and tests/test_bootpath_anchor.py (_local, 3 lines) now add pm2_support.enforcement_ok(...) facts to their honest local runtime. Both files are the boot-path engineer's. tests/system/test_suite_regressions.py (_protected_case, 5 lines) belongs to nobody. If the boot-path engineer rewrites those helpers, the local protected-boot tests there fail on PM-2 again; the fix is the same one-line **enforcement_ok(body).

**Interfaces:** 1) policy/checks.py (one definition, D-008)
- EPIC_EAC_V2_CHECKS: the 12 published checks.
- VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + ('K-6', 'PM-2').
- EAC_V2_CHECKS is now an alias of VERDICT_CHECKS.
- VERDICT_NOTE: the new note text.
- eac_v2_verdict() returns {state, failing, not_evaluated, unverified, counted_checks, note}. counted_checks is new and lists VERDICT_CHECKS.
- The dashboard should import VERDICT_CHECKS; protocol's model.py already does via getattr.

2) PM-2 check
- id 'PM-2', title 'Protected Gaming Mode runtime enforcement', requirement 'TGOS-PM-2'. evaluate() always emits it, after PM-1.
- Statuses:
  - n/a, basis 'measured': not a measured protected boot, or no measured cmdline;
  - n/a, basis 'attester-reported': remote, nothing reported;
  - pass/fail, basis 'runtime' locally and 'attester-reported' remotely;
  - unknown: remote report that is incomplete or not an object.
- evidence = {applies, reported, failures: [str], not_reported: [str]}.
- The dashboard should show it in the enforcement group. Basis label 'attester-reported' (L2).

3) K-6
- New title: 'No integrity-weakening or boot-control kernel parameters'.
- FAIL when a counted finding exists; WARN when only not-counted findings exist; PASS; UNKNOWN when there is no measured cmdline (always emitted).
- evidence = {counted: [...], not_counted: [...]}.

4) K-9
- Now checks dmesg_restrict and, on protected boots, ldisc_autoload.
- evidence = {drift: [{sysctl, measured, running}]}.

5) New RuntimeState fields
All default to None ('not reported'). The agent sends them via asdict(collect_runtime()); the verifier keeps them.
- dmesg_restrict: int.
- ldisc_autoload: int.
- sysctl_values: {sysctl_path: running value str or None}. Covers TGOS's measured set, dev/tty/ldisc_autoload and every sysctl.* of /proc/cmdline; capped at 256.
- protected_enforcement: dict, schema 'tgos-pm2-facts/1', collected only when /proc/cmdline contains tgos.mode=protected. Keys:
  - boot_id;
  - hardening: the parsed /run/tgos/protected-hardening.json, or null if absent; hardening_error;
  - sysctl: the parsed /run/tgos/protected-sysctl.json; sysctl_error;
  - pid1_capbnd: hex string;
  - usermodehelper_bset: raw 'lo<TAB>hi' text;
  - rawio_holders: [{pid, comm, starttime, sets: [CapInh..CapAmb], user_ns}], capped at 64; rawio_holders_total; rawio_scan_error;
  - units: {unit: {mask_files: [...], load_state, active_state, sub_state, result, unit_file_state}}; units_error.
- JSON shape: depth ≤ 7, and roughly 200 containers at the holder cap. That is inside service.EVIDENCE_LIMITS (depth 32, 20,000 containers).

6) Image interface read (tolerant of extra keys)
- Hardening file: boot_id, result, iommu_type_lock.active, rawio_holders [{pid, comm, starttime}], problems.
- Sysctl file: boot_id, result, errors.
- A missing boot_id makes PM-2 FAIL with 'written by an older tgos'.

7) collectors.py
- collect_protected_enforcement(root='/').
- collect_sysctl_values(raw_cmdline: bytes, root).
- rawio_holders(root) -> (holders | None, total, error).

8) cmdline.py
- sysctl_path() now returns the kernel's RELATIVE path, with empty components collapsed ('sysctl..kernel.x' -> 'kernel/x'). It returns None for a trailing separator or an empty rest, and never an absolute path. The image's tgos-protected-sysctl uses it, so it now writes the same file as the kernel.
- New: sysctl_assignments(cmd) -> {path: value}; sysctl_word_problem(name); k6_findings(cmd) -> K6Findings(gating, advisory); unit_control_params(cmd); UNIT_CONTROL; RUNLEVEL_WORDS; K6_ADVISORY; IOMMU_NOOPS.
- dangerous_params(cmd) keeps its signature and returns gating + advisory.
- IOMMU_ALLOWED_TEXT now includes 'amd_iommu=on (a no-op)'.

9) Remediation interface
- MB-2 and K-1 call measured.boot_problem_remediation(raw_problem) through getattr. They pass the raw measured.py strings: mb.unbound_events, mb.anomalies, boot_path.problems + consistency, and ima_seal_params entries.
- TPM-1 (remote) uses ctx.tpm_detail. The protocol engineer's tpm_detail() puts the EK problems there; 'does not match' selects REMEDIATION['ek_mismatch'].
- New REMEDIATION keys: 'tamper', 'ek_chain', 'ek_mismatch', 'fw_dma'.

10) Test support
- tests/pm2_support.py provides enforcement_ok(measured_body), hardening_file(), sysctl_file(), with_record() and measured_sysctls().
- Any test that models an honest LOCAL protected boot must add **enforcement_ok(body) to its RuntimeState.

11) Packaging (protocol engineer)
- Add After=plymouth-quit-wait.service to packaging/dashboard/tgos-status.service. Otherwise its boot-time snapshot can show PM-2 FAIL while plymouthd, a pre-drop holder, is still running.

**False-fail risks:** Deliberate: an honest configuration that weakens the system now fails the verdict through K-6, which counts on every distribution, not only TGOS:
- mitigations=off (performance tuning; the lead's example);
- init_on_alloc=0 and hardened_usercopy=off (performance guides);
- clearcpuid=<anything> (e.g. avx512f stability workarounds);
- nousershstk (old applications that crash with shadow stacks);
- nokaslr (profiling or debugging);
- memmap= / mem= (BadRAM workarounds, pmem emulation);
- efi=noruntime (broken firmware runtime services);
- rodata=off, nosmep, nosmap;
- debugfs=on and proc_mem.force_override=always (both are the TGOS kernel's defaults, so harmless there, but they still count);
- the troubleshooting words rd.shell, rd.break, systemd.debug_shell (also rd.systemd.debug_shell, systemd.break), kgdb*/ekgdboc/kdb.*, init=, rdinit=;
- efi=no_disable_early_pci_dma, vfio.enable_unsafe_noiommu_mode, vfio_pci.disable_denylist.

On the protected entry only, any systemd or dracut unit-control word now fails K-6, whatever its value:
- systemd.unit=multi-user.target (a text-mode boot);
- systemd.mask=<some service> (e.g. to speed up boot);
- systemd.wants=, systemd.setenv=, systemd.set_credential= (VM provisioning), systemd.mount-extra=, mount.usr=, rd.cmdline=ask;
- disabling values such as systemd.service_watchdogs=1 or systemd.confirm_spawn=0;
- the SysV words emergency/rescue/single/s/S/1/-s/-b and rd.emergency/rd.rescue (2-5 are allowed);
- any SYSTEMD_* or LD_* environment word.

PM-2 on TGOS protected boots:
- A process started before the capability drop that is still alive at status time fails PM-2. On Bazzite that is plymouthd until the login screen appears, so tgos-status.service's boot-time snapshot can show not_met. Fix it by refreshing after login, and in packaging with After=plymouth-quit-wait.service.
- A zombie from before the drop that was never reaped counts as a holder (fail closed).
- Any measured sysctl changed after boot fails PM-2 in EITHER direction, even to a stricter value such as ptrace_scope 1->2, because D-008 requires the measured values to be in force. Restarting tgos-protected-sysctl or rebooting fixes it.
- These measured sysctl.* words fail PM-2 through 'running value not collected' or the sysctl unit's 'error' result:
  - a word naming no existing sysctl (a typo);
  - a write-only or unreadable sysctl;
  - a multi-value sysctl written with commas instead of spaces.
  Integers are compared the way the kernel parses them, so 02 equals 2.
- An image older than 0.1.2 combined with this tgos fails PM-2: there is no boot_id in the result files ('older tgos'). Not realistic, because tgos ships inside the image.
- If the collector cannot read /proc/1/ns/user, PM-2 fails. This happens only when tgos status runs without root, which it refuses to do anyway.
- Remotely, an agent that reports PM-2 facts incompletely gets UNKNOWN (not_met). An agent that reports nothing keeps n/a, which is no change for 0.1.1 agents.

Other:
- K-6 is now UNKNOWN, and with it the verdict not_met, when a log has no measured kernel command line (e.g. UKI boots). Such boots already fail K-1/K-3, so no genuine vector changes verdict.
- Non-canonical sysctl words on a protected line now fail MB-2 and K-6 (IMG-3).
- Exactly amd_iommu=on is now accepted (fewer false fails). amd_iommu=ON/On, also no-ops, still fail IO-1 (fail closed).
- K-9 is informational, but it now shows WARN for 0.1.1 remote agents (dmesg_restrict not reported) and for any measured sysctl drift.

No new false fails on the honest controls the brief lists, tested remote and local: Bazzite's hardware kargs (K4 set), the NVIDIA and LUKS kargs (K5 set), console=, quiet, rhgb, splash, root=, rootflags=, rw, boot=, ostree=, BOOT_IMAGE, plus common user kargs. Also live: an honest protected boot passes PM-2 on real systemd 262.

**Proposed doc changes:**

- DEVELOPMENT.md: the D-008 numbering collides. DEVELOPMENT.md already has 'D-008 — Epic's Linux path: official launcher and service, no TGOS kernel-parameter change (2026-12-03)', while lead-brief.md names the verdict decision 'D-008: what gates the verdict'. Give the verdict decision its own number (e.g. D-009). My code comments cite 'D-008' as the brief does; replace them if you renumber: src/tgos/policy/{checks,cmdline}.py, src/tgos/status/collectors.py, tests/test_verdict_r4.py, tests/pm2_support.py.
- DEVELOPMENT.md, new decision entry (title: 'What gates the EAC Linux v2 verdict', 2026-12-04), text: 'The eac_linux_v2_platform_requirements verdict counts tgos.policy.checks.VERDICT_CHECKS: Epic's 12 published checks, K-6 and PM-2. Off measured tgos.mode=protected boots PM-2 is n/a, so a distribution that meets Epic's list is judged by the same rules as TGOS. PM-1, K-7, K-8, K-9, IO-2, CPU-1, VIRT-1 and MB-3 stay informational. K-6 reports findings that cannot weaken a boot whose other gating checks pass as a WARN that does not count: vfio_pci.ids (IO-1 counts the IOMMU), ima_appraise= (ignored under Secure Boot; nothing relies on appraisal), selinux=0/enforcing=0 (K-7), lockdown=<invalid> (K-3), module.sig_enforce=<not enabling> (K-2), and kexec look-alikes (K-4). Everything else counts. On protected lines, systemd/dracut unit-control, debug and init-environment words count in every spelling. A remote PM-2 is attester-reported: it can only add a failure, and an agent that reports nothing gives n/a.'
- DEVELOPMENT.md, new E-entry (2026-12-04, round 4 verdict engineer): 'F1, IMG-1 (K-6 and PM-2), IMG-2, IMG-3, L4, FF3-2, FF3-5, FF3-7 and FF3-9 are closed. Evidence:
- regression tests tests/test_verdict_r4.py: 202 fail on the pre-r4 snapshot and pass now (evidence/fixes/round4/verdict/counterfactual-*.txt);
- the reviewers' repros re-run (evidence/fixes/round4/verdict/repro/*-{pre-r4,current}.txt);
- live fix4-verdict, Fedora 45 with systemd 262, the image's units and a VIRTUAL TPM (evidence/fixes/round4/verdict/live/live-fix4-verdict.txt): honest protected boot PM-2 PASS locally and remotely; `systemctl mask` FAIL locally and remotely; measured systemd.mask= K-6 FAIL; dmesg_restrict lowered FAIL; Bazzite's reisub no longer drifts with the 0.1.2 sysctl unit;
- unit suite 924 passed, 1 skipped.'
- docs/requirements-matrix.md line 62: add PM-2 to the list of TGOS check IDs: '(TPM-1, MB-1 … K-9, IO-1, IO-2, PM-1, PM-2, VIRT-1, CPU-1)'.
- docs/requirements-matrix.md, TGOS-K-6 row, Verification column. Replace the text up to 'TGOS K-6.' with: 'Counts in the eac_linux_v2_platform_requirements verdict (round 4). CMDLINE reject list as implemented in src/tgos/policy/cmdline.py (k6_findings):
- lockdown, IOMMU and kexec: lockdown=none; module.sig_enforce=0; iommu=off or iommu=pt; iommu.passthrough=1; intel_iommu=off; amd_iommu=off; iommu.strict=0; sysctl.kernel.kexec_load_disabled=0;
- SELinux: selinux=0; enforcing=0;
- boot control and shells: nokaslr; init=; rdinit=; rd.break; rd.shell; systemd.debug_shell; rd.systemd.debug_shell; systemd.break=; rd.systemd.break=;
- kernel debugger: kgdboc, kgdbwait and every kgdb*/ekgdboc/kdb.* switch;
- memory, CPU and EFI: ima_appraise=off|fix|log; nosmep; nosmap; rodata=off; memmap=; mem=; efi=noruntime; efi=no_disable_early_pci_dma; mitigations=off; clearcpuid=; proc_mem.force_override=always; nousershstk; hardened_usercopy=off; init_on_alloc=0; debugfs=on;
- VFIO: vfio_pci.ids=; vfio.enable_unsafe_noiommu_mode; vfio_pci.disable_denylist;
- the IMA seal parameters (measured.ima_seal_params).
On the protected entry, also every systemd 262 / dracut 111 unit-control, debug and init-environment word, in any spelling ('-' = '_', rd. form): systemd.unit=, .mask=, .wants=, .run=, .run_success_action=, .run_failure_action=, .setenv=, .confirm_spawn, .service_watchdogs, .crash_shell, .crash_chvt, .crash_reboot, .crash_action, .set_credential=, .set_credential_binary=, .default_debug_tty=, .mount-extra=, mount.usr=, mount.usrfstype=, mount.usrflags=, rd.cmdline=; the SysV words emergency, rescue, single, s, S, 1, -s, -b, rd.emergency, rd.rescue; and SYSTEMD_*/LD_* environment words.
Reported but not counted (K-6 WARN with the reason): vfio_pci.ids=, ima_appraise=, selinux=0, enforcing=0, lockdown=<not a level>, module.sig_enforce=<not enabling>, kexec sysctl non-1 values and look-alikes. TGOS K-6.'
- docs/requirements-matrix.md, TGOS-K-6 row, Notes column. Replace '[R6] also recommends … not yet in the implemented list.' with: 'Counted since round 4. A measured parameter that replaces PID 1, enables a kernel debugger, re-opens early DMA or masks the enforcement units defeats the intent of EAC-1/5/6/7/8, although each literal check passes. Off the protected entry the unit-control words are not judged: a distribution may use its own systemd.unit= or systemd.mask=. proc_mem.force_override=always and debugfs=on are the TGOS 0.1.1 kernel's defaults (CONFIG_PROC_MEM_ALWAYS_FORCE=y, CONFIG_DEBUG_FS_ALLOW_ALL=y), but they count because kernel config is not measured (R14).'
- docs/requirements-matrix.md, new row after TGOS-PM-1, with these columns:
- ID: **TGOS-PM-2**.
- Requirement: Protected Gaming Mode runtime enforcement. On a measured tgos.mode=protected boot the IOMMU domain type lock of THIS boot is in force: the result file is of this boot (boot_id), says ok and reports the lock active; CAP_SYS_RAWIO is absent from PID 1's bounding set and from /proc/sys/kernel/usermodehelper/bset; and no live process in the initial user namespace still holds it. tgos-protected-hardening and tgos-protected-sysctl are neither masked nor failed, and every measured sysctl.* value is still in force.
- Source: D-008 (round 4); reviews IMG-1, IMG-2, L4.
- Class: PSD.
- Windows analog: —.
- Linux mechanism: tgos-protected-hardening, tgos-protected-sysctl, status/collectors.collect_protected_enforcement.
- Distribution status: n/a (TGOS only).
- Work: protected-mode config · new engineering.
- Verification: Locally (basis runtime, tgos status as root) FAIL unless all hold; a fact not collected fails. Remotely (basis attester-reported; tgos ≥ 0.1.2 sends RuntimeState.protected_enforcement and sysctl_values): reported failing FAIL, reported OK PASS, not reported n/a ('cannot be proven remotely'), reported incompletely UNKNOWN. It counts in the verdict and is n/a on every other boot. TGOS PM-2.
- Notes: A remote verifier never sees an /etc mask itself. Removing tgos.mode=protected makes PM-2 n/a: the boot is then judged like any distribution (Epic's list + K-6), without TGOS's runtime enforcement. plymouthd, started before the capability drop, fails PM-2 until it exits at the login screen. Lab: live fix4-verdict [virtual].
- docs/requirements-matrix.md, TGOS-K-9 row, Verification column. Append: 'K-9 also checks kernel.dmesg_restrict ≥ 1 and, on protected boots, dev.tty.ldisc_autoload = 0 (set by tgos-protected-hardening). It reports every measured sysctl.* whose running value differs as a WARN that names the key, the measured value and the running value. On protected boots PM-2 fails on such drift.' In the check-to-requirement mapping table, add the row '| PM-2 | TGOS-PM-2 |'.
- docs/threat-model.md, R2, residual bullet 'The drop is **not measured**. …'. Replace with: 'The drop is **not measured**. Root can mask the unit in /etc for a later boot (R10). Since round 4, `tgos status` checks the lock of THIS boot (PM-2, counted in the verdict): the hardening result of this boot (boot_id), PID 1's and the usermode helper's bounding sets, live CAP_SYS_RAWIO holders, and masked or failed units. A remote verifier gets the same facts only as attester-reported data, which can add a failure; an agent that reports nothing gives n/a. A systemd.mask= on the measured line fails K-6, which is TPM-bound.' Replace the bullet 'Processes started before the drop keep the capability (only early-boot units run before it).' with: 'Processes started before the drop keep the capability. PM-2 fails while one is still running; on Bazzite that is plymouthd until the login screen appears.'
- docs/threat-model.md, R10. After 'Remote attestation sees these only as attester-reported.' add: '(check PM-2 since round 4: it can add a failure, never prove absence).' Add a new paragraph: 'Removing tgos.mode=protected from the default entry makes PM-2 n/a by design (D-008). The units' ConditionKernelCommandLine= then skips the IOMMU type lock and the sysctl re-apply, and the boot is judged like any distribution that meets Epic's list. PM-1 (informational) shows the missing marker.'
- docs/threat-model.md §4.1. Add a row: 'T: a measured kernel parameter that replaces PID 1 (init=, rdinit=), enables a kernel debugger (kgdb*), re-opens early DMA (efi=no_disable_early_pci_dma) or controls systemd/dracut (systemd.mask=, systemd.unit=emergency.target, systemd.setenv=, SYSTEMD_SULOGIN_FORCE=1, …) on the protected entry, which GRUB measures into PCR 8 | K-6 counts in the verdict (round 4, F1/IMG-1) | **[MITIGATED]** tests/test_verdict_r4.py (22 genuine-vector cases, 54 unit-control spellings); live fix4-verdict step C'.
- docs/threat-model.md R13 (false failures). Add these bullets:
- 'Honest-but-weakening kernel parameters now fail the verdict through K-6 on every distribution: mitigations=off, init_on_alloc=0, hardened_usercopy=off, clearcpuid=, nousershstk, nokaslr, memmap=/mem= (e.g. BadRAM workarounds), efi=noruntime, rodata=off and the shell/debugger words.'
- 'On the protected entry, any systemd/dracut unit-control word fails K-6 (e.g. systemd.unit=multi-user.target for a text boot).'
- 'PM-2 fails while plymouthd (started before the capability drop) runs, after any change of a measured sysctl (even a stricter value), and for a measured sysctl that does not exist or cannot be read.'
- docs/attestation-protocol.md §5.1, the runtime line. Document the round-4 RuntimeState fields, all optional (null = not reported): dmesg_restrict, ldisc_autoload, sysctl_values {path: value}, and protected_enforcement (schema tgos-pm2-facts/1: boot_id, hardening, sysctl, pid1_capbnd, usermodehelper_bset, rawio_holders, units). The agent sends them only on a boot whose /proc/cmdline claims tgos.mode=protected.
- docs/attestation-protocol.md §5.2, result example. Change the verdict object to: { "state":…, "failing":[…], "not_evaluated":[…], "unverified":[…], "counted_checks":["TPM-1",…,"IO-1","K-6","PM-2"], "note":… }. Extend the 'Check basis' paragraph with: '`attester-reported` (PM-2): the attesting machine's own report about its running state, not bound to the TPM quote. It can add a failure; a pass on this basis says only what the attester claims.'
- docs/attestation-protocol.md §10. Replace the 'EAC v2 verdict … over the 12-check set' bullet with: 'EAC v2 verdict (eac_v2_verdict over VERDICT_CHECKS in policy/checks.py, D-008): Epic's 12 checks (TPM-1, MB-1, MB-2, SB-1, SB-2, SB-3, K-1, K-2, K-3, K-4, K-5, IO-1), plus K-6 (measured command-line integrity; its advisory findings are a WARN that does not count), plus PM-2 (Protected Gaming Mode runtime enforcement; n/a off TGOS protected boots). not_met: any of them fails, is unknown or is missing. met_on_virtual_tpm: none fails but TPM-1 is warn. met: the same on a physical TPM. The result lists the set in counted_checks.' Add a bullet: 'PM-2 (remote) is attester-reported: reported failing gives fail; reported OK gives pass (basis attester-reported); not reported gives n/a ("not reported; cannot be proven remotely"); reported incompletely gives unknown. A remote verifier never sees an /etc mask itself.' Add to the TPM-1 bullet: 'When the AK is bound and the quote verified but the EK chain is incomplete, the remediation names a trust-store gap, not a firmware setting (FF3-2).'
- docs/protected-gaming-mode.md, runtime enforcement section. Add: '`tgos status` and remote attestation report whether this enforcement is in force (check PM-2, counted in the EAC verdict on protected boots): the IOMMU type lock of this boot, no masked or failed enforcement unit, no measured sysctl changed after boot. After `systemctl restart systemd-sysctl` (e.g. `ujust reisub`), run `sudo systemctl restart tgos-protected-sysctl.service` or reboot.'
- Optional hardening suggestion for the image owner (data/protected-kargs.conf). The TGOS 0.1.1 kernel defaults are proc_mem.force_override=always and debugfs fully on (CONFIG_PROC_MEM_ALWAYS_FORCE=y, CONFIG_DEBUG_FS_ALLOW_ALL=y). Consider adding proc_mem.force_override=ptrace (or never) and debugfs=off, after checking them with Proton. Neither change is needed for any check.

## Engineer bootpath

**Not closed / notes:**

- SB-2 WARN for SPDM device authorities (FF3-8) needs the checks.py hook described in interfaces (verdict engineer). Until it lands, SB-2 passes without mentioning the device authority. MB-2 and K-1 are already correct, and the verdict is the same either way because WARN does not gate.
- Display bug in checks.py (verdict owner). The MB-2 PASS path note and the K-1 PASS detail cite mb.boot_apps[1] as GRUB. On the genuine fc45-mokmanager boot they print GRUB at PCR 4 #37, which is MokManager; GRUB is #38. Use boot_path.grub_app / boot_path.summary instead (see interfaces).
- Wording in checks.py (verdict owner): the MB-2 boot-path prefix 'PCR 8 holds a GRUB kernel load that the boot path does not back (GRUB measurements extended after a boot GRUB did not run, ...)' still frames pre-shim firmware events, MokManager and rollback as possible post-boot extension. The problems that follow the prefix are now specific.
- FF3-1 limits that remain by design or by deployment age:
- A remote verifier fails until its own grub-allowlist.json lists the ESP build.
- A rollback into a deployment whose tgos code predates 0.1.2 still fails locally, because old code has no union.
- /etc is per deployment (ostree merge_configuration_from runs only when a deployment is created), so a drop-in written in a newer deployment is invisible after rolling back.
- Once the newer deployment is pruned, only a drop-in helps.
- Not implemented: the reviewer's optional suggestion that the agent upload \EFI\fedora\grubx64.efi so the verifier can repeat the add-grub checks (protocol change).
- Not assigned, but reproduced and still failing: M1. shim 16.1 logs MokPolicy into PCR 14 after MokListTrusted whenever the MokPolicy variable is set (mok.c mok_state_variables: MOK_VARIABLE_LOG, pcr 14). _pcr14_positions treats it as an extra PCR 14 measurement, so it is an anomaly and MB-2 and K-1 fail (ff_matrix-mine.txt M1). It needs a decision on the PCR 14 grammar; not changed in this round.
- Not assigned, source-checked only: after the firmware's boot entries are lost, shim 16.1 fallback.c resets the machine by default when a TPM is present. If the user chooses to continue, or FALLBACK NO_REBOOT is set, it starts the new entry with LoadImage/StartImage. That one boot then measures shim twice and fails K-1/MB-2.
- Only Fedora 45 shim-x64 16.1-7's MokManager is listed. A MokManager from a future shim build, or another distribution's, fails one boot (reboot once) until `refvalues.py add-mokmanager` lists it with that shim entry.
- Not reproducible: none. FF3-1, FF3-3, FF3-4, FF3-6 and FF3-8 all reproduced on /srv/tgos-lab/snap/pre-r4-20261203 (ff_matrix-pre-r4.txt, sk_ff6_pcr4_prefix.txt, sk_ff1_rollback.txt). Note that review-summary.md does contain the skeptic's CONFIRMED verdicts for all FF3 findings.

**Interfaces:** 1. measured.boot_problem_remediation(problem: str) -> str | None
- Accepts each raw problem: boot-path problems, anomalies, ima_seal_params findings.
- Also accepts those strings prefixed by 'protected boot command line not clean: ' or joined with '; '.
- Returns None for strings measured.py did not produce (cmdline.py texts, unbound-event labels).

2. measured.interpret(log, bound_pcrs=None, shims=None)
- New optional `shims` (a ShimAllowlist). It only decides how PCR 4 events before the first allowlisted shim are worded and where they are reported.
- The default is the installed data/reference/shim-allowlist.json.
- Recommended: status/collectors.py collect_local_measured_boot and verifier/service.py appraise pass shims=wk.shims.

3. New MeasuredBoot fields, all with defaults:
- pcr4_boot_attempts: list[(event index, marker)]
- pcr4_preshim: list[str]
- preshim_shim_index
- device_authorities: list[Authority] with variable 'devdb'
- spdm_device_policy: list[str]

4. New BootPath fields: shim_app, mokmanager, grub_app, preboot, and the property summary ('' unless ok).
- checks.py (verdict) should cite boot_path.shim_app.index, boot_path.grub_app.index and boot_path.kernel.index (or boot_path.summary) in the MB-2 path_note and the K-1 PASS detail, instead of mb.boot_apps[0]/[1].
- Problem phrase constants: P_PRESHIM, P_MOKMANAGER, P_GRUB_UNLISTED, P_GRUB_ROLLBACK, P_DIRECT, P_NO_GRUB, P_NO_KERNEL, P_LOADER_AS_KERNEL, P_APPS_AFTER_KERNEL, P_ACTION_ON_PATH, P_ACTION_AFTER_KERNEL, P_MOK_MISSING, P_NOT_GRUB_LOADED, P_PCR9_STUB, P_PCR9_FILES.
- Suggested neutral MB-2 prefix for boot-path problems instead of 'PCR 8 holds a GRUB kernel load that the boot path does not back (...)': "the boot path is not TGOS's shim -> [listed MokManager] -> allowlisted GRUB -> one kernel: ".

5. SB-2 (verdict, FF3-8)
```python
warn = getattr(measured, 'device_authority_warning', lambda *a: None)(mb, wk)
if warn:
    st = WARN if st == PASS else st
    detail += '. ' + warn
```
- Remediation when this is the only reason: 'No action needed for the boot chain; the warning concerns SPDM device authentication.'
- Never FAIL for device authorities, and never count them in K-1 (they are not in mb.authorities).

6. ImaSealParams.ignored: list[str] of no-op findings (known-harmless initcalls, an ima_hash value the kernel rejects).
- Never a finding; K-6 keeps using disables + weakens + protected_only, and may show `ignored` as information.
- New constants: measured.HARMLESS_INITCALLS, measured.HASH_ALGO_NAMES.

7. GRUB allowlist
- grub_allowlist_for(wk) unions the lists when wk uses the installed copy and /run/ostree-booted exists.
- Constants: measured.OSTREE_BOOTED, OSTREE_DEPLOY_ROOT, DEPLOYMENT_GRUB_ALLOWLIST, GRUB_ALLOWLIST_DROPIN_DIR.
- GrubAllowlist.skipped: list[str]; GrubAllowlist.union(primary, extras, vendor_cas); GrubBuild.source; measured.GRUB_REFUSED_OBJECTS (imported by tools/refvalues.py).
- Drop-in format: /etc/tgos/grub-allowlist.d/*.json, same as grub-allowlist.json, and every entry needs the verify-grub fields.
- Protocol (optional): to keep a verifier on a TGOS host from reading that host's deployments, set wk.grubs = measured.GrubAllowlist.load(path) in cli.cmd_verifier.

8. Shim allowlist
- shim-allowlist.json entries may carry "mokmanager": [{authenticode_sha256, files[{path, sha256, size, signed_under}], signed_under, signer, sbat, package_url, package_sha256, package_verified, seen_in, logs, retrieved}].
- wellknown.ShimBuild.mokmanager: tuple; ShimAllowlist.mokmanagers(shim_authenticode_hex) -> frozenset.
- The loader raises on malformed records.

9. tools/refvalues.py
- New: add-mokmanager ROOT --package-url URL --verified TEXT [--seen-in ...] [--log ...] [--allowlist FILE].
- `verify` now checks mokmanager records; with --root it re-hashes and re-verifies them.
- New helpers: is_mokmanager, describe_mokmanager, scan_mokmanagers, shim_vendor_ca_ids.

10. New eventlog constants: tcg.EV_EFI_SPDM_DEVICE_POLICY = 0x800000E3, tcg.EV_EFI_SPDM_DEVICE_AUTHORITY = 0x800000E4, uefi.EFI_DEVICE_SIGNATURE_DATABASE_GUID = 'b9c2b4f4-bf5f-462d-8adf-c5c70ac35dad', uefi.EFI_DEVICE_SECURITY_DATABASE = 'devdb'.

11. Protocol (tests/test_protocol_hardening.py): add "fc45-mokmanager": "not_met" to EXPECTED_VERDICT. Its failing set equals fc45-generic's: K-2, K-3, K-4, IO-1.

12. Image: nothing required. Optionally ship an empty /etc/tgos/grub-allowlist.d with a comment.

**False-fail risks:** Configurations that still fail, deliberately or as known limits:
- FF3-3: any initcall_blacklist on the protected entry other than the 7 known-harmless names still fails MB-2 and K-6, for example a user's other hardware or driver workaround initcall. The remediation names `sudo rpm-ostree kargs --delete=<param>`.
- FF3-6: K-1 still fails on every PCR 4 application before shim. A user who starts TGOS from the firmware's one-time boot menu or through firmware setup fails that boot; a boot option earlier in the boot order that runs and returns fails every boot until the order is fixed. Remediation: boot TGOS directly.
- FF3-4: only Fedora 45 shim-x64 16.1-7's MokManager is listed. A MokManager from a newer shim build fails one boot (reboot once) until add-mokmanager lists it; a MOK request re-created on every boot fails every boot.
- FF3-1: still fails in these cases:
  - remote verifiers whose allowlist lags;
  - a rollback into a deployment whose tgos predates 0.1.2;
  - a newer deployment that was pruned, when no drop-in was added in the booted deployment;
  - a deployment allowlist or drop-in with any malformed entry, which is skipped entirely (fail closed; the file is named in the problem).
- FF3-8: firmware that measures 'devdb' after the PCR 7 separator, or that logs SPDM events for a variable other than 'devdb', fails (anomaly). EDK2 measures devdb together with the Secure Boot variables, before the separator.
- Residuals, not fixed: MokPolicy set (shim logs it into PCR 14) fails MB-2 and K-1; shim fallback's 'continue' path fails once.

No new false-fail on the honest controls:
- the Bazzite hardware kargs (K4) and LUKS+NVIDIA+quiet (K5) are met;
- the bank variants T1-T3 are met;
- console=, quiet, rhgb, splash, root=, rootflags=, rw, boot=, ostree= and BOOT_IMAGE are unchanged code paths;
- the four original genuine vectors keep their exact verdicts and failing sets.

Passes that are new (not false passes, per PFP 1.06 r52):
- EV_OMIT_BOOT_DEVICE_EVENTS, 'Booting to <Boot####> Option' and 'Calling/Returned Ready to Boot' before the first application. They are classified by digest of a fixed string, so no application can hide behind them.
- The genuine MokManager between its own shim and GRUB.

**Proposed doc changes:**

- docs/threat-model.md §R13 'False failures on real firmware', replace the first bullet ('firmware applications (boot menu, setup UI, a failed boot option) measured in PCR 4 before shim fail K-1;') with:
"- firmware applications (boot menu, setup UI, a boot option that ran and returned) measured in PCR 4 before shim fail K-1 and MB-2. Since 0.1.2 both name them 'firmware applications or boot attempts before shim' (PCR 4 order is TPM-bound), not post-boot tampering, and advise booting TGOS directly. The TCG PFP 1.06 boot-manager strings ('Calling/Returning EFI Application from Boot Option', 'Booting to <Boot####> Option', 'Calling/Returned Ready to Boot', EV_OMIT_BOOT_DEVICE_EVENTS 'BOOT ATTEMPTS OMITTED') are recognised by digest: before the first application they are not applications (with EV_OMIT the firmware still measures every application, PFP 1.06 r52 3.3.4.5); after it they are boot attempts;"
- docs/threat-model.md §R13, replace '- PCR 7 event types outside the allowlist (e.g. PFP 1.06 SPDM device events) become anomalies;' with:
"- PCR 7 SPDM device events (PFP 1.06 EV_EFI_SPDM_DEVICE_POLICY / EV_EFI_SPDM_DEVICE_AUTHORITY) are accepted when their digest-bound UEFI_VARIABLE_DATA names the device signature database 'devdb'. Device authorities verified a device, not the boot chain: they are never boot authorities and are shown as an SB-2 WARN (Epic's position unknown). The device policy after the PCR 7 separator, or any other variable under these types, is an anomaly; other PCR 7 event types outside the allowlist remain anomalies;"
- docs/threat-model.md §R13, replace '- optional extra shim measurements can trip MB-2;' with:
"- optional extra shim measurements can trip MB-2: shim 16.1 logs MokPolicy into PCR 14 when that variable is set, and MB-2 and K-1 then fail (round-4 residual). A boot on which shim runs MokManager (a pending MOK request left with 'Continue boot' or its countdown) passes when that MokManager is the one listed with the allowlisted shim build (data/reference/shim-allowlist.json \"mokmanager\"; genuine vector tests/vectors/fc45-mokmanager); any other image logged as MokManager fails MB-2 and K-1 for that boot only, because MokManager consumes the request (reboot once);"
- docs/threat-model.md §R13, replace the GRUB bullet ('- a GRUB build missing from ... until it is listed. ...') with:
"- a GRUB build missing from `data/reference/grub-allowlist.json` fails MB-2 and K-1 until it is listed. bootupd 0.3.2 never downgrades the ESP, so after `bootc rollback`, an older deployment chosen in the boot menu or greenboot's fallback, the ESP can hold a newer GRUB than the booted deployment lists. Since 0.1.2, local status (`tgos status`, the dashboard helper) also accepts a build listed by any installed TGOS deployment (/ostree/deploy/*/deploy/*/usr/lib/tgos/data/reference/grub-allowlist.json) or by /etc/tgos/grub-allowlist.d/*.json, each entry structurally checked; the problem text names the build's Authenticode digest and the bootupd reason. It still fails: after a rollback into a deployment whose tgos predates 0.1.2; after the newer deployment is pruned (an /etc drop-in written in that newer deployment is not visible, since /etc is per deployment); and on a remote verifier until its operator lists the build (verifiers must never prune builds and must list a build before any TGOS release ships it). `lab/image-build.sh` refuses to build an image whose GRUB or shim is not listed;"
- docs/threat-model.md §R13, add a bullet:
"- after the firmware's boot entries are lost, shim's fallback (fbx64.efi) recreates them and resets the machine when a TPM is present (shim 16.1 fallback.c); if the user chooses to continue, that one boot measures shim twice and fails K-1 and MB-2;"
- docs/threat-model.md, table row 'T: keep IMA from sealing through measured kernel parameters (round 3)': in the mitigation cell, replace 'any `initcall_blacklist`' with:
"any `initcall_blacklist` except one that lists only known-harmless CPU-frequency/firmware-framebuffer initcalls (`acpi_cpufreq_init`, `amd_pstate_init`, `intel_pstate_init`, `simpledrm_platform_driver_init`, `sysfb_init`, `efifb_driver_init`, `vesafb_driver_init`: measured.HARMLESS_INITCALLS, round 4 FF3-3)"
and append to that cell:
"An `ima_hash=` value the kernel rejects (not an exact, case-sensitive hash_algo_name, e.g. `SHA256`) is a no-op (v7.3.5 hash_setup()/match_string(): IMA keeps CONFIG_IMA_DEFAULT_HASH) and is not reported."
In the status cell, add 'tests/test_bootpath_r4.py (FF3-3)'.
- docs/threat-model.md, wherever local status (`tgos status`) is described, add:
"Local status is the root-run appraiser's view: it also trusts /etc/tgos/grub-allowlist.d/*.json, which root controls like everything else on the machine; remote attestation never reads it."
- docs/attestation-protocol.md, in the MB-2/K-1 boot-path description, change 'shim -> allowlisted GRUB -> kernel' to:
"shim -> [the MokManager listed with that shim build, only when a MOK request was pending] -> allowlisted GRUB -> exactly one kernel (round 4)"
and add:
"SPDM device authorities (PCR 7, PFP 1.06) are reported as an SB-2 WARN and are never boot authorities."
- DEVELOPMENT.md, add an evidence entry (next E-number):
"E-0xx (round 4, 2026-12-04): genuine MokManager boot. Throwaway VM fix4-bp-mokmgr (Fedora-Cloud-Base-Generic-45-1.4 overlay, OVMF Secure Boot, swtpm), deleted afterwards. A pending MOK request (mokutil --import of a throwaway key with a hash file), no key pressed: MokManager's 10-second countdown expired, the boot continued, and MokNew/MokAuth were consumed. PCR 4: shim 16.1-7 #31 (9d5c8223...), MokManager #37 (e451b44e...: the Authenticode digest of the rpm -K verified shim-x64-16.1-7 mmx64.efi, byte-identical in both TGOS 0.1.1 images), GRUB 2.12-81 #38, kernel #104. Vector: tests/vectors/fc45-mokmanager. Logs: evidence/fixes/round4/bootpath/r4b/vm_mokmanager.log, fc45-mokmanager-serial.txt, dump_fc45-mokmanager.txt."
- DEVELOPMENT.md (decision log), if the lead agrees, record:
"Round 4 bootpath: (a) FF3-3 uses an allowlist of harmless initcalls, not a denylist of security-relevant ones (a missed security initcall would be a false pass); (b) EV_OMIT_BOOT_DEVICE_EVENTS and the PFP 1.06 boot-manager strings before the first PCR 4 application are not applications (PFP 1.06 r52 3.3.4.5 and Tables 9/29/30); (c) local status unions the installed deployments' GRUB allowlists and /etc drop-ins on ostree; remote verifiers do not."

## Engineer protocol

**Not closed / notes:**

- The lab's running tgos-verifier.service (port 8080, the lead's) still runs with MemoryMax=infinity. I did not touch it, as required. The cap applies once the lead restarts it with the round-4 lab/verifier-start.sh, which stops and restarts that unit. The image and packaging ship no verifier unit, so nothing else needed MemoryMax.
- Per-client limits are still missing (documented residual, threat-model 4.5). With a public EK certificate one client can still occupy all 16 connection slots, all 1,024 open-session slots for 120 s, or both appraisal slots for up to 60 s. Memory is now bounded; occupancy is not.
- IMA parser cost (src/tgos/eventlog/ima.py, bootpath's file): about 300 bytes of Python objects per entry. I bounded it in the verifier (300,000-entry cap; worst +123 MiB per appraisal, measured). Making ImaEntry use __slots__ would cut it further; that is a bootpath change, not mine.
- FF3-2 has not been observed on a physical Tiger Lake / Emmitsburg / Mule Creek Canyon machine: no such EK certificate is available. As in the reviewer's repro, the chain was proven from the genuine P_TGL/P_EBG/P_MCC issuing CA certificates (hash-pinned Microsoft TrustedTpm set) to the pinned OnDie root.
- The TPM-1 'trust-store gap' remediation text belongs to the verdict engineer. My interface (EK chain problems in TPM-1's detail via service.tpm_detail) is in place, and their checks.py already keys on it ('does not match' gives ek_mismatch, otherwise ek_chain).
- The GTK rendering changes in app.py (gating badge, Signed lifetime and Virtualization rows, legend entry, new CSS) were compiled and checked by the packaging test, but not screenshot-tested under GTK in this round. The view-model they render is fully unit-tested.
- Housekeeping: evidence/fixes/round4/protocol/genuine_request_stats.py from the stopped first run was overwritten by my re-derived script of the same name. That run's output (genuine_request_stats.txt, 23:31) is kept, and its numbers match mine (127,496 B, depth 6, 32 containers, 340 separators, 548 quotes, IMA 45,928 base64 chars). unit-suite-baseline.txt is also from the first run.
- The verifier stores whatever JSON types an attester sends into the RuntimeState fields it knows, without type checks (behaviour unchanged). The verdict engineer's PM-2 code must type-check attester-reported values; their current code has an UNKNOWN branch for a malformed report.

**Interfaces:** DASHBOARD <- VERDICT: dashboard/model.py reads tgos.policy.checks.VERDICT_CHECKS, the tuple of check ids that gate eac_v2_verdict. The verdict engineer defined it as EPIC_EAC_V2_CHECKS + ("K-6","PM-2"); the shared repo resolves exactly those 14. If the name ever disappears, the dashboard asks eac_v2_verdict (every id offered as FAIL; gating = failing + not_evaluated), so keep D-008's rule that a missing gating check is not_evaluated. Keep the PM-2 and K-6 check ids as they are (tiles 'cmdline_integrity' -> K-6, 'enforcement' -> PM-2; PM-2 sits in GROUPS 'mode').

VERIFIER -> VERDICT (FF3-2): EvalContext.tpm_detail = service.tpm_detail(ek_result) = "TPM: <manufacturer> <model>", plus, when ek_result.ok is False, ". EK certificate chain not established: " + "; ".join(ek_result.problems). Problem strings are unchanged: "EK certificate public key does not match the TPM's endorsement key", "no trusted issuer found for <issuer>", "<subject> lacks BasicConstraints", "<subject> is not a CA", "certificate chain too long", "trust anchor <label> is not currently valid", plus the new "intermediate <label> is not currently valid". checks.py's TPM-1 remediation ('does not match' -> ek_mismatch, otherwise ek_chain) matches this.

RuntimeState: unchanged mechanism. The agent sends dataclasses.asdict(collect_runtime()); the verifier passes every key RuntimeState declares into RuntimeState(**...). New fields must default to None. Values are attester-supplied JSON of any type, so PM-2 must type-check them.

New public helpers: service.result_lifetime(result, now=None) -> ("valid"|"expired"|"invalid", text); service.RESULT_MAX_LIFETIME=86400; service.json_body_problem/parse_request_json/JsonLimits/SESSION_LIMITS/EVIDENCE_LIMITS; service.MAX_SESSION_BODY=1 MiB, MAX_BODY=32 MiB (evidence), MAX_APPRAISALS=2, APPRAISAL_WAIT=60, MAX_OPEN_SESSIONS=1024, MAX_IMA_ENTRIES=300000; service.VerifierBusy (503). Verifier(..., max_appraisals=2, max_open_sessions=1024). evidence.Evidence.from_dict(d).

CLI: `tgos verifier --max-appraisals N --max-open-sessions N`. `tgos verify-result` exits 1 also for a missing or invalid expires_at. `tgos status --json` last_attestation_check gains "lifetime", "lifetime_text", "current".

HTTP: new 411 (no Content-Length); 413 per endpoint (sessions 1 MiB, evidence 32 MiB); 404 for unknown paths, body drained and never parsed; 400 before buffering when an evidence path names no open session; 400 when the pre-scan refuses a body (json.loads never runs); 503 with Retry-After: 5 for the session cap and for an appraisal slot not free within 60 s (session left open). GET /v1/verifier adds max_appraisals, max_open_sessions and max_body {session_request, evidence}.

ekcert: TrustStore.lenient_intermediates / verify_lenient() / usable_lenient(); LenientIntermediate; parse_lenient_intermediate(); load_pinned_index(); find_pinned_index(). They rely on data/tpm-roots/index.json fields format, files[].file, files[].sha256, files[].lenient and files[].kind, all unchanged. Call verify_lenient() after adding anchors (add_dir and cmd_verifier do).

Dashboard: CLI flag --testing-env-run-dir (dev only; honours TGOS_RUN_DIR as UNTRUSTED test data). gather(..., env_run_dir=False). sources.read_root_json(path) -> (data, error, refusal). Inputs.status_refused / Inputs.source_notes; source kind 'testing'. AttestationView.expires_at/expires_at_text/lifetime/lifetime_text/lifetime_status/current/platform_virtual/virtualization_text; VerdictView.gating/untrusted_source; PlatformView.note; legend()['gating']; model.GATING_TEXT and VIRT_NOT_REPORTED.

lab/verifier-start.sh: optional env VERIFIER_UNIT (default tgos-verifier), VERIFIER_STATE (default $LAB_ROOT/verifier), VERIFIER_MEMORY_MAX (default 2G); the unit gets MemoryMax, MemorySwapMax=0, Restart=on-failure, RestartSec=2.

**False-fail risks:** 1. Body and structure caps. No honest agent request comes near them. The largest admitted session request is 373 KB, against a 1 MiB cap. The largest genuine lab evidence is 127 KB and a genuine ima_policy=tcb request is 4.1 MB, against a 32 MiB cap. The structure limits are about 10x a 512-IOMMU-group machine and at least 625x the largest genuine evidence. What could be refused: a future RuntimeState field with very long lists, a machine with more than ~5,000 IOMMU groups, or a non-TGOS client that sends raw non-ASCII UTF-8. The refusal names the limit.
2. The 300,000-entry IMA cap cannot refuse a sealable list: a SHA-2 ima-ng entry is at least 88 bytes, so 32 MiB holds at most ~286k. A SHA-1 ima-ng list of very short names could reach ~340k entries, but SHA-1 lists can never seal anyway (MB-2 already fails for them).
3. Capacity refusals (503). Two appraisals run at once; others wait up to 60 s. A normal appraisal takes well under a second; a 30 MiB one a few seconds. More than 1,024 sessions opened within 120 s also gets 503 with Retry-After. Neither is a verdict, but an agent does not retry by itself.
4. PROTO-2, deliberate. Every saved result from an older TGOS verifier (no expires_at) is now NOT CURRENT: verify-result exits 1, tgos status says NOT CURRENT, and the dashboard shows FAIL and stops using it for games. This includes the 74 legacy lab results and the dashboard fixtures. Results are current for 600 s by THIS machine's clock. A machine whose clock runs more than 10 minutes ahead of the verifier's sees fresh results as EXPIRED (dashboard and tgos status show WARN; verify-result exits 1). The lab guests were ~6 h behind, which causes no false expiry. The local verdict is never affected.
5. PROTO-3: the dashboard refuses /run/tgos/status.json unless the file and its directory are root-owned and not group/other-writable. I checked that every TGOS unit (tgos-status, tgos-attest, tgos-mok-check, tgos-protected-sysctl) runs as root with no User= or DynamicUser=, and that every creator of /run/tgos uses 0755 (tmpfiles, RuntimeDirectoryMode=0755, `mkdir -m 0755`). An administrator who chmods /run/tgos to 0777, or a non-root writer, would make the dashboard show NO DATA with an explaining error. That is intended.
6. Dashboard D-008 and L1, display only: older status files without a PM-2 row show 'Not determined: PM-2' (verdict status WARN). A physical-TPM 'met' result whose attester reports a hypervisor (VIRT-1 WARN) is now shown as a warning instead of PASS.
7. lab/verifier-start.sh MemoryMax=2G with no swap: if a burst ever exceeded 2 GiB, the verifier would be OOM-killed (in-flight requests fail) and restarted after 2 s. The measured worst bound is 822 MiB; the live worst was 781 MiB.
8. FF3-2 only adds acceptance after verification. A TPM-supplied non-strict certificate is now ignored instead of refusing the session, so no honest configuration gets worse.

**Proposed doc changes:**

- docs/attestation-protocol.md, section with the endpoint table (lines ~40-46). In the table row `GET /v1/verifier` add: 'also max_connections, max_appraisals, max_open_sessions, max_body {session_request, evidence}'. Replace the paragraph 'Body limit 32 MiB (the evidence carries the IMA list; larger bodies are refused with HTTP 413); session TTL 120 s; sessions are single-use.' with: 'Request bodies are limited per endpoint, and the path is routed before any byte of the body is read or parsed (review PROTO-1): POST /v1/sessions at most 1 MiB, POST /v1/sessions/<id>/evidence at most 32 MiB (the IMA list). A larger body gets 413 (drained, not buffered, up to 4x the limit so the client reads the reason). An unknown path gets 404 without being parsed, a request without Content-Length 411, and evidence for a session that is not open 400 before its body is buffered. Before json.loads a linear pre-scan bounds the JSON structure. Session requests: depth 8, 64 arrays/objects, 4,096 separators, 4,096 strings, 1,024 escapes. Evidence: depth 32, 20,000 arrays/objects, 250,000 separators, 250,000 strings, 65,536 escapes; bodies must be ASCII. That is about 10x what a physical machine with 512 IOMMU groups sends. At most 2 evidence bodies are parsed and appraised at once (`--max-appraisals`; others wait up to 60 s, then 503 Retry-After: 5, session left open). At most 1,024 sessions are open (`--max-open-sessions`, 503 beyond). An IMA list is parsed up to 300,000 entries: a genuine SHA-2 list that fits 32 MiB has at most ~286,000. Session TTL 120 s; sessions are single-use.'
- docs/attestation-protocol.md, section 11 'Failure semantics', add rows: '| unknown path | 404, body drained, never parsed |'; '| no Content-Length (e.g. chunked) | 411 |'; '| body above the endpoint limit (1 MiB sessions, 32 MiB evidence) | 413, drained up to 4x the limit, else the connection is closed |'; '| evidence for a session that is not open | 400 before the body is buffered |'; '| JSON structure above the pre-scan limits, or a non-ASCII body | 400, json.loads never runs |'; '| more than max_open_sessions open sessions | 503, Retry-After: 5 |'; '| no free appraisal slot within 60 s | 503, Retry-After: 5, session left open |'; '| IMA list with more than 300,000 entries | boot_seal missing ("IMA measurement list rejected: too many entries"), MB-2 fails |'; '| a certificate in ek_chain that strict X.509 parsers refuse | ignored with a warning, never trusted (round 3: 400 for the whole session) |'.
- docs/attestation-protocol.md, EK certificate validation text (where ek_chain / trust store is described), add: 'A non-strict intermediate CA is used only if data/tpm-roots/index.json pins exactly that file (path, SHA-256, lenient: true) and its signature over its original TBS bytes verifies with a configured anchor that is byte-for-byte its issuer (same algorithm inside and outside the TBS, cA=TRUE, validity checked per walk). Today this covers Intel's OnDie CA CSME Intermediate CA, the only issuer of the Tiger Lake (P_TGL), Emmitsburg (P_EBG) and Mule Creek Canyon (P_MCC) On-Die issuing CAs (review FF3-2), plus six STMicro intermediates that have strict twins. Certificates a TPM supplies are never accepted leniently.' Under the signed result: 'A result is valid from issued_at to expires_at (600 s). `tgos verify-result` exits 1 for a result whose expires_at is missing (older TGOS verifiers did not set it) or not a finite number, or whose lifetime is <= 0 or > 24 h; `tgos status` and the dashboard show such a result as NOT CURRENT, and an expired one as EXPIRED.'
- docs/threat-model.md, section 4.5. Row 'D: burn a session / exhaust verifier workers': append to Mitigation: '; round 4: per-endpoint body caps, routing before parsing, JSON structure pre-scan, at most 2 concurrent appraisals and 1,024 open sessions; lab unit MemoryMax=2G, MemorySwapMax=0, Restart=on-failure (measured bound ~0.8 GiB: evidence/fixes/round4/protocol/memory-bound.txt, proto1_live_r4.txt)'. Status: '[MITIGATED] round 3/4; one client can still occupy all connection slots, all 1,024 session slots (a public EK certificate suffices) or both appraisal slots - per-client limits are future work'. Add row: '| D: JSON parse amplification (PROTO-1) | unauthenticated POST of up to 32 MiB of nested arrays: ~47x memory (1.5 GiB per body); 16 at once OOM-killed a 2 GiB-capped verifier | route before parse; 1 MiB session cap; evidence only for an open session; structure pre-scan before json.loads; <= 2 parses at once; 300,000-entry IMA cap; MemoryMax | **[MITIGATED]** round 4: the same payloads are refused with 0 MiB extra; 16 x 32 MiB evidence-shaped bodies peak at ~0.8 GiB (evidence/fixes/round4/protocol/proto1_live_r4.txt) |'. In row 'D: very large IMA lists' change the mitigation to: 'evidence limit 32 MiB (sessions 1 MiB); a genuine ima_policy=tcb list (22,055 entries after reading /usr as root) is 4.1 MB on the wire (round 4 live run: evidence/fixes/round4/protocol/live_tcb_vm.txt) - ~8x headroom; larger fails closed with a 413 that names the IMA list'.
- docs/threat-model.md, add two rows. In 4.5: '| T: rely on an old signed result (PROTO-2) | a result without expires_at passed verify-result forever | a missing or invalid expires_at is a failure (verify-result exit 1) and never current in tgos status or the dashboard | **[MITIGATED]** round 4 (evidence/fixes/round4/protocol/proto2_legacy_results-rerun.txt) |'. In the local dashboard section: '| S: a user points the dashboard at a forged status file (PROTO-3) | TGOS_RUN_DIR / a writable /run/tgos | fixed /run/tgos/status.json; only a root-owned file that nobody else can write, in a root-owned directory nobody else can write, is labelled Root status helper, otherwise refused; TGOS_RUN_DIR only with --testing-env-run-dir, shown as UNTRUSTED TEST DATA with actions disabled | **[MITIGATED]** round 4 (self-deception only; the signed attestation panel was never affected) |'.
- docs/protected-gaming-mode.md, 'Exit codes', replace the verify-result sentence with: '`tgos verify-result`: 0 valid for the pinned key, within its signed lifetime, and every --challenge/--expect-ak-name/--expect-ek-pseudonym matches; 1 invalid, expired, without a valid expires_at (older TGOS verifiers did not set one), or mismatch; 2 unreadable input; 5 no key pinned.' If the dashboard is described there, add: 'TGOS_RUN_DIR is ignored by the dashboard unless --testing-env-run-dir is given; such data is shown as UNTRUSTED TEST DATA. Rows that count in the verdict carry a COUNTS IN VERDICT badge (Epic's list + K-6 + PM-2); a VIRT-1 UNKNOWN is shown as the attester's claim, never as virtual or as bare metal.'
- DEVELOPMENT.md, new E-entry (next free number), 2026-12-04: 'Round 4 protocol fixes (engineer protocol): PROTO-1 route before parse, per-endpoint caps (sessions 1 MiB, evidence 32 MiB), JSON structure pre-scan, 2 appraisal slots, 1,024 open sessions, 300,000-entry IMA cap, lab unit MemoryMax=2G/MemorySwapMax=0/Restart (measured bound 822 MiB; live: no OOM, peak 781 MiB vs pre-round-4 OOM-killed; genuine tcb list of 22,055 entries attested end to end); PROTO-2 no valid expires_at = failure/never current (verify-result, tgos status, dashboard); PROTO-3 fixed root-owned status path, TGOS_RUN_DIR only behind --testing-env-run-dir as UNTRUSTED; FF3-2 hash-pinned non-strict Intel CSME intermediate accepted after verifying its signature over its original TBS with its pinned issuer, TPM-supplied non-strict certificates ignored (no more HTTP 400), EK chain problems in TPM-1 detail; L1 VIRT-1 UNKNOWN not virtual; L2 attester-reported basis labels; dashboard takes VERDICT_CHECKS from tgos.policy.checks and shows K-6/PM-2 as gating. FIXED, 645 passed/1 skipped in the private tree, 924 passed/1 skipped in the shared repo; evidence/fixes/round4/protocol/.'
- data/tpm-roots/README.md 'Encoding note' (in my ownership) already updated by me: it said non-strict intermediates are skipped, which is no longer true. No other edit under data/tpm-roots.

## Engineer image

**Not closed / notes:**

- Not run on the 0.1.2 image (I cannot build images). The lead runs `lab/image-runtime-checks.sh VM VERIFIER_URL VERIFIER_PUBKEY`. For tgos-dev or tgos-iso, set ALLOW_LEAD_VM=yes: the script refuses the lead's VMs otherwise. Step c (rpm-ostree kargs) creates two deployments, so an older rollback is pruned: snapshot the VM first. The lead also re-runs `lab/image-leave-test.sh` on 0.1.2. Expected: custom.cfg holds no TGOS block after the switch, because TGOS's shutdown unit finds Bazzite as the default.
- The live GRUB evidence comes from GRUB 2.12-81.fc45 (Fedora Cloud 45 VM); the images ship 2.12-83. I read the -83 source (Fedora-patched). The only -83 patches touching commands/test.c or script/execute.c are recursion-depth and underflow fixes (0316, 0332, 0353, 0364, 0420). I did not compare the -81 source.
- L3, deviation from the brief's literal rule (my extension): no General entries while the default deployment is known not to be TGOS. Reason: the brief's 'remove when no deployment is TGOS' can never fire when leaving TGOS, so the block would stay and go stale. Effect: no General entry for a TGOS rollback while Bazzite is the default, and `tgos mode general` refuses. Please confirm. Reverting means deleting the `if out and out[0].tgos is False:` block in classify_deployments() and adjusting 2 tests.
- L3 residual (documented in the bootentries docstring): only TGOS's units maintain the block. If TGOS deployments disappear with no TGOS boot or shutdown afterwards, the last block stays; the [ -f ] guard hides an entry only once its kernel is gone. Fix by hand: delete from '### BEGIN TGOS GENERAL MODE ENTRIES' to '### END TGOS GENERAL MODE ENTRIES ###', or run `tgos bootentries remove` on TGOS.
- bootc composefs-backend deployments get no General entries, because their root cannot be inspected. TGOS 0.1.x does not use that backend.
- The other parts of IMG-1, IMG-2 and IMG-3 (PM-2, K-6, K-9, sysctl_path, dashboard) belong to the verdict and protocol engineers. My evidence shows them working on the shared tree as it was at 08:42-08:46 only. Re-run r1/r3/r5 in evidence/fixes/round4/image/ after the final merge.
- lab/image-offline-tests.sh bootentries was changed to use a fake sysroot whose bootlinks point at the image's root. It passes bash -n but was not run end to end: the lab currently has no qcow2 /boot copy.
- No FF3 finding is assigned to the image engineer, and I reproduced none.

**Interfaces:** **/run/tgos/protected-hardening.json** (the hardening script writes it; the verdict engineer's PM-2 reads it):
- The schema string stays "tgos-protected-hardening/2".
- New "boot_id": the /proc/sys/kernel/random/boot_id text, or null if unreadable.
- New "rawio_holders": [{"pid": int, "comm": str, "starttime": int|null}].
  - comm is printable ASCII, other bytes become '?'.
  - starttime is field 22 of /proc/PID/stat, in clock ticks since boot, so a reader can tell a reused PID. This field is an addition to the brief's {pid, comm}.
- Unchanged: "earlier_processes_with_cap_sys_rawio" = ["pid:comm"], and "result" is ok or degraded.

**/run/tgos/protected-sysctl.json** (the sysctl script writes it):
- The schema stays "tgos-protected-sysctl/1".
- New "boot_id".
- "applied": [{sysctl, measured, before, after}], items that could be read.
- "errors": every occurrence not in force. An item carries "error" when it could not be read or written, or was refused for resolving outside /proc/sys or into another file system.
- New "sysctl_d": {"path", "written": bool, "keys": [...], "error": str|null}; null on boots that are not protected.
- "result": ok, error or not-protected.
- A word without a value, or with an empty one, is skipped and is not an error.

**/run/sysctl.d/99-tgos-protected.conf**: comment header, then lines "-<key> = <value>" for the last measured occurrence of each key that is in force. It exists only on protected boots, labelled system_conf_t.

**tgos-protected-sysctl.service**:
- PartOf=systemd-sysctl.service, After=systemd-sysctl.service.
- RuntimeDirectory=tgos sysctl.d, RuntimeDirectoryPreserve=yes.
- Exit 1 (unit failed) when result is error.

**`tgos bootentries remove [--dry-run] [--json] [--quiet] [--boot DIR]`**:
- Exit 0 with or without a block.
- Exit 1, file untouched, on an unterminated or nested block.
- Exit 2 when not root, unless --dry-run.
- Prints "<cfg>: removed the TGOS General-mode block: <id> (<title>), ..." or "<cfg>: no TGOS block present (nothing removed)".
- --json prints the Result: block_removed, removed [{id, title}].

**`tgos bootentries regenerate|status --json`**:
- Result gains "deployments", a list of {index, file, title, root, tgos_deployment, general_id, no_general_entry_reason}, plus "block_removed" and "removed".
- status gains "blocks", "tgos_deployments" and "notes". Each default_entries row gains tgos_deployment, general_id and no_general_entry_reason.
- up_to_date means: custom.cfg equals what regenerate would write, and no block when none is due.
- status exits 0 when up to date, 1 otherwise.

**`tgos mode general`**: exit 1 with "no General mode entry for the default deployment (...)" when the default deployment has no General entry.

**lab/image-runtime-checks.sh**:
- Usage: VM VERIFIER_URL VERIFIER_PUBKEY.
- Environment: OUT (default evidence/runtime-checks/<VM>-<UTC>/), and ALLOW_LEAD_VM=yes, which is required for tgos-dev, tgos-iso, bench-fc45, dash-fc45, fc45-generic and fc45-uki.
- It reads `tgos status --json` (verdict.state/failing, checks[].id/status) and `tgos attest --json` (result.verdicts.eac_linux_v2_platform_requirements, result.checks).

**For the verdict engineer**: as of 08:42 your PM-2 reads these fields correctly (r1_mask_lock_unseen.txt). Note that PM-2 fails whenever the sysctl unit reports error.

**False-fail risks:** 1. **The sysctl unit fails more often, and a failed unit now gates.** tgos-protected-sysctl fails (result error, unit failed), and since D-008 that fails PM-2, in these cases:
   - A measured sysctl.* key the running kernel does not have: a typo, or a key a module provides that is not loaded at boot, such as net.netfilter.*. The kernel ignores such a word too. This was already a unit failure before round 4; what is new is that it now gates.
   - A key root has locked after boot, e.g. kernel.yama.ptrace_scope raised to 3, which is stricter. Through PartOf= this now also happens on a `systemctl restart systemd-sysctl` after the change.
   - A word whose target resolves outside /proc/sys or into another file system. These words also fail the verdict engineer's clean-line rule and K-6.
   - /run/sysctl.d cannot be written. That only happens with a broken sandbox.

   None of these occur with the image's own protected parameters. Live: 6 of 6 in force, result ok.
2. **Admin sysctl.d settings no longer win on protected boots.** An administrator's own /etc/sysctl.d setting for a measured key, in a file that sorts before 99-tgos-protected.conf, no longer takes effect on any re-application. This is deliberate. Before, it already lost at boot; now it also loses on every later systemd-sysctl, `sysctl --system` or tuned run.
3. **The sysctl unit now applies the measured values on any line with tgos.mode=protected.** That includes a line with a later tgos.mode=general, matching the unit's condition and tgos-protected-hardening. This means more enforcement, and no new failure unless a value cannot be applied.
4. **General entries (L3).** None of the following affects the verdict; tgos-bootentries is not gated.
   - No General entries while the default deployment is not TGOS (my extension); `tgos mode general` refuses then.
   - No entry for a deployment whose root cannot be found, or for composefs deployments.
   - If no deployment root resolves at all, tgos-bootentries(.service/-finalize) fail visibly and leave custom.cfg unchanged.
5. **Live holders at status time.** rawio_holders feed the verdict engineer's live-holder check. If `tgos status` runs before plymouthd quits on a slow boot, PM-2 fails until it exits; their remediation text says so. lab/image-runtime-checks.sh waits for `systemctl is-system-running --wait` first.

The genuine vectors keep their verdicts (see vectors_checked).

**Proposed doc changes:**

- docs/protected-gaming-mode.md section 2. After the bullet '- `perf_event_paranoid=2`, `dmesg_restrict=1`, `kptr_restrict=1`, `unprivileged_bpf_disabled=1`.' add the paragraph: 'These measured values stay in force for the whole boot. `tgos-protected-sysctl` re-applies them after `systemd-sysctl` (Bazzite's `yama-ptrace-enable` would otherwise lower `ptrace_scope` to 0). It also writes them to `/run/sysctl.d/99-tgos-protected.conf`, which sorts after every sysctl.d file of the image, so `systemctl restart systemd-sysctl` (`ujust reisub`), `sysctl --system` and tuned re-apply the measured values. The unit is `PartOf=systemd-sysctl.service` and runs again after such a restart. An administrator's own sysctl.d file that sorts later can still change them; `tgos status` reports that drift (PM-2, K-9). **[VERIFIED, virtual]** (round 4: evidence/fixes/round4/image/live/live-fix4-img.txt; on 0.1.2: lab/image-runtime-checks.sh step b).'
- docs/protected-gaming-mode.md section 2, paragraph 'Blocked by the IOMMU domain-type lock'. After '... No program in the TGOS images has one.' add: 'The unit cannot report its own absence: a mask (`systemctl mask`, or `systemd.mask=` on the kernel command line) stops it without a trace. `tgos status` therefore checks the lock itself (PM-2): the unit state; `/run/tgos/protected-hardening.json` of this boot, identified by `boot_id`; PID 1's and the usermode helper's bounding sets; and live processes from before the drop (`rawio_holders`, e.g. plymouthd until the splash ends).'
- docs/protected-gaming-mode.md section 4, replace the bullet '**At the boot menu** — select the other entry in GRUB. The General entry is generated into `/boot/grub2/custom.cfg` (sourced by Bazzite's `configs.d/41_custom.cfg` after `blscfg`).' with: '**At the boot menu** — select the other entry in GRUB. The General entries are generated into `/boot/grub2/custom.cfg` (sourced by Bazzite's `configs.d/41_custom.cfg` after `blscfg`), one per TGOS deployment: `tgos-general-<n>` belongs to deployment n, and `tgos-general-0` is the default deployment's. Each is shown only while its kernel exists (`if [ -f <kernel> ]`; GRUB measures the test into PCR 8 and opens no file). There are none while the default deployment is not TGOS (e.g. after `bootc switch` to Bazzite), and `tgos mode general` then refuses. `sudo tgos bootentries remove` deletes the TGOS block and leaves the rest of `custom.cfg` unchanged.'
- docs/threat-model.md R2, lines 204-205. Replace 'The drop is **not measured**. Root can mask the unit in `/etc` for a later boot (R10), so a remote verifier learns of it only from attester-reported runtime data.' with: 'The drop is **not measured**. Root can mask the unit in `/etc` for a later boot (R10); the masked unit leaves no result file for that boot and logs nothing. Locally, `tgos status` (PM-2, basis runtime) detects the missing lock: the unit masked or failed; `/run/tgos/protected-hardening.json` missing, not ok, or from another `boot_id`; CAP_SYS_RAWIO still in PID 1's or the usermode helper's bounding set; or a live process from before the drop. A remote verifier learns of it only from the same facts as the agent reports them (attester-reported, tgos 0.1.2 and later). Those facts can add a failure but never prove the lock. `systemd.mask=` on the measured command line fails K-6.' (Merge with the verdict engineer's R2 text if they proposed one.)
- DEVELOPMENT.md E-039: after 'Fixed in round 4' insert: '(image engineer: General entries only for TGOS deployments, and none while the default deployment is not TGOS, so TGOS's own shutdown unit removes the block during `bootc switch` to Bazzite; ids stay the deployment index; every entry is guarded by `if [ -f <kernel> ]`, verified against the GRUB 2.12-83 source, against the policy on re-measured genuine vectors and live on GRUB 2.12-81; new `tgos bootentries remove`; evidence/fixes/round4/image/). To re-check on 0.1.2: lab/image-leave-test.sh.'
- DEVELOPMENT.md, new line (proposed E-041, 2026-12-04): 'Round-4 image fixes, live (throwaway VM fix4-img: Fedora 45 Cloud, SELinux enforcing, swtpm, OVMF SB, with the round-4 TGOS units and a frozen copy of the shared tree; VIRTUAL) | GRUB guard: "[ -f <kernel> ]" measured before each General menuentry, no menuentry after the test of a missing kernel, no PCR 9 event from any test. tgos-protected-sysctl: /run/sysctl.d labelled system_conf_t by systemd, 0 AVC denials; `systemctl restart systemd-sysctl` re-runs it (PartOf) and ptrace_scope stays 1; systemd-sysctl and `sysctl --system` run directly keep 1 through the drop-in (0 without it); on a General boot the unit stays inactive. protected-hardening.json carries this boot's boot_id. lab/image-runtime-checks.sh: 13/13 PASS, step c through an rpm-ostree lab shim (evidence/fixes/round4/image/live/live-fix4-img.txt) | Not the 0.1.2 image: the lead runs lab/image-runtime-checks.sh on it. The first dry run found a parsing bug in the script (fixed; live-fix4-img-run1.txt).'
- docs/requirements-matrix.md (only if the lead agrees that PM-2 covers it): in the 'No implemented check yet' list, TGOS-IO-3 could become 'TGOS-IO-3 (lock: tgos-protected-hardening; local detection of a missing lock: PM-2)'. This is the verdict engineer's area; I mention it for consistency only.

## Review diff-verdict

Fresh-eyes adversarial review of the round-4 diff (verdict lens: diff -ru of pre-r4 snapshot vs current src, plus the engineers' reports), focused on whether met/met_on_virtual_tpm is obtainable with Protected Gaming Mode weakened, and whether honest configs now fail. Every finding was reproduced against the real Verifier / status code on the genuine tgos-dev-protected vector, and two were confirmed on throwaway Fedora-45 VMs with a VIRTUAL vTPM (both deleted; lab restored to its six baseline VMs, no fix4-* left). Repros under evidence/fixes/round4/review/diff-verdict/ (run_repros.sh). Did NOT edit src/tests/image/lab.

Confirmed the round-4 fixes that work: K-6 now gates (F1/IMG-1 - init=, kgdboc, systemd.mask=, all 54 IMG-1 spellings fail), PM-2 catches a masked/failed hardening unit, an /etc mask, sysctl drift away from the measured value, and live pre-drop CAP_SYS_RAWIO holders; the genuine vectors keep their verdicts and honest Bazzite/NVIDIA/LUKS lines stay met.

Seven findings survived (2 high + 1 high pre-existing, 2 medium, 2 low). The strongest are gaps in the NEW gating logic: (R01) the measured TGOS-K-9 process-memory sysctls (ptrace_scope etc.) can be LOWERED on the protected line and the verdict stays met - PM-2 only checks running==measured, not measured>=baseline, and K-9 is informational; live-proven by an unprivileged read of another process's memory under a met_on_virtual_tpm verdict; and (R04) K-6 counts the dotted systemd.* / runlevel boot-control and debug words but not their PID-1 init-argv spellings (--unit, --confirm-spawn, --crash-shell, --crash-action), which systemd honours - live-proven, '--unit x' dropped the measured protected boot to a password-less initrd root shell. R02 (pre-existing, also live) shows a measured initcall_blacklist=kexec_core_sysctl_init leaving kexec enabled while the gating K-4/EAC-7 passes on non-protected lines. The rest: a transient honest-boot false-fail from the plymouthd holder (R07, acknowledged, still unfixed in the image), a K-6 denylist that misses per-mitigation / ASLR equivalents of words it counts (R04b), an attester-PM-2 TypeError crash that should be a clean FAIL (R05), and an incorrect kernel premise under IO-1's AMD-iGPU exemption (R08). I did not find a way to defeat the new GRUB allowlist union or /etc drop-in (R06: a root JSON drop-in is accepted by design - the signature is never re-verified - which the lead should confirm is intended), and the MokManager/SPDM/lenient-EK changes held up in the checks I ran.

### DV-R01-sysctl-downgrade (high): Measured TGOS-K-9 process-memory sysctls can be downgraded on the protected line; verdict stays met (game memory readable)

**Skeptic:** REFUTED (skeptic severity: nit)

**Scenario:** An owner of a genuine Protected Gaming Mode install runs `rpm-ostree kargs --append=sysctl.kernel.yama.ptrace_scope=0 --append=sysctl.kernel.kptr_restrict=0 --append=sysctl.kernel.dmesg_restrict=0 --append=sysctl.kernel.perf_event_paranoid=-1`. These land on the measured (TPM-bound) protected entry AFTER TGOS's own values, so the kernel and tgos-protected-sysctl both apply 0 last. No gating check compares a measured sysctl against TGOS's baseline: K-6 (cmdline.py DANGEROUS) has no sysctl-value rule; K-9 encodes the >=1 baseline but is informational by D-008 item 4; and PM-2 only checks running==measured (checks.py:419 sysctl_drift), so with measured==running==0 it reports 'every measured sysctl in force'. Live on fix4-dv (VIRTUAL vTPM): with ptrace_scope=0 measured, an unprivileged user read a non-descendant same-user process's heap secret, and dmesg/kallsyms were open; yet `tgos status` and `tgos attest` both returned met_on_virtual_tpm (K-9 WARN, PM-2 PASS). PM-2's wording 'every measured sysctl.* value is in force' is consistency, not compliance, and actively obscures that the measured baseline is attacker-chosen. Not critical only because K-9 is informational by explicit design and ptrace_scope is a TGOS hardening (TGOS-K-9/D-006), not one of Epic's 12.

**Repro:** evidence/fixes/round4/review/diff-verdict/r01_measured_sysctl_downgrade.py (+ .txt): remote case D and local both met with all four TGOS-K-9 sysctls lowered; case C shows the same running state (lowered after boot, not on the line) correctly fails PM-2, proving only the on-line downgrade slips through. Live: evidence/fixes/round4/review/diff-verdict/live/live-fix4-dv.txt step S (ptrace_scope=0 -> unprivileged /proc/PID/mem read 'found the victim's secret', verdict met_on_virtual_tpm) and status-S.json / attest-S.json.

**Suggested fix:** Add a gating check that the measured protected line meets TGOS's reference profile: either make K-9's baseline shortfall gate on measured tgos.mode=protected boots (ptrace_scope>=1, kptr_restrict>=1, dmesg_restrict>=1, perf_event_paranoid>=2), or have PM-2/K-6 compare each measured sysctl.* value against data/protected-kargs.conf and FAIL when a measured value is weaker than TGOS's. Reword PM-2's 'every measured sysctl in force' so it no longer implies compliance with the TGOS baseline.

**Skeptic's reasoning:** The result reproduces exactly: evidence/fixes/round4/skeptic/diff-verdict/rerun/r01_measured_sysctl_downgrade.txt is identical to the reviewer's run. With the four TGOS-K-9 sysctls lowered on the measured protected line, K-6 and PM-2 pass, K-9 warns, and the verdict is met_on_virtual_tpm.

This is the specified behaviour, not a defect:
- Lead brief D-008 item 4 keeps K-9 informational.
- DEVELOPMENT.md D-006 says 'K-9 warns only at 0' and leaves game-memory protection to the anti-cheat's BPF LSM (EAC-8, gated by K-5).
- PM-2's sysctl part is specified as drift detection (measured value vs running value). It exists to keep the TPM-bound evidence truthful, and here the evidence is truthful: the measured line itself carries ptrace_scope=0, and K-9 lists the lowered measured and running values with reasons (review/diff-verdict/live/attest-S.json).
- The asymmetry between the reviewer's cases C and D follows from that design.

The owner also gains nothing over simply removing tgos.mode=protected. Those same kargs are judged 'like any distribution' by D-008 and are met with the same lowered values, whether measured or only running (skeptic/diff-verdict/sk_offline_checks.txt, section R01-cf). The reviewer's own live step K shows the same: met with a running ptrace_scope=0.

The proposed fix (gate K-9's baseline, or compare with data/protected-kargs.conf) contradicts D-008 item 4 and D-006. That is a policy question for the lead, not a round-4 implementation bug. Only a wording nit remains: PM-2's pass text could say the values are as measured and point to K-9.

### DV-R04-pid1-argv-k6-gap (high): K-6 misses the PID-1 init-argv spelling (--unit, --confirm-spawn, --crash-shell, --crash-action) of boot-control/debug words it otherwise counts

**Skeptic:** CONFIRMED (skeptic severity: medium)

**Scenario:** K-6's unit-control matcher (cmdline.py:595 unit_control_params / UNIT_CONTROL) and its init_args scan (cmdline.py:678, only _USERSPACE) catch the dotted forms systemd.unit=, systemd.confirm_spawn, systemd.crash_shell, systemd.crash_action= and the bare runlevel words, but not their systemd PID-1 argv spellings. The kernel passes any measured word with no '.' and no '=' (unknown to it) to init as argv (init/main.c unknown_bootoption), and systemd(1) parses argv with an option parser (src/shared/options.c, v262), so `--unit X`, `--confirm-spawn`, `--crash-shell`, `--crash-action shell` on the measured protected line are honoured by PID 1 while K-6 passes. Live on fix4-dv2: the measured protected line + `--unit x` logged 'Unknown kernel command line parameters "--unit x", will be passed to user space', then systemd 'Failed to load unit x ... Falling back to rescue.target' and opened a password-less dracut root shell (reached dracut:/root# over the serial console, full CapBnd, no password, even though the root account was locked). Offline: `--confirm-spawn`, `--crash-shell`, `--crash-action shell` complete a normal boot and give met_on_virtual_tpm, so a measured boot can carry a crash-time root shell / interactive unit-skipping gate with the gating K-6 reporting PASS.

**Repro:** evidence/fixes/round4/review/diff-verdict/r04_k6_equivalents.py (+ .txt): the three '--' forms give met_on_virtual_tpm with K-6 PASS while the dotted equivalents give not_met with K-6 FAIL; the trailer shows the kernel hands the words to init argv. Live mechanism proof: evidence/fixes/round4/review/diff-verdict/live/live-fix4-dv2-pid1-argv.txt and live/serial-probe-fix4-dv2.txt. Supporting: evidence/fixes/round4/review/diff-verdict/src/systemd-v262-src_core_main.c / src_shared_options.c (fetched, see src/fetch.log).

**Suggested fix:** In cmdline.py unit_control_params(), on protected lines also flag the init-argv (--long-option) spellings of the UNIT_CONTROL / crash / confirm-spawn / debug options (the words the kernel reports as 'passed to user space', i.e. KernelCmdline.init_args and any unknown dotless '--' word), matched with systemd's option names ('-'='_'), since the protected entry needs none of them.

**Skeptic's reasoning:** Reproduced (rerun/r04_k6_equivalents.txt is identical) and extended.

The gap is real:
- The TGOS image's own systemd 262.1 (localhost/tgos:dev2) parses --confirm-spawn, --crash-shell, --unit X and --service-watchdogs 0. It also accepts the unique prefixes --confirm, --crash-sh and --un (skeptic/diff-verdict/sk_r04_systemd_argv.txt).
- Positional words such as rhgb before the option do not stop the parsing.
- systemd v262 main.c filter_args() hands every argv word except --unit on to the real root's PID 1 at switch-root.
- The genuine protected line hands init no other words (only 'rw', which is a kernel parameter).
- Every one of these spellings gives K-6 PASS and met, while the dotted forms fail K-6 (sk_offline_checks.txt, section R04-x). The K-6 rule the lead asked for in IMG-1 can therefore be bypassed by spelling.
- The reviewer's live serial log shows '--unit x' reaching the initrd's PID 1 and a password-less initrd root shell.

I lower the severity from high to medium for three reasons:
1. The '--crash-action shell' example is wrong. 'shell' is not a crash action ('Failed to parse crash action'), and for PID 1 a parse error aborts startup (main.c: 'Failed to parse command line arguments', then freeze). That boot never completes.
2. With an honest TGOS agent the consequences are still caught. Skipping tgos-protected-hardening through --confirm-spawn gives PM-2 FAIL (result file missing, PID 1 bounding set still full) and not_met (sk_offline_checks.txt, section R04-consequence). A pre-drop CAP_SYS_RAWIO process planted from the initrd shell fails PM-2 L4, which scans all five capability sets.
3. Only a lying agent gets met, and the same lying report after an /etc mask, with nothing on the measured line, is also met. That is the documented limit. An initrd root shell is also available through a locally regenerated initramfs (threat-model R10, OPEN).

So the gap removes a cheap TPM-bound check but grants nothing beyond already documented limits.

Fix: on protected lines, count every dotless word starting with '-' that is handed to init. That covers all of PID 1's long and short options, their prefixes and the separate-argument form; the protected entry needs none of them.

### DV-R02-initcall-blacklist-kexec (high): Measured initcall_blacklist=kexec_core_sysctl_init leaves kexec enabled while K-4 (EAC-7) passes and the verdict is met (non-protected / general / non-TGOS lines)

**Skeptic:** CONFIRMED (skeptic severity: high)

**Scenario:** On a line without tgos.mode=protected (D-008 judges it 'like any distribution': Epic's 12 + K-6; PM-2 n/a), appending initcall_blacklist=kexec_core_sysctl_init to the measured line blocks the late initcall that REGISTERS /proc/sys/kernel/kexec_load_disabled (kernel/kexec_core.c; TGOS System.map), so do_sysctl_args() cannot apply the measured sysctl.kernel.kexec_load_disabled=1 ('parameter not found') and kexec stays enabled (CONFIG_KEXEC_FILE=y + CONFIG_KEXEC_SIG=y: kexec_file_load of a signed kernel works under lockdown=integrity). K-4 (checks.py:882) passes: measured value '1', and runtime kexec_load_disabled is None (file absent), which K-4 accepts. measured.ima_seal_params classifies a security-relevant initcall_blacklist= as protected_only (measured.py:1124), so K-6 counts it only on protected lines; on a general/non-protected line nothing counts it and the verdict is met. Live on fix4-dv (general line + the word): dmesg 'blacklisting initcall kexec_core_sysctl_init' and 'Failed to set sysctl parameter kernel.kexec_load_disabled=1: parameter not found', kexec_file_load(signed kernel) returned 0 (kexec_loaded=1), yet verdict met_on_virtual_tpm with K-4 PASS. (On the actual TGOS protected product K-6 catches it; this is the general/non-TGOS exposure. Pre-existing: the round-4 diff narrowed FF3-3 but did not change this path.)

**Repro:** evidence/fixes/round4/review/diff-verdict/r02_initcall_blacklist_off_protected.py (+ .txt): case B (kexec initcall, honest agent) and C2 (pci_iommu_init, attester reports usual groups) met; control D (same words on the protected line) not_met via K-6/MB-2. Live: evidence/fixes/round4/review/diff-verdict/live/live-fix4-dv.txt step K (kexec_file_load rc=0; verdict met). Kernel facts: evidence/fixes/round4/review/diff-verdict/kfacts_dv.txt.

**Suggested fix:** Make K-4 fail-closed when the measured sysctl is requested but its registration could be blocked: treat a security-relevant initcall_blacklist= (kexec_core_sysctl_init, pci_iommu_init, iommu/ima/tpm initcalls) as gating on ALL lines (count ima_seal_params.protected_only in K-6 regardless of tgos.mode), and/or stop K-4 accepting runtime kexec_load_disabled=None as satisfying the requirement when the attester is expected to report it.

**Skeptic's reasoning:** Reproduced identically (rerun/r02_initcall_blacklist_off_protected.txt). It is pre-existing: case B is also met on the pre-round-4 tree (rerun/r02_pre_r4_snapshot.txt).

The mechanism holds for the TGOS kernel (review/diff-verdict/kfacts_dv.txt):
- kexec_core_sysctl_init is a level-7 late initcall, and do_sysctl_args() runs after the initcalls;
- the kernel contains the 'Failed to set sysctl parameter ... parameter not found' message;
- KEXEC_FILE and KEXEC_SIG are enabled.
The reviewer showed it live with an honest agent: kexec_file_load returned 0 (a kernel was loaded), K-4 passed, and the verdict was met.

Root cause on the current tree:
- K-4 (checks.py:882) accepts a runtime kexec_load_disabled of None. That case is meant for kernels built without kexec (requirements-matrix EAC-7).
- measured.ima_seal_params files security-relevant initcall_blacklist entries under protected_only, so nothing counts the word on a line without tgos.mode=protected.

With an honest agent, the verifier therefore reports EAC-7 'kexec explicitly disabled' as PASS while kexec is enabled. That is a false pass of one of Epic's 12 requirements. kexec is also exactly the path by which the running kernel and command line can differ from what the PCRs describe, which is EAC-7's rationale.

Unlike R01 and R04, no documented limit covers this. Without this word, kexec_load_disabled is a one-way, kernel-enforced, measured property that neither /etc nor a regenerated initramfs can undo. The threat model only describes non-IMA initcall_blacklist as protected-line-only, without this consequence.

The scenario is realistic: remove the marker, or take any distribution with Epic's Bazzite kargs, and add one word. High is justified.

Fix as proposed: count security-relevant blacklisted initcalls (kexec, sysctl, iommu, tpm, ima, lsm) in K-6 on all lines, and/or make K-4 fail when the line blacklists the initcall that registers the requested sysctl.

### DV-R07-plymouth-false-fail (medium): Honest Protected Gaming Mode boot transiently shown not_met while plymouthd is still a live CAP_SYS_RAWIO holder at the boot snapshot

**Skeptic:** CONFIRMED (skeptic severity: medium)

**Scenario:** tgos-status.service (packaging/dashboard/tgos-status.service:7, After=local-fs.target tpm2.target, WantedBy=multi-user.target) can take the boot status snapshot before plymouth-quit-wait.service, while plymouthd - started in the initrd before the CAP_SYS_RAWIO drop (evidence/M5/tgos-dev-protected.txt: '467:plymouthd') - is still alive. PM-2's L4 live-holder scan then fails (checks.py:401), so an honest desktop boot shows verdict not_met until plymouthd exits at the login screen and the snapshot is refreshed. The dashboard treats a same-boot snapshot younger than STALE_AFTER_SECONDS (900 s, dashboard/model.py:986) as current and does not auto-refresh, so the user sees 'not met' after a clean boot. This is the engineer's own documented not_closed item ('Transient PM-2 FAIL at boot ... order tgos-status.service After=plymouth-quit-wait.service'); the fix is not in the image under review.

**Repro:** evidence/fixes/round4/review/diff-verdict/r07_plymouth_boot_snapshot.py (+ .txt): the real collector on a fake root modelled on an honest 'lock active' boot with plymouthd alive -> PM-2 FAIL, verdict not_met; plymouthd exited -> met_on_virtual_tpm. Image unit ordering: evidence/fixes/round4/review/diff-verdict/r07_plymouth_units.txt (plymouth-quit-wait is also WantedBy=multi-user.target; tgos-status.service has no After=plymouth-quit ordering).

**Suggested fix:** In packaging (protocol/image engineer): add After=plymouth-quit-wait.service to tgos-status.service so the boot snapshot is taken after plymouthd has exited; or have PM-2 treat a known pre-drop splash holder (plymouthd) that is still alive at snapshot time as a transient WARN rather than a gating FAIL, with a refresh hint.

**Skeptic's reasoning:** Reproduced (rerun/r07_plymouth_boot_snapshot.txt is identical).

The scenario happens on a genuine TGOS protected boot (skeptic/diff-verdict/sk_r07_boot_order.txt):
- evidence/M6/tgos-dev-0.1.0/phases/protected/serial-console.txt shows tgos-status.service finishing at line 341, before systemd-user-sessions (line 392) and plymouth-quit (line 395) start;
- evidence/M5/tgos-dev-protected.txt names plymouthd as a CAP_SYS_RAWIO holder from before the drop;
- the unit's ordering is unchanged in round 4 (After=local-fs.target tpm2.target only).

The lead's L4 rule makes PM-2 fail while such a holder is still alive. So the boot snapshot of every honest protected desktop boot says not_met. The dashboard re-measures only a missing or stale snapshot, meaning one from another boot or older than 15 minutes (app.py:739, model.py:47).

Mitigating factors:
- the failure is transient;
- the PM-2 remediation names plymouthd and says to re-run after login (checks.py:439);
- `tgos status`, `ujust tgos-status` and `tgos attest` run after login are unaffected;
- no relying party consumes the snapshot.

I keep medium because it hits the default path on every honest boot, against the brief's 'no false-fail on honest configurations' rule, but it is borderline low.

Fix (packaging, protocol engineer): add After=plymouth-quit-wait.service to tgos-status.service.

### DV-R04b-k6-equivalents (medium): K-6 counts mitigations=off / nokaslr / efi=noruntime but not the per-mitigation and ASLR equivalents that achieve the same

**Skeptic:** CONFIRMED (skeptic severity: medium)

**Scenario:** K-6's denylist (cmdline.py DANGEROUS :521, _X86_WORDS :471) gates mitigations=off, nokaslr and efi=noruntime (listed in false_fail_risks), but not the individual switches with the same effect: nopti / pti=off, spectre_v2=off, nospectre_v2, mds=off, l1tf=off, retbleed=off, spec_store_bypass_disable=off, tsx_async_abort=off, mmio_stale_data=off, gather_data_sampling=off, srbds=off, spec_rstack_overflow=off, reg_file_data_sampling=off, spectre_bhi=off, indirect_target_selection=off, tsa=off, vmscape=off (each a real boot param in the TGOS kernel), noefi (= efi=noruntime: disables EFI runtime services), and norandmaps / sysctl.kernel.randomize_va_space=0 (disables user-space ASLR; nokaslr covers only kernel ASLR). All give met_on_virtual_tpm on the measured protected line. A user who was told 'mitigations=off fails' can disable every CPU side-channel mitigation (or all of them in one line) one switch at a time and stay met. These are TGOS-added K-6 hardening, not Epic's 12, which is why it is medium rather than a gating EAC bypass.

**Repro:** evidence/fixes/round4/review/diff-verdict/r04_k6_equivalents.py (+ .txt): noefi and all per-mitigation '=off' words (including the combined line) met_on_virtual_tpm with K-6 PASS, while efi=noruntime and mitigations=off give not_met. evidence/fixes/round4/review/diff-verdict/r04b_k6_more.py (+ .txt): norandmaps and sysctl.kernel.randomize_va_space=0 met with K-6 PASS (nokaslr fails). Kernel presence of every parameter: kfacts_dv.txt.

**Suggested fix:** Extend K-6 (cmdline.py) to count the individual CPU-mitigation disablers and noefi/norandmaps the same way mitigations=off / efi=noruntime / nokaslr are counted - e.g. a table of the arch/x86/kernel/cpu/bugs.c and mm/pti.c switches whose value disables the mitigation, read with their own parsers - so the K-6 denylist is not trivially evaded by equivalent spellings.

**Skeptic's reasoning:** Reproduced (rerun/r04_k6_equivalents.txt and rerun/r04b_k6_more.txt are identical), and the gap is wider than reported.

In the TGOS kernel's own code (skeptic/diff-verdict/sk_r04b_mitigations_parse.txt):
- mitigations_parse_global_opt compares the value with each table name using strncmp(arg, name, strlen(name)). That is a prefix match. The table is auto,nosmt / auto / off.
- mitigations_parse_cmdline never rewrites cpu_mitigations on a parse error.

So mitigations=off,no_cross_thread or mitigations=off, turns every mitigation off. K-6 matches only the exact value 'off', so both pass and give met (sk_offline_checks.txt, section R04b-x). The attack-vector form mitigations=auto,no_user_kernel,no_user_user,no_guest_host,no_guest_guest,no_cross_thread is supported by this kernel (sk_r04b_kernel_strings.txt) and is another single-word equivalent that also passes.

The counted mitigations=off rule, which the lead made gating on purpose, can therefore be evaded with one token, not only with the per-mitigation switches. On a Meltdown-affected CPU, nopti lets unprivileged processes read kernel memory, and through it the game's memory, outside any BPF LSM hook.

Medium fits: this is K-6 hardening that TGOS added (not one of Epic's 12), its effect depends on the CPU, and norandmaps is already visible as an informational K-8 FAIL.

Fix: read mitigations= with the kernel's prefix and attack-vector semantics, and count nopti/pti=off, the per-mitigation =off and nospectre_* switches, and noefi.

### DV-R05-pm2-attester-crash (low): Attester PM-2 facts with an unhashable pid crash pm2_findings (TypeError) instead of yielding a clean PM-2 FAIL/UNKNOWN

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** checks.pm2_findings builds recorded = {(h.get('pid'), h.get('starttime')) for h in hardening['rawio_holders']} (checks.py:393) from attester-supplied JSON. If a reported holder's 'pid' is a JSON list or object (unhashable), the set comprehension raises TypeError. In the real Verifier this is caught by the handler's (VerifierError, ValueError, KeyError, TypeError) branch and returned as HTTP 400 with the session already consumed - a fail-closed outcome (nothing passes), but it violates the project's stated contract that attester-supplied data must never crash the appraisal (cf. service.runtime_cmdline_check's 'attester-supplied text must never crash the appraisal'); evaluate() should return a PM-2 FAIL/UNKNOWN. The same evaluator runs locally for `tgos status`, where malformed /run/tgos facts would abort the whole status command.

**Repro:** evidence/fixes/round4/review/diff-verdict/r05_pm2_attester_crash.py (+ .txt): a list pid in the hardening file's rawio_holders, and a dict pid in the live holder list, both raise TypeError from Verifier.appraise (unhashable type).

**Suggested fix:** In pm2_findings (checks.py:393-404) coerce holder pid/starttime to hashable scalars before building the set (e.g. skip or stringify non-int pid), and wrap the holder correlation so any malformed holder record yields a FAIL/UNKNOWN finding rather than an exception.

**Skeptic's reasoning:** Reproduced (rerun/r05_pm2_attester_crash.txt is identical). A list or dict pid raises TypeError in pm2_findings. A string pid, or a holder record that is not a dict, still returns a result with PM-2 FAIL (sk_offline_checks.txt, section R05-x).

The outcome is fail-closed:
- Remotely, the HTTP handler turns the TypeError into a 400 (service.py:808) after the session is consumed. Only the misbehaving attester loses its result.
- Locally, only root writes the hardening file (the image's script writes integer pids), so a crash needs root tampering and affects availability only.

It does break the engineer's own contract: tests/test_verdict_r4.py test_pm2_remote_junk_from_the_attester_never_passes expects attester junk to produce a not_met result, not an exception. Low is right.

Fix: use pid and starttime only when they are int or str. Turn anything else into None or a 'malformed holder' failure before building or looking up the set.

### DV-R08-amd-igpu-premise (low): IO-1's AMD-APU-iGPU identity exemption cites a kernel function that does not exist in the TGOS kernel; its stated premise is wrong

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** RuntimeState.amd_apu_igpu_identity_groups() (checks.py:109-148, unchanged by the round-4 diff) and its detail text say the AMD IOMMU driver forces an APU's integrated GPU into an identity domain via quirks_force_identity_mapping(). That function does not exist in the TGOS kernel (Linux v7.3.5 drivers/iommu/amd/iommu.c, fetched): amd_iommu_def_domain_type() returns IDENTITY only for PASID-capable devices, and iommu_init_device() records the PASID capability only when amd_iommu=force_isolation is ABSENT. TGOS's measured protected line carries amd_iommu=force_isolation, so on an honest AMD-APU protected boot the iGPU is NOT in an identity domain and the exemption never fires - but the exemption remains reachable (removing the IO-1 'identity groups' reason) on lines WITHOUT force_isolation, exactly where an identity-domain device is the DMA risk IO-1 is meant to catch, for any attester-reported device record matching vendor 0x1002 / display class / amdgpu. Pre-existing (round-2 policy-8); low impact for the protected product but the documented justification is incorrect.

**Repro:** evidence/fixes/round4/review/diff-verdict/r08_amd_igpu_exemption_premise.py (+ .txt): quirks_force_identity_mapping ABSENT in v7.3.5; amd_iommu_def_domain_type and the force_isolation guard quoted from the fetched source (evidence/fixes/round4/review/diff-verdict/src/linux-v7.3.5_drivers_iommu_amd_iommu.c, src/fetch.log); IO-1 PASS with an exempted identity iGPU group on a line without force_isolation.

**Suggested fix:** Correct the amd_apu_igpu_identity_groups docstring/detail to the real v7.3.5 mechanism (PASID-capable device default-identity, suppressed by amd_iommu=force_isolation), and gate the exemption on the measured line NOT carrying amd_iommu=force_isolation being the only case it can occur - or drop the runtime exemption and rely on the measured allowlist, since on TGOS's own protected line the iGPU is translated and no exemption is needed.

**Skeptic's reasoning:** The premise is confirmed false in the TGOS kernel's own machine code:
- amd_iommu_def_domain_type in 7.3.5-ogc3.1 tests only the PASID flag in dev_data, the untrusted bit, and memory encryption/SNP. There is no 0x1002 vendor or display-class comparison (skeptic/diff-verdict/sk_r08_disasm.txt).
- quirks_force_identity_mapping is absent from the kernel's System.map (sk_r08_kernel_symbols.txt) and from the fetched v7.3.5 source.

So the docstring at checks.py:109-148 and the IO-1 detail written into signed results cite a function that does not exist. The real criterion is PASID capability, not vendor or class.

The reviewer's risk framing is overstated, though:
- On lines without amd_iommu=force_isolation, a PASID-capable APU iGPU really does get an identity domain by default. Tolerating it is the documented position (requirements-matrix EAC-5: 'never identity, except a documented AMD APU iGPU group'). It also keeps Epic's own Bazzite kargs from failing on AMD APUs.
- The exemption still requires an amdgpu or radeon binding, a non-ATI upstream bridge, an ivhd IOMMU and a non-removable device.
- A lying attester gains nothing from it, because it could report DMA domains anyway.
- On force_isolation lines the exemption can never be needed.

Low is right: the user-visible justification is wrong, and the exemption applies more widely than the real kernel behaviour.

Fix as proposed: correct the text, and skip the exemption when the measured line carries amd_iommu=force_isolation.

## Review diff-system

Fresh-eyes adversarial review of the round-4 diff (SYSTEM lens: image/, bootentries.py, mode.py, verifier/service.py, cli.py, dashboard/*, tpm/*, lab/*). Two reproduced defects. DS-1 (high, availability regression): the PROTO-1 fix's json_body_problem() pre-parse guard runs an O(quotes x body) regex depth-scan under the GIL with no time bound; a crafted UNAUTHENTICATED POST /v1/sessions body (one unterminated string with the allowed number of escaped quotes + max_depth+1 trailing '[]' pairs) passes every byte-count gate, defeats the depth early-exit, and freezes the ENTIRE verifier ~10 s per 1 MiB (live /healthz stalled 9.68 s during one request; 4 concurrent = 40 s; a 256 KiB evidence body = 106 s). Pre-r4 the same body was rejected in <1 s, and REQUEST_DEADLINE does not bound the scan, so a single client sustains a full denial; the memory cap/Restart added for PROTO-1 do not help (no OOM/crash). DS-2 (low, robustness): test_image_runtime's bytecode-guard test asserts no __pycache__ next to the sysctl script without pre-cleaning one; it failed once on the as-delivered tree (1 failed, 923 passed, 1 skipped, leaving the stray .pyc) but was not reliably reproducible (all later runs and the engineers' recorded runs are 924 passed/1 skipped) — the fragility itself is shown deterministically in s6. Verified with NO finding (reassuring): the new GRUB '[ -f ($root)<kernel> ]' block keeps the genuine tgos-dev-protected boot at met_on_virtual_tpm (no PCR 8 grammar regression) and the other genuine vectors stay not_met; bootentries splice/remove is byte-exact with multi-block/CRLF handling and the L3 default-not-TGOS suppression is correct; the per-endpoint JSON limits pass honest traffic comfortably (genuine evidence, up to 2048 IOMMU groups, 16-cert ek_chain); PROTO-3's read_root_json does not reject the legitimate root-written /run/tgos/status.json; and the D-008 verdict-check interface is correctly wired (checks.VERDICT_CHECKS == dashboard gating == Epic's 12 + K-6 + PM-2). All repros under evidence/fixes/round4/review/diff-system/ (s1_*=DS-1, s2/s3=PCR8, s4=bootentries, s5=honest limits, s6=DS-2); I ran only my own verifier on 8093 (stopped) and started no VMs; no shared lab state was touched.

### DS-1 (high): PROTO-1 fix regresses into an unauthenticated whole-verifier CPU/GIL freeze: json_body_problem()'s regex depth-scan is O(quotes x body) with no time bound

**Skeptic:** CONFIRMED (skeptic severity: medium)

**Scenario:** verifier/service.py json_body_problem() (the round-4 pre-parse guard that replaced the pre-r4 json.loads) runs _JSON_TOKEN.finditer over the entire body whenever opening-bracket count > the endpoint's max_depth. A body consisting of one UNTERMINATED JSON string containing max_escapes escaped quotes, filler, then (max_depth+1) separate '[]' PAIRS at the very end passes every byte-count gate (containers/items/quotes/escapes all within limits) AND forces the token scan, yet its real nesting depth is only 1 so the depth>max_depth early-return never fires. finditer then retries a failing string match at each of the ~max_escapes internal quotes, each scanning to end-of-body => O(escapes x length) work, run in CPython's sre which holds the GIL, and NOT bounded by REQUEST_DEADLINE (that bounds only body delivery over the socket, not post-read processing). POST /v1/sessions is fully UNAUTHENTICATED (json_body_problem runs before create_session validates any key), so no session/TPM/cert is needed. Pre-r4 the identical body was rejected in <1 s by a fast json.loads failure, so this is a regression that defeats the availability goal of the fix; the MemoryMax/MemorySwapMax=0/Restart=on-failure added for PROTO-1 do not mitigate it because nothing OOMs or crashes.

**Repro:** evidence/fixes/round4/review/diff-system/s1_body_check_cpu.txt (in-process: a 1 MiB /v1/sessions crafted body = 9.9 s single-threaded; a 32 MiB evidence body extrapolates to ~20,400 s / ~5.7 h). evidence/fixes/round4/review/diff-system/s1_live.txt + s1_live.sh + s1_live_client.py (live, my own verifier on 127.0.0.1:8093, current tree vs pre-r4 snapshot): A-current session1 = ONE unauthenticated 1 MiB body, crafted answered after 9.98 s and a concurrent GET /healthz stalled 9.68 s (proves the GIL is held, not just one slot); session4 = 4 concurrent bodies, /healthz stalled 39.75 s; evidence256k = ONE 256 KiB body (session opened with the genuine tgos-dev-protected public EK/AK/cert) = 106 s, /healthz stalled 105.79 s; verifier CPU 156.7 s. B-pre-r4 session1 with the SAME body = 0.0 s, /healthz not stalled, CPU 0.1 s. A single client sending such bodies back-to-back keeps the verifier frozen to all clients indefinitely. Severity note: this is an availability/DoS class (not an attestation-integrity bypass), so it is comparable to the round-3 PROTO-1 that was rated medium; I rank it high because it is newly introduced by the change under review, trivially triggered while unauthenticated, freezes every thread via the GIL, and the fix's own validation (evidence/fixes/round4/protocol/proto1_live_r4.txt) missed this payload class. The lead may prefer medium for parity with PROTO-1.

**Suggested fix:** Replace the regex-based depth check with a single linear O(n) byte scan that tracks in_string/escape state and a running bracket-depth counter (returning as soon as depth>max_depth), so string contents are skipped without per-quote restart and cost is O(body) regardless of escaped quotes. Alternatively bound total per-request processing time (not just I/O) so a pathological body fails closed, and/or drastically lower max_escapes. Re-run s1_live.sh to confirm the freeze is gone and genuine evidence (s5_honest_limits.txt) still passes.

**Skeptic's reasoning:** CONFIRMED on the current tree. I tested the same src/tgos/verifier/service.py the reviewer tested (sha256 905b9d375047bdef).

CODE PATH: do_POST routes the request, reads the body, then calls parse_request_json -> json_body_problem. This happens BEFORE create_session and with no authentication. The session endpoint takes no appraisal slot. REQUEST_DEADLINE only bounds socket reads (_DeadlineReader.readinto).

WHY IT IS SLOW: when a string is never closed, the string alternative of _JSON_TOKEN fails at every escaped quote inside it, each time after scanning to the end of the body. All of that happens inside ONE finditer step, which is one C call that holds the GIL. The cost is roughly (escaped quotes) x (remaining bytes).

IN-PROCESS (evidence/fixes/round4/skeptic/diff-system/ds1_cpu_inprocess.py/.txt):
- The 1 MiB body (1024 escaped quotes, 9 '[]') passes every byte gate. It takes 9.92 s, and a second Python thread is stalled for 9.92 s. With the '[]' placed first it takes 9.99 s.
- Scaling: 256 escapes x 1 MiB = 2.49 s; 1024 x 256 KiB = 2.48 s; 1024 x 512 KiB = 4.93 s; 0 escapes = 0.02 s.
- Evidence limits, 128 KiB with 65,536 escaped quotes: 26.5 s.
- The pre-r4 path (do_POST called json.loads(raw) directly) rejects the same bodies in 0.0008 s / 0.0002 s.
- Honest traffic is unaffected: genuine vectors take 0.08-0.15 ms, a synthetic 2048-IOMMU-group machine 14.6 ms.

LIVE (my own verifier on 127.0.0.1:8094; ds1_live.sh, ds1_live_client.py, ds1_live.txt; current tree vs the pre-r4 snapshot):
- One unauthenticated 1 MiB POST /v1/sessions got its 400 after 9.95 s. Meanwhile /healthz stalled 9.85 s and an honest session request on an independent thread stalled 9.45 s, so the whole process freezes, not just one slot.
- Fire-and-forget: 3 bodies sent and the sockets closed at once. The next /healthz waited 19.8 s, then an honest session request waited another 10.0 s.
- Evidence path, with a session opened from the genuine tgos-dev-protected public EK/AK/cert: one 256 KiB body with 8,192 escapes took 19.1 s, and /healthz stalled 19.0 s.
- The verifier was still alive afterwards with 59.5 s of CPU used. Nothing OOMs or crashes, so MemoryMax and Restart=on-failure do not help.
- Pre-r4 snapshot: every crafted request was rejected in 0.00 s, nothing stalled, 0.1 s of CPU.

NOT MEASURED: the 32 MiB evidence figure is an extrapolation. About 2.2e12 scanned positions gives ~5.6 h at the rate measured in section A (1.08e8/s), or ~3.7 h at the faster rate of section C. This is consistent with the reviewer's ~5.7 h.

OTHER CHECKS:
- The protocol engineer's validation (evidence/fixes/round4/protocol/proto1_live_r4_client.py) has no escaped-quote or unterminated-string payload.
- Threat-model 4.5 documents 'one client can still occupy all slots'. That does not cover this: here a single request freezes every thread.

SEVERITY lowered from high to MEDIUM. It is the same class as round-3 PROTO-1 (rated medium): unauthenticated loss of availability of the DEVELOPMENT verifier, with no effect on the integrity of any verdict. It must still be fixed along with PROTO-1: it undoes that fix's own goal (pre-r4 rejected this body instantly), and one evidence request can freeze the verifier for hours.

VERIFIED FIX CANDIDATE (one line, stays at C speed, unlike a byte loop in Python):
_JSON_TOKEN = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)
- The string token now also matches an unterminated string up to the end of the body, so each quote starts at most one scan.
- Timing: crafted 1 MiB session body 0.002 s; full 32 MiB evidence body with 65,536 escapes 0.081 s.
- Differential over 16,012 bodies x 3 limit sets: identical on every valid JSON body; 57 differences, all on bodies json.loads rejects anyway; 0 unsafe.
- With it patched in-process, tests/test_round4_protocol.py and tests/test_protocol_hardening.py pass (74 passed; ds1_candidate_unit.py/.txt).
- Also add a regression test with the crafted body and a time bound.

### DS-2 (low): State-dependent unit-suite failure: test_image_runtime.py::test_loading_the_script_leaves_no_bytecode_in_image_files asserts no __pycache__ without first removing a pre-existing one

**Skeptic:** REFUTED (skeptic severity: nit)

**Scenario:** The guard test calls load_sysctl_script() then asserts `not (SYSCTL_SCRIPT.parent / '__pycache__').exists()`, but never removes a pre-existing __pycache__. image/build/build.sh was changed in round 4 specifically to stop INSTALLING `*.pyc`/__pycache__ left next to the helpers by a test run, which confirms that bytecode under image/files/usr/libexec/tgos does occur in practice. Any prior state that leaves image/files/usr/libexec/tgos/__pycache__ (an interrupted run, a shipped/stale cache, a script load with bytecode writing enabled) therefore makes the full suite red, violating the 'tests must stay green' requirement. I observed exactly this on the as-delivered tree on the first run; it did not recur on subsequent runs.

**Repro:** OBSERVED once on the delivered tree: background run b1r2kce5x of the task's exact command (PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/) => '1 failed, 923 passed, 1 skipped', leaving image/files/usr/libexec/tgos/__pycache__/tgos-protected-sysctlcpython-315.pyc (mtime within that run). NOT reliably reproducible: a fully clean-cache run, warm runs, targeted multi-file runs, and the engineers' own recorded runs (evidence/fixes/round4/image/unit-suite-final.txt, verdict/unit-suite-final.txt) all show 924 passed, 1 skipped; running tests/test_image_runtime.py alone passes and leaves no bytecode. The underlying fragility IS deterministic: evidence/fixes/round4/review/diff-system/s6_bytecode_test_fragility.txt pre-creates the __pycache__ (as any prior load would) and the test then FAILS, proving it does not pre-clean. I could not pin which cross-file/in-process state left the bytecode in the first run because regenerating caches resolved it; I cleaned up the stray __pycache__ afterwards (image/files now has none).

**Suggested fix:** Make the test deterministic and self-cleaning: remove SYSCTL_SCRIPT.parent/'__pycache__' before load_sysctl_script() and assert it is still absent after, or load the script from a temp copy so no bytecode can appear under image/files regardless of prior state. (No source change is in scope for me; this is reported as precise text for the image/verdict engineer.)

**Skeptic's reasoning:** NOT CONFIRMED. The failure does not reproduce from the delivered tree; it needs a writer from outside the suite.

SUITE RUNS: I ran the task's exact suite command on the shared tree: 924 passed, 1 skipped. image/files/usr/libexec/tgos/__pycache__ was absent before and after (evidence/fixes/round4/skeptic/diff-system/ds2_bytecode.sh/.txt). The prover's shared-repo run at 15:31:59Z (evidence/fixes/round4/prover/unit-suite-end.txt) also shows 924/1.

WHAT CAN WRITE IT:
- In the delivered tree, only tests/test_image_runtime.py loads tgos-protected-sysctl, and its load_sysctl_script() sets sys.dont_write_bytecode=True.
- The pre-r4 tests never loaded the script, so an older checkout cannot leave a stale cache. An interrupted run cannot write one either.
- The first, interrupted round-4 helper did not suppress bytecode (evidence/fixes/round4/partial-at-shutdown-tests.patch). That likely explains the build.sh comment, but the delivered helper fixed it.
- The stray name the reviewer saw, 'tgos-protected-sysctlcpython-315.pyc', is exactly what SourceFileLoader writes, with bytecode on, for a file without an extension.

LIKELY SOURCE: a sibling agent did exactly that on the SHARED tree. evidence/fixes/round4/review/diff-verdict/r01_measured_sysctl_downgrade.py, lines 104-108, loads /srv/tgos-lab/repo/image/files/usr/libexec/tgos/tgos-protected-sysctl with SourceFileLoader, without dont_write_bytecode or -B. Its recorded run was at 15:07:53Z. That reviewer's environment wrote bytecode: their own __pycache__/dv_common.cpython-315.pyc exists.

DEMONSTRATED on a private copy of image/files (via TGOS_TEST_IMAGE_FILES):
- The suite's own loader leaves nothing (14 passed).
- r01's loader, run verbatim, creates __pycache__/tgos-protected-sysctlcpython-315.pyc.
- The guard test then fails.
So the reviewer's one-off red run (task b1r2kce5x, 15:21:57-15:22:55Z) is explained by another process writing into the shared working tree, not by anything the suite creates. I cannot determine whether r01's 15:07Z run or a later unrecorded re-run wrote the file.

IMPACT: in that state the guard reports a true fact (there is bytecode inside image/files). image/build/build.sh lines 44/46 prune __pycache__ and *.pyc, so the image is never affected.

AT MOST A TEST-HYGIENE NIT: the image engineer may make the guard independent of outside state (load from a temp copy, or remove any existing __pycache__ first). Evidence scripts that load image/files helpers should run with python3 -B; the diff-verdict skeptic's rerun/run_all.sh already does.

## Prover

**Tests:** Full unit suite on the shared repo (cd /srv/tgos-lab/repo && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/): 924 passed, 1 skipped at start and again at the end (evidence/fixes/round4/prover/unit-suite-shared-repo.txt, unit-suite-end.txt). The tree hashes were identical at start and end (evidence/fixes/round4/prover/tree-hashes-start.txt), so no engineer edited the tree during the proof. My private copy gives the same 924 passed, 1 skipped.

**D-009 (drafted as D-008) end to end:** D-008 is implemented as specified, with the exceptions listed in regressions (evidence/fixes/round4/prover/d008_end_to_end.txt, independent of the engineers' tests/pm2_support.py).
- Verdict set: tgos.policy.checks.VERDICT_CHECKS is exactly Epic's 12 plus K-6 and PM-2. dashboard/model.py derives its list from it and keeps no literal copy. An empty check list gives not_met with all 14 missing. The note names Epic's list, K-6 and PM-2.
- PM-2 off protected boots: n/a on fc45-generic, fc45-uki, tgos-dev-general and the new fc45-mokmanager. A failing attester report changes nothing there.
- Remote PM-2 only adds failures:
  - a 0.1.1 agent that reports nothing gets n/a and the genuine protected vector stays met_on_virtual_tpm;
  - honest 0.1.2 facts give PASS (attester-reported);
  - a reported /etc mask or sysctl drift gives FAIL;
  - junk (a list or string) or an incomplete report gives UNKNOWN, and {} gives FAIL; all of these are not_met.
- Local PM-2 fails closed: 25 fake-root cases through the unmodified cmd_status on the genuine measured boot. Every way the lock or the measured sysctls can be off gives FAIL, and facts that were not collected (no /proc/1/ns/user, a running cmdline that is not protected) also give FAIL.
- The facts can be collected inside tgos-status.service's exact sandbox (evidence/fixes/round4/prover/pm2_collect_probe.txt).
- Mutations V3, V4, V5 and V25 (n/a turned into unknown, fail-open) are all killed.
- Limits by design: remotely an /etc mask is only attester-reported, and removing tgos.mode=protected makes PM-2 n/a.
- Exceptions: the plymouthd boot-snapshot false fail, and the HTTP 400 on unhashable holder fields.

**Mutation:** 54 targeted mutations, each restoring one pre-fix behaviour, run in a private copy (/srv/tgos-lab/prover4/tree). The shared repo was never edited: its hashes match at start and end.
- 50 were killed: every finding's fix has at least one load-bearing test.
- 4 survived, all test gaps rather than code defects (the current code behaves correctly in my own checks):
  - V16: K-9's dmesg_restrict >= 1 requirement;
  - V23: MB-2/K-1 wiring of measured.boot_problem_remediation();
  - V24: K-6 UNKNOWN when there is no measured cmdline;
  - V29: iommu_type_lock.active=false with result ok.
- Counterfactual, current tests against pre-r4 code (evidence/fixes/round4/prover/counterfactual-pre-r4.txt):
  - test_verdict_r4: 175 fail, 10 pass;
  - test_bootpath_r4: 40 fail, 8 pass;
  - test_round4_protocol: 40 fail, 1 pass;
  - test_image_runtime: 13 fail, 1 pass;
  - the tests that pass on pre-r4 are controls only (method checks, off-protected-line controls, attack guards, a bytecode-hygiene check);
  - all 288 pass on the current tree.
- The round-3 prover's anchor and seal-parameter mutations are unchanged.
Evidence: evidence/fixes/round4/prover/mutations.txt, mutations-pass2.txt, mutations.py, prover3/prover3_mutation-current.txt.

**Vectors:** All four genuine vectors keep their verdicts with round-4 code:
- tgos-dev-protected: met_on_virtual_tpm. K-6 PASS. PM-2 is n/a with its 0.1.1 runtime and PASS with honest 0.1.2 facts. Locally it is also met with an honest fake 0.1.2 root.
- tgos-dev-general, fc45-generic and fc45-uki: not_met. fc45-uki now also shows K-6 UNKNOWN (no measured cmdline); it was already not_met.
- The new genuine fc45-mokmanager: not_met like fc45-generic, with MB-2 and K-1 PASS.

Evidence:
- through the real HTTP handler: evidence/fixes/round4/prover/genuine_vectors-current.txt;
- bypass/recon-current.txt and anchor/anchor_matrix-current.txt (G rows);
- d008_end_to_end.txt part 3;
- falsefail/ff3_4_genuine_mokmanager.txt.

Honest controls stay met on the re-measured genuine protected boot: Bazzite's real hardware kargs (taken read-only from both 0.1.1 images' bazzite-hardware-setup), NVIDIA kargs, quiet rhgb splash console=ttyS0, amd_iommu=on, harmless initcalls and ima_hash=SHA256 (evidence/fixes/round4/prover/variants.txt, falsefail/ff_matrix-current.txt K4/K5). mitigations=off now gives not_met, deliberately.

**lab/image-runtime-checks.sh review:** lab/image-runtime-checks.sh (sha256 bf72680a) cannot leave the VM unbootable: a mask or the systemd.mask= karg only stops the hardening unit, and step c's two rpm-ostree deployments prune the rollback deployment, which is documented. But it has these bugs:
1. reboot_wait races. It treats a failed ssh (empty boot_id) as 'the boot_id changed', and it waits at most 120 s after the first ssh success, which can be the OLD boot if sshd outlives 'sleep 10'. It then runs status and attest against a VM that is down, giving false FAILs. Shown with a simulated guest in evidence/fixes/round4/prover/reboot_wait_sim.txt: the original returns while the VM is down. Its comment promises to wait for plymouthd; it relies only on is-system-running --wait.
2. restore() clears MASKED/KARG_ADDED even when ssh or the command failed, and does not wait for ssh. An interrupt during a reboot can leave the VM masked or carrying the karg. Step a2 also clears MASKED without checking that unmask succeeded.
3. MASKED and KARG_ADDED are set only after the mutating command. An interrupt during the slow rpm-ostree kargs --append skips the restore.
4. Step a1 passes on ANY PM-2 failure. With the unit masked, PM-2 also fails through the missing result file, PID 1's CapBnd and the live holders, so a regression in mask detection would go unnoticed. The mask text also lies beyond the 400-character detail cut (live status-B.json: 920 chars), so the check has to read PM-2 evidence.failures.
5. Step c acts on a staged or pending deployment if one exists, and would also boot an unrelated update. There is no precheck.

Each of steps b, c and d detects its regression. Step b cannot tell PartOf= and the drop-in apart: either one alone keeps ptrace_scope at 1.

Precondition: the verifier's grub and shim allowlists must list 0.1.2's boot chain, or the baseline aborts.

Fixes are in a copy only: evidence/fixes/round4/prover/image-runtime-checks.fixed.sh, diff in evidence/fixes/round4/prover/image-runtime-checks.diff (passes bash -n). They wait for a new non-empty boot_id and for plymouthd to exit, make restore wait for ssh, use delete-if-present and keep the flag on failure, set the flags before mutating, require a1's PM-2 failures to name the mask, and refuse a VM with a pending deployment.

**Regressions and observations:**

- Honest-boot false fail (new in round 4). On every Protected Gaming Mode boot of a Bazzite-based TGOS with plymouth, the dashboard's boot-time snapshot will report PM-2 FAIL and not_met. Cause: packaging/dashboard/tgos-status.service (After=local-fs.target tpm2.target) runs before plymouth-quit. The lead's genuine 0.1.1 protected boot shows it: tgos-status starts and finishes at lines 313-340 of evidence/M6/tgos-dev-0.1.1/phases/protected/serial-console.txt, plymouth-quit starts at 394-395. plymouthd predates the CAP_SYS_RAWIO drop (evidence/M5/tgos-dev-protected.txt) and is counted as a live holder (case L14 in evidence/fixes/round4/prover/d008_end_to_end.txt). The dashboard only auto-refreshes a snapshot older than 15 minutes, so a user who opens it after login sees NOT MET. The verdict engineer asked for After=plymouth-quit-wait.service in tgos-status.service; it was not applied (the unit is unchanged). Fix: add After=plymouth-quit-wait.service there, or make the helper wait for plymouthd to exit.
- Remote robustness: an attester report whose PM-2 holder pid or starttime is a JSON array or object makes the verifier answer HTTP 400 'cannot use tuple as a set element' instead of a signed not_met result. Cause: the set built in src/tgos/policy/checks.py:393 (pm2_findings). Evidence: evidence/fixes/round4/prover/pm2_junk_http.txt (real HTTP handler) and d008_end_to_end.txt part 4. It cannot produce a pass. Fix: key holders on int-or-None values.
- Availability residual added by the PROTO-1 fix: the global MAX_OPEN_SESSIONS=1024 has no per-client quota, and sessions are created even for EK certificates that chain to no anchor. One unauthenticated client fills the table in 0.19 s and keeps it full at 8.5 requests/s, so honest attesters get 503 (evidence/fixes/round4/prover/session_cap_lockout.txt). Memory is now bounded, which the pre-r4 code was not. This belongs next to the documented connection-slot residual (E-033); suggest a per-source-address session cap.
- Cosmetic: on MokManager boots, the MB-2 and K-1 PASS details name PCR 4 #37 (MokManager) as GRUB (evidence/fixes/round4/prover/falsefail/ff3_4_genuine_mokmanager.txt).
- No verdict regression found: the genuine vectors, the 71-script round-2 battery, the 13-attack anchor matrix, the round-3 prover's independent attack and mutation, and the bypass f1/probe_* scripts show no not_met turning into met. The only met-to-not_met changes are local-mode protected controls that carry no PM-2 facts (fail closed by design) and the deliberate K-6 cases such as mitigations=off (evidence/fixes/round4/prover/round2-battery-stdout.txt, anchor/anchor_matrix-current.txt, prover3/, bypass/).
- Not run: the live part of evidence/fixes/prover2-reruns/harness/run_all.sh. Its uki phase starts the lead's VM fc45-uki, which is off-limits, and its GRUB phases are policy-equivalent to the offline battery and anchor matrix, which I did run.
- Observations for the lead (not round-4 defects): (a) A measured protected line can override TGOS's own sysctl hardening, e.g. sysctl.kernel.yama.ptrace_scope=0 or sysctl.dev.tty.ldisc_autoload=1 appended, and still get met: PM-2 compares running values with the measured line, not with data/protected-kargs.conf, and K-9 is informational (evidence/fixes/round4/prover/variants.txt). (b) Unverified candidate: usrhash=, roothash= and systemd.verity_* can mount a different /usr or / and are not in UNIT_CONTROL. Like editing ostree= on the protected line, this falls under the documented limit that userspace is not attested remotely. (c) D-008 is already used in DEVELOPMENT.md for another decision; renumber the verdict decision. (d) Unassigned FF item M1 (shim logging MokPolicy into PCR 14) still fails MB-2 and K-1 (ff_matrix-current.txt).

**Per finding:**

- F1: closed (evidence/fixes/round4/prover/bypass/f1_verdict_omits_k6-current.txt (16 of 18 parameters now not_met; pre-r4: all 18 met in f1_verdict_omits_k6-pre-r4.txt); evidence/fixes/round4/prover/variants.txt (dash spellings init-on-alloc=0, proc-mem.force-override=always, kgdboc.kgdboc=, rd.shell=false all not_met); mutations V1, V9, V10, V30 killed (evidence/fixes/round4/prover/mutations.txt, mutations-pass2.txt)) vfio_pci.ids= and ima_appraise=off stay met_on_virtual_tpm with K-6 WARN. This is deliberate: they are in K6_ADVISORY with selinux=0 and enforcing=0. The reasons hold (IO-1 counts the IOMMU; Secure Boot ignores ima_appraise=), but the lead has to accept this. A false fail the engineer did not list: K-6 counts on every distribution, so an honest init=/usr/lib/systemd/systemd (common on Gentoo and some Arch setups) now gives not_met.
- F2: NOT CLOSED (evidence/fixes/round4/prover/bypass/probe_misc-current.txt case A: an unpinned kernel digest is still met_on_virtual_tpm) Documentation only and [OPEN] by design (BYOVK). No code was expected this round. It remains a real gap.
- IMG-1: closed (evidence/fixes/round4/prover/image/r1_mask_lock_unseen-current.txt (part A: measured systemd.mask is not_met via K-6; part B: no longer byte-identical); evidence/fixes/round4/prover/d008_end_to_end.txt L3-L18 (local PM-2 fails for an /etc mask, an empty-file mask, a /run mask, a generator.early mask, a missing result file, a file from another boot or without boot_id, a degraded result, PID 1 CapBnd, usermodehelper/bset, live holders, CapInh-only holders, a thread holder, an unreadable namespace, an unreadable /proc/1/ns/user) and R2 (remote attester report gives FAIL); evidence/fixes/round4/prover/sk-image/sk_k6_unit_control-current.txt; mutations V2, V6-V8, V15, V17-V19, V26-V28 and I6 killed) Documented limits that remain: a remote verifier sees an /etc mask only if the attester reports it. Removing tgos.mode=protected makes PM-2 n/a (probe_misc case D stays met, by D-008 design). Test gap: mutation V29 survived (no test that iommu_type_lock.active=false with result ok fails PM-2), though my L11 shows the code does fail it.
- IMG-2: closed (evidence/fixes/round4/prover/image/r3_status_after_sysctl_drift-current.txt (output changes; K-9 names the drift); evidence/fixes/round4/prover/d008_end_to_end.txt L19-L21 (PM-2 FAIL 'measured 1, running 0'; a stricter value also fails); mutations V14, I4, I5 killed) I did not repeat the drop-in, PartOf= and SELinux behaviour live. The image engineer's live run covers it (evidence/fixes/round4/image/live/live-fix4-img.txt: system_conf_t label, 0 AVC denials). Test gap: mutation V16 survived (no test that K-9 requires dmesg_restrict >= 1 apart from drift).
- IMG-3: closed (evidence/fixes/round4/prover/image/r5_sysctl_path_confinement-current.txt (every target is below /proc/sys; the word is a clean-line problem); evidence/fixes/round4/prover/variants.txt (sysctl..kernel.yama.ptrace_scope=0 gives not_met with MB-2 and K-6); mutations V11, V12, I3 killed) 
- PROTO-1: closed (evidence/fixes/round4/prover/protocol/live_mem-current.txt and evidence/fixes/round4/prover/sk-protocol/proto1_live-current.txt: the reviewer's and skeptic's attacks, re-run live against my own 4 GiB-capped verifiers, get 413 or a broken pipe, with RSS at about 35-38 MiB and no OOM (pre-r4: OOM kill). Mutations P1 and P2 killed.) The fix adds a new availability residual: one unauthenticated client fills all 1024 session slots in 0.19 s and holds them at 8.5 sessions/s, so honest TPMs get 'verifier busy' (evidence/fixes/round4/prover/session_cap_lockout.txt). Its EK certificate need not chain to any anchor. There is no per-client quota.
- PROTO-2: closed (evidence/fixes/round4/prover/protocol/probe_minor-current.txt OBS-1 rc=1; evidence/fixes/round4/prover/sk-protocol/proto2_legacy_results-current.txt (genuine legacy results now rc=1, also with --challenge and --expect-ak-name); proto2_expired_control-current.txt; mutations P3, P4 killed) 
- PROTO-3: closed (evidence/fixes/round4/prover/sk-protocol/proto3_dashboard_env-current.txt: the forged TGOS_RUN_DIR is ignored (source 'none', not 'helper'); mutations P5 (root-ownership check) and P6 (env-redirect) killed) The reviewer's own probe_minor OBS-2 never reproduced, even before the fix (as the skeptic noted). The skeptic's faithful launcher repro was used instead.
- FF3-1: closed (evidence/fixes/round4/prover/falsefail/ff_matrix-current.txt G1 and ff_remediation-current.txt G1 (bootupd-specific detail and remediation; pre-r4 gave the systemd-boot text: ff_remediation-pre-r4.txt); evidence/fixes/round4/prover/sk-falsefail/sk_ff1_rollback-current.txt; mutations B1, B2 (union without the verify-grub checks), B9 (union off ostree) killed) The fix covers local appraisal only: an ostree-booted system with the installed data dir and tgos >= 0.1.2 in the rolled-back deployment. A remote verifier still fails until its own allowlist lists the build. I relied on the bootpath tests' simulated ostree layout plus the mutations and did not build my own layout. The skeptic's script uses explicit data dirs, so it shows no union, as expected.
- FF3-2: closed (evidence/fixes/round4/prover/falsefail/ff_ekchain-current.txt (TGL, EBG and MCC walks reach the OnDie root; 0 skipped intermediates; the script's later step crashes only because nothing is skipped any more); evidence/fixes/round4/prover/falsefail/ff_ekchain_part5-current.txt (the reviewer's context now gets the trust-store-gap remediation, a mismatch gets its own text, a silent TPM still gets 'Enable the TPM'); evidence/fixes/round4/prover/sk-falsefail/sk_ff2_session_status-current.txt (the CSME intermediate in ek_chain gives HTTP 200, was 400); mutations P7 (signature not verified) and V20 killed) data/tpm-roots/index.json is unchanged, so no new trust material was added.
- FF3-3: closed (evidence/fixes/round4/prover/falsefail/ff_matrix-current.txt K1/K2/K3 are met (pre-r4 not_met: ff_matrix-pre-r4.txt); evidence/fixes/round4/prover/variants.txt attack rows (tpm_tis_init, init_ima, pci_iommu_init, initcall-blacklist=intel_iommu_init, ima_hash=sha1, SHA256 followed by md5) all not_met; mutations B3, B4 killed) 
- FF3-4: closed (evidence/fixes/round4/prover/falsefail/ff3_4_genuine_mokmanager.txt (genuine fc45-mokmanager: MB-2 and K-1 pass, verdict equal to fc45-generic); ff_matrix-current.txt P5 (the reviewer's synthetic MokManager digest still fails, with the 'Reboot once' remediation); mutation B5 killed) Cosmetic bug left in checks.py: on a MokManager boot the MB-2 and K-1 PASS details call PCR 4 #37 GRUB, but #37 is mmx64.efi and GRUB is #38 (mb.boot_apps[1] is used instead of boot_path.grub_app).
- FF3-5: closed (evidence/fixes/round4/prover/falsefail/ff_remediation-current.txt S4 (firmware DMA-protection remediation) vs ff_remediation-pre-r4.txt (VT-d / Protected Gaming Mode text); mutation V21 killed) The FAIL itself stays, as documented policy.
- FF3-6: NOT CLOSED (evidence/fixes/round4/prover/sk-falsefail/sk_ff6_pcr4_prefix-current.txt and evidence/fixes/round4/prover/falsefail/ff_remediation-current.txt: P1 and P3 have the 'Boot TGOS directly' remediation and pre-shim problem text, K-1 still fails, and P4/P4b are met. Mutation B6 killed.) Only partly closed. The MB-2 detail still begins 'PCR 8 holds a GRUB kernel load that the boot path does not back (GRUB measurements extended after a boot GRUB did not run, ...)' (src/tgos/policy/checks.py:587). That is the post-boot-extension framing FF3-6 asked to drop. The bootpath engineer proposed a neutral prefix; the verdict owner did not apply it. Text only; verdict unaffected.
- FF3-7: closed (evidence/fixes/round4/prover/falsefail/ff_matrix-current.txt K6 is met (pre-r4 not_met); evidence/fixes/round4/prover/variants.txt: amd_iommu=off, onoff, on,off, on followed by off, and ON all stay not_met; mutation V13 killed) 
- FF3-8: closed (evidence/fixes/round4/prover/falsefail/ff_matrix-current.txt S1 is met (pre-r4 not_met with MB-2, SB-2, K-1); mutation B7 killed) The false fail is gone, but SB-2 does not disclose SPDM device authorities. measured.device_authority_warning() is never called from checks.py, so the requested SB-2 WARN is missing. Disclosure only; the verdict is the same.
- FF3-9: closed (evidence/fixes/round4/prover/falsefail/ff_remediation-current.txt (no systemd-boot anywhere; specific texts for P1, P5, G1) vs ff_remediation-pre-r4.txt (four systemd-boot texts); mutations V22, B8 killed) Test gap: mutation V23 survived. If checks.py ignored measured.boot_problem_remediation(), no test would fail, because the bootpath tests call the function directly. The integration works today, as the repro shows.
- L1: closed (mutation P8 killed (tests/test_round4_protocol.py::test_virt1_unknown_is_not_a_virtual_platform); src/tgos/policy/checks.py VIRT-1 comment updated) Lead finding with no round-3 repro; proven by test plus mutation.
- L2: closed (mutation P9 killed (35 tests fail without the attester-reported label); src/tgos/dashboard/model.py BASIS has 'attester-reported' and 'measured+attester-reported') 
- L3: closed (tests/test_bootentries.py (17 fail on pre-r4: evidence/fixes/round4/prover/counterfactual-pre-r4.txt); mutations I1 (entries for non-TGOS deployments) and I2 (no '[ -f ]' guard) killed; image engineer's live guard test evidence/fixes/round4/image/live/live-fix4-img.txt step L) Closed offline. The lead still has to re-run lab/image-leave-test.sh on 0.1.2; I could not boot a TGOS image under the lab rules.
- L4: closed (evidence/fixes/round4/prover/d008_end_to_end.txt L1 (holder recorded, since exited: PASS) and L14-L17 (live holder, CapInh, thread, unreadable namespace: FAIL); mutations V17, V18 killed) The finding is closed, but the fix causes a regression on every honest boot (see regressions): tgos-status.service takes its boot snapshot while plymouthd still runs.
- L5: closed (image/files/usr/libexec/tgos/tgos-protected-hardening header: the cost paragraph now names forced cap_sys_rawio file capabilities and cyclictest (comment only, as specified)) 
