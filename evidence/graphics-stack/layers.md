# Vulkan layers, gamescope, MangoHud and the measuring tools: what was read (E-1106)

Part of the [record of the graphics path](README.md), which says how this was read and checked. Nothing here was measured on a graphics card unless a line says so.

**The base that was read.** This was read on 2026-12-28 against Bazzite 45.20261221 with Mesa 26.3.2, which was the base of `dev` then. Since [E-1105](../fixes/base-45.20261228/README.md) `dev` stands on Bazzite 45.20261228. Among the packages read for the record of the graphics path, the new base differs only in Mesa (26.3.3, twelve packages for x86_64 and i686) and `cardwire` (0.12.5); kernel 7.3.9-ogc1.1, KWin 6.8.4-3, Xwayland 26.0.99.903, gamescope 3.17.2 and `linux-firmware` 20261124 are the same. Where a line below says "the base", it means the base that was read; [docs/graphics-stack.md](../../docs/graphics-stack.md) has the state after the move.

## Summary of the first reading

Between a game and the driver, TGOS ships six kinds of Vulkan layer, and only Mesa's device select layer is loaded by default; no environment file in the base or in TGOS switches any other on, so the installed layers do not explain the reported stutter. The clearest missing repair is in Mesa 26.3.2, which the base that was read ships: RADV's own VK_AMD_anti_lag can run away and hold a game far below its speed for tens of seconds, repaired in 26.3.3, which Terra has packaged since 2026-12-24 and which `dev`'s base has since E-1105. The clearest default worth questioning is Bazzite's Steam wrapper, which sets Steam's shader worker count to nproc minus 2 (at most 16); the worker program limits itself by disk load only, not by processor or memory pressure. The project's measuring harness has a gap that matters for this investigation: MangoHud logs the time between present calls on the processor, not when a picture reached the screen, so uneven display by KWin stays invisible. KWin's own log (KWIN_LOG_PERFORMANCE_DATA=1) has the screen times, tearing and variable refresh per picture; bench/uiperf.py already reads it, gameperf.py does not. MangoHud's logging also draws an overlay and writes to disk on the presenting thread for each frame; the cost on a real PC is not measured. gamescope is Valve's 3.17.2 with changes for handheld panels, and Valve's two later releases contain nothing for pacing, HDR, VRR or tearing in nested mode. Nested gamescope cannot tear in either desktop backend. Bazzite's repository changed nothing for graphics between 45.20261221 and 45.20261228, and its recipes offer no scheduler or performance switch. Nothing here was measured on a PC with a graphics card.

## Summary of the second reading

We opened the cited sources for all eleven findings. Six are confirmed (01, 04, 05, 06, 09, 10), five are partly right (02, 03, 07, 08, 11), none is refuted outright.

The corrections that change what should be done:
- LAYER-08: the low latency layer v0.2.0 in the base is reported, in GE-Proton's patch texts, to hang the RX 9070 XT. The first reader proposed to measure it on a PC with a Radeon; that must not happen on the development PC.
- LAYER-02: MangoHud's log has no absolute time, `flips()` does not return vrr or tearing, and KWin's log has no column for direct scanout. A frame recorder (`bench/screenpace.py`, not in `dev` yet) already fills most of this gap.
- LAYER-07: `amdgpu_refresh_rate_track` counts refresh cycles, not pictures, so it cannot show stutter at a fixed refresh rate. `drm_vblank_event_delivered` is the right event.
- LAYER-11: Bazzite does offer switches named for performance (watchdog, PCIe power saving).
- LAYER-03: the source is right, but Steam can pause the workers, so whether they run beside a game is open.

LAYER-01 is right, but Mesa 26.3.3 leaves a second fault of the same Anti-Lag code: according to GE-Proton's measurements a game can stand still for about ten seconds after its window was hidden.

Nothing in this layer explains stutter in nearly every game. Anti-Lag concerns only games that switch it on, and the image's optional layers are off.

Not reached: GitHub's issue pages (they could not be opened when this was read; the hang reports are known only from GE-Proton's texts), the closed Steam client, and any run on a graphics card. The first reader's small write timing was not repeated.

## Findings

### LAYER-01: RADV's own Anti-Lag can run away and drop the frame rate for tens of seconds; repaired in Mesa 26.3.3

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** The base that was read ships Mesa 26.3.2-1.fc45 from Terra (the package list of the base, read from its package database). RADV implements VK_AMD_anti_lag itself in this version (src/amd/vulkan/radv_anti_lag.c), without the repair. `dev`'s base has 26.3.3-1.fc45 since E-1105 ([the packages that differ](../fixes/base-45.20261228/packages.tsv)).
- **Sources:**
  - READ: mesa commit 4fee582ed15 (2026-11-23, main), picked for 26.3.3 as 095f9492aad: the anti-lag sleep is counted as GPU frame time, 'the delay then runs away until the 100 ms cap, and the frame rate drops far below what the GPU can do'
  - READ: docs/relnotes/26.3.3.rst: 'radv: anti-lag runaway underpacing after a sudden GPU load change (60 -> 20 FPS for 20-50 s, GPU mostly idle)'
  - READ: git merge-base --is-ancestor: 4fee582ed15 is not in mesa-26.3.2; the cherry-pick is in mesa-26.3.2..mesa-26.3.3
  - READ: radv_device.c in mesa-26.3.2: the pacer is only created when the program enables the feature antiLag
- **Upstream:** 095f9492aad in mesa-26.3.3 (tagged 2026-12-21). Terra's spec has 26.3.3 since e56d916c10 (2026-12-24).
- **Applies to:** AMD cards with RADV, only in programs that enable VK_AMD_anti_lag and switch Anti-Lag on. Applies to the development PC (RX 9070 XT) in such games, not in nearly every game.
- **Expected effect:** Removes long phases of low frame rate in games with Anti-Lag on. High confidence for the defect, but it cannot explain stutter in games without Anti-Lag.
- **Proposed step:** Take Mesa 26.3.3 with the next base, or as a package update if the base is held; `dev` has it since E-1105, with Bazzite 45.20261228. On an image that still has 26.3.2, the test for the maintainer is to switch Anti-Lag off in the game's menu.
- **Measurement:** PC with a Radeon: a game with Anti-Lag on, the same scene with a sudden change of load, 5 runs each on 26.3.2 and 26.3.3 with bench/gameperf.py. Needs a restart into the other image; the groups run in two sessions.
- **Security:** none
- **Correction by the second reader:** The main-branch commit 4fee582ed15 is not an ancestor of mesa-26.3.3 either, so only the cherry-pick 095f9492aad may be used to test a build. 26.3.3 does not repair every fault of this pacer: the queue delay min_delay still has no upper limit there (see [what the second reader found in addition](#what-the-second-reader-found-in-addition)).
- **The second reader on the step:** Sound and without effect on security. The cheap first check is to switch Anti-Lag off in the game's menu. For the comparison, the scene must contain the sudden change of load, or both groups will look the same. A newer Mesa brings 313 commits, so a difference between the images is not proof for this one commit.
- **What the second reader opened:**
  - mesa clone: 095f9492aad and 4fee582ed15 both resolve. 095f9492aad is an ancestor of mesa-26.3.3 and not of mesa-26.3.2. The full diff of src/vulkan/runtime/vk_frame_pacer.c changes the frame time from the first-to-last span to the time any queue is busy.
  - mesa-26.3.2 src/amd/vulkan/radv_device.c line 1732: the pacer is created only with the feature antiLag. radv_anti_lag.c: it sleeps only in radv_AntiLagUpdateAMD while the mode is not OFF.
  - docs/relnotes/26.3.3.rst carries the quoted line (60 to 20 FPS for 20 to 50 s).
  - terra clone: e56d916c10 of 2026-12-24 bumps mesa.spec.
  - vkd3d-proton f5210c14 libs/vkd3d/device_vkd3d_ext.c lines 1537-1574: a D3D12 game's Anti-Lag calls go to vkAntiLagUpdateAMD unless VK_NV_low_latency2 is present. DXVK 104cf5c7: grep finds no Anti-Lag path.

### LAYER-02: The harness measures when a game hands over a picture, not when the picture reaches the screen

- **Kind:** something nobody has measured. **Proposed:** a change in TGOS. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** bench/gameperf.py reads only MangoHud's frame log. bench/uiperf.py already reads KWin's log of screen times, for the interface only.
- **Sources:**
  - READ: MangoHud v0.8.4 src/vulkan.cpp (before_present) and src/overlay.cpp (update_hud_info): frametime is the time between two entries into vkQueuePresentKHR, taken before the present is passed on
  - READ: kwin v6.8.4 src/core/renderloop.cpp lines 26 and 164-176: with KWIN_LOG_PERFORMANCE_DATA=1 KWin writes for each picture the target and real pageflip time, render start and end, safety margin, refresh duration, vrr, tearing and predicted render time
  - READ: bench/uiperf.py flips() and docs/interface-performance.md: the project already uses this log through ~/.config/environment.d and a new login
  - READ: grep: KWIN_LOG_PERFORMANCE_DATA is not in gameperf.py, tgosbench or docs/game-performance-measurement.md
  - INFERRED: a late or doubled picture in KWin does not show in MangoHud's log as long as the game keeps presenting evenly
- **Upstream:** Nothing newer needed; the log is in KWin 6.8.4.
- **Applies to:** All PCs on the KDE desktop, every vendor. Applies to the development PC, where the open question is composition against direct scanout with HDR on.
- **Expected effect:** No change to frame times itself. It makes uneven display visible, and says for each picture whether VRR or tearing was used.
- **Proposed step:** Add KWin's log as a second source to gameperf.py: reuse flips() from uiperf.py, cut the file to the game's time window (both use the monotonic clock), and report intervals between flips, late flips, and the share of pictures with vrr and tearing next to MangoHud's numbers.
- **Measurement:** Reader and window cutting: unit tests in this container with made-up logs. With a game: a PC with a graphics card, one new login with the variable set, then the usual 5 runs. No root needed.
- **Security:** none; needs neither debugfs nor tracing, so it works in Protected Gaming Mode
- **Correction by the second reader:** The gap is real, but the proposed repair is described wrongly in three places. (1) MangoHud's log holds no absolute monotonic time, only nanoseconds since the log started, so KWin's file cannot simply be cut to the game's window; the harness has to record a monotonic start itself or estimate it. (2) flips() cannot be reused as it is for the share of pictures with vrr and tearing. (3) KWin's file has no column for direct scanout, and it does not say whether a flip carried a new picture of the game. It therefore shows the effect of KWIN_DRM_USE_COLOR_PIPELINE=1 only indirectly, through render times and intervals.
- **The second reader on the step:** Do not build a second recorder: the frame recorder is being written for this purpose, and a second one would be double work. What is worth keeping is a small addition: KWin's log as the source that needs no root and that has the vrr and tearing flags. For tearing pictures its timestamps are not the flip's own time (see [what the second reader found in addition](#what-the-second-reader-found-in-addition)). No security impact.
- **What the second reader opened:**
  - MangoHud v0.8.4 src/vulkan.cpp (overlay_QueuePresentKHR, before_present) and src/overlay.cpp (update_hud_info): the frame time is taken before the present is passed on.
  - MangoHud v0.8.4 src/logging.cpp try_log(): elapsed = now - m_log_start. writeFileHeaders() writes no start time, and the file name holds local time in whole seconds.
  - kwin v6.8.4 src/core/renderloop.cpp lines 26 and 164-176: the CSV columns are as claimed.
  - bench/uiperf.py flips(): returns only pageflip times, merged over all screens; it does not return vrr or tearing.
  - kwin v6.8.4 src/compositor.cpp line 1026: a query of the total compositing time is added to each frame, so render start and end are filled also when nothing was composited.
  - the frame recorder, read on a branch of TGOS that is not in `dev`: it already records drm_vblank_event_delivered and the jobs of KWin on the card.
  - grep: KWIN_LOG_PERFORMANCE_DATA is not in gameperf.py or its document.

### LAYER-03: Steam gets up to 16 shader workers, and the worker program does not yield to a busy processor or to scarce memory

- **Kind:** a default worth a second look. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** /usr/bin/bazzite-steam appends 'unShaderBackgroundProcessingThreads N' to ~/.steam/steam/steam_dev.cfg if the line is missing; N = nproc - 2, at least 1, at most 16. TGOS leaves this as it is.
- **Sources:**
  - READ: usr/bin/bazzite-steam in the base; steam.desktop and Steam's autostart file call it
  - READ: bazzite commits b6ed1bd0 (2025-12-18) and 4be571a3 (2026-01-17)
  - READ: ValveSoftware/Fossilize 556da9f, cli/fossilize_replay_linux.hpp: --num-threads is the number of worker processes; manage_thrashing_behavior() looks at dirty pages and /proc/pressure/io only; grep finds no nice, setpriority or scheduler class in cli/
  - READ: the base's app.slice and session.slice both have CPUWeight=100
  - READ (titles in a web search only): Fossilize issue 312 'Overwatch 2 shader pre-cache: Fossilize processing reaches 22-23 GB RAM and triggers kernel OOM on AMD RADV'; steam-for-linux issue 13735 'single fossilize_replay worker reaches ~9 GB'
  - READ: https://forum.zorin.com/t/speeding-up-steam-shader-processing/50008: a poster in Zorin's forum reports 4 workers without the setting on 8 virtual processors, and that the line applies to foreground and background work
  - INFERRED: Steam's workers run in Steam's own unit and compete with the game's scope at equal weight
- **Upstream:** Nothing newer found: bazzite-steam has no later change to this in 45.20261228.
- **Applies to:** All vendors. Applies to the development PC (its processor count was not read here). Only when background processing of Vulkan shaders is on in Steam, or before a game starts.
- **Expected effect:** If workers run while a game runs, fewer of them or a low weight would remove processor and memory contention. Whether Steam pauses them during a game is not known, so the effect may be zero.
- **Proposed step:** First look on the development PC whether fossilize_replay runs while a game runs (ps and the Downloads switch in Steam). If it does, let TGOS's changed copy of bazzite-steam write a smaller number, or also limit it by memory (for example one worker for each 2 to 3 GB). The line is written only once, so existing accounts need their old line replaced.
- **Measurement:** PC with a graphics card: one game with a filled cache while Steam processes another game's shaders, 5 runs each with N as today and with a small N, bench/gameperf.py; no restart of the PC, only of Steam. Memory use of the workers can be read at the same time.
- **Security:** none
- **Correction by the second reader:** The script and the source of the worker are right. The title goes further than the evidence: Steam can pause or limit the workers through the control channel, and whether it does so while a game runs is in the closed client. The finding is therefore a default worth a look, not a shown cause. We did not open the two issues (GitHub's issue pages could not be opened when this was read) or the forum page, so memory use of 9 to 23 GB stays a reported title. On a first start the folder ~/.steam/steam may not exist yet, so the line may only be written at a later start (INFERRED).
- **Added on 2026-12-29:** "grep finds no nice, setpriority or scheduler class in cli/" is true and too narrow, as the second reading of the same matter from Xwayland's side found (XWL-03 in [xwayland.md](xwayland.md)). READ: Fossilize 556da9f `fossilize_external_replayer_linux.hpp` lines 769 to 797: the library that starts the replayer calls `nice(19)` and sets idle disk priority unless its rate limiter is disabled, and sets `SCHED_BATCH` always; its comment gives "less impact on games" as a reason. So if Steam starts the workers through this library with its defaults, which was not shown, they do yield to a busy processor, and the title of this finding goes too far there. What stays is memory, shared caches and heat.
- **The second reader on the step:** Looking first is right, and rule 5 allows it (read only, no restart). A lower CPUWeight for Steam's unit is less intrusive than fewer workers, because it costs nothing while no game runs; but the game's scope must be checked to lie outside that unit. Rewriting the line in existing accounts must not overwrite a number that the person chose. The load test starts heavy work beside a game, so on the development PC it needs the maintainer's agreement and the 8 GB limit of rule 5.
- **What the second reader opened:**
  - base usr/bin/bazzite-steam: threads = nproc - 2, clamped to 1..16, appended only if the setting is not in steam_dev.cfg. steam.desktop and the autostart file in etc/skel call this script.
  - bazzite commits b6ed1bd0 and 4be571a3 resolve with the claimed subjects and dates.
  - Fossilize 556da9f cli/fossilize_replay_linux.hpp: manage_thrashing_behavior() uses only the growth of dirty pages and /proc/pressure/io. grep finds no nice, setpriority, scheduler class or available-memory check in that file.
  - Same file, lines 840-934: workers are stopped with SIGSTOP when the target number falls, and Steam can send commands through control_fd.
  - base app.slice and session.slice: CPUWeight=100. TGOS's drop-ins for app-steam@.service and app-steam-.scope set only OOMPolicy and a Wants.

### LAYER-04: MangoHud writes to disk on the presenting thread for each frame and adds a drawing step to each picture

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** terra-mangohud 0.8.4; the harness uses fps_only,log_interval=0 (bench/tgosbench/capture.py, mangohud_config).
- **Sources:**
  - READ: MangoHud v0.8.4 src/logging.cpp: with log_interval=0 try_log() runs inside the present hook, adds to a growing vector, writes 16 values through an ofstream and calls flush() for each row
  - READ: src/vulkan.cpp: with the overlay on, each present gets an extra submission on the graphics queue that waits for the game's semaphore; the swapchain gets COLOR_ATTACHMENT usage
  - READ: src/fps_limiter.h: without fps_limit the limiter does nothing
  - MEASURED in this container; reported, not recorded, because the program and its output were not kept (4 shared cores, a small C++ loop of 200000 such rows with flush, two runs): median 3.2 us, 99.9th percentile 0.31 and 0.74 ms, maximum 11 and 16 ms. Other jobs shared the machine, so the tail is not that of a real PC
  - READ: DEVELOPMENT and docs/performance.md F6: no log is written with no_display
- **Upstream:** 567d7aa (2026-10-28, first in v0.8.5-rc1) starts autostart_log with no_display, so a run could log without drawing. c73f510 and af61207 (also v0.8.5-rc1) give the overlay a queue of its own. 0.8.5 is not released: rc2 is of 2026-12-22.
- **Applies to:** Every measurement with the harness, all vendors, the development PC too. Not normal play: MangoHud is not loaded unless asked for.
- **Expected effect:** By the timing above (reported, not recorded), the median cost is negligible at 240 fps (4.17 ms per frame). A rare slow write could look like a hitch of the game. Both groups of a comparison carry it, so comparisons stay fair.
- **Proposed step:** Put the log folder on a tmpfs (below XDG_RUNTIME_DIR) during a run and copy it out afterward; it holds about 100 bytes per frame. When 0.8.5 is in the base, use no_display. State in the document that frametime is the interval between present calls.
- **Measurement:** A/A comparison on a PC with a graphics card: KWin's log (LAYER-02) with and without MangoHud, 5 runs each, plus tmpfs against the disk. In this container only that logging still works with a software renderer.
- **Security:** none
- **Correction by the second reader:** We did not repeat the timing in the container. 0.8.5 removes the drawing with no_display, but not the write per frame.
- **The second reader on the step:** Sound. bench/tgosbench/capture.py passes output_folder, so a folder on a tmpfs is a small change. It must count toward the memory limit, which is small at about 100 bytes per frame. The A/A test with and without MangoHud needs a frame source outside MangoHud, for which the frame recorder is suited.
- **What the second reader opened:**
  - MangoHud v0.8.4 src/logging.cpp: writeToFile() writes 16 values and calls flush(); start_logging() starts a log thread only when log_interval is not 0.
  - src/overlay.cpp: with log_interval 0, logger->try_log() runs inside update_hud_info_with_frametime, thus before the present.
  - src/vulkan.cpp: lines 1048-1087 submit the overlay drawing, line 1599 adds COLOR_ATTACHMENT usage. src/fps_limiter.h: limit() returns at once without a limit.
  - 567d7aa, c73f510 and af61207 are contained in v0.8.5-rc1 and v0.8.5-rc2 only.
  - v0.8.5-rc2 src/logging.cpp record_frame(): with log_interval 0 the row is still written on the presenting thread, now under two locks.

### LAYER-05: No optional Vulkan layer is active in a game that Steam starts

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** usr/share/vulkan/implicit_layer.d: MangoHud (32 and 64 bit), gamescope WSI (32 and 64 bit), low_latency_layer (64 bit only), OBS vkcapture (32 and 64 bit), vkBasalt, and Mesa's device select. explicit_layer.d and /etc/vulkan are empty.
- **Sources:**
  - READ: the JSON files: all but Mesa's need an enabling variable: MANGOHUD, ENABLE_GAMESCOPE_WSI, LOW_LATENCY_LAYER, OBS_VKCAPTURE, ENABLE_VKBASALT, each =1. Each has a DISABLE_ variable
  - READ: VkLayer_MESA_device_select.json has only the off switch NODEVICE_SELECT=1, so it is loaded into every Vulkan program
  - READ: none of the switches is set in etc/environment, usr/lib/environment.d, etc/profile.d, bazzite-steam or TGOS's environment.d file
  - READ: gamescope 3.17.2 src/steamcompmgr.cpp line 10370 sets ENABLE_GAMESCOPE_WSI=1 for what it starts
  - INFERRED: device select orders the graphics cards when a program starts and has no part in a frame
- **Upstream:** nothing newer found
- **Applies to:** All PCs, including the development PC, unless the player sets a variable in the launch options.
- **Expected effect:** None; it rules these layers out as a cause of the reported stutter.
- **Proposed step:** None. A person's own ~/.config/environment.d or launch options can still switch one on, so a report about stutter should list these variables.
- **Measurement:** On any PC: VK_LOADER_DEBUG=layer with vkcube lists the loaded layers.
- **Security:** none
- **The second reader on the step:** No action is right. This covers the layers of the image only. Layers that Steam installs in the home folder are LAYER-06, and GE-Proton brings its own copies of the low latency layer and vkBasalt, which the same variables switch on.
- **What the second reader opened:**
  - All nine files in base usr/share/vulkan/implicit_layer.d read in full; explicit_layer.d and the folders of etc/vulkan are empty.
  - grep for the switches over etc, usr/bin, usr/libexec, usr/lib/environment.d, usr/lib/systemd and TGOS's image, src and packaging: only opt-in wrappers (mangohud, obs-gamecapture, scopebuddy) and documents.
  - mesa-26.3.2 src/vulkan/device-select-layer/device_select_layer.c: only instance creation, device enumeration and enumeration of device groups are hooked, no queue or present call.
  - gamescope 3.17.2-ogc1 src/steamcompmgr.cpp line 10370 sets ENABLE_GAMESCOPE_WSI.

### LAYER-06: Steam's overlay and shader layers come with the client, not with the image, and could not be read

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** low. **Second reading: confirmed.**
- **What TGOS ships:** steam 1.0.0.87 holds only the starter and a bootstrap archive.
- **Sources:**
  - READ: the file list of usr/lib/steam/bootstraplinux_ubuntu12_32.tar.xz has no name with overlay, vulkan, fossil or layer
  - READ: the package's file list: starter scripts, limits for open files, a desktop file, etc/profile.d/steam.sh
  - READ: bazzite-steam also preloads /usr/$LIB/extest/libextest.so on Wayland, which replaces XTest calls only (its exported XTestFake symbols)
  - INFERRED: extest costs nothing per frame
- **Upstream:** closed program, not checked
- **Applies to:** All PCs with Steam, including the development PC.
- **Expected effect:** Unknown. The overlay is the one hook that is in nearly every Steam game, so it is worth one test.
- **Proposed step:** Compare one game with Steam's overlay on and off. The image cannot preset it: the overlay, Steam Input, pre-caching, background processing and launch options are held by the client. An image can preset environment variables, steam_dev.cfg through the wrapper, and the limits of Steam's units.
- **Measurement:** PC with a graphics card: the overlay switch in the game's properties as the variable, 5 runs each, bench/gameperf.py with --setting overlay=on or off and KWin's log. No restart.
- **Security:** none
- **Correction by the second reader:** The finding says plainly that the overlay was not read, and we could not read it either. That it is in nearly every Steam game is general knowledge without a source here.
- **The second reader on the step:** The on/off comparison is cheap and safe. With MangoHud alone it can only show a change in the present intervals, so it should be judged with the frame recorder's screen times as well.
- **What the second reader opened:**
  - The listing of usr/lib/steam/bootstraplinux_ubuntu12_32.tar.xz has no name with overlay, vulkan, foss or layer.
  - readelf on usr/lib64/extest/libextest.so shows four exported functions, all XTestFake... (reported, not recorded: the output was not kept)
  - usr/bin/bazzite-steam sets LD_PRELOAD to extest on Wayland.

### LAYER-07: Kernel tracepoints give screen times without a layer, also in Protected Gaming Mode

- **Kind:** something nobody has measured. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** Kernel 7.3.9-ogc1 with CONFIG_EVENT_TRACING and CONFIG_FTRACE; tracefs is mounted on protected starts, debugfs is not.
- **Sources:**
  - READ: linux v7.3.9-ogc1 drivers/gpu/drm/drm_vblank.c line 1073: drm_vblank_event_delivered
  - READ: drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_irq.c, dm_vupdate_high_irq: amdgpu_refresh_rate_track fires at each vupdate with the frame's duration in ns
  - READ: image/files/usr/lib/systemd/system/sys-kernel-tracing.mount.d (D-129) and D-348: 'tracefs is another folder and stays'
  - READ: include/linux/security.h: LOCKDOWN_TRACEFS lies above LOCKDOWN_INTEGRITY_MAX, and data/protected-kargs.conf uses lockdown=integrity
  - READ: evidence/fixes/vram-full/tearing/trace.sh records with an instance of its own in tracefs
  - READ: wp_presentation (bench/tgosbench/wlframes.py) reports only on a client's own surface; gamescope --stats-path writes only fps= and focus=
- **Upstream:** nothing newer needed. MangoHud's rewrite collects VK_EXT_present_timing (a64cf50, 2026-10-27, on master), and Mesa 26.3.2 offers that extension on X11 and Wayland; grep finds no file logging in the rewrite.
- **Applies to:** amdgpu_refresh_rate_track: AMD cards only, so the development PC. drm_vblank_event_delivered: a tracepoint of the common DRM code.
- **Expected effect:** None on frame times. It is an independent check of KWin's log, and works for gamescope as compositor, where there is no KWin log.
- **Proposed step:** Name it in docs/game-performance-measurement.md as the second source, with trace.sh as the pattern. Use it where KWin's log is missing or in doubt.
- **Measurement:** On a PC with a Radeon: record both sources for 60 seconds of one game and compare the intervals. Needs root, no restart. The tracepoint for AMD cannot fire in the container.
- **Security:** none; uses tracefs as root, which Protected Gaming Mode already allows, and no debugfs
- **Correction by the second reader:** The two tracepoints do not measure the same thing. amdgpu_refresh_rate_track gives the length of each refresh cycle, whether or not a new picture was shown. At a fixed refresh rate it stays constant while a game drops pictures, so it cannot show stutter there; with variable refresh it also counts repeated refreshes. Only drm_vblank_event_delivered stands for a delivered picture. The proposed comparison of 'both sources' would fail with a fixed rate if the AMD tracepoint were used.
- **The second reader on the step:** Safe: root and tracefs only, no debugfs. Name drm_vblank_event_delivered as the source and the AMD tracepoint only as a check of what variable refresh does. The frame recorder already uses the right event, so the document should point to it.
- **What the second reader opened:**
  - linux v7.3.9-ogc1 drivers/gpu/drm/drm_vblank.c line 1073: trace_drm_vblank_event_delivered is in send_vblank_event.
  - amdgpu_dm_irq.c dm_vupdate_high_irq lines 2089-2130: amdgpu_refresh_rate_track is written at each vupdate, before the check whether a flip is pending.
  - amdgpu_dm_irq.c lines 2050-2085: on DCN the event of a normal flip is delivered from this handler once the flip has latched.
  - include/linux/security.h: LOCKDOWN_TRACEFS stands after LOCKDOWN_INTEGRITY_MAX. data/protected-kargs.conf has lockdown=integrity. The tracing mount drop-in is as cited. The base's kernel config has EVENT_TRACING and FTRACE.
  - evidence/fixes/vram-full/tearing/trace.sh uses its own instance and the clock mono.

### LAYER-08: The low latency layer is off by default; its use is Reflex on AMD and Intel, and it should stay off

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** vulkan-low-latency-layer 0.2.0-1.fc45, 64 bit only, opt-in with LOW_LATENCY_LAYER=1.
- **Sources:**
  - READ: low_latency_layer.json in the base has enable_environment LOW_LATENCY_LAYER=1; commit 80449dd made it opt-in
  - READ: README: offers VK_AMD_anti_lag, or with LOW_LATENCY_LAYER_REFLEX=1 VK_NV_low_latency2. For Proton it adds DXVK_CONFIG="dxgi.hideAmdGpu = True"; PROTON_FORCE_NVAPI and LOW_LATENCY_LAYER_SPOOF_NVIDIA break Proton's FSR 4 upgrade
  - READ: src/strategies/anti_lag/device_strategy.cc waits at the input stage until all tracked GPU work is done; src/delay_controller.cc keeps a frame cap by a busy wait with yield
  - INFERRED: with no queue of finished frames, a slow frame of the processor reaches the screen sooner, so it can lower latency and make pacing less even
  - READ: mesa b99595dedb8 deleted Mesa's anti-lag layer and 8b045fd2baa put the extension into RADV
- **Upstream:** One commit after v0.2.0 (3138b14), nothing for pacing.
- **Applies to:** Games with Reflex on AMD or Intel cards when the player sets the variables. Not active on the development PC by default.
- **Expected effect:** Lower input delay is claimed by the author's own benchmarks. No gain in evenness is to be expected.
- **Proposed step:** Do not switch it on for everybody. If a switch is ever offered, make it per game and for Reflex only, since RADV has Anti-Lag itself.
- **Measurement:** PC with a Radeon and a game with Reflex: variant A without, B with the variables, bench/gameperf.py for evenness. Input delay needs a camera or a light sensor.
- **Security:** none for the image. It presents an extension to the game that the driver lacks, and the SPOOF option reports a false graphics card; do not propose that option for games with anti-cheat.
- **Correction by the second reader:** The most important reason to leave it off is missing. According to GE-Proton's patch text, v0.2.0 hands its timestamp command buffers out again while the card may still execute them, and a RADV developer named this as the cause of the GPU hangs in the layer's issue 39 (RX 9060 XT, RX 9070 XT, RX 6800 XT). GE-Proton's own report is a lost device in Monster Hunter Wilds on an RX 9070 XT. That is the card of the development PC. Terra's package has no repair. 'Nothing for pacing' upstream is true, but it hides that this open fault has no upstream repair. We read this in GE-Proton's repository, not in the issue itself.
- **The second reader on the step:** Leaving it off is right. The proposed measurement of variant B must not be run on the development PC with the base's v0.2.0, because it risks a GPU hang; at most with GE-Proton's patched copy. A per-game switch should not be offered before the repair is in the package.
- **What the second reader opened:**
  - base low_latency_layer.json has enable_environment LOW_LATENCY_LAYER=1; commit 80449dd resolves; the README texts are as cited.
  - src/strategies/anti_lag/device_strategy.cc and src/delay_controller.cc: wait for all tracked work, then a loop with yield for a frame cap.
  - git: only 3138b14 lies after v0.2.0 on main.
  - terra vulkan-low-latency-layer.spec: v0.2.0 without any patch.
  - proton-ge patches/low_latency_layer/0003-Only-reuse-timestamp-command-buffers-once-their-subm.patch, message read in full.

### LAYER-09: gamescope is current for desktop use: Valve has repaired nothing for nested pacing, HDR, VRR or tearing since

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** terra-gamescope 3.17.2^1, from tag 3.17.2-ogc1 of the Open Gaming Collective, on top of Valve's 3.17.2 (6fc7970, 2026-12-13).
- **Sources:**
  - READ: git: 6fc7970 is an ancestor of 3.17.2-ogc1; the collective's changes are in DRMBackend.cpp, wlserver.cpp and main.cpp (panel orientation, touch gestures, --custom-refresh-rates, DRM leasing, an Ayaneo panel), and not in WaylandBackend.cpp, steamcompmgr.cpp or the layer
  - READ: Valve's 3.17.2..master: 11 commits, for window focus, ConfigureNotify and the server's own thread (f4e3e13)
  - READ: already in 3.17.2: 3521d6b (no cap with adaptive sync), 81146ca (nested -r on its own clock), 309eee7 (fixed refresh from about 240 Hz up), 7ed5e25 (BT.2100 descriptions)
  - READ: 3.17.2 WaylandBackend.cpp and SDLBackend.cpp: SupportsTearing() returns false
  - READ: Wayland_PresentationFeedback_Presented: nested VRR follows what the host compositor reports
- **Upstream:** 3.17.3 (87b52b0, 2026-12-18) and 3.17.4 (ee46987, 2026-12-22): focus repairs only.
- **Applies to:** All PCs, only when the player starts a game through gamescope. On the development PC only by choice.
- **Expected effect:** None from an update. gamescope in a window adds a compositor in front of KWin and cannot tear, so it is not a cure for stutter to recommend untested.
- **Proposed step:** None for the desktop; take newer versions with the base.
- **Measurement:** PC with a graphics card: the same game directly and through gamescope --adaptive-sync, judged with KWin's log. The harness has never been tried with gamescope as the command.
- **Security:** none
- **Correction by the second reader:** A detail: the move of the server to its own thread (f4e3e13) is on master only and in neither 3.17.3 nor 3.17.4. We did not open the presentation feedback function. Mesa 26.3.3 also repairs a race that was seen in Proton games under gamescope (see [what the second reader found in addition](#what-the-second-reader-found-in-addition)), so an update of Mesa does matter for gamescope users.
- **The second reader on the step:** No action is right. The optional measurement is allowed, but gamescope as the harness's command is untested, as the finding says.
- **What the second reader opened:**
  - gamescope-ogc: 6fc7970 is an ancestor of 3.17.2-ogc1. The diff touches DRMBackend.cpp, backend.h, gamescope_shared.h, main.cpp, main.hpp, wlserver.cpp, wlserver.hpp, a protocol file and a display script; not WaylandBackend.cpp or steamcompmgr.cpp.
  - gamescope: 11 commits without merges from 3.17.2 to master; 3.17.4 holds seven of them, all about focus and window state.
  - 3521d6b, 81146ca, 309eee7 and 7ed5e25 are ancestors of 3.17.2.
  - SupportsTearing() returns false in WaylandBackend.cpp and SDLBackend.cpp of 3.17.2-ogc1.

### LAYER-10: gamescope keeps cap_sys_nice, and what the console mode should know

- **Kind:** already right. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** /usr/bin/gamescope with cap_sys_nice=eip and /usr/bin/kwin_wayland with cap_sys_nice=ep; TGOS lists both as expected and does not change them. The base has no gamescope-session package.
- **Sources:**
  - READ: file capabilities in the base's package database (tag 5010); terra-gamescope.spec: %caps(cap_sys_nice=eip). The unpacked files hold no xattrs, so this is the package's record, not the file's
  - READ: image/build/root-programs.py lines 69-70
  - READ: gamescope src/Utils/Process.cpp uses nice(-20) and SCHED_RR
  - READ: src/steamcompmgr.cpp: tearing is held back while an overlay is visible and after a composited picture; the nested backends never tear
  - READ: the collective's own changes are in the DRM backend, which is the one a console mode uses
  - READ: usr/bin/scopebuddy takes LD_PRELOAD away from gamescope and gives it to the game only, to keep Steam's overlay working in nested mode
  - READ: usr/share/ublue-os/just/98-bazzite-htpc-auto-hdr.just switches HDR by content in gaming mode through an environment file
  - READ: docs/interface-performance.md names console mode as measured by uiperf.py
- **Upstream:** 3.17.3 and 3.17.4 repair window focus, which concerns a Steam session more than the desktop.
- **Applies to:** All PCs in a later console mode; not the desktop of the development PC today.
- **Expected effect:** None today.
- **Proposed step:** Tell the console mode's design: keep the capability, take at least 3.17.4, test the DRM backend with the collective's changes, and do not count on KWin's log there. uiperf.py and LAYER-02 need KWin, so use tracepoints (LAYER-07) in console mode.
- **Measurement:** In a console mode session on a PC with a graphics card: the tracepoints as root, 60 seconds per run.
- **Security:** none; the capability is already in the list of programs with rights
- **Correction by the second reader:** One addition for the design: tearing is off by default in gamescope (cv_tearing_enabled is false in steamcompmgr.cpp line 480), and variable refresh has priority over tearing.
- **The second reader on the step:** Sound; the capability stays as it is. The collective had no 3.17.4-ogc tag when we fetched, so 'at least 3.17.4' means waiting for the collective or giving up its panel changes. For screen times use drm_vblank_event_delivered.
- **What the second reader opened:**
  - Base package database, tag 5010, read with a script of our own (the script was not kept): terra-gamescope gamescope cap_sys_nice=eip, kwin kwin_wayland cap_sys_nice=ep.
  - terra-gamescope.spec: %caps(cap_sys_nice=eip) %{_bindir}/gamescope.
  - image/build/root-programs.py lines 69-70 name both. grep finds no setcap in image/ or packaging/.
  - gamescope 3.17.2-ogc1 src/Utils/Process.cpp lines 562 and 631; src/steamcompmgr.cpp lines 11550-11595 (no tearing with an overlay or after compositing; no tearing while variable refresh is active).
  - usr/bin/scopebuddy lines 842-860; the package list of the base (read from its package database) has no gamescope-session package.

### LAYER-11: Bazzite offers no scheduler or performance switch, and changed nothing for graphics since our base

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** usr/share/ublue-os/just of 45.20261221: recipes for NVK, a test build of Mesa in the home folder (_mesa-git), lsfg and other frame generation, global FSR 4, a DLSS switch, automatic HDR for gaming mode, a reset of Steam.
- **Sources:**
  - READ: grep for scx and lavd in usr/share/ublue-os/just and usr/share/yafti: no hit
  - READ: git diff 45.20261221 45.20261228 in ublue-os/bazzite: only the digests of a GitHub action and of the brew image
  - READ: bazzite commits of December 2026 before our base: FSR 4 recipes (cd3e9857, 2423855f), no pacing work
- **Upstream:** 45.20261228 is out with the same recipe files. Packages such as Mesa may be newer in it; its package list was not read for this finding. E-1105 read it afterward: Mesa is 26.3.3 in it, and `dev` stands on that base since.
- **Applies to:** All PCs, including the development PC.
- **Expected effect:** None from Bazzite's own files. A gain can come only from newer packages, first Mesa 26.3.3, which `dev`'s base has since E-1105.
- **Proposed step:** None. When the base is raised, compare the package lists for Mesa, kernel and KWin.
- **Measurement:** none needed; the lab's comparison of package lists shows it
- **Security:** none
- **Correction by the second reader:** 'Offers no performance switch' is wrong. There is no switch for a scheduler or a power profile, but the watchdog recipe is offered for performance, and the ASPM recipe sets a performance policy for the whole PCIe bus. Both change kernel parameters. The finding also misses that Bazzite tried to drop the low latency layer before our base.
- **The second reader on the step:** No action on the recipes is right. A changed kernel parameter also lands on the protected entry and is measured, so TGOS should not recommend these recipes as tweaks. Comparing the package lists when the base is raised is right; Mesa 26.3.3 in 45.20261228 was not checked in this reading (it was for E-1105).
- **What the second reader opened:**
  - bazzite: git diff 45.20261221 45.20261228 changes two lines in two files, both digests.
  - grep for scx and lavd in usr/share/ublue-os/just and usr/share/yafti: no hit.
  - usr/share/ublue-os/just/80-bazzite.just lines 815-840: a recipe that switches the watchdog off, offered for 'a potential performance improvement'.
  - usr/share/ublue-os/just/81-bazzite-fixes.just lines 786-847: a recipe that sets pcie_aspm=off and pcie_aspm.policy=performance, meant for Intel network cards.
  - bazzite commits e0945399 and 7270e107 of 2026-12-14: the low latency layer was removed 'in favor of one included in Mesa' and put back half an hour later.

## What the second reader found in addition

### The low latency layer in the base (v0.2.0) is reported to hang the RX 9070 XT when it is switched on

- **Sources:**
  - READ: proton-ge patches/low_latency_layer/0003-Only-reuse-timestamp-command-buffers-once-their-subm.patch: command buffers are reused while they may still be pending; hangs on RX 9060 XT, RX 9070 XT and RX 6800 XT; upstream issue 39, GE-Proton issue 1118
  - READ: terra anda/games/vulkan-low-latency-layer/vulkan-low-latency-layer.spec: 0.2.0, no patches
  - READ: low_latency_layer clone: the only commit after v0.2.0 is 3138b14, which does not touch this
  - READ: proton-ge file proton, lines 2727-2729: GE-Proton brings its own patched copy, switched on by the same variable LOW_LATENCY_LAYER
  - NOT READ: the two issues themselves
- **Why it matters:** A player who copies LOW_LATENCY_LAYER=1 from a guide gets the base's unpatched layer, the one reported to hang, with Valve's Proton or a native game. A GPU hang is far worse than uneven frames, and it is the development PC's card. TGOS already investigates graphics hangs (D-290 to D-292).
- **Proposed step:** Keep it off and do not test it on the development PC. Name the variable in the notes on graphics hangs, so that a report is asked for it. Ask in the base for the two patches, or leave the package out: RADV has Anti-Lag itself. Whether it can be left out is a decision for the maintainer.

### RADV's Anti-Lag pacer can sleep for about ten seconds after a game's window was hidden, and Mesa 26.3.3 has no limit for this

- **Sources:**
  - READ: mesa-26.3.3 src/vulkan/runtime/vk_frame_pacer.c: frame_time is capped at 100 ms, min_delay is only MAX2(0, min_delay)
  - READ: mesa-26.3.2 src/amd/vulkan/radv_anti_lag.c: half of min_delay goes into the wait; the file is unchanged in 26.3.3 and no later commit to either file is on main
  - READ: proton-ge commit 825677ef (2026-12-13), win32u-restart-anti-lag-when-host-presents-resume.patch: sleeps of 9.3 to 11.4 s after 30 s off screen in all 39 runs with RADV of Mesa 26.3.2; the author's measurement, not ours
  - Added on 2026-12-29, READ the same commit's message, its anti-lag patch and the patch that it follows: "Measured with test programs on vkd3d-proton, RADV and labwc." Frames are released without reaching the host's `vkQueuePresentKHR` in two cases: for a hidden window, which win32u did before GE-Proton's patch ("win32u already discards the frames of a hidden window instead of presenting them"), and for a window that the compositor stopped showing, which GE-Proton's pending patch adds for Wine's Wayland driver only. By that patch's text "nothing changes" for compositors with `wp_fifo_v1`, "which keep a hidden surface going themselves", or for the other drivers; KWin 6.8.4 has `wp_fifo_v1` (`src/wayland/fifo_v1.cpp`). So on KWin the new patch is not the way there
  - INFERRED: the trigger was shown on labwc with GE-Proton. Of the two ways that the patches name, only a hidden window is left on KWin. Whether a hidden window under Valve's Proton, or Alt+Tab on KWin, gives that gap was not shown; that win32u discards a hidden window's frames is known from the text of GE-Proton's patch only
- **Why it matters:** On a compositor without `wp_fifo_v1` (shown on labwc) a game with Anti-Lag stood still for about ten seconds after 30 s off the screen; for KWin this was not shown. LAYER-01 reads as if 26.3.3 settles Anti-Lag; this second fault stays.
- **Proposed step:** Name it beside LAYER-01. Test on a PC with a Radeon: a game with Anti-Lag on, 30 s on another desktop, then back, with Valve's Proton and with a GE-Proton that has 825677ef. MangoHud's log shows the stop as one very long frame. No restart needed.

### Tearing pictures carry the time of the last refresh, so evenness cannot be judged from KWin's log or the event's own time

- **Sources:**
  - READ: linux v7.3.9-ogc1 drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm.c about line 4308: the event of an immediate flip is sent at once with drm_crtc_send_vblank_event
  - READ: drivers/gpu/drm/drm_vblank.c drm_crtc_send_vblank_event: the time is that of the last counted vblank (drm_vblank_count_and_time)
  - READ: kwin v6.8.4 src/backends/drm/drm_gpu.cpp pageFlipHandler and src/core/renderloop.cpp: KWin writes this time into its log
  - INFERRED: the time stamp of the trace line itself is close to the moment at which the flip was handed over
- **Why it matters:** The maintainer reports stutter on the development PC with Adaptive Sync on and off (reported, not recorded), and KWin allows tearing by default for full-screen games that ask for it. In such runs KWin's log shows intervals rounded to refreshes, or two pictures with the same time, which looks like stutter that is not there or hides real stutter.
- **Proposed step:** The frame recorder should use the time of the trace line, not the event's time, and mark tearing runs. Results from KWin's log should be left out for pictures with tearing=1. This is a point for the frame recorder, not a second tool.

### Mesa 26.3.2 has a race in the Wayland presentation feedback that made Proton games under gamescope stop drawing

- **Sources:**
  - READ: mesa 95edc94a06a 'loader/wayland: lock the outstanding presentation feedback list', in mesa-26.3.3 and not in 26.3.2; by its message seen as corrupted buffer lists in several Proton/DXVK games under gamescope on Steam Deck
  - READ: mesa-26.3.2 src/vulkan/wsi/wsi_common_wayland.c line 3461 uses this list in the present path
  - INFERRED: the code is Mesa's common Wayland path, so games with Proton's own Wayland driver on KWin use it too; the commit names only gamescope
- **Why it matters:** The game stops drawing while sound and input go on. It concerns gamescope users on an image with Mesa 26.3.2, which the base that was read ships, and the console mode later.
- **Proposed step:** One more reason for Mesa 26.3.3, which `dev`'s base has since E-1105. Tell the console mode's design that it should not start on 26.3.2. MESA-06 in [mesa.md](mesa.md) names this commit too.

### Bazzite's recipes for the watchdog and for PCIe power saving change kernel parameters of the protected start

- **Sources:**
  - READ: base usr/share/ublue-os/just/80-bazzite.just lines 815-840: nowatchdog, offered for performance
  - READ: base usr/share/ublue-os/just/81-bazzite-fixes.just lines 786-847: pcie_aspm=off and pcie_aspm.policy=performance through rpm-ostree kargs
  - READ: docs/protected-gaming-mode.md line 215: parameters added with rpm-ostree kargs land on the protected entry too
- **Why it matters:** These are the tweaks a player with stutter is likely to try, and the first reader reported that no such switch exists. The recipes give no numbers for their effect on frames.
- **Proposed step:** No recommendation without a measurement. When a report about stutter comes in, ask for the kernel parameters. Whether these words change the verdict of the protected start was not checked, here or in [kernel.md](kernel.md).

## Not covered by the first reading

- The Steam client is closed and was not started: the default of background shader processing, whether it stops workers while a game runs, and the cost of its overlay and of Steam Input are unknown.
- GitHub's issue pages could not be opened when this was read, so the issues named in LAYER-03 are known by title only, from a web search.
- No frame time was measured on a graphics card; the only measurement is a small file writing test in the container, and it is reported, not recorded (LAYER-04).
- The sources of vkBasalt and obs-vkcapture were not read, because both are off by default; only their JSON files were.
- How vkd3d-proton and dxvk-nvapi pass Anti-Lag and Reflex to the driver was not read in their sources, only in the layer's README.
- Which package versions the image 45.20261228 holds was not read for this record; only Bazzite's repository was compared. E-1105 read them afterward (see the paragraph on the base at the top).
- The file capabilities come from the package database, because the unpacked files kept no xattrs.
- No design document for the console mode was found in the TGOS repository beyond a mention in docs/interface-performance.md, so LAYER-10 is written without knowing its plan.
