# KI-82: a second case, on 0.1.8 (2026-12-21)

**Level: PHYSICAL, read from the development PC's journal by another part of the project on 2026-12-22.** This page is
written from its summary. The log lines themselves are not kept here, and whoever wrote this page has not seen them.

TGOS 0.1.8, kernel 7.3.6-ogc4.1, the same Radeon RX 9070 XT, a game under Proton (not Fortnite). From 03:25:09 to 03:25:35
UTC on 2026-12-21:

| Message | Times |
|---|---|
| amdgpu: `pin failed` | 7 |
| amdgpu: `Failed to pin framebuffer: -ENOMEM` | 7 |
| KWin: `Atomic commit failed: Cannot allocate memory` | 6 |
| KWin: `Atomic commit failed: Invalid argument` | 11 |

The picture stood still for 26 seconds. Nothing crashed, and after a restart of the game it ran normally.

**What it shows:** the kernel's refusal to pin the screen's picture is not a single event, and it also happens on 0.1.8. In
the first case ([record](ki-82-screen-failure-2026-12-14.md)) the kernel refused drawing commands too, and that is what made
Mesa end Xwayland. The summary of this case names no refused command, and nothing ended.

**What it does not show:** how full the card's memory was (nothing logs it), and why the kernel could not make room.
[drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239) has such measurements from another RX 9070 XT: there
the card was full.
