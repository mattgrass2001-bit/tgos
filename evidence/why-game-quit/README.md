# Why did my game close? What the logs say, and what they do not (E-530)

The aim is an explanation in plain English when a game closes because of a failed security check, also for a game that closes without a word, as Call of Duty does on Linux.
This record says where TGOS's explanation (`tgos why`, `src/tgos/whygame.py`, `src/tgos/gamelogs.py`) gets its facts, how sure each one is,
and what was not seen. Decisions: [D-255](../../docs/decisions.md#d-255), [D-256](../../docs/decisions.md#d-256), [D-257](../../docs/decisions.md#d-257). How a report is built and what it knows was changed on 2026-12-24 (E-760, D-385): see
[What a report looks like now](#what-a-report-looks-like-now).

**Level.** The formats of the logs were read on the development PC (PHYSICAL, 2026-12-22, read-only, without root; TGOS 0.1.8). The program itself ran
in the unit tests, with such lines and with made-up ones (UNIT). Its second version also ran once, read-only, over all 83 starts in that PC's logs (PHYSICAL, TGOS 0.1.9, 2026-12-22; [below](#what-a-fifth-reviewer-and-a-real-pcs-logs-found-in-the-second-version)); what was
changed after that has not run on a PC. In a container the notice went over a real D-Bus session to a stand-in for the desktop's
notification service, a click on it opened the page, and the page was drawn with GTK 4.14 and libadwaita 1.5, all with made-up data. On the KDE desktop of a VM, under a real
`systemd --user`, it ran with stand-ins for three games (VIRTUAL, E-761, [output](../error-messages/vm/what-a-player-is-told-when-a-game-closes.txt)). With a real game, and on a real PC's desktop, it has not run **[UNTESTED]**. No start of a game that an anti-cheat turned away was on that PC: all of its 11 Easy Anti-Cheat
starts had worked, and Call of Duty was never started there.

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
- **A number says little.** 126 and 127 mean that the program could not be started, 130, 137 and 143 that something ended it from outside; above 128, code minus 128 is
  usually the signal. Under Proton only the lowest byte of the Windows program's own code is left, so no more is read into a number. (The first version of the code read
  245 as "signal 11", because 256 minus 245 is 11. The second reader found no source for that, and it is gone.)
- When Steam or the whole PC dies, no end is written. The next line with a command is then a new start.
- **Exit code 0 does not mean that nothing crashed.** Civilization VI crashed there with signal 11 (systemd recorded process 1930280, one of Steam's list), and
  Steam wrote 0. So the crash records of systemd are read too, joined by the process number or by the unit `app-steam-app<app>-<number>.scope`. A record counts as
  the end of the game only within the last two minutes: a helper process can crash at the start of an evening that goes on for hours. In a Flatpak the process numbers are
  those of the sandbox, so nothing can be joined, and the report says so.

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

Epic publishes no list of them. TGOS explains three (204, 206 and 505), from reports of players and developers. For 210 and any number that is not in the table it only quotes the words. The number itself stands under "Details".

| Number | Its words | Meaning in TGOS | Source |
|---|---|---|---|
| 301 | Easy Anti-Cheat successfully loaded in-game | It let the game start. The game can still crash or be refused later | PHYSICAL here; many reports |
| 204 | No anti-cheat module has been found for this game and platform. | It has no Linux version of itself for this game. Most likely the publisher has not turned Linux on. If Steam's tool "Proton EasyAntiCheat Runtime" is not installed, TGOS names that first, for 206 too (an inference, not seen) | [iRacing-On-Linux 7](https://github.com/DanFraserUK/iRacing-On-Linux/issues/7) (number and words, as its reporter wrote them down), [distrobox-gaming 15](https://github.com/akitaonrails/distrobox-gaming/issues/15) (words) |
| 206 | Failed to load the anti-cheat module. | It does not say why: a requirement of the game, or a problem with Proton. That it can be a requirement rests on one report | [steamac 7](https://github.com/StonkGuy/steamac/issues/7) (log); with Easy Anti-Cheat Linux v2, a dialog that names the Secure Boot keys came with 206: [omarchy 22803](https://github.com/omacom/omarchy/issues/22803) |
| 210 | Unexpected error. (#1) | A general error: the step is not named | [Proton 10065](https://github.com/ValveSoftware/Proton/issues/10065) |
| 505 | Could not reach the Easy Anti-Cheat CDN, launching with null client | Most likely a network problem. The game runs on, without protection, so TGOS takes it as the reason only for an end in the first five minutes | [iRacing-On-Linux 7](https://github.com/DanFraserUK/iRacing-On-Linux/issues/7) (as its reporter wrote it down) |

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

- No game tells another program which of its checks failed. TGOS's own checks stand at the end of a report, with the sentence that they are TGOS's and not the
  game's.
- A Windows game can crash without a record: Wine catches the fault and ends normally
  ([its source](https://github.com/ValveSoftware/wine/blob/experimental_11.0/dlls/ntdll/unix/thread.c)). The report says so under "Details" where TGOS found neither a crash nor another reason.
- Since 2026-12-23 the explanation also knows a graphics card that stopped answering shortly before the game's end, by the kernel's log: [E-580](../fixes/graphics-hangs/README.md), [D-291](../../docs/decisions.md#d-291). Since E-953 it knows more ways in which a card is lost: [record](../fixes/memory-and-card-reasons/README.md).
- No vendor says in writing that reading log files is harmless. It is an inference: what they object to is reading or changing a game's memory, loading code into it and
  made-up input. TGOS does none of it, and reads after the game has ended ([D-256](../../docs/decisions.md#d-256)).

What a player reads in each case: [examples](examples.md) (made up; the tests compare it with what the code writes).

## What a report looks like now

Changed on 2026-12-24 (E-760, D-385), after a review of every sentence and of the ways in which a game can end (UNIT). The new sentences and the new cases have not run on a PC **[UNTESTED]**.

- **The title says what happened and, where TGOS knows it, why:** "Game X closed after 50 minutes: the PC ran out of memory". At most 95 characters. A long name of a game is shortened, never the reason.
- **One paragraph** gives the reason in a sentence and one thing to do. It is also the text of the notice, which has at most 345 characters together with "Click to see more.", because Plasma cuts longer ones. If it is longer, the notice ends after a
  whole sentence and the report has the rest.
- **"What you can do"** has only what goes beyond the paragraph. **"Details"** has the facts: the quoted words, the times, the crash, the codes, and TGOS's checks of the PC with the advice for a failed one. Nothing is said twice.
- **A guess is called one once,** with "most likely" or "can be why" in the paragraph. The section "How sure this is" and the number of passed checks are gone. So is the section on what a game's publisher asks for on Windows, except where this PC lacks it.

The reasons that are new, and how they are recognised:

| Reason | Sign | How sure |
|---|---|---|
| The PC's memory was full, and the system closed the game | The kernel's line "Out of memory: Killed process ...", with a process number that Steam had listed for this start, in the last ten seconds before the end; in the last minute for the process whose exit code is the game's, or if that one ended with 137 (killed) within ten seconds after the kernel's line. Where no log lists the processes (Epic's launcher, a launcher in a Flatpak): a program of the same account that is named like the game, in the last ten seconds; or another one in the last three, unless it is a browser, a chat or a part of the desktop, or Epic's launcher noted an end without an error. Not if the game's own log says that it shut down in order | recorded |
| The same, while a launcher in the same start of Steam's goes on (the EA app, Ubisoft Connect; [E-953](../fixes/memory-and-card-reasons/README.md)) | The kernel's line anywhere in that start, for a program in the game's own control group or in Steam's list that was using at least a tenth of the PC's memory. The notice doesn't wait for the launcher's end. `systemd-oomd`'s close of the whole unit counts too | recorded |
| The same, and the system closed another program | Such a line in the last three minutes, for any other process, or for one of the game's own more than ten seconds before the end (a game can go on without a helper, [D-282](../../docs/decisions.md#d-282)) | "most likely" if the game crashed or ended with an error, else "can be why" |
| The game's drive is gone | Steam's list names a library that is not there, no more than two minutes after the end, and the game crashed or ended with an error | "most likely" |
| The PC had just woken up | The kernel's line `PM: suspend exit` in the last two minutes, and the game crashed or ended with an error | "most likely" |
| The graphics card didn't wake up, the screen stopped, or NVIDIA's driver had an error with the card's memory | The driver's own lines: [E-953](../fixes/memory-and-card-reasons/README.md#by-which-signs) | recorded for the card, "most likely" for the other two |

A line that begins with "Memory cgroup out of memory" is about one group of programs at a limit. It counts if the kernel's line before it names an app of the person's that is no game of Steam's: such a limit comes from TGOS itself, which gives it to the app that fills the memory while a game runs ([D-280](../../docs/decisions.md#d-280)). In the lab 35 of 37 shortages ended with that line, so without it the reason was almost never found; an independent reviewer showed that. A limit that somebody set for a service or a container does not count. The name of the closed program is told only if it belongs to the game or to the same account
([D-378](../../docs/decisions.md#d-378)).

Since E-810 the recorded calls of a crash say whether the game had already finished and was cleaning up. Then it is "crashed while it was closing", saved without a notice. What another program ended (exit by a signal from outside) is no crash. What happens when a launcher changes its log, and other programs than games: [the record of E-810](../any-program-crash/README.md).

What gets a notice: what the anti-cheat wrote down, if the game ended in the first five minutes; always a block by Epic's servers, a full memory that closed the game itself, a drive that is gone, a PC that had just woken up, a stop of the graphics card
that no notice has told yet, and a program that could not be started; a crash in the first two
minutes, now also of a game without an anti-cheat; an error in the first minute, or in the first two for a game with an anti-cheat. A crash after a longer time is saved for the page Problems without a notice: some games crash whenever they are closed, and nobody can tell
the two apart. A game without an anti-cheat that crashes or ends with an error gets that notice once a day: some do so whenever they are closed, and small tools too (ten notices in an evening before, one now). Everything else is as in D-257: a likely or known reason in the first two minutes, and no reason at all in the first minute, for a game with an anti-cheat. A normal end stays silent.

## What independent reviewers found in the first version

Four reviewers tried to break commit `47d3a4b3` on 2026-12-22, each from one side: a player's everyday life, honesty of the sentences, hostile files, and how a player reads
it. They reported 46 points, some of them twice. All that they showed was fixed, with a test for each that fails on the old code; what stays is listed under "Limits". The ones that matter most:

- Failed checks of the PC were named as the reason for games whose publisher never turned Linux on (Rust, FOR HONOR), for games that had crashed, for games that Easy Anti-Cheat had let in, and
  for checks that only TGOS asks for (K-6, PM-2, K-10). Now only what Epic publishes for a game that is open on Linux can be a likely reason, and only if nothing speaks against it.
- A virtual machine was not named, and its TPM was called a chip. With Secure Boot off, four other checks were told as findings of their own, which nothing proves.
- The advice of a check was cut after 400 characters, and with it the warning to have BitLocker's recovery key ready before a change in the firmware.
- After a freeze of the PC, the next silent close of the same game was counted as an evening of hours. A clock that is corrected after the login made the watcher deaf or repeat old news.
- `journalctl`'s failure was told as "no crash", and `tgos why` said of a recorded crash after 40 minutes that the list of crashes could not be read. A helper that crashed at the start made
  "crashed after 300 minutes" of a normal evening.
- One report file with the year 9999 kept the whole dashboard from opening. A file in the player's folder could pose as the system's own crash report.
- An anti-cheat's words could close their own quotation mark and go on in TGOS's voice.
- Steam's missing tool for the anti-cheat, the one cause that a player can end with two clicks, stood last in the report.
- One reviewer changed the code in 93 places, one at a time, and the tests noticed 37. After that every condition of the three modules was changed the same way, and tests were added for what
  slipped through and matters.

## What a fifth reviewer and a real PC's logs found in the second version

On 2026-12-22 a fifth reviewer, who had not seen the first round, tried to break commit `7cd0d221` (15 points; 680,400 combinations of games and facts without a broken sentence), and the same commit ran once,
read-only, on the development PC against all 83 starts in its logs of Steam and Epic's launcher (**PHYSICAL**, TGOS 0.1.9; 0.65 s in all). There it never named a security check as a reason that was none, and
would have shown two notices in those 83 starts, both for games with an anti-cheat that had closed in the first minute, and both "did not say why". Seven of its sentences were wrong or misleading. What was found, and fixed with a test each:

- **Whoever pressed Play again at once was never told anything** (reviewer). Each start used up one of the three notices in ten minutes, and each was left out because the next one had followed. After four quick tries at Call of Duty there was
  no notice and no report. Now the watcher waits six seconds, and a start that is followed by the next does not count.
- **After a reset of the firmware, Secure Boot and the IOMMU were shown as "not proven" instead of "off"** (reviewer), because the TPM was off too, and what to do about them was left out.
- A normal start that had lost its start options was told to restart, which changes nothing; a virtual machine with one failed check was told to repair the check; "play it on Windows" left out that TGOS starts with Secure Boot on only after its key
  is enrolled (reviewer).
- "The game does not open on Linux" was written after a crash of a game that had run for hours, as Rust and Apex Legends do (reviewer).
- A clock that is set back while the PC runs kept later starts silent (reviewer). The order in the logs decides now.
- **Old starts got a later start's messages** (real logs): one game's Easy Anti-Cheat log has no "Log file open" line, Fortnite's log was read without looking at its times, and a game was started again three seconds after its end.
- **Fortnite's end was told wrongly** (real logs). See below.
- A program that Steam found inside another game's container was taken for a game of its own (real logs): `AppID <n> PID <n> was launched outside Steam, using container PID <n> as root`. It is probably the EA app beside a game of EA's. Such a program counts
  now only if no other game runs. Where that line stands among the others was not noted, so the reader takes it before or after the first process (UNIT).
- "TGOS has no result of its own security checks for this start" read as if the start of the game was meant; the PC had been restarted since (real logs).
- An error code without a known anti-cheat was called "likely, not proven", and nothing said what was likely (real logs).
- A game was started six times in ten minutes, and one of these starts got a report (real logs). Three short starts in a row now count like one that ends at once.

**Fortnite's end.** In one evening on that PC the game's own log said, 48 minutes after the start, that the exit had been requested and that the engine had shut down. A process that was left over crashed 50 minutes later, and Epic's launcher wrote the
end of the session only then. TGOS told a crash after an hour and a half. Now the game's own last words decide, if they are there. Two things about it are **not confirmed**, because the second look at that PC ended early ([why](#the-memory-that-the-reading-takes)): the exact form of
the line, for which the reader takes `LogExit: Game engine shut down`, the form that the Unreal Engine writes; and the name of the crashed process. If the form is another one, the report is the old one: a crash.

The crash record's unit, `app-Fortnite@<id>.service`, belongs to the desktop icon with which the player opened Epic's launcher, and both the launcher and the game run in it. So a crash of the launcher itself is no longer taken for the
game's, and a crash of a process whose name begins with the game's counts in any other unit too (UNIT). The names of the launcher's processes are an inference: its journal lines come from `epic_games_launcher.appimage`, its package holds
`epic-games-launcher`, and the strings in its program are those of the toolkit Tauri, which draws with WebKit on Linux. None of them was seen in a crash record.

## What three more reviewers found in the third version

On 2026-12-22 three reviewers tried to break commit `18942d44`: one the order and the times of starts, one every sentence with states of a PC that TGOS's real policy had judged (95,565 random cases, 430 different sentences), one the documents, the tests (158 changes of the code, of which
the tests noticed 94) and hostile files. They reported 52 points; some were found twice. A fourth reviewer ran them again: 49 hold; of the other three, one rests on an assumption about Fortnite's logs, and two are
improvements. All 52 were taken in (the hour that comes twice only in part: see the limits), and changes of the code that the tests had not noticed got tests. A run then changed the new code in 443 small ways, one at a time: 31 of
them no test notices. They were read through: most only turn off a second safeguard, or change an order or a wording. The ones that matter most:

- **Secure Boot, or the anti-cheat, was named as the reason when Proton was simply missing** (code 127 after a second): nothing of the game had run.
- **With Easy Anti-Cheat's number 206, what Epic's launcher had found was left out** ("Secure Boot is off"), and the report said that the number does not say why.
- **Starts about which nothing is told used up the three notices**: after Steam's Stop button three times, a refusal that Easy Anti-Cheat had written down stayed silent.
- A crash 25 seconds after the start, whose window the player closed after 100 seconds, was no longer told, and `tgos why` said "no recorded crash" although it held the record.
- If Steam's drive was mounted after the login, or gone for a moment, starts of the last days were told as new.
- The steps for a game held the repair of TGOS's own demand K-10, which helps with no game. *(Corrected on 2026-12-23: this also said that it would have ended the disk's unlocking through the TPM. The release's own initramfs opens such a disk too, [E-547](../../DEVELOPMENT.md).)* After a crash of a game that the anti-cheat had let in, a step led into the firmware.
- Checks that only follow from another one were counted as failed ("5 security checks of this PC fail" with the TPM off), and an added Secure Boot key was called "not proven" while Secure Boot was off, although it had been seen.
- The crash record of one start could be told as the crash of the next, because systemd writes it only when the game's memory has been saved.
- Three short starts in a row counted only if TGOS knew no reason, so an unknown game got the notice and Call of Duty did not.
- The examples showed advice that no player gets. They are now made with the real policy, from the event log of a TGOS 0.1.8 of the lab.

## The memory that the reading takes

On 2026-12-22 at 22:31 UTC the development PC ran out of memory while a game was being played, and the game froze. The kernel's report named a helper script of this work, not a part of TGOS: it read the crash records and logs of that PC to learn the two forms above,
loaded days of the journal at once, and held about 27 GiB. The rule that all of the project's work on that PC stays within 8 GB was only a sentence, and nothing enforced it. The kernel ended the script, and nothing of this work ran there again. (That the script belonged to this work follows from its folder and its
times; the script itself was not read afterwards.)

That was the reason to look at what `tgos why` does with a large journal. `systemd-journal-remote` made one of 1.4 GB in a container: 200,000 entries, 50,000 of them crash records with 24 KB of fields each. One question for the crash of one game, with systemd 255's real
`journalctl` (**container**, 2026-12-22):

| Version | `tgos` | `journalctl` | Time |
|---|---|---|---|
| `7cd0d221` | 81 to 102 MiB | 278 MiB | 10 s |
| Now | 18 MiB | 31 MiB | 0.05 s |

The old version asked for one message id and three fields too, so it could not have done what the script did there. But it kept everything that `journalctl` printed, and nothing limited that. The limits are in
[D-256](../../docs/decisions.md#d-256). The dashboard and its page Problems read no journal and no log, only the saved reports: at most 200 files of 64 KiB each. The watcher reads only what the launchers add to their logs, at most 2 MiB at a time.

## Limits that stay

- If the player quits Epic's launcher while the game runs, the launcher writes no end. Then there is no notice, and `tgos why` says that the end was not written down (seen on the development PC).

- In the hour that comes twice when daylight-saving time ends, Steam's local times are ambiguous. TGOS takes the later moment if it has been already. That is right for a game that has just ended; a game that ran over that hour can count as shorter or longer than it was, and `tgos why` can be
  an hour off about a start in the first of the two hours.
- If the clock is set forward while a game runs, the game counts as longer than it was, and a silent close can stay without a notice. If it is set forward after the game, `tgos why` can say that the PC was restarted since then, and names no checks.
- With two accounts logged in at once, a message about the graphics card can name a program of the other account (KI-419, [record](../fixes/diagnosis/README.md)).
- After a clock that was ahead was corrected, `tgos why` can show an older start for as long as the clock had been ahead, if the two games were started by different launchers. The notice is not affected.
- A full memory is recognised only by the kernel's own line, and for a game of Steam's by systemd's line about `systemd-oomd`, which can close programs before that ([E-953](../fixes/memory-and-card-reasons/README.md); UNIT: neither was seen on a PC of ours beside a game that it closed). In a Flatpak the process numbers do not fit, so a game that
  the system closed there is recognised only by its program's name, or by the time ([KI-426](../../docs/known-issues.md)).
  `tgos why` of an account that may not read the system's log says that a problem with the memory would not show up.
- When one group of programs reaches a limit, only an app of the desktop's counts as a full memory. A service of the person's own (`ollama.service`) or a program started with `systemd-run` can reach the limit that TGOS sets too, and then the game's end is told without that reason.
- Whether a drive is gone can be said only in the first two minutes after the end. Later it can have been unplugged since.
- If a start is over within ten seconds without an error, the watcher waits 15 seconds instead of six: Steam starts some games a second time by itself. If that takes longer, the first start is told as closed.
- Steam's step that installs things before a first start is recognised by its program's name (`iscriptevaluator.exe`), from reports of others.
- `XDG_CONFIG_HOME` and `XDG_STATE_HOME` count only if the player's `systemd --user` knows them too, not if a shell alone sets them.
- A game that restarts again and again is told three times in ten minutes, all games together six times, and after that only when it has stayed closed for a minute.

## Other launchers

[What Heroic, Lutris, Bottles and Faugus Launcher write down about a game](other-launchers.md) (E-792), and the way to add Heroic after 0.9.

## Run it

`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_why_game.py tests/test_problems.py tests/test_dashboard_window.py`
