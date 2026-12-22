# E-372 in a lab VM: a protected start whose init does not open restarts, and GRUB counts it (VIRTUAL)

**Level: VIRTUAL.** A lab VM (`tgos-dev`: QEMU with OVMF, Secure Boot on, a software TPM, an emulated IOMMU) on `dev` at
`c49ddf4`, built in the lab ([build/](build/); [its GitHub image run passed](build/github-image-run-c49ddf4.json)).
`c49ddf4` contains PR 210 (`6de1ea4`, E-372), D-176 (PR 216) and its follow-up (PR 219). Run on 2026-12-22. Nothing here
was seen on a PC. This is the lab case that [../README.md](../README.md) names under "Not shown": the release thread's case
(e) again, on a build with this change.

## How it was run

- [dev-base.sh](dev-base.sh) ([base/](base/)):
  - `tgos-dev` from `m6-protected-0.1.8`, switched to the build served signed as `tgos:devc49ddf4`;
  - the migration to its end, then a protected start that measured `composefs-verity:` with `verity=require`;
  - the snapshot `c49-ready`, with the build first and 0.1.8 second.
- [caseF.sh](caseF.sh) ([runs/caseF.log](runs/caseF.log)):
  - First, step J ([caseJ.sh](caseJ.sh)), which skipped itself: the build has no drop-in for `sys-kernel-tracing.mount`,
    so PR 225 is not in it.
  - F1: a General start (`next_entry=tgos-general-0`). The ostree object behind `/usr/lib/systemd/systemd`
    (`objects/00/f2b218a9….file`) was moved aside, as in case (e).
  - F2: a restart into the protected entry, the default. A watcher on the serial console noted each firmware start, each
    E-372 kernel line, each "reboot: Restarting system" and a shell prompt, with the lab host's clock. The VM's screen was
    shot when the first two E-372 lines came.
  - After the VM was stopped, GRUB's environment was read from a read-only copy of `/boot`.
  - F3: the snapshot back (the object in place), then a protected start.

## Results

- The module in the image has E-372's line ([runs/F1.txt](runs/F1.txt)). In the General start, after greenboot's check,
  grubenv held `boot_counter=4`, `greenboot_next_deployment_id` and `tgos_counted=running:sha256:612163ae…`. D-176 starts the
  count right after the check.
- The protected starts ([runs/F2-times.txt](runs/F2-times.txt), [runs/F2-lines.txt](runs/F2-lines.txt), [runs/F2-console.txt](runs/F2-console.txt)):

  | Start | Firmware | E-372's kernel line | "reboot: Restarting system" | From the line to the restart |
  |---|---|---|---|---|
  | 1 | 08:44:43.96 | 08:44:57.18 | 08:45:02.26 (8.25 s uptime) | 5.08 s |
  | 2 | 08:45:03.28 | 08:45:16.51 | 08:45:21.60 | 5.09 s |
  | 3 | 08:45:22.62 | 08:45:35.86 | 08:45:40.96 | 5.10 s |
  | 4 | 08:45:41.98 | 08:45:55.25 | 08:46:00.36 | 5.11 s |
  | 5 | 08:46:01.38 | none | none | `Failed to execute /sbin/init`, then `sh-5.3#` at 08:46:14 |

  - Each of starts 1 to 4 showed, on the serial console, the kernel line "tgos-measure-deployment: the system's init
    /sysroot/usr/lib/systemd/systemd does not open; measuring 'tgos-deployment:unpinned:init' into PCR 11, then
    restarting". Then "[FAILED] Failed to start tgos-measure-deployment…" and systemd's "[  !!  ] Forcibly rebooting: unit
    tgos-measu…t.service failed, proceeding in 5s". There was no `sh-5.3#` prompt and no "Failed to execute /sbin/init".
  - Start 5 is the previous version, 0.1.8. GRUB's menu no longer marks the first entry, and grubenv after the run says
    `boot_counter=-1`: the count had ended ([runs/F2-grubenv-offline.txt](runs/F2-grubenv-offline.txt)). 0.1.8 shares the
    moved object and has no E-372, so it stopped at the shell, as expected.
  - The VM's screen ([runs/F2-screen-1.png](runs/F2-screen-1.png), [runs/F2-screen-2.png](runs/F2-screen-2.png)) showed
    the same text: the E-372 line in red, the failed unit and "Forcibly rebooting". The boot splash did not hide it.
- F3: with the object back, the protected start measured `composefs-verity:` with `verity=require` again
  ([runs/F3-protected.txt](runs/F3-protected.txt)).

## What this does not show

- Anything on a PC, or what a PC's boot splash shows: in this VM the splash gave way to text. That may be because of the
  VM's display.
- GRUB's counter in each of starts 1 to 4: those starts never reach ssh. The count is read before them (4, in the General
  start) and after them (-1, offline). GRUB's menu text in start 5 is read as "the second entry", from the missing mark.
- The journal's copy of the line: the initrd's journal of a start that restarts is not kept.
- A start whose `/sysroot` holds no system (`ostree-prepare-root` failed).
