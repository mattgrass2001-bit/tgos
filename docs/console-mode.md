# Console mode: the plan

**State on 2026-12-24: a proposal. No version of TGOS contains any of it.** A concept with three home screens exists, a list of games ([`src/tgos/library.py`](../src/tgos/library.py)) and a first
home screen in Qt Quick ([`packaging/console`](../packaging/console/README.md)). It is meant as an update of its own after version 0.9.

Console mode is a full-screen interface for a television and a controller. It is optional: a person turns it on, or lets the PC start in it. It has the look of the desktop, the same games, and its own words are as short as the dashboard's.

How we know what is written here: **read** means read in the base 45.20261221 (Plasma and KWin 6.8.4, Qt 6.12.1, SDL 3.4.22), in the sources of these versions or on a page that is linked. **Tried** means run in a container with that base, without a graphics card and without
a controller (VIRTUAL). Nothing was seen on a television yet.

## How it runs

**It is an ordinary program in the desktop's own session.** KWin stays the compositor, Plasma keeps running behind it, and the program has no right that other programs lack. No kernel parameter, no root service and no boot entry come with it.

This way everything that TGOS hangs on the desktop session goes on working: the lock screen, new devices that wait while the PC is locked ([D-273](decisions.md#d-273)), the notices, the password dialogs, and the limits that keep the desktop alive when memory runs short
([D-280](decisions.md#d-280)). It is also the compositor of the matches we have on record: [eight Fortnite matches](../evidence/physical/fortnite-2026-12-13-and-14.md) with Easy Anti-Cheat for Linux v2 (PHYSICAL).

| Instead of this | Why not |
|---|---|
| A gamescope session, as SteamOS has it | None of the above runs there. gamescope also puts a Vulkan layer into every game. We found no record of a match with Easy Anti-Cheat for Linux v2 in it |
| Steam's Big Picture, recolored | It is closed, its license allows no changes, and other launchers' games are entries added by hand |
| [Plasma Bigscreen](https://plasma-bigscreen.org/) | It lists programs, not games, and [gets the controller back badly after a game](https://bugs.kde.org/show_bug.cgi?id=523725). Its library of controls (`bigscreen-ui`, LGPL) can be used |
| [Universe](https://github.com/ilyasturki/universe) (MIT) | The closest to what we want, and worth reading. It starts Steam's games without Steam's own way and freezes a game when somebody goes home, both wrong for games with an anti-cheat |

## What always holds

1. **It never starts a game or a launcher as its own child.** It hands an address that the launcher has registered (`steam://`, `heroic://`, `lutris:`) to the system, as the start menu does. In Protected Gaming Mode a program may open the memory of what it started
   ([INV-22](security-invariants.md#inv-22)), so a console that started games could read all of them. A test walks from a started program up to the first process and fails when the console is on the way.
2. **Nothing goes into a game:** no library, no Vulkan layer, no made-up controller, key or pointer. While a game is in front the console listens for one button only.
3. **It never freezes a game**, never claims to be a Steam Deck, and records nothing by itself.
4. **The lock is KWin's.** The console draws no lock of its own. While the PC is locked it does not listen to the controller at all.
5. **Starting in console mode and signing in without a password are two switches.** The first is a setting of the person's account. The second is KDE's own setting, asks for the administrator's password, and is off.
6. **No publisher has said anything about interfaces like this on Linux.** The [requirements of Easy Anti-Cheat for Linux v2](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) name none. So nothing in TGOS says that an anti-cheat allows it.

## The first version

Small on purpose, and useful by itself:

- Open it from the start menu, or with the controller's center button. Leave it the same way.
- Home: the games that were played last, with the picture and the name of the one that is chosen.
- Library: every installed game of Steam, Heroic and Lutris.
- A page for each game: play, last played, play time, size, and what TGOS's checks say.
- The menu over a game: keep playing, home, quit, volume, where the sound goes, battery of the controller, sleep, turn off.
- TGOS's own notices, at the moments at which they appear on the desktop.
- The desktop's look, English, reduced motion, and names for the screen reader.

**It is done when**

1. all of it works with a controller alone, with a keyboard alone and with a mouse alone, on a real television, with an Xbox and a PlayStation controller, by cable and by Bluetooth;
2. every press shows something in the next picture, no movement loses its place when buttons are pressed at random for an hour, and nothing is cut off from 1280 by 720 to 4K, with the longest names;
3. a game that starts, crashes, hangs, needs a question answered or never appears ends on a screen that says what happened, for each of the three launchers;
4. a crash of the console ends no game, and the desktop is there;
5. `tgos status` and a proof of the start give the same result with and without it, a match with an anti-cheat was played with it, and the test of the first rule above passes;
6. somebody who did not write it has tried to break it.

## What is small and what is large

| Part | Size | Why |
|---|---|---|
| Colors, pictures, icons, movement | small | The desktop's look has them. The first home screen above is about 250 lines |
| The list of games of Steam, Heroic and Lutris | small | Written: 400 made-up games in 0.13 s (tried) |
| Games of Epic's Linux launcher, GOG, itch, Bottles, Faugus | small to medium | TGOS finds them already; the way to start each has to be added and tried |
| Volume, sound output, Wi-Fi, brightness, batteries, power, updates | small | KDE's parts for these load in a program of our own (tried), and most need no password |
| Start in console mode | small | A setting, read after the sign-in |
| Resolution, HDR, variable refresh rate, edges of the picture | medium | KWin can do all of it. Each change needs "Keep this?" with a way back by itself, because nobody can repair a black television from the couch |
| Pairing controllers and headphones | medium | KDE's part does it; our own window has to ask the questions |
| Typing | medium | Keys of our own for our own fields. For other programs' windows the system's on-screen keyboard works with arrow keys (tried) |
| Lock screen with a controller | medium | A lock screen of our own look loads and gets the keys (tried). Unlocking with it was not shown |
| **Who has the controller: the console, Steam, or the game** | large | Linux tells every program every button. Steam uses the center button too. Every couch interface we read about has open faults here |
| **Windows of other programs that want a mouse** | large | Sign-ins, licenses and questions of the launchers. They need a pointer on the stick, switched off whenever a game is in front |
| **Signing in with a controller** | large | The sign-in screen is KDE's and can probably be steered by settings alone. A short PIN needs a small service of its own and a decision record |
| **Real televisions and controllers** | large | Wake by controller, sleep, HDMI, delays: each brand is different |

## What stays impossible

- **The passphrase or PIN of an encrypted disk** is asked for before any of TGOS runs. It needs a keyboard. After sleep it is not asked again.
- **Turning a television on and off over a plain HDMI port.** The kernel's drivers for AMD, Intel and Nouveau have no control line there (read). It works with a USB adapter for it. Many televisions switch over by themselves.
- **A new Xbox controller plugged in by cable while the PC is locked** waits until somebody unlocks, as every new device of that kind does ([D-273](decisions.md#d-273)).
- **Games that need Windows.** The library says so on their page.

## Measures for the couch

For a sheet of 1920 by 1080 points that is scaled to the screen: margins of 96 and 60, no text below 28, text for reading 32, titles 56. The chosen thing grows, gets light and a ring in white and near-black, so that it can be seen on any picture. Contrast is at least 4.5 to 1. Over a running game a panel is
nearly solid, because words on clear glass over a moving picture are hard to read. A movement is a spring without overshoot that is there after 0.2 s and can turn around at any moment.

| Button | On our screens | In a game |
|---|---|---|
| A / Cross | open, play | the game's |
| B / Circle | one step back, never ends a game | the game's |
| X / Square | on a running game: quit, after one question | the game's |
| Y / Triangle | search | the game's |
| Menu / Options | what can be done with the chosen thing | the game's |
| Center button | our menu | our menu; in games of Steam it is Steam's, and ours when held |

## What has to be tried first, on a real PC

1. Whether holding the center button can open our menu over a game of Steam, with today's Steam client.
2. Whether a game gets the buttons while our menu is open, and what to do about it without taking its controller away.
3. What a full-screen game pays when our menu lies over it, in frames and delay.
4. Whether the sign-in screen can be steered with a controller by settings alone.
5. Which question of Steam, Heroic and Lutris stops a start, and how soon the console can know it.

## Order

1. The first version's screens, with keyboard and mouse, on the developer channel.
2. The controller, with trials 1 to 3, and the menu over a game.
3. Everything a person needs without getting up: pairing, Wi-Fi, updates, the lock screen.
4. Start in console mode; signing in with a controller.
5. More launchers, display settings, a pointer for other programs' windows.
