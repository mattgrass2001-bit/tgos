# The kernel's own rules tried without a card (E-443 and E-448, 2026-12-22)

**Level: UNIT.** The kernel's real memory manager (TTM), control groups (dmem) and locks run here, in a user-mode kernel in a cloud container. The card is TTM's mock manager of its own KUnit tests, 64 MiB
large. No amdgpu, no KWin, no game and no picture is in it. The build of this kernel was allowed on 2026-12-22.

Two kernels of Bazzite's base, built from the [public source](https://github.com/OpenGamingCollective/linux) with the same driver and the same steps: `v7.2.9-ogc7`, the last of the 7.2 series there (
[Bazzite 6388](https://github.com/ublue-os/bazzite/issues/6388) calls 7.2.9 good), and `v7.3.6-ogc4`, the one of TGOS 0.1.8. Sections 1 to 3 are E-443. Section 4 is E-448; it uses 7.3.6 and
mainline of 2026-12-21.

## 1. Who loses its place?

The control groups are those of the development PC. KWin has 12 MiB in three pictures, a program in the background 8 MiB. Then a game asks for 60 MiB in pieces that may lie on the card or in the PC's memory, as RADV asks for
them. That is 16 MiB more than there are. KWin's pictures afterwards **on the card**:

| `dmem.low` | 7.2.9 | 7.3.6 |
|---|---|---|
| as today: `app.slice` and the game the whole card, `session.slice` 0 | 12 of 12 MiB | **0 of 12 MiB** |
| `session.slice` the whole card too | 12 | **12** |
| `app.slice` the whole card, the game itself 0 | 12 | 0 |
| the boost is off, no `dmem.low` anywhere | 12 | 12 |

With 7.2.9 the game's last 16 MiB lie in the PC's memory in every row. With 7.3.6 and today's settings the game has all 60 MiB on the card. With the share for `session.slice` it has 52: the program in the background is pushed out, KWin is not.

## 2. Can KWin's picture come back while the game is busy?

The card is full of the game's memory, KWin's picture is off it. The game submits without a pause, and each submission holds the one lock of its memory for 30 ms. Each way was tried 20 times, and was the same on both kernels:

| How the picture is pinned | Pinned |
|---|---|
| the game does nothing at that moment, as amdgpu does it today | 1 of 1 |
| as amdgpu does it today: no ticket, one try | **0 of 20**, `-ENOMEM` at once |
| no ticket, tried again for 0.5 s | 0 of 20 |
| with a ticket, one try | 0 of 20 (1 of 20 in an earlier run) |
| a new ticket for each try, for 0.5 s | 0 of 20 |
| **one ticket, let go and tried again with the same one** | **20 of 20**, after 80 to 124 ms (2 to 4 tries) |

So it is the age of the ticket that lets the picture in, not the number of tries. The 30 ms are made up: a real submission is mostly much shorter. A real game also leaves gaps, in which today's way works.

**This is not yet a patch.** The last row makes the kernel's lock checks warn (`ww_ctx->contending_lock != ww`, [run-7.3.6-ogc4.txt](run-7.3.6-ogc4.txt)): after a refusal the ticket's owner has to wait for the lock it lost, and TTM does not say which
one that was. Intel's driver has the same problem, and its comment asks for the same cure ("when we can make TTM stop converting -EDEADLK to -ENOMEM", `drivers/gpu/drm/xe/xe_validation.c`). It gets by with one more try, during which
it keeps all other submissions out.

## 3. What a protected desktop can cost a game (by the independent reviewer, 7.3.6 only)

[init-small-card.sh](init-small-card.sh), [output](run-small-card.txt): here the desktop holds the whole small card, and then a game comes.

| | `session.slice` 0 | `session.slice` the whole card |
|---|---|---|
| the game asks for 20 MiB that may lie in both places | 20 on the card, KWin loses 20 | **0 on the card**, all 20 in the PC's memory; KWin loses nothing |
| then four times for 1 MiB that must lie on the card | 4 of 4 | **4 of 4**, KWin gives way |

So the protection refuses a game nothing, but a game may get less of the card, up to what the desktop holds.

## 4. Can a program's own submission bring its buffers back while the game is busy?

**Level: UNIT**, as the rest of this folder: the kernel's real TTM, dmem groups and ww locks, TTM's mock manager as the card. No amdgpu code ran, no display, no game. E-448, `v7.3.6-ogc4`, 2026-12-22.

On the PC the kernel also refused programs' work: "Not enough memory for command submission!". Xwayland's Mesa driver ends the program after that. The question here: is that a lack of memory?

**Answer: in this stand-in, no. It is a lock that somebody holds, not missing memory.** Which buffer was refused on the PC is still not known.

The card is full of the game's memory (64 of 64 MiB), and of the PC's memory at least 255 of 256 MiB are free. The game submits without a pause, and each submission holds its one lock for 30 ms, as in section 2. Another program without any
`dmem.low` then makes one submission with one buffer of 1 MiB, by the steps of `amdgpu_cs_parser_bos()`: one ticket, its page table's lock, the buffer's lock, `ttm_bo_validate()`, and amdgpu's second try with the allowed places.
With the game idle each case below was tried once, and all worked. With the game busy, 20 times each:

| Where the buffer is before | it may lie on the card only | the card preferred, the PC's memory allowed: card first, then both | the same, both at once |
|---|---|---|---|
| on the card | 20 of 20, card | 20 of 20, card | 20 of 20, card |
| in the PC's memory (GTT) | **0 of 20** | 20 of 20, stays in the PC's memory | 20 of 20, stays in the PC's memory |
| in the PC's memory, marked `TTM_PL_FLAG_TEMPORARY` | **0 of 20** | **0 of 20** | **0 of 20** |
| in neither (`TTM_PL_SYSTEM`) | **0 of 20** | **0 of 20** | **0 of 20** |
| no place at all | **0 of 20** | 20 of 20, PC's memory | 20 of 20, PC's memory |

Every refusal was `-ENOMEM`, came within half a millisecond, and left the buffer where it was. "Card first, then both" is what amdgpu does while its budget for moves lasts, "both at once" what it does afterwards, or for a buffer that prefers both.

**It is the ticket's age, not missing memory:**

- In each of the refusals in the table the kernel's lock had answered `-EDEADLK` for the game's lock (the ticket's `contending_lock` says so).
- Directly after each refusal, with the same ticket and before any lock was let go, the same buffer could be placed in the PC's memory: every time.
- With a ticket that is **older** than the game's, all refused cases work, 20 of 20 each, those of the protected program below too. The buffer is on the card after 59 to 81 ms, that is about two of the game's submissions.
- With the game's buffers pinned there is nothing to push out and no lock to run into. Then a buffer in neither place that may lie in both goes to the PC's memory, 20 of 20, with the game busy too. So TTM's way out works when the search finds nothing, and
  fails when the search meets a busy older submission. A card-only buffer is refused there too (0 of 20, no back-off): in that case there really is no room for it.

**A protected program is refused in one case more.** If the program that submits has the `dmem.low` and the game has none, a buffer without any place that may lie in both is refused too (0 of 20; without protection 20 of 20). That is the ring that RADV makes for a game (below).
Since 7.3 TTM searches for a protected program already in its first pass, and the same answer ends that pass before the PC's memory has its turn.

**The lock checks warn** (`DEBUG_LOCKS_WARN_ON(ww_ctx->contending_lock)`, `ww_mutex.h:483`) in all 80 tries in which a second search followed a back-off: two rows of the middle column, and the two refused cases of the protected
program. The rule is that a ticket's owner lets go of everything after `-EDEADLK`. Nobody above TTM learns of it, so the second search goes on with the same ticket. The checks switch themselves off after one warning; the driver switches them on again before each try.

### The independent check

An independent tester, who had not written this, built `7.3.6-ogc4` itself, repeated the 53 cases there were then (the same result in every row), compared the outputs of mainline, A and B without running them again, and wrote a second stand-in without using this one: [ttm_ki82v.c](ttm_ki82v.c), [init-v.sh](init-v.sh),
[output](run-reviewer-7.3.6-ogc4.txt). It could not refute the refusal. The two cases of a protected program with an older ticket were added after its check. It found two faults in this text, a missing pointer to the work that Linux developers have already posted against this, and a sentence about TTM's own tests without evidence, and some smaller points; all are corrected.

In the table above the buffer's place at the start was set by hand. In the second stand-in TTM itself pushes the buffers out, by the rules of `amdgpu_evict_flags()` (UNIT):

| Case | Submissions that work |
|---|---|
| The game fills the card. KWin's submission names a ring as radeonsi makes it (card only, `DISCARDABLE`), which has lost its place, and an ordinary buffer; game idle | 1 of 1 |
| the same, the game busy (30 ms, no gap), with and without a budget for moves | **0 of 20** and **0 of 20**, each time because of the ring |
| the same, KWin names only the ordinary buffer | 20 of 20, it stays in the PC's memory |
| the same with the ring, but `session.slice` protected as in [D-206](../../../../docs/decisions.md#d-206) | **20 of 20**, the ring never left the card |
| No game and no protected program: KWin fills the card and holds its locks for 100 ms, Xwayland's ring was pushed out | **0 of 20** for Xwayland |
| A protected game with a ring as RADV makes it (`DISCARDABLE`, may lie in both), which was pushed out; KWin holds its locks for 100 ms | **0 of 20** with one try each; **20 of 20** when it tries again as RADV does, up to 6 tries each, 74 refused tries on the way |

So the refusal needs neither a game nor `dmem.low`. And trying again is enough, if the locks are free now and then.

**With gaps between the busy program's submissions only a part is refused**, 40 tries each: a try is refused only if it meets a lock that is held at that moment.

| The game holds its lock / then leaves it free | Refused |
|---|---|
| 100 ms / never free | 40 |
| 30 ms / 10 ms | 26 |
| 10 ms / 10 ms | 15 |
| 10 ms / 30 ms | 15 |

A second run of the same program gave 40, 27, 16 and 15, and the same in all other rows, except 71 instead of 74 refused tries in the row with RADV's retries. A third one, made on the same day to check the recipe below, gave 40, 33, 15 and 14 (its output was not kept). The clock here has steps of 10 ms, so these parts are coarse.

### The path in the source (7.3.6-ogc4)

1. `amdgpu_cs.c:941-964`: one ticket for the page table's lock and every listed buffer. `:994` validates page tables and "always valid" buffers (a failure prints "amdgpu_vm_validate() failed."), `:1001-1005` the listed ones without a message of their own.
   `:1474` prints "Not enough memory for command submission!" for each `-ENOMEM`.
2. `amdgpu_cs.c:846-864` chooses the preferred or the allowed places, `:875` tries again with the allowed ones after `-ENOMEM`. `amdgpu_object.c:169-171` marks the PC's memory as `TTM_PL_FLAG_FALLBACK` if the buffer has a place now
   and prefers the card, also if it prefers both.
3. `ttm_bo.c:1091-1133`: two passes. The first skips fallback places (`:986`), and searches for memory to push out only for a protected program (`:581-592`). Before each pass a buffer that already lies in an allowed place is left there
   (`:1094`), but never a "temporary" one (`ttm_resource.c:508`).
4. `ttm_bo.c:746-759`: the search first only tries locks. `:763-772`: then, with a ticket, it waits for one lock per walk. The lock comes before the question whether the buffer may be pushed out, so any busy buffer in the way is enough.
5. `kernel/locking/ww_mutex.h:512-538`: a ticket that holds a lock already and meets an older holder, or an older one that waits, gets `-EDEADLK` at once. (The case of the older one that waits was read, not run.) The game's submission holds its lock until `amdgpu_cs.c:1406`, including the wait at `:1229`.
6. `ttm_bo_util.c:868-871` turns `-EDEADLK` into `-ENOSPC`. `ttm_bo.c:782` hands it on, and `:1006-1008` goes to the next place only for `-EBUSY`: **the PC's memory is never tried.** `:1136-1138` makes `-ENOMEM` of it.

Mainline of 2026-12-21 (`c912c0c963`) has the same code in these functions, and gave the same result in every row ([run-cs-mainline-c912c0c963.txt](run-cs-mainline-c912c0c963.txt)).

### Which buffers of a real program can that be?

**This is a reading of the sources (7.3.6-ogc4, Mesa 26.3.1) by the author and the independent tester, not a measurement.** Nothing on the PC logged which program or which buffer was refused.

**What the PC's log excludes**, if it is complete ([section 5 of the record](../README.md#5-the-run-on-the-development-pc-e-444-physical), PHYSICAL): it has 83 lines "Not enough memory for command submission!" (74 in the five turns A, 9 in the trial before them),
none "amdgpu_vm_validate() failed.", and none from TTM. So none of the 83 was a page table or an "always valid" buffer, which is what most of a game's memory is with RADV. They were buffers in the submission's list or, less likely,
another `-ENOMEM` in `amdgpu_cs_parser_bos()`.

Most likely first:

1. **radeonsi's ring for vertex attributes, in KWin and Xwayland. The best candidate, not proven.** On this generation of cards every graphics submission names it (`si_gfx_cs.c:408-411`). It is made for the card only and as `DISCARDABLE`
   (`gfx/si_gfx_screen.c:1122-1131`, both in `src/gallium/drivers/radeonsi/`). amdgpu then does not add the PC's memory to its allowed places (`amdgpu_object.c:677-680`), and pushing it out leaves it without any place
   (`amdgpu_ttm.c:120-123`, `ttm_bo.c:373-382`): the last row and first column of the first table. Such buffers also have the lowest priority (`amdgpu_object.c:700-703`), so the search meets them first. It is a listed buffer, because radeonsi does
   not use "always valid" buffers with the kernel's usual queues (`amdgpu_winsys.c:71-73`), and Mesa uses those queues unless `AMD_USERQ` is set (`ac_gpu_info.c:1532`). After a refusal radeonsi reports a reset of unknown cause, or ends a program
   that has no robust context (`amdgpu_cs.cpp:468-491`, `:2178-2183`). It fits the PC's record in three ways: KWin logged "A graphics reset of an unknown cause occurred." 10 times; no submission was refused in the turns with
   `session.slice` protected; and KWin's least memory on the card was 31 MiB, which is one 4K picture at 4 bytes per pixel, so its ring was probably not on the card then (an inference, nothing logged it).
2. **RADV's ring in a protected program, for a part of the 83 lines. Plausible, not proven.** RADV makes the same ring (`radv_queue.c:947-951`) but lets it lie in the PC's memory too (`radv_amdgpu_bo.c:590-591`). An unprotected program gets it back there at once; a protected one is refused (above).
   RADV tries again every millisecond for up to a second (`radv_amdgpu_cs.c:1864-1873`), and the kernel prints its line for each refused try. The PC's log has such a row: five lines 1 ms apart. The filling program of that test was
   protected and ended well. So the number of lines is not the number of lost submissions.
3. **Other `DISCARDABLE` buffers of radeonsi**, for example for scratch memory and tessellation (`gfx/si_compute.c:266-272`, `gfx/si_state_shaders.cpp:3984-4001`). The same way, but desktop programs rarely have them. Unlikely.
4. **An ordinary buffer in `TTM_PL_SYSTEM`**: swapped out, or pushed out of a full GTT. Unlikely: nothing in the PC's record points at a full GTT.
5. **A "temporary" one**, whose move in two steps (`amdgpu_ttm.c:606-616`) was cut off between them. Very unlikely.

**Not refused by this path:** a buffer that is on the card, and an ordinary one that was pushed out into the PC's memory. The ordinary case therefore does not explain the PC's messages.

radeonsi does not try again on this card: it does so only while the process uses GDS ordered append (`amdgpu_cs.cpp:1459-1470`). Mesa's comment there already knows the effect: the kernel returns `-ENOMEM` "quite often" with many
programs at once, "but it eventually succeeds after enough attempts". [The change drafted for Mesa](../../../../docs/upstream/mesa-enomem-retry.md) lets radeonsi try again for a second; the last row of the reviewer's table shows the same for RADV's
rule in the stand-in. What would decide which buffer it is: one line in `amdgpu_cs_parser_bos()` that logs the refused buffer's flags, domains and present place, run once on the card.

### Two experiments, to understand the fault. Neither is a patch proposal

Intel's driver knows the conversion too: a comment asks to "make TTM stop converting -EDEADLK to -ENOMEM" (`xe_validation.c:158-164`), and the driver starts the whole submission again once, alone (`:179-191`).

| | A: go on to the next place after the back-off ([diff](experiment-A.diff)) | B: hand `-EDEADLK` up ([diff](experiment-B.diff)); the stand-in lets go, waits for the lost lock and starts again |
|---|---|---|
| neither place or "temporary", PC's memory allowed | 20 of 20, in the PC's memory, at once | 20 of 20, on the card, after 42 to 55 ms |
| card only (the candidate above) | **still 0 of 20** | 20 of 20, on the card, after 45 to 56 ms |
| warnings of the lock checks | **80**, the ticket is used on after `-EDEADLK` | 0 |

- **What is wrong with A:** it does nothing for a buffer that may lie on the card only. It breaks the rule of the ticket, also for the second buffer of one submission (20 of 20 warn). A protected program's buffer goes to the PC's memory although it has a right to the card.
- **What is wrong with B:** no caller in 7.3.6-ogc4 or in mainline is ready for it (the series below changes amdgpu's). `amdgpu_cs_ioctl()` would hand `-EDEADLK` to the program, and radeonsi gives up on that just the same. `xe_err_to_fault_t()` (`xe_bo.c:2102`) knows `-ENOMEM` and `-ENOSPC`, but would answer
  `-EDEADLK` with a bus error. A nested push-out that backs off would end the whole search, where today it goes on with the next buffer (`ttm_bo.c:710`). The stand-in learns the lost lock from a field that exists only with `DEBUG_MUTEXES`; TTM would have to
  report it. And while the budget for moves lasts, a buffer that lies in the PC's memory now waits about 50 ms for the card, where today it stays there at once.
- TTM's own KUnit tests ([results](kunit-ttm.txt)) give the same with A, with B, without them and on mainline: they do not cover this case. One of them (`ttm_device_init_multiple`) fails in all four, because it counts this folder's driver as one device too
  many. In a fifth kernel, the same without the driver, all pass.

**Linux developers know this fault, and a real cure is posted but not merged.** The linked pages were read through a tool that summarizes them ([part C of the notes](../../../../docs/upstream/amdgpu-pin-full-card.md#c-ttm-a-programs-submission-is-refused-although-the-pcs-memory-has-room)). Nothing of it was built or tried here (**[UNTESTED]**):

- 2024-07, Christian König: TTM shall take the locks through the submission's own `drm_exec` while it pushes memory out, to "avoid returning -ENOMEM on heavily contended domains"
  ([patch](https://lists.freedesktop.org/archives/dri-devel/2024-July/461638.html), [its use in amdgpu](https://lists.freedesktop.org/archives/dri-devel/2024-July/461639.html)). The back-off then reaches the submission, which lets go and starts again, as B does crudely.
- 2026-07, Natalie Vock takes the series up again ([cover letter](https://lkml.iu.edu/2607.0/07181.html), [version 2](https://lkml.iu.edu/2607.0/10119.html)) and describes this very case: one game fills the card and submits a lot, trying the locks fails, there is little else to push out, "allocation just fails".
- 2026-07-10, Christian König posts another version ([patch 11 of 12](https://lkml.iu.edu/2607.1/07348.html)). Thomas Hellström answered on 2026-07-13 and asks for another design: "Use a ww context at the dma-buf level."
  (The linked page does not show the answer; it was read in the archive of the list `dri-devel`.)

Mainline of 2026-12-21 has none of it: `struct ttm_operation_ctx` has no `exec`, and the conversion to `-ENOSPC` is still there. No later version was found; the search was by subject only, so one may exist.

**What this does not show:**

- That this is what happened on the PC. Nothing there logged the refused buffer.
- How often it happens on a real card. Two things must come together. TTM first pushes out everything whose lock is free (`ttm_bo.c:746-759`), so the card must hold almost only busy, pinned or protected memory. And the try must meet a held lock. The 30 ms without
  gaps are made up: a real submission is mostly much shorter, and a try that falls into a gap works.
- Anything about moving contents, waiting for the card, fragments or the small window for the processor: the mock card has none of them. A submission here has one buffer or two, not hundreds.

## Files

Of sections 1 to 3 (E-443):

- [ttm_ki82.c](ttm_ki82.c): the driver, one command per write to a debugfs file, carried out in the control group of the program that writes. [init.sh](init.sh): the control groups and the cases.
- [run-7.2.9-ogc7.txt](run-7.2.9-ogc7.txt), [run-7.3.6-ogc4.txt](run-7.3.6-ogc4.txt): the output. [kernel.config](kernel.config): the options on top of the defaults. The run of 7.2.9 was built without `DEBUG_MUTEXES`, so its 0 warnings say nothing.

Of section 4 (E-448):

- [ttm_ki82.c](ttm_ki82.c) again: it has the new commands `prepare`, `cs`, `pinall` and `rearm`. The runs of E-443 were made before they were added. `init.sh` with the longer driver on 7.3.6 gives the same results in
  every case, the same number of pins and refusals and the same number of warnings ([output](run-old-cases-7.3.6-ogc4.txt)); only the times differ (the pins with one ticket took 86 to 89 ms, before 80 to 119)
  and the number of tries for these pins (2 each time, before 2 to 4).
  7.2.9 was not run again.
- [init-cs.sh](init-cs.sh): the cases. The outputs: [7.3.6-ogc4](run-cs-7.3.6-ogc4.txt), [mainline](run-cs-mainline-c912c0c963.txt), [experiment A](run-cs-experiment-A.txt), [experiment B](run-cs-experiment-B.txt).
  The lines `table:` in them are the summaries, one for each case.
- [experiment-A.diff](experiment-A.diff), [experiment-B.diff](experiment-B.diff): the two experiments. Neither is a patch proposal.
- The reviewer's: [ttm_ki82v.c](ttm_ki82v.c), [init-v.sh](init-v.sh), [output](run-reviewer-7.3.6-ogc4.txt) with the summaries in the lines `tally:`; those of the second run are at its end.
- [kunit-ttm.txt](kunit-ttm.txt): TTM's own KUnit tests on five kernels.

The outputs hold only the lines of the drivers and of `init`, the warnings of the lock checks and, in those of section 4, the first call trace.

## To repeat it

1. **The kernel.** Copy `ttm_ki82.c` to `drivers/gpu/drm/ttm/tests/`, add `obj-$(CONFIG_DRM_TTM_KUNIT_TEST) += ttm_ki82.o` to the `Makefile` there, put `kernel.config` into an empty folder as `.config`, then
   `make ARCH=um O=FOLDER olddefconfig linux`. For mainline take the commit `c912c0c963`. For an experiment first apply its diff in the root of the 7.3.6 source: `patch -p1 < experiment-A.diff` (or `-B`), one at a time.
   For the reviewer's cases also copy `ttm_ki82v.c` and add a second line with `ttm_ki82v.o`.
2. **The archive.** Pack the script of the table as `/init` (it must be executable) with a static busybox at `/bin/busybox`, the empty folders `/proc` and `/sys`, and the nodes `/dev/console`, `/dev/null` and `/dev/kmsg` into a cpio archive (`cpio -o -H newc`).
   The busybox of E-448 was Ubuntu's `busybox-static` 1.36.1-6ubuntu3.1.
3. **The start.** `FOLDER/linux mem=512M initrd=ARCHIVE kunit.enable=0 con=null con0=fd:0,fd:1 rdinit=/init panic=-1 log_buf_len=SIZE`

| Cases | `/init` | `SIZE` |
|---|---|---|
| sections 1 and 2 | `init.sh` | `1M` |
| section 3 | `init-small-card.sh` | `1M` |
| section 4 | `init-cs.sh` | `4M` |
| section 4, the reviewer's | `init-v.sh` | `4M` |

The scripts count their results in the kernel's log, so it must be large enough. TTM's KUnit tests need no archive:
`FOLDER/linux con=null con0=fd:0,fd:1 kunit.filter_glob='ttm*' panic=-1`. The fifth kernel there was built without the lines in the `Makefile`.

A first version held the lock for "8 of every 9 ms". The kernel here counts time in steps of 10 ms, so the lock was free about half of the time, and today's way seemed to work 20 of 20 times on 7.2.9. That run is void; now
the next submission takes the lock at once.
