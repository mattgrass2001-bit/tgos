# The graphics path: from a game to the screen

What lies between a game and the monitor on TGOS, which version of each part the image ships, what newer versions repair, and where frames or their evenness can be lost.
It is the summary of a reading of 2026-12-28 ([E-1106](../evidence/graphics-stack/README.md)). The findings have names such as KERNEL-01; each links to the file with its sources.

**Level.** Unless a line says otherwise, a finding here is THEORETICAL: read in source code, in the base's own files and in other projects' reports, and checked by a second reader. A few lines were measured in a container without a graphics card and say so.
Nothing here was measured on a graphics card, and **no finding is shown to be the cause of uneven frames on any PC**. A setting changes only after a measurement ([how](game-performance-measurement.md)); this page says which measurement.

Uneven frames in games were reported from the development PC on 2026-12-27 (a Radeon RX 9070 XT on a 4K monitor at 240 Hz with HDR on; reported, not recorded here). The search for their cause on that PC is its own work. Where a finding applies to that PC, the row says so.

## The path of one frame

| Step | What it does | What TGOS ships (Bazzite 45.20261228) | Newer on 2026-12-28 |
|---|---|---|---|
| The game with Proton | A Windows game draws with Direct3D. DXVK (Direct3D 9 to 11) and vkd3d-proton (Direct3D 12) turn that into Vulkan and decide when the next frame starts | Comes with Steam, not with the image. Proton 11.0-3 has DXVK `v2.7.1-504` and vkd3d-proton `v3.0a-256` | Proton Experimental and GE-Proton have newer pacing code in both; results of the two cannot be mixed |
| Vulkan layers | Programs between the game and the driver: overlays, frame limiters, recorders | Only Mesa's device select layer is loaded by default. Installed and off: MangoHud 0.8.4, `vulkan-low-latency-layer` 0.2.0. Steam's overlay and shader layers come with Steam | MangoHud 0.8.5-rc2 |
| The driver in Mesa | RADV (Vulkan on Radeon), ANV (Intel), radeonsi (OpenGL; KWin and Xwayland draw with it). Keeps the shader cache | Mesa 26.3.3 from Terra with three patches of the Open Gaming Collective (since [E-1105](../evidence/fixes/base-45.20261228/README.md); 0.1.10 has 26.3.2) | Nothing newer in the 26.3 series |
| Xwayland | Most Proton games are X11 programs. Xwayland hands their pictures to KWin and paces them by KWin's frame callbacks | `terra-xorg-x11-server-Xwayland` 26.0.99.903, a release candidate of October 2026 | The 24.1 series with the security repairs of November 2026, and 26.1.0 (XWL-01) |
| KWin | Puts the picture on the screen: either it hands the game's picture to the graphics card unchanged (direct scanout), or it draws the screen itself with the game in it (composition). Decides Adaptive Sync, tearing, HDR and color | KWin 6.8.4-3 of Fedora, with TGOS's look on top (effects, bar, window frame) | 33 commits on `Plasma/6.8`; 6.8.5 is planned for 2027-01-05, 6.9.0 for 2027-02-23 |
| gamescope | Valve's own compositor, for a console session or around one game | 3.17.2 of the Open Gaming Collective, not used in the desktop session unless a person starts it | Valve's 3.17.4 repairs window focus only |
| The kernel's driver | `amdgpu` with its display code programs the planes, the refresh timing and the page flips, together with the card's firmware | Linux 7.3.9-ogc1.1 with 248 commits of the Open Gaming Collective; `linux-firmware` 20261124 | Linux 7.3.11 and 7.4; firmware 20261224; Bazzite's `testing` has 7.3.9-ogc2.1 |
| Around it | Which program gets the processor, memory and the disk while a game runs | EEVDF with lazy preemption at 1000 Hz, no sched_ext scheduler, `tuned` 2.29 with Bazzite's balanced profile, KDE's foreground booster with `uresourced`, zram, TGOS's own services and timers | Linux 7.3.10 and 7.3.11 have scheduler repairs (SCHED-07) |

TGOS starts the base's kernel unchanged and builds none of these parts itself. A repair in the kernel, Mesa, KWin or Xwayland therefore reaches a TGOS PC with a newer base, or as a package that replaces the base's ([D-342](decisions.md#d-342)).

## When KWin hands a game's picture straight to the card

Whether a full-screen game is scanned out directly or composited decides how much work each frame takes and how its timing is set. By KWin 6.8.4's source ([kwin.md](../evidence/graphics-stack/kwin.md), [desktop.md](../evidence/graphics-stack/desktop.md)):

- **HDR, Night Light or a color profile end direct scanout for every game** on a Radeon with the base's kernel (KWIN-04, KERNEL-01, [KI-720](known-issues.md)).
  KWin could leave the color conversion to the card's planes, but the kernel of the Open Gaming Collective is built with `CONFIG_DRM_AMD_COLOR_STEAMDECK=y`, which takes the planes' color pipeline away from every Radeon in favor of gamescope's own interface.
  `KWIN_DRM_USE_COLOR_PIPELINE=1` therefore does nothing on such a card.
- Any window above the game ends it while the window stands there: a volume message, an urgent notice, the software cursor (DESK-02, DESK-06).
- Overlay planes are off for all cards in KWin's release versions (KWIN-05).
- TGOS's look does not end it: the five scripted effects end by themselves, the frame takes no part in a full-screen window, and the bar lies below the game. In the container, KWin drew 1 picture in 30 s behind a still full-screen window with the look applied (DESK-07, DESK-08; virtual output, not a scanout test).
- Adaptive Sync is "Never" for a new monitor, and tearing needs a request by the game or a window rule (KWIN-08).

No test of TGOS checks whether a game is scanned out directly, or that the desktop is silent behind it (DESK-01).

## Findings by rank

Rank is by how many PCs it reaches, how well it would explain uneven frames, and how cheap the next step is.

### Repaired, or on the way

| | Finding | Reaches | State |
|---|---|---|---|
| 1 | **Anti-Lag of the Radeon Vulkan driver can run away** and hold a game far below its frame rate for 20 to 50 seconds (MESA-01, LAYER-01; `095f9492aad`) | Radeon cards, in games that switch Anti-Lag on and submit work before the driver's sleep | Repaired by Mesa 26.3.3, on `dev` with [E-1105](../evidence/fixes/base-45.20261228/README.md). Measured on no PC of ours |
| 2 | **A race in Mesa's part for Wayland** could stop a game's picture while sound went on (MESA-06; `95edc94a06a`) | Vulkan programs that draw through Wayland | The same |
| 3 | **Xwayland is a release candidate without seven published security repairs** (XWL-01) | Every PC | Its replacement is prepared as its own change |
| 4 | **KWin 6.8.4 lacks repairs that are on its branch:** pacing by the wrong monitor with two monitors (KWIN-02, `aceb3283`), doubled frame callbacks to X11 games while a window is recorded or mirrored (XWL-02, `5745d8f3`), a crash of KWin with Adaptive Sync or tearing (`eb4bc6e440`), a missing flag on NVIDIA (KWIN-12) | Two monitors; recording; NVIDIA | With the base that has KWin 6.8.5. We carry no patch for KWin ([why](../evidence/graphics-stack/kwin.md)). 6.8.5 is not thereby a cure for row 18: no commit on the branch names that report |
| 5 | **The kernel rewrites the timing of variable refresh at every refresh**, on the RX 9000 series possibly with a waiting command to the firmware under the lock that page flips need (KERNEL-02; repaired by `d07fc866c5` in 7.4 only) | RX 9000 series on a monitor with variable refresh, Adaptive Sync on or off. The development PC | With a base on Linux 7.4. A steady cost, not shown to cause hitches. Trace `dm_handle_vmin_vmax_update` on a PC first |
| 6 | Linux 7.4 and firmware 20261224 change page flips, the card's memory allocator, the cursor with two displays, and FreeSync above 255 Hz (KERNEL-03 to KERNEL-06, KERNEL-11) | Radeon cards | With a newer base ([roadmap task 10](roadmap.md#10-the-base-after-0110)) |

### Faults without a repair, to report

Only the maintainer files a report ([drafts](upstream/README.md)).

| | Finding | Reaches | State |
|---|---|---|---|
| 7 | **No plane color pipeline on Radeon** (KERNEL-01, [KI-720](known-issues.md)) | Radeon cards with HDR, Night Light or a color profile. The development PC | A report for the Open Gaming Collective is drafted: [upstream/ogc-kernel-plane-color.md](upstream/ogc-kernel-plane-color.md) |
| 8 | **The Radeon Vulkan driver offers memory priorities that the kernel refuses** (MESA-02, [KI-721](known-issues.md)). Direct3D 12 games then make a refused kernel call for each buffer they pin, release or rank, and each call takes the buffer's lock; Proton Experimental and GE-Proton also stop sharing small image heaps | Radeon cards, Direct3D 12 games | The same draft's second part. How often games make the call is not known: count it on a PC first |
| 9 | **A second fault of Anti-Lag stays in Mesa 26.3.3:** after a game's window was hidden, the driver can sleep for about ten seconds (LAYER, found in addition; [KI-722](known-issues.md)) | Radeon cards, games with Anti-Lag on, after Alt+Tab | Reported by GE-Proton's author with his own measurement. Mesa takes no text written by an AI: notes only |
| 10 | **The updater's check for a busy processor compares the load with 50**, so nothing holds the daily update back for a game (BG-02, BG-13) | Every PC | Given to the work on updates |
| 11 | KI-82 and KI-222, the two faults on a full graphics card, are in 26.3.3 and on Mesa's main as before (MESA-15) | Radeon cards | Drafts exist |

### Costs that TGOS itself adds

| | Finding | Level | Step |
|---|---|---|---|
| 12 | **A turning Busy mark behind a full-screen window makes KWin draw at the full refresh rate** (DESK-03, [KI-724](known-issues.md)). The bar's "starting" ring does the same for up to 20 s after a program's start, which falls into a game's start | Measured in the container, KWin's virtual output: 601 pictures in 10 s with the mark completely covered, as many as with it in sight. Not measured: what it costs a game | Stop endless marks while a full-screen window is active on that screen; the picture count in the container proves the repair |
| 13 | `tgos-controller-activity` wakes for every report of a controller, 250 to 1,000 times a second, for one answer in five seconds (DESK-04, BG-05) | Measured in the container on a pipe: 1 to 4 % of one core | Given to the work on controllers |
| 14 | Background work in `system.slice` is not held back for a game by `Nice=` or `CPUWeight=`: the game is in `user.slice`, and the two share a full processor half and half (BG-03, found in addition). This holds for the updater, the fs-verity walk after an update (BG-04), the weekly trim (BG-07) and Homebrew's units | Measured in the container with stand-ins: 50 % for the background job with nice 19, 2 % in a top-level slice of its own | A top-level slice with a low weight for such work; measure on a PC with few cores |
| 15 | Three urgent notices of TGOS stay over a game until somebody closes them (DESK-02). The one about a disk that no longer saves must stay | Read, and seen in the container | A time limit for the other two, with a review: one is the security message of [D-303](decisions.md#d-303) |
| 16 | The tweak `software-cursor` ends direct scanout whenever the pointer is in sight, and its text names only battery life (found in addition) | Read | One sentence in the tweak's text |
| 17 | `MESA_SHADER_CACHE_MAX_SIZE=10G` does not reach games that Steam starts: Steam sets its own value and a cache in one file, which has no size limit at all (MESA-03) | Read in Steam's client and Mesa; not seen on a PC | [linux-annoyances.md](linux-annoyances.md#3-shader-stutter-from-full-shader-caches) is corrected. The setting stays, for programs outside Steam |

### To measure before anything changes

Each needs a PC with a graphics card unless it says VM. "Restart" means one restart for each side of the comparison, which only the maintainer does.

| | Question | Why it could matter | Measurement |
|---|---|---|---|
| 18 | Does KWin 6.8.4 itself stutter on the RX 9070 XT? (KWIN-01) | KDE's bug 530213 says so: smooth with 6.8.3, micro-stutter with 6.8.4, smooth again after going back, with only KWin's package changed. A second person with the same card and monitors of 240 and 100 Hz reports stutter that goes away with one monitor off, which fits row 4 instead. The report is unconfirmed, no developer had answered on 2026-12-28, and bug 529913 has a like symptom on 6.8.3 too | The development PC: KWin 6.8.3-1 against 6.8.4-3 in the same game, a blind judgment and KWin's own log. A new sign-in for each side; only the maintainer changes a package there. 6.8.3 is never shipped: it lacks the repairs of 6.8.4 |
| 19 | Does `uresourced` take KDE's foreground boost away from a game? (SCHED-02) | When the game's sound stream changes state after the last change of focus, `uresourced` writes a processor weight of 300 over the booster's 10,000 | VM, no graphics card: a program with sound, focus before and after the sound starts, read the weight |
| 20 | With vsync on, does KWin's frame callback come evenly? (MESA-05) | DXVK and vkd3d-proton start the game's next frame only after it, so one late callback moves the game's input and simulation too | One game with vsync on and off, the callback time recorded next to the flip time. No restart |
| 21 | What does Protected Gaming Mode cost in games? (KERNEL-09, SCHED-03, SCHED-11) | The protected start turns DMA translation on with strict invalidation; this kernel leaves it off otherwise. E-040 measured a kernel build, not a game | Protected against General, the same scene, runs in the order A B B A. Restart |
| 22 | Does Wine apply a game's thread priorities? (found in addition) | The base gives no `RLIMIT_NICE`, and Wine then leaves every thread at the same priority | VM with Proton: the nice values of a test program's threads with and without `LimitNICE=`. Judge the side effect first: every program could then raise itself |
| 23 | Does the kernel's read of random numbers from the security chip fall into frames? (BG-01) | The kernel thread `hwrng` reads from the TPM about once a minute, also on Intel PTT, and a command can take milliseconds | Trace `tpm_get_random` against frame times of one capped scene; MangoHud logs can show a 60 s rhythm first. A change would need a decision record |
| 24 | Does KWin at 240 Hz without Adaptive Sync miss refreshes? (KWIN-06) | It always plans two refreshes ahead there, about 4 ms of delay; lowering the margin could cause missed ones | `KWIN_LOG_PERFORMANCE_DATA=1`, 60 s of a game. A new sign-in |
| 25 | Do Steam's background shader workers disturb a running game? (XWL-03, LAYER-03) | Bazzite's starter sets up to 16 workers. They run at the lowest priority, so the effect may be small | See whether `fossilize_replay` runs during a game, then one scene with the setting on and off |
| 26 | Does memory compaction stall the driver? (found in addition) | `amdgpu` asks for its 2 MB blocks with direct reclaim and compaction | Record `compact_stall` and `allocstall` during a game |
| 27 | `preempt=full`, the power profile, transparent huge pages (SCHED-01, SCHED-05, SCHED-09) | Defaults that were never compared for games | `bench/gameperf.py`, five runs a side. `preempt=` needs a restart |
| 28 | Does Proton's Wayland driver give evener frames than Xwayland? (XWL-04) | It gives real presentation feedback. Only GE-Proton has the switch (`PROTON_ENABLE_WAYLAND=1`) | One game, both ways |

### Already right

Nobody needs to look at these again without a new reason:

- The kernel's configuration and the driver's defaults for the RX 9000 series, and four FreeSync repairs that look missing but are in 7.3.9 as copies with other commit ids (KERNEL-14, KERNEL-15). Search a repair by its subject before calling it missing.
- The protected parameters other than the IOMMU's do not touch the graphics driver, and no guard of TGOS hooks a path that runs once a frame (KERNEL-13, SCHED-10).
- Mesa's present modes on KWin, its build options, and the default cache for programs outside Steam (MESA-09, MESA-13, MESA-14).
- Scale 1.75 at 4K gives Xwayland games the full resolution, and the refresh rate at 4K and 240 Hz does not overflow (KWIN-11, XWL-07, XWL-08).
- No optional Vulkan layer is active in a game that Steam starts (LAYER-05).
- Interrupts, the usual gaming sysctls, the placement on hybrid processors, and system call auditing, which is off (SCHED-12, SCHED-14).
- No program of TGOS talks to the security chip on a timer, and its programs that watch a game are cheap (BG-10, BG-11, DESK-05, SCHED-13).
- gamescope is current for use on the desktop (LAYER-09).

## Settings that stay off

| Setting | Why |
|---|---|
| `LOW_LATENCY_LAYER=1` | The layer in the base, 0.2.0, is reported to hang the RX 9060 XT, RX 9070 XT and RX 6800 XT (GE-Proton's patch `0003`, [KI-723](known-issues.md)). It must not be tried on such a card, and TGOS does not switch it on (LAYER-08) |
| A sched_ext scheduler by default | `scx_lavd` 1.1.5 treats processors above 4.19 GHz as slow (SCHED-06) |
| `KWIN_WAYLAND_SUPPORT_COMMIT_TIMING_V1`, `KWIN_USE_OVERLAYS` | Off in KWin 6.8.4 for known faults (XWL-05, KWIN-05) |
| `amdgpu.dcdebugmask=0x20000` | A test for KERNEL-02 at most, and a confounded one: it also changes how the memory clock is switched. Never a default |
| Mesa variables for all programs (`RADV_PERFTEST`, `MESA_VK_WSI_PRESENT_MODE`, `mesa_glthread`) | No source justifies one (MESA-12). `RADV_PERFTEST=gpl` does nothing anymore: fast linking is on (MESA-10) |
| Bazzite's `ujust` recipes for the watchdog and PCIe power saving | They change kernel parameters, which also land on the protected entry (LAYER-11) |

## What a measurement has to record

Found while reading how the parts time a frame ([layers.md](../evidence/graphics-stack/layers.md), [mesa.md](../evidence/graphics-stack/mesa.md)):

- **MangoHud's log holds the times at which the game handed over a picture**, not the times at which pictures reached the screen (LAYER-02). For the screen there are KWin's own log (`KWIN_LOG_PERFORMANCE_DATA=1`) and the kernel's tracepoint `drm_vblank_event_delivered`, which also works in Protected Gaming Mode (LAYER-07).
  With tearing, a picture carries the time of the last refresh, so take the trace line's own time there.
- Write down the Proton version (stable, Experimental or GE-Proton), whether vsync and Adaptive Sync were on, the present mode the game really used, and whether HDR, Night Light or a color profile was on.
- **Warm the shader cache first after a Mesa update.** The cache's key holds the driver's build, so every game compiles again after it, and a comparison of two builds would blame the newer one.
- MangoHud itself writes to disk for each frame on the thread that presents (LAYER-04): compare with and without it once.
- Changes of focus change the path: a game that loses the focus drops below the bar and loses tearing and automatic Adaptive Sync (found in addition). Such a moment is not stutter.

## What was not read

NVIDIA's driver, Intel's kernel driver, Steam's own overlay and shader programs, and the console mode as a session: see [the record](../evidence/graphics-stack/README.md#what-was-not-done).
What KWin and the driver do when the card's memory is full, for example with a local AI model beside a game, was not read here either; [KI-82](known-issues.md), [KI-222](known-issues.md) and [KI-248](known-issues.md) are the known faults of that state.
