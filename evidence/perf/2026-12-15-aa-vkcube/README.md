# A/A check of the game-performance harness on the development PC's Radeon, 2026-12-15 (E-128)

Level: **PHYSICAL**, not software-rendered, as the harness printed it in [A/report.md](A/report.md) and
[A2/report.md](A2/report.md). It is the first run of `bench/gameperf.py` on a PC with a graphics card. It is not a game,
and no monitor was connected, so it cannot show what a player sees.

Question: does the harness find a difference between two groups that are the same? It should not (an A/A check,
[game-performance-measurement.md](../../../docs/game-performance-measurement.md) section 3.3). The check also shows how much
the numbers vary from run to run on this PC, and whether the harness works there at all: the 8 GB cap, MangoHud 0.8.4's
log, the stop of each run and the setup record.

Variable: none. Groups `A` and `A2` have the same command, environment and settings; `compare` found no difference between
their configurations.

Commands: [run-aa.sh](run-aa.sh) (the run and the comparison, as typed); the comparison was then written again inside this
folder with `python3 ../../../bench/gameperf.py compare A A2 --variable "none: A/A, the same configuration twice" --write
compare-A-A2.md` (the same numbers; [compare-output.txt](compare-output.txt)). The run's output is in
[run-output.txt](run-output.txt).

Harness: `dev` at `dadb079` with the first version of this change's fix of the home-folder scrub. The run's `bench/` tree was
`e1a649be`. The fix was rewritten after the review (below); it changes how a home folder is written in text, not a number.

Games and tools: vkcube from `vulkan-tools` 1.4.350.0, MangoHud 0.8.4 (`terra-mangohud`), Mesa 26.3.1 (`mesa-vulkan-drivers`),
all from the installed image; read with `rpm -q` on the PC. The run's own files do not hold these versions: with the
harness's MangoHud settings, 0.8.4's log had an empty driver field and no version line, so the setup record has neither (see
"Not shown").

Machine (from the setup record in [A/group.json](A/group.json)): the development PC, TGOS 0.1.7
(`45.20261125-tgos.0.1.7`), started in Protected Gaming Mode (`tgos.mode=protected`), kernel 7.3.5-ogc3.1.fc45, Intel Core
Ultra 7 270K Plus (CPU governor `performance`), AMD Radeon RX 9070 XT (RADV GFX1201) on `amdgpu`, power profile
`tuned:throughput-performance-bazzite`, no virtualization.

Design: 6 runs per group, alternating (A A2 A2 A A A2 A2 A A A2 A2 A), each log 30 s long after a 5 s warm-up, the shader
cache as it was (`inherit`), the default cap of 8 GiB (`systemd-run --user --scope`, `MemoryMax=8G`, `MemorySwapMax=0`, the
limit read back from the kernel before the first run), MangoHud's frame limiter at 240 fps (`--fps-limit 240`). From
14:15:22 to 14:23:02 UTC.

## Conditions, and why the limiter

- **No input before the run.** KWin's idle notification (the watcher of E-127,
  [idle-watch.py](../../fixes/controller-activity/idle-watch.py)) fired after 3 minutes without input, from 14:06 to 14:09
  UTC, six minutes before the first run. Input during the runs was not watched, and the watcher's output was not kept.
- **No monitor connected.** A few minutes before the run, every DP and HDMI connector of both graphics cards read
  `disconnected` in `/sys/class/drm/*/status` (the Radeon's writeback connector, which is not a screen, reads `unknown`). The
  monitor was off, asleep or switched to another input; which of them was not checked. So nothing was shown, and there was no
  screen to wait for. The state during the runs was not read.
- **Two probes of 5 s, which decided the design.** Made before the run and not kept; made again the same way at 14:59 UTC,
  with every DP and HDMI connector again `disconnected`, and kept in [probes/](probes/) (the 13 MB log left out, its size in
  [log-sizes.txt](probes/log-sizes.txt)). With `--present_mode 2` (FIFO, vsync) vkcube drew 19.7 fps before and 19.8 fps
  again; what paced it at about 20 fps with no screen was not looked into. With immediate presentation and no limiter it drew
  28,989 fps before and 28,920 fps again, and MangoHud's log of those 5 s was 13.0 MB, so 12 runs of 30 s would have been near
  1 GB. So the run used immediate presentation with MangoHud's limiter at 240 fps: 7199 frames and 0.6 MB of log per run.
- **The lab VM of the release work ran the whole time** (`qemu-system-x86_64`, 4 virtual CPUs, 6 GiB, started before the
  first run and replaced only after the last; seen with `ps`, not kept). The 1-minute load average before each run was between
  2.27 and 2.95: 2.69 on average before the runs of `A` and 2.54 before those of `A2`, as the runs alternated.

## Result: **no difference found**

From [compare-A-A2.md](compare-A-A2.md) (A is group `A`, B is group `A2`):

| metric | A mean (sd, n) | B mean (sd, n) | change | p | verdict |
|---|---|---|---|---|---|
| **average fps** | 240.00 (0.00, 6) | 240.00 (0.00, 6) | +0.0 % | 0.1732 | no difference found |
| **1 % low fps** | 229.87 (0.81, 6) | 232.05 (2.33, 6) | +1.0 % | 0.0455 | no difference found |
| **hitches per minute** | 0.00 (0.00, 6) | 0.00 (0.00, 6) | - | 1.0000 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 6) | 0.00 (0.00, 6) | - | 1.0000 | no difference found |
| 0.1 % low fps | 225.40 (0.85, 6) | 227.76 (2.14, 6) | +1.1 % | 0.0260 | shown only |
| 1 % low fps (mean of worst 1 %) | 227.69 (0.86, 6) | 230.10 (2.42, 6) | +1.1 % | 0.0303 | shown only |
| p99 frame time, ms | 4.35 (0.02, 6) | 4.31 (0.04, 6) | -0.9 % | 0.0455 | shown only |
| slowest frame, ms | 4.71 (0.34, 6) | 4.49 (0.05, 6) | -4.7 % | 0.0216 | shown only |
| frame-to-frame change, ms | 0.07 (0.01, 6) | 0.06 (0.01, 6) | -18.1 % | 0.0281 | shown only |
| GPU load, % (MangoHud) | 7.83 (0.13, 6) | 7.66 (0.13, 6) | -2.1 % | 0.0476 | shown only |
| CPU load, % (MangoHud) | 6.74 (1.70, 6) | 6.98 (2.07, 6) | +3.5 % | 0.8052 | shown only |

What the numbers say:

- **Only the 1 % low could differ here.** The limiter fixes the average at 240.00, and no frame came near the hitch rule's
  floor of 20 ms (the slowest was 5.40 ms). So this A/A check tested the verdict on one headline metric.
- **The verdict rule held for it.** The 1 % low differed by 0.95 % with p 0.0455 (42 of the 924 ways to split 12 runs into two
  groups of 6). The rule asks for p at most 0.0125 (0.05 over 4 headline metrics) and a change larger than 2 % and than the
  larger run-to-run variation (1.01 % here). The change failed all three.
- **The rows without a verdict must not be read as findings.** Six of the seven have an uncorrected p below 0.05, in two
  groups that are the same:
  - The lows and the p99 differ mostly because of two runs of `A2` with a higher 1 % low (234.7 and 235.2 fps, at 14:16:39
    and 14:19:12 UTC). Without them their p is 0.11 to 0.18. The load average before those runs (2.64 and 2.70) was not
    different from the others.
  - The slowest frame's change is mostly the last run of `A` (5.40 ms); without it, `A` is still 1.9 % slower, p 0.039.
  - The frame-to-frame change and the GPU load were higher in `A` in most runs.
  - `A` had both the first and the last run of the session. The harness's order does that whenever the number of rounds is
    even. Without those two runs, no row without a verdict has p below 0.05; but the average's p falls from 0.17 to 0.019
    (a change of 0.001 %). Dropping runs after the fact moves p both ways, so none of this is a finding either.
  - MangoHud's CPU load rose from about 6 % to 7 to 11 % in the last four runs (two of each group).

  Why any of this happened is not known. It is the reason the harness judges only the headline rows, with a corrected
  threshold.
- **Run-to-run variation on this PC, in this setup:** 0.35 % (`A`) and 1.01 % (`A2`) for the 1 % low; none for the average,
  because the limiter fixes it. No hitch in any of the 12 runs.
- **The harness worked from start to finish on the PC:** each of the 12 runs was stopped because MangoHud had finished its
  log (SIGTERM to the group it started, `exit_code` -15); every log was per frame (coverage 0.99994 to 0.99996); the cap
  was applied and read back; the harness's own peak memory was 24.8 MiB and the largest child's 62.6 MiB.

## Three readings of the same logs

[crosscheck.py](crosscheck.py), output in [crosscheck.txt](crosscheck.txt), puts three numbers side by side for each run: the
harness's, MangoHud 0.8.4's own summary (`mangohud_summary.csv`), and a reading of the raw log written for this check
without the harness's code.

- The harness against MangoHud 0.8.4's summary: average fps the same to MangoHud's one decimal (240.0), 1 % low within
  0.02 %, 0.1 % low within 0.35 %.
  - In 0.8.4, "1% Min FPS" is close to the harness's `fps_1pct_low` (1000 divided by the 99th percentile frame time), as
    section 2 of the measurement document read it in the source of 0.8.1 and later.
  - "Average FPS" is frames over time, as in the harness. The mean of the log's `fps` column, the other definition that
    section 2 warns about, was 240.05 or more in 6 of the 12 runs, which MangoHud's one decimal would print as 240.1. It
    printed 240.0 in every run.
  - The 0.1 % low differs more because it rests on about 7 frames, where two ways of picking a rank give different frames.
- The harness against the separate reading of the log: the same to 6 decimal places, for all 12 runs.

## Found before the run, and fixed

Running the harness's unit tests on this PC (`bench/tests/test_gameperf.py`, on `dev` at `dadb079`) failed 3 of 99 tests that
pass in GitHub's CI. Both causes come from how the session is set up on TGOS: Fedora Atomic's `/home` link and Bazzite's
Steam package.

1. **A home folder written as `/var~`.** On TGOS `/home` is a link to `/var/home`, so `HOME` is `/home/NAME` and a resolved
   path is `/var/home/NAME/...`. The scrub replaced `/home/NAME` inside it and wrote `/var~/...`; no name was left, but the
   path was wrong. `display_path` resolves the path first, so every report path below the home would have looked like that.
2. **A test that read the PC's own session.** `/etc/profile.d/steam.sh` (from the `steam` package that Bazzite ships) sets
   `SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS=0` in every session. The harness records such a variable as inherited, as it should (it
   is in this run's [group.json](A/group.json)), but `test_execute_alternating_variants_end_to_end` expected none. The tests'
   autouse fixture now removes every variable the harness watches before each test.

The fix of (1) took three tries; the two reviews below found what was wrong with the first two. The fix
(`bench/tgosbench/setup_info.py`) is one pattern and one pass from left to right: `HOME` and its resolved form first, the
longer first, then the usual homes (`/var/home`, `/home`, `/Users`). A path is replaced only from where it starts. `HOME` takes
the rest of a name that goes on after it (`HOME-games`, `HOME.old`), but not a full stop that ends a sentence; a home's name
may hold a quote or a bracket, and punctuation right after a path stays. The first review also found that `display_path`
(`bench/tgosbench/gpreport.py`), run from `/` or `/home`, wrote `home/NAME/...` as a relative path; that was there before this
change. It now writes the scrubbed absolute path whenever the scrub changes the path but not the current folder, which covers
other people's homes and `/run/media` too.

Tests: `test_scrub_and_display_path_with_a_home_behind_a_link`, `test_scrub_removes_a_whole_home_in_one_pass` (with `realpath`
as on TGOS and as on a machine where `/home` is a plain folder), `test_display_path_from_a_folder_above_the_home` and
`test_scrub_with_a_home_that_resolves_to_its_own_parent`. On `dev`'s code 5 tests fail on this PC (three of the new ones and
two older ones); on the second try 2 fail. Planted faults S06 to S06i, R05 and R06 in
[mutants.py](../../fixes/gameperf-harness/mutants.py) undo each part. A full run of the planted faults on the first try had
S06c survive on this PC, because here `realpath` already hid the order; the tests now run both layouts.
[mutants.txt](mutants.txt) is the full run on the final code: **138 of 138 killed**, none survived, none could not be applied
(the 128 of E-114 with S06 and R03 changed to the new lines, and S06b to S06i, R05 and R06).

## Independent review

Two rounds, by reviewers who did not write this change; a skeptic checked each finding. Every finding, its verdict and what
was done is in [review.md](review.md).

- **First round** (three reviewers: the code fix, the numbers against the raw logs with their own code, the method and the
  wording): 21 findings confirmed, 1 refuted. The serious one: **the packed raw logs carried the PC's local account name** as
  owner and group in each of the 12 tar headers, and the branch had been pushed. The archive is rebuilt with
  `tar --owner=0 --group=0 --numeric-owner --mtime=... --sort=name`; its 12 logs are the same bytes, and no header or byte of
  it holds the name. The branch was then squashed and force-pushed, so that no commit on it keeps the old archive; GitHub
  keeps the old commits, reachable only by their ids, until it removes them.
- **Second round** (two reviewers: the fixes in the code; the record and the archive): 16 findings, all confirmed. A full
  stop after `HOME` still left a nested home's name; a home's name with punctuation inside lost only part; `display_path` still
  named other people's homes; the record said the branch was squashed before it was; and it blamed MangoHud for the missing
  driver and version line, when the harness never asks MangoHud for its versioned log. All fixed or corrected.

## Not shown

- **A game.** vkcube draws one cube; it says nothing about how a game runs. No Steam launch, no Proton, no Wine.
- **A screen.** No monitor was connected, so nothing was composited or shown, and nothing waited for a screen's refresh.
  A run with a monitor, and with vsync, may vary more or less.
- **How much the average fps varies.** The limiter fixed it; the uncapped rate (about 29,000 fps) makes logs too large to keep.
  A game at a normal frame rate does not have that problem.
- **That the noise seen here holds for another program, another day or a quiet PC** (the lab VM was running). A comparison of
  a real change needs its own A/A check first, with the same program and scene.
- **A change of driver or MangoHud.** With the harness's MangoHud settings, 0.8.4's log names neither, so two groups made
  before and after a Mesa update on the same image version would look comparable to `compare`. Write such versions down with
  `--setting`. MangoHud's `log_versioning` option may add a version line; that is [UNTESTED].
- Shader-compile stalls (`--cache cold+warm`), a boot record (`gameperf.py boot`), an A/B comparison with an expected
  difference, and whether the cap stops a program that needs more than 8 GiB.

## Decision

The harness works on this PC with the image's MangoHud, and its verdict rule did not report a difference between two
equal groups. Nothing in the image changes because of this. KI-79 is narrowed: the harness has run on a PC with a graphics
card and on TGOS, the 8 GB cap is applied there, and MangoHud 0.8.4's log and summary were read; a real game, a run with a
monitor, Steam's launch options and the cold cache on a GPU remain. Row E-128 in [DEVELOPMENT.md](../../../DEVELOPMENT.md).

## Files

| File | What it is |
|---|---|
| `A/`, `A2/` | The two groups as the harness wrote them: `group.json` (design and setup), `summary.json`, `report.md`, and `runs/run-NN/` with `run.json` and MangoHud's `mangohud_summary.csv` |
| [raw-logs.tar.xz](raw-logs.tar.xz) | The 12 raw MangoHud logs (7.5 MB unpacked). `tar xJf raw-logs.tar.xz` in this folder puts each `mangohud.csv` back into its run folder |
| [compare-A-A2.md](compare-A-A2.md), `compare-A-A2.json` | The comparison |
| [crosscheck.py](crosscheck.py), [crosscheck.txt](crosscheck.txt) | The three readings |
| [run-aa.sh](run-aa.sh), [run-output.txt](run-output.txt), [compare-output.txt](compare-output.txt) | The commands and what they printed |
| [probes/](probes/) | The two 5 s probes made again: `connectors.txt` (the DRM connectors' state), `probe-output.txt`, the two groups, `log-sizes.txt` |
| [mutants.txt](mutants.txt) | All planted faults of the harness, run on the final code |
| [review.md](review.md) | Both review rounds: every finding, its verdict, and what was done |

`tools/redact.py` found nothing to change in this folder, and the archive's headers hold no name; the run files hold no user
name, host name or home path. The output tail in each `run.json` holds the PC's local clock times as MangoHud printed them.
