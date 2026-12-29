# Games that stutter on the desktop: what KWin can do with HDR on (E-1086)

Games were reported to stutter on a real PC with a Radeon RX 9070 XT, 4K, 240 Hz and HDR on ([KI-695](../../../docs/known-issues.md)). This record answers one question: can KWin hand a game's picture to the
screen as it is while HDR is on, or does it have to draw every picture again? It does not show what the stutter comes from.

**Answer: with an AMD card and TGOS's present kernel it has to draw every one.** Cards of other makers were not looked at.

| What | Where it was seen | Level |
|---|---|---|
| With HDR on, a game's colors have to be changed for the screen. KWin 6.8.4 leaves that to the card only when the card's plane offers the kernel's color pipeline (`COLOR_PIPELINE`), and draws the picture itself otherwise | `EglGbmLayer::earlyScanoutChecks()` in KWin's `drm_egl_layer.cpp` | read |
| The kernel of Bazzite is built with `CONFIG_DRM_AMD_COLOR_STEAMDECK=y`. Then `amdgpu` gives its planes AMD's private properties (`AMD_PLANE_...`), which Valve's gamescope uses, **instead of** the color pipeline | `amdgpu_dm_plane_init()` in `amdgpu_dm_plane.c` of the kernel's source, tag `v7.3.9-ogc1` | read |
| The running kernel refuses the color pipeline, and the planes have the private properties only | [`color-hardware.txt`](color-hardware.txt), made with [`planes.py`](planes.py) | PHYSICAL, one PC |

So KWin's variable `KWIN_DRM_USE_COLOR_PIPELINE=1`, which people with other distributions use against lost speed, can change nothing on TGOS with an AMD card and this kernel.

**Not shown:** how much time the drawing takes on a card that a game uses fully, and whether it makes the pictures uneven. `bench/screenpace.py` is made to measure it
([how](../../../docs/game-performance-measurement.md#9-do-the-pictures-reach-the-screen-evenly)); it has not run on a card yet. In console mode Valve's gamescope shows the games, not KWin: nothing here is about it.
