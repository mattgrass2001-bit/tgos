# The game boost and amdgpu: the picture stands still when the card's memory is full (KI-82, KI-245)

**Status: notes for the owner. Nothing has been filed, and there is no patch.** The reasons, with the places in the source, are in the [record](../../evidence/fixes/vram-full/README.md). Both faults were shown with the kernel's own
memory manager in a user-mode kernel without a card (E-443, UNIT, [kernel-run](../../evidence/fixes/vram-full/kernel-run/README.md)), and the first one on a Radeon RX 9070 XT
([E-444](../../evidence/fixes/vram-full/README.md#5-the-run-on-the-development-pc-e-444-physical), PHYSICAL). This is the kernel's half of KI-82; Mesa's half is [mesa-enomem-retry.md](mesa-enomem-retry.md).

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
