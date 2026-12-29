# Console mode: what was seen where (E-890 to E-899, from 2026-12-24 on)

What it is: [docs/console-mode.md](../../docs/console-mode.md). Its files: [packaging/console](../../packaging/console/README.md). Why it is built this way: [D-450 to D-454](../../docs/decisions.md#d-450). For version 0.9.

**Almost nothing on this page was seen with a real controller, a television, a graphics card, a real launcher or a real game.** The one exception is [the first use on a real PC](#the-first-use-on-a-real-pc-e-899), and [the seventeen steps](../../docs/console-mode.md#what-only-a-real-pc-can-answer) are for the rest.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests: `tests/test_console.py`, `tests/test_pad.py`, `tests/test_library.py` | The console's other half with a stand-in for the session bus, the TV, systemd and `/dev/input`; the readers of the launchers' files on made-up ones; the installation; the build's own check | UNIT |
| A container with the pinned base (45.20261221) | The base's real KWin 6.8.4 and Plasma on a virtual screen, console mode installed as the image build does it, a stand-in for Steam ([`lab/console/launcher.sh`](../../lab/console/launcher.sh)) and one for its games. Another one with the base's Qt 6.12.1 and made-up networks, sound outputs and a TV, for every settings page | UNIT: nothing started |
| `tests/test_console_screens.py` ([`lab/console/screens.py`](../../lab/console/screens.py)), in every run of the unit tests, and in every built image with its own Qt | The screens themselves in Qt without a screen, on a PC that is made up: somebody presses buttons, windows, networks and devices come and go, and each case says what has to come of it | UNIT |
| The lab cases `the-console-mode-with-a-controller`, `random-presses-in-the-console-mode`, `the-console-mode-answers-at-once` (`lab/edge-cases.py`) | An installed TGOS in a VM on one of GitHub's machines, with a controller that the kernel makes up, the system's own services, a made-up Wi-Fi router, sound card and TV | VIRTUAL |

## What it looks like

From the containers, at 1280 by 720, with made-up games that have no pictures of their own: [home](pictures/home.webp), [the menu over a game](pictures/menu-over-a-game.webp), [a program that holds up a restart](pictures/a-program-does-not-close.webp), [Bluetooth](pictures/settings-bluetooth.webp), [a new picture that goes back by itself](pictures/a-picture-on-trial.webp), [the way to the desktop](pictures/the-way-to-the-desktop.webp), [a long list of networks](pictures/settings-wifi.webp), [typing with the controller](pictures/typing.webp).

## The installed system (E-890)

Not run yet.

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

The first two were tried in KWin, the others with the screens in a real Qt or in Node (UNIT). For each repair a test fails when it is taken out: we took 29 out one after another. That was not so before: the repairs for the crash, for the Delete key and for "Get games" had none, although this page said that every repair has one.

What stays: a window of which systemd can't say whose it is counts as the game's when it opens while the game starts. And when Steam's first message is open and somebody chooses "Stop", the message stays open behind the screens and needs a mouse.

## The first use on a real PC (E-899)

The development build of 598eb3a3 was opened on the development PC on 2026-12-29 and used with an Xbox Wireless Controller over Bluetooth (PHYSICAL; what follows was reported, not recorded). Three things were wrong on the screen. Each was then seen in a container with the same code, and is repaired (UNIT):

| What was wrong | Why | Now |
|---|---|---|
| The arrow of the mouse stayed on the screen while the controller was used | Nothing in console mode ever hid it | It is not there until the mouse moves. It goes with the next press of the controller or of a key, and after three seconds at rest. A table that shakes does not bring it. [`kwin/pointer.txt`](kwin/pointer.txt) has each step in the base's KWin, with the code before and after |
| "Stay" and "Desktop" stood at the left under the question, with an empty place beside them | Every question had its answers in a row from the left, as wide as their words | [The answers of every question](pictures/the-way-to-the-desktop.webp) are equally wide and centered, and so is the text |
| Names of Wi-Fi networks ran off the gray card | A list that is longer than the screen was drawn 14 points past the lower end of its card, and cut there | [A long list](pictures/settings-wifi.webp) ends after a whole line, inside the card, and a thin bar says that there is more. The same list draws Bluetooth, sound and every choice on the right side |

The cases for it are in [`lab/console/screens.qml`](../../lab/console/screens.qml): the place of the answers of every question, names of up to 256 letters and lists of 26 lines on every screen, and the arrow with each button. All three fail on the code before. The lab case `the-console-mode-with-a-controller` looks for the arrow too, on the installed system (E-890, not run yet).

Not shown: how the arrow behaves when Steam moves it with a controller, which some of Steam's layouts for the desktop do.

## Presses at random (E-892)

[`lab/console/monkey.qml`](../../lab/console/monkey.qml) presses everything in an order that a number decides, faster than a person can, while games open, close and fail at random, and notices come in between. After each press it looks whether the screens are in a state that nobody should get into. At the end B has to lead home.

Every run is 3,500 presses, drawn by the processor in a container with the base's Qt, made-up networks, sound and TV, and a stand-in for the list of windows (UNIT, 2026-12-28). The installed system gets the same presses with the real list of windows (E-890).

| Orders | Code | Result |
|---|---|---|
| 41, 42, 43 | before the question about a program that does not close | nothing found |
| 51, 52, 53, with the menus' last entries chosen more often | with it | **one fault:** when a game that never opened was given up in the moment somebody asked to quit it, "Quit this game?" stayed on the screen without a game. Both answers led on, so nobody was stuck |
| 51, 52, 53 again | with the repair | nothing found; each ended on the home screen after at most one press of B |

[`random.txt`](random.txt) has where the last three were, state by state.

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

- Whether a game hears the buttons that are meant for our menu ([KI-525](../../docs/known-issues.md)), and whether Steam's own menu comes with ours ([KI-526](../../docs/known-issues.md)).
- How smooth it is on a graphics card, at 120 Hz, and at 4K.
- HDR and variable refresh rate: the switches were tried with a made-up TV.
- Heroic, Lutris and Epic's launcher with a real game.
- Bluetooth pairing with a real controller, and waking from sleep.
