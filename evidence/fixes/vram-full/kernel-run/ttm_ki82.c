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
 *   drop                     free everything
 */
#include <linux/cgroup_dmem.h>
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
static struct dma_resv game_lock;
static struct task_struct *busy_task;
static LIST_HEAD(bos);
static DEFINE_MUTEX(cmd_lock);
static int hold_ms, gap_ms;
static unsigned long busy_end;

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
			msleep(hold_ms);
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
	char buf[128] = "", owner[16], mode[16];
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
