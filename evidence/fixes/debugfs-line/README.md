# A line for debugfs in `/etc/fstab` stopped every protected start (E-920; D-470; KI-550)

2026-12-24, for version 0.9. Case PG-07 of the seventh round of the search for edge cases. No released version has the fault.

## What was wrong

debugfs is a folder in which drivers show their insides to root (`/sys/kernel/debug`). Somebody who uses a tool that reads there may have a line for it in `/etc/fstab`:

```
debugfs /sys/kernel/debug debugfs defaults 0 0
```

systemd mounts that folder at each start by itself. With the line it makes a unit of its own from it, `sys-kernel-debug.mount`, which takes the place of its ordinary one. That unit has two traits that the ordinary one does not have: no condition, and `local-fs.target` needs it.

In Protected Gaming Mode the guard of the memory refuses every mount of debugfs from version 0.9 on ([D-348](../../../docs/decisions.md#d-348)). So the mount failed, `local-fs.target` failed with it, and the start ended in emergency mode, each time. General Mode started. 0.1.10 has no such guard, and there the line works in both modes.

## The repair

Four files of two lines each, with the condition `ConditionKernelCommandLine=!tgos.mode=protected`. systemd reads them also for the units that it makes from `/etc/fstab`. A condition that is not met is no failure for systemd: it passes over the mount, and the start goes on.

- `sys-kernel-debug.mount.d/20-tgos-protected.conf`, for the folder itself.
- `sys-kernel-debug-.mount.d/20-tgos-protected.conf`, for whatever a line mounts *below* the folder, such as `tracefs /sys/kernel/debug/tracing`. Without debugfs its place does not exist.
- `sys-kernel-debug-.automount.d/20-tgos-protected.conf`, for a line below the folder with `x-systemd.automount`. systemd makes a second unit from it, which wants the place at the start.
- `sys-kernel-debug.automount.d/20-tgos-protected.conf`, for the folder itself with `x-systemd.automount`. The start did not stop there; but the folder answered everybody with "No such device". Now it is empty.

The guard stays as it is: in Protected Gaming Mode nobody mounts debugfs, by a line or by hand.

## Seen

VIRTUAL: small virtual PCs with the base's own kernel (7.3.9-ogc1.1), its systemd 262.2 with its generator for `/etc/fstab`, and TGOS's guard, built by the image's own build step. [All 27 starts](small-vm/output.txt), with [run.py](small-vm/run.py):

| In `/etc/fstab` | Protected, before | Protected, now | General Mode, now |
|---|---|---|---|
| the line above | **emergency mode** | starts, without debugfs | starts, debugfs is there |
| the line, and one for tracefs below it | **emergency mode** | starts, without both | starts, both are there |
| the line, and one for tracefs below it with `x-systemd.automount` | **emergency mode** | starts, without both | starts, both are there |
| the line with `nofail` | starts | starts | starts, debugfs is there |
| the line with `x-systemd.automount` | starts | starts | starts, debugfs is there |
| no line | starts | starts | starts, debugfs is there |
| a line for debugfs at another folder, `/debug` | **emergency mode** | **emergency mode** | starts, debugfs is there |
| the line, and one that shows `/sys/kernel/debug/tracing` at `/debug` (`bind`) | **emergency mode** | **emergency mode** | starts, both are there |

The last three starts leave out one of the first three files each, and each ends in emergency mode with the line that the file is for. So these three are needed.

An independent review found the case with `x-systemd.automount` below the folder, which the first version did not cover, and repeated the others.

The whole-PC case `memory-of-games` of `lab/edge-cases.py` has the line and the one for tracefs below it in `/etc/fstab` for its last restart since this change. On GitHub's machine with KVM the whole image, built from this branch, passed all 34 checks ([output](vm/whole-image.txt)). UNIT: `tests/test_debugfs_line.py` holds the words of the four files.

## What this does not do

- **A line that mounts debugfs at another folder, or shows a part of `/sys/kernel/debug` at another one,** still stops a protected start (last two rows). Its unit has the name of that folder, which nobody can know beforehand. The way out is General Mode in the boot menu, and there the word `nofail` in that line.
- A tool that needs debugfs finds nothing in Protected Gaming Mode. That is so since 0.1.9 for everybody without such a line, and the help page says it.
- No real PC with such a line was started, and we do not know how many people have one.
