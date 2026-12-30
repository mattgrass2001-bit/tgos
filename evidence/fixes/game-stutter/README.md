# Games that stutter on the desktop with HDR on (E-1086 to E-1089, E-1184)

Games were reported to stutter on a real PC with a Radeon RX 9070 XT, a 4K monitor with 240 Hz and HDR on ([KI-695](../../../docs/known-issues.md)). In short:

- With HDR on, KWin has to draw every picture of a game again, on the card that the game uses (below, E-1086).
- One recording with HDR on and one with HDR off show pictures that stay too long: about 10 a second against 0.3 (E-1087, PHYSICAL).
- They come in turn early and late, because Steam's window behind the game draws as often as the game does (E-1087).
- TGOS minimizes Steam's window while a game covers it ([D-545](../../../docs/decisions.md#d-545), E-1088). In the first real game Steam was hidden whenever the game was in front, and the game was reported as
  "mostly smooth" with two stutters (E-1089). **What the script does to the stutter on a real card was not measured.**
- In Forza Horizon 6 with ray tracing 22 pictures came late in the 7 seconds in which KWin drew them again, and none in the 38 seconds after it stopped (E-1184, PHYSICAL). Steam's window was not the reason there.

## Two recordings, HDR on and HDR off (E-1087)

PHYSICAL, 2026-12-28, one PC, one game (War Thunder's Linux version, an X11 program), 200 seconds each, 0.9 `dev-g598eb3a`, KWin 6.8.4, Linux 7.3.9-ogc1.1, 4K at 240 Hz, adaptive sync "Never", no frame limit, Steam's library
open behind the game. Recorded with `bench/screenpace.py watch`; no event was lost. HDR off means wide color off too. The numbers were worked out a second time by a separate program and hold.

| | HDR on, in the battle (150 s) | HDR off (200 s) |
|---|---|---|
| Pictures of the game that stay 16.7 ms or longer | **10.4 a second** (10.2 to 10.8, by how a flip is given to a picture) | **0.3 a second** |
| Pictures the game finished | 102.9 a second | 108.0 a second |
| The game's own steps of 15 ms or longer | 7 in 150 s | 5 in 150 s |
| Work of the card for one picture of the game (median) | 8.9 ms | 8.7 ms |
| From finished to visible (median) | 12.9 ms | 6.3 ms |
| Finished and never shown | 3.2 percent | about 0 |
| Steam's window: drawings, and its share of the card | 101 a second, 3.2 percent | 108 a second, 3.4 percent |

So the game itself runs as evenly in both, and what makes the difference is the way to the screen. KWin's own drawing takes only 0.2 ms, but it waits behind the game for 6.7 ms (median).

**Where the long ones come from.** A picture gets to the screen in one of two ways: in about 6.7 ms (19 percent) or in about 13.3 ms (81 percent). 97 of 100 long ones come where a slow picture follows a fast one. It is fast when KWin's
drawing gets onto the card before the game's next piece of work. That happens almost only when an extra drawing of KWin's, or Steam's own, stands in the queue at that moment. KWin draws 166 times a second for 103 pictures, and
the extra ones come with Steam's window: it draws again for each picture of the game although nothing of it can be seen, KWin takes that for news and draws the screen again.

**Not shown:** one run of each kind; that the game was 5 percent slower with HDR on can be chance. No event says which picture a drawing of KWin shows; that is worked out from the times. HDR and KWin's drawing were not told apart: for 1.8
seconds KWin drew in the run with HDR off too, and there the times were the same as with HDR on. The recordings name other programs of that PC, so they are not here. `bench/screenpace.py`'s own line `stops` counts everything that
changes the screen, not the game's pictures alone, and was no use here.

## Which repair helps, in a model (E-1088)

[`hitch-model.py`](hitch-model.py) follows KWin's rules for when it draws and when a picture goes to the screen, and the kernel's queue for the card. It is fed with what each picture of the recording cost ([`timings.json.gz`](timings.json.gz)).
**It is a model: no line of it was seen on a card.** With Steam's window drawing it gives 13.6 long pictures a second where 10.4 were recorded, and in the game's menu, at 187 pictures a second, almost none, as recorded.

| What is changed | Long pictures a second in the battle | What it costs, in the model |
|---|---|---|
| nothing | 13.6 | |
| **Steam's window is hidden** | **0.7** | nothing; the game gets 4 to 7 percent more pictures. In all 12 pairs of frame rate and screen, late pictures are as rare as before or rarer |
| KWin prepares one picture at a time (`KWIN_DRM_DISABLE_TRIPLE_BUFFERING=1`) | 0.2 | above 150 pictures a second up to 30 percent are never shown |
| Covered windows no longer wake KWin, but go on drawing (a change of KWin's source) | 34.9 | worse than now |
| KWin plans three refreshes ahead (a change of KWin's source) | 3.2 | |
| The card takes one job at a time (a change of the kernel) | 0.2 | the game gets 1 percent fewer pictures |
| A frame limit of 80, below what the card can do | 0.4 | the frame rate |

All of it, with other frame rates and screens: [`hitch-model.txt`](hitch-model.txt).

## The KWin script (E-1088)

`org.tgos.steamrests` (`image/files/usr/share/kwin/scripts/`) minimizes Steam's windows when the window with the focus has covered them completely for a second, and brings them back at their old place as soon as that ends.

UNIT: KWin 6.8.4 of `dev-g598eb3a` without a screen, drawing with the processor, with stand-in windows that only call themselves Steam and a game ([`try-steam-rests.py`](try-steam-rests.py)). All 28 steps go as
designed: a full-screen game, one without a frame, Alt+Tab, Steam opened during the game, a Steam window that somebody minimized before the game, console mode, Big Picture, two screens, two desktops, dialogs of Steam's. The same steps
[without the script](try-steam-rests-without.txt) end with the same order of windows and the same focus as [with it](try-steam-rests-with.txt); only Steam's being minimized differs.
The first version did not: a second review found that Steam took the focus after a game although somebody had gone on in another window, that a game's next window opened behind Steam, that the desktop could change, and that a dialog on a second
screen and a Steam window kept above the game were minimized although they could be seen. The steps for these cases came with the repair: Steam comes back before KWin looks for the next window, and KWin chooses. **Behind a game that stands still KWin drew 60 times a second for the covered window without the script, and not once with it.**

**Not shown:** that Steam stops drawing when it is minimized. It is read in reports to Valve, not measured here. In [one of them](https://github.com/ValveSoftware/steam-for-linux/issues/13924) (open, KDE, a scale of 125 percent) Steam comes back with a wrong zoom after about 30
minutes minimized; to restore the window's size and maximize it again repairs it there. How much of the stutter goes away on a real card was not measured.

## The first game with the script (E-1089)

2026-12-29, the PC and the game of E-1087, 0.9 `dev-g9a53e15` with the script on, about 8 minutes. Nothing was recorded, so there are no numbers about the pictures.

- **Reported, not recorded:** "There were 2 stutters, but mostly smooth." Their cause is not known, and neither is when they came.
- **PHYSICAL, from Steam's own log ([`steam-hidden.txt`](steam-hidden.txt)):** Steam's window was hidden from 12 seconds after the game's start until the game was left for good, except for two times of 12 and 8 seconds, as when
  somebody switches to another window. In the game of E-1087, without the script, it was not hidden once. So the script does with the real Steam and a real game what it did with the stand-in windows.
- HDR and wide color were on right after the game. No log says so for the time of the game.

**Looked for in the logs of these minutes as a cause of the two stutters, and not found:** the graphics driver stored no new shader (its cache for the game had last changed 12 minutes before the start); Steam downloaded and updated nothing; no error of the
card and no crash; `kernel.split_lock_mitigate` is 0, so the kernel did not hold the game up for its two split locks. TGOS's check for disk errors ran once and used 33 ms of the processor. Two things go on all the time, also without a game: the Intel
graphics of the PC wakes about every 23 seconds, and NetworkManager's dispatcher runs about once a minute. Nothing ties them to the stutters.

**Not shown:** a gain. This is one short game, judged by feel, without the same game beside it on the same build with the script off. The measurement that is still open: `bench/screenpace.py watch` with HDR on, the same place of one game, once with the script and once without.

## Forza Horizon 6 with ray tracing: late pictures only while KWin draws (E-1184)

PHYSICAL, 2026-12-29, one PC, 0.9 `dev-g00708f6` with the script of E-1088 on, KWin 6.8.4, Linux 7.3.9-ogc1.1, Mesa 26.3.2, Radeon RX 9070 XT, 4K at 240 Hz, adaptive sync "Never". The game's own benchmark at 3840 x 2160 without
upscaling, preset Extreme with ray tracing, 33 pictures a second. The kernel parameter `amdgpu.vm_update_mode=3` was set for another fault ([KI-775](../../../docs/known-issues.md)). Recorded with `bench/screenpace.py watch`; no event was
lost. The recordings stay on that PC, because they name the programs that ran. [`late-pictures.py`](late-pictures.py) made [`late-pictures.txt`](late-pictures.txt) from them. "Late" is a picture that stays on the screen for more than 1.5
times the median.

| | HDR on, first run | HDR on, second run | HDR off, first 7 seconds | HDR off, the 38 seconds after them |
|---|---|---|---|---|
| Does KWin draw the picture again? | yes | yes | yes | **no** |
| Pictures on the screen | 1,447 in 45 s | 983 in 32 s | 239 | 1,273 |
| Late ones | 106 | 47 | 22 | **0** |

- **The game is even in all of them.** It finished 1, 2 and 1 pictures later than 1.5 times its median in the three recordings. While a late picture stood on the screen, the game always finished two.
- **KWin's drawing waits behind the game.** From asked for to done it takes 26 to 30 ms (median), because one piece of the game's work with ray tracing takes about that long. So at 33 pictures a second it can miss a whole picture.
- **The last two columns are one recording.** KWin stopped drawing after 7 seconds, and from then on no picture was late. We do not know what made it stop.
- **The script of E-1088 is not enough here.** Steam's window drew nothing in these recordings, and the pictures were late all the same.
- **Wide color alone does not make KWin draw.** HDR was switched off in the monitor's own menu, as far as the log shows. The driver still sent the color space BT.2020 to the screen while KWin did not draw.
- **Drawing again does not always make a picture late.** In the last 17 seconds of the second run KWin drew all the time and none was late.

The stutter was reported as the same in both runs with HDR on, and as gone with HDR off. Two things were seen on the way and not explained. The process of KWin woke up about 18,000 times a second while it drew, and about 200 times when it
did not. And when the monitor went away for a second, as HDR was switched off in it, the running game hung (reported) and had to be ended.

## What KWin can do with a game's picture while HDR is on (E-1086)

Can KWin hand a game's picture to the screen as it is while HDR is on, or does it have to draw every picture again?

**Answer: with an AMD card and TGOS's present kernel it has to draw every one.** Cards of other makers were not looked at.

| What | Where it was seen | Level |
|---|---|---|
| With HDR on, a game's colors have to be changed for the screen. KWin 6.8.4 leaves that to the card only when the card's plane offers the kernel's color pipeline (`COLOR_PIPELINE`), and draws the picture itself otherwise | `EglGbmLayer::earlyScanoutChecks()` in KWin's `drm_egl_layer.cpp` | read |
| The kernel of Bazzite is built with `CONFIG_DRM_AMD_COLOR_STEAMDECK=y`. Then `amdgpu` gives its planes AMD's private properties (`AMD_PLANE_...`), which Valve's gamescope uses, **instead of** the color pipeline | `amdgpu_dm_plane_init()` in `amdgpu_dm_plane.c` of the kernel's source, tag `v7.3.9-ogc1` | read |
| The running kernel refuses the color pipeline, and the planes have the private properties only | [`color-hardware.txt`](color-hardware.txt), made with [`planes.py`](planes.py) | PHYSICAL, one PC |

So KWin's variable `KWIN_DRM_USE_COLOR_PIPELINE=1`, which people with other distributions use against lost speed, can change nothing on TGOS with an AMD card and this kernel.

With `KWIN_DRM_USE_COLOR_PIPELINE=1` and a kernel that has the pipeline, near-black turns black and dark gradients get bands ([KDE bug 525839](https://bugs.kde.org/show_bug.cgi?id=525839), open). So this is no way out for now.
