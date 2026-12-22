# Review of the records (E-370 in a lab VM)

An independent reviewer (Sonnet) checked the README against the raw files: every row of the table, the boot ids, the
mode, the commit, the migration numbers and the 39 % arithmetic. A second agent (Sonnet) tried to refute each point.

| # | Point | Verdict | Done |
|---|---|---|---|
| 0 | "The measurement at 3.15–3.22 s" times the "measuring" line only; the PCR extend ends by 3.24 s | confirmed | The row names both lines |
| 1 | "20 protected starts in a row with `systemctl reboot`": start 1 is the snapshot's own start | confirmed | The README says so |
| 2 | No start's record names its image or entry; the build rests on the snapshot and the composefs digest | refuted (no wrong claim) | A sentence says what the build's identity rests on |

The reviewer found all 20 rows right: 20 distinct boot ids, `tgos.mode=protected` in each, the word, the lock's line and
PID 1's `CapBnd` as the table says.
