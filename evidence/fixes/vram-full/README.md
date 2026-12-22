# When a game fills the graphics card's memory: who is pushed out, and why the picture is refused (KI-82, KI-245)

2026-12-22, E-440 to E-445, decisions [D-205](../../../docs/decisions.md#d-205) and [D-206](../../../docs/decisions.md#d-206). **On the development PC's Radeon the picture stuttered in 5 of 5 turns with today's setting and in 0 of 5 with a share of the card for the desktop (section 5). TGOS sets that share from the next version on (section 6).** The two failures on the development PC are in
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

**What is not known:** which of the two made the picture stand still for 26 seconds in the second case; whether KWin's pictures had been pushed out (nothing logged it); why KWin's commits first failed with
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
- **On a card, and with KWin:** section 5.

## 5. The run on the development PC (E-444, PHYSICAL)

2026-12-22, 06:41 to 06:48 UTC. Radeon RX 9070 XT (16 GB), 4K picture, TGOS 0.1.8 (`7.3.6-ogc4.1.fc45`), idle desktop, no game. The owner had allowed it. One short trial, then five turns each, order ABBAABBAAB, 25 s
per turn, the filling program 512 MiB larger than the card. Raw files, reports and all messages: [pc-run-2026-12-22/](pc-run-2026-12-22/).

| Per turn | A: `session.slice` 0, as today | B: the whole card |
|---|---|---|
| pictures that the kernel refused ("Failed to pin framebuffer: -ENOMEM") | 225, 280, 202, 153, 164 | **0, 0, 0, 0, 0** |
| the picture's longest standstill, seconds | 1.013, 0.521, 0.779, 0.817, 0.6 | **0.017, 0.017, 0.017, 0.013, 0.013** |
| all its standstills together, seconds of 25 | 12.5, 12.8, 10.2, 7.1, 8.4 | **0, 0, 0, 0, 0** |
| pictures per second of the small window | 93, 90, 107, 136, 130 | 240, 239, 239, 240, 240 |
| refused submissions ("Not enough memory for command submission") | 12, 5, 34, 14, 9 | 0, 0, 0, 0, 0 |
| KWin's graphics resets (from its journal) | 1, 1, 4, 2, 0 | 0, 0, 0, 0, 0 |
| KWin's memory on the card, least, MiB | 31 in all five | 232, 356, 232, 356, 232 |
| the filling program's frames per second while the card is full | 120, 130, 128, 129, 129 | 119, 113, 118, 113, 116 |

- **The cause of section 2 is confirmed on a card, for this load:** without the share KWin loses everything but the picture on the screen, and every refusal of the kernel fell into a turn without it. The groups do not overlap in any row
  of the table except KWin's resets, where one turn A had none (p = 0.008 for each other row, the smallest value that five against five can give).
- **The cost:** the filling program ran 8.8 % slower with the share, and its slowest hundredth of frames took 31 ms instead of 24. Part of that may not be the protection's: in turns A the desktop showed on
  average less than half of its pictures (39 to 57 %) and left that work to the filling program. Nothing here separates the two.
- **Section 3's cause is still there.** With the share it had no occasion: nothing was pushed out, so nothing had to come back.

**Not shown:** a real game; the freeze of 26 s and the end of Xwayland (neither happened in any turn); a card with 4 or 8 GB, where the desktop's part is larger; two cards; Intel's and NVIDIA's cards; a turn longer than 25 s. The turns
are not independent of each other: KWin held 652 MiB before the first turn, and between 170 and 356 MiB before the others.

**Seen by the way:**

- **KWin seems to keep graphics memory for good after its graphics resets, on average about 110 MiB per reset (KI-246).** All graphics memory in use, without the filling program's part on the card, grew from 2.1 to 3.2 GiB over 10 resets, in turns A only (r² 0.98
  for a straight line, about 112 MiB per reset; after one of the resets nothing stayed). It was still there five minutes later ([readings](pc-run-2026-12-22/after-the-run.txt)). KWin's own numbers can be read only as root, so this points at KWin and does not prove it.
- An Electron program's graphics process crashed six times (SIGTRAP), in turns A only, and was started again by its program.
- The kernel's memory numbers per program (`fdinfo`) were wrong afterwards: 3245 MiB for one program while the whole card had 739 MiB in use
  ([readings](pc-run-2026-12-22/after-the-run.txt)). Its own warning "VM memory stats ... is non-zero when fini" came 14 times, in both kinds of turns.

## 6. The change in TGOS (E-445, [D-206](../../../docs/decisions.md#d-206))

A small user service, `tgos-desktop-vram.service`, writes the whole card into `session.slice/dmem.low` at each login, as in turns B, and 0 at the logout. It waits for Bazzite's boost first, and leaves a value alone that somebody else has set.

- **UNIT:** `tests/test_desktop_vram.py`; [service/mutate.py](service/mutate.py) plants 45 faults, and the tests notice all of them ([output](service/mutate.txt)).
- **UNIT, on the image's own systemd:** [service/run.sh](service/run.sh) starts it in a container with a real user manager and Plasma's real targets, and made-up `dmem` files ([output](service/run.txt)): login, logout, a second login while
  the user's systemd lives on, a boost that comes late or never, a value that somebody else has set, a file that cannot be written, no ordering cycle. The login does not wait for it.
- **PHYSICAL, in part:** an earlier version of the program (commit `22d08d0c`) ran on the development PC with `systemd-run`: `dmem.low` 0, then the whole card (17,095,983,104 bytes) after 24 ms, then 0 again after the stop
  ([readings](pc-run-2026-12-22/after-the-run.txt)).
- **[UNTESTED]:** the installed unit at a real login, and a full card with the service itself on. The test tool wrote the same value to the same file in turns B.

A trap: `systemctl --user mask --now` hides the unit's stop command before it stops the unit, so the value stays until the user's systemd ends. The way to switch it off is `stop`, then `mask`.

## 7. The independent reviews


An agent that had not written it read the code and the sources and tried the tool with stand-ins. It found one blocker (a closed terminal sends its signal twice, and the second one cut the step that puts the
setting back), ten faults and seven smaller points. Three of the faults were wrong statements here: the change in 7.3 was missing, RADV's memory was said to be named in every submission, and GNOME's reports were taken as proof
that the booster is not the only cause. 28 of its 33 planted faults were not noticed by the first tests. A second agent looked at the corrected tool before it ran on the PC, and found two more blockers (the guard died with
the shell that had started the test, and behind a locked or sleeping screen the test would have filled the card and called it a standstill), four faults and six smaller points. All blockers and faults are corrected.

A third agent looked at the service of section 6 and recomputed section 5's table from the raw files with its own code; the values agree. It found one blocker (the documented way to switch it off did not), five faults (among them: it would have taken back
a value that a later version of the boost had set, a logout while it waited counted as a failure, and the tests missed 18 of 38 planted faults) and five smaller points. All are corrected, and the faults were planted again.

A fourth agent tried only the corrections, on the image's systemd: it found no way to leave a wrong value behind in a login, logout, restart or stop of the user's systemd, and five sentences here and in the decision that said more than their evidence. They are corrected.
It also showed that a stray SIGTERM while the service waits ends it as a success without the protection; the unit's comment says so.
