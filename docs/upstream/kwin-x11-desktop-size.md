# KWin: X11 games get a wrong screen size at many scale settings (KI-190)

**Status: a tested code change and notes for the owner. Nothing has been filed.** KWin's own rules for AI tools
(`AGENTS.md` in its repository) forbid an AI to submit anything, and to write commit messages, merge requests, analyses for
bug reports or answers in a review ([the rules](README.md#what-each-project-says-about-ai)). So this page is a record for
TGOS, **not text for KDE**.

## The fault, in short

With a monitor scaled to, for example, 220 % at 3840x2160 or 150 % at 2560x1440, KWin makes a fullscreen window of a
Wine or Proton game one pixel smaller or larger than the monitor. Wine then finds that the window does not cover the
monitor and leaves fullscreen, and the game can jump in and out of fullscreen many times a second. A user reported it
as [KDE bug 530267](https://bugs.kde.org/show_bug.cgi?id=530267) on 2026-12-13 (KWin 6.8.4, status CONFIRMED).
No change that fixes it was found on 2026-12-21.

Two causes, found in KWin's source and seen in a test:

1. **Rounding.** KWin keeps each monitor's size in "logical" pixels, 3840 / 2.2 = 1745.45, and for X11 it rounds that to
   1745 and multiplies it again: 3839. `X11Window::fullscreenMonitorsArea()` does this for windows that name their
   monitors (`_NET_WM_FULLSCREEN_MONITORS`, which Wine sets). The size of the desktop and the work area that KWin tells X11
   programs are rounded the same way. Xwayland itself announces the right 3840x2160.
2. **The old scale.** After a change of the scale in the settings, KWin computes the size of the X11 desktop and the work
   area before it switches Xwayland to the new scale. From 220 % to 185 %, for example, X11 programs are told of a desktop
   of 4567x2570 on a 3840x2160 monitor. After the start of a session, the work area is not announced at all until
   something changes. This part does not seem to be reported.

How often the rounding goes wrong, by calculation over 40 scales from 105 % to 300 %
([rounding.py](../../evidence/upstream-bugs-2026-12-21/kwin/rounding.py)): 22 of 40 at 3840x2160 (not at 125, 150, 175 and
200 %), 26 of 40 at 2560x1440 (150 % is one of them), 21 of 40 at 1920x1080 (125 and 150 % are right).

## The change

[kwin-x11-desktop-size.diff](patches/bugs-2026-12-21/kwin-x11-desktop-size.diff), against KWin's `master` at `4b22a06`; it
applies to 6.8.4 too. The size that X11 programs are told is now put together from the monitors as Xwayland announces
them, each rounded on its own. One function, `Workspace::updateX11DesktopArea()`, announces the desktop's size and the
work area. It runs at the start, after a change of the scale, and after a change of the monitors. A new test in KWin's own
test suite, `testDesktopAreaFractionalScale`, checks four scales on one monitor and two monitors with different scales.

## What was tested, and what was not

Level: UNIT. KWin ran without a monitor (on its virtual output) in a Fedora 45 tree, in a cloud container, with software
rendering. Record: [evidence](../../evidence/upstream-bugs-2026-12-21/README.md#kwin) (E-331).

| Monitor and scale | Fedora's KWin 6.8.4: game window | with the change |
|---|---|---|
| 3840x2160, 220 % | 3839x2160 | 3840x2160 |
| 3840x2160, 185 % | 3841x2161 | 3840x2160 |
| 3840x2160, 180 % | 3839x2160 | 3840x2160 |
| 3840x2160, 155 % | 3839x2161 | 3840x2160 |
| 3840x2160, 200 % | 3840x2160 | 3840x2160 |
| 2560x1440, 150 % | 2561x1440 | 2560x1440 |

- The desktop's size and the work area were wrong after every change of the scale without the change, and right with it.
- KWin's `testX11Window` has 188 passes and 12 failures without the change, 198 and 2 with it. The ten that differ are the
  new test. The other two (`testRandrEmulation`) and five in `testOutputChanges` fail in this set-up with and without the
  change: they wait for frames that the software renderer here does not deliver in time (the reason is a guess).
- An independent reviewer found that the first version of the change was one pixel off with two monitors of different
  scale, where KWin was right before. The change above fixes that, and the new test has that case.

Not shown:

- **No game, Wine or Proton ran.** The test program sets the same X11 properties as Wine. That the jumping stops is
  inferred from the bug report's explanation.
- The change was built and tested on 6.8.4 only. On `master` it applies, but `master` was not built here: it needs newer
  KDE libraries.
- No real monitor, no NVIDIA card.
- The change sends X11 programs a few more property updates than before when the monitors change (the reviewer counted 6
  instead of 2 for one change of the scale).

## Until it is fixed

In System Settings, Display Configuration, either of these avoids the wrong size (seen in the same test, not on a PC):

- choose a scale that fits the monitor (125, 150, 175 or 200 % at 3840x2160; 125, 175 or 200 % at 2560x1440), or
- set "Legacy applications (X11)" to "Scaled by the system". Games are then drawn at the smaller logical size and look
  less sharp.

## If the owner wants to send it

Test it on a PC with such a scale first. Then open a merge request at KDE under your own name, with your own description
of the bug and the change, and answer the reviewers yourself. KWin is under GPL-2.0-or-later, and so is this change.
