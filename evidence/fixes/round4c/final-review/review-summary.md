# Independent review of the code changes after round 4c (2026-12-08)

Generated from the workflow journal (`wf_bbf67293-9e9`): one reviewer, then a skeptic who tried to refute each finding. The changes: [all-changes-after-round4c.diff](../lead/all-changes-after-round4c.diff). All findings are fixed in 0.1.4.

No critical finding. We found no single word that weakens the TGOS 7.3.5 kernel through the new rules under normal conditions, and no common honest gaming PC that newly fails.

One high finding concerns the verifier, not the TGOS image. `disableapic` is the twin of the newly counted `nolapic`, and it is still met. Older kernels signed by keys on the list honour it: v6.12 has it, v6.18 and later do not, and neither does the TGOS 7.3.5 kernel. It is a one-line fix.

The other five findings are low:
- The `video=efifb:` rule counts only `base:` and misses equivalent forms.
- Three pieces of the patch have tests that do not test what they say, or no test at all. The code they cover is currently correct.
- Backticks around the MB-2 command undo its quoting.
- Some removal commands name the wrong word.
- A pre-existing dashboard crash exists on a huge signed `issued_at`.

Limits:
- Everything ran offline. We booted nothing, so the effect of `disableapic` comes from the v6.12 source (its handler is the one `nolapic` calls) plus the `nolapic` boots made for the change.
- We read upstream v7.3 sources from GitHub for `early_printk.c`, `trace.c` and `video/cmdline.c`. We did not read the OGC-patched tree.

All scripts and outputs are in C:\Users\user\Claude Code\Trusted Gaming Linux\evidence\fixes\round4c\final-review\. We did not change src, data, tests or image.

## FR-1 (high; skeptic: confirmed, medium): `disableapic`, the original name of `nolapic`, is not counted: IO-1 and K-6 pass

**Scenario:** In Linux v6.12, arch/x86/kernel/apic/apic.c has early_param("disableapic", setup_disableapic), and setup_nolapic() only calls it ('same as disableapic, for compatibility'). The alias is gone in v6.18 and later, and the TGOS 7.3.5 kernel does not contain the string, so the sweep of that kernel could not find it. The verifier also accepts other kernels signed by keys on the well-known list (Debian, Canonical, AlmaLinux, Rocky and others), and its own code says that it cannot bind the kernel version. A client that boots such an older signed kernel with the required line plus `disableapic`, and whose agent lies about the IOMMU groups, gets a met verdict although the IOMMU driver does not start. An honest agent or a local `tgos status` would still report 0 IOMMU groups. A TGOS machine on its own kernel is not affected. We did not boot a 6.12 kernel: the effect is inferred from the identical handler and the nolapic boots made for the change.

**Repro:** evidence/fixes/round4c/final-review/verifier_words.py (real Verifier on the sealed protected vector), output verifier_words.txt: 'nolapic not_met [IO-1, K-6]', 'disableapic met_on_virtual_tpm []'. words.py / words.txt: disableapic and disableapic=1 are 'met' on the protected and the general line. Kernel source excerpt: disableapic-v6.12.txt.

**Fix:** In cmdline.iommu_prevented() use `elif k in ("nolapic", "disableapic")`. Add disableapic and disableapic=1 to test_nolapic_keeps_the_iommu_from_starting.

**Skeptic:** Real. We re-ran the repro: nolapic gives not_met [IO-1, K-6], disableapic gives met_on_virtual_tpm with nothing failing. Kernel sources fetched from GitHub: early_param("disableapic") is in v5.14, v6.12 and v6.13 and is gone from v6.14 on (the finding's 'gone in v6.18 and later' is true but imprecise). setup_nolapic() only calls setup_disableapic(). In v6.12, x86_vector_alloc_irqs() returns -ENXIO when apic_is_disabled, so dmar_set_interrupt() reports 'No free IRQ vectors'. That is the same failure seen with nolapic, so the inference is sound, although nobody booted it. Such kernels are reachable. K-1 pins shim and GRUB to the Fedora allowlists but not the kernel (threat-model R10), and the listed Fedora CA (20200709) and ublue key (20240711) should also cover older Fedora and Bazzite kernels below 6.14. No Debian kernel is needed. cmdline.py itself says that no decision may depend on the kernel version. We rate it below high or critical for four reasons. The TGOS kernel ignores the word. The attack needs a swapped old kernel plus a lying agent, and accepting old signed kernels is a documented residual. IO-1 already states that the active IOMMU state cannot be proved remotely, so switching VT-d off in firmware that logs no PCR 7 event gives the same result without any word. The machine also runs on one CPU without MSI. The fix is one line: accept `disableapic` next to `nolapic`, with a test. Take it before release.

## FR-2 (low; skeptic: confirmed, low): The efifb rule counts only `base:`; model names, the global form and oversized stride/height have the same kind of effect and are met

**Scenario:** efifb_setup() calls efifb_setup_from_dmi() for every element. Names such as macbook, mini, imac7 or mbp61 set a fixed physical base from a table in the TGOS kernel (0x40010000, 0x80000000, 0x90030000, 0xc0010000 and others), which can be RAM on a PC. `video=macbook` without 'efifb:' works too, because video_get_options() falls back to the global option. `video=efifb:stride:65536,height:16384` keeps the base but enlarges the mapping beyond the real frame buffer. Low because, as for base:, it only matters where efifb drives the screen. TGOS has CONFIG_SYSFB_SIMPLEFB=y, so efifb is used only when the firmware mode is not simplefb-compatible. We did not boot this.

**Repro:** efifb_table.py reads the table from /srv/tgos-lab/r4b-verdict/kernel/vmlinux (efifb_table.txt: 'video=efifb:macbook base=0x80000000'). verifier_words.txt: video=efifb:macbook, video=macbook and video=efifb:stride:65536,height:16384 are all met_on_virtual_tpm, while video=efifb:base:0x80000000 is not_met.

**Fix:** For values that start with 'efifb:', accept only the elements off, nobgrt and nowc (and empty ones) and count everything else. For a global video= value without ':', count an element that equals a name in efifb_dmi_list. Ordinary connector modes stay uncounted.

**Skeptic:** Partly right. Confirmed: efifb_setup() calls efifb_setup_from_dmi() for every element, the model names set a fixed lfb_base, video=macbook reaches efifb through the global-option fallback, and both words are met while base: is counted. We also read the name table from the TGOS vmlinux. Wrong: the stride:65536,height:16384 example does nothing. screen_info.lfb_linelength is a __u16, so 65536*4 is cut to 0 and efifb_probe() returns -ENODEV. A smaller stride such as 16383 would still enlarge the mapping, mostly into neighbouring MMIO. The impact is also smaller than stated. x86 ioremap() refuses any range with System RAM pages that are not PageReserved, so ordinary RAM cannot be mapped this way. Only a range made up entirely of reserved pages (such as the kernel image) at one of the few fixed addresses would work, and only where efifb drives the screen. TGOS has SYSFB_SIMPLEFB=y and simpledrm. Not booted. This is a consistency gap in a defence-in-depth rule and does not block a release. An allowlist of efifb elements plus the model names would be a reasonable fix.

## FR-3 (low; skeptic: confirmed, low): Tests of the patch that cannot fail for the reason they state, and one quoting site without a test

**Scenario:** (a) test_the_remediation_command_can_be_pasted claims 'no expansion, no second command', but it checks with shlex.split(), which neither expands $(...) nor splits at ';'. All 5 cases pass with the quoting removed, although the same command then runs the injected code in a real bash. Only a '^' in a trace_instance case catches the regression, by accident, through assert_counted. (b) test_trace_instance_hidden_behind_a_tab_counts uses the protected line, where any tab already counts as 'not clean'. It passes with the whole trace_instance rule removed. (c) The quoting in measured.boot_problem_remediation() (the MB-2 command) has no test: with it removed, 12 test files give the same result as before. The shipped code is correct in all three places, so this is a regression risk only.

**Repro:** bash evidence/fixes/round4c/final-review/weak_tests.sh, output weak_tests.txt: (1) '5 passed' without quoting, and the real bash prints INJECTED; (2) '1 passed' with the rule removed; (3) mutated and original both '2 failed, 929 passed', with no additional failure. The 2 failures also occur in the unmodified scratch copy.

**Fix:** (a) Run the printed command in `bash -c` with a stub sudo function and compare its argv, with a canary for injected commands (commands.py does this). (b) Use the GENERAL line and assert that a finding contains 'trace_marker_raw'. (c) Add an MB-2 case such as initcall_blacklist=ima_init$(x).

**Skeptic:** All three parts reproduced with weak_tests.sh in a scratch copy. (a) With the quoting removed, the 5 can_be_pasted cases still pass, because shlex.split() neither expands $() nor splits at ';'. A real bash then prints INJECTED. (b) The tab test still passes with the trace_instance rule disabled, because a tab on the protected line already counts. (c) With the MB-2 command unquoted, the 12 test files that mention kargs or remediation give the same result as without the change (2 failed, 929 passed, no additional failure). The shipped code is correct in all three places, so this is only missing regression protection.

## FR-4 (low; skeptic: confirmed, nit): MB-2 wraps the quoted command in backticks, so a word with a backtick runs code if the text is pasted with them

**Scenario:** The measured word initcall_blacklist=ima_init`touch${IFS}CANARY` is printed as `sudo rpm-ostree kargs --delete='initcall_blacklist=ima_init`touch${IFS}CANARY`'`. In CLI text the outer backticks look like part of the command. Pasted with them, the shell ends the outer substitution at the inner backtick and runs the attacker's part as the user. Without the outer backticks the command is safe, as are the K-6 and IO-1 texts, which use none. It needs an attacker who already controls the boot line and a user who copies the backticks.

**Repro:** evidence/fixes/round4c/final-review/commands.py, output commands.txt: for that word, MB-2 gives files=[] when pasted without the backticks and "pasted WITH the backticks: files=['CANARY']".

**Fix:** Drop the backticks around the command in measured.boot_problem_remediation() and use the same form as checks._kargs_delete(), or show the generic text when the word contains a backtick.

**Skeptic:** Reproduced: commands.py gives the same output as before, and CANARY is created only when the MB-2 text is pasted including its surrounding backticks. measured.boot_problem_remediation() does put backticks around the quoted command. It needs an attacker who already controls the boot line of the machine, which normally means root or physical access, and a user who copies the Markdown-style delimiters. The same command in K-6 has no backticks. It gives such an attacker almost nothing new and does not change a verdict. Dropping the backticks is a trivial clean-up.

## FR-5 (low; skeptic: confirmed, nit): The printed removal command names a wrong word for some values on general lines

**Scenario:** _first_token() cuts the finding at the first ': '. The measured argument 'init=a: b' therefore gives `--delete=init=a`, not the real word. A non-ASCII word is shown as latin-1 text, so 'init=é' gives a command for 'init=Ã©'. rpm-ostree would look for a parameter that is not there, so the user cannot fix the machine with the shown command. Nothing dangerous runs. On protected lines the generic text appears instead. This was there before the reviewed patch, but the new docstring of kargs_delete_command() promises a command that works for any word.

**Repro:** evidence/fixes/round4c/final-review/commands.py, output commands.txt: "'init=a: b' [general] ... --delete=init=a" and "'init=é' [general] ... --delete='init=Ã©'".

**Fix:** Carry the token with the finding instead of parsing it back out of the text. Use the generic '<parameter>' text when the token is not printable ASCII or contains a space.

**Skeptic:** Reproduced: on the general line 'init=a: b' gives --delete=init=a, and 'init=é' gives a command for the latin-1 misreading. _first_token() cuts at the first ': '. ostree_kernel_args_delete() compares the value exactly and answers "No karg 'init=a' found", so the command fails with an error and normally removes nothing else. The verdict stays not_met, which is correct, and the finding text shows the parameter. Protected lines get the generic text. It only affects boot words with ': ' or non-ASCII characters, which honest machines practically never have, and the cut in _first_token() was there before the reviewed patch. Cosmetic.

## FR-6 (low; skeptic: confirmed, nit): The dashboard model crashes on a signed result with a huge integer issued_at (pre-existing)

**Scenario:** The new _utc() and result_lifetime() handle a 400-digit integer correctly ('invalid'). A few lines earlier, however, dashboard/model.py line 792 calls float(r['issued_at']) and catches only TypeError and ValueError, so OverflowError escapes from build_model(). The result must be signed with the pinned verifier key, so only a faulty or compromised verifier can cause it.

**Repro:** evidence/fixes/round4c/final-review/dashboard_overflow.py, output dashboard_overflow.txt: issued_at = 10**400 gives 'OverflowError: int too large to convert to float' at model.py line 792. The normal result and 10**17 work.

**Fix:** Add OverflowError to the except clause, or use service._finite_number().

**Skeptic:** Reproduced: issued_at = 10**400 in a result signed with the pinned key raises OverflowError at dashboard/model.py line 792, because the except clause catches only TypeError and ValueError. DashboardWindow.reload() calls build_model() without a guard, so the view would not load. Only the pinned verifier key can sign such a result, so it takes a faulty or compromised verifier, which could simply sign false verdicts. The effect is a local display failure that fails closed, and the reviewed patch did not introduce it. Adding OverflowError to the except clause is enough.

## What held

- Honest machines: about 110 real gaming words, each on the protected and the general line. They cover connector modes, efifb:off, vesafb:off, serial consoles, earlyprintk=vga/efi/ttyS0/xdbc, NVIDIA, amdgpu, i915 and xe options, initcall_blacklist=simpledrm_platform_driver_init, amd_pstate, split_lock_detect, pci and nvme options, nolapic_timer and lapic. All are met except iommu=pt, which is correctly rejected (words.txt).
- earlyprintk=: compared with the upstream v7.3 setup_early_printk() and early_pci_serial_init(). The 'mmio' and 'pciserial' with 'force' substring tests cover every form the kernel accepts as a memory address or a forced device. Without 'force' only a 16550-class device is accepted.
- trace_instance=: compared with the upstream v7.3 enable_instances(). '@<digit>' covers every address form, and the spelling trace-instance= counts too.
- ramoops.mem_address= is declared with module_param_hw in upstream v7.3, the class of parameters that lockdown refuses, so it is not an open hole of the same kind. We checked this in the source only.
- Removal commands: we ran them in a real bash with a stub sudo. Words with ; $() ${IFS} backticks, single and double quotes, a leading '-' or '--', and $0x1000 reach rpm-ostree as one argument and nothing else runs. The only exception is the backtick wrapping of MB-2 (FR-4).
- Cost: hostile lines of 1.2 KB, 16 KB and 200 KB aimed at each new rule, including quote characters that shlex.quote expands. At most 0.10 s CPU, 4.1 MiB peak memory, a 470 KiB result and an 80 KB remediation text; nothing grows without bound (cost.txt).
- Signed lifetime: negative, huge, NaN, boolean, string and missing values, and years outside the calendar. No crash in result_lifetime() or _utc().
- Verifier shim list: interpret() receives self.wk.shims, and test_the_verifier_reads_the_log_with_its_own_shim_list fails when the argument is removed.
- Games page: the profile equals VERDICT_CHECKS. The tests show that a failing K-6 or PM-2 makes it 'not satisfied' and that the honest protected capture stays satisfied.
- Mutation of the patch: the nolapic, pciserial (both directions), video base (both directions), shim list and _utc mutations are each caught by a test (mutations.txt). The exceptions are in FR-3.
- The six relevant test files pass in the repository: 498 passed.
