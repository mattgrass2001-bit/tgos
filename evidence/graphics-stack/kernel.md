# The kernel's graphics driver and its parameters: what was read (E-1106)

Part of the [record of the graphics path](README.md), which says how this was read and checked. Nothing here was measured on a graphics card unless a line says so.

**The base.** This was read on 2026-12-28 against Bazzite 45.20261221 (with Mesa 26.3.2), the base of `dev` at that time; "the base" in this file is that one. With [E-1105](../fixes/base-45.20261228/README.md) `dev` moves to Bazzite 45.20261228. Among the packages read for the graphics path, the two bases differ only in Mesa (26.3.3, twelve packages for x86_64 and i686) and cardwire (0.12.5). The kernel of the Open Gaming Collective (OGC), 7.3.9-ogc1.1, with its configuration and modules, KWin 6.8.4-3, Xwayland 26.0.99.903, gamescope 3.17.2 and `linux-firmware` 20261124 are the same, so what this file says about the kernel and the firmware holds for both bases. [docs/graphics-stack.md](../../docs/graphics-stack.md) has the versions that `dev` ships now.

## Summary of the first reading

TGOS ships the OGC kernel 7.3.9-ogc1.1 unchanged, so a kernel repair reaches it only through a newer base or through OGC. All results come from reading source, plus checks of the shipped `amdgpu.ko` and firmware files; nothing was measured on hardware. The clearest defect is a build switch, `CONFIG_DRM_AMD_COLOR_STEAMDECK=y`, which removes the plane color pipeline from every Radeon. With it, `KWIN_DRM_USE_COLOR_PIPELINE=1` does nothing on the RX 9070 XT, and a measurement of KDE bug 527628 with that variable would show no change there. The best candidate for the stutter reported from the development PC with Adaptive Sync both on and off is a missing 7.4 repair, d07fc866c5: 7.3.9 rewrites the variable-refresh registers at every refresh, on DCN 4.0.1 possibly as a blocking firmware command under the lock that page flips need. The size of that cost is unknown, and `amdgpu.dcdebugmask=0x20000` gives a one-restart diagnostic for it. Other missing pieces are 7.4's flip and FAMS2 changes, DMCUB firmware 0.1.86.0, a rewritten VRAM allocator, and a 7.3.10 cursor repair that needs two displays. OGC adds no graphics scheduler, dmem or VRAM-overcommit patches; it does force SubVP off and changes flip throttling for every Radeon. The protected kernel parameters do not touch VRAM or page flips; `iommu.strict=1` adds work when system-memory graphics buffers are freed, and that was never measured on a graphics card. The kernel config and the amdgpu module defaults contain nothing else known to be wrong for this card.

## Summary of the second reading

We checked all 15 findings in the kernel, KWin, gamescope and firmware sources and in the unpacked base. Nothing was measured on hardware.

- **Result:** none is refuted. Nine are confirmed: 01, 04, 06, 08, 10, 11, 12, 14 and 15. Six are partly right: 02, 03, 05, 07, 09 and 13. The cited commits we looked up exist, and the repairs named as missing are missing from v7.3.9-ogc1.
- **KERNEL-07:** the mechanism is wrong for DCN cards such as the RX 9070 XT. The counter it relies on is written only by an interrupt handler that DCN does not register. With OGC's patch the driver therefore never waits at that point.
- **KERNEL-02:** the code is as described, but it is a steady cost per refresh and not shown to cause hitches. The proposed switch `amdgpu.dcdebugmask=0x20000` also changes how the memory clock is switched, so it cannot prove the cause alone. Tracing the worker and the lock should come first.
- **KERNEL-09:** it misses that this kernel leaves Intel DMA translation off by default. The protected start turns on translation itself, not only strict mode. The protection stays; the measurement plan must say what it compares.
- **KERNEL-05:** the merge scan runs only after a normal allocation has failed.
- **Most important missed point:** when the plane setup changes, amdgpu's atomic check waits for the previous flip and recalculates bandwidth, also for KWin's test commits. That fits single late frames when a game switches between scanout and composition. It is inferred, and trace points for it already exist.
- **No action needed:** a FreeSync fault with HDR under KWin that resembles the uneven frames reported from the development PC is already repaired in 7.3.9.

**Limits:** We checked the i915 and OGC IOMMU statements mostly by search and commit subject. We did not search for newer Fedora or Bazzite kernel builds.

## Findings

### KERNEL-01: The kernel is built without the plane color pipeline on Radeon, so KWin cannot use it

- **Kind:** a fault in a configuration. **Proposed:** a report for another project (draft only). **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** `CONFIG_DRM_AMD_COLOR_STEAMDECK=y` in the base's /usr/lib/modules/7.3.9-ogc1.1.fc45.x86_64/config line 7026. amdgpu then offers only the AMD private plane properties.
- **Sources:**
  - READ v7.3.9-ogc1 drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_plane.c:2280: with the option, `dm_atomic_plane_attach_color_mgmt_properties()` runs instead of `dm_plane_init_colorops()`; the option comes from OGC commit 7fac29a264, titled a HACK
  - READ shipped amdgpu.ko (byte search run in the container; reported, not recorded: its output was not kept. A second search on 2026-12-29 is kept with the script that ran it, [section 3](kernel/ogc2.1-build.txt): it says for each name whether the file holds it): `AMD_PLANE_CTM` and `AMD_PLANE_LUT3D` are present, `drm_plane_create_color_pipeline_property` and `dm_plane_init_colorops` are absent
  - READ v7.3.9-ogc1 drivers/gpu/drm/drm_ioctl.c:376-394: `DRM_CLIENT_CAP_PLANE_COLOR_PIPELINE` returns -EOPNOTSUPP when no plane has a pipeline
  - READ KWin v6.8.4 src/backends/drm/drm_gpu.cpp:207: color pipeline support needs the environment variable and success of that call
  - READ KWin v6.8.4 drm_egl_layer.cpp `earlyScanoutChecks()`: a surface that needs a color conversion is refused for scanout when no plane pipeline matches; KWin has no `AMD_PLANE_*` use
  - READ OpenGamingCollective/gamescope f981a8c src/Backends/DRMBackend.cpp:1236-1285: gamescope uses the plane pipeline only if it has a Fixed Matrix colorop, and otherwise the AMD private properties
  - INFERRED: `KWIN_DRM_USE_COLOR_PIPELINE=1` has no effect on a Radeon with this kernel
- **Upstream:** Upstream 7.3.9 creates the pipeline on amdgpu unless `AMD_PRIVATE_COLOR` is defined. v7.3.9-ogc2 keeps the switch (amdgpu_dm_plane.c:2280, amdgpu_dm_crtc.c:852). Repairs to have with it: e740f5dd45 (7.3.10), and f6c58e4ae8 Fixed Matrix, 45e781c8b0 DCN 4 shaper and 20331505df (all 7.4). ogc2 has the Fixed Matrix and shaper ones.
- **Applies to:** All Radeon cards, in KWin sessions with HDR on. Applies to the development PC (RX 9070 XT, HDR on). Monitors on Intel graphics are not affected, because i915 creates the property.
- **Expected effect:** Makes direct scanout of SDR games on an HDR desktop possible, which removes one composition pass per frame. It is a precondition only: KWin leaves the feature off by default, and other scanout conditions remain. The gain is unknown.
- **Proposed step:** Draft a report for OGC: expose both interfaces, or choose at run time, so that KWin gets the pipeline and gamescope keeps its color management. With ogc1 alone, simply turning the option off would remove gamescope's color management, because its pipeline has no Fixed Matrix. Only the maintainer files the report. Say now, wherever scanout with HDR on is measured (KWIN-04 in [kwin.md](kwin.md)), that the environment variable cannot act on this kernel.
- **Measurement:** PC with a graphics card: `drm_info` shows whether planes have `COLOR_PIPELINE` (read-only, no restart). After a kernel with the pipeline: compare, with HDR on, the environment variable on and off, with `bench/gameperf.py` and KWin's scanout state; needs a restart for the kernel and a KWin restart per setting.
- **Security:** none
- **Correction by the second reader:** The finding holds. Three conditions are missing. KWin also refuses scanout when the output needs a shadow buffer, and it refuses a non-identity pipeline when the color setting is "prefer accuracy". In the kernel, a changed plane color state is a full update (`should_reset_plane()`), and amdgpu refuses a tearing flip for a full update. So a working pipeline helps synchronized flips first.
- **Added on 2026-12-29, after both readings** ([what was read](kernel/ogc2.1-build.txt)): three statements above are out of date or too narrow.
  - "v7.3.9-ogc2 keeps the switch" is true of the source only. The build of that tag in the package that Universal Blue's image carries, 7.3.9-ogc2.1 (its header names "The Linux Community and OGC maintainer(s)" as vendor), has `# CONFIG_DRM_AMD_COLOR_STEAMDECK is not set`; it is the only line in which its configuration differs from 7.3.9-ogc1.1's besides the build's name. Its `amdgpu.ko` holds `dm_plane_init_colorops` and none of the `AMD_PLANE_*` names, the reverse of 7.3.9-ogc1.1's. So on display hardware from DCN 3.0 on the aim of the proposed step is reached another way than it asked for: the build has the option off, the driver's private plane properties (the `AMD_PLANE_*` names, which gamescope uses) are gone, and the planes have their pipeline. On older hardware the build takes those properties away and puts no pipeline in their place (the next point). No report is drafted anymore. Bazzite's `testing` had that build on 2026-12-23 ([output](../fixes/base-news/README.md)) and on 2026-12-29 ([output](kernel/base-news-2026-12-29.txt)); `stable` had 7.3.9-ogc1.1 on both days.
  - The driver creates the planes' pipeline only on display hardware from DCN 3.0 on (`dm_plane_init_colorops()`, `amdgpu_dm_plane.c` line 2128 in both tags, [section 4](kernel/ogc2.1-build.txt)). By the driver's table (`resource_parse_asic_id()`: Navi 10, 12 and 14 at DCN 2.0, Sienna Cichlid and later at 3.0 and above, Raven at 1.0 and 1.01, Renoir and Green Sardine at 2.1) that is what is sold as the RX 6000 series and later; the series names are ours, not the driver's. What is sold as the RX 5000 series and the built-in graphics of the Raven, Renoir and Green Sardine families (Ryzen 2000 to 5000 processors) get no plane pipeline from either build, so "all Radeon cards" under "Applies to" is too wide for the kernel's part. With the option the driver attaches its private plane properties by what the hardware can do, not by its version (`dm_atomic_plane_attach_color_mgmt_properties()`, lines 1928 to 1987, with the comment "HDR MULT is always available"; [section 4](kernel/ogc2.1-build.txt)), so the build without the option leaves that older hardware with neither interface. Read in the source, on no card; gamescope's code was not read again for it.
  - The 48 commits between the two tags are all about color. They bring the Fixed Matrix operation, so gamescope of the collective can use the planes' pipeline too, and from the mailing list a color pipeline after blending (`DRM_CLIENT_CAP_CRTC_COLOR_PIPELINE`), which neither KWin 6.8.4 nor the head of its 6.8 branch nor its main branch asks for (other branches were not searched). Two upstream repairs of the planes' pipeline are not in `v7.3.9-ogc2`: `e740f5dd45` (7.3.10) and `20331505df` (7.4).
  - The title says that KWin "cannot use it" because of the kernel. KWin 6.8.1 to 6.8.4 do not use it on any card unless `KWIN_DRM_USE_COLOR_PIPELINE=1` is set: 6.8.0 was released with color pipelines on, and KDE switched them off on the branch of 6.8 in `01222b41cb` because of wrong colors with direct scanout (KDE bug 525839, confirmed and open: KWin's developer writes that the tables of much hardware have less resolution than expected). KWin's main branch has them on. See KWIN-04 in [kwin.md](kwin.md).
  - What a kernel with the pipeline would let a PC show, in this order: the planes' `COLOR_PIPELINE` property (read only, with a tool that sets the client capability `DRM_CLIENT_CAP_PLANE_COLOR_PIPELINE`; without it the kernel hides the property, `drm_mode_object.c`); with the variable and a new sign-in, the planes' state in `/sys/kernel/debug/dri/*/state` (root, and a start that mounts debugfs: the General entry; Protected Gaming Mode mounts none, [D-348](../../docs/decisions.md#d-348)); a gradient judged by eye with and without a pointer in sight, because bug 525839 shows only without one; then frames. A VM with `vkms` (built as a module in both builds) can show KWin's path and its arithmetic, not a card's tables. Nothing of this was run.
- **The second reader on the step:** Sound and safe. A report that asks for both interfaces, or a choice at run time, is right; only the maintainer files it. The check with `drm_info` changes nothing. `drm_info` must set the plane color pipeline capability to see the property; otherwise the refused capability call is the proof.
- **What the second reader opened:**
  - Base config line 7026: `CONFIG_DRM_AMD_COLOR_STEAMDECK=y`
  - `amdgpu_dm_plane.c` in v7.3.9-ogc1: `#ifdef` attaches the AMD private properties, `#else` calls `dm_plane_init_colorops()`; commit 7fac29a264 is in ogc1 and ogc2
  - String search in the shipped `amdgpu.ko`, run in the container (reported, not recorded: its output was not kept): `AMD_PLANE_CTM` and `AMD_PLANE_LUT3D` present, `drm_plane_create_color_pipeline_property` and `dm_plane_init_colorops` absent
  - `drm_ioctl.c`: -EOPNOTSUPP when no plane has a pipeline
  - KWin v6.8.4 `drm_gpu.cpp` (environment variable AND that call) and `earlyScanoutChecks()`
  - gamescope-ogc f981a8c `DRMBackend.cpp`: falls back to the private properties without a Fixed Matrix
  - v7.3.9-ogc2 `amdgpu_dm_plane.c:2280` and `amdgpu_dm_crtc.c:852`: the switch is still there

### KERNEL-02: The variable-refresh timing is rewritten at every refresh, possibly with a blocking firmware command

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** 7.3.9-ogc1 schedules `dc_stream_adjust_vmin_vmax()` from the vertical interrupt on every refresh, with no check for unchanged values.
- **Sources:**
  - READ commit d07fc866c5 "only reprogram DRR when v_total values change": identical values were rewritten every frame, each paying, when FAMS is enabled, "a blocking DMUB round trip"
  - READ v7.3.9-ogc1 amdgpu_dm_irq.c:2043-2046: the call is also scheduled when variable refresh is not active, if PSR and Replay are off
  - READ v7.3.9-ogc1 amdgpu_dm_irq.c `dm_handle_vmin_vmax_update()`: the worker holds `dm.dc_lock`, which page-flip commits also take
  - READ v7.3.9-ogc1 dcn401_optc.c:309-366 and dc_dmub_srv.c:1926-1948: on DCN 4.0.1 the write goes through a waiting DMUB command when the firmware's FAMS version matches and `fams2_config.enable` is set (default true in dcn401_resource.c)
  - INFERRED: at 240 Hz that is up to 240 blocking commands a second, able to delay a flip that waits for the lock
- **Upstream:** First in 7.4-rc1. Not in 7.3.10, 7.3.11 or v7.3.9-ogc2, and it carries no stable tag. It applies cleanly to v7.3.9-ogc1 (checked with `git apply --cached --check` in a temporary index; reported, not recorded: its output was not kept, and the same holds wherever this file says that a commit applies or does not apply).
- **Applies to:** DCN 4.0.1 cards (RX 9070 series) on a monitor that supports variable refresh, with Adaptive Sync on or off. Applies to the development PC. Not verified there: that its firmware reports the matching FAMS version.
- **Expected effect:** Fewer late flips and less time under the display lock. It fits the stutter reported from the development PC (in nearly all games, with Adaptive Sync on and off; reported, not recorded), but the cause is not shown and the size is unknown.
- **Proposed step:** First run the diagnostic with `amdgpu.dcdebugmask=0x20000`, which turns FAMS2 off. If it helps, draft a request to OGC to carry d07fc866c5; otherwise wait for a 7.4 base. Do not ship the parameter as a default: it may keep the memory clock high.
- **Measurement:** PC with a graphics card: A/B with and without `amdgpu.dcdebugmask=0x20000`, one restart per side, `bench/gameperf.py` with repeated runs, Adaptive Sync on and off; record memory clock and power. Tracing the duration of `dm_handle_vmin_vmax_update` would show the cost directly. The cloud container and a VM have no DCN hardware.
- **Security:** none for the kernel repair. The diagnostic parameter is not a protected one; it is a test setting only.
- **Correction by the second reader:** The code and the missing repair are as described. Two conclusions go too far. First, this cost is paid at every refresh while the vertical interrupt is on, so it is a steady cost. It becomes a late frame only when a flip waits for the lock at that moment. The work is queued right after the refresh, while a compositor usually commits shortly before the next one. The source therefore does not support "best candidate for stutter in nearly all games"; it only supports "possible". Second, the diagnostic is confounded: `0x20000` also sets `disable_fams2`, which removes the firmware methods for memory clock switching. A better result could come from a steady memory clock instead of from fewer register writes.
- **The second reader on the step:** Safe, but change the order. First trace the duration of `dm_handle_vmin_vmax_update` and the wait for `dc_lock` in `amdgpu_dm_commit_planes`. This needs root and no restart, and `lockdown=integrity` does not cover kprobes (`LOCKDOWN_KPROBES` comes after `LOCKDOWN_INTEGRITY_MAX`). Use `dcdebugmask=0x20000` only as a second step and record the memory clock with it. Do not ship the parameter.
- **What the second reader opened:**
  - d07fc866c5, message and diff: in v7.4 only (first in v7.4-rc1), no stable tag, no copy in 7.3.y or OGC by subject search; applies to ogc1
  - `amdgpu_dm_irq.c`: `schedule_dc_vmin_vmax()` runs in the vertical interrupt handler also with VRR inactive; the worker takes `dm.dc_lock`
  - `dc.c` `dc_stream_adjust_vmin_vmax()`: no check for unchanged values
  - `dcn401_optc.c` `optc401_set_drr()` and `dc_dmub_srv_fams2_drr_update()`: `DM_DMUB_WAIT_TYPE_WAIT`
  - `dcn401_hwseq.c`: `fams2_config.enable` is cleared unless the firmware's FAMS version matches
  - `dml21_translation_helper.c` and `amdgpu_dm.c:657`: what `dcdebugmask=0x20000` changes

### KERNEL-03: Plain page flips never stay on the FAMS2 firmware path in 7.3.9

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** low. **Second reading: right in part.**
- **What TGOS ships:** `amdgpu_dm_commit_planes()` in 7.3.9-ogc1 always passes stream, plane and scaling updates with a flip.
- **Sources:**
  - READ v7.3.9-ogc1 drivers/gpu/drm/amd/display/dc/core/dc.c:4777-4796: `should_offload_fams2_flip` becomes false when `stream_update` is set
  - READ commits 123f78c8fa "Attach only plane updates that actually changed" and acc92b3aad (stream update left out when unchanged)
  - READ commit 637678d324 "Add immediate restore to FAMS2 for DRR": depends on a DMCUB support bit that 7.3.9 does not know
  - INFERRED: before these commits every flip takes the longer path whenever FAMS2 is in use
- **Upstream:** All first in 7.4-rc1; none is in 7.3.11 or ogc2. 123f78c8fa applies cleanly to ogc1; acc92b3aad and 637678d324 do not.
- **Applies to:** DCN 4.0.1 only while FAMS2 is in use. May apply to the development PC: which memory-clock switching method 4K at 240 Hz uses was not determined.
- **Expected effect:** Less work per flip and fewer clashes between flips and memory clock switches. Unknown size; no effect if FAMS2 is not in use.
- **Proposed step:** Take it with a 7.4 base. Too intertwined to ask OGC for a backport without evidence.
- **Measurement:** PC with a graphics card: the KERNEL-02 diagnostic also shows whether FAMS2 matters. Then compare a 7.4 base with the 7.3.9 base in `bench/gameperf.py`; restart needed.
- **Security:** none; a new base goes through the usual checks
- **Correction by the second reader:** The title needs its condition: this matters only while FAMS2 is in use, and otherwise plain flips take the normal path with no DMUB lock on a DisplayPort monitor. 123f78c8fa alone would not help, because `stream_update` stays set until acc92b3aad; the two belong together. 637678d324 adds a configuration bit in the command sent to the firmware; its diff does not show a check of a firmware support bit.
- **The second reader on the step:** Sound: take it with a 7.4 base, no backport. Determine first whether FAMS2 is in use at all: on the General entry, `amdgpu_dm_visual_confirm` offers the values 16 (memory clock switch) and 19 (FAMS2) in `dc.h`.
- **What the second reader opened:**
  - `dc.c` `commit_planes_for_stream_fast()`: offload needs `dc_state_is_fams2_in_use()` and no `stream_update`
  - `amdgpu_dm.c` in ogc1: always passes `&bundle->stream_update`, `plane_info` and `scaling_info`
  - 123f78c8fa, acc92b3aad, 637678d324, diffs read: all in v7.4 only; the first applies to ogc1, the other two do not
  - `dc_hw_sequencer.c`: the DMUB lock is taken for a flip only when FAMS2 is in use or the link requires it

### KERNEL-04: Newer display firmware for the RX 9070 series changes immediate flips

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** `dcn_4_0_1_dmcub.bin.xz` from package `amd-gpu-firmware 20261124-1.fc45`; its content is identical to linux-firmware tag 20261124.
- **Sources:**
  - READ linux-firmware commit 8d6d62ac (2026-11-27): DCN401 DMCUB 0.1.86.0, "Do not optimize immediate flip time"
  - READ sha256 comparison run in the container (reported, not recorded: the sums were not kept): the base's DCN401 file equals tag 20261124 and differs from the current head
  - READ same comparison: gc_12_0_1, sdma_7_0_1, smu_14_0_3 and gc_12_0_0_uni_mes are identical in base, tag and head
- **Upstream:** In linux-firmware tag 20261224. No other RX 9000 firmware changed since 20261124.
- **Applies to:** RX 9070 series. Applies to the development PC; INFERRED that only tearing (immediate) flips are affected.
- **Expected effect:** Possibly more reliable tearing flips. The commit gives no numbers. No effect expected on synchronized flips.
- **Proposed step:** Take it with the next base that has `amd-gpu-firmware` 20261224 or later. Check that version when the base is updated.
- **Measurement:** PC with a graphics card: tearing allowed, `bench/gameperf.py`, old against new base; restart needed.
- **Security:** none; firmware stays the distribution's signed package, not a file added by hand
- **The second reader on the step:** Sound. It comes with the base's own package. The gain is unknown and concerns tearing flips by the wording of the release note only.
- **What the second reader opened:**
  - linux-firmware 8d6d62ac: DCN401 DMCUB 0.1.86.0, "Do not optimize immediate flip time"
  - `git log 20261124..20261224 -- amdgpu`: three commits, all DMCUB
  - sha256 run in the container for 12 files (DMCUB, SMU, PSP, GC, SDMA, VCN; reported, not recorded: the sums were not kept): base equals tag 20261124 for all; only `dcn_4_0_1_dmcub` differs in 20261224

### KERNEL-05: The VRAM allocator can stall while it merges fragmented memory

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** 7.3.9-ogc1 has separate trees for cleared and used VRAM blocks and `__force_merge()` (drivers/gpu/buddy.c:303, called at 501, 580 and 1493).
- **Sources:**
  - READ commit 1ad5e807f7: `__force_merge()` scans all blocks under the VRAM manager lock, "leading to allocation stalls and failures for large contiguous requests"; the rewrite removes it
  - READ `git grep` in v7.3.9-ogc1: the function is still used
- **Upstream:** First in 7.4-rc1 (2026-08-25). Not in 7.3.11 or ogc2. A large rewrite, so not a small backport.
- **Applies to:** All Radeon cards using this allocator, mostly after long play or with nearly full VRAM. Applies to the development PC.
- **Expected effect:** Could remove occasional hitches when a game allocates large buffers in fragmented VRAM. No effect on steady pacing. How often it happens in games is not shown.
- **Proposed step:** Take it with a 7.4 base; list it among the reasons to move.
- **Measurement:** PC with a graphics card: play long enough to fragment VRAM, then trace the time spent in `amdgpu_vram_mgr_new` and match it with hitches from `bench/gameperf.py`. Needs root for tracing, no restart.
- **Security:** none
- **Correction by the second reader:** `__force_merge()` is not part of every allocation. It runs only after the normal attempt failed at the smallest allowed order and when cleared memory exists (`mm->clear_avail`). Of the three calls, only the one near line 1493 is in the allocation path; the calls at 501 and 580 are in `gpu_buddy_fini()` and `gpu_buddy_reset_clear()`. The commit's test is a Vulkan conformance test and gives block counts, not times or game results.
- **The second reader on the step:** Sound. Tracing `amdgpu_vram_mgr_new` is the right measurement; trace `__force_merge` too if the symbol is not inlined. Low priority until a trace shows it.
- **What the second reader opened:**
  - 1ad5e807f7, message: in v7.4 only (v7.4-rc1); does not apply to ogc1
  - `drivers/gpu/buddy.c` in ogc1: `__force_merge()` and its three callers
  - `amdgpu_vram_mgr.c`: allocation runs under `mgr->lock`

### KERNEL-06: Cursor movement blocks on the firmware when a second display is idle

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** 7.3.9-ogc1 lacks the repair.
- **Sources:**
  - READ commit ccc59de77a (upstream 7b7139e470), "Disallow idle on cursor update during ISM hysteresis": reported on an RX 9070 XT under Xorg, up to four waiting DMUB commands per cursor update under the display lock, 9172 of 12675 cursor updates affected
  - READ the same commit: the case needs another display controller that is static
- **Upstream:** In 7.3.10 (stable). Not in v7.3.9-ogc2. Applies cleanly to ogc1.
- **Applies to:** DCN 4.0.1 with two or more displays on the card. Does not apply to the development PC while it has one monitor; it would with a second one.
- **Expected effect:** Removes hitches while the mouse moves on multi-monitor RX 9000 PCs. The effect on such PCs is likely clear; none with one monitor.
- **Proposed step:** Take a base with 7.3.10 or later, or an OGC build that merges it.
- **Measurement:** PC with an RX 9000 card and two monitors, one static: move the mouse in a game, compare `bench/gameperf.py` before and after; restart for the kernel.
- **Security:** none
- **Correction by the second reader:** The numbers describe legacy cursor updates that hold no vertical-interrupt reference, seen under Xorg. The effect under KWin on Wayland is not shown, so "likely clear" is too strong for TGOS.
- **The second reader on the step:** Sound. No action for the development PC with one monitor.
- **What the second reader opened:**
  - ccc59de77a, message and diff: in v7.3.10 and v7.3.11, not in ogc1 or ogc2; applies to ogc1
  - The message gives 9172 of 12675 updates, an RX 9070 XT under Xorg, and the need for a second, static display

### KERNEL-07: OGC changes flip throttling for every Radeon

- **Kind:** something nobody has measured. **Proposed:** write it down. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** OGC commit c190868036 sets `vrr_active = true` always in `amdgpu_dm_commit_planes()` (amdgpu_dm.c:3860).
- **Sources:**
  - READ v7.3.9-ogc1 amdgpu_dm.c:4045-4085: the throttle now counts from the last completed flip, not from the current refresh, also at a fixed refresh rate
  - READ comment in the same place: the old rule exists for clients that use target refresh counts (GLX_OML_sync_control, DRI3/Present)
  - READ same place: a commit that must wait sleeps in steps of `usleep_range(1000, 1100)`
  - INFERRED: late commits at a fixed refresh rate gain a chance to make the current refresh
- **Upstream:** Not upstream; v7.4 does not have it. Still in ogc2.
- **Applies to:** All Radeon cards when variable refresh is not active. Applies to the development PC with Adaptive Sync off.
- **Expected effect:** Probably helps late frames at a fixed refresh rate. It could also upset pacing for clients that rely on target counts. Neither is shown.
- **Proposed step:** Record it as a difference from upstream, to check first if fixed-refresh pacing differs between TGOS and another distribution. No change proposed.
- **Measurement:** PC with a graphics card: Adaptive Sync off, OGC kernel against a stock kernel of the same version, `bench/gameperf.py` plus presentation times; one restart per side. A stock kernel would be a lab comparison only.
- **Security:** none; do not run a foreign kernel as a protected start
- **Correction by the second reader:** The patch exists, but the described effect is wrong for DCN cards such as the RX 9070 XT. The value for the last completed flip is written only by an interrupt handler that DCN does not register, so it stays at its starting value (0). `target_vblank` is then 1 and the wait loop ends at once. With the patch, amdgpu therefore never waits here, at a fixed or a variable refresh rate, and the 1 ms sleeps do not occur. Without the patch, a flip at a fixed rate that arrives inside the vertical blank waits in steps of at least 1 ms. INFERRED: the patch helps late flips at a fixed rate, and only the wait for the previous flip's completion keeps flips apart.
- **The second reader on the step:** Documenting it is right, with the corrected mechanism. A comparison with a stock kernel is a lab matter and not needed now.
- **What the second reader opened:**
  - c190868036, message and diff; still in ogc2, not in v7.4
  - `git grep last_flip_vblank` in ogc1, 7.3.11 and 7.4: the only write is in `dm_pflip_high_irq()`
  - `amdgpu_dm_dcn10_register_irq_handlers()` in ogc1: registers VUPDATE_NO_LOCK and hotplug, no page flip interrupt; the comment in `dm_crtc_high_irq_handler()` says GRPH_PFLIP is not used on DCN
  - `amdgpu_dm.c:4045-4085`

### KERNEL-08: OGC forces SubVP off on DCN 3.2 and 4.0.1

- **Kind:** a default worth a second look. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** OGC commit 494d07d06f sets `.force_disable_subvp = true` for dcn32, dcn321 and dcn401 (dcn401_resource.c:780).
- **Sources:**
  - READ commit 494d07d06f: avoids a white flash when leaving SubVP for multi-plane overlay at 4K and 120 Hz or more
  - READ v7.4 dcn401_resource.c: the default is still false upstream
  - INFERRED: with one method for memory clock switching gone, 4K at 240 Hz may rely on FAMS2, or keep the memory clock high
- **Upstream:** Not taken upstream. Still in ogc2.
- **Applies to:** RX 7000 and RX 9000 at high resolution and refresh. Applies to the development PC.
- **Expected effect:** Mainly power and heat, not frame times. It avoids a visible flash.
- **Proposed step:** Keep it. Note that it can push the card toward the FAMS2 path of KERNEL-02.
- **Measurement:** PC with a graphics card: read memory clock and power on the idle desktop at 4K 240 Hz and at a lower rate; no restart.
- **Security:** none
- **Correction by the second reader:** The inference can be made more exact. The driver first tries to switch the memory clock during active scanout, then on alternating frames, then in the blank, and last with firmware help (fw_drr). FAMS2 is needed only for the last one.
- **The second reader on the step:** Sound. Reading the memory clock on an idle desktop is a good and cheap check.
- **What the second reader opened:**
  - 494d07d06f, message and diff for dcn32, dcn321 and dcn401
  - v7.4 `dcn401_resource.c:780`: false
  - `dml2_pmo_dcn4_fams2.c`: with SubVP off, one display can use vactive, alternate, vblank or fw_drr

### KERNEL-09: The cost of strict IOMMU invalidation for graphics buffers in system memory is not measured

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** `iommu.strict=1`, `intel_iommu=on` and `iommu.passthrough=0` in data/protected-kargs.conf.
- **Sources:**
  - READ v7.3.9-ogc1 drivers/gpu/drm/ttm/ttm_pool.c:303, 707, 321, 537-548: system pages are mapped for the card in chunks up to 2 MB and unmapped when freed
  - READ v7.3.9-ogc1 drivers/iommu/dma-iommu.c:823-843: without a flush queue every unmap waits for the invalidation
  - READ docs/performance.md lines 51 and 173-174: the earlier `iommu.strict=0` comparison ran in a VM on processor and storage tests, not on a graphics card
  - INFERRED: buffers in VRAM and page flips do not pay this cost; freeing system-memory buffers and moving memory back from an eviction do
- **Upstream:** Nothing newer found that changes this path.
- **Applies to:** All TGOS PCs on the protected start with a discrete card. Applies to the development PC; matters most when VRAM is full or a game frees many upload buffers.
- **Expected effect:** Probably small in steady play, because the pool reuses pages. Could lengthen hitches during heavy streaming. Unknown until measured.
- **Proposed step:** Keep the parameter. Measure the cost once, so that it can be stated.
- **Measurement:** PC with a graphics card: `bench/gameperf.py` on a streaming-heavy game, protected start against the General entry, one restart per side. The two entries differ in more than this one parameter, so also trace the time in `__iommu_dma_unmap`; needs root.
- **Security:** Touches a protected parameter only as the thing measured. No change to it is proposed; it protects against DMA from devices.
- **Correction by the second reader:** The finding looks only at strict mode and misses the larger difference on Intel PCs. This kernel leaves Intel's DMA translation off by default, so the General entry normally gives the Radeon no translation, while the protected start turns it on through `intel_iommu=on`. Every access of the card to system memory is then translated, not only the freeing of buffers. The project's own VM result points the same way: strict invalidation was not the cause of the slower input and output there, translation was. That result is specific to a virtual IOMMU and says nothing about the size on the development PC.
- **The second reader on the step:** Keeping the parameters is right. Protected against General measures translation, strict mode and all other parameters together, so report it as the cost of the whole protected start. The trace of `__iommu_dma_unmap` isolates the unmap part without touching a protected parameter. Do not add a weakened entry on the development PC; that belongs in the lab.
- **What the second reader opened:**
  - `ttm_pool.c`: `dma_map_page()` per chunk, `dma_unmap_page()` when freed to the pool
  - `dma-iommu.c` `__iommu_dma_unmap()`: `iommu_iotlb_sync()` without a flush queue
  - Base config: `CONFIG_INTEL_IOMMU_DEFAULT_ON` is not set, `CONFIG_IOMMU_DEFAULT_DMA_LAZY=y`; `drivers/iommu/intel/iommu.c`: default policy off, with an opt-in by firmware that maps trusted devices one to one
  - The base's `kargs.d` sets only `quiet rhgb`
  - docs/performance.md, section Attribution

### KERNEL-10: OGC's VRAM overcommit work is not in the shipped kernel

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** write it down. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** Neither v7.3.9-ogc1 nor v7.3.9-ogc2 contains the `features/vram-overcommit` commits. The dmem min/low limits are present from upstream (ttm_bo.c:582-585, `CONFIG_CGROUP_DMEM=y`).
- **Sources:**
  - READ OGC branch features/vram-overcommit (2026-08-27): "Use drm_exec to reliably pin fb buffers", "Add VRAM claim throttling", "Don't evict page tables"
  - READ commit subjects of v7.3.9..v7.3.9-ogc1 and ogc2: none of them, and no graphics scheduler, dmem or sparse-binding patch
- **Upstream:** Not in 7.4 either. The branch is unmerged, so it is experimental.
- **Applies to:** Radeon cards when games need more VRAM than the card has. Applies to the development PC only in that case.
- **Expected effect:** Could make full VRAM less harmful. Not shown.
- **Proposed step:** Watch the branch. Add it to the known issue on full VRAM as work in progress elsewhere. Do not carry it.
- **Measurement:** PC with a graphics card, once a kernel has it: the project's existing full-VRAM scenario, restart for the kernel.
- **Security:** none
- **The second reader on the step:** Sound: watch it, do not carry it.
- **What the second reader opened:**
  - Clone of `features/vram-overcommit`: latest commits of 2026-08-27, among them "Add VRAM claim throttling"
  - Search by subject in v7.3..v7.4 and v7.3.9..v7.3.9-ogc2 for three of its commits: no match
  - `CONFIG_CGROUP_DMEM=y`

### KERNEL-11: FreeSync data for monitors above 255 Hz is wrong in 7.3.9

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** 7.3.9-ogc1 lacks the change to the version 3 infopacket.
- **Sources:**
  - READ commit 6a9d5e2f06 "Use FreeSync v3 infopacket for sinks above 255 Hz", tested on an RX 9070 XT, tagged for stable
- **Upstream:** In 7.4-rc4 and later. Not in 7.3.11 or ogc2 although it is tagged for stable.
- **Applies to:** FreeSync monitors above 255 Hz on Radeon. Does not apply to the development PC with its 240 Hz monitor, unless the monitor reports a higher maximum.
- **Expected effect:** Correct variable refresh on 280 to 500 Hz monitors. None at 240 Hz.
- **Proposed step:** Take it with a 7.4 base or a later 7.3 release that has it.
- **Measurement:** PC with a Radeon and a monitor above 255 Hz: Adaptive Sync on, the monitor's own refresh display and `bench/gameperf.py`; restart for the kernel.
- **Security:** none
- **Correction by the second reader:** The choice follows the monitor's maximum, not the mode in use. A monitor with a higher maximum that runs at 240 Hz would also change.
- **The second reader on the step:** Sound. No action for a 240 Hz monitor.
- **What the second reader opened:**
  - 6a9d5e2f06, message and diff: first in v7.4-rc4, not in 7.3.11 or ogc2, tagged for stable, applies to ogc1
  - The condition is `amd_vsdb_version == 3` and `max_vfreq > 255`

### KERNEL-12: Lockdown hides the driver's writable debug switches on a protected start

- **Kind:** something nobody has measured. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** `lockdown=integrity` in data/protected-kargs.conf.
- **Sources:**
  - READ v7.3.9-ogc1 fs/debugfs/file.c `debugfs_locked_down()`: files that can be written, or have ioctl or mmap, are refused; read-only files stay readable
  - INFERRED: amdgpu switches such as the visual confirm marks cannot be used on a protected start; frame timing itself does not change
- **Upstream:** Nothing newer found.
- **Applies to:** Measurements on any protected start, the development PC included.
- **Expected effect:** No effect on frame times. It decides which start entry a display measurement needs.
- **Proposed step:** Say in docs/game-performance-measurement.md that writable amdgpu debug files need the General entry, and that read-only files work on the protected start.
- **Measurement:** None needed for frame times. A VM with lockdown on can confirm the refusal for a writable debugfs file.
- **Security:** none; lockdown stays
- **Correction by the second reader:** Add that a file with write permission cannot be opened even for reading on a protected start; that includes `amdgpu_dm_dtn_log`. Kernel tracing with kprobes is not blocked by `lockdown=integrity`.
- **The second reader on the step:** Sound; a documentation change only.
- **What the second reader opened:**
  - `fs/debugfs/file.c` `debugfs_locked_down()`
  - `amdgpu_dm_debugfs.c`: `amdgpu_dm_visual_confirm` is 0644, `amdgpu_dm_capabilities` is 0444
  - Base config: no option that turns lockdown on through Secure Boot, `CONFIG_LOCK_DOWN_KERNEL_FORCE_NONE=y`
  - `include/linux/security.h`: kprobes are beyond the integrity level

### KERNEL-13: The other protected parameters do not change how the graphics driver works

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** `efi=disable_early_pci_dma`, `amd_iommu=force_isolation` and the `module_blacklist` entries in data/protected-kargs.conf.
- **Sources:**
  - READ v7.3.9-ogc1 drivers/firmware/efi/libstub/pci.c: `efi=disable_early_pci_dma` acts only in the EFI stub, before the kernel runs
  - READ v7.3.9-ogc1 drivers/iommu/amd/init.c:3867 and iommu.c:737: `force_isolation` keeps devices out of the identity domain
  - READ OGC's PerfOpt IOMMU patch: for APUs in the identity domain only, so it stays inactive on a protected start
  - INFERRED: a discrete Radeon loses nothing from these beyond the DMA mapping of KERNEL-09
- **Upstream:** Nothing newer found.
- **Applies to:** All protected starts. On the development PC `amd_iommu` has no effect, because the processor is from Intel.
- **Expected effect:** None on frame times with a discrete card.
- **Proposed step:** None. The parameters stay.
- **Measurement:** The protected against General comparison of KERNEL-09 covers it.
- **Security:** none; nothing is changed
- **Correction by the second reader:** The statements about these parameters hold. The conclusion that a discrete card loses nothing further depends on KERNEL-09, where translation itself is a cost on Intel. For monitors on Intel graphics, i915 has separate rules while DMA translation is active (`intel_bw.c:942`, `intel_fbc.c:1637`, `intel_display.c:866`), so "do not change how the graphics driver works" is true for amdgpu, not for i915.
- **The second reader on the step:** No change is proposed, which is right.
- **What the second reader opened:**
  - `efi-stub-helper.c:99` and `libstub/pci.c`: the option acts in the EFI stub
  - `drivers/iommu/amd/init.c`: `force_isolation` sets one flag
  - OGC commits 85de01c345 and 694935cf11, by subject only
  - `i915` uses of `intel_display_vtd_active()`

### KERNEL-14: Kernel config and amdgpu defaults are otherwise right for this card

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** Config: `HZ_1000`, `PREEMPT_LAZY` with `PREEMPT_DYNAMIC`, `SCHED_CLASS_EXT`, `CGROUP_DMEM`, no lockdep, KASAN, DMA or DRM debugging. amdgpu: `aspm=-1`, `runpm=-1`, `dcdebugmask=0`, `freesync_video=0`, `uni_mes=1`, `sched_hw_submission=2`.
- **Sources:**
  - READ the base's /usr/lib/modules/7.3.9-ogc1.1.fc45.x86_64/config
  - READ v7.3.9-ogc1 drivers/gpu/drm/amd/amdgpu/amdgpu_drv.c for the defaults
  - READ base usr/lib/modprobe.d, etc/modprobe.d and kargs.d, and the TGOS image files: no amdgpu, i915 or drm option is set
  - READ v7.3.9-ogc1 `amdgpu_device_aspm_support_quirk`: Alder, Raptor and Tiger Lake are listed, Arrow Lake is not, so link power saving follows the BIOS there
- **Upstream:** No later change of a default for Navi 48 was found.
- **Applies to:** All TGOS PCs. Applies to the development PC.
- **Expected effect:** None; no change is proposed. PCIe link power saving on Arrow Lake is an open question, not a known fault.
- **Proposed step:** None. Do not ship amdgpu tuning parameters without a measurement.
- **Measurement:** If wanted: PC with a graphics card, `amdgpu.aspm=0` against the default in `bench/gameperf.py`, one restart per side.
- **Security:** none
- **Correction by the second reader:** `INIT_ON_ALLOC_DEFAULT_ON=y` was not mentioned: the kernel clears every page it hands out. It is a security default and stays.
- **The second reader on the step:** Sound. `amdgpu.aspm=0` is acceptable as a test setting, one restart per side.
- **What the second reader opened:**
  - Base config: `HZ_1000`, `PREEMPT_LAZY`, `PREEMPT_DYNAMIC`, `SCHED_CLASS_EXT`, `CGROUP_DMEM`, `PCIEASPM_DEFAULT`
  - `amdgpu_drv.c`: `aspm=-1`, `runtime_pm=-1`, `dc_debug_mask` 0, `freesync_vid_mode` 0, `uni_mes=1`, `sched_hw_submission=2`, `dc_feature_mask=2`
  - `amdgpu_device.c`: the ASPM list has Alder, Raptor and Tiger Lake, not Arrow Lake; the automatic choice follows `pcie_aspm_enabled()`
  - Search for amdgpu, i915 and iommu options in the base's `modprobe.d` and `kargs.d`: none found

### KERNEL-15: Several high-refresh and Navi 48 repairs are already in the shipped kernel

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** 7.3.9-ogc1 contains the repairs listed under Sources.
- **Sources:**
  - READ v7.3.9-ogc1 history: 63e19ef3dd "Atomize IRQ register read/modify/write ops" (vertical interrupt timeouts at high refresh rates)
  - READ v7.3.9-ogc1 history: 2ac2fe765e "fix MALL hysteresis timer underflow at high refresh rates", 2e54a92e01 (no self-refresh on tearing flips), eaeac1498b (SDMA workaround for DCC corruption)
  - READ OGC f6526c0261 (TLB sequence handling), which 7.3.10 has as c59b0a0e85, and OGC DSC patches 33a538adcb and 5a5ed9ddfa
  - READ OGC VRR series: mostly HDMI 2.1; its `passive_vrr` properties have no user in KWin 6.8.4
- **Upstream:** The DSC tables of 5a5ed9ddfa and most of the VRR series are not upstream.
- **Applies to:** Radeon cards, the development PC included. The HDMI parts do not apply to its DisplayPort monitor. Whether that monitor uses DSC was not determined.
- **Expected effect:** None to gain; these need no work.
- **Proposed step:** None. Check that they survive the move to a 7.4 base.
- **Measurement:** None needed.
- **Security:** none
- **Correction by the second reader:** 2ac2fe765e concerns DCN 3.0 and idle power saving, so it does not matter for the RX 9070 XT. On DSC: INFERRED from the pixel rate, 4K at 240 Hz with 10 bits per color needs more than 60 Gbit/s, so with HDR on the link uses DSC unless it runs at UHBR20.
- **The second reader on the step:** No action is right.
- **What the second reader opened:**
  - 63e19ef3dd, 2ac2fe765e, 2e54a92e01 and eaeac1498b are ancestors of v7.3.9
  - f6526c0261, 33a538adcb and 5a5ed9ddfa are in ogc1; c59b0a0e85 is in 7.3.10
  - 2ac2fe765e, message: DCN 3.0 idle power saving above about 243 Hz
  - KWin v6.8.4 has no use of `passive_vrr`

## What the second reader found in addition

### A changed plane setup makes amdgpu's atomic check wait for the previous flip, also for KWin's test commits

- **Sources:**
  - READ v7.3.9-ogc1 `amdgpu_dm.c` `do_aquire_global_lock()`: takes all mode-setting locks and waits for `hw_done` and `flip_done` of earlier commits; it is called from the atomic check when `lock_and_validation_needed` is set, followed by `dc_validate_global_state()`
  - READ same file `should_reset_plane()`: planes added or removed, a new size, pixel format, modifier or color state all lead there
  - READ `drm_atomic_uapi.c`: `DRM_MODE_ATOMIC_TEST_ONLY` commits run the check; the driver code has no exception for them
  - READ KWin v6.8.4 `drm_output.cpp`: `testPresentation()` sends a test commit while a frame is prepared; the comment in `recommendsOverlayUse()` says amdgpu "on some hardware has really slow atomic tests when overlays are involved", and release versions leave overlays off
  - READ v7.4: the same wait is still there
- **Why it matters:** INFERRED: whenever a game switches between direct scanout and composition, or a plane changes, KWin can stall until the previous flip is done, plus the bandwidth calculation. This gives single late frames rather than a steady cost, with Adaptive Sync on and off. In steady play with an unchanged setup it does not happen.
- **Proposed step:** Measure first. A frame recorder (`bench/screenpace.py`, not in `dev` yet) should capture `amdgpu_dm_atomic_check_begin` and `amdgpu_dm_atomic_check_finish`, and KWin's switches between scanout and composition, and match long checks with hitches. This needs a PC with a graphics card and root, no restart. Keep overlays off (`KWIN_USE_OVERLAYS` unset).

### The protected start turns Intel DMA translation on; the General entry normally runs without it

- **Sources:**
  - READ base config: `CONFIG_INTEL_IOMMU_DEFAULT_ON` is not set
  - READ `drivers/iommu/intel/iommu.c`: default policy off; a firmware opt-in maps trusted devices one to one
  - READ `data/protected-kargs.conf`: `intel_iommu=on`, `iommu.passthrough=0`, `iommu.strict=1`
  - READ docs/performance.md, Attribution: in the VM, translation and not strict mode was the cause
- **Why it matters:** It is a difference between the two start entries that affects every access of the Radeon to system memory, such as uploads and full-VRAM cases. The first reader named only strict mode. The size on real hardware is unknown.
- **Proposed step:** Keep the protection. Say in the measurement plan that protected against General includes translation, and compare the two entries with `bench/gameperf.py`, one restart per side.

### With SubVP off, the last choice for memory clock switching stretches frames, and it is allowed during variable refresh

- **Sources:**
  - READ `dml2_pmo_dcn4_fams2.c`, list for one display: vactive, SubVP, alternate, vblank, fw_drr
  - READ `dml21_translation_helper.c`: fw_drr during active variable refresh is blocked only for two values of `disable_fams_gaming`; the default value 0 is `INGAME_FAMS_SINGLE_DISP_ENABLE` (`dc.h`)
  - READ `dc.h`: visual confirm values 16 (memory clock switch) and 19 (FAMS2)
- **Why it matters:** INFERRED: which method 4K at 240 Hz uses decides whether KERNEL-02 and KERNEL-03 matter, whether the memory clock stays high, and whether firmware changes frame length while a game runs. Nobody has read it on the card.
- **Proposed step:** On the General entry, write 16 and then 19 to `amdgpu_dm_visual_confirm` for a moment, note the marks in a game with Adaptive Sync on and off, and set it back to 0. No restart beyond the one into General.

### Four FreeSync repairs that look relevant are already in 7.3.9

- **Sources:**
  - READ de5818e8a0 (in v7.3.8 and later, ogc1): keeps FreeSync flip timing when planes are reset; its upstream text (fff46a3228) names KWin 6.8.1 with HDR and "Prefer efficiency", which pinned the frame time
  - READ d7287504a3 (v7.3.5 and later): keeps the nominal timing while variable refresh is inactive
  - READ f9dc167b0f (v7.3.9): vertical interrupt reference only on active displays
  - READ 9b4315d340 (v7.3.5 and later): HDR flag in the FreeSync packet on DisplayPort
  - READ KWin 8c5bd6e6c5 (in v6.8.2 and later): post-blend offloading off without color pipelines
- **Why it matters:** The first one describes uneven frames with HDR and Adaptive Sync under KWin, close to what was reported from the development PC. It is repaired on both sides in what we ship, so it is not the cause.
- **Proposed step:** None. Record it, so that nobody searches for it again. Check de5818e8a0's upstream twin when moving to a 7.4 base; v7.4 has it.

## Not covered by the first reading

- No run on hardware: every effect is read or inferred, none is measured.
- Whether the DCN 4.0.1 firmware reports the FAMS version that turns on the blocking command of KERNEL-02, and which memory-clock switching method 4K at 240 Hz uses.
- Whether the monitor of the development PC runs with DSC.
- The drm/amd issue pages: trackers on gitlab.freedesktop.org were not opened ([why](../../docs/upstream/README.md#what-each-project-says-about-ai)); only commit texts were used.
- i915 and xe repairs were only skimmed by commit subject, as were SMU 14 power management and 7.4's cleanup commits.
- Whether Fedora, Bazzite or OGC already publish a build with newer firmware or a kernel after ogc2. The head of OGC's 7.3 branch, as fetched, was ogc2.
- The OGC feature branches for scheduler, dmem and sparse binding were read by commit subject only.
- The remaining smaller missing repairs were only listed by commit, not ranked and not read a second time: 6ebbd1d979 (in 7.3.11, "Stop drm_crtc_wait_one_vblank() when vblank is turned off"), fb1b272dbf (7.4, "Fall back to overlay cursor on dcn4x when top plane doesn't fill CRTC"), 1da69d79fd (7.3.10, "allow dispatch tunneling on GFX12"), 78cdd96ab4 (7.4, "place VRAM-capable dma-buf imports in the PREEMPT domain"), 385373fb37 and 3d0b5a60e4 (both 7.3.10), the i915 repairs 99522306c7 and 0150ae414a (both 7.3.10), and the MST DSC repairs of 7.3.11 (470c7ff149, 6fd40ed331 and 64530ae527).
