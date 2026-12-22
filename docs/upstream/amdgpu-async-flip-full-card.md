# Linux kernel, amdgpu: with tearing on, a picture that was pushed off a full card is refused (KI-82, KI-247)

**Status: a patch with unit tests, not sent, and not ready to send.** On a real card with the unpatched driver the refusal was seen once, with each refused picture off the card ([E-446](#what-a-card-showed-e-446)). That is
one event, and which condition in the driver refused was not traced. The patched driver has not run on a card. The kernel accepts patches made with an AI if
a person signs and sends them ([the rules](README.md#what-each-project-says-about-ai)). The patch has no `Signed-off-by`: only the sender may add it.

## The fault, in short

A game can ask that its pictures are shown at once, without waiting for the screen (tearing; the kernel calls it an async flip). amdgpu allows that only if the old and the new picture lie in the same kind of memory. It looks where they
lie **now**. On a card with its own memory the picture on the screen always lies on the card. If the card is full, the next picture may have been pushed out into the PC's memory, and amdgpu refuses the flip with `-EINVAL`, "Invalid
argument".

That refusal is not needed. A picture on such a card can be shown only from the card's own memory, and the next step of the same commit, the pin, would bring it back there or fail. But the check comes before the pin, so the pin
is never reached.

**Who can meet it:** a card with its own memory, a kernel with the check (mainline from 7.2 on, and in an older form from the commit of 2023 until 6.13; not 6.14 to 7.1; stable kernels were not checked), a compositor that tears, and a card so full that pictures are pushed off it. From Linux 7.3 on that last part is more likely where a boost protects games and not the
desktop ([amdgpu-pin-full-card.md](amdgpu-pin-full-card.md), part A). TGOS avoids that part on `dev`, unreleased ([D-206](../decisions.md#d-206)).

## What the logs show

- **KWin:** `Atomic commit failed: Invalid argument`, one line for each refused commit at most.
- **The kernel: nothing by default.** Only with DRM's debug messages for atomic commits on: `[CRTC:..] async flips are only supported for fast updates`. It prints the same line for a flip that needs a full update, so the line alone
  does not tell the two apart.

In the second case on the development PC (Radeon RX 9070 XT, `7.3.6-ogc4`) KWin logged 11 commits with "Invalid argument" and 6 with "Cannot allocate memory" within 26 seconds, next to 7 failed pins
([record](../../evidence/physical/ki-82-second-case-2026-12-21.md)). The game had allowed tearing, and it wanted more memory than the card has ([readings](../../evidence/physical/ki-82-readings-2026-12-22.md)). That fits this fault.
Whether KWin was tearing at those moments, and where the refused pictures lay, was not logged.

## What a card showed (E-446)

PHYSICAL, 2026-12-22, the same PC, the **unpatched** driver of `7.3.6-ogc4`, KWin 6.8.4. A test program held the card's memory and drew nothing. A fullscreen window showed 20 pictures per second and asked for tearing in 11 of the 15 traced turns
([record](../../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/README.md)).

- **The refusal, once.** In one of six turns with tearing and without a share for the desktop, `amdgpu_dm_atomic_check()` ended three tearing requests of KWin with `-EINVAL` within 41 ms: one commit, then two tests. The new picture
  lay in the PC's memory (GTT) in all three. The first refused test carried the same framebuffer as the refused commit, which fits step 6 below.
- **What KWin did.** It logged one line, for the commit. It showed the next two pictures without tearing and tore again with the third, 93 ms after the refusal. The refused commit fell into a gap
  of 58 ms between two shown pictures; the gap directly before it, which ended 11 ms before the refusal, was 112.5 ms (50 ms asked, cause not known). The window's own list shows no missing picture, only late ones.
- **Without tearing** the driver refused nothing in two of two turns without a share, although KWin's commit thread brought 4 and 14 pictures back from the PC's memory in the pin.
- **With the whole card as the desktop's share** no buffer was moved off the card in 7 of 7 traced turns, 5 of them with tearing. Without it pictures of KWin were, in 8 of 8.

**From the raw traces, read on the PC by one session** (PHYSICAL, [readings](../../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md); the traces are not published, and nobody else has read them):

- **Each check, by where its picture lay.** The four traces hold 19687 checks:

  | Flip | Picture on the card: checks, refused | Picture off the card: checks, refused |
  |---|---|---|
  | tearing | 14172, 0 | 3, **3** |
  | without the async flag | 5486, 0 | 22, 0 |

  4 more tearing checks could not be tied to a buffer; they passed, 8 s before the first picture left the card. The 3 refused checks are the one event above, with two pictures. Of the 22, 20 were commits and 2 were tests.
- **The order at the refusal.** The commit was refused. KWin then tested the same picture with tearing (refused) and at once without (passed), and did the same with a second picture. Its next two commits had no async flag, and their pins
  brought the two buffers back, with later pictures in them.
- **Who pushed the picture out.** Another program, in a group with the right to the whole card, moved the refused commit's buffer off the card 6.8 ms before the commit, while it brought a buffer of 64,880,640 bytes back onto the card (by its size and time one that KWin has open too). The test program had filled the card. The second
  picture had been moved off 1.7 s before its refused test by a thread of KWin.
- **KWin's tests.** 6198 of 7251 tearing tests named the framebuffer and the fence of the last commit, which fits step 4 below.
- **The pin after a push-out.** In the second run a tearing commit passed the check with its picture on the card. The test program pushed the buffer out 29 ms later, before the pin; the pin brought it back and the commit ended without an error, after 43.7 ms.
  From the published files alone this looked like a tearing flip to a picture off the card that had passed the check, and so like a case against the explanation. It is none.

**Not shown:** which of the check's two conditions refused (`amdgpu_dm_crtc_mem_type_changed()` could not be traced on this kernel, and the debug messages were not on); that every tearing flip to a picture off the card is refused (3 checks of one event);
that the refusal can be repeated at will (the other five turns did not get as far); a real game.

## The chain, with the places in the source

Line numbers: `v7.3.6-ogc4`, and mainline `c912c0c963` (2026-12-21) in brackets where it was looked up. KWin is 6.8.4.

1. **The check.** `amdgpu_dm_atomic_check()` refuses an async flip if `amdgpu_dm_crtc_mem_type_changed()` finds a difference: `amdgpu_dm.c:6647-6655` [`:6879-6887`]. That function is at `:6121` [`:6352`]. It reads the current
   place with `get_mem_type()`, `:3623` [`:3682`].
2. **The pin comes later** and allows only the card: `amdgpu_dm_plane_helper_prepare_fb()`, `amdgpu_dm_plane.c:1239-1245`, with `amdgpu_display_supported_domains()`, `amdgpu_display.c:557-579`. Only some APUs may show a picture from the PC's memory.
3. **It works again since 7.2.** The comparison is from 2023, was switched off by mistake in 6.14 and is back since 7.2-rc1. The patch here is for the form since 7.2. The three commits: [patch folder](patches/amdgpu-async-flip-2026-12-22/README.md#where-the-check-comes-from).
4. **KWin's test does not see the picture that is refused.** For a picture that KWin draws itself, it tests a commit before drawing, with the picture drawn last (`drm_egl_layer_surface.cpp:315`). The real commit carries the new one (`:277-281`).
   If KWin shows the game's own buffer directly, the test and the real commit carry the same one. Then only a push-out between the two gives the logged failure. Which way KWin used in the second case is not known.
5. **KWin drops a refused picture.** With one commit waiting it logs the line and does not try again (`drm_commit_thread.cpp:198-202`). With more it merges them, tests, and sends the result; if that works, nothing is logged
   (`:185-196`). So the lines are a lower bound of the refusals.
6. **For the next picture KWin can fall back, without a message.** Its test now carries the refused picture (again for a picture that KWin draws itself). If that one is still off the card, the test with tearing fails, and KWin tests and sends the next picture without tearing
   (`drm_output.cpp:314-325`; with a variable refresh rate it tries that first). That flip is not refused by this check. It has to pin its picture, which works or fails with `-ENOMEM`. Afterwards tearing is tried again.
7. **A picture can also come back by itself:** the compositor's next drawing into it asks for a place on the card. amdgpu does not insist on one while its budget for moving buffers, 8 MB/s for the whole card, is used up (`amdgpu_cs.c:711-790`, `:846-864`).

**So this check alone does not explain a picture that stands still for many seconds.** By steps 5 and 6 it costs single pictures, up to about every second one while they keep being pushed out (read; E-446 saw one refused commit). For a longer standstill the pins have to fail too
([amdgpu-pin-full-card.md](amdgpu-pin-full-card.md), part B), or no new picture arrives.

## How well each part is known

| Part | Level |
|---|---|
| The check, its history, the order of check and pin | THEORETICAL: read in the source, by more than one reader (E-447). That the comparison is what refused in E-446 was not traced |
| The comparison refuses a pushed-out picture that could be shown, and with the patch it does not | UNIT: KUnit with made-up buffers (E-449), five new cases fail before and pass after |
| What KWin does before and after a refusal | THEORETICAL: read in KWin 6.8.4 (E-447). The fallback after a refusal: PHYSICAL, seen once (E-446), its order by the reading of the raw trace |
| KWin's 17 lines, the failed pins, a game that had allowed tearing | PHYSICAL, one PC |
| That those "Invalid argument" lines came from this check | Not known. E-446 makes it more likely, no more |
| A tearing flip to a picture off the card is refused | PHYSICAL, seen once, in 1 of 6 turns (E-446): 3 of 3 such checks, all of one event, and 0 of 14172 with the picture on the card (the counts by the reading of the raw traces on the PC, [readings](../../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md)). No reliable way to repeat it. The tools: [tearing test](../../evidence/fixes/vram-full/tearing/README.md) |
| With a share for the desktop, and tearing on, its pictures stay on the card | PHYSICAL, 5 of 5 traced turns with tearing (E-446), each with a full card for about 4 s |
| The patched driver on a card | **[UNTESTED]** |

## What upstream already has

- Mainline of 2026-12-21 has the check unchanged.
- **The same refusal on APUs was discussed in June 2026**, "[RFC PATCH] drm/amd/display: Pin native scanout to VRAM on large-carveout APUs" ([thread](https://ratatoskr.run/dri-devel/2026/06/17137638/t), read on 2026-12-22 through a
  tool that summarizes the page). There the pictures are split between the two kinds of memory. A display maintainer said that the hardware cannot change between them in an immediate flip. One suggestion was to pin the new picture to
  the kind of memory of the one on the screen. No patch was agreed. This patch does not contradict that: on a card with its own memory the kind never changes.
- [Horizon issue 12130](https://github.com/horizon-rust/horizon/issues/12130) (November 2026, closed there, kernel 7.2.11, KWin, an APU): "Atomic commit failed: Invalid argument" several times a second with tearing, and none without. It also
  reports "Atomic commit failed: EBUSY", which the second case does not have. E-446 had five such lines, all before the card was filled, so they were not about memory. A maintainer there says that amdgpu refuses the async flips, without a trace. The cause was not shown, and it is another kind of device. Read through the same kind of tool.
- The kernel's tracker for amdgpu was not searched ([why](README.md#what-each-project-says-about-ai)). A person should look there before sending.

## What is attached

[patches/amdgpu-async-flip-2026-12-22/](patches/amdgpu-async-flip-2026-12-22/README.md): the patch against mainline with its KUnit cases, a backport of the code for `7.3.6-ogc4`, the test outputs, the limits, and the questions the maintainers
would likely ask. It is kernel code under GPL-2.0-only.

## If the owner wants to send it

- **Where:** the `amd-gfx` list, with the maintainers and `dri-devel`. Take the names and addresses from the file `MAINTAINERS`, section "AMD DISPLAY CORE", on the day of sending: `scripts/get_maintainer.pl` prints them for the patch.
- **First a better result from a card.** The kernel's `coding-assistants.rst` asks for a reproducer and warns that reports without one may be ignored. One refusal in six turns is not a reproducer. The patched driver cannot be tried on the owner's PC, which loads only signed modules. What the comparison must show is in the
  [patch folder](patches/amdgpu-async-flip-2026-12-22/README.md#what-is-missing-before-it-can-be-sent).
- Read the patch until you can explain each line. Then put your name in the `From:` line, add your `Signed-off-by`, and bring the changelog's paragraph on hardware up to date.
- Keep the note on the use of an AI, which stands below the `---` in the patch.
- When to send kernel patches at all is decided: only once TGOS is in its final release state (owner, 2026-12-15).
