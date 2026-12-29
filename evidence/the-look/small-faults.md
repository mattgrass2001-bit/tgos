# The small faults of the finished look (E-1104, 2026-12-29)

**In short:** a search for rare and odd situations found 69 places where the finished look does the wrong thing (LO-01 to LO-69, round 16 of the [edge cases](../../docs/edge-cases.md)). None of them stops a start or loses a file. The next search
found eight in the window for a new Bluetooth device (NB, round 17). This record says what became of them. LO-01, 14, 15, 22, 41, 64 and 66 belong to the frames of the windows and to the graphics, and are not here. "Before" is the same kit with the parts from before the repair, unless the row says otherwise.

Everything was seen in the real KWin and Plasma 6.8.4 of the pinned base in a container without a graphics card, with the parts compiled as the image build does it (UNIT). The look with these repairs passed its cases on whole virtual PCs on 2026-12-29 ([record](../look-on-a-test-pc/README.md#the-first-candidate-of-version-090-e-458-virtual)); the single rows were not repeated there, and nobody has recorded any of it on a real PC.
A number such as 1.31 is the contrast between two colors: 1 is no difference, 21 is black on white.

## In programs

| Case | What was wrong | Now |
|---|---|---|
| LO-02, LO-07 | Programs made with GTK 3 with a title bar of their own had four tiny signs in each button behind another window, and pale ones in light | One dark sign, in front and behind |
| LO-05 | A chosen file could hardly be seen while something else had the keyboard: 1.09 in light, 1.05 in dark | 1.31 and 1.28 |
| LO-06 | The part of a file name that is being changed was dark on strong blue in light: 3.29 | White on blue, 5.35 in both |
| LO-37 | A main button that can't be pressed yet had a gray word on a pale accent: 1.39 in light, 2.71 in dark | Gray like any other, 2.38 and 3.72. In light that is still weak: the whole control stands at 45 percent. In the panels of the bar, where 1.43 was measured, such a button, line or field stands at 65 percent now: 2.55 in light, 3.35 in dark |
| LO-03, LO-08 | On a low screen the settings of Files were squeezed until buttons lay behind the path field. They needed 683 points of the 628 that a screen of 1280 by 720 points leaves above the bar | A window with pages has rows 4 points closer on a screen lower than 800 points: 611. The properties of a file need 580 (before 608). **Left:** on a screen 617 points high (Full HD at 175 percent) two buttons still lie over the path field. KDE's own style doesn't fit there either. The settings of Terminal need 699, and their first page shows whole |
| LO-04 | The bar of a full ext4 drive stayed blue: the share that only root may use counted as free | It counts as used. Computed in a unit test, not seen with a real ext4 drive |
| LO-36 | "Open File — Portal" | "Open File" |
| LO-38 | The window for saving a file showed a gray choice that nobody can use | Gone |
| LO-39 | KDE wrote 0.2 for the strength of thin lines as soon as a color scheme was chosen | Both schemes name 0.1, and it stays |
| LO-45 | Enter answered No or Cancel in windows that name no main button. With KDE's order of the buttons it answers Yes or OK | As with KDE's. A program that names No as its main button keeps No |
| LO-49 | The chosen day in KDE's calendar was white on very pale blue in light: 1.36 | Dark: 13.0 in light, 12.4 in dark |
| LO-50 | White words on yellow, for whoever chose a yellow accent color, on the main button of programs made with GTK 3: 1.5 | Black, as KDE says for that accent: 10.5 |
| LO-55 | A long list that is opened with the keyboard showed nowhere that it goes on | The mark at its side shows for a second |
| LO-65 | With large letters the window for a Windows program cut the name off its button | The word goes on in a second line, and the main button stands above the other |
| Found on the way | The questions of newer KDE programs, such as System Updater's before a restart, had another shape than all others | Room around them, round corners, the shadow of a window, the button that matters at the far right in the accent color, in red when it deletes. Enter does what it did before |
| Found on the way | On a new PC a link that was opened while the timer was still bringing Firefox started Firefox, and systemd ended it a moment later together with the timer's service. The bar of the download stood at 0 percent until a whole part was there (tried with the base's own systemd, NetworkManager and Flatpak in a container, with the real download) | Firefox stays and shows the link, with the usual priority. The bar moves |

## In accounts from an older version

| Case | What was wrong | Now |
|---|---|---|
| LO-16 | An account that once tried other colors, icons or styles in 0.1.10 and came back had Bazzite's names written down as its own choice, and got half of the look after the update | The names of Bazzite's look go out once. Any other name stays, and so do colors with an accent color of the person's own. A copy of each file is kept |
| LO-24, LO-26, LO-59 | After going back a version the bar had no signs where TGOS's icons were chosen by hand; the light look and the browser's place in the bar were lost for good | The older version has all its signs. Back in the newer one, the names chosen by hand, the light look and the browser's place return. LO-59 is a unit test only |
| LO-25 | A later version with a new step for accounts would have repeated the first ones, and brought back what a person had taken out of the bar | Each step has a number, and an account gets only those that it hasn't had |
| LO-27, LO-48 | One of KDE's network, Bluetooth, battery or brightness parts that came into the bar later stayed an error sign; the start button kept Bazzite's logo with other icons | Replaced at the next sign-in; the shield |
| LO-46 | With a look of KDE's, programs made with GTK 4 kept TGOS's colors | They get Bazzite's file, and TGOS's again on the way back |
| LO-47 | The pointer and the letters of another theme stayed after TGOS's look was chosen again | Gone after the next sign-in |

A reading of these repairs found one more fault: PCs with a developer build of December had a mark that said they already had had the new step, so it would never have come. The mark counts one further now.

## In the bar, the start menu, the panels and the notices

Each row was run in the same way on the look before the repair and on the one after it, except where it says so. A test of each repair fails on the old files (`tests/test_look_bar.py`).

| Case | What was wrong | Now |
|---|---|---|
| LO-09 | Two notices that came at once while the list was open were drawn on each other | Each has its place; a new one fades in and no longer slides |
| LO-17 | While a program held the notices back, "Do Not Disturb" said off, and one press turned the notices off for a year | The switch is on and names the program, and one press ends it |
| LO-18 | The third of three very long notices covered the clock | They end above the bar |
| LO-19, LO-20, LO-42 | Notices that waited for room on a small screen, that came after the clock was set back, or that came from a script had no bell, and those of a script were not in the list | They have both |
| LO-44 | A notice that slid away from a resting pointer stayed until the mouse moved | It goes when its time is over |
| LO-56, LO-61 | Not repaired: after a crash of the bar's program the notices that nobody had seen are gone (KI-479), and on a desktop without a bar none come after the next sign-in. KDE's service for notices lives in the bar's clock | The help page and KI-479 say so |
| LO-11 | Enter in the start menu waited for the slowest part of the search when a program was found by a word of its description. With one that never answers nothing opened within 12 seconds | 0.9 seconds after Enter |
| LO-12 | A game that ended at once could not be started again for 20 seconds, and the screen said that it starts. Only the new look was run | 5 seconds, and nothing is said about a press that did nothing |
| LO-10, LO-13, LO-51 | Paused music fell back to 0:00 when a player corrected its length; a player that ended with its panel open left an empty box; the cover of the song before stayed when the new one didn't come. "Keep Open" was not tried | The time stays; the panel goes; the cover goes after two seconds |
| LO-28 | A text that somebody was changing in the clipboard couldn't be saved after 20 new copies | It is saved as a new entry on top. **Left:** the mark stands on the second line then |
| LO-57 | With texts of many megabytes each letter of a search held the desktop for 644 milliseconds | 28 at most. The first 200,000 letters of a text are searched |
| LO-63, LO-68 | A picture too large to keep shimmered without end; two copies in one moment could leave an empty line | It says so; no line |
| LO-30, LO-31 | The buttons for music under a preview were cut off or missing when another window than the first played | They stand below the window that plays |
| LO-32, LO-33 | A preview cut "One More Time" off "Daft Punk - One More Time"; closing one window turned the pictures of the others gray for a moment | Only the program's own name is taken off; the pictures stay |
| LO-40 | A press on a pinned program that was uninstalled did nothing | "Could not find the program 'Zebra'" (KDE's words). It stays until somebody unpins it |
| LO-29 | Down and Space, pressed for a game while the choice of screens opened, could turn a screen off | Nothing is chosen in the first half second, and Space without a pause does nothing. The half second is a unit test only |
| LO-34, LO-35, LO-43 | "heart" put a winking face first; the name of a long month stood 6 points low; the volume jumped from 100 to 65 percent when it was dragged down from above 100 | A heart, in English; in line; it follows the pointer |
| LO-58, LO-60, LO-62 | The switch for the dark mode did nothing after a change that hung; half a Wi-Fi password held the status panel open when the network service went away (tried with the panel's files, not with a real NetworkManager); the time of another city was an hour wrong on the evening before the clocks change | Repaired |

## In the window "Add Bluetooth Device"

Tried with a stand-in for BlueZ in the kit, light and dark. How a real device behaves is not shown: BlueZ's answers were read in its source. The lab case `a-bluetooth-device-is-added` has a second part with two adapters for these rows and is owed.

| Case | What was wrong | Now |
|---|---|---|
| NB-02 | A controller for Bluetooth Low Energy, such as Xbox's, that was paired with Windows since couldn't be paired again here: BlueZ gives the same answer as for one that is busy | "Pair Again" stands beside "Try Again" when a paired device is heard and doesn't connect. Nothing is forgotten before somebody presses it |
| NB-33 | "From now on it connects by itself" also stood there when the first connection had failed | "is paired, but not connected", with a button that connects |
| NB-34 | With two adapters only the first one listened | All that are on listen. A device that two of them hear has one line, for the one that it is paired with or that hears it best |
| NB-10 | A device that connected by itself vanished from the list | Its line stays and says "Connected" |
| NB-32 | Nothing in the list said how to end a pairing that takes long | "Cancel" stands below the list, and the wait ends when the device is gone |
| NB-43 | After a refused search the window said "Looking for devices…" and didn't look | It asks again after 2 seconds, then 4, 8 and at most 30 |
| NB-63 | Headphones that answer a second time as "LE_…" stood there twice | One line, while both are heard. No such pair was at hand |
| NB-73 | "No Bluetooth on this PC" when only its service is switched off | "Bluetooth isn't running", with the command that starts it |

## The bar is loaded once in every build

[KI-475](../../docs/known-issues.md): the build looked names up in KDE's files, but never loaded the bar. It does now, in about five seconds, without a screen: `packaging/look/check.py desktop` starts KDE's `plasmawindowed` with the desktop, the bar's buttons, the start menu and the panels.
On the unpacked base it passes. It stops with one property too many in a window's preview, with KDE's sound module taken away, and with a mistake in a button that several panels use. A part with a mistake goes along in every run, so that a check that sees nothing anymore is noticed.

## Left

- **LO-23:** with a color scheme from the store whose colors for dark places are light, such as MateriaLight, the clock and the name on the lock page are dark gray on dark blue (1.77 to 1). The password still works. The page changes only together with a run of the ways to sign in on a whole virtual PC, so it waits for the next one ([KI-712](../../docs/known-issues.md)).
- **KWin's own, the same with KDE's look and in 0.1.10:** a maximized window that is pulled down within 24 milliseconds can jump to its old place (LO-52); a question of a minimized window stands alone (LO-53); a Wayland program that starts full screen and then becomes a window stands in the corner (LO-54); one that can't change its size and is told to fill the screen does, too (LO-67).
- **LO-21 and LO-69** were right as they are: a hidden bar doesn't come over the full-screen window in use, and the menu of a program that ends goes with its button (KDE's code writes one error line into the log).

In the dark look KDE's calendar writes Saturday and Sunday in a dark red that is hard to read. KDE's code paints them ([KI-610](../../docs/known-issues.md)).
