# The PC ran out of memory during a game, 2026-12-22 (E-560)

**Level:** PHYSICAL, one PC, read from its logs after the event. TGOS 0.1.9 (kernel `7.3.6-ogc4.1`, KDE), 31,539 MiB of memory, 15.4 GiB of compressed swap in memory (zram),
Radeon RX 9070 XT. No raw log is here, because the lines name private programs and folders. Two readers went through the logs separately and agree on everything below.

**In one line:** a script of this project, which was to explain why a game had been blocked, read a week of the journal into memory without a limit. It grew to about 27 GiB while
War Thunder was being played. The kernel ended the script after 131 s, but for the last half minute of them the game and the desktop stood still, and the game ended itself.

## What was seen at the screen

The picture stood still. War Thunder showed "Freeze detected [8111000A]". KDE showed two notices, "Memory Shortage Avoided: Claude has been terminated by the Linux kernel"
(a photo from 22:32 UTC, not kept here).

## Minute by minute (UTC)

| Time | What happened |
|---|---|
| 22:09:08 | The lab's container starts (the update tests after the release of 0.1.9; limit 8 GiB, no swap) |
| 22:11:24 | Its test VM starts |
| 22:24:14 | War Thunder is started |
| 22:29:19 | The script starts, from the Claude app on the PC, as part of this project's work on why games close (E-530) |
| 22:29:37 | 14 GiB are still free |
| 22:31:08 to 22:31:19 | KWin: "your system is too slow", then "main thread was hanging temporarily" |
| 22:31:30 | The swap is full (24 kB of 16,147,964 kB free). The kernel ends the script |
| 22:31:32 | systemd ends the rest of the Claude app, because one of its processes was ended for lack of memory (`OOMPolicy=stop`) |
| 22:32:20 | War Thunder is gone |
| 22:33:11 | The project's container and VM are stopped |

## Who had the memory when it ran out

| Program | In memory | In the swap |
|---|---|---|
| The script (`python3`, one process) | 17,296 MiB | 10,734 MiB |
| The lab's test VM | 6,119 MiB | 0 (not allowed) |
| War Thunder | 413 MiB | **2,726 MiB** |
| The Claude app itself | 491 MiB | |
| One of Steam's helpers | 406 MiB | |
| Plasma's desktop | 257 MiB | |

The numbers are the kernel's own table from the moment of the kill. Its other lines: 50 MiB of file cache left, 3,958 MiB used by the compressed swap itself, 297 MiB free.

**The game was the one that lost its memory.** 87 % of it lay in the swap, against 38 % of the script's. The kernel takes memory from all programs in turn and does not ask which one is
growing, and nothing in Bazzite or TGOS told it that the game matters more (`memory.low` of the game, of `app.slice` and of the user's slices was 0).

## The script

It called `journalctl -o json` for about a week and kept the whole output, then turned each of more than two million lines into a Python object. The entries were that many because of a line
of Steam's browser part (`eglGetMscRateANGLE: glXGetMscRateOML failed`), about 58 times a second for one night. That this process is the script is read from its start and end, its program
and its exit code 137; the kernel's line names only `python3`.

## What did not cause it

- **0.1.9:** nothing in the logs points to a part of TGOS. 0.1.8 has the same memory settings.
- **The graphics driver:** no reset, no timeout, no hung task. The one crash dump is that of the game's own crash reporter.
- **`systemd-oomd`:** it ran and ended nothing. Its limit is 80 % full stall for 20 s.

That the game's own watchdog ended it is inferred from its message and the times; its log is not readable text.

## Whose rule failed

The project's work on that PC has a limit of 8 GB together (decided on 2026-12-15). The lab's container kept to its limit, and the script had none: the rule was a sentence, and nothing enforced it
(KI-326). Even inside the rule the lab's VM took 6 GiB during a game. What changed: [D-281](../../docs/decisions.md#d-281).

## Settings read on the PC

`vm.swappiness` 10 (TuneD's profile), `vm.page-cluster` 3, `watermark_scale_factor` 10, `watermark_boost_factor` 15000, `min_free_kbytes` 67584, overcommit 0, transparent huge pages `madvise`,
zswap off, MGLRU on with `min_ttl_ms` 0, zram with zstd at `min(ram / 2, 16384)` MiB. cgroup2 with `memory_recursiveprot`. `memory.min` 250 MiB on the user's slices down to `session.slice`
(from Fedora's `uresourced`), `memory.low` 0 everywhere. The game runs in a scope of its own, `app-steam-app<number>-<pid>.scope` below `app.slice`.
