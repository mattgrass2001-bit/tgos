# Console mode: the plan

**State on 2026-12-24: a proposal. No version of TGOS contains any of it.** A concept with three home screens exists, a list of games ([`src/tgos/console/library.py`](../src/tgos/console/library.py)), and a home
screen and a library in Qt Quick ([`packaging/console`](../packaging/console/README.md)). It is meant as an update of its own after version 0.9, and it borrows the desktop's new look, which is in no version yet either.

Console mode is a full-screen interface for a television and a controller. It is optional: a person turns it on, or lets the PC start in it. It has the look of the desktop, the same games, and its own words are as short as the dashboard's.

How we know what is written here: **read** means read in the base 45.20261221 (Plasma and KWin 6.8.4, Qt 6.12.1, SDL 3.4.22), in the sources of these versions or on a page that is linked. **Tried** means run in a container with that base, without a graphics card and without
a controller (VIRTUAL). Nothing was seen on a television yet.

## How it runs

**It is an ordinary program in the desktop's own session.** KWin stays the compositor, Plasma keeps running behind it, and the program has no right that other programs lack. No kernel parameter, no root service and no boot entry come with it.

This way most of what TGOS hangs on the desktop session goes on working: the lock screen, new devices that wait while the PC is locked ([D-273](decisions.md#d-273)), the password dialogs, and the limits that keep the desktop alive when memory runs short
([D-280](decisions.md#d-280)). It is also the compositor of the matches we have on record: [eight Fortnite matches](../evidence/physical/fortnite-2026-12-13-and-14.md) with Easy Anti-Cheat for Linux v2 (PHYSICAL).

Two things follow from it, both tried with test windows in the base's KWin:

- **The home screen is a normal full-screen window**, so that a password dialog comes up above it. Typing the password needs a keyboard for now, also when Easy Anti-Cheat asks for it at its first start. The menu over a game is a panel in KWin's `overlay` layer, which lies above a full-screen game.
- **The console shows notices itself.** KDE holds ordinary notices back while anything is full screen, and TGOS's own wait up to six hours for a free moment. Behind a full-screen console nobody would see them.

| Instead of this | Why not |
|---|---|
| A gamescope session, as SteamOS has it | None of the above runs there. By default gamescope also puts a Vulkan layer into every game. We found no record of a match with Easy Anti-Cheat for Linux v2 in it |
| Steam's Big Picture, recolored | It is closed, its license allows no changes, and other launchers' games are entries added by hand |
| [Plasma Bigscreen](https://plasma-bigscreen.org/) | It lists programs, not games, and [gets the controller back badly after a game](https://bugs.kde.org/show_bug.cgi?id=523725). Its library of controls (`bigscreen-ui`, LGPL) could be used, but it is not in the base, and the build of our image uses no network |
| [Universe](https://github.com/ilyasturki/universe) (MIT) | The closest to what we want, and worth reading. It starts Steam's games without Steam's own way and freezes a game when somebody goes home, both wrong for games with an anti-cheat |

## What always holds

1. **It never starts a game or a launcher as its own child.** It hands an address that the launcher has registered (`steam://`, `heroic://`, `lutris:`) to the system, as the start menu does. In Protected Gaming Mode a program may open the memory of what it started
   ([INV-22](security-invariants.md#inv-22)), so a console that started games could read all of them. A test walks from a started program up to the first process and fails when the console is on the way.
2. **Nothing goes into a game:** no library, no Vulkan layer, no made-up controller, key or pointer. While a game is in front the console listens for one button only.
3. **It never freezes a game**, never claims to be a Steam Deck, and records nothing by itself.
4. **The lock is KWin's.** The console draws no lock of its own. While the PC is locked it does not listen to the controller at all.
5. **Starting in console mode and signing in without a password are two switches.** The first is a setting of the person's account. The second is KDE's own setting, asks for the administrator's password, and is off.
6. **Nothing in TGOS says that an anti-cheat allows it.** The [requirements of Easy Anti-Cheat for Linux v2](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) name no interface of this kind. [BattlEye's answers](https://www.battleye.com/support/faq/) say that overlays
   which are not cheats "are generally supported unless desired otherwise by the game developers", without naming Linux.

## The first version

Small on purpose, and useful by itself:

- Open it from the start menu, and leave it from its own menu. The controller's center button opens it too if [trial 2](#what-has-to-be-tried-first-on-a-real-pc) shows that Steam leaves the button to us.
- Home: the games that were played last, with the picture and the name of the one that is chosen.
- Library: the installed games of Steam, Heroic, Lutris and Epic's own launcher, which Fortnite comes from. Not yet: programs that somebody added to Steam by hand.
- One game at a time: starting a second one asks to quit the first.
- A page for each game: play, last played, play time, size, and what TGOS's checks say.
- The menu over a game: keep playing, home, quit, volume, where the sound goes, battery of the controller, sleep, turn off. This part waits for [the first trial](#what-has-to-be-tried-first-on-a-real-pc).
- TGOS's own notices, at the moments at which they appear on the desktop.
- The desktop's look, English, reduced motion, and names for the screen reader.

**It still needs a keyboard nearby.** The PC locks after five minutes and after sleep, and the lock screen asks for the password. A lock screen that a controller can use comes third in the [order](#order). It would be the lock screen of the desktop too, because both share one session.

**It is done when**

1. all of it works with a controller alone, except unlocking and typing a password, with a keyboard alone and with a mouse alone, on a real television, with an Xbox and a PlayStation controller, by cable and by Bluetooth;
2. every press shows something in the next picture, no movement loses its place when buttons are pressed at random for an hour, and nothing is cut off from 1280 by 720 to 4K, with the longest names;
3. a game that starts, crashes, hangs, needs a question answered or never appears ends on a screen that says what happened, for each of the four launchers;
4. a crash of the console ends no game, and the desktop is there;
5. `tgos status` and a proof of the start give the same verdict with and without it, a match with an anti-cheat was played with it, and the test of the first rule above passes;
6. somebody who did not write it has tried to break it.

## What is small and what is large

| Part | Size | Why |
|---|---|---|
| Colors, pictures, icons, movement | small | The desktop's look has them. The home screen and the library above are about 590 lines together |
| The list of games of Steam, Heroic, Lutris and Epic's launcher | small | Written: 400 made-up games in 0.13 s (tried). It has read no real launcher's files yet, and it finds no pictures for games of Epic's launcher |
| Quitting a game | medium | Ask its window to close, and after a second question end the game's own programs, never the launcher |
| Games of itch, Bottles, Faugus | small to medium | TGOS finds them already; the way to start each has to be added and tried |
| Volume, sound output, Wi-Fi, brightness, batteries, power, updates | small | KDE's parts for these load in a program of our own (tried; no service ran behind them, so none was seen to work), and most need no password |
| Start in console mode | small | A setting, read after the sign-in |
| Resolution, HDR, variable refresh rate, edges of the picture | medium | KWin can do all of it, and HDR differs from game to game. Each change needs "Keep this?" with a way back by itself, because nobody can repair a black television from the couch |
| Pairing controllers and headphones | medium | KDE's part does it; our own window has to ask the questions |
| Typing | medium | Keys of our own for our own fields. For other programs' windows the system's on-screen keyboard may do: with two settings changed, arrow keys and Enter typed letters in a window of our own and in the sign-in screen (tried) |
| Lock screen with a controller | medium | A lock screen of our own look loads and gets the keys (tried). Unlocking with it was not shown. The desktop gets the same one |
| A program to hold the screens | medium | The trials run in KDE's `plasmawindowed`. A release needs a small program of our own, and with it a stage in the build that compiles |
| **Who has the controller: the console, Steam, or the game** | large | Linux tells every program every button, and from Proton's code (read) a Windows game hears the buttons even while our menu has the focus. Steam uses the center button too. The two working projects we read freeze the game or put a made-up controller in between, and we do neither |
| **Windows of other programs that want a mouse** | large | Sign-ins, licenses and questions of the launchers. They need a pointer on the stick, switched off whenever a game is in front |
| **Signing in with a controller** | large | The sign-in screen is KDE's. A controller would need KWin's own controller plugin, which we rejected for the desktop ([D-057](decisions.md#d-057)), or a sign-in screen of our own. A short PIN needs a small service of its own and a decision record |
| **Installing, moving and removing games** | large | Every launcher does it its own way, most in windows for a mouse. Until then the console opens the launcher |
| **Several people** | large | Each one is an account of the PC, and switching goes through the sign-in screen |
| **Real televisions and controllers** | large | Wake by controller, sleep, HDMI, delays: each brand is different |

## What stays out of reach

- **The passphrase or PIN of an encrypted disk** is asked for before any of TGOS runs. It needs a keyboard, and so do the installer and the screen that asks about the Secure Boot key. After sleep it is not asked again.
- **Turning a television on and off with a graphics card alone.** The kernel's drivers for them give no control line for it (read). Some boards have a chip for it, and there are USB adapters. The page for it appears only when the PC has one.
- **A new Xbox controller plugged in by cable while the PC is locked** waits until somebody unlocks, except in the first minute after a start. That is our own choice ([D-273](decisions.md#d-273)).
- **Games that need Windows.** The library says so on their page.

## Measures for the couch

For a sheet of 1920 by 1080 points that is scaled to the screen: margins of 96 and 60, no text below 28, text for reading 32, titles 56. The chosen thing grows, gets light and a ring in white and near-black, so that it can be seen on any picture. Contrast is at least 4.5 to 1. Over a running game a panel is
nearly solid, because words on clear glass over a moving picture are hard to read. A movement is a spring without overshoot that is there after 0.2 s and can turn around at any moment.

| Button | On our screens | In a game |
|---|---|---|
| A / Cross | open, play | the game's |
| B / Circle | one step back, never ends a game | the game's |
| X / Square | in the menu over a game: quit, after one question; while typing: delete | the game's |
| Y / Triangle | more about the chosen game; in the library: search; while typing: space | the game's |
| Menu / Options | what can be done with the chosen thing | the game's |
| Center button | our menu | our menu; in games of Steam it is Steam's, and ours when held, if trial 2 works |

## What has to be tried first, on a real PC

1. **Whether a game hears the buttons while our menu is open.** If it does, A on "Volume" also fires. This decides whether there is a menu over a game at all, or a way back to the home screen instead, so it comes before any more drawing. Holding the controller for ourselves only while the menu is open is one
   way out that makes nothing up; it needs a decision record.
2. Whether holding the center button can open our menu over a game of Steam, with today's Steam client, and whether the button can open the console from the desktop.
3. Whether Steam turns the controller into a mouse and keys while no game of Steam is in front. Then every press would count twice on our screens.
4. What a full-screen game pays when our menu lies over it, in frames and delay, and whether a game pauses or shrinks when somebody goes home.
5. Whether KWin 6.8.4 itself costs frames on a Radeon RX 9000: [somebody reported 40 to 50 percent fewer](https://bugs.kde.org/show_bug.cgi?id=527628) on 2026-12-19, gone with `KWIN_DRM_USE_COLOR_PIPELINE=1`. This is about the desktop as much as about the console.
6. The scale on a large television. KWin picks one by itself, and at some scales the window of a Proton game is a pixel off ([KI-190](known-issues.md#platform-limitations)).
7. Two screens: on which one the console, a new game and a password dialog open.
8. Whether the sign-in screen can be steered with a controller by settings alone.
9. Which question of Steam, Heroic, Lutris and Epic's launcher stops a start, and how soon the console can know it.

## Order

1. Trials 1 to 6, and the first version's screens with keyboard and mouse, on the developer channel.
2. The controller, and the menu over a game as the trials allow it.
3. Everything a person needs without getting up: pairing, Wi-Fi, updates, the lock screen.
4. Start in console mode; signing in with a controller.
5. More launchers, display settings, a pointer for other programs' windows.

The choice of the session (the first table above) gets a decision record when the first screens go into a version.
