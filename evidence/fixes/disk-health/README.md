# SATA disk health before the capability lock (E-124, D-056, KI-34)

**Level: UNIT, with parts tried on the development PC without root; never started at a real start when this was written** (later, on 0.1.8: see the end, E-340).

Files: [planted-faults.py](planted-faults.py) (21 of 21 caught, the run is at the end of the next file), [on-the-pc.txt](on-the-pc.txt) (what was tried on the PC: the disks it would read, smartctl as the user,
`systemd-analyze verify` with and without the options that would cycle, and the kernel source behind D-056).

## The independent review (2026-12-15)

Three reviewers (security and INV-13, the real start, correctness and records), each finding then checked by a second
one who tried to refute it. 20 findings; what was confirmed and what changed:

| Finding (severity after checking) | Change |
|---|---|
| A disk that smartctl calls failing was judged "unknown" whenever another SMART command also failed (exit bit 2), so no warning (high) | Bits 3, 4 and `smart_status.passed` decide first; bit 2 is a reason; only bits 0 and 1 give "unknown"; tests for exit 12, 28 and 68 |
| A disk that stops answering lost every result: `subprocess.run` waits without a limit for a killed smartctl stuck in the kernel (smartctl's own command timeout is 60 s), and the file was written only at the end (medium) | The program kills, waits 0.5 s and goes on, with 12 s for all disks; the file is written before the first disk and after each one; "did not answer" is a warning shown on the desktop; the unit does not wait for a left-behind smartctl (`KillMode=process`, `TimeoutStopFailureMode=kill`) |
| The unit could write `/run/tgos`, where the unsandboxed lock writes its own files before the drop: a compromised smartctl could plant a link there (medium) | The unit writes only its own directory, `/run/tgos-disk-health` |
| Healthy disks would warn at every login: counters judged by attribute id and the whole 48-bit raw value; any old error-log entry counted (medium) | Counters by smartctl's attribute name and the first number of its formatted raw value; the error log is a count in the file and the journal, not a desktop warning |
| D-056 said that no other way exists: ATA_12 shares opcode 0xa1 with GPCMD_BLANK, which a writer may send (medium) | D-056 says "no intended way" and names the alias as THEORETICAL, not tried, nothing to build on |
| The test fixtures held part of the development PC's disk serial and its device paths (medium) | Made-up model, serial and paths; the branch's history was replaced before the pull request |
| A manual start after the lock would overwrite the result with "unknown" (low) | `RefuseManualStart=yes`, and without `CAP_SYS_RAWIO` the program changes nothing |
| `systemd-analyze verify --user` cannot start in the build without `XDG_RUNTIME_DIR` and passed silently (low) | A temporary runtime directory, and "Failed to initialize manager" stops the build |
| The start could wait up to about 50 s with Fedora's `TimeoutStopFailureMode=abort` drop-in (low) | Covered by the bounded program and `KillMode=process` |
| Threat model R2 named only the boot splash as a holder (low) | R2 names a left-behind smartctl too; D-015 points to D-056 |
| Claims without evidence: "an independent review" without a record, "well under a second", "the firmware spins disks up", no level in image/README (low) | This record; "not measured"; levels added |

Refuted by the second reviewer: disk text forging journal lines (smartctl's JSON escapes control characters; the
model is cleaned anyway now), and a disk probed after the check (libata and sd are built into the TGOS kernel, and the
kernel finishes their probing before it starts `init`).

## What is still not shown

A real start in Protected Gaming Mode (VIRTUAL or PHYSICAL) with the unit; smartctl as root on a real SATA disk;
the desktop notification; the time it adds to a start.

*Later, 2026-12-22:* with 0.1.8, `tgos-disk-health` gave `ok` for a SATA disk at each of nine starts of the development PC
(PHYSICAL, E-340, [record](../../physical/journal-starts-0.1.8-2026-12-22.md)). The desktop notification and the added time
are still not shown.
