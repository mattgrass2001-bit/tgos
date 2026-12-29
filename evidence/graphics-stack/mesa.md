# Mesa: the Vulkan and OpenGL drivers, their settings and the shader cache: what was read (E-1106)

Part of the [record of the graphics path](README.md), which says how this was read and checked. Nothing here was measured on a graphics card unless a line says so.

The reading was done on 2026-12-28 against Bazzite 45.20261221 with Mesa 26.3.2, which was the base of `dev` on that day. `dev` has since moved to Bazzite 45.20261228 ([E-1105](../fixes/base-45.20261228/README.md)). Among the packages read for this record, the new base differs only in Mesa (26.3.3, twelve packages for x86_64 and i686) and in `cardwire` (0.12.5); kernel 7.3.9-ogc1.1, KWin 6.8.4-3, Xwayland 26.0.99.903, gamescope 3.17.2 and `linux-firmware` 20261124 are the same. "The base" in a finding's title or kind means the base that was read. [docs/graphics-stack.md](../../docs/graphics-stack.md) has the state of `dev`.

## Summary of the first reading

The base that was read ships Mesa 26.3.2 from Terra. It is built almost like Fedora's package, with LTO off on purpose, plus one Terra revert and three patches from the Open Gaming Collective (OGC). The driconf files and the environment change no pacing globally, and RADV's graphics pipeline library is on by default.

The clearest repair that this base lacks is in 26.3.3, which Terra offered for Fedora 45 on the day of the reading and which `dev`'s base has since E-1105. RADV's new Anti-Lag could run away after a sudden load change; the release notes give 60 to 20 FPS for 20 to 50 s with the card mostly idle. It affects only games that switch Anti-Lag 2 on.

The clearest mismatch is an OGC patch that makes RADV advertise memory priorities, while our kernel lacks the operation behind it. The vkd3d-proton in Proton Experimental and GE-Proton therefore gives up suballocation of small image heaps and gets nothing back. How much that costs was not measured.

TGOS's `MESA_SHADER_CACHE_MAX_SIZE=10G` is read by Mesa. Steam's client library, however, sets 5G and Mesa's single-file cache for its games, and that cache ignores size limits. So the setting reaches only programs started outside Steam.

RADV's full HiZ workaround is the default on the RX 9070 XT and can lower the frame rate. It guards against a hardware fault, so it should stay.

With vsync on Xwayland, Mesa queues the next picture only after the completion of the last one, so late frame callbacks from KWin become late frames. Neither 26.3.3 nor the stable branch after it changes Wayland or X11 present modes, HDR or the shader cache. Nothing in this layer explains stutter in nearly every game, which is what was reported from the development PC (reported, not recorded).

## Summary of the second reading

We checked all 15 findings against the sources. Twelve are confirmed, three are partly right (MESA-02, MESA-05, MESA-12), none is refuted. Every Mesa commit id resolves and sits in the version that was claimed. Nothing was measured.

The most important correction is in MESA-02. OGC's memory priority patch also affects Proton 11.0-3, not only Proton Experimental and GE-Proton. Each refused kernel call first takes a lock that the game's submissions need too. The proposed launch option does not remove these calls, so a real test needs a RADV without the patch. How often games make the calls is unknown.

MESA-05 is stronger than reported. With vsync, DXVK and vkd3d-proton also wait for KWin's frame callback before they let the game start its next frame. This makes KWin's callback timing the best lead from this layer, but only for games with vsync on.

MESA-12 missed `usr/bin/bazzite-steam`, which sets an NVIDIA frame rate hint, Steam's `-system-composer` option on PCs with several graphics devices, and the number of shader threads.

MESA-01 holds, with a condition: the game must submit work before the Anti-Lag sleep. The Steam cache finding (MESA-03) was reproduced from Valve's client. KI-222 is still open on Mesa main, now also confirmed in the code.

A comparison between images needs a warm shader cache, because a new Mesa starts with an empty one. That Bazzite 45.20261228 contains Mesa 26.3.3 was not confirmed from the image in this reading; [E-1105](../fixes/base-45.20261228/README.md) read it from that base's package database.

## Findings

### MESA-01: RADV's Anti-Lag in 26.3.2 can run away and hold a game far below its possible frame rate; repaired in 26.3.3

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** In the base that was read, mesa-vulkan-drivers 26.3.2-1.fc45 (Terra), from the package list of the base (read from its package database); `dev`'s base has 26.3.3-1.fc45 since E-1105. RADV offers VK_AMD_anti_lag itself since 26.3.0.
- **Sources:**
  - READ: Mesa commit 095f9492aad (in 26.3.3; main 4fee582ed15): the sleep itself was counted as frame time, so 'the delay then runs away until the 100 ms cap, and the frame rate drops far below what the GPU can do'
  - READ: docs/relnotes/26.3.3.rst at tag mesa-26.3.3: 'radv: anti-lag runaway underpacing after a sudden GPU load change (60 -> 20 FPS for 20-50 s, GPU mostly idle)'
  - READ: docs/relnotes/26.3.0.rst lists 'VK_AMD_anti_lag on RADV'; src/amd/vulkan/radv_physical_device.c:949 at mesa-26.3.2 sets AMD_anti_lag = true
  - READ: vkd3d-proton f5210c14 libs/vkd3d/device_vkd3d_ext.c:1537-1574 passes a D3D12 game's Anti-Lag calls to vkAntiLagUpdateAMD unless VK_NV_low_latency2 is in use
  - READ: Terra commit e56d916c10 (2026-12-24) moves Mesa to 26.3.3; the package index of repos.fyralabs.com/terra45-mesa lists mesa-vulkan-drivers 1:26.3.3-1.fc45 for x86_64 and i686
- **Upstream:** Repaired by 095f9492aad, first in mesa-26.3.3 (2026-12-21). Nothing newer for the frame pacer on staging/26.3 (70d87369, 2026-12-26).
- **Applies to:** AMD cards with RADV, in games that switch Anti-Lag 2 on. Applies to the development PC in such games only. Not Intel or NVIDIA.
- **Expected effect:** Removes long phases of a low frame rate after load changes in games with Anti-Lag 2 on. Sure for the fault upstream describes. It cannot explain stutter in games without Anti-Lag.
- **Proposed step:** Take the next Bazzite base that carries Mesa 26.3.3 or later; `dev` did so with E-1105 (Bazzite 45.20261228). On a version that still has 26.3.2, a player who sees the drop can switch Anti-Lag off in the game. Record the fault in docs/known-issues.md.
- **Measurement:** PC with a Radeon: a D3D12 game with Anti-Lag 2 on and a scene with a sudden load change, 5 runs each on the old and the new image with bench/gameperf.py. This needs a restart into the new image. As a check without a restart, the same game with Anti-Lag off against on.
- **Security:** none; a new base goes through the normal signature check and release run
- **Correction by the second reader:** Two limits are missing. The commit names a condition: the program must submit work before the Anti-Lag sleep of the next frame, for example from a render thread that lags one frame behind. So not every game with Anti-Lag on is hit. The extension is also open to native Vulkan games, not only D3D12 games. That Bazzite 45.20261228 brings Mesa 26.3.3 was not confirmed from the image in this reading; [E-1105](../fixes/base-45.20261228/README.md) read it from that base's package database.
- **The second reader on the step:** Sound and harmless for the security design. The comparison of the old and new image must first warm up the shader cache on the new one: Mesa's cache key holds the build, so a new Mesa starts with an empty cache and the first runs would show compile stutter. Comparing Anti-Lag off and on in one image is the cleaner first test.
- **What the second reader opened:**
  - Mesa 095f9492aad: commit exists, is in mesa-26.3.3 and not in 26.3.2; full diff read. It replaces the span from first to last submission with the time any queue is busy
  - docs/relnotes/26.3.3.rst at mesa-26.3.3: the quoted line about 60 to 20 FPS is there
  - src/amd/vulkan/radv_physical_device.c:949 and radv_anti_lag.c at mesa-26.3.2
  - vkd3d-proton f5210c14 device_vkd3d_ext.c, UpdateAntiLagState: returns without doing anything if NV_low_latency2 is enabled
  - Terra e56d916c10 (2026-12-24, bump: mesa); the tag 45.20261228 exists in Bazzite's repository

### MESA-02: RADV advertises memory priorities that our kernel does not have, so D3D12 games lose suballocation for nothing

- **Kind:** a fault in a configuration. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** In the base that was read, Mesa 26.3.2 with OGC's vram-overcommit.patch (VK_EXT_pageable_device_local_memory on RADV) together with kernel 7.3.9-ogc1.1, which lacks the kernel side. `dev`'s base has Mesa 26.3.3 and the same kernel since E-1105; OGC's patches for 26.3.3 are identical (see Upstream).
- **Sources:**
  - READ: Terra mesa.spec at 1e49ce6cee, lines 122-125: Patch30 limiter.patch, Patch31 radv-defaults.patch, Patch32 vram-overcommit.patch from OGC's tag 26.3.2
  - READ: OGC's vram-overcommit.patch (tag 26.3.2): 'relies on a feature that is only present in custom-built kernels'; it always sets EXT_pageable_device_local_memory and uses AMDGPU_GEM_OP_SET_PRIORITY = 3
  - READ: kernel tag v7.3.9-ogc1 include/uapi/drm/amdgpu_drm.h:808-810 stops at operation 2, and amdgpu_gem_op_ioctl returns -EINVAL for any other operation after it has locked the buffer
  - READ: OGC's branch features/vram-overcommit (based on 7.2.1) has operation 3; ogc-7.3.y and the tag v7.3.9-ogc2 do not
  - READ: vkd3d-proton 7f5c6aa6 (2026-07-09), libs/vkd3d/vkd3d_private.h: 'Dedicated allocations is only valuable if we can use memory priorities. Otherwise we prefer suballocation for perf.' With pageable memory advertised, image heaps below 8 MiB are not suballocated
  - READ: Proton's experimental_11.0 and GE-Proton master pin vkd3d-proton f5210c14, which has this. proton-11.0-3 pins b5cecb26, which does not
  - READ: the OGC patches are in the build of the base that was read: usr/share/drirc.d/00-radv-defaults.conf:168 holds the line of OGC's radv-defaults.patch, and libgallium-26.3.2.so holds the text GAMESCOPE_LIMITER_FILE of OGC's limiter.patch
  - Added on 2026-12-29, RAN on the files of Bazzite 45.20261228 and on a clone of vkd3d-proton ([output](mesa/patch-traces.txt), [script](mesa/patch-traces.sh)): `libgallium-26.3.3.so` holds the text `GAMESCOPE_LIMITER_FILE` of the limiter patch, and `libvulkan_radeon.so` does not; line 168 of `00-radv-defaults.conf` is still the one of the defaults patch. The extension's name is in `libvulkan_radeon.so` and in three other Vulkan drivers of the base alike, so it proves nothing about the third patch: that the base's RADV has it is INFERRED from the other two traces and the package's recipe. vkd3d-proton stops suballocating since `5e966b84` (2026-07-02); `7f5c6aa6` gave the rule its present form and the switch. Both are in `f5210c14`, neither in `b5cecb26`
  - INFERRED: more and smaller allocations and a failing kernel call per allocation, with no protection of important memory on a full card
- **Upstream:** The Mesa patch is not on Mesa main (only the Vulkan header names the extension). The OGC patches for 26.3.3 are identical, so a newer Mesa does not change this. The kernel part has not been carried over to OGC's 7.3 branch.
- **Applies to:** AMD cards, D3D12 games that create many small image heaps, with Proton Experimental or GE-Proton. Applies to the development PC in that case. Not Proton 11.0-3, not D3D11 beyond one failing call per memory chunk, not Intel or NVIDIA.
- **Expected effect:** Possibly fewer allocation stalls while a game streams data. The size is unknown; upstream only reports that a wider form of the change 'massively regressed' Diablo 4's CPU time and withdrew that part.
- **Proposed step:** Measure with the launch option VKD3D_CONFIG=allow_image_heap_suballocation, which switches suballocation back on. If it helps, the proper repair is in OGC's hands: port features/vram-overcommit to 7.3, or advertise the extension only when the kernel accepts operation 3. Draft a report for the maintainer. Do not set the variable globally before a measurement.
- **Measurement:** PC with a Radeon: one D3D12 game that streams textures, with GE-Proton or Proton Experimental, variants with and without VKD3D_CONFIG=allow_image_heap_suballocation, 5 runs each, alternating, with bench/gameperf.py (hitch events per minute, 0.1 % low). No restart. A second pair of runs with the card's memory nearly full.
- **Security:** none for the test; a kernel patch would have to come through the base's signed kernel
- **Correction by the second reader:** The core is right, but 'Not Proton 11.0-3' is wrong. Only the lost suballocation is new in f5210c14. The older b5cecb26 already changes its behavior when the feature is advertised: MakeResident, Evict and the setting of residency priorities each make one refused kernel call per object that is not suballocated, and pure video memory allocations lose the fallback to system memory. The patch's own text calls the refused call a no-op, but the kernel takes the buffer's lock before it refuses (see the first missed item). The quoted Diablo 4 regression was about committed textures, whose suballocation is on again; it gives no size for image heaps.
- **The second reader on the step:** Measuring first is right, and the launch option exists in f5210c14. It is not enough: VKD3D_CONFIG=allow_image_heap_suballocation does nothing in Proton 11.0-3, and it leaves the refused calls in place for memory that is still allocated on its own. A full test needs a RADV that does not advertise the extension, for example a Mesa build without Patch32 used for one game. Advertising the extension only when the kernel accepts operation 3 is the smallest proper repair. No security effect.
- **What the second reader opened:**
  - Terra mesa.spec at 1e49ce6cee: Patch30 to Patch32, applied by %autosetup -p1
  - OGC's vram-overcommit.patch (the same file at OGC's tags 26.3.2 and 26.3.3) read in full: the extension and the feature are always advertised; every local buffer gets one operation 3 at creation
  - Kernel v7.3.9-ogc1 include/uapi/drm/amdgpu_drm.h stops at operation 2; amdgpu_gem_op_ioctl locks the buffer first, then returns -EINVAL in the default branch. No SET_PRIORITY in v7.3.9-ogc2 or ogc-7.3.y; the OGC branch features/vram-overcommit has it (amdgpu_gem.c:1164)
  - vkd3d-proton 7f5c6aa6 diff; vkd3d_private.h: the threshold for image heaps is 8 MiB; RADV has zeroInitializeDeviceMemory = true, so the condition is met
  - Pins: experimental_11.0 and GE-Proton f5210c14, proton-11.0-3 b5cecb26; 7f5c6aa6 is not an ancestor of b5cecb26
  - vkd3d-proton b5cecb26: device.c:7291, 7368, 7704 and memory.c:1080 use pageableDeviceLocalMemory
  - DXVK 104cf5c7 dxvk_memory.cpp:1505

### MESA-03: The 10 GiB shader cache setting does not reach games that Steam starts

- **Kind:** a fault in a configuration. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** image/files/usr/lib/environment.d/60-tgos-shader-cache.conf sets MESA_SHADER_CACHE_MAX_SIZE=10G. Mesa 26.3.2, the version of the base that was read, reads it, and '10G' becomes 10 GiB.
- **Sources:**
  - READ: src/util/disk_cache.c at mesa-26.3.2, disk_cache_create: MESA_SHADER_CACHE_MAX_SIZE is parsed as a number plus K, M or G; the default is 1 GiB
  - READ: ubuntu12_32/steamclient.so from Valve's public client 1792618285 (disassembled at 0x1bf5380): it sets MESA_SHADER_CACHE_MAX_SIZE=5G, MESA_GLSL_CACHE_MAX_SIZE=5G, MESA_DISK_CACHE_SINGLE_FILE=1, MESA_SHADER_CACHE_DIR, MESA_GLSL_CACHE_DIR and MESA_DISK_CACHE_READ_ONLY_FOZ_DBS, with no check for an existing value in that function
  - READ: docs/envvars.rst at mesa-26.3.2: the single-file cache 'does not support cache size limits via MESA_SHADER_CACHE_MAX_SIZE'
  - READ: the same library also sets __GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1 for NVIDIA
  - READ: docs/linux-annoyances.md item 3 said at `dev` `11779820`, the state that was read: 'Whether Steam overrides the Mesa value for the games it starts was not found' (the item has been corrected since, with this finding)
  - INFERRED: for Steam games neither the 5G nor our 10G limits the Mesa cache
- **Upstream:** nothing newer found; the code is the same on Mesa main apart from a random number function and one initialization
- **Applies to:** All PCs with AMD or Intel graphics. On the development PC the setting has no effect for Steam games; it works for Lutris, Heroic, umu and native programs outside Steam.
- **Expected effect:** None on frame times. It removes a wrong assumption: a full Mesa cache is not a cause of stutter in Steam games, and a bigger limit cannot help there.
- **Proposed step:** Correct docs/linux-annoyances.md item 3 and the comment in 60-tgos-shader-cache.conf: the setting serves programs outside Steam. Keep the setting.
- **Measurement:** No performance run is needed. To confirm on a PC: read the environment of a running Steam game (the names MESA_* in /proc/PID/environ of the person's own process) and look for mesa_shader_cache_sf under steamapps/shadercache/<number>/.
- **Security:** none
- **Correction by the second reader:** One limit: only that function was read. Neither the helper that it calls for each variable nor the conditions under which Steam calls the function were traced, so 'no check for an existing value' holds for this function alone. Mesa's own page contradicts itself (it calls Mesa-DB the default in the entry for the single file); the code decides, and there the multi-file cache is the default.
- **The second reader on the step:** Sound. Mark the document text as read from the client, not seen on a PC, until the environment of a running Steam game was read. The document should also say that no size limit works for Steam's Mesa cache, so it can only grow until it is deleted.
- **What the second reader opened:**
  - disk_cache_create in src/util/disk_cache.c at mesa-26.3.2: MESA_DISK_CACHE_SINGLE_FILE is asked first; '10G' becomes 10 GiB; max_size is used only by the database and multi-file types
  - docs/envvars.rst at mesa-26.3.2: the quoted sentence is there
  - We fetched bins_ubuntu12.zip of client 1792618285 again (sha256 as in Valve's manifest) and disassembled steamclient.so at 0x1bf5380: MESA_SHADER_CACHE_DIR, MESA_GLSL_CACHE_DIR, 5G for both sizes, SINGLE_FILE=1 and READ_ONLY_FOZ_DBS (reported, not recorded: neither the file nor the disassembly was kept)
  - docs/linux-annoyances.md item 3 and 60-tgos-shader-cache.conf in the repository

### MESA-04: On the RX 9070 XT RADV runs with the full HiZ workaround by default, which can cost frame rate

- **Kind:** a default worth a second look. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** radv_gfx12_hiz_wa is 'full' unless driconf names a title. usr/share/drirc.d/01-radv-performance.conf in the base sets 'partial' for a list of titles (among them Red Dead Redemption 2, Counter-Strike 2, Forza Horizon 5, Hunt: Showdown) and 'full_rez' for Sniper Elite 5.
- **Sources:**
  - READ: src/amd/vulkan/radv_physical_device.c:2798-2815 at mesa-26.3.2: RADV_GFX12_HIZ_WA_FULL is the default on GFX12
  - READ: docs/envvars.rst:1832 at mesa-26.3.2: full is 'no risk but performance might be decreased', partial is 'potentially risky but performance should be mostly optimal', disabled is 'use at your own risk'
  - READ: Mesa main 1441f30c241 (2026-10-26) sets partial for BeamNG.drive: 'Seems a large performance improvement and someone played around ~25h without any issues'
  - READ: that commit is not nominated for the 26.3 branch (.pick_status.json on staging/26.3)
- **Upstream:** Only BeamNG.drive was added on main (1441f30c241). The default is unchanged. 48ef4254a7e in 26.3.3 repairs the variant 'full_rez'.
- **Applies to:** RDNA 4 cards only. Applies to the development PC, in every game that is not on Mesa's list.
- **Expected effect:** The setting changes the average frame rate more than the evenness, and by an amount that depends on the game. Switching to partial risks the hardware fault that the workaround exists for.
- **Proposed step:** Keep Mesa's default. Do not set partial or disabled globally: that would trade a safe default for a possible failure of the graphics card. For one game a person can test it with the launch option radv_gfx12_hiz_wa=partial.
- **Measurement:** PC with an RDNA 4 card: one GPU-limited game, variants radv_gfx12_hiz_wa=full and partial, 5 runs each with bench/gameperf.py. No restart.
- **Security:** none
- **The second reader on the step:** Sound. Keeping the default is right. A test with 'partial' should be done only while the person watches for hangs, and the setting must be written into any hang report (D-290 to D-292).
- **What the second reader opened:**
  - radv_physical_device.c at mesa-26.3.2: RADV_GFX12_HIZ_WA_FULL is set as the default for GFX12
  - docs/envvars.rst:1832 onward: quotes are right
  - usr/share/drirc.d/01-radv-performance.conf in the base: 13 entries with partial, one with full_rez
  - Mesa main 1441f30c241: message quoted correctly; not in 26.3.2 or 26.3.3

### MESA-05: With vsync through Xwayland, Mesa presents one frame at a time and waits for KWin's frame callback

- **Kind:** already right. **Proposed:** write it down. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** src/vulkan/wsi/wsi_common_x11.c at mesa-26.3.2. Xwayland is the usual path of Proton games unless Wayland is switched on.
- **Sources:**
  - READ: x11_manage_present_queue in wsi_common_x11.c at mesa-26.3.2: 'In FIFO mode, we need to make sure we observe a COMPLETE before queueing up another present'
  - READ: the same file, x11_surface_get_capabilities2: on Xwayland 'COMPLETE is tied to fence callback' and there is no reliable refresh rate
  - Not read here: KWin 5745d8f3 (frame callbacks only from one view), which 6.8.4 lacks; see KWIN-03 in [kwin.md](kwin.md) and XWL-02 in [xwayland.md](xwayland.md)
  - INFERRED: a late or doubled frame callback in KWin directly delays or misplaces the next frame of a game with vsync. Without vsync (IMMEDIATE) the thread does not wait for it
- **Upstream:** Main has no change to this waiting. New there are only an opt-in second connection for Present events (c5b7cb79d2c, off by default) and helper clean-ups. The repairs 255c4b00bf2 (stale IdleNotify) and ad2e0b52863 (image count) are already in 26.3.2.
- **Applies to:** All vendors that use Mesa, X11 games with vsync on. Applies to the development PC for games with vsync.
- **Expected effect:** No change in Mesa. It shows where a late frame callback from KWin becomes visible: in vsync games.
- **Proposed step:** No change to Mesa. For KWIN-03 in [kwin.md](kwin.md): 5745d8f3 matters most for X11 games with vsync on, so test it there.
- **Measurement:** PC with a graphics card: the same game with vsync on and off, before and after the KWin repair, with bench/gameperf.py; needs a restart of KWin (a new login).
- **Security:** none
- **Correction by the second reader:** The mechanism is right, but the finding stops at Mesa's own thread. DXVK and vkd3d-proton also wait with present_wait in FIFO modes and release the game's frame latency signal only then. With vsync a late frame callback therefore delays the start of the game's next frame too, not only the presentation. Without vsync neither waits for it; vkd3d-proton's comment says so for uncapped modes. Because stutter is reported from the development PC in nearly every game (reported, not recorded), whether vsync was on in those games is the deciding question.
- **The second reader on the step:** Sound: no change in Mesa. The comparison with vsync on and off is good and needs no restart for its first half. It should note the present mode that the game really uses, not only the menu setting. A frame recorder (`bench/screenpace.py`, not in `dev` yet) should capture the time of the frame callback next to the time of the flip.
- **What the second reader opened:**
  - x11_manage_present_queue in src/vulkan/wsi/wsi_common_x11.c at mesa-26.3.2: it waits until the image's present count is 0 in FIFO and FIFO_RELAXED
  - Xwayland 26.0.99.903 hw/xwayland/xwayland-present.c: a synchronous flip completes through xwl_present_frame_callback; an asynchronous one through wl_display_sync
  - DXVK 104cf5c7 src/dxvk/dxvk_presenter.cpp:2163-2182
  - vkd3d-proton f5210c14 libs/vkd3d/swapchain.c:3007-3011 and 3560-3650

### MESA-06: A race in Mesa's Wayland presentation feedback can corrupt memory and freeze a game's picture; repaired in 26.3.3

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** In the base that was read, Mesa 26.3.2, src/loader/loader_wayland_helper.c without the lock. 26.3.3, which `dev`'s base has since E-1105, has the lock (95edc94a06a)
- **Sources:**
  - READ: Mesa commit 95edc94a06a (in 26.3.3; main 0fe1e132c0e): two threads change the same list; 'seen as RADV BO list corruption in several Proton/DXVK games running under gamescope on Steam Deck, causing the kernel to reject submissions and the game to stop rendering while still accepting input and producing audio'
  - READ: wsi_common_wayland.c at mesa-26.3.2 asks for presentation feedback when a present id is used or when vsync is on with commit timing
- **Upstream:** First in mesa-26.3.3
- **Applies to:** Vulkan programs on Mesa's Wayland path: gamescope, native Wayland games and Proton with PROTON_ENABLE_WAYLAND=1 (as used for HDR). Applies to the development PC for HDR games that run through Wayland, not for games through Xwayland.
- **Expected effect:** Prevents a rare freeze or crash. It does not make frames more even.
- **Proposed step:** Comes with the same base update as MESA-01, which `dev` has since E-1105.
- **Measurement:** Not measurable as a frame time. The race is rare; count reports of a frozen picture with running sound before and after.
- **Security:** none
- **Correction by the second reader:** The finding leaves out two of the four conditions (tracing and present timing requests). KWin 6.8.4 offers no commit timing by default, so on the desktop the race needs a program that uses present ids or present timing, as DXVK and vkd3d-proton do with vsync.
- **The second reader on the step:** Sound. It comes with the base update; counting reports is the only fitting check.
- **What the second reader opened:**
  - Mesa 95edc94a06a: message and diff read; it adds a lock around the list in src/loader/loader_wayland_helper.c; in 26.3.3, not in 26.3.2
  - wsi_common_wayland.c at mesa-26.3.2: feedback is requested with a present id, with vsync plus a commit timer, while tracing, or with a present timing request

### MESA-07: Mesa main gives radeonsi 16 instead of 2 submission contexts, which concerns KWin and Xwayland

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** measure before any change. **Certainty of the first reader:** low. **Second reading: confirmed.**
- **What TGOS ships:** radeonsi in libgallium-26.3.2.so of the base that was read, with two contexts per command stream. KWin's OpenGL compositing and Xwayland's glamor use this driver on AMD cards.
- **Sources:**
  - READ: Mesa main 223f3e5a1f7 (2026-12-15, by an AMD developer): 'Enlarge the number of CS contexts from 2 to 16 and give each context its own submit fence, so the next IB can be filled while an older submit is still in the queue'
  - READ: preparation 472577e7400; related b1d6003ce16 (fence dependencies without an ioctl) and 2f477392bc2, both of 2026-12-21
  - READ: .pick_status.json on staging/26.3 marks 223f3e5a1f7 and b1d6003ce16 as not nominated
  - INFERRED: with 26.3.2 a program that submits twice before the submit thread has finished waits; for KWin that would be time inside a frame
- **Upstream:** Only on main, not on 26.3 or staging/26.3. The first release that can have it is the next feature release.
- **Applies to:** AMD cards, OpenGL programs. Applies to the development PC, most while KWin draws the picture itself (HDR on, see KDE bug 527628).
- **Expected effect:** Possibly fewer short waits in KWin and Xwayland. The commit names no number, so this is a guess about size.
- **Proposed step:** Do not carry these patches: they are new, and radeonsi's failure path ends Xwayland (KI-82). First see whether KWin waits there at all; otherwise wait for the release.
- **Measurement:** PC with a Radeon: a trace of KWin's threads (time asleep in the submit wait) while a game runs with HDR on. Later compare a Mesa build with and without the commits; needs a new login.
- **Security:** none
- **Correction by the second reader:** The wait exists in the code, so that part need not be marked as inferred. Whether KWin or Xwayland ever submits twice within one submission's time is still unknown.
- **The second reader on the step:** Sound: do not carry the patches, look for the wait first. The trace needs rights to record scheduler events on the PC, which the finding does not say.
- **What the second reader opened:**
  - Mesa main 223f3e5a1f7: message quoted correctly; 472577e7400, b1d6003ce16 and 2f477392bc2 exist, are on main only
  - staging/26.3 .pick_status.json: b1d6003ce16 is not nominated
  - src/gallium/winsys/amdgpu/drm/amdgpu_cs.cpp:2233 at mesa-26.3.2: a flush waits for flush_completed of the one before

### MESA-08: The single-file cache that Steam selects shares one lock between low-priority writes and reads

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** low. **Second reading: confirmed.**
- **What TGOS ships:** src/util/fossilize_db.c at mesa-26.3.2, used for Steam games (see MESA-03)
- **Sources:**
  - READ: foz_read_entry holds foz_db->mtx during seek, read and checksum; foz_write_entry holds the same lock during its writes and flushes
  - READ: src/util/disk_cache.c and u_queue.c: the four 'disk$' writer threads run at nice 19 with SCHED_BATCH
  - INFERRED: when all processor cores are busy, a compile thread of the game can wait for a low-priority writer that holds the lock
- **Upstream:** nothing newer found: no commit to fossilize_db.c between 26.3.2 and main
- **Applies to:** AMD and Intel with Mesa, games started by Steam, while new shaders are compiled. Applies to the development PC in the first minutes of a game or after a Mesa or game update.
- **Expected effect:** Unknown and probably small, since the lock is held only for one entry. It could lengthen stutter from shader compiling, not steady stutter.
- **Proposed step:** No change now. Look at it only if stutter is found to come from shader compiling.
- **Measurement:** In a container or a VM: a small program with several threads that read and write this cache under full processor load, measuring the longest read. On a PC: the stall test of bench/gameperf.py (cold against warm cache) for a game the harness starts, with MESA_DISK_CACHE_SINGLE_FILE=1 and 0.
- **Security:** none
- **Correction by the second reader:** An addition: a lookup that finds nothing calls update_foz_index under the same lock and reads the index file again. So the lock is also held for file reads at every miss, which is the usual case when a game meets new shaders. The lock is a plain futex lock without priority inheritance by the code read, so the inferred wait is possible.
- **The second reader on the step:** Sound. The test in the container is a good idea because it needs no graphics card. It should include misses, not only reads and writes. Turning the single file off for a game also drops Steam's delivered shader files, so a comparison of 1 and 0 changes two things at once.
- **What the second reader opened:**
  - src/util/fossilize_db.c at mesa-26.3.2, foz_read_entry and foz_write_entry read in full
  - src/util/u_queue.c: nice 19 and SCHED_BATCH for the queue's threads; disk_cache.c: four threads named disk$

### MESA-09: The default cache for programs outside Steam handles 10 GiB without a slow path in normal use

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** Mesa 26.3.2, the version of the base that was read, uses the multi-file cache by default (MESA_DISK_CACHE_MULTI_FILE is true, MESA_DISK_CACHE_DATABASE is false)
- **Sources:**
  - READ: src/util/disk_cache.c at mesa-26.3.2, disk_cache_create: order single file, database, multi file with default true
  - READ: src/util/disk_cache_os.c: one file per entry in 256 folders, so a lookup opens one path. When full, each write removes the oldest tenth of one random folder, at most eight times
  - READ: docs/envvars.rst: the 50 parts belong to the database cache, which is off
  - READ: writes and removals run on the low-priority 'disk$' threads
- **Upstream:** The repairs of the size counter (0cbfdbfd6ae, 8f95bf24420, 90466b2edfa of 2026-10-09) are already in 26.3.2.
- **Applies to:** All Mesa drivers, programs outside Steam. On the development PC: Lutris, Heroic, umu and native programs.
- **Expected effect:** none
- **Proposed step:** Keep 10G. Do not switch to the database cache.
- **Measurement:** none needed
- **Security:** none
- **Correction by the second reader:** The three commits carry the date 2026-10-12, not 2026-10-09. That changes nothing.
- **The second reader on the step:** Sound, no action.
- **What the second reader opened:**
  - disk_cache_create and cache_put in src/util/disk_cache.c at mesa-26.3.2: multi file is the default, at most 8 removals for each write
  - src/util/disk_cache_os.c:272-275 and 487-497: one random folder of 256, the oldest tenth of it
  - 0cbfdbfd6ae, 8f95bf24420 and 90466b2edfa are ancestors of mesa-26.3.2

### MESA-10: RADV's fast linking of pipelines is on by default; no switch is needed

- **Kind:** already right. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** RADV 26.3.2, the version of the base that was read, with ACO, graphicsPipelineLibrary and fast linking
- **Sources:**
  - READ: src/amd/vulkan/radv_physical_device.c:871, 1389 and 2232 at mesa-26.3.2: the extension is offered unless LLVM or RADV_DEBUG=nogpl is used, and graphicsPipelineLibraryFastLinking is true
  - READ: src/amd/vulkan/radv_instance.c at mesa-26.3.2: RADV_PERFTEST has no value 'gpl' anymore
  - READ: docs/game-performance-measurement.md section 3.2 used RADV_PERFTEST=gpl as its example variant at `dev` `11779820`, the state that was read (the example has been replaced since, with this finding)
- **Upstream:** nothing newer found that changes this
- **Applies to:** AMD cards, the development PC included
- **Expected effect:** none
- **Proposed step:** No change to the image. Replace the example RADV_PERFTEST=gpl in the measurement document: with 26.3.2 both variants would be the same.
- **Measurement:** none needed
- **Security:** none
- **Correction by the second reader:** The same example also stands in a comment of bench/tgosbench/capture.py and in bench/tests/test_gameperf.py. There it only tests the parsing and does no harm.
- **The second reader on the step:** Sound. RADV_DEBUG=nogpl would be a replacement that really changes something in 26.3.2.
- **What the second reader opened:**
  - radv_physical_device.c at mesa-26.3.2: extension on unless LLVM or nogpl; graphicsPipelineLibraryFastLinking = true
  - radv_instance.c: the RADV_PERFTEST list has no gpl
  - docs/game-performance-measurement.md:135 and 156 at `dev` `11779820` used RADV_PERFTEST=gpl

### MESA-11: No driconf option in the base changes pacing for all programs

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** the /usr/share/drirc.d/*.conf of the base that was read; there is no etc/drirc
- **Sources:**
  - READ: vk_x11_override_min_image_count, vk_x11_strict_image_count, vk_x11_ensure_min_image_count, vk_x11_ignore_suboptimal and vk_wsi_force_swapchain_to_current_extent appear only inside entries for single titles or engines (for example Rainbow Six Siege 2 images, Hades 3)
  - READ: 00-radv-defaults.conf:168 gives one Forza title (OGC's patch names it FH5) 4 images, for a power-state problem under gamescope
  - READ: vblank_mode=0 is set only for SPECviewperf 13; adaptive_sync=false has 33 entries, all in per-program blocks of 00-mesa-defaults.conf
  - READ: 00-mesa-defaults.conf:519-522 switches glthread off for kwin_wayland because of a cursor fault
  - READ: d5f2d52baf1 (26.3.3): files in /etc/drirc.d are read only from 26.3.3 on
- **Upstream:** 26.3.3 changes only an Intel file (00-anv-defaults.conf). Main adds entries for browsers and BeamNG.drive.
- **Applies to:** All Mesa drivers, the development PC included
- **Expected effect:** none
- **Proposed step:** No change. If TGOS ever ships driconf options, they must go to /usr/share/drirc.d while the base has 26.3.2. `dev`'s base has 26.3.3 since E-1105, which reads /etc/drirc.d as well (d5f2d52baf1, see Sources).
- **Measurement:** none needed
- **Security:** none
- **The second reader on the step:** Sound, no action.
- **What the second reader opened:**
  - All files in usr/share/drirc.d of the base searched for the image count, swapchain, vblank_mode, adaptive_sync, glthread and HiZ options; there is no etc/drirc
  - 00-mesa-defaults.conf: vblank_mode=0 only for viewperf; adaptive_sync 33 times; glthread off for kwin_wayland
  - OGC radv-defaults.patch and 00-radv-defaults.conf:168
  - d5f2d52baf1 is in 26.3.3 only

### MESA-12: No Mesa variable is set by the base, and no source justifies adding one globally

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** Base: usr/lib/environment.d/99-environment.conf and etc/environment hold no Mesa variable. TGOS: only MESA_SHADER_CACHE_MAX_SIZE and NVIDIA's cache size.
- **Sources:**
  - READ: both files, etc/profile.d and the scripts under usr/bin and usr/share/ublue-os; only the optional tool mesa-git sets driver paths
  - READ: src/amd/vulkan/radv_instance.c at mesa-26.3.2 lists RADV_PERFTEST: sam, nggc, rtwave64, nogttspill, dmashaders and others, none of them needed for a default function
  - READ: radv_amdgpu_bo.c at mesa-26.3.2 explains why spilling to system memory is allowed: it avoids 'a lot of unnecessary movement'. So nogttspill would be harmful on a full card
  - READ: Mesa main b1cdebb7a41: present timing is switched off when MESA_VK_WSI_PRESENT_MODE is used, because that mode is 'non-conformant'
- **Upstream:** nothing newer found that recommends a variable
- **Applies to:** All vendors, the development PC included
- **Expected effect:** none
- **Proposed step:** Set none of RADV_PERFTEST=sam, nggc, rtwave64 or nogttspill, MESA_VK_WSI_PRESENT_MODE, mesa_glthread or MESA_VK_ENABLE_SUBMIT_THREAD globally.
- **Measurement:** Any later proposal needs its own comparison with bench/gameperf.py.
- **Security:** none
- **Correction by the second reader:** The statement about Mesa variables is right. The search missed usr/bin/bazzite-steam, which changes graphics behavior in other ways: on NVIDIA images it sets __GL_CONSTANT_FRAME_RATE_HINT=3 for Steam and all its games; with more than one non-NVIDIA graphics device it starts Steam with -system-composer; and it writes unShaderBackgroundProcessingThreads (processors minus 2, at most 16) into Steam's settings. XWL-03 and XWL-10 in [xwayland.md](xwayland.md) have these too. The second case can apply to the development PC, whose processor graphics is enabled.
- **The second reader on the step:** Sound: no global Mesa variable without a comparison.
- **What the second reader opened:**
  - usr/lib/environment.d, etc/environment, usr/bin, usr/libexec and usr/share/ublue-os of the base searched for MESA_, RADV_, VKD3D_, DXVK_, vblank_mode and mesa_glthread
  - usr/bin/bazzite-steam in the base, read in full
  - image/, src/ and packaging/ of the repository
  - radv_amdgpu_bo.c at mesa-26.3.2, comment on spilling; Mesa main b1cdebb7a41

### MESA-13: On Wayland Mesa offers the right present modes on KWin, and vsync uses the fifo protocol

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** src/vulkan/wsi/wsi_common_wayland.c at mesa-26.3.2 with KWin 6.8.4
- **Sources:**
  - READ: wsi_wl_surface_get_present_modes: MAILBOX and FIFO always, IMMEDIATE when the compositor has tearing control; KWin 6.8.4 offers it (src/wayland_server.cpp:470)
  - READ: vsync uses wp_fifo_v1 barriers, with frame callbacks only as a fallback; 3 images with fifo, 4 without
  - READ: KWin 6.8.4 offers commit timing only with KWIN_WAYLAND_SUPPORT_COMMIT_TIMING_V1=1 (wayland_server.cpp, just after the fifo manager), so by default Mesa sets no target times
  - READ: HDR color spaces come from the compositor's color management protocol, and Mesa drops illegal HDR metadata instead of failing
  - INFERRED: if KWin turned commit timing on, Mesa would aim vsync frames at fixed refresh steps also with Adaptive Sync, because KWin sends the base refresh rate to version 2 clients
- **Upstream:** Main adds present-timing version 3 data (52a69ad2ecc) and Windows HDR descriptions (651a12d357c). Nothing that repairs pacing here.
- **Applies to:** All Mesa drivers on Wayland. On the development PC: native Wayland programs and Proton with Wayland on.
- **Expected effect:** none
- **Proposed step:** No change. Do not switch KWIN_WAYLAND_SUPPORT_COMMIT_TIMING_V1 on for pacing without a measurement with Adaptive Sync on.
- **Measurement:** Only if the KWin variable is ever proposed: a vsync game through Wayland with Adaptive Sync on, with and without it; needs a new login.
- **Security:** none
- **Correction by the second reader:** MAILBOX uses 4 images even with fifo when the program asks for that mode. The conclusion about fixed refresh steps with Adaptive Sync follows from next_phase_locked_time and KWin's code, and stays inferred.
- **The second reader on the step:** Sound. Leaving the KWin variable off is right.
- **What the second reader opened:**
  - wsi_common_wayland.c at mesa-26.3.2: fifo barrier when the protocol is there, frame callback otherwise; 3 images with fifo, 4 without; a target time only with fifo and a commit timer
  - KWin v6.8.4 src/wayland_server.cpp: tearing control and fifo manager are created; commit timing only with KWIN_WAYLAND_SUPPORT_COMMIT_TIMING_V1
  - KWin v6.8.4 src/wayland/presentationtime.cpp:91-97: with Adaptive Sync only version 1 clients get 0

### MESA-14: Terra's build is sound: LTO off on purpose, no risky layer active

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** mesa 26.3.2-1.fc45 from Terra in the base that was read (26.3.3-1.fc45 in `dev`'s base since E-1105): all Vulkan drivers and only Mesa's device-select layer
- **Sources:**
  - READ: Terra mesa.spec: LTO is off because a report says it 'breaks some games' (Red Hat bug 1862771); Fedora's mesa.spec (branch f45, Mesa 26.3.3) has the same line
  - READ: comparing the build options with Fedora's mesa.spec (branch f45, Mesa 26.3.3): Terra adds -Dvideo-codecs=all and -Damdgpu-virtio=true and leaves out -Ddisplay-info
  - READ: usr/share/vulkan/implicit_layer.d: MangoHud, gamescope WSI, low latency, OBS and vkBasalt each need an enable variable; only VK_LAYER_MESA_device_select is always loaded
  - READ: limiter.patch acts only when GAMESCOPE_LIMITER_FILE is set
- **Upstream:** Terra has 26.3.3 with the same options and patches (e56d916c10)
- **Applies to:** All PCs, the development PC included
- **Expected effect:** none
- **Proposed step:** No change. A build of our own with LTO is not justified by any source.
- **Measurement:** none needed
- **Security:** none
- **Correction by the second reader:** 'Sound' holds for the build options, not for the patches: vram-overcommit.patch is the subject of MESA-02. The title should say so.
- **The second reader on the step:** Sound, no action on the build options.
- **What the second reader opened:**
  - Terra mesa.spec at 1e49ce6cee against Fedora's mesa.spec (branch f45, Mesa 26.3.3): the Meson options differ in exactly the three named points
  - LTO is switched off in both
  - usr/share/vulkan/implicit_layer.d in the base: every layer except device_select needs an enable variable
  - limiter.patch read; its text is in libgallium-26.3.2.so

### MESA-15: The known faults on a full card, KI-222 and KI-82, are not repaired by 26.3.3 or main

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** a report for another project (draft only). **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** Mesa 26.3.2 in the base that was read, with both faults (docs/known-issues.md KI-222, KI-82; docs/upstream/radv-cache-out-of-memory.md, mesa-enomem-retry.md). 26.3.3, which `dev`'s base has since E-1105, does not repair them (see the title and Upstream)
- **Sources:**
  - READ: no commit on origin/main of 2026-12-28 since the branch point names #17329 or #16098
  - READ: src/gallium/winsys/amdgpu/drm/amdgpu_cs.cpp on main (line 1377) still tries again after -ENOMEM only while aws->allocated_oa is set, the same condition as in 26.3.2 (line 1470)
  - READ: RADV itself does try again for up to one second (radv_amdgpu_cs.c:1860-1873 at mesa-26.3.2)
- **Upstream:** No repair found by issue number, on main or staging/26.3. For KI-222 only the commit messages were searched, not the code. 888b4f6fb0a on main corrects imported video memory being counted twice in the budget; it is not nominated for 26.3.
- **Applies to:** AMD cards when the card's memory is full. Applies to the development PC, where KI-82 was seen twice.
- **Expected effect:** The base update of MESA-01 (on `dev` since E-1105) does not help with the full-card faults. The drafts stay needed.
- **Proposed step:** Keep the two drafts in docs/upstream and note the check of 2026-12-28. Only the maintainer files them.
- **Measurement:** As before: bench/vramfull.py on a PC with a Radeon card.
- **Security:** none
- **Correction by the second reader:** The first reader searched only messages for KI-222. The code on main confirms it: the failure is still not passed on. 888b4f6fb0a is described loosely: before it, an imported video memory buffer was counted once as video memory and once as system memory, not twice in the same budget.
- **The second reader on the step:** Sound. Only the maintainer files the drafts.
- **What the second reader opened:**
  - No commit message between mesa-26.3.2 and origin/main names 17329, 16098 or ENOMEM
  - amdgpu_cs.cpp on main and at 26.3.2: the same loop condition with aws->allocated_oa
  - Main's radv_shader_create in radv_pipeline_cache.c:185: the result of radv_shader_create_uncached is dropped and NULL is returned
  - Mesa 888b4f6fb0a diff

## What the second reader found in addition

### The refused priority call takes the lock that submissions need, in both Proton versions

- **Sources:**
  - READ: radv_device_memory.c and radv_amdgpu_bo.c:612 at mesa-26.3.2: normal application memory is created with AMDGPU_GEM_CREATE_VM_ALWAYS_VALID
  - READ: kernel v7.3.9-ogc1 amdgpu_gem.c:473-478: such a buffer shares the reservation lock of the program's page table root
  - READ: the same file, amdgpu_gem_op_ioctl: the lock is taken before the unknown operation is refused; amdgpu_cs.c:942: each submission takes the root's lock as well
  - READ: vkd3d-proton b5cecb26 device.c:7291, 7368, 7704 and f5210c14 device.c:7130-7620: one call for each object in MakeResident, Evict and EnqueueMakeResident or the priority call
  - INFERRED: a game that manages residency every frame can wait for its own submissions, or hold them up, for a call that does nothing
- **Why it matters:** This is a possible source of uneven frames in D3D12 games on Radeon cards that the first reader's launch option does not remove. It also reaches Proton 11.0-3. How often games make these calls is not known.
- **Proposed step:** Count the refused calls first: trace the amdgpu GEM_OP ioctl with its result and duration for one D3D12 game (needs administrator rights, no restart). If there are many per frame, compare a RADV build without OGC's vram-overcommit.patch for this one game with bench/gameperf.py. Add it to the draft report for OGC.

### With vsync, DXVK and vkd3d-proton start the game's next frame only after the frame callback

- **Sources:**
  - READ: DXVK 104cf5c7 src/dxvk/dxvk_presenter.cpp:2163-2182 waits with vkWaitForPresent2KHR in FIFO modes before it signals the frame
  - READ: vkd3d-proton f5210c14 libs/vkd3d/swapchain.c:3007-3011: present wait is used for FIFO and FIFO_RELAXED only; swapchain.c:3560-3650 releases the frame latency semaphore after the wait
  - READ: Mesa 26.3.2 and Xwayland 26.0.99.903: this completion is the frame callback of KWin for synchronous flips
  - READ: radv_physical_device.c:755-756 at mesa-26.3.2 offers present_wait and present_wait2
- **Why it matters:** A late or uneven frame callback from KWin changes when the game samples its input and starts its simulation, so one late callback can disturb more than one frame. It ties the KWin repair 5745d8f3 to nearly all vsync games.
- **Proposed step:** For KWIN-03 in [kwin.md](kwin.md) and for the frame recorder: record the frame callback time for each frame. Compare the same game with vsync on and off with bench/gameperf.py (5 runs each, no restart).

### A new Mesa starts with an empty shader cache, which can spoil every comparison of images

- **Sources:**
  - READ: radv_physical_device.c:332 at mesa-26.3.2: the cache key holds the identifier of the driver build
  - READ: docs/upstream/radv-cache-out-of-memory.md: another build of Mesa does not read the old entries (tested there)
  - READ: docs/envvars.rst: the single-file cache that Steam selects has no size limit, so old entries stay
- **Why it matters:** After the update to 26.3.3, which `dev`'s base has since E-1105, the first sessions of each game compile again and stutter more. A before and after comparison without a warm-up would blame the new image. Players will also see it after each base update with a new Mesa.
- **Proposed step:** Add a warm-up rule to every measurement across images: play the same scene until the stall test shows no new compiling, then record. Mention the effect in the notes of the release that brings the new Mesa.

### Main moves RADV's command and upload buffers in system memory to cached memory; not nominated for 26.3

- **Sources:**
  - READ: Mesa main ac9b247de16 (2026-10-23): 'This affects APUs and dGPUs where IBs are allocated in GTT (no SAM/ReBAR, limited PCIe bandwidth, or visible VRAM pressure)'; it says only that this 'should be beneficial'
  - READ: Mesa main 438e1550aa8, the same for upload buffers
  - READ: .pick_status.json on staging/26.3: both not nominated
- **Why it matters:** It concerns PCs without resizable BAR, handhelds and processors with built-in Radeon graphics, and the development PC only when the card's memory is under pressure. The first reading saw both commits on main but made no finding of them.
- **Proposed step:** No patch of our own; wait for the next feature release. Check on the development PC that resizable BAR is active (the kernel log or vulkaninfo shows it), because its absence would put these buffers on the slower path.

### A repair for a GPU hang on RDNA 3 and RDNA 4 is on the stable branch but not in 26.3.3

- **Sources:**
  - READ: Mesa cc08991a233 on staging/26.3 (2026-12-23), main 35d41e2e111: 'VRS attachment and ESO is a valid combination which wasn't tested by VKCTS and it caused a GPU hang on GFX11+'
  - READ: git log mesa-26.3.3..origin/staging/26.3 lists it, so 26.3.3 lacks it
- **Why it matters:** The RX 9070 XT is GFX12, so it is in the affected group, but only for programs that use shader objects together with a shading rate image. Whether any common game path does this was not established. It does not explain stutter.
- **Proposed step:** Note it next to D-290 to D-292 so that a hang after the update to 26.3.3 is not taken as proof against this cause. It should arrive with the release after 26.3.3.

### Main lets the RDNA 4 command processor run indirect commands without a preparing compute pass

- **Sources:**
  - READ: Mesa main 5f81e7dfc6f (2026-12-22): EXECUTE_INDIRECT_V2 is the default on GFX12 and needs PFP firmware 3030 or later; older firmware keeps the compute path
  - READ: .pick_status.json on staging/26.3: not nominated
- **Why it matters:** It removes a compute pass and a barrier for device generated commands, which vkd3d-proton can use for ExecuteIndirect. The commit gives no number, and it was a week old when it was read. It matters for the average rate more than for evenness (INFERRED).
- **Proposed step:** Do not carry it. When the next feature release arrives, check the PFP firmware version of the base's linux-firmware and measure one game that uses ExecuteIndirect heavily, old against new Mesa with a warm cache.

## Not covered by the first reading

- No game, no graphics card and no frame time was measured. The container in which this was read has no GPU, and Mesa 26.3 has removed RADV's stand-in device, so the extension list of the shipped RADV could not be printed. That the OGC patches are in the build rests on Terra's spec file and on traces of two of the three patches in the unpacked base that was read.
- The Steam client that was read is the one Valve's public download server offered on 2026-12-28. The version on the development PC was not checked, and whether Steam leaves these variables out when shader pre-caching is switched off was not traced.
- The issue pages on gitlab.freedesktop.org were not read ([why](../../docs/upstream/README.md#what-each-project-says-about-ai)); only commit messages and release notes were.
- ANV, iris and NVK were read only through commit titles and the release notes of 26.3.3. That release repairs several ANV hangs and corruptions that matter for Intel PCs (Counter-Strike 2, ARC Raiders, Crimson Desert, Dune: Awakening), but their code was not looked at.
- The 572 RADV commits on main since the branch point were filtered by words in their titles; about 45 commits were read in full. A pacing repair with an unclear title could have been missed. Changes in the shader compiler (ACO, NIR) were not judged for speed.
- NVIDIA's own driver is not part of Mesa and was not covered.
- Whether a newer Bazzite release already carried Mesa 26.3.3 was not established in the first reading: Bazzite's list of releases could not be read then, and only Terra's package index was. The second reading did not confirm it from the image either. [E-1105](../fixes/base-45.20261228/README.md) has since read the package database of Bazzite 45.20261228: it carries Mesa 26.3.3.
- Whether Steam's container uses the base's Mesa for games was assumed, not read.
- How often real games create image heaps below 8 MiB (MESA-02) is not known.
