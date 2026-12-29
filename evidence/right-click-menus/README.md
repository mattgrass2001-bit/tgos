# The menus of a right click: what was seen where (E-1115, 2026-12-29)

What it is and how it is built: [packaging/look](../../packaging/look/README.md#the-menus-of-a-right-click). Why: [D-580 to D-582](../../docs/decisions.md#d-580).

**In short:** a right click on files, folders, empty space, the desktop, the start button, the bar and the entries of the start menu shows the entries of Windows 10 in its order. "Create Shortcut" and "Create Desktop Shortcut" work for
programs, files, folders and games.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests, `tests/test_look_menus.py`, `tests/test_look.py`, `tests/test_look_programs.py`, `bench/tests/test_uiperf.py` | the words in all languages, the names of KDE's entries that the build asks for, the changes of KDE's three files and their stop when a file reads otherwise, the places of games | UNIT |
| A container | the pinned base's own files (Bazzite 45.20261221) with the look and the compiled parts, KWin 6.8.4 with a virtual screen, `plasmashell` and Files as an ordinary account; automated input with mouse and keyboard, a picture after each step | UNIT: nothing started, no graphics card |
| A whole PC, virtual or real | not yet | |

## What was seen in the container (E-1115)

| Tried | Seen |
|---|---|
| Light, dark, 1280x720, 2560x1440 at 200 %, German, Arabic (from right to left), Hungarian, British English | every menu fits on the screen and its words are whole. Hungarian is not one of the 21 languages of `words.js`; some entries are English there |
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
| What the second review found besides the shortcuts, before and after its repair: | |
| - a second right click on the same game or program in the start menu, also a slow one | before: the start button's menu, and the game's tile stayed dark. After: the tile's own menu each time |
| - a file dropped on the desktop while its icons are hidden | before: it went into the folder that nobody saw there. After: it lands on the desktop |
| - the button "More" of Files' bar for selecting, with a folder | before: the menu of the empty space, without "Move to Trash". After: KDE's list and our two entries |
| - the start button taken off the bar, and another one put there | before: the bar's menu lost Show Desktop and Task Manager (System Monitor since E-1119). After: both are there, and the name "Taskbar Settings" too |
| - "Pin to Start" on the desktop's icon of a program, of a copy of it and of a game's starter | before: no such entry. After: the tile appears, and the entry then says "Unpin from Start" and takes it away |
| - "Pin to Taskbar" on the same icons, on the bar as it came | before: no such entry. After: the button appears on the bar, the entry then says "Unpin from Taskbar" and takes it away. Files, which stands there as the standard program for folders, is known, too |
| - a program that is started over the bus (Screenshot) with two shortcuts on the desktop | after the repair the second one starts it, too |
| - a Windows program pinned to Start | before: the sign of a script. After: the sign of a program |
| - "Search" and "Run" at the start button | the start menu, and KRunner |
| What a third review found in those repairs, before and after its own repair: | |
| - a `.desktop` file from outside, not marked as a program: "Pin to Start", then "Create Desktop Shortcut" on the new tile, then a double click on the desktop | before: its command ran, without KDE's question. After: such a file has no entry for pinning, and a copy of a tile that was pinned in another way is not marked as a program either, so KDE asks |
| - a shortcut named "Portal 2 - Shortcut", and one with an accent, `%`, `#`, `'` and a Japanese letter: "Pin to Taskbar", then a new start of the desktop | before: the entry said "Pin to Taskbar" again, and a press wrote a second line for the same file. After: "Unpin from Taskbar", which takes the button away, in the icon's menu and in the start menu |
| - a starter named "100% Orange Juice", pinned from its icon and unpinned in the start menu | before: it stayed in KDE's list and was back after the next start of the desktop. After: it is gone from the list |
| - the tile of a starter that is on the bar | before: "Pin to Taskbar", which did nothing. After: "Unpin from Taskbar" |
| - a second bar with KDE's own buttons, which nobody has changed yet | before: "Pin to Taskbar" was gray, or left that bar out. After: the program is added to both bars, the four buttons stay, and the entry takes it off both |
| - "Create Desktop Shortcut" on the browser's tile | before: a link and no notice. After: a copy of its entry and the notice, as for every program |
| - the start button's menu at 1920x1080 and 200 % (960x540 points) | before: the upper five entries were above the edge of the screen, and nothing scrolled. After: the menu has no first group there and fits. The menus of the desktop, of a file and of a button on the bar fit there, too |
| - the menu of a folder at the same size | before: "Open" and up to four more entries were above the edge. KDE's own menu, which is shorter, fits. After: it leaves out what Files has in another place, too, and "Open" is the first entry |
| - a long press with a finger on a game in the start menu | before: the game started. After: its menu opens; a long press with the mouse starts the game as before |
| - words | "Shut Down or Log Out" in French, Italian, Korean, Polish and Ukrainian now has KDE's word for shutting down, as the entry inside it; "Search" in Polish has the word of the search field. Read, not checked by a native speaker |
| Both compiled parts taken away | the desktop, the start menu and Files come up, with KDE's entries |
| The keyboard alone (the menu key, arrows, Enter) | every entry can be reached |

## The bar's menu and the name of the program (E-1119)

The bar's menu said "Task Manager" and opened System Monitor. Now the entry has the name that the program itself has in the language of the desktop. In the same container:

| Tried | Seen |
|---|---|
| A right click on the bar in English, German and Norwegian (Bokmål), and a press on the entry | "System Monitor", "Systemmonitor", "Systemovervåking"; the window that opens has the same name in its title |
| "task manager" and "taskmgr" in the start menu, in English | System Monitor is the first result, and Enter opens it |
| KDE's search for programs in the 21 languages of the start menu, with "task manager" and with the name that Windows has there | with TGOS's keywords all 43 searches find it, as the first result. With KDE's own, "task manager" found it in 8 of the 21 languages, one of them Norwegian under its English name (a `FAIL` in the record), and the Windows name in 2 of the 20 other than English (Korean and Russian): [both runs](task-manager-search.txt) |

The other entries of the start button's menu that open a program already read its name from the program. Two help texts of TGOS said "System Settings" for the program that the start menu calls "Settings"; they say "Settings" now. KDE's own texts call the
buttons of the bar "Task Manager" in a few places of Settings; they stay ([KI-731](../../docs/known-issues.md)).

## How fast they open (E-1116)

`bench/uiperf.py` with the four right-click steps of `bench/ui/desktop.json`, eight times each, in the same container. It draws without a graphics card, so the numbers compare two builds and say nothing about a real PC.
"Without" is the same look with both compiled parts taken away, that is with KDE's entries. The files are in [speed](speed).

| Right click on | First new picture, median of each run in ms, with our entries (3 runs) | Without (2 runs) | Longest gap between two pictures |
|---|---|---|---|
| the start button | 27.0, 25.4, 23.6 | 24.4, 25.5 | 16.7 ms in all of them, so no picture was late |
| the bar | 17.1, 13.1, 16.7 | 14.1, 16.1 | the same |
| a file in Files | 21.6, 22.5, 20.7 | 18.6, 14.2 | the same |
| the desktop | 23.5, 24.1, 21.6 | 24.1, 25.3 | the same |

The menu of a file opens 2 to 8 ms later than KDE's, less than half of one picture at 60 Hz. The others show no difference beyond what two runs of the same build differ by. The limit in the repository is 100 ms.

**Not shown:** a whole PC, virtual or real; Steam, Heroic and Lutris themselves behind a game's shortcut; "Uninstall" of a program from the Store; "Send To" with a Bluetooth device or a real plugged-in drive;
"Restart" and "Shut Down" from the start button's menu, which the container does not offer.
