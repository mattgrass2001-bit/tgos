# Open Gaming Collective: KWin gets no plane color pipeline on Radeon, and RADV offers memory priorities that the kernel refuses

**Status: a draft, not filed.** For the [Open Gaming Collective](https://github.com/OpenGamingCollective), whose kernel and Mesa patches Bazzite ships: its `linux` repository for the first part, its `mesa` repository for the second.
The maintainer decides whether and from which account. Its rule about texts made with an AI was not looked up: read it before filing. Until then this page holds facts and no text to paste; say that an AI helped to find them.

TGOS record: [KI-720](../known-issues.md), [KI-721](../known-issues.md), E-1106, [KERNEL-01](../../evidence/graphics-stack/kernel.md), [MESA-02](../../evidence/graphics-stack/mesa.md).
Level: read in the sources and in the files of Bazzite 45.20261221 and 45.20261228. Nothing was measured, and neither part is shown to cost a game anything.

**Look first** whether a current kernel still has both:

```
grep DRM_AMD_COLOR_STEAMDECK /usr/lib/modules/$(uname -r)/config
grep -c 'define AMDGPU_GEM_OP_' /usr/src/kernels/$(uname -r)/include/uapi/drm/amdgpu_drm.h
```

`CONFIG_DRM_AMD_COLOR_STEAMDECK=y` means the first part still holds. The second command prints 3 for the kernel of Bazzite 45.20261228 (tried on the unpacked base, not on a PC): operations 0 to 2, and none for priorities.

## 1. The plane color pipeline

- The collective's commit `7fac29a264` ("HACK: add KConfig to enable driver-specific color mgmt props") adds `CONFIG_DRM_AMD_COLOR_STEAMDECK`. With it, `amdgpu_dm_plane.c` (line 2280 at `v7.3.9-ogc1`) attaches AMD's private plane properties
  (`AMD_PLANE_CTM`, `AMD_PLANE_LUT3D` and the others) and does not call `dm_plane_init_colorops()`. Bazzite's kernel 7.3.9-ogc1.1 is built with the option; the shipped `amdgpu.ko` holds the private names and not `drm_plane_create_color_pipeline_property`.
- Without a pipeline on any plane, `DRM_CLIENT_CAP_PLANE_COLOR_PIPELINE` is refused with `-EOPNOTSUPP` (`drivers/gpu/drm/drm_ioctl.c`).
- KWin 6.8.4 uses plane color pipelines only if that call succeeds (`src/backends/drm/drm_gpu.cpp`, with `KWIN_DRM_USE_COLOR_PIPELINE=1`), and it has no code for AMD's private properties. A surface that needs a color conversion is then refused for direct scanout
  (`earlyScanoutChecks()` in `drm_egl_layer.cpp`). On a desktop with HDR, Night Light or a color profile that is every full-screen game.
- gamescope of the collective (`f981a8c`, `src/Backends/DRMBackend.cpp`) uses the plane pipeline only when it has a Fixed Matrix operation, and AMD's private properties otherwise. Upstream got that operation in 7.4 (`f6c58e4ae8`), and `v7.3.9-ogc2` carries it.
  So with ogc1, turning the option off would take gamescope's color management away; with ogc2 that reason may be gone.
- `v7.3.9-ogc2` still has the switch (`amdgpu_dm_plane.c:2280`, `amdgpu_dm_crtc.c:852`).
- Upstream repairs to the pipeline that belong with it: `e740f5dd45` (7.3.10), `45e781c8b0` and `20331505df` (7.4).

**What could be asked:** offer both interfaces at once, or choose between them when the driver starts, so that KWin gets the pipeline and gamescope keeps what it uses.

**What a working pipeline would not yet give** (KWin's and the kernel's source): KWin leaves the feature off by default; it refuses scanout when the output needs a shadow buffer, and with the color setting "prefer accuracy"; and a changed plane color state is a full update, for which amdgpu refuses a tearing flip.

## 2. Memory priorities that the kernel does not have

- Terra's Mesa package applies three patches of the collective, among them `vram-overcommit.patch` (`anda/lib/mesa/mesa.spec`, Patch32, also for 26.3.3). Its own text says that it "relies on a feature that is only present in custom-built kernels".
  It makes RADV always offer `VK_EXT_pageable_device_local_memory` and use `AMDGPU_GEM_OP_SET_PRIORITY`, operation 3.
- The kernel at `v7.3.9-ogc1` and `v7.3.9-ogc2` stops at operation 2 (`include/uapi/drm/amdgpu_drm.h`), and `amdgpu_gem_op_ioctl` returns `-EINVAL` for any other operation after it has locked the buffer. The collective's branch `features/vram-overcommit` has operation 3.
- vkd3d-proton takes the offer. Since `b5cecb26` (the version in Proton 11.0-3) `MakeResident`, `Evict` and the setting of residency priorities each make one such call for every object that is not suballocated. Since `7f5c6aa6` (in Proton Experimental and GE-Proton, `f5210c14`)
  image heaps below 8 MiB are no longer suballocated when the extension is offered: "Dedicated allocations is only valuable if we can use memory priorities."
- Not known: how often a game makes these calls, and what they cost.

**What could be asked:** ship the patch only together with a kernel that has the operation, or let RADV ask the kernel once and offer the extension only if the call is known.
