# Console mode

Console mode is a second interface for the whole PC, made for a television and a controller, with the look of the desktop and the same games. It takes the desktop's place: while it is open there is no desktop, no bar and no start menu behind it, and leaving it brings
them back. It is optional: it opens from the start menu, with the controller, or in place of the desktop after signing in when somebody switches that on, and one folder leaves it out of a version.

**State on 2026-12-29: complete as a first version, for version 0.9 ([D-450](decisions.md#d-450) to [D-459](decisions.md#d-459)).** It has run in containers with the real base (UNIT), and on 2026-12-29 on an installed system in a virtual PC (VIRTUAL, [E-890](../evidence/console-mode/README.md#the-installed-system-e-890-e-1139)). On a real PC it was
[opened once](../evidence/console-mode/README.md#the-first-use-on-a-real-pc-e-899), with a controller, before the switcher was there and when the desktop still ran on behind it, and used for an evening with the next build (reported, not recorded). What was wrong then is repaired and hasn't been back on a PC yet. Nothing here was seen with a television or a real launcher. [What only a real PC can answer](#what-only-a-real-pc-can-answer) is a list of short steps for that.

How we know what is written here: **read** means read in the base 45.20261221 (Plasma and KWin 6.8.4, Qt 6.12.1, SDL 3.4.22), in the sources of these versions or on a page that is linked. **Tried** means run, with the level in
[what was tried](#what-was-tried).

## What it does

- **Home:** the games that were played last, with the picture and the name of the one that is chosen, and Library, Get games and Settings behind them.
- **Library:** every installed game of Steam, Heroic (Epic Games, GOG, Amazon Games and ZOOM Platform), Lutris and Epic's own launcher, with a tab for each store. Not yet: programs that somebody added to Steam by hand.
- **A page for each game:** play, last played, play time, size. The picture and the name of the game stay where they are from the home screen to this page and to the start of the game; only what lies over them changes.
- **What the buttons do** stands at the bottom right, at the same place on every page, in every list and at every question.
- **The menu over a game,** by the controller's center button, with the game in sight behind it: keep playing, home, quit, volume, where the sound goes, what's open, settings, the desktop, the controller's battery, power, and the notices that came meanwhile. One game at a time: starting a second one asks to quit the first. When the first was open before console mode, both can stay.
  The settings, every list and every question that the menu leads to lie over the game too ([D-607](decisions.md#d-607)).
- **Small messages over a running game,** at the top right for about five seconds: the controller's battery is low, the last controller is disconnected, one is connected again, and the volume when a key, a remote or a headset has turned it. The game stays in front and gets every press, also a click on the message.
  Each one is a window of its own that is gone again after the message ([D-608](decisions.md#d-608)). While it is there KWin can't pass the game's picture on to the screen as it is; what that costs was not measured with a graphics card.
- **Other programs, and games that run in a window,** get the whole screen: KWin's own full screen, as if somebody had chosen it in the menu of the window. On the way to the desktop they get their size back. Windows with one size, questions and Steam stay as they are. A browser hides its tabs then, as with F11.
- **A window that asks for a password or a file** stays in sight. It lies over what was there, which gets dark, and a line says that it needs a mouse or keyboard. The center button and B lead back to it, and so does the switcher.
- **A switcher:** the center button, held for half a second, shows everything that is open side by side: the picture of a game or the icon of a program, and its name. What was used last stands first, Home and Desktop stand at the end, and the controller is on the window that somebody came
  from before this one. A goes there, X closes it, B goes back. The menu leads there too: "What's open". It reads KDE's list of windows and shows no picture of what is in them ([D-458](decisions.md#d-458)). A program that is made for a mouse says so.
  Programs without a window that would sit in the desktop's tray, such as a voice chat, have a card there too that says "In the background".
- **Notices:** while no game is in front, one line at the top says from whom something came. All of them wait in the menu under "Notices", each as a card with all of its words: A opens what it is about, X clears it. An urgent one is asked in large, also over the home screen, and has to be closed.
- **Get games** opens a launcher that is on the PC: Steam in its own full-screen interface, Heroic and Lutris as they are. What works only on the desktop, such as setting up a network with a user name, says so and has a button that leads there.
- **Settings:** Wi-Fi with passwords and the network cable, Bluetooth with pairing, sound outputs and microphones, resolution, refresh rate, HDR and variable refresh rate, updates, the result of the security checks with the names of what needs attention, starting in console mode after signing in, and whether the PC asks for the password after sleep and breaks.
- **Turning off and restarting.** When a program on the desktop doesn't close, for example because it asks whether to save, the question comes to the TV: go back, or turn off anyway.
- **Typing with the controller** in fields of its own. A keyboard that is plugged in types there too.
- Reduced motion, names for a screen reader, and English only.

## Getting in and out

- **In:** the start menu, "Console Mode". What is open stays open. When its own picture is on the screen, the desktop behind it ends; while the desktop still copies files, it stays until they are done, and console mode says so.
- **In with the controller:** hold the center button (Xbox, PS, home) for three seconds on the desktop, also with a game in front, which stays open. From half a second on, a notice at the top right shows a dial that fills up ([D-611](decisions.md#d-611)). A shorter press opens nothing here and is Steam's, as before. While the PC is locked nothing listens. It is on by default ([D-605](decisions.md#d-605)), with a switch in Settings.
- **After signing in:** "Start in console mode after signing in", which is off. The PC then starts in console mode, and no desktop starts before it.
- **Both switches** are in Settings on the desktop, on the page "Console Mode" right at the top of the list, with a button that opens console mode, and in console mode's own settings under "Console mode". Each has one home, so both places show the same: the first is an entry in the person's list of what starts by itself, which KDE's page for that list shows too, and the second is systemd's mask for the unit.
- **On the way in** a ring lights up from blue to red, with TGOS's shield in it, and opens onto the home screen. It is there after about a third of a second and covers the time that the screens need. A press of any button opens it at once.
- **Out with the controller:** the center button, then Desktop. The ring closes and cools down while the desktop starts behind it, and console mode closes once the bar is there, wherever the ring is by then. Words come only when that takes longer than three seconds. A game that is open stays open, minimized in the taskbar.
- **Out with a keyboard:** Alt+F4 asks the same question.
- **With animations turned off** in KDE's settings there is no ring: the home screen is there as soon as it is ready, and on the way back stand the words "Opening your desktop…". After a crash there is none either.
- **When the desktop doesn't start,** console mode stays and says so: "Stay here" or "Try again". The PC can be restarted from the menu.
- **When console mode crashes or hangs,** systemd ends it, a hang after 20 seconds at most, and it opens again by itself, about two seconds later. No desktop comes up in between. A game that was in front stays in front and keeps the buttons; console mode takes its place behind it. Otherwise the home screen is there and says "Console mode closed by itself and is back."
- **When that happens a second time within ten minutes,** the desktop comes back by itself with everything that was open, and a notice says why. The next sign-in leads to the desktop then, once, also with the switch above. The same when console mode crashes twice right after signing in, before its first picture.
- **When neither of the two starts,** KDE's own screen for signing out, restarting and turning off comes.
- **For an account that never opens it,** one small program of it runs, the one that waits for the center button (19 MB). With that switched off, nothing of it runs. At each sign-in a few lines of shell look whether the switch is on. And when the PC goes off while a new picture is on trial, the next sign-in starts the service once, which brings the old picture back and ends ([D-453](decisions.md#d-453)).

All of this was [tried in a whole desktop session](../evidence/console-mode/README.md#console-mode-in-the-desktops-place-e-1140) of the base in a container (UNIT, E-1140).

## How it runs

**It takes the place of Plasma's shell, the program that draws the desktop, its bar and the start menu, and leaves the rest of the session as it is** ([D-459](decisions.md#d-459)). KWin stays the compositor, so windows, games and the lock don't notice the exchange. `tgos-console-mode.service` runs it, a
unit of the person's own systemd: it reports when it is there, gives a sign of life every five seconds, and whatever way it ends, its last step is to start the desktop, unless the session ends too. After the first crash in ten minutes that step has a second unit, `tgos-console-again.service`, start console mode in place of the desktop. Console mode has no right that other programs lack, and no kernel parameter, no root service and no boot entry come with it.

This way what TGOS hangs on the desktop session goes on working: the lock screen, new devices that wait while the PC is locked ([D-273](decisions.md#d-273)), the password dialogs, and the limits that keep the desktop alive when memory runs short
([D-280](decisions.md#d-280)). It is also the compositor of the matches we have on record: [eight Fortnite matches](../evidence/physical/fortnite-2026-12-13-and-14.md) with Easy Anti-Cheat for Linux v2 (PHYSICAL).

| Part | What it is |
|---|---|
| The screens, [`packaging/console/qml`](../packaging/console/README.md) | Qt Quick. Networks, Bluetooth, sound outputs, windows and power come from the parts of KDE that the desktop uses, so passwords and pairings are the same ones |
| The program, [`src/tgos/console/app.py`](../src/tgos/console/app.py) | The base has no program that shows a file of ours, and the image is built without a compiler. So this calls seven public functions of Qt. The build stops when Qt lacks one of them |
| The exchange, [`src/tgos/console/shell.py`](../src/tgos/console/shell.py) | Ends the desktop once console mode is on the screen, starts it before console mode closes, and after a crash opens console mode again or brings the desktop back. One of the two is always there |
| The other half, [`src/tgos/console/service.py`](../src/tgos/console/service.py) | A process of its own on the session bus, started by the first question and gone with the screens. It reads the controllers ([`pad.py`](../src/tgos/console/pad.py); where their buttons are: [`buttons.py`](../src/tgos/console/buttons.py); what is console mode's alone: [`own.py`](../src/tgos/console/own.py)) and answers what KDE has no part for ([`facts.py`](../src/tgos/console/facts.py)): the picture on the TV, updates, the security checks, the launchers. For the performance overlay it has KWin count the game's pictures ([`pictures.py`](../src/tgos/console/pictures.py)), and after the first press of a controller it has KWin hide the mouse's arrow ([`pointer.py`](../src/tgos/console/pointer.py)) |
| The way in with a controller, [`src/tgos/console/button.py`](../src/tgos/console/button.py) | `tgos-console-button.service` runs with the desktop session. It opens the controllers read-only and has the kernel hand over the center button alone, so a stick that moves doesn't wake it up. While the PC is locked, or nobody can say whether it is, no controller is open. After half a second it shows a notice, whose dial is the look's ([`Holding.qml`](../packaging/look/README.md#the-notices-and-the-calendar)). After three seconds it asks the kernel whether the button is still down, looks whether the PC is locked, the session is the one on the screen and doesn't end, and console mode isn't open already, and has the person's systemd start `tgos-console-mode.service` |
| The page in Settings, [`packaging/console/settings`](../packaging/console/settings) | A plugin for KDE's System Settings, made of KDE's own forms and compiled with the parts of the look, because Settings takes a page in no other way ([D-606](decisions.md#d-606)). It holds no setting: `tgos-console-settings` reads and changes both switches with the lines of `facts.py` that console mode uses, in a process of its own, and the page asks again when somebody changes one elsewhere |
| The games, [`src/tgos/console/library.py`](../src/tgos/console/library.py) | The launchers' own files, read only. Offline, with the pictures that the launchers already saved. A process of its own reads them, and has 4 seconds: a drive that doesn't answer costs its own games and not the others |

| Instead of this | Why not |
|---|---|
| A session of its own, to choose on the sign-in screen | Going to the desktop would mean signing out, which closes every game and program |
| A gamescope session, as SteamOS has it | None of the above runs there. By default gamescope also puts a Vulkan layer into every game. We found no record of a match with Easy Anti-Cheat for Linux v2 in it |
| Steam's Big Picture, recolored | It is closed, its license allows no changes, and other launchers' games are entries added by hand |
| [Plasma Bigscreen](https://plasma-bigscreen.org/) | It lists programs, not games, and [gets the controller back badly after a game](https://bugs.kde.org/show_bug.cgi?id=523725) |
| [Universe](https://github.com/ilyasturki/universe) (MIT) | The closest to what we want. It starts Steam's games without Steam's own way and freezes a game when somebody goes home, both wrong for games with an anti-cheat |

## What always holds

1. **It never starts a game or a launcher as its own child.** The person's own systemd opens the launcher's entry of the start menu with the address of the game (`steam://`, `heroic://`, `lutris:`, `com.epicgames.launcher://`), as the start menu does. In Protected Gaming Mode a
   program may open the memory of what it started ([INV-22](security-invariants.md#inv-22)), so a console that started games could read all of them. The lab case walks from a started game up to the first process and fails when the console is on the way.
2. **Nothing goes into a game:** no library, no Vulkan layer, no made-up controller, key or pointer. The small messages over a game are a window beside it, on KWin's layer over all others. While a game is in front the console listens for the center button only, and so does the program that waits for it on the desktop. Neither sends anything to a controller.
   While console mode is open, the kernel's own table gives the center button of an Xbox controller over Bluetooth another code, so Steam doesn't hear it ([D-614](decisions.md#d-614)). While our menu lies over a game, the controller's buttons are the menu's alone ([D-615](decisions.md#d-615)).
3. **It never freezes a game**, never claims to be a Steam Deck, and records nothing by itself.
4. **The lock is KWin's.** The console draws no lock of its own. While the PC is locked it does not listen to the controller at all.
5. **Starting in console mode and signing in without a password are two switches.** The first is an entry in the person's own autostart list. The second is KDE's own setting, asks for the administrator's password, and is off.
6. **Nothing in TGOS says that an anti-cheat allows it.** The [requirements of Easy Anti-Cheat for Linux v2](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) name no interface of this kind. [BattlEye's answers](https://www.battleye.com/support/faq/) say that overlays
   which are not cheats "are generally supported unless desired otherwise by the game developers", without naming Linux.
7. **One of the two is always there:** the desktop or console mode. The desktop ends only after console mode has drawn its first picture, and console mode closes only after the desktop's bar is there.
8. **A new picture on the TV goes back by itself** after 15 seconds unless somebody says that it can be seen, also when the PC was turned off meanwhile.

## Measures for the couch

For a sheet of 1920 by 1080 points that is scaled to the screen: margins of 96 and 60, letters of 28, 32, 44 and 56 and only the name of a game larger, corners 44, 32 and 22. Everything ends above one line at the bottom, where the buttons are named. The colors are the desktop's own for dark, and a test compares them. The chosen thing grows, gets light and a ring in white and near-black, so that it
can be seen on any picture. Contrast is at least 4.5 to 1. Over a running game a panel is nearly solid, because words on clear glass over a moving picture are hard to read. A movement is a spring without overshoot that can turn around at any moment: one time for what is pressed, one for what changes its place, one for what comes from the side.

**What lies above what:** at the bottom one of our pages, then the program or the game, then a question of somebody else's, then our menu and what it leads to. What is on top alone has the buttons. B goes one step back. The center button closes everything that lies over a program and leads straight into it.

| Button | On our screens | In a game |
|---|---|---|
| A / Cross | open, play | the game's |
| B / Circle | one step back, never ends a game | the game's |
| X / Square | in the menu over a game: quit, after one question; in the switcher: close, and what could be a game asks first; while typing: delete | the game's |
| Y / Triangle | more about the chosen game; while typing: space | the game's |
| Center button, held for half a second | everything that is open | the same |
| Center button, held for three seconds on the desktop | opens console mode | the same, with a game of the desktop in front |
| Center button | our menu; not while something is typed or a question holds up a restart | our menu. Steam hears the button too with every controller but Xbox ones over Bluetooth: [step 4](#what-only-a-real-pc-can-answer) |

**The game stays as it is** while something of ours lies over it: in use, in its full screen, and without hearing the controller. That is so with every controller that Steam and Proton can't read in a second way. With PlayStation's the game may leave the full screen; behind it is plain ground, and it gets the full screen back with the end of the menu.

**The performance overlay** shows how a game runs, at the top left: the frame rate alone, or also the slowest picture of each second, the graphics card, the processor and the memory. The menu over the game has a line for it, and so have the settings. It is off by default. KWin counts the pictures, so nothing is loaded into the game ([D-618](decisions.md#d-618)). What it costs on a full graphics card isn't measured yet ([KI-774](known-issues.md)). The menu over the game says how the last 30 seconds ran, also with the overlay off.

**A mouse works too.** Its arrow is on the screen only while the mouse moves and for three seconds after that, and goes with the next press of the controller or of a key. What it points at is lit as with the controller, the wheel scrolls, and the right button goes back ([D-630](decisions.md#d-630)). Over a game KWin hides the arrow in the same way once a controller has been used, and never for somebody who only uses the mouse ([D-631](decisions.md#d-631)). An arrow that a game draws itself stays ([KI-788](known-issues.md)).

## What was tried

The [record](../evidence/console-mode/README.md) has each run with its output. In short:

| What | Level | Result |
|---|---|---|
| The installed system: start menu, home, a game that starts, runs, hangs and quits, a program beside it, notices, stores, every settings page, a Wi-Fi with a wrong and a right password, a new resolution, the lock, starting in console mode after signing in, a crash, a hang, a desktop that can't start, restarting and turning off | VIRTUAL, E-890 | as described here. One small fault: a screen reader found nothing in the switcher, repaired after that run ([KI-534](known-issues.md)) |
| The exchange with the desktop in a whole session of the base: systemd, Plasma's own start, KWin and the desktop | UNIT, in a container, E-1140 | as described here. Killed, hung or with broken parts, one of the two was there each time |
| Quitting and turning off with the base's real KWin and Plasma, other programs open | UNIT, in a container, E-891 | as described here |
| Thousands of presses at random, in every screen | UNIT in a container, E-892; VIRTUAL on the installed system, E-1139 | six runs of 3,500 presses found one fault, which is repaired; three more with the repair found nothing. On the installed system three runs of 4,000 presses: nothing crashed or got stuck, and one error in the log, which is repaired ([E-1139](../evidence/console-mode/README.md#the-installed-system-e-890-e-1139)) |
| Speed: the answer to each press and the longest stop in a movement | UNIT in a container, E-893; VIRTUAL on the installed system, E-1139 | without a graphics card a press shows after 60 ms or less, and the longest stop in a movement is 58 ms (medians of five starts, the limit is 100 ms for both). On the installed system, without a graphics card too: 67 ms and 67 ms or less (medians of fifteen times). One of the nine steps was over the limit once: closing the menu, with 100.3 ms (E-1139) |
| The ring on the way in and out, with the base's real KWin and desktop, on a screen at 175 % | UNIT, in a container without a graphics card, E-1141 | it goes on while the screens are being made, the bar of the desktop never lies over it, and with animations turned off it isn't there. How smooth it is with a graphics card was not measured |
| The first use on a real PC, with an Xbox Wireless Controller over Bluetooth | reported from the development PC, not recorded; the repairs UNIT, E-899 | three faults in what the screens look like: the arrow of the mouse, the place of the answers, long lists. Repaired |
| A program and a game under our menu, on a screen of 3840 by 2160 at 175 % that was open on the desktop before; there and back; everything with a controller | VIRTUAL, E-1141 | 15 of 15 and 24 of 24 checks passed, and 76 of 78 with a controller: once the games came later than the case waited, and a screen reader didn't get the name of the game in the menu. Both are repaired, without another run |
| The settings over a program, KWin's full screen, a password window over a game and over the home screen | UNIT, in a container with the base's real KWin, E-1142; the settings and the full screen VIRTUAL on the installed system | as described here; 18 of 18 checks passed |
| One picture and name for three pages, the buttons at one place, every screen looked at | UNIT, in a container with the base's real KWin, E-1167 | as described here |
| The small messages over a game that fills the screen, with a real sound server and a controller that is made up: the game's focus and full screen, a click on the message, the menu meanwhile, and 3840 by 2160 at 175 % | UNIT, in a container with the base's real KWin and without a graphics card, E-1165 | as described here. After each message KWin has the same windows as before. On an installed system in a VM the volume over a game does the same (VIRTUAL) |
| The switcher with the base's real KWin | UNIT, in a container, E-1138 | as described here |
| The center button on the desktop, with a controller that the kernel makes up: 3, 4.5 and 12 seconds, a second controller that says the same press, one that goes away while it is held, the lock | UNIT: the base's own kernel in a small virtual PC without TGOS, E-1163 | opens once after the time was over, and only then. That was five seconds then. 18.6 MB of memory, 9.8 MB of it its own. It didn't wake up once while a stick moved 5,794 times in 20 seconds |
| The same in a whole session of the base, with a made-up controller: on the desktop, with a game in front, with the lock on, after a crash of the program, switched off | UNIT, in a container, E-1163 | console mode lies over the game, which stays open. systemd is its parent |
| The page in Settings: both switches with a mouse, with the keys and as a screen reader finds them, a change that fails, one that is made elsewhere, the button that opens console mode, the search | UNIT, in a container with a whole session of the base, E-1164 | as described here. Console mode is a child of systemd, and Settings stays open and answers meanwhile |
| The center button and the page on an installed system: held for 3, 6 and 12 seconds on the desktop and in a game, the lock, a controller that comes later, both switches from either side | VIRTUAL, E-1163 | 36 of 36 checks passed |
| Console mode crashes at home, under a game, at eight moments of its start and right after signing in, or hangs: once, and a second time. The switch for the password with KWin's lock | The crash and the hang VIRTUAL, on an installed system in a VM; its early moments and the switch UNIT, in a container with a whole session of the base, E-1166 | as described here. [Not shown](../evidence/console-mode/README.md#open-again-after-a-crash-and-the-switch-for-the-password-e-1166): the switch on an installed system, a real game, a graphics card |
| Every letter of console mode at 3840 by 2160 and 175 %, before and after | UNIT, in a container with the base's real KWin and Qt, E-1168 | before, letters that were made after the first program icon were drawn too small and enlarged by a seventh. Now none is. On the development PC the three ways to draw letters were compared on its own screen, and this one was chosen (reported, not recorded) |
| The notice with the dial: held for two and for three seconds, let go early, other notices beside it, at 1920 by 1080 and 3840 by 2160; the slower ring; there and back three times | UNIT, in a container with a whole session of the base, E-1169 and E-1170 | as described here. The desktop was there again each time |
| Valve's own controllers, by their numbers and codes | UNIT, made up, and read in the kernel's source, E-1171 | they have their own signs. Whether console mode hears one is open ([KI-768](known-issues.md)) |
| The center button and the whole controller as console mode's own, with the base's kernel and its driver | UNIT, in a small virtual PC with a made-up Xbox controller over Bluetooth, E-1172 and E-1174 | as described here, 23 of 23 checks passed. No real Steam and no real game |
| A game that leaves the full screen when it isn't the window in use, below everything that console mode can put over it | UNIT, in a container with the base's real KWin, E-1173 | it stays full and in use. Before, it became a small window with another program behind it |
| The performance overlay over a game that draws 50 pictures a second, over one under X11, after a crash of the service, and at 3840 by 2160 and 175 % | UNIT, in a container with the base's real KWin and without a graphics card, E-1177 | the game's pictures come as evenly as without it |
| The arrow of the mouse over a game and on every screen, and a notice that opens Files or is answered to its program | UNIT, in the same container, E-1191 | as described here |
| The arrow over a game under Wayland and one under X11, with the mouse alone and with a controller, after a crash of the service, and back on the desktop | UNIT, in the same container, E-1198 | as described here |
| Controllers of many makes, by their numbers and codes | UNIT, all made up, E-895 | the buttons are where SDL has them |
| The pages of the settings with made-up networks, controllers, sound outputs and TVs | UNIT, in containers, E-896 and E-897 | as described here |
| The screens themselves with a real Qt, on a PC that is made up | UNIT, in every run of the unit tests and in the image checks of a pull request | 125 cases, four of them press anything at all while windows come and go |
| A review by a second line of work: 52 faults, each confirmed by a third look | read and tried, E-894 | all repaired, with tests |

## What only a real PC can answer

Short steps, in the order of an evening on the couch. Each is a yes or a no, and a no is worth writing down with the game's name and the controller. [UNTESTED] on real hardware, all of them.

**Getting in**

1. Open Console Mode from the start menu. Does it fill the whole TV, with nothing cut off at the edges? Center button, Desktop: does the desktop come back with everything that was open?
2. Move around with the stick and with the d-pad. Does every press answer at once? Does anything stutter?

**Playing**

3. Start a Steam game. Does it come to the front by itself?
4. Press the center button in the game. Does our menu come, and does the game keep its full screen? Does Steam do anything: its overlay, or Big Picture? With an Xbox controller over Bluetooth it shouldn't ([D-614](decisions.md#d-614)). Then hold the button for a second: does the switcher come? Once with another controller, if there is one.
5. With our menu open, press down a few times and A on Volume. Did the game react to any of it? Look at the character or the game's own menu. Close the menu: does the game hear the controller at once?
6. Press B. Are you back in the game, and does the controller work at once?
7. Center button, X, Quit game. Does the game close, and is the home screen back on that game?
8. The same with one game each from Heroic, Lutris and Epic's launcher. Does a start ever wait for a question that you can't see?
9. Play one match with an anti-cheat. Is it like any other match? Does `tgos status` say the same before and after?

**Around it**

10. Settings, Bluetooth: pair an Xbox and a PlayStation controller. Do they come back after they were off?
11. Settings, Sound: switch to the TV. Does the sound move, also in a running game? Turn the volume with a key or a remote during the game, and then turn the controller off and on. Does each show at the top right for some seconds, and does the game go on without a stutter?
12. Settings, TV and picture: pick another resolution and don't touch anything. Is the old picture back after 15 seconds? Then try HDR and the variable refresh rate with a game.
13. Settings, Wi-Fi: connect to a network with a password, typed with the controller.
14. Power, Sleep. Does a controller wake the PC, and is everything where it was after you've typed your password?
15. Turn the TV off and on, and switch its input away and back. Is the picture still right?

**Numbers, with nothing else running**

16. `python3 bench/consoleperf.py` from a checkout, on the TV's own refresh rate (`--refresh 120` for 120 Hz). It ends with 0 when every screen answers within 50 ms and no movement misses two pictures.
17. `bench/gameperf.py` with one game, started from the desktop and from console mode. Are the frame times the same? Then `bench/screenpace.py` in one scene with HDR on, with the performance overlay off, on "Frame rate" and on "Everything": are there more long waits with it ([KI-774](known-issues.md))?

**The way in with the controller**

18. On the desktop, hold the center button for three seconds, and then once more in a game of Steam's. Does the dial fill up at the top right, and does console mode open when it is full? Does Steam do something at the same time? With an Xbox controller over Bluetooth it opened with the five seconds of before, and the controller stayed on (reported, not recorded).
19. With a Steam Controller or a Steam Deck's own buttons: does console mode hear it while Steam is closed, and while Steam runs? [KI-768](known-issues.md) says what we expect from the kernel's source.

Step 5 decides the most. Linux tells every program every button, and from Proton's code (read) a Windows game may hear the buttons while our menu has the focus. If it does, the menu over a game becomes a way back to the home screen, or it holds the controller for itself while it is open, which makes nothing up but needs a decision record.

## What to know about it

- **The page Security is as trustworthy as the person's own session.** A program that already runs as the same person can take the place of the console's other half and answer for it ([KI-527](known-issues.md)). The check by a server is the one that counts, as everywhere in TGOS.
- **What the desktop brings along is not there meanwhile:** the wallpaper and the bar of a second screen, the start menu and the Windows key, the clipboard's history, things on the desktop, and the menus of programs in the tray. Keys for the volume work, and the new volume stands at the top right, also over a game. Files goes on copying, as it is a program of its own (read).
- **A notice opens what it is about, but its other buttons can't be pressed,** and they are gone from the list when console mode closes ([KI-533](known-issues.md)).
- **Copy large things in Files** and not on the desktop itself before opening it. The desktop waits for the copies that it notices, and it can miss one ([KI-534](known-issues.md)).
- **It stays open behind the game** and holds about 250 MB of memory there, 160 MB of it its own (UNIT, drawn by the processor, which keeps the pictures in that memory too).
- **Signing out from somewhere else** ends console mode too. When a program doesn't close, console mode asks: "Go back" keeps everything open, "Close anyway" goes on.

## What still needs a keyboard

The PC locks after five minutes and after sleep, and the lock screen asks for the password. A switch on the page "Console mode" turns that off ([D-609](decisions.md#d-609)): it is KDE's own setting, and whoever wakes the PC is in the account then, on the desktop too. The sign-in screen asks in any case, and Easy Anti-Cheat asks for it at its first start. The passphrase of an encrypted disk, the installer and the screen that asks about the Secure Boot key come before any of TGOS runs.

## Not in the first version

| Part | Why it is large |
|---|---|
| A lock screen and signing in with a controller | A lock screen of our own look loads and gets the keys (tried). Unlocking with it was not shown. The sign-in screen is KDE's: a controller would need KWin's own controller plugin, which we rejected for the desktop ([D-057](decisions.md#d-057)), or a screen of our own. A short PIN is new code in the lock and needs a review by somebody outside the project first ([D-609](decisions.md#d-609)) |
| Windows of other programs that want a mouse | Sign-ins, licenses and questions of the launchers. They need a pointer on the stick, switched off whenever a game is in front |
| Installing, moving and removing games | Every launcher does it its own way, most in windows for a mouse. Console mode opens the launcher |
| Several people | Each one is an account of the PC, and switching goes through the sign-in screen |
| Turning the television on and off | The kernel's drivers for graphics cards give no control line for it (read). Some boards have a chip for it, and there are USB adapters |

A new Xbox controller plugged in by cable while the PC is locked waits until somebody unlocks, except in the first minute after a start. That is our own choice ([D-273](decisions.md#d-273)).
