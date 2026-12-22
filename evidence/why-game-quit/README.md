# Why did my game close? What the logs say, and what they do not (E-530)

The owner asked for a plain-English explanation when a game closes because of a failed security check, "like if I try to load CoD, and it silently
crashes". This record says where TGOS's explanation (`tgos why`, `src/tgos/whygame.py`, `src/tgos/gamelogs.py`) gets its facts, how sure each one is,
and what was not seen. Decisions: [D-255](../../docs/decisions.md#d-255), [D-256](../../docs/decisions.md#d-256), [D-257](../../docs/decisions.md#d-257).

**Level.** The formats of the logs were read on the development PC (PHYSICAL, 2026-12-22, read-only, without root; TGOS 0.1.8). The program itself ran only
in the unit tests, with such lines and with made-up ones (UNIT). The notice and the dashboard's page have not been seen on a desktop **[UNTESTED]**. No start of
a game that an anti-cheat turned away was on that PC: all of its 11 Easy Anti-Cheat starts had worked, and Call of Duty was never started there.

## What a real PC's logs look like

Times, numbers and program names are as they were; ids, addresses and paths are cut.

Steam, `~/.local/share/Steam/logs/gameprocess_log.txt` (the PC's own time, no zone; the older half is `gameprocess_log.previous.txt`):

```
[2026-12-15 23:03:44] AppID 289070 adding PID 1930168 as a tracked process "<command>"
[2026-12-15 23:03:44] AppID 289070 adding PID 1930280 as a tracked process
[...] AppID 289070 no longer tracking PID 1930325, exit code -1
[...] AppID 289070 no longer tracking PID 1930168, exit code 0
[...] Remove 289070 from running list
```

- Only the first process has the game's exit code; all others end with -1.
- Over 75 starts the codes were 0 (69 times), 130 (3), 143, 255 and 137 (once each).
- **Exit code 0 does not mean that nothing crashed.** Civilization VI crashed there with signal 11 (systemd recorded process 1930280, one of Steam's list), and
  Steam wrote 0. So the crash records of systemd are read too, joined by the process number or by the unit `app-steam-app<app>-<number>.scope`.

Easy Anti-Cheat, `<library>/compatdata/<app>/pfx/drive_c/users/steamuser/AppData/Roaming/EasyAntiCheat/<product>/<deployment>/anticheatlauncher.log`, in UTC, with
the date only in its first line (more of it: [Goose Goose Duck](../physical/games-2026-12-11/goose-goose-duck-eac.txt)):

```
[...] [Windows] [EAC Bootstrapper] [Info] Log file open, 2026-12-20 21:08:12Z.
[...] [Windows] [EAC Bootstrapper] [Info] Launcher finished with: 301, 'Easy Anti-Cheat successfully loaded in-game'.
[...] [Windows] [EAC Bootstrapper] [Info] Terminating with: 0.
```

The Epic Games Launcher for Linux, `~/.local/share/com.epicgames.eglv2/logs/EpicGamesLauncher_<time>.log`, in UTC:

```
<time>Z ... EAC readiness checked: 0 failing ([]) category=...
<time>Z ... Spawning game process category=Launch.GameSpawning app_id=fn:<hex>:Fortnite ...
<time>Z ... Game session ended ... category=Launch.SessionEnded app_id=fn:<hex>:Fortnite result=unobservable duration_ms=N
```

**The second line also holds the player's sign-in token and account names.** The reader matches it up to the game's name and keeps nothing else of it (a test holds
that). What a line with findings looks like is known from the lab: [launcher-check](../M7/eac/launcher-check/README.md) (E-068, VIRTUAL).

Fortnite's own log: `LogFortSystemConfigRequirements: Display: Sanction state updated: restriction inactive, 0 requirement(s), blocked from play: no`. The line with
`blocked from play: yes` is made up from it in the tests; it was not seen.

Not usable: BattlEye leaves no log that a player's program can read, and the links named `belauncher.exe` in every Proton folder do not show that a game has it.
Denuvo Anti-Cheat's log is encoded.

## What the numbers of Easy Anti-Cheat's launcher mean

Epic publishes no list of them. TGOS explains four, from reports of players and developers; any other number is shown with "TGOS does not know what this number means".

| Number | Its words | Meaning in TGOS | Source |
|---|---|---|---|
| 301 | Easy Anti-Cheat successfully loaded in-game | It let the game start. The game can still crash or be refused later | PHYSICAL here; many reports |
| 204 | No anti-cheat module has been found for this game and platform. | The publisher has not turned Linux on for this game | [iRacing-On-Linux 7](https://github.com/DanFraserUK/iRacing-On-Linux/issues/7) (number and words, as its reporter wrote them down), [distrobox-gaming 15](https://github.com/akitaonrails/distrobox-gaming/issues/15) (words) |
| 206 | Failed to load the anti-cheat module. | It does not say why: a requirement of the game, or a problem with Proton | [steamac 7](https://github.com/StonkGuy/steamac/issues/7) (log); with Easy Anti-Cheat Linux v2, a dialog that names the Secure Boot keys came with 206: [omarchy 22803](https://github.com/omacom/omarchy/issues/22803) |
| 210 | Unexpected error. (#1) | A general error: the step is not named | [Proton 10065](https://github.com/ValveSoftware/Proton/issues/10065) |
| 505 | Could not reach the Easy Anti-Cheat CDN, launching with null client | A network problem. The game runs without protection | [iRacing-On-Linux 7](https://github.com/DanFraserUK/iRacing-On-Linux/issues/7) (as its reporter wrote it down) |

## What blocked games do on Linux

Read on 2026-12-22, and each point checked by a second reader.

- **Call of Duty** does not start, or closes, and no source names a message, a code or a log line: PCGamesN tried Black Ops 7 on a Steam Deck and "it simply fails to run at all"
  ([2025-11-14](https://www.pcgamesn.com/call-of-duty-black-ops-7/steam-deck)); the open beta of Modern Warfare II "crashes pretty much immediately after launch"
  ([Proton 6184](https://github.com/ValveSoftware/Proton/issues/6184), 2022). RICOCHET's kernel driver "will be required to play" on PC
  ([Activision](https://support.activision.com/articles/ricochet-overview)); it is a Windows driver, and Activision's pages do not mention Linux. **That the anti-cheat is why the game
  closes is shown by nobody.** So TGOS calls it the most likely reason, and says that the game did not say why.
- **Games with EA Javelin** say it in a box of their own: "Wine, Proton, and Steam Deck are not supported by this application!" (Battlefield 6's beta, also with Secure Boot on:
  [Proton 8965](https://github.com/ValveSoftware/Proton/issues/8965); skate.: [Proton 10108](https://github.com/ValveSoftware/Proton/issues/10108)). TGOS cannot read the box; its report names the
  sentence, so that the player knows it.
- **Destiny 2:** Bungie said that players "will be returned to their game library after a short time"
  ([quoted by GamingOnLinux](https://www.gamingonlinux.com/2022/03/bungie-say-a-big-fat-no-to-proton-and-steam-deck-for-destiny-2/), 2022). Later reports say that it reaches the title screen.
- **Apex Legends, GTA Online, Rainbow Six Siege, Rust** start, and refuse online play later, with a message of their own. TGOS sees nothing of that.

## What is not known, and what TGOS therefore says

- No game tells another program which of its checks failed. TGOS's own checks are listed beside the reason, with the sentence that they are TGOS's and not the
  game's.
- A Windows game can crash without a record: Wine catches the fault and ends normally
  ([its source](https://github.com/ValveSoftware/wine/blob/experimental_11.0/dlls/ntdll/unix/thread.c)). The report says so where it names "no crash".
- No vendor says in writing that reading log files is harmless. It is an inference: what they object to is reading or changing a game's memory, loading code into it and
  made-up input. TGOS does none of it, and reads after the game has ended ([D-256](../../docs/decisions.md#d-256)).

## Run it

`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_why_game.py tests/test_problems.py tests/test_dashboard_window.py`
