# Two more bugs of other projects, reproduced and fixed without hardware (E-400, E-401, 2026-12-22)

What the bugs are and what to do with the fixes: [docs/upstream/](../../docs/upstream/README.md). The changes are in
[docs/upstream/patches/bugs-2026-12-22/](../../docs/upstream/patches/bugs-2026-12-22/). Everything ran in a cloud container
(4 CPUs, no graphics card, no monitor) in a Fedora 45 container inside it. Nothing ran on the development PC or on TGOS.
Nothing was sent to anybody.

An independent reviewer, who had not written the changes, tried to break them: [review-REPORT.md](review-REPORT.md).
[What was done about it](#review) is at the end. The logs are from the changes as they are now, after the review.

In the scripts, `/w` is the working directory: `/w/t` holds the scripts, `/w/xs-old` and `/w/xs-new` are Xwayland without and
with the change, `/w/mesa-old` and `/w/mesa` are Mesa without and with the change.

## Xwayland

**Level: UNIT**, Xwayland under weston's headless output, which can pretend any size and refresh rate. No monitor, no game.
Change: [0001-xwayland-Keep-…](../../docs/upstream/patches/bugs-2026-12-22/0001-xwayland-Keep-the-refresh-rate-of-modes-with-a-high-.patch)
against xserver's main at `27f5de44c`.

- [clk.py](xwayland/clk.py) asks the library that makes up the timings (libxcvt) for the pixel clock of 20 modes (and of 7 more, for the ways out), and prints
  the refresh rate that a program sees when only 32 bits of it are left: [clocks.log](xwayland/clocks.log). It only
  calculates.
- [xw.sh](xwayland/xw.sh) `WIDTH HEIGHT MILLIHERTZ COMMAND` starts weston and Xwayland (`XWAYLAND` names another one than
  Fedora's) and runs an X11 program. [modes.c](xwayland/modes.c) prints the modes that X11 programs are offered.
- [bxw.sh](xwayland/bxw.sh) builds Xwayland. [xmatrix.sh](xwayland/xmatrix.sh) compares the two builds on 12 made-up monitors.
- [winmodes.c](xwayland/winmodes.c), built with MinGW, asks Windows' `EnumDisplaySettings`; [wine.sh](xwayland/wine.sh)
  runs it in Wine 11.23 on both builds. (`wineboot` hung in this container, so Wine's prefix is one that it had half made.
The program ran in it.)
- [rr11.c](xwayland/rr11.c), from the review, prints the refresh rate that the server gives over the old RandR 1.1 requests:
  [rr11.log](xwayland/rr11.log).
- [cvt.sh](xwayland/cvt.sh) and [cvt-harness.c](xwayland/cvt-harness.c), from the review, compile the changed file alone and run it
  over 56,028 modes: [cvt.log](xwayland/cvt.log), for the unpatched file, the first version of the patch, and the patch.

| Monitor | Xwayland without the change | With it | Wine without / with |
|---|---|---|---|
| 1366x768 and 1920x1080 at 60 Hz, 2560x1440 at 540 Hz | right | the same modes, every number | not run |
| 3840x2160 at 240 Hz | 239.977 Hz | the same modes, every number | 240 / 240 Hz |
| 5120x2160 at 240.084 Hz | **2.299 Hz** | 240.084 Hz | **2** / 240 Hz |
| 3840x2160 at 360 Hz | **68.089 Hz** | 360.000 Hz | **68** / 360 Hz |
| 3840x2160 at 480 Hz | **212.129 Hz** | 480.000 Hz | **212** / 480 Hz |
| 5120x1440 at 360 Hz | **31.360 Hz** | 360.000 Hz | not run |
| 7680x2160 at 240 Hz | **81.577 Hz** | 240.000 Hz | not run |
| 7680x4320 at 120 Hz | **34.703 Hz** | 120.000 Hz | not run |
| 7680x4320 at 240 Hz | **3.254 Hz** | 128.954 Hz, the most that fits in 32 bits with room to round | not run |
| 2560x1440 at 1000 Hz | **265.645 Hz** | 1000.000 Hz | not run |

Logs: [matrix.log](xwayland/matrix.log), [wine.log](xwayland/wine.log). Fedora 45's own Xwayland 24.1.15 has the fault too:
[fedora-24.1.15.log](xwayland/fedora-24.1.15.log); 24.1.15 with the patch: [patched-24.1.15.log](xwayland/patched-24.1.15.log).
TGOS's base has Xwayland 26.0.99.903, whose `hw/xwayland/xwayland-cvt.c` is the same file as in 24.1.15 and 26.1.0 (source read,
not run).

Of the 56,028 modes the unpatched file gives a wrong rate for 7,600 that could fit, and 0 Hz over RandR 1.1 for 3,839. The first
version of the patch had none wrong, but 24,745 with 0 Hz over RandR 1.1. The patch has neither.

## RADV

**Level: UNIT**, Mesa's Vulkan driver for Radeon cards without a card. Mesa's own `libamdgpu_noop_drm_shim.so` stands in for
the kernel driver of an RX 9070 XT (`AMDGPU_GPU_ID=gfx1201`) or an RX 580 (`polaris10`); it runs no shader. Change:
[radv-shader-out-of-memory.diff](../../docs/upstream/patches/bugs-2026-12-22/radv-shader-out-of-memory.diff) against main at
`1d3d8dd`.

- [cacherepro.c](radv/cacherepro.c) creates many different pipelines, or shader objects, and prints how each ended.
- [fullmem.c](radv/fullmem.c) sits between Mesa and the stand-in. From a moment that the program chooses, it refuses every
  new buffer in graphics memory with `ENOMEM`, or only the first `FULL_FOR` ones.
- [cache.sh](radv/cache.sh) `DIR graphics|compute|object COUNT`: a first start with the memory full, then a second start with
  the memory free and the same shader cache. [cachematrix.sh](radv/cachematrix.sh) `DIR` runs all eight cases.
- [single.sh](radv/single.sh): the single-file cache that Steam asks for, and another build of Mesa on the same cache.
- [asan.sh](radv/asan.sh): the changed driver with AddressSanitizer, leak check (`LEAKS=1`) and Mesa's assertions.
- [positions/](radv/positions/), from the review: `xtra.c` fills the shader memory, gives back 0, 1, 2, ... places and then creates
  one thing, so that the failure moves through every shader of it, then the same with the memory free. `positions.sh` runs it for
  graphics pipelines, libraries, pipeline binaries, shader objects, ray tracing pipelines and the driver's own copies and clears.
- [persist.sh](radv/persist.sh): how long the process must live after the crash.
- [bmesa.sh](radv/bmesa.sh), [bmesa-asan.sh](radv/bmesa-asan.sh): the builds. The shaders are in [glsl/](radv/glsl/).

"Crash" is SIGSEGV. A number is the first pipeline at which it happens: the driver asks for a new buffer only when the last
one is used up.

| Case | main: memory full | main: next start, memory free | with the change: memory full | with the change: next start |
|---|---|---|---|---|
| graphics pipelines | crash at 453 | **crash at 453** | "out of device memory" from 453 on | all 600 made |
| the same, one refusal only | crash at 453 | **crash at 453** | 453 refused, the others made | all made |
| with a geometry shader, `polaris10` | crash at 41 | **crash at 41** | refused from 40 on | all made |
| with a geometry shader, `gfx1201` | crash at 272 | **crash at 272** | refused from 272 on | all made |
| compute pipelines | **says success for all 2000**, some without their shader | **crash at 1360** | refused from 1360 on | all made |
| the same, one refusal only | **says success for all** | **crash at 1360** | 1360 refused, the others made | all made |
| shader objects | **says success for all** | all made | refused from 226 on | all made |
| shader objects, linked | **says success for all** | all made | refused from 272 on | all made |

Logs: [main-unpatched.log](radv/main-unpatched.log), [main-patched.log](radv/main-patched.log). In the row for `polaris10`,
unpatched main calls pipeline 40 a success although its shader was refused, and crashes at 41 only.

Released versions, all without the change:

| Mesa | Pipelines, first start | Pipelines, next start | Shader objects, first start |
|---|---|---|---|
| 26.0.0, built from its tag ([log](radv/mesa-26.0.0.log)) | crash | **all made** | crash |
| 26.1.0, built from its tag ([log](radv/mesa-26.1.0.log)) | crash | **crash at the same one** | "success for all" |
| 26.3.1, the version in TGOS's base, built from its tag ([log](radv/mesa-26.3.1.log)) | crash | **crash at the same one** | crash |
| 26.3.2, Fedora 45's package ([log](radv/fedora45-26.3.2.log)) | crash | **crash at the same one** | crash |

### How long the process must live

Mesa writes its cache in a thread of its own. `cacherepro` therefore waits two seconds after the crash, as a program with a crash
handler may do. With shorter times, Mesa 26.3.1, broken second starts out of 20 ([log](radv/persist.log)):

| After the crash the process | files (Mesa's default) | single file (as Steam asks for) |
|---|---|---|
| ends by the signal, no handler | 0 | 0 |
| ends at once in its handler | 2 | 8 |
| lives for 1 ms more | 18 | 20 |
| lives for 10 ms more | 20 | 20 |

The numbers vary from run to run; the reviewer's are in the [report](review-REPORT.md).

### More tests of the change

- The single-file cache keeps the bad entry too. Another build of Mesa on the same cache does not read it, and the first
  build crashes again: [other-build-and-single-file.log](radv/other-build-and-single-file.log).
- With AddressSanitizer: no error and no leak in seven cases. A leak planted in the test program is found in each of them:
  [main-patched-asan.log](radv/main-patched-asan.log).
- The failure at every position: unpatched main crashes in 13 of 27 groups of cases, among them ray tracing and the driver's own
  copies and clears ([log](radv/positions/main-unpatched.log)). With the change every one gives an error, or a success when there is
  room, and always a success with the memory free ([log](radv/positions/main-patched.log)). The same with AddressSanitizer
  and the leak check: no error, no leak ([log](radv/positions/main-patched-asan.log)).

## A test that was not made

For the third fault (a Linux game with the FMOD sound library is reported to crash without a microphone, KI-220, E-402) a test was written: a small
program with FMOD's library against PipeWire 1.6.12 in the same container. The safety check of the agent's tools refused to run
it, twice, so it was not made and not replaced by another one. What the documents say about that fault is read in the source
(THEORETICAL).

## Review

| Finding | Done |
|---|---|
| X1: 0 Hz over RandR 1.1 near the limit of the clock | Changed: room for the rounding. New cases in [rr11.log](xwayland/rr11.log) and [cvt.log](xwayland/cvt.log) |
| X2: refresh rate not known on a very large output | Changed: 60 Hz, as libxcvt does |
| X3: "what is left of it" holds on x86-64 only | Said in the commit message and on the page |
| X4: leased displays have the same multiplication | Named on the page; not touched |
| R1: copying an image on GFX8 and GFX9 uses memory that was never set | Changed as suggested, tested in [positions](radv/positions/) |
| R2: ray tracing pipelines crash on a missing prolog | Changed as suggested, tested in the same place; the wrong sentence is gone |
| R3: the lasting damage is a race | Measured again (above) and said on the page, in KI-222 and in E-401 |
| R4: a program's own pipeline cache can keep the gap | Said on the page |
| R5, R6: wording of "before anything gets into the cache"; pipeline 40 on GFX8 | Reworded; said under the table above |
| P1, P2, P3: one report about one Linux game; which games; a second commit on main | Reworded everywhere; both added |
| D1: [UNTESTED] missing | Added |
| D2: no evidence for "since 26.1" | Three released versions were built and run (above) |
| D3: PipeWire issue 5665 or 5568 | 5665 is the report that was read; the commit names 5568. Both are named now, as far as the commit's message goes |
| D4: Xwayland 26.1.0 is out | Named on the page; the patch applies to it |
| D5: the review is not linked | Linked |

The reviewer looked at the first version of both changes. What was changed afterwards is what the reviewer had suggested and tried, except for
the 60 Hz of X2, which nobody else has looked at.
