# KWin: X11 games get a wrong screen size and refresh rate beside a screen with a larger scale (KI-736)

**Status: notes, not filed; no text to paste.** KWin's own rules for AI tools (`AGENTS.md` in its repository) forbid an AI to submit anything, and to write analyses for bug reports ([the rules](README.md#what-each-project-says-about-ai)).
So this page is a record for TGOS, and whoever writes to KDE does so in their own words.

TGOS record: [KI-736](../known-issues.md), KI-221, E-1120, [every list of resolutions](../../evidence/fixes/xwayland/screens.txt).

## What is reported already

[KDE bug 502390](https://bugs.kde.org/show_bug.cgi?id=502390) (2025-04-04, Plasma 6.3.4; read on 2026-12-29) has the size: a 1920x1080 monitor beside a scaled laptop screen is told as 3840x2160, and games draw four times the points. A developer of KWin
closed it as "resolved later" on 2025-11-06: this is how scaling works with Xwayland, and nothing is right for all X11 programs. For full-screen games he named two changes that together "should do the right thing out of the box": KWin's side of the emulation of resolutions
([bug 501505](https://bugs.kde.org/show_bug.cgi?id=501505)) and [xserver !2095](https://gitlab.freedesktop.org/xorg/xserver/-/merge_requests/2095). One comment there (2025-06-19) mentions a wrong refresh rate, without numbers.

So a new report would be a duplicate. What follows is new to it, and fits in a comment.

## What we saw

KWin 6.8.4 with made-up screens, and what `xrandr` says under Xwayland (2026-12-29; no monitor, no graphics card, no game):

| The screen | Beside it | Told to X11 programs |
|---|---|---|
| 2560x1440, 144 Hz, 100 % | 3840x2160, 150 % | 3840x2160, 143.90 Hz |
| 3440x1440, 60 Hz, 100 % | 3840x2160, 150 % | 5160x2160, 59.92 Hz |
| 3440x1440, 240 Hz, 100 % | 3840x2160, 150 % | 5160x2160, **3.96 Hz** |
| 3840x2160, 120 Hz, 100 % | 3840x2160, 200 % | 7680x4320, **34.68 Hz** |
| 2880x1800, 150 % | 3840x2160, 200 % | 3840x2400 |

1. **The change of !2095 is in Xwayland 26, and it is not enough for Proton.** With 26.0.99.903 the screen's own resolution comes first in the list and is marked as preferred, but the current one is still the larger one. By their source Proton 9 to 11 take the current size as the desktop's and drop
   everything in the list that is larger, so a game starts at the larger size there too. Read, not tried with a game.
2. **The refresh rate.** The larger size is so many points a second that Xwayland's sum overflows. It happens with ordinary monitors then, not only with the very fast ones of [xserver #1936](https://gitlab.freedesktop.org/xorg/xserver/-/issues/1936). Proton drops rates of 60 Hz and
   less from its list by its source, and offers 60 Hz. The repair of that part is Xwayland's: [xwayland-refresh-rate.md](xwayland-refresh-rate.md).

Where it comes from, in KWin 6.8.4: `Workspace::updateXwaylandScale()` (`src/workspace.cpp`) takes the largest scale of all screens, and `XdgOutputV1Interface` (`src/wayland/xdgoutput_v1.cpp`) multiplies the logical size of every screen by it. It cannot be otherwise as long as all X11 programs share one
server and one scale: with the smallest scale, Steam and every other X11 program would be blurry on the scaled screen.

## What a player can do, and what TGOS could

- The same scale on all screens, or the game in gamescope, which gives it a server of its own.
- The screen's own resolution in the game's settings, where the list has it: 1920x1080, 1920x1200, 2560x1440, 2560x1600 and 3840x2160, not 3440x1440 with Xwayland 24.1.
- **A safe help from TGOS:** a notice when a second screen gets another scale, which says what it costs and leads to the display settings. It changes nothing by itself. Not built, and not part of the exchange of Xwayland ([D-585](../decisions.md#d-585)).
- **Not safe as a default:** KDE's setting "Legacy applications (X11): Scaled by the system" (`XwaylandClientsScale=false`). It makes Steam and all other X11 programs blurry on a scaled screen, also for people with one screen.
