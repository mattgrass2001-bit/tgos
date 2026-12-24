# Why a game from Heroic closed: what Heroic writes, and what TGOS makes of it (E-800, E-801)

Steam and Epic's launcher write down how a game ended. Heroic doesn't: it gets the game's exit code and drops it ([E-792](other-launchers.md)). This record says what is in its logs all the same,
which of it TGOS goes by, and what stays unknown. Decisions: [D-400](../../docs/decisions.md#d-400), [D-401](../../docs/decisions.md#d-401). For the version after 0.9.

**Level: VIRTUAL.** Heroic 2.22.4 from Flathub ran on the desktop of a virtual TGOS PC (Bazzite F45.20261221, Linux 7.3.9). The games were stand-ins: a small program ([standin-game.c](../../lab/guest/standin-game.c)) for Linux and for Windows
that ends in the way it is told to, added in Heroic as a player adds a game of their own. Automated input pressed the buttons in Heroic's window. No game from a store ran, nobody was signed in to a store, and no anti-cheat was there **[UNTESTED]**.

## What Heroic writes for each way to end

@@TABLE@@

- **The start** is not in the log as a date: `(10:55:01) [INFO]: Launching "..." (sideload)` has the time of day only. The file and its folder are made anew at each start, so the folder's own time is the start. It was the same second in every run.
- **The end** is the line `============= End of log =============`. It is the last thing that Heroic writes, so the file's own time is the end.
- **A crash** is in systemd's list also when the game ran inside the Flatpak: with the program's real path (`COREDUMP_EXE`) and the Flatpak's unit. The [first reading](other-launchers.md) had expected that it could not be matched.
- **The shell's line** `./gamemoderun: line 46: 179 Segmentation fault (core dumped) ...` comes only if the game starts through `gamemoderun`, which Heroic's Flatpak switches on for a new game.
- **The Stop button** leaves no trace in the game's log. Heroic's own log gets two lines: `Aborting not possible. Could not find a matching abort controller for <app>` and `Trying to kill <program>`.
- **A refused start** has Heroic's words, `Launch aborted: ...`, and ends in the same second. Heroic shows them in a window as well.
- **With the logs switched off** the file has two lines that say so, and no end.
- **The line with the start command** begins with the player's environment variables. TGOS never reads it out, because a password can be among them.

## What a player is told

@@TOLD@@

The sentences themselves: [examples](examples.md), from "A game of Heroic's crashed" on.

## What stays unknown

- **An error code.** A stand-in that ended with code 3 left the same log as one that ended well. `tgos why` says that Heroic doesn't note whether a game ended with an error.
- **Three short starts in a row.** Heroic keeps the log of the last start only.
- **A game that runs on when Heroic is closed**: the log then has no end.
- **A game from a store.** The first lines and the last one come from the same part of Heroic for every store, by its source. The refusals of legendary, its tool for Epic's games, are known from its source only.
- **Another version of Heroic** ([KI-445](../../docs/known-issues.md)). 3.0.0-beta.3 has the same place and form, by its source.

## What the reviews found

@@REVIEW@@

## Run it

- Unit tests: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_why_heroic.py`
- In a VM: the lab's cases `what-heroic-writes-when-a-game-closes` (for reading) and `heroics-games-close` ([how](../../docs/build-and-test.md)).
- Output: @@OUTPUT@@
