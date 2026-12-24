# What other launchers write down about a game (E-792)

> **Later on the same day** Heroic ran in a VM, and `tgos why` reads its logs from the version after 0.9 on: [record](heroic.md) (E-800, E-801). Two things that this page expected were wrong. A crash of a game from the Flatpak
> can be matched, because systemd records the program's real path. And most refusals can be told from a game that closed, by Heroic's own words. For Lutris, Bottles and Faugus Launcher the page still holds.

TGOS says why a game closed only for games that Steam or the Epic Games Launcher for Linux started ([KI-305](../../docs/known-issues.md#platform-limitations), [KI-431](../../docs/known-issues.md#platform-limitations) (k)).
We looked at what it would take for Heroic, Lutris, Bottles and Faugus Launcher.

**Result: none of them is in version 0.9.** The best candidate, Heroic, needs about 450 lines with its tests, writes down no exit code, and nobody has seen one of its real logs. Its likeliest mistake would be to blame an anti-cheat for something else.

Level: read in the launchers' source only. No launcher ran and no real log was seen **[UNTESTED]**.
Versions read on 2026-12-24: Heroic 2.22.4, Lutris 0.5.23, Bottles 67.12, Faugus Launcher 2.7.0.

## What each one writes

| | A log for each game | Start | End | How it ended |
|---|---|---|---|---|
| **Heroic** | yes, on by default | yes, with the game's name and store; the time without a date | yes, the line `============= End of log =============` | no. `src/backend/launcher.ts` gets the exit code and drops it |
| **Lutris** | no, one log for all | no | yes, by the name shown in the list (`Stopping ...`) | only in the debug log |
| **Bottles** | no | in a SQLite table | in the same table | `success` or `unknown`: an error, a crash and probably the Stop button look alike |
| **Faugus Launcher** | off by default | no | no | no |

Where they are:

- Heroic: `~/.local/state/Heroic/logs/games/<game>_<store>/launch.log`, in the Flatpak below `~/.var/app/com.heroicgameslauncher.hgl/`.
- Lutris: `~/.cache/lutris/lutris.log`, in the Flatpak `~/.var/app/net.lutris.Lutris/cache/lutris/lutris.log`.
- Bottles: `~/.local/share/bottles/process_metrics.sqlite`, in the Flatpak below `~/.var/app/com.usebottles.bottles/data/bottles/`.

## What TGOS could say for a game from Heroic

| Reason | Possible? |
|---|---|
| Easy Anti-Cheat's own words, for games with Proton | yes |
| The list of games ("only runs on Windows"), for games with a store id | yes |
| The PC ran out of memory | yes, but only by the time and the program's name |
| The graphics card stopped | yes, with "may have", because Heroic lists no processes |
| "It closed with an error", "it couldn't start" | **no**, there is no exit code |
| A crash that systemd recorded | not for the Flatpak, whose process numbers are the sandbox's own |

So the most common case, a game that simply crashes, would stay without an explanation.

## Where it could go wrong

1. **The Stop button.** The game's log ends as always. Only Heroic's own log says that the player stopped the game.
2. **Heroic's own refusals**, such as `[cli] ERROR: Game is out of date`. The start is over in seconds, which looks like an anti-cheat that closes the game.
3. **One end, two notices**, when Heroic itself was started from Steam.
4. **The player's environment variables stand in the log.** The line with the start command holds them, and they can hold a password. That line must never be kept or shown.

## The way after 0.9

1. Collect real logs in a VM, with the Flatpak and a free game: a normal end, the Stop button, a crash, a refused start, and Heroic started from Steam. The same run answers whether a second start of an open Heroic from Steam leaves the report "closed after 4 seconds without saying why".
2. Add Heroic to `tgos why` on request only (about 110 lines). It shows no notice, so it cannot show a wrong one.
3. Then let the watcher show notices, but only for what was written down: Easy Anti-Cheat's words, a full memory, the graphics card and the list of games. An independent review comes first.
4. Read Heroic 3.0 again when it is final. In 3.0.0-beta.3 the log has the same place and form.
5. Lutris and Bottles wait until somebody asks for them. Bottles also needs a new decision, because [D-256](../../docs/decisions.md#d-256) allows logs only. Faugus Launcher writes nothing to go by.
