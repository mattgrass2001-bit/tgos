# A line for debugfs in `/etc/fstab` stopped every protected start (E-920; D-470; KI-550)

2026-12-24, for version 0.9. Case PG-07 of the seventh round of the search for edge cases. No released version has the fault.

## What was wrong

debugfs is a folder in which drivers show their insides to root (`/sys/kernel/debug`). Some guides for graphics cards and fans have people write it into `/etc/fstab`:

```
debugfs /sys/kernel/debug debugfs defaults 0 0
```

systemd mounts that folder at each start by itself. With the line it makes a unit of its own from it, `sys-kernel-debug.mount`, which takes the place of its ordinary one. That unit has two traits that the ordinary one does not have: no condition, and `local-fs.target` needs it.

In Protected Gaming Mode the guard of the memory refuses every mount of debugfs from version 0.9 on ([D-348](../../../docs/decisions.md#d-348)). So the mount failed, `local-fs.target` failed with it, and the start ended in emergency mode, each time. General Mode started. 0.1.10 has no such guard, and there the line works in both modes.

## The repair

Two files of two lines each, with the condition `ConditionKernelCommandLine=!tgos.mode=protected`:

- `sys-kernel-debug.mount.d/20-tgos-protected.conf`, for the folder itself. systemd reads it also for the unit that it made from the line. A condition that is not met is no failure for systemd: it passes over the mount, and the start goes on.
- `sys-kernel-debug-.mount.d/20-tgos-protected.conf`, for whatever a line mounts *below* the folder, such as `tracefs /sys/kernel/debug/tracing`. Without debugfs its place does not exist.

The guard stays as it is: in Protected Gaming Mode nobody mounts debugfs, by a line or by hand.

## Seen

VIRTUAL: small virtual PCs with the base's own kernel (7.3.9-ogc1.1), its systemd 262.2 with its generator for `/etc/fstab`, and TGOS's guard, built by the image's own build step. [All 18 starts](small-vm/output.txt), with [run.py](small-vm/run.py):

| In `/etc/fstab` | Protected, before | Protected, now | General Mode, now |
|---|---|---|---|
| the line above | **emergency mode** | starts, without debugfs | starts, debugfs is there |
| the line, and one for tracefs below it | **emergency mode** | starts, without both | starts, both are there |
| the line with `nofail` | starts | starts | starts, debugfs is there |
| the line with `x-systemd.automount` | starts | starts | starts, debugfs is there |
| no line | starts | starts | starts, debugfs is there |
| a line for debugfs at another folder, `/debug` | **emergency mode** | **emergency mode** | starts, debugfs is there |

With the first file alone the second case still ended in emergency mode, so both are needed.

The whole-PC case `memory-of-games` of `lab/edge-cases.py` has the two lines in `/etc/fstab` for its last restart since this change. UNIT: `tests/test_debugfs_line.py` holds the words of the two files.

## What this does not do

- **A line that mounts debugfs at another folder** still stops a protected start (last row). Its unit has the folder's name, which nobody can know beforehand. We found no guide that asks for one. The way out is General Mode in the boot menu, and there the word `nofail` in that line.
- A tool that needs debugfs finds nothing in Protected Gaming Mode. That is so since 0.1.9 for everybody without such a line, and the help page says it.
- No real PC with such a line was started.
