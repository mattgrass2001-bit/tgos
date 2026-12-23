# Independent review of E-220 (UNIT and THEORETICAL)

A reviewer who did not write the change read it and tried to break it, on 2026-12-15, in a cloud container with stand-ins (no
systemd, no VM, no PC). Its report follows as written, with scratch paths removed. How each point was handled:
[README.md](README.md#e-220-a-full-restart-never-a-soft-reboot-or-a-kexec).

---

E-220 review. Verdict: READY. No blocker or high finding. Three medium or low notes below.

FINDINGS

1. Medium (process): no E-220 row in DEVELOPMENT.md section 4, and nothing in docs/status.md, docs/known-issues.md or docs/build-and-test.md.
   - `grep -rn "SKIP_AUTO\|E-220"` finds the id only in the 5 changed or new files (physical_restarts.py, test_physical_restarts.py, mutants.py, mutants.txt, old-code-e220.txt).
   - CLAUDE.md requires a row for every experiment.
   - The fix has not run on a real PC. The row and any status text should say UNIT only, and that the real effect of the variables on a soft reboot or kexec is [UNTESTED].
   - Fix: add the row and mark it that way.

2. Low (comment accuracy), comment above FULL_RESTART in lab/suite/physical_restarts.py:
   a. "Since systemd 255 ... a soft reboot when a root is prepared in /run/nextroot" is only half right.
      - In v255 the client sets the soft-reboot flag whenever SKIP_AUTO_SOFT_REBOOT is unset and does not check for a mount point. logind then soft-reboots if `path_is_os_tree("/run/nextroot")`.
      - The extra condition that /run/nextroot must be a mount point (`path_is_mount_point > 0`) exists only from v256.
      - Suggested wording: "(from 256 only if /run/nextroot is a mount point)".
   b. "boot() would wait for a restart that has already happened" is imprecise. The code (`if st["boot"] == boot_id(): return 0`) returns quietly. The service ends, no summary is written, and the login stays locked until the time limit or an action by hand.
   c. "ostree's admin prepare-soft-reboot, bootc's --soft-reboot" is not something we checked. It is plausible, but we did not verify those tool names.

3. Low (defence in depth, optional). Nothing in the program refuses to start, or notices in boot(), if a restart went around the firmware despite the variables.
   - boot() only compares boot_id. A kexec gives a new boot_id, so boot() would accept it. A soft reboot keeps the boot_id and boot() silently returns 0.
   - changed_system() may check the command line against the plan. We did not trace that.
   - Because the variables are read in the client, the only gap is a reboot that does not come from this `systemctl reboot`. Examples are another admin command, a reboot key, or a staged /run/nextroot followed by an external `systemctl reboot`.
   - An optional pre-flight in start(): refuse if `/sys/kernel/kexec_loaded` reads 1, or if /run/nextroot is a mount point. This is not needed for the claim, and we would not hold the change for it.

CHECK 1: THE SYSTEMD CLAIM
Read (raw source at the tags):
- v254, src/systemctl/systemctl-logind.c: no SKIP_AUTO variables. `systemctl soft-reboot` exists in v254, but there is no automatic soft reboot.
- v255: logind_reboot() sets
  - `SD_LOGIND_REBOOT_VIA_KEXEC` if `a == ACTION_KEXEC || (a == ACTION_REBOOT && getenv_bool("SYSTEMCTL_SKIP_AUTO_KEXEC") <= 0)`
  - `SD_LOGIND_SOFT_REBOOT_IF_NEXTROOT_SET_UP` if `a == ACTION_REBOOT && getenv_bool("SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT") <= 0`
  - (getenv_bool returns a negative value when the variable is unset, so the automatic behaviour is the default and "1" turns it off.)
- v256, v257, v258: the same, plus `&& path_is_mount_point("/run/nextroot") > 0` on the soft-reboot line.
- v256 src/login/logind-dbus.c (v255 has the same logic):
  - logind picks HANDLE_SOFT_REBOOT if SOFT_REBOOT is set, or if IF_NEXTROOT_SET_UP is set and `path_is_os_tree("/run/nextroot") > 0`.
  - Otherwise it picks HANDLE_KEXEC if VIA_KEXEC is set and `kexec_loaded()`.
- So the claim is right for v255 and later. The variables are read only in the `systemctl` client, in `logind_reboot()`. logind merely acts on flags. Putting them in the child's environment is enough. Nothing is needed in logind, PID 1 or systemd-reboot.service.
- v256 systemctl-start-special.c: with `--force` (arg_force >= 1) it calls `verb_trivial_method`, a direct call to PID 1. That path never sets those flags, so it is a plain reboot. With `--force --force` it calls `halt_now()`. The program does not use `--force`, and we found no other caller.
- `kexec_loaded()` (src/shared/reboot-util.c v256) reads only `/sys/kernel/kexec_loaded` (Xen aside). A kdump crash kernel is reported in `kexec_crash_loaded`, a different file, so it never triggers the kexec path. kdump needs no handling.
- Inferred, not read:
  - A reboot key or Ctrl-Alt-Del goes through logind's handle action or ctrl-alt-del.target to a plain reboot, with no flags. We did not read that code.
  - systemd-shutdown only kexecs for kexec.target. We did not read it.
  - We have no systemd in this container, so nothing ran live.

CHECK 2: OTHER WAYS TO SKIP THE FIRMWARE
Nothing else in the series' own code path. Only the one `systemctl reboot` call is made, in restart(), and both call sites go through it. A reboot.target override or a HandleRebootKey setting would still do a normal reboot, which goes through the firmware.

CHECK 3: sh() ENV MERGING
`env=dict(os.environ, **(env or {}))` in lab/suite/physical.py keeps PATH and the rest. The test `test_the_variables_reach_systemctl` runs the real sh() and asserts PATH is present.

CHECK 4: TESTS
- `pytest tests/test_physical_restarts.py` gives 80 passed.
- The four new tests fail on the old code (evidence/fixes/restart-tests/old-code-e220.txt). We did not rerun that file.
- All three call paths are covered: the first restart, between starts, and leave().
- Each test asserts the exact env dict on exactly one `systemctl reboot` call.
- Our own mutants, run in a scratch copy:
  - kexec value "0": caught (4 failed).
  - sh() with `env=(env or None)`, which drops PATH: caught (1 failed).
  - An extra `systemctl reboot --force` call: caught (11 failed).
- The repo's own E-220 mutants are reported as 81 of 81 caught in mutants.txt. We did not rerun them.
- One limit: the tests run against a fake sh() and a real `python -c` child. They cannot show what a real systemctl does.

CHECK 5: THE COMMENT
See finding 2. The core claim is accurate. The kexec part ("when a kernel is loaded") is right for a normal kexec kernel, and the TPM-not-reset and N-08a-traces statements are sound.
