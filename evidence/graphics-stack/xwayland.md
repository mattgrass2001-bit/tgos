# Xwayland, Proton's graphics parts and Steam's starter: what was read (E-1106)

Part of the [record of the graphics path](README.md), which says how this was read and checked. Nothing here was measured on a graphics card unless a line says so.

**The base.** This was read on 2026-12-28 against Bazzite 45.20261221 with Mesa 26.3.2, which was the base of `dev` then. `dev` has moved to Bazzite 45.20261228 since ([E-1105](../fixes/base-45.20261228/README.md)). Of the packages read here, only Mesa (26.3.3, twelve packages for x86_64 and i686) and cardwire (0.12.5) differ in the newer base; kernel 7.3.9-ogc1.1, KWin 6.8.4-3, Xwayland 26.0.99.903, gamescope 3.17.2 and `linux-firmware` 20261124 are the same. What this record cites from Mesa at tag `mesa-26.3.2` holds at `mesa-26.3.3` too: `wsi_common_x11.c` and `wsi_common_wayland.c` are the same files there, and the cited lines of `radv_physical_device.c` are unchanged. [docs/graphics-stack.md](../../docs/graphics-stack.md) is the summary for the present base.

## Summary of the first reading

A Proton game on TGOS draws through Wine's X11 driver, Mesa's X11 presentation code and Xwayland into KWin. Its pacing follows KWin's frame callbacks, not a real presentation time. At scale 1.75 on 3840x2160 the arithmetic gives the game the full 3840x2160 and a full-screen target rectangle, so scaling alone does not prevent direct scanout. KDE bug 530267 does not hit this setting, but it is still open upstream. The refresh rate is right too: at 240 Hz an X11 program sees 239.98 Hz, so KI-221 does not apply to the development PC.

The main defect is the Xwayland package. The base ships release candidate 26.0.99.903, which Terra replaced on its Fedora 45 branch about three hours after adding it. The repository still offers it beside the repaired 24.1.15, and the package manager prefers the higher number. Seven published security flaws are therefore open on TGOS, and fixed in stock Fedora 45. The present code did not change between the candidate and the final 26.1.0, so replacing it is a security and crash repair, not a stutter repair.

For evenness, the strongest candidate from this layer is KWin commit 5745d8f3. KWin 6.8.4 sends duplicate frame callbacks when a second view shows a window, and Xwayland paces games by exactly those callbacks. This only matters with a recording, screen sharing or a mirrored screen running. Wine's Wayland driver would give real presentation feedback and HDR, but only GE-Proton's launch script offers a switch for it. The base sets no DXVK, VKD3D-Proton or Proton variable for games. Its Steam wrapper does allow up to 16 shader worker threads, which should be measured. No game, KWin or Xwayland was run; the only things run were arithmetic, patch checks and package-list queries.

## Summary of the second reading

We found no invented source: every commit, tag, CVE number and file we opened exists. Five findings hold (XWL-02, 04, 07, 08, 10) and five need corrections (XWL-01, 03, 05, 06, 09). None is refuted outright.

Main corrections:
- **XWL-01:** The withdrawn Xwayland candidate is real and should be replaced. The simplest repair was missed: Terra's own 24.1.15, with the same three patches, is in the repository the base already uses. Version 26.1.0 is in neither Terra repository we read. Two of the seven flaws are described for 32-bit servers only.
- **XWL-03:** The claim that Fossilize sets no processor priority came from too narrow a search. The library that starts the shader work sets nice 19, batch scheduling and idle disk priority. This makes the finding much weaker.
- **XWL-05:** Both KWin repairs described as missing are already in 6.8.4, as b145d8b508 and 269b4f42b3. Leaving the setting alone is still right.
- **XWL-06 and XWL-09:** They describe DXVK 3.2.1. Valve's stable Proton 11.0-3 ships a much older DXVK and VKD3D-Proton, so test runs must record the Proton version.

For stutter itself, nothing in this layer is a shown cause. XWL-02 is a real defect, but it matters only while recording, sharing or mirroring, and KDE lists it as fixed in 6.8.5. The most useful new lead is Xwayland's copy path, which can pace a game by a 17 ms timer when its picture cannot be flipped. Whether any game on the development PC takes that path is unknown.

Nothing was measured on the development PC. We ran only patch dry runs, package-list queries, arithmetic and the base's own mode-timing library. We could not confirm how Steam starts its shader work, whether Proton's Wine passes the present timing extension on, or the contents of the newer Bazzite release (GitHub's release query returned nothing usable). Since then Bazzite 45.20261228 was compared with the base that was read here ([E-1105](../fixes/base-45.20261228/README.md)). For some minutes of this reading the machine it ran on could start no new process, and git calls failed during that time; the failed calls were repeated afterward.

## Findings

### XWL-01: The base is stuck on a withdrawn Xwayland release candidate with seven published security flaws

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** terra-xorg-x11-server-Xwayland 26.0.99.903-1.fc45, built 2026-10-08 (the package list of the base, read from its package database; the binary `/usr/bin/Xwayland` of the base carries the same build id). It is xserver tag xwayland-26.0.99.903, commit c9d663063, release candidate 3 of 26.1.0. The base 45.20261228, which `dev` has since E-1105, carries the same package.
- **Sources:**
  - READ terra origin/f45: 6e7900181f added it on 2026-10-08 10:55 UTC with 26.0.99.903; 72e3a039b8 set 24.1.13 at 13:50 UTC the same day; 4b5e900a0b set 24.1.15 on 2026-11-23
  - READ package list of repos.fyralabs.com/terra45-extras (2026-12-28): offers both 24.1.15-1.fc45 and 26.0.99.903-1.fc45 with epoch 0
  - READ Bazzite's repository, build_files/bazzite/05-valve-patches.sh: 'dnf5 swap --repo terra-extras xorg-x11-server-Xwayland terra-xorg-x11-server-Xwayland' without a version, then a versionlock
  - INFERRED: dnf takes the higher number, so the withdrawn candidate wins on every build
  - READ https://lists.x.org/archives/xorg-announce/2026-November/003761.html and 003762.html: CVE-2026-109092, -109093, -109094, -109095, -109096, -109903 and -109904 are fixed in 24.1.15 and 26.0.99.904
  - READ Bodhi: Fedora 45 stable has xorg-x11-server-Xwayland-24.1.15-1.fc45 as a security update since 2026-11-10
  - READ xserver: 26.1.0 also has b5c319a6e and c108b128c (use after free, which crashes Xwayland, when a program draws into a window whose pixmap is a Present buffer)
- **Upstream:** Final release 26.1.0 on 2026-12-16 (582cdc638). Security fixes first in 24.1.15 and 26.0.99.904 (2026-11-10). hw/xwayland/xwayland-present.c is unchanged between 26.0.99.903 and 26.1.0.
- **Applies to:** Every TGOS PC, including the development PC.
- **Expected effect:** No gain in frame times expected (the present code is the same). It closes known flaws and one crash that would end Steam and the game.
- **Proposed step:** Record a known issue. Then, in order of preference: (1) the maintainer reports to Terra and Bazzite that the old 26.0.99.903 package must leave terra45-extras, or be replaced by 26.1.0; (2) until then TGOS puts Fedora's signed 24.1.15, or a build of 26.1.0, into the image and adds a build check that refuses an Xwayland older than the fixes. Option 2 with Fedora's package loses Terra's three patches (two for Steam's window, one for the mouse warp). Terra's current patch 2 does not apply to 26.1.0 (`git apply --check`, run for this reading; its output was not kept, so this is reported, not recorded).
- **Measurement:** Cloud container or VM: read the version, start Xwayland under a compositor without a screen, run the project's X11 tests. On a PC: `bench/gameperf.py` A/A-style comparison with 'no difference found' as the wanted result; needs a restart into the new image.
- **Security:** Improves security. No protected parameter is touched.
- **Correction by the second reader:** The core is right: the base has a replaced release candidate without the November fixes. Three corrections. (1) The advisory describes two of the seven flaws, CVE-2026-109904 and CVE-2026-109094, as size overflows on 32-bit servers, so 'seven open flaws on TGOS' overstates it; five are not limited in that way. (2) Fedora's update became stable on 2026-11-12, not 2026-11-10. (3) The finding misses the simplest repair: Terra's own 24.1.15-1.fc45, with Terra's patches, is in the same repository the base already uses. 26.1.0 is in neither of the two Terra repositories read here, so 'replace it by 26.1.0' means a new build with a changed patch 2.
- **The second reader on the step:** Sound in direction, but change the order. First choice for TGOS: Terra's signed 24.1.15-1.fc45, named by exact version, which keeps the three patches. The image build has no network by design, so the package must be fetched beforehand with a checksum, as packaging/apps/fetch.sh does, and the base's versionlock must be handled. In parallel the maintainer can ask Bazzite to name the version or Terra to remove the old package (rule 6: only the maintainer files it). The version differs from the candidate in about 20 files of hw/xwayland, so test input, clipboard and Steam's window, not only frame times. An A/A-style run that finds no difference is the right check. No invariant is weakened.
- **What the second reader opened:**
  - the base's /usr/bin/Xwayland: the build id says 'terra-xorg-x11-server-Xwayland 26.0.99.903-1.fc45'; the package list of the base agrees
  - xserver's repository: tag xwayland-26.0.99.903 is c9d663063; xwayland-present.c has no change up to xwayland-26.1.0 (582cdc638, 2026-12-16); b5c319a6e and c108b128c came after .903, and the message of b5c319a6e carries a use-after-free trace that ends in a crash of Xwayland
  - Terra's package sources: 6e7900181f, 72e3a039b8 and 4b5e900a0b exist with the dates given; the f45 spec at 24.1.15 still lists all three patches
  - Package list of terra45-extras (downloaded for this reading): 24.1.15-1.fc45 and 26.0.99.903-1.fc45, both epoch 0
  - Package list of terrarawhide-extras (downloaded for this reading): 24.1.15 and 26.0.99.903, no 26.1.0, although the rawhide spec says 26.1.0
  - Bazzite's repository, build_files/bazzite/05-valve-patches.sh: swap without a version, then a versionlock
  - https://lists.x.org/archives/xorg-announce/2026-November/003759.html, 003761.html, 003762.html: the seven CVE numbers are right
  - Bodhi: xorg-x11-server-Xwayland-24.1.15-1.fc45, security, submitted 2026-11-10, stable 2026-11-12
  - RAN patch --dry-run: Terra's present f45 patch 2 applies to 24.1.15 and not to 26.1.0 (the output was not kept: reported, not recorded)

### XWL-02: Xwayland paces games only by frame callbacks, and KWin 6.8.4 sends them twice when a second view shows the window

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** carry a patch. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** KWin 6.8.4-3 without 5745d8f3. In v6.8.4 src/scene/surfaceitem_wayland.cpp handleFramePainted() calls frameRendered() for every view, but clears the fifo barrier and sends presentation feedback only for the primary view.
- **Sources:**
  - READ kwin v6.8.4 src/scene/surfaceitem_wayland.cpp, handleFramePainted(), with a TODO that names the gap
  - READ kwin 5745d8f3f6 (2026-12-18, Plasma/6.8): 'ensures we don't send duplicate frame callbacks for mirrored screens, screencasting etc', BUG 498628
  - READ xserver xwayland-26.0.99.903 hw/xwayland/xwayland-present.c: xwl_present_frame_callback() raises the frame counter and completes the pending synchronous flip
  - READ mesa-26.3.2 src/vulkan/wsi/wsi_common_x11.c: in FIFO mode the next present is sent only after Complete of the last one
  - INFERRED: with recording, screen sharing or a mirrored screen, an X11 game with vsync on gets too many callbacks and an uneven pace; clients that use fifo-v1 are not hit by this
- **Upstream:** 5745d8f3f6 on origin/Plasma/6.8 after v6.8.4; not in any tag that was read.
- **Applies to:** All vendors, X11 games with vsync on while a second view of the window exists. On the development PC only while a screen recording, sharing or mirroring runs.
- **Expected effect:** More even frames in that situation; nothing without a second view. Medium certainty.
- **Proposed step:** Take 5745d8f3f6 with the other KWin repairs that are on the 6.8 branch after 6.8.4 (KWIN-02 and KWIN-03 in [kwin.md](kwin.md)), or the first base with a KWin release that has it. This finding adds the reason why Proton games in particular depend on it.
- **Measurement:** Container: KWin on its virtual output with Xwayland and a FIFO test program, count Complete events per refresh with and without a screencast. PC: gameperf.py with vsync on and a recording running; needs a restart of the session.
- **Security:** none
- **Correction by the second reader:** Nothing wrong. To add: KDE's bug entry names 6.8.5 as the fixed version, so the repair arrives with the next KWin point release. Fedora's 6.8.4-3 already has 610e4f3b, which keeps a screencast from being chosen as the primary view; 5745d8f3f6 builds on that choice. The effect on X11 games is concluded from the code, not observed. It does not explain stutter without a recording, sharing or mirroring.
- **The second reader on the step:** Sound. Waiting for a base with KWin 6.8.5 is cheaper than carrying a patch. The container test (count Complete events per refresh with and without a screencast) can show the effect. gameperf.py alone can mislead here, because doubled callbacks look like a higher frame rate; count presents per refresh. No security effect.
- **What the second reader opened:**
  - kwin v6.8.4 src/scene/surfaceitem_wayland.cpp:283-306: frameRendered() runs for every view, feedback and clearFifoBarrier() only for the primary view, with the TODO
  - git show 5745d8f3f6: changes exactly this; in no tag, on origin/Plasma/6.8 only
  - KDE bug 498628 (REST): 'Framerate Doubling in Bursts when mirroring screens', RESOLVED FIXED, fixed in 6.8.5
  - Fedora's package source of KWin, kwin.spec: only one patch, 610e4f3b; its git log shows that 6.8.4-4 changes package metadata only
  - xserver xwayland-26.0.99.903 xwayland-present.c:573-583: the frame callback raises the counter
  - mesa-26.3.2 wsi_common_x11.c, x11_manage_present_queue(): in FIFO mode it waits for Complete before the next present

### XWL-03: The Steam wrapper allows up to 16 background shader threads

- **Kind:** a cost that TGOS itself adds. **Proposed:** measure before any change. **Certainty of the first reader:** low. **Second reading: right in part.**
- **What TGOS ships:** the base's /usr/bin/bazzite-steam appends 'unShaderBackgroundProcessingThreads N' to steam_dev.cfg, where N is the number of processors minus 2, at most 16. It is written once, if the line is missing.
- **Sources:**
  - READ the base's /usr/bin/bazzite-steam, section 'Multithreading precaching'
  - READ the base's /usr/share/applications/steam.desktop: starts bazzite-steam
  - READ ValveSoftware/Fossilize 556da9f cli/fossilize_replay_linux.hpp:737-772: holds back on disk pressure and written pages; a search of cli/ found no call that sets processor priority
  - READ: no mention in the repository's `docs/` or `image/`
  - NOT SHOWN: whether Steam pauses this work while a game runs (Steam's client is closed source; no source was found)
- **Upstream:** The wrapper is Bazzite's; nothing newer found that changes this.
- **Applies to:** All PCs that start Steam from the menu. On the development PC only if background processing of shaders is on in Steam and runs during a game.
- **Expected effect:** If such work overlaps with a game it can take processor time and cause stutter; if Steam pauses it, nothing. Unknown.
- **Proposed step:** First check on the development PC whether fossilize_replay processes run while a game runs. Only if they do, limit the threads or give that work a low processor weight in the image.
- **Measurement:** PC: list fossilize_replay processes and their processor use during a game (read only), then gameperf.py with the setting at the present value and at 4; needs a restart of Steam.
- **Security:** none
- **Correction by the second reader:** The evidence 'no call that sets processor priority' is misleading. The search covered cli/ only. The library file that starts the replayer sets nice 19, SCHED_BATCH and idle disk priority, and its comment gives less impact on games as a reason. So if Steam starts the replayer through this library with its defaults, which was not shown because Steam's client is closed source, the work already runs at the lowest normal priority. The remaining risk is shared caches, memory bandwidth, heat and power limits, which is much smaller than the finding suggests.
- **The second reader on the step:** 'Give that work a low processor weight' is probably already done and should be dropped. The first step is right and enough: on the development PC, read only, see whether fossilize_replay runs during a game and with which nice value and policy (ps -eo pid,ni,cls,psr,pcpu,comm). Change the thread count only if it runs then and a gameperf.py comparison shows a difference.
- **What the second reader opened:**
  - the base's /usr/bin/bazzite-steam: writes unShaderBackgroundProcessingThreads with nproc-2, clamped to 1..16, only when the line is missing
  - the base's /usr/share/applications/steam.desktop starts bazzite-steam
  - ValveSoftware/Fossilize at 556da9f, fossilize_external_replayer_linux.hpp:768-800: 'Replayer should have idle priority', then nice(19), SCHED_BATCH and idle disk priority, unless disable_rate_limiter is set
  - Same file, create_low_priority_autogroup(): the replayer gets its own session and scheduling group
  - cli/fossilize_replay_linux.hpp: accepts RUNNING_TARGET, so the caller can change the number of running processes

### XWL-04: Wine's Wayland driver would give real presentation feedback and HDR, but only GE-Proton offers a switch

- **Kind:** a default worth a second look. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** TGOS ships no Proton. Valve's Proton uses the X11 driver first. Lutris 0.5.23 in the base sets PROTON_ENABLE_WAYLAND only when the person picks Wayland, and PROTON_ENABLE_HDR only on top of it.
- **Sources:**
  - READ ValveSoftware/wine at 99e19772 and 957ac7cf, programs/explorer/desktop.c:43: default_driver is 'mac,x11,wayland'
  - READ ValveSoftware/Proton proton-11.0-3 and experimental-11.0-20261221, file proton: no Wayland or HDR switch
  - READ GE-Proton11-20 proton:2654-2684 and 2938-2985, README 478-584: PROTON_ENABLE_WAYLAND=1 selects the driver, HDR is then detected, PROTON_ENABLE_HDR is no longer needed, PROTON_FORCE_HDR=1 exists for KDE when SDR white equals the peak
  - READ mesa-26.3.2 wsi_common_x11.c: offers only VK_COLOR_SPACE_SRGB_NONLINEAR_KHR on X11, so no HDR through plain Xwayland
  - READ mesa-26.3.2 wsi_common_x11.c, present-timing capabilities: on Xwayland only the 'dequeued' stage and no absolute times; the Wayland code binds presentation-time, fifo and commit-timing
  - READ the base's /usr/lib/python3.15/site-packages/lutris/runners/wine.py, get_env()
- **Upstream:** GE-Proton11-20 of 2026-12-25 has it. Nothing found in Valve's script.
- **Applies to:** All vendors, games run with GE-Proton. On the development PC (HDR on) an HDR game picture without gamescope is possible only this way.
- **Expected effect:** Could avoid Xwayland's extra step and its callback-only timing. Whether it helps frame times is not known; it can also bring input and overlay problems.
- **Proposed step:** Do not set it for all games. Offer it as a test on the development PC for one game with GE-Proton, and document it as a per-game option if it wins.
- **Measurement:** PC: gameperf.py --variant with PROTON_ENABLE_WAYLAND=1 against unset, same game, GE-Proton, monitor connected; no restart needed.
- **Security:** none
- **Correction by the second reader:** Nothing wrong in what was checked. Two details from GE-Proton's script matter for the test: setting PROTON_ENABLE_HDR to 0 switches HDR off (DXVK_NO_HDR=1), and with Wayland on it also loads its own layers for the Steam overlay and for HDR colors. A comparison therefore measures the driver plus these layers. Whether it helps frame times is open, as the finding says.
- **The second reader on the step:** Sound: one game, GE-Proton, same version in both runs, nothing set globally. Compare SDR with SDR first, because switching the driver also turns HDR on for games that support it, and that changes KWin's path. Screen-side timing should come from a frame recorder (`bench/screenpace.py`, not in `dev` yet), not only from MangoHud.
- **What the second reader opened:**
  - ValveSoftware/wine 957ac7cf and 99e19772 programs/explorer/desktop.c:43 (raw file): default_driver is 'mac,x11,wayland'
  - ValveSoftware/Proton, tags proton-11.0-3 and experimental-11.0-20261221, file proton: no Wayland driver switch and no HDR switch
  - GE-Proton's repository, tag GE-Proton11-20, file proton:2654-2684, 2938-2950, 2982-3062: the switches exist as described; HDR is detected without a flag
  - mesa-26.3.2 wsi_common_x11.c:1072 and 1098: only VK_COLOR_SPACE_SRGB_NONLINEAR_KHR; 919-955: relative timing and the 'dequeued' stage only on Xwayland
  - the base's /usr/lib/python3.15/site-packages/lutris/runners/wine.py: sets the two variables only when chosen

### XWL-05: Commit timing is off in KWin 6.8.4 and must stay off there

- **Kind:** a default worth a second look. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** v6.8.4 src/wayland_server.cpp:500 creates the commit-timing protocol only if KWIN_WAYLAND_SUPPORT_COMMIT_TIMING_V1 is set. Neither the base nor TGOS sets it.
- **Sources:**
  - READ kwin v6.8.4 and origin/Plasma/6.8 src/wayland_server.cpp:500: value_or(false)
  - READ kwin origin/master src/wayland_server.cpp:499: value_or(true)
  - READ kwin 179a5225c0: progressing it on all views could cause 'doubling the frame rate (with fifo)' and 'stutter (with commit timing)'
  - READ kwin eef007215d: avoids repaints for blocked timed commits
  - READ Xwayland 26.0.99.903 xwayland-screen.c does not bind commit-timing, so Proton games on X11 cannot use it
- **Upstream:** On by default on KWin master, after 179a5225c0 and eef007215d. No release tag with it was found.
- **Applies to:** Native Wayland programs on all vendors; no effect on X11 games on the development PC.
- **Expected effect:** None for X11 games. Turning it on early risks stutter.
- **Proposed step:** Do not set the variable on 6.8.x. It arrives by itself with the next KWin feature release.
- **Measurement:** None needed.
- **Security:** none
- **Correction by the second reader:** The default is right, but the reason given is wrong. The finding presents 179a5225c0 and eef007215d as repairs that master has and 6.8.4 lacks. Both were carried back and are in v6.8.4 as b145d8b508 and 269b4f42b3. So 6.8.4 has these repairs and still keeps the protocol off; the source read here does not say why. 'Turning it on early risks stutter' is not supported by those two commits.
- **The second reader on the step:** Doing nothing is still right: it is upstream's default for 6.8, X11 games do not use it, and no measurement supports a change. Reword 'must stay off' to 'leave at upstream's default', and drop the claim that repairs are missing.
- **What the second reader opened:**
  - kwin v6.8.4 and origin/Plasma/6.8 src/wayland_server.cpp:500: value_or(false); origin/master:499: value_or(true)
  - git log v6.8.4 --grep: b145d8b508 'scene: only progress fifo and commit timing on one SceneView' and 269b4f42b3 'scene: Avoid repainting for blocked timed commits' are ancestors of v6.8.4
  - xserver xwayland-26.0.99.903 xwayland-screen.c: does not bind commit-timing

### XWL-06: Protocol gaps between KWin, Xwayland and Mesa

- **Kind:** something nobody has measured. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** KWin 6.8.4 offers tearing-control, presentation-time, fifo, content-type, color-management, fractional-scale, xwayland-shell and, where the device supports it, linux-drm-syncobj. Xwayland uses only tearing-control, syncobj, viewporter, xwayland-shell and dmabuf of the ones that matter here (fractional-scale only for a whole desktop in a window).
- **Sources:**
  - READ kwin v6.8.4 src/wayland_server.cpp:320-502 and 855
  - READ xserver xwayland-26.0.99.903 hw/xwayland/xwayland-screen.c:525-599 and a search of hw/xwayland: no presentation-time, fifo, commit-timing, color-management or content-type
  - READ mesa-26.3.2 src/vulkan/wsi/wsi_common_wayland.c:1507-1553: binds presentation-time, tearing-control, fifo, commit-timing, color-manager and syncobj; content-type was not found
  - READ doitsujin/dxvk v3.2.1 src/dxvk/dxvk_presenter.cpp:2163-2180: in FIFO modes the frame latency waits for the present to complete, which on Xwayland is the frame callback
  - INFERRED: a tool that reads frame times or display times inside an X11 game does not see when the picture really reached the screen
- **Upstream:** No change to this on xserver main up to 2026-12-23.
- **Applies to:** All vendors, every Proton game through Xwayland, including the development PC.
- **Expected effect:** No direct change. It explains why MangoHud numbers can look even while the screen is not.
- **Proposed step:** Say in docs/game-performance-measurement.md that frame logs of X11 games do not show display times, and that evenness on the screen needs a measurement in KWin or in the kernel (page-flip events).
- **Measurement:** PC: record the kernel's page-flip events next to the MangoHud log of the same run.
- **Security:** none
- **Correction by the second reader:** The protocol list is right. The DXVK part is incomplete: v3.2.1 also asks Mesa for timed presents, and on Xwayland Mesa answers with relative timing based on the frame callback. That applies to Proton Experimental and GE-Proton11-20 (both pin dxvk 104cf5c7). Stable Proton 11.0-3 has an older DXVK without it. 'It explains why MangoHud numbers can look even while the screen is not' is a plausible conclusion, not something the sources show.
- **The second reader on the step:** The documentation change is sound. It should point to the frame recorder, not propose another recording method. Such a recorder should capture, per game frame, the commit from Xwayland, KWin's page flip and whether the frame was scanned out directly.
- **What the second reader opened:**
  - kwin v6.8.4 src/wayland_server.cpp:323-500 and 826-860: the protocols are offered as listed, syncobj when the device supports it
  - mesa-26.3.2 wsi_common_wayland.c:1507-1551: binds the protocols listed; no content-type
  - doitsujin/dxvk v3.2.1 dxvk_presenter.cpp:222-262, 828-856 and 2161-2187: also uses VK_EXT_present_timing when the driver offers it
  - mesa-26.3.2 radv_physical_device.c:910 and 1637: RADV offers EXT_present_timing
  - ValveSoftware/Proton tag proton-11.0-3 pins dxvk 4ea31ab2 (v2.7.1-504), whose presenter only has the present-wait path

### XWL-07: Scale 1.75 at 3840x2160 gives the game the full resolution, just barely

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** KWin 6.8.4 with XwaylandClientsScale at its default of true. No override exists in the base's /etc/xdg or in TGOS.
- **Sources:**
  - READ kwin v6.8.4 src/workspace.cpp:668-680 updateXwaylandScale(), src/utils/xcbutils.cpp:536-543 toXNative(), src/x11window.cpp:3777 fullscreenMonitorsArea()
  - RAN [`calc.py`](xwayland/calc.py) (arithmetic only; its output was not kept, and the script prints it again): 2194x1234 logical becomes 3839.5x2159.5, which rounds up to 3840x2160; 170 % gives 3840x2161 and 180 % gives 3839x2160
  - READ kwin v6.8.4 src/scene/workspacescene.cpp (mapToDevice, isCandidate) and src/compositor.cpp (mapItemToOutputDeviceCoordinates)
  - INFERRED: the picture maps to the full 3840x2160 rectangle, so the scale does not stop direct scanout. Color handling with HDR on is another matter and was not judged here
  - READ https://bugs.kde.org/rest/bug/530267: CONFIRMED, no fix named; no matching commit on Plasma/6.8 or master
- **Upstream:** Bug 530267 is open on 2026-12-28.
- **Applies to:** The development PC is not hit. Other PCs are, for example 1440p at 150 % (KI-190).
- **Expected effect:** None on the development PC. A single monitor at position 0,0 was assumed.
- **Proposed step:** Nothing for the development PC. KI-190 and its drafted fix stay as they are.
- **Measurement:** PC, read only: xdotool or xwininfo on a full-screen game shows 3840x2160.
- **Security:** none
- **Correction by the second reader:** Nothing wrong for the development PC. To add: Bazzite's Deck images do set XwaylandClientsScale=false. There an X11 program sees the smaller logical size and KWin enlarges the picture. TGOS is not built on them, but nobody should copy that file. The geometry result does not show that direct scanout happens; size is only one condition.
- **The second reader on the step:** No action is right. The read-only check with xwininfo is good and costs nothing.
- **What the second reader opened:**
  - kwin v6.8.4 src/workspace.cpp:668-680, src/utils/xcbutils.cpp:536-543, src/x11window.cpp setFullScreen() and fullscreenMonitorsArea(), src/wayland/xdgoutput_v1.cpp:189-199: rounding as described; the screen size told to Xwayland uses the same rounding
  - RAN `calc.py`: 2194x1234 logical, 3839.5x2159.5, rounded to 3840x2160
  - the base's /etc/xdg/kdeglobals and kde-settings: no XwaylandClientsScale; none in the repository's `image/`
  - Bazzite's repository, spec_files/steamdeck-kde-presets: kdeglobals.patch sets XwaylandClientsScale=false, but only the Deck package applies it; the desktop package, which is in this base, does not
  - KDE bug 530267 (REST): CONFIRMED, no fixed version
  - docs/known-issues.md KI-190: already names 175 % as a scale that fits

### XWL-08: The refresh rate at 4K 240 Hz does not overflow

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** Xwayland 26.0.99.903, hw/xwayland/xwayland-cvt.c with a 32-bit pixel clock in Hz.
- **Sources:**
  - READ xserver xwayland-26.0.99.903 hw/xwayland/xwayland-cvt.c
  - RAN `calc.py` (its own copy of the CVT formula): 3840x2160 at 240 Hz needs 3253.25 MHz, the field holds 4294.97 MHz, and programs compute 239.977 Hz
  - The same formula gives 68 Hz for 4K at 360 Hz and 2.2 Hz for 5120x2160 at 240 Hz, as in docs/upstream/xwayland-refresh-rate.md
- **Upstream:** Not repaired: the listed changes to hw/xwayland up to main (2026-12-23) do not touch xwayland-cvt.c.
- **Applies to:** Not the development PC. Faster or wider monitors on any vendor (KI-221).
- **Expected effect:** None on the development PC.
- **Proposed step:** Nothing new. If TGOS ever builds its own Xwayland for XWL-01, include the drafted patch for KI-221.
- **Measurement:** PC, read only: xrandr shows 239.98.
- **Security:** none
- **Correction by the second reader:** Nothing wrong. This is a repeat of what KI-221 already states, now confirmed with the real library and not only with a copy of the formula.
- **The second reader on the step:** No action is right. If TGOS takes Terra's finished 24.1.15 package for XWL-01, the KI-221 patch cannot be added there; that needs a build of its own.
- **What the second reader opened:**
  - xserver xwayland-26.0.99.903 hw/xwayland/xwayland-cvt.c and xwayland-output.c:385-460
  - RAN a short script that calls libxcvt_gen_mode_info() of the base's own libxcvt.so.0 (the script was not kept, and neither was its output: reported, not recorded): 3840x2160 at 240 Hz gives 5440 x 2492 at 3253.25 MHz, seen as 239.977 Hz; 4K at 360 Hz is seen as 68.089 Hz; 5120x2160 at 240 Hz as 2.203 Hz
  - git log xwayland-26.0.99.903..origin/main for xwayland-cvt.c and xwayland-output.c: no repair of the overflow
  - docs/known-issues.md KI-221: already says '3840x2160 at 240 Hz is fine'

### XWL-09: DXVK and VKD3D-Proton: the image can only set environment variables, and none is worth setting blindly

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** The base sets no DXVK_, VKD3D_, PROTON_, RADV_ or MESA_ variable for games in /etc/environment, profile.d, environment.d or plasma-workspace/env.
- **Sources:**
  - READ dxvk v3.2.1 src/util/config/config.cpp, getUserConfig(): reads DXVK_CONFIG_FILE or dxvk.conf in the program's working directory, plus DXVK_CONFIG; there is no system-wide file
  - READ dxvk v3.2.1 pickPresentMode(): vsync off gives IMMEDIATE, then MAILBOX; vsync on gives FIFO; dxvk.tearFree changes that
  - READ dxvk v3.2.1 dxvk.conf: dxgi.maxFrameLatency 0 means the game's own value
  - READ vkd3d-proton v3.2 libs/vkd3d/swapchain.c: 3 frames by default; its comment says 2 made graphics cards clock down and was 'too risky' as a default; VKD3D_SWAPCHAIN_LATENCY_FRAMES overrides it
  - READ experimental-11.0-20261221 pins dxvk 104cf5c7 and vkd3d-proton f5210c14; no presenter change since dxvk v3.2.1 and no swapchain change since vkd3d-proton v3.2 was listed
- **Upstream:** Nothing newer found that changes pacing.
- **Applies to:** All vendors, including the development PC.
- **Expected effect:** Lower latency values can cost evenness; the defaults are chosen by the authors for pacing.
- **Proposed step:** Set nothing globally. For a stutter test on one game, compare dxvk.tearFree=True (MAILBOX, no tearing) with the default.
- **Measurement:** PC: gameperf.py --variant with DXVK_CONFIG='dxvk.tearFree = True' against unset; no restart needed.
- **Security:** none
- **Correction by the second reader:** The conclusion holds, but the finding describes the wrong versions for a player on Valve's stable Proton. Proton 11.0-3 has a much older presenter (DXVK v2.7.1-504) and VKD3D-Proton v3.0a-256. The present modes and the 3-frame default are the same there; present timing is not in that DXVK. The question about the latency sleep was left unanswered: in DXVK it is reached only through Reflex (VK_NV_low_latency2), there is no general switch.
- **The second reader on the step:** Setting nothing globally is right. The tearFree test is fine, but it is a choice between tearing and an extra wait, not a repair. Every such run must record the exact Proton version, because pacing code differs strongly between stable and Experimental. A comparison of Proton 11.0-3 with Experimental on the same game is at least as useful and needs no setting.
- **What the second reader opened:**
  - dxvk v3.2.1 src/util/config/config.cpp:1744-1788 and dxvk_presenter.cpp:1298-1326: as described
  - ValveSoftware/Proton: proton-11.0-3 pins dxvk 4ea31ab2 (git describe: v2.7.1-504) and vkd3d-proton b5cecb26 (v3.0a-256); experimental-11.0-20261221 and GE-Proton11-20 pin dxvk 104cf5c7 (v3.2.1-11) and vkd3d-proton f5210c14 (v3.2-4)
  - git diff --stat 4ea31ab2 104cf5c7: dxvk_presenter.cpp differs by 1081 lines (reported, not recorded: the output was not kept)
  - pickPresentMode() is the same in 4ea31ab2; vkd3d-proton b5cecb26 also has DEFAULT_FRAME_LATENCY 3 and VKD3D_SWAPCHAIN_LATENCY_FRAMES
  - vkd3d-proton v3.2 swapchain.c:1543-1563: the comment on 2 frames is there and says what is claimed
  - dxvk.conf at v3.2.1: the only latency setting for Reflex is dxvk.enableNvLowLatency2; no general latency sleep option
  - the base's /etc/dxvk-example.conf: every line is a comment, and no program reads it by itself

### XWL-10: What else reaches games from the Steam wrapper

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** bazzite-steam adds -system-composer when cardwire lists more than one graphics processor and none is NVIDIA, preloads libextest.so on Wayland, and sets __GL_CONSTANT_FRAME_RATE_HINT=3 only on NVIDIA images. steam.sh sets STEAM_FRAME_FORCE_CLOSE=1 and SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS=0.
- **Sources:**
  - READ the base's /usr/bin/bazzite-steam and the base's /etc/profile.d/steam.sh
  - READ the base's /usr/share/vulkan/implicit_layer.d: low latency layer, gamescope, vkBasalt, MangoHud and OBS capture each need their own enable variable
  - READ the base's /usr/lib/modules-load.d/ntsync.conf loads ntsync; the Proton READMEs name PROTON_NO_NTSYNC as the switch against it
  - INFERRED: the development PC has two graphics processors, so its Steam gets -system-composer; that concerns Steam's own windows
- **Upstream:** Nothing newer found.
- **Applies to:** All PCs. The -system-composer part very likely applies to the development PC.
- **Expected effect:** No cost for frame times found in the files.
- **Proposed step:** Nothing. Heroic is not in the base's program folder, so nothing is set for it.
- **Measurement:** None needed.
- **Security:** none
- **Correction by the second reader:** Nothing wrong in the files. One detail is missing: Mesa's device_select layer has no enable variable and is always loaded. Whether games inherit the libextest preload from Steam was not shown by either reading.
- **The second reader on the step:** No action is right.
- **What the second reader opened:**
  - the base's /usr/bin/bazzite-steam and the base's /etc/profile.d/steam.sh: as described
  - the base's /usr/share/vulkan/implicit_layer.d: MangoHud, gamescope and low latency layers need an enable variable; MESA_device_select is always on
  - the base's /etc/systemd/system/multi-user.target.wants/cardwired.service exists, so cardwire can answer
  - the base's /usr/lib/modules-load.d/ntsync.conf: loads ntsync
  - /etc/environment and environment.d in the base: only HOMEBREW_NO_AUTO_UPDATE and EDITOR

## What the second reader found in addition

### When Xwayland cannot flip a game's picture, it copies it, and pacing can fall back to a 17 ms timer

- **Sources:**
  - READ xserver xwayland-26.0.99.903 hw/xwayland/xwayland-present.c:52-57: 'When not flipping let Present copy with 60fps', TIMER_LEN_COPY 17, TIMER_LEN_FLIP 1000
  - READ same file, xwl_present_reset_timer(), lines 183-217: the 17 ms timer is used when no frame callback is pending for the window
  - READ same file, xwl_present_check_flip(), lines 729-805: no flip when the picture differs in size from the window, when child windows cover it, or when the window differs from its top-level window
  - READ mesa-26.3.2 src/vulkan/wsi/wsi_common_x11.c: FIFO mode waits for Complete before the next present
  - INFERRED: a game with vsync on that falls into the copy path costs an extra copy and can be paced near 60 per second on a 240 Hz monitor
- **Why it matters:** It is a concrete way for one game to be uneven while others are smooth, for example with a launcher window inside the game window or a size that does not match. It also rules out direct scanout of the game's own buffer. Whether any game on the development PC is in this path is not known.
- **Proposed step:** Measure first. Record for a stuttering game whether Present reports flip or copy (the mode field of PresentCompleteNotify, for example with a small X11 test client or xtrace on one game). No change to the image before that.

### A frame limit together with vsync makes Mesa sleep on Xwayland, with up to 3 ms of allowed error

- **Sources:**
  - READ mesa-26.3.2 src/vulkan/wsi/wsi_common_x11.c:2373-2500, x11_present_compute_target_msc(): on Xwayland it sleeps until the target time and allows an early present of up to 3 ms or a quarter of a refresh; the comment calls the pace of a frame there 'more floaty than X11'
  - READ same function: a target at or below one refresh interval is ignored, so a game at the full refresh rate is not affected
  - READ doitsujin/dxvk v3.2.1 dxvk_presenter.cpp:244-250 and 1484-1530: DXVK asks for relative timing in FIFO modes when a frame interval is set
  - READ dxvk.conf: DXVK's own limiter should not be used if MangoHud or gamescope can limit
  - NOT SHOWN: whether Wine in Proton Experimental passes the timing extension on to DXVK
- **Why it matters:** Frame limits below the refresh rate are common on a 240 Hz monitor. With newer Proton builds the limit may then be kept by a sleeping thread in Mesa, not by the display. A quarter of a refresh at 240 Hz is about 1 ms, so the error there is small but not zero.
- **Proposed step:** Write down the limiter in every test run. On the development PC compare with gameperf.py: no limit, a DXVK limit and a MangoHud limit at the same rate, vsync on, same Proton version. No restart is needed.

### Stable Proton and Proton Experimental have very different frame pacing code

- **Sources:**
  - READ ValveSoftware/Proton git ls-tree: proton-11.0-3 pins dxvk 4ea31ab2 (v2.7.1-504) and vkd3d-proton b5cecb26 (v3.0a-256)
  - READ experimental-11.0-20261221 and GE-Proton11-20: dxvk 104cf5c7 (v3.2.1-11) and vkd3d-proton f5210c14 (v3.2-4)
  - RAN git diff --stat between the two DXVK commits: 1081 changed lines in dxvk_presenter.cpp, and util_fps_limiter.cpp removed (reported, not recorded: the output was not kept)
- **Why it matters:** The Proton version may matter more for evenness than anything the image can set, and two runs with different Proton versions cannot be compared. Neither direction of the effect is known.
- **Proposed step:** Add the Proton version and its DXVK and VKD3D-Proton versions to the recorded data of each game run. Compare 11.0-3 with Experimental on one stuttering game with gameperf.py.

### Xwayland sits between game and KWin at normal processor priority, while KWin runs in real time

- **Sources:**
  - READ kwin v6.8.4 src/utils/realtime.cpp:17-23: KWin takes SCHED_RR with SCHED_RESET_ON_FORK, so programs it starts do not inherit it
  - READ kwin v6.8.4 src/xwayland/xwaylandlauncher.cpp:185-231: starts Xwayland as an ordinary child process; the search there found no scheduling call
  - INFERRED: when a game uses all processor threads, Xwayland can be delayed, and every X11 game's present and Complete event passes through it
- **Why it matters:** With vsync on, a late Xwayland delays the event that lets the game send its next picture. That could cause single late frames under full processor load. Not shown on any PC.
- **Proposed step:** Measure first: record scheduling delays of the Xwayland process during a game with a high processor load (perf sched or the kernel's sched trace events), and compare them with the late frames. Only if they match, consider a higher weight for it. Scheduling is read in [scheduling.md](scheduling.md), which has no finding on Xwayland's priority.

## Not covered by the first reading

- No game, KWin, Xwayland or Proton was run, and nothing was read from the development PC. Only arithmetic, `git apply --check` and package-list queries were run.
- Whether Steam pauses background shader work during a game: Steam's client is closed source, GitHub's issue search was refused, and one web search gave only page titles.
- Whether a full-screen SDR game is scanned out directly with HDR on: not read here; see KWIN-04 in [kwin.md](kwin.md). Only the geometry was checked.
- The issue and merge request pages of xserver and Mesa on gitlab.freedesktop.org: not opened ([why](../../docs/upstream/README.md#what-each-project-says-about-ai)).
- Terra's exact build log for the base's Xwayland; the patches were read from Terra's history of the same day.
- Whether Valve's Proton builds contain a working Wine Wayland driver that a registry setting could select.
- GE-Proton's own Wine patches for its Wayland driver, beyond its README and launch script.
- The umu-launcher program itself (a compiled file); only its start script and Lutris's use of it were read.
- Setups with several monitors of different scale; one monitor at position 0,0 was assumed.
