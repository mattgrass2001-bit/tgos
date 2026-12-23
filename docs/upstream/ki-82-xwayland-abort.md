# Draft: Xwayland aborted by radeonsi on a rejected submission (KI-82)

**Status: draft, not filed.** Whether to file it is not decided. See [README.md](README.md).

**Changed on 2026-12-22:**

- **Do not paste part A.** Mesa's rules ask that the text of comments is the sender's own
  ([what each project says about AI](README.md#what-each-project-says-about-ai)). Use it as material.
- **The cause is now known and a fix is tested** (E-330): Mesa gave up trying again in 26.0. See
  [mesa-enomem-retry.md](mesa-enomem-retry.md), which is the better thing to send. Issue #16098 says that the abort is not
  a regression; the abort after a single refusal is one.
- The kernel's part has its own report since 2026-12-03, [drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239).
- The development PC had a second case on 2026-12-21, without an abort
  ([record](../../evidence/physical/ki-82-second-case-2026-12-21.md)).
- **Which step may have returned `-ENOMEM`:** part A calls this open, and for the real case it still is. In a user-mode kernel (UNIT, E-448) TTM refuses a submission when it meets a busy lock, although the PC's memory has room. The most
  likely buffer is radeonsi's own ring for vertex attributes (THEORETICAL). See [amdgpu-pin-full-card.md, part C](amdgpu-pin-full-card.md#c-ttm-a-programs-submission-is-refused-although-the-pcs-memory-has-room).

## Where it goes, and why two places

1. **First: a comment on [Mesa #16098](https://gitlab.freedesktop.org/mesa/mesa/-/work_items/16098).** That issue
   already describes the fault and asks for the fix that would have avoided this abort (not tested): do not treat
   `-ENOMEM` from a command submission as a lost context. What TGOS adds is a second kind of victim. There the
   compositor died; here the compositor survived and Xwayland died, with every X client.
2. **Then: a short comment on [xserver #1612](https://gitlab.freedesktop.org/xorg/xserver/-/work_items/1612)**, so that
   Xwayland's developers know of a trigger that is not a GPU reset.

**Why not ask Xwayland only for a robust context.** Read in Mesa 26.3.1's `src/gallium/winsys/amdgpu/drm/amdgpu_cs.cpp`
(THEORETICAL: read, not tested): once a context's software reset status is set, `amdgpu_cs_submit_ib` fails every
later submission of that context with `-ECANCELED`. A robust context would not be aborted, but it would draw nothing
more after the first rejected submission. Xwayland would then have to notice the loss and recreate its context, which
is the hard part discussed in #1612. A robust context without recovery only turns a crash into a frozen Xwayland. The
fix that helps every program at once is the one #16098 asks for, in Mesa.

## A. Comment for Mesa #16098

> Another data point, with a different victim: on KDE Plasma (Wayland) the compositor survived and **Xwayland** was
> aborted, which ended every X client: Steam and a game running under Proton.
>
> **Setup:** Radeon RX 9070 XT (gfx1201, 16 GB), Intel Core Ultra 7 270K Plus, 31 GiB RAM (TTM `pages_limit` 15.4 GiB,
> `mem_info_gtt_total` 15.4 GiB). Kernel 7.3.5-ogc3.1.fc45 (Bazzite's kernel), Mesa 26.3.1 (Terra package
> mesa 26.3.1-2.fc45), Xwayland 26.0.99.903, KWin 6.8.3, libdrm 2.4.134. The system is TGOS 0.1.7, an image derived
> from Bazzite 45.20261125. One monitor, on the Radeon.
>
> **Workload:** a game under Proton waiting in its lobby (Fortnite, through Epic's launcher), Steam, a web browser and
> an Electron app, all drawing on the Radeon. From about three minutes before, the game's frames stalled for one to
> five seconds at a time (its own log: ten hitches over 1 s, the longest 4.7 s). VRAM use was not being logged, so I
> cannot say how full it was.
>
> **What happened** (kernel log and journal, 2026-12-14, times in seconds):
>
> ```
> 19:17:48 kernel: amdgpu 0000:03:00.0: Using 41-bit DMA addresses
> 19:17:48 kernel: amdgpu 0000:03:00.0: <bo> pin failed
> 19:17:48 kwin_wayland: Atomic commit failed: Cannot allocate memory                     <- KWin survived
> 19:17:48 kernel: [drm:amdgpu_dm_plane_helper_prepare_fb [amdgpu]] *ERROR* Failed to pin framebuffer: -ENOMEM
>          (the same pin failure and failed commit at 19:17:49 and 19:17:59)
> 19:17:59 kernel: amdgpu 0000:03:00.0: [drm] *ERROR* Not enough memory for command submission!   (five times; once more at 19:18:00)
> 19:17:59 the browser's GPU process ends with SIGTRAP and is restarted by the browser
> 19:18:00 Xwayland: amdgpu: The CS has been rejected, see dmesg for more information (-12).
> 19:18:00 Xwayland ends with SIGABRT; the game's log stops at 19:18:00.470; Steam exits with status 1
> ```
>
> (Xwayland's stderr is logged under `kwin_wayland_wrapper`, which starts it.)
>
> **Backtrace** (`coredumpctl info`), the submission thread and the main thread:
>
> ```
> Thread 4419:
> #0  abort (libc.so.6)
> #1  amdgpu_ctx_set_sw_reset_status(radeon_winsys_ctx*, pipe_reset_status, char const*, ...) (libgallium-26.3.1.so + 0x1e4cd70)
> #2  void amdgpu_cs_submit_ib<(queue_type)0>(void*, void*, int) (libgallium-26.3.1.so + 0x1e51dff)
> #3  util_queue_thread_func (libgallium-26.3.1.so)
>
> Thread 4408 (main):
> #3  si_flush_from_st (libgallium-26.3.1.so)
> #5  st_flush
> #7  dri_create_fence_fd
> #10 eglCreateSyncKHR (libEGL_mesa.so.0)
> #11 xwl_glamor_get_fence (Xwayland)
> #12 present_execute_copy
> #14 xwl_present_pixmap
> #16 proc_present_pixmap_synced
> #17 Dispatch
> ```
>
> So Xwayland was presenting an X client's frame (a Present copy) when its submission was rejected. As far as I can
> read, Xwayland's EGL context (`hw/xwayland/xwayland-glamor-gbm.c`) is not created robust, so the `abort()` in
> `amdgpu_ctx_set_sw_reset_status` applies. KWin went on running after its failed atomic commits, and the game was
> started again 11 s later, and from about 19:19 it ran for half an hour without an error.
>
> This supports request 1 in the description. Note also that making the client robust is not enough on its own: once
> `sw_status` is set, `amdgpu_cs_submit_ib` fails every later submission of the context with `-ECANCELED`, so a robust
> Xwayland would stop drawing after one transient `-ENOMEM` unless it recreated its context. Treating `-ENOMEM` (possibly TTM's
> `-ENOSPC`, which TTM turns into `-ENOMEM`) as "the context is intact" would have avoided this abort; whether later
> submissions would then have succeeded while VRAM stayed full, I cannot tell (not tested).
>
> What I have not established: how full VRAM was, which program filled it, and which step in
> `amdgpu_cs_parser_bos()` returned `-ENOMEM`. More log lines are available on request. Our notes:
> https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/physical/ki-82-screen-failure-2026-12-14.md

**Before filing:** the record link above points at `main`. Until the record reaches `main`, use the `dev` branch's
address instead. Check that #16098 has not been fixed or closed since 2026-12-15; if a fix has landed, the comment
should say whether the fixed Mesa version has reached Bazzite yet.

## B. Comment for xserver #1612

> A trigger for this that is not a GPU reset: under VRAM pressure the kernel rejects one of Xwayland's command
> submissions with `-ENOMEM` ("Not enough memory for command submission!"), and radeonsi aborts the process because
> glamor's context is not robust. Seen with Xwayland 26.0.99.903, Mesa 26.3.1 and KWin 6.8.3 on an RX 9070 XT: KWin
> survived its own failed atomic commits, Xwayland was aborted, and Steam and a game under Proton ended with it.
> Details and the backtrace: mesa/mesa#16098 (our comment there). The kernel had not lost the context, so the fix asked
> for in that issue (not treating `-ENOMEM` as a context reset) would avoid this abort without any change in Xwayland
> (from reading Mesa's source, not tested).

## What the drafts claim, and how well

| Claim | Level | Where |
|---|---|---|
| The log lines, times and the backtrace | PHYSICAL (the development PC's journal and core dump, read on 2026-12-15) | [KI-82 record](../../evidence/physical/ki-82-screen-failure-2026-12-14.md), E-123, E-125 |
| Mesa aborts a non-robust context on a rejected submission, and cancels every later submission of a context whose status is set | THEORETICAL (Mesa 26.3.1's source, upstream tag; Terra's patches not read) | E-125, E-126 |
| Xwayland's EGL context is not robust | THEORETICAL (Xwayland's source at the tag `xwayland-26.0.99.903` and master; Terra's patches not read) | E-125 |
| Not treating `-ENOMEM` as a reset would have avoided the abort; whether drawing would then have gone on is not known | THEORETICAL (follows from the two rows above; not tested) | this draft |
