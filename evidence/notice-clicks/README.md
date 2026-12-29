# A press on a notice opens what it is about

Decisions [D-595](../../docs/decisions.md#d-595) and [D-596](../../docs/decisions.md#d-596), experiments E-1133 and E-1134, 2026-12-29. Level UNIT: the KWin, Plasma 6.8.4 and Files of the pinned base ran in a container
without a graphics card, with TGOS's look, and automated input pressed on the notices. Nothing here was seen on a real PC or with a real flash drive.

## What was tried (E-1133)

| Notice | What a press opened |
|---|---|
| A flash drive was plugged in (its card at the bar; the drive was made up at the place of udisks) | The drive was mounted, and Files came to the front with its folder. The same for two quick presses and for a press while another program was mounting it |
| A new screen, a network, a USB device | Display Configuration, Wi-Fi & Networking, USB Devices |
| A battery of a device, the health of a disk, a phone | Energy, SMART Status, KDE Connect |
| A warning of TGOS with the hint `problems` | TGOS Security on the page Problems |
| A program without an action of its own | its window; the one used last when it had one open; Files when none was open |
| A picture that a notice shows, and `run.exe` | the picture opened; `run.exe` was marked in its folder and not started |
| A finished copy, one that goes on, one that failed | the folder with the file marked; the folder, and the notice stayed; Files |
| A question with the buttons "Allow" and "Refuse" | the program came to the front, and the question got no answer |
| "Log In" of a public network | the notice's own button "Log In" |
| A notice whose program has ended, with its action | the program was opened |
| Something was unplugged, and a part without a window | nothing, as intended |
| Two of these in the list behind the clock | the same as in the corner, and the list closed |

`tests/test_notice_clicks.py` runs the rules of the page `Ways.qml` with 51 notices, hostile ones among them: a hint is a name of the list and never a command.

**What was found on the way:** Plasma's list of windows names a program without ".desktop", and KDE's notices compare it with a name that has it. So the step "raise the program's window", which our first cards took over from KDE, had never
worked ([KI-747](../../docs/known-issues.md)).

**A second review** pressed hostile notices and found six faults, all repaired and held by the tests: an address such as `steam://…#.png` counted as a picture and started its program; what a program calls a folder was opened by its
kind, also when it was a file; a press ended a question that is kept in no list; a notice went away although its program could not be started; a file that is held over a notice opened the notice's page and not the window to drop it on; and one
entry of the menu restarts Waydroid when it is started.

**Not shown:** a real drive, a drive that asks for a password, a phone, and Disks itself, which needs the real udisks and only began to start here. The scripts are in [by-hand](by-hand), the windows that they saw in [logs](logs).

## Two urgent notices and a game (E-1134)

The notice about two disks with the same TGOS, and a window that fills the screen:

| Case | After 2 seconds | After 15 seconds | When the window closed |
|---|---|---|---|
| The game runs, then the notice comes | above the game (KWin's layer 7, the game is in 5) | behind it (layer 4) | in sight at its place |
| The notice is there, then the game starts | in sight | behind it | in sight at its place |
| Two screens: the game on the one with the notices, work on the other | above the game | behind it | in sight at its place |
| A notice without the mark, such as a failing disk | above the game | above the game | in sight |

How many frames that gives back was not measured.
