# Messages about crashes and errors: 159 cases that went well, 130 findings, and the repairs (E-760, E-762, E-763)

For version 0.9. Decisions: [D-385](../../docs/decisions.md#d-385) to [D-389](../../docs/decisions.md#d-389).

On 2026-12-24 we went through every message with which TGOS tells a player that something went wrong: a game that closed, the graphics card, a crash of the PC, a full memory, updates, disks, keyboards, the page Problems, and the commands.
We looked for three things: does the message come, is it true, and does the reader know what to do afterwards.

**Level.** UNIT for everything, if a line does not say otherwise. The programs ran in a container, with made-up logs, reports and notes, and with stand-ins for `rpm-ostree`, `bootc`, `pkexec` and the PC's hardware. Some parts were the image's own: `uupd`, `skopeo`, `just`, `bash`,
and for the notices the whole desktop, Plasma 6.8.4 ([below](#on-the-images-own-desktop-e-762)). One case ran in a small system in QEMU (VIRTUAL). **Nothing of it has run on a real PC [UNTESTED].** [The runs on a whole PC in a VM](vm/README.md) are E-761.

## In numbers

| Area | Handled well | Findings |
|---|---|---|
| Closed games: is the end noticed? | 18 | 12 |
| Closed games: the words | 18 | 18 |
| A crash of the whole PC | 17 | 16 |
| The graphics card, and a full memory | 15 | 14 |
| Updates and the way back | 16 | 14 |
| The other notices, and several at once | 16 | 12 |
| The dashboard | 21 | 18 |
| The commands and the help page | 24 | 18 |
| On the image's own desktop | 14 | 8 |
| **Together** | **159** | **130** |

Of the 130 findings 21 were high, 67 medium and 42 low; 128 were shown by running the program, two by reading. The areas overlap: several faults were found from two sides, so there are about 120 different ones.

## What was handled well

These cases gave the right answer before anything was changed. "Read" means that the code was read and not run.

**Closed games: is the end noticed?**

- No notice for: Steam's Stop button after 20 seconds and after 10 minutes, a game without an anti-cheat that is quit after 30 seconds, an evening of two and a half hours, "Play again" three or five seconds after the end, Steam's own installing step before a first start.
- The end is told once although Steam's log was moved, copied away and emptied, ends in half a line and 3,000 zero bytes after a power cut, holds 20 MB of other lines, is a folder, or goes away and comes back.
- The reason still comes with a damaged list of libraries, without `journalctl`, and when the folder for reports cannot be written.
- Two games at once get a notice each, with their own reasons. Five crashes in a row are held back while the next start runs. A helper that crashes early in a long evening is not called the game's crash.
- 624 made-up evenings with lines in wrong orders, half lines and wrong codes: no error of the program, no broken sentence.
- Lines about the memory next to lines about the graphics card: the card is not blamed. The crash record is there before TGOS looks (read).

**Closed games: the words**

- All 124 titles of the game list, each as blocked, crashed and unexplained: whole sentences, no empty name.
- Easy Anti-Cheat's own words go before every guess. Unknown numbers are quoted and not explained. Once it has loaded, nothing blames it any more.
- A message or a crash of another start of the same game is not used, nor is one from before a change of the clock.
- What only TGOS asks for is never given as the reason, and a failed check is not the reason for a game that does not run on Linux. In a virtual machine the machine itself is named.
- The warning about BitLocker stands wherever the BIOS settings are advised, and is never cut off.
- 5,000 mixed cases: no error of the program; the only fault was the length.

**A crash of the whole PC**

- Windows for three days in between, six days without a login, two crashes 40 seconds apart, a hang at the shutdown, a crash two minutes after an update: each told as what it was, once.
- Five crashes in a row: three reports, then the restarts end, and the notice says so.
- 3,000 damaged crash logs: no error, two milliseconds at most.
- Crashes of eleven kinds (graphics, Wi-Fi, USB, disk, a stuck processor and others): all kept, with the right reason or "other".
- An error that the PC survived, one in the shutdown, one without a known version: listed, no wrong notice. Two accounts are told once each.
- The password for the disk and the waking from hibernation do not look like a crash (read).

**The graphics card, and a full memory**

- 28 real orders of lines of the four drivers in all three messages, and 4,000 random mixes: the state was right each time, no error, always a title.
- Lines that look alike and are harmless give no message, and neither does a browser's stop. With two cards the one that did not come back is told.
- A stop that was told during the game is not told again at its end.
- A full memory in another program's group is not the game's end. An account that may not read the log gets no claim about the card.
- KDE's own notice for other programs and `systemd-oomd`'s limits are as our records say (read).

**Updates and the way back**

- An update that starts, one that dies at each start with the power cut at five moments, one that fails its check, one that GRUB cannot load, an older one, a full disk: each told once, with the right version.
- An older entry chosen by hand in the boot menu stays silent.
- The page is right for a daily update that is off, stopped, waiting or running, and `0.9.0` comes after `0.1.10`.
- The rule for signatures comes back when the file is missing. A damaged list of skipped versions is told.
- The image's own `uupd` with a metered connection does not fail, and TGOS's steps run.

**The other notices, and several at once**

- No notice when all is well, for a virtual TPM, or for a mere hint, in about 32 states of the PC.
- A desktop that is ready only after 45 seconds still shows the notice at the login.
- A crash, an update, a failed check and a failing disk in one login do not contradict each other.
- The dashboard tells a missing, a broken and a failed check apart.
- The name of a keyboard cannot leave its quotation marks (read). A disk that sleeps raises no alarm.

**The dashboard**

- No report, one, forty; light and dark; a window of 480 by 800; very long names: all readable, newest first.
- Damaged reports beside good ones: the good ones are shown. A report from the far future is refused.
- A status that is torn, empty, old or from another start is never green, and always comes with "Check now".
- A closed password window, a wrong password, a refused restart: each has its own message.
- Nothing in a report can be clicked or run. 7,144 changed statuses: 23 failed, all with values that only the administrator can write.

**The commands and the help page**

- Wrong options, no administrator's rights, no TPM, no UEFI, a missing game list: one clear sentence and the documented exit code.
- `tgos attest` against eleven kinds of broken servers and answers: one line, no program text.
- Steam's files as garbage, 60 MB large, or as a pipe that never ends: no hang, 0.35 seconds.
- Other languages, narrow terminals, no home folder: readable.
- `ujust tgos-updates` without internet, during an update, with "no" at each question: nothing is changed, and it says so.
- The names of buttons and files on the help page are those of the code.

**On the desktop:** [below](#on-the-images-own-desktop-e-762).

## What was found, and what changed

### High

| What a player saw | What happens now |
|---|---|
| The system closed the game because the memory was full, and nobody said so. TGOS had read the line and thrown it away; in short starts it blamed the anti-cheat | "Game X closed after 2 hours: the PC ran out of memory" |
| A game without an anti-cheat that crashed at once got no notice | A crash in the first two minutes and an error in the first minute get one for every game |
| The title said "closed right after it started", the reports had 250 to 890 words and the reason up to three times | The reason stands in the title; one paragraph, "What you can do", "Details" |
| The notices about a crash or an error did not say what to do; advice about the BIOS was in technical words and stood there twice | Each notice has one thing to do; the BIOS settings are explained once, with BitLocker's key first |
| A graphics card that needed more than about 12 seconds to come back was called gone: "restart the PC" | The message waits for the driver's last word, up to 70 seconds |
| With the card still broken after the game, the notice did not say to restart; with the card back, it did not say to just go on | Both are said |
| On a Ryzen the kernel writes why the PC went off, and TGOS said that nobody can tell | The reason is told; heat and a hardware error get a notice ([D-389](../../docs/decisions.md#d-389)) |
| "This PC stopped without being shut down" had no advice, and the time at which the PC had been switched on | The time of the last line in the journal, and what to do |
| Updates could fail for weeks, and nobody was told | A notice after two weeks, with the reason and the step ([D-387](../../docs/decisions.md#d-387)) |
| With the TPM off, the notice at the login said that Secure Boot and others were "not met" too | Only what failed by itself is named |
| After a restart the page still said "Save what you can, and restart the PC" | "This is over: the PC has been restarted since then", above the steps for the next time |
| Games on a sleeping disk were gone from the page Games without a word | "Your games couldn't be read in time", with "Try again" |
| `ujust tgos-why` failed for every name of two words | A name may have several words |
| The notice about a crash was lost when a game filled the screen, and TGOS noted it as told | It waits, and counts as told when it was on the screen ([D-386](../../docs/decisions.md#d-386)) |
| The notice about a dying disk was on the screen for five seconds and then nowhere; those at the login and about updates left as quickly | They stay for a minute or until they are closed, and stand in the desktop's list |

### Medium and low

**Closed games** (`tests/test_why_game.py`)

- A crash after more than five minutes is kept for the page Problems. A game that was open when the PC went off is told as that.
- A quit with an error code says "If you closed it yourself, nothing's wrong." A crash of a game from Epic's launcher is found also when systemd names the launcher.
- New reasons: the drive is gone; the PC had just woken up; another program was closed for lack of memory just before.
- The advice fits games that were added by hand, and games made for Linux. A game that starts itself again, or that Steam found running, is not told with a wrong length.
- Failed checks stand only in notices in which they are the reason. A notice no longer said that the IOMMU is off and that all checks passed. "Doesn't open on Linux" is no longer said of a game that had run for four minutes.
- `tgos why NAME` without a match says what it looks at, and where the saved reports are.

**The graphics card** (`tests/test_graphics.py`)

- A second message in the same start of a game, if the card had come back and is lost later. No second message about a stop that ended in a crash of the whole PC.
- The message fits when all programs have lost their picture, not only the game.
- Another program's error is no longer called the likely reason for the game's end, and a restart of the whole card is no longer said to have had nothing to do with it.
- The advice begins with ray tracing and frame generation. The login looks back a week, not a day. One stop is one entry on the page Problems, not two.

**A crash of the PC** (`tests/test_crash_report.py`, `tests/test_crash_notice.py`)

- A hardware error is told also when an ordinary crash came after it. A crash of another Linux on the same PC is told as that.
- With an empty clock battery the notice comes all the same, and one start with a clock far ahead no longer deletes the reports.
- The parts of the system have names that say what they are for ("the graphics driver (amdgpu)"). The advice fits the reason: full memory, a drive, heat, an overclock.
- The notice says what to do when the next crash will not restart the PC. A crash log that cannot be read is no longer called a power cut.

**Updates** (`tests/test_failed_updates.py`, `tests/test_edge_recovery.py`, `tests/test_ask_first.py`, `tests/test_update_source.py`)

- The way back is noted and told also when its first starts are cut short. "Going back" does all of it or nothing, and answers in words.
- A loaded update is told once. Bazzite's daily warning about an old version waits for 90 days (tried with the image's `uupd`: silent at 40 days, a warning at 100).
- The page says why the last update did not work, what to do with a full disk or a full `/boot`, how to take a skipped version, how to end a hold, and that the update service is switched off.
- A damaged rule for signatures is replaced by the image's own ([D-388](../../docs/decisions.md#d-388)). A failed start-up check is told. A change of one's own that did not start is no longer called an update.

**The other notices** (`tests/test_login_notice.py`, `tests/test_show_notice.py`, `tests/test_disk_health.py`, `tests/test_twin_disk.py`, `tests/test_keyboard_notice.py`)

- A disk that was once too warm is no longer reported as failing at every login. The disk's notices are tried seven times. Disks have names that a person can find: "EXAMPLE HDD 1TB (sda)".
- "This PC's security check didn't finish" is said, not left to silence.
- The advice about a keyboard stands before its name, which could push it off the screen. A gaming mouse is no longer called a keyboard.
- A drive for games with less than 1 GiB free is a problem and not a mere note.

**The dashboard** (`tests/test_dashboard_window.py`, `tests/test_problems.py`, `tests/test_dashboard_simple.py`)

- "Copy this report" at every report. "How to do it" explains Konsole, the blue screen and the BIOS settings on the page Problems too, and "Reporting it" says where.
- A new report comes onto the open page, and an opened one stays open. Damaged reports are counted in a sentence, without program text. A full disk is told, with what to do.
- While a check runs, the page says so. An error in the dashboard itself opens a small window that says so.
- The switch for the notices says that it covers those about the graphics card too.

**The commands** (`tests/test_command_line.py`)

- No program text in the terminal: an unexpected error is one line and exit code 2, never the 1 that means "not met". A "no", a closed password window and a typo no longer end with "error: recipe ... failed".
- `tgos mode protected` restarts nothing if the next start would not be protected, and names the command that repairs it.
- `tgos status` ends with the answer. `ujust tgos-updates hold` names the short way back. A mistyped mode asks for no password. A refused restart says to wait.
- A mistyped key is no longer an "invalid signature", and signs of a verifier that could control the terminal are written out.

**Do the new tests fail on the old code?** Yes: 117 of the crash tests, 54 of the tests of the graphics card, 70 of the 85 new cases for the commands (the other 15 hold what must stay), 25 of the dashboard, each new test of the closed games, and all new ones about updates but four, which guard against saying too much and hold on both.

## What was left, and why

| What | Why |
|---|---|
| The file system finds damaged data, and nobody is told | It needs a program that remembers the last count, and first an answer about a fault of the kernel ([KI-425](../../docs/known-issues.md#platform-limitations)). Repaired later, also for 0.9: [E-790](../disk-errors/README.md) |
| A game that `systemd-oomd` closed gets no notice. `tgos why` names both possibilities: a Stop button, or the full memory | We never saw its line on a PC ([KI-426](../../docs/known-issues.md#platform-limitations)). *Later:* for a game of Steam's TGOS reads systemd's own record of it ([E-953](../fixes/memory-and-card-reasons/README.md), UNIT) |
| Games of Heroic, Lutris and Bottles are not watched | Each writes a log of its own kind, and none an exit code ([KI-305](../../docs/known-issues.md#platform-limitations)). [What it would take](../why-game-quit/other-launchers.md), after 0.9: E-792 |
| Bazzite's monthly warning on PCs with added packages | `uupd` asks another program there ([KI-427](../../docs/known-issues.md#platform-limitations)). Repaired later, also for 0.9: [E-791](../stuck-updates/README.md) |
| The greeting in the terminal after a failed check | Bazzite's text; the desktop says it in plain words ([KI-430](../../docs/known-issues.md#platform-limitations)) |
| A notice for a crash after a longer time of play | Some games crash whenever they are closed. The page Problems has the report |
| A sentence about the graphics card in the notice about a crash | The page Problems has both reports |
| The name of the program that the driver named, at the login | It stays out for the reason of [D-378](../../docs/decisions.md#d-378) |
| The length of a game without the hours in which the PC slept | A larger change; the title names the waking |
| "Bad updates can't be undone right now", proposed for the notice about a failed check | It is not true: an update's starts are still counted then |

Smaller ones are in [KI-431](../../docs/known-issues.md#platform-limitations).

## What independent reviewers found in the repaired version (E-763)

When all repairs were in one version, five independent reviewers tried to break it, each in another part, and ran the programs with cases of their own. They held 63 further cases for well handled and reported 50 findings, 8 of them high. A few name the same fault.
All are repaired but the ones in the table above. A further reading for words that sound unsure without a reason ([D-390](../../docs/decisions.md#d-390)) gave 22 changes.

| Part | Findings | The most important ones, and what happens now |
|---|---|---|
| Closed games, the graphics card, the memory | 10, 3 high | On TGOS a full memory almost always ends with a line of the kernel that the first version ignored ("Memory cgroup out of memory"): in 35 of the 37 [recorded shortages](../fixes/memory-shortage/README.md) in which the memory ran out. Now it is read. A game of Epic's launcher that was closed for lack of memory is told too. A guess ("that was a normal end") is worded as one. A small tool that ends with an error each time brings one notice a day, not ten |
| Crashes and the notices | 11, 1 high | "The PC got too hot" and "just play on" could come at one login; the second is left out then. "Just this once" is no longer said after several crashes: they are counted. A notice about an update that waited behind a game until the PC was switched off comes at the next start |
| Updates | 7, 1 high | For a skipped version that is older than the running one, the page told how to install it. A rule for signatures with a misspelled word ended all updates, and TGOS said that all is well: now `skopeo` is asked |
| The commands and the dashboard | 7, 1 high | After `ujust tgos-restore-parameters` the button for Protected Gaming Mode refused and sent the reader back to that command. A full disk was told as a missing internet connection by two installers |
| Read as a newcomer | 15, 2 high | "You can fix that yourself, step by step" came without a step. A PC that froze and restarted itself got no notice. Commands with `sudo` were given to accounts that may not use it |

**A second round looked only at these repairs.** Three reviewers read and ran them again and reported 21 findings, 2 high. All are repaired. The most important ones:

- A game of Epic's launcher was told as "closed by the system" when the kernel had closed a browser tab. Now the closed program has to be named like the game, or it was closed in the same moment and is no browser, chat or part of the desktop. The other way round, a game of Steam's whose main program was closed counts also when its helpers live on for a while.
- "If it was just this once, you don't need to do anything" still came the day after heat, a hardware error or a freeze, because only crashes were counted. Now every such end of the last week counts, and so do crashes with another version.
- The rule of one notice a day also hid a different error of the same game, and crashes right at its start.
- Reports of freezes pushed the logs of real crashes out. They are counted apart now, ten of each.
- "Restart the PC: that repairs them" stayed on the page after the restart that had repaired it. An update refused for a signature of another address was told as a plain failure. A damaged file of rules could take the place of an older one that had been kept.
- With another system loaded for the next start, the button for Protected Gaming Mode said that TGOS had lost its protection settings, and named a command that would have changed the other system.

**A last look at these 21 repairs** by one more reviewer found no blocker and nine points, two of which had to be repaired: with the first form of the rule for Epic's games most of them would not have been told at all, because the launcher writes no code for their end,
and after more than twenty freezes in a week old crashes would have been told again. The others were smaller, and are repaired too, but for a limit that the [record of closed games](../why-game-quit/README.md#limits-that-stay) names. The files with a damaged rule were tried with the image's own `skopeo` 1.25.1.

Each repair has a test that fails without it, but for sentences that only `tests/test_player_texts.py` reads. After these repairs the pictures below, and the runs in a VM from before them ([which ones](vm/README.md#which-files-ran)), show some older words.

## On the image's own desktop (E-762)

The desktop of the image (Plasma and KWin 6.8.4) was started without a screen in a container, from the unpacked base, and TGOS's notices were sent to it. The pictures are put together from the pixels of the windows, because KWin draws nothing there.

**The first round,** before the repairs: 280 different notices, 279 of them photographed.

- A title has room for three lines and is cut after that. A text has room for eight lines; the rest is behind a scroll bar. 256 of the 280 fitted. So the limits are 95 characters for a title, 345 for a text and 280 for one beside an icon, and `tests/test_together_notices.py` holds every notice to them.
- 1920 by 1080 shows three to four notices at once, 1280 by 720 two; the others wait and none is lost. A click on the title, the text or the button opens the page.
- The urgent message about the graphics card covers 2.6 % of a screen of 1920 by 1080, in the corner.

**The second round,** with the repairs. While a window filled the screen, three ordinary notices waited, and neither the crash nor the update was noted as told. The window closed at second 30.8; at 36.8 all three were on the screen and noted ([wait.log](wait.log)).

| Picture | What it shows |
|---|---|
| [1](pictures/1-while-a-program-fills-the-screen.png) | A window fills the screen. The three notices wait, so there is nothing to see |
| [2](pictures/2-after-the-program-ended.png) | A few seconds after its end: the crash, the update, a disk with warning signs. The notice at the top, about Fcitx5, is Bazzite's |
| [3](pictures/3-disk-keyboard-twin.png) | A failing disk, two equal disks, a device that can type |
| [4](pictures/4-login.png) | The two longest notices at a login |
| [5](pictures/5-after-do-not-disturb.png) | A test notice that waited for the end of "Do Not Disturb" |

**Two pictures have older words.** In picture 2 the crash notice still says "The core of the system (the kernel) stopped with an error"; now it says "The system hit an error on December 24 at 09:04 and stopped. Anything you hadn't saved is gone." In picture 4 "the memory protection IOMMU" is now "the memory protection (IOMMU)", and "the kernel lock" is "the system lock".
Names of disks and versions in the pictures are made up.

The page Problems, drawn with GTK 4.14 and libadwaita 1.5 in a container, not with the image's own GTK. The reports in it are made up, so their words are not those of real reports, and one sentence of the last card has changed since ("It tells you how sure it is" is now "It says so when it's a guess"):
[one report](pictures/page-problems-one.png), [a crash and earlier reports](pictures/page-problems-crash.png), [a stop of the graphics card that is over](pictures/page-problems-over.png), [damaged reports](pictures/page-problems-damaged-only.png).

## What nobody has seen yet

- A real game that closes for lack of memory, whose drive goes away, or that dies after a sleep, with the notice on a real desktop.
- A graphics card that hangs, and how long its driver takes to write how it ended.
- The kernel's line about the last reset on a real Ryzen PC ([KI-428](../../docs/known-issues.md#platform-limitations)). In the small system the words were put there by hand ([case `off`](../fixes/mid-game-crashes/README.md#small-systems-e-520)).
- A notice that waits for a real game, with Big Picture behind it, and "Do Not Disturb" switched on with a click.
- Two real weeks without an update (in a VM the clock was put forward), "System Update Ready" beside a game, and at a start a rule for signatures that is damaged in another way than emptied (an emptied one: [in a VM](vm/a-damaged-signature-rule.txt)).
- "Copy this report" into another window on Wayland. A second hard disk that really sleeps.
- The changed words in the scripts of the lab (`lab/helper-harness.sh`, `lab/updates-back-test.sh`): changed, not run.
