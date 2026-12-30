# Console mode: what was seen where (E-890 to E-899, E-1138 to E-1142, E-1163 to E-1174, E-1177, E-1191, E-1198, E-1199, E-1201, from 2026-12-24 on)

What it is: [docs/console-mode.md](../../docs/console-mode.md). Its files: [packaging/console](../../packaging/console/README.md). Why it is built this way: [D-450 to D-459](../../docs/decisions.md#d-450). For version 0.9.

**Almost nothing on this page was seen with a real controller, a television, a graphics card, a real launcher or a real game.** The exceptions are [the first use on a real PC](#the-first-use-on-a-real-pc-e-899) and [the evening with `dev-g00708f6`](#back-on-the-desktop-and-what-the-journal-says), and [the nineteen steps](../../docs/console-mode.md#what-only-a-real-pc-can-answer) are for the rest.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests: `tests/test_console.py`, `tests/test_pad.py`, `tests/test_library.py` | The console's other half with a stand-in for the session bus, the TV, systemd and `/dev/input`; the readers of the launchers' files on made-up ones; the installation; the build's own check | UNIT |
| A container with the pinned base (45.20261221) | The base's real KWin 6.8.4 and Plasma on a virtual screen, console mode installed as the image build does it, a stand-in for Steam ([`lab/console/launcher.sh`](../../lab/console/launcher.sh)) and one for its games. Another one with the base's Qt 6.12.1 and made-up networks, sound outputs and a TV, for every settings page | UNIT: nothing started |
| A container with a whole session of that base | `systemd --user`, `startplasma-wayland`, KWin on a virtual screen, kded, the notices' and the sign-out parts of Plasma, and `plasmashell`, with the units of the image; keys stand for the controller | UNIT: nothing started, no sign-in screen, no graphics card |
| `tests/test_console_screens.py` ([`lab/console/screens.py`](../../lab/console/screens.py)), in every run of the unit tests, and with the image's own Qt in the image checks of a pull request | The screens themselves in Qt without a screen, on a PC that is made up: somebody presses buttons, windows, networks and devices come and go, and each case says what has to come of it | UNIT |
| The lab cases `the-console-mode-in-the-desktops-place`, `the-console-mode-with-a-controller`, `random-presses-in-the-console-mode`, `the-console-mode-answers-at-once` (`lab/edge-cases.py`) | An installed TGOS in a VM on one of GitHub's machines, with a controller that the kernel makes up, the system's own services, a made-up Wi-Fi router, sound card and TV | VIRTUAL. A fifth one, `the-center-button-opens-the-console-mode`, was not run yet |

## What it looks like

From the containers, at 1280 by 720, with made-up games that have no pictures of their own: [home](pictures/home.webp), [the menu over a game](pictures/menu-over-a-game.webp), [the performance overlay](pictures/the-performance-overlay.webp), [the switcher](pictures/the-switcher.webp), [a program that holds up a restart](pictures/a-program-does-not-close.webp), [Bluetooth](pictures/settings-bluetooth.webp), [a new picture that goes back by itself](pictures/a-picture-on-trial.webp), [the way to the desktop](pictures/the-way-to-the-desktop.webp), [a long list of networks](pictures/settings-wifi.webp), [typing with the controller](pictures/typing.webp), [the notices in the menu](pictures/notices-in-the-menu.webp), [programs in the background](pictures/programs-in-the-background.webp), [a desktop that doesn't start](pictures/the-desktop-did-not-open.webp).

## The installed system (E-890, E-1139)

An installed TGOS in a VM on one of GitHub's machines, on 2026-12-29 (VIRTUAL): the published developer build `dev-g9a53e15`, and before it an image from the same day without the last small repairs.

| Case | Result |
|---|---|
| `the-console-mode-in-the-desktops-place`: there and back three times, a crash, a hang, a desktop that can't start, the lock with a typed password, signing in straight into it, a crash there, the sign-in after that, and to the desktop | [all 24 checks passed](vm/place-2.txt). One of the two was there each time, and the program that was open stayed open. [The run before](vm/place-1.txt) passed 22 of 24: once the desktop had not come within the 8 seconds that the case gave it then, and nobody saw how long it took. The case waits for it now, and prints the time |
| `the-console-mode-with-a-controller`: the start menu, a game that starts, hangs and quits, a program beside it, notices, stores, all pages of the settings, a Wi-Fi with a wrong and a right password, the lock, signing in straight into it on a 4K screen, restarting and turning off with a program that doesn't close | [70 checks passed, 6 failed](vm/controller.txt); with the case repaired [71 passed, 5 failed](vm/controller-2.txt), and with its last repair [75 passed, 4 failed](vm/controller-3.txt) (E-1139). The four are the switcher's |
| `random-presses-in-the-console-mode`: three orders of 4,000 presses, with games and a program that open and close (E-1139) | [11 checks passed, 1 failed](vm/presses.txt). B led home each time, and nothing crashed or got stuck. In the second order the log has one error |
| `the-console-mode-answers-at-once`: nine steps, each fifteen times (E-1139) | [15 checks passed, 1 failed](vm/speed.txt). Closing the menu took 100.3 ms at worst until the first picture, and the limit is 100 ms. Its median is 67 ms, and the eight other steps are within the limits |

The six of the first run with a controller:

- **Four come from one fault of console mode**, a small one: a screen reader doesn't find what stands in the switcher, because the cards have no height for it ([KI-534](../../docs/known-issues.md)). The pictures of the run show the switcher as it should be, and the controller's presses did what they should.
  The case reads the screen as a screen reader does, so these four fail until that is repaired. They also looked for "Dolphin", which is called "Files".
- The case knew no resolution that the VM's screen has. It takes one that is offered now. In the second run it still knew none, because it asked for the list outside of the session, where there is no screen. Repaired after that run. In the third one the new resolution was there with the question whether it can be seen; nobody answered, and the old one came back; the second time it was confirmed, and it stayed.
- The case took a harmless line of Qt about the desktop portal for an error. It leaves that line out now.

Two faults were found by these runs, and both are repaired after `dev-g9a53e15`, seen in a container (UNIT) and not on an installed system yet:

- The cards in the switcher have a height now, so a screen reader finds them.
- When a network went out of reach in the very moment in which the Wi-Fi page was left, console mode looked through a list that was already gone, and Qt wrote the error into the log. Nothing else came of it.
  It doesn't look anymore once the page is gone. A new case in `lab/console/screens.qml` brings about the same words with the old file.

Closing the menu is not changed. One run on a shared machine that draws without a graphics card doesn't tell whether 100.3 ms comes from console mode or from the machine.

Somebody new who starts in console mode has the Welcome window over it, which wants a mouse ([KI-534](../../docs/known-issues.md)).

## Quitting a game, and turning the PC off (E-891)

The base's real KWin with other programs open. [`kwin/cases.txt`](kwin/cases.txt) has the presses, [`kwin/said.txt`](kwin/said.txt) the windows from the lowest to the highest after each step, with a star at the one in front.

| Case | What happens |
|---|---|
| A game runs and Firefox opens above it; center button, X, "Quit game" | The game closes. Firefox stays, and so does what is in it |
| A password window opens over the home screen | It stays in front, and the controller presses nothing behind it. When a game that was starting already opens then, it opens above the password window, as on the desktop |
| A store is opened, and a game is started in the store | The menu is the game's. After "Quit game" the store is back in front |
| A game that somebody opened outside of console mode | The center button's menu knows it by its name |
| A game never opens | After 20 seconds the screen says so. Another game can be started at any time |
| The launcher asks something instead of opening the game | Its window comes to the front, and the menu leads back to it |
| A game hangs and does not close | After ten seconds there is "Force quit". Then the next game starts as usual |
| Restart, while a program on the desktop does not close | "Kate isn't closing", with "Go back" and "Restart anyway". Going back stops the restart and shows that program |
| Restart, and the program closes a little later by itself | The restart goes on |
| "Desktop" in the menu over a game | It asks first. "Stay" and B lead back to the menu, and from there to the game. "Desktop" closes console mode, the game stays open, and console mode opens again beside it. Until 2026-12-29 the game filled the screen again; now it is minimized, and the desktop is there (`desk`) |
| Keys of a keyboard, while console mode is well and while its program is stopped as if it hung | Alt+Tab goes to the other program and back, Meta opens the start menu above it, Alt+F4 closes it. When it hangs, KWin asks after a few seconds whether to end it |

Before 2026-12-28 the two about a restart had a fault: KWin asks every window to close, console mode's too, so it was gone when KWin's notice came, and that notice needs a mouse ([D-453](../../docs/decisions.md#d-453)).

## What the next review found

After console mode was on `dev`, a second line of work ran it for hours and planted faults in it: 44 findings on 2026-12-28 and 29. Two could lose what somebody hadn't saved, and they were repaired first (the two cases `quit2` and `held2`). The others follow here by group; every repair has a test that fails on the code before it.

### Games and turning off (E-898)

The base's real KWin and Plasma, this time also with its Xwayland, on 2026-12-29 ([D-457](../../docs/decisions.md#d-457)). [`kwin/cases-2.txt`](kwin/cases-2.txt) has the presses, [`kwin/said-2.txt`](kwin/said-2.txt) what each case said.

| Case | Before | Now |
|---|---|---|
| Discord is opened over a game that nobody started here; center button, X, "Quit" (`quit2`) | the game closed too | only Discord closes |
| Restart, a program asks whether to save, and another window covers the question; center button (`held2`) | the menu took the question's place, and two minutes later the PC restarted | the question stays, and comes back to the front |
| Restart, with a game and another program open in X11 windows (`xoff`) | "Portal isn't closing", and two minutes of waiting | the session has ended after 1 to 2.6 seconds, three runs |
| The same with Kate, which doesn't close, beside the game (`xmix`) | the question named both | "Kate isn't closing": only Kate |
| "Get games", Steam, with Steam's small window open on the desktop (`bpm`) | that small window, made for a mouse | Steam is asked for its big screen as well |
| A game takes long, another one is started instead, and both open (`inst`) | after the second was quit, nothing knew the first | the menu has the first one, and "Quit game" closes it |
| A game's own launcher closes, and the game opens 14 seconds later (`gap`) | the home screen with "Play", and a second press started it again | "One moment…" until the game is there |
| The game crashes while somebody presses A (`gap`, 28 presses) | it was started again | nothing starts until the presses stop for a second |
| Steam's first start shows a message in a small window (`kdia`) | a game called "KDialog" | Steam is starting, and the message is in front |

Not tried here: the real Steam, Heroic and Lutris, and a real game with its own launcher.

Two more readers then took these repairs apart, with the base's KWin and Plasma and about 1,000 made-up evenings of games that open late, never or twice. None of what they found loses unsaved work. 21 faults were left or new. All are repaired, or said on the screen where KDE offers no way. The common ones:

| Case | Before | Now |
|---|---|---|
| "Desktop" in the menu, with a game that fills the screen (`desk`) | console mode closed and the game filled the screen | the game is minimized, and the desktop is there |
| A film fills the screen in Firefox beside a game; center button, X, "Quit game" (`full`) | Firefox closed too | only the game closes |
| A game of Heroic is open already and is chosen again; Heroic starts no second one | "Running", and no way to show or quit it | it comes to the front, and can be quit |
| A game takes longer than 90 seconds; B, and another game of the same launcher | the first one opened under the second one's name, and "Quit" closed both | each has its own name |
| A game's own launcher has closed and the game is on its way; B, and A on "Keep playing" | the launcher was asked to start it once more | the screen goes on waiting for it |
| Restart, Kate asks whether to save, a game is open; "Go back" | the game came to the front | Kate does |
| A game ends behind the settings while somebody presses A there | A did nothing for as long as somebody pressed it | it works |
| Somebody calls the restart off with a mouse, in KWin's own notice | the television went on saying "Restarting…" | the screens are back |

The first two were tried in KWin, the others with the screens in a real Qt or in Node (UNIT). We took 29 repairs out one after another, and each time a test failed; not every sentence and way off the screen "Restarting…" has one. That was not so before: the repairs for the crash, for the Delete key and for "Get games" had none, although this page said that every repair has one.

What stays: a window of which systemd can't say whose it is counts as the game's when it opens while the game starts. And when Steam's first message is open and somebody chooses "Stop", the message stays open behind the screens and needs a mouse.

### Controllers (E-895)

[D-455](../../docs/decisions.md#d-455). Made-up controllers only: in the unit tests, and in a container with the base's real KWin and console mode's real service, where a stand-in took the place of `/dev/input`. No real controller, and no real input device of the kernel.

| Controller | Before | Now |
|---|---|---|
| HORIPAD 4 and other controllers without a driver of their own | the bottom button went back; with codes from 0x120 nothing worked | the bottom button opens, and the center button brings the menu |
| Xbox One S over Bluetooth, whose center button comes as the key for a home page | the center button did nothing | it brings the menu, over a game too |
| A wheel's pedals, home-made pedals | 30 steps in 3 seconds without anybody touching them | nothing |
| Two controllers, and both let go of A in the same moment | the press of the first stayed held | each press ends |
| The kernel throws events away while A is held | A or a direction stayed held | what is still held stays, and only that |

We compared the buttons with what the base's own SDL says for 4,207 made-up presses: none differed. Left out there: controllers that SDL knows by name or checksum only, and those for the GameCube. What stays odd is [KI-529](../../docs/known-issues.md).

### The library, the picture, Updates and Security (E-896)

[D-456](../../docs/decisions.md#d-456) and [D-453](../../docs/decisions.md#d-453). Unit tests, and a container with the base's KWin and its own virtual screens.

| Case | Before | Now |
|---|---|---|
| Games of GOG and ZOOM in Heroic | not in the library | there |
| A folder with games that doesn't answer (a FUSE mount without a server) | no games at all, and no answer to anything else until the PC was restarted | the games of the other launchers after 4 seconds, and every other answer at once |
| The PC goes off while a new picture is on trial | the picture that nobody could see stayed, at every sign-in | the old one is back after the next sign-in, also when the TV is on another socket or comes on later |
| Two screens side by side, and the TV gets another resolution | the other screen lay over the picture or left a gap | it moves along, as in KDE's own settings |
| Updates that somebody switched off, stopped or pointed elsewhere | "Updates arrive by themselves." | says that none come, or sends to the dashboard |
| Security with something to do | only that something needs attention | the names of up to five things, and how many more |

Not tried: a real TV, a real power loss, a full sign-out, a real network share.

### Networks, Bluetooth, sound and lists (E-897)

Unit tests, and containers with the base's own network part of KDE (plasma-nm 6.8.4), a made-up NetworkManager and BlueZ, and a real PipeWire.

| Case | Before | Now |
|---|---|---|
| A cable is disconnected on the page | the line went away, and the page said "Plug in a network cable." | "Not connected", and a press connects it again |
| The router has a new password | each press tried the old one | after a failed try it can be typed again; the old entry goes once the new one has worked |
| A network is called off while it connects, or the Wi-Fi is switched off | "Couldn't connect. Check the password." after 25 seconds, and the network stayed saved | it stops at once, without a word, and nothing new is kept |
| "Forget it" for the only controller | it was gone, and nothing on the couch could add it again | it asks first |
| The page is left while a controller is being added | it was paired and never connected | it is added to the end |
| Volume above 100 percent, one press louder | it went down to 100 | louder never makes it quieter |
| A game is installed or removed while somebody chooses | A started another game than the chosen one | the choice stays on the game |
| A click beside a question | it reached what lay behind, and a second one started a game | nothing |

What stays is [KI-531](../../docs/known-issues.md).

## The switcher (E-1138)

[D-458](../../docs/decisions.md#d-458), on 2026-12-29. The base's real KWin and Plasma in a container, with a stand-in for each program ([`kwin/cases-3.txt`](kwin/cases-3.txt) has the presses, [`kwin/said-3.txt`](kwin/said-3.txt) the windows after each step); and the screens in a real Qt on a made-up PC. No real controller has held its button for this (UNIT).

| Case | What happens |
|---|---|
| The center button is held over a film in Firefox, with a game behind it | both are there, the film first; the controller is on the game. A leads to the game, and the same again leads back to the film |
| Held on the home screen | the window that was used last is the first, and the controller is on it. B leads back home |
| X on a program | it closes, and its card goes. When it asks something first, the card says that it is still open, and A leads there |
| X on a game, or on what could be one | a question first; "Keep it open" leads back to its card |
| Home, Desktop | the home screen, while the game stays open; the question that the menu asks too |
| A window for a password is open | it isn't among the cards |
| A new picture is on trial, a password is being typed, or a program holds up a restart | the question stays |

**Presses at random, this time with the real list of windows in the code:** eight made-up programs open, close, come to the front and refuse to close, in an order that a number decides, with 1,500 presses and events in each run. After each one the controller has to be on a card that is there, no window for a password may have a card, and no game may be
closed without a question. The first 78 runs found **one fault:** a game of Heroic whose window had opened a moment before was closed by X without a question, because nobody had said yet whose window it was. Now everything of which that isn't known asks first. After the repair 108 runs found nothing. Three of them are in every run of the
unit tests, and `lab/console/screens.py anything seed=N` gives other ones.

**Planted faults:** of 53 changes to the code for it, each meant to break one thing, 30 were tried one after another. The cases noticed 21. Nobody noticed nine: four that only a rarer order of steps would show, the Tab key as a way there and Start as a way out, the picture of a game on its card, a card whose window has just gone, and the page behind a game that is still starting. The other 23 were not tried.

**Two older faults that could lose what isn't saved,** found by a second line of work and repaired here:

| Case | Before | Now |
|---|---|---|
| A program holds up a restart while another question is open, with its second answer chosen | the new question stood on "Restart anyway", and a press meant for the old one said so to KWin | it stands on "Go back" |
| Plasma ends and comes back, and later a program holds up a restart (`plasma`) | nothing asked on the television, and KWin restarted the PC after two minutes; no urgent notice came either | the question comes, and so do the notices |

A long list of Wi-Fi networks also went back to its top when a network came or went, while the controller stayed on a line that nobody saw. It stays there now. Each of the three has a case that fails on the code before. What else was found is rare, and is [KI-532](../../docs/known-issues.md).

## Console mode in the desktop's place (E-1140)

[D-459](../../docs/decisions.md#d-459), on 2026-12-29: console mode is no longer a program over the desktop. Plasma's shell ends when it opens, and starts again when it closes. A whole session of the base in a container, with real units ([`shell/cases.txt`](shell/cases.txt) has the steps, [`shell/said.txt`](shell/said.txt) what each one said). No installed system, no graphics card and
no television has seen it yet (UNIT).

| Case | What happens |
|---|---|
| Kate is open, `tgos-console`, then Desktop (`into`) | the unit of the desktop is off while console mode is there, Kate stays open, and console mode takes the notices. On the way back the desktop's bar is there first, behind the words "Opening your desktop…", and console mode closes after about 2 seconds |
| The same six times in a row (`back`) | each time one of the two, and nothing left over. systemd counts the starts of the desktop and would refuse the fourth in a minute, so the count is reset |
| `kill -9` (`crash`; since [E-1166](#open-again-after-a-crash-and-the-switch-for-the-password-e-1166) this is what happens the second time) | the desktop is back 0.4 seconds later, Kate is still open, a notice says it, and `tgos-console` opens it again |
| `kill -9` at eight moments of its start, from 0 to 1.2 seconds (`race`) | the desktop is there each time |
| `kill -STOP`: it hangs (`crash`) | systemd ends it after 17 seconds, and the desktop comes back |
| 28 seconds behind a game that fills the screen (`long`) | the watchdog leaves it alone |
| The desktop can't start, or crashes again and again (`nodesk`, `dies`) | console mode stays: "The desktop didn't open", with "Stay here" and "Try again". Notices still come. Once the desktop is well again, the same way leads there |
| Then console mode crashes too (`nodesk`) | KDE's own screen for signing out and turning off comes, and `tgos-console` still opens |
| Signing in with the switch on (`first`) | console mode is there 2.2 seconds after the start of the session, and no desktop has started. Desktop leads there |
| The same with a console mode that can't start, and also with a broken Python part (`first2`, `first3`) | the desktop is there within 1.5 seconds |
| Signing out from elsewhere (`end1`), and with a program that doesn't close (`end2`) | the session ends. "Kate isn't closing" is asked first; "Go back" keeps everything, "Close anyway" ends the session |
| Restart with a program that doesn't close, and another window over the question (`leave`) | the center button brings the question back, and B keeps everything open |
| The desktop has a file of the person open for writing (`copy`) | it stays until the file is closed, and ends then |
| Two programs that are only in the tray (`tray`) | both have a card, "In the background". One shows its window. The other has only a menu and no entry in the start menu: "Chat didn't open." |

Meanwhile the lock, passwords and the network belong to parts of the session that go on. The lock and a Wi-Fi password were tried on [the installed system](#the-installed-system-e-890-e-1139) too.

**A second reading** of the code, with cases of its own in the same container, found one way to end up with neither of the two: right after signing in with the switch on, when the rest of the session needs longer than usual and console mode is closed in the first seconds. Its last step took the unfinished session for one that ends.
Tried with a session slowed down by hand ([`shell/early.txt`](shell/early.txt)): before the repair no desktop came, with it the desktop is there at once. While that was checked, one more was closed: KDE's picture for the sign-in, when it comes later than console mode, would have lain over it for half a minute. What else was found is rare and is [KI-534](../../docs/known-issues.md).

Tests: 42 in `tests/test_console_shell.py`, and ten more cases with the screens in a real Qt. Three planted faults in the new screens were all noticed.

## Sharp pictures, no page behind a program, and the ring (E-1141)

Reported from the development PC on `dev-g9a53e15`, not recorded (3840 by 2160 at 175 %): text looked enlarged; a program that had been open on the desktop left the home screen in sight where the bar had been; and the switcher came up over the home screen instead of the program. The causes, found in the files and seen in a container:

- Everything with round corners or a shade was drawn at 1920 by 1080 and enlarged, and so were the letters. They have every dot of the screen now.
- KWin had given the window its place beside a bar that had gone. Such a program has the whole screen now.
- Our window came to the front with a page in it before the switcher was drawn. It is empty first now, and the program stays in sight.

On an installed system in a VM (VIRTUAL), with the repairs of commit f2795af5:

| Case | Result |
|---|---|
| `the-console-mode-over-other-programs`, new: on a screen of 3840 by 2160 at 175 % two programs from the desktop and a game, with the switcher and the menu over each. Pictures one after another, from the press on | [all 15 checks passed](vm/over-1.txt). In each of 1,463 pictures the program could be seen, and no page of ours |
| `the-console-mode-in-the-desktops-place` | [all 24 checks passed](vm/place-3.txt) |
| `the-console-mode-with-a-controller` | [76 checks passed, 2 failed](vm/controller-4.txt). After signing in at 3840 by 2160 the games weren't there after 25 seconds, without a graphics card; the case waits longer now and prints how long. And the menu had no name of the game for a screen reader, because the page behind it, which had said it, isn't there anymore; the menu says it now. Neither was run again yet |

The ring on the way in and out was seen in the container only (UNIT), at 100 % and at 175 %. It goes on while the screens are being made, for which the program needs about a second there. Pressed at eight moments of the way out, killed and hung on the way in: the desktop was there each time. With animations turned off there is no ring.

## Panels, full screen, and a walk with the controller (E-1142)

In a container with a whole session of the base (UNIT, no graphics card), with [KWin's list of windows](shell/over.txt) after each step ([D-607](../../docs/decisions.md#d-607)):

- Settings, opened from the menu over Kate and over a made-up game, lie over it as a panel, on every page. The center button leads straight back, B by way of the menu.
- Kate, which had a window of 640 by 508 on the desktop, has KWin's full screen in console mode, and its size again on the desktop.
- A password window over a game and over the home screen: the center button puts the menu over it, and B leads back to it.

A walk through every screen with the controller alone found twenty things, of which these are repaired: from the third game on the home screen showed a blurred picture in place of the sharp one; a password window could get lost behind the home screen; the page of a running game had no way into it; after "Quit game" the screen was black until the question had gone, and then two titles faded through each other;
"Power" began on "Sleep"; the words of a chosen line moved; two lists stood on different lines; dates read like a table's; a password that is too short didn't say so; a game that didn't start couldn't be started again from there. The rest is [KI-760](../../docs/known-issues.md).

On the installed system in a VM, `the-console-mode-over-other-programs` passed with 18 of 18 checks (VIRTUAL, [`vm/over-2.txt`](vm/over-2.txt)): the settings lie over a program and the center button leads back into it, and a program has KWin's full screen. `the-console-mode-with-a-controller` passed 77 of 78 ([`vm/controller-5.txt`](vm/controller-5.txt)): after signing in straight into console mode,
the Welcome window of a new account opened over it, and now with the whole screen. It needs a mouse. It waits for a sign-in that leads to the desktop now (E-1167, a unit test).
`the-console-mode-in-the-desktops-place` passed 27 of 27 ([`vm/place-4.txt`](vm/place-4.txt)), with one more question: each time the desktop is back, it takes the notices of Flatpaks again. Before that they reached nobody after the first console mode.

With the small messages and the return after a crash in it, the same case ran once more, with eleven questions more, and 35 of 38 passed ([`vm/place-5.txt`](vm/place-5.txt)). Console mode crashed and hung, at home, under a game and after signing in, and each time came what should come.
The three that failed all ask whether the made-up game is in front. That is the case's own mistake: the made-up program beside the game writes the same line into the log, so the last line could be the program's. The game's line carries its name now, and with that the case passed 38 of 38 ([`vm/place-6.txt`](vm/place-6.txt)). `random-presses-in-the-console-mode` passed 12 of 12, with
three orders of 4,000 presses ([`vm/presses-2.txt`](vm/presses-2.txt)).

`the-console-mode-with-a-controller` passed 76 of 79 ([`vm/controller-6.txt`](vm/controller-6.txt)), on a machine that needed half as long again for each step. Signing in straight into console mode is right now. Two of the three that failed are one thing: the made-up person reached "Keep it" only after
the 15 seconds in which a new resolution has to be confirmed, so the old one came back. The third asked five seconds after "Desktop" whether console mode was gone. The case answers the question at once now, and waits for the desktop and says how long that took. With that it passed 78 of 78 ([`vm/controller-7.txt`](vm/controller-7.txt)).

`the-console-mode-answers-at-once` found a real fault: with the ring on the way in (E-1141) console mode drew the home screen anew about 25 times a second for as long as it was open, while nothing moved. The ring in the first window went on after that window was gone, and as long as one such movement runs,
Qt draws every window of the program. No picture showed it, and the case couldn't measure any step because something always moved. The ring ends with its window now. In a container (UNIT) the home screen, the menu, the switcher and the row at both ends draw nothing at rest, where it was 75 pictures in 3 seconds before.
On the installed system (VIRTUAL) nothing is drawn at rest now, and 15 of 16 checks passed ([`vm/speed-2.txt`](vm/speed-2.txt)): closing the menu took 111 ms at worst until the first picture, with a limit of 100 ms and a median of 72 ms, as in the first run of this case. The processor draws there,
and the picture with the menu in it is the most work for it. The limit stays, so this check fails until it is faster.

## One picture, and one place for the buttons (E-1167)

On 2026-12-29, in the same container (UNIT, no graphics card): every screen was looked at again, side by side, at 1920 by 1080.

- The home screen, the page of a game and the page while it starts had a picture and a title each, which faded into each other. Now there is one of each, and it doesn't move. A case of the unit tests looks at every picture on the way through the three pages.
- After a game with a picture, one without a picture showed a black screen, or the picture of the game before. It has the ground of the home screen now.
- What the buttons do stood at the bottom right on four pages, below the title on the home screen, and nowhere on the others. Now it is one line at one place, and every page ends above it. A case goes through all pages, lists and questions and looks for anything below it.
- In the library the name of a chosen game with a long name lay over the cover below it. A bar at the right shows how much more there is.
- Letters had twelve sizes and movements ten times. There are four and three.
- A weak Wi-Fi shows the whole sign, faint, with its lower part lit. The stores in "Get games" have their icons, and so has a program at the top of the menu.
- Four texts that sent somebody to the desktop have a button that leads there.
- With a busy processor the desktop's shell took 40 seconds to end, four times on one day. A program that was opened meanwhile kept a small window, and at the end console mode went to the front, over it. The same happened every five seconds while the desktop was copying files.
  Now the program has the whole screen after three seconds and stays in front (tried again in the same session, with a shell that hung again).
- A second review of everything from E-1141 to E-1167 together found two more, both repaired. Somebody who chose the desktop while the old one was still ending was told that it didn't open: console mode had asked for its end once more, and that ended the new one (tried with a real systemd and a
  unit that takes eight seconds to end). And after "Desktop" out of a game, a crash in the last seconds would have opened console mode again. With the repair, and a shell that takes 14 seconds to end, "Desktop" led to the desktop in the same session.

## The center button on the desktop (E-1163)

[D-605](../../docs/decisions.md#d-605), on 2026-12-29: `tgos-console-button.service` opens console mode when the center button of a controller is held for five seconds on the desktop (three since [E-1169](#three-seconds-and-a-dial-that-shows-them-e-1169)). It was tried in two halves, because neither place has everything (UNIT): the kernel of the base in a small virtual PC, with controllers that the kernel makes up and
stand-ins for the lock, for systemd and for its list of sessions ([`button/kernel.txt`](button/kernel.txt)), and a whole session of the base in a container, with everything real but the controller ([`button/session.txt`](button/session.txt), with the steps).

| Case | Where | What happens |
|---|---|---|
| Nobody touches anything for 20 seconds; a stick moves 5,794 times in 20 seconds; other buttons | kernel | the program doesn't wake up once and takes no processor time |
| Memory | both | 18.6 MB, 9.8 MB of it its own; 19.0 MB in the session, with the made-up controllers in it |
| Held for 3 seconds; for 4.5 seconds, let go, and 1 second more | kernel | nothing |
| Held for 12 seconds | kernel | one start, after five seconds |
| A second controller says the same press, as Steam's does | kernel | one start |
| The controller goes away while the button is held | kernel | nothing |
| The PC is locked while the button is held | both | the controller is closed at once and nothing opens. After unlocking it is open again (kernel, with the stand-in for the lock) |
| The lock's service goes away, and comes back | kernel | no controller is open meanwhile |
| Another person's desktop is on the screen | kernel | nothing, and the journal says why |
| A game that fills the screen is in front | session | systemd starts console mode within half a second after the five, and a second later it lies over the game. The game stays open. Console mode is a child of `systemd --user` |
| Held for 6 seconds while console mode is open | session | nothing |
| Back to the desktop, and once more | session | it opens again |
| `kill -9` | session | systemd starts it again after ten seconds |
| Switched off (`systemctl --user mask --now`) | session | the program is gone, and holding the button does nothing. Switched on, it runs at once |

Not shown: a real controller, Steam beside it, unlocking with KWin's own lock, and a PC that sleeps while the button is held. For the last one the program uses a clock of the kernel that stands still during sleep (read, and with a made-up clock in the tests).

## The page in Settings (E-1164)

[D-606](../../docs/decisions.md#d-606), on 2026-12-29: the page "Console Mode" in the desktop's Settings, compiled as the image build does it, in a whole session of the base in a container (UNIT). [In the dark](pictures/the-page-in-settings.webp), at 175 percent, and [in the light](pictures/the-page-in-settings-light.webp), both with the look of TGOS;
[the same two switches in console mode](pictures/settings-console-mode.webp). [`button/page.txt`](button/page.txt) has the steps and what they said.

| Case | What happens |
|---|---|
| Settings opens, on its first page or on this one | "Console Mode" stands below "Quick Settings", at the top of the list |
| Searching for console, couch, big picture, tv or controller | only this page is left. "start" finds it among ten |
| Each switch pressed with the mouse, and with the keys (Tab, Space) | it counts at once: the entry in the list of what starts by itself comes and goes, and `tgos-console-button.service` ends, or runs again |
| Somebody changes one of them elsewhere, also when the folder for it was not there before | the page shows it within a second |
| A change that fails | "That didn't work. Try again.", and the switch goes back to what is true. The next press works |
| "Open Console Mode" | console mode comes as from the start menu, as a child of `systemd --user`. Settings stays open behind it and answers meanwhile. After Desktop it is there again |
| Console mode's own page | shows both switches as they are, and what is changed there is changed for Settings too |
| A screen reader | finds the button, both switches with their state, and the words that explain them |

A page for Settings that is not compiled was not found: KDE Frameworks 6 loads a program part for each page (read). Reading or changing a switch takes 0.17 seconds on this machine, beside the window.

Not shown: the page with a real screen reader.

**The lab case for both**, `the-center-button-opens-the-console-mode` in [`lab/edge-cases.py`](../../lab/edge-cases.py), passed with 36 of 36 checks on an installed system in a VM (VIRTUAL, [`vm/button-1.txt`](vm/button-1.txt), 2026-12-29). What it presses and asks had been tried in the same container (UNIT), with stand-ins for the VM, for the controller and for the lock:
[33 checks passed](button/case.txt). The controller that it makes up was tried with the base's kernel: held for 3 seconds nothing opens, held for 6 and for 12 seconds the program opens console mode once each.

## Messages over a running game (E-1165)

[D-608](../../docs/decisions.md#d-608), on 2026-12-29, in a container with a whole session of the base 45.20261221 (UNIT): its real KWin on a virtual screen, its own sound server with a made-up output, a made-up game that fills the screen, and a made-up controller. [The raw output](shell/above.txt) has KWin's windows after each step, and [a picture](pictures/a-message-over-a-game.webp) shows one message.

| Step | What happens |
|---|---|
| Another program sets the volume to 45 % during the game; the desktop's key for louder | "45%", then "50%" at the top right. Plasma's own sign for the volume isn't there, because the desktop isn't running |
| The controller goes away during the game | nothing after 1.5 seconds; after two "Your controller is disconnected." |
| It comes back; its battery falls to 12 % | "Your controller is connected."; "Your controller's battery is low." |
| While a message shows | the game is KWin's active window and has its full screen. The message lies in a small window of its own on a layer above it, which is not active |
| A click on the message, one beside it, and a key | the game gets all three, and says itself that it is still the window in use |
| Asked every three quarters of a second, four messages | the small window is there for about five seconds. 5.9 seconds after each message it is gone, and KWin has the two windows from before |
| KDE's list of windows, which the switcher and our own rules read | the message never comes up in it |
| The center button while a message shows | the menu comes, the message goes, and B leads back into the game |
| The volume while the menu is open | only the line in the menu moves |
| The same on our own screens, without a game | the message stands on the home screen, as before, and no small window comes |
| 3840 by 2160 at 175 % | the letters are sharp in the picture that KWin takes in the screen's own dots |

One fault was found on the way and repaired: the file with the small window was loaded in the background, and on the slow 4K screen of the container two changes of the volume, eight seconds apart, were not told, because it was not there yet. It is loaded in one go now, as soon as the ring on the way in is gone, which took 17 and 24 ms, and the first change is told.

On an installed system in a VM, `the-console-mode-over-other-programs` passed with 19 of 19 checks (VIRTUAL, [`vm/over-3.txt`](vm/over-3.txt)): the volume shows over the made-up game, the game stays in front, and the message is gone after some seconds.

Not shown: a graphics card, and so neither whether a game stutters when a message comes or goes nor what it does to a game that is passed on to the screen directly, to tearing or to the variable refresh rate; a real controller, over Bluetooth or with Xbox's wireless adapter; a volume that a television's remote or a headset has turned; a real game, also one in an X11 window; two screens. The lab case `the-console-mode-over-other-programs` has a check for the volume over the game, which was not run yet.

## Open again after a crash, and the switch for the password (E-1166)

On 2026-12-29, in a whole session of the base 45.20261221 in a container, with real units and the base's KWin 6.8.4 (UNIT). [`shell/again.txt`](shell/again.txt) has the steps and what each one said.

**After a crash** ([D-459](../../docs/decisions.md#d-459), changed). "The desktop" means that Plasma's shell runs.

| Case | What happens |
|---|---|
| `kill -9` at home, with Kate open (`r-crash`) | console mode runs again after about two seconds, on a machine that was busy with other things. The desktop never starts, Kate stays open, and home says "Console mode closed by itself and is back." |
| `kill -9` behind a game (`r-game`) | the game stays in front the whole time and keeps the buttons. The center button opens the menu over it, the menu knows the game, B leads back into it, and Quit leads home |
| A second one, with the menu over a game (`r-game`) | the desktop comes, with the game in front of it |
| `kill -STOP`: it hangs, twice (`r-hang`) | systemd ends it after about 15 seconds. The first time console mode is there again 1.6 seconds later, the second time the desktop |
| `kill -9` while the desktop is still ending (`r-x-crash`) | the same as at home: it doesn't wait for the desktop |
| `kill -9` at eight moments of its start, from 0 to 1.2 seconds, within half a minute (`r-x-race`) | after the first one console mode opens again, after the other seven the desktop is there |
| It crashes right after signing in, before its first picture (`r-sign`) | it starts once more and is there. No desktop has started. With the code before, the desktop came at once (`r-old-sign`) |
| It does so twice (`r-sign2`) | the desktop is there, and the next sign-in leads to the desktop |
| The desktop can't start, and console mode crashes (`r-nodesk2`), twice (`r-nodesk3`) | the first time console mode opens again, the second time KDE's own screen for signing out and turning off comes |
| Signing out with a program that doesn't close (`r-end2`), and another program over the question (`r-x-leave`) | as in E-1140, and nothing opens again while the session ends |
| Signing out while the desktop is still ending (`r-x-end2`), called off | neither of the two for about 40 seconds, then the desktop. The code before does the same (`r-old-end2`). It is KI-765 |

The first attempt put console mode's new window over the game: KWin brings every new window to the front. The window opens minimized now when a game was in front, gets its size from KWin and comes up behind the game.

**The switch for the password** ([D-609](../../docs/decisions.md#d-609)), with KWin's own lock and a limit of 12 seconds in place of five minutes (`r-lock`): switched off, the session was still open after 20 seconds without a press. Switched on again with the controller's buttons on the page, it was locked after 20 seconds, without a new sign-in in between.
`kwriteconfig6` refuses to change a setting, a group or a file that is locked with `[$i]` (`r-conf`); the switch isn't there then.

Tests: `tests/test_console_shell.py` and `tests/test_console_service.py`, and four more cases with the screens in a real Qt. Five planted faults in the screens were all noticed. The lab case `the-console-mode-in-the-desktops-place` asks for the new behavior.

On an installed system in a VM that case passed with 38 of 38 checks (VIRTUAL, [`vm/place-6.txt`](vm/place-6.txt)): console mode crashed and hung with a program open, under a made-up game and right after signing in. The first time it was open again without a desktop in between, and the game was still in front. The second time the desktop came, with the program that was open.

Not shown: the switch for the password on an installed system, a graphics card, a real game (a full-screen one that gives up when another window appears, for example), a real controller, and a wake-up from sleep with the switch off. What is left is [KI-764 and KI-765](../../docs/known-issues.md).

## Letters for the dots of the screen (E-1168)

[D-610](../../docs/decisions.md#d-610), [KI-769](../../docs/known-issues.md), on 2026-12-29. Reported from the development PC on `dev-g07d02b7` (3840 by 2160 at 175 %), not recorded: the letters on many buttons and in the ring look enlarged.

A picture of letters that is stretched has pairs of almost equal lines at regular distances. We counted them in pictures of the base's real KWin at that size (UNIT): 0.12 and more of the lines in the texts that look bad, 0.06 and less in those that look good.
Every text that was made before the first program icon was good, and every one made after it was not. The cause was found in the base's files: with that icon comes KDE's Kirigami, which calls `QQuickWindow::setTextRenderType` for the whole program.

| Pictures at 3840 by 2160, 175 % | Before | Now |
|---|---|---|
| The word in the ring | stretched | 0.0 |
| Home and Desktop in the menu, "What's open", the question before the desktop, what the buttons do | stretched | 0.0 to 0.03 |
| The page of a game, the switcher, the page "Console mode" in the settings | not looked at | 0.0 to 0.04 |

The test in a real Qt (`lab/console/screens.py`) looks at every word of its cases, at each fifth step. Three planted faults were noticed: letters drawn as curves, a button that grows without telling its word, and a page that grows with its words.
On the development PC a small window with the same words drawn in three ways was opened, and the way that is used now was the cleanest by far (reported, not recorded).

Not shown: the repaired screens on a real screen.

## Three seconds, and a dial that shows them (E-1169)

[D-611](../../docs/decisions.md#d-611), on 2026-12-29, UNIT: a whole session of the base 45.20261221 in a container with the whole look, a made-up controller, 1920 by 1080 and 3840 by 2160 at 175 %.

| Case | What happens |
|---|---|
| Held for two seconds | the notice comes at the top right after half a second, its dial fills up, and it goes when the button is let go. Nothing opens, and the journal says for how long the button was held |
| Held until it is full | console mode opens, the notice goes when console mode has a window, and the ring goes on |
| Let go before Plasma has answered with the notice's number | the notice goes as soon as the number is there |
| Other notices are on the screen | it stands above them |
| Nobody closes the notice, as when console mode doesn't open or the program has ended | it goes four seconds after the dial is full. Before a second review it stayed until somebody closed it, because KDE gives urgent notices no end |
| The PC is locked | no notice (unit test) |
| Console mode is open and the button is held for the switcher | nothing is asked of the notices, so none of another program's is closed (unit test; the second review found that one could be) |

On the development PC console mode opened with an Xbox Wireless Controller over Bluetooth while Steam was open, with the five seconds of before, and the controller stayed on (reported, not recorded).

Not shown: the notice with a real controller, over a real game, and with a graphics card.

## The slower ring (E-1170)

[D-612](../../docs/decisions.md#d-612), on 2026-12-29, UNIT, in the same container without a graphics card. By its own numbers it takes 3.1 seconds on the way in and at least 1.7 on the way out, instead of 1.8 and 0.85. There and back three times, with a program open: the desktop was there again each time, between 6.5 and 7.4 seconds after the press on "Go to desktop",
most of it for the start of Plasma on the processor and for the pictures that were taken meanwhile. A program that came late showed through the ring once, so the ring now stays over the home screen for at least half a second.

Behind the switcher it is much darker now, and what the buttons do has a ground of its own over a program: with a white window behind it the words could hardly be read before.

## Valve's own controllers (E-1171)

[D-613](../../docs/decisions.md#d-613), on 2026-12-29. The numbers of eight devices and the codes of their buttons were read in Linux 7.3's `drivers/hid/hid-steam.c` and in the list of the base's kernel, and made up in the unit tests (UNIT). A and B, X and Y, the d-pad, Start, Select and the center button lead where an Xbox controller's do, a finger on the
left pad moves nothing, and the signs are the kind "Steam". Xbox's and PlayStation's signs are as before.

Not shown: any controller of Valve's. By the same source console mode can't hear one while Steam runs ([KI-768](../../docs/known-issues.md)).

## The center button is console mode's alone (E-1172)

[D-614](../../docs/decisions.md#d-614), on 2026-12-29. Reported from the development PC on `dev-g07d02b7`, not recorded: the center button also opened Steam's overlay in a game and tried to start Big Picture, with Steam's setting for the button turned off.

UNIT: the base's own kernel (7.3.9-ogc1.1) in a small virtual PC without TGOS. A controller with the numbers and the report of an Xbox Wireless Controller over Bluetooth (`045e:0b13`) comes through `/dev/uhid`, and the kernel's own `hid-microsoft` reads it. A second program listens beside console mode, as Steam does.
[All 23 checks passed](button/own.txt), those of E-1174 included.

| Case | What the other program hears |
|---|---|
| Before | the center button: code 316 |
| Console mode takes it while it is held down | the button comes up |
| From then on | code 306, `BTN_C`. A is A. The list of the controller's buttons is the same, for a program that ran before and for one that starts now. On the old interface for joysticks it is button 2 instead of 12 |
| Console mode closes, the PC is locked, or `back` runs after the program was killed | the center button again |
| The controller disconnects and comes back | the center button, until console mode takes it again a moment later |
| A second controller connects | the same as with the first |

Not shown: a real controller, Steam itself, and the two other numbers of the list. The made-up `045e:02fd` had no center button in its report, so nothing was changed there, as it should be.

## The menu takes nothing from the game (E-1173)

[D-616](../../docs/decisions.md#d-616), on 2026-12-29. Reported from the development PC on `dev-g07d02b7`, not recorded: some games become a small window when the menu opens, with another program behind them.

UNIT: the base's real KWin 6.8.4 and Plasma in a container without a graphics card, a made-up controller, and a stand-in for a game that becomes 700 by 428 as soon as it isn't the window in use ([`lab/console/game.qml`](../../lab/console/game.qml)). With the code of that build it did what was reported. [With the new one](shell/shy.txt):

| Case | What KWin says |
|---|---|
| The menu, the settings, the switcher, the question before quitting, the power page | the game is in use and fills the screen, and the menu is a window over it without keys |
| "Keep playing", B, three presses at once | the same, without the menu |
| Home, or another program, and back | the game got small behind them. It fills the screen again within a second |
| A controller that can't be held | the game gets small behind the menu, with plain ground around it. It fills the screen again within 2.2 seconds after the menu |
| Another window opens while the menu lies over the game | that window is in use and fills the screen, and the menu is gone. The center button brings it back |
| To the desktop | the ring runs, the desktop is there, and the game is a window on it |
| An X11 game, and a click with the mouse in the menu | the same. The click opened what it was meant for, and the game stayed in use |

A second review tried the screens in a real Qt on a made-up PC and found four faults, all repaired with a test (UNIT). When the TV went away, KWin took the menu's window along, and the controller stayed held for a menu that nobody saw. What somebody typed on a real keyboard into our field for a password went into the game. With the last controller
gone, nothing on a keyboard closed the menu. And a game that leaves the full screen each time it gets it was asked without end; now it is five times.

With KWin's lock on, nothing of the menu can be seen over it.

The menu's first picture came 40 to 144 ms after the press this way, and 49 to 76 ms the way of before, drawn by the processor.

Not shown: a real game, a graphics card, a real screen that goes, and whether a game notices a window over it in another way.

## The controller is held while the menu lies over a game (E-1174)

[D-615](../../docs/decisions.md#d-615), on 2026-12-29, UNIT, in the same virtual PC as E-1172 ([output](button/own.txt)).

| Case | Result |
|---|---|
| Nothing lies over the game | console mode hears the center button and nothing else, and the other program everything |
| The menu opens while a stick is held | nothing is held until the stick is let go |
| The menu is open | it hears every button and stick, and the other program nothing, on the old interface for joysticks either |
| The program that holds is killed | the other one hears the controller again at once |
| The menu closes; the PC is locked; the controller disconnects | the same |
| A second controller connects while the menu is open | held too |

In the unit tests: a button that is still down when the menu closes, a press before the hold, a service that hangs, and a controller that somebody else has for himself.

Not shown: a real controller, a game under Proton, and sleep on a real PC. PlayStation's controllers can be read past their buttons, so they aren't held ([KI-525](../../docs/known-issues.md)).

## The performance overlay (E-1177)

[D-618](../../docs/decisions.md#d-618), on 2026-12-30: how many pictures a second a game hands to the screen, in a small window of console mode over the game ([picture](pictures/the-performance-overlay.webp)). KWin counts, and nothing of ours is in the game.

UNIT: the base's real KWin 6.8.4 and Plasma in a container without a graphics card, with stand-ins for games ([output](shell/overlay.txt)).

| Case | Result |
|---|---|
| A game in full screen that draws 50 pictures a second, 12 seconds each with the overlay off, on "Frame rate", on "Everything", and off again | the game's own list has 49.5, 49.3, 49.4 and 49.4 pictures a second, and 127, 128, 127 and 126 waits of more than 30 ms. KWin took 10.1, 10.1, 10.8 and 9.6 seconds of processor time, console mode 0.02, 0.04, 0.07 and 0.01 |
| An X11 game | 60 a second, as many as the screen has |
| A program that draws as fast as it can | 166 to 180 a second counted. The program doesn't say how many it drew, so the count has nothing to stand against there |
| Console mode's service is killed | the count goes on within 9 seconds, and the next service takes the old one's script out of KWin |
| The menu over the game | the last 30 seconds stand at the top left, the menu at the right. The game gets 40 to 47 pictures a second then in place of 60, because the processor draws the menu over it here |
| The home screen, another program, the desktop | no overlay, and no script of ours counts |
| 3840 by 2160 at 175 %, "Everything" | the overlay is sharp there. The processor manages about 20 pictures of the game a second in that size |

The script counts whenever a game is in front, also with the overlay off, because the menu says how the last 30 seconds ran. So "off" above is with the count and without the window. An earlier measurement without the count had 49.4 pictures a second, and 8.5 to 9.0
seconds of KWin's processor time; the two are from different runs, so the difference isn't the price of the count.

The case "changes once a second" of [`lab/console/screens.qml`](../../lab/console/screens.qml) gives the overlay four new seconds, and twenty new numbers of the sensors between them. It fails when the overlay draws more than five pictures then. A sensor that is shown at once, and a movement that doesn't end, both make it fail.

Not shown: a graphics card, a real game, HDR, and a variable refresh rate. In the source of KWin 6.8.4 a game goes to the screen as it is only when no other window lies over it, so with the overlay KWin draws every picture again. On a card that a game fills, such work waits behind the game's
([KI-774](../../docs/known-issues.md)). The lines for the graphics card and its memory were tried with made-up sensors only, because the container has no card.

## The arrow of the mouse, and notices that open (E-1191)

[D-630](../../docs/decisions.md#d-630), on 2026-12-30. Reported from `dev-g00708f6` on the development PC, not recorded: the arrow of the mouse appeared with the menu over a game, and a notice that was picked in the menu didn't open.

UNIT: the base's real KWin 6.8.4 and Plasma in a container without a graphics card, with a stand-in for a game, a made-up controller and a made-up mouse ([output](shell/pointer.txt), [the arrow](pictures/the-pointer.webp), [the notices](pictures/notices-in-the-menu.webp)).

| Case | Before | Now |
|---|---|---|
| The menu opens over a game, and nobody has touched the mouse | the arrow is there. Each button has an arrow of its own in Qt, and lay above the one that hides it | no arrow |
| The mouse moves | the arrow of the desktop, and nothing answers to it but a click | an arrowhead of our own. What it points at takes the one light that the controller moves, a press shows, the wheel scrolls, the right button goes back, and a slider can be dragged |
| 3840 by 2160 at 175 % | | the arrow is sharp. It has 64 by 64 dots up to 200 %, which is what a graphics card of the RX 9000 series takes for its pointer |
| A notice picked in the menu over a game | nothing: its text waited until a screen of ours was in front | it opens what it is about. Files came up over the whole screen, and "Keep playing" led back to the game in its full screen |
| A notice with an answer of its own, as a chat has | nothing | its program hears of the press, and a second later the notice is closed. In the other order the program heard of it too late |

The first repair showed the text of a picked notice over the game, with "Open" and "Clear" below it. Now each notice is a card with the sign of its sender and all of its words, so there is nothing left to open but what it is about: A opens it, X clears it, and one line clears all of them.

The cases are in [`lab/console/screens.qml`](../../lab/console/screens.qml): the arrow comes only with a real move, never two things are lit, no list slides under an arrow at rest, twelve notices of different length lie below each other and each can be seen as a whole. `tests/test_console_screens.py` puts the old faults
back in, and each makes its case fail.

Not shown: a real mouse, a graphics card, a real game. The page of TGOS Security and the pages of Settings that a notice leads to were not opened from here, because the container has no dashboard; what is asked for them is the same as on the desktop ([D-595](../../docs/decisions.md#d-595)).

## No arrow over a game (E-1198)

[D-631](../../docs/decisions.md#d-631), on 2026-12-30. Reported from `dev-g00708f6` on the development PC, not recorded: the arrow of the mouse stays on the screen in some games although they are played with a controller.

UNIT: the base's real KWin 6.8.4 and Plasma in a container without a graphics card, with a stand-in for a game, a made-up controller and a made-up mouse ([output](shell/no-arrow.txt)). KWin's own pictures say whether it draws the arrow.

| Case | Result |
|---|---|
| A game with the mouse alone, five seconds after the last movement | the arrow is there, as before. KWin has no effect from us |
| The first press of the controller, and four seconds | the arrow is gone |
| The mouse moves; a click without a movement | the arrow is there at once, and gone four seconds later |
| The same with a game under X11 | the same |
| Our service is killed, and the next one starts | the arrow stays away, and the way to the desktop takes the effect out of KWin |
| The desktop after console mode, five seconds after a movement | the arrow is there |
| The effect was switched on by hand before | it stays on after console mode |

`tests/test_console_pointer.py` has the same with a made-up KWin, and one that starts anew meanwhile.

Not shown: a real game, a real mouse, a graphics card. Which games it was isn't known, so nobody has seen yet that it helps in them. [KI-788](../../docs/known-issues.md) has the arrows that it can't hide.

## The lab on `dev-gc090059` (E-1199)

VIRTUAL, on 2026-12-30: the six cases on the developer build of c090059e, installed in a virtual machine as a player does.

| Case | Checks |
|---|---|
| `the-console-mode-in-the-desktops-place` | 38 of 38 |
| `the-center-button-opens-the-console-mode` | 36 of 36 |
| `random-presses-in-the-console-mode` | 12 of 12 |
| `the-console-mode-with-a-controller` | 64 of 73 |
| `the-console-mode-over-other-programs` | 14 of 17 |
| `the-console-mode-answers-at-once` | 15 of 16 |

- **With a controller:** the case changes the size of the picture in the settings and lets it go back. KWin moves the mouse along when the screen gets another size, and Qt told us that one leap again and again while something moved on the screen. We counted it as three moves: the arrow came, and what lay under it took the light.
  So the next press opened another line than the one somebody had chosen, and the eight checks behind it failed with it. Now a place that is told again counts for nothing. The base's KWin in a container shows the fault before the repair and not after it, and a case in [`lab/console/screens.qml`](../../lab/console/screens.qml) has it.
- **Over other programs:** the case holds that the game can be seen in every picture while the switcher is open. The switcher's ground is darker since E-1170, and the case took the dim game for none. It then looked for a program that its own helper hadn't brought to the front: KWin gives a script the number of one that was taken away, and the helper started the other one.
  The case allows for the ground now, and starts what KWin has loaded. Both were tried with the colors of this run.
- **Speed:** closing the menu took 106.6 ms at worst until the first picture, and 84.1 ms in the middle. The limit is 100 ms, and the processor draws there. On 9a53e158 it was 100.3 and 67 ms ([E-1139](#the-installed-system-e-890-e-1139)). The shadow of the menu's panel was a rectangle that was blurred again
  for each picture. Now it is Qt's own formula for such a shadow, which looks the same: in a container the first picture comes after 34 ms in place of 43, and the longest gap between two pictures is 38 ms in place of 43 (UNIT, two starts, drawn by the processor). Whether the lab's limit holds with it was for its next run, and [it does](#the-lab-on-dev-g42bcebb-e-1201).

## The lab on `dev-g42bcebb` (E-1201)

VIRTUAL, on 2026-12-30: the same six cases on the developer build of 42bcebba, which has the notices as cards and no arrow over a game (E-1198). 199 of 201 checks passed.

| Case | Checks |
|---|---|
| `the-console-mode-in-the-desktops-place` | [38 of 38](vm/place-7.txt) |
| `the-center-button-opens-the-console-mode` | [36 of 36](vm/button-2.txt) |
| `random-presses-in-the-console-mode` | [11 of 12](vm/presses-3.txt) |
| `the-console-mode-with-a-controller` | [79 of 80](vm/controller-8.txt) |
| `the-console-mode-over-other-programs` | [19 of 19](vm/over-4.txt) |
| `the-console-mode-answers-at-once` | [16 of 16](vm/speed-3.txt) |

- **Random presses:** in one of three orders the list of stores behind "Get games" lay over a game for five presses. The list opens when the service has answered, and the test had gone on by then: three presses come within 5 ms. B closed it and led back to the game. The code is as old as console mode
  ([KI-789](../../docs/known-issues.md)). Now a late answer opens nothing once somebody has gone on. The new case in [`lab/console/screens.qml`](../../lab/console/screens.qml) ends in the lab's state with the old code, and passes with the new one (UNIT).
- **With a controller:** "the mouse moves, and its arrow is there" failed by the case itself. It moved the mouse in one leap, and a leap brings no arrow, on purpose. It passed before because Qt told the same place again and again, which counts for nothing since the last run. The case moves the mouse in ten small steps now.
  Both new checks passed: over a program the arrow goes once a controller is used, and on the desktop after console mode it stays.
- **Speed:** closing the menu took 78.5 ms at worst until the first picture, and 67.6 ms in the middle. The limit is 100 ms, and it was 106.6 and 84.1 ms the time before.

**Does a slow, short move of a hand still bring the arrow?** The base's KWin in a container with a made-up mouse (UNIT, [`kwin/slow-mouse.txt`](kwin/slow-mouse.txt)), at 1920 by 1080, from the first report to the arrow:

| The mouse moves | On the home screen | In the menu over a game |
|---|---|---|
| 1 point every 8 ms | 100 ms | 99 ms |
| 2 points every 8 ms | 50 ms | 50 ms |
| 5 points every 8 ms | 18 ms | 18 ms |
| 1 point every 16 ms | 196 ms | 195 ms |
| 2 points every 8 ms, after 12 seconds at rest | 50 ms | not tried |
| 1 point every 100 ms | 1.2 s | not tried |

It takes three reports and more than 12 points in all, so 10 points in 5 reports bring none, and neither does one point every 0.3 seconds. At 3840 by 2160, drawn by the processor, moves shorter than 0.1 seconds brought none either, because Qt puts reports together while it is busy. Longer ones did after 0.3 to 0.5 seconds.

Not shown: a real mouse, one that goes to sleep by itself, a graphics card, and the two repaired cases in a virtual machine.

## Back on the desktop, and what the journal says

Two things came out of the first evening with `dev-g00708f6` on the development PC (reported, not recorded): the menu lay over Forza Horizon 6 without taking its full screen away, and Steam stayed in Big Picture after the way back to the desktop, where its large overlay came over a game.

- Console mode tells Steam to leave Big Picture now, when it had opened it and a window of Steam's is still there. It does that with `steam://close/bigpicture`, once the desktop is there. Valve's own list of addresses doesn't have this one; [Sunshine](https://raw.githubusercontent.com/LizardByte/Sunshine/master/src_assets/linux/assets/apps.json) uses it on Linux. UNIT for what is asked of systemd; with a real Steam it is **[UNTESTED]**.
- The journal has the size in which console mode draws, and says when the menu lies over the game with the controller held, or why it doesn't.

## The first use on a real PC (E-899)

The development build of 598eb3a3 was opened on the development PC on 2026-12-29 and used with an Xbox Wireless Controller over Bluetooth (reported, not recorded). Three things were wrong on the screen. Each was then seen in a container with the same code, and is repaired (UNIT):

| What was wrong | Why | Now |
|---|---|---|
| The arrow of the mouse stayed on the screen while the controller was used | Nothing in console mode ever hid it | It is not there until the mouse moves. It goes with the next press of the controller or of a key, and after three seconds at rest. A table that shakes does not bring it. [`kwin/pointer.txt`](kwin/pointer.txt) has each step in the base's KWin, with the code before and after |
| "Stay" and "Desktop" stood at the left under the question, with an empty place beside them | Every question had its answers in a row from the left, as wide as their words | [The answers of every question](pictures/the-way-to-the-desktop.webp) are equally wide and centered, and so is the text |
| Names of Wi-Fi networks ran off the gray card | A list that is longer than the screen was drawn 14 points past the lower end of its card, and cut there | [A long list](pictures/settings-wifi.webp) ends after a whole line, inside the card, and a thin bar says that there is more. The same list draws Bluetooth, sound and every choice on the right side |

The cases for it are in [`lab/console/screens.qml`](../../lab/console/screens.qml): the place of the answers of every question, names of up to 256 letters and lists of 26 lines on every screen, and the arrow with each button. All three fail on the code before. The lab case `the-console-mode-with-a-controller` looks for the arrow too, on the installed system (E-890): it wasn't there before the mouse was touched, came with it, and went with the controller.

Not shown: how the arrow behaves when Steam moves it with a controller, which some of Steam's layouts for the desktop do.

## Presses at random (E-892)

[`lab/console/monkey.qml`](../../lab/console/monkey.qml) presses everything in an order that a number decides, faster than a person can, while games open, close and fail at random, and notices come in between. After each press it looks whether the screens are in a state that nobody should get into. At the end B has to lead home.

Every run is 3,500 presses, drawn by the processor in a container with the base's Qt, made-up networks, sound and TV, and a stand-in for the list of windows (UNIT, 2026-12-28). On the installed system it was the real list of windows, and 4,000 presses in each run ([E-1139](#the-installed-system-e-890-e-1139)).

| Orders | Code | Result |
|---|---|---|
| 41, 42, 43 | before the question about a program that does not close | nothing found |
| 51, 52, 53, with the menus' last entries chosen more often | with it | **one fault:** when a game that never opened was given up in the moment somebody asked to quit it, "Quit this game?" stayed on the screen without a game. Both answers led on, so nobody was stuck |
| 51, 52, 53 again | with the repair | nothing found; each ended on the home screen after at most one press of B |

[`random.txt`](random.txt) has where the last eight were, state by state.

**One moment that is allowed since 2026-12-30.** In a lab run on `dev-ga3fb22e` (VIRTUAL, [run 52713767486](https://github.com/mattgrass2001-bit/tgos/actions/runs/52713767486), 11 of 12 checks) one press of 4,000 in the second order was reported: X had closed the last thing that lay over a program, and the program wasn't in front yet.
That comes a moment later, once the press is over. So the test looks again then, and reports it only if the program is still behind our window. In a container with the base's KWin (UNIT) the same state was made on purpose: the test before reports it, the new one doesn't, and with the line taken out that brings the program to the front the new one reports it too.
A new case in [`lab/console/screens.qml`](../../lab/console/screens.qml) has the likeliest way there, a game that hasn't opened and is given up in the menu over its launcher. The launcher is in front again, also when the center button is pressed together with X.

## Speed (E-893)

`bench/consoleperf.py`, five fresh starts, a library of 300 games with covers of real size, 1920 by 1080, drawn by the processor (four cores, no graphics card). The limit without a graphics card is 100 ms for both.

All 48 steps are within the limits ([`speed.txt`](speed.txt), 2026-12-28): the slowest answer is 60 ms (the next tab in the library), the longest stop in a movement 58 ms (coming back to the home screen), both medians of the five starts. The worst single values are 74 ms and 66 ms. Nothing is drawn while nobody presses anything.

On a PC with a graphics card the limits are 50 ms and two refreshes of the screen. That is [step 16](../../docs/console-mode.md#what-only-a-real-pc-can-answer).

## The review (E-894)

A second line of work read all of it on 2026-12-24 and tried what it found: 52 faults, 10 of them high. A third look confirmed every one. The worst:

- "Quit game" closed every program that had been opened after the game.
- "Turn off" opened KDE's own question, which needs a mouse.
- A game that never opened could not be quit, and no other one could be started.
- Bluetooth could be switched off with the only controller, and not on again.
- A resolution that the TV cannot show could stay, because going back was tried once.
- A program of the desktop could take the place of the console's other half and tell the page Security what it liked. That can be made harder, not impossible ([KI-527](../../docs/known-issues.md)).

All 52 are repaired. On the code from before, 48 of the new tests fail and 7 cannot even start.

## Not shown

- With the repairs of E-1172 to E-1174: a real Steam, and a record of a real game under Proton ([KI-525](../../docs/known-issues.md), [KI-526](../../docs/known-issues.md)).
- The exchange with the desktop with a graphics card. On an installed system in a VM it was seen (E-890).
- How smooth it is on a graphics card, at 120 Hz, and at 4K.
- HDR and variable refresh rate: the switches were tried with a made-up TV.
- Heroic, Lutris and Epic's launcher with a real game.
- Bluetooth pairing with a real controller, and waking from sleep.
- Opening console mode with the center button of a real controller, and whether that controller stays on.
