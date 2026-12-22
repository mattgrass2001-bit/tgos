# The games of every launcher in `tgos games` (E-430, E-431, KI-70)

2026-12-22. Written and tested in a cloud container (no VM, no launcher installed), then run three times, reading only, on the development PC
(PHYSICAL, one PC with TGOS 0.1.8 in Protected Gaming Mode). Decisions: [D-200](../../../docs/decisions.md#d-200),
[D-201](../../../docs/decisions.md#d-201).

## What was missing

`tgos games` read Steam, and the Epic games of Heroic and legendary. The launcher that Epic itself names for Fortnite on Linux, and with
which Fortnite was played on TGOS (E-122), was not read: on the development PC the old version lists the PC's Steam games and does not
name Fortnite. Lutris is in the base, and a player's GOG, Battle.net, EA and Ubisoft games were not seen either.

## Where the formats are from

No launcher was started for this. The files' places and fields were read from the launchers' own source code, at these commits:

| Program | Source | What it writes |
|---|---|---|
| Epic Games Launcher for Linux | not public. The file of one real PC (below), and the text strings of the launcher's program (the AppImage of 2026-12-22, SHA-256 `78772bc8…b53`; unpacked, not run) | `installations.jsonl` |
| Epic Games Launcher for Windows, in a prefix | the crate game-scanner 1.1.1 (`Manifests/*.item`); [NonSteamLaunchers](https://github.com/moraroy/NonSteamLaunchers-On-Steam-Deck) `acc45de`, `NSLGameScanner.py` (`com.epicgames.eglv2`) | both lists are read |
| Heroic | [HeroicGamesLauncher](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher) `957200e`: `storeManagers/*/electronStores.ts`, `legendary/thirdParty.ts`, `sideload/scan.ts` | JSON files, and the way to find Ubisoft, EA and Battle.net games in a prefix's registry |
| legendary, Rare | [legendary](https://github.com/derrod/legendary) `170964e`, [Rare](https://github.com/RareDevs/Rare) `7123739` | `installed.json` |
| Lutris | [lutris](https://github.com/lutris/lutris) `0aae1f5`: `database/schema.py`, `services/*.py`, `config.py` | `pga.db` (SQLite), `games/*.yml` |
| Bottles | [Bottles](https://github.com/bottlesdevs/Bottles) `fa1f6e0`: `backend/managers/manager.py`, `backend/umu/` | `bottle.yml`, `placeholder.yml`, `data.yml`, `game.yml` |
| Faugus Launcher | [faugus-launcher](https://github.com/Faugus/faugus-launcher) `dee6ad0`: `utils.py`, `core.py`, `path_manager.py` | `games.json` |
| Minigalaxy, GOG's installers | [minigalaxy](https://github.com/sharkwouter/minigalaxy) `8145cca`: `game.py`, `launcher.py`, `config.py` | `gameinfo`, `goggame-<id>.info` |
| the itch app | [butler](https://github.com/itchio/butler) `92d7dd6`: `database/models/`; go-itchio's `types.go` | `butler.db` (SQLite in WAL mode) |

The ids in `data/games/games.yaml` are from [umu-database](https://github.com/Open-Wine-Components/umu-database) `8a5c423` (Epic's AppNames, GOG), from
Epic's own list of namespaces and store pages, and from a list of Ubisoft's numbers that players keep; [ids.txt](ids.txt) has the lines used.

## Seen on the real PC (PHYSICAL, one PC)

[pc-run.txt](pc-run.txt) is the record. Epic's `installations.jsonl` (mode 0600) starts with a header line and then holds one line per change;
the newest line of an `installationId` is the state. The launcher's copy of the account's library beside it gives the titles.

- The new version lists Fortnite, "[Epic Games Launcher for Linux]"; the old one does not. The Steam games are the same in both.
- 0.15 to 0.18 s for the whole command, 0.015 s for the reading (18 Steam games, one other).
- The folders of Epic's launcher and of Lutris were unchanged afterwards (names, sizes, times, inodes).
- Lutris's database was read, but it holds no game there. None of the other launchers is in use on that PC.

## Tests and review

- `tests/test_launchers.py` (117 cases) writes each launcher's files in those formats, broken and hostile ones too. They all need the new
  module, so on the code of `dev` before this change every one fails; the 23 for the second look fail on the version before it too (one of
  them by not ending within 100 s).
- [review.md](review.md): an independent review of the first version, and a second look at its fixes. Each finding is corrected or
  answered there.
- [mutate.py](mutate.py) makes one of 60 changes at a time and runs the tests; [mutants.txt](mutants.txt) is its output. Its first count (all
  noticed) was wrong: one test failed in the script's folders without any change. The cause was a fault in the code, a home directory that was
  shown when a long message was cut inside it (fixed; the same test now cuts it at 64 places). The script checks the unchanged code first now.

## Not shown

- Real files of any launcher but Epic's for Linux, Steam and an empty Lutris. The others are **[UNTESTED]** on a PC.
- What Epic's launcher writes when a game is removed. `deleted` is from the strings in its program; besides that, a game whose folder is
  gone never counts as fully installed.
- The dashboard's window with the new texts (its code imports on the PC; no window was opened).
- That any of these games lets a player in. The list's status says what is known about that, as before.
