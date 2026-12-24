# TGOS's own look

Everything that makes the desktop look like TGOS is in this folder: colors, icons, the floating bar, the glass, the wallpapers, the loading picture and the
pictures of the login and lock screen. The image build runs `install.sh` like every other `packaging/*/install.sh`. **A version without the look is a build
without this folder.** Nothing outside refers to it, and an account that has used the look keeps working without it.

| Part | Where | Written by |
|---|---|---|
| Color schemes `TGOSLight`, `TGOSDark` | `files/usr/share/color-schemes` | `draw/colors.py` |
| Icon themes `TGOS`, `TGOS-Dark` | not kept here: `install.sh` runs the program | `draw/icons.py`, and `draw/lines.py` for its outlines |
| Plasma style `tgos` (bar, pop-ups, buttons, fields) | `files/usr/share/plasma/desktoptheme/tgos` | `draw/style.py` |
| Wallpapers | `files/usr/share/wallpapers` | `draw/wallpapers.py` (needs numpy, scipy, Pillow and `cjxl`) |
| The two looks, the bar's layout, the loading picture | `files/usr/share/plasma/look-and-feel` | by hand |
| The start menu: games, pinned programs, search, power | `files/usr/share/plasma/plasmoids/org.kde.plasma.kickoff`, `files/usr/libexec/tgos/recent-games` | by hand |
| Accounts from before the look | `files/usr/libexec/tgos/look-for-this-account`, `files/etc/xdg/plasma-workspace/env/tgos-look.sh` | by hand |
| Terminal profile and colors | `files/usr/share/konsole` | by hand |

Change the drawing program and run it again, never the drawn file: `tests/test_look.py` compares the two. It also checks that every text can be read on
every ground it stands on (at least 4.5 to 1), that every icon name leads to a file, and what happens to the panel of an old account.

## The icons

- **Programs of the system** (30) have a tile of our own. Steam, Lutris and every program of another maker keep their own logos.
- **Folders and files** are two shapes of our own with a sign on them: 32 kinds of folders and 25 kinds of files.
- **Everything small** is a line drawing in the color of the text: the status beside the clock, menus, toolbars, settings pages, drives, phones and networks. The
  drawings are those of [Lucide](https://lucide.dev) (ISC license, `draw/LICENSE.lucide`), an open set in one hand. `lines.py` says which drawing stands for which of
  KDE's names, turns the strokes into outlines and puts together what Lucide lacks: the strength of a Wi-Fi or mobile network and the charge of a battery.
- **What is not drawn** comes from Breeze. `lines.py` counts those names: 2,335 of Breeze's, most of them for programs that are not in the system.

`lines.json` is the only result that is kept. To make it again: `python3 draw/lines.py LUCIDE/icons /usr/share/icons/breeze`, with skia-pathops and picosvg.

## The start menu

It is a widget of our own on KDE's lists of programs and KDE's search. It has the name of KDE's own menu and stands in its place, so a panel has a start
button in every version of the system, also in an older one that somebody goes back to, and pinned programs stay pinned.

- `recent-games` reads the three games that were played last from the files of Steam, Heroic and Lutris, with the readers of `tgos games`. It asks no
  launcher, writes nothing and sends nothing. A game is opened through the address that its launcher has registered (`steam://`, `heroic://`, `lutris:`).
- The place for the games is there or not when the menu opens. A list that comes later never moves what somebody is about to press.
- Every button answers at the press, not at the release. A launcher can need ten seconds to show itself, so the screen says at once which game is starting.
- The words come from KDE's translations. `words.js` has the few that KDE does not have, in 21 languages.

## What Plasma does and does not do (6.8.4)

- The settings of a look (`contents/defaults`) are copied into an account at its first start with the look, and again only when another look is chosen.
  `tgos-look.sh` makes Plasma copy them again after an update that changed them.
- The panel of an account that already exists never changes by itself. `look-for-this-account` edits it once, before the desktop starts. A Plasma update
  script can't do this job: we tried one, and a part taken out by it left the whole panel invisible until the next start.
- A frame's pieces must not contain strokes. A stroke makes a piece half a point larger than it looks, and Plasma then leaves gaps at the joints.
- When a window is maximized or touches the bar, Plasma moves the bar to the edge and makes it opaque.
