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
| `image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-crash-reboot.conf` (new) | `[Manager]` `CrashAction=reboot`, with comments that say why and which starts still loop. Also `CrashShell=no`, systemd's default, so that no file sorted before it can turn on the crash shell: that shell is `/bin/sh` started by PID 1 itself, without the emergency units' PCR 11 cap (added after the review). |
| `image/files/usr/lib/dracut/modules.d/99tgos-pin/module-setup.sh` | Installs it as `/usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf` in the initramfs. The system's own systemd reads the system's configuration after the switch, so this changes nothing after the initrd. |
| `tests/test_verity_migrate.py` | The test that expected the freeze is replaced by `test_the_initramfs_restarts_instead_of_freezing`. `test_the_crash_restart_is_not_a_kernel_parameter` checks that no file under `image/` or `data/` puts `systemd.crash_action=` on the kernel's line. K-6 refuses that word on the protected entry (`UNIT_CONTROL`), and it would change the measured line. |

## Why this path reaches the restart

Read in systemd v262's source (`src/core/main.c`, `src/core/crash-handler.c`): the switch to the system ends with an
`execve()` of the system's init. When that fails, PID 1 goes back to `main()`'s end, which calls
`freeze_or_exit_or_reboot()`. That function reads the crash action that the initrd's manager parsed from
`system.conf` and `system.conf.d/` (read again by every new PID 1, also after `systemctl daemon-reexec`; a `daemon-reload` does not read it). With `reboot` it restarts the PC instead of freezing.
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

systemd waits 10 s before the restart, so its message can be read, and does not call `sync()` on that path; the initrd
has written only to `/run`, and GRUB keeps its count in its own environment block. The setting covers every crash of the
initrd's PID 1, also on General starts, which use the same initramfs: a General start that fails there restarts every 10 s
instead of freezing, and is counted like the others (review RC-4, RC-5).

Two failures do not reach the crash action (review RC-2, RC-3):

- `/sbin/init` that does not exist (`ENOENT`): systemd then starts `/bin/sh` from the system as PID 1, a root shell on the
  console. On Linux 7.3.6 a missing ostree object behind the file gives `ENOENT` at open (below).
- A system's own systemd that starts and then fails: it reads the system's configuration, not the initrd's.

## Review fix RC-2: the system's init must open before a pinned word ([KI-152](../../../docs/known-issues.md))

Read in the sources (THEORETICAL):

- systemd v262 `do_reexecute()`: after the switch it runs `/usr/lib/systemd/systemd`, then `/sbin/init`; when that
  answers `ENOENT` it prints "No /sbin/init, trying fallback shell" and runs `execve("/bin/sh")` with the saved
  environment.
- Linux 7.3.6 (`gregkh/linux` tag `v7.3.6`, `fs/overlayfs/namei.c`): `ovl_open()` calls `ovl_verify_lowerdata()`, whose
  lazy lookup of a metacopy file's data in the data-only layer returns the lookup's own error. An object that is gone
  gives `ENOENT`; one that is not a regular file gives `ENOENT` too. Current mainline turns these into `EIO`, with the
  comment that `ENOENT` "would make the file look like it does not exist"; 7.3.6 does not have that change.

So root in General mode could delete the one object behind `/usr/lib/systemd/systemd`. The composefs image and its digest
stay the published ones, `tgos-measure-deployment` measured `composefs-verity:cfs-sha256:<published>`, and systemd then
started a root shell as PID 1. K-11 is shown and not counted (D-121), so no verdict changed. The shell has what root has on
a protected start; the initrd's IOMMU domain type lock (D-129) holds, because every later process descends from the
locked PID 1.

The fix: `tgos-measure-deployment` opens `/sysroot/usr/lib/systemd/systemd` and `/sysroot/sbin/init` after it has read
the mount and before it measures a pinned word. Either one that is not a regular file or does not open gives
`tgos-deployment:unpinned:init`. Opening a file on the overlay does the same lookup as the exec, and with
`verity=require` checks the object's fs-verity digest. The composefs image fixes which files the two names lead to (the
links are in its metadata, not in objects), so only their data can be missing.

## Review

An independent reviewer (Sonnet) read the change with systemd v262's source ([review/REPORT.md](review/REPORT.md)).
Nothing high.

| Finding | What it said | Done |
|---|---|---|
| RC-1 (low) | A failed `switch_root()` goes on to the exec chain | Nothing to change: the chain ends in the crash action or in RC-2's shell |
| RC-2 (low-medium) | A missing `/sbin/init` starts `/bin/sh` from the system, with no crash action | Read further in the kernel's source (above), recorded as KI-152, fixed: the init must open before a pinned word |
| RC-3 (low) | "Cannot go on" is wider than what the file covers | The file's comment, module-setup.sh and D-115 now say "crashes or cannot run the system's init" |
| RC-4 (low-medium) | General starts restart too; every PID 1 crash in the initrd restarts | Said in D-115 and the file's comment |
| RC-5 (low) | No `sync()` before the restart | Said, with why it does no harm here |
| RC-6 (low) | "re-parsed at a reload" was wrong | Fixed above: every new PID 1 and a `daemon-reexec` read it, a `daemon-reload` does not |
| RC-7 (medium) | The install test matched text that a commented or unreached line also has | Tests now run module-setup.sh's own `install()` with dracut's helpers replaced by copies into a directory, check every `system.conf.d` file in the result, and ask `systemd-analyze cat-config` where it is installed |
| RC-8 (low) | The kernel-parameter test read too little | It reads `image/`, `data/`, `src/`, `lab/` and `packaging/`, and also refuses `systemd.crash_reboot=` |
| RC-9, RC-10 | Stale sentences in DEVELOPMENT.md (E-273) and docs/roadmap.md | Fixed |

The tests also run the whole measurement now, in a system root they make (`fake_sysroot`): the deployment that `ostree=`
names, the overlay's options in a mount table, the `.ostree.cfs` digest, and the system's init as a file, missing, a
directory, a dangling link, or a file that stat calls regular and that does not open (a write-only sysctl, which procfs
refuses even to root).

## Checks (UNIT, in a cloud container on `dev` at `e921e7f`)

- **New tests fail on the old code:** 1 failed and 47 passed with dev's image files and the new
  `tests/test_verity_migrate.py` ([old-code-new-tests.txt](old-code-new-tests.txt)).
- **The review's tests fail before its fixes:** 5 failed and 128 passed on `7b52de1` (E-262 and E-264 before the
  review fixes) ([old-code-review-tests.txt](old-code-review-tests.txt)).
- **Planted faults:** 20 of 20 caught ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)):
  freeze kept, no `[Manager]` section, the setting commented out, a second freezing setting, the crash shell switched on
  or left out, the file not installed,
  installed where systemd does not read it, the install line commented out or never reached, a name without `.conf`,
  `systemd.crash_action=` or `systemd.crash_reboot=` on the protected line, and six ways to weaken the init check. The
  kernel-parameter fault was missed at first, because the test read only `image/`.
- E-264's 28 planted faults are still caught on the combined branch.

## Not shown

- The restart and GRUB's fallback to the previous version after four counted starts, in a VM. The lab repeats E-231 C with
  counting **[UNTESTED]**.
- KI-152 in a VM: an object deleted behind the init, then a protected start (expected: `unpinned:init` in PCR 11's log,
  then systemd's fallback shell) **[UNTESTED]**.
- Any of this on a PC.
