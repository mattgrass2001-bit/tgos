# The look of the programs of other makers: what was seen where (E-1040 to E-1044, 2026-12-24 and 2026-12-25)

How it is built: [packaging/look](../../../packaging/look/README.md). Why: [D-520](../../../docs/decisions.md#d-520). The desktop itself: [the record of the look](../README.md).

**In short:** Setup Portal, the first sign-in, the store, Disks, Firewall, Input Remapper, Web Apps, System Updater and the boxes of scripts have the look, in light and dark. All of it was seen in a container only (UNIT).

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests | the program that writes the GTK 3 theme, corners, weights, sizes and times of both sets of rules, the build on made-up bases | UNIT |
| A container | the pinned base (Bazzite 45.20261221) unpacked, its own programs on Plasma 6.8.4 and another compositor (sway), without a graphics card: pictures in light and dark, clicks and typing | UNIT: nothing started |

## Programs made with GTK 3 and GTK 4 (E-1040)

Seen in light and dark, each picture looked at: the store, the security dashboard, Disks (with three made-up disks), Firewall (with a running `firewalld`), Input Remapper (with three made-up devices), Web Apps, a page with every part that GTK 3 has, questions of GTK 3
and GTK 4, and boxes of `zenity`, `yad` and `kdialog`.

- **Disks wrote dark words on dark blue.** It paints the chosen partition itself, in the color that a theme calls `theme_selected_bg_color`, and writes on it in the color of its other words. That color is the pale blue of a chosen line now, for every program that paints with it.
- **A question of GTK 3 was black on dark gray.** adw-gtk3 writes the color of light's text as a number (`rgba(0, 0, 6, ...)`) in 13 places. All of them are the color of the text now, and a test finds a number that a change of the settings would not reach.
- **Rules that lost.** adw-gtk3 names every state of a tab or a button, so shorter rules behind it do nothing, and GTK says nothing about it. This was seen only on pictures.
- **The base's own GTK reads the rules in the build.** With a wrong word added on purpose to one file for GTK 3 and the one for GTK 4, `check.py`, which the build runs at its end, failed and named the line.

Not seen here: Lutris, which opens no window in the container, and any window with the frame of KWin.

## Setup Portal (E-1041)

The window of our own on the base's list of 95 entries, every page in light and dark, narrow, wide, with letters of 14 points, with a made-up list for what the container cannot do (a program that is there, a script that fails).

- **A script in the real Konsole** was seen to its end, with a question for a password, with an error, stopped with Ctrl+C, and with the terminal killed in the middle. The line in the window said "Done", "It didn't work. The terminal says why." or "Stopped before it was done" each time.
- **Three entries are left out** in this edition, because it has no recipe for them: `configure-opengamepadui`, `default-deck-session` and `update-nvidia-runtime`. Bazzite's own window shows them, and pressing one gives an error.
- **The page's old name stayed behind the new one** by one row of pixels with letters of 14 points. It is GTK 4.24's own (gone with `GSK_DEBUG=full-redraw`), and the window works around it.
- **The tests were tried on wrong programs:** the program, `check.py` and `own-name.py` were changed in about 45 ways, and every test failed for at least one of them. Two gaps were found that way and closed.

Not seen: a script of the list that changes a real system, a controller, a screen reader.

## The first sign-in (E-1042)

The three steps in light and dark, Heroic's installation with a made-up `systemd` that says "good", "bad" or nothing, a window closed at each step, and the three signs of an account from before.

- **Steam starts once.** The welcome has `systemd` start the unit that every later sign-in uses, so a second start finds it running.
- **Without an answer** (the program is killed, the power goes) the window comes back at the next sign-in, three times at most. Then Steam gets its autostart file and the window stays away.

Not seen: a real first sign-in, Steam's own first start after it, and a real download of Heroic.

## The store (E-1043)

Every page of Bazaar 0.10.0 with Flathub's real data: front page, Explore, a category, the library with and without programs, the search, a program's page with its button ready, busy and installed, the menu, the settings, the questions, and all of it without a network. Light and dark, letters of 14 points,
a window of 800 by 560.

- **Its signs** come from the icon theme once `force-adwaita-icons` is off: window buttons, tabs, and the row of facts on a program's page. 70 names were added to our drawings.
- **None of the 119 programs** of the front page is hidden by the base's own list, missing on Flathub or at its end of life (asked on 2026-12-24).
- **It stopped answering** several times in the busy container. The [stack](store-freeze.txt) shows a lock that the program waits for and holds itself ([KI-652](../../../docs/known-issues.md)). For the pictures a small library made that lock harmless; the image has nothing of it.

Not seen: a program installed to its end, and the window with KWin's frame.

## On a whole PC (E-1044)

Level: VIRTUAL. The case `the-apps-that-are-not-kdes` of `lab/edge-cases.py`, with the image built from the branch.

**First run, 2026-12-25 01:19 UTC, commit `8ff0cb01`** ([the run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51694790321)): 15 checks passed, 19 failed.

| What failed | Why | Now |
|---|---|---|
| The welcome did not open, and Steam did not start after it | A fault of TGOS. startplasma reads the scripts of `plasma-workspace/env` in the order of their names. `tgos-look.sh` wrote the bar's settings into the new account, and then `tgos-welcome.sh` took the account for a used one | The script is called `tgos-first-sign-in.sh` and runs before. A test holds the order |
| The store, Setup Portal, System Updater and Web Apps did not open | A fault of the case: their launchers start the program and end, and systemd ended the program with them | The case waits for the last process |
| Firewall said "Did not receive a reply", Input Remapper had no window | Nobody typed the password that both ask for | The case types it |
| No picture after eight minutes | The screen had locked itself | The case switches that off |

A rehearsal of the welcome in the unpacked base with the case's own screen reader showed two more things (UNIT). In GTK 4 a button's own word goes before the name that the program
gives it, so three buttons were called "Open"; now they are "Open the Store", "Open Setup Portal" and "Open the start menu". And one of several choices can be picked by the keyboard
(Tab, then Left or Right), but offers a screen reader no press of its own.

**Second run, 2026-12-25 02:09 UTC, commit `e3125c0c`** ([the run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51705233621)): 27 checks passed, 7 failed. The case
`the-system-says-its-own-name` passed in the same run (8 checks).

Seen: the welcome opens for a new account as the only window, the keys choose light and dark and the desktop follows at once, Steam starts after "Done" and again at the second sign-in.
The store, System Updater, Disks, Firewall, Input Remapper, Web Apps, Lutris and the dashboard open in the look and stay open while the desktop changes to light. No program reported a rule it cannot read.

| What failed | Why | Now |
|---|---|---|
| "its button opens Setup Portal", "setup-portal opens" and "is still open" | A fault of the case. The pictures show the window, opened from the welcome, in dark and in light. It runs under the name of Bazzite's program, `yafti_gtk.py`, and the case looked for another | The case looks for that name |
| "nothing opens by itself any more": Steam did | A fault of the case. Its own command to take Steam's autostart file away held the word it was ending programs by, and ended itself first | Two commands |
| The store did not open the page of a program, and so installed nothing | Open: [KI-653](../../../docs/known-issues.md) | |
| "none of them has crashed": System Updater ended with SIGABRT | Open: [KI-654](../../../docs/known-issues.md) | The case closes windows with Alt+F4, as a person does |

**The whole desktop** with this part in it (commit `c9bfd3f2`, [the run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51700175189)): `the-look-on-the-desktop` passed with 38 checks and
`the-system-says-its-own-name` with 8.

## Test runs still owed

- `the-apps-that-are-not-kdes` with the corrected case, on an image that has the notices and the calendar of the look too. It has not passed yet.
- A program that is installed from the store by a press, on a whole PC. Until then this was seen in a container only (E-1043).
- The windows in German and in Arabic, at a scale of 2, and with letters of 14 points.
- A measurement of how fast these windows open and answer (`bench/uiperf.py` has no steps for them).
- A second review by somebody who did not write this part. The pictures were compared with the other parts of the look; the code was not reviewed.
