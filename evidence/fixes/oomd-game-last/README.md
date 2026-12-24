# systemd-oomd takes the game and KDE's window manager last (KI-561, D-476, E-951)

**The fault.** `systemd-oomd` watches how long programs stand still because the memory is short. Fedora's defaults, which the base has, end one program of a person's session when all of them together stood still for more than 80 % of 20 seconds
(`/usr/lib/systemd/user/slice.d/10-oomd-per-slice-defaults.conf`). It chooses the control group that the kernel scans the most memory of, and doesn't look at the score that TGOS gives a game and the desktop
([D-280](../../../docs/decisions.md#d-280)). In a shortage that can be the game, because it uses its memory all the time, or KWin, and with KWin the whole session ends.

**The change.** `ManagedOOMPreference=avoid` for each game that Steam starts and for `plasma-kwin_wayland.service`: one line in each of the two drop-ins that were there.

## What was read (THEORETICAL), systemd 262

- The setting becomes a mark at the control group (`user.oomd_avoid`), which the person's own systemd may set.
- For the memory pressure of a slice `systemd-oomd` respects the mark if the slice and the group have the same owner. `app.slice` and `session.slice` belong to the person, so it does.
- It sorts by the mark first, then by what was scanned. A marked group is only taken when there is no other.
- `omit` would take the group out of the choice for good. With a game alone in `app.slice` nothing could be ended then, and the PC would stand still until the kernel ends a program.
- For a full swap the mark counts only for groups that belong to root. That rule is off for a person's session in the base.

## In a virtual PC

The lab's case `the-game-is-taken-last` brings the apps of a whole TGOS to a standstill (a small limit for all of them together, and 5 % for 2 seconds in place of 80 % for 20). A stand-in for a game is the group with the most memory
scanned. Without the setting `systemd-oomd` has to end it, and with it the other app. RESULT-PENDING

## Limits

- If the game is the only app of its slice that uses memory, it is still ended.
- KWin alone has the mark in `session.slice`. The panel, the login's own services and Xwayland are taken before it.
- Games of Heroic, Lutris and others have no mark: their groups have the names of the launchers.
