# The menus of a right click: what was seen where (E-1115, 2026-12-29)

What it is and how it is built: [packaging/look](../../packaging/look/README.md#the-menus-of-a-right-click). Why: [D-580 to D-582](../../docs/decisions.md#d-580).

**In short:** a right click on files, folders, empty space, the desktop, the start button, the bar and the entries of the start menu shows the entries of Windows 10 in its order. "Create Shortcut" and "Create Desktop Shortcut" work for
programs, files, folders and games.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests, `tests/test_look_menus.py`, `tests/test_look.py`, `tests/test_look_programs.py`, `bench/tests/test_uiperf.py` | the words in all languages, the names of KDE's entries that the build asks for, the changes of KDE's two files and their stop when a file reads otherwise, the places of games | UNIT |
| A container | the pinned base's own files (Bazzite 45.20261221) with the look and the compiled parts, KWin 6.8.4 with a virtual screen, `plasmashell` and Files as an ordinary account; automated input with mouse and keyboard, a picture after each step | UNIT: nothing started, no graphics card |
| A whole PC, virtual or real | not yet | |

## What was seen in the container (E-1115)

| Tried | Seen |
|---|---|
| Light, dark, 1280x720, 200 %, German, Arabic (from right to left), Hungarian, British English | every menu fits on the screen and its words are whole. Hungarian is not one of the 21 languages of `words.js`; some entries are English there |
| A file, a folder, a program, a zip file, a picture, several files at once | the entries of each kind in the same order; "Pin to Start" and "Open File Location" only where they do something |
| "Create Shortcut", then Ctrl+Z | the shortcut stands beside the file, and Ctrl+Z takes it away. A second one is called " (2)" |
| "Send To", "Desktop" | a link on the desktop, which opens the file |
| Shortcuts that a second review broke, after the repair: an `.exe`, a page with 25 Japanese letters in its name, a script in a folder named `100% Ca$h`, a `.lua` that is marked as a program, a program that is not marked as one, a program copied on the desktop | each opens as the file itself does on the desktop: the `.exe` reaches the program that is registered for it, the script finds the file beside it, the `.lua` opens in the editor, and KDE asks about the program that is not marked |
| "Create Desktop Shortcut" of a program and of a game | a copy of the program's own entry on the desktop; a starter with the game's name and picture and the address `steam://rungameid/...`. Steam itself was not there |
| A folder on a drive that holds no links (made for the test) | starters for a folder, a file with odd characters in its name, a script and a program; each opens what it stands for |
| Search results | "Open File Location" shows the folder; a shortcut lands beside the file |
| The Trash in Files | Restore, Cut, Copy, Delete, Properties; Restore puts the file back |
| "Show Desktop Icons", "Sort By", "Refresh", "Paste Shortcut" on the desktop | each does what it says |
| Start button, bar | "Taskbar Settings" opens the bar's settings; "Unpin from Taskbar" takes the program off the bar; the power entries have what the account may do |
| Both compiled parts taken away | the desktop, the start menu and Files come up, with KDE's entries |
| The keyboard alone (the menu key, arrows, Enter) | every entry can be reached |

**Not shown:** a whole PC, virtual or real; Steam, Heroic and Lutris themselves behind a game's shortcut; "Uninstall" of a program from the Store; "Send To" with a Bluetooth device or a real plugged-in drive;
"Restart" and "Shut Down" from the start button's menu, which the container does not offer.
