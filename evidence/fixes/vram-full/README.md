# When a game fills the graphics card's memory: who is pushed out, and why the picture is refused (KI-82, KI-245)

2026-12-22, E-440 to E-444, decision [D-205](../../../docs/decisions.md#d-205). **The run on a real card is still to come (section 4).** The two failures on the development PC are in
[the first](../../physical/ki-82-screen-failure-2026-12-14.md) and [the second case](../../physical/ki-82-second-case-2026-12-21.md).

## 1. What the PC's settings say (E-440, PHYSICAL)

[pc-reading-2026-12-22.txt](pc-reading-2026-12-22.txt), read on an idle desktop. Bazzite's base brings two programs that give the program with the focus a right to the
card's memory: `dmemcg-booster` and `plasma-foreground-booster-dmemcg`. The kernel knows this right as `dmem.low`.

- `app.slice` (games and programs) and the program with the focus: the whole card.
- `session.slice` with **KWin and Xwayland, which draw the picture: 0**. KWin's group used 408 MB (389 MiB), at most 743 MB since the start.

`dmemcg-booster` 0.1.3 does this on purpose ("At the user level, the only cgroups that should receive protection are app.slice ... and the user@<id>.service unit", `src/main.rs`).

## 2. Since Linux 7.3 a favoured game pushes the desktop's pictures out (E-441, read in the source; E-443, UNIT)

**Tried with the kernels themselves, without a card** ([kernel-run/](kernel-run/README.md)): with today's settings a game that wants more than the card has pushes out all of KWin's pictures on 7.3.6 and none on 7.2.9.
With a share for `session.slice` they all stay on 7.3.6 too.

Up to Linux 7.2 a game's new buffer did not push anything out when the card was full. RADV, Mesa's Vulkan driver, allows most of its memory both places (`radv_amdgpu_bo.c`: "it makes the
buffers spillable"), so the buffer went into the PC's own memory instead. Two changes that came with 7.3 end that for a protected program:
[`bbc744c062f8`](https://github.com/torvalds/linux/commit/bbc744c062f84834fc3c69aa011477c806460d20) ("drm/ttm: Be more aggressive when allocating below protection limit") and
[`3d33e9c726d6`](https://github.com/torvalds/linux/commit/3d33e9c726d677be4087dcb33c1710176e85d9c1). A program that uses less than its `dmem.low` now first pushes out memory that has no protection. That is meant for
memory of programs in the background. With section 1's settings it includes KWin's and Xwayland's.

- In the source: `ttm_bo_alloc_at_place()` asks `dmem_cgroup_below_low()`. It does so in v7.3 and 7.3.6-ogc4, and not in v7.0, v7.1, v7.2 and 7.2.9-ogc7.
- It fits the reports: both failures on the development PC were on 7.3.x, and [Bazzite 6388](https://github.com/ublue-os/bazzite/issues/6388) says that 7.2.9 is good and 7.3.4 bad.
- It is not the whole story: [drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239) names 7.1.3 as affected too. Section 3 was there before.

[protection.py](protection.py) holds the kernel's arithmetic for protected memory (7.3.6-ogc4, copied by hand) and applies it to the PC's numbers, with a made-up game that fills the card
to 98 % ([output](protection.txt)). "First round" means memory that the kernel finds unprotected against the one who asks; "last round" is protected memory, which it takes only if it must:

| `session.slice` | KWin's pictures against the game | The game's memory against KWin |
|---|---|---|
| 0, as today | first round | last round |
| the whole card, or 1 GiB | last round | last round |

For a game's buffer that may lie in the PC's memory there is no last round: it goes there first, as before 7.3. So a share for `session.slice` should keep the pictures on the card, and the game should pay
for it with some of its memory off the card.

## 3. Why the picture then does not come back (E-441, read in Linux 7.3.6-ogc4 and mainline of 2026-12-21; E-443, UNIT)

**Tried in the same way:** while a game submits without a pause, today's way to pin a picture fails 20 of 20 times with `-ENOMEM`. With a ticket that is kept while the kernel tries again it works 20 of 20 times
([kernel-run/](kernel-run/README.md#2-can-kwins-picture-come-back-while-the-game-is-busy)). That is an idea with a known flaw, not a patch.

- **The kernel does not wait.** `amdgpu_dm_plane_helper_prepare_fb()` reserves the picture without a "ticket". TTM, the kernel's manager of graphics memory, then only *tries*
  the locks of other buffers and skips each one that is held (`ttm_bo_evict_alloc()`: `if (lret || !ticket) goto out;`). If it finds nothing, the pin fails with `-ENOMEM`.
- **A game's own memory has one lock, and a submission holds it.** RADV asks for "local" buffers (`radv_device_memory.c`: `RADEON_FLAG_PREFER_LOCAL_BO`, which becomes `AMDGPU_GEM_CREATE_VM_ALWAYS_VALID`). These share
  the lock of the game's page table, and `amdgpu_cs_ioctl()` holds it (`amdgpu_vm_lock_pd()`) until the submission is taken in. That includes a wait for the card: `amdgpu_ctx_wait_prev_fence()` waits
  for the submission 32 places back.
- **5.3 to 5.18 had the ticket, for this reason.** It came with "add ticket for display bo, so that it can preempt busy bo"
  ([2019](https://mail-archive.com/amd-gfx@lists.freedesktop.org/msg33242.html)) and went with `f06e2167055f`, "remove pointless ttm_eu usage from DM"
  ([5.19, 2022](https://lists.freedesktop.org/archives/amd-gfx/2022-April/077939.html)). The function was read at the tags 5.0, 5.2 to 5.4, 5.10, 5.12 to 5.19, 6.0, 6.1, 6.6, 6.12,
  6.16 to 6.19 and 7.0.
- **The picture needs one large free piece.** It is pinned with `TTM_PL_FLAG_CONTIGUOUS`. On the RX 9000 series a compressed picture (DCC) is asked for as one block of the next power of two
  above its size (`amdgpu_vram_mgr_new()`): 64 MiB for a 4K picture of 32 MiB. Whether KWin's pictures were compressed on the PC is not known.

**Somebody else's measurement fits this section.** In [ROCm/TheRock 9289](https://github.com/ROCm/TheRock/issues/9289) (RX 9070 XT, GNOME, another kernel) the search for memory to push out found nothing at
each of 9 failed pins, and filling the memory alone did not cause the fault: the card had to be busy. That fits "the lock is held". It does not prove it. The fault is also reported on GNOME
([Bazzite 6487](https://github.com/ublue-os/bazzite/issues/6487)); whether `dmemcg-booster` ran there is not known, so that report does not tell the two sections apart.

**What is not known:** which of the two made the picture stand still for 26 seconds; whether KWin's pictures had been pushed out (nothing logged it); why KWin's commits first failed with
"Invalid argument".

## 4. The test for a real card (E-442)

[`bench/vramfull.py`](../../../bench/vramfull.py) fills the card with a Vulkan program that is favoured as a game with the focus is, and asks the compositor when it showed each picture of a small
window. It compares `session.slice` with `dmem.low` 0 and with the whole card, five turns each, about six minutes. It counts the failed pins and records what KWin's group keeps. The program is up to 48 submissions
ahead of the card, so the wait of section 3 should happen; whether a given game is that far ahead is not known. If no picture is refused in any turn, the report says that the run decides nothing.

- **UNIT:** `bench/tests/test_vramfull.py`, with stand-ins. The setting goes back after Ctrl+C, a closed terminal and a hard kill, tried with real processes on a stand-in file. [mutate.py](mutate.py) plants
  58 faults one by one, and the tests notice all of them ([output](mutate.txt)). The run showed one unsteady test (it
  failed twice in 45 runs without any fault, because the stand-in took the window's end for a picture); it is corrected, passed 75 times, and the faults near it were planted again.
- **In a cloud container, software-rendered:** [container-run/](container-run/) is a whole run with Weston, a software Vulkan driver and made-up `/sys` files. Weston was stopped for 1.2 s in each turn A; the test
  measured 1.229 and 1.218 s there and at most 0.034 s in turns B. That shows that the clock and the report work, and nothing about a card.
- **On a card, and with KWin: [UNTESTED].** It can end Xwayland, and Steam with it. The owner allowed one run on the development PC on 2026-12-22.

## 5. The independent review

An agent that had not written it read the code and the sources and tried the tool with stand-ins. It found one blocker (a closed terminal sends its signal twice, and the second one cut the step that puts the
setting back), ten faults and seven smaller points. Three of the faults were wrong statements here: the change in 7.3 was missing, RADV's memory was said to be named in every submission, and GNOME's reports were taken as proof
that the booster is not the only cause. 28 of its 33 planted faults were not noticed by the first tests. A second agent looked at the corrected tool before it ran on the PC, and found two more blockers (the guard died with
the shell that had started the test, and behind a locked or sleeping screen the test would have filled the card and called it a standstill), four faults and six smaller points. All blockers and faults are corrected.
