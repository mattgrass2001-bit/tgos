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
reviewer built it twice, once with the series' code and once without the rule of patch 0006 that drops a clamp in front of an inverse curve of the same range. The two outputs here are from those two programs, run again for this record:
`night-light.out` and `night-light-without-the-clamp-rule.out`. The stand-ins that it was compiled with are in `review/stand-ins`. Of KWin's `drm_colorop.cpp` it used everything in front of the class `DrmColorOp`, which reads the
kernel's objects. The command that compiled it was not kept, so this model was not built again from this folder.

Its error is simpler than the first model's: the 4913 colors of a 17-step grid, in steps of 1023, and of the hardware's rounding only the matrix's.

| Desktop | Window that fills the screen | Night Light off | Night Light on (4500 K, 2700 K, 1500 K) |
|---|---|---|---|
| HDR, peak 1000 nits | normal colors (a game through Xwayland, a browser) | hardware, 0.05 on average | hardware, 0.04 to 0.06 on average, worst 13.5 |
| HDR, peak 1000 nits | HDR10 with a maximum of 1000 nits | hardware | hardware, 0.02 to 0.10 on average, worst 31.6 in one nearly black blue |
| HDR, peak 800 nits | HDR10 with a maximum of 800 nits | hardware | hardware, the same numbers |
| HDR, peak 900, 960 or 1060 nits | HDR10 with a maximum of 1000 nits | KWin draws it | KWin draws it, except at 1060 nits and 1500 K |
| HDR, any peak | HDR10 without a maximum | KWin draws it | KWin draws it |
| HDR | a video handed over as NV12 with the sRGB curve, or as BT.1886 | KWin draws it | KWin draws it |
| HDR, peak 1000 nits | a video handed over as P010 with HDR10 up to 1000 nits | hardware, colors not computed | hardware, colors not computed |
| HDR off, sRGB | normal colors | nothing to convert | KWin draws it |
| HDR off, sRGB or a color profile from the screen | a video handed over as NV12 with the sRGB curve | hardware, through its fixed matrix, colors not computed | KWin draws it |
| HDR off, a color profile from the screen (P3) | normal colors | hardware, 0.00 | hardware at 4500 K and 2700 K (0.02), drawn at 1500 K |

Without the clamp rule of patch 0006 no window with HDR10 and no video goes to the hardware, with or without Night Light. Windows with normal colors go there all the same.

So Night Light does not keep a picture away from the hardware. A game with HDR of its own goes there when its maximum is the screen's peak, with Night Light on or off, and by this model the colors are right. That is the case of
the one report to KDE in which white was very dark (merge request 9477), so it is the first thing to look at on a real card.

The output also shows that the table behind the planes, which converts the desktop when KWin draws, is the same byte for byte with and without the matrix of the screen, for each desktop and Night Light setting above that needs one
("LUT same with/without CTM 1").

## What neither model shows

- A real card. What DCN 4.01's registers do with these values, and every older display hardware with a color pipeline (DCN 3.0 to 3.6), which gets the path too.
- The colors of a video that goes through the hardware's fixed matrix.
- Whether the lock screen, the sign-in page and console mode fill the screen with an opaque window and so take the path.
- The pointer over a picture, tearing, and how evenly the pictures reach the screen.
