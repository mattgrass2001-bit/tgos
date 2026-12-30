# KWin with the color repair

KWin draws the desktop. While HDR is on, KWin 6.8.4 draws every picture of a full-screen game once more to convert its colors, and on a card that the game keeps busy this short drawing waits, up to 30 ms: games stutter
([KI-695](../../docs/known-issues.md)). The display hardware of a Radeon card can do the conversion itself, and then KWin hands the game's picture straight to the screen. The same holds for any other window that fills the screen, such as a browser or a video player. This folder makes KWin 6.8.4 do that, with a series of
patches ([D-620](../../docs/decisions.md)). It needs a kernel whose Radeon planes have the kernel's color pipeline, as 7.3.9-ogc2.1 has; with another kernel, KWin draws as before.

KWin 6.8.4 has the code for it, but switched off, because colors were wrong with it ([KDE bug 525839](https://bugs.kde.org/show_bug.cgi?id=525839), [521803](https://bugs.kde.org/show_bug.cgi?id=521803)). The patches use the
hardware only where it can do the whole conversion exactly enough. Everything else is drawn by KWin, as before, with right colors.

**Level: UNIT, with one start of the patched KWin without a screen in the unpacked base** (E-1180). GitHub's image build of both editions opens, moves and closes windows with the image's own KWin, on a computer without a graphics card
([run 52668310352](https://github.com/mattgrass2001-bit/tgos/actions/runs/52668310352), the check of [D-505](../../docs/decisions.md#d-505)). Colors, smoothness, the pointer and tearing on a real card: not shown ([KI-777](../../docs/known-issues.md)).

| Part | What it does |
|---|---|
| `patches/` | the changes, applied in the order of their names to KDE's `kwin-6.8.4.tar.xz` |
| `library/` | the part that is compiled in the first stage of the image build, like [the compiled parts of the look](../look/README.md#the-compiled-parts): `sources.txt` and `packages.txt` with a checksum for each file, `build.sh`, `makes.txt`, and `needed.sh`, which asks first whether the base still needs it |
| `base.sh` | which KWin all this was made for (6.8.4-3 of Fedora 45), and how a KWin with the repair is known |
| `install.sh` | puts the library into the image and checks it there |

## The patches

| File | Where it comes from | When it can go |
|---|---|---|
| `0001-scene-surfaceitem_wayland-ignore-screencast-views-fo.patch` | KWin `610e4f3b0fa4c97838f28c981321e8ec2068aef2`. Fedora's own package has it, and it is the only patch there | when Fedora's package no longer has it |
| `0002-compositor-only-move-the-encode-to-post-blending-if-.patch` | KWin `9646884916092ca11224471465169ba3f9a5de1e`, [merge request 10567](https://invent.kde.org/plasma/kwin/-/merge_requests/10567), open and planned for 6.9. Fitted to 6.8.4, and without its new virtual function (below) | when the base's KWin has that commit |
| `0003-backends-drm-fix-DrmNamed1DLut-outputScaling-operati.patch` | KWin `e8415dc5a2ce8ea0fb517eb318d4c0ffc54f9fe3`, [merge request 9477](https://invent.kde.org/plasma/kwin/-/merge_requests/9477), approved and open, because with Night Light on, games with HDR of their own show white very dark in one report | when the base's KWin has merge request 9477 |
| `0004-backends-drm-fix-DrmMultiplier-output-scaling-operat.patch` | KWin `ff242874d7d82b5cf28db9610e3195f39439adf1`, the same merge request | the same |
| `0005-backends-drm-use-multipliers-for-normalizing.patch` | KWin `7d1a6feb9f6fda7a6db6ff9c8957e198621b6dbf`, the same merge request | the same |
| `0006-backends-drm-don-t-use-tables-that-can-t-represent-t.patch` | ours: a table in the hardware is too coarse for dark shades, so only the hardware's fixed curves count | when KWin itself no longer uses tables that cannot hold the curve ([bug 521803](https://bugs.kde.org/show_bug.cgi?id=521803)), or a measurement on a card shows that its 3D table is good enough |
| `0007-backends-drm-don-t-move-the-encoding-to-GAMMA_LUT-by.patch` | ours: no half conversion in the table behind the planes, which is what bug 525839 shows. `KWIN_DRM_POST_BLEND_OFFLOAD=1` brings it back for tests | when KWin no longer falls back to that table by itself (bug 525839) |
| `0008-backends-drm-enable-color-pipelines-by-default-on-am.patch` | ours: on by default on cards with the driver `amdgpu`. KWin 6.8 has it off since `01222b41cb` | when the base's KWin has it on for `amdgpu` itself, or at once if colors are wrong on a real card |

NVIDIA and Intel cards stay as they are in KWin 6.8.4. The matching was compared only with two models of the display hardware of a Radeon RX 9000 ([the models and their output](../../evidence/fixes/kwin-color-repair/README.md)).

The parts belong together. Merge request 10567 alone does not give right colors, and 0002 with 0008 alone would show the wrong colors of bug 525839. So do not take one out without the others.

What the series can do, by the models of the hardware:

- **A game with normal colors on an HDR desktop** goes straight to the screen, and the colors differ by 0.16 steps of 1023 on average. Without merge request 9477 it was 12.
- **A game with HDR of its own through Proton, up to 1000 nits**, goes straight to the screen when its maximum is the screen's peak or up to 5 % below it: a game of 1000 nits on a screen of 1000 to 1052 nits. On a screen of 1000 nits it is 2.3 steps off on average by the first model; the screens above
  were asked only of the second model, which has only the matrix's rounding of the hardware's. On a screen above the game's maximum the hardware does not cut a pixel that is brighter than the maximum the game names, as KWin's own arithmetic does: such a pixel shows up to 5.65 steps brighter, on a screen of 1052 nits.
- **Most other games with HDR of their own** are drawn by KWin as before: ones that name no brightness or up to 4000 nits, and a game on a screen whose peak is below the game's maximum, where KWin maps the tones, or so far above it that the game's maximum is more than 5 % below the peak (from 1053 nits on for a game of 1000 nits). The colors are right there and nothing is gained.
- **On an HDR desktop Night Light keeps none of these pictures from the screen.** The first form of this page said that KWin draws everything while Night Light is on. A review computed it again: a game with normal colors goes to the screen with Night Light too, and so
  does a game with HDR of its own whose maximum is the screen's peak or up to 5 % below it. At 1500 K the model sends one more there, a game of 1000 nits on a screen of 1060 nits, which KWin draws with Night Light off. By the model the colors are close there, and not the same. On a screen of 1000 nits they are 0.02 to 0.10 steps off on average, and at 4500 K, with the factors that the model entered, 135 of 14,739 channel values are more than 1 step off,
  28 of them more than 4 and none by more than 0.062 nits; the worst, 31.6 steps, is the blue part of a bright red, 0.026 nits in KWin's arithmetic where the hardware gives none. With KWin's own factors for 4500 K it is 121, 19, 0.046 nits and 22.3 steps.
  On a screen of 1037 nits a recount found bright values up to 8.6 nits apart at 2700 K, which is 1.85 steps (reported, not recorded; [the numbers, and which of them are kept as a file](../../evidence/fixes/kwin-color-repair/README.md#near-a-games-maximum)). It is the case of the one report to KDE in which
  white was very dark (merge request 9477), so it is the first thing to look at on a real card.
- **Not only games.** KWin hands on any window that fills the screen and is opaque. Its test also takes a window that draws more than 20 times a second, which decides only for a window with more than 32 bits per pixel; KWin 6.8.4 uses
  no overlay planes by itself, so a smaller window is not handed on. A browser in full screen is converted like a game with normal colors. A video that its player hands over
  as YUV goes through the hardware's fixed matrix in two cases: with HDR off and Night Light off when it has the sRGB curve, and with HDR on when it is HDR10 up to the screen's peak. The colors of such a video were not computed. Whether the lock screen,
  the sign-in page and console mode take the path was not looked at.

## To switch it off

Without a new image, for one account: a file `~/.config/environment.d/60-kwin.conf` with the line

```
KWIN_DRM_USE_COLOR_PIPELINE=0
```

Then sign out, wait 20 seconds, and sign in again, or restart the PC. The value must be the digit `0`: KWin reads a number, and an empty value or a word such as `off` or `false` counts as not set, which leaves it on for a Radeon card.
For all accounts and the sign-in screen the file goes to `/etc/environment.d/`; check K-14 then shows it as a changed local setting, which is not counted. `KWIN_DRM_USE_COLOR_PIPELINE=1` switches it on for a card of another maker.
**[UNTESTED]** on a real card. If the desktop does not come up at all, the previous version in the boot menu has the old KWin.

## What is exchanged in the image, and why that is enough

One file: `/usr/lib64/libkwin.so.6.8.4`. `/usr/bin/kwin_wayland`, which has the right `cap_sys_nice`, is not touched, and neither are KWin's plugins.

- The code for the display hardware and the compositor is in that library alone, and the patches change no header that KWin gives to programs or plugins (`kwin-devel`).
- Upstream's change adds a virtual function to the class `OutputLayer`. Fedora's `kwin_wayland` holds a copy of that class's table of functions, and `screencast.so` and `screenshot.so` have classes that derive from it: both would no longer fit.
  Patch 0002 therefore asks the layer of the display hardware directly, and the class stays as it is. `install.sh` stops the build if a program was built for another form of a class (`different size`).
- `packaging/look/build/run.sh` compares the exported functions: ours gives everything that Fedora's gives, except 17 constants of the C++ standard library that nothing asks KWin for (`library/lacks.txt`). `install.sh` asks the same from the other side, for each file of KWin's that loads the library.
- In the base only programs and plugins of the package `kwin` load the library. We looked through every program and library of Bazzite testing-45.20261229.

rpm's list still has Fedora's checksum for this file, as for `libKF6KIOFileWidgets.so` ([D-590](../../docs/decisions.md#d-590)). No check of the build or the lab compares KWin's files with their package, so none needed an exception.

Two things the library lacks ([KI-778](../../docs/known-issues.md)). It is linked with `-Wl,-s` and keeps only the names of exported functions, about 8,000, and no package with the rest fits it. The changed functions of `DrmOutput`, `DrmGpu` and `Compositor` keep their names. The color
operation classes that patches 0003 to 0006 change, `EglGbmLayer` and the functions that belong to one file have none, so a crash there leaves bare addresses in its trace. And it does not
come out the same byte for byte: three builds of the same patches gave three checksums for a file of the same size, the try below and GitHub's two editions of commit `96623f2b` (`ef3145d1...` and `965be839...`, image run 52664740419, [the build's lines](../../evidence/fixes/kwin-color-repair/builds/run-52664740419-tgos.txt)). Nothing compares the file
between builds. We did not look for the cause.

## When the base has another KWin

| The base has | The build |
|---|---|
| KWin 6.8.4-3 | compiles the library and exchanges it |
| a KWin whose library has the function `supportsColorPipeline`, which merge request 10567 adds | leaves it alone and prints `packaging/kwin: NOTE the base's KWin ... has merge request 10567 itself`. That is the first half of the repair, and our patches no longer fit on it. Read whether that KWin has the pipeline on by default for Radeon cards and has merge request 9477 or something in its place. If so, this folder can go. If not, patches 0003 to 0008 are still needed on the new KWin, and until then games may stutter with HDR as before |
| any other | stops before it compiles anything, and says so |

A number, such as 6.9, does not count as the repair, because the merge requests are not merged yet. To renew the folder for another KWin:

1. Read Fedora's package at that build (`https://src.fedoraproject.org/rpms/kwin`, `kwin.spec`): the version, and its patches. They go to the front of `patches/`.
2. Put the new archive into `library/sources.txt`, the new version into `makes.txt`, `build.sh`, `base.sh` and this page.
3. Fit the patches. `build.sh` applies them without any tolerance. Look in the merge requests for what has changed there.
4. Renew the lines of `packages.txt` that `run.sh` names ([how](../look/README.md#the-compiled-parts)).
5. Look again whether the library alone is enough: `git diff --stat` of the patches against the headers in `kwin-devel`.
6. Run `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_kwin.py tests/test_look_build.py`, and compile once in the unpacked base.

## The try of December 30, 2026

`packaging/look/build/run.sh` with all parts and `JOBS=3`, in the unpacked Bazzite testing-45.20261229 (desktop), on a computer with 4 processors and other work: 16 minutes 21 seconds in all, 760 seconds of them for KWin, up to about 1.1 GB for each
compiler process. The image build does the same for each edition. Unlike there it was a plain container without podman, the base's file rights had to be set by hand for `kwin_wayland`, and System Updater's patch in `packaging/look` was
the newer one that this base needs. Then `install.sh` ran on a fresh copy of the same base. The last lines:

```
kwin-library: 760 s
compiled-check: usr/lib64/libkwin.so.6.8.4 12096880 bytes, sha256 90846d56df58bab614bbd675ac826bd130d48ab0cc1dbd3eecb4fd1e58c1437b, 163 libraries, all of them in the base
kwin-check: kwin 6.8.4 with the library ours of 6.8.4-3, sha256 90846d56df58bab614bbd675ac826bd130d48ab0cc1dbd3eecb4fd1e58c1437b. 16 files of KWin's find what they need, and it starts
```

If the time becomes a problem: compile the library once for both editions, which have the same KWin, in a job of its own.

Of KWin's own tests, `testColorspaces` passed with the patched color code (50 cases, built before patch 0002 got its present form): reported, not recorded, because its output was not kept. It does not test the matching with the
display hardware. `testMockDrm` needs a graphics device, which that computer lacks: no result.

## License

KWin is under GPL-2.0-or-later and other licenses (`LICENSES/` in its archive). Each patch is under the license of the files that it changes. `library/sources.txt` names the source, `patches/` has every change, and `library/build.sh`
has the commands, so anybody can build the library again from the same source.
