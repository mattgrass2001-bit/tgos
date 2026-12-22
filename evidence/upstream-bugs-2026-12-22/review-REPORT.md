# Independent review of the changes for Xwayland and RADV, and of the notes on PipeWire (2026-12-22)

Reviewed: commit `4467803`, by somebody who did not write it. The task was to break the two code changes and the documents about them.
Level of everything below: UNIT (the same container as in [README.md](README.md), no graphics card, no monitor) or reading of
the source. The existing trees were not changed. Extra tests ran in a folder of their own.

**Result: no blocker.** The logs can be repeated exactly. Both changes do what they are for. But:

- the Xwayland patch makes one case worse than before: 0 Hz for some programs at 7680x4320 above 128.9 Hz (X1);
- with the RADV change an internal image copy on GFX8 and GFX9 cards uses memory that was never set (R1);
- the sentence that ray tracing pipelines already look whether the copy worked is wrong: they crash (R2);
- "crashes at every later start" depends on a two-second wait that the test program adds (R3).

| Severity | Findings |
|---|---|
| blocker | none |
| should fix | X1, R1, R2, R3, P1, P2, D1, D2, D3 |
| nit | X2, X3, X4, R4, R5, R6, P3, D4, D5 |

## Xwayland

**What I did.** Read the patch, every caller of `xwayland_cvt()` and every place that uses `dotClock`, `hTotal`, `vTotal` and the sync
values. Ran `xmatrix.sh`, `wine.sh` and `clk.py` again. Wrote three tests: `rr11` (the refresh rate over RandR 1.1), `vm`
(XF86VidMode: list, validate and switch to every mode), and a harness that compiles the real `xwayland-cvt.c`, old and new, with
stubs and runs it over 21 sizes and 56,028 modes from 1 to 2500 Hz.

### X1 (should fix): 0 Hz for RandR 1.1 programs when the clock is close to the limit

`RRVerticalRefresh()` in `randr/randr.c` computes `(mode->dotClock + dots / 2) / dots` in 32 bits. The patch caps the clock at
`UINT32_MAX`, so the addition overflows and the result is 0. It also happens without the cap, when the clock without blanking is
less than half a frame below the limit. The server uses this function for the RandR 1.1 requests.

| Monitor | Unpatched: RandR 1.1 | Patched: RandR 1.1 | Patched: RandR 1.2 |
|---|---|---|---|
| 7680x4320 at 120 Hz | 35 Hz | 120 Hz | 120.000 Hz |
| 7680x4320 at 129 Hz | 44 Hz | **0 Hz** | 129.000 Hz |
| 7680x4320 at 240 Hz | 3 Hz | **0 Hz** | 129.454 Hz |

The same arithmetic in a 32-bit program gives 0 too. Wine 11.23 (64 bits) shows 129 Hz, so it is not hit. The record's
"129 Hz, the most that fits" is true only for programs that divide without rounding, or in more than 32 bits.

To reproduce: `xw.sh 7680 4320 240000 PROGRAM` with a program that prints
`XRRConfigCurrentRate(XRRGetScreenInfo(display, DefaultRootWindow(display)))`.

Suggestion: leave room for the rounding, in the cap and in the test. In the harness this gives 0 modes with 0 Hz instead of 24,745, and
changes no other result (7680x4320 at 240 Hz becomes 128.954 Hz, which rounds to 129). It was tried in the harness only, not in a
built Xwayland:

```c
double max_clock = UINT32_MAX - (double) hdisplay * vdisplay / 2;
modeinfo->dotClock = min(dot_clock, max_clock);
...
if (dot_clock + (uint64_t) modeinfo.hTotal * modeinfo.vTotal / 2 > UINT32_MAX)
```

### X2 (nit): refresh rate not known, very large output

A compositor may send 0 for "not known". libxcvt then takes 60 Hz, but `xwayland_modeinfo_drop_blanking()` multiplies by the 0. At
10240x5760 and 15360x8640 the mode gets the clock 0 (before: a wrong rate of 10 and 16 Hz). Up to 10240x4320 nothing changes.
Suggestion: use 60 when `vrefresh` is 0. Harness only.

### X3 (nit): "holds only what is left of it" is true on x86-64 only

The old code converts a `double` that is too large to 32 bits. C does not define the result. On x86-64 the low 32 bits are left. A processor
that saturates, such as AArch64, would store the largest value and show 238 Hz instead of 2 Hz (calculated, not run). The patch removes this too,
which is worth a word in the commit message.

### X4 (nit): leased displays have the same multiplication

`xwayland-drm-lease.c` has `modeInfo.dotClock = kmode->clock * 1000`, also in 32 bits. Those are real timings, so this patch must not
touch them. A maintainer may ask, so the page could say it.

### Checked and found right

- `xmatrix.sh`: the output is the same as `matrix.log`, byte for byte. `wine.sh`: the same eight lines. `clk.py`: the same 20 lines.
- The new code has no undefined conversion (compiled with traps for it: the old one stops, the new one does not) and no memory
  error. Nothing is allocated or locked, and `dot_clock` is not read when libxcvt fails.
- Sizes that are not a multiple of 8: 5119x2159 at 240 Hz gives exactly 240.000 Hz.
- Rotated outputs: with the output turned by 90 degrees (`xrandr` says `left`), 5120x2160 shows 240.08 Hz. The modes stay unrotated by design.
- Interlace and double scan: every caller passes 0 for `interlaced`. The flags are unchanged (`flags 6` in all logs).
- XF86VidMode: a mode without blanking is accepted by `XF86VidModeSwitchToMode`, for every mode in four monitor sizes, with the
  right rate. `XF86VidModeValidateModeLine` answers 33 ("one size") for nearly all modes, old and new; that is not from this patch.
- Present does not use the RandR mode's timings. No other user of them was found in `hw/xwayland`, `present` and `glamor`.
- Above about 1818 Hz the old code gives the clock 0. The new one gives the right rate or the cap.
- `xwayland-cvt.c` is the same file in 24.1.15, 26.0.99.903, 26.1.0 and main. The patch applies to all four.
- MIT licence, `Assisted-by:` in xserver's history (more than a hundred commits) and no rule on AI in the documents of its tree.

## RADV

**What I did.** Read the change and all callers. Ran `cachematrix.sh` on both builds, `single.sh`, and `asan.sh` with `LEAKS=1`, with and without the
planted leak. Wrote a second test program, `xtra`, with a wrapper like `fullmem.c` that can be switched on and off. It fills the
shader memory with small shader objects, gives back 0, 1, 2, ... of them, and then creates one thing, so that the failure moves
through every shader of that thing. Then it creates the same thing again with the memory free.

### R1 (should fix): copying an image on GFX8 and GFX9 uses memory that was never set

The driver has pipelines of its own for copies, clears and so on, and makes them when they are first needed. Without the change it crashes there when the memory
is full. With the change most of these places report the error properly, but not `radv_gfx_copy_image()` in
`src/amd/vulkan/meta/radv_meta_blit2d.c`. It jumps to `fail_pipeline:` and there finishes `src_iview`, which is declared further down and
was never filled. What lies on the stack is then taken for pointers, and may be freed.

`vkCmdCopyImage` between two colour images of different formats, recorded while the memory is full:

| | GFX8 (`polaris10`), GFX9 (`vega10`) | GFX10.3 (`navi21`), GFX12 (`gfx1201`) |
|---|---|---|
| unpatched | SIGSEGV | SIGSEGV |
| patched | **SIGSEGV; AddressSanitizer: heap-buffer-overflow in `_util_sparse_array_node_finish`, from `radv_gfx_copy_image`** | `VK_ERROR_OUT_OF_DEVICE_MEMORY` from `vkEndCommandBuffer` |

The mistake is older than the change, but the change is what makes this path reachable when shader memory runs out. It is not worse than
before (a crash either way). A person who sends the change should know it, because the page says that the sanitizer found nothing.

Suggestion: declare the views at the top of the function and set them to zero. Tried in a copy of the tree: no error and no leak on
both chips.

```c
struct radv_image_view src_iview = {0}, src_iview_depth = {0}, src_iview_stencil = {0};
struct radv_image_view dst_iview;
```

### R2 (should fix): ray tracing pipelines do crash; the page says that they already check

The page says: "Ray tracing pipelines. Their code already looks whether the copy worked (source read)". That holds for the shaders of the stages, but not for
the prolog, a small shader that the driver adds. `compile_rt_prolog()` in `radv_pipeline_rt.c` uses `pipeline->prolog` without a look,
and `radv_compile_rt_prolog()` returns `NULL` when the memory is full.

Seen with one ray generation and one miss shader on `gfx1201`: with 0 to 7 free places an error is returned, with 8 the process gets SIGSEGV in
`combine_config`, called from `compile_rt_prolog`. The same with and without the change. The next start with the same
cache is fine: the entry that was written is complete. So this is a crash, but not a lasting one.

The sentence "Every place that copies a shader to the card for a pipeline or a shader object now looks whether it worked" is wrong for the same reason.

Suggestion: correct both sentences, and add the check. Tried in a copy, with AddressSanitizer: 8 places give
`VK_ERROR_OUT_OF_DEVICE_MEMORY`, 9 and more succeed, no leak.

```c
/* compile_rt_prolog() returns VkResult */
if (!pipeline->prolog)
   return VK_ERROR_OUT_OF_DEVICE_MEMORY;
/* radv_rt_pipeline_create() */
result = compile_rt_prolog(device, pipeline);
if (result != VK_SUCCESS)
   goto fail;
```

### R3 (should fix): the lasting damage depends on how long the process lives after the crash

`cacherepro` catches the crash and waits two seconds before it ends. Mesa's cache thread writes the bad entry in that time. The
README says this. The page, KI-222 and E-401 do not, and say "crashes again at every later start". Measured, graphics pipelines, number of
second starts that were broken:

| After the crash the process | main, unpatched | Fedora's 26.3.2 |
|---|---|---|
| waits 2 s (as in the records) | 20 of 20 | 20 of 20 |
| ends at once in its handler | **0 of 20** | **0 of 20** |
| has no handler (the usual end by SIGSEGV) | **0 of 20** | **0 of 20** |

A second series on main, 10 runs each: 0 ms: 2 of 10, 1 ms: 9 of 10, 10 ms to 1 s: 10 of 10. With the single-file cache that Steam
asks for: 0 ms: 6 of 10, 1 ms to 1 s: 10 of 10. So it is a race that the bad entry wins if the process lives about a millisecond longer.
A game under Proton probably does, because Wine catches the signal first (inferred, not tested). The README's "in one earlier
run with the computer under load" makes it sound rarer than it is.

Suggestion: say on the page, in KI-222 and in E-401 that the entry is written if the process lives on for a moment after the crash, and put
these numbers next to the logs. "Can crash at every later start" is what is shown.

### R4 (nit): a program's own pipeline cache can keep the gap too

A program can keep a `VkPipelineCache` of its own and save it. On unpatched main, with a compute pipeline whose shader did not fit: the
program saves its cache, the next start gets **an empty Mesa cache folder** and that file, and crashes. So deleting Mesa's folder is not enough
for such a program. With the change nothing bad is saved. This is not shown for 26.3: on Fedora's
26.3.2 my test already crashed while it filled the memory with shader objects. By `fedora45-26.3.2.log` that version crashes in the first
start, before a simple program could save anything. One sentence on the page is enough.

### R5 (nit): "before anything gets into the cache"

The shaders that did fit are written to the cache as entries of their own, and `vk_pipeline_cache_create_and_insert_object()` writes the one
that did not fit as well, before it tries to copy it. These entries are complete and do no harm. What is no longer written is the pipeline's
entry with the gap. Better: "before the pipeline gets into the cache".

### R6 (nit): the GFX8 row hides a quiet failure

The table has "crash at 41" without and "refused from 40 on" with the change. Pipeline 40 is the reason: unpatched, `cacherepro graphics 41` says
success for it in the first start, although a request was refused, and in the second start again. A game would get a
pipeline that lacks a shader and no crash at its creation. That is worth a sentence, as for the compute pipelines.

### Checked and found right

- `cachematrix.sh`: both logs are the same, line for line. `single.sh`: the same. `asan.sh` with `LEAKS=1`: the same, and with
  `PLANT_LEAK=1` 28 lines name the 123 bytes, two in each of the 14 runs. No case of the eight is worse than before.
- The diff is the working tree of the patched build, applies to `1d3d8dd`, and has 56 lines added and 12 removed in five files.
- Clean-up in `radv_graphics_shaders_create()`: each shader is given back once and set to `NULL`, also those that a pipeline had from its
  libraries, because the pipeline holds references of its own. All callers pass a valid pointer for the GS copy shader.
- The early return in `radv_graphics_pipeline_compile()` skips nothing that must be freed: the callers finish the stages, and
  `radv_pipeline_destroy()` frees the rest, retained shaders included. The creation feedback stays unset, as in the other early returns.
- The compute path finishes its stage once in both ways out.
- With AddressSanitizer and leak check, the failure at every position, and the same creation again with the memory free (always a success):
  - graphics pipelines with and without geometry and tessellation shaders, `gfx1201` and `polaris10`, 124 cases each; on `gfx1201` also with
    `CAPTURE_INTERNAL_REPRESENTATIONS` and creation feedback;
  - pipeline libraries, with and without retained shaders, linked fast and optimised (unpatched: success for libraries without a shader, then SIGSEGV
    in the optimised link);
  - import of pipeline binaries, graphics and compute;
  - shader objects from SPIR-V and from a binary, with a vertex shader for three next stages.
- Shader objects given back partly: every element is a valid handle or `VK_NULL_HANDLE`, an error is returned exactly when one is
  missing, and linked shaders fail together. That is what `VK_EXT_shader_object` asks for.
- Internal pipelines, one call each for blit, clear, resolve and fill, on four chips: SIGSEGV without the change, a proper error with it.
- Vertex prologs and fragment epilogs, which are made while commands are recorded, already check (source read).
- Cache folder names: `mesa_shader_cache`, `mesa_shader_cache_sf` and `mesa_shader_cache_db` in Mesa's source. The rules on AI and the MIT licence are
  as the page says (`docs/submittingpatches.rst`, `docs/license.rst`).

## PipeWire and D-190

**What I did.** Read the source at 1.6.11, 1.6.12 and main in the local clone. The test with FMOD's library was not run or replaced.

### P1 (should fix): one game in a report became "games with FMOD"

The page's title and the row in `docs/upstream/README.md` say as a fact that games with FMOD crash at start. E-402 says it too. The page itself
says that the report is about one game (Project Zomboid) and that nothing was reproduced. KI-220 has the right wording: "can crash", "by the report".
Suggestion: use that everywhere, also in D-190's "Situation".

### P2 (should fix): it is not said which games this concerns

FMOD's Linux version talks to PipeWire only in games made for Linux. A Windows game under Proton brings FMOD's Windows version, whose sound goes
through Wine (inferred from how Proton works, not tested). Most players here use Proton and would read the page as being about their games. The same holds for the
launch option: `FMOD_ALSA_DEVICE` is a setting of the Linux version. Suggestion: one sentence, marked as inferred.

### P3 (nit): main needs two commits

On main the behaviour of `8d93b779c` was lost in a rewrite and brought back by `2f190a156` (2026-11-17, "Fixes #5585"). That commit also says that
this differs from PulseAudio's policy, which supports the first row of the table. It is worth naming.

### Checked and found right

- `530e4ba54` is in 1.6.12 and not in 1.6.11; `8d93b779c` is the commit on main.
- Without a microphone 1.6.12 names `@DEFAULT_SOURCE@` as the default source. 1.6.11 names a monitor. Asking 1.6.12 for a source of that name
  finds nothing.
- The rules in `AGENTS.md` are as described.
- D-190's reasons follow from what is known, and it says that the crash was not reproduced and that the owner has not answered.

## Documents

### D1 (should fix): the way out for Xwayland has no [UNTESTED] on the page

`xwayland-refresh-rate.md` tells players to use 200 Hz at 5120x2160 or 280 Hz at 3840x2160. Nobody has tried it. KI-221 marks it as calculated and
**[UNTESTED]**; the page does not (CLAUDE.md, rule 2).

### D2 (should fix): no evidence for the table "Since when" in the RADV page

The table names the behaviour of "up to 26.0.0", 26.1.0, 26.2.0, 26.3.0 and 26.3.1, "by reading the source at the git tags". The local Mesa clone
has no tags and only 400 commits, so I could not check a single row except main. No file under `evidence/` says which functions were read at which
tag. "The lasting damage began with 26.1" is one of the facts that the owner is told to report. Suggestion: record
the functions and tags, or mark the table as not checked by a second person.

### D3 (should fix): PipeWire issue number

`docs/upstream/README.md` says "issue 5665" for the unplugged USB sound device and names `fa192b519` as the fix. The commit's message says "See #5568".
One of the two is probably wrong. I may not open the tracker, so the owner should look.

### D4 (nit): Xwayland 26.1.0 is out

It was tagged on 2026-12-16 and has the same `xwayland-cvt.c`. The page names 24.1.15 and 26.0.99.903 only. A maintainer will ask about the released version.

### D5 (nit): this report is not linked yet

`evidence/README.md` and the README of this folder do not name a review.

### Checked and found right

- The table of refresh rates on the page agrees with `matrix.log` and `clocks.log`.
- The numbers in this folder's README agree with the logs. It says itself which runs have no log.
- `tools/linkcheck.py` over the nine changed or new documents: 0 broken links.
- Personal data: the scan of CLAUDE.md, rule 4, finds only the commit's own attribution lines.
- The levels (UNIT, THEORETICAL) are right, and "not shown" names the real monitor, the real card and the real game.

## What I could not check

- Everything that is only in the trackers: the issues #1936, #17329, #17342 and #5624 with their dates and contents, merge requests 950 and 2882, and the
  list "left alone" except for `fa192b519`. Three web searches did not find these issues.
- Mesa at any version other than main and Fedora's 26.3.2 (D2). Whether the change can be moved to the 26.3 branch.
- PulseAudio's own source (no copy here). `2f190a156` agrees with what the page says about it.
- Which packages TGOS's base has. The documents were compared with each other only.
- Where Steam puts its shader cache. The names inside are Mesa's and are right.
- A real card, a real monitor, Steam, Chrome, a game. Whether a program is troubled by a mode without blanking.
- Internal pipelines other than the five calls above: acceleration structures, depth and stencil copies, DCC and HTILE. On newer
  chips a copy that takes the graphics path would meet R1 too (source read, not run).
