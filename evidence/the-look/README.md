# TGOS's own look: what was seen where (E-830, E-831, 2026-12-24)

What it is and how it is built: [packaging/look](../../packaging/look/README.md). Why: [D-415 to D-419](../../docs/decisions.md#d-415).
The pages for signing in, for the lock and for restarting have a [page of their own](ways-in.md).

**In short:** the desktop with the look runs on a real start in a VM (VIRTUAL): login, loading picture, floating bar, start menu, status panel, windows, light and dark, lock screen, four sizes of screen, and an account that had KDE's own bar. The development PC runs it since 2026-12-25 (PHYSICAL, two builds with one start each, [record](../developer-builds/README.md)); no part of it was measured or compared there.
KWin drew with the processor there, so nothing is known about how smooth it is on a graphics card.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests, `tests/test_look.py` | the drawing programs, contrast of every text, every icon's link, the build on made-up bases, the programs that change an old account | UNIT |
| A container | Plasma 6.8.4 of the pinned base, on another compositor (sway) without a graphics card: pictures of the bar and the menus, clicks, typing, a screen reader's view, a made-up laptop with Wi-Fi, Bluetooth and battery. No glass, no window frames, no window animations | UNIT: nothing started |
| The lab case `the-look-on-the-desktop` (`lab/edge-cases.py`) | a VM with today's developer build and this branch's files over it, on one of GitHub's machines: a real start, a login by keyboard, KWin, and a screen reader that reads and presses | VIRTUAL |

## The runs in the VM

| Run | State | What it found |
|---|---|---|
| [1](https://github.com/mattgrass2001-bit/tgos/actions/runs/51641649881) | `bc4bb939` | Two checks failed, for one reason: the case started the program that applies a look outside the desktop's session, and there it crashed. It starts it inside now. |
| [2](https://github.com/mattgrass2001-bit/tgos/actions/runs/51647234707) | `ec6067af` | KWin leaves the glass out on a PC that it takes for one without a graphics card. The case switches it on. The start menu's upper corners were drawn wrong. |
| [3](https://github.com/mattgrass2001-bit/tgos/actions/runs/51654079160) | `1572832c` | The corners again, and this time the cause (below). The way back from a page of the status panel has the name "Back", the case still pressed the page's name; five checks after it failed for the same reason. The order of an old account's bar was right on the picture and wrong in the check, which read the parts in the order in which they were made. |
| [4](https://github.com/mattgrass2001-bit/tgos/actions/runs/51661823426) | `bc2fe305` | Nothing: all 38 checks passed, with windows and pop-ups that move, the search for a page of the settings, and the way to KDE's own desktop and back. The start menu's corners are right in dark, in light and after the way back. |
| [5](https://github.com/mattgrass2001-bit/tgos/actions/runs/51669624045) | `3c7a8aa4` | The first run of a whole system built from this branch, not of its files laid over an older build. Nothing: all 38 checks passed, and the 8 checks of the system's own name (D-420) on the same build. |

### The start menu's corners

The corners were 3 points wide and 37 high instead of 16 by 16, and the line above them 2.3 points thick. 148 / 64 is 2.31 and 148 / 904 of 16 is 2.6: the pieces of the pop-up's picture (904 by 64) were scaled to the size of another one that is 148 by 148, KDE's `widgets/background`. Every pop-up is made with that
picture and gets `dialogs/background` right after (`DialogBackground.qml` in libplasma). The start menu is made before KWin says that it blurs, the status panel after it, and only the start menu was wrong. At which step the old size stays is not known; it did not happen in the container.
The style has a `widgets/background` of its own now, as large as the other, so there is no wrong size left to keep.

## The two lists of edge cases

A second line of work read the first two states and tried to break them: 40 findings for the look's files, 68 for the interface as it was planned. What was repaired, with a test wherever one can see it:

- **A person's own choices.** Fonts, pointer and window border that somebody had chosen were lost at each change between light and dark: Plasma deletes a person's value for every key that a look's defaults name. Colors that somebody had chosen were lost with an update of the look. An arranged bar was changed.
- **A disk that is full, a file that is a link, a power loss:** the files of an old account are written beside the old ones and put in place in one step, the arrangement last.
- **Another version.** In a version without the look the account has a look, a picture and a start button; back again, it has TGOS's picture again.
- **The start menu.** Enter right after typing started the first program of an unfinished list: "kate" and Enter opened the updater. The choice moved because better results came in above it. A game hidden in Steam was shown. A picture that was cut off was shown half.
- **Another KDE.** A later base that lacks a module, a font, an icon or a part of the bar would have given a desktop with holes. The build stops now.
- **Movement.** Animations that run on the clock of the first screen were too fast on a second, slower one. None of that kind is left, and a test refuses them.

## What a second review found

A reviewer who had not written it went through the state `faeeecdc` and tried it in the container: 14 findings. None costs a file or the desktop. All are repaired, each was tried again in the container, and what a test can see has one:

- A program whose volume had been turned down from above 100% jumped back to 100% once the Sound page had been open.
- In the lists of networks and Bluetooth devices the arrow keys reached the first line only. After connecting a device the keyboard's mark stood on another one, because the list sorts itself again. The mark could be out of sight.
- On two screens the message for the brightness was cut off after one line. With the status panel on the desktop, the messages for volume and brightness stayed away.
- The keyboard's light could not be set with the arrow keys. On a low screen the last lines of the panel were out of reach.
- "display" and Enter in the start menu ran a program with that name. The search takes no commands now.
- An update of the look did not reach an account that had changed between light and dark, a browser that somebody had unpinned came back, and with two screens both got one picture.
- The build went on when a file could not be copied, or when a later KDE had renamed what our files use. It stops now: `check.py` looks up every type, property and signal that our files name.

Not tried: the line for a phone or a modem as the way into the internet.

## The buttons of the bar (E-832)

On a virtual PC with the whole system built from the branch, all 38 checks of `the-look-on-the-desktop` passed on 2026-12-25: login, bar, start menu, status panel, light and dark, four sizes of the screen, lock screen, an account with KDE's own panel, KDE's own desktop chosen and TGOS's chosen again (VIRTUAL).
The run before had passed 32. The case removed an old mark of the account and not the new one, and one login screen took no password; the reason for that was not found. The case types it again now, once, and only when no session was opened; in the run that passed it did not have to.

Tried in the container on the base's own Plasma 6.8.4 and KWin, in light and dark, with pictures looked at by eye:

- One window, two, and up to 14 of one program: the previews stay 8 away from both edges of the screen, scroll, and a press brings the window forward. Closing windows while the preview is open leaves no gap.
- Badges, a download's progress, a program with sound and a media player in the preview, long and empty titles, titles that look like HTML.
- Arabic, letters of 14 points, scale 2, a bar at the left edge, Meta and a number.
- Ten starts with one home folder, back and forth between 0.1.10, the developer build before this change and this one: bar, start menu, status panel and pinned programs were there each time. 18 kinds of damaged or locked settings files: only what is meant to change changed, and with a full disk nothing did.

Two reviewers who had not written it found 16 points. The worst were a start menu that stayed open after start, status panel, start and a press on a window, and an account with KDE's network sign in a bar without a tray, which would have had no
place left to choose a network. Repaired and tried again: these two, Enter that counted again and again while it was held, previews without a largest width when their pictures are turned off, a button that was cut off, two marks of the keyboard at once, and the missing notice in KDE's changed files.
Repaired and read only: a Wi-Fi password that could be wiped while it is typed. What is left: [KI-475 and KI-476](../../docs/known-issues.md#defects-in-tgos).

## Programs made with GTK 4

The dashboard ran with the base's GTK 4.24 and libadwaita 1.10 in the container, in dark, in light, and with a change between the two while it was open: background, text, accent and buttons are the look's. An older GTK, as an old Flatpak may bring it, was not tried.

## Tried on the real Plasma in the container

- Font 16, another pointer and a large window border, chosen by a person, stay through light and dark.
- Colors that a person chose stay through three updates of the look, with the base's own `startplasma`.
- KDE's own desktop comes back with Settings, Global Theme, Breeze Dark, "Desktop and window layout", and TGOS's the same way.
- A bar that was removed comes back with a right-click on the desktop, Enter Edit Mode, Add Panel, TGOS Bar.
- `konsol`, `kate` (twice), `archives` and `dolphin`, each typed in under a second with Enter right behind it, started the right program.

## What is not shown

- A real PC, a graphics card, several screens with different scales, a touch screen, a real battery, Wi-Fi or Bluetooth device.
- The list of games with a real Steam, Heroic or Lutris: the files were made up after the readers of `tgos games`. The mark for a game that is hidden in Steam is known from descriptions only.
- Window frames, the store and TGOS's own programs still have their old shapes, in the new colors and icons. KDE's programs have the new one: [their record](../app-style/README.md).
