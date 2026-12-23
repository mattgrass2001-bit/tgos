# E-114: a benchmark harness for real games (frame times, shader stalls, boot time)

**Level: UNIT** for the harness and its parsers. **VIRTUAL, software-rendered** for the three runs against real MangoHud and
a real Vulkan program in a cloud container. **Nothing was run on a PC with a graphics card, and nothing on a real game.**
Everything about what the harness does on such a PC is **[UNTESTED]**.

The tool is [`bench/gameperf.py`](../../../bench/gameperf.py) (code in `bench/tgosbench/`), the rule and the instructions are in
[docs/game-performance-measurement.md](../../../docs/game-performance-measurement.md), the decision is
[D-054](../../../docs/decisions.md#d-054), the open points are KI-79. Date: 2026-12-15, a cloud container (Ubuntu 24.04, Python
3.13, MangoHud 0.6.9.1, vkcube on Mesa's lavapipe under Xvfb), the harness at the commit that carries this folder.

## What is in this folder

| File | What it is |
|---|---|
| [run.sh](run.sh) | Reruns all of it: `run.sh all|tests|crosscheck|captures|mutants` |
| [crosscheck.py](crosscheck.py), [crosscheck.txt](crosscheck.txt), [real-log/](real-log/) | A real MangoHud 0.6.9.1 log (5872 frames, vkcube) against MangoHud's own summary of it |
| [run-captures.sh](run-captures.sh), [captures/](captures/) | The harness driving real MangoHud and vkcube: A/B, A/A and cold against warm cache. The raw logs are in `captures/raw-logs.tar.xz` (`tar xJf raw-logs.tar.xz` inside `captures/` puts each CSV back into its run folder) |
| [mutants.py](mutants.py), [mutants.txt](mutants.txt) | The planted faults: one change of the code at a time, run against the unit tests |
| [review.md](review.md) | The independent review, what it found, and what was done about each finding |

## 1. Unit tests

`bench/tests/test_gameperf.py`: 99 tests, about 25 s. They use made-up logs, one real MangoHud log
(`bench/tests/fixtures/gameperf/mangohud-0.6.9.1-vkcube.csv`, 999 rows cut from the real one), real `systemd-analyze time`
output from the development PC and from a lab VM (copied from earlier records), and a stand-in for a game
(`fake_game.py`) that writes a MangoHud-style log, can exit, hang, ignore SIGTERM, leave children behind or log late. The
stand-in lets the tests start real processes, signal the harness itself (Ctrl-C and SIGTERM) and look at what is left.

## 2. The real log against MangoHud's own summary

[crosscheck.txt](crosscheck.txt): the harness recomputes the four numbers of MangoHud 0.6.9.1's `_summary.csv` from the log
and gets the same ones (Average FPS 1025.9, 1 % Min 626.4, 0.1 % Min 440.3; the 97th percentile 1433.3 against 1433.1). Those are
means of the `fps` column, which is 3.1 % above frames divided by time (995.2), the number the harness reports. The frame
times add up to 99.987 % of the log's time span, which is how the harness recognises a per-frame log.
MangoHud 0.7.2 and 0.8.x compute their summary otherwise (read in their source on 2026-12-15, not run; the document says how).

## 3. Real runs: MangoHud and vkcube, in a cloud container

[run-captures.sh](run-captures.sh) started vkcube (1280x720, immediate present, Mesa lavapipe, no GPU) through the harness
with `mangohud` as a wrapper: 5 runs of 4 s per group, warm-up 1 s, `--memory-max none` (a cloud container has no
`systemd-run --user`). The output: [captures/run-output.txt](captures/run-output.txt). Every group says **VIRTUAL,
software-rendered**: the numbers describe a software renderer in a container and say nothing about a player's PC.

| Run | Question | Result |
|---|---|---|
| [A/B](captures/ab/compare-A-B.md) | `LP_NUM_THREADS` 1 (A) against 4 (B): lavapipe with more threads should draw faster | Overall **better**, from one headline metric: the 1 % low went from 262.8 to 336.7 fps (+28.2 %, p 0.0079). The average went from 451.2 to 515.3 fps (+14.2 %) but with p 0.079 that is **not** a finding, and the harness says so. CPU load rose 46 % to 67 % (shown, not judged). |
| [A/A](captures/aa/compare-A-A2.md) | The same setup twice (`LP_NUM_THREADS=2`): the harness must not find a difference | **no difference found**; the averages differed by 7.8 % (p 0.15) and the 1 % lows by 5.1 % (p 0.44), which is what noise looks like here |
| [Cold against warm](captures/stalls/compare-cold-warm.md) | Do first-use hitches show on a cold shader cache? | **no difference found**: there was not one hitch in any of the 10 runs. The harness did show that the cold cache directories were used (15 files, 1.3 MB written by lavapipe in every cold run), so the cold runs were cold; vkcube compiles its shaders before the log starts and has none to stall on. |

What these runs show: the tool starts a real program under real MangoHud, finds the log, stops the program and its children,
reads the log, applies the verdict rule, writes the reports, and says what it did not show. They do **not** show that the
harness finds a shader stall: the stall detection is shown by the unit tests (a fake game that hitches on a cold cache), not by
a real game. A run made before the review fixes (not kept) gave the same words: A/B better from the 1 % low alone, A/A no difference.

## 4. Planted faults

[mutants.py](mutants.py) copies `bench/` to a temporary folder, changes the code in one place at a time (128 changes: a wrong
formula, a dropped check, a swapped order, a path that is not scrubbed, a cleanup that does not run) and runs the unit tests.
A change that no test notices is a missing test. Result, from [mutants.txt](mutants.txt): **all 128 changes were killed, none survived, none could not be applied (3 shards, the unchanged copy passed in each).**
The first 65 changes were run before the review: 58 were killed, 6 survived and 1 could not be applied; tests were added until
all 65 died. The review then found seven real changes of the code that the tests missed (the memory cap reaching the game, a
variant's variable over `--env`, a link in the cache root, the wrapper, the warm run's cache record, the grace period, p99.9
computed as p99), and the fixes for the other findings added more; each has its own planted fault in the list. A first run
of the extended list left 6 alive: three were pinned by new tests (a wrapper script that ends before its game has logged, a game
that closes itself just after its log, a log of no frames), one by a test of the check on its own (a variant label that leaves
the results folder, when the harness is called without its command line), one was rewritten (a second cleanup made the old form of
the change equivalent) and one was removed with the code it mutated (the phase of a group is always implied by its cache mode).
A later run left one alive (the harness's own `MANGOHUD` variables recorded as the caller's), now pinned. **One full run counted
nothing:** the three shards had been started with `&`, a background job ignores Ctrl-C, so the unchanged code failed the interrupt
test and every change "died" of that. The test now resets the signal, and `mutants.py` runs the unchanged copy first and stops
when it fails (a failing base is not a kill). The result above is from the run after that, on the final code.
**Not covered**, by the nature of the test (KI-79): what a real GPU, driver or game does, the real `systemd-run --user` cap, a
real `systemd-analyze` on a boot, timing on a loaded PC, MangoHud versions other than 0.6.9.1, the harness's memory with a very
chatty game (measured by hand: 600 MB of output, 17 MiB peak; no test), and the wording of the texts.

## 5. The independent review

[review.md](review.md): a reviewer who did not write the harness found 1 blocker (`systemd-detect-virt` exits 1 on a real
machine, so no PC could ever have been called PHYSICAL), 13 faults and some nits. All were fixed; each has a test that fails on
the old code and a planted fault that the test kills. The table in review.md names them. The reviewer also confirmed (by a
recomputation on 3000 random distributions) that the metrics are right, and measured 2.4 % false alarms on comparisons of
identical groups, below the 5 % that the verdict rule promises.

## 6. What this does not show

- Nothing on a PC with a graphics card, on a real game, on TGOS, or with Steam. The Steam launch line, `proton run`, `umu-run`,
  `wine` and `gamescope` as the command are **[UNTESTED]**.
- That the shader-cache variables are honoured by DXVK, vkd3d-proton, NVIDIA and Steam's own cache (Mesa was seen to).
- That `systemd-run --user --scope` caps memory on a TGOS PC (the limit is read back from the kernel before a run, or the harness
  refuses; it was tested with stand-ins for `systemd-run`).
- A boot recorded by `gameperf.py boot` on a real boot (the parser reads real `systemd-analyze` text from earlier records).
- That 5 runs find small effects. They do not: with 5 against 5 the smallest possible p is 0.0079, the verdict rule needs
  p below 0.0125 and a change above the run-to-run noise, so only large effects pass.
- Whether the hitch rule (3 times the median and at least 20 ms, events merged within 0.25 s) is the right definition of a stutter;
  it is the harness's own, and every group records it.
- That any default shipped before this (shader cache sizes, Wi-Fi powersave, and the others in docs/linux-annoyances.md) helps.

## 7. Rerun

```
evidence/fixes/gameperf-harness/run.sh tests        # 25 s
evidence/fixes/gameperf-harness/run.sh crosscheck   # seconds
evidence/fixes/gameperf-harness/run.sh captures     # 8 min; needs mangohud vulkan-tools xvfb mesa-vulkan-drivers
evidence/fixes/gameperf-harness/run.sh mutants      # about 12 min with three shards side by side
```
