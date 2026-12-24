# Any program that crashes, and launchers that change their logs (E-810 to E-814)

For version 0.9. Decisions: [D-405](../../docs/decisions.md#d-405) (the notice), [D-406](../../docs/decisions.md#d-406) (changed logs), [D-407](../../docs/decisions.md#d-407) (the weekly check).
Until now TGOS explained only games of Steam and of Epic's launcher, by lines that these two write into their own logs. Two questions were open: what does a player learn when another program crashes, and what is left
of the explanation when Valve or Epic change those lines?

## What a player gets now

- **A program that a person started crashes:** one notice, "Kate crashed", with what to do. The page Problems and `tgos why kate` have the details. It works for whatever has a place of its own in systemd's
  list of the person's programs: the app menu, the taskbar, KDE's autostart, Flatpaks, AppImages, and games of launchers that TGOS doesn't know.
- **The desktop's own parts:** the taskbar, the program that draws all windows (KWin) and the part that shows Steam and most games (Xwayland) are named by what a person sees of them, together with what went with them.
- **A cause stands there only with evidence for it:** the graphics card had stopped, the memory was full, the PC had just woken up, the disk is full, or the crash was inside the graphics driver.
- **A game of Steam's whose log has changed** is still told by systemd's records: which game, when, and whether it crashed.

What every sentence looks like: [examples](../why-game-quit/examples.md) (made up; the tests compare it with what the code writes).

## Where the facts come from

| Fact | Source | How sure |
|---|---|---|
| A program crashed, when, with which signal | The record that `systemd-coredump` writes for each crash (`MESSAGE_ID=fc2e22bc...`). TGOS asks for a fixed list of fields. The program's command line, its environment and its open files are in the record too, and are never asked for: they can hold a token or a name | Recorded |
| Which program it was, in the words of the app menu | The unit that KDE, GNOME's library or Flatpak gave it (`app-NAME@....service`, `app-flatpak-NAME-....scope`), and the entry in the app menu with that name | Recorded |
| It was ended from outside, and is no crash | `COREDUMP_CODE` 0: another program sent the signal. The base lets systemd end a program that doesn't close in 15 seconds that way, and KWin one that doesn't respond. Also KDE's own note about "Terminate", and systemd's line that it stops the unit | Recorded |
| It had finished its work | The calls that systemd wrote down with the crash name the C library's cleaning up (`__run_exit_handlers`, `_dl_fini`) | Recorded, if the calls could be read |
| A game started and ended, without Steam's log | systemd's lines about the unit `app-steam-app570-4711.scope`, which Steam makes for each start | Recorded; there is no exit code |

## Who is not told, and why

Of the 29 crashes below, at least 13 would have been a notice that helps nobody. So these are silent, or only on the page Problems:

- a part of a program, when the program itself goes on (a browser's tab);
- what runs in the background, in a terminal or in a container: nobody saw it go;
- what somebody or the system closed, and what had finished its work;
- a second crash of the same program within an hour, a fourth in a day, and every one after three days with crashes: the third day's notice says so;
- a crash that belongs to a game: the game's own report has it;
- a program closed for lack of memory: KDE tells that ("Memory Shortage Avoided", [D-282](../../docs/decisions.md#d-282)).

KWin has a message of its own about Xwayland, with the number of an exit status. The image switches it off (`/etc/xdg/kwin.notifyrc`), because it would be the second one about the same crash. A person can switch it on again.

## Thirty days of a real PC (E-811, PHYSICAL)

[`survey.py`](survey.py) ran on the development PC on 2026-12-24 (TGOS 0.1.10, systemd 262.2), read only, below a memory limit. It prints numbers and forms, no names. [Its output](survey-2026-12-24.txt) says:

- **88 starts of Steam's games, and a unit of systemd's for each, with a start and an end.** No start was without one. The unit began at most 1.1 seconds after the time in Steam's log and, in one case, a minute before it.
  It ended within half a second in the middle; once it stayed for 29 minutes, because something of the game went on. So the units can stand in for the log.
- **29 crashes** of ten programs. 10 were in the background, a terminal or a container, 3 belonged to games, 1 was Plasma's own. The other 15 were counted as "goes on" only because the survey asks no program and took each unit for a running one.
  How many of them a person would have been told of is not known.
- The record of a crash came 0.3 to 12.8 seconds after it (2.6 in the middle).
- **Epic's log:** 7 of 7 lines of Easy Anti-Cheat's check, 9 of 9 starts and 7 of 7 ends were read.

## When a launcher changes its log

| What changes | What TGOS does |
|---|---|
| Words around the numbers in Steam's log, the form of the time, an exit code that is no number | Reads what it needs and leaves the rest. An exit code that can't be read is "unknown", never 0 |
| Steam's lines altogether, or the file is gone | Takes start, end and crash from systemd's records. The report says so: "Steam's own log doesn't have this start, so the times are from the system's records." |
| Epic's launcher writes its log in a new form | A crash is still told as that of a program. `tgos why` and the page Problems say that this log can't be read until an update of TGOS. Epic's launcher makes no unit for a game, so a game that ends without a crash is not seen then |
| Easy Anti-Cheat's launcher ends its log with other words | No guess about the PC's security is made from it |
| Any of it, before a player meets it | [`tools/launcher-news.py`](../../tools/launcher-news.py) fetches today's Steam and today's Epic launcher once a week and looks for the sentences in them. On 2026-12-24 both had all of them (E-813): Steam 1792618285, Epic 0.139.0+g4a988bb, 8 seconds |

"It left no error" stands in a report only if the launcher wrote an exit code, and "no crash report" only if the PC records crashes and this account can read them.

## Edge cases (E-814, UNIT)

A search for cases that the first version would get wrong found 87, of which 77 held when they were checked on the code. The ones about crashes in general and about changed logs are repaired, each with a test
(`tests/test_why_program.py`, `tests/test_why_game.py`). The ones that a player would have met most:

- With two or more logs of Epic's launcher in the folder, the end of the last game was told again at each login. No released version had this fault.
- A program that KDE or systemd closed because it didn't respond, and one that crashed while the PC was being switched off, were "crashed".
- A program that crashes each time it is closed brought a notice each day. Now the third day's says that it is the last.
- Reports about programs pushed those about games out of the list. Each kind has its own number of places now.

