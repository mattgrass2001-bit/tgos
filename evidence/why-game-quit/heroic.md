# Why a game from Heroic closed: what Heroic writes, and what TGOS makes of it (E-800 to E-802)

Steam and Epic's launcher write down how a game ended. Heroic doesn't: it gets the game's exit code and drops it ([E-792](other-launchers.md)). This record says what is in its logs all the same,
which of it TGOS goes by, and what stays unknown. Decisions: [D-400](../../docs/decisions.md#d-400), [D-401](../../docs/decisions.md#d-401). For the version after 0.9.

**Level: VIRTUAL.** Heroic 2.22.4 from Flathub ran on the desktop of a virtual TGOS PC (Bazzite F45.20261221, Linux 7.3.9). The games were stand-ins: a small program ([standin-game.c](../../lab/guest/standin-game.c)) for Linux and for Windows
that ends in the way it is told to, written by the lab into Heroic's list of games and its settings, in the form of a game that a player added by hand. Automated input pressed the buttons in Heroic's window. No game from a store ran, nobody was signed in to a store, and no anti-cheat was there **[UNTESTED]**.

## What Heroic writes for each way to end

| The game | What its log has | Elsewhere |
|---|---|---|
| Linux, ends by itself | nothing but the end | nothing |
| Linux, ends with code 3 | the same as above | nothing |
| Linux, crashes | `./gamemoderun: line 46:  2508 Segmentation fault         (core dumped) ...` | systemd's list has it, with the program's real path |
| Linux, crashes, started without `gamemoderun` | nothing but the end | systemd's list has it, and Heroic's own log has `Error running command "...": Error: Process terminated with signal SIGSEGV` |
| Linux, killed by another program | `./gamemoderun: line 46:  2542 Killed ...` | nothing |
| Linux or Windows, Stop button | nothing but the end | three lines in Heroic's own log |
| Linux, Heroic refuses the start | `Launch aborted: Mangohud is enabled, but ...`, which can also stand behind the last line | by its source, a window of Heroic's |
| Linux, logs switched off, crashes | two lines that say so, no end | systemd's list has it |
| Windows, ends by itself | nothing but the end | nothing |
| Windows, crashes | `wine: Unhandled page fault on write access to 0000000000000000 at address 0000000140001534 (thread 0160), starting debugger...` and the list of its programs | nothing: systemd's list doesn't have it |
| Windows, ends itself (`abort`), ends with an error code, or is killed | the same as one that ends by itself | nothing |
| Windows, Heroic is killed (`flatpak kill`) while it runs | no end | nothing |


- **The start** is not in the log as a date: `(13:30:59) [INFO]: Launching "lin-crash" (sideload)` has the time of day only. The file is made anew in its folder at each start, so the folder's own time is the start. It was the same second as the log's first line in every run but the one with a script before the game: there the first line with a time came five seconds later, after the script.
- **The end** is the line `============= End of log =============`. Apart from a refusal it is the last thing that Heroic writes, so the file's own time is the end. If the player has set a script that runs after the game, that line comes only after the script;
  the line `Running script after <game> (...)` comes before it, with no time.
- **A crash** is in systemd's list also when the game ran inside the Flatpak: with the program's real path (`COREDUMP_EXE`) and the Flatpak's unit. The [first reading](other-launchers.md) had expected that it could not be matched.
- **The shell's line** `./gamemoderun: line 46:  2508 Segmentation fault (core dumped) ...` comes only if the game starts through `gamemoderun`, which Heroic's Flatpak switches on for a new game.
  It is in the PC's language. The bash of Heroic's Flatpak wrote it in a container in German (`Zeile 46: ... Speicherzugriffsfehler`), French, Russian, Spanish, Brazilian Portuguese and Chinese (the lines are in `tests/test_why_heroic.py`; not in the VM), with the names of the signals from the C library's translations.
- **The Stop button** leaves no trace in the game's log. Heroic's own log gets three lines: `Aborting not possible. Could not find a matching abort controller for <app>`, `Trying to kill <program>` and `Killed <program>`.
- **A refused start** has Heroic's words, `Launch aborted: ...`, and ends in the same second. By its source Heroic shows them in a window as well.
- **With the logs switched off** the file has two lines that say so, and no end.
- **The line with the start command** begins with environment variables for a Linux game: Heroic's own, and by its source also the ones that the player set. TGOS never reads it out, because a password can be among them.
- **A Windows game's crash** is Wine's to write down. Its line comes first, then about 150 lines: registers, modules and all programs in the game's Windows folder, where `(D)` marks the one that crashed: `0000015c (D) S:\Games\Heroic\Stand\standin-game.exe`. Behind it came nine lines of other tools, then the end.

## What a player is told

The lab's case `heroics-games-close` started eight stand-ins in Heroic's window, one after the other, and compared what `tgos why` says with what had happened (E-801, code of commit `0ae2a210`): 54 of 54 checks passed. Two of them had the names of games
with an anti-cheat, so that a wrong word about one would show. The start was within a second of the button, and the end within two seconds of the last sight of the game's process.

| The game | What `tgos why` says | Notice |
|---|---|---|
| Linux, named "Fortnite", ends by itself after 20 s | "closed after 20 seconds without saying why", and to look for a message in the game's window | none |
| Linux, Stop button | "It was stopped in Heroic: with the Stop button, or because Heroic was closed." | none |
| Linux, crashes | "crashed after 20 seconds" | one |
| Linux, Heroic refuses the start | "couldn't start", with Heroic's words | none, Heroic has its own window |
| Linux, crashes, and a script of the player's runs for 30 s behind it | "crashed after 20 seconds" | one |
| Windows, named "Rocket League", ends by itself after 80 s | "closed after 2 minutes ... Heroic doesn't note whether a game ended with an error. There's no crash report, so it looks like a normal end." | none |
| Windows, Stop button | as above | none |
| Windows, crashes | "crashed after 29 seconds", with Wine's words | one, a minute later |

None named an anti-cheat or a check of the PC as the reason, and no notice came twice. The last notice came a minute later than the others, because it was the seventh short start within ten minutes: from the sixth on TGOS waits until the game has stayed closed for a minute.
For a Windows game that was added by hand the length includes the time that Heroic needed to get it ready, and the report says so.

![The notice about the Windows game that crashed](heroic/the-notice.png)

The sentences themselves: [examples](examples.md), from "A game of Heroic's crashed" on.

## Beside the notices for any other program (E-802, UNIT)

Since 0.9 TGOS also tells of any program that crashes ([D-405](../../docs/decisions.md#d-405)), by systemd's list alone. A game from Heroic is such a program too, so both parts were put together. What holds now, each with a test in `tests/test_why_heroic.py`:

| A program of the game crashed | Who tells it |
|---|---|
| and Heroic's log has the end, at once or some seconds later | the game's own report, once |
| and the log has no end while Heroic runs | nobody: the game goes on without that program |
| and Heroic is gone too | a notice with the game's name, "Heroic had started it" |
| because Heroic was closed and ended the game | nobody |
| long after the game's end, in Heroic's unit | nobody: it was left behind |
| but it had been started without Heroic, or days after a start that has no end because the PC went off | a notice about that program |
| and Heroic writes its logs in a form that TGOS doesn't know | a notice about that program; `tgos why` and the page Problems say that they can't read Heroic's logs |
| and it was gamescope or `wineserver`, which run around the game | the game's own report, with that program's name and the setting of Heroic's that can help |
| and it lies elsewhere, as an AppImage does or what a script starts, but ran in Heroic's unit, and the shell wrote at the end that the game crashed | the game's own report, once |
| and the game was started again before anybody looked | nobody: the start before is over, as for a game of Steam's |
| but something else than Heroic had started it, from the same folder: a tool for the game's mods, or any program in the Downloads | a notice about that program |
| and the logs of the game are switched off, or Heroic was closed and opened again since the start | a notice about that program |
| but it was Heroic itself, which the player had opened from Steam | a notice about Heroic |

## What stays unknown

- **An error code.** A stand-in that ended with code 3 left the same log as one that ended well. If the game ran for longer than a minute, `tgos why` says that Heroic doesn't note whether a game ended with an error. For a shorter one it says that the game closed "without saying why" and left no crash report.
- **A Windows game that doesn't crash in Wine's eyes.** One that ended itself with `abort` left the same log as one that ended well. The same is expected of a game that catches the crash with a crash reporter of its own **[UNTESTED]**. `tgos why` says that Windows games can crash without leaving a record.
- **Three short starts in a row.** Heroic keeps the logs of the last two starts of a game, and TGOS goes by the newer one.
- **A game that was running when Heroic was killed** (`flatpak kill`): the log then has no end. Closing Heroic's window during a game was not tried **[UNTESTED]**.
- **How long a script of the player's ran after a game.** The line that announces it has no time.
- **A game from a store.** The first lines and the last one come from the same part of Heroic for every store, by its source. The refusals of legendary, its tool for Epic's games, are known from its source only.
- **Another version of Heroic** ([KI-445](../../docs/known-issues.md)). 3.0.0-beta.3 has the same place and form, by its source. Once a week `tools/launcher-news.py` looks for the words and the folders in the Heroic that Flathub gives out that day
  ([D-407](../../docs/decisions.md#d-407)): on 2026-12-24 it found all of them in 2.22.4 (E-802).

## What the reviews found

Eight independent reviews tried to break it, each with its own copy and four of them with Heroic's source beside it, and the search for edge cases of the whole system went over it too.

- **The first** reported 43 points; a second reader confirmed 42. Most came from lines that Heroic writes only sometimes: a script before the game, a Wine version that is gone, a sign-in that has expired. The worst: a start that failed because the
  player was signed out of Epic was told as "it doesn't support Linux", with a notice, if the game is on the list; and a game whose log began with a script's words was not seen at all.
- **The edge cases** were six: a PC that is not in English, a store that Heroic adds later, other words for the Stop button, a script after the game, a copy of old logs that is put back, and one damaged log that stopped the reading of all.
- **The second**, of the repairs, reported 14, and all held. The worst: `Launch aborted` can stand behind the last line, because Heroic writes both at the same time, and the time that Heroic needed to prepare a game counted as playing time.
- **The third** read the last repairs only and reported 17 points, 12 different ones. The worst: with a script after the game, a helper that had crashed early was told as the game's crash, and a script that writes a lot made the ended game count as running again.
- **The fourth** read those repairs and reported 5 points, all about rare cases with such a script. The worst: a Python error that the script itself printed was told as the reason why the game "couldn't start", after two hours of play.
- **The fifth** read only the part about Wine's words and reported 13 points. The worst: the Stop button no longer counted if a script ran after the game, a helper that had crashed early was told as the game's crash hours later, and a crash of
  Easy Anti-Cheat's own starter was told as an ordinary crash of the game, "not like a failed security check".
- **The sixth** read those repairs and reported 8 points. The worst: the starter `RocketLeague_EAC.exe` counted as the game itself, and a program that TGOS didn't find in the game's folder was said not to be the game's.
- **The seventh** read the last repairs, and compared these records with the raw output. It found two faults: with two large programs of one Unreal game a helper's crash counted as the game's, and after more than a minute `tgos why` still said that there was no crash report
  although Wine had written one. In the records it found 21 sentences that said more than the output shows, or something older than the code. They are corrected here.
- **The eighth** read what the notices for any other program changed (E-802): two readers with cases of their own, one of them with a simulator that plays whole evenings with one clock, and one who tried to refute what they found. All 18 points held, 14 different ones.
  The worst: with Heroic opened from Steam, a crash that Heroic's logs don't explain was told nobody; a tool that crashed in the folder of a running game was told as the game's crash; and an AppImage that Heroic had started brought two notices for one crash.

All are repaired, each with a test that fails on the code before, or named in [KI-445](../../docs/known-issues.md).

## Run it

- Unit tests: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_why_heroic.py`
- In a VM: the lab's cases `what-heroic-writes-when-a-game-closes` (for reading) and `heroics-games-close` ([how](../../docs/build-and-test.md)).
- Output, both from the VM: [what-a-player-is-told.txt](heroic/what-a-player-is-told.txt) (E-801), and [what-the-lab-saw.txt](heroic/what-the-lab-saw.txt) with the games' logs beside it (E-800). The second one is from before TGOS read Wine's words: there
  `tgos why` still says of `win-crash` and `win-plain` that they closed "without saying why". The unit test `test_the_real_logs_of_the_lab` reads the same logs with the code of now.
