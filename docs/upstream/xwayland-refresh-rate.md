# Xwayland: very fast, large monitors look like 2 Hz to X11 programs and games

**Status: a tested patch, not sent.** No rule on AI was found in xserver's own documents, and its history has commits that
name an AI's help with `Assisted-by:` ([the rules](README.md#what-each-project-says-about-ai)). The patch has no
`Signed-off-by`: only the sender may add it.

## The fault, in short

X11 programs under Wayland, among them Steam and every game that runs under Proton, ask Xwayland which modes the monitor has.
Xwayland makes the timings of these modes up, and each program works the refresh rate out from them: pixel clock divided by
the size of a frame. The field for the pixel clock has 32 bits and counts in Hz, so it ends at 4295 MHz. The made-up timings of
large, fast monitors need more. On x86-64 the field then holds what is
left after the overflow, and the refresh rate is nonsense. (Other processors may treat the overflow differently; C does not define it.)

| Monitor | X11 programs see |
|---|---|
| 5120x2160 at 240 Hz | 2 Hz |
| 5120x1440 at 360 Hz | 31 Hz |
| 7680x4320 at 120 Hz | 35 Hz |
| 3840x2160 at 360 Hz | 68 Hz |
| 7680x2160 at 240 Hz | 82 Hz |
| 3840x2160 at 480 Hz | 212 Hz |
| 3840x2160 at 240 Hz, 5120x1440 at 240 Hz, 2560x1440 at 540 Hz, 7680x4320 at 60 Hz | the right one |

Wine passes the wrong number on: a Windows program that asks for the monitor's refresh rate is told 2 Hz (tested). A game that
limits its frame rate to the monitor's could then run at 2 frames per second; that is an inference, no game was run.

It is reported as [xserver #1936](https://gitlab.freedesktop.org/xorg/xserver/-/issues/1936) (2026-10-28, open): Steam's client
and Chrome become sluggish at 5120x2160 and 240 Hz. No merge request for it was found on 2026-12-22. A draft of 2022
([MR 950](https://gitlab.freedesktop.org/xorg/xserver/-/merge_requests/950), reduced blanking, version 2) would help some of
these monitors.

**Who is affected:** every desktop with Xwayland, whatever the graphics card. TGOS's base has Xwayland 26.0.99.903 and
TGOS from version 0.9 on 24.1.15 ([D-585](../decisions.md#d-585)); the code for this is the same as in the version that was tested (KI-221). The way out until it is fixed is a lower refresh
rate, for example 200 Hz at 5120x2160 or 280 Hz at 3840x2160 (calculated, **[UNTESTED]**).

**A second way to it, with ordinary monitors** (E-1120, 2026-12-29, made-up screens): when screens have different scales, KWin multiplies the size of each one by the largest scale before it tells Xwayland. A 3440x1440 monitor at
240 Hz and 100 % beside one at 150 % becomes 5160x2160, and its refresh rate 3.96 Hz; a 3840x2160 monitor at 120 Hz beside one at 200 % becomes 7680x4320 with 34.68 Hz, with 24.1.15 and with 26.0.99.903 ([the lists](../../evidence/fixes/xwayland/screens.txt)). The same scale for both monitors avoids it.

## The patch

[0001-xwayland-Keep-…](patches/bugs-2026-12-22/0001-xwayland-Keep-the-refresh-rate-of-modes-with-a-high-.patch), against main at
`27f5de44c`; it applies to 24.1.15, 26.0.99.903 and 26.1.0 (released on 2026-12-16) too, whose files are the same. Nothing is driven with these timings, programs only compute the
refresh rate from them. So where the clock does not fit, the patch leaves out the blanking (the pause between lines and
frames). That gives the lowest clock that is possible, and the exact refresh rate. Modes whose clock fits stay as they are.

Reduced blanking for all modes was not chosen: it is still too much for 3840x2160 at 480 Hz, 7680x2160 at 240 Hz, 7680x4320 at
120 Hz and 2560x1440 at 1000 Hz, and it would change the timings that programs see on every monitor.

## What was tested, and what was not

Level: UNIT (weston without a screen, in a cloud container). Record:
[evidence](../../evidence/upstream-bugs-2026-12-22/README.md#xwayland) (E-400). Twelve made-up monitors: with the patch all have
the right refresh rate except 7680x4320 at 240 Hz, which shows 129 Hz, the most that the field can hold. The modes that were
right before are the same in every number.

An independent reviewer found that the first version of the patch gave programs that use the old RandR 1.1 requests 0 Hz at
7680x4320 above 128.9 Hz: the server adds half a frame to round, and that overflowed again. The patch now leaves room for it, and
the case is tested. The reviewer also ran 56,028 modes through the first version, and tried XF86VidMode and a rotated monitor
([report](../../evidence/upstream-bugs-2026-12-22/review-REPORT.md)).

Not shown: a real monitor of this kind, Steam, Chrome or a game; and whether some program is troubled by a mode without
blanking. None was found by reading, but only `xrandr`'s way of computing and Wine's were tried.

## Before sending it

1. A merge request at [xorg/xserver](https://gitlab.freedesktop.org/xorg/xserver) that refers to #1936. It needs an account
   there. Replace the draft author line and add your `Signed-off-by`.
2. Two questions to expect. Why not reduced blanking? The answer is above and in the commit message. And what about
   `xwayland-drm-lease.c`, which has the same 32-bit multiplication? Those are the real timings of a leased display, such as a VR
   headset, so blanking must not be left out there. The patch does not touch them.
3. The patch is under xserver's license (MIT), not under this repository's Apache-2.0.
