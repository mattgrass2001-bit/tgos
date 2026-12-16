# E-262: the initramfs restarts instead of freezing

[D-115](../../../docs/decisions.md#d-115) makes a Protected Gaming Mode start stop in the initrd when it cannot check or
measure the system's files. When `/sbin/init` cannot run after the switch (an exchanged composefs image, a file behind
`/usr` whose fs-verity was taken away; E-231 A, VIRTUAL, overlayfs answers EIO), the initrd's systemd printed "Freezing
execution" and stayed there until someone pressed the power button ([KI-151](../../../docs/known-issues.md)).

## Why it was not done at first

In E-231 C (VIRTUAL) the lab switched on systemd's crash restart with `systemd.crash_action=reboot`. GRUB then started the
same protected entry again and again: 7 rounds in 181 s. Nothing counted the starts, so GRUB never fell back. The install
thread's [D-135](../../../docs/decisions.md#d-135) (E-273, on `dev` as `2a1f551`) now counts every start, General ones
too: at each shutdown with nothing loaded, `tgos-failed-updates arm-next` starts greenboot's count for the running version.
After four counted starts that stop before greenboot's check, GRUB starts the previous version.

## The change

| File | Change |
|---|---|
| `image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-crash-reboot.conf` (new) | `[Manager]` `CrashAction=reboot`, with comments that say why and which starts still loop. |
| `image/files/usr/lib/dracut/modules.d/99tgos-pin/module-setup.sh` | Installs it as `/usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf` in the initramfs. The system's own systemd reads the system's configuration after the switch, so this changes nothing after the initrd. |
| `tests/test_verity_migrate.py` | The test that expected the freeze is replaced by `test_the_initramfs_restarts_instead_of_freezing`. `test_the_crash_restart_is_not_a_kernel_parameter` checks that no file under `image/` or `data/` puts `systemd.crash_action=` on the kernel's line. K-6 refuses that word on the protected entry (`UNIT_CONTROL`), and it would change the measured line. |

## Why this path reaches the restart

Read in systemd v262's source (`src/core/main.c`, `src/core/crash-handler.c`): the switch to the system ends with an
`execve()` of the system's init. When that fails, PID 1 goes back to `main()`'s end, which calls
`freeze_or_exit_or_reboot()`. That function reads the crash action that the initrd's manager parsed from
`system.conf` and `system.conf.d/` (re-parsed at a reload, too). With `reboot` it restarts the PC instead of freezing.
Not shown on a running system yet (the lab, below).

## Starts that still loop

D-135 does not count these, so the restart repeats until someone chooses General in GRUB's menu, which shows at every
restart because the start never set `boot_success`:

- the first start after an install (nothing counted it yet);
- a PC whose greenboot check never passes;
- a fault that the previous version shares (a TPM that refuses every extension, ostree objects without fs-verity that both
  versions use);
- two deployments of one image on the bootc path (an update of kernel parameters only).

Before E-262 the same starts froze instead. A TPM that refuses every extension already restarted the PC through the
measuring unit's `FailureAction=reboot-force`.

## Checks (UNIT, in a cloud container on `dev` at `e921e7f`)

- **New tests fail on the old code:** 1 failed and 47 passed with dev's image files and the new
  `tests/test_verity_migrate.py` ([old-code-new-tests.txt](old-code-new-tests.txt)).
- **Planted faults:** 6 of 6 caught ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)):
  freeze kept, no `[Manager]` section, the setting commented out, the file not installed, installed where systemd does not
  read it, and `systemd.crash_action=reboot` added to `data/protected-kargs.conf` instead. The last one was missed at first,
  because the test read only `image/`; it now reads `data/` too.

## Not shown

- The restart and GRUB's fallback to the previous version after four counted starts, in a VM. The lab repeats E-231 C with
  counting **[UNTESTED]**.
- Any of this on a PC.
