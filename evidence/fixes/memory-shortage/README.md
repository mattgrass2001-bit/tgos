# A running game keeps its memory when the PC runs out of it (KI-325, D-280)

**The fault:** when any program takes all the memory, the running game goes into the swap and the picture stands still for seconds, until the kernel ends that program ([E-560](../../physical/memory-shortage-2026-12-22.md), PHYSICAL).
**The fix** ([D-280](../../../docs/decisions.md#d-280), for the version after 0.1.10), while Steam runs a game: nothing of the game's memory may go into the swap, and a program that would take the last of the memory gets a limit and is ended there, before nothing is left.
**Level:** VIRTUAL. Stand-ins for the game, the desktop and the other programs, not real ones. Nobody has played a real game through a memory shortage with it yet.
**Later** ([E-955](../../../DEVELOPMENT.md), [KI-566](../../../docs/known-issues.md), [D-479](../../../docs/decisions.md#d-479)): the program was changed for a game that does not fit, for two accounts, and for two rarer cases ([step 14](#the-way-there)). These changes were run with made-up numbers only (UNIT). All VMs on this page ran the version before them.

## What it changes

A whole TGOS in a VM with 12 GB, KDE's desktop, and a script that keeps a journal in memory, as in E-560. The same VM runs both settings in turns (E-562, [whole-pc-14.txt](whole-pc-14.txt)):

| Round | Longest stop of the game, before / with the change | The game lost, before / with | Of the game in the swap, before / with | Longest wait for the window manager, before / with | Longest stop of the browser, before / with |
|---|---|---|---|---|---|
| 1 | 1097 / 40 ms | 16.14 / 0.15 s | 553 / 1 MiB | 7157 / 108 ms | 524 / 335 ms |
| 2, second start of the game | 352 / 425 ms | 3.92 / 0.56 s | 567 / 0 MiB | 898 / 42 ms | 156 / 270 ms |
| 3 | 975 / 88 ms | 9.71 / 0.27 s | 745 / 0 MiB | 1288 / 52 ms | 525 / 261 ms |
| 4, second start of the game | 707 / 25 ms | 7.35 / 0.02 s | 760 / 0 MiB | 1026 / 109 ms | 262 / 52 ms |
| 5 | 579 / 53 ms | 1.97 / 0.10 s | 697 / 0 MiB | 889 / 116 ms | 157 / 176 ms |
| 6, second start of the game | 551 / 55 ms | 2.06 / 0.06 s | 700 / 0 MiB | 314 / 18 ms | 222 / 124 ms |

The other programs are what goes into the swap now. The browser's picture had a longer stop than before in two of the six rounds, and the panel still needed up to 2.5 s to answer once (4.0 s without the change).

One of the 97 checks of this run failed. In round 2 the kernel ended the script because nothing at all was left, and the case wanted it to be ended at its limit. It had one: the limit is what is left, so both come to their end at nearly the same moment, and this time the kernel was first. The game's two stops of that round (52 and 425 ms) were 50 s and more before that.
In the small VM the limit was first in all 179 rounds of the last four versions in which something was ended. The case now accepts this too, in one of three rounds at most, when the program had its limit.

In the run before it ([whole-pc-13.txt](whole-pc-13.txt), six rounds with the program of the last run in the small VM, below) the game lost 0.04 to 0.9 s against 2.7 to 17.8 s, and one of the 97 checks failed. In its first round KDE's window manager took 1.1 s for one answer, and the case allows 1 s. Without the change it was 3.5 s in the same round,
and in the 39 other rounds with a limit of this kind ([whole-pc-7.txt](whole-pc-7.txt) to [whole-pc-14.txt](whole-pc-14.txt)) at most 0.29 s. It came in the seconds in which the last of the swap was used. The change keeps the game out of the swap, not the window manager, and a real game's picture goes through it,
so that second would have been seen (KI-328). The stand-in for the game draws nothing and does not show it.

## How it was measured

Four ways:

1. **A small VM** ([bench/memshort](../../../bench/memshort/run.py), E-561): the kernel of the Bazzite base, 8 GB of memory, 4 GB of zram, and no other part of TGOS. A stand-in for the game touches its memory 60 times a second as a game does: some of it in every second, some every 20 seconds, some never again.
   Others stand for the desktop, a browser, idle programs and a test VM. Then a program takes 250 MiB more each second. A frame counts as late after 50 ms; "lost" is the sum of what all frames took beyond their 1/60 s. The VMs ran on GitHub's machines with KVM, all settings of a comparison in turns on the same machine.
2. **A whole TGOS** ([lab/edge-cases.py](../../../lab/edge-cases.py), the case `a-program-takes-all-the-memory`, E-562): the image in a VM with 12 GB and a real KDE desktop, the stand-ins for a game and a browser, and a Python script that keeps the journal in memory. Every three seconds the window in front changes, because KDE and
   systemd write the settings of the game's group again then.
   At the end the kernel ends one process each of a stand-in for Steam, of one for a game and of another app, and the case looks at what is left of them (D-282).
3. **The unit** ([service/](service/), E-563): the image's own systemd 262 without a PC, for how the unit starts, ends and starts again.
4. **Made-up numbers** ([simulation/](simulation/)): a model of the kernel's numbers in Python, without a VM, for shortages that nobody has set up. In 1,200 of them the program never ended an app that fitted. The game was ended in eight, each at the same moment as without the program. In 15 the game had less than half of its files
   for more than a second, each time for a shorter time than without the program. Beside a program that ran away 22 browsers were ended that were growing as well.

The situations of the small VM:

| Name | What happens |
|---|---|
| `pc` | the shares of the PC of E-560: a game with a tenth of the memory, a test VM with a fifth, and a program that takes memory without end |
| `big-game` | a game with half the memory, and the same program |
| `level` | a minute into the shortage the game loads a level and needs a fifth of the memory more |
| `files` | the game reads much of its files again and again |
| `second` | the same at the second start of the game: its files are in the memory already and count for the group of the first start |
| `hog-slow` | the program takes 60 MiB each second instead of 250 |
| `evening` | nothing runs away: a browser with a video opens more pages until nearly no memory is left |
| `tight` | everything together needs a fifth more than the memory; nobody may be ended |
| `full` | a game with two thirds of the memory, and a browser and a desktop that need nearly half as much again; nobody may be ended |
| `hog`, `hog-gc` | the first form of `pc`, with a little less for the desktop and more for idle programs; in `hog` the program that takes the memory never reads it again, in all the others it does, as a language with a garbage collector does |
| `huge-game`, `too-large` | a game just below the bound up to which it is kept out of the swap, and one above it |
| `crossing` | a game that grows during the shortage |
| `shared` | a graphics driver that holds a third of the memory, as with shared graphics memory (huge pages stand for it) |
| `paused` | a game that was left open and does nothing, and a browser that grows |
| `pages` | the swap is full of what idle programs left there. A program takes 6 % of the memory, then the browser opens pages; all of it fits, and nobody may be ended |
| `reads` | the same, while the game reads new files all the time, and the browser opens as much again half a minute later. Then all together need a little more than there is |
| `leak` | a program has filled the memory slowly, and a browser opens pages when a tenth of the swap is left; only the first may be ended |
| `crawl` | a leak of 1 MiB each second at the end of a full swap; without it everything fits |
| `over` | the same leak, where all others together already need 3 % more than the memory and the full swap have |
| `no-swap` | the program of `pc` on a PC without a swap |
| `first`, `first-files` | only the first seconds in which the kernel takes memory back, in many short rounds |

Each cell of the tables: least / median / most of the rounds. Each table is one run on one machine. Numbers of different tables do not compare well, because GitHub's machines differ.

## The version that ran in the VMs

It is the one before step 14 ([tried/before-e955.py](tried/before-e955.py)). For a game that fits, played alone and by one account, the version in the image does the same, and only its journal can say more: in each of 1,000 made-up shortages, and in every other simulation of [simulation/run.txt](simulation/run.txt) ([run-e955.txt](simulation/run-e955.txt)).

On a whole TGOS that is the table above. The last run in the small VM ([bench-8/last-6.jsonl](bench-8/last-6.jsonl)) had a program that differs from it only for games with several processes (step 13, below), and the game's stand-in has one:

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `pc.as-it-is` | 5 | 57 / 685 / 866 | 0.27 / 2.85 / 4.46 | 442 | 6 / 265 / 624 |  | hog 5× |
| `pc.tgos` | 5 | 7 / 129 / 786 | 0 / 0.18 / 1.4 | 0 | 88 / 165 / 753 |  | hog 5× (5 at a limit of its own) |
| `second.as-it-is` | 5 | 710 / 1032 / 2004 | 8.35 / 12.3 / 20.58 | 563 | 0 / 39 / 79 |  | hog 5× |
| `second.tgos` | 5 | 760 / 1019 / 1327 | 3.06 / 3.98 / 4.69 | 0 | 5 / 21 / 264 |  | hog 5× (5 at a limit of its own) |
| `files.tgos` | 5 | 11 / 105 / 220 | 0 / 0.1 / 0.54 | 0 | 6 / 7 / 113 |  | hog 5× (5 at a limit of its own) |
| `big-game.tgos` | 5 | 9 / 21 / 311 | 0 / 0 / 0.33 | 0 | 50 / 101 / 123 |  | hog 5× (5 at a limit of its own) |
| `leak.tgos` | 5 | 7 / 9 / 11 | 0 / 0 / 0 | 0 | 4 / 8 / 13 | 5 / 33 / 3011 | hog 5× (5 at a limit of its own) |
| `reads.tgos` | 5 | 16 / 26 / 32 | 0 / 0.05 / 0.09 | 0 | 0 / 14 / 21 | 0 / 1 / 1 | browser 3× (3 at a limit of its own) |
| `pages.tgos` | 5 | 9 / 10 / 10 | 0 / 0 / 0 | 0 | 0 / 0 / 4 | 0 / 1 / 5 | nobody |

The run before it had more situations ([bench-8/last-1.jsonl](bench-8/last-1.jsonl) to [last-5.jsonl](bench-8/last-5.jsonl)). Its program differs from the last one in three rare cases (step 13). `full`, `too-large`, `shared`, `paused` and the short rounds `first` and `first-files` were not repeated with either: their results stand at the steps 5 to 11 and in [bench-7/early-end.txt](bench-7/early-end.txt).

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `second.as-it-is` | 5 | 258 / 407 / 549 | 4.5 / 7.02 / 9.18 | 887 | 14 / 40 / 66 |  | hog 5× |
| `second.limit-renewed` | 5 | 331 / 421 / 533 | 1.68 / 2.9 / 3.09 | 0 | 1 / 3 / 46 |  | hog 5× (5 at a limit of its own) |
| `second.tgos` | 5 | 349 / 406 / 543 | 1.15 / 1.29 / 1.43 | 0 | 2 / 2 / 4 |  | hog 5× (5 at a limit of its own) |
| `files.as-it-is` | 5 | 305 / 423 / 502 | 0.95 / 5.77 / 7.19 | 611 | 47 / 66 / 83 |  | hog 5× |
| `files.tgos` | 5 | 9 / 60 / 276 | 0 / 0.09 / 0.57 | 0 | 4 / 7 / 72 |  | hog 5× (5 at a limit of its own) |
| `pc.as-it-is` | 5 | 177 / 255 / 474 | 0.6 / 0.76 / 1.45 | 445 | 27 / 79 / 347 |  | hog 5× |
| `pc.tgos` | 5 | 9 / 24 / 373 | 0 / 0.01 / 0.47 | 0 | 40 / 65 / 81 |  | hog 5× (5 at a limit of its own) |
| `level.as-it-is` | 5 | 98 / 150 / 1174 | 0.21 / 0.42 / 1.71 | 945 | 12 / 84 / 240 |  | hog 5× |
| `level.tgos` | 5 | 8 / 8 / 21 | 0 / 0 / 0 | 0 | 4 / 8 / 26 |  | hog 5× (5 at a limit of its own) |

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `big-game.as-it-is` | 5 | 90 / 307 / 735 | 0.25 / 3.49 / 4.56 | 1875 | 28 / 47 / 75 |  | hog 5× |
| `big-game.tgos` | 5 | 9 / 10 / 1101 | 0 / 0 / 1.29 | 0 | 2 / 13 / 51 |  | hog 5× (5 at a limit of its own) |
| `crossing.as-it-is` | 5 | 159 / 302 / 743 | 0.44 / 1.37 / 2.99 | 1433 | 3 / 41 / 68 |  | hog 5× |
| `crossing.tgos` | 5 | 55 / 67 / 197 | 0.04 / 0.13 / 0.7 | 0 | 46 / 58 / 331 |  | hog 5× (5 at a limit of its own) |
| `huge-game.as-it-is` | 4 (and 1 that shows nothing) | none | none | 1821 | 2 / 44.5 / 85 |  | **the game** 4×, hog 4× |
| `huge-game.tgos` | 5 | 21 / 36 / 949 | 0 / 0.02 / 1.56 | 0 | 2 / 3 / 8 |  | hog 5× (5 at a limit of its own) |
| `evening.tgos` | 5 | 6 / 7 / 10 | 0 / 0 / 0 | 0 | 4 / 4 / 5 | 4 / 5 / 7 | nobody |
| `tight.as-it-is` | 5 | 90 / 169 / 345 | 0.36 / 0.81 / 1.24 | 1570 | 1 / 6 / 95 |  | nobody |
| `tight.tgos` | 5 | 7 / 40 / 176 | 0 / 0.02 / 0.51 | 0 | 2 / 4 / 7 |  | nobody |
| `pc.tgos-focus` | 5 | 7 / 29 / 93 | 0 / 0.02 / 0.11 | 0 | 10 / 29 / 46 |  | hog 5× (5 at a limit of its own) |
| `big-game.tgos-focus` | 5 | 11 / 73 / 338 | 0 / 0.07 / 0.87 | 0 | 14 / 21 / 61 |  | hog 5× (5 at a limit of its own) |

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `pages.as-it-is` | 5 | 8 / 8 / 37 | 0 / 0 / 0.06 | 0 | 0 / 0 / 8 | 0 / 1 / 23 | nobody |
| `pages.tgos` | 5 | 7 / 8 / 8 | 0 / 0 / 0 | 0 | 0 / 0 / 0 | 0 / 1 / 3 | nobody |
| `reads.as-it-is` | 5 | 359 / 575 / 1136 | 21.37 / 23.78 / 28.98 | 0 | 308 / 537 / 798 | 0 / 0 / 3 | nobody |
| `reads.tgos` | 5 | 97 / 439 / 533 | 0.15 / 25.76 / 26.77 | 0 | 25 / 353 / 514 | 1 / 1 / 3 | browser 6× (6 at a limit of its own) |
| `leak.as-it-is` | 5 | 75 / 224 / 385 | 0.32 / 0.61 / 0.75 | 327 | 50 / 235 / 319 | 1 / 11 / 36 | hog 5× |
| `leak.tgos` | 5 | 18 / 69 / 199 | 0 / 0.1 / 0.25 | 0 | 19 / 67 / 71 | 1 / 5 / 13 | hog 5× (5 at a limit of its own) |
| `no-swap.tgos` | 5 | 5 / 5 / 8 | 0 / 0 / 0 | 0 | 0 / 0 / 0 |  | hog 5× (5 at a limit of its own) |

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `hog-slow.as-it-is` | 5 | 37 / 67 / 388 | 0.14 / 0.46 / 0.63 | 346 | 7 / 21 / 65 |  | hog 5× |
| `hog-slow.tgos` | 5 | 8 / 9 / 10 | 0 / 0 / 0 | 0 | 2 / 3 / 6 |  | hog 5× (5 at a limit of its own) |

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `crawl.as-it-is` | 2 | 412 / 428 / 444 | 102.76 / 105.695 / 108.63 | 87 | 419 / 572 / 725 |  | idle 2× |
| `crawl.tgos` | 2 | 256 / 408.5 / 561 | 0.25 / 0.465 / 0.68 | 160 | 0 / 49.5 / 99 |  | hog 2× (2 at a limit of its own) |
| `over.as-it-is` | 2 | 41 / 136 / 231 | 0.26 / 18.46 / 36.66 | 47 | 103 / 167 / 231 |  | idle 2× |
| `over.tgos` | 2 | 152 / 261 / 370 | 10.25 / 10.29 / 10.33 | 31 | 141 / 270 / 399 |  | hog 2× (2 at a limit of its own) |

What stands out in both:

- **`crawl`**: a slow leak at the end of a full swap made the game stutter for more than six minutes, until the kernel ended an idle program. With the change the leak was ended when it had about 20 MiB. The 64 and 160 MiB of the game that lay in the swap there went into it before the program had started, because the memory was full already then, and nobody needed them again.
- **`second`** is the weakest one, because the kernel takes the game's files in the first seconds already ("What was not shown", below). The longest single stop there is not shorter than without the change. For the same reason the game stood still once for about a second in one of five rounds each of `big-game` and `huge-game` (the run before the last): at that moment the kernel had taken 41 and 109 MiB of its files, with more than 1,000 MiB of the swap free ([vm-texts.txt](vm-texts.txt)).
- **`reads`**: In the last run the browser was ended in one of the five rounds, and in the other four nobody was ended and the game lost at most 0.09 s; the setting without the change did not run beside it. In the run before, the browser was ended in two of the five rounds, and the game lost 0.15 and 0.22 s; in the other three nobody was ended, and it lost 25.8 to 26.8 s, as without the change (21.4 to 29.0 s). The three processes of the browser count one by one in the table. How much is lost there without the change differs from machine to machine: 0.6 to 29.0 s of 70 in the three runs that measured it.
- **`pc`** in the last run: in one of the five rounds the game lost more with the change than in the round without it beside it (0.96 against 0.27 s), and its longest stop was 786 ms. The other four pairs were 0 to 1.4 s against 2.2 to 4.5 s.
- **`leak`** in the last run: only the leaking program was ended in all five rounds, but in one of them the browser's picture stood still for 3 s.
- In one round of `over` without the change the kernel ended an idle program at the first moment in which it took memory back, with 3,976 MiB of the swap free. So nothing was short afterward.
- One VM of `huge-game` without the change did not come to its end: the kernel had ended the game, and at the next shortage the VM stood still until its time was up. It is not counted.

## The way there

**1. A right to memory, or other settings of the swap** ([bench-1](bench-1/)). Nothing here is good enough. With `memory.low` for a large game the kernel ended the game in four of the rounds, at the first moment when it had to take memory back and with nearly all of the swap free.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `big-game.as-it-is` | 3 | 276 / 449 / 922 | 3.21 / 3.5 / 5.9 | 1280 | 14 / 146 / 228 |  | hog 3× |
| `big-game.swap60` | 3, 1 without numbers | 884 / 892 / 900 | 3.79 / 4.39 / 4.99 | 1532 | 15 / 72 / 75 |  | hog 3× |
| `big-game.swap180` | 3 | 1033 / 1065 / 2936 | 1.76 / 6.4 / 6.95 | 1301 | 6 / 12 / 69 |  | hog 3× |
| `big-game.ttl` | 3 | 284 / 361 / 705 | 1.84 / 1.99 / 6.03 | 1094 | 6 / 56 / 329 |  | hog 3× |
| `big-game.low` | 3 | 359 / 515 / 671 | 0.95 / 2.11 / 3.27 | 943 | 7 / 29 / 102 |  | **the game** 1×, hog 3× |
| `big-game.low-ttl` | 3 | 144 / 147 / 150 | 0.35 / 0.91 / 1.47 | 971 | 12 / 46 / 488 |  | **the game** 1×, hog 3× |
| `big-game.low-swap100` | 3 | 138 / 342 / 966 | 0.81 / 1.45 / 2.76 | 997 | 25 / 46 / 405 |  | hog 3× |
| `big-game.low-swap100-ttl` | 3 | 214 / 552.5 / 891 | 1.34 / 2.41 / 3.48 | 1095 | 7 / 32 / 85 |  | **the game** 1×, hog 3× |
| `big-game.low-each` | 3 | 407 / 755.5 / 1104 | 2.6 / 4.925 / 7.25 | 1036 | 3 / 3 / 21 |  | **the game** 1×, hog 3× |

**2. A limit for one program, and the game without swap** ([bench-2](bench-2/)). `high…` and `max…`: the program may hold that share of the memory (`memory.high`, `memory.max`), and `swap…` that share of it in the swap. `noswap`: nothing of the game may go into the swap, and nothing else is changed.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `pc.as-it-is` | 6 | 372 / 831.5 / 1387 | 1.93 / 2.41 / 3.5 | 455 | 3 / 13 / 884 |  | hog 6× |
| `pc.high50` | 6 | 45 / 95 / 352 | 0.12 / 2.965 / 6.6 | 386 | 1 / 4.5 / 34 |  | hog 2× |
| `pc.high50-swap12` | 6 | 4 / 7.5 / 64 | 0 / 0 / 0.05 | 412 | 0 / 2.5 / 3 |  | nobody |
| `pc.high40-swap10` | 6 | 0 / 0 / 0 | 0 / 0 / 0 | 0 | 0 / 0 / 0 |  | nobody |
| `pc.max50` | 6 | 7 / 9 / 12 | 0 / 0 / 0 | 102 | 1 / 2 / 4 |  | hog 6× |
| `pc.noswap` | 6 | 73 / 110 / 404 | 0.07 / 0.21 / 1.51 | 0 | 94 / 105.5 / 125 |  | hog 6× |

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `big-game.as-it-is` | 6 | 356 / 856 / 1548 | 2.99 / 8.295 / 12.46 | 1296 | 6 / 156.5 / 336 |  | hog 6× |
| `big-game.high50` | 6 | 253 / 578.5 / 1357 | 3.97 / 4.77 / 11.85 | 1273 | 24 / 139.5 / 424 |  | hog 6× |
| `big-game.high50-swap12` | 6 | 159 / 291.5 / 837 | 12.62 / 26.31 / 29.76 | 2084 | 3 / 92.5 / 211 |  | hog 6× |
| `big-game.high40-swap10` | 6 | 111 / 273 / 446 | 2.74 / 5.06 / 7.36 | 1399 | 29 / 120 / 354 |  | nobody |
| `big-game.max50` | 6 | 145 / 198 / 1354 | 6.03 / 8.385 / 15.98 | 2125 | 4 / 82.5 / 219 |  | hog 6× |
| `big-game.noswap` | 6 | 51 / 77.5 / 630 | 0.06 / 0.08 / 0.99 | 0 | 30 / 61 / 100 |  | hog 6× |

**3. Limits for every other program** from the start of the game on ([bench-3](bench-3/), the setting `room` is [tried/limits-2.py](tried/limits-2.py)). No late frame anywhere. A review then found that a program could be slowed down for good although memory was free.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `pc.as-it-is` | 6 | 192 / 696 / 1127 | 0.44 / 1.905 / 3.21 | 520 | 2 / 6 / 17 |  | hog 6× |
| `pc.room` | 6 | 0 / 0 / 3 | 0 / 0 / 0 | 0 | 0 / 0 / 0 |  | nobody |

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `big-game.as-it-is` | 6 | 253 / 496.5 / 748 | 1.06 / 4.47 / 9.26 | 1143 | 73 / 92.5 / 132 |  | hog 6× |
| `big-game.room` | 6 | 0 / 1 / 1 | 0 / 0 / 0 | 0 | 0 / 0 / 0 |  | nobody |
| `tight.as-it-is` | 6 | 266 / 462 / 793 | 3.18 / 5.335 / 12.55 | 1710 | 5 / 39 / 156 |  | nobody |
| `tight.room` | 6 | 2 / 6.5 / 10 | 0 / 0 / 0 | 516 | 0 / 0.5 / 5 |  | nobody |

**4. The same without that fault, against the game alone** ([bench-4](bench-4/)). `room` is [tried/limits-3.py](tried/limits-3.py), `room-nofiles` the same without the part that makes room for the game's files, and `room-pin` only keeps the game out of the swap. In `files`, one of four rounds with `room` lost 55 of 100 seconds: the program was
held at its limit, the swap was full, nothing was left for files, and nobody was ended. `room-pin` was never the best and never bad. It became the first part of D-280.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `pc.as-it-is` | 4 | 269 / 401 / 914 | 0.97 / 1.075 / 2.65 | 500 | 17 / 207 / 443 |  | hog 4× |
| `pc.room` | 4 | 0 / 0.5 / 2 | 0 / 0 / 0 | 0 | 0 / 0 / 0 |  | nobody |
| `pc.room-pin` | 4 | 134 / 273.5 / 541 | 0.22 / 0.7 / 0.88 | 0 | 44 / 97 / 209 |  | hog 4× |
| `big-game.as-it-is` | 4 | 90 / 203 / 518 | 0.59 / 1.35 / 2.52 | 1174 | 9 / 28.5 / 117 |  | hog 4× |
| `big-game.room` | 4 | 20 / 26 / 30 | 0 / 0.02 / 0.15 | 0 | 13 / 19.5 / 26 |  | hog 4× |
| `big-game.room-pin` | 4 | 23 / 87 / 134 | 0.02 / 0.12 / 0.22 | 0 | 8 / 8.5 / 11 |  | hog 4× |
| `files.room-nofiles` | 4 | 130 / 140.5 / 249 | 54.82 / 55.015 / 55.69 | 0 | 45 / 52.5 / 63 |  | nobody |

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `level.as-it-is` | 4 | 354 / 489.5 / 697 | 1.35 / 2.285 / 3.95 | 842 | 11 / 347.5 / 444 |  | hog 4× |
| `level.room` | 4 | 87 / 150.5 / 403 | 0.68 / 0.98 / 2.46 | 0 | 38 / 63.5 / 405 |  | hog 4× |
| `level.room-pin` | 4 | 68 / 120 / 151 | 0.11 / 0.19 / 0.28 | 0 | 54 / 168 / 383 |  | hog 4× |
| `files.as-it-is` | 4 | 639 / 776 / 1100 | 5.35 / 6.085 / 9.05 | 624 | 17 / 54 / 306 |  | hog 4× |
| `files.room` | 4 | 1 / 191 / 682 | 0 / 0.435 / 54.78 | 0 | 0 / 22.5 / 179 |  | nobody |
| `files.room-pin` | 4 | 108 / 368 / 462 | 3.75 / 4.33 / 4.73 | 0 | 16 / 33.5 / 348 |  | hog 4× |

**5. The game out of the swap, and nothing else** ([bench-5](bench-5/) and [bench-6](bench-6/), before and after a second review; [tried/plain.py](tried/plain.py)). Good in the small VM, with one exception: in one of five rounds of `big-game` the kernel ended the game at the first moment in which it took memory back, with nearly all of the swap free ([vm-texts.txt](vm-texts.txt); "What was not shown", below). `huge-game` shows the largest difference: without the change the kernel ended the game each time, with it the other program.
`plain-focus`: the window in front changes every three seconds, which makes systemd write the settings of the game's group again.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `big-game.plain-focus` | 5 | 62 / 69.5 / 85 | 0.05 / 0.065 / 0.09 | 0 | 6 / 65 / 104 |  | **the game** 1×, hog 5× |
| `crossing.as-it-is` | 5 | 383 / 660 / 1130 | 1.23 / 4.5 / 7.25 | 1019 | 88 / 559 / 847 |  | hog 5× |
| `crossing.plain` | 5 | 36 / 66 / 149 | 0.03 / 0.07 / 0.17 | 0 | 85 / 169 / 202 |  | hog 5× |
| `huge-game.as-it-is` | 5 | none | none | 1597 | 67 / 114 / 685 |  | **the game** 5×, hog 5× |
| `huge-game.plain` | 5 | 39 / 91 / 138 | 0.02 / 0.12 / 0.17 | 0 | 76 / 94 / 136 |  | hog 5× |
| `paused.as-it-is` | 5 | 0 / 1 / 51 | 0 / 0 / 0.08 | 1926 | 4 / 4 / 78 | 25 / 29 / 160 | nobody |
| `paused.plain` | 5 | 0 / 2 / 4 | 0 / 0 / 0 | 1760 | 4 / 4 / 54 | 24 / 25 / 27 | nobody; not held, left open, 5× |
| `evening.as-it-is` | 5 | 10 / 16 / 61 | 0 / 0 / 0.14 | 265 | 2 / 14 / 38 | 5 / 17 / 49 | nobody |
| `evening.plain` | 5 | 7 / 7 / 9 | 0 / 0 / 0 | 0 | 3 / 4 / 5 | 3 / 4 / 13 | nobody |

On a whole TGOS it was good for as long as the swap had room, and not at the end. In one run the memory was short for two to three minutes without running out ([whole-pc-4.txt](whole-pc-4.txt)): the game lost 9.0, 0.7 and 0.7 s before the change and 0.2, 0.1 and 0.1 s with it. In the others it ran out ([whole-pc-3.txt](whole-pc-3.txt),
[whole-pc-5.txt](whole-pc-5.txt)), and the game lost 2.9 to 16.4 s before and 1.6 to 7.4 s with it. All of that lay in the last 3 to 11 seconds: the swap was full, so the kernel could only take the files that programs read, among them the game's, and it took them again and again before it ended a program.

**6. Two ready-made ways to end those seconds** ([bench-7/end-phase.jsonl](bench-7/end-phase.jsonl), [whole-pc-5.txt](whole-pc-5.txt)). `plain-ttl` (`tgos-ttl` in the file) is the kernel's own rule for a working set that no longer fits (`min_ttl_ms` 1000): the end was shorter, but in `tight`, where nobody may be ended, the kernel ended the game in one of five rounds with
0.9 of the 4 GB of the swap free. `plain-oomd` (`tgos-oomd`) is systemd-oomd's rule for a full swap: it waits until less than a tenth of the memory can be had, and the files that the game reads count as memory that can be had. In one of three rounds on a whole TGOS it came in time and the game had no late frame; in two it came too late.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `files.plain` | 5 | 110 / 211 / 465 | 3.94 / 4.68 / 5.02 | 0 | 17 / 46 / 106 |  | hog 5× |
| `files.plain-ttl` | 5 | 70 / 150 / 724 | 0.42 / 1.04 / 2.81 | 0 | 2 / 14 / 25 |  | hog 5× |
| `files.plain-oomd` | 5 | 172 / 194 / 625 | 2.36 / 3.06 / 4.58 | 0 | 25 / 30 / 88 |  | hog 1× |
| `tight.plain-ttl` | 5 | 52 / 69.5 / 73 | 0.07 / 0.085 / 0.16 | 0 | 1 / 46 / 59 |  | **the game** 1× |
| `pc.plain-ttl` | 5 | 121 / 150 / 374 | 0.17 / 0.48 / 0.76 | 0 | 65 / 79 / 112 |  | hog 5× |

**7. A limit for the program that grows, once the game waits for memory** ([bench-7/limit-too-late.jsonl](bench-7/limit-too-late.jsonl), [whole-pc-6.txt](whole-pc-6.txt)). Too late: when the game waits, its files are gone already. In the small VM the limit never came at all.

**8. A limit when the program has grown by more in ten seconds than what is left** ([tried/limit-128.py](tried/limit-128.py), [bench-7/limit-128.jsonl](bench-7/limit-128.jsonl), [whole-pc-7.txt](whole-pc-7.txt)). The app that grew fastest could take a 128th of the memory more. This was the first version that kept the game going to the end:
on a whole TGOS it lost 0.1, 0.1 and 0.4 s, against 8.7, 1.7 and 3.5 s. A review then showed cases in which it would end a program for nothing: the files that the game had only read once counted as untouchable, a browser that opened pages was taken for the program that had filled the memory, and the limit was
too small where gigabytes could be had.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `files.plain` | 5 | 101 / 304 / 664 | 3.78 / 4.67 / 5.07 | 0 | 32 / 47 / 81 |  | hog 5× |
| `files.limit-128` | 5 | 55 / 78 / 168 | 0.04 / 0.06 / 0.4 | 0 | 17 / 18 / 19 |  | hog 5× |
| `pc.limit-128` | 5 | 65 / 103 / 403 | 0.15 / 0.2 / 0.88 | 0 | 18 / 46 / 122 |  | hog 5× |
| `pc.tgos-focus` | 5 | 26 / 87 / 280 | 0.01 / 0.11 / 0.88 | 0 | 17 / 36 / 99 |  | hog 5× |
| `big-game.tgos-focus` | 5 | 23 / 181 / 771 | 0.01 / 0.29 / 1.19 | 0 | 22 / 36 / 86 |  | hog 5× |
| `tight.limit-128` | 5 | 7 / 53 / 279 | 0 / 0.07 / 0.77 | 0 | 0 / 9 / 28 |  | nobody |
| `evening.limit-128` | 5 | 6 / 21 / 350 | 0 / 0.01 / 0.71 | 0 | 17 / 21 / 25 | 18 / 25 / 378 | nobody |
| `level.limit-128` | 5 | 17 / 72 / 458 | 0 / 0.19 / 0.72 | 0 | 18 / 44 / 170 |  | hog 5× |
| `hog-slow.limit-128` | 0 (and 5 that shows nothing) | none | none |  | none |  | nobody |

More situations with the same version, in a run of its own ([bench-7/limit-128-more.jsonl](bench-7/limit-128-more.jsonl)):

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `full.as-it-is` | 5 | 42 / 245 / 259 | 0.16 / 0.6 / 3.56 | 1665 | 87 / 110 / 158 | 13 / 52 / 273 | nobody |
| `full.limit-128` | 5 | 29 / 40 / 304 | 0.1 / 0.26 / 2.06 | 883 | 118 / 167 / 266 | 42 / 51 / 85 | nobody |
| `huge-game.limit-128` | 5 | 8 / 29 / 123 | 0 / 0.01 / 0.42 | 0 | 7 / 27 / 141 |  | hog 5× |
| `crossing.limit-128` | 5 | 63 / 112 / 737 | 0.05 / 0.11 / 1.07 | 0 | 2 / 117 / 398 |  | hog 5× |
| `too-large.limit-128` | 5 | 452 / 803 / 1129 | 9.01 / 10.08 / 10.89 | 2419 | 0 / 1 / 19 |  | nobody; not held, too large, 5× |
| `shared.limit-128` | 4 (and 1 that shows nothing) | 871 / 998.5 / 1066 | 7.71 / 11.345 / 12.19 | 1751 | 6 / 14.5 / 23 |  | hog 4×; not held, too large, 4× |
| `paused.limit-128` | 5 | 0 / 6 / 443 | 0 / 0 / 0.43 | 1556 | 0 / 20 / 91 | 38 / 55 / 67 | nobody; not held, left open, 5× |
| `hog-slow.as-it-is` | 2 (and 1 that shows nothing) | 157 / 268 / 379 | 3.35 / 3.85 / 4.35 | 327 | 84 / 267 / 450 |  | hog 2× |
| `hog-slow.limit-128` | 3 | 15 / 32 / 36 | 0 / 0.02 / 0.16 | 0 | 17 / 65 / 68 |  | hog 3× |

**9. What is left, and no more, for the app that has filled the memory** ([tried/limit-once.py](tried/limit-once.py), [bench-7/limit-once.jsonl](bench-7/limit-once.jsonl)). It counted the kernel's "active" files as the ones that the game was using. That was wrong by up to a gigabyte: the game's stand-in read 1,638 MiB of files every
second, and the kernel called between 0 and 1,403 of them active (seen in the VMs' own texts; an example is in [vm-texts.txt](vm-texts.txt)). In `files` the game lost 1.2 to 6.0 s again. The number of files that are *mapped* into the game's memory was right each time (1,638), so the version in the image uses that.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `files.tgos` | 5 | 110 / 641 / 748 | 1.16 / 4.07 / 5.96 | 0 | 1 / 174 / 201 |  | hog 5× (5 at a limit of its own) |
| `files.limit-half` | 5 | 59 / 100 / 613 | 0.17 / 0.5 / 2.67 | 0 | 3 / 80 / 343 |  | hog 5× (4 at a limit of its own) |
| `files.limit-plus` | 5 | 111 / 198 / 701 | 0.2 / 1.46 / 5.37 | 0 | 3 / 64 / 197 |  | hog 5× (4 at a limit of its own) |
| `pc.tgos` | 5 | 49 / 84 / 324 | 0.03 / 0.09 / 0.94 | 0 | 81 / 300 / 468 |  | hog 5× (5 at a limit of its own) |
| `pc.limit-half` | 5 | 47 / 106 / 600 | 0.03 / 0.14 / 0.96 | 0 | 54 / 77 / 508 |  | hog 5× (5 at a limit of its own) |
| `pc.limit-plus` | 5 | 24 / 73 / 378 | 0.01 / 0.06 / 0.91 | 0 | 50 / 127 / 608 |  | hog 5× (4 at a limit of its own) |
| `pages.plain` | 5 | 5 / 5 / 33 | 0 / 0 / 0.03 | 0 | 0 / 0 / 28 | 0 / 1 / 22 | nobody |
| `pages.limit-128` | 5 | 5 / 5 / 5 | 0 / 0 / 0 | 0 | 0 / 0 / 1 | 0 / 1 / 2 | hog 5× (5 at a limit of its own) |
| `pages.tgos` | 5 | 6 / 6 / 7 | 0 / 0 / 0 | 0 | 0 / 0 / 0 | 0 / 0 / 1 | nobody |
| `pages.limit-half` | 5 | 5 / 6 / 7 | 0 / 0 / 0 | 0 | 0 / 0 / 1 | 0 / 1 / 1 | nobody |
| `pages.limit-plus` | 5 | 7 / 7 / 8 | 0 / 0 / 0 | 0 | 0 / 0 / 1 | 1 / 1 / 3 | nobody |
| `leak.plain` | 5 | 49 / 73 / 481 | 0.09 / 0.12 / 0.53 | 0 | 7 / 16 / 31 | 1 / 5 / 28 | hog 5× |
| `leak.limit-128` | 5 | 6 / 7 / 9 | 0 / 0 / 0 | 0 | 4 / 7 / 15 | 1 / 4 / 9 | hog 5× (5 at a limit of its own) |
| `leak.tgos` | 5 | 21 / 32 / 70 | 0.01 / 0.06 / 0.12 | 0 | 17 / 28 / 33 | 1 / 3 / 160 | hog 5× (2 at a limit of its own) |
| `no-swap.as-it-is` | 5 | 188 / 315 / 451 | 0.98 / 1.01 / 2.85 | 0 | 150 / 264 / 380 |  | hog 5× |
| `no-swap.tgos` | 5 | 172 / 179 / 253 | 0.88 / 1.01 / 1.49 | 0 | 107 / 161 / 178 |  | hog 5× (5 at a limit of its own) |
| `big-game.tgos-focus` | 5 | 35 / 129 / 285 | 0.02 / 0.36 / 1.34 | 0 | 3 / 80 / 366 |  | hog 5× (4 at a limit of its own) |
| `level.tgos` | 5 | 71 / 95 / 238 | 0.1 / 0.18 / 0.46 | 0 | 59 / 269 / 641 |  | hog 5× (5 at a limit of its own) |
| `tight.tgos` | 5 | 7 / 17 / 519 | 0 / 0 / 1.66 | 0 | 3 / 9 / 97 |  | nobody |
| `evening.tgos` | 5 | 7 / 48 / 233 | 0 / 0.03 / 0.22 | 0 | 9 / 127 / 185 | 20 / 32 / 86 | nobody |

On a whole TGOS the game lost 1.7, 0.2, 0.1 and 0.9 s with it, against 10.3, 3.5, 2.6 and 2.4 s ([whole-pc-8.txt](whole-pc-8.txt); two smaller limits ran beside it, `limit-half` and `limit-plus`).

**10. The limit counted again four times a second, with the mapped files** ([tried/limit-renewed.py](tried/limit-renewed.py), [bench-7/limit-renewed.jsonl](bench-7/limit-renewed.jsonl), where it is called `tgos`). Good in the small VM: 0.1 s in the middle in `files`, 1.7 s with the version before beside it. On a whole TGOS not always
([whole-pc-9.txt](whole-pc-9.txt)): 0.0, 0.1, 6.1 and 2.9 s, against 8.1, 2.4, 5.7 and 3.2 s. The kernel takes the game's files as readily as others there. A file that it has just taken is not mapped anymore, so with each of them the limit grew, and the program at the limit took the rest.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `files.limit-once` | 4 | 14 / 112.5 / 226 | 0 / 1.73 / 3.11 | 0 | 14 / 45 / 52 |  | hog 4× (4 at a limit of its own) |
| `files.limit-renewed` | 4 | 62 / 97 / 383 | 0.05 / 0.095 / 0.6 | 0 | 4 / 30 / 66 |  | hog 4× (4 at a limit of its own) |
| `pc.limit-renewed` | 4 | 15 / 35.5 / 116 | 0 / 0.02 / 0.41 | 0 | 40 / 41 / 44 |  | hog 4× (4 at a limit of its own) |
| `big-game.limit-renewed` | 4 | 14 / 194.5 / 508 | 0 / 0.315 / 0.96 | 0 | 25 / 29 / 42 |  | hog 4× (4 at a limit of its own) |
| `level.limit-renewed` | 4 | 8 / 11 / 60 | 0 / 0 / 0.16 | 0 | 3 / 32.5 / 51 |  | hog 4× (4 at a limit of its own) |
| `evening.limit-renewed` | 4 | 5 / 7 / 8 | 0 / 0 / 0 | 0 | 4 / 4 / 4 | 4 / 4.5 / 6 | nobody |
| `pages.limit-renewed` | 3 | 8 / 8 / 108 | 0 / 0 / 0.42 | 0 | 0 / 3 / 35 | 0 / 1 / 74 | nobody |
| `pages.limit-once` | 3 | 8 / 8 / 8 | 0 / 0 / 0 | 0 | 0 / 1 / 3 | 0 / 0 / 1 | nobody |
| `reads.limit-renewed` | 3 | 8 / 8 / 9 | 0 / 0 / 0 | 0 | 0 / 0 / 0 |  | browser 9× (9 at a limit of its own) |
| `reads.limit-once` | 3 | 362 / 407 / 1271 | 18.62 / 21.68 / 43.93 | 0 | 346 / 392 / 1114 | 1 / 1 / 3 | nobody |
| `leak.limit-renewed` | 3 | 57 / 91 / 167 | 0.12 / 0.19 / 0.21 | 0 | 18 / 65 / 294 | 0 / 19 / 227 | hog 3× (3 at a limit of its own) |
| `leak.limit-once` | 3 | 98 / 188 / 200 | 0.22 / 0.43 / 0.59 | 0 | 100 / 111 / 182 | 3 / 12 / 45 | hog 3× (1 at a limit of its own) |

**11. The same, with the largest number of files of the last minutes** ([tried/limit-largest.py](tried/limit-largest.py), [bench-7/limit-largest.jsonl](bench-7/limit-largest.jsonl), where it is called `tgos`, and [whole-pc-10.txt](whole-pc-10.txt)). Good on a whole TGOS as well: the game lost 0.3, 1.0, 0.1, 0.5 and 0.08 s, against 15.8, 2.7, 2.9, 1.9 and 3.9 s.

| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |
|---|---|---|---|---|---|---|---|
| `pc.as-it-is` | 5 | 423 / 497 / 738 | 1.6 / 1.92 / 4.31 | 513 | 1 / 34 / 89 |  | hog 5× |
| `pc.limit-largest` | 5 | 20 / 93 / 199 | 0 / 0.08 / 0.63 | 0 | 27 / 215 / 427 |  | hog 5× (5 at a limit of its own) |
| `files.as-it-is` | 5 | 756 / 846 / 972 | 5.17 / 5.55 / 6.44 | 677 | 51 / 71 / 373 |  | hog 5× |
| `files.limit-largest` | 5 | 195 / 430 / 982 | 0.43 / 1.41 / 1.71 | 0 | 16 / 107 / 423 |  | hog 5× (5 at a limit of its own) |
| `tight.as-it-is` | 5 | 18 / 56 / 133 | 0 / 0.16 / 0.53 | 1127 | 1 / 3 / 7 |  | nobody |
| `tight.limit-largest` | 5 | 73 / 266 / 335 | 0.16 / 0.48 / 0.72 | 0 | 3 / 11 / 21 |  | nobody |
| `too-large.as-it-is` | 5 | 203 / 590 / 807 | 1.71 / 2.67 / 5.72 | 2485 | 11 / 23 / 478 |  | nobody |
| `too-large.limit-largest` | 5 | 352 / 385 / 542 | 2.49 / 2.73 / 3.24 | 2584 | 3 / 20 / 372 |  | nobody; not held, too large, 5× |
| `shared.as-it-is` | 5 | 271 / 458 / 537 | 3.01 / 4.58 / 6.84 | 2062 | 18 / 31 / 84 |  | hog 5× |
| `shared.limit-largest` | 5 | 402 / 827 / 1906 | 3.94 / 4.58 / 6.1 | 2044 | 23 / 29 / 76 |  | hog 5×; not held, too large, 5× |
| `paused.as-it-is` | 5 | 0 / 24 / 181 | 0 / 0.01 / 0.16 | 1821 | 17 / 29 / 64 | 27 / 41 / 70 | nobody |
| `paused.limit-largest` | 5 | 16 / 30 / 59 | 0 / 0.01 / 0.08 | 1417 | 17 / 31 / 121 | 31 / 35 / 36 | nobody; not held, left open, 5× |

The sixth review then wrote a simulation of the kernel's numbers of its own and found shortages in which this version did the wrong thing. They are in the list below. The version in the image comes from there: of the files that are gone it counts the ones that the kernel took, and forgets them slowly. The first form of it took both from the numbers of the control groups.
A seventh review showed where these are wrong.

**12. The files read from the game's own processes** ([tried/files-by-process.py](tried/files-by-process.py), [bench-7/before-last.jsonl](bench-7/before-last.jsonl), where it is called `tgos`, and [whole-pc-11.txt](whole-pc-11.txt)). On a whole TGOS the game lost 0.3, 0.2, 0.3, 0.1, 0.4 and 0.03 s, against 6.6, 1.9, 5.4, 3.1, 5.0 and 2.0 s, at the first start of the game and at the second. In the small VM it left two things:
an eighth review found a level change that was taken for the kernel's work (below), and in `leak` the browser was ended in one of five rounds, eleven milliseconds after the leaking program ([vm-texts.txt](vm-texts.txt)), because at that moment both had come to the end of what was left.
(`crawl` in that file is the situation that is called `over` now. The run counted it as incomplete because the kernel ended an idle program first.)

**13. A second app has to wait** ([tried/before-the-last-check.py](tried/before-the-last-check.py), [bench-8/last-1.jsonl](bench-8/last-1.jsonl) to [last-5.jsonl](bench-8/last-5.jsonl), [whole-pc-12.txt](whole-pc-12.txt)). A second app gets a limit only when the first one's has not been enough for half a second, and a change of level is told from the kernel's work.
On a whole TGOS the game lost 0.05, 0.1, 0.2, 0.08, 0.2 and 0.0 s, against 8.8, 3.3, 3.3, 2.0, 2.1 and 1.8 s. The half second has a price in `reads`: without it the browser was ended in each of five rounds, and the game lost 0.0 s; with it in two of five, and the game stuttered in the others.
A last check of the program against made-up numbers ([simulation/](simulation/)) then found three rare cases: a third app got its limit without the half second; an app that had been ended still counted as the first one, so the limit for the next one came late and the game could lose up to 700 MiB of its files;
and what the kernel had taken from a process that has ended was still counted. Two reviews of the repairs found faults in the first two forms of the last one, both only for games with several processes. In the first ([tried/repairs-of-the-last-check.py](tried/repairs-of-the-last-check.py)) what a launcher had lost was still missed when the game itself had the most files: in 15 of 300 made-up cases a browser that fitted was ended.
In the second ([tried/as-measured-last.py](tried/as-measured-last.py)) a helper that maps the files of the game, and does not read them again, went on missing them: 18 of 300. In the version in the image it is none of 300 for both ([simulation/run.txt](simulation/run.txt)).
(The run with the first form was stopped when the fault was known; what it had measured by then is in [bench-8/repairs-of-the-last-check.jsonl](bench-8/repairs-of-the-last-check.jsonl). The last run in the small VM and [whole-pc-13.txt](whole-pc-13.txt) were made with the second. For a game with one process, as the stand-in is, the second and the one in the image are the same calculation: they did the same in each of 1,000 made-up shortages ([simulation/run.txt](simulation/run.txt)). [whole-pc-14.txt](whole-pc-14.txt) was made with the one that was in the image until step 14.)

**14. A game that does not fit, two accounts, and what no app has taken** (E-955, KI-566; [tried/before-e955.py](tried/before-e955.py) is the version before it). A later review found six cases. Two are repaired, in two more the journal now names the cause, and two are left out. Two more reviews then tried to break the repairs ([tried/no-limit-for-steam-e955.py](tried/no-limit-for-steam-e955.py) is the first form,
[tried/room-beside-files-e955.py](tried/room-beside-files-e955.py) the second): each found one that did harm, which is left out now, and the faults that they found in the others are repaired.
All numbers here are made-up ones ([simulation/run-e955.txt](simulation/run-e955.txt), which begins with the checksums of the programs):

- *The game stops fitting in the middle of a shortage.* It loads a level, or the graphics driver takes more. The program then called it not played, took the limit off the program that was filling the memory, and wrote "no game is played". Now the played games are known apart from the ones that are kept out of the swap, and limits are for the played ones.
  This also gives limits beside a game that was above the bound from the beginning, which had none before.

  | 100 made-up PCs each ([bound.py](simulation/bound.py)) | The game was ended, before / now | The program that ran away was ended, before / now | The game had less than half of its files, before / now |
  |---|---|---|---|
  | `crossing`: the game needs 100 to 500 MiB more in the middle of the shortage | 32 / 0 | 68 / 100 | 195.3 / 6.5 s |
  | `swinging`: the driver takes 60 to 300 MiB and gives them back, every four seconds | 3 / 0 | 97 / 100 | 30.6 / 6.0 s |
  | `large`: the game is above the bound all the time | 99 / 0 | 0 / 100 | 455.9 / 0.9 s |

  In `fits`, where a browser beside such a large game needs 0.4 to 0.95 of what is left, nobody was ended in 100, before and now. In 308 mixed shortages with a large game (`search.py … large`) the game was ended in 174 before and in 12 now, those 12 within a second of the moment without limits. No app was ended that fitted.
  There is a price: in 8 of the 308 an app was ended that lived without a limit, in two of them although nothing ran away. In three of the 8 nobody at all had been ended before.
  In the other review's own set ([review.py](simulation/review.py), 100 PCs of each kind), with a game that needs 1.0 to 1.8 times the bound and nothing that runs away, 16 apps were ended in 14 PCs and none before; the game was ended in 1 instead of 3, and it had less than half of its files for 0.9 s instead of 442.
  With a program that runs away as well the game was ended in 17 instead of 87, and 22 other apps instead of 2. When the game itself takes more and more, the change does little for it: it was ended in 75 instead of 79, and 51 other apps instead of 35. By the model's sum one of all these apps would have fitted, before and now.
  The model ends the game so often because a game above the bound is by far the largest program in it. In the small VM the program that ran away was larger, and the kernel ended that one (`shared`, step 11).
- *A need that swings around the bound.* Games that were let go come back when they need a 64th of the PC's memory less than the bound. In `swinging` the setting changed up to 22 times before and once now. A larger swing is followed as before, because the game does fit in turns.
  The price: a game just below the bound goes on using the swap after it was once above it, also when it was a second game that made the sum too large and has ended. In `near` of `review.py` up to 365 MiB of it lay there (the mean) instead of 93; the setting changed once instead of up to 22 times, and the game was ended in 17 instead of 18, other apps in 19 PCs instead of 15.
  The first form also let a game go that had only been paused for five minutes, and it said that "the games need 0 MiB" when no game was there. Both are repaired.
- *Two accounts that are logged in at once.* Each kept its own game out of the swap, 28 GiB together with a bound of 23.6. Now each takes off what the other one holds. Of two that both hold games the one whose folder sorts later gives way, so they do not take turns.
  That can be the game that was started first: a new one is small, is kept out of the swap at once, and does not count the other one from then on.
- *Memory that no app gives back or has.* When an app with a limit has ended and its shared memory is still in use, most likely files in `/tmp` or `/dev/shm`, the journal says which app it was and how much that is at least (what the kernel has moved into the swap by then is not counted, and with most of the files there nothing is said), also when a quick program was ended before the next look, a quarter of a second later.
  When the graphics driver has taken most of what went away, the journal says that once. Neither changes who gets a limit. An app that needs a little beside such files is still ended.

*Tried and left out:* room for the next app beside files that stay ([tried/room-beside-files-e955.py](tried/room-beside-files-e955.py)). An app got a limit only when it had taken 256 MiB since the files were left. In made-up shortages a browser that needed 120 to 240 MiB then lived, where it was ended in 4 of 90 to 35 of 98 without that rule, depending on how readily the kernel swaps such files. But the memory for it is not there: it is the game's files.
The next try of a program that writes to `/tmp` is the likely one, and each took 400 MiB of the game's files for good instead of 150. With 8 GB the game had none left after the second one, and in 40 made-up PCs in which the program was started again it had less than half of its files for 3,338 s instead of 755. In 7 of 1,257 made-up evenings the kernel ended a game that lived without the rule.
The unit test `test_a_program_that_writes_files_and_is_started_again_costs_the_game_little_each_time` holds this. A review found it; the numbers for the 40 PCs and the evenings are from its own model, which is not kept here.

*Tried and left out:* two of Steam's apps at once, of which one is a tool that takes memory without end ([tried/left-out-e955.py](tried/left-out-e955.py), [second.py](simulation/second.py)). When both do not fit together, both may go into the swap, and neither gets a limit. The version that was tried leaves out the one that has grown most, holds the other, and can limit the first.
It is good for that case: the tool got its limit in 92 of 100, and the game had less than half of its files for 80 s instead of 587. But a game that is started beside one that was left open in its menu grows most as well. The played game got the limit in 40 of 100 starts, and in 15 of 100 when it loaded a level, and about 1.6 times as much of it lay in the swap.
In the model it was ended there in 2 of 100 starts instead of 1. A limit on the game that is played is worse than the case, and nothing that the program reads tells the two apart. KDE gives the window in front a larger share of the processor, which could tell it; whether that reaches the group of a real game was not looked at.

*Also left out:* Steam's own group. At its limit the kernel ends the process with the most memory and score there, and that can be Steam's client, which a game can need. The first form gave such a group no limit. Then the shortage goes on, and the kernel chooses among all programs.
A game has 100 points less than the client there, a tenth of the memory and the swap together, so a game of more than about 3 GiB comes before a client of 0.85 GiB on a PC with 16 GB, and one of more than about 6 GiB with 32. In [steam.py](simulation/steam.py) the game was ended in 51 of 60 with that form and in none with the limit,
and it had less than half of its files for 552 s instead of 11. Another program that ran away got no limit either as long as Steam's group grew more. So the group gets its limit like any other app. (The model ends the whole group at its limit; the kernel ends one process.)
A better score for the client was not taken either: the processes that it starts inherit it, and at a limit it counts for a tenth of that limit only.

*And left out:* a rule against the price above, that other apps are ended when it is the game itself that takes more and more. An app got no limit while a game that does not fit grew by more than it ([tried/while-the-game-grows-e955.txt](tried/while-the-game-grows-e955.txt)).
In `leak` of `review.py` 43 other apps were ended instead of 51, but in `near` the game had less than half of its files for 19.7 s instead of 9.3. The gain is small, and the game pays for it.

## What the reviews changed

Eight reviews of the versions 5 to 12, a last check of the version 13 and two reviews of its repairs found faults. The ones that changed the program:

- The bound for a game was a fixed 60 % of the memory. It did not see the memory of a graphics driver that shares it, and it was too much for 8 GB and too little for 32. Now it is what remains beside the driver, with a fifth of the memory kept for the rest.
- A game that is kept out of the swap could have stopped the PC from going to sleep: an AMD card's memory is moved into the main memory first. Now the game may go into the swap for the sleep.
- KDE changes the game's share of the processor when another window comes to the front, and systemd then writes all settings of the group again, "max" for this one. The program looked every two seconds. Now it looks four times a second.
- A game that was only left open kept its memory while the programs in use were swapped. Now it is let go after five minutes, unless it is small.
- Steam had been given a better score for the kernel's choice, so that KDE's window manager and panel would have been ended before Steam's helpers. Now only the game's own processes have it, and the two parts of the desktop as well.
- The test on a whole TGOS passed when there was no shortage, and when the game stood still for 38 seconds. Now it checks both.
- The hook for the sleep was installed without the right to be executed. The build now stops in that case.

- The limit was for the app that grows fastest. Now it is for the one that has filled the memory, as long as it is still growing. An app that grew hours ago and is quiet hides nobody.
- The limit was counted once. When the kernel then moved other programs into the swap, or a program was closed, the app was ended although there was room. Now it is counted four times a second.
- One limit of a minute held for all apps, and stayed when gigabytes were free again. Now each has its own, and it goes as soon as there is room.
- A limit that the person had set for an app was overwritten. Now it stays.
- A leak of a few MiB each second never got a limit.
- One version let every app go on when the kernel ended one of its processes. KDE's notice "Memory Shortage Avoided" would not have come anymore, so that is for Steam and its games only ([D-282](../../../docs/decisions.md#d-282)).
- At the second start of a game its files counted for the group of the first start, which is gone, or for Steam. The program saw a game without files, so the limit was too high. Then it took the number for all of the person's apps and subtracted the other apps, which was wrong when Steam had
  another name or an app had been started before. Now it asks the game's processes how many files are mapped into their memory.
- The program ended with an error when the kernel had cut the name of a game's process in the middle of a letter outside of ASCII. systemd started it again each time, but the game was not protected in between.
- Shared memory that a game had mapped was taken for files that can be read again.
- After a change of level the files that the game had given back itself still counted, so an app was ended although it would have fitted.
- When a game unloaded a level but kept the addresses, or mapped another file in the place of the first, the files that it had given back were taken for files that the kernel had taken. Of 200 made-up level changes 35 ended a browser that fitted ([simulation/run.txt](simulation/run.txt)), and it happened with the image's kernel in a VM as well. Now it never counts
  more than the kernel has taken of all files in that time, and none of the 200 ends one.
- A leak of a few MiB each second got its limit and lost it again, without end, while the game's files went. Now a limit only goes when twice of what the app had grown by is left, and at least twice the smallest limit. A slower one got a new limit each minute and never reached it. Now a limit stays as long as nothing is left.
- A second app that took a little of the memory hid the one that filled it, and an app with a limit hid the next one.
- What the kernel had taken from a process that has ended still counted, or, after the first repair, what it had taken from a launcher beside the game. Now each process has its own number, what comes back to the process with the most files has come back for all of its game, and for each game the one with the most files counts, together with what it has lost.
- When the first app was ended while the program was looking, the next one could get the smallest limit, from numbers that were a moment old. Now it asks at that moment whether the first one is still there.
- An app that had been ended was still taken for the first one with a limit, so when the same program was started again and filled the memory a second time, its limit came late. A third app got its limit without the half second. Now both start anew.
- The test on a whole TGOS passed without any limit, and it did not look whether somebody had been ended in the part where nobody may be. Later it also passed with a limit that came far too early, when the program had failed and was started again, and when the game had lost 6 s in many short stops. Now it looks at the time that the game lost, too.

## What was not shown

- The changes of step 14 on a kernel. No VM and no PC has run them: limits beside a game that is above the bound (`too-large`, `shared`), two accounts with Switch user, the real Steam client in a group with a limit, a program that fills `/tmp`, and a graphics driver that takes memory.
  For the first one, and for whom the kernel ends in a group like Steam's, the case `a-shortage-beside-a-game-that-is-too-large` of [lab/edge-cases.py](../../../lab/edge-cases.py) is written **[UNTESTED]**. `a-program-takes-all-the-memory` has to run again as well, because the program is another one now. How the kernel chooses in a group was read in its source (`oom_badness`, `mem_cgroup_get_max`).
- No real game, no real PC, no real graphics driver. The stand-ins touch memory as a game does; they draw nothing.
- The driver's part in a sleep was read in the kernel's source, not seen: the VM has no such card. The VM shows that the hook runs, that the game is let go and that it is held again afterward.
- With a swap on a disk instead of zram nothing was measured.
- Files that a game has mapped and no longer needs count as in use. With a full swap an app could be ended although these could go. No stand-in does that.
- At the first moment in which the kernel takes memory back it can end a program although nearly all of the swap is free, and this change does not prevent that (KI-329). It is rare: 1 of 1,460 short and 1 of 332 longer rounds as shipped until 0.1.10, none of 3,170 short and 1 of 749 longer rounds with the game out of the swap. The last one ended **the game**
  (`big-game.plain-focus`, step 5, with 4,095 MiB of the swap free), the others the game and an idle program (`over`, above). With `memory.low` for the game it was 2 of 410 short and 4 of 15 longer rounds, each time the game. The longer rounds are the lines of `bench-1/` to `bench-8/`: on the first side all with the setting `as-it-is`, on the second all in which nothing of the game could go into the swap (`noswap`, `room…`, `plain`, `limit-…`, `tgos…`, without `too-large` and the rounds in which the program let the game go). The short rounds are counted in [bench-7/early-end.txt](bench-7/early-end.txt); each of them ends some seconds after the first shortage.
  On a whole TGOS it ended the program that takes the memory once in this way, with 4.4 GB of the swap free ([whole-pc-9.txt](whole-pc-9.txt), round 1).
- When nothing is left, the kernel ends the program that has the most memory. When that is the game, this change does not save it, unless another program is ended at its limit first. That is nearly always so, but not in round 2 above.
- When the kernel takes files while the game gives back some and reads new ones, the program can take one for the other. In 100 made-up level changes with 300 MiB of new files each second 20 browsers were ended that would have fitted ([simulation/run.txt](simulation/run.txt)). This is the one finding of the reviews that is not repaired.
- Of a game with several processes that use different files only those of the largest one count.
- A limit helps when the program that gets it is what is too much, and only while a program is growing. In `over` everything else already needs more than there is: the leak was ended at its limit after 17 to 19 s, when it had less than 20 MiB. The shortage stayed, and the game went on stuttering (10.3 s lost in 30).
  Without the change the kernel ended an idle program after a minute and a half, and the game lost 36.7 s in that round. In three rounds of `reads` nobody was growing anymore, so nobody got a limit that it reached, and the game stuttered for as long as we looked (KI-328).
- The first seconds of a shortage. The kernel takes files of the game as soon as it needs memory, and the limit comes only when less than a tenth of the swap is free. It shows most where the game's files were in the memory before the game started: in `second` the game still lost 1.2 to 4.7 s in the last two runs, against 4.5 to 20.6 s without the change (3.2 to 4.3 against 8.8 to 22.1 on the slowest machine of the runs before).
  On a whole TGOS such a second start lost 0.02 to 0.56 s. The VM is small, and the files are read again from its disk; how it is with a real game's many files is not known (KI-328).

## Files

| File | What it is |
|---|---|
| `bench-1/` to `bench-8/` | the results of [bench/memshort/run.py](../../../bench/memshort/run.py), one line of JSON for each VM; `table.py FILE` makes the tables above. GitHub's runs: 51190197537, 51199134703, 51210211400, 51218614357, 51230363145, 51235734780, 51238341765, 51245697074, 51245141115, 51252004286, 51257030875, 51265725426, 51268463150, 51282496567, 51291133171, 51293341927, 51305927030, 51325080360, 51341552447, 51371085964, 51380633118, 51401882436 |
| [whole-pc-1.txt](whole-pc-1.txt), [whole-pc-2.txt](whole-pc-2.txt) | a whole TGOS with the two versions of limits for every other program (home folders are shown as `~`) |
| [whole-pc-3.txt](whole-pc-3.txt), [whole-pc-4.txt](whole-pc-4.txt), [whole-pc-5.txt](whole-pc-5.txt) | with the game out of the swap and nothing else; the last one also with the two ready-made ways. Some checks of the case failed there: the case was too strict or too short, or the hook could not run (see above) |
| [whole-pc-6.txt](whole-pc-6.txt) | with the limit that came too late |
| [whole-pc-7.txt](whole-pc-7.txt), [whole-pc-8.txt](whole-pc-8.txt), [whole-pc-9.txt](whole-pc-9.txt), [whole-pc-10.txt](whole-pc-10.txt), [whole-pc-11.txt](whole-pc-11.txt), [whole-pc-12.txt](whole-pc-12.txt) | with the versions of the steps 8 to 13 |
| [whole-pc-13.txt](whole-pc-13.txt) | with the second form of the last repair (step 13). One check failed (above) |
| [whole-pc-14.txt](whole-pc-14.txt) | the last run, with the version before step 14. One check failed (above) |
| [vm-texts.txt](vm-texts.txt) | what the small VMs wrote themselves in the rounds that are named here: the memory of each part, second by second, and the kernel's lines. It is an excerpt of the jobs' logs |
| [simulation/](simulation/) | the program against made-up numbers of the kernel, without a VM: `run.sh`, its output with the version that ran in the VMs, `run.txt`, and with the one in the image, `run-e955.txt` |
| [tried/](tried/) | the versions that were left out, as they ran, one of them as its difference to the program in the image, and `before-e955.py`, the one that ran in the VMs last. Two of step 14 are named there |
| [service/](service/) | the unit's cases on the image's own systemd: `run.sh ROOT`, and the last output, `run.txt` |
