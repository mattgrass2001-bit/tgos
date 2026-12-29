# Updates while a game is played (E-1125 to E-1127)

2026-12-29. The faults are [KI-740 and KI-741](../../docs/known-issues.md), the decisions [D-433](../../docs/decisions.md#d-433) and [D-434](../../docs/decisions.md#d-434).

## What happens without the change

`uupd.timer` starts the daily update at 4 a.m. A PC that was off then makes up for it within a quarter of an hour after its start, which is when many people begin to play. The updater, `uupd` 1.5.10, leaves an update
out on a metered connection, with less than 20 % in the battery, a load above 50 % of the processor, more than 90 % of the memory in use, or more than 700,000 bytes a second on the network (the limits as `uupd config-dump` prints them in the image). A game that stays below them does not hold the update back.

Work in the background also has the same share of the processor as all of the person's programs together. systemd shares the processor between `system.slice` and `user.slice` first, 100 to 100, and `Nice=` counts only inside each of them.

## The wait, with the image's own systemd (UNIT, E-1125)

[`game.sh`](../fixes/real-systemd/game.sh) runs the image's systemd 262 with the real units, drop-ins and `tgos-update-may-start`. Stand-ins: the update command, the game (a busy loop in a control group with the name that Steam gives its games), and shorter times (4 seconds for ten minutes, 10 seconds for an hour).
[Output](real-systemd.txt):

- **A, B:** while the game is played no update and no Homebrew run starts. After its end there is one try, in `tgosbackground.slice`.
- **C:** a game that is only left open holds nothing back: the update starts after a minute of looks (shortened).
- **D:** the network is busy after the game: the updater refuses by itself, and the hourly tries go on as before.
- **E:** three days after the first run that was left out the update starts beside the game. The updater finds the PC busy at first, and it is tried again each hour, still beside the game, until it works.
- **F:** `uupd.timer` is switched off while the update waits: nothing starts from then on.
- **G:** `uupd.service` is masked while the update waits: the unit that tries again leaves it out and does not fail.
- **H:** the run is stopped while the program looks for a game. The commands after it are told `signal` and no exit code, and treat it as one that was left out.
- **I:** the program is gone, has a mistake in it, or is killed: the update starts.

`uupd-manual.service` is loaded in the script as on a real PC, where `ublue-update.target` names it. The first form of Homebrew's unit was tried without that and seemed to work. systemd gives a unit in `OnSuccess=` the result of the run before (`MONITOR_SERVICE_RESULT`) only when a single loaded unit can have started it, so with both updaters loaded Homebrew's update ran beside the game
again. It is a template now, one unit for each updater.

One thing showed only here: systemd runs `ExecStopPost=` and starts the units in `OnSuccess=` also for a run that `ExecCondition=` left out. In the first trial Homebrew's update ran beside the game every ten minutes for that reason. The programs behind these lines ask for the result `exec-condition`.

`tests/test_updates_and_games.py` has the rules one by one: what counts as a game, the three days, a damaged note, a clock that went back.

## The share of the processor (UNIT, E-1126)

[`share.py`](share.py) on a virtual machine with 4 cores and Linux 6.18, 10 seconds for each line ([output](share.txt)). That machine has the older form of control groups, in which the same shares have another name (`cpu.shares`, 1024 for 100). The "game" needs 6 ms on each core for a frame and waits for the slowest one. The "update" computes checksums without a pause.

| A game that takes the whole processor, beside | Share of the update | Frames a second | 99 % of the frames took less than |
|---|---|---|---|
| nothing | | 156 | 8 ms |
| an update on 4 cores | 100 to 100, as before | 68 | 20 ms |
| | 100 to 10 | 123 | 12 ms |
| | **100 to 5** | **137** | **11 ms** |
| | 100 to 2 | 144 | 12 ms |
| an update on 1 core | 100 to 100, as before | 53 | 21 ms |
| | 100 to 10 | 117 | 12 ms |
| | **100 to 5** | **134** | **11 ms** |
| | 100 to 2 | 141 | 16 ms |

A game with a limit of 60 frames a second that needs a third of the processor kept its 58 to 59 frames beside an update on 4 cores in each case. Beside one on a single core it had 53 with the share of before, and 58 with each of the small ones. The mean frame took 11 to 18 ms with the share of before, and 6.5 to 7.5 ms with
the small ones.

A smaller share is not simply better. Work in the background can hold a lock of the file system, and who needs that lock waits for as long as the work does not run. So the second table of the output has a piece of work of 5 ms beside programs that take all four cores:

| Share | On average | 99 % took less than | The longest |
|---|---|---|---|
| 100 to 100 | 6 ms | 9 ms | 14 ms |
| 100 to 10 | 14 ms | 21 ms | 21 ms |
| **100 to 5** | 25 ms | 49 ms | 53 ms |
| 100 to 2 | 40 ms | 97 ms | 101 ms |

5 is the middle of the two: from 2 to 5 the game loses 5 % of its frames, and the longest wait is half as long. Each line was measured once. The single longest frame depends on chance, so nothing was chosen by that column.

**The share depends on the cores.** Linux divides the weight of a group among the cores on which it runs, so what a single thread of an update gets of its own core grows with the number of cores that the game fills. `share.py 10 --cores` (@@CORESTXT@@):

@@CORES@@

That fits a share of w / (w + 100 / n), with w the weight and n the busy cores. By the same rule it would be 29 % for 8 cores and 44 % for 16. No machine with so many was measured.

## In a whole virtual PC (E-1127)

`lab/edge-cases.py a-game-is-played-when-the-daily-update-comes`. @@E1127README@@

## What was not shown

No real game was played, on no real PC. The measurement has no graphics card, no disk and no network in it. How much an update's download disturbs an online game, and what its writing does to a game that loads from the same disk, was not measured. For both the wait is the answer, not the share.
