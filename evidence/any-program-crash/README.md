# Any program that crashes, and launchers that change their logs (E-810 to E-819)

Levels: UNIT and VIRTUAL; the thirty days are PHYSICAL (read only). No notice of it was seen on a real PC yet **[UNTESTED]**.
For version 0.9. Decisions: [D-405](../../docs/decisions.md#d-405) (the notice), [D-406](../../docs/decisions.md#d-406) (changed logs), [D-407](../../docs/decisions.md#d-407) (the weekly check).
Until now TGOS explained only games of Steam and of Epic's launcher, by lines that these two write into their own logs. Two questions were open: what does a player learn when another program crashes, and what is left
of the explanation when Valve or Epic change those lines?

## What a player gets now

- **A program that a person started crashes:** one notice, "Kate crashed", with what to do. The page Problems and `tgos why kate` have the details. It works for whatever has a place of its own in systemd's
  list of the person's programs: the app menu, the taskbar, KDE's autostart, Flatpaks, AppImages, and games of launchers that TGOS doesn't know.
- **The desktop's own parts:** the taskbar, the program that draws all windows (KWin) and the part that shows Steam and most games (Xwayland) are named by what a person sees of them, together with what went with them.
- **A cause stands there only with evidence for it:** the graphics card had stopped, the memory was full, the PC had just woken up, the disk is full, or the crash was inside the graphics driver. What was already so before the
  program was started is no cause, and a graphics library that a program brought itself isn't the PC's driver.
- **What to do fits the program:** a program that belongs to TGOS can't be installed again, so the notice says to restart the PC. "Restart the PC" after a stop of the graphics card is said only once the driver has written that it is done.
- **A game of Steam's whose log has changed** is still told by systemd's records: which game, when, and whether it crashed.

What every sentence looks like: [examples](../why-game-quit/examples.md) (made up; the tests compare it with what the code writes).

## Where the facts come from

| Fact | Source | How sure |
|---|---|---|
| A program crashed, when, with which signal | The record that `systemd-coredump` writes for each crash (`MESSAGE_ID=fc2e22bc...`). TGOS asks for a fixed list of fields. The program's command line, its environment and its open files are in the record too, and are never asked for: they can hold a token or a name | Recorded |
| Which program it was, in the words of the app menu | The unit that KDE, GNOME's library or Flatpak gave it (`app-NAME@....service`, `app-flatpak-NAME-....scope`), and the entry in the app menu with that name | Recorded |
| It was ended from outside, and is no crash | `COREDUMP_CODE` 0: another program sent the signal. The base lets systemd end a program that doesn't close in 15 seconds that way, and KWin one that doesn't respond. Also KDE's own note about "Terminate", and systemd's line that it stops the unit | Recorded |
| It had finished its work | The calls that systemd wrote down with the crash name the C library's cleaning up (`__run_exit_handlers`, `_dl_fini`) | Recorded, if the calls could be read |
| Who wrote a record | The fields that the journal itself sets and no program can choose (`_SYSTEMD_UNIT`, `_SYSTEMD_USER_UNIT`): crashes come from `systemd-coredump@....service`, units from the person's own systemd. A line that a program made up starts nothing | Recorded |
| A game started and ended, without Steam's log | systemd's lines about the unit `app-steam-app570-4711.scope`, which Steam makes for each start | Recorded; there is no exit code |

## Who is not told, and why

Of the 29 crashes below, at least 13 would have been a notice that helps nobody. So these are silent, or only on the page Problems:

- a part of a program, when the program itself goes on (a browser's tab, also of a browser from Flathub, whose parts have units of their own), and a helper that the person never opened, Wine's and the launchers' too;
- what runs in the background, in a terminal or in a container: nobody saw it go;
- what somebody or the system closed, what had finished its work, and what lost its screen at a logout;
- a second crash of the same program within an hour, a fourth in a day, and every one after a notice on the third day with crashes that says so. The desktop's own parts are told on every day;
- a crash that belongs to a game: the game's own report has it;
- a program closed for lack of memory: KDE tells that ("Memory Shortage Avoided", [D-282](../../docs/decisions.md#d-282)).

A report can hold the program's last words, because they often name the cause. Passwords, keys and whole web addresses with their questions are taken out of them first, and so are names of home folders.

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
| One of Steam's two lines only, the start's or the end's | The same as when both are gone: an end counts only together with its start, and a start only with its end. A game that is gone before it did anything leaves no line about its end in systemd's records either; its start is enough then |
| Steam's lines altogether, or the file is gone | Takes start, end and crash from systemd's records. The report says so: "Steam's own log doesn't have this start, so the times are from the system's records." |
| Epic's launcher writes its log in a new form | A crash is still told, as that of the game if its start was read, else as that of a program. `tgos why` and the page Problems say that this log can't be read until an update of TGOS. Epic's launcher makes no unit for a game, so a game that ends without a crash is not seen then |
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

## On a whole PC (E-812, VIRTUAL)

A PC in QEMU/KVM with OVMF, Secure Boot, a TPM in software and the image's own Plasma, on GitHub's machines ([how](../../docs/build-and-test.md#the-lab-on-githubs-machines)): a developer build of 2026-12-24 with this change's files over it.
The programs that crash are small ones made for the lab, but for KDE's own editor; the games are stand-ins. No real PC, no graphics card and no real game was used. Each file is what its case said: one line for each check, and `RESULT` at the end.

| What happens | File | Checks |
|---|---|---|
| Ten crashes. One message each for a program of the app menu, for KDE's editor and for a Flatpak that is started again at once. None for the same program again, a part of a program that goes on, one that had finished its work, two that were closed from outside, one in the background and one of another account. The page Problems lists them, also after a restart, and no report holds a command line | [a-program-that-crashes](vm/a-program-that-crashes.txt) | 33 of 33 |
| The taskbar, the part that shows Steam and most games, and KWin crash, one after the other | [a-part-of-the-desktop-crashes](vm/a-part-of-the-desktop-crashes.txt) | 15 of 15 |
| Three starts of a stand-in for a game while Steam's log has other words, and none | [a-launcher-that-writes-its-log-in-another-way](vm/a-launcher-that-writes-its-log-in-another-way.txt) | 8 of 8 |
| The person logs out and in again. A program that only lost its screen is not told, and one that crashes after that is | [logged-out-and-in-again](vm/logged-out-and-in-again.txt) | 10 of 10 |
| What was there before still works: the messages about three games, one that waits for a program in full screen, and a game of another account | [games](vm/what-a-player-is-told-when-a-game-closes.txt), [full screen](vm/a-notice-waits-for-a-full-screen-program.txt), [another account](vm/a-game-of-another-account.txt) | 30 of 30 |

![The message about a crashed program on the desktop](vm/a-program-crashed.png)

The logout found a fault: in its first run 2 of 10 checks failed, because the program that had lost its screen was told as crashed. KWin was asked to stop at 19:45:32.367, and systemd dated the crash 19:45:32, without a fraction, so it seemed to come first.
Now the two are compared by whole seconds. The same case then passed.

## What an independent review found (E-816, UNIT)

Four reviewers ran the change with cases of their own: notices that are wrong or twice, launchers that change their logs, the watcher's life, and hostile text. Four others tried to refute each find. Of 31 finds 27 held: 2 high, 9 medium,
16 low. All 27 are repaired. The new tests ran against the code before the repairs too: 62 of them fail there. The ones that mattered most:

- A game from Epic's launcher crashed and its log never got the line about the end: no notice. Now the crash itself is enough.
- Steam changed only one of its two lines: TGOS took the log for a good one and told nothing. Now both are needed.
- A program's last words went into the report with a password or a sign-in token, if the program had printed one.
- Any program could write a line that looked like systemd's record of a crash. Now the journal's own word about the writer decides.
- "Restart the PC" came while the driver was still at work on the graphics card.

Then three others looked at the repairs in the same way, and three tried to refute what they found: 15 of 16 finds held, 1 high, 5 medium, 9 low. All 15 are repaired, and 48 test cases fail on the code before. The ones that mattered most:

- A program from Flathub crashed and the person started it again at once, or had a second window of it open: no notice, because "it still runs". Now only programs on Chrome's base count that way, the ones that really have a unit for
  each page, and only units that were there before the crash.
- Epic's launcher writes the end of a game only when everything of it has closed. If that took longer than half a minute, one crash brought two notices. Now the crash waits up to two minutes for that line, and a report from before it is replaced.
- Who logged out and in again within seconds read of the "crash" of a program that had only lost its screen at the logout.
- A program fell silent after its third day also when that day's notice hadn't said so.
- A game that crashed in the half minute in which systemd starts the watcher again was told by nobody.

Two faults were seen only with the real programs. The base's own systemd 262.2, run in a namespace, doesn't undo the escapes in a pattern of `systemctl show`, so a crashed tab of a browser from Flathub would have brought a notice. And
`journalctl --output=cat` prints nothing for a record without the field that is asked for, so a whole VM said "The system's log doesn't go back to that time." of a log that does (E-812). Both are repaired.

## The second round of edge cases (E-815, UNIT)

The cases of E-814 that were left. Each has a test that fails on the code before.

| Case | What a player gets now |
|---|---|
| The screen is locked, or another person uses the PC | The notice waits until somebody sees this desktop, however long that takes up to six hours. Before, it ran out behind the lock screen and counted as told |
| The person logs out or switches the PC off while a notice waits | The next login tells it once, and says when it was ("That was yesterday at 21:41"). Not if the game was started again since, and not if the notice asks for a restart that has been made |
| The taskbar crashes just after it took the notice | The one that takes its place gets the notice once more |
| The graphics card stopped, the driver couldn't restart it, and a game is started again | "...the graphics card hasn't come back", with the advice to restart the PC, instead of missing files |
| The graphics card's own memory was full | The notice says so, and doesn't send the player to check the game's files |
| A wrong word in the game's launch options | "A program in its launch options isn't there, or a file that the game needs is missing", with where to look and what to try next |
| A program that the player added to Steam by hand | Its name, and advice that fits a program |
| More than 2,000 lines of the driver after the graphics card stopped | The stop is still found: a second question asks only for the lines that begin one |
| A second game of Steam's is opened and closed while the first runs on | The watcher still listens to the graphics card |
| A library of Steam's on a network drive that doesn't answer | The other games are still explained. Steam's own list says where the game is |
| Steam gives the units of its games another name | The page Problems and `tgos why` say that the memory protection doesn't work until an update of TGOS |
| The PC itself crashes seconds after a game | The game's report is on the disk by then, with its name |
| The clock was years ahead when a report was written, or is behind because its battery is empty | The reports stand in the order in which they were written, and none stays the first for years. Those of PC crashes are tidied up by the same rule |
| A full disk | The list of crashes already told is written beside the old one and put in its place, so it can't be emptied |
| A new kernel says something in other words | [`tools/kernel-words.py`](../../tools/kernel-words.py) has a list of 59 texts by which TGOS reads the kernel and the graphics drivers, and looks for them in a new base; `compare-bases` runs it. The base of 2026-12-21 (7.3.9) has all of them |

Three reviewers tried to break these repairs, and three others tried to refute what they found: 21 finds, and all 21 held (1 high, 6 medium, 14 low). The worst: a game that crashed after more than two minutes with a full graphics card
got no notice at all any more. All 21 are repaired.

## A review of the second round (E-818, UNIT)

Five reviewers ran the code of E-815 and E-817 beside the code before it, each with cases of their own, and five others tried to refute each find and every repair that was proposed for it. All held: 27 different faults that a player could meet (2 medium, 25 low), and 31 planted faults that no test noticed.
All of them are repaired, and 91 of the 130 cases in `tests/test_why_review.py` fail on the code that was reviewed. The planted faults have cases in `tests/test_why_limits.py`. The faults that mattered most:

- A game that crashes whenever it is closed was to be told on three days and then not for two weeks. With gamescope around it, Wine's server or Easy Anti-Cheat the text had no room for the sentence that says so, and the notice came every evening for good. That sentence now takes the place of the one about closing.
- `tgos why firefox` said that only a part of Firefox had crashed, because Firefox's own window about the crash keeps its unit for as long as it is open.
- After its last notice a program stayed silent also when the graphics card hadn't come back, the disk was full or the memory was full. These are told now: there is something to do.
- The desktop crashed and its record was written down after the game had been looked at: no notice at all. Now the game is looked at once more.
- The graphics card stopped, stayed away and took the desktop and the game with it. The notice said "just start the game again". Now it says to restart the PC.
- At the next login there were two messages about that evening, the card's own and the one about the game that was left over. Now there is one.
- A notice about the taskbar that was left over told the person to log out and in again, which they had just done.
- A stop of the graphics card behind a locked screen was shown to nobody and counted as told. It now waits until the screen is unlocked.
- A program that crashed in the first seconds after the login could be told twice on a PC with a slow disk. A lock on the file of a notice now says whether its program still runs, whatever the clock does.

For the notices that are kept, a simulator played whole evenings with one clock: it runs the real watcher, the checks and the notices as separate programs, with stand-ins for the journal, Steam's log and the desktop.
In 800 random evenings with crashes, stops of the card, locked screens, logouts and restarts, no program ended with an error and no crash was told twice. The simulator is not in the repository, and a real desktop is no part of it.

The refuters found more in the repairs than in the finds: one as proposed would have stopped the check with an error when two processes of a game crashed inside gamescope, one brought back a second notice about the desktop, and one gave a Steam game whose log has no command the advice for another launcher. None of the three is in the code, and each has a case.

Three more came from the search for edge cases (`evidence/edge-case-rounds/`, rounds 13 and 14):

- Epic's launcher can ask for something that TGOS has no check for (MX-05). The report then said that the PC isn't fully set up and to restart it, above a list in which each check had passed.
  It now says that TGOS doesn't check that yet, and sends the person to the Updates page and to Epic's support. A requirement that TGOS does know keeps its steps beside it.
- Steam itself doesn't open, for example after an update of its own (RR-08). `tgos why` only said that no game had closed. It now names a restart and `ujust fix-reset-steam`, and so do the report of a crash of Steam and
  [a section of the help page](../../docs/when-something-goes-wrong.md#steam-does-not-open-or-shows-an-error-before-its-window-comes). The command comes from Bazzite, whose handbook names it for this. We read what it deletes, and did not run it on a Steam that was broken.
- After a crash of the system in the driver of the Wi-Fi, the network, Bluetooth, the sound or USB, the report spoke only of going back a version, of heat and of overclocking (RR-32). It now first says what gets around that driver, such as a network cable.

## The second round on a whole PC (E-819, VIRTUAL)

The same kind of virtual PC as in E-812, with the code of the second round over developer builds of 2026-12-24. Nine cases ran, and eight passed; three ran once more after the repairs, with TGOS's own look. Raw output: [vm/second-round](vm/second-round).

| What happens | File | Checks |
|---|---|---|
| A program crashes while the screen is locked, and the notice comes once the screen is open. A second one crashes behind a program in full screen and the person logs out, a third one and the PC restarts: the next login has the notice each time, once | [a-notice-that-nobody-saw](vm/second-round/a-notice-that-nobody-saw.txt), [again](vm/second-round/a-notice-that-nobody-saw-again.txt) | 28 of 28, twice |
| Ten crashes, as in E-812 | [a-program-that-crashes](vm/second-round/a-program-that-crashes.txt), [again](vm/second-round/a-program-that-crashes-again.txt) | 33 of 33, then 31 of 33: the two compare a name, see below |
| The person logs out and in again | [logged-out-and-in-again](vm/second-round/logged-out-and-in-again.txt) | 10 of 10 |
| The taskbar, the part that shows Steam and most games, and KWin crash, one after the other | [before the repair](vm/second-round/a-part-of-the-desktop-crashes-before-the-repair.txt), [after it](vm/second-round/a-part-of-the-desktop-crashes.txt) | 14 of 15, then 15 of 15 |
| Steam's log has other words, or none | [a-launcher-that-writes-its-log-in-another-way](vm/second-round/a-launcher-that-writes-its-log-in-another-way.txt) | 8 of 8 |
| What was there before still works: the messages about three games, a program in full screen, a game of another account, and a crash of the whole PC | [games](vm/second-round/what-a-player-is-told-when-a-game-closes.txt), [full screen](vm/second-round/a-notice-waits-for-a-full-screen-program.txt), [another account](vm/second-round/a-game-of-another-account.txt), [the PC](vm/second-round/a-crash-is-kept-and-told.txt) | 73 of 73 |

The ninth case found a fault of the second round: KWin crashed 45 seconds after the part that shows Steam, and the notice about that part came back beside the one about the desktop. A notice whose taskbar crashes was to be shown once more
if its minute on the screen wasn't over. Now it comes back only if the taskbar was gone within ten seconds, which is also when a notice counts as seen. Four smaller things were repaired with it:

- The next taskbar numbers its notices from 1 again. A click on another program's notice with our old number would have opened the dashboard.
- A notice that comes back waits until somebody can see it, like any other, and says when the crash was if that takes more than ten minutes. A simulated evening had shown one behind a game.
- "That was at 23:09. It hit an error at 23:09 and had to stop." is one sentence now, if it was today.
- KWin's report quoted "The Wayland connection broke" as KWin's own last words. A helper in the same unit writes that when KWin is gone.

The lab's case about ten crashes had a weakness, too: the screen of the lab PC locks itself after five minutes without a key, and since the second round a notice waits for that. So "no message came" could have been true of a locked screen alone. In the first run the saved
reports and the checks' own words show why each stayed silent. The case now presses a key before each wait, and asks whether the screen was open. It ran like that the second time, and nothing came that shouldn't.
Two of its checks failed then, because they looked for "Kate crashed": in TGOS's own look the editor is called Code Editor, and the message said "Code Editor crashed". The case knows both names now; it was not run once more for that.

A second review of the part that brings a notice back found four more faults after these runs, all in what happens around a crash of the taskbar. A click on a notice that had come
back could do nothing, its half hour had begun with the first one, a notice that came back late didn't say when it was, and time that the PC slept counted as time on the screen.
They are repaired and have tests with a clock of their own (UNIT); no virtual PC ran since.

## An attack on the notices (E-817, UNIT)

Somebody who had not written the notices searched the code of pull request 358 for more that they get wrong: 90 finds, of which 88 held (26 medium, 62 low). 61 are repaired, 13 had been repaired by then, 10 are repaired in part and 4 are left. The table below says what stays.
What a player would have met first:

- A notice that had waited behind a game and that nobody saw counted as told, and made the same program silent for days.
- A game that was added to Steam by hand never counted as ended, because Steam writes its number with a sign in that one line.
- The game was called by the launcher's name, or the launcher by the game's.
- A game crashed because Wine's server had crashed, or gamescope around it: no notice, or one about the game alone.
- `tgos why` asked whether the program runs now, not whether it ran on after the crash.
- Two processes of one program that crashed together, or the desktop and a game, brought two notices.

The search also planted 26 faults, one at a time, that no test noticed. `tests/test_why_limits.py` has a case for each.

What stays as it is:

| What | Why |
|---|---|
| A program in a sandbox (Flatpak, Steam's runtime) that crashes while it is closing is told as crashed. The notice says that nothing is wrong if you were just closing it | systemd writes no names of functions for it, and these are the sign |
| An emulator that is a package of the system and was started by a launcher is not told | It looks like one of the launcher's helpers |
| A crash of the search bar, of the file window that Flatpaks use, and of Bazaar's window while its background part runs on is not told | The same program also runs without a window, and only the command line would tell the two apart. TGOS doesn't read that |
| The graphics process of a program on Chrome's base has the program's own name. If it crashes and the person closes the program within 20 seconds, the notice says that the program crashed | Nothing in the record tells the two apart |
| If the sound service gives up after several crashes, nobody is told | It would need a notice of a new kind ([KI-453](../../docs/known-issues.md)) |
| If the memory is full and two programs crash within seconds, one notice may name both beside KDE's own message about one of them | Rare. The saved report has both |
| While the system's log is only in memory, an account without administrator's rights hears of no program's crash | It may not read that log. `tgos why` says so |
| While a game runs whose start Steam wrote down in a new way, or without its command, a stop of the graphics card is told only after the game | The watcher doesn't know that a game runs |
| Epic's launcher is closed before its game: the game counts as running until another one has ended or the next login | The launcher writes no end |
| A start more than 16 MiB back in a log of Epic's launcher, or a log with another name, is not found | A crash is still told by its own record |
| No build of the image looks whether a later base brings KDE's crash window back, which would be a second message | It is not in today's base |

