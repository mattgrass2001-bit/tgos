# Mesa: one failed submission for lack of memory kills Xwayland or the desktop (KI-82)

**Status: a tested code change and notes for the owner. Nothing has been filed.** Mesa does not accept text written by
an AI in comments, commit messages or merge requests ([the rules](README.md#what-each-project-says-about-ai)). So the
sections below are notes to understand the fault, **not text to paste**.

## The fault, in short

When the graphics card's memory is full, the kernel can refuse a program's drawing commands with `-ENOMEM` ("not enough
memory right now"). Older Mesa waited a millisecond and tried again until it worked. Since **Mesa 26.0** the OpenGL
driver for Radeon cards (radeonsi) gives up after the first refusal, says the graphics context is lost, and calls
`abort()` in every program that did not ask for a robust context. Xwayland is one of those programs. When it dies, Steam
and every game that runs under Proton die with it. That is what happened on the development PC on 2026-12-14 (KI-82,
Fortnite, Mesa 26.3.1).

## Where it came from

[Mesa MR 38798](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/38798) (merged 2025-12-05), commit
`0724428d5504`, "winsys/amdgpu: retry the CS ioctl on -ENOMEM only if GDS OA is used". It changed the loop in
`amdgpu_cs_submit_ib_kernelq()` (`src/gallium/winsys/amdgpu/drm/amdgpu_cs.cpp`) from "retry while the answer is
`-ENOMEM`" to "retry only if the process uses GDS ordered append", a special unit that Mesa's test suites use. The commit
says that the retry is not needed otherwise.

| Version (read at its git tag) | On `-ENOMEM` |
|---|---|
| 25.0.0, 25.2.8, 25.3.0, 25.3.3 | tries again every 1 ms, without limit |
| 26.0.0, 26.1.3, 26.3.1, main at `8b05313634e` (2026-12-20) | gives up at once, unless the process uses GDS ordered append |

The open issue [Mesa #16098](https://gitlab.freedesktop.org/mesa/mesa/-/work_items/16098) describes the same crash, but its
text says that it is not a regression. This table shows that it is one. RADV, Mesa's Vulkan driver for the same cards,
still tries again for up to one second (`radv_amdgpu_cs.c`). No open merge request that fixes this was found on
2026-12-21.

## The change

[mesa-amdgpu-cs-retry.diff](patches/bugs-2026-12-21/mesa-amdgpu-cs-retry.diff), two lines, against main at
`8b05313634e`: try again every millisecond for up to one second, the limit that RADV has. Processes that use GDS ordered
append keep trying without limit, as today.

## What was tested, and what was not

Level: a driver test **without a graphics card** (neither PHYSICAL nor VIRTUAL). Mesa's own `drm-shim` stands in for the
kernel and says it is an RX 9070 XT (gfx1201). A small wrapper makes the chosen number of submissions fail with
`-ENOMEM`. Record: [evidence](../../evidence/upstream-bugs-2026-12-21/README.md#mesa) (E-330).

| Mesa | 1 refused submission | 50 in a row | refused for good |
|---|---|---|---|
| 25.2.8 (Ubuntu's package) | goes on | goes on | hangs without end |
| 26.3.2 (Fedora 45's package) | **aborts** | aborts | aborts |
| main, unchanged | **aborts** | aborts | aborts |
| main with the change | goes on | goes on (longest frame about 0.1 s) | aborts after one second |

With a robust context, unchanged main reports a lost context after one refusal and draws nothing more; with the change it
goes on.

Not shown:

- **Nothing ran on a real card with full memory.** That one second is long enough in practice is not known. On the
  development PC the kernel refused framebuffer pins over a span of eleven seconds, but refused submissions only within
  about one second (five at 19:17:59, one more at 19:18:00). So the change might have saved that session, or not.
- A shortage longer than one second still ends the program. A complete cure would keep the context after `-ENOMEM` and
  drop the frame, which is what #16098 asks for. That is a larger change.
- While it waits, the program that draws stands still for up to one second.

## If the owner wants to send it

1. Build and run Mesa with the change on the development PC first. Mesa expects the sender to have tested the change and
   to understand it.
2. Write a comment on #16098, or a merge request, in your own words. The useful new facts are: it is a regression of MR
   38798, it is reproducible without a card, and RADV already waits one second.
3. Put `Assisted-by: LLM` or `Generated-by: LLM` in the commit message, as Mesa's rules ask. Do not name the model and do
   not use `Co-authored-by`.
4. The change is under Mesa's licence (MIT), not under this repository's Apache-2.0.
