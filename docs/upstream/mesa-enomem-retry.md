# Mesa: one refused submission for lack of memory kills Xwayland or the desktop (KI-82)

**Status: a tested code change and notes for the owner. Nothing has been filed.** Mesa does not accept text written by
an AI in code comments, commit messages or GitLab comments ([the rules](README.md#what-each-project-says-about-ai)). So
the sections below are notes to understand the fault, **not text to paste**.

## The fault, in short

When the graphics card's memory is full, the kernel can refuse a program's drawing commands with `-ENOMEM` ("not enough
memory right now"). Older Mesa waited a millisecond and tried again until it worked. Since **Mesa 26.0** the OpenGL
driver for Radeon cards (radeonsi) gives up after the first refusal, says the graphics context is lost, and calls
`abort()` in every program that did not ask for a robust context. Xwayland is one of those programs. When it dies, Steam
and every game that runs under Proton die with it. The log of the development PC's failure of 2026-12-14 shows exactly
this abort (KI-82, Fortnite, Mesa 26.3.1).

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
text says that it is not a regression. The table shows that the abort after a single refusal is one. RADV, Mesa's Vulkan
driver for the same cards, still tries again for up to one second (`radv_amdgpu_cs.c`). No open merge request that fixes
this was found on 2026-12-21 (titles and descriptions searched).

The kernel's half of the problem is reported too:
[drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239) (2026-12-03, open, no answer yet, RX 9070 XT) shows
with measurements that the card was full (15.5 to 16.1 of 16.3 GB) while about 60 GB of system memory for graphics stayed
free, and asks why the kernel refuses instead of moving the game's buffers out.

**Added on 2026-12-22 (E-448), notes and not text to paste:** the refusal need not mean that memory is missing. In a user-mode kernel (UNIT) it came from a lock that another program held at that moment. There a stand-in that tried again as RADV does got
through 20 of 20 times, after at most six tries; it was not radeonsi and not a card. The buffer most likely refused is radeonsi's own ring for vertex attributes (THEORETICAL; which one it was on the PC is not known). Details:
[amdgpu-pin-full-card.md, part C](amdgpu-pin-full-card.md#c-ttm-a-programs-submission-is-refused-although-the-pcs-memory-has-room).

## The change

[mesa-amdgpu-cs-retry.diff](patches/bugs-2026-12-21/mesa-amdgpu-cs-retry.diff), against main at `8b05313634e`: try again
every millisecond for up to one second after the first refusal. One second is RADV's limit. Processes that use GDS ordered
append keep trying without limit, as today. The change has no new code comment, because Mesa wants those from a person;
the comment that is already in the loop speaks only of GDS and needs a sentence more.

## What was tested, and what was not

Level: UNIT, a test of the driver **without a graphics card**. Mesa's own `drm-shim` stands in for the
kernel and says it is an RX 9070 XT (gfx1201). A small wrapper makes the chosen number of submissions fail with
`-ENOMEM`. Record: [evidence](../../evidence/upstream-bugs-2026-12-21/README.md#mesa) (E-330).

| Mesa | 1 refused submission | 50 in a row | refused for good |
|---|---|---|---|
| 25.2.8 (Ubuntu's package) | goes on | goes on | hangs without end |
| 26.3.2 (Fedora 45's package) | **aborts** | aborts | aborts |
| main, unchanged | **aborts** | aborts | aborts |
| main with the change | goes on | goes on (longest frame under 0.1 s) | aborts after one second |

With a robust context, unchanged main reports a lost context after one refusal and draws nothing more; with the change it
goes on. An independent reviewer found that the first version started its clock before the first submission, so that one
slow refusal could use up the whole second. That is changed and tested (a refusal that takes 1.1 s is now tried again).

Not shown:

- **Nothing ran on a real card with full memory.** That one second is long enough in practice is not known. On the
  development PC the kernel refused to pin the screen's picture over a span of eleven seconds, but refused submissions
  only from 19:17:59 (five times) to 19:18:00 (once). So the change might have saved that session, or not.
- A shortage longer than one second still ends the program. A complete cure would keep the context after `-ENOMEM` and
  drop the frame, which is what #16098 asks for. That is a larger change.
- While it waits, the program that draws can stand still for up to one second, and for each of its contexts in turn.
- The pinning of the screen's picture is the kernel's part, and this change does nothing about it.

## If the owner wants to send it

1. Build Mesa with the change and run it on the development PC first. Mesa expects the sender to have tested the change
   and to understand it.
2. Write a comment on #16098, or a merge request, in your own words. The useful new facts are: the abort after one
   refusal came with MR 38798, it can be reproduced without a card, and RADV waits one second.
3. Put `Assisted-by: LLM` or `Generated-by: LLM` in the commit message, as Mesa's rules ask. Do not name the model and do
   not use `Co-authored-by`.
4. The change is under Mesa's licence (MIT), not under this repository's Apache-2.0.
