# Round 1: messages about crashes (E-820)

### CR-07 The general crash notice needs a safe starting point: without one, weeks of old crashes are news at the first login, or new ones are never told

high, common, shown by a run, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** The first login with the version that has the general notice (no mark, but weeks of records in the journal). Also: the watcher ends and is started again after 30 s; the clock was ahead for a while, so the mark lies in the future; the home folder is restored or moved, so the mark names a journal that is gone; the journal has dropped the place; the mark cannot be written on a full disk.
- **What happens:** Every PC that updates has old crash records in its journal and no mark, and journalctl then prints all of them. A cursor from another journal is accepted without an error and is placed by its time alone: old records come again, or nothing comes for as long as the mark lies in the future.
- **Smallest repair:** Follow only new records from the login on (`--follow --lines=0`, as graphics.NewLines does) and keep the names of told crashes (boot id, process number, COREDUMP_TIMESTAMP) in the session's runtime folder. If a cursor is kept, a cursor alone is not enough: read its record back, and begin from now unless that record has exactly this cursor.
- **Test:** UNIT with a stand-in journalctl: no mark and 300 old records, a mark one year ahead, a cursor of another journal, an unwritable folder. VM once: the update from 0.1.10 to 0.9 with old records in the journal, no notice at the first login.
- **Seen in:** The part is not built (no branch on origin has it), so this shows what a simple design would do. We ran the base's own journald and journalctl 262 (the base) in a separate mount namespace with 300 crash records. `--cursor-file` naming a missing or an empty file printed 300 records. `--after-cursor` with a cursor of another journal, dated one hour ago, printed 300 with exit 0. The same cursor dated one year ahead printed 0 with exit 0, and so did `--since` one year ahead. A damaged cursor gave 'Failed to seek to cursor: Invalid argument', exit 1. The journal is kept on disk: usr/lib/systemd/journald.conf.d/10-persistent.conf has Storage=persistent. Correction: the crash notice's pattern would not give a row of notices. src/tgos/dashboard/notice.py:472-480 and 554-559 show one notice, about the newest crash (a hardware fault goes first), and mark all as told. A pattern without any mark exists too: src/tgos/graphics.py:291 (`journalctl --follow --lines=0`).

### CR-02 Epic's launcher: at each login the last game's old end is told again as new, and its report is overwritten by a poorer one

high, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** Epic's launcher for Linux was opened at least twice, so its logs folder holds two or more EpicGamesLauncher_*.log files. The last game in them ended in a way that gets a notice, for example Fortnite closed after 9 seconds. Then log in and start nothing.
- **What happens:** When two or more logs of Epic's launcher exist, the watcher's first look takes every log but the oldest of the (at most three) newest ones as news. If the last end of a game in them deserves a notice (closed within a minute, a missing requirement, blocked by Epic's servers), it is told again at each login and its saved report loses the PC's checks; a normal end stays silent.
- **Smallest repair:** Remember the logs known before the loop (before = list(self.epic)) and set new = bool(before) and all(p.name > q.name for q in before). Tried in a copy: no old end was handed over, and the watcher's and Epic's tests gave the same result as without the change. As a second guard, check() should not replace or tell an end from before this start of the PC that already has a report.
- **Test:** UNIT: tests/test_why_game.py, two and three old Epic logs before the first look(): nothing is handed over and runs() is None. Then a new log appears: its end is handed over.
- **Seen in:** Ran dev's Watcher and check() on made-up homes. One old Epic log: 'old logs -> []'. Two or three: '[(Fortnite, 1.0 days, epic-Fortnite-...)]' at the first look. The check then ran twice: same id game-20261223T175402Z-fortnite, Details 19 lines, then 3 lines ('The PC was restarted after that, so there are no security checks from then.'), and tell() was called both times. An old start without an end in the newest log: runs() returned Fortnite from a day ago; with that log alone it returned None. Cause: src/tgos/whygame.py:1106-1109, self.epic is filled inside the same loop. The Heroic branch gave the same output. check() has no test for the age of an end, and no listed record names this.

### CR-05 The coming general crash notice needs a rule for a crashed part of a program that goes on (a browser's tab or graphics process, Steam's web helper)

high, now and then, read in the code, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** A tab of Firefox or Chrome, the graphics process of a browser or of Discord, Steam's steamwebhelper, a preview program of the file manager or plasmashell crashes. The main program goes on or starts the part again. The record has the helper's name ('Isolated Web Co') and the unit of the whole program.
- **What happens:** A crash record of a helper carries the helper's name and the whole program's unit. No rule on dev or on any pushed branch says how the general notice tells such a crash from the end of the program; today nothing is shown, because the notice is not built.
- **Smallest repair:** Also ask for COREDUMP_CMDLINE and COREDUMP_EXE, which the base's systemd-coredump writes: '--type=...' (Chromium, Electron, steamwebhelper) and '-contentproc' (Firefox) name a helper directly. For the rest, wait until COREDUMP_PID is gone and a few seconds more, and tell only if the unit has ended or has no main process left.
- **Test:** UNIT: records with the command lines of a Firefox tab, a Chromium GPU process and steamwebhelper give no notice, those of the main processes give one. VM: kill -SEGV first a helper, then the main process of Firefox and of a Chromium browser, and count the notices.
- **Seen in:** No code of the general notice on origin/dev or on any pushed branch (git diff --name-only of every remote branch against dev: only claude/project-thread-5bv21w touches whygame, gamelogs or problems, for Heroic). evidence/physical/journal-scan-2026-12-15.md, section on 2026-12-14: 'the browser's GPU process crashed (SIGTRAP); the browser started a new one and kept running' (PHYSICAL). Base: usr/lib/sysctl.d/50-coredump.conf has kernel.core_pipe_limit=16, with the comment that crashed processes are not reaped until the data is collected, so the claim that the process can still exist when the record arrives is right by the text; we did not run it. plasma-plasmashell.service has Restart=on-failure. The existing code for games does not have the fault for other programs: crash_of() returned Crash(signal=0) for an 'Isolated Web Co' record beside a game (own run). It does count a helper inside the game's own unit that crashes just before the end as the game's crash.

### CR-06 The general notice needs one owner for each crash record, or a game's crash is told twice, told against the game check's choice, or not told at all

high, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** (a) A native game crashes and both the game check and the general notice read the same record. (b) A native game crashes each time it is quit after hours, or a helper of it crashes. (c) Steam changes its log or dies with the game, so the game check never starts.
- **What happens:** Today only the game check exists. It stays silent on purpose after two minutes, for a helper, and when the game was started again. It never starts when Steam's log is unreadable, and it leaves no mark that the general notice could read.
- **Smallest repair:** Both sides write 'handled' marks (boot id, process number, COREDUMP_TIMESTAMP), also when they choose silence. The watcher has to write them too, because for 'started again' no check ever runs. The general notice must count its wait from the end of the game's start, not from the crash, or a helper that crashes in the middle of an evening is told during the game. The wait must cover 60 s (QUIET) plus 70 s (the driver's last word).
- **Test:** UNIT: a record in app-steam-app123-9.scope with a normal log, with every line changed, at the end of 2 h, of a helper at 10 min of 2 h, and with Play again at once: one, one, none, none, none. VM: Steam killed at the moment of the crash: one.
- **Seen in:** Copy of origin/dev, a scratch folder Crash at the end of a 90 s start: one notice. Crash at the end of 2 h with code 0: 'NOTICE [] | save True'. The only files left are the saved report in .local/state/tgos/problems, and nothing marks the crash record. Helper crash at 10 min of 2 h: 'NOTICE [] | save False'. Every line of Steam's log changed: 'sessions ([], [])', so no check starts. Crash and Play again at once: 'handed over []', because src/tgos/whygame.py:1138-1148 drops the start in the watcher and no check unit runs. The general notice does not exist yet: no branch has it. The Civilization VI record (6 min, signal 11, Steam code 0) shows one such crash, not one at each quit.

### CR-12 A launcher's log in a new form, or one that can't be read, gives silence, and `tgos why` explains an older game

high, rare, shown by a run, new since 0.1.10

- **State:** repaired in part in pull requests 358 and 380 (E-810, E-815 to E-819); the rest is left on purpose
- **When:** (a) Steam writes every line a little differently: milliseconds or a 'T' in the time, a word between the time and 'AppID', JSON lines. (b) The log cannot be opened (owned by root after a restored backup, or no ordinary file). (c) Steam writes to a new file and the old one stays where it was. A game then closes or crashes.
- **What happens:** No line is recognized, so no end is handed over, the graphics card is not listened to while the game runs, and nothing tells the player that the log was not understood. `tgos why` shows the last start in the old form, with its own name and date, or says that no game has closed yet.
- **Smallest repair:** Let the readers count lines that mention an app but match no pattern, and tell 'missing', 'unreadable' and 'unknown form' apart. For Steam use the scope app-steam-app<id>-<n>.scope as the second witness: if one ended and no line about it was understood, give the general explanation from the crash records and the kernel's log, and let `tgos why` say that Steam's log could not be read.
- **Test:** UNIT: the stand-in home with each line in four forms, an unreadable log, a file whose first half is in the old form, and a stand-in for the scopes. Then known lines again: the hint goes. VM: a real app-steam-app scope with a changed log.
- **Seen in:** Ran a scratch folder with dev's code. For milliseconds, a 'T', an extra word and JSON lines: 'handed over: [] runs while open: None', and `tgos why` answered 'Call of Duty closed after 14 seconds ... 2026-12-15' after Civilization VI had ended with code 139. The unchanged form gave ['289070'] and the right report. Only new lines, a folder in the log's place, or a link: exit code 1, 'There's no closed game in the logs of Steam and the Epic Games Launcher yet.' Code: src/tgos/gamelogs.py:142-186 (unknown line returns None, not counted), 231-245 (tail returns [] for any failure), 302-323. For Epic's launcher the end line did change between versions of December 2026 (comment at gamelogs.py:46-48).

### CR-01 The general crash notice needs a way to tell a crash while closing from a crash in use; systemd's record often holds it, but only when it is asked for with --all

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in part in pull requests 358 and 380 (E-810, E-815 to E-819); the rest is left on purpose
- **When:** The player closes a browser, a chat program, a launcher or an emulator. The window goes, and the program then dies with signal 11 or 6 in its clean-up code. systemd writes the same kind of record as for a real crash.
- **What happens:** A program that dies in its clean-up after main() leaves the same five fields as a crash in use, so a notice built on today's fields calls a normal close a crash. For games this is already softened: no notice after two minutes, one a day, and the words 'If you were just closing it, nothing's wrong' (whygame.py, branch `crashed`).
- **Smallest repair:** Ask for MESSAGE with --all, in a query of its own for one record and with a byte limit. If ANY thread's stack holds exit, __run_exit_handlers, _dl_fini or __cxa_finalize, save a report and show no notice. Without such a frame do not claim that it crashed in use: keep the sentence 'If you were just closing it, nothing's wrong' and the limit of one notice a day for each program. Correct D-385's sentence.
- **Test:** UNIT: a stand-in journalctl with four real MESSAGE texts (in use, exit frames in the crashed thread, exit frames in another thread, no stack), and a check that the command holds --all. VM: a small program with 60 threads and a fault in an atexit handler, closed by hand, beside one that crashes in use.
- **Seen in:** we fed real cores of a test program to the base's own systemd-coredump, in a private mount of the base. A fault in a destructor or an atexit handler gave a MESSAGE with '#2 ... __run_exit_handlers (libc.so.6 + 0x9695f)' and '#3 ... exit (libc.so.6 + 0x96a3e)'; a crash in use had neither. So D-385's rejected alternative 1 ('nobody can tell the two apart from outside') is too strong. Three limits of the proposed fix. (1) With 60 more threads MESSAGE was 19368 bytes, and the base's `journalctl --output=json` gave null for it ('NoneType 0'); with --all it gave the text, and the frames were in it (man journalctl: fields larger than 4096 bytes are null). (2) When another thread crashed while the main thread was in exit(), the crashed thread's stack had only start_thread and __clone3; the exit frames stood in the second thread's stack. (3) An abort() in clean-up code inside main() shows no exit frame at all. src/tgos/gamelogs.py:542 does not ask for MESSAGE.

### CR-04 A program that systemd ended because it closed too slowly is told as a crash

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** The player closes an app, logs out or shuts down, and one of its services needs more than 15 seconds to end (Steam while it saves to the cloud, a launcher, a chat program). KDE starts apps as user services named app-NAME@ID.service.
- **What happens:** At a logout (and with `systemctl --user stop`), a program in a service of the desktop that needs longer than 15 s to end, or 5 s if it was started at the login, gets SIGABRT and a crash record with signal 6. The general notice being built takes that for a crash: `tgos why` names it after the next login and it counts as an earlier crash of that day, while a notice comes only if the unit is stopped with the desktop still open, because the watcher ends with the session.
- **Smallest repair:** Corrections to the claim: closing an app's window stops no unit, Steam's games run in scopes that get SIGKILL, and so do programs in Flatpak's scopes. Add COREDUMP_CODE to CRASH_FIELDS and leave out a record with signal 6 and code 0 if systemd wrote "timed out. Aborting." or "Failed with result 'timeout'" for that unit; code 0 alone is not enough, because a program can send itself such a signal.
- **Test:** UNIT: a record with signal 6, code 0 and systemd's timeout line for its unit gives no notice, is not named by `tgos why` and is not counted; the same record with code -6 is told. VM: an autostarted program that ignores SIGTERM, log out, log in, run `tgos why`.
- **Seen in:** (1) The base's own systemd 262, run as `systemd --user` in a chroot. A service app-slow@1.service that ignores SIGTERM: DropInPaths=/usr/lib/systemd/user/service.d/10-timeout-abort.conf, TimeoutStopUSec=15s, then "State 'stop-sigterm' timed out. Aborting.", "Killing process 35 (python3) with signal SIGABRT", ExecMainStatus=6. A scope named like a Steam game, app-steam-app480-1.scope: "Stopping timed out. Killing.", SIGKILL, so no crash record. (2) Small C program: abort() has si_code -6, kill() and pidfd_send_signal() from another process have 0, but a program's own kill(getpid(), SIGABRT) also has 0. COREDUMP_CODE= is in the base's systemd-coredump. (3) Branch origin/claude/project-thread-8xclf8 (cb7ebf68), the general notice: a record with signal 6 and COREDUMP_CODE=0 for app-steam@autostart.service gives 1 notice '"Steam" crashed', and whyprogram.last() (`tgos why`) says the same. Only signal 3 is left out (src/tgos/whyprogram.py:189); COREDUMP_CODE is not in CRASH_FIELDS. (4) KIO starts apps with ExitType=cgroup (string in libKF6KIOGui.so.6.33.0), and the base's autostart generator writes TimeoutStopSec=5s and PartOf=graphical-session.target.

### CR-08 The planned general notice must not take a launcher's unit, or the clicked icon, for the program that crashed

medium, now and then, read in the code, about a part that is being built

- **State:** repaired in part in pull requests 358 and 380 (E-810, E-815 to E-819); the rest is left on purpose
- **When:** A game that was started from Lutris (part of the image), Bottles or Heroic's Flatpak crashes: it lies in the launcher's unit. Or Epic's launcher or Steam was opened with a game's desktop icon and crashes itself: its unit has the game's name.
- **What happens:** A program that a launcher started stays in the launcher's unit, and Epic's launcher or Steam opened with a game's icon runs in a unit with the game's name, so COREDUMP_USER_UNIT alone would name the wrong program. No general notice exists yet; today only tgos why reads the records, and there a crash of Epic's launcher itself is already left out, but any other helper that crashes in that unit in the last two minutes counts as the game's crash.
- **Smallest repair:** Name the crashed process: COREDUMP_COMM together with COREDUMP_EXE, and where EXE is an interpreter or Wine's loader use COMM. Use the unit's name only if the crashed process is the Exec= program of that desktop entry; otherwise say 'a program that Lutris had started', and never advise to reinstall a launcher.
- **Test:** VM: from Lutris and from a Flatpak launcher start a small native program that aborts, and note COREDUMP_USER_UNIT, _EXE and _COMM. Then UNIT with those records, with app-Fortnite@x.service holding the launcher, a helper and the game, and with a Python and a Wine program.
- **Seen in:** Ran crash_of (src/tgos/gamelogs.py:587-627) with made-up records in app-Fortnite@0a1b.service: comm epic-games-laun -> 0, WebKitWebProces -> 0, FortniteClient- -> 11, but xdg-open -> 11. Steam itself in app-Dota\x202@.service -> 0, and a native game in app-net.lutris.Lutris@.service while a Steam game ends -> 0. The guard is EPIC_ITSELF (gamelogs.py:543, 620); the Heroic branch names by the game's folder and not by the unit (its gamelogs.py:813-814). app-Fortnite@<id>.service holding launcher and game is PHYSICAL: evidence/why-game-quit/README.md:176. Not run: real crash records from Lutris or a Flatpak. Overdrawn: a Windows game's own crash under Proton usually leaves no systemd record (E-117), so this concerns mostly native programs and helpers; Lutris is part of the image, so a player cannot simply reinstall it. 'COREDUMP_EXE first' is also wrong in two cases: /usr/bin/lutris is a python3 script, and a Windows program's EXE would be Wine's loader (inferred, not seen).

### CR-09 A start that a wrong launch option stopped is told as 'a file is most likely missing or damaged'

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** A player pastes a launch option into Steam: a mistyped 'gamemoderrun %command%', a tool that is not installed, or gamescope with an option that this version does not have. The start ends within a second with code 127 or 1.
- **What happens:** A player's own launch option names a program that is not there (code 127) or one that refuses its options (code 1), and the game never runs. TGOS shows a notice that blames the game's files or a missing Proton, or only names the code; its steps are Verify integrity and another Proton version, and the launch options are named nowhere.
- **Smallest repair:** In SteamLog.feed set one yes/no mark if the command does not begin with Steam's own start program (reaper, steam-launch-wrapper) or has a foreign program between it and Proton; never keep the text. With code 126, 127 or an error within AT_START seconds, say first: 'This game has launch options in Steam. Remove them and try again: Properties > General > Launch Options.'
- **Test:** UNIT: steam_lines with 'gamemoderrun ' before the reaper and code 127, with 'gamescope --no-such -- ' and code 1, and without any option (then the text of today). VM or a real PC with Steam: note one real line of gameprocess_log.txt with a launch option first, because its form was not seen.
- **Seen in:** Ran dev's own explain() (59f3635f) with tests/test_why_game.py's log lines and four commands. 'gamemoderrun ... reaper ...' with code 127: cause error, notify True, "A file that it needs is most likely missing or damaged, or Proton isn't installed. Start it again. If that doesn't help, check the game's files in Steam." 'gamescope --no-such -- ...' with code 1: '"Hades" closed right away with an error (code 1)' with the same steps. Cause: src/tgos/gamelogs.py:155 looks only for '/proton' in the command; src/tgos/whygame.py:540-544 and 551-556 write the words. The two unmerged branches (project-thread-8xclf8 at cb7ebf68, 5bv21w at acefd9ea) give the same text. No existing record names it. Corrections: (1) the severity is a wrong piece of advice, no loss; (2) the lines most often pasted do work on TGOS: gamemoderun and game-performance are stand-ins in image/files/usr/bin, and gamescope, mangohud, switcherooctl and obs-gamecapture are in the base, so typing errors and other tools remain; (3) with %command% the player's words probably stand BEFORE Steam's 'reaper', not between it and Proton. (3) is an inference: public logs without options begin the command with '.../ubuntu12_32/reaper SteamLaunch', and no Linux log with an option was seen.

### CR-10 A program that was added to Steam by hand is told without its name, with advice that fits only a game

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** A player adds an emulator with a game's file, Battle.net, Heroic or a web page to Steam. It ends within a minute with an error or a crash. Or the shortcut only wakes a Lutris that is already open, and is gone after two seconds.
- **What happens:** If such a program ends within a minute with an error or a crash, the notice and the saved report call it 'A game that you added to Steam' and advise to install the game again, although shortcuts.vdf has the name beside the same number. A shortcut that only wakes an open launcher and is gone after two seconds without an error leaves a saved report each time, without a notice.
- **Smallest repair:** In identify(), look the number up in shortcuts.vdf with the reader that exists (try the 32-bit number, and the upper half of a 64-bit one), and put the name in quotation marks; use it in called() too. For by_hand() write 'open the program without Steam and see whether it says something' in place of 'install the game again', and save nothing for a start under 10 s with code 0 whose command is a known launcher, as the Heroic branch does for Heroic.
- **Test:** UNIT: a made-up shortcuts.vdf with an appid; starts with code 1, with signal 11, and of 2 s with code 0 of 'flatpak run net.lutris.Lutris lutris:rungameid/3'. Real Steam once: which number gameprocess_log.txt writes for a shortcut.
- **Seen in:** Ran copies of dev 59f3635f in a scratch folder Shortcut 3123456789, 20 s, code 1, with a shortcuts.vdf in place that names it 'Metroid Prime (Dolphin)': title 'A game that you added to Steam closed after 20 seconds with an error (code 1)', then 'If it keeps happening, install the game again.' TGOS's own reader (launchers.parse_binary_vdf) returned the number and the name from that file: {'appid': 3123456789, 'AppName': 'Metroid Prime (Dolphin)'}. `tgos why metroid` would not find the start either: whygame.called() gave False. Start of 2 s, code 0, 'flatpak run net.lutris.Lutris lutris:rungameid/3': whygame.check() saved 'A game that you added to Steam closed after 2 seconds without saying why', told []. So a report is saved, but no notice is shown. Code: src/tgos/whygame.py:410-416, 564, 859. Corrections: Heroic is handled for 0.9 on origin/claude/project-thread-5bv21w (whygame.py:1296 'That was Heroic, not a game'). The loss of saved games was not shown by anybody. That Steam's log uses the 32-bit number for a shortcut is assumed in the code (whygame.py:411) and was not seen in a log. v0.1.10 has no whygame.py (git ls-tree).

### CR-11 The advice to check or reinstall a game's files does not say that this can undo mods

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A player with mods (Skyrim, Cyberpunk 2077, Fallout) has a game that crashes, mostly because of a mod or after an update of the game. He follows the notice.
- **What happens:** After a crash, an error or a failed start TGOS advises 'check the game's files in Steam', or 'install the game again' for a game added by hand or from Epic's launcher. It never says that this puts changed files back, nor that a mod may be the cause.
- **Smallest repair:** Add one sentence to again() and to the help page's row 'crashed': 'If you use mods, switch them off first: they are often the reason, and this check can undo them.' The words 'install the game again' need it more, because that removes the whole folder.
- **Test:** UNIT: each text of again() and each summary with 'check the game's files' or 'install the game again' has the word mods in the same report.
- **Seen in:** Ran whygame.check with a Steam log that ends with code 1. The notice says 'If it keeps happening, check the game's files in Steam', and the report 'open the game's Properties > Installed Files and pick Verify integrity.' The texts are in src/tgos/whygame.py:415-423. A search for the words mod and mods in src/tgos, docs/when-something-goes-wrong.md and the known records finds nothing about game mods. The branch for Heroic says 'Verify and Repair' in the same way (its whygame.py:424-425). Overdrawn in the claim: only the game's own files that a mod replaced are put back, added files stay, mods can be installed again, and the advice is worded for a game that keeps crashing. That Steam restores only changed files is known behavior and was not tried here.

### CR-15 The desktop's X11 server crashes and takes the game with it; TGOS does not use that record and blames the game's files, or says nothing

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** Xwayland aborts while a game runs, as on the development PC on 2026-12-14 (KI-82), or KWin crashes and takes its X server with it. Steam and the game end in the same second. Steam's log has exit code 1 for the game.
- **What happens:** Xwayland aborts and every program that draws through it ends. With code 1 in Steam's log TGOS says 'closed after 40 minutes with an error (code 1)' and 'check the game's files in Steam' (a notice only in the first minute or two); for Epic's launcher, the only case seen on a real PC, it shows nothing and `tgos why` says 'looks like a normal end'.
- **Smallest repair:** Let crash_of() also return a crash of Xwayland, kwin_wayland or gamescope in the last few seconds before the end, and let explain() use it before the error code: 'a part of the desktop crashed and closed the game with it; start it again', without the advice about files. Also look for it when Steam's log has no end for the game.
- **Test:** UNIT: that record one second before the end with Steam code 1, with Epic's launcher, and with a Steam log that has no end. VM: kill -ABRT Xwayland while the stand-in game runs, and count KWin's and TGOS's messages.
- **Seen in:** Own run on a copy of dev with a record COREDUMP_COMM=Xwayland, unit plasma-kwin_wayland.service, one second before the end. Steam, 2400 s, code 1: cause=error save=True notify=False, 'check the game's files in Steam'; 40 s: notify=True; the same with the kernel lines of KI-82. Fortnite: 'It left no error and no crash report, so it looks like a normal end...'. The record is dropped at src/tgos/gamelogs.py:620-621. Corrections: (1) the code 1 in the evidence is Steam's own, not the game's (journal-scan-2026-12-15.md: 'Steam ended with exit code 1'). If Steam dies too and writes no end, nothing is handed over, and `tgos why` says '... is still running. If it isn't, Steam closed before the game did.' (2) If the driver restarted the whole card, it is handled: cause=graphics, notify=True (own run; KI-335). (3) KI-431 (l) accepts that a crash of Steam or of the desktop is not told as such, but does not name the wrong advice. The base's kwin.notifyrc has the pop-up 'Xwayland has crashed'.

### CR-16 The player ends a frozen native program with KDE's Terminate button, and TGOS says that it crashed and 'gave up by itself'

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A program or a native game stops answering. The player clicks its X, and KDE asks '... is not responding. Do you want to terminate this application?'. He presses Terminate.
- **What happens:** KWin's helper sends SIGABRT, so systemd records a crash with signal 6. For a native Steam game in its first two minutes TGOS shows 'crashed after ...', later it only saves such a report; the planned general notice would say it of every frozen program.
- **Smallest repair:** Add COREDUMP_CODE to CRASH_FIELDS and treat signal 6 with code 0 as ended from outside, with no notice. This also covers the base's user/service.d/10-timeout-abort.conf, by which systemd aborts services that do not stop in time. Use KWin's file only as an extra: by its source it is not written when the program's path does not exist outside its sandbox, as in a Flatpak.
- **Test:** UNIT: such a record with code 0 (silent) and with code -6 (told). VM: SIGSTOP a small native window program, close it, press Terminate, read COREDUMP_CODE and look for a notice.
- **Seen in:** a scratch folder and c16b.py, record with signal 6 and COREDUMP_CODE=0. 100 s: notice '"Native Game" crashed after 100 seconds', detail '(signal 6: the program gave up by itself)'. 600 s: no notice, saved report 'crashed after 10 minutes'. Code 137 without a record: 'stopped', silent. The base's kwin_killer_helper calls kill(pid,6) at f299, waits 16 times 250 ms, then kill(pid,9) at f2f9, as in KWin 6.8.4's killer.cpp. systemd 262's coredump-context.c:257-259 writes COREDUMP_CODE also when it is 0. A small C program showed si_code -6 for abort() and 0 for kill() by another process. No code of TGOS reads COREDUMP_CODE. The button itself was not pressed on a desktop.

### CR-17 Reports about five or more other programs that crash often push the reports about games out

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** Reports about any program are saved in the same folder as those about games, and some helpers, background services or a developer's test programs crash often for some days.
- **What happens:** If the general notice saves into the player's folder as it is today, five programs with ten reports each remove every older game report. One program that crashes again and again removes none, but it takes ten of the 50 places and a third of the 30 that the page shows.
- **Smallest repair:** Give reports about other programs a kind of their own, and let save() count its limits for each kind (for example 15 in all, 3 for one program). Keep one report with a count for each program and day.
- **Test:** UNIT: one game report, then 60 program reports of seven names: the game's report must stay. A stand-in journal with 500 crashes of one program: one notice, one report with a count.
- **Seen in:** Run with dev's problems.save(): six reports of one game, then other names with 10 reports each. 'after 4 programs x10: game reports left 6 of 46', 'after 5 programs x10: game reports left 0 of 50'. One program alone cannot do it: 60 reports of one name left all 6 game reports, because KEEP_OF_ONE holds (src/tgos/problems.py:41-42, 285-292). The limit of 50 counts all kinds of the folder together. The brake on repeats is only in the game watcher (src/tgos/whygame.py:54, 1138-1152).

### CR-18 Checks that wait behind a full screen are one process each, and all speak at the same moment

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A game, Big Picture or a full-screen launcher fills the screen, or 'Do Not Disturb' is on. Behind it several programs crash, or one that systemd restarts crashes in a loop. Then the player goes back to the desktop.
- **What happens:** Each game that ended with something to tell keeps its own process for up to six hours while a program fills the screen or 'Do Not Disturb' is on, and all their notices are sent within a second when the screen is free. Several crashes of the same game are joined to one notice already, but each still holds its own process until then.
- **Smallest repair:** Before the general notice is added: one waiting process for all crash notices, with a list per program (count and last time), an upper limit and one combined notice. The smallest step for today: ask still() during the wait too, so that an older check of the same game ends at once.
- **Test:** UNIT: 100 made-up records of three programs with a stand-in desktop that says Inhibited: one process, three entries, one notice. VM: a user service with Restart=always that aborts while a window fills the screen; read the memory of all TGOS processes.
- **Seen in:** Ran the real check() and notice.show() with a stand-in desktop that says Inhibited. Six games: 6 processes waiting, then 'notices after the screen is free: 6', all at 17:56:39. One game with six crashes: 6 processes waiting, then 1 notice, because still() at notice.py:294 and whygame.py:1276 drops the older starts. Memory through the real command line: 38 MB RSS and 21 MB private each, without the real gi libraries, so a real PC takes more. Code: notice.py:52-53, 260-270; tgos-game-check@.service has RuntimeMaxSec=420min and MemoryMax=512M for each and no common limit. Corrections: today only games of Steam and Epic's launcher are told, so a handful is realistic; thirty is a matter for the general notice (about 0.6 to 1 GB). Plasma shows three to four notices at once and keeps the others waiting (evidence/error-messages/README.md, E-762).

### CR-22 A start without an end in the log counts as running until another game has ended or the next login

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in part in pull requests 358 and 380 (E-810, E-815 to E-819); the rest is left on purpose
- **When:** (a) Steam's line 'Remove N from running list' changes. (b) Steam or Epic's launcher dies or is closed while the game runs. The game then ends. Hours later the graphics card stops for another reason, or Steam is started anew.
- **What happens:** If the launcher quits or dies before its game, or Steam's line 'Remove N from running list' changes, the watcher keeps that game as running for hours and goes on listening to the kernel's log. The end is never explained, and a later message about the graphics card can say 'while X was running' about a game that closed long ago.
- **Smallest repair:** End a Steam start also when all its listed processes have their 'no longer tracking' line and none came for some seconds, and when Steam starts anew. Before a message says 'while X was running', and before the general notice waits for a game, ask a second witness: the game's scope, or for Epic's launcher its unit.
- **Test:** UNIT: lines without 'Remove'; a log cut after the start and followed by a new start of Steam; an Epic log with a start and no end, then a card stop two hours later. Expect an end in the first two and no game's name in the third.
- **Seen in:** Ran a scratch folder with starts 3 hours old. Changed 'Remove' line although all processes had their exit lines (code 139): 'handed over: [] | runs says: 289070'. Log cut after the start, then a 'Client version' line: the same. Epic log with a start and no end: 'runs says: Fortnite'. In each case the card's listener was asked for lines. check graphics-now-... then said: 'That was at 17:54, while "Civilization VI" was running'. Code: whygame.py:1131-1137 has no time limit and no second witness; gamelogs.py:168-186 ends a start only at 'Remove'. Not in the claim: `tgos why` does add 'If it isn't, Steam closed before the game did', and the message names the game only when the card did not come back, every picture was lost, or the driver named the game. That a launcher which quits writes no end is a recorded limit (evidence/why-game-quit/README.md:34 and 217).

### CR-32 The graphics card had no room left; the report tells the player to check the game's files

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** A game, a browser and other programs fill the memory of an AMD card. The driver refuses work: '[drm] *ERROR* Not enough memory for command submission!' and 'Failed to pin framebuffer: -ENOMEM'. The game ends a second later with an error, as Fortnite did on 2026-12-14 (PHYSICAL, KI-82).
- **What happens:** amdgpu refuses work with 'Not enough memory for command submission!' or 'Failed to pin framebuffer: -ENOMEM', and a game ends with an error or a crash seconds later. TGOS fetches these lines, has no rule for them, drops them, and gives the general advice.
- **Smallest repair:** Add a meaning of its own for the two lines (not a stop of the card) and use it as a likely reason only if the game ended with an error or a crash within a few seconds: 'The graphics card's memory was most likely full. Close programs that draw a lot, like a browser, or turn down the texture quality.' Keep 'most likely', because of KI-248.
- **Test:** UNIT: tests/test_graphics.py's stand-in journal with these lines 1 s before an end with code 1 and with a crash: the new reason. The same lines with no end for an hour, or before a normal end: no claim.
- **Seen in:** Ran a scratch folder with the kernel's lines 1 to 3 s before the end. Exit code 1: 'rows fetched: 3 | stops: []', '"Some Game" closed after 100 seconds with an error (code 1) | Start it again. If it keeps happening, check the game's files in Steam. If you closed it yourself, nothing's wrong.' Code 139: the same advice. Code 0: nothing. notify was False in all, so this is the report, not a notice (a notice comes only for an error in the first minute, or two with an anti-cheat). Both texts are in the base's amdgpu.ko ('[drm] *ERROR* Not enough memory for command submission!', 'Failed to pin framebuffer: %pe'). src/tgos/graphics.py:57-92 has no rule for them. Corrections: on 2026-12-14 the exit code 1 was Steam's, Fortnite's log only stopped (evidence/physical/ki-82-screen-failure-2026-12-14.md). The refusal can also come from a lock on a full card while memory has room (KI-248), and since 0.1.9 the desktop's share is protected (D-206).

### CR-35 The coming general crash notice must know when a program ended because the memory was full: no crash record, or one of a program that only failed beside it

medium, now and then, read in the code, about a part that is being built

- **When:** Memory runs out, or tgos-game-memory has given an app a limit while a game runs, and the kernel kills a process of a browser or a chat program. systemd ends the rest of that app, and a part of it can crash meanwhile. Other programs abort because they get no memory.
- **What happens:** A process that the kernel kills for lack of memory leaves no crash record, and KDE's own notice 'Memory Shortage Avoided' speaks for its unit. Another program, or a part of the same app, that aborts at that moment leaves an ordinary record, so a notice built on records alone would add a second, contradicting message.
- **Smallest repair:** Before a crash is told, look for the kernel's 'Killed process' lines of the last minute with the reader that just_before() already uses. If the kernel killed a process of the same unit, say nothing and leave it to KDE; if it killed another program's, name the full memory as the likely cause.
- **Test:** UNIT: a crash record 5 s after a kernel line about the same unit: silent; about another unit: the full memory is named. VM with 4 GB: fill the memory while a program that aborts on SIGTERM runs, and count KDE's and TGOS's messages.
- **Seen in:** src/tgos/whygame.py:908 and just_before(): the kernel's memory lines are read only for the end of a game. The base has usr/lib64/qt6/plugins/kf6/kded/oom_notifier.so with the strings 'oom-kill', 'Memory Shortage Avoided' and 'has been terminated by the Linux kernel because the system is low on memory'; its notifyrc has Urgency=Critical. D-282 keeps systemd's default for every app but Steam and its games, so that KDE's notice comes, and docs/when-something-goes-wrong.md:92-95 explains it. So today there is one message for each event and no fault; the case concerns only the part that is being built. That a part of an app crashes while systemd ends the rest was not run.

### CR-36 The program's name in a crash record is escaped, cut to 15 bytes, or that of a wrapper

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** A program with a name that is not plain Latin crashes ('Герой Меча.exe', 'Космические рейнджеры.exe'), or one with more than 15 bytes, or one run by an interpreter or loader (python3, java, electron, wine64-preloader).
- **What happens:** On the Heroic branch a recorded crash of a Windows game whose file name has a letter outside ASCII is told as 'no crash report'; native games there and all Steam games are found. The general notice would show '\320\223...', a cut name or 'python3', unless it is designed for this.
- **Smallest repair:** Undo the octal escapes of COREDUMP_COMM to bytes before lies_in compares them, and use the same function for the shown name. Take the name from the desktop entry or Flatpak id, then from the file name of COREDUMP_EXE unless it is a known wrapper, then from COREDUMP_COMM.
- **Test:** UNIT: the escaped values above through lies_in with a folder that holds the file, and through the name function; COREDUMP_EXE as a list of numbers. VM once: a real crash of a program with such a name.
- **Seen in:** The base's own libsystemd-shared 262.2, pid_get_comm (comm.py): 'Герой Меча.exe' -> '\320\223\320\265...\320\234\320\265'; 'Pokémon.exe' -> 'Pok\303\251mon.exe'. Heroic branch (c36.py): Latin name 'signal 11 | crashed after 100 seconds'. Escaped name with Wine's loader as the program: 'signal 0 | ... There's no crash report, so it looks like a normal end'. Escaped name with COREDUMP_EXE in the game's folder: found (lies_in, gamelogs.py:440). Steam game with the escaped name: found by process number and unit (c36s.py). COREDUMP_COMM is always plain ASCII, so it never comes as a list of numbers; COREDUMP_EXE can.

### CR-37 Programs that crash in a terminal or a container would bring notices, with the terminal's or the container's name

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** Somebody writes programs: tests that crash on purpose, a debugger, Ctrl+\ in a terminal (signal 3 makes a record too), programs in a Distrobox or in podman.
- **What happens:** Named by its unit, a test program that crashes in a terminal becomes 'Konsole crashed' while the terminal is still open, and each test run brings a notice. A rule that leaves out every record with COREDUMP_CONTAINER_CMDLINE would also silence every Flatpak program, for example a browser or Discord.
- **Smallest repair:** Take the name from COREDUMP_COMM or COREDUMP_EXE. Give no notice where the unit is a terminal's or an editor's and the crashed program is not that program itself, or where the unit is podman's (libpod-...). Do not decide by COREDUMP_CONTAINER_CMDLINE. Leave out signal 3 only: 24 and 25 end a program that nobody closed.
- **Test:** VM: a small program that aborts, in Konsole, in a Distrobox and in a Flatpak. Keep the three records as fixtures: no notice for the first two, one for the Flatpak. UNIT: records with signal 3 and with a terminal's unit.
- **Seen in:** The general notice is not built. Run: crash_of() on dev takes signals 3, 24, 25 and 31 for a crash ('Crash(signal=3, ...)', then '"G" crashed after 40 seconds', with a notice); src/tgos/gamelogs.py:620 asks only `if not sig`. Read: Konsole has `Delegate`, `main.scope` and `tab(%1).scope` (usr/lib64/libkonsoleprivate.so.26.12.0), so a tab most likely lies inside Konsole's own unit and COREDUMP_USER_UNIT names Konsole (inferred, no record from a real Konsole seen). The proposed rule is wrong in one point. We ran the base's systemd-coredump 262 on a program with a root folder and a mount namespace of its own, as bwrap makes them, and it wrote COREDUMP_CONTAINER_CMDLINE. A program in the system's root got no such field. systemd's source agrees (coredump-context.c:159-185, v262). So Flatpak programs and Steam's games in their runtime have the field too.

### CR-38 The planned general notice needs a rule for background services that systemd starts again by itself

medium, now and then, read in the code, about a part that is being built

- **When:** wireplumber, pipewire, kded6 or a portal crashes at its start, for example because of a broken settings file. systemd starts it again after 0.1 s, up to five times in ten seconds, and gives up.
- **What happens:** wireplumber, pipewire, pipewire-pulse, kded6 and plasmashell are started again after a crash, so 'once per crash' would give several notices with names a player does not know, or one for a crash that nobody noticed. If systemd gives up on a sound service, nothing in TGOS says that the sound is gone.
- **Smallest repair:** For units in session.slice or with a restart rule, look some seconds later: active again means a report without a notice; failed means one notice that names the effect ('Sound has stopped working. Log out and in again.'). Put an upper limit on that wait and count further crashes of the same unit in one entry, for loops that systemd never ends.
- **Test:** VM: a drop-in that makes wireplumber abort at its start: one notice about the sound. One that aborts three seconds after each start: one entry with a count, not a notice per crash. A single kill -SEGV of wireplumber: no notice.
- **Seen in:** Base 45.20261221: wireplumber.service:15, pipewire.service:27, plasma-kded6.service:12 and pipewire-pulse.service have Restart=on-failure and Slice=session.slice; user.conf:35-37 has the defaults 100ms, 10s and 5; plasma-plasmashell.service has StartLimitIntervalSec=60s and StartLimitBurst=3. The only brake in TGOS counts short starts of games (whygame.py:1150-1152). Corrections: portals are not in this group, because plasma-xdg-desktop-portal-kde.service:11 has Restart=no and xdg-desktop-portal.service and the GTK one have no Restart=. A damaged settings file would more likely make the program end with an error, which leaves no crash record. A service that crashes later than about two seconds after each start never reaches five starts in ten seconds and goes on without an end. Not run: systemd as a user's manager does not start in this container.

### CR-40 A tool around the game (gamescope, a helper) crashes, and the report says that the game crashed, without naming the program

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A game runs with 'gamescope -- %command%' as its launch option, or with Steam's overlay beside it. gamescope or gameoverlayui crashes; both lie in the game's unit app-steam-app<id>-<n>.scope.
- **What happens:** Every crash record from the game's unit in the last two minutes counts as the game's crash, also with exit code 0. The player is told to check the game's files, and nothing in the report says which program had crashed.
- **Smallest repair:** Keep COREDUMP_COMM (and COREDUMP_EXE) in Crash, and name the program under Details. If it is gamescope, say so and advise to try without that launch option; if it is a known helper (gameoverlayui, a crash reporter) and the game's code is 0, do not call it the game's crash.
- **Test:** UNIT: the journal stand-in of tests/test_why_game.py with COREDUMP_COMM gamescope-wl and gameoverlayui in the game's unit, codes 0 and 1, after 90 s and after an hour. Real Steam: which unit gameoverlayui runs in.
- **Seen in:** Ran dev 59f3635f: a crash record of 'gamescope-wl', signal 11, in app-steam-app289070-5000.scope half a second before the end, code 0, gives '"Sid Meier's Civilization VI" crashed after 100 seconds', 'If it keeps crashing, check the game's files in Steam.', notify True; 'gamescope' stands nowhere in the report. The same for 'gameoverlayui' after 90 s, and after an hour as a report without a notice. Code: src/tgos/gamelogs.py:620 takes any program of the unit except Epic's launcher; class Crash keeps no name. The name is right: the base's /usr/bin/gamescope holds the string 'gamescope-wl'. It gets louder in 0.9: on origin/claude/project-thread-8xclf8 (cb7ebf68) the same record after 60 minutes gives notify True. Not shown: that gameoverlayui lies in the game's unit on a real PC, and how often either crashes. Known records speak only of a helper that crashes earlier than two minutes before the end. Not in v0.1.10.

### CR-41 The branch for Heroic's games skips the three stores that Heroic 3.0 adds

medium, now and then, shown by a run, about a part that is being built

- **When:** Heroic's next version adds stores. Its main branch has the kinds itchio, steam and humble-bundle beside legendary, gog, nile, zoom and sideload (version 2.22.4 has those five).
- **What happens:** For a game of Heroic's kinds steam, itchio or humble-bundle the watcher skips the log folder, so nothing is noticed and `tgos why` knows no start. Heroic 2.22.4 has only the five kinds that the branch knows, so this begins with Heroic 3.0.
- **Smallest repair:** Let HEROIC_GAME take any kind of small letters, digits and hyphens after the last underscore, and let HEROIC_FIRST take the same. A kind that is not in HEROIC_STORES gets no store: no entry of the game list by its id, everything else as usual.
- **Test:** UNIT: tests/test_why_heroic.py, heroic.ran(runner=r) for r in humble-bundle, itchio, steam and an invented kind: one start with an end, a title, and no entry of the game list.
- **Seen in:** Ran the branch origin/claude/project-thread-5bv21w: folders g1_steam, g1_humble-bundle and g1_itchio gave '[] starts: []', the five old kinds gave a start each. HEROIC_GAME (gamelogs.py:350) lists the kinds. HEROIC_FIRST (:356) also refuses 'humble-bundle' because of the hyphen (printed False; itchio and steam True). Heroic's src/common/types.ts has the three new kinds in the tag v3.0.0-beta.3 and on main, not in v2.22.4. Partly foreseen: evidence/why-game-quit/other-launchers.md, step 4, says to read Heroic 3.0 again when it is final. It says that the log has the same place and form there, and does not mention the new stores.

### CR-48 The message about a crashed game is lost if the player logs out while it waits

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** A game crashes. The message is held back because another program fills the screen or 'Do Not Disturb' is on. The player logs out or switches the PC off, or an update restarts it.
- **What happens:** The check that waits for a free screen is ended with the desktop session. The report stays on the page Problems, but the next login asks only about the graphics card and a crash of the whole PC, so the notice about the game never comes.
- **Smallest repair:** Note a report that should be told in a small file before the wait and remove it in on_sent; at the login show what is left and younger than about a day as one notice with its time. Or correct D-386 rule 2 and add the limit to KI-431.
- **Test:** UNIT: check() with a screen that stays full, SIGTERM, then the login step: the notice comes once and not again at the login after. VM: a stand-in game crashes behind a full-screen window, log out and in.
- **Seen in:** Ran check() with a stand-in desktop that stays Inhibited: 'still waiting behind the full screen: True', SIGTERM, 'ended by -15', one saved report, no notice shown. Then watch() as at a login: 'the login hands over: [graphics-login-...]' and 'No stop of the graphics card that wasn't told', told []. Code: PartOf=graphical-session.target in tgos-game-check@.service; whygame.py:1207-1211, 1275-1276. D-386 rule 2 says 'Until then the next login tries again' (docs/decisions.md:8159); notices about an update do come again (_kept in notice.py:395), those about games do not. KI-431 does not name it. Not checked: that an update restarts the PC by itself; a logout or switching off is enough.

### CR-51 systemd's crash records hold command lines and environments with sign-in tokens; the general notice must not save or show them

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** A program that got a token on its command line or in its environment crashes. Minecraft launchers give the sign-in token as --accessToken. A design that shows or saves the command line copies it into the report, which the dashboard offers to copy for a forum.
- **What happens:** Today TGOS asks for five harmless fields, and nothing leaks. If the new part reads the command line or the environment to name a program, a token could get into a report that a player posts in a forum.
- **Smallest repair:** Write it into the design's decision record: ask only for named fields, never for COREDUMP_ENVIRON, COREDUMP_OPEN_FDS or COREDUMP_PROC_*. If COREDUMP_CMDLINE is needed, match it in memory against a fixed list and drop it. Of COREDUMP_EXE show only the file's name.
- **Test:** UNIT: a stand-in record with a mark in every free-text field; the mark is in none of the saved JSON, the text file, the notice, the program's output and `tgos why --json`. Also check that the journalctl command names none of the forbidden fields.
- **Seen in:** Ran the base's own systemd-coredump on a real core, with a stand-in process started with ACCESS_TOKEN=secret123 and '--accessToken eyJtest'. In the record both COREDUMP_ENVIRON and COREDUMP_CMDLINE held them (output: keys with secrets: ['COREDUMP_CMDLINE', 'COREDUMP_ENVIRON']). Today's list is src/tgos/gamelogs.py:542 (PID, SIGNAL, USER_UNIT, COMM, TIMESTAMP), limited by --output-fields. gamelogs.quoted() removes only home folders, not tokens. The tests hold secrets in Epic's log lines and in the stand-in journal's MESSAGE (tests/test_why_game.py, journal()), but not in COREDUMP_CMDLINE or COREDUMP_ENVIRON.

### CR-54 Epic's launcher gives its log a new name or folder: TGOS stays silent, also with the fallback as built so far

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in part in pull requests 358 and 380 (E-810, E-815 to E-819); the rest is left on purpose
- **When:** The launcher updates itself and writes EpicGamesLauncher.log or launcher-DATE.log, uses a new folder after com.epicgames.eglv2, writes its times with +00:00 in place of Z, or says 'Launching game process'.
- **What happens:** On dev, any change of the file's name, the form of the time or the words for the start ends the explanations for Epic's games without a sign, also a block by Epic's servers. The branch for 0.9 covers the words and names a new form of the time, but not a new file name or folder.
- **Smallest repair:** In unread(), also count it as a new form if a regular file in the launcher's logs folder, or FortniteGame.log, is clearly newer than the newest log that TGOS knows. Then judge Fortnite by its own log without the launcher's start line.
- **Test:** UNIT: the stand-in log under EpicGamesLauncher.log and under launcher-DATE.log beside an older known one: W.UNREAD is shown; nothing on a home without that folder, or with only known logs.
- **Seen in:** Run on origin/dev with the stand-in log. As today: the watcher tells 1 end and `tgos why` says 'Fortnite: Epic's servers are blocking online play'. With EpicGamesLauncher.log, launcher-2026-12-16.log, +00:00 for Z, or 'Launching game process': 0 told, and `tgos why` says 'There's no closed game in the logs ... yet', or explains an older start if an older log is there. src/tgos/gamelogs.py:46-54. On the fallback being built (branch project-thread-8xclf8, cb7ebf68) the other words are read by the category mark, and +00:00 is named: 'named as unread: True'. A new file name is still silent there: 'EpicGamesLauncher.log ... named as unread: False starts read: 0', because epic_logs() takes only names that fit EPIC_LOG (gamelogs.py:60 there) and unread() looks only at those. A new folder is the same by reading.

### CR-58 More than 2 MiB in the log of Epic's launcher between a game's start and end: the end is not explained, and tgos why says that no game was closed

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A long session with Epic's launcher open, for example with a download beside the game, so that more than 2 MiB of log lie between the line of the game's start and that of its end. Or a login with a running game whose start line is more than 256 KiB back.
- **What happens:** The watcher sees the end and starts the check, but the check reads only the last 2 MiB of the log, does not find the start and ends with code 1, without a report or a notice. tgos why by hand then says that there is no closed game in the logs, which is false.
- **Smallest repair:** If the start is not in the last 2 MiB, read the log backward in steps of 2 MiB up to a larger limit, keeping only lines about starts, ends and readiness. If it is still not found, save a plain report with the time from the unit's name.
- **Test:** UNIT: an Epic log with 2.1 and 20 MiB of other lines between start and end: check() returns 0 and saves a report, within the memory limit, and tgos why names the game. Real PC: note the size of the launcher's logs after an evening with a download.
- **Seen in:** Ran Watcher and check() on made-up logs: with 1.9 MiB between start and end 'check exit 0; reports 1'; with 2.1 MiB and with 20 MiB 'the launcher's log has no such start of a game', 'check exit 1; reports 0', although the watcher had handed over epic-Fortnite-1797397424. By hand with 2.1 MiB: 'There's no closed game in the logs of Steam and the Epic Games Launcher yet.' A watcher that starts while the start line lies 300 KiB back hands over nothing (200 KiB: it does); that needs a restart of the watcher during a game, since no game runs at a login. Code: gamelogs.py:38, 243-256; whygame.py:50, 1011-1015, 1238-1242. How fast a real log grows is not on record; the launcher's readiness lines are DEBUG lines, so its log is detailed. D-256 states the 2 MiB limit, not this effect.

### CR-86 The watcher judges Epic's logs by their names: with two or more logs an old failed start is told again at each login, and three logs dated ahead make it deaf

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** The PC's clock was ahead (empty battery, wrong year) while Epic's launcher was started three times. Then the clock was corrected, and the three logs stay in the folder.
- **What happens:** With two or more logs of Epic's launcher, each login hands over the last ended start in the newer ones as news, so a days-old failure gets its notice again. If three logs carry a date ahead of now (the claimed case, rare), no new start of an Epic game is noticed until those logs are gone.
- **Smallest repair:** Set `new` only for logs that appear after the watcher's first look, for example with a flag that is set at the end of the first look(). Choose the logs to follow by the time of their last writing, as read_logs() does.
- **Test:** UNIT: three logs of past days, a new Watcher, look() twice with SETTLE over: nothing is handed over. Three logs named in the future and a new one with today's name: its game's end is handed over. VM: log in twice after a failed start in the second launcher log.
- **Seen in:** a scratch folder Three logs named 200 days ahead: 'of 4 new starts handed over: []', while read_logs has them; with one or two such logs all four are handed over. evidence/why-game-quit/README.md:223 says that the notice is not affected by such a clock; with three logs it is. FOUND IN THE SAME LINES, AND NOT RARE (c86d.py, right clock, three logs of 4, 3 and 2 days ago): at login 1 and again at login 2 the notice 'Fortnite closed after 10 seconds: its anti-cheat needs Secure Boot' for the start of two days ago; with one log none. Cause: in Watcher.look `new = bool(self.epic) and all(...)` is true for the second and third log already at the first look. Heroic branch: the same.

### CR-13 If Steam writes the exit code in another form, a game that ended with an error and left no crash record is told as 'left no error'

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** Only the line 'no longer tracking PID n, exit code 139' changes: to 'exit code 0x0000008b', to '(exit code 139)' or to 'stopped tracking PID'. Start and end lines stay as they are, so the log still looks understood.
- **What happens:** With 'exit code 0x0000008b' the code is read as 0, and with '(exit code 139)' or 'stopped tracking PID' it is missing; both count as no error, so the error report and its notice become 'closed after 30 seconds without saying why. It left no error and no crash report', without a notice. Crashes that systemd recorded are still told as crashes, so it is not every crash.
- **Smallest repair:** End the number in STEAM_GONE with a word boundary and the end of the line. Keep 'no code was read' apart from 0, and then say neither 'left no error' nor 'looks like a normal end'; several ends in a row without a code are the sign for the fallback.
- **Test:** UNIT: steam_lines with the code as 0x%08x, in brackets, and with other words, for a game that ended with 139; expect no 'left no error' and no 'normal end'.
- **Seen in:** Ran the copied dev code (59f3635f) with the tests' stand-in lines. Today: cause=error notify=True '"Game X" closed after 30 seconds with an error (code 139)'. Hex form: code=0 cause=unknown notify=False 'It left no error and no crash report'. Brackets and 'stopped tracking PID': code=None, same text. After 20 minutes: 'It left no error and no crash report, so it looks like a normal end. If you didn't close it, it may have crashed without leaving a record ...'. Hex form with a systemd record of signal 11: still cause=crash notify=True. src/tgos/gamelogs.py:43 has no end anchor; whygame.py:479 treats None like 0. The pattern is unchanged in both work branches (8xclf8, 5bv21w). v0.1.10 has no gamelogs.py. No change of this line by Steam is known.

### CR-21 A graphics card that did not come back is not named when the game is started again at once, or when another game is started later

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** The card stops during a game and the driver can't bring it back ('GPU reset(1) failed', or NVRM Xid 79). The game ends. The player presses Play again within 6 to 15 seconds, or starts any game some minutes later without restarting the PC. It ends after some seconds with code 1, because the card is still gone.
- **What happens:** The first start is dropped because the game runs again, and the second start only looks for a stop of the card since its own beginning. The player reads 'closed after 9 seconds with an error (code 1)' and 'check the game's files' instead of 'restart the PC'.
- **Smallest repair:** In gather(), when the start ended with an error or a crash and no stop of its own was found, look for the last stop since the PC's start whose state is 'failed' or gone, and say: 'The graphics card has not come back since HH:MM. Restart the PC.'
- **Test:** UNIT: a Steam log with two starts 4 s apart and a failed reset before the second one; the second message names the card and the restart. The same for another game 5 minutes later, and one where a later line says that the card came back: no mention.
- **Seen in:** Ran the Watcher and the Card class together: 'GPU reset(1) failed', the game's end some seconds later, Play again 4 s after that. Only the second start was handed over (told: [(36.0, 'check', 'steam-570-1797398033')]) and the card gave no message. whygame.check then said 'Dota 2 closed after 9 seconds with an error (code 1)'. NVRM Xid 79 before the second start gave the same, and so did a start 5 minutes after the failure. The first start alone is told correctly ('Restart the PC before you play again.'). The cause is whygame.py:956 (since = max(s.start, end - GRAPHICS)) and :1142-1143. It limits itself: if the driver writes a new failure line during the second start, the card is named (run too). Likelihood corrected: evidence/fixes/graphics-hangs/README.md says that the screen stays black or stands still after a failed restart of an AMD card, so nobody can press Play. It needs a second graphics chip that draws the desktop, or an NVIDIA card that is lost on a laptop.

### CR-23 If the end of Steam's start line changes, every Steam game counts as one that was already running

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in part in pull requests 358 and 380 (E-810, E-815 to E-819); the rest is left on purpose
- **When:** The end of the start line changes: 'as a tracked process, command "..."' in place of 'as a tracked process "..."', the command without quotation marks, or no command at all.
- **What happens:** The start is read without a command, so launched and proton are False and nobody knows how long the game ran: 'Call of Duty closed after 14 seconds: it doesn't support Linux' becomes no report, and `tgos why` says that it looks like a normal end. The watcher then sees no running game and does not listen for the graphics card; error codes and recorded crashes are still saved, but without a length and without a notice.
- **Smallest repair:** Count the first lines of starts that came without a command: if none of the last few had one, the form has changed and the fallback applies. Do not say 'looks like a normal end' for a start whose beginning is unknown.
- **Test:** UNIT: the stand-in log with a comma, without quotation marks, and without the command, for `explain` and for `Watcher.runs()`; expect the same report as today or the words of the fallback.
- **Seen in:** Ran the copied dev code. Today: launched=True cause=windows notify=True. With ', command "', without quotation marks, and without a command, each time: launched=False proton=False cause=normal save=False, 'It left no error and no crash report, so it looks like a normal end.' Watcher.runs(): today ('1938090', True); changed forms: None, while the log's running list has ('1938090', False). A game with code 139 or with a systemd record: report saved, notify=False. src/tgos/gamelogs.py:42 and 144-161, whygame.py Facts.timed. The pattern is unchanged in 8xclf8 and 5bv21w; 8xclf8 gives a recorded crash a notice again. Not in v0.1.10. No change of this line by Steam is known.

### CR-25 More than 2,000 driver lines after a graphics card's stop hide the stop from the check after the game's end and from the login

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** The driver writes more than 2,000 matching lines (NVRM or amdgpu) after the first line of the stop, for example a card that has fallen off the bus while every request logs an error. The player ends the game, or logs in again later.
- **What happens:** journalctl is asked for the newest 2,000 matching lines, so the line that opens the stop is cut off, and neither the check after the game's end nor the one at the next login finds it. The message while the game still runs is not affected: the watcher reads the lines as they come.
- **Smallest repair:** When a search returns LINES lines, ask once more for the lines that open a stop alone (the 'begin' and 'lost card' patterns of RULES and the Xid numbers), and read on from the first one with onwards=True, as whole() and check_card() already do.
- **Test:** UNIT: tests/test_graphics.py with kernel(): one Xid 79 line and 2,500 NVRM lines, and the same with amdgpu; the stop is found after the game's end and at the login.
- **Seen in:** Own run on a copy of dev with a stand-in journal that honors --lines and --reverse, Xid 79 and then NVRM lines. After the game's end: 1,500 lines: cause=graphics, notify=True; 2,500: cause=normal, 'looks like a normal end'. Login: 1,500: told; 2,500: []. The same for amdgpu ('device lost from bus!' and a failed reset): 1,500: ['failed'], 2,500: []. The live path works with 2,500 lines: Card handed over graphics-now-..., and its check showed 'The graphics card stopped responding', because it reads from the front (whygame.py:1308, onwards=True). So it is missed when the game ends within about 10 s of the stop (up to 70 s while the driver has not said how it ended), or when nothing was shown before the PC was restarted. Code: src/tgos/graphics.py:37, 171, 237-238. That a driver writes so many matching lines was not seen; it is an assumption.

### CR-26 If Easy Anti-Cheat ever reports a good start with another number than 301, TGOS calls it a problem

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** Easy Anti-Cheat's launcher writes any number but 301 for a good start, for example "Launcher finished with: 302, 'Easy Anti-Cheat successfully loaded'". The player closes the game in the first five minutes.
- **What happens:** Every number but 301 counts as a refusal, so a game closed within five minutes gets a notice that quotes 'successfully loaded' as the problem. The advice about Secure Boot follows only if Epic's launcher itself had listed it as missing.
- **Smallest repair:** Count a number as a refusal only if it is in EAC_MEANS or its words do not say 'successfully'. An unknown number with such words counts as unknown: no reason, no notice.
- **Test:** UNIT: eac_lines(code=302, words of 301), 200 s, exit code 0: no notice. An unknown number with other words is still quoted.
- **Seen in:** a scratch folder and c26b.py, number 302 with the words of 301. Steam game, 200 s: notice 'closed after 3 minutes: Easy Anti-Cheat reported a problem', 'It wrote: "Easy Anti-Cheat successfully loaded in-game"'. 400 s and 2 h: no notice. Fortnite with only TGOS's own Secure Boot check failed: no word about Secure Boot. Only when Epic's launcher had written SecureBoot as failing: 'Secure Boot isn't on. That's most likely why the game closed.' Cause: src/tgos/gamelogs.py:487, int(m[1]) == EAC_LOADED. No report or log in the repository shows another number for success.

### CR-27 When the result line in Easy Anti-Cheat's log changes, TGOS says that it left no message, and can blame the PC's settings

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** The line in anticheatlauncher.log changes, for example 'Launcher finished, result 301: ...' or 'Launcher finished: code 206, ...'. The file belongs to this start.
- **What happens:** A log of this start whose result line TGOS does not know counts as no log at all. The report then says falsely that Easy Anti-Cheat left no message. For Fortnite, the only open game on the list with these requirements, a failed check of this PC is named as most likely the reason although the anti-cheat had let the game in.
- **Smallest repair:** Let eac_said() return a third answer: a log of this start without a known result line. Then name no check of the PC as the reason, and replace 'left no message' by 'Easy Anti-Cheat wrote a log that TGOS can't read', with the file's name.
- **Test:** UNIT: the stand-in log of this start with a changed result line, for Fortnite with SB-1 failed and for a Steam game with 206: neither the cause not_ready nor the words 'left no message'.
- **Seen in:** Run on dev with the project's stand-in files, with only the result line changed. (a) Fortnite, 100 seconds, Secure Boot failed, known line 'Launcher finished with: 301': cause normal, no notice. Changed line: cause not_ready, notice 'Fortnite closed after 100 seconds: its anti-cheat needs Secure Boot | Secure Boot isn't on. That's most likely why the game closed.' If Epic's launcher had found nothing missing, the changed line gave no such blame for Secure Boot, but it did for an added key (SB-3), which the launcher does not look at. (b) Goose Goose Duck, code 206 in a changed line: 'closed after 12 seconds without saying why', and under Details 'Easy Anti-Cheat left no message for this start.' Code: src/tgos/gamelogs.py:485-489 returns None as for no file; src/tgos/whygame.py:485, 545, 802-803.

### CR-43 If Heroic words its Stop button or its launch line anew, a stopped game that leaves a crash record is told as crashed

medium, rare, shown by a run, about a part that is being built

- **When:** The player presses Stop in Heroic. Heroic's own log says that in other words than today ('Killing ...' in place of 'Trying to kill ...'), and the game leaves a crash record while it is being ended.
- **What happens:** The player presses Stop, the game leaves a crash record while it is ended, and Heroic's own log says it in unknown words: TGOS shows 'Game X crashed after 40 seconds'. The same happens if only the line 'Logging to file(s)' changes; without a crash record there is only a saved report and no notice.
- **Smallest repair:** For a Heroic game give a crash a notice only if this start's 'Logging to file(s)' line was found in heroic.log and the lines after it have known forms, else save 'crashed or was stopped'. Let the general notice ask the same function before it tells of a game that Heroic started, and correct KI-445 (d).
- **Test:** UNIT: heroic.stop() with other words, and with a changed 'Logging to file(s)' line, plus a crash record half a second before the end; expect no notice, also from whyprogram.check().
- **Seen in:** Ran both states of the branch 5bv21w (d7287d6b and the newer acefd9ea). Today's words: 'stopped save False notify False'. 'Killing game.exe' with a record half a second before the end: 'crash save True notify True | "Game X" crashed after 40 seconds'. 'Writing log to' in place of 'Logging to file(s)': the same crash notice. Changed words without a record: unknown, notify False. Changed end line: counts as running. The newer state lists a log with a changed first line as `unknown`, but nothing in whygame.py uses that yet. The branch's KI-445 (d) says that TGOS then only 'says less', which is wrong for this case. Also, the general notice in 8xclf8 knows nothing of Heroic: for a record of a Heroic game crashed() returned ('"Game.x86_64"', '"Heroic"'), so once both are merged even today's Stop words would not hold it back.

### CR-55 When this PC records no crashes, TGOS still says that there was no crash report and that it looks like a normal end

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in part in pull requests 358 and 380 (E-810, E-815 to E-819); the rest is left on purpose
- **When:** A player followed common advice against slow core dumps (kernel.core_pattern set to another program, or systemd-coredump's socket masked), or another tool has taken over core_pattern. A native game crashes, and Steam writes exit code 0.
- **What happens:** If kernel.core_pattern leads to another program or systemd-coredump is masked, the journal has no crash records, and TGOS cannot tell that from 'nothing crashed'. A native game that crashed while Steam noted 0 is then called a normal end, and a notice that rests on these records would stay silent for every program.
- **Smallest repair:** Read /proc/sys/kernel/core_pattern in crash_of(): if it holds neither 'systemd-coredump' nor '@@/run/systemd/coredumpd/', return Crash(None) with a reason of its own, and say that this PC does not record crashes. The general notice's service writes the same line once to its journal.
- **Test:** UNIT: a stand-in file with '|/bin/false' and an empty journal: no sentence says 'no crash report'; both forms of systemd's pattern: as today. VM: set the pattern, crash a small native program, read `tgos why`.
- **Seen in:** Own run on a copy of dev with an empty journal, a native game and code 0: after 40 minutes 'It left no error and no crash report, so it looks like a normal end.'; after 30 s a saved report 'closed after 30 seconds without saying why ... It left no error and no crash report.' Limits of the claim: with code 139 it still says 'That code usually means a crash', and a Proton game gets the hint that it may have crashed without a record. Steam's 0 for a game that crashed is real (Civilization VI, evidence/why-game-quit/README.md:35). grep for core_pattern in src and image: no match. The base sets '|/usr/lib/systemd/systemd-coredump ...' in 50-coredump.conf and brings systemd-coredump-register.service, which sets '@@/run/systemd/coredumpd/kernel'. TGOS and the base record crashes by default, so somebody must have changed it.

### CR-64 If Steam names its games' units differently, the memory protection is off without a word

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** Steam or systemd changes the name app-steam-app<id>-<number>.scope, for example to steam-app<id>-<number>.scope or app-steam@app<id>-<n>.scope.
- **What happens:** After such a change of Steam or systemd, tgos-game-memory never starts or finds no game, on every PC at once, so a game can go into the swap again. Crash records of processes that Steam's log does not list are no longer joined to the game, and the planned second witness fails in the same moment.
- **Smallest repair:** In the watcher: if Steam's log has had a launched game for some seconds and no unit of the pattern app-steam-app<id>-*.scope exists, write one line in the journal and a note on the page Problems. Nothing has to be repaired automatically.
- **Test:** UNIT: a running game in Steam's log and a list of units with the old name, with a new name and with none: a note only in the last two. VM: `systemd-run --user --scope --unit=steam-app480-1` with a stand-in game and lines in Steam's log: the note comes, and the lab checks that tgos-game-memory is not active.
- **Seen in:** Run on dev, a crash record whose process is not in Steam's list: app-steam-app480-77.scope gives 'signal 11 cause crash'; steam-app480-77.scope and app-steam-480-77.scope give 'signal 0 cause normal'. tgos-game-memory's own pattern (line 55) does not match these names, and only names that begin with app-steam- start the service, through app-steam-.scope.d/50-tgos-memory.conf (Wants=); nothing else in image/files starts it. A crash of a process that Steam's log lists is still found by its number (gamelogs.py:619-620). On the branch for the fallback (cb7ebf68) the second witness, systemd's record of the unit, hangs on the same name (gamelogs.py:689 STEAM_UNIT), and tgos-game-memory is unchanged. No record found in the known issues, D-280 or the memory records.

### CR-66 Steam's times are read in the PC's zone of today, so after a change of zone, or if Steam wrote UTC, a recorded crash is not found

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** Steam writes the same form of time, but in UTC, or Steam itself runs with another time zone than the desktop (its container, a TZ setting).
- **What happens:** The journal, the graphics card, the memory and the wake-up are looked for at the wrong hours. `tgos why` then says that there was no crash report, for older starts after a journey, and for every start, without a notice too, if Steam ever wrote another zone.
- **Smallest repair:** Let the watcher compare a new line's time with the clock; if they differ by more than a few minutes, treat the start's time as unknown (as clock_moved does), so that no sentence says 'no crash report'. The general notice then tells the crash, if records are owned as in CR-06.
- **Test:** UNIT: TZ=America/New_York with the lines' times in UTC and a crash record at the real time; and a log written in Berlin and read in New York. Neither may say 'no crash report'.
- **Seen in:** a scratch folder with TZ=America/New_York. Local times: notice 'crashed after 90 seconds'. The same log written in UTC: 'cause normal NOTICE []', 'It left no error and no crash report, so it looks like a normal end'. c66b.py, log written in Europe/Berlin and `tgos why` asked in New York: the same false sentence. gamelogs.py:101-116 takes every stamp as this PC's zone of today. The real log is in local time (evidence/physical/ki77-2026-12-16), and no log of Steam's in UTC was seen. KI-431 (e) names only a zone that changes while a game runs.

### CR-30 TGOS says that a game of Epic's launcher 'left no error', although the launcher wrote that it cannot tell

low, common, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** Any end of a game from Epic's launcher for Linux whose line has 'result=unobservable' and no code. That is the only form of that line seen on a real PC.
- **What happens:** Epic's launcher ends each game with 'result=unobservable' and no code, and TGOS treats the missing code like 0 and writes 'It left no error and no crash report'. The text does add that the game may have crashed without a record, so the player is not told that all was certainly normal.
- **Smallest repair:** When launcher is epic and exit_code and signal are both None, use the Heroic branch's words: 'Epic's launcher doesn't note whether a game ended with an error. There's no crash report.' Keep 'no error' for a code of 0.
- **Test:** UNIT: epic_lines() already writes result=unobservable; assert that the reports for 40 s and 3 h do not contain 'left no error', and that with exit_code=0 they do.
- **Seen in:** Ran dev 59f3635f with the real form of the line (result=unobservable, no code). 40 s: 'It left no error and no crash report. Start it again and watch for a message ...', with a notice. 3 h: 'It left no error and no crash report, so it looks like a normal end. If you didn't close it, it may have crashed without leaving a record: start it again ...'. The claim left out that second sentence, and the 40 s report also has 'Windows games can crash without leaving a record.' under Details. src/tgos/gamelogs.py never reads the word 'result'; src/tgos/whygame.py:564 and 1405 write the words. Both branches for 0.9 (acefd9ea Heroic, cb7ebf68 general notice) print the same sentences for Epic; only Heroic has its own ('Heroic doesn't note whether a game ended with an error', whygame.py:1460 there). Not in v0.1.10.

### CR-31 A notice about a game that waited for hours does not say when the game closed

low, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A couch PC: Big Picture fills the screen all evening. A game crashes at 19:00, the player starts another one and leaves Big Picture at midnight.
- **What happens:** An ordinary notice waits while a program fills the screen and then appears without a time, also when other games were played since. It does name the game in its title, and the report behind the click has the date and time.
- **Smallest repair:** If the notice waited for more than about ten minutes, begin its text with the time: 'At 19:02: ...'. Add one sentence to 'No notice came?' on the help page: while a game or Big Picture fills the screen, messages wait, and the page Problems has them all.
- **Test:** UNIT: notice.show with a stand-in that hides for five hours: the text has the time. One that hides for one minute: no time.
- **Seen in:** Ran whygame.check with a stand-in desktop that hides notices for five hours, while a second game was played. At 5.02 h it sent '"First Game" closed after 40 seconds with an error (code 1)' with 'Start it again. ... Click to see more.' and no time. `still` asks only for the same game (whygame.py:1277), and _body (1325-1334) adds no time. The claim that it seems to mean the next game is overdrawn, because the title has the game's name. The half about more than six hours is decided and written down: D-386, item 1 (it goes into the desktop's list and does not count as told), and it ran so here (sent at 6.02 h while still hidden). The Steam session without notices is KI-431 (a). The help page's 'No notice came?' does not mention a program that fills the screen.

### CR-34 At a locked screen, or behind another person's session, a notice of 60 seconds runs out unseen and counts as told

low, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** A game or program crashes while the player is away, and the screen is locked by then. Or another person's session is in front ('Switch user').
- **What happens:** A game or program crashes while the screen is locked or another session is in front: the notice is sent at once, runs its 60 seconds where nobody sees it, and is noted as told. The report stays on the page Problems and the notice in the desktop's list; the notice about a crash of the whole PC is not concerned, because it stays until it is closed.
- **Smallest repair:** In show(), for notices that are not urgent, treat 'tgos-screen-open says no' like Inhibited=True, with the same limit of six hours. tgos-screen-open answers for the session in front, so also compare that session's user with the own one.
- **Test:** UNIT: a stand-in for tgos-screen-open that says no three times, then yes: Notify comes only after that. VM: `loginctl lock-session`, end the stand-in game with signal 11, unlock after two minutes: the notice is on the screen then.
- **Seen in:** Read in the base's notifications applet (QML unpacked from org.kde.plasma.notifications.so): `globals.inhibited` has four reasons (Do Not Disturb until a time, an application, a program that fills the screen, mirrored screens) and none for the lock; the pop-up's Timer runs by its own interval. Run: notice.show() with a stand-in desktop that says Inhibited=False asks nothing else: 'calls: Get, GetCapabilities, Notify ... told after: Notify'. src/tgos/dashboard/notice.py:293 and 325, src/tgos/whygame.py:1347-1349 (60 s). tgos-screen-open is asked only by tgos-devices-while-locked and tgos-wait-for-unlock. The new general notice uses the same way (branch project-thread-8xclf8, whyprogram.py:526). No record names it: D-386 speaks only of full screen and Do Not Disturb.

### CR-47 A game that crashes while it is being closed within two minutes brings 'crashed' without the words 'If you were just closing it, nothing's wrong'

low, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A player starts the wrong game, or only wants to look at a setting, and quits from its menu or with Alt+F4 after 90 seconds. The game crashes on the way out, as some native games always do.
- **What happens:** The game did crash, so the title is true, but a player who had just quit is told to start it again and to check its files. The sentence that calms exists only after five minutes of play, where no notice is shown.
- **Smallest repair:** In explain(), use the longer sentence also for a crash after about 30 seconds and up to five minutes. Leave it out only below that and where the game did not end by itself.
- **Test:** UNIT: 90 s and 200 s with a crash record at the end: the summary has 'If you were just closing it', and the notice still fits into 345 characters.
- **Seen in:** Run on dev with a crash record at the end. 90 s: notify True, '"Hades" crashed after 90 seconds | Start it again. If it keeps crashing, check the game's files in Steam.' 130 s and 290 s: the same text, no notice. 1000 s: 'If you were just closing it, nothing's wrong: some games crash on the way out.', no notice. An error code at 20 s or 90 s does have 'If you closed it yourself, nothing's wrong.' Code: src/tgos/whygame.py:536-539 and 554-556. A brake exists: a game without an anti-cheat is told this once a day (whygame.py:1266-1267; one notice for three quits 10 minutes apart, two for three quits 5 minutes apart). A game with an anti-cheat was told all three times.

### CR-52 For the general notice: journalctl gives a command line of about 4,090 characters or more as null, so a Java game is only 'java'

low, now and then, shown by a run, about a part that is being built

- **When:** A Java program such as Minecraft crashes in its native part. Its command line lists all libraries and is longer than 4,096 bytes. The design reads COREDUMP_CMDLINE through journalctl --output=json.
- **What happens:** A general notice that takes the program's name from COREDUMP_CMDLINE gets null for programs with a long command line, such as Minecraft from a launcher that lists all libraries. The name left over is 'java', and code that expects text would fail.
- **Smallest repair:** Name a program by its unit first (the desktop entry or the Flatpak's id), then by COREDUMP_EXE and COREDUMP_COMM, and treat null, lists and numbers as 'not known'. Avoid the command line altogether if possible: it can hold sign-in tokens, so it must never be saved or shown.
- **Test:** UNIT: a record with "COREDUMP_CMDLINE": null and one with a list of bytes: a notice comes, with the unit's name. Container: the base's journalctl on a record with a long command line, as done here.
- **Seen in:** Wrote four crash records with a private journald and read them with the base's journalctl 262.2: command lines of 100 and 4,000 characters came back as text, 4,090 and 6,880 as null; with --all all four came back whole. No file on dev or on the remote branches reads COREDUMP_CMDLINE (git grep), and today's reader takes COREDUMP_PID, _SIGNAL, _USER_UNIT, _COMM and _TIMESTAMP and turns anything that is not text into '' (gamelogs.py:611-618), so nothing fails now. This is a rule for the part that is being built.

### CR-72 For the general notice: Firefox has a crash window of its own, and a later base could bring KDE's back

low, now and then, read in the code, about a part that is being built

- **State:** repaired in part in pull requests 358 and 380 (E-810, E-815 to E-819); the rest is left on purpose
- **When:** Firefox crashes as a whole: its own crash reporter opens. The same holds for some launchers and games. Or a later Bazzite base brings back KDE's crash window DrKonqi.
- **What happens:** Once TGOS tells every program's crash, a crash of Firefox would show its own reporter and TGOS's notice. If a later Bazzite base has DrKonqi again, the same would hold for KDE's programs, and no check in the build would notice it.
- **Smallest repair:** Keep a short list of programs with their own crash window and only save a report for them. Add a build check that fails when a *drkonqi* file or an entry in systemd-coredump@.service.wants appears.
- **Test:** UNIT on the built image: no *drkonqi* file and an empty systemd-coredump@.service.wants. VM: kill -SEGV the main process of Firefox and count the windows and notices.
- **Seen in:** In the unpacked base no file is named *drkonqi*, usr/lib/systemd/system/systemd-coredump@.service.wants is empty, and libKF6Crash.so.6 holds 'Could not find drkonqi in search paths:' and 'Re-raising signal for core dump handling.', so KDE's programs show no window and leave a record. grep finds 'drkonqi' nowhere in the repository, and neither image/build/build.sh nor the Containerfile looks for it. Firefox is a Flatpak that Bazzite manages (usr/libexec/bazzite-flatpak-manager), not a part of the image. Its crash window beside a crash record was not run here. Today no TGOS notice is shown for such programs, so there is no second window yet.

### CR-76 Nothing checks at a new base whether the kernel still writes the graphics and reset lines that TGOS looks for

low, now and then, read in the code, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** Bazzite's next kernel changes a line that TGOS matches: the graphics drivers' lines, 'Killed process', 'PM: suspend exit' or 'Previous system reset reason'. The base is raised.
- **What happens:** All patterns fit today's kernel. If a later kernel rewords a graphics driver's line or the reset reason, unit tests and lab stay green because they write those lines by hand, and TGOS would no longer give that reason; a change of the memory or wake-up line would show in the lab.
- **Smallest repair:** Add a step to tools/new-base.py that looks for a list of fixed text pieces in amdgpu.ko, i915.ko, xe.ko, the unpacked vmlinuz and NVIDIA's module. The list must hold the kernel's own format texts ('GPU %s begin!', 'device wedged, %s'), or it gives false alarms on the first day.
- **Test:** UNIT on the unpacked base: the list is found in 7.3.9, and a text that was changed on purpose is named.
- **Seen in:** grep over image/, tools/, tests/, lab/, docs/ and .github/ found no step that compares the patterns with the shipped kernel, and tools/new-base.py lists none. My comparison with 7.3.9: every pattern of amdgpu, i915, xe, the memory, the wake-up and all six WENT_OFF texts have their text. 'GPU %s begin!. Source:  %d' stands beside 'jobs stop' in amdgpu.ko and is filled with 'reset' when it runs. '[drm] device wedged, %s' and 'needs recovery' are in vmlinuz: drm is built in, and there is no drm.ko. Overdrawn: two lab cases read the kernel's real lines, 'Killed process' (lab/edge-cases.py:7379, 7434) and 'PM: suspend exit' (1566). NVIDIA's module is not in the unpacked base and was not compared.

### CR-79 A program that crashes once a day gives a notice every day for good, and the only way to stop it switches off all of TGOS's notices about games, programs and the graphics card

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** A program that the player can't do without crashes once at each login or each day, for example a tray program in the autostart list, or a launcher.
- **What happens:** With the new notice about any program (branch project-thread-8xclf8), the limits are one an hour and three a day for the same program, with no end after days. There is one mark, no-game-notices, and one button; who uses it because of one program also gets no notice about a full memory or the graphics card.
- **Smallest repair:** Keep the count of a program's told crashes for longer than a day, and after three days in a row with the same program and signal only save the report, with one sentence in the last notice that says so. A button for one program can come later.
- **Test:** UNIT: fourteen days with one crash record a day of the same program: at most three or four notices, all reports saved; another program that crashes on day ten is still told; with the mark no-game-notices no notice.
- **Seen in:** Ran the branch's whyprogram.check with one crash a day of an autostarted program: '14 days, one crash a day: notices 14, reports 10'. The part of the claim about the old switch is handled: 'with the old mark no-game-notices: notices 0', and the button's text on the branch says 'The notices are off, also the ones about the graphics card'. Code: AGAIN = 3600 and A_DAY = 3 in src/tgos/whyprogram.py, told_lately() keeps one day only, QUIET_MARK in src/tgos/whygame.py:82, the one button in src/tgos/dashboard/app.py. No button and no word for one program was found on the branch. dev has only games: a game without an anti-cheat that crashes daily is told once a day there. v0.1.10 has none of it. The notices about a crash of the whole PC, updates and disks do not use this mark.

### CR-20 If Steam ever wrote the numbers of a container into its log, TGOS would take the game for another program; no sign that it does

low, rare, not settled, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** Steam's 64-bit client runs inside a Steam Runtime container (Steam Client Beta of 2026-10-15; an issue about the client update of November 2026 says that shortcuts run in a user namespace). If the numbers in gameprocess_log.txt are then the container's, they no longer fit the kernel's and systemd's.
- **What happens:** If the numbers did not fit, a card's stop 30 s before the end or a kill for full memory would not be tied to the game, and no notice would come. The facts would still be named in `tgos why`, and today's Steam is seen or documented to write the PC's own numbers.
- **Smallest repair:** No change before it is seen. A cheap guard: if no pid of the start is ever seen in the game's app-steam-app<id>-<n>.scope or in a record of that scope, treat the numbers as unknown (as for a Flatpak) and never write 'not the game'.
- **Test:** Real hardware or VM: today's stable Steam and the beta, start a free game, compare the numbers in gameprocess_log.txt with /proc and with the scope's cgroup.procs. UNIT for the guard: a log with pid 214 and a kernel's line with pid 1393796.
- **Seen in:** TGOS's half was shown with made-up numbers (log pid 214, kernel pid 1393796), but the state itself was not found, and three facts speak against it. (1) The stable client has run in a Steam Runtime container since 2026-11-11 (gamingonlinux.com, 'Steam update for November 11'). On 2026-12-15 Steam's log on the development PC still had the PC's own numbers: 'AppID 289070 adding PID 1930280' (evidence/why-game-quit/README.md:23) is the same process as systemd's 'PID: 1930280 (Civ6)' in app-steam-app289070-1930172.scope (evidence/physical/ki77-2026-12-16/core-dumps/civ6-crash.txt:5,15). The client's version there is not recorded. (2) The runtime's container tool shares the process numbers by default: 'The default is --share-pid', and a separate space 'is known to interfere with IPC between Steam and its games' (steam-runtime-tools, wrap.1.md). (3) A user namespace alone does not change process numbers. The claim's quotes are also cut: for the full memory `tgos why` goes on 'At 05:23:43 the PC's memory was full, and the system closed "GameThread".' For the card with exit code 0 it says that the card stopped. The sentence 'That hit "GameThread", not the game.' comes only in a report with an error code.

### CR-28 A readiness line of Epic's launcher that TGOS cannot read leaves an older 'nothing missing' of the same log in force

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** One log of Epic's launcher holds two checks: the first in a form that TGOS knows with 0 findings, the one before the failed start in a new form (names in quotation marks, a name with a dot, a count that does not fit the list).
- **What happens:** If one log holds a readable check with 0 findings and later one that TGOS cannot read, the 0 stays: the report says that Epic's launcher found nothing missing, and Secure Boot and the IOMMU are left out as reasons. After an update of the launcher, which writes a new log, the old result is not carried over and TGOS's own checks name Secure Boot and the IOMMU.
- **Smallest repair:** In EpicLog.feed: if a line contains 'EAC readiness' and cannot be read whole, set self.ready = None. This belongs into the planned fallback for changed logs.
- **Test:** UNIT: two checks in one log, the second with names in quotation marks: ready is None, Secure Boot is named, and 'found nothing missing' is absent. A second case with the two checks in two logs guards what works today.
- **Seen in:** Ran whygame on made-up logs. '0 failing ([])' then '2 failing (["SecureBoot", "IommuDisabled"])' in one log: 'ready: [] | cause: unknown ... closed after 14 seconds without saying why' and 'Before the start, Epic's launcher found nothing missing on this PC'. The same with a dotted name and with a count that does not fit. Only the new form: cause not_ready, 'Secure Boot and the memory protection (IOMMU) aren't on'. The 0 in an older log and the new form in the newer one: 'ready: None', and the same right answer. Code: gamelogs.py:199-207, whygame.py:485, 800-801; read_logs makes a new EpicLog for each file (whygame.py:1011-1013). Overdrawn: Secure Boot, the TPM and the IOMMU cannot change without a restart of the PC, which starts a new log, so the example with these two in one log hardly happens. What is left are findings that can change while the PC runs, or a launcher that words an empty and a filled list differently.

### CR-29 The new fallback calls the log of Epic's launcher 'a new form' because of one odd line, also when its games are read well; for Steam's log the design is right

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 358 (E-810)
- **When:** The fallback takes 'lines that TGOS does not know' or 'the log grew and no game was found' as the sign of a new form. Steam starts and no game is played, or a new kind of line appears beside the known ones.
- **What happens:** On the branch project-thread-8xclf8 unknown lines in Steam's log are never a sign: only the end of a game's unit without an end in the log is. For Epic's launcher one line with a known word in another wording is enough, and then 'tgos why' and the page Problems say that this version of TGOS can't read the log.
- **Smallest repair:** In unread() ask also that no start and no end of a game was understood in that log, and count only lines about a start or an end, not the readiness check. Lines without times should count only if none of the log's lines has one and the launcher did not just crash.
- **Test:** UNIT: the newest Epic log with one well-read game and one odd readiness line: unread() is False; the same log with the start and end lines renamed: True. Keep the Steam cases above as tests: other lines without a game, an empty log, a log without an end.
- **Seen in:** Ran the branch's code (cb7ebf68, and again at 5820822a). Steam side, refuted: 'Steam started, other lines, no game: fallback handed over: []'; 'known form among other lines, a game: []'; 'changed form, a game: [steam-620-...]' once. The extra lines were the three quoted in the claim; none matches a pattern of TGOS. Epic side, shown: a log with one normal game of 40 minutes and one line 'EAC readiness checked: timed out' printed first 'Fortnite closed after 40 minutes ... looks like a normal end' and then "Epic's launcher writes its log in a new form, and this version of TGOS can't read it." unread() was also True for 25 lines of crash text without times and for two ends without a start. Cause: gamelogs.unread() returns bool(log.odd) or log.lost > 1 of the newest log. Those odd lines are made up; no real log with one was seen. It is a sentence on the page and in the command, not a notice, and it stays while that log is the newest. On dev there is no fallback: a changed form gives silence ('handed over 0').

### CR-42 The fallback that reads a crash from the shell's words in Heroic's log works only in English

low, rare, shown by a run, about a part that is being built

- **When:** The PC's language is German, French, Spanish and so on. A game that Heroic starts through the script gamemoderun crashes.
- **What happens:** If systemd's record of the crash is missing or cannot be read (an account without the right to read the journal, a program outside the game's folder), a crash of a Heroic game is recognized only from English words. On a PC in another language the report then says 'closed without saying why' and 'It left no crash report', without a notice.
- **Smallest repair:** Match the shape (script name, a word, line number, process number, with an optional space before the colons) and compare the rest with signal.strsignal() in the PC's language or with the texts in libc.mo, not bash.mo. If only the shape fits, say that the script which starts the game reported an error, and never 'no crash report'.
- **Test:** UNIT: the lines that the base's bash wrote here for de, fr, es and pl, with and without a crash record. VM: a stand-in that crashes in Heroic's Flatpak on a German desktop.
- **Seen in:** Ran the branch's code with a scratch folder Without a crash record the English line gave 'crash | notify True', the German, French and Spanish ones 'unknown | notify False | closed after 40 seconds without saying why | It left no crash report.' With systemd's record of the same crash (program in the game's folder) every language gave 'crash | notify True': crash_of() is the first source. So only the fallback is English-only (gamelogs.py:367-368 on the branch). The claim's German word is wrong. The base's own bash, run in all these languages, wrote libc's words: 'Zeile 2: 23189 Speicherzugriffsfehler', ' : ligne 2 : 23193 Erreur de segmentation' (a space before the colons), 'linia 2: 23208 Naruszenie ochrony pamięcibash -c' (no space before the command). Not looked at: which languages Heroic's Flatpak brings.

### CR-44 Heroic: a script that runs after the game counts as playing time, so a full memory or a quick failure is not recognized

low, rare, shown by a run, about a part that is being built

- **When:** A Heroic game has a script that runs after it (Heroic's own setting), for example a backup of saves that takes 30 seconds or prints a few lines. The game crashes or is closed for lack of memory.
- **What happens:** With a player's after-game script that takes longer than about 10 seconds (memory) or 2 minutes (crash record), the reason becomes a guess or is not told, and the message comes as late as the script takes. If the script cannot be started, Heroic never writes the last line and TGOS takes the game for still running until Heroic is opened again.
- **Smallest repair:** If the log has the line 'Running script after', take the time of this game's crash record or of the kernel's memory line as the end, up to the file's time. Better still, let the watcher take the moment at which it first sees that line as the end; this also covers a script that cannot be started.
- **Test:** UNIT: a launch.log with 'Running script after', the file's time 30 s and 200 s after the kernel's memory line and after a crash record: the reason is certain and has the real time. The same log without the last line: the end is noticed.
- **Seen in:** Heroic 2.22.4, launcher.ts:250-254: runAfterLaunchScript, then logWriter.close(). Run on the branch's newest state acefd9ea. Repaired there: the shell's crash line is found with 0, 1, 2 and 5 lines of script output (at d7287d6b, 2 and 5 lines gave 'normal'), and after a 300 s script before the game, 4 s of play are '4 seconds'. Still true, because the end is the file's time (gamelogs.py, _heroic_start: s.end = state.st_mtime): memory full and a script of 5 s: 'closed: the PC ran out of memory', notify True; 15 s and 30 s: 'the PC's memory was full', game False, notify False; 200 s: 'normal'. Crash record and a script of 60 s: 'crashed'; 130 s: 'closed after 62 minutes: a part of it had crashed'. A game that ended after 4 s with a script of 300 s: 'normal'. Read: if the script cannot be started, runScriptForGame rejects and close() is never called; a log without the last line, run: ended 0, running 1.

### CR-45 A game stopped with Steam's button that crashes while it closes is told as a crash in its first two minutes

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** The player starts the wrong game and presses Stop in Steam, or 'Exit game' in Big Picture, within two minutes. The game crashes on the way out, so there is a crash record of the same second beside the code 143.
- **What happens:** The launcher noted 143 or 137 (stopped from outside), and a crash record of the game is of the same second. TGOS then shows the notice '... crashed after 45 seconds. Start it again. If it keeps crashing, check the game's files in Steam.'
- **Smallest repair:** Take the crash's time, which Crash.at already has, into Facts. If the code is one of STOPPED and the crash is of the last two seconds before the end, treat the end as stopped; an earlier crash stays a crash.
- **Test:** UNIT: 45 s, code 143, record 0.5 s before the end: silent; the same with the record 20 s before: told as a crash.
- **Seen in:** Own run on a copy of dev: 45 s, code 143, record 0.5 s before the end: cause=crash save=True notify=True; code 137: the same; without a record: cause=stopped, silent. After 25 minutes with 143 and a record there is only a saved report, without a notice, that says 'If you were just closing it, nothing's wrong: some games crash on the way out.' Code: src/tgos/whygame.py:480 ('not f.signal and'), 532. Overdrawn: the game did crash, and the example fits badly, because a Windows game under Proton usually leaves no record (docs/linux-annoyances.md, 'The core dump limit'); it needs a native game, or a crash outside Wine's own threads. Over 75 recorded starts 143 and 137 came once each (evidence/why-game-quit/README.md:30). KI-431 (j) names crashes on closing only for games of more than two minutes.

### CR-46 A crash more than two minutes before the player presses Stop is not named by `tgos why`

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A game crashes, but its crash window or its launcher (EA app, Ubisoft Connect, Rockstar) stays open, so Steam still shows 'Stop'. More than two minutes later the player presses Stop.
- **What happens:** A process of the game crashed with a record, its crash window stayed open, and the player pressed Stop more than two minutes later. No report is saved and `tgos why` speaks only of the Stop button; this needs a recorded crash, so mostly a native game.
- **Smallest repair:** In in_a_line, add the time of crashed_before to the sentence for `stopped`. Better: when the crash lies within LINGERS before the Stop, save the same report as for an end with code 0, without a notice.
- **Test:** UNIT: a process of the game crashes at 400 s, the first process ends at 640 s with code 143: the text names the crash.
- **Seen in:** a scratch folder, a process of the game crashes at 400 s, end at 640 s. Codes 143, 137 and 130: 'cause stopped save False', 'It was stopped from outside, for example with Steam's Stop button.' Code 0: saved report 'closed after 11 minutes: a part of it had crashed'. c46b.py: Stop 10 s after the crash gives 'crashed after 7 minutes', so a Stop within two minutes is handled. `stopped` returns in explain() before crashed_before is looked at, and in_a_line does not name it. EA app, Ubisoft Connect and Rockstar run under Proton, where a crash mostly leaves no record.

### CR-49 A game's message is given up if the desktop's notification service stays away for more than about 20 seconds

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A crash takes the desktop's bar (plasmashell) with it, or plasmashell is just starting anew, when the message about a game is due. After three crashes in 60 seconds systemd does not start plasmashell again.
- **What happens:** The message about a game's end is sent in one try, but the base makes that try wait for the desktop: a taskbar that is back within about 20 seconds still shows it. If it stays away longer, or systemd has given it up after three starts in 60 seconds, the notice is lost without a mark; the report is on the page Problems.
- **Smallest repair:** Let _tell go through the same loop as _tell_card (urgent=False, with its still()): one function for both. A mark for the next login is not needed, because the report is saved.
- **Test:** UNIT: a stand-in for notice.show that returns False twice and then True: the message about a game is shown and noted once. VM: stop plasma-plasmashell.service for 40 s while a stand-in game ends with an error.
- **Seen in:** Ran dev's whygame._tell in the base's own userland (an overlay on the base, its python3-gi, dbus-daemon and plasma_waitforname) against a stand-in for the notification service. The base's /usr/share/dbus-1/services/org.kde.plasma.Notifications.service starts 'plasma_waitforname org.freedesktop.Notifications', so a call waits for the name. Service back after 5 s: 'service new took: Hades closed right away', told at 5.1 s. After 15 s: taken at 15.1 s. After 35 s: "couldn't show the notice (Timeout was reached)", 'returned at 20.2 s; counts as told at: never'. The same 35 s with _tell_card, which has 7 tries: taken at 35.1 s. So the claim 'if the service does not answer then, it is given up' holds only for a long absence. plasma-plasmashell.service: Restart=on-failure, StartLimitBurst=3 in 60 s. src/tgos/whygame.py:1347-1349 is the one try; check() saves the report before it and returns 0. The branch 8xclf8 uses _tell_card for programs and leaves _tell for games. The real plasmashell was not run.

### CR-50 Under Details, signal 4 is explained as an instruction that the processor doesn't know, although programs also stop themselves that way

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A program ends itself with the compiler's trap instruction at an internal error. On x86 GCC's __builtin_trap() makes an illegal instruction, signal 4.
- **What happens:** A program that ends itself with the compiler's trap instruction gets the words 'the program used an instruction that this processor doesn't know' in the Details of its report. The notice and the summary do not have them.
- **Smallest repair:** Change the text of signal 4 to 'the program stopped at an instruction that can't be run: often it stopped itself at an error'. Nothing else is needed.
- **Test:** UNIT: SIGNALS[4] does not speak of the processor alone; the existing report for signal 4, in tests/test_why_game.py and tests/test_why_program.py.
- **Seen in:** Compiled a program with only __builtin_trap(): objdump shows 'ud2', it ended with signal 4, and gamelogs.SIGNALS[4] is 'the program used an instruction that this processor doesn't know' (src/tgos/gamelogs.py:539). In a report on dev the sentence stands only under Details: 'The system recorded the crash (signal 4: ...)'; a check for 'processor' in the title and the summary gave False. The same on the general notice's branch (cb7ebf68) for Firefox with signal 4: the notice says 'It hit an error at 18:02 and had to stop', and the signal's words stand only under Details. So the wish to leave the meaning out of the short notice is met already, and 'TGOS says the processor is too old' is overdrawn. Not in v0.1.10.

### CR-53 A recorded crash of a game from Epic's launcher is missed when the launcher was started with the session or from a terminal

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** Epic's launcher is in KDE's autostart list, so its unit is app-<name>@autostart.service, or it was started from a terminal. A native game that it started crashes, and the game's id in Epic's log is a number that does not look like the program's name.
- **What happens:** If Epic's launcher runs in app-<name>@autostart.service or in a terminal's scope, the crash record of its game is not matched and nothing is said. This holds only for a program that leaves a systemd record, is not named like its Epic id, and whose end line in Epic's log has no exit code and no signal.
- **Smallest repair:** Accept `autostart` beside the hexadecimal number in the unit pattern (`@(?:[0-9a-f]+|autostart)\.service`), and the form app-<name>-<number>.scope for the launcher's own name.
- **Test:** UNIT: crash_of with the unit names @hex.service, @autostart.service and app-<epic>-<number>.scope, and an Epic id of 32 hexadecimal digits.
- **Seen in:** Ran crash_of in the copied dev code: '@0123...ef.service -> signal 11', '@autostart.service -> signal 0', 'app-org.kde.konsole-4242.scope -> signal 0'. Fortnite is found in all three, by its name. Whole report with autostart: cause normal, nothing saved; with ' exit_code=139' in Epic's line: error report saved, no notice; with ' signal=11': crash with a notice. The pattern is src/tgos/gamelogs.py:596 and is unchanged in 8xclf8 (belongs()). There the general notice fills the autostart gap: '"NativeGame" crashed', or, if the launcher's menu entry lies in the player's own folder, the wrong name '"Epic Games Launcher" crashed'; from a terminal it stays silent by design. Windows games mostly leave no such record. Not in v0.1.10.

### CR-56 `tgos why` says 'no crash report' about a start for which the system's log is missing or damaged

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** The player asks `tgos why NAME` about an older start after TGOS was installed anew with the home folder kept, after the home folder came from another PC, or after the journal dropped its old part. Or the journal's file was damaged by a power loss.
- **What happens:** If the journal does not reach back to that start, or its file cannot be read, journalctl still ends with 0 and prints nothing, and TGOS calls it a normal end. This concerns questions about older starts: a crash that was judged at the time has its saved report in the home folder.
- **Smallest repair:** When no crash is found, ask once for any record from before the game's end (--until, --lines=1). If there is none, say 'The system's log doesn't go back that far, so there's no telling whether it crashed.' Reading the error text helps with a damaged header or a cut file only; a hole inside the file gives no word.
- **Test:** UNIT: a stand-in journalctl that has nothing before the game's end. Container: the base's journalctl with --directory on an empty, a cut and a damaged journal.
- **Seen in:** The base's journalctl 262.2 through TGOS's crash_of, on a journal of 40 crash records made with journald (c56.py). Good file: 'Crash(signal=11'. Empty folder: 'rc=0 lines=0' and 'Crash(signal=0'. Damaged header: 'rc=0 lines=0', stderr 'corrupted, ignoring file', 'Crash(signal=0'. Cut file: the same with 'is truncated'. 32 KB of zeros at offset 688400: 'rc=0 lines=0 err=' (nothing); at 21 other offsets all 40 records came. c56b.py, a start 60 days ago with an empty journal: 'It left no error and no crash report, so it looks like a normal end.' gamelogs.py run_bounded sends stderr to DEVNULL.

### CR-57 After going back to an older version, reports of a newer kind or format are called damaged

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A later TGOS saves a report of a new kind (the general notice about any program is one), then the player goes back to the version before it, or a second installation with the older version uses the same home folder.
- **What happens:** Once a version after 0.9 saves a new kind or format of report and the player goes back to 0.9, the page Problems says in the simple view that saved reports are damaged. That is false, and the report itself is not shown; no file is lost by reading it.
- **Smallest repair:** Do it in 0.9, because an older version cannot be changed later. A whole file with an unknown kind or a later format number is counted apart: 'n reports were saved by a newer TGOS and can't be shown here.'
- **Test:** UNIT: a valid file with an unknown kind and one with format tgos-problem/2 beside a good one: read_folder() tells them apart from a file that was cut off, and the page's sentence does not say 'damaged'.
- **Seen in:** Run on dev: a good report, one of the kind 'program_crash' and one with the format 'tgos-problem/2' in the same folder. read_folder() shows only the first and returns 'program-....json: of an unknown kind' and 'game-....json: not a report of the format tgos-problem/1' (src/tgos/problems.py:148-154, 212-213). The words 'damaged and can't be shown. That can happen when the PC goes off while one is being saved. There's nothing for you to do.' stand in src/tgos/dashboard/app.py:1062-1064, in the simple view only. The advanced view gives the true reason (1057-1061). After 60 newer reports the files were gone. v0.1.10 has neither the page nor any report, so going back from 0.9 to 0.1.10 shows nothing wrong.

### CR-59 A Steam library on a drive that does not answer holds up the explanation of every Steam game

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** Steam's list of libraries names a folder on a NAS that is mounted but does not answer. Any game closes, also one on the PC's own disk.
- **What happens:** Steam's list names a library on a network drive that is mounted and does not answer. The check of any Steam game waits in installed() until the drive answers, so there is no report and no notice for a game on the PC's own disk either.
- **Smallest repair:** In installed() look first in the library whose 'apps' in libraryfolders.vdf has the game, and leave the loop once the name, folder and prefix are found. That needs no helper and no time limit for a game on the PC's own disk.
- **Test:** UNIT: a stand-in for steamapps_dir that raises an error (instead of sleeping) for the second library: a game that the list has in the first one is explained without touching it. VM: the NFS share of criterion 5.15, switched off after the login, and a stand-in game on the own disk.
- **Seen in:** Ran W.check with a second library on a real mount whose server never answers (a FUSE mount in a mount namespace of its own). 'NAS answers: finished=True after 0.11 s, reports saved: 1'; 'NAS mounted, does not answer: finished=False after >12 s, reports saved: 0, waits in: fuse_get_req state D'. The branch 8xclf8 gives the same. Cause: src/tgos/gamelogs.py installed() goes through all libraries and never stops early, and _on_a_lost_drive looks at them too; nothing sets a time limit, tgos-game-check@.service has RuntimeMaxSec=420min. Corrections: the waiting program CAN be ended ('gone after SIGTERM: True'; NFS waits end on a fatal signal too, by the kernel's documentation, not run). Games of Epic's launcher do not take this path. Steam reads the same libraries when it starts, so the drive must go away after that (inference). Criterion 5.15 covers only the start of the PC.

### CR-60 An Unreal game is called 'GameThread' by the system: the player reads that word, and the rule 'named like the game' does not match

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** Fortnite from Epic's launcher, or another game whose processes no log lists, is closed by the kernel because the memory is full. The kernel gives the name of the main thread, not of the program.
- **What happens:** If the kernel closes such a game of Epic's launcher more than three seconds before the launcher notes the end, the saved report has the right title but names 'GameThread' as another program, and no notice comes. The general notice being built can say '"GameThread" crashed' for a Windows program that leaves a record.
- **Smallest repair:** Treat GameThread, MainThread and Wine's loader names as 'no name': in its_own() let them count like a name that fits the game (10 s), and in texts write 'a program' or the game's name. For crash records of Wine programs try the .exe in COREDUMP_CMDLINE.
- **Test:** UNIT: the kernel's line with (GameThread) and this account's UID six seconds before the end of a Fortnite start gives cause memory with a notice; whyprogram with comm GameThread and exe .../wine64-preloader does not show 'GameThread' as a name.
- **Seen in:** Ran dev 59f3635f, Fortnite from Epic's launcher, kernel line with this account's UID. 'FortniteClient-' 6 s before the end: 'the PC ran out of memory', notify True. 'GameThread' 6 s before: title 'Fortnite closed after 10 minutes: the PC's memory was full', text 'the system had to close "GameThread"', saved, notify False. 'GameThread' 2 s before: right, notify True. The name is real for Unreal games under Proton, by amdgpu's lines: 'process GameThread pid 75943' (bugs.kde.org 502056, Marvel Rivals) and 'Process GameThread pid 39630' (bbs.archlinux.org 310243, Squad). We did not find the line with 1393796. That Fortnite's own process is called so was not seen. General notice (cb7ebf68), a Wine program in Lutris's Flatpak unit: '"GameThread" crashed', '"Lutris" had started it.' (whyprogram.py:141 name_of takes the kernel's name when the file is Wine). KI-426 (b) has the rule of three seconds, not this name. COREDUMP_EXE does not help for Windows games: it is Wine's loader. Not in v0.1.10.

### CR-61 The general crash notice needs a rule for crashes of TGOS's own programs

low, rare, read in the code, about a part that is being built

- **When:** The dashboard or a program that shows TGOS's notices crashes in its graphics library, for example after a base update or with a broken graphics driver. The general notice reads that record too.
- **What happens:** If the dashboard's window crashes in a graphics library, a notice about it would offer a click that opens the same dashboard, and the player does not reach the report that way. A loop without a click is possible only if the program that handles crash records crashes itself and its own record starts it again.
- **Smallest repair:** Skip records whose COREDUMP_USER_UNIT is one of the handler's own units. For COREDUMP_COMM tgos-dashboard show a notice without a button that names `ujust tgos-why list`. Limit the notices for each program to one a day.
- **Test:** UNIT: records of the handler's own unit and of tgos-dashboard: no start of a handler for the first, no button for the second. VM: replace tgos-dashboard by a program that aborts, click once, and count units and notices for a minute.
- **Seen in:** whygame.py:1352-1354 starts /usr/bin/tgos-dashboard at a click. The notice programs do not share the window's libraries: notice.py:282-285 loads only Gio and GLib, GTK is loaded in app.py:18-23, and __main__.py imports .app only for the window. So a GTK or driver crash does not take the notice with it, and each new crash of the dashboard needs a click. Correction to 'no start limit': systemd's default of 5 starts in 10 seconds holds for each unit name (user.conf: DefaultStartLimitIntervalSec=10s, DefaultStartLimitBurst=5). Units with a new name for each crash do not share that count, which is the real gap. Nothing about this stands in the repository; the part is not built.

### CR-65 If Steam ever writes another code than -1 for a helper that ends last, that code is taken as the game's

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** Steam writes the -1 of all processes but the first as an unsigned number, or gives helpers their real codes. A helper ends after the main process.
- **What happens:** TGOS ignores only the number -1 and lets the last other code win. If a later Steam writes 4294967295 or real codes for helpers, a game that ended with 0 becomes 'closed with an error', with a notice in the first minute, but only when a helper's line comes after the first process's.
- **Smallest repair:** Remember the number of the process in the line with the launch command and take only its code; if that line is missing, keep today's rule. A code outside 0 to 255 should count as a form of the log that TGOS does not know.
- **Test:** UNIT: helper lines with 4294967295 and with 1, before and after the first process's line: exit code 0, no error.
- **Seen in:** Own run on a copy of dev. Helper 4294967295 last, 50 s: exit=4294967295 cause=error save=True notify=True; 1200 s: a saved report, no notice; helper code 1 last: the same error with code 1. With the helper's line first, which is the order in the recorded log, all variants give exit=0 and no error; -1 is right in both orders. Code: src/tgos/gamelogs.py:173-174. No log with such codes is known: in the 75 recorded starts and in a public log (forum.manjaro.org/t/games-instantly-crashes-on-steam/164452) helpers have -1. So it is a case for the fallback against changed logs, not a fault with today's Steam.

### CR-67 When Steam's folder is replaced by an older one while the player is logged in, games that closed months ago are told as news

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** The player is logged in and Steam has already written a log on this PC. Steam is closed, and ~/.local/share/Steam is replaced by the folder of the old PC or of a backup.
- **What happens:** The watcher takes a log with another beginning for a new one and reads it from its first line. Each game's last start in it is looked into, and those that meet the usual rules get a notice, although they ended long ago or on another PC.
- **Smallest repair:** In check(), save the report but show no notice when the game ended before this start of the PC. _started_before() exists already, and the watcher itself can go on without asking the clock.
- **Test:** UNIT: replace gameprocess_log.txt between two looks by one with other first lines and old times: no notice. A new log after Steam's own rotation is still told.
- **Seen in:** Run on dev with the real Watcher. After its first look the Steam folder was replaced by one whose log has other first lines and three ends 90, 60 and 30 days ago: all three were handed over. check() then showed 'Call of Duty closed after 9 seconds: it doesn't support Linux', dated three months back. With 30 old games in the log, 6 were handed over after 6 seconds and 24 at once after 60 seconds. If this PC had no Steam log before, nothing was handed over. Code: src/tgos/gamelogs.py:281-285, src/tgos/whygame.py:1116-1129. Overdrawn: this PC's checks are not used. look_into() drops them for a game from before this start (whygame.py:1065-1066), and the report says 'The PC was restarted after that, so there are no security checks from then.'

### CR-68 If the watcher is started again, a game that ended just before or during the gap gets no report and no notice by itself

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** The watcher ends with an error or is killed (memory), and systemd starts it again after 30 seconds. A game ends in the 6 seconds before, or during the gap.
- **What happens:** Ends that wait to be handed over (6 to 60 seconds) are only in the watcher's memory, and a new watcher takes everything already in the log as old. So neither a report nor a notice comes; tgos why by hand still explains the end, and a game that runs on over the gap is told as usual.
- **Smallest repair:** Keep a small file in the session's runtime folder with the time of the last look and the starts that wait. A new watcher in the same login hands over ends that are younger than that and not yet handed over.
- **Test:** UNIT: a Watcher sees an end, is dropped before the settle time, and a second one with the same runtime folder hands it over exactly once; the same for an end during the gap; a new login hands over nothing old.
- **Seen in:** Ran two Watcher objects on one Steam log. 'end just before the watcher dies: waiting 1, handed over 0; after the restart handed over: []'. 'end during the gap: after the restart handed over: []'. Control, the game ends after the restart: ['steam-570-1797397424']. tgos why by hand on such a start: 'Dota 2 closed after 60 seconds with an error (code 139)'. Code: whygame.py:1116-1129, 1138-1148; tgos-game-watch.service has Restart=on-failure, RestartSec=30 and MemoryMax=128M. No case is on record in which the watcher was killed.

### CR-69 A message that the desktop took just before it crashed counts as told, and is not sent again

low, rare, shown by a run, 0.1.10 has it

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** TGOS sends a message, the notification service accepts it, and plasmashell crashes or is restarted within the next seconds, before the player could read it.
- **What happens:** The notification service accepts the notice and ends within the next seconds. TGOS has already noted it as told, hears nothing of the service's end, does not send it to the new one, and its process waits for a click for up to 30 minutes; the report stays on the page Problems.
- **Smallest repair:** In notice.show watch the owner of org.freedesktop.Notifications (Gio.bus_watch_name). If it changes within on_screen seconds after Notify and no answer came, send the same notice once more, and call on_sent only after that time or an answer.
- **Test:** UNIT with the stand-in for Gio: Notify answers, then the name loses its owner after 1 s and gets a new one: a second Notify, one mark. VM: kill plasmashell with signal 11 one second after the notice appears.
- **Seen in:** Ran dev's whygame._tell in the base's userland (overlay on the base) with a stand-in for the service: '[1.3 s] service old took: Hades closed right away', '[2.3 s] service old dies', '[4.1 s] service new is there', nothing taken by the new one, '[16.7 s] game: returned; counts as told at: [1.3]' (the wait for a click was set to 15 s for the run). Cause: src/tgos/dashboard/notice.py:308-309 subscribes to ActionInvoked and NotificationClosed only, and on_sent() runs right after Notify. For the graphics card on_sent is graphics.note(), so neither the next login nor the game's own report tells it again (notify is 'not f.graphics_told', src/tgos/whygame.py _graphics). D-386 decides 'told when it was on the screen' and does not name this case. v0.1.10's notice.show has the same two signals, used there for the notices at the login and about updates; the messages about games and the card are new. Correction: a stop of the card is told only 6 s or more after it (Card.look, graphics.SETTLE), so a desktop that goes down with the card is mostly back or gone by then. That Plasma forgets its list at a restart was not run.

### CR-70 If the kernel's line about full memory gets a journal time more than two seconds after the game's end, it is ignored

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** The kernel ends the game's own process because memory is full. On the overloaded PC the kernel's line gets a journal time 3 or more seconds after the time at which Steam logged the game's end.
- **What happens:** TGOS drops kernel lines later than two seconds after the end that Steam logged, also when the line names the game's own process. Then no notice comes and nothing is saved, although the proof is in the journal.
- **Smallest repair:** Accept a 'Killed process' line up to about 60 s after the end if its number is one of the game's own (s.pids, not a Flatpak); the short limit stays for all others. That needs no new field of the journal.
- **Test:** UNIT: a line with the game's pid 3 and 6 s after Steam's end line gives the memory message, and the same line with a foreign pid does not. VM under memory pressure: compare the line's journal time with its _SOURCE_BOOTTIME_TIMESTAMP.
- **Seen in:** Ran dev 59f3635f with 'Out of memory: Killed process 5000' (Steam's own pid for the game) at different journal times. -1, 0, 1 and 2 s after Steam's end line: 'the PC ran out of memory', notify True. 2.4, 3 and 6 s: nothing saved, no notice. With code 0 `tgos why` then says 'It left no error and no crash report, so it looks like a normal end'; with code 137 it says '... Steam's Stop button, or by the system because the memory was full', so the claim is overdrawn for that code. Code: src/tgos/whygame.py:67 (AFTER = 2), 929, 937-938. The base's journal has the kernel's own time (_SOURCE_BOOTTIME_TIMESTAMP and _SOURCE_MONOTONIC_TIMESTAMP are in its libsystemd-shared). Not shown: that the journal ever falls so far behind Steam, whose own log line comes late on the same overloaded PC; no lab log measures it. The check runs from 6 s after the end on (SETTLE, line 47), so a line that arrives 20 s late cannot reach the notice, only a later `tgos why`. Not in v0.1.10.

### CR-71 If the journal does not answer within 20 seconds, TGOS gives up at once and blames the account in the report

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** The PC is slow after a crash (a large crash file being written, full memory, slow disk), and journalctl needs more than 20 seconds for the list of crashes.
- **What happens:** journalctl runs into the limit, the search is not repeated, and the reason (crash, memory, graphics card) is missing. The report's section Details then says 'This account couldn't read the system's list of crashes.'
- **Smallest repair:** Catch subprocess.TimeoutExpired apart from the other failures, wait about 30 seconds and ask again, twice at most. If it still fails, write 'The system's list of crashes didn't answer in time.'
- **Test:** UNIT: a stand-in that raises TimeoutExpired once and then answers with a crash record: the crash is told. With a permanent timeout: words about time, none about the account.
- **Seen in:** Ran whygame.check with a stand-in journalctl that raises TimeoutExpired once and would then have given a crash record. Code 1: the notice says 'closed after 20 seconds with an error (code 1)', and Details has the sentence about the account. Code 137: 'Dota 2 ended after 20 seconds: nothing to explain.' and no notice. gamelogs.py:598-604 turns every failure into Crash(None), and graphics.kernel_rows into None. The claim is overdrawn: the sentence stands only in the report's Details, not in the notice, and it says 'couldn't read', not 'may not read'. The path is on purpose and tested, because it never says 'no crash' (tests/test_why_game.py:251-259, with a TimeoutExpired). That a real journal needs more than 20 seconds for this query was not shown.

### CR-73 All games without a Latin letter or a digit in their name share the ten report places of one game

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** A player has several games whose names are only in Chinese, Japanese, Korean or Cyrillic letters, and one of them closes at its start ten times.
- **What happens:** Such names leave nothing in the report's id, so these games count as one: ten reports of one of them delete the older reports of the others, although 40 places are free. Two of them that end in the same second write the same file, and the first report is lost.
- **Smallest repair:** Where nothing of the name is left in make_id(), use a short hash of the name as the ending. That also covers the reports about other programs.
- **Test:** UNIT: tests/test_problems.py with four such names and ten reports of one of them, and two of them in the same second.
- **Seen in:** Ran problems.save from the copied dev code: three games with Chinese and Cyrillic names, one report each, then ten of a fourth: '10 [only the fourth]'; the same with Latin names: 13 reports of all four. Same second: ids equal, one report left. src/tgos/problems.py:82-87 (make_id) and 286-292. The code's comment 'the game where its name has Latin letters' and tests/test_graphics.py:1142 show that the empty ending is known, but no document names the loss. 8xclf8 uses the same make_id for reports about programs. Not in v0.1.10.

### CR-74 On a full home folder the note of crashes already told is emptied, and a new crash is told at each login

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** The PC crashed, the home folder is full, and the player logs in several times in the week after it.
- **What happens:** If a crash was saved and the disk is full when its notice comes, the list of told crashes is emptied, and the same notice returns at each login until there is room or a week is over. The repetition comes from not being able to note the new crash; the emptying only adds that older crashes count as news again, and that the daily limit for games that always crash on closing is lost.
- **Smallest repair:** Write crash-told with a new file and a rename, as graphics.note() does, to keep the old list. The session's runtime folder does not help, because it goes away with the logout; to end the repetition, the notice could say that the disk is full, which is what the player has to repair.
- **Test:** UNIT: let the write fail after the opening: the old ids are still there. By hand or in the lab as root: a small btrfs filled to the last block, two calls of crash_main.
- **Seen in:** Run on a real btrfs of 300 MB (made with the base's mkfs.btrfs) filled to the last block. A new crash, then a login: 'not noted, so the next login says it again ([Errno 28] No space left on device)', 'crash-told holds 0 bytes', a notice at each of 4 logins; game-told: []. src/tgos/dashboard/notice.py:559, src/tgos/whygame.py:1292. Corrections, run too: if all crashes were told before the disk was full, nothing is written and the file stays (0 notices, 60 bytes). With a new file and a rename the old list stays (60 bytes), but the new crash is still told at each login (1, 1, 1). By D-020-like reading of the units: with no free block the report of the crash cannot be saved either and waits in the firmware (evidence/fixes/mid-game-crashes/README.md:26, 54), so there is no notice at all unless the disk fills up after the report was written. The branch for the general notice already writes game-told by a rename (whygame.py:1329-1336 there); crash-told is unchanged.

### CR-75 After a second Steam program is started and closed, TGOS no longer listens for a stopped graphics card during the first one

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** Two Steam programs at once: the main game, or a tool such as Wallpaper Engine or OBS, was started first. A second one is started and closed again while the first goes on. Then the graphics card stops.
- **What happens:** Game A runs, B is started and closed, and A goes on. The watcher then takes A for a leftover of a launcher that died and closes the kernel's log, so the message during the game about a stopped card does not come until another program is started; the report after A's end still works.
- **Smallest repair:** Let an ended start rule out an older one only if that one is in another log, or if the same log shows a new start of Steam after it. In one log of a living Steam, take the last start without an end.
- **Test:** UNIT: start A, start B, end B, then the lines of a stopped card: a notice for A. test_which_game_runs has to keep its case of a Steam that died before the login, and its last line changes.
- **Seen in:** Own run on a copy of dev: 'after A: 5 after B: 6 after B ended: None', A still in the log's running list, kernel log closed: 1, then the lines of a stopped card: no notice for A. Both ends are still handed over (['6', '5']). Code: src/tgos/whygame.py:1127, 1131-1136. The rule is on purpose and is held by tests/test_graphics.py, test_which_game_runs ('the other one began before one that has ended'); no known issue names this side of it. It needs a second program that is closed again and a card that stops in the rest of the same game.

### CR-77 When another program crashed 200 times or more during a game, TGOS says that this account can't read the list of crashes

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** While a game runs, a small background program of the same account crashes in a loop and leaves 200 or more crash records. Then the game ends with an error code, or crashes itself.
- **What happens:** The search reads the newest 200 crash records of the account. If none of them is the game's, the player reads that the account couldn't read the list, although it was read and was only too long.
- **Smallest repair:** Give Crash a mark for 'there were too many', and say then: 'Another program crashed so often in that time that TGOS couldn't look through all of it', with its name from the rows that were read.
- **Test:** UNIT: a stand-in journal with 250 records of another program and none of the game: no words about the account's rights, and the other program is named.
- **Seen in:** Run on dev with a stand-in journalctl that honors --lines=200. 300 records of another program: Crash(signal=None). The command then says 'It left no error, but this account couldn't read the system's list of crashes.', and a report about an error code has 'This account couldn't read the system's list of crashes.' 199 other records: Crash(signal=0), correct. Overdrawn: when the game itself crashes at its end, its record is among the newest and is found although 300 others lie before it (Crash(signal=11)). It is missed only if 200 other records come after it. Code: src/tgos/gamelogs.py:62, 598-600, 625-626; src/tgos/whygame.py:783-784, 1402-1403.

### CR-78 Crashes of system services (Bluetooth, network) are told to nobody, and no text says that they are left out

low, rare, read in the code, about a part that is being built

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** bluetoothd, NetworkManager, TuneD or another service of root crashes while a game runs, or a program crashes that was started with administrator's rights. The controller drops out, or the connection goes for some seconds.
- **What happens:** TGOS asks systemd only for crashes of the person's own account, so a crash of bluetoothd or NetworkManager is in the journal but in no report. After the game tgos why says that it looks like a normal end.
- **Smallest repair:** Decide it in the record of the general notice. The smallest step is a sentence in KI-431 and on the page Problems: 'Crashes of the system's own services, such as Bluetooth or the network, are not listed here.'
- **Test:** VM: kill -SEGV bluetoothd and NetworkManager while the stand-in game runs, as an administrator and as an ordinary account: what the journal shows to each, what TGOS says, and whether the service runs again.
- **Seen in:** Ran crash_of and looked at its question to journalctl: ['MESSAGE_ID=fc2e...', 'COREDUMP_UID=0'], the caller's own number (run as root here; gamelogs.py:600). For a game that ended with code 0, tgos why says 'It left no error and no crash report, so it looks like a normal end'; 'nothing to explain' is only the line of the check in the journal. No other program of TGOS reads such records: tgos-crash-report is about the whole PC. KI-419 (c) says that other accounts' crashes are left out on purpose, and KI-431 (l) names Steam and the desktop, but neither names system services. Corrections: only NetworkManager is started again by systemd (NetworkManager.service:15). In bluetooth.service Restart= is commented out (line 12) and tuned.service has none, so Bluetooth comes back only when a program asks for it over D-Bus; 'was started again' could be false. Not run with a real service.

### CR-81 A game's crash just before a crash of the whole PC is not linked to it, and its report can be lost

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** A failing graphics card or memory first ends the game, and 5 to 30 seconds later the PC freezes or restarts by itself.
- **What happens:** TGOS saves the game's report without waiting for the disk, about six seconds after the game's end at the earliest. If the PC dies soon after, the report can be missing, and the message about the PC at the next login does not mention the game.
- **Smallest repair:** Pass sync=True to problems.save in check(): two small files, one line of code. To join the two events, crash_notice_for or the report can look for a crash record of the last minute before the end and add one sentence: 'Half a minute before that, X had crashed.'
- **Test:** UNIT: check() calls fsync for a crash report. VM: crash a stand-in game, reset the VM 10 s later, log in: the game's report is there. If the events are joined: one message that names both.
- **Seen in:** Counted os.fsync while running whygame.check: 'crash of a game fsync calls: 0', also for a game that ended because of the card; the card's own message in the game: 'fsync calls: 2'. whygame.py:1259 calls problems.save without sync, graphics.save uses sync=True. image/files/usr/libexec/tgos/tgos-crash-report asks the journal only for the last record and the kernel's reason (lines 603-615) and has no word about coredump records. The crash record itself survives: the base's systemd-coredump wrote it with PRIORITY=2, and journald.conf(5) says that journald syncs at once after such a record. Already joined today: a stop of the graphics card and a crash of the PC soon after it are told as one event (graphics.after_a_login; D-385, item 6). The loss of a report at a power loss was not run.

### CR-82 The time zone changes during a Steam game, or the game runs through the repeated hour: no report and no notice

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 358 (E-810)
- **When:** The PC's time zone changes while a game runs (a laptop on a journey, automatic time zone), or the game is started in the hour before the clocks go back and crashes in the repeated hour.
- **What happens:** The watcher names the start by a number of seconds, and the check works that number out again from Steam's local time. If the zone changed, or the repeated hour has passed meanwhile, the numbers differ and the check ends with 'the launcher's log has no such start of a game'; only the journal has a trace.
- **Smallest repair:** If no start has exactly that time, take the last ended start of that game whose time differs by a whole number of quarter hours, at most a day, and write the report. That needs no new name for the units.
- **Test:** UNIT: hand a start over with TZ=UTC and check it with TZ=America/New_York on the same log; and a start at 1:30 that ends 70 minutes later on the night when the clocks go back. A report is saved in both.
- **Seen in:** Ran a scratch folder: watcher with TZ=UTC, check with TZ=America/New_York: 'rc 1 | tgos why: the launcher's log has no such start of a game | []'; the same for Europe/Berlin to Europe/London; without a change: rc 0 and a message. Ran dst.py with a made-up clock (America/Chicago, start at 1:30 before the clocks go back): 20 minutes long: report saved; 70 minutes long: rc 1, nothing saved. Code: whygame.py:1239-1242 compares int(s.start) with the number in the unit's name; gamelogs.py:107-116 converts the local time anew. KI-431 (e) and the record's limits name only times that are off, not the missing report.

### CR-84 On a nearly full disk an ordinary account is told that no crash was recorded, although TGOS could not look

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in part in pull requests 358 and 380 (E-810, E-815 to E-819); the rest is left on purpose
- **When:** The disk has less than 64 MB free at the start, so tgos-journal-room keeps the journal in memory for this start. An account without administrator's rights, a child's for example, plays a game that crashes.
- **What happens:** In a start with less than 64 MB free the journal stays in memory, where only administrators may read it. An ordinary account that has older logs on the disk, which is the usual case, gets an empty answer without an error, so a crash of its game counts as a normal end; an account without older logs gets the right answer, that TGOS could not look.
- **Smallest repair:** Before crash_of() (or crashes() on the branch) says 'none', check whether /run/log/journal/<machine id> exists and this account cannot read it: then return Crash(None), or None. The folder is gone once the journal is on the disk, so its presence is the sign.
- **Test:** UNIT: run() gives 0 and no lines, with an unreadable /run/log/journal/<id> given as a parameter: Crash(None); without the folder: Crash(0). Container: the base's journald without the flush, one older user journal on the disk, and journalctl as an ordinary account.
- **Seen in:** Run in a chroot of the base with its own journald and journalctl (systemd 262), as an account without rights. Journal in memory and older logs of this account on the disk: root sees the new record, the account's journalctl ends with 0 and shows only the old one, and crash_of() of dev gives 'Crash(signal=0, earlier=0.0, at=0.0)', so 'none is recorded'. Journal in memory and no older log of this account: journalctl ends with 1, 'No journal files were opened due to insufficient permissions', and crash_of() gives 'Crash(signal=None ...)', which is right; the follower ends with 1. Journal on the disk: 'Crash(signal=11 ...)'. src/tgos/gamelogs.py:603 and 627; image/files/usr/libexec/tgos/tgos-journal-room (exit 75 below 64 MB on btrfs). The branch for the general notice has the same gap: crashes() gives ([], True) for an empty answer with 0. D-198 names the lost log, not this.

### CR-85 If the waiting journalctl ends by itself three times in one login, TGOS stops listening for a stopped graphics card, without a word

low, rare, shown by a run, new since 0.1.10

- **When:** A long login, weeks on a PC that only sleeps. The waiting journalctl beside a game ends by itself three times: closed for lack of memory, or by a damaged journal file.
- **What happens:** After the third end the count stays at 0 for the life of the watcher, also for the next game, and nothing is written to the journal. The check after a game's end and the one at the login still work.
- **Smallest repair:** Set the count back to 3 in NewLines.close() when the game ends, and print one line to the journal when it reaches 0. A general notice that follows the journal needs its own rule: end with an error, so that systemd starts it again.
- **Test:** UNIT: a stand-in that ends three times during one game and works in the next: the next game is listened to, and one line was printed.
- **Seen in:** Own run on a copy of dev with a stand-in for journalctl: 'started 3 left 0', and in the next game, with a stand-in that works, still 'started 3 left 0'; six ordinary closes at a game's end do not count (started 6, left 3). Code: src/tgos/graphics.py:295, 306, 321; tests/test_graphics.py, test_a_follower_that_ends_is_not_started_for_ever, wants a limit but does not ask about the next game. One named trigger does not hold: if the kernel kills journalctl for lack of memory, systemd's default OOMPolicy=stop ends the whole unit tgos-game-watch, and its Restart=on-failure starts it again after 30 s with a fresh count (read, not run). What is left is a journalctl that fails by itself, for example on a damaged journal file; none was seen.

### CR-87 A crash that was saved while the clock was years ahead stays the first report on the page Problems

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 380 (E-815 to E-819)
- **When:** The PC crashed once while its clock was years ahead, for example in 2035. The clock is right again, and later crashes are saved with the right date.
- **What happens:** The report with the date in the future is always the newest by its name, so it stays opened at the top and the clean-up never takes it, until that date has come and 90 days have passed. Newer real crashes stand below it.
- **Smallest repair:** In read_all(), sort a report whose time lies more than a day ahead of now by the time at which its file was written. In tidy(), count its age by that time too.
- **Test:** UNIT in tests/test_crash_report.py: one crash nine years ahead, then two with the right date: the newest real one is first in to_show(), and tidy() removes the other after 90 days.
- **Seen in:** Run on dev with tgos-crash-report's real collect() in the project's test bench: one crash with a clock nine years ahead, then 13 crashes 30 days apart. In every one of the 13 looks to_show()[0] was 'system-crash-20351220T213854Z', and the newest real crash stood second, for example 'system-crash-20271217T213854Z' in the last look. tidy() keeps the ten newest by name and deletes by age (image/files/usr/libexec/tgos/tgos-crash-report:735-755); src/tgos/problems.py:239 sorts by the time in the file. src/tgos/dashboard/app.py has no button that removes a report. The page does show the date '2035-12-20 21:38' under the title. Nothing is lost and the notice is not affected. evidence/error-messages/README.md:145 covers only that such a start deletes no reports.

## Checked, and nothing to do

- CR-03 After a logout or shutdown no notice comes at the next login, but `tgos why` without a name can still name a program that crashed in that shutdown (handled): 8xclf8 src/tgos/whyprogram.py, class Programs: `journalctl --follow --lines=0`. tgos-game-watch.service has PartOf= and After=graphical-session.target, so it stops before that target does; the base's plasma-workspace.target is Before=graphical-session.target (read, no real logout was run). We ran a real systemd-journald (255) in a namespace of its own, wrote a Discord record with signal 6, then sta
- CR-14 One failure ends five programs: grouped into one notice by the branch being built; it does not wait for the driver's last word (handled): Not on dev: whygame.py:1165-1171, run with an amdgpu reset and no game: 'log read 0 times, told []' (partly on record: KI-338 (b), KI-431 (l)). The branch origin/claude/project-thread-8xclf8 (cb7ebf68, not merged) builds the grouping, src/tgos/whyprogram.py: SETTLE 6 s, LONGEST 30 s, together(), around(), limits per program and per ten minutes. Run there: an amdgpu reset and five programs without 
- CR-62 A crash that ends the whole session, without a stop of the graphics card, is not told at the next login (covered): docs/known-issues.md KI-431 (l), accepted: 'a crash of Steam or of the desktop itself ... not told as such'. The claim's own example is handled: after a reset of the card that ended the desktop, the next login says 'The graphics card stopped responding before this login', with 'That can be why the desktop closed' (graphics.py:419-429 and 463-509). Ran tests/test_graphics.py -k login_after: 2 passe
- CR-80 Windows programs outside a watched launcher mostly leave no crash record: the text being built says where to look then, but does not name Windows programs (handled): The general notice being built (origin/claude/project-thread-8xclf8, cb7ebf68) already says it. src/tgos/problems.py:51 ABOUT: 'A game from another launcher, like Heroic or Lutris, shows up here when the system recorded a crash: else look for a log in the launcher itself.' `tgos why battle.net`, run on that branch without a record: 'There's no closed game and no crashed program called "battle.net"
- CR-39 Asked why Discord closed, 'tgos why' tells about the last game: true on dev, answered on the branch for programs (handled): Ran one stand-in home with a game that ended 13 minutes ago and a crash record of Discord 5 minutes ago. dev (59f3635f): '$ tgos why -> 0 "Civilization VI" closed after 100 seconds ... looks like a normal end', '$ tgos why discord -> 1 There's no start of "discord" in the logs'. Branch at cb7ebf68: both commands print '"com.discordapp.Discord" crashed ... It hit an error at 17:55 and had to stop.'
- CR-19 Heroic: old ends were told when its log folder came back; repaired on the branch since (handled): Ran the same script on both states, with 12 games that ended 20 to 240 days ago. d7287d6b: 'crash away handed over 12 notices 12', 'crash restore handed over 12 notices 12', 'crash copyone handed over 1 notices 1'. But 'silent14s' and 'evening' logs: handed over 12, notices 0, so the claimed 12 notices came only where each last start had crashed. acefd9ea and the newer tip f4265710: handed over 0 
- CR-24 One odd line in one Heroic log ended the watcher for all launchers: repaired on the branch (handled): True for the branch as it was at d7287d6b (17:22), run with the real command: `tgos why --watch` and `tgos why` ended with 'JSONDecodeError: Invalid control character at: line 1 column 10' and exit code 2; a zero byte in 'Installed in:' ended `tgos why` with 'ValueError: scandir: embedded null character in path'. Repaired in the branch's next state acefd9ea (17:49, marked unfinished): heroic_start
- CR-63 A restart of the screen reader by systemd's watchdog is not told as a crash (handled): The base's orca.service has WatchdogSec=10 and Restart=always, as claimed. Ran whyprogram.crashed() of origin/claude/project-thread-8xclf8 with a record of orca.service, signal 6: 'None | it ran in the background, in a terminal or in a container'; the same for Orca under plasma-kaccess.service. Its pattern UNIT needs app-... or dbus-..., and its test test_what_runs_out_of_sight_is_not_told covers 
- CR-83 Crashes of Android's system programs in Waydroid are not told as the player's (handled): Ran whyprogram.crashed() of 8xclf8 with a record of surfaceflinger, the player's own account number and no COREDUMP_USER_UNIT: 'None | it ran in the background, in a terminal or in a container'; the branch's test_what_runs_out_of_sight_is_not_told has the empty unit too. dev: crash_of for a Steam game and for Fortnite with such a record in their last second gives signal 0. The premise holds (the b
- CR-33 A TV that shows the same picture does not hold TGOS's notices back (handled): Ran the base's own KWin and Plasma 6.8.4 with two virtual outputs in a container (overlay on the base) and read `Inhibited` with busctl. Extended: 'b false wl_outputs=2'. After `kscreen-doctor output.Virtual-1.mirror.Virtual-0`: 'b false wl_outputs=1', replication source set. Same position without mirroring: 'b true wl_outputs=2'. The default WhenScreensMirrored=true is right (notifications_
