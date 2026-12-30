# Measuring game performance, and keeping the results as evidence

This is the rule and the tool for every change that is meant to make games run better, start faster or stutter less. The
tool is [`bench/gameperf.py`](../bench/gameperf.py). A second one, [`bench/screenpace.py`](../bench/screenpace.py), looks at how
the pictures reach the screen ([section 9](#9-do-the-pictures-reach-the-screen-evenly)). Both are made for real games on a real PC.
A third, [`bench/tgosbench/vksparse.py`](../bench/tgosbench/vksparse.py), needs no game: it moves pages of sparse memory while the card works
([section 10](#10-does-moving-pages-of-sparse-memory-hold-up-the-card); UNIT, never run on a graphics card).
The older M7 bench ([performance.md](performance.md)) compares TGOS's two modes in lab VMs.

**Level of this work:** the harness and its parsers are **UNIT** (made-up logs, one real MangoHud log, a stand-in for a
game; E-114). It has been run against real MangoHud and a real Vulkan program in a cloud container with a software renderer
(**VIRTUAL, software-rendered**), where it worked from start to finish. On 2026-12-15 it ran on the development PC's Radeon
under TGOS 0.1.7 (**PHYSICAL**, E-128, [record](../evidence/perf/2026-12-15-aa-vkcube/README.md)): an A/A check with vkcube,
no monitor connected, MangoHud's limiter at 240 fps. It worked from start to finish there too, with the 8 GB cap and
MangoHud 0.8.4, and found no difference between the two equal groups. It has **not been run on a real game, with a monitor,
or through Steam**. Everything below that says what a command does with a game is **[UNTESTED]** until a record in
`evidence/perf/` says otherwise.

## 1. The rule

**No tuning change without a measurement.** A change counts as tuning when it is made to improve how games run: a kernel
parameter, a sysctl, a power or CPU setting, a shader-cache size, an environment variable for games, a launch wrapper, a
driver option. It lands on `dev` only together with a record that has these parts:

1. **One question and one variable.** "Does `X` raise the 1 % low of scene `S`?" One thing differs between the two groups.
2. **At least 5 runs of each, alternating** (A B B A A B ...), in one sitting. The harness does the alternating for
   environment variables (`--variant`). A system setting that needs a restart or root is measured in two sessions: say so,
   repeat in the order B A A B, and see whether the result holds.
3. **A verdict from `gameperf.py compare`**: `better` on at least one headline metric and `worse` on none. `no difference
   found` is a result too, and it is recorded: it says the change is not worth its cost. `too few runs`, `not comparable`
   and `cold not proven` are not results.
4. **The level, from the harness.** A change that is claimed to help players needs a record the harness calls PHYSICAL and
   not software-rendered, made with a monitor connected and the game's own presentation mode. A VIRTUAL or
   software-rendered record can show that the harness works or that something on the CPU side changed, and so can a PHYSICAL
   one with no monitor connected (the harness cannot tell; E-128 was such a run): none of them shows what a player sees.
5. **What was not shown**, in the record's own words.

A change that is a fix for something else (a crash, a security gap) and is not meant to speed anything up needs the
measurement only to show that it does not make games slower: the same rule, with `no difference found` as the wanted result.

Changes that were made before this rule, in [linux-annoyances.md](linux-annoyances.md) and elsewhere, were not measured.
They stay "not shown to help" until a record of this kind exists. This document is how to make one.

## 2. What is measured

**Frame times.** MangoHud writes one row per presented frame (`log_interval=0`): the frame's time in milliseconds and the time
since the log started. The harness reads the log by column name (MangoHud 0.6.9.1 and the current source differ in their
columns) and computes:

- `avg_fps`: frames divided by the time they took (1000 divided by the mean frame time). MangoHud's own `_summary.csv` has
  its own numbers, and **how it makes them depends on the version**. In 0.6.9.1 (the real log in the evidence) its "Average
  FPS" is the mean of the `fps` column, and its "1% Min FPS" and "0.1% Min FPS" are the mean `fps` of the slowest 1 % and
  0.1 % of frames. A mean of rates is higher than the rate (3.1 % on that log: 1025.9 against 995.2). The harness reproduces
  those three numbers to 0.1 fps from the same log ([crosscheck.txt](../evidence/fixes/gameperf-harness/crosscheck.txt)), so
  its reading of the file is right, and then reports frames over time. In 0.7.2 (source read, not run) "Average FPS" is 1000
  divided by the mean frame time, as here, and "1% Min FPS" is 1000 divided by the mean frame time of the slowest 1 % (the
  harness's `fps_1pct_low_mean`); from 0.8.1 the percentiles come from another class that takes 1000 divided by the frame time
  at a rank of the sorted list (close to `fps_1pct_low`). The base lists of TGOS 0.1.7 and 0.1.8 both hold `terra-mangohud` 0.8.4 for 64 and 32 bits
  ([0.1.8 list](../evidence/M4/0.1.8/base/logs/compare/rpm-new-desktop.txt)), so a TGOS PC has the 0.8.x definition unless the person installed another MangoHud (a package-list fact, not read on a PC). The definition above was read in the source of other 0.8.x versions (the lab has 0.8.3). 0.8.4 was run on the development PC
  (E-128): its "1% Min FPS" came within 0.02 % of the harness's `fps_1pct_low`, and its "Average FPS" is frames over time
  ([crosscheck.txt](../evidence/perf/2026-12-15-aa-vkcube/crosscheck.txt)). So do not compare a number from the harness with one from MangoHud's
  summary file or from a review site's chart without knowing the version and the definition.
- `fps_1pct_low` and `fps_0_1pct_low`: 1000 divided by the 99th and the 99.9th percentile frame time (linear interpolation, as
  `bench/guest/latency.py`). `fps_1pct_low_mean` is the other common definition, 1000 divided by the mean frame time of the
  slowest 1 % of frames (2.0 % below MangoHud's "1% Min FPS" on that log); it is shown, not used for a verdict.
- **Hitches.** A frame is a hitch when it takes at least 3 times the median frame and at least 20 ms (so a 4 ms game is not
  flagged for 15 ms frames, which nobody sees). Hitch frames less than 0.25 s apart are one **event**. `hitch_events_per_min`
  counts events; `time_lost_pct` is the time the hitch frames took beyond the median, as a share of the whole log; the
  worst ten events are listed with their time in each run's `run.json` (`worst_hitches`), not in the report. These three numbers are the harness's own definitions, written into every
  group (`design.hitch_rule`); they are not a standard.
- **Is it really per frame?** The frame times of a per-frame log add up to the wall-clock span of the log. `coverage` is that
  ratio. If it is not within 3 % of 1 (a log made with `log_interval` above 0 has one row per sampling tick, not per frame),
  the run says so, and its percentiles describe samples. A log with fewer than 300 frames, or with a frame of over a second
  (a loading screen), gets a warning too.
- **Which runs count.** A run is left out of a comparison, with its reason in the report, when it has no log, no frames,
  fewer than 300 frames, is not a per-frame log, or covers less than 90 % of the time that was asked for (the game ended
  early). A boot that systemd had not finished is left out too. A left-out run stays in the folder; `compare` lists it; and
  five runs with one left out are four, which is `too few runs`.

**Shader-compile stalls.** A stall is a hitch that is there on the first run of a scene and gone on the second. The harness
makes the first run honest: `--cache cold+warm` gives every cold run a new, empty cache directory for Mesa
(`MESA_SHADER_CACHE_DIR`), DXVK (`DXVK_STATE_CACHE_PATH`), vkd3d-proton (`VKD3D_SHADER_CACHE_PATH`) and NVIDIA
(`__GL_SHADER_DISK_CACHE_PATH`), then runs the scene again at once with the cache that the cold run filled. After each run it
counts the files and bytes in the directories. **A cold run is only called cold when the directories were filled.** If they
stayed empty, the game or the driver did not use them (Steam may set cache paths of its own for a game it starts, and a driver
may ignore a variable), `gameperf.py stalls` says `cold not proven`, and gives no verdict. The files are counted after the
run, not when each was written, and another cache (the game's own, Steam's) may still have been warm: the count shows that
the stack used these directories, not that nothing else was cached. A cache that the person cleared by hand
(`--cache-state cold-by-hand`) cannot be proven cold at all. `stalls` takes the cold group as A and the warm group as B, in that
order, and refuses anything else. The comparison itself is the same test as for
frame times, on `hitch_events_per_min`, `time_lost_pct` and the second of the last hitch. It shows that first-use work costs
hitches; it cannot say whether that work was shader compiling, loading or streaming.
Keep `--warmup` small for these runs (the harness's minimum is 1 s): the log must cover the time in which the shaders are built.

**Boot time.** `gameperf.py boot` reads the boot that is running now: `systemd-analyze time` (firmware, loader, kernel, initrd,
userspace, and the time until the target), the slowest units, the critical chain, failed units, and the same setup record. It
never restarts anything; the person restarts and runs it again. One record per boot (a boot that is recorded already is
refused), and one setup per group (a boot after a kernel or image change goes into another group). **The first boot after an
update or an installation does extra work: record it with `--boot-kind first-after-update` into its own group and leave it
out.** systemd measures from the kernel's start, and from the firmware and loader only where the boot loader reports them
(GRUB does not, the real PC's record has them: [system.txt](../evidence/physical/first-start-2026-12-10/system.txt)); the time
until the person has picked an entry or typed a password is not in it.

## 3. Running it

Everything runs from a checkout (`python3 bench/gameperf.py ...`), with the standard library only. Run it as the person who
plays, not as root. It needs MangoHud (`mangohud` on the path, or its Vulkan layer): [performance.md](performance.md) §2.3
describes the protocol it implements, and `bench/guest/provision.sh --check` lists the lab's tools.

### 3.1 A game that Steam starts

```
python3 bench/gameperf.py launch-options --seconds 60 --warmup 10
```

prints one line for the game's Steam launch options, `MANGOHUD=1 MANGOHUD_CONFIG=... mangohud %command%` (it makes the folder
for the logs, and quotes the value for a folder with a space). `--warmup` counts from the moment MangoHud is loaded into the
game, which is the start of the process, not the first picture: a game that needs 40 s to reach its scene needs a warm-up of
more than 40 s, or the log starts in the loading screen (that run is then flagged by its 1 s frame, or left out if it is
short). Paste the line, start the game, and play **the same scene** every time: the game's own benchmark mode or a replay. Anything a person plays by hand is
a different scene every time and says little. Undo the launch option afterward. Then, on the PC that made the logs:

```
python3 bench/gameperf.py analyze --name NAME --scene "what is on screen" --this-machine \
    --setting resolution=2560x1440 --setting vsync=off --setting preset=high  ~/gameperf-capture/*.csv
```

Each log becomes one run in `gameperf-results/NAME/main/`; `--label A` and `--label B` make two groups for a comparison
(each with its own set of logs, taken in alternating order by hand). `--setting KEY=VALUE` records what the harness cannot see (screen mode,
frame limiter, the game's quality settings, its version). Two groups with different settings are not comparable. Use
`--cache-state` for what the shader cache was (for example `cold-by-hand` after the person deleted the game's own cache
folder; the harness never deletes a cache it did not make).

### 3.2 A command the harness starts

```
python3 bench/gameperf.py run --name NAME --scene "..." --runs 5 --seconds 60 --warmup 10 \
    --variant A: --variant B:RADV_PERFTEST=gpl -- COMMAND ARGS
```

starts the command in its own process group (through `mangohud`, when that exists), waits until MangoHud has written its log,
stops that group (SIGTERM, then SIGKILL after 10 s), and starts the next run. It stops only what it started. `--variant`
alternates variants and reverses the order every second round (A B B A ...). With an even number of rounds the first variant
has both the first and the last run of the session; with an odd number each variant has one end. In E-128 both ends looked
different from the middle; the cause was not found. `--cache cold+warm` is the stall test (§2). `--env KEY=VALUE`
is set for every run; a variant's own value wins over it. `--name` and a variant's label may use letters, digits, `_`, `.` and
`-` only (they become folder names), and a name that holds runs from an earlier session is refused: use another name. A run
stops the game and removes its temporary folders and cold caches when it is interrupted (Ctrl-C or SIGTERM; exit code 130);
runs that had finished are kept. It removes `MANGOHUD_FPS_LIMIT` from the game's environment (MangoHud applies it even when a config is
given) and says so in the group; `--fps-limit N` sets a limiter on purpose. A native game is a command; `proton run`, `umu-run`,
`wine` and `gamescope -- ...` should be, and none of them has been tried (**[UNTESTED]**). A launcher that starts the game and
exits is handled (the harness stops the whole group it started), a game that writes several logs gets its largest one used and a
note. A game that Steam must start is §3.1.

### 3.3 Comparing

```
python3 bench/gameperf.py compare gameperf-results/NAME/A gameperf-results/NAME/B \
    --vary env:RADV_PERFTEST --variable "RADV_PERFTEST=gpl" --write compare.md
python3 bench/gameperf.py stalls  gameperf-results/NAME/main-cold gameperf-results/NAME/main-warm
python3 bench/gameperf.py compare gameperf-results/bootA gameperf-results/bootB --vary setting:change
```

`compare` first checks that the two groups are the same in everything but the variable: scene, design (length, warm-up,
cache, memory cap), declared settings, the game's environment, the caller's `DXVK_`/`MESA_`/`RADV_`/`PROTON_` variables, and the
setup record (image version, kernel, kernel parameters by hash, CPU governor and driver, GPU and driver, power profile,
virtualization), the command line, and what MangoHud's own system line says (GPU, driver, MangoHud version, where the log
holds them: with the harness's MangoHud settings, 0.8.4's log held no driver and no version, so on TGOS only the image
version tells a driver update apart; E-128).
Anything else that
differs makes it say **NOT COMPARABLE** and judge nothing (exit code 3). Logs that were analyzed away from their machine
(no `--this-machine`) have no setup record: `compare` then asks for `--vary setup:unrecorded`, which is the person saying that
they know the machine is not recorded, and the level stays UNKNOWN. `--vary KEY`
declares a difference that is the point (`--vary env:` allows every environment variable). Two groups of the same
configuration are an A/A comparison, a check of the noise; run one before trusting a small difference.

The verdict rule is in the report: both groups have at least 5 runs; p is at most 0.05 divided by the number of headline
metrics (4 for frame times, 3 for stalls and boots; the p-value is an exact permutation test of the difference of the means,
which needs no assumption about the shape of the data, and with 4 runs against 4 the smallest possible p is 0.029, so 4 runs can
never pass; above 11 runs against 11 the p-value is made from 100,000 random relabelings with a fixed seed, and the report marks it
with a star); and the change is larger than the larger run-to-run coefficient of variation and larger than 2 %. The headline
metrics are `avg_fps`, `fps_1pct_low`, `hitch_events_per_min` and `time_lost_pct`; the other rows are shown without a verdict.
`mixed` means one headline got better and another worse: that is not a result for the change either.

### 3.4 The 8 GB rule

The standing rule is that work run on the development PC stays within 8 GB of memory. For the harness that means two things.
Its own footprint is small and measured: every run records `peak_rss_mib` (the harness's peak, and the largest child's peak so
far) in `run.json`. And the command it starts is capped: by default `--memory-max 8G` (a unit is required: `8` alone is refused,
and G is GiB) wraps it in `systemd-run --user --scope -p MemoryMax=8G -p MemorySwapMax=0`. Before the first run the harness
starts a trial scope and reads the limit back from the kernel; a limit that is not the one asked for is a refusal. If the machine
already limits the harness's own cgroup to 8 GiB or less (the lab's container), no wrapper is used. A cgroup's limit counts the
page cache of the files the game reads too (the kernel gives that back first, so a cap this small may slow the game's reads),
and swap is off for the scope. **If the cap cannot be applied, the harness refuses to run**; `--memory-max none` is the person's explicit
choice and is written into the group. A game that needs more than 8 GB is killed by the cap (the run says "killed (signal 9)");
raising the cap is the maintainer's decision, and a group measured with another cap is not comparable.
The cap through `systemd-run --user` was applied and read back on the development PC under TGOS 0.1.7 (E-128); that it stops a
game which needs more was not tried.

### 3.5 What the harness never does

It does not restart or suspend the machine, and does not use `sudo`. It does not stop, close or signal any program it did not
start. It deletes only cache directories it made itself (below a folder that holds its marker file). It does not touch the
TPM, the Windows partitions, the keys, or Steam's files. It writes nothing outside `--out`, its cache folder, a temporary folder, and the folder `launch-options` is asked to make.

## 4. Conditions to fix, and write down

A difference between two groups is worth something only when nothing else changed. The harness records the setup it can read
(§3.3). The rest is up to the person, and goes into `--scene` and `--setting`:

- the same scene, resolution, refresh rate, frame limiter and quality settings; the same game version (a game update changes
  everything);
- the same power profile and CPU governor; AC power for a laptop; the machine at its usual temperature (run one scene before
  the first measured run);
- nothing else running that is not always running. The harness records the load average before each run; a group in which it
  differs a lot from run to run is a warning to repeat. Do not close programs that you did not start; ask, or choose a moment.
- the screen. With no monitor connected (off, asleep or switched to another input), vkcube with FIFO presentation (vsync)
  drew about 20 fps on the development PC (E-128; what paced it was not looked into). Write down whether a monitor was on, and
  do not compare a run with a screen against one without.
- a frame rate that MangoHud can log. One row per frame at thousands of frames a second is megabytes of log per second
  (uncapped vkcube: 29,000 fps, 13 MB in 5 s). Cap such a program with `--fps-limit`, and say so.

The harness also records the game variables that the session itself sets: on TGOS, Bazzite's `/etc/profile.d/steam.sh` sets
`SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS=0`, so every group made there lists it as inherited.

## 5. Keeping the results as evidence

A measurement is evidence only if someone can read it without us. Put each experiment in its own folder,
`evidence/perf/YYYY-MM-DD-topic/`, with:

- `README.md`: the question and the one variable; the exact command lines; the harness's commit (`git rev-parse HEAD`); the
  design (runs, length, warm-up, cache, cap); the level **as the harness printed it** (PHYSICAL or VIRTUAL, software-rendered or
  not); the verdict word and the table from `compare`; what was not shown; and what was decided because of it. A result of
  `no difference found` is written the same way as a good one. Use the template in §7.
- the group folders, unchanged: `group.json` (design and setup), `summary.json`, `report.md`, and `runs/run-NN/mangohud.csv`
  with `run.json`. The raw logs are the evidence; the reports can be made again with `gameperf.py report`.
- `compare-*.md` and its `.json` (`--write`).

Before the commit: run `tools/redact.py` on the folder ([build-and-test.md](build-and-test.md#recording-results)) and scan
the diff ([CONTRIBUTING.md](../CONTRIBUTING.md), rule 4). The harness already leaves out the host name, user name, machine id, home
paths, disk ids and UUIDs, and writes only a filtered kernel command line (a fixed list of parameters that change how games
run; the rest is in the hash). What the person types (`--scene`, `--note`, `--setting`, `--env` and variant values) goes through
the same scrub as a game's output: home folders (also `/run/media/NAME`, `/Users/NAME`), UUIDs, MAC addresses and the user's
and the machine's own names are replaced. Unit names in a boot record that name storage or a person (mounts, devices, swap, and
the instance of a template service) are replaced by their kind. The scrub is a list of patterns, not a proof: read the folder before the commit. It does write the CPU and GPU model, the kernel, the image version and the driver, as the
project's other records do (for example [E-064](../evidence/physical/first-start-2026-12-10.md)). The output tail of a game
(the last 40 lines, with home paths removed) is in `run.json`: read it before committing. Then:

- a row in [DEVELOPMENT.md](../DEVELOPMENT.md) section 4, in the style of [build-and-test.md](build-and-test.md#recording-results),
  with your own next number;
- a decision record if the measurement changes a default ([decisions.md](decisions.md)); a known issue if it finds something
  that stays broken ([known-issues.md](known-issues.md));
- [status.md](status.md) and the other documents that repeat a fact the measurement changes (search for the old wording).

A change that was measured and showed nothing gets a record too, so that nobody repeats the experiment.

## 6. What this does not show

- It shows frame times of one scene on one machine. A result for one game, driver or resolution does not carry over to another.
- It does not measure input latency (click to photon); that needs a sensor ([performance.md](performance.md) §2.3).
- MangoHud's overlay costs a little and is in every number. A comparison between two groups is fair; a comparison with a run
  that has no MangoHud is not. MangoHud writes nothing with `no_display` (lab finding in `bench/guest/latency.py`), so the
  harness keeps the smallest overlay (`fps_only`).
- The cold/warm test depends on the game and the driver using the directories the harness points them at. That Mesa does is seen
  (the real run in the evidence: 15 files, 1.3 MB written in the cold run by lavapipe); for DXVK, vkd3d-proton, NVIDIA and a
  Steam launch it is **[UNTESTED]**, and the harness says `cold not proven` when it did not happen.
- The logs it reads are MangoHud 0.6.9.1 (real), 0.8.4 (real, the image's; its summary's average and 1 % low agree with the
  harness within 0.02 %, the 0.1 % low within 0.35 %, and its average is frames over time, as here:
  [crosscheck.txt](../evidence/perf/2026-12-15-aa-vkcube/crosscheck.txt))
  and the format in MangoHud's source of 2026-12-15 (read, made-up logs). 0.7.x was not run. A game with several processes may write several logs; the largest is used and the note says so. The unit of `elapsed` (nanoseconds) is checked by the `coverage` test: a log in
  another unit is reported as not per frame.
- The 8 GB limit check reads cgroup v2 only. On cgroup v1 the harness sees no limit and uses `systemd-run` or refuses.
- Boot times are from systemd; nothing measures from the power button.

## 7. Template for an experiment's README

```
# <question>, <date>
Level: PHYSICAL | VIRTUAL, software-rendered (copy it from report.md)
Question: does <variable> change <metric> in <scene>?
Variable: <one thing>. Everything else equal (checked by `compare`).
Commands: <the exact lines>
Harness: <git rev-parse HEAD>. Games/tools: <name and version>. Machine: <what the report's Setup block says>.
Design: <runs> runs per group, alternating, <seconds> s after <warmup> s, cache <inherit|cold+warm>, cap <8G|none>.
Result: <overall word>. <the table from compare-*.md>
Not shown: <what a reader might assume and may not>.
Decision: <what was changed, kept or dropped because of it; link the DEVELOPMENT.md row>.
```

## 8. Files and exit codes

| What | Where |
|---|---|
| The tool | `bench/gameperf.py` and `bench/tgosbench/{frames,abtest,capture,boottime,setup_info,gpreport}.py` |
| Tests | `bench/tests/test_gameperf.py` (fixtures: `bench/tests/fixtures/gameperf/`) |
| A group | `NAME/GROUP/{group.json,summary.json,report.md,runs/run-NN/{mangohud.csv,mangohud_summary.csv,run.json}}` |
| The first records | [evidence/fixes/gameperf-harness](../evidence/fixes/gameperf-harness/README.md) (E-114, D-054, KI-79); the first on a PC: [evidence/perf/2026-12-15-aa-vkcube](../evidence/perf/2026-12-15-aa-vkcube/README.md) (E-128) |

`gameperf.py` exits with 0 when it did what was asked (a comparison with any verdict included), 2 on a mistake or a refusal
(no command, a command that cannot be started, a cap that cannot be applied, a name or number that makes no sense, a log that is
not a MangoHud log), 3 when `compare` or `stalls` could not judge (`not comparable`, `too few runs`, `cold not proven`, `no data`),
and 130 when a run was interrupted.

## 9. Do the pictures reach the screen evenly?

`gameperf.py` reads MangoHud's log: when the **game** finished each picture. It does not say when the picture reached the screen. A game with a steady 120 fps can still look uneven,
because on the desktop KWin comes between the two. [`bench/screenpace.py`](../bench/screenpace.py) measures that part.

**Level:** UNIT (made-up traces; E-1085), and `watch` recorded a real game twice on one Radeon card (PHYSICAL, E-1087). **Its lines about single pictures (`stops`, `uneven_in_1000`, `worst_ms`) count everything that changes the screen, not the game's pictures alone.** With
other windows open and HDR on they said nothing about the game there: 73 and 47 `stops`, where a closer look at the same recordings found 10.4 and 0.3 long pictures a second. The lines about KWin's drawing were right.

```
sudo python3 bench/screenpace.py watch --hz 240 --fps 120 --seconds 180 --note "GAME, Proton 11, limit 120, VSync on, 3840x2160, HDR on, wide color on, adaptive sync off, no pointer" --out hdr-on.json
sudo python3 bench/screenpace.py watch --hz 240 --fps 120 --seconds 180 --note "GAME, Proton 11, limit 120, VSync on, 3840x2160, HDR off, wide color off, adaptive sync off, no pointer" --out hdr-off.json
python3 bench/screenpace.py compare hdr-on.json hdr-off.json
```

`--hz` is the screen's highest rate as the desktop's display settings show it. `--fps` is the limit that is set in the game: with it the program notices a pointer that moves over the game. Without a limit, leave it out.

**Begin with a frame limit that both runs can hold**, 120 fps on a screen with 240 Hz for example. How even a normal game is depends on its frame rate, so two runs with different rates are hard to compare. The limit also takes load off
the card: when the stutter goes away with it, measure without one, and mind the table of made-up games below.

**What both runs need:** the same place of the same game, one screen connected, the same other windows open behind the game (best none), and nothing that records or shares the screen: each picture of a recording is a drawing by KWin, and beside a game that KWin hands on it reads as
`yes` or `partly`. A place **without a visible mouse pointer**, because a pointer that moves brings flips of its own. VSync and adaptive sync the same in both, because with VSync off, tearing and a visible pointer KWin draws every
picture with HDR off too. Wide color is a switch of its own beside HDR. And **MangoHud's log of the same minutes**, for the question whether the game itself is even: `gameperf.py launch-options --seconds 900` prints the line
for Steam. Its log begins soon after the game starts, so it has to last longer than the way to that place, the wait and the recording together.

The program first tries for a moment whether it can use the kernel's trace. Then it says "go to the game", and the recording begins 15 seconds later (`--after`). The terminal rings when it has ended. Ctrl+C ends it early and keeps what
it has. It does not replace an older recording or result: choose another name. `watch` starts nothing and draws nothing. It needs root, because it reads events of the kernel's trace: four that it works with, and up to nine that it only
writes down for later questions. It does not start when something else uses or reads the trace; it empties the trace's buffer at the start, and switches the events off at the end, also when the terminal is closed. After `kill -9` they
stay on until the PC restarts, and a file `screenpace-....part` stays in the folder. It is made for AMD cards. During the game it only writes down what the kernel says, packed, into `hdr-on.trace.gz` beside the result, and works it out afterward. `screenpace.py again hdr-on.trace.gz` works it
out once more, with another `--hz` or `--fps` if they were wrong (`--fps 0`: not known). Both files name programs that ran on the PC. The recording stays there; of the result, look through the lines `programs`, `work_for_the_card` and
`most_drawn_by` before you commit it.

A **flip** is a moment at which the screen took over what KWin gave it.

| Line of the result | What it says |
|---|---|
| `beware` | Read this first: the pictures don't fit `--hz`, or the screen changed more or less often than the game drew |
| `pictures`, `per_second`, `flips_for_s` | How many flips, how many a second, and the time from the first to the last. `listened_s` is how long it really recorded |
| `median_ms`, `p95_ms`, `p99_ms`, `p999_ms`, `worst_ms` | The times between two flips |
| `refresh_hz`, `refreshes_each` | The screen's rate, and for how many refreshes the pictures stayed. At a fixed 240 Hz an even game with 120 fps has `2: 100%`, and one with 200 fps about `1: 80%, 2: 20%`: that is even too. `not at whole refreshes` means adaptive sync, or a game that tears; then `refreshes_each` is missing |
| `stops`, `stops_in_1000`, `stops_at_s` | Pictures that stayed at least twice as long as the ones around them, and by more than one refresh, and when the first twenty of them came, in seconds after the first flip |
| `uneven_in_1000` | How often a picture stayed at least two refreshes longer or shorter than the one before it. With a perfectly even frame rate this is 0, whatever the rate; a real game is not that even (see below). Where pictures don't come at whole refreshes, their moments are rounded to refreshes first |
| `pace_changes_in_1000`, `pace_change_p99_percent` | A frame rate that falls or rises for a moment. Each fifth of a second is compared with the next: how often the same number of pictures took more than a tenth longer or shorter, and by how much in the worst hundredth. A single picture that comes one refresh late is in neither: an even game with 239 fps at 240 Hz has one each second |
| `drawn_by_kwin`, `kwin_draws_per_second` | `no`: KWin hands the game's picture to the screen as it is. `yes`: it draws one for each flip, on the card that the game uses too. `partly`: for that share of the flips, which can be all of the game's pictures when other things bring flips too. `cannot tell` says why |
| `kwin_median_ms`, `kwin_p99_ms`, `kwin_worst_ms` | From the moment when KWin handed in its work for a picture until the card was done with it. At 240 Hz there are 4.2 ms for each picture. These lines and the next two are missing when `drawn_by_kwin` is `no` |
| `kwin_waited_..._ms`, `kwin_drew_..._ms` | The same time in two parts: behind other work, mostly the game's, and the card's work on KWin's drawing itself |
| `drawn_but_not_shown_percent` | How many of KWin's drawings never reached the screen, because the next one came first |
| `most_drawn_by`, `its_pieces_per_flip`, `its_piece_..._ms` | The program that used the card most, KWin aside: in how many pieces it hands in its work, and how long the card is busy with one. KWin's work cannot begin in the middle of a piece |
| `card_draws_percent` | How much of the time the card's queue for drawing was busy |
| `work_for_the_card` | Which programs gave the card work, in pieces: is it the game alone? `the kernel` is its own work: changing which memory a program sees, moving and clearing memory |
| `programs` | Which programs used the processors most meanwhile, in percent of one processor |
| `programs_started`, `switches`, `memory_stalls`, `compactions`, `waited_for_..._ms` | How many programs started, how often the processors changed from one program to another, how often programs had to wait until the kernel found free memory or had put memory in order, and how long some program waited for a processor, for memory and for a disk |
| `kwin_has_run_h`, `kwin_card_memory_mib`, `kwin_open_files`, `card_memory_in_use_mib` | At the end of the recording: how many hours KWin has run, which is the time since the sign-in, how much of the card's memory it holds, how many files it has open, and how much of the card's memory is in use by all programs. For stutter that grows with the hours since the sign-in |
| `lost_events` | More than 0: the kernel had no room for all events. The run does not count, and the exit code is 1 |

**A normal game is not at 0.** These are made-up games of three minutes at 240 Hz (UNIT, not measured on a game). In the normal ones each picture takes 5 to 15 percent longer or shorter by chance:

| Made-up game | `stops_in_1000` | `uneven_in_1000` | `pace_changes_in_1000` | `pace_change_p99_percent` |
|---|---|---|---|---|
| Normal, 60 fps | 0 | 43 to 166 | 0 to 151 | 7 to 19 |
| Normal, 120 fps | 0 to 0.1 | 22 to 74 | 0 to 43 | 4 to 13 |
| Normal, 200 fps | 0 | 0 | 0 to 20 | 4 to 11 |
| One picture 40 ms late every 10 seconds, 60 to 200 fps | 0.5 to 1.8 | about as the normal one | 38 to 39 | 21 to 23 |
| For 0.3 seconds every 5 seconds only 70 percent of the frame rate, 60 to 200 fps | 0 to 0.1 | about as the normal one | 91 to 96 | 39 to 40 |

So only the difference between the two runs counts, and only when `per_second` and `refresh_hz` are about the same. `compare` says so when they are not.

**How to read the two runs:**

- HDR off must say `drawn_by_kwin: no`. Otherwise that run did not take KWin out, and says nothing about it.
- Uneven with HDR on and even with HDR off: KWin's drawing is involved. Long `kwin_waited` times beside a few long pieces of the game's mean that it waits behind the game, long `kwin_drew` times that its own drawing is slow. When `drawn_but_not_shown_percent` is clearly above 0, KWin is late so often that pictures are lost.
- Uneven in both: the cause is not KWin's drawing. The next question is whether the game itself is even, and MangoHud's log of the same minutes says that.

**The next pairs, when HDR is not the answer**, each with everything else the same: soon after a sign-in and hours later (KDE's [bug 528903](https://bugs.kde.org/show_bug.cgi?id=528903), there with two screens), and the game alone against the game with
a window of the file manager open behind it ([KI-695](known-issues.md)). Write into `--note` what was open.

One run of each kind shows a large difference only. A change of a default needs what [section 1](#1-the-rule) asks for.

`screenpace.py beside` answers another question: does something else on the PC work while a game runs? It fills the screen with a window of its own and adds up the processor time of the PC's control groups meanwhile, and what
systemd says of the services whose names match `--units`, also of those that ended or started again. A service that systemd forgets at its end is only in the group it ran in. Two versions are compared by hand. It says nothing about a graphics card, HDR or a variable refresh rate.

## 10. Does moving pages of sparse memory hold up the card?

[`bench/tgosbench/vksparse.py`](../bench/tgosbench/vksparse.py) does without a game what a game does that streams "tiled" textures: it binds 64 KiB pages of a Vulkan sparse buffer to other memory while the card works.
**Level:** UNIT: it was run on Mesa's software driver only, without a graphics card ([outputs](../evidence/fixes/amdgpu-sparse-rebinds/vksparse/)). **[UNTESTED]** on a graphics card. On the development PC it runs through `tools/capped.sh`, like every command of the project that could hold much memory
([the rule](build-and-test.md#commands-on-the-pc-itself)):

```
export PYTHONPATH=bench
tools/capped.sh python3 -m tgosbench.vksparse check
tools/capped.sh python3 -m tgosbench.vksparse stall --out stall.json
tools/capped.sh python3 -m tgosbench.vksparse verify --out verify.json
tools/capped.sh python3 -m tgosbench.vksparse verify --neighbors --out neighbors.json
```

It takes 260 MiB of the card's memory, keeps the card busy and ends by itself. No subcommand starts while a game runs, `check` and `--software` included (exit code 3). A game is what [`tools/pc-use.sh`](../tools/pc-use.sh) calls one:
a game that Steam started, or anything in Wine or Proton. A native game that was started outside Steam is not seen, and neither is a game that starts after the program did. Run `stall` and both kinds of `verify` a second time with `--queue same`:
then the binds go through the queue of the work, as a game's do. `--software` tries the program on a software driver and measures nothing.

**`stall`** prints one entry for each number of pages that it moved before every frame (0, 64, 512, 2,048, and 0 again): compare `frames_per_second` with the two entries for 0. When those two differ much, something else used the PC, and the run says
nothing. `card_busy_share` is the share of the time that the card worked for the program, by the kernel's count, and `null` where the driver does not count. If both numbers fall as the pages rise, the card was idle more. That has two possible causes: the
card waited for the binds, or the binds by themselves take longer than the frames that lie ahead (`--ahead` times `one_frame_ms`). `bind_alone_call_ms` and `bind_alone_done_ms` tell them apart: how long the same bind took with nothing on the card,
until the call was back and until the bind was done (the middle of five). When `bind_alone_done_ms` is well below `one_frame_ms`, the binds by themselves do not explain the drop. `bind_call_ms_middle` and `bind_call_ms_99` are how long the call held the
program between frames. With a queue of its own for binds the driver may do the work later, in a thread, and then the times of the call say little.

**`verify`** checks a changed driver or kernel: after each round of moves, the first and the last word of every page have to lead to its own memory. **`verify --neighbors`** checks that pages which nobody moves stay reachable while pages next to them move,
which a kernel can break when it lets such changes overtake work that runs. For both, `faults` has to be 0. Otherwise the exit code is 1, and `first_faults` names the round and the page, for most faults the memory, and for most faults of `--neighbors` the submission too.
After a fault, look for page faults of amdgpu in `journalctl -k -b -n 200`. A card that is lost, or that does not finish within 30 seconds, is a fault as well, and so is any other error of the driver after the first round: `ended_by` says so, `rounds` is the round that it was in, and the faults found before it are kept.

`--neighbors` counts only when binds and work overlapped. Two numbers say something about that, each for another queue (read in RADV of Mesa 26.3.3, not measured on a card):

- `bind_calls_returned_while_the_card_wrote`: calls that came back before the write given just before them had finished. It means something with `--queue same` on RADV, which there hands the binds to the kernel inside the call. With `auto`,
  RADV only puts the bind into the queue of a thread, so this number is near `bind_calls` whatever happens.
- `binds_done_while_the_card_wrote_at_least`: binds that the driver called done, by their own fence, while that write still ran. It means something with `auto` on RADV, whose thread signals the fence after the binds. With `--queue same` it stays near 0,
  because the fence there waits for the work before it. It is a lower bound: the program looks only right after the call and right before it waits anyway, so that looking does not hold up the test.

A run in which the number for its queue is 0 shows nothing about overlapping. On Mesa's software driver the first number is 997 of 1,000 and the second is 0 ([output](../evidence/fixes/amdgpu-sparse-rebinds/vksparse/verifyneighbors.txt)), because that driver does binds in order with the work. Both numbers say what the
driver did. They do not say when the kernel changed the page table.

What it does not see: a wrong mapping of the middle of a page (both kinds of `verify` look only at words near the start and the end of a page). A result without faults is no proof: it says that this many rounds found none. The unit tests do not guard every part of the load either. A second review made faulty copies of the program, and five pass all tests: `verify` without the other work on the card,
`--neighbors` with submissions that take no time, that compare no earlier words or whose compare results are dropped, and a last wait that leaves out the binds' fences. A `stall` whose binds are not chained to each other passes too. So a result on a card counts only together with
the numbers above.

How it ends: 0 without faults, 1 with faults (also when `--out` could not be written then), 2 when it could not run, when `--out` could not be written, or when a later try to find the right amount of work took more than 4 times what `--frame-ms` asked for (at most 100 ms, because the kernel resets a card whose work takes too long). A card that is lost during `stall` also gives 2, and the entries measured before it are not printed. Ctrl+C prints and
writes what is there, marked `"interrupted": true`, and gives 130, or 1 when there were faults. When something hangs for good, the program's own alarm ends it with signal 14 (142 in a shell) and without output: for the default runs after 150 seconds
(`stall`), 1,027 seconds (`verify`) and 458 seconds (`verify --neighbors`).
