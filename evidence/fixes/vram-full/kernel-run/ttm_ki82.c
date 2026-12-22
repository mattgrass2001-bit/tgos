// SPDX-License-Identifier: GPL-2.0
/*
 * Who loses its place when the graphics card's memory is full? (TGOS, KI-82, E-443)
 *
 * A stand-in for a card, for a user-mode kernel without any hardware. The memory manager (TTM) and the control groups (dmem) are the kernel's own code; the "card" is TTM's
 * mock manager of its KUnit tests, 64 MiB large, with a second one for the PC's memory that a card can use. Nothing is copied, only places are given and taken.
 *
 * One command per write to /sys/kernel/debug/ki82, carried out in the program that writes, so its control group is the one that is charged:
 *   new OWNER COUNT KIB      buffers that may lie on the card or in the PC's memory, as RADV asks for them. All buffers of the owner "game" share one lock (RADV's local buffers)
 *   busy HOLD GAP TOTAL      from now on for TOTAL ms the game's lock is held for HOLD ms at a time with a ticket, as amdgpu_cs_ioctl() does, with GAP ms between. The kernel here
 *                            counts time in steps of 10 ms, so use GAP 0: the next submission takes the lock at once
 *   pin OWNER MODE LIMIT     bring the owner's first buffer onto the card and pin it, as amdgpu_dm_plane_helper_prepare_fb() does with KWin's picture
 *                            MODE today: no ticket, one try. ticket: with a ticket, one try. The others let go and try again for up to LIMIT ms: poll without a ticket,
 *                            fresh with a new ticket each time, again with the same ticket
 *   show TEXT                where everybody's buffers are
 *
 * Added for a program's own command submission:
 *   prepare OWNER START COUNT   COUNT buffers of 1 MiB, each with its own lock (a buffer that a submission lists), put to START: card, pc (GTT), system (TTM_PL_SYSTEM: neither) or
 *                            none (no place at all, as an AMDGPU_GEM_CREATE_DISCARDABLE buffer after its eviction) or temp (in the PC's memory with TTM_PL_FLAG_TEMPORARY, as a buffer
 *                            whose move in two steps was cut off after the first). Do this before "busy"
 *   cs OWNER KIND AGE        one submission with all these buffers, as amdgpu_cs_parser_bos() does it: one ticket, the owner's root lock, the buffers' locks, then amdgpu_cs_bo_validate()
 *                            for each. KIND cardonly: preferred and allowed on the card only. pref: preferred on the card, allowed in the PC's memory too, moves allowed (so the card alone
 *                            is tried first, then both). both: the same without a move budget, or a buffer that prefers both (both at once, the PC's memory as TTM_PL_FLAG_FALLBACK).
 *                            AGE now: the ticket is taken now, so it is younger than that of a submission which is running. older: the submission waits with its fresh ticket, without any
 *                            lock, until the game has taken its next one
 *   pinall OWNER             pin all buffers of the owner where they are
 *   rearm                    switch the kernel's lock checks on again; they switch themselves off after their first warning
 *   drop                     free everything
 */
#include <linux/cgroup_dmem.h>
#include <linux/debug_locks.h>
#include <linux/debugfs.h>
#include <linux/delay.h>
#include <linux/kthread.h>
#include <linux/module.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <linux/version.h>
#include <drm/drm_device.h>
#include <drm/drm_drv.h>
#include <drm/drm_gem.h>
#include <drm/drm_vma_manager.h>
#include <drm/ttm/ttm_bo.h>
#include <drm/ttm/ttm_device.h>
#include <drm/ttm/ttm_placement.h>
#include <drm/ttm/ttm_tt.h>
#include "ttm_mock_manager.h"

#define CARD (64u << 20)
#define PC_MEMORY (256u << 20)

struct ki82_bo {
	struct ttm_buffer_object bo;
	struct list_head link;
	char owner[16];
};

static struct ttm_device ttm;
static struct drm_vma_offset_manager offsets;
static struct address_space mapping;
static struct device *dev;
static const struct drm_driver no_driver;
static struct drm_device no_card = { .driver = &no_driver };		/* only so that the buffers have one */
static struct dmem_cgroup_region *region;
static struct dma_resv game_lock, program_root;		/* the page table's lock of the game and of the submitting program */
static struct task_struct *busy_task;
static LIST_HEAD(bos);
static DEFINE_MUTEX(cmd_lock);
static int hold_ms, gap_ms;
static unsigned long busy_end, busy_stamp;		/* the ticket of the game's submission that runs, 0 when none does */

static struct ttm_tt *ki82_tt_create(struct ttm_buffer_object *bo, u32 flags)
{
	struct ttm_tt *tt = kzalloc(sizeof(*tt), GFP_KERNEL);

	if (tt && ttm_tt_init(tt, bo, flags, ttm_cached, 0)) {
		kfree(tt);
		return NULL;
	}
	return tt;
}

static void ki82_tt_destroy(struct ttm_device *bdev, struct ttm_tt *tt)
{
	ttm_tt_fini(tt);
	kfree(tt);
}

static int ki82_move(struct ttm_buffer_object *bo, bool evict, struct ttm_operation_ctx *ctx,
		     struct ttm_resource *new_mem, struct ttm_place *hop)
{
	ttm_bo_move_null(bo, new_mem);
	return 0;
}

static const struct ttm_place pc_place = { .mem_type = TTM_PL_TT };
static const struct ttm_placement pc_placement = { .num_placement = 1, .placement = &pc_place };

static void ki82_evict_flags(struct ttm_buffer_object *bo, struct ttm_placement *placement)
{
	*placement = pc_placement;
}

static struct ttm_device_funcs funcs = {
	.ttm_tt_create = ki82_tt_create,
	.ttm_tt_destroy = ki82_tt_destroy,
	.move = ki82_move,
	.eviction_valuable = ttm_bo_eviction_valuable,
	.evict_flags = ki82_evict_flags,
};

static void ki82_destroy(struct ttm_buffer_object *bo)
{
	drm_gem_private_object_fini(&bo->base);
	kfree(container_of(bo, struct ki82_bo, bo));
}

/* amdgpu_bo_placement_from_domain(VRAM | GTT) for a new buffer: the card first, then the PC's memory */
static struct ttm_place both_places[] = { { .mem_type = TTM_PL_VRAM }, { .mem_type = TTM_PL_TT } };
static struct ttm_placement both = { .num_placement = 2, .placement = both_places };

static int new_bo(const char *owner, size_t size)
{
	bool local = !strcmp(owner, "game");
	struct ttm_operation_ctx ctx = { .interruptible = true, .resv = local ? &game_lock : NULL };
	struct ki82_bo *k = kzalloc(sizeof(*k), GFP_KERNEL);
	int r;

	if (!k)
		return -ENOMEM;
	strscpy(k->owner, owner, sizeof(k->owner));
	drm_gem_private_object_init(&no_card, &k->bo.base, size);
	if (local)
		dma_resv_lock(&game_lock, NULL);
	r = ttm_bo_init_reserved(&ttm, &k->bo, ttm_bo_type_device, &both, 1, &ctx, NULL, local ? &game_lock : NULL, ki82_destroy);
	if (!r) {
		list_add_tail(&k->link, &bos);
		if (!local)
			dma_resv_unlock(k->bo.base.resv);
	}
	if (local)
		dma_resv_unlock(&game_lock);
	return r;
}

static int busy_thread(void *unused)
{
	while (time_before(jiffies, busy_end) && !kthread_should_stop()) {
		struct ww_acquire_ctx ticket;

		ww_acquire_init(&ticket, &reservation_ww_class);
		if (!dma_resv_lock(&game_lock, &ticket)) {
			WRITE_ONCE(busy_stamp, ticket.stamp);
			msleep(hold_ms);
			WRITE_ONCE(busy_stamp, 0);
			dma_resv_unlock(&game_lock);
		}
		ww_acquire_fini(&ticket);
		if (gap_ms)
			msleep(gap_ms);
	}
	while (!kthread_should_stop())
		msleep(1);
	return 0;
}

static void busy_stop(void)
{
	if (busy_task)
		kthread_stop(busy_task);
	busy_task = NULL;
}

/* What amdgpu_bo_pin() does, after the reservation */
static int validate_and_pin(struct ttm_buffer_object *bo)
{
	struct ttm_operation_ctx ctx = { false, false };
	struct ttm_place place = { .mem_type = TTM_PL_VRAM, .flags = TTM_PL_FLAG_CONTIGUOUS };
	struct ttm_placement placement = { .num_placement = 1, .placement = &place };
	int r = ttm_bo_validate(bo, &placement, &ctx);

	if (!r)
		ttm_bo_pin(bo);
	return r;
}

static int pin(struct ttm_buffer_object *bo, const char *mode, int limit_ms, int *tries)
{
	bool with_ticket = strcmp(mode, "today") && strcmp(mode, "poll");
	bool one_try = !strcmp(mode, "today") || !strcmp(mode, "ticket"), fresh = !strcmp(mode, "fresh");
	unsigned long give_up = jiffies + msecs_to_jiffies(limit_ms);
	struct ww_acquire_ctx ticket;
	int r;

	if (with_ticket)
		ww_acquire_init(&ticket, &reservation_ww_class);
	for (*tries = 1;; (*tries)++) {
		r = ttm_bo_reserve(bo, true, false, with_ticket ? &ticket : NULL);
		if (r)
			break;
		r = validate_and_pin(bo);
		ttm_bo_unreserve(bo);
		if (r != -ENOMEM || one_try || time_after(jiffies, give_up))
			break;
		msleep(1);
		if (fresh) {
			ww_acquire_fini(&ticket);
			ww_acquire_init(&ticket, &reservation_ww_class);
		}
	}
	if (with_ticket)
		ww_acquire_fini(&ticket);
	return r;
}

/* ---- A program's own submission ---- */

#define ON_CARD 1
#define IN_PC 2

struct kind {
	const char *name;
	int preferred, allowed;
	bool budget;		/* bytes_moved < bytes_moved_threshold in amdgpu_cs_bo_validate() */
};

static const struct kind kinds[] = {
	{ "cardonly", ON_CARD, ON_CARD, true },
	{ "pref", ON_CARD, ON_CARD | IN_PC, true },
	{ "both", ON_CARD, ON_CARD | IN_PC, false },
};

static const char *where(struct ttm_buffer_object *bo)
{
	if (!bo->resource)
		return "none";
	return bo->resource->mem_type == TTM_PL_VRAM ? "card" : bo->resource->mem_type != TTM_PL_TT ? "system" :
		bo->resource->placement & TTM_PL_FLAG_TEMPORARY ? "temp" : "pc";
}

static int prepare(const char *owner, const char *start, int count)
{
	static const struct ttm_place card = { .mem_type = TTM_PL_VRAM, .flags = TTM_PL_FLAG_TOPDOWN }, sys = { .mem_type = TTM_PL_SYSTEM },
		temp = { .mem_type = TTM_PL_TT, .flags = TTM_PL_FLAG_TEMPORARY };
	bool on_card = !strcmp(start, "card"), none = !strcmp(start, "none");
	struct ttm_placement at = { .num_placement = 1, .placement = on_card ? &card : !strcmp(start, "pc") ? &pc_place : !strcmp(start, "temp") ? &temp : &sys };
	struct ttm_placement nowhere = {};
	int r = 0;

	while (count-- && !r) {
		struct ttm_operation_ctx ctx = { .interruptible = true };
		struct ki82_bo *k = kzalloc(sizeof(*k), GFP_KERNEL);

		if (!k)
			return -ENOMEM;
		strscpy(k->owner, owner, sizeof(k->owner));
		drm_gem_private_object_init(&no_card, &k->bo.base, 1 << 20);
		r = ttm_bo_init_reserved(&ttm, &k->bo, ttm_bo_type_device, &at, 1, &ctx, NULL, NULL, ki82_destroy);
		if (r)
			break;
		if (none)
			r = ttm_bo_validate(&k->bo, &nowhere, &ctx);	/* what ttm_bo_evict() does when evict_flags gives no place */
		list_add_tail(&k->link, &bos);
		dma_resv_unlock(k->bo.base.resv);
		if (!r && strcmp(where(&k->bo), start))
			r = -EINVAL;
	}
	return r;
}

/* amdgpu_bo_placement_from_domain(), for a discrete card */
static void places_from_domain(struct ttm_buffer_object *bo, const struct kind *kind, int domain, struct ttm_place *places, struct ttm_placement *placement)
{
	int c = 0;

	memset(places, 0, 2 * sizeof(*places));
	if (domain & ON_CARD) {
		places[c].mem_type = TTM_PL_VRAM;
		places[c++].flags = TTM_PL_FLAG_TOPDOWN;
	}
	if (domain & IN_PC) {
		places[c].mem_type = TTM_PL_TT;
		if (bo->resource && domain & kind->preferred & ON_CARD)
			places[c].flags |= TTM_PL_FLAG_FALLBACK;
		c++;
	}
	placement->num_placement = c;
	placement->placement = places;
}

/* amdgpu_cs_bo_validate() */
static int cs_bo_validate(struct ttm_buffer_object *bo, const struct kind *kind, int *first)
{
	struct ttm_operation_ctx ctx = { .interruptible = true, .no_wait_gpu = false, .resv = bo->base.resv };
	int domain = kind->budget ? kind->preferred : kind->allowed, r;
	struct ttm_placement placement;
	struct ttm_place places[2];

	*first = 1;
retry:
	places_from_domain(bo, kind, domain, places, &placement);
	r = ttm_bo_validate(bo, &placement, &ctx);
	if (*first == 1)
		*first = r;
	if (r == -ENOMEM && domain != kind->allowed) {
		domain = kind->allowed;
		goto retry;
	}
	return r;
}

static void cs_unlock(const char *owner, struct ww_acquire_ctx *ticket)
{
	struct ki82_bo *k;

	list_for_each_entry(k, &bos, link)
		if (!strcmp(k->owner, owner) && dma_resv_locking_ctx(k->bo.base.resv) == ticket)
			dma_resv_unlock(k->bo.base.resv);
	dma_resv_unlock(&program_root);
}

static int cs(const char *owner, const char *kind_name, const char *age)
{
	int r, i, first = 1, done = 0, restarts = 0, room = 1;
	unsigned long give_up = jiffies + HZ, game;
	const char *start = NULL, *backoff = "no";
	const struct kind *kind = NULL;
	struct ww_acquire_ctx ticket;
	struct ki82_bo *k;
	char ended[64] = "";
	ktime_t t;
	s64 us;

	for (i = 0; i < ARRAY_SIZE(kinds); i++)
		if (!strcmp(kinds[i].name, kind_name))
			kind = &kinds[i];
	if (!kind)
		return -EINVAL;
	ww_acquire_init(&ticket, &reservation_ww_class);
	if (!strcmp(age, "older"))
		while (READ_ONCE(busy_stamp) <= ticket.stamp && time_before(jiffies, give_up))
			msleep(1);
	game = READ_ONCE(busy_stamp);
	t = ktime_get();
again:
	r = dma_resv_lock_interruptible(&program_root, &ticket);
	if (r)
		goto out;
	list_for_each_entry(k, &bos, link)
		if (!strcmp(k->owner, owner)) {
			if (!start)
				start = where(&k->bo);
			r = dma_resv_lock_interruptible(k->bo.base.resv, &ticket);
			if (r)
				goto unlock;
		}
	done = 0;
	list_for_each_entry(k, &bos, link)
		if (!strcmp(k->owner, owner)) {
			r = cs_bo_validate(&k->bo, kind, &first);
#ifdef CONFIG_DEBUG_MUTEXES
			if (ticket.contending_lock)		/* set by __ww_mutex_kill() together with -EDEADLK */
				backoff = ticket.contending_lock == &game_lock.lock ? "game" : "other";
#endif
			if (r)
				break;
			done++;
		}
#ifdef CONFIG_DEBUG_MUTEXES
	if (r == -EDEADLK && ticket.contending_lock && restarts < 10) {		/* only with an experimental TTM: do what the rules of the lock ask for */
		struct dma_resv *lost = container_of(ticket.contending_lock, struct dma_resv, lock);

		cs_unlock(owner, &ticket);
		dma_resv_lock_slow(lost, &ticket);
		dma_resv_unlock(lost);
		restarts++;
		goto again;
	}
#endif
unlock:
	us = ktime_us_delta(ktime_get(), t);
	list_for_each_entry(k, &bos, link)
		if (!strcmp(k->owner, owner)) {
			strlcat(ended, *ended ? "+" : "", sizeof(ended));
			strlcat(ended, where(&k->bo), sizeof(ended));
		}
	if (r == -ENOMEM) {		/* is there room in the PC's memory right now? The same buffer, the same ticket, only the other place */
		struct ttm_operation_ctx ctx = { .interruptible = true };

		i = 0;
		list_for_each_entry(k, &bos, link)
			if (!strcmp(k->owner, owner) && i++ == done) {
				room = ttm_bo_validate(&k->bo, (struct ttm_placement *)&pc_placement, &ctx);
				break;
			}
	}
	cs_unlock(owner, &ticket);
out:
	ww_acquire_fini(&ticket);
	pr_info("ki82: cs start=%s kind=%s game=%s result=%d first=%d done=%d us=%lld ended=%s backoff=%s restarts=%d room=%s pcfree=%lluMiB checks=%s\n",
		start ?: "?", kind_name, !game ? "idle" : game < ticket.stamp ? "older" : "younger", r, first, done, us, ended, backoff, restarts,
		room == 1 ? "-" : room ? "no" : "yes", (PC_MEMORY - ttm_resource_manager_usage(ttm_manager_type(&ttm, TTM_PL_TT))) >> 20, debug_locks ? "on" : "off");
	return 0;
}

static void show(const char *text)
{
	const char *names[] = { "kwin", "chat", "game" };
	struct ki82_bo *k;
	int i;

	pr_info("ki82: %s:", text);
	for (i = 0; i < ARRAY_SIZE(names); i++) {
		size_t card = 0, pc = 0;

		list_for_each_entry(k, &bos, link)
			if (!strcmp(k->owner, names[i]))
				*(k->bo.resource && k->bo.resource->mem_type == TTM_PL_VRAM ? &card : &pc) += k->bo.base.size;
		pr_cont(" %s %zu MiB on the card, %zu MiB off it%s", names[i], card >> 20, pc >> 20, i < 2 ? ";" : "\n");
	}
}

static void drop(void)
{
	struct ki82_bo *k, *n;

	busy_stop();
	list_for_each_entry_safe(k, n, &bos, link) {
		list_del(&k->link);
		if (k->bo.pin_count) {
			dma_resv_lock(k->bo.base.resv, NULL);
			ttm_bo_unpin(&k->bo);
			dma_resv_unlock(k->bo.base.resv);
		}
		ttm_bo_fini(&k->bo);
	}
	flush_workqueue(ttm.wq);
}

static ssize_t cmd_write(struct file *f, const char __user *from, size_t len, loff_t *pos)
{
	char buf[128] = "", owner[16], mode[16], age[16];
	int count, kib, total, r = 0, i, tries;
	struct ki82_bo *k;

	if (len >= sizeof(buf) || copy_from_user(buf, from, len))
		return -EFAULT;
	strim(buf);
	mutex_lock(&cmd_lock);
	if (sscanf(buf, "new %15s %d %d", owner, &count, &kib) == 3) {
		for (i = 0; i < count && !r; i++)
			r = new_bo(owner, (size_t)kib << 10);
	} else if (sscanf(buf, "busy %d %d %d", &hold_ms, &gap_ms, &total) == 3) {
		busy_stop();
		busy_end = jiffies + msecs_to_jiffies(total);
		busy_task = kthread_run(busy_thread, NULL, "ki82-game");
		msleep(2);
	} else if (sscanf(buf, "pin %15s %15s %d", owner, mode, &total) == 3) {
		r = -ENOENT;
		list_for_each_entry(k, &bos, link)
			if (!strcmp(k->owner, owner)) {
				ktime_t t = ktime_get();
				int e = pin(&k->bo, mode, total, &tries);

				pr_info("ki82: pin %s: %pe after %lld ms, tries %d\n", mode, ERR_PTR(e), ktime_ms_delta(ktime_get(), t), tries);
				r = 0;
				break;
			}
	} else if (sscanf(buf, "prepare %15s %15s %d", owner, mode, &count) == 3) {
		r = prepare(owner, mode, count);
	} else if (sscanf(buf, "cs %15s %15s %15s", owner, mode, age) == 3) {
		r = cs(owner, mode, age);
	} else if (sscanf(buf, "pinall %15s", owner) == 1) {
		list_for_each_entry(k, &bos, link)
			if (!strcmp(k->owner, owner)) {
				dma_resv_lock(k->bo.base.resv, NULL);
				ttm_bo_pin(&k->bo);
				dma_resv_unlock(k->bo.base.resv);
			}
	} else if (!strcmp(buf, "rearm")) {
		debug_locks = 1;
	} else if (!strncmp(buf, "show ", 5)) {
		show(buf + 5);
	} else if (!strcmp(buf, "drop")) {
		drop();
	} else {
		r = -EINVAL;
	}
	mutex_unlock(&cmd_lock);
	return r ? r : len;
}

static const struct file_operations fops = { .owner = THIS_MODULE, .open = simple_open, .write = cmd_write };

static int __init ki82_init(void)
{
	struct ttm_resource_manager *man;
	int r;

	dev = root_device_register("ki82");
	if (IS_ERR(dev))
		return PTR_ERR(dev);
	address_space_init_once(&mapping);
	drm_vma_offset_manager_init(&offsets, DRM_FILE_PAGE_OFFSET_START, DRM_FILE_PAGE_OFFSET_SIZE);
	dma_resv_init(&game_lock);
	dma_resv_init(&program_root);
	r = ttm_device_init(&ttm, &funcs, dev, &mapping, &offsets, 0);
	if (r)
		return r;
	r = ttm_mock_manager_init(&ttm, TTM_PL_VRAM, CARD) ?: ttm_mock_manager_init(&ttm, TTM_PL_TT, PC_MEMORY);
	if (r)
		return r;
	ttm_manager_type(&ttm, TTM_PL_TT)->use_tt = false;		/* only places, no pages */
	man = ttm_manager_type(&ttm, TTM_PL_VRAM);
	man->use_tt = false;
#if LINUX_VERSION_CODE >= KERNEL_VERSION(7, 3, 0)
	region = dmem_cgroup_register_region(&(struct dmem_cgroup_init){ .size = CARD }, "test/vram");
#else
	region = dmem_cgroup_register_region(CARD, "test/vram");
#endif
	if (IS_ERR(region))
		return PTR_ERR(region);
	man->cg = region;
	debugfs_create_file("ki82", 0200, NULL, NULL, &fops);
	pr_info("ki82: ready, a card of %u MiB\n", CARD >> 20);
	return 0;
}
late_initcall(ki82_init);
