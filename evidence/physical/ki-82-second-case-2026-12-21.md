# KI-82: a second case, on 0.1.8 (2026-12-21)

**Level: PHYSICAL, read from the development PC's journal on 2026-12-22**, first as a summary (E-333), then line by line (E-440).

TGOS 0.1.8, kernel 7.3.6-ogc4.1, the same Radeon RX 9070 XT, a game under Proton (not Fortnite). From 03:25:09 to 03:25:35
UTC on 2026-12-21:

| Message | Times |
|---|---|
| amdgpu: `pin failed` | 7 |
| amdgpu: `Failed to pin framebuffer: -ENOMEM` | 7 |
| KWin: `Atomic commit failed: Cannot allocate memory` | 6 |
| KWin: `Atomic commit failed: Invalid argument` | 11 |

The picture stood still for 26 seconds. Nothing crashed, and after a restart of the game it ran normally.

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

**What it shows:** the kernel's refusal to pin the screen's picture is not a single event, and it also happens on 0.1.8. In
the first case ([record](ki-82-screen-failure-2026-12-14.md)) the kernel refused drawing commands too, and that is what made
Mesa end Xwayland. This case has no refused command, and nothing ended.

**What it does not show:** how full the card's memory was (nothing logs it), and why the kernel could not make room.
[drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239) has such measurements from another RX 9070 XT: there
the card was full.
