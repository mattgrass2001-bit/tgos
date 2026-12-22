# E-265's lab case on dev's head cb3eb86 (VIRTUAL, 2026-12-22)

[The lab case](../README.md#the-lab-case-asked-of-the-release-thread-to-run-on-a-dev-build-with-this-change) for E-265 (#180: kernel.panic=30
from the initramfs until greenboot's check passes), on `dev`'s head **cb3eb86**, the lab VM `tgos-dev` from the snapshot `cb3-ready`
(switched from 0.1.8 to this build, migrated, pinned; the lab probe records kernel.panic and the note before and after greenboot's
check). The build, the base and the probe: [../../initrd-rawio-lock/vm-e264/](../../initrd-rawio-lock/vm-e264/). Scripts:
[cb3-audit.sh](../../initrd-rawio-lock/vm-e264/cb3-audit.sh) (case 1), [cb3-p3.sh](cb3-p3.sh), [cb3-p2.sh](cb3-p2.sh). **VIRTUAL**, one
run of each.

| Case | Result | Pass or fail |
|---|---|---|
| 1. `libsystemd-shared`'s object moved aside, a General start | 4 panics, each a restart about 30 s later, then a 5th start (the previous version) that panicked and stayed (panic 0) | **pass** for the restarts and the count; the fall back could not run (the object is shared) |
| 2. kernel.panic before and after greenboot's check | 30, then 0 (protected and General starts) | **pass** |
| 2. a failing check: the end unit not run, panic stays 30, not degraded | greenboot restarted the VM at once after the failed check, also with the count and the trigger taken away | **not shown** |
| 3. `panic=5` on the command line | kernel.panic 5, no note, `tgos-panic-restart` skipped by its condition | **pass** |
| 4. `ls -Z` of the note, SELinux denials | `system_u:object_r:var_run_t:s0`; no denial about the note or its units | **pass** |

## 1. The object behind libsystemd-shared moved aside, then a General start

From a protected start, the object behind `/usr/lib64/systemd/libsystemd-shared-262.2-1.fc45.so` (`objects/1b/b9c61e72...file`) moved
aside, `next_entry=tgos-general-0`, restart ([p1-move.txt](p1-move.txt), [p1-console.txt](p1-console.txt), [p1-times.txt](p1-times.txt)):

- "**Kernel panic - not syncing: Attempted to kill init! exitcode=0x00007f00**" at 2.75 s, then "**Rebooting in 30 seconds..**"; four
  such starts. The lab host saw the panics at 01:23:22.8, 01:24:05.0, 01:24:48.3, 01:25:31.6: one every 42 to 43 s, that is the 30 s
  wait plus the firmware and about 3 s to the panic.
- The fifth start panicked the same way and **did not restart** ("---[ end Kernel panic ...]---" without "Rebooting in"): kernel.panic
  was 0 there, so that start had no `tgos-panic-restart`: it was the previous deployment (0.1.8, whose initramfs has none), which GRUB
  started after the four counted starts. It could not run either: **0.1.8 and cb3eb86 share the very object**
  (`1bb9c61e7289906f...` in both commits, and `00f2b218a9c9...` for `/usr/lib/systemd/systemd` too; [p1-shared-objects.txt](p1-shared-objects.txt)).
  So moving the object breaks both deployments; the case cannot show the previous version running. The object came back with the snapshot.

## 2. kernel.panic before and after greenboot's check

The lab probe ([../../initrd-rawio-lock/vm-e264/runs/b-early.txt](../../initrd-rawio-lock/vm-e264/runs/b-early.txt),
[d-general-early.txt](../../initrd-rawio-lock/vm-e264/runs/d-general-early.txt)): before the check **30** (protected 6.4 s, General
5.2 s), the note `/run/tgos-panic-restart` holding `30`; after it **0**, the note gone; "tgos-panic-restart-end: the health check passed;
kernel.panic is '0' again (the system's own setting)" (28.9 s, 10.66 s). "tgos-panic-restart: a kernel panic restarts the PC after 30 s
until this start's health check has passed" in the initrd (1.60 s).

**With a failing check** ([p2-setup.txt](p2-setup.txt), [p2-failing-console.txt](p2-failing-console.txt); first try in
[../../initrd-rawio-lock/vm-e264/runs/try1/](../../initrd-rawio-lock/vm-e264/runs/try1/)): a required check `99-lab-fail.sh` (`exit 1`)
and a lab unit before greenboot's check that took the count (and in the second try greenboot's trigger, `fallback` and `tgos_counted`)
out of grubenv. Both times greenboot restarted the VM at once after the failed check, so the state after it (kernel.panic, the end unit,
`is-system-running`) could not be read. **Not shown.**

## 3. panic=5 on the command line

The new deployment's boot entry (`/boot/loader/entries/ostree-2.conf`) got ` panic=5` for one start (a lab edit; `rpm-ostree kargs` did
not answer within 300 s in the first try) ([p3-entry.txt](p3-entry.txt), [p3-panic5-facts.txt](p3-panic5-facts.txt)): `panic=5` on
the command line; **kernel.panic 5**; **no `/run/tgos-panic-restart`**; "tgos-panic-restart.service ... skipped, unmet condition check
ConditionKernelCommandLine=..." (1.65 s) and `tgos-panic-restart-end` skipped (its note missing).

## 4. The note's label and SELinux denials

`/run/tgos-panic-restart`: `-rw-r--r--. root root system_u:object_r:var_run_t:s0` (3 bytes, `30`), in every start recorded. The
denials of a start (11; [p3-panic5-boot.txt](p3-panic5-boot.txt)): `chcon` `mac_admin` by TuneD (2) and by `unconfined_service_t` (6),
`wayland-session` (`xdm_t`) on `home_root_t` (3); none about the note or TGOS's panic units.

## Not shown

The previous version running after the four panics (the moved object is shared); the state after a failed check; a sleeping disk
(case 5; QEMU's disks never sleep); a PC; the NVIDIA image.
