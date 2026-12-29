# Open Gaming Collective: RADV offers memory priorities that the kernel refuses

**Status: a draft, not filed.** For the [Open Gaming Collective](https://github.com/OpenGamingCollective), whose kernel and Mesa patches Bazzite ships: its `mesa` repository.
The maintainer decides whether and from which account. Its rule about texts made with an AI was not looked up: read it before filing. Until then this page holds facts and no text to paste; say that an AI helped to find them.

TGOS record: [KI-721](../known-issues.md), E-1106, [MESA-02](../../evidence/graphics-stack/mesa.md).
Level: read in the sources and in the files of Bazzite 45.20261221 and 45.20261228. Nothing was measured, and it is not shown to cost a game anything.

**Look first** whether a current kernel still lacks the call:

```
grep -c 'define AMDGPU_GEM_OP_' /usr/src/kernels/$(uname -r)/include/uapi/drm/amdgpu_drm.h
```

It prints 3 for the kernel of Bazzite 45.20261228 (tried on the unpacked base, not on a PC): operations 0 to 2, and none for priorities.

## The facts

- Terra's Mesa package applies three patches of the collective, among them `vram-overcommit.patch` (`anda/lib/mesa/mesa.spec`, Patch32, also for 26.3.3). Its own text says that it "relies on a feature that is only present in custom-built kernels".
  It makes RADV always offer `VK_EXT_pageable_device_local_memory` and use `AMDGPU_GEM_OP_SET_PRIORITY`, operation 3.
- The kernel at `v7.3.9-ogc1` and `v7.3.9-ogc2` stops at operation 2 (`include/uapi/drm/amdgpu_drm.h`), and `amdgpu_gem_op_ioctl` returns `-EINVAL` for any other operation after it has locked the buffer. The collective's branch `features/vram-overcommit` has operation 3.
- vkd3d-proton takes the offer. Already at `b5cecb26` (the version in Proton 11.0-3) `MakeResident`, `Evict` and the setting of residency priorities each make one such call for every object that is not suballocated. Since `5e966b84` (2026-07-02; in its present form, with the switch `VKD3D_CONFIG=allow_image_heap_suballocation`, since `7f5c6aa6`; both in Proton Experimental and GE-Proton, `f5210c14`, neither in Proton 11.0-3)
  image heaps below 8 MiB are no longer suballocated when the extension is offered: "Dedicated allocations is only valuable if we can use memory priorities."
- Not known: how often a game makes these calls, and what they cost. That the driver in the base is built with the patch rests on Terra's spec and on traces of the collective's two other patches in the base's files (`libgallium-26.3.3.so` holds the text of its limiter patch);
  the extension's name in `libvulkan_radeon.so` proves nothing, because the base's other Vulkan drivers have it too ([output](../../evidence/graphics-stack/mesa/patch-traces.txt)), and no PC printed its list of extensions.

**What could be asked:** ship the patch only together with a kernel that has the operation, or let RADV ask the kernel once and offer the extension only if the call is known.

## What this draft no longer asks

Until 2026-12-29 this draft had a first part: the collective's kernel 7.3.9-ogc1.1 is built with `CONFIG_DRM_AMD_COLOR_STEAMDECK=y` (its commit `7fac29a264`, "[EXTERNALLY-MAINTAINED] HACK: add KConfig to enable driver-specific color mgmt props"),
which gives a Radeon's planes gamescope's own color properties and takes away the color pipeline that KWin could use ([KI-720](../known-issues.md)); the driver creates that pipeline only on display hardware from DCN 3.0 on.
The collective's next build, 7.3.9-ogc2.1, has the option off, and its driver file creates the planes' pipeline ([what was read](../../evidence/graphics-stack/kernel/ogc2.1-build.txt)). Nothing is left to ask there.
Two upstream repairs of the pipeline are not in `v7.3.9-ogc2`: `e740f5dd45` (Linux 7.3.10, "drm/atomic: reject colorop property changes in async flips") and `20331505df` (Linux 7.4, "drm/amd/display: pull colorops into state when recreating a plane").
They would be worth a line to the collective only if a measurement on a PC shows a fault that they repair.
