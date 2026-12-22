# Mesa (RADV): after one moment of full graphics memory a game can crash at every start

**Status: a tested code change and notes for the owner. Nothing has been filed.** Mesa does not accept text written by
an AI in code comments, commit messages or GitLab comments ([the rules](README.md#what-each-project-says-about-ai)). So
the sections below are notes to understand the fault, **not text to paste**.

## The fault, in short

RADV is the Vulkan driver for Radeon cards, which Proton games use. When a game creates a shader pipeline, RADV compiles the
shaders and copies them into the card's memory. If that memory is full at that moment, the copy fails. RADV does not look at
the failure. It writes the pipeline, with a gap where the shader should be, to the shader cache on the disk, and then crashes
on the gap. At the next start the driver finds the entry in the cache, fills its pipeline with the same gap, and crashes
again, now with plenty of free memory. **So one bad moment can break the game until the cache is deleted or Mesa is updated.**

It is "can", because a thread of its own writes the entry to the disk, at the same moment as the crash. In the test the entry gets
there when the process lives on for about a millisecond after the crash, and mostly does not when it ends at once
([numbers](../../evidence/upstream-bugs-2026-12-22/README.md#how-long-the-process-must-live)). Under Proton, Wine catches the
crash first, which should give it that time (inferred, not tested).

It is reported as [Mesa #17329](https://gitlab.freedesktop.org/mesa/mesa/-/work_items/17329) (2026-12-18, RX 7600 XT, open, no
fix found on 2026-12-22). [Mesa #17342](https://gitlab.freedesktop.org/mesa/mesa/-/work_items/17342) meets the same missing
check in another way (the 32-bit address range is full); that way was not tested.

## Since when

Three released versions were built from their git tags and run in the same test:

| Version | When the copy of a shader fails |
|---|---|
| 26.0.0 | crash before anything is written to the cache: the next start is fine |
| 26.1.0, 26.3.1, Fedora's 26.3.2, main at `1d3d8dd` | the entry with the gap is written: the next start can crash too |

26.2.0 and 26.3.0 have the same order of steps as 26.1.0 (source read). So the lasting damage came with 26.1. TGOS's base has Mesa
26.3.1 (KI-222).

## What a player can do

Delete the shader cache; it is built again. For Steam games it is the folder whose name starts with `mesa_shader_cache` under
`steamapps/shadercache/<the game's number>/`, for other programs `~/.cache/mesa_shader_cache*`. **[UNTESTED]** on a real
system; in the test, a start with an empty cache is fine. An update of Mesa has the same effect, because another build of Mesa
does not read the old entries (tested). A game that keeps a Vulkan pipeline cache of its own can have saved the gap there too (seen
by the reviewer on main); then that file has to go as well.

## The change

[radv-shader-out-of-memory.diff](patches/bugs-2026-12-22/radv-shader-out-of-memory.diff), against main at `1d3d8dd`, 66 lines
added and 16 removed in seven files. The change has three parts:

- **Pipelines and shader objects:** every place that copies a shader to the card for them now looks whether it worked. If not, it
  frees what was made and returns `VK_ERROR_OUT_OF_DEVICE_MEMORY` to the game, before the pipeline gets into the cache. That is the
  answer that Vulkan has for this case.
- **Ray tracing pipelines:** their shaders were checked already, but not the small one that the driver adds at the start (the
  "prolog"). A failure there crashed the game, though not at the next start.
- **Copying an image** with the graphics engine, as the driver does on older cards (seen on GFX8 and GFX9: RX 400, RX 500, Vega): with
  the first part, a failure now reaches the function's own way out, which used memory that was never set. It is now set to zero first.

The change has no new code comment, because Mesa wants those from a person. It needs work of its own for the 26.3 branch, which was
not tried.

## What was tested, and what was not

Level: UNIT, a test of the driver **without a graphics card**. Mesa's own `drm-shim` stands in for the kernel, and a small
wrapper refuses new buffers in graphics memory. Record: [evidence](../../evidence/upstream-bugs-2026-12-22/README.md#radv)
(E-401).

| | memory full | next start, memory free |
|---|---|---|
| 26.1.0, 26.3.1, Fedora 45's 26.3.2 and main, graphics and compute pipelines | crash, or (main, compute) a pipeline without its shader that is called a success | **crash** |
| main with the change, eight cases | `VK_ERROR_OUT_OF_DEVICE_MEMORY` | all fine |

One refusal is enough. The changed driver was also run with AddressSanitizer, a leak check and Mesa's assertions: nothing found.

An independent reviewer found the second and the third part of the change, and that the lasting damage is a race
([report](../../evidence/upstream-bugs-2026-12-22/review-REPORT.md)). Their test, which lets the failure move through every shader
of a pipeline, is part of the record now.

Not shown:

- **A real card with full memory, and a real game.** On a real card a pipeline can fail in other ways as well.
- That the game goes on. It is now told that the memory is full, and a game may well give up on that. What the change
  promises is that the next start works.
- Every pipeline of the driver's own. It has many small ones for copying and clearing. Five kinds were tested.

## If the owner wants to send it

1. Build Mesa with the change and run it on the development PC first. Mesa expects the sender to have tested the change and to
   understand it.
2. Write a merge request that refers to #17329, or a comment there, in your own words. The useful new facts are: it can be
   reproduced without a card, one refusal is enough, compute pipelines are called a success, and the lasting damage began with
   26.1.
3. Put `Assisted-by: LLM` or `Generated-by: LLM` in the commit message, as Mesa's rules ask. Do not name the model and do not
   use `Co-authored-by`.
4. The change is under Mesa's licence (MIT), not under this repository's Apache-2.0.
