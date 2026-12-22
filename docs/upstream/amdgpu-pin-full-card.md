# The game boost and amdgpu: the picture stands still when the card's memory is full (KI-82, KI-245)

**Status: notes for the owner. Nothing has been filed, and there is no patch for the faults on this page.** Parts A and B: the reasons, with the places in the source, are in the [record](../../evidence/fixes/vram-full/README.md). Both were shown with the kernel's own
memory manager in a user-mode kernel without a card (E-443, UNIT, [kernel-run](../../evidence/fixes/vram-full/kernel-run/README.md)), and the first one on a Radeon RX 9070 XT
([E-444](../../evidence/fixes/vram-full/README.md#5-the-run-on-the-development-pc-e-444-physical), PHYSICAL). This is the kernel's half of KI-82; Mesa's half is [mesa-enomem-retry.md](mesa-enomem-retry.md).

**Added on 2026-12-22 (E-447, E-448):** what a failed pin does to other programs (in part B), why a program's own submission is refused (part C), and who stays without protection (part D). KWin's "Invalid argument" is another fault, a check
that comes before the pin and matters only with tearing. It has a page and a patch of its own: [amdgpu-async-flip-full-card.md](amdgpu-async-flip-full-card.md).

## A. The boost and Linux 7.3: a favoured game pushes the compositor's pictures out

**Where it would go:** the boost's own project, [dmemcg-booster](https://gitlab.steamos.cloud/holo/dmemcg-booster), and as a hint to
[Bazzite 6388](https://github.com/ublue-os/bazzite/issues/6388) (7.2.9 good, 7.3.4 bad). The booster's rules about AI and how it takes reports were not looked up.

**The useful new fact:** since Linux 7.3 (`bbc744c062f8` and `3d33e9c726d6`) each new buffer of a program below its `dmem.low` pushes out memory that has no protection. Up to 7.2 a game's buffer that found
the card full went to the PC's own memory and pushed nothing out. `dmemcg-booster` 0.1.3 (its newest commit on 2026-12-22) protects `app.slice` and leaves `session.slice` at 0, so on KDE the memory without protection
includes KWin's and Xwayland's. In the user-mode kernel, with the development PC's settings, 7.2.9 leaves all of KWin's 12 MiB on the card and 7.3.6 none; with a share for `session.slice` all stay. [gnome-vram-booster](https://github.com/sachesi/gnome-vram-booster/blob/main/docs/usage.md), a separate project for GNOME, protects `session.slice` with the whole card by default, for this
reason.

The smallest change is one more name in `propagate_dmem_activation()`: `name == "app.slice" || name == "session.slice" || name == user_service_name`. It would also keep `plasmashell` on the card
(363 MB on the development PC), which the booster means to push out.

**Measured (E-444, PHYSICAL):** with a program that fills a Radeon RX 9070 XT under Plasma, 153 to 280 refused pictures in each of five turns of 25 s with `session.slice` at 0, and none in five turns with the whole card; the filling program
ran 8.8 % slower. TGOS sets the value itself ([D-206](../decisions.md#d-206)), and normally does nothing once the booster does it.

## B. amdgpu: the picture's pin does not wait for busy memory

**Where it would go:** a comment on [drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239), and later a patch to `amd-gfx`. The kernel accepts an AI's help if it is named; only the sender may sign
([rules](README.md#what-each-project-says-about-ai)).

**The fact:** `f06e2167055f` ("drm/amdgpu: remove pointless ttm_eu usage from DM", Linux 5.19) took the ww ticket out of `prepare_fb`. The ticket had been added in 2019 so that the
display's buffer "can preempt busy bo". Without one, `ttm_bo_evict_alloc()` stops after the rounds that only try locks, and a pin on a full card fails if the game holds its lock at that moment. This is four years old, so
it explains why a pin can fail, and not why the reports became more in 7.3. Nobody was found to have reported this link (web search and the git history of mainline and `amd-staging-drm-next`, 2026-12-22; the tracker
itself was not searched, see the README's rule for reading).

**A pin that fails has pushed out other programs' memory first** (THEORETICAL, read in 7.3.6-ogc4). `ttm_bo_evict_alloc()` (`ttm_bo.c:746-759`) goes through the card's buffers and pushes out each one whose lock is free at that moment. It
goes through them a second time for memory that `dmem.low` protects. It stops only when the picture fits, and the picture needs one free piece: 32 or 64 MiB for a compressed 4K picture on this generation of cards. If it never fits, the pin
fails, and the other buffers stay pushed out until their own programs' next submissions find room again. So one refused picture can cost every program on the card its memory, except what is pinned or locked.

**A ticket alone is not enough** (0 of 20 pins with a busy game, like today's way without one). `reservation_ww_class` is a wait-die class: a younger ticket that already holds a lock (the picture's own) does not wait for an older one, it gets
`-EDEADLK`, which TTM turns into `-ENOSPC` and then `-ENOMEM`. KWin's ticket would be younger than that of the game's running submission. So the pin would have to let go of the picture, wait, and try again **with
the same ticket**. The game's next submissions are then the younger ones, and KWin waits instead of failing: 20 of 20 pins. A new ticket for each try does not help (0 of 20).

What a patch has to solve, and why no code stands here:

- It must release the picture's lock on every way out, and not spin while an older submission holds the game's lock. The clean way is to wait for the lock that was contended, but TTM does not
  tell its caller which one that was. Trying again without that makes the kernel's lock checks warn (`ww_ctx->contending_lock != ww`, seen). Intel's driver has the same gap: `xe_validation.c` asks to "make TTM stop converting
  -EDEADLK to -ENOMEM", and until then tries once more with all other submissions kept out.
- How long may it try? A commit that waits holds up the screen as well.
- May a non-blocking commit wait here at all? Or should TTM hand `-EDEADLK` up instead?

**Before anybody sends one:** write it for amdgpu, try it with the driver of the kernel run, and run it on a card with full memory.

## C. TTM: a program's submission is refused although the PC's memory has room

**Where it would go:** nowhere now. Upstream knows the fault, and a series against it is posted (below). A result from a real card could be a useful answer to that series.

**The fact:** "Not enough memory for command submission!" need not mean that memory is missing. When a submission looks for room on a full card, it can meet a lock that an older submission holds. The kernel's rule for such locks then answers
`-EDEADLK`: let go and start again. TTM turns that into `-ENOSPC` (`ttm_bo_util.c:868-871`). It goes on to the next allowed place only for `-EBUSY` (`ttm_bo.c:1006-1008`), so the PC's memory is not tried, and the program gets `-ENOMEM`.
radeonsi gives up after one such answer, which ends Xwayland ([mesa-enomem-retry.md](mesa-enomem-retry.md)).

- **UNIT (E-448):** shown with the kernel's own TTM and locks in a user-mode kernel, by two stand-ins written independently, on 7.3.6-ogc4 and on mainline of 2026-12-21. The numbers, the path and two experiments that are not patches:
  [kernel-run, section 4](../../evidence/fixes/vram-full/kernel-run/README.md#4-can-a-programs-own-submission-bring-its-buffers-back-while-the-game-is-busy).
- **It does not hit every buffer.** An ordinary buffer that was pushed out into the PC's memory stays there, and the submission works. Refused are buffers that may lie on the card only, or that have no place at all.
- **The likely one is radeonsi's ring for vertex attributes** (THEORETICAL, read in Mesa 26.3.1): every graphics submission names it, it may lie on the card only, and it has no place after it was pushed out. On the PC, Xwayland, Steam, KWin and three
  other programs each held one or two buffers without a place, all of 11,010,048 bytes (PHYSICAL, [readings](../../evidence/physical/ki-82-readings-2026-12-22.md)). Mesa's formula gives exactly this size for a card of this generation with
  four shader engines (`ac_gpu_info.c:1746-1777`; that this card has four was not read on the PC). RADV makes a ring of the same size, so the size alone does not tell which of the two drivers made it. Which buffer was refused in the two
  real cases is **not known**: nothing logged it.

**Upstream's series** lets TTM take the locks through the submission's own `drm_exec`. The back-off then reaches the submission, which can let go and start again. Four pages were opened on 2026-12-22, through a tool that summarizes them:

| Date | Page | What it shows |
|---|---|---|
| 2024-07-10 | [PATCH 6/7, Christian König](https://lists.freedesktop.org/archives/dri-devel/2024-July/461638.html) | "support using drm_exec during eviction v2". The aim is to "avoid returning -ENOMEM on heavily contended domains". With it, `-EDEADLK` is no longer turned into `-ENOSPC` |
| 2026-07-03 | [PATCH 00/10, Natalie Vock](https://lkml.iu.edu/2607.0/07181.html) | The series taken up again. Her case is this one: a game holds nearly all of the card and submits a lot, trying the locks fails, little else can be pushed out, and the allocation fails |
| 2026-07-06 | [PATCH v2 09/10, Natalie Vock](https://lkml.iu.edu/2607.0/10119.html) | The same change in its fourth form |
| 2026-07-10 | [PATCH 11/12, Christian König](https://lkml.iu.edu/2607.1/07348.html) | Another form of it, in a series of his own |

Mainline of 2026-12-21 still has the conversion to `-ENOSPC`. The series was not built or tried here (**[UNTESTED]**). By its list of files it changes `amdgpu_cs.c` and not the display code, so the pin of part B would stay as it is.

## D. What stays without protection: programs without the focus

**Where it would go:** the boost's project, as part A. It is that project's design (the game first), not an error in it.

`app.slice` has the whole card as `dmem.low`, but of the programs in it only the one with the focus has a mark of its own. Two programs in `app.slice` are compared by their own marks only: the kernel gives a direct child of their common parent no
share of the parent's protection (THEORETICAL: `dmem_cgroup_state_evict_valuable()`, `kernel/cgroup/dmem.c:355`, and `page_counter_calculate_protection()`, `mm/page_counter.c:454-458`). So a game with the focus still pushes a browser or a chat
program off a full card, and their drivers can then be refused as in part C. That the mark moves with the focus was seen on the PC (PHYSICAL, [readings](../../evidence/physical/ki-82-readings-2026-12-22.md)). [D-206](../decisions.md#d-206)
protects the desktop and changes nothing here (KI-249).
