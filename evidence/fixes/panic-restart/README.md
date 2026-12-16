# A kernel panic restarts the PC until the start has passed its health check (E-265, D-130)

**Level: UNIT.** The lab VM case is still to come, so nothing here was run in a VM or on a PC **[UNTESTED]**. The decision
is [D-130](../../../docs/decisions.md#d-130).

## The problem

GRUB counts every start ([D-135](../../../docs/decisions.md#d-135)). After four counted starts that do not pass greenboot's
check, it starts the previous version. A count only goes on when the PC starts again.

A start that ends in a kernel panic stays stopped on the panic. The kernel waits for ever (`kernel.panic` = 0), and
nothing in the published image sets another value (read below).

The release thread's review of PR 178 found such a start. The system's init opens, but an object behind one of its
libraries is missing; Linux 7.3.6's overlayfs answers `ENOENT` ([KI-152](../../../docs/known-issues.md)). The new PID 1
then ends at once, and the kernel panics ("Attempted to kill init!"). The initramfs's `CrashAction=reboot` (E-262) does not
cover this, because the initramfs's systemd has already handed PID 1 over. A new kernel that panics in a driver stops the
PC the same way.

## What the published image sets (read from the registry)

[`tools/scan_panic_settings.py`](tools/scan_panic_settings.py) streamed every layer of the published 0.1.8 `tgos` image and
checked each layer's digest. It read these files:
- every sysctl.d file;
- every tuned profile;
- `kargs.d`;
- the just recipes;
- `system.conf.d` and `modprobe.d`;
- the kernel's `config`.

Nothing was executed. Output: [image-0.1.8-panic-settings.txt](image-0.1.8-panic-settings.txt).
- No file sets `kernel.panic`. The only line is in Bazzite's `ujust` ramoops recipe, which writes `kernel.panic = 5` to
  `/etc/sysctl.d/99-panic.conf` when the owner asks for it.
- The kernel (`7.3.6-ogc4.1.fc45`, config `c81f25ce...`, the same one as in [ki150](../ki150/kernel-config.txt)) has
  `CONFIG_PANIC_TIMEOUT=0`.
- It has `CONFIG_DRM_PANIC=y` with a QR-code panic screen.
- It has `CONFIG_KEXEC=y` and `CONFIG_CRASH_DUMP=y`.
- `PANIC_ON_OOPS` is off.

## The change

| Where | What |
|---|---|
| `image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-panic-restart.sh`, `.service` | In the initramfs, on every start (GRUB counts General starts too). Runs before `systemd-modules-load`, dracut's pre-udev hook and udev. Where `kernel.panic` is 0, it writes 30 and the note `/run/tgos-panic-restart`. Skipped when the command line names `panic`, `sysctl.kernel.panic` or `sysctl/kernel/panic`. A value set before TGOS is left alone. |
| `module-setup.sh` | Installs both and links the unit into `sysinit.target.wants`. |
| `image/files/usr/libexec/tgos/tgos-panic-restart-end`, `image/files/usr/lib/systemd/system/tgos-panic-restart-end.service` | In the real root, linked into `greenboot-success.target.wants` by `build.sh` section 5, with `Requisite=` and `After=` that target. greenboot 0.16.7 reaches it only after a passed check ([stored units](../boot-counting/sources/)). Where `kernel.panic` still has the noted value, it writes 0 and runs `systemd-sysctl --prefix=kernel.panic`, so a sysctl.d value wins again. A value changed since is left alone. A note TGOS did not write fails the unit and changes nothing. |
| `tgos-initrd-smart.sh` | `smartctl -n standby`: a disk the firmware left asleep is not woken. Waking can take longer than the 8 s limit, and a `smartctl` killed while waiting in the kernel would still hold `CAP_SYS_RAWIO` when the deployment is measured (release thread's note on PR 178). Such a disk answers exit status 2, and the real root calls it "unknown ... or found it asleep" for this start. |

## Tests

- `tests/test_panic_restart.py` (27 tests) runs both programs with stand-ins for `/proc/sys/kernel/panic`, `/run` and
  `systemd-sysctl`. It also reads:
  - both units;
  - the initramfs as `module-setup.sh`'s `install()` builds it;
  - `build.sh`;
  - greenboot's stored units.
- `tests/test_disk_health.py` has a new test for the sleeping disk, and the smartctl arguments are updated.
- `tests/test_pin_initrd_scripts.py`: the install step's list now includes the new unit.
- On the code before (dev `ea38a34`): 30 failed and 154 passed ([old-code-new-tests.txt](old-code-new-tests.txt)). The test
  of greenboot's stored units passes on both, because it checks a premise and not the change.
- Planted faults: 31 of 31 caught ([planted-faults.txt](planted-faults.txt),
  [tools/planted_faults.py](tools/planted_faults.py)).
- The whole unit suite passes ([suite.txt](suite.txt)).

## Review

The release thread's review of the `image/` part (2026-12-16 23:42 UTC) asked for a longer wait: with `CONFIG_DRM_PANIC` the panic screen is a QR code, and 10 s is short for a person to scan it, while nothing keeps the panic's text after the restart. The wait is now 30 s; four counted starts take about two minutes longer.


An independent review (Sonnet, [report](review/REPORT.md)) found nothing high.

| # | Finding | What was done |
|---|---|---|
| RP-1 | The real root's `systemd-sysctl.service` applies sysctl.d at sysinit, before the check. A `kernel.panic` line there ends the protection early (0) or takes over (another value). The Bazzite claim was not checked. | Written down in the end script and in D-130. That is the owner's setting. The image was read: nothing sets it; only the ramoops recipe does, when asked. The "changed since" test covers the takeover. |
| RP-2 | D-130, E-row and status records were missing. | Written: D-130, E-265, KI-152, KI-151, KI-34, D-115's crash bullet, `image/README.md`. |
| RP-3 | Cases where the value stays set for the session: greenboot masked, a malformed note, a note without a line end. | A note without a line end now counts (test). The other two are written down in D-130: a PC without a passed check keeps restarting on a panic. |
| RP-4 | `!panic` matches `panic=5` and `panic=0`, and not `panic_on_warn` or `oops=panic` (confirmed). | The kernel's own `sysctl.kernel.panic=` and `sysctl/kernel/panic=` parameters are now left alone too (two more conditions, tested). |
| RP-5 | "Before udev" does not order against `systemd-modules-load`. A panic before the initramfs's systemd starts is not covered. | `Before=systemd-modules-load.service dracut-pre-udev.service` added (test). The gap is written down in D-130 and in the unit's comment. |
| RP-6 | Nothing stops a sandbox line that makes `/proc/sys` read-only. | A test bans `ProtectKernelTunables=`, `ReadOnlyPaths=`, `ProcSubset=` and the like on the end unit. |
| RP-7 | The note is written before the SELinux policy loads and may be unlabeled. | For the lab case: `ls -Z /run/tgos-panic-restart` and the AVC log. The end unit runs unconfined. |
| RP-8 | No planted fault for a wrong value set back. | Added ("another value than 0 set back"), caught. |
| RP-9 | Small points: locale; the build link tested as text; no `systemd-analyze verify` of the units; `smartctl`'s JSON on a sleeping disk unknown; a red start keeps 10. | `LC_ALL=C` in both scripts. The image build's own `systemd-analyze verify` covers the real-root unit. A missing or empty JSON is "unknown" too. The rest is for the lab case. |

## The lab case (asked of the release thread, to run on a dev build with this change)

1. A General start whose object behind `libsystemd-shared` is moved aside. Expected: the panic, a restart after 30 s,
   counted, and the previous version after four starts.
2. `cat /proc/sys/kernel/panic` before and after greenboot's check: 30, then 0. Also the end unit after a planted failing
   check: not run, the system not degraded.
3. `panic=5` on the command line: 5 stays, and no note is written.
4. `ls -Z` of the note.
5. A sleeping disk, where the VM can make one (QEMU's disks never sleep, so this may stay untried).
