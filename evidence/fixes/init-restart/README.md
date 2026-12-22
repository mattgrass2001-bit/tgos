# E-372: a protected start whose init does not open restarts instead of waiting at a root shell (KI-152; UNIT)

In a cloud container on `dev` at `c0e5c10` (2026-12-22). **UNIT**: nothing here ran in a VM or on a PC. *Later:* the lab case ran
in a lab VM on `c49ddf4` (VIRTUAL, [vm/](vm/README.md)).

## Why

The release thread's lab case (e) for E-262 and E-264 (VIRTUAL, `cb3eb86`,
[records](../initrd-rawio-lock/vm-e264/README.md)) moved the ostree object behind `/usr/lib/systemd/systemd` aside and
started the protected entry. The initrd went on to the switch, systemd printed "Failed to execute /sbin/init" and started
its fallback, `/bin/sh` as PID 1: a `sh-5.3#` prompt on the serial console. Nothing crashed, so E-262's
`CrashAction=reboot` did not apply, and the start waited there 15 minutes. GRUB's count (D-135) goes on only when the PC
starts again, so the start was not counted until someone pressed the power button. The word the start measured
(`tgos-deployment:unpinned:init`, since E-262) was not shown there.

## What changed

`image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-measure-deployment.sh` checks the system's init once, before any
word: `/sysroot/usr/lib/systemd/systemd` and `/sysroot/sbin/init` must be regular files that open (the same overlayfs
lookup as systemd's exec, and with `verity=require` the fs-verity check). When one does not, `measure()` measures the
start's word (`unpinned:init`, or an earlier unpinned reason) and exits 1, and the unit's existing
`FailureAction=reboot-force` restarts the PC before the switch. GRUB counts that start like any start that stops before
greenboot's check, so after four the previous version starts. The reason also goes to the kernel's log at error level
(`<3>` into `/dev/kmsg`), because the restart throws the initrd's journal away and the console shows that level even
with `quiet` (the release thread's review).

Protected starts only: the measuring unit has `ConditionKernelCommandLine=tgos.mode=protected`. A General start keeps
systemd's shell, which is the last way in when both versions share the broken file (the release thread's review). They
often do: ostree versions share every object whose content is the same.

## Results

- New and changed tests in [tests/test_pin_initrd_scripts.py](../../../tests/test_pin_initrd_scripts.py): on the old script
  12 fail ([old-code-new-tests.txt](old-code-new-tests.txt)); with the change the file's 116 tests pass. The test helper now
  gives every run a system root of its own, because the init is checked before any word.
- Planted faults: 20 of 20 caught ([planted-faults.txt](planted-faults.txt),
  [tools/planted_faults.py](tools/planted_faults.py)).
- The whole suite: [suite.txt](suite.txt).
- Independent review (Sonnet): nothing high; RE372-1 to RE372-8 fixed or written down ([review/REPORT.md](review/REPORT.md)).

## Not shown

- The restart in a real initrd, its time, and that GRUB counts it: the lab case is to run (the release thread's case (e)
  again on a build with this change) **[UNTESTED]**. *Later:* run in a lab VM ([vm/](vm/README.md)): four restarts 5.1 s after
  the line, then, by inference, the previous version; the count inside each stopped start was not read.
- That systemd v262 runs no queued job (the switch) after `reboot-force` is read in its source, not run: `unit_notify()`
  (`src/core/unit.c`) calls `emergency_action()` while it handles the unit's failure, which shows the message, waits
  5 s for `reboot-force` and sets the manager's objective to reboot (`src/core/emergency-action.c`); `manager_loop()`
  (`src/core/manager.c`) runs only while the objective is still "OK", so the job queue, and with it the switch, is not
  run again.
- What a player sees: the screen during the restarts was not looked at, nor whether the boot splash hides the kernel's
  line.
- A start whose `/sysroot` holds no system (`ostree-prepare-root` failed) now probably restarts too rather than reaching
  dracut's emergency shell; which job runs first was not worked out (the release thread's review).
- A PC.
