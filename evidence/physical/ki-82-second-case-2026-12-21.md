# KI-82: a second case, on 0.1.8 (2026-12-21)

**Level: PHYSICAL, read from the development PC's journal on 2026-12-22**, first as a summary (E-333), then line by line (E-440).

**Read again later on 2026-12-22 (E-447), together with the game's own log.** The sentences that this changed are still here, each with a dated correction. What was read, and what it does
and does not show: [readings](ki-82-readings-2026-12-22.md#1-the-second-case-2026-12-21-032509-to-032535).

TGOS 0.1.8, kernel 7.3.6-ogc4.1, the same Radeon RX 9070 XT, a game under Proton (not Fortnite). From 03:25:09 to 03:25:35
UTC on 2026-12-21:

| Message | Times |
|---|---|
| amdgpu: `pin failed` | 7 |
| amdgpu: `Failed to pin framebuffer: -ENOMEM` | 7 |
| KWin: `Atomic commit failed: Cannot allocate memory` | 6 |
| KWin: `Atomic commit failed: Invalid argument` | 11 |

*As first written:* "The picture stood still for 26 seconds. Nothing crashed, and after a restart of the game it ran normally."

*Corrected on 2026-12-22 (E-447):* the logs do not show a picture that stood still for 26 seconds. They show 17 failed commits, a lower bound, over 25.2 seconds.
The game rendered slowly in that time, about one picture per second or a little more, went on presenting and took a click. What the screen showed is not known: nothing measured it.

The lines (UTC). Each `pin failed` was followed within a millisecond by `[drm:amdgpu_dm_plane_helper_prepare_fb [amdgpu]] *ERROR* Failed to pin framebuffer: -ENOMEM`,
left out here:

```
03:25:09.990903 kwin_wayland: Atomic commit failed: Invalid argument
03:25:10.686060 kwin_wayland: Atomic commit failed: Invalid argument
03:25:11.369462 kwin_wayland: Atomic commit failed: Invalid argument
03:25:12.040344 kwin_wayland: Atomic commit failed: Invalid argument
03:25:14.881128 kwin_wayland: Atomic commit failed: Invalid argument
03:25:17.057058 kwin_wayland: Atomic commit failed: Invalid argument
03:25:18.471361 kernel: amdgpu 0000:03:00.0: 00000000d367e6b2 pin failed
03:25:18.471395 kwin_wayland: Atomic commit failed: Cannot allocate memory
03:25:19.569920 kwin_wayland: Atomic commit failed: Invalid argument
03:25:22.411083 kwin_wayland: Atomic commit failed: Invalid argument
03:25:22.935311 kernel: amdgpu 0000:03:00.0: 00000000d367e6b2 pin failed
03:25:22.935459 kwin_wayland: Atomic commit failed: Cannot allocate memory
03:25:33.921040 kwin_wayland: Atomic commit failed: Invalid argument
03:25:34.084010 kernel: amdgpu 0000:03:00.0: 00000000d367e6b2 pin failed
03:25:34.084059 kwin_wayland: Atomic commit failed: Cannot allocate memory
03:25:34.605128 kernel: amdgpu 0000:03:00.0: 00000000a6b4fcab pin failed
03:25:34.605169 kwin_wayland: Atomic commit failed: Cannot allocate memory
03:25:34.615936 kwin_wayland: Atomic commit failed: Invalid argument
03:25:34.848997 kernel: amdgpu 0000:03:00.0: 00000000a6b4fcab pin failed
03:25:34.855852 kwin_wayland: Atomic commit failed: Cannot allocate memory
03:25:34.856088 kernel: amdgpu 0000:03:00.0: 00000000d367e6b2 pin failed
03:25:35.195001 kwin_wayland: Atomic commit failed: Invalid argument
03:25:35.217065 kernel: amdgpu 0000:03:00.0: 00000000fc83ec6f pin failed
03:25:35.217096 kwin_wayland: Atomic commit failed: Cannot allocate memory
```

The first six refusals of KWin's pictures say "Invalid argument"; the first came more than eight seconds before the first failed pin. No kernel line goes
with them, and **their cause is not known**. In 19 starts they occur only here. The refusals are up to 11 seconds apart, on a 240 Hz screen: probably KWin
itself was slow too, and did not only have its pictures refused (an inference). A commit that succeeds is not logged, so single pictures may have appeared in between.

*Added on 2026-12-22 (E-447):* a cause was found by reading (THEORETICAL). amdgpu refuses a tearing picture that lies in the PC's memory with "Invalid argument" and without a kernel line,
before it tries to bring the picture back ([KI-247](../../docs/known-issues.md)). The game did ask for tearing. That this is what happened here is not shown: neither the kind of flip nor the place of the picture was logged.
A single "Invalid argument" came later, on 2026-12-22 at 04:08:45, so they no longer occur only here ([reading](ki-82-readings-2026-12-22.md#2-a-single-refusal-2026-12-22-040845)).
The game was slow itself, which explains a part of the distances without a slow KWin.

*Added later on 2026-12-22 (E-446):* a test on this PC with tearing on got the same message once, and in all three checks that the driver refused there the new picture lay in the PC's memory (PHYSICAL,
[record](../fixes/vram-full/tearing/pc-run-2026-12-22/README.md)). That makes this cause more likely here. It does not show it: the test had one such line and this case has 11.
The raw traces of the test, read on the PC ([readings](../fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md); they are not published), have no tearing flip that passed the driver's check with its picture off the card. They say nothing about this case.

**What it shows:** the kernel's refusal to pin the screen's picture is not a single event, and it also happens on 0.1.8. In
the first case ([record](ki-82-screen-failure-2026-12-14.md)) the kernel refused drawing commands too, and that is what made
Mesa end Xwayland. This case has no refused command, and nothing ended.

**What it does not show:** how full the card's memory was (nothing logs it), and why the kernel could not make room.
*Corrected on 2026-12-22 (E-447):* a mod of the game did log it: 19,289 MB in use at 03:25:47, on a card with 16,304 MB.
[drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239) has such measurements from another RX 9070 XT: there
the card was full.
