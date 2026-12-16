# Review: wip/initrd-panic-restart (badcfe9 vs ea38a34)

I read the diff, the stored greenboot 0.16.7 units and the tests. The three test files pass (182 passed). I did not run a VM or a real boot, so the systemd and kernel points below come from my reading of the docs and source and are not tested here.

## Findings

### HIGH
None found. The mechanism looks sound.

### MEDIUM

**M1. The real root's `systemd-sysctl.service` can end the protection early, and the sysctl.d claim is not checked in the repo.**
Files: `tgos-panic-restart-end` lines 3-6 and `tests/test_panic_restart.py::test_a_sysctl_d_setting_wins_over_the_kernels_default`.
- The real root's `systemd-sysctl.service` (sysinit) applies every sysctl.d file, `kernel.panic` included, long before the health check.
- If a sysctl.d file sets `kernel.panic=N` with N≠10, then at the end unit `now≠noted`. The script leaves it alone and removes the note. The restart-on-panic window is then N seconds, not 10, and it never ends, because the system's own setting is a restart.
- If it sets `kernel.panic=0`, the protection stops at sysinit, before the check has run. A panic in the window after sysinit and before the check (the longest part of a start) then stops the PC.
- The script comment and the test say "Bazzite's ramoops recipe writes kernel.panic = 5". I found no `kernel.panic` or `ramoops` file in `image/`, `data/` or `docs/`. I cannot confirm that Bazzite ships it. If it does, the stated intent ("keep Bazzite's default, stop on a panic, after a healthy start") is false for Bazzite.
- Fix: check the base image's `/usr/lib/sysctl.d`, `/etc/sysctl.d` and `/usr/lib/systemd/system/*sysctl*` once. If a setting exists, either record the value that `systemd-sysctl` would apply (`systemd-analyze cat-config sysctl.d | grep kernel.panic`), or add a drop-in `After=systemd-sysctl.service` and re-write 10 afterwards. If none exists, say so in the comment and test. What would settle it: `grep -r kernel.panic` in the built image.

**M2. D-130 is cited everywhere but has no record in `docs/decisions.md`.**
`grep D-130 docs/decisions.md` finds nothing. CLAUDE.md rule 3 and "How work is done" require a record for a choice between alternatives. Also missing from the diff, for the same reason: DEVELOPMENT.md row E-nnn, `docs/status.md`, and a known-issue entry for the new failure window. The commit is marked WIP, so this may be intended. Fix: add them before merge. The doc claims should also say VIRTUAL or UNTESTED, because nothing was run in a VM (rule 2).

**M3. The protection never ends in some cases, and a failed end unit can leave `kernel.panic=10` for the whole session.**
- (a) If greenboot's check is not part of the start (greenboot disabled or masked, or `greenboot-success.target` never queued), 10 stays for the whole session. This matches the stated "until the check passes" design. But it is a silent change to Bazzite's default for anyone who disables greenboot. Say so in the docs.
- (b) `tgos-panic-restart-end` line 15, `exit 1` on a malformed note, leaves 10 in place and the note in place. The unit then shows as failed, and the system reads "degraded". The same happens on `echo 0 > $PANIC` failure (line 24). Both are unlikely. For a malformed note, consider removing it and still writing 0 only if `now` is 10.
- (c) `read -r noted < "$MARK" || exit 0` (line 13): a note without a trailing newline makes `read` return 1, so the script exits 0 silently and leaves 10 forever. `echo` always writes a newline, so this is low. Use `read -r noted < "$MARK" || [ -n "$noted" ] || exit 0`.

### LOW

**L1. `Requisite=` plus `After=` through `.wants`: sound, with a caveat on how the failed case shows.** (`tgos-panic-restart-end.service`.)
- Pass: `greenboot-success.target` has `After=greenboot-healthcheck.service` and `Requires=boot-complete.target`. The check has `RequiredBy=greenboot-success.target`, `Wants=greenboot-success.target` and `Before=boot-complete.target`. The target's start job succeeds only if the check's job succeeded. The end unit's job is `After=` the target, so it runs after the target is up. Requisite adds a verify-active job on the target, which merges into the target's start job. The end unit runs, and the Condition on the note then passes.
- Fail: the target's job fails with a dependency error. The end unit's Requisite job fails with a dependency error, and the script does not run. A job failing on a dependency does not put the unit in the `failed` state, so I would not expect "degraded" from this. I am fairly sure but not certain. A VM boot with a planted failing check would settle it: `systemctl is-system-running`, and `systemctl status tgos-panic-restart-end`.
- Cycles: the end unit has the default dependencies (After sysinit/basic, Before shutdown). Nothing orders multi-user.target or boot-complete.target after it, because it has no `WantedBy` or `Before`. The target Wants it but does not wait for it, so there is no cycle. The comment in `tgos-verity-migrate.timer` about a cycle with boot-complete.target does not apply here.
- Race: both the check and the end unit are in the same start transaction, so the order is fixed by `After=`. A restart of `greenboot-healthcheck` by hand is refused (`RefuseManualStart`), so a second pass is not a worry.
- The test `test_the_real_root_part_runs_only_after_a_passed_check` only reads text. Nothing runs systemd. Mark "UNTESTED in a real boot" in the docs, and keep the existing check that the stored greenboot units match.

**L2. The note in `/run` survives switch-root: yes.** systemd moves `/run` (`mount --move`) into the new root, as it does with `/dev`, `/proc` and `/sys`, so `/run/tgos-panic-restart` is there. One caveat: the file is created before SELinux policy is loaded, so it may be unlabeled. A service in an unconfined domain reads and removes it without trouble, but if the unit ever gets a confined domain it could be denied. Check `ls -Z /run/tgos-panic-restart` in the first VM run, and look for AVC denials.

**L3. `ConditionKernelCommandLine=!panic`: correct for the listed cases.**
- For a word without `=`, systemd matches the key and ignores any value. So `panic=5` matches, and the unit is skipped. `panic=0` also matches, so an explicit `panic=0` from the owner is respected.
- It compares whole keys, so `panic_on_warn=1` and `oops=panic` do not match: the first is a different key, and `panic` is the value of the second. Dash and underscore are treated as equal in keys. This is right.
- Note: the script's own `now != 0` test already covers `panic=5`. The condition adds only the `panic=0` case.

**L4. "Before udev" is early enough for drivers loaded by udev, not for everything.**
- PID 1 mounts `/proc`, `/sys` and `/run` before it starts any unit, so `/proc/sys/kernel/panic` is there. The unit has no `After=` at all, so it runs in the first batch, in parallel with other early units.
- It does not cover a panic in built-in drivers or in the initramfs before systemd starts. A `panic=10` kernel argument would cover those, but the owner may want it off after the check. Document the gap.
- `Before=systemd-udev-trigger.service sysinit.target initrd-switch-root.target` is not enough to guarantee ordering against modules loaded by `systemd-modules-load.service`. Consider adding `Before=systemd-modules-load.service`.

**L5. `systemd-sysctl --prefix=kernel.panic`: right.**
- `--prefix` filters with `path_startswith` on the converted path components, so `kernel.panic_on_oops`, `kernel.panic_on_warn` and `kernel.panic_print` are not matched. `kernel.panic` itself and children are.
- A `-kernel.panic` line (ignore errors) also works.
- It reads `/etc/sysctl.d`, `/run/sysctl.d`, `/usr/lib/sysctl.d`, `/usr/local/lib/sysctl.d` and `/etc/sysctl.conf`, with the usual precedence.
- In the sandbox it should work: `ProtectSystem=strict` leaves `/proc` and `/sys` as they are (writes to `/proc/sys` need `ProtectKernelTunables=`, which is not set). `PrivateNetwork` does not change `kernel.*`. `/run` is writable for the `rm`. `NoNewPrivileges` does not matter. The test uses a stand-in, so `systemd-sysctl` was never run under this sandbox. Mark UNTESTED.
- Edge: `systemd-sysctl` exits non-zero if any matching line fails. The script handles that, and `kernel.panic` stays 0. Good.

**L6. Edge cases in the scripts.**
- Start script, a missing `/proc/sys/kernel/panic`: bash prints its own error, and the message "set before TGOS; left as it is" is misleading. The test covers the result but not the wording.
- Locale: all values are ASCII digits, and the regex `^[1-9][0-9]{0,3}$` under bash may match other digits in some locales. The test with fullwidth digits passes today. Setting `LC_ALL=C` at the top of the end script is cheap.
- `set -u` is safe: `now` and `noted` are set before use.
- `WAIT=10` is fixed. A panic with a slow disk write (pstore) is fine.

**L7. Interactions.**
- kdump: with a crash kernel loaded, a panic goes to the crash kernel first. `kernel.panic` then only applies if kexec fails. The crash kernel's own initramfs does not include 99tgos-pin unless the module is included there, so a kdump boot would not get 10. It would then stop where it would have stopped before. Not harmful.
- `CrashAction=reboot`: covers the initramfs's systemd crashing. This change covers the kernel panic after hand-over. No overlap, no conflict.
- `tgos-rawio-lock`: no ordering either way, and the test checks that. OK.
- During a game after a healthy start: the note is gone and `kernel.panic` is the system's own value, so Bazzite's default holds, except in M1 and M3.
- A red start (failed check) keeps 10 for the whole session, as designed (the count must go on). Worth a line in `docs/install-and-recovery.md`.

**L8. `smartctl -n standby`.**
- smartctl(8): `-n MODE` makes smartctl exit with status 2 without checking the disk if it is in the given mode or a lower power mode. `standby` also covers `sleep`. I am confident about status 2 (FAILPOWER, bit 1).
- With `--json=c` the exit status is also in `smartctl.exit_status`. I am less sure whether JSON is printed in this case. Either way, the judge reads the status first, so a missing or empty JSON gives "unknown". Your test with a fake smartctl cannot tell. A real sleeping disk would, which the lab can try.
- An awake disk: smartctl sends one extra non-data ATA command (CHECK POWER MODE) first, then reads as before. It gives the same output. A disk that reports "idle" or "active" is read as before. A disk that spins up slowly while the kernel probes it can still answer "active" and then be slow, so the 8 s limit remains the backstop.
- Side effect: a disk asleep at the start reads "unknown" for the whole session, because the real root has no CAP_SYS_RAWIO. The comment says "udev wakes it later anyway" and that only this start's reading is lost. Say it in the user-facing text too.
- `judge` wording "found it asleep" for bit 0 as well as bit 1 is slightly loose: bit 0 is a command-line error. It is acceptable.

## Gaps in the tests (faults the tests would miss)

1. No mutant or test for the end script writing a wrong value (`echo 1` instead of `echo 0`) when no sysctl.d setting exists. The final-value assertion probably catches it, but `planted_faults.py` has no such fault. Add one.
2. Nobody reads the sandbox lines of the end unit. Adding `ProtectKernelTunables=yes` (which would make `/proc/sys` read-only and break the write) passes every test. Add a test that bans `ProtectKernelTunables`, `ReadOnlyPaths=/proc` and `InaccessiblePaths=/proc`.
3. The build link is tested as a string. Resolve the symlink target against `image/files/usr/lib/systemd/system` instead.
4. No `systemd-analyze verify` run on either unit (typos, cycles). Add it, skipped when the tool is missing.
5. No test for a sysctl.d file that sets `kernel.panic` at sysinit (M1).
6. `ConditionKernelCommandLine` semantics are tested by text only. Keep a VM check with `panic=5`, `panic=0` and `panic_on_warn=1`.
7. `evidence/fixes/panic-restart/` holds the planted-faults tool but no recorded output (`mutants.txt`).

## Not settled without a VM or a real boot
- Whether the failed-check case shows "degraded" (L1).
- Whether `systemd-sysctl` works in the unit's sandbox and what the note's SELinux label is (L1, L2, L5).
- Whether a real kernel panic in the new PID 1 restarts the PC after 10 s (the stated case): run a VM with a broken `/usr/lib/systemd/systemd` library.
- What `smartctl --json -n standby` prints for a sleeping disk (L8).
- Whether the base image sets `kernel.panic` in sysctl.d (M1).
