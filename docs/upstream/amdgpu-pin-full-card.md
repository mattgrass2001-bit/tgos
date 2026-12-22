# amdgpu and the game boost: the picture stands still when the card's memory is full (KI-82, KI-245)

**Status: notes for the owner, from reading the source (THEORETICAL). Nothing has been filed, and no patch has been compiled or run.** The reasons, with the places in the source, are in
the [record](../../evidence/fixes/vram-full/README.md). This is the kernel's half of KI-82; Mesa's half is [mesa-enomem-retry.md](mesa-enomem-retry.md).

## A. amdgpu: the picture's pin does not wait for busy memory

**Where it would go:** a comment on [drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239), and later a patch to `amd-gfx`. The kernel accepts an AI's help if it is named; only the sender may sign
([rules](README.md#what-each-project-says-about-ai)).

**The useful new fact:** `f06e2167055f` ("drm/amdgpu: remove pointless ttm_eu usage from DM", Linux 5.19) took the ww ticket out of `prepare_fb`. The ticket had been added in 2019 so that the
display's buffer "can preempt busy bo". Without one, `ttm_bo_evict_alloc()` stops after the rounds that only try locks, and a pin on a full card fails if the game holds its locks at that moment.
Nobody was found to have reported this link (web search and the git history of mainline and `amd-staging-drm-next`, 2026-12-22; the tracker itself was not searched, see the README's rule for reading).

**A ticket alone is probably not enough.** `reservation_ww_class` is a wait-die class: a younger ticket that already holds a lock (the picture's own) does not wait for an older one, it gets
`-EDEADLK`, which TTM turns into `-ENOSPC` and then `-ENOMEM`. KWin's ticket would be younger than that of the game's running submission. It has to let go of the picture and try again **with the same
ticket**. The game's next submissions are then the younger ones, and KWin waits instead of failing. The idea, not compiled:

```c
	ww_acquire_init(&ticket, &reservation_ww_class);
again:
	r = dma_resv_lock(rbo->tbo.base.resv, &ticket);
	/* reserve the fence slots and pin, as today */
	if (r == -ENOMEM && time_before(jiffies, give_up)) {
		dma_resv_unlock(rbo->tbo.base.resv);
		goto again;		/* same ticket: it gets older against each new submission */
	}
	ww_acquire_fini(&ticket);
```

Open questions for that patch: how long to try (a commit that waits holds up the screen as well), whether a non-blocking commit may wait here at all, and whether TTM should hand `-EDEADLK` up instead.
**Before anybody sends it:** compile it, show the fault and the cure with TTM's own tests (`drivers/gpu/drm/ttm/tests`), and run it on a card with full memory.

## B. dmemcg-booster: the compositor has no share

**Where it would go:** the project's own [repository](https://gitlab.steamos.cloud/holo/dmemcg-booster). Its rules about AI and how it takes reports were not looked up.

Version 0.1.3 (its newest commit on 2026-12-22) protects `app.slice` and leaves `session.slice` at 0. On a full card the program with the focus may then push out KWin's and Xwayland's buffers before
its own. [gnome-vram-booster](https://github.com/sachesi/gnome-vram-booster/blob/main/docs/usage.md), a separate project for GNOME, protects `session.slice` with the whole card by default, for this reason.
The smallest change is one more name in `propagate_dmem_activation()`: `name == "app.slice" || name == "session.slice" || name == user_service_name`.

**Before anybody sends it:** the measurement of [D-205](../decisions.md#d-205). Without one it is an opinion. It would also keep `plasmashell` on the card (363 MB on the development PC), which the booster means to push out.
