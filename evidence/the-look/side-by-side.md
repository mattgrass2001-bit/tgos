# Every window of one build side by side (E-1103, 2026-12-28 and 2026-12-29)

**In short:** a second reader laid about 300 pictures of one developer build beside each other, in light and in dark, and looked for what doesn't belong together. The desktop itself (bar, start menu, panels, notices, sign-in, lock, Files, window frames) held together.
The programs behind it didn't yet: 40 findings. The table says what became of each. What is repaired was looked at in light and dark in the real KWin and Plasma of the pinned base in a container without a graphics card (UNIT), with the parts compiled as the image build does it.
Another reader then tried to break the repairs. The question for a password had changed a command that holds quotes or the words "as the super user", System Updater was only told how to end when the start menu started it, and a folder called "Saves - Dolphin" lost half of its name; all three are repaired and were looked at again.
The look with these repairs passed its cases on whole virtual PCs on 2026-12-29 ([record](../look-on-a-test-pc/README.md#the-first-candidate-of-version-090-e-458-virtual)); the single rows were not repeated there, and nobody has recorded any of it on a real PC.

The pictures came from the lab runs of [E-1100](../look-on-a-test-pc/README.md) (developer build `dev-g1177982`).

| # | What the reader saw | Now |
|---|---|---|
| 1, 6, 17, 19 | Music, System Updater, Photos and Calculator in their makers' look | Redrawn inside the program ([D-562](../../docs/decisions.md#d-562)): line signs, the look's corners and spaces, plain words, side list gray and page white |
| 18 | PDF Viewer: a yellow marker among line signs, the chosen small page solid blue, a hard black line round the page | The first two are repaired. The line, and a yellow frame in the small pages, are drawn by the program itself: [KI-710](../../docs/known-issues.md) |
| 2, 25 | "Kalk — Calculator", "Kitchen Light — Elisa — Music", "About this System — About This PC" in the title bar | The name from the start menu, once |
| 3 | Archives, PDF Viewer and Code Editor open with "Welcome to Ark" and links to the makers | The program's own tile, one line, one button |
| 4, 7, 23 | Videos had no tile, Welcome had the one of Security, windows that ask something and KDE Connect had a line sign in the bar | Tiles of their own |
| 5, 9, 11, 12, 13, 21, 32, 35 | Programs made with GTK 3 and GTK 4: pale window buttons, three kinds of title bar, a darker shadow, boxes in boxes, side list and page exchanged, gray main buttons | One title bar for all (40 high, title at the left), the frame's signs and shadow, lines of 32, the main button blue, every text at least 4.5:1 |
| 8 | GNOME's raw look in an account that was made without `/etc/skel` | The files are written at the next login when they are missing. A file that a person changed stays |
| 10 | KDE's old themes among the choices | Gone since the build that was looked at, and the leftover ones now |
| 14, 26 | Side lists with other gaps in Settings, System Monitor and System Updater; a line cut through the middle in System Monitor | The same gap and the same size of signs; the line that had no room is left out |
| 15, 16 | One program with three names; "2026-12-28 23:36" on the page Problems | "Security"; "December 28, 2026 at 11:36 PM" |
| 20 | Search results without a picture, "Konsole: Vapor", a line sign among tiles | Those entries are gone. A page of Settings stands on a gray tile |
| 22 | "Authentication is needed to run `/usr/bin/true' as the super user" | "Enter your password to run “/usr/bin/true” as administrator". The command stands there letter by letter, whatever quotes and words it holds. Other languages keep KDE's words |
| 24 | The first page of Settings starts at the line; "Global Theme" twice; one sign for two pages | Room above, once, a sign of its own |
| 27 | Terminal is black in the light look | Stays: [D-563](../../docs/decisions.md#d-563) |
| 28 | "INSERT", "Soft Tabs: 4" below every letter in Text Editor | Text Editor shows no such strip. Code Editor keeps it, without the cut labels |
| 29 | Letters that are too heavy | [Qt thickened bold letters twice](#bold-letters-that-were-thickened-twice): [D-564](../../docs/decisions.md#d-564) |
| 30, 31 | Windows for a VPN and for a Bluetooth device | Looked at again with the finished style: fields and buttons are in line, the questions come from our own window ([E-1101](../look-on-a-test-pc/README.md#adding-a-bluetooth-device-e-1101-unit)). The Office VPN's box is its plug-in's and stays |
| 33 | A light blue sign for the input language | In the text's color |
| 34 | The installer's words | Went to the work on the installer |
| 36, 37 | The tick at the connected network at 2.6:1; the close button salmon with a dark sign in dark | The light blue for links; #d53939 with a white sign |
| 38, 39, 40 | "Check now" beside "Try Anyway"; GiB beside MB; the password field 36 px higher at sign-in than on the lock | Left: [KI-711](../../docs/known-issues.md) |

## Bold letters that were thickened twice

The look's font, like most of Noto, is one file with every weight in it. Fontconfig hands Qt 6.12.1 the instance "Bold" of that file; Qt doesn't read which instance it is, takes the weight of the file's first one (400) for the drawn one, and thickens the bold letters again.
Measured with the base's own Qt: the word "Documents", 15 px high, weight 700, as the sum of the dark in its pixels.

| | Ink at 15 px | Ink at 26 px |
|---|---|---|
| as it was | 488 | 1581 |
| with `QT_NO_SYNTHESIZED_BOLD=1` | 366 | 1187 |
| weight 600, for comparison | 326 | not measured |

Known to Fedora and KDE since 2025: <https://bugzilla.redhat.com/show_bug.cgi?id=2386191>, <https://bugs.kde.org/show_bug.cgi?id=508056>.

## System Updater and a restart

[KI-654](../../docs/known-issues.md) said that System Updater can end with a crash after it is told to end. The base's own program, without the look, in the same container:

| How it is told | What it does |
|---|---|
| Its window is closed, 1.2 and 8 seconds after the start | ends in 0.6 s with 0, both times |
| SIGTERM, as systemd sends at a restart | nothing: still there after 20 s (twice) and after 8 s (twice, once with Breeze as its style) |
| SIGTERM with `SDL_NO_SIGNAL_HANDLERS=1` | ends in 0.1 s, 1 and 5 seconds after the start |
| SIGTERM with our style, which sets that variable inside the program | the same, started by its command |

It reads a game controller through SDL, which takes the signal and hands it on as an event that the program doesn't look at. The base gives such a service 15 seconds (`DefaultTimeoutStopSec` in `/etc/systemd/user.conf.d/timeout.conf`) and ends it with SIGABRT
(`TimeoutStopFailureMode=abort` in Fedora's `10-timeout-abort.conf`), so that a memory dump is written and it counts as a crash. Our style sets that variable inside this one program now, so it holds however the program is started: from the start menu, Setup Portal, Steam or a terminal. The 15 seconds were read in the files, not waited for.
