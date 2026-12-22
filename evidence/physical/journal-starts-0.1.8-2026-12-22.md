# Disk-health reads and sleeps in nine starts on 0.1.8 (E-340)

PHYSICAL, one PC: the development PC with TGOS 0.1.8. On 2026-12-22 the project's stability thread read the PC's journal,
read-only, with `journalctl`, and wrote the extract that this record is made from. The raw journal lines are not in the
repository. The extract has no account name, host name, game or program name, serial number or disk model. All times are
UTC. The PC's hardware clock holds local time, so `journalctl --list-boots` shows each start 6 h too early; the start
times below are corrected for that.

## The nine starts, and `tgos-disk-health` in each (KI-34, D-056)

| Boot | First entry | Last entry | `tgos-disk-health` in that start |
|---|---|---|---|
| -8 | 2026-12-16 14:41:30 | 2026-12-17 05:00:05 | `ok`, then 2 repeats |
| -7 | 2026-12-17 23:19:58 | 2026-12-18 01:47:10 | `ok`, then 4 |
| -6 | 2026-12-19 01:49:58 | 2026-12-19 02:20:16 | `ok`, then 3 |
| -5 | 2026-12-19 03:36:09 | 2026-12-19 05:41:45 | `ok`, then 3 |
| -4 | 2026-12-19 13:37:40 | 2026-12-20 02:32:39 | `ok`, then 3 |
| -3 | 2026-12-20 03:12:10 | 2026-12-20 05:40:39 | `ok`, then 4 |
| -2 | 2026-12-20 14:48:41 | 2026-12-20 16:41:19 | `ok`, then 4 |
| -1 | 2026-12-20 20:21:18 | 2026-12-21 03:40:45 | `ok`, then 2 |
| 0 | 2026-12-21 23:51:15 | still running when read | `ok`, then 4 |

The result line is `<disk>: ok`. Each repeat is the unit running again in the same start (the fault of E-329); it says `no CAP_SYS_RAWIO: a
SATA disk's health can only be read before the lock at the start; the result of this start stays as it is`.

**Shown:** the read before the capability lock gave a result at nine of nine starts.
**Not shown:** the content of the result file, the time the read took, and the desktop warning (no disk was failing).

## Suspend and resume (KI-80)

| Boot | `PM: suspend entry` | `PM: suspend exit` | Asleep | The screen's lines after the resume |
|---|---|---|---|---|
| -7 | 2026-12-18 00:07:24 | 01:29:52.774 | 1:22:28 | kernel `HDR SB:` line at 01:29:52.829 |
| -4 | 2026-12-19 14:46:27 | 16:48:26.120 | 2:01:58 | display removed at 16:48:26.750, added at 16:50:17.218 (apparently another monitor was connected) |
| -4 | 2026-12-19 18:37:04 | 18:46:02.257 | 0:08:58 | kernel `HDR SB:` line at 18:46:02.290 |
| -4 | 2026-12-19 19:49:41 | 19:50:30.291 | 0:00:49 | kernel `HDR SB:` line at 19:50:30.323 |
| -1 | 2026-12-21 00:16:10 | 01:06:34.612 | 0:50:24 | kernel `HDR SB:` line at 01:06:34.741 |

**Shown:** each of the five suspends was followed by a resume. No amdgpu or drm message of level err or worse came within
two minutes after any of the five. In four, the driver sent a picture's settings to the monitor within 0.2 s of the resume.

Also in the journal after the resumes: correctable PCIe messages of the graphics card at each; and at all five, ACPI
`\RPTS.DTFS` not found, two memory temperature sensors (`spd5118`) that did not resume (error -6), and "TSC ADJUST
differs ... Restoring". After the last resume one game ended (KI-217, [E-390](journal-faults-2026-12-22.md)).

**Not shown:** that somebody saw a picture (the `HDR SB:` line only says what the driver sent; no KWin line about the
output and no line of an unlocked screen was found), whether the monitor was off or had dropped its connection, the
card's `power/control` after a resume, and whether runtime power management was still switched off in these starts.

## Commands

```
journalctl --list-boots
journalctl _TRANSPORT=kernel -g 'PM: suspend (entry|exit)' --since '2026-12-16 08:41' -o short-iso-precise --utc
journalctl -b <N> -t tgos-disk-health -o cat
journalctl -b <N> _TRANSPORT=kernel -p err --since <local time> --until <local time> -o short-iso-precise --utc
```

The start times and the screen's lines were taken with a small script over `journalctl -o json`, which also corrected the
clock. The script was not kept.
