# KI-82: the screen failure during Fortnite on 2026-12-14, read from the logs (E-123)

**Level: PHYSICAL for what the logs say; the cause is an inference.** Read on 2026-12-15 from the development PC's journal
and from Fortnite's own log, without root, after the event. TGOS 0.1.7 in Protected Gaming Mode, kernel
`7.3.5-ogc3.1.fc45`, Radeon RX 9070 XT. Names of programs that the owner uses are given by kind; player names, ids and
addresses are left out. The game sessions are in [fortnite-2026-12-13-and-14.md](fortnite-2026-12-13-and-14.md).

## Timeline (CST)

| Time | What | Source |
|---|---|---|
| 18:45, 18:59 | A web browser and a chat app built on Chromium (Electron) are open, both drawing with the Radeon; Steam and Epic's launcher run too | journal (user units) |
| 19:02:52 | Fortnite starts in the lobby; Easy Anti-Cheat's service starts at 19:02:55 | journal, game log |
| 19:10:30, 19:16:04 | The browser opens again (two more instances) | journal |
| 19:14 to 19:17 | The game's frames stall: 10 hitches of more than one second (the first at 19:14), none before 19:14 | game log (`HITCHHUNTER`) |
| 19:17:48 | `amdgpu 0000:03:00.0: Using 41-bit DMA addresses`: the card's 32-bit DMA address range behind the IOMMU is used up for the first time in this start (10 h 43 min). In the same second KWin's screen update fails: `pin failed`, `Failed to pin framebuffer: -ENOMEM`, `Atomic commit failed: Cannot allocate memory` (twice more by 19:17:59) | kernel log, journal |
| 19:17:59 | `Not enough memory for command submission!` five times (once more at 19:18:00); the browser's GPU process crashes (SIGTRAP) and is restarted | kernel log, coredumpctl |
| 19:18:00 | Xwayland aborts (SIGABRT). Its clients end with it: Fortnite (its log stops at 19:18:00.470), Steam (exit code 1) | coredumpctl, journal, game log |
| 19:18:02 | EAC's service stops: "monitored game(s) exited" | journal |
| 19:18:56 to 19:51:59 | Fortnite runs again, six matches, with no memory error | journal, game log |

## What the limits were

Read on 2026-12-15 from sysfs: the card's memory `mem_info_vram_total` 17,095,983,104 bytes (15.9 GiB), its share of
system memory `mem_info_gtt_total` 16,535,863,296 bytes (15.4 GiB), and TTM's limit for all graphics memory taken from
system memory, `ttm.pages_limit` 4,037,076 pages (15.4 GiB, half of the PC's 31 GiB).

## The reading

- A picture for the screen must sit in the card's own memory: amdgpu could not move it there (`-ENOMEM` on the pin), so
  the card's memory was full and could not be cleared in time. The first use of 41-bit DMA addresses in the same second
  fits a large move of graphics memory into system memory at that moment. That the card's memory was full is an
  inference: the kernel does not log how much was used, and nobody measured it.
- What filled it is not known. The game was in the lobby, not in a match; three browser instances, a Chromium-based chat
  app, Steam and Epic's launcher were open. Later the same evening six matches ran with the browser still open and no
  error. On 2026-12-13 the card also moved to 41-bit addresses (21:15, while a local AI model loaded) without any error.
- What turned a memory shortage into lost programs is Xwayland: it aborted when the kernel rejected one of its command
  submissions (the reason is in the next sections, E-125), and every program that draws through it (Fortnite under
  Proton, Steam) ended with it. KWin itself survived.
- Nothing points at TGOS's protected parameters: no IOMMU fault, no SELinux denial, no IPE or lockdown message in the
  sessions. The IOMMU's 32-bit range running out is a normal step (the kernel then uses the card's full 41-bit range),
  seen also on 2026-12-13 without a failure.

## What would show more

`cat /sys/class/drm/card*/device/mem_info_vram_used` (and `..._gtt_used`) every few seconds while gaming with the same
programs open, or MangoHud's VRAM line, would show whether the card's memory fills up, and which program's start makes
it jump. Not done: it needs a person at the PC.

## Why Xwayland aborted (added later on 2026-12-15, E-125)

**Level: PHYSICAL for the core dump and the journal; the reason in the source code is THEORETICAL** (read, not tested).

Xwayland's core dump (`coredumpctl info`) shows the abort in Mesa's radeonsi driver, not in Xwayland's own code:

```
#0 abort (libc.so.6)
#1 amdgpu_ctx_set_sw_reset_status (libgallium-26.3.1.so)
#2 amdgpu_cs_submit_ib (libgallium-26.3.1.so)
```

In the same second, 19:18:00, the journal has Mesa's message from Xwayland (logged under `kwin_wayland_wrapper`, which
starts Xwayland): `amdgpu: The CS has been rejected, see dmesg for more information (-12).` The kernel had logged
`Not enough memory for command submission!` at 19:17:59.

In Mesa 26.3.1, `src/gallium/winsys/amdgpu/drm/amdgpu_cs.cpp`, a command submission that the kernel rejects (here with
`-ENOMEM`) marks the context as lost, and a context that was not created as robust
(`PIPE_CONTEXT_LOSE_CONTEXT_ON_RESET`) ends the whole process with `abort()`; Mesa's comment says the only alternative
would look like a hang. Xwayland creates its EGL context in `hw/xwayland/xwayland-glamor-gbm.c`; read at the tag
`xwayland-26.0.99.903` (the version installed here) and on master, it asks for no robustness and no reset notification.
(`glamor/glamor_egl.c` is built for Xorg only, not for Xwayland.) The installed package comes from Terra; its patches,
if any, were not read.

KWin's failures were different: its KMS atomic commits failed because the screen's picture could not be pinned, and KWin
went on running. Its library names `EGL_EXT_create_context_robustness`, so it probably asks for a robust context; that is
an inference from the library's strings, not read in KWin's source. Steam and Fortnite ended because they were
Xwayland's clients.

## What TGOS could change, and why it does not (E-125)

| Idea | Why not now |
|---|---|
| Keep Xwayland alive on a rejected submission | Needs a robust context in Xwayland's glamor and code that recovers from a lost one: an upstream change to Xwayland, not a setting |
| Run Proton games as Wayland clients (`PROTON_ENABLE_WAYLAND=1`), so that an Xwayland abort does not end the game | Steam would still end with Xwayland, and Proton's Wayland driver is not the default of Proton or Bazzite; setting it for every game is not backed by any test here |
| More system memory for the card (`ttm.pages_limit`, `amdgpu.gttsize`) | The first failure was a pin of the screen's picture, and on a card with its own memory that picture must sit in the card's memory: a larger limit for system memory would not help that pin. Whether any other limit was reached is not known, and a kernel parameter for one unexplained event is not evidence-based |
| A warning when the card's memory is nearly full | Nothing showed how full it was; a guessed threshold could warn on every heavy game |

What would justify a change: a second case with the card's memory use logged (`mem_info_vram_used`,
`mem_info_gtt_used`, the PC's free memory) in the minutes before it. Read on 2026-12-15 with the desktop apps open and
no game, the card used 1.1 GB of its memory and 0.2 GB of system memory ([settings](settings-2026-12-15.txt)).
