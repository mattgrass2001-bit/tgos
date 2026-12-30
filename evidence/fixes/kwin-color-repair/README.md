# The color model behind KWin's repair

[`packaging/kwin`](../../../packaging/kwin/README.md) lets the display hardware of a Radeon card convert the colors of a window that fills the screen ([D-620](../../../docs/decisions.md#d-620), E-1180). Which windows
that concerns, and how far the hardware's result is from KWin's own, was computed with two models. This folder has both, with their output.

**Level: UNIT.** Everything here is arithmetic on a lab computer without a graphics card. No picture was seen on a screen, and the registers of a real card were not read ([KI-777](../../../docs/known-issues.md)).

## The first model (`model/`)

`main.cpp` runs KWin's own code, unchanged: `ColorPipeline`, which says how a window's colors become the screen's, and `DrmAbstractColorOp::matchPipeline`, which decides whether the hardware can do that. In the place of a card
stands a list of the color steps that kernel 7.3.9-ogc2.1 gives a plane on DCN 4.01, the display hardware of the Radeon RX 9000 series (`amdgpu_dm_colorop.c`): a fixed matrix, a curve, a multiplier, a 3x4 matrix, a curve, a table with
4096 entries, a 3D table with 17 entries a side, a curve and a second table. The model rounds as the driver does where we read it: the matrix to 13 fractional bits (12 when a number is above 3.9999), the multiplier to 12 bits, and the
table behind the planes resampled to 16 pieces per doubling. For each kind of window it prints whether the hardware takes it, and how far its result is from KWin's arithmetic, in steps of the 1023 that a 10-bit HDR signal has.

To build it again, with g++ 14, Qt 6, libdrm and lcms2:

```
model/prepare.sh KWIN_TREE series     # KWin's own 13 files from a checkout, and the stand-ins for what needs a card
V=series model/build.sh && model/match-series
```

Three outputs are kept: `flat.out` for KWin 6.8.4 as it is, `m9477.out` with patches 0001 to 0005, and `series.out` with all eight. On December 30, 2026, the three were built again from this folder and the patched source, and each
output came out the same byte for byte. In each case the line "with MR 10567 (whole pipeline in the plane)" is what the series does. The line "v6.8.4, one layer" is the half conversion that patch 0007 switches off.

What `series.out` says, with a screen of 1000 nits, wide colors on and 203 nits for white unless named:

| Window | The hardware | Steps off on average |
|---|---|---|
| A game with normal colors through Xwayland | takes it | 0.16 (12.15 in `flat.out`, without merge request 9477) |
| the same with wide colors off, with the colors of normal windows widened, on a screen of 450 nits, with white at 140 nits | takes it | 0.25, 0.18, 0.09, 0.13 |
| A game with HDR10 that names 1000 nits as its maximum (Mesa or Wine) | takes it | 2.26 (2.51 with wide colors off) |
| A game with HDR10 that names no maximum, or 4000 nits | KWin draws it | |
| A game with HDR10 up to 1000 nits on a screen of 450 or of 1300 nits | KWin draws it | |
| A game with scRGB, 16-bit floating point, from Wine | takes it | 0.07 |

The ten darkest shades of gray of a game with normal colors are off by up to 14.5 steps, which is at most 0.0063 nits of light (the line "shades 0 to 39" and the one below it).

**One line of this model is wrong.** With Night Light on it takes the screen's full peak as the top of the range in which KWin mixes windows. KWin takes the peak that Night Light has dimmed (`drm_output.cpp`, where `blendingColor` is set
from the description that `applyNightLight` returns). So "(b) HDR10 Wine with Night Light: NO MATCH" does not hold. The second model has it right.

## The second model, from the review (`review/`)

A reviewer wrote a second program from KWin's source without the first one, `night-light.cpp`, to ask two things that the first had not: what Night Light changes, and which windows other than games are concerned. A second
reviewer built it twice, once with the series' code and once without the rule of patch 0006, which drops a clamp in front of an inverse curve when the clamp's highest value is at least 95 % of the curve's. The two outputs here are from those two programs, run again for this record:
`night-light.out` and `night-light-without-the-clamp-rule.out`. The stand-ins that it was compiled with are in `review/stand-ins`. Of KWin's `drm_colorop.cpp` it used everything in front of the class `DrmColorOp`, which reads the
kernel's objects. The command that compiled it was not kept at first. `review/build.sh` has it now: it takes KWin's patched source, cuts the two files in front of `class DrmColorOp` and of `DrmColorOp::DrmColorOp(` by pattern, and compiles in a folder outside
the repository. On December 30, 2026, both outputs were built again with it from this folder and the patched source (g++ 14.2.0, Qt 6.4.2, libdrm 2.4.125, lcms2 2.14), and each came out the same byte for byte.

```
review/build.sh KWIN_TREE WORK && WORK/night-light                # also writes WORK/near-the-maximum
review/build.sh KWIN_TREE WORK --without-the-clamp-rule && WORK/night-light-without-the-clamp-rule
```

Its error is simpler than the first model's: the 4913 colors of a 17-step grid, in steps of 1023, and of the hardware's rounding only the matrix's.

| Desktop | Window that fills the screen | Night Light off | Night Light on (4500 K, 2700 K, 1500 K) |
|---|---|---|---|
| HDR, peak 1000 nits | normal colors (a game through Xwayland, a browser) | hardware, 0.05 on average | hardware, 0.04 to 0.06 on average, worst 13.5 |
| HDR, peak 1000 nits | HDR10 with a maximum of 1000 nits | hardware | hardware, 0.02 to 0.10 on average, worst 31.6 in the blue part of a bright red, 0.026 nits in KWin's arithmetic and none from the hardware ([more](#near-a-games-maximum)) |
| HDR, peak 800 nits | HDR10 with a maximum of 800 nits | hardware | hardware, the same numbers |
| HDR, peak 900, 960 or 1060 nits | HDR10 with a maximum of 1000 nits | KWin draws it | KWin draws it, except at 1060 nits and 1500 K |
| HDR, peak 1001 to 1052 nits | HDR10 with a maximum of 1000 nits | hardware, 0.00 ([below](#near-a-games-maximum)) | on 1037 nits, the one peak that was asked: hardware, 0.03 to 0.07 on average, worst 37.2 |
| HDR, any peak | HDR10 without a maximum | KWin draws it | KWin draws it |
| HDR | a video handed over as NV12 with the sRGB curve, or as BT.1886 | KWin draws it | KWin draws it |
| HDR, peak 1000 nits | a video handed over as P010 with HDR10 up to 1000 nits | hardware, colors not computed | hardware, colors not computed |
| HDR off, sRGB | normal colors | nothing to convert | KWin draws it |
| HDR off, sRGB or a color profile from the screen | a video handed over as NV12 with the sRGB curve | hardware, through its fixed matrix, colors not computed | KWin draws it |
| HDR off, a color profile from the screen (P3) | normal colors | hardware, 0.00 | hardware at 4500 K and 2700 K (0.02), drawn at 1500 K |

Without the clamp rule of patch 0006 no window with HDR10 and no video goes to the hardware, with or without Night Light. Windows with normal colors go there all the same.

So on an HDR desktop Night Light does not keep a picture away from the hardware. With HDR off it does, except for normal colors on a screen with a color profile at 4500 K and 2700 K. A game with HDR of its own goes there when its maximum is the screen's peak or up to 5 % below it, with Night Light on or off. By this model the colors of a game that keeps to the maximum it names are right with Night Light off; a pixel above that maximum is not cut. With Night Light on they are close and not the same: a few nearly black values differ,
and on a screen of 1037 nits a recount found bright values up to 8.6 nits apart at 2700 K (reported, not recorded; [below](#near-a-games-maximum)). That is the case of
the one report to KDE in which white was very dark (merge request 9477), so it is the first thing to look at on a real card.

The output also shows that the table behind the planes, which converts the desktop when KWin draws, is the same byte for byte with and without the matrix of the screen, for each desktop and Night Light setting above that needs one
("LUT same with/without CTM 1").

## Near a game's maximum

`review/near-the-maximum.out` is the second model with more questions (`near-the-maximum.cpp`, built by the same script). They came from a review of these records, which found "when its maximum is the screen's peak" too narrow, and "by this model the colors
are right" too wide for Night Light. A second reader built the program again, got the same bytes, and counted its numbers once more with a program of their own.

- **A window of 5 %.** A game with HDR10 that names 1000 nits goes to the hardware on a screen whose peak is 1000 to 1052 nits (12 peaks from 950 to 1100 nits, Night Light off): patch 0006 drops the clamp when its highest value is at least 95 % of the screen's peak.
  KWin draws it from 1053 nits on, and at 999 nits and below, where it maps the tones. A screen's own data codes its peak as 50 × 2^(n/32) nits (the HDR block of its EDID, as libdisplay-info's `cta.c` reads it and KWin's `src/utils/edid.cpp` takes it), which gives 993, 1015, 1037 and 1060 nits near 1000, so a screen of 1015 or 1037 nits is in the window.
  The second reader's finer steps, which are not in the output: the edges are at 999.1 and 1052.6 nits: the lower one because KWin maps the tones only when the game's maximum is more than 0.1 % above the screen's peak, the upper one by the 95 % of patch 0006 (1000 / 0.95 = 1052.63).
- **In the window the hardware does not cut at the game's maximum** (Night Light off). With a grid that ends at the screen's peak, a value at the screen's peak (867 of 14,739 values) is 4.05 steps brighter than in KWin's arithmetic on a screen of 1037 nits, 1037 against 1000 nits, and
  5.65 steps on one of 1052 nits. A game that keeps to the maximum it names has no such pixel.
- **Night Light in the window.** On a screen of 1037 nits the game goes to the hardware at all three temperatures: 0.07, 0.04 and 0.03 steps off on average. The worst values, 37.2, 21.8 and 15.3 steps, are nearly black (for the 37.2, 0.005 nits in KWin's arithmetic against 0.035).
  The output has no counts for this screen. The second reader's recount, reported and not recorded: at 2700 K 66 values are more than 1 step off and 10 more than 4, and 25 of the 66 are bright, up to 8.6 nits apart (508.4 nits in KWin's arithmetic, 517.0 from the hardware, 1.85 steps),
  in colors inside the game's maximum; none such at 4500 K and 1500 K. A further reader's recount, reported and not recorded as well: with Night Light on the upper edge of the window is higher, and at 1500 K a screen of 1100 nits still goes to the hardware,
  with bright values up to 10.8 nits apart.
- **How many values are off with Night Light, and by how much light**, on a screen of 1000 nits. "Largest" is the largest difference among the values that are more than 1 step off.

  | Factors | Temperature | More than 1 step off | More than 4 | Largest, in nits | Worst, in steps |
  |---|---|---|---|---|---|
  | entered | 4500 K | 135 | 28 | 0.0619 | 31.6 |
  | entered | 2700 K | 56 | 19 | 0.0283 | 24.8 |
  | entered | 1500 K | 8 | 1 | 0.0117 | 8.6 |
  | KWin's own | 4500 K | 121 | 19 | 0.0460 | 22.3 |
  | KWin's own | 2700 K | 23 | 4 | 0.0204 | 13.0 |
  | KWin's own | 1500 K | 23 | 5 | 0.0125 | 22.9 |

  All counts are of 14,739 channel values. The 31.6 is the blue part of the bright red (0.75, 0.38, 0.23) of the game's signal: 0.026 nits in KWin's arithmetic where the hardware gives none. The brightest value that is more than 1 step off at 4500 K has 3.3 nits.
- **The factors.** The three temperatures of `night-light.cpp` are factors for red, green and blue that were entered by hand: (1, 0.71, 0.46), (1, 0.4, 0.1) and (1, 0.17, 0). KWin's own, from `sampleColorTemperature()`, are (1, 0.734, 0.511), (1, 0.423, 0.098) and (1, 0.151, 0).
  With them no row of the second model's table changes its path (for the row of 1037 nits the output has the entered factors only; the second reader found the hardware there with KWin's own too, reported and not recorded), and some of its numbers do: for normal colors on a screen of 1000 nits the worst is 0.5, 0.8 and 20.5 steps in place of 0.9, 1.6 and 13.5. Of the 147 lines with Night Light on, one changes its path:
  a game of 800 nits on a screen of 900 nits at 1500 K goes to the hardware.
- **On the signal that the screen gets** (the output's section (f)). The steps above are counted in the colors in which KWin mixes windows. With Night Light on, the desktop's own conversion comes behind that. Counted behind it, on a screen of 1000 nits with the entered
  factors, 275, 282 and 242 values are more than 4 steps off at 4500, 2700 and 1500 K, worst 24.5, 21.3 and 15.8 steps, none by more than 0.041 nits. All but 28, 16 and 1 of them are values that `ColorPipeline::evaluate` holds at 0.005 nits, the lowest value of its clamp, where the
  hardware gives less. KWin's shader, which draws the picture, cuts at 0 and not at 0.005 nits (`doTonemapping` in `src/opengl/colormanagement.glsl`), so these values were not shown to differ in the picture: with that floor at 0 the second reader counted 28, 17 and 2
  (reported, not recorded). With Night Light off no value is off there.

## What neither model shows

- A real card. What DCN 4.01's registers do with these values, and every older display hardware with a color pipeline (DCN 3.0 to 3.6), which gets the path too.
- The colors of a video that goes through the hardware's fixed matrix.
- Whether the lock screen, the sign-in page and console mode fill the screen with an opaque window and so take the path.
- The pointer over a picture, tearing, and how evenly the pictures reach the screen.
