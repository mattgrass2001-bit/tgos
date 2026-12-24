# systemd-oomd takes the game and KDE's window manager last (KI-561, D-476, E-951)

**The fault.** `systemd-oomd` watches how long programs stand still because the memory is short. Fedora's defaults, which the base has, end one program of a person's session when all of them together stood still for more than 80 % of 20 seconds
(`/usr/lib/systemd/user/slice.d/10-oomd-per-slice-defaults.conf`). It chooses the control group that the kernel scans the most memory of, and doesn't look at the score that TGOS gives a game and the desktop
([D-280](../../../docs/decisions.md#d-280)). In a shortage that can be the game, because it uses its memory all the time, or KWin, and with KWin the whole session ends.

**The change.** `ManagedOOMPreference=avoid` for each game that Steam starts, for Steam itself and for `plasma-kwin_wayland.service`: one line in each of the three drop-ins that were there. `ManagedOOMPreference=omit` for TGOS's own programs in a person's session: one new drop-in, `tgos-.service.d`.

## What was read (THEORETICAL), systemd 262

- The setting becomes a mark at the control group (`user.oomd_avoid`), which the person's own systemd may set.
- For the memory pressure of a slice `systemd-oomd` respects the mark if the slice and the group have the same owner. `app.slice` and `session.slice` belong to the person, so it does.
- It sorts by the mark first, then by what was scanned, then by the size. A group with `avoid` is only taken when there is no other that uses any memory, a small one too.
- It ends one group and then waits 15 seconds or more. A program that starts again by itself within that time is there for the next choice. Four of TGOS's own do (`tgos-game-memory` after 2 seconds, the others after 10 to 60), so without `omit` a game that fills the memory by itself would never be
  reached. None of the base's programs in `app.slice` that run on a PC with KDE starts again by itself, except `ac3-surround` when somebody has switched it on.
- `omit` takes a group out of the choice for good. For a game that would mean: when it fills the memory by itself nothing helps, and the PC stands still until the kernel ends a program.
- For a full swap the mark counts only for groups that belong to root. That rule is off for a person's session in the base.

## In a virtual PC

The lab's case `the-game-is-taken-last` brings the apps of a whole TGOS to a standstill (a small limit for all of them together, and 5 % for 2 seconds in place of 80 % for 20). A stand-in for a game is the group with the most memory
scanned. Without the setting `systemd-oomd` has to end it, and with it the other app. RESULT-PENDING

## Limits

- **A game that fills the memory by itself costs more than before.** The person's other apps end first, one every 15 seconds or more, the small ones too, and then the game. When the memory is used up to the last page the kernel chooses, by the size, and that comes before it.
- KWin alone has the mark in `session.slice`. The panel, the login's own services and Xwayland are taken before it, and most of them start again by themselves.
- Games of Heroic, Lutris and others have no mark: their groups have the names of the launchers. Steam that was started from a terminal or by a game's own icon has none either.
- KDE's notice about an app that was ended for lack of memory doesn't come for Steam and its games, whose units go on (`OOMPolicy=continue`).
