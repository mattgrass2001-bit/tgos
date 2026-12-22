# The kernel's own rules tried without a card (E-443, 2026-12-22)

**Level: UNIT.** The kernel's real memory manager (TTM), control groups (dmem) and locks run here, in a user-mode kernel in a cloud container. The card is TTM's mock manager of its own KUnit tests, 64 MiB
large. No amdgpu, no KWin, no game and no picture is in it. The owner allowed the build of this kernel on 2026-12-22.

Two kernels of Bazzite's base, built from the [public source](https://github.com/OpenGamingCollective/linux) with the same driver and the same steps: `v7.2.9-ogc7`, the last of the 7.2 series there (
[Bazzite 6388](https://github.com/ublue-os/bazzite/issues/6388) calls 7.2.9 good), and `v7.3.6-ogc4`, the one of TGOS 0.1.8.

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

## Files

- [ttm_ki82.c](ttm_ki82.c): the driver, one command per write to a debugfs file, carried out in the control group of the program that writes. [init.sh](init.sh): the control groups and the cases.
- [run-7.2.9-ogc7.txt](run-7.2.9-ogc7.txt), [run-7.3.6-ogc4.txt](run-7.3.6-ogc4.txt): the output. [kernel.config](kernel.config): the options on top of the defaults. The run of 7.2.9 was built without `DEBUG_MUTEXES`, so its 0 warnings say nothing.

To repeat it: copy `ttm_ki82.c` to `drivers/gpu/drm/ttm/tests/`, add `obj-$(CONFIG_DRM_TTM_KUNIT_TEST) += ttm_ki82.o` to the `Makefile` there, put `kernel.config` into an empty folder as `.config`, then
`make ARCH=um O=FOLDER olddefconfig linux`. Pack `init.sh` as `/init` with a static busybox at `/bin/busybox` and the nodes `/dev/console`, `/dev/null` and `/dev/kmsg` into a cpio archive, and start
`FOLDER/linux mem=512M initrd=ARCHIVE kunit.enable=0 con=null con0=fd:0,fd:1 rdinit=/init panic=-1 log_buf_len=1M`.

A first version held the lock for "8 of every 9 ms". The kernel here counts time in steps of 10 ms, so the lock was free about half of the time, and today's way seemed to work 20 of 20 times on 7.2.9. That run is void; now
the next submission takes the lock at once.
