# Review of 3b886e6..6c00777 (B1/B2), independent

## Findings

**RB1-1 (low-medium): the cap is lenient on lines where systemd runs the barriers.**
image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-pcr-cap.sh (`case ... *tgos.mode=protected*`) matches the raw text. systemd unquotes
(proc-cmdline.c:strv_split_full EXTRACT_UNQUOTE; condition.c:128-142 streq), so `tgos.mode="protected"` and `tgos.mode=prot''ected`
make ConditionKernelCommandLine true. The script's header says "every line on which the barriers and tgos-measure-deployment run
... names it": false. On such a line with a TPM2 table, strict=0, so a failed cap (`--graceful ... || echo; exit 0`) lets the
emergency shell start with PCR 11 uncapped. For `tgos.mode="protected"` `systemd_reads_protected` is True and `cmd.protected` is True, so K-11's
own domain is affected. tests/test_pin_initrd_scripts.py:96-109 (`test_the_cap_is_strict_wherever_k11_can_pass`) only tries
lines that contain the raw substring, so it passes for the wrong reason. End to end through a GRUB-measured line the
fixture escapes `"` as `\"` (cs.log_for), so K-11 PASS on a quoted form was not reached: not shown for K-11, shown for the cap.
`tgos.mode=prot''ected` is also not `cmd.protected`, so the verifier applies none of the protected-only K-6 rules to a start where
systemd measures. Fix: also strict when the line contains a quote or backslash next to the word, or reuse systemd's split.
Test: /tmp/e260/review/test_review.py::test_RB1_1_* (3 cases, all fail now). I confirmed with systemd-analyze 255 (v262 not
installed) that `tgos.mode="protected"` and `tgos.mode=prot''ected` evaluate true, `x="a tgos.mode=protected"`, `TGOS.mode=`,
`tgos_mode=`, `rd.tgos.mode=` and a trailing backslash evaluate false.

**RB1-2 (low): on General starts the cap now really extends PCR 11.** tgos-pcr-cap.sh exports SYSTEMD_FORCE_MEASURE=1 on every
call, so the non-strict `--graceful` branch measures too (before, measured-OS off made it a no-op). It touches no persistent object
(extend_pcr_now, pcrextend.c:~300-335, only tpm2_pcr_extend_bytes), but test_elsewhere_the_cap_is_tried... only checks the arguments, not that
General emergency shells now extend PCR 11. Behaviour change, probably intended; not shown to be harmful. No test.

**RB1-3 (low, documentation/test): drop-in tests read text only.** test_each_barrier_runs_on_protected_starts_only... asserts the
exact lines, not systemd's behaviour. The behaviour is right (see sound list), but the claim "fails on old code" rests on text.

Nothing found that makes K-11 PASS on a start whose barriers did not run, apart from the quoted cases above for the cap.

## Checked and sound
1. Empty assignment: load-fragment.c:3162-3166 (`config_parse_unit_condition_string`: empty rvalue frees the whole condition list, all Condition types). Unit file is read before drop-ins, so the re-added conditions (ConditionPathExists, ConditionKernelCommandLine) stand. Conditions are ANDed. The three drop-ins restate the original path condition (units/systemd-pcrphase-initrd.service.in:17, -sysinit :17, systemd-pcrphase.service.in:15). The barriers stay wanted by initrd.target/sysinit.target (units/meson.build:665-683). tgos-measure-deployment.service is added to initrd.target.wants (module-setup.sh:52) and now runs under the same condition as its barrier.
2. SYSTEMD_FORCE_MEASURE: efi-loader.c:319-322 returns it before the cmdline and UKI checks; pcrextend.c:581 calls efi_measured_os; the unit's Environment reaches ExecStart and ExecStop. A unit Environment overrides a manager value (so `systemd.setenv=SYSTEMD_FORCE_MEASURE=0` does not stop it; K-6 still flags it).
3. Persistent objects: PID 1 evaluates `ConditionSecurity=measured-os` via efi_measured_os with no FORCE variable (condition.c:858) and no tpm2_measured_os word, then efi_measured_uki (false for GRUB). Gated off: tpm2-setup-early (:17), tpm2-setup (:18), pcrproduct, pcrnvdone, pcrosseparator, pcrmachine, pcrfs*, pcrlogin@, pcrextend.socket (:16), tpm2-clear, factory-reset, storage-target-mode; pcrlock units and socket use `measured-uki` (not affected by FORCE). The only runs with FORCE are plain-word PCR 11 extends (pcrextend.c:182-198 default mask PCR 11); the NvPCR path is only taken with --nvpcr/--product-id/--login. The change does not set `systemd.tpm2_measured_os` anywhere (grep image/data/src). tgos-update-kargs removes a stale `systemd.tpm2_measured_os=1` from older entries (the key is no longer in protected-kargs.conf, so `kept_protected` does not keep it).
4. K-11 vs systemd (compared with systemd-analyze): exact streq, case-sensitive, '-'/'_' not relaxed, `rd.` not stripped (condition.c:131-133), words after `--` still count (proc_cmdline_strv is not filtered, proc-cmdline.c:176-190), a second `tgos.mode=` value does not hide the word, and `x="a tgos.mode=protected"` and a trailing backslash read false in both. `container=` (which makes systemd read PID 1's argv) and `SYSTEMD_*` env words are K-6 findings on protected lines (cmdline.py:1394-1460), and K-11 requires K-6.
5. lsattr: tgos-pin-config.sh `flags=$(lsattr ...) || flags=""` then `${flags%% *}` reads only the flags field, so a V in the path does not count (test covers it). build.sh, module-setup check()/install() and programs.txt all use lsattr; tests/test_verity_migrate.py:test_the_build_needs_no_package_from_the_network is true. Not verified: that btrfs reports FS_VERITY_FL through FS_IOC_GETFLAGS (no kernel source here); a wrong answer fails safe (no verity required, K-11 reports the mode).
