# When a game fills the graphics card's memory: who is pushed out, and why the picture is refused (KI-82, KI-245)

2026-12-22, E-440 to E-448, decisions [D-205](../../../docs/decisions.md#d-205), [D-206](../../../docs/decisions.md#d-206) and [D-207](../../../docs/decisions.md#d-207). **On the development PC's Radeon the picture stuttered in 5 of 5 turns with today's setting and in 0 of 5 with a share of the card for the desktop (section 5). TGOS sets that share from the next version on (section 6).** How a full card can hold the
picture and end Xwayland is in section 8 (E-447, E-448); that part was read and tried without a card. One step of it, the refused tearing flip, was seen once on the PC's card (E-446, [record](tearing/pc-run-2026-12-22/README.md)). The two failures on the development PC are in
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

**What this section left open** was why KWin's commits first failed with "Invalid argument", and what stopped the picture in the second case. Section 8 has what was found since, and what is still not known.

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

2026-12-22, 06:41 to 06:48 UTC. Radeon RX 9070 XT (16 GB), 4K picture, TGOS 0.1.8 (`7.3.6-ogc4.1.fc45`), idle desktop, no game. It was allowed beforehand. One short trial, then five turns each, order ABBAABBAAB, 25 s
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

**Not shown:** a real game; a picture that stands still for many seconds, and the end of Xwayland (neither happened in any turn); a card with 4 or 8 GB, where the desktop's part is larger; two cards; Intel's and NVIDIA's cards; a turn longer than 25 s. The turns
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


A reviewer that had not written it read the code and the sources and tried the tool with stand-ins. It found one blocker (a closed terminal sends its signal twice, and the second one cut the step that puts the
setting back), ten faults and seven smaller points. Three of the faults were wrong statements here: the change in 7.3 was missing, RADV's memory was said to be named in every submission, and GNOME's reports were taken as proof
that the booster is not the only cause. 28 of its 33 planted faults were not noticed by the first tests. A second reviewer looked at the corrected tool before it ran on the PC, and found two more blockers (the guard died with
the shell that had started the test, and behind a locked or sleeping screen the test would have filled the card and called it a standstill), four faults and six smaller points. All blockers and faults are corrected.

A third reviewer looked at the service of section 6 and recomputed section 5's table from the raw files with its own code; the values agree. It found one blocker (the documented way to switch it off did not), five faults (among them: it would have taken back
a value that a later version of the boost had set, a logout while it waited counted as a failure, and the tests missed 18 of 38 planted faults) and five smaller points. All are corrected, and the faults were planted again.

A fourth reviewer tried only the corrections, on the image's systemd: it found no way to leave a wrong value behind in a login, logout, restart or stop of the user's systemd, and five sentences here and in the decision that said more than their evidence. They are corrected.
It also showed that a stray SIGTERM while the service waits ends it as a success without the protection; the unit's comment says so.

## 8. What held the picture, and what ended Xwayland (E-447, E-448)

Found on 2026-12-22, after the sections above: the sources were read again (Linux 7.3.6-ogc4 and mainline of 2026-12-21, KWin 6.8.4, Mesa 26.3.1), both cases were read again, and a refused submission was tried in the user-mode kernel.
**It is an explanation that fits, not a proof.** The parts have different levels, and nobody has seen the whole chain on a card. The test with tearing (E-446, [its tools](tearing/README.md)) ran on the development PC on 2026-12-22:
[record](tearing/pc-run-2026-12-22/README.md). With the desktop unprotected amdgpu refused three tearing requests of KWin in one of six tearing turns, and in all three checks the new picture lay in the PC's memory. With the whole card as the desktop's share no buffer left the card
in 7 of 7 turns with a trace; without it picture-sized buffers left it in 8 of 8.

**The raw traces of that test were read on the PC** ([readings](tearing/pc-run-2026-12-22/raw-trace-readings.md), PHYSICAL; one reading, the traces are not published). Of the tearing checks 3 had the picture off the card, and all 3 were refused; 14172 had it on the card, and none was. The 3 are one
event. In another turn a pin brought a picture back from the PC's memory although no flip had been refused. That looked like a case against step 2 and is none: the picture was pushed out 29 ms after the check
([more](tearing/pc-run-2026-12-22/README.md#4-the-open-observation-cleared-up-in-the-raw-trace)). The refused commit's picture was pushed out by another program in `app.slice`, which brought a buffer back onto the card that the balloon had filled.

| | What happens on a full card | Level | Home |
|---|---|---|---|
| 1 | A favoured game pushes the desktop's pictures into the PC's memory | PHYSICAL with a test program (E-444) | sections 2 and 5 |
| 2 | With tearing on, amdgpu refuses a picture that lies there: "Invalid argument" | PHYSICAL, seen once (E-446: 3 checks in 1 of 6 tearing turns); the reason inside the driver THEORETICAL | [draft for amdgpu](../../../docs/upstream/amdgpu-async-flip-full-card.md) |
| 3 | KWin drops that frame and does not send it again | THEORETICAL; what was shown around the one refusal fits (E-446, PHYSICAL) | below |
| 4 | Without tearing amdgpu tries to bring the picture back, and fails if the game holds its lock: "Cannot allocate memory" | UNIT for the reason; the failed pins PHYSICAL | section 3, [kernel-run, section 2](kernel-run/README.md#2-can-kwins-picture-come-back-while-the-game-is-busy) |
| 5 | A program's own work is refused for a lock, not for missing memory. Mesa then ends Xwayland | UNIT for the refusal; which buffer it is: THEORETICAL | [kernel-run, section 4](kernel-run/README.md#4-can-a-programs-own-submission-bring-its-buffers-back-while-the-game-is-busy) |
| 6 | With a share for `session.slice` the desktop's memory stays on the card, so 2, 4 and 5 have no occasion there | PHYSICAL without tearing (E-444) and with it (E-446); UNIT for 5 | sections 5 and 6, [E-446](tearing/pc-run-2026-12-22/README.md) |

### The picture (steps 2 to 4)

- **The refusal.** For a tearing flip amdgpu compares where the old and the new picture lie at that moment, and refuses the flip if the places differ. It does so before the step that would bring the new picture back to the card. The kernel
  writes only a debug line, which fits the second case: no kernel line goes with its "Invalid argument". The places in the source, the kernels that have the check and a patch (UNIT, never run on a card) are in the draft.
- **KWin does not notice in advance.** For a picture that KWin draws itself, it asks the kernel for a test before it draws, with the picture that it drew last (`renderTestBuffer()`, `drm_egl_layer_surface.cpp:306-319`). The real commit carries the new picture. If that one fails and no other commit waits,
  KWin writes "Atomic commit failed" and drops it (`drm_commit_thread.cpp:184-202`). If others wait, it merges them and tries again without a line. So the lines in its log are the least number of failures.
  If KWin shows the game's own buffer directly, the test and the real commit carry the same one, and such a failure needs a push-out between the two. Which way it was in the second case is not known.
- **One refusal does not stop the screen for good.** The next test uses the refused picture (again if KWin draws it itself). If that still lies in the PC's memory, the test fails too, and KWin goes over to a normal flip for that frame without a message (`drm_output.cpp:314-326`). The normal flip pins the
  picture, which is step 4. If the pin works, that frame is shown. So the screen can stand still for long only if the normal flips fail as well, or if few frames come at all. How much each of them did in the second case is not known.
  Seen once (E-446, PHYSICAL): after the refused commit two tests were refused without a line, then came two pictures with vsync, and 93 ms after the refusal KWin was tearing again. The refused commit fell into a gap of 58 ms between two shown pictures; the gap directly before it, which ended 11 ms before the refusal, was 112.5 ms (50 ms asked, cause not known).
  By the reading of the raw trace on the PC ([readings](tearing/pc-run-2026-12-22/raw-trace-readings.md)) KWin's next call after each refused test was a test of the same picture without tearing, which passed. Its next two commits were normal flips, and their pins brought the two buffers back. 6198 of 7251 tearing tests named the picture of the last commit.
  No pin failed and no commit failed with "Cannot allocate memory" in that test. Five commits failed with EBUSY before the card was filled; which kind of flip they were is not published.
- **Drawing does not always bring a picture back.** amdgpu moves a program's buffers back to a full card only while a budget lasts, 8 MB/s for the whole card and all programs (`amdgpu_cs.c:711-790`, `:846-864`). The game's own moves use it up.
  After that a picture in the PC's memory stays there, and KWin draws into it there.
- **A failed pin harms others.** Before it gives up it has already pushed out each buffer that it could lock and was allowed to take, of any program, and does not put them back (THEORETICAL).
- **When it needs tearing.** KWin tears only for an active fullscreen window that asks for it (`compositor.cpp:903`). In the second case the game had asked for it. That, and what the logs say about those 25 seconds, is in the
  [readings of 2026-12-22](../../physical/ki-82-readings-2026-12-22.md). They show failed commits over 25.2 s. They do not measure the screen.

### Xwayland (step 5)

- When the search for room meets a lock that an older submission holds, TTM reports that as missing room and does not try the PC's memory. The program's submission is refused, although there is room. This was shown with the kernel's own code by two separately written stand-ins.
- Xwayland does not survive one refusal, because Mesa ends a program without a robust context ([E-330](../../../docs/upstream/mesa-enomem-retry.md)). In the first case Steam ended with it.
- **An ordinary buffer that lies in the PC's memory is not refused.** The best candidate is Mesa's ring for vertex attributes: it may lie on the card only, every drawing submission names it, and it has no place at all once it was pushed out.
- **An observation that fits (PHYSICAL, [readings](../../physical/ki-82-readings-2026-12-22.md)):** hours after the test of section 5, Xwayland, KWin, Steam and three other programs held buffers of 11,010,048 bytes without any place. That is
  exactly the size that Mesa 26.3.1 computes for this ring on a card of this generation with four shader engines (`ac_gpu_info.c:1746-1777`: 5632 + 4096 + 1024 KiB). RADV's ring has the same size, so the size does not tell the two drivers apart.
  So these buffers are probably that ring, pushed out by the test (an inference). It does not show that one of them was refused.

### What the share does not cover

The share of D-206 is for `session.slice`. A program in `app.slice` that does not have the focus has no `dmem.low` of its own, and against a game in the same slice only its own value counts (`ttm_bo_evict_cb()` in `ttm_bo.c`, `page_counter_calculate_protection()`;
THEORETICAL). So the game can still push out a browser or a chat program, and step 5 can then hit that program. This is how Bazzite's boost is meant: the game comes first. It fits that a browser's graphics process ended in the first case, and that an
Electron program's graphics process crashed six times in section 5; the cause of neither was logged.

**A buffer that two programs share can change sides.** The kernel charges the group of the task that brings a buffer onto the card, not the group of its maker (`ttm_resource_try_charge()`, `kernel/cgroup/dmem.c`; THEORETICAL). Seen once (E-446, PHYSICAL): three
buffers of 64,880,640 bytes that KWin also has open counted for `session.slice`, and for `app.slice` after they had come back onto the card. So the protection of a shared window buffer can change.

### What is still not known

- Whether every tearing flip to a picture off the card is refused. In E-446 three of three were, all of one event ([readings](tearing/pc-run-2026-12-22/raw-trace-readings.md), read on the PC). And which condition in the driver refused the three.
- Whether refusals repeat while a game keeps asking for memory. In E-446 there was one refused commit, and the test does not reach it at will.
- Whether the installed service keeps the pictures on the card with tearing on. In E-446 the test wrote the share by hand, each hold was about 4 s, one 1 s, and the desktop asked for no new memory.
- Which buffer was refused in the first case, and in section 5. Nothing logged it.
- Where KWin's pictures lay in the two cases. Nothing logged that either.
- The first case ran on kernel 7.3.5, and its source was not read for this. Its log has failed pins and refused submissions and no "Invalid argument", so steps 4 and 5 can fit it, and nothing in it points at step 2.
- How a real game behaves with the share. E-444 and E-446 used test programs.
