# The windows of TGOS's look: what was seen where (E-1010 to E-1019, 2026-12-24 to 2026-12-29)

Frames, motion, Alt+Tab, the outline when a window is dragged to an edge, and the pointer. What they are: [packaging/look](../../packaging/look/README.md). Why they are made this way:
[D-505](../../docs/decisions.md#d-505), [D-506](../../docs/decisions.md#d-506), [D-507](../../docs/decisions.md#d-507).

**In short:** the KWin of the pinned base (Plasma 6.8.4, Bazzite 45.20261221) draws the frames, the motion and Alt+Tab as designed, in a container (UNIT) and, on 2026-12-25 and 2026-12-29, in a VM that had started a whole build (VIRTUAL). Without the frame's file the same
desktop opens with KDE's frame. No PC has shown them yet, so nothing is known about how smooth they are on a graphics card.

## How it was tried

The base is unpacked and gets this folder's files with its own `install.sh`. Its `kwin_wayland` and `plasmashell` then run in a container with a made-up screen, and draw with the processor. The pointer and the keys come from KWin's own interface for tests
(automated input). That harness is [described here](../edge-case-rounds/README.md). It shows what KWin does and what it draws. It does not show a login, a graphics card, or how even the motion is.

| What | How |
|---|---|
| The lab case `the-windows-of-the-look` (`lab/edge-cases.py`) | its own steps ran against that KWin, all but the last, a second start without the frame's file, for which a session was opened by hand; [the output](the-lab-case-without-a-vm.txt). In a VM all of it ran: [below](#in-a-vm-e-1014) |
| `packaging/look/try-windows.py` | opens, moves, maximizes and closes windows in the KWin of an image. The image build runs it, and a build whose windows fail stops. `lab/release_judge.py` refuses an image in which no window was opened, a developer build too. Ten faults were planted in the frame, the motions, Alt+Tab and the outline, among them a frame that paints nothing, one without buttons and one that is missing: each stopped it. On GitHub it ran in the builds of both editions |
| The unit tests | `tests/test_look_windows.py` (measures, names, places, colors, and the frame compiled where a compiler is), the class `Windows` of `tests/test_edge_cases_lab.py`: 21 planted faults, each found by the lab case |

## Protected Gaming Mode, the proof of a start, and games

This was looked at before anything was built, because KWin draws every window of a person and a frame is a program inside it.

- **A full-screen window has no frame.** KWin takes it off, so no line of `frame.cpp` runs for a full-screen game. The lab case checks it: outside and inside of the window are the same rectangle.
- **Nothing of ours touches a game's picture.** The five motions are KWin's own scripts for windows, replaced by ours, and end after 200 ms. They hold no window while nothing moves, so KWin can hand a full-screen game's picture to the graphics card as before. That hand-over was read in KWin's
  source and not seen: the container has no graphics card.
- **The start proof is the same.** The frame is a file of the image like each other one: it is in the image's checksum, and changing it changes what the PC proves. No kernel module, no service, no right and no program with special rights came with it.
- **The sign-in screen's KWin never loads the frame.** Its name stands in one file, in a folder that only a desktop reads that somebody has signed in to, and in no file in `/etc`.
- **A bad file does not take the desktop along.** The frame is linked so that a function that the base lacks is found when the file is loaded. KWin then takes KDE's frame. So it does when the file is missing.

## The frame (E-1010)

Each window has a title bar of 40 points, corners of 12 and a line of one pixel around it. The title is at the start, the three buttons (32 points, 4 from the edge) are at the end. Title bars of windows without the keyboard are gray.

Tried: a normal window, a dialog, a window that cannot be resized, one of 120 by 80 points, a title that does not fit, a Hebrew title; maximized, as high as the screen, side by side, full screen; 1, 1.25, 1.5 and 2 for the size of everything, two screens with different ones; light, dark and the change
between them; programs for X11; opening and closing 1000 windows (KWin's memory does not grow); sixty changes in three seconds.

What it costs, in processor time of KWin for 200 changes, the least of three runs, drawn by the processor:

| | TGOS's frame | KDE's Breeze |
|---|---|---|
| Changing a window's size | 1550 ms | 1590 ms |
| Giving the keyboard to another window | 2730 ms | 2990 ms |

**Found on the way:** Plasma writes the colors of a window's inside into the group for title bars without the keyboard whenever it applies a color scheme (KDE bug [516396](https://bugs.kde.org/show_bug.cgi?id=516396), `colorsapplicator.cpp`). What a scheme says there itself is lost. Our schemes say the same
now, so a title bar looks the same before and after the first change of colors.

## Motion, Alt+Tab and the outline (E-1011)

Everything comes in 200 ms and goes in 100. Nothing swings past its place. A motion that is interrupted turns around where it is. With animations switched off in the settings nothing moves.

A window that snaps to a half or a quarter of the screen moves there too. KWin has no motion for it and tells scripts only that the window's place has changed, so ours takes a change for a snap when nobody is pulling the window and its new place lies along a side. A program that changes its own size
is not animated.

**Alt+Tab** shows a picture of every window, with a cross for closing under the pointer. From the key to the first frame, with five windows, drawn by the processor:

| | TGOS's | KDE's grid |
|---|---|---|
| The first time after a login | 531 to 622 ms | 329 to 347 ms |
| After that | 145 to 170 ms | 150 to 161 ms |

90 ms of each are KDE's own wait, so that a short press changes the window without showing the list. The first time is slower because the pictures have round corners, for which Qt sets up a second way of drawing ([KI-620](../../docs/known-issues.md)). Without round corners it is 329 ms.

## In a VM (E-1014)

A whole build of the branch (commit `e1f0092f`, base 45.20261221, before the floating bar came in) was installed in a VM with a screen of 1920 by 1080 and signed in to. [The output](the-lab-case-in-a-vm.txt): 25 checks passed, 1 failed.

- **Passed:** the desktop opens and KWin has loaded the frame; windows move when they open, close, grow and go to the bar, each step with the motion that was made for it; maximized, as high as the screen, side by side and full screen; sixty changes in three seconds; Alt+Tab
  with its cross and with its preview in the settings; light and dark; an account that has chosen another frame keeps it; KWin ran from the login to the end and wrote nothing against our files.
- **Without the frame's file**, as after going back to an older version, the desktop opens too, and the windows have KDE's frame.
- **Failed:** a window that was dragged to the left edge stayed where it was. The test had pressed the button in the same moment in which it moved the pointer, so KWin saw the press at the old place. The test moves first now. The repaired step has not run in a VM; in the container it passes.
- **The cost**, as [above](#the-frame-e-1010), least of three runs: 1760 ms for 200 changes of the size (KDE's frame: 1930 ms), 5570 ms for 200 changes of the keyboard (5780 ms).

`the-look-on-the-desktop`, the case for the rest of the look, passed in the same VM with all 38 checks.

**Again on 2026-12-29 (E-1019)**, on a whole build of commit `5cc6769b` with the floating bar, the notices, the menus and the repairs of E-1015 to E-1018: `the-windows-of-the-look` passed with all 27 checks, with the repaired step to the left edge and the new one for two windows side by side, and
`the-look-on-the-desktop` with all 38 ([the output](the-lab-cases-in-a-vm-2.txt)). The cost, least of three runs: 2370 ms for 200 changes of the size (KDE's frame: 2720 ms), 7600 ms for 200 changes of the keyboard (8430 ms).

Before the first run, two independent reviews ([what a review is here](../../docs/overview.md#method)) and a first round of odd situations looked for mistakes. What they found is repaired, each with a test, among it: a slow machine on which the check in the image build could miss a motion, an account whose
`kwinrc` cannot be read or is a link, and the way back for an account that uses only the frame of the look.

## A ghost on the way back from maximized (E-1015)

On the development PC (developer build of `e6ac8ea9`, a graphics card of AMD's) ghosts of windows were seen sometimes when a maximized window became a normal one. That is a report without a record. The cause was looked for in the container (UNIT), because a picture that KWin takes of the
screen is drawn anew and cannot show such a fault: KWin was stopped in the middle of a motion, and the buffers that it had put on the screen were read.

- **What it was:** the motion laid the picture of the maximized window over the smaller one and faded it out within 200 ms. The title bar and the borders of the two are in different places. A program that draws its own frame has a shadow only as long as it is not maximized, and KWin
  stretches the old picture over the shadow of now. So a see-through second window stood around the first: [before](ghost-before.png).
- **Now** a window that gets smaller, or that draws its own frame, shows at once what it shows now: [after](ghost-after.png). Until the program has answered, its old picture stays as before. A window with the system's frame that grows to the whole screen still fades.
- **Counted:** a press on the button, a pull at the title bar, and a press in the middle of the motion, 14 times each, with a program that has the system's frame, one with its own, and one with its own that takes 60 ms longer to draw. Before, 30 of the 126 pictures had more than 10,000 points
  of the see-through second window, up to 277,091; now none has. The largest number now is 8,648, the soft line between the title bar and the content.
- **Nothing is left behind:** after each motion the buffer on the screen was compared with a picture drawn anew. They were the same but for the pointer, and once a sign beside the clock, before the repair too.

The test `test_a_window_that_gets_smaller_is_seen_once` fails with the old motion. The way back from full screen, which has a motion of its own, had no ghost in 42 pictures. The repair has not been seen on a PC yet.

## A trail behind a window that is dragged out of its place beside others (E-1016)

On the development PC (developer builds since 2026-12-25) a window that is dragged out of a half or a column of the screen leaves copies of itself over the windows beside it, also after a restart. That is a report without a record. **The cause is not known yet**
([KI-621](../../docs/known-issues.md)). It is another fault than the ghost above, which only a maximized window had.

- **The lab case** `a-dragged-window-leaves-no-trail` was written for it: three windows of one color each fill a screen of 3840 by 2160 at 175 %, as halves, as quarters and in KDE's three columns, and the red one is dragged over the others, with the system's frame and as a program without
  one has it. Red that is not the window is a trail. At rest the screen is compared with a picture drawn anew. The unit tests plant a trail in motion, a strip that stays, a window that never moves, a screen of the wrong size and one without the color profile, and it finds each.
- **In a VM (VIRTUAL, E-1019)** on a whole build of `5cc6769b`: no red beside the window in 96 pictures in motion, with the system's frame and without one, and with a color profile. At rest the screen was as it should be but for a line one point high in 8 of 48 pictures, on another window: [below](#a-line-of-an-old-picture-at-a-windows-edge-e-1019).
- **On the development PC's graphics card (PHYSICAL)** the base's KWin drew the same drags into a screen without a monitor, 60 pictures a second, and its buffers were read: no trail in 62 pictures in motion and in 72 at rest. When KWin was told a wrong age of its buffers on purpose, 31 of 32 and
  27 of 36 had one, so the test sees it ([the output](on-the-graphics-card.txt)). Later the same buffers were made as the real screen's are: with more colors, compressed,
  and as many pictures a second as the monitor shows. No trail in 108 pictures in motion and in 36 at rest, and none either in as many with every picture drawn whole while a window moves ([the numbers](on-the-graphics-card.txt)). So the layout of the buffers and the use of older pictures do not cause it alone.
  What a screen without a monitor does not have, and what this record does not cover: HDR and wide color with the card's own color table, the change of pictures on a real monitor, and the pointer's own layer.
- **In the container (UNIT)** there was none either: with the frame, the motions and the blur of the look, with programs that answer late, and with a browser's own title bar.
- **Read for a cause:** KWin 6.8.4, Mesa 26.3.2 and Linux 7.3.9, from the window's move to the buffer on the monitor. No fault was found that fits. Two faults of KWin do leave old copies in a container ([the numbers](old-pictures-in-kwin.txt)), but not such a trail. A window that says it is solid and is not
  lets old pictures through, never stronger than it is transparent; beside Konsole, Dolphin, KWrite, System Settings, windows of GTK 3 and GTK 4 and Chromium there were none. The blur behind a glass part takes them in as soft smears, which KDE has repaired in its newest source and not in 6.8.
  [KDE's bug 530192](https://bugs.kde.org/show_bug.cgi?id=530192) reports leftovers on the panel of another Radeon with KWin 6.8.4, gone when KWin doesn't build on older pictures; it names no cause.

## A line of an old picture at a window's edge (E-1019)

In the VM the window Welcome was open behind the three windows of the lab case. After the red window had been dragged away from over it, the first row of Welcome was a little red, (56, 32, 38) instead of (32, 35, 42), [until something drew that place again](an-edge-that-is-not-solid.png)
(the corner of the window, six times as large). It is one row of the screen, with about a ninth of the old color; in the container it was a seventh.

**The cause**, found in the container (UNIT, [the numbers](an-edge-that-is-not-solid.txt)):

- Welcome is a program of GTK 4 and draws its own frame, with 43 points above it for the shadow. At 175 % the window therefore begins at 75.25 points of its picture, and its first row covers three quarters of a row. The rest is shadow and see-through.
- The program tells KWin that the window is solid from 43 on. KWin rounds that to whole rows of the screen (`addOpaqueRegionRecursive` in `workspacescene.cpp`), 75, and counts the row as solid. Under what is solid it draws nothing, so what was in the buffer before shines through.
- With 60 points around the window, which is 105 at 175 %, the first row is as it should be, in five of five places. A window 561 points high then has the line at its lower edge, where 981.75 is rounded up.

So it can happen to every window of GTK 4 with its own frame, on a screen whose size of everything is not a whole number, on each side that does not end on a whole row. KWin's newest source rounds the same way (read on 2026-12-29). It is not the trail above: that one shows the
window's whole picture at nearly full strength.

**Not shown:** a real PC, other sizes than 175 %, and programs of GTK 3 or Chromium.

## Odd situations (E-1017, E-1018)

Tried in the container with the KWin of the base (UNIT), [the output](odd-situations.txt). Each repair has a test in `tests/test_look_windows.py` that fails without it. For the frame these tests read its source: only the harness runs it.

| Situation | Before | Now |
|---|---|---|
| A window loses the keyboard for less than its shadow takes to change (100 ms) | its shadow jumped to the faint one and back, a blink | it turns around where it is |
| A window that can't be resized is maximized, snapped, minimized, brought to full screen, dragged to an edge or a corner, double-clicked | nothing makes it larger but full screen, it has no button for it, and nothing of it stays on the screen | the same |
| Two windows side by side, the right one used last: a press on the last points of the left one, where its scroll bar is | the last 8 points belonged to the right one | the last 4, and none at the edge between two screens. The line between the two can still be dragged from both sides. In KDE's own three columns, which leave 4 points free around each window, it is 4 points as before |
| A window is closed with its cross in Alt+Tab | the choice went to another window when the closed one was the chosen one or stood before it: in 3 of 6 cases Alt opened the wrong one. KWin keeps the number of the chosen window and not the window | the choice stays with its window; when that one closes, it goes on to the next that is still there |
| Title letters of 18 points and a window 60 points wide | no button at all, so no cross | the cross takes the room that is there, down to 10 points ([18 and 28 points](narrow-windows.png)) |
| A window of 1 by 1 point in Alt+Tab | a card with a thin line | [the program's icon](small-windows-in-alt-tab.png) |

An independent review ([what a review is here](../../docs/overview.md#method)) ran the repairs too. It found that the first repair of the shadow brought a new blink: a window that had just come back from full screen and then lost the keyboard showed the faint shadow at once and faded again, in 9 of 9
tries. It is gone, in 9 of 9 tries as well. It also found two checks of the lab cases that could pass without the drag or the press they are about, and both are repaired.

Left as KDE has them: two quick presses on the cross close two maximized windows that lie on top of each other; a window that is kept above others lies behind a full-screen game; a program that starts full screen and then becomes a window stands in the corner of the screen.

## Runs that are still to be made

1. `a-dragged-window-leaves-no-trail` in a VM without the window Welcome behind its three ([KI-622](../../docs/known-issues.md)); the case marks it as seen now, so it does not open.
2. The drags by hand on the development PC's real screen: as it is, with every picture drawn whole while a window moves, and with HDR and wide color off.
3. On a PC with a graphics card: how even the motion is, and two screens.

## The pointer (E-1012)

It stays KDE's `breeze_cursors`: a dark arrow with a light edge, which stands out on light and on dark. The base's set was compared with the names that programs may ask for: 34 of the 36 shapes of CSS and Wayland are there, and each also as a drawing without fixed pixels, so it is sharp at every size. The two newest
(`dnd-ask`, `all-resize`) are missing in KDE's own set too. With a small test theme in the base's KWin, a shape that is missing made the pointer vanish at that place. A set of our own would have to have all of them for no gain that we could name.

## Not shown

- A graphics card, a real PC, and how even the motion is there.
- A match on an anti-cheat's server with the frame loaded. Nothing of it is in a game, and no anti-cheat's published rule names a window's frame; that is reasoning and not a test.
- Programs that draw their own frame keep it: Steam, most launchers, browsers with their own title bar.
