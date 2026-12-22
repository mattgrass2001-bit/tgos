// SPDX-License-Identifier: GPL-2.0
/*
 * The reviewer's own stand-in for KI-82 (TGOS): does a program's command submission get -ENOMEM because of its ticket's age? Level: UNIT.
 *
 * Written independently of ttm_ki82.c, to check it. TTM, the dmem control groups and the ww locks are the kernel's own code; the "card" is TTM's mock manager of its KUnit
 * tests (64 MiB) with a second one for the PC's memory (256 MiB). No amdgpu code runs. What differs from ttm_ki82.c:
 *   - nothing is placed by hand: a buffer leaves the card only through TTM's own eviction, and evict_flags is written after amdgpu_evict_flags(): a DISCARDABLE buffer gets
 *     no place at all, a buffer on the card goes to the PC's memory or else to TTM_PL_SYSTEM, a buffer in the PC's memory goes to TTM_PL_SYSTEM
 *   - a buffer has what amdgpu_bo_create() gives it: preferred and allowed domains (the PC's memory is added to "card only" unless DISCARDABLE), priority 0 if DISCARDABLE,
 *     else 1, and amdgpu_gem_create_ioctl()'s second try with both domains
 *   - the busy program is a real submission too (same code as the refused one): one ticket, its root lock, its listed buffers, the validation, then a wait with all locks
 *     held, as amdgpu_cs_ioctl() waits in amdgpu_ctx_wait_prev_fence(). Commands of different programs run at the same time (no global lock)
 *   - the lock phase backs off and starts again as drm_exec does
 *
 * One command per write to /sys/kernel/debug/ki82v, carried out in the writing program, so its control group is charged:
 *   bo OWNER NAME KIB v|vg FLAGS         one buffer. v: user space asks for the card only (radeonsi), vg: card and PC's memory (RADV). FLAGS: d DISCARDABLE,
 *                                        l local (shares the owner's root lock, AMDGPU_GEM_CREATE_VM_ALWAYS_VALID), - none
 *   fill OWNER COUNT KIB v|vg FLAGS      COUNT such buffers
 *   submit OWNER HOLD COUNT GAP MODE     COUNT submissions, each holds its locks HOLD ms after the validation, GAP ms between two. MODE go: count refusals and go on;
 *                                        stop: end at the first refusal (radeonsi marks the context lost); radv: try a refused one again every "1 ms" for 1 s
 *   budget 0|1                           1 (default): amdgpu's budget for moves is positive, the preferred domains are tried first
 *   state TEXT                           where every named buffer lies
 *   drop                                 free everything
 */
#include <linux/cgroup_dmem.h>
#include <linux/debug_locks.h>
#include <linux/debugfs.h>
#include <linux/delay.h>
#include <linux/module.h>
#include <linux/rwsem.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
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
#define D_VRAM 1
#define D_GTT 2
#define MAX_LISTED 200

struct owner {
	const char *name;
	struct dma_resv root;		/* the lock of the root of the program's page table */
	unsigned long hold_stamp;	/* the ticket of its submission that holds its locks now, 0 if none does */
	s64 held_us, idle_us;		/* how long its locks were held, and were not, during its last "submit" command */
};

struct vbo {
	struct ttm_buffer_object bo;
	struct list_head link;
	struct owner *owner;
	char name[16];
	int preferred, allowed;
	bool discardable, local, evicted;
};

static struct owner owners[] = { { "kwin" }, { "xwl" }, { "game" }, { "app" } };
static struct ttm_device ttm;
static struct drm_vma_offset_manager offsets;
static struct address_space mapping;
static struct device *dev;
static const struct drm_driver no_driver;
static struct drm_device no_card = { .driver = &no_driver };
static struct dmem_cgroup_region *region;
static LIST_HEAD(bos);
static DECLARE_RWSEM(bos_sem);		/* read: a submission runs; write: the list changes */
static bool budget = true;

static struct ttm_tt *v_tt_create(struct ttm_buffer_object *bo, u32 flags)
{
	struct ttm_tt *tt = kzalloc(sizeof(*tt), GFP_KERNEL);

	if (tt && ttm_tt_init(tt, bo, flags, ttm_cached, 0)) {
		kfree(tt);
		return NULL;
	}
	return tt;
}

static void v_tt_destroy(struct ttm_device *bdev, struct ttm_tt *tt)
{
	ttm_tt_fini(tt);
	kfree(tt);
}

static int v_move(struct ttm_buffer_object *bo, bool evict, struct ttm_operation_ctx *ctx, struct ttm_resource *new_mem, struct ttm_place *hop)
{
	if (evict)
		container_of(bo, struct vbo, bo)->evicted = true;	/* amdgpu_bo_move_notify() -> amdgpu_vm_bo_evicted() */
	ttm_bo_move_null(bo, new_mem);
	return 0;
}

/* amdgpu_evict_flags() */
static const struct ttm_place to_gtt_or_cpu[] = { { .mem_type = TTM_PL_TT }, { .mem_type = TTM_PL_SYSTEM } };
static const struct ttm_place to_cpu[] = { { .mem_type = TTM_PL_SYSTEM } };

static void v_evict_flags(struct ttm_buffer_object *bo, struct ttm_placement *placement)
{
	if (container_of(bo, struct vbo, bo)->discardable) {
		placement->num_placement = 0;
	} else if (bo->resource->mem_type == TTM_PL_VRAM) {
		placement->placement = to_gtt_or_cpu;
		placement->num_placement = 2;
	} else {
		placement->placement = to_cpu;
		placement->num_placement = 1;
	}
}

static struct ttm_device_funcs funcs = {
	.ttm_tt_create = v_tt_create,
	.ttm_tt_destroy = v_tt_destroy,
	.move = v_move,
	.eviction_valuable = ttm_bo_eviction_valuable,
	.evict_flags = v_evict_flags,
};

static void v_destroy(struct ttm_buffer_object *bo)
{
	drm_gem_private_object_fini(&bo->base);
	kfree(container_of(bo, struct vbo, bo));
}

static struct owner *find_owner(const char *name)
{
	int i;

	for (i = 0; i < ARRAY_SIZE(owners); i++)
		if (!strcmp(owners[i].name, name))
			return &owners[i];
	return NULL;
}

static const char *where(struct ttm_buffer_object *bo)
{
	if (!bo->resource)
		return "none";
	return bo->resource->mem_type == TTM_PL_VRAM ? "card" : bo->resource->mem_type != TTM_PL_TT ? "system" :
		bo->resource->placement & TTM_PL_FLAG_TEMPORARY ? "temp" : "pc";
}

/* amdgpu_bo_placement_from_domain(), for a discrete card and a buffer without CPU access */
static void places_from_domain(struct vbo *v, int domain, struct ttm_place *places, struct ttm_placement *placement)
{
	int c = 0;

	memset(places, 0, 2 * sizeof(*places));
	if (domain & D_VRAM) {
		places[c].mem_type = TTM_PL_VRAM;
		places[c++].flags = TTM_PL_FLAG_TOPDOWN;
	}
	if (domain & D_GTT) {
		places[c].mem_type = TTM_PL_TT;
		if (v->bo.resource && domain & v->preferred & D_VRAM)
			places[c].flags |= TTM_PL_FLAG_FALLBACK;
		c++;
	}
	placement->num_placement = c;
	placement->placement = places;
}

/* amdgpu_gem_create_ioctl() -> amdgpu_gem_object_create() -> amdgpu_bo_create() */
static int create(struct owner *o, const char *name, size_t size, int domain, bool discardable, bool local)
{
	struct ttm_placement placement;
	struct ttm_place places[2];
	struct vbo *v;
	int r;

retry:
	v = kzalloc(sizeof(*v), GFP_KERNEL);
	if (!v)
		return -ENOMEM;
	{
		struct ttm_operation_ctx ctx = { .interruptible = true, .gfp_retry_mayfail = true, .allow_res_evict = true, .resv = local ? &o->root : NULL };

		v->owner = o;
		strscpy(v->name, name, sizeof(v->name));
		v->discardable = discardable;
		v->local = local;
		v->preferred = domain;
		v->allowed = domain;
		if (!discardable && v->allowed == D_VRAM)
			v->allowed |= D_GTT;
		v->bo.priority = discardable ? 0 : 1;
		drm_gem_private_object_init(&no_card, &v->bo.base, size);
		places_from_domain(v, domain, places, &placement);
		if (local)
			dma_resv_lock(&o->root, NULL);		/* amdgpu_bo_reserve(vm->root.bo, false): no ticket */
		r = ttm_bo_init_reserved(&ttm, &v->bo, ttm_bo_type_device, &placement, 1, &ctx, NULL, local ? &o->root : NULL, v_destroy);
		if (!r) {
			list_add_tail(&v->link, &bos);
			if (!local)
				dma_resv_unlock(v->bo.base.resv);
		}
		if (local)
			dma_resv_unlock(&o->root);
	}
	if (r && r != -ERESTARTSYS && domain == D_VRAM) {	/* the ioctl's second try; v was freed by TTM */
		domain |= D_GTT;
		goto retry;
	}
	return r;
}

/* amdgpu_cs_bo_validate() */
static int validate(struct vbo *v)
{
	struct ttm_operation_ctx ctx = { .interruptible = true, .no_wait_gpu = false, .resv = v->bo.base.resv };
	int domain = budget ? v->preferred : v->allowed, r;
	struct ttm_placement placement;
	struct ttm_place places[2];

	if (v->bo.pin_count)
		return 0;
retry:
	places_from_domain(v, domain, places, &placement);
	r = ttm_bo_validate(&v->bo, &placement, &ctx);
	if (r == -ENOMEM && domain != v->allowed) {
		domain = v->allowed;
		goto retry;
	}
	return r;
}

static const char *lock_name(struct ww_mutex *lock, char *buf, size_t len)
{
	struct vbo *v;
	int i;

	if (!lock)
		return "no";
	for (i = 0; i < ARRAY_SIZE(owners); i++)
		if (lock == &owners[i].root.lock) {
			snprintf(buf, len, "root-of-%s", owners[i].name);
			return buf;
		}
	list_for_each_entry(v, &bos, link)
		if (lock == &v->bo.base.resv->lock) {
			snprintf(buf, len, "%s/%s", v->owner->name, v->name);
			return buf;
		}
	return "other";
}

/* One submission, as amdgpu_cs_parser_bos() does it, then the wait with all locks held. Returns the result; *failed is the buffer whose validation failed. */
static int submit_once(struct owner *o, int hold_ms, struct vbo **failed, const char **stage, char *backoff, size_t backoff_len, char *others, size_t others_len,
		       int *lock_restarts)
{
	struct dma_resv *want[MAX_LISTED + 1];
	bool held[MAX_LISTED + 1] = {};
	struct ww_acquire_ctx ticket;
	int n = 0, i, r = 0;
	struct vbo *v;

	*failed = NULL;
	*stage = "-";
	strscpy(backoff, "no", backoff_len);
	others[0] = 0;
	want[n++] = &o->root;
	list_for_each_entry(v, &bos, link)
		if (v->owner == o && !v->local && n <= MAX_LISTED)
			want[n++] = v->bo.base.resv;

	ww_acquire_init(&ticket, &reservation_ww_class);	/* drm_exec_init() in amdgpu_cs_parser_init() */
again:								/* drm_exec_until_all_locked() */
	for (i = 0; i < n; i++) {
		if (held[i])
			continue;
		r = dma_resv_lock_interruptible(want[i], &ticket);
		if (r == -EDEADLK) {				/* drm_exec_retry_on_contention(): let go of all, wait for the lost one, start again */
			int k;

			for (k = 0; k < n; k++)
				if (held[k]) {
					dma_resv_unlock(want[k]);
					held[k] = false;
				}
			r = dma_resv_lock_slow_interruptible(want[i], &ticket);
			if (r)
				goto out;
			held[i] = true;
			(*lock_restarts)++;
			goto again;
		}
		if (r)
			goto out;
		held[i] = true;
	}
	WRITE_ONCE(o->hold_stamp, ticket.stamp);

	*stage = "vm";						/* amdgpu_vm_validate(): the evicted "always valid" buffers; a failure prints "amdgpu_vm_validate() failed." */
	list_for_each_entry(v, &bos, link)
		if (v->owner == o && v->local && (v->evicted || !v->bo.resource)) {
			r = validate(v);
			if (r) {
				*failed = v;
				goto validated;
			}
			v->evicted = false;
		}
	*stage = "listed";					/* drm_exec_for_each_locked_object(): the listed buffers, no message of their own */
	list_for_each_entry(v, &bos, link)
		if (v->owner == o && !v->local) {
			r = validate(v);
			if (r) {
				*failed = v;
				goto validated;
			}
			v->evicted = false;
		}
	*stage = "-";
validated:
#ifdef CONFIG_DEBUG_MUTEXES
	if (r && ticket.contending_lock)			/* set by __ww_mutex_kill() together with -EDEADLK */
		lock_name(ticket.contending_lock, backoff, backoff_len);
#endif
	for (i = 0; i < ARRAY_SIZE(owners); i++) {		/* whose submission holds its locks at this moment, and is its ticket older than ours? */
		unsigned long stamp = READ_ONCE(owners[i].hold_stamp);

		if (&owners[i] != o && stamp) {
			strlcat(others, owners[i].name, others_len);
			strlcat(others, (long)(stamp - ticket.stamp) < 0 ? ":older " : ":younger ", others_len);
		}
	}
	if (!r && hold_ms)
		msleep(hold_ms);				/* amdgpu_ctx_wait_prev_fence() and the rest of amdgpu_cs_ioctl(), until drm_exec_fini() */
	WRITE_ONCE(o->hold_stamp, 0);
out:
	for (i = 0; i < n; i++)
		if (held[i])
			dma_resv_unlock(want[i]);
	ww_acquire_fini(&ticket);
	return r;
}

static void submit(struct owner *o, int hold_ms, int count, int gap_ms, const char *mode)
{
	int ok = 0, refused = 0, other = 0, tries_max = 0, i, lock_restarts = 0, warned = 0;
	bool radv = !strcmp(mode, "radv"), stop = !strcmp(mode, "stop");
	ktime_t start = ktime_get(), t;
	s64 held_us = 0;

	down_read(&bos_sem);
	for (i = 0; i < count; i++) {
		unsigned long give_up = jiffies + HZ;
		char backoff[40], others[80];
		const char *stage;
		struct vbo *failed;
		int r, tries = 0;

		do {
			if (tries)
				msleep(1);			/* radv_amdgpu_cs.c: "Wait 1 ms and try again"; here one tick or two, 10 to 20 ms */
			debug_locks = 1;			/* the lock checks switch themselves off after their first warning */
			t = ktime_get();
			r = submit_once(o, hold_ms, &failed, &stage, backoff, sizeof(backoff), others, sizeof(others), &lock_restarts);
			tries++;
			if (!debug_locks)
				warned++;
			if (r || count == 1)
				pr_info("ki82v: %s %s: result=%d stage=%s buffer=%s where=%s backoff=%s holding=%safter=%lldus try=%d pcfree=%lluMiB\n", o->name,
					r ? "refused" : "done", r, stage, failed ? failed->name : "-", failed ? where(&failed->bo) : "-", backoff, *others ? others : "nobody ",
					ktime_us_delta(ktime_get(), t), tries, (PC_MEMORY - ttm_resource_manager_usage(ttm_manager_type(&ttm, TTM_PL_TT))) >> 20);
			if (!r)
				held_us += ktime_us_delta(ktime_get(), t);
		} while (radv && r == -ENOMEM && time_before(jiffies, give_up));
		tries_max = max(tries_max, tries);
		if (!r)
			ok++;
		else if (r == -ENOMEM)
			refused++;
		else
			other++;
		if (r && stop)
			break;
		if (gap_ms)
			msleep(gap_ms);
	}
	up_read(&bos_sem);
	o->held_us = held_us;
	o->idle_us = ktime_us_delta(ktime_get(), start) - held_us;
	pr_info("ki82v: %s submitted %d: ok=%d refused=%d other=%d most_tries=%d lock_restarts=%d lock_check_warnings=%d held=%lldms not_held=%lldms\n", o->name, i < count ? i + 1 : count,
		ok, refused, other, tries_max, lock_restarts, warned, held_us / 1000, o->idle_us / 1000);
}

static void state(const char *text)
{
	struct vbo *v;
	int i;

	down_read(&bos_sem);
	pr_info("ki82v: state %s:", text);
	for (i = 0; i < ARRAY_SIZE(owners); i++) {
		size_t card = 0, pc = 0, sys = 0, none = 0, n = 0;

		list_for_each_entry(v, &bos, link)
			if (v->owner == &owners[i]) {
				const char *w = where(&v->bo);

				n++;
				*(!strcmp(w, "card") ? &card : !strcmp(w, "pc") ? &pc : !strcmp(w, "none") ? &none : &sys) += v->bo.base.size;
				if (v->name[0] != '#')
					pr_cont(" %s/%s=%s", owners[i].name, v->name, w);
			}
		if (n)
			pr_cont(" [%s: card %zu, pc %zu, system %zu, none %zu MiB]", owners[i].name, card >> 20, pc >> 20, sys >> 20, none >> 20);
	}
	pr_cont(" [card free %llu, pc free %llu MiB]\n", (CARD - ttm_resource_manager_usage(ttm_manager_type(&ttm, TTM_PL_VRAM))) >> 20,
		(PC_MEMORY - ttm_resource_manager_usage(ttm_manager_type(&ttm, TTM_PL_TT))) >> 20);
	up_read(&bos_sem);
}

static void drop(void)
{
	struct vbo *v, *n;

	down_write(&bos_sem);
	list_for_each_entry_safe(v, n, &bos, link) {
		list_del(&v->link);
		ttm_bo_fini(&v->bo);
	}
	up_write(&bos_sem);
	flush_workqueue(ttm.wq);
}

static ssize_t cmd_write(struct file *f, const char __user *from, size_t len, loff_t *pos)
{
	char buf[128] = "", owner[16], name[16], domains[8], flags[8], mode[8];
	int count, kib, hold, gap, r = 0, i;
	struct owner *o;

	if (len >= sizeof(buf) || copy_from_user(buf, from, len))
		return -EFAULT;
	strim(buf);
	if (sscanf(buf, "bo %15s %15s %d %7s %7s", owner, name, &kib, domains, flags) == 5 && (o = find_owner(owner))) {
		down_write(&bos_sem);
		r = create(o, name, (size_t)kib << 10, !strcmp(domains, "v") ? D_VRAM : D_VRAM | D_GTT, strchr(flags, 'd'), strchr(flags, 'l'));
		up_write(&bos_sem);
	} else if (sscanf(buf, "fill %15s %d %d %7s %7s", owner, &count, &kib, domains, flags) == 5 && (o = find_owner(owner))) {
		down_write(&bos_sem);
		for (i = 0; i < count && !r; i++)
			r = create(o, "#", (size_t)kib << 10, !strcmp(domains, "v") ? D_VRAM : D_VRAM | D_GTT, strchr(flags, 'd'), strchr(flags, 'l'));
		up_write(&bos_sem);
	} else if (sscanf(buf, "submit %15s %d %d %d %7s", owner, &hold, &count, &gap, mode) == 5 && (o = find_owner(owner))) {
		submit(o, hold, count, gap, mode);
	} else if (sscanf(buf, "budget %d", &i) == 1) {
		budget = i;
	} else if (!strncmp(buf, "state ", 6)) {
		state(buf + 6);
	} else if (!strcmp(buf, "drop")) {
		drop();
	} else {
		r = -EINVAL;
	}
	return r ? r : len;
}

static const struct file_operations fops = { .owner = THIS_MODULE, .open = simple_open, .write = cmd_write };

static int __init ki82v_init(void)
{
	struct ttm_resource_manager *man;
	int r, i;

	dev = root_device_register("ki82v");
	if (IS_ERR(dev))
		return PTR_ERR(dev);
	address_space_init_once(&mapping);
	drm_vma_offset_manager_init(&offsets, DRM_FILE_PAGE_OFFSET_START, DRM_FILE_PAGE_OFFSET_SIZE);
	for (i = 0; i < ARRAY_SIZE(owners); i++)
		dma_resv_init(&owners[i].root);
	r = ttm_device_init(&ttm, &funcs, dev, &mapping, &offsets, 0);
	if (r)
		return r;
	r = ttm_mock_manager_init(&ttm, TTM_PL_VRAM, CARD) ?: ttm_mock_manager_init(&ttm, TTM_PL_TT, PC_MEMORY);
	if (r)
		return r;
	ttm_manager_type(&ttm, TTM_PL_TT)->use_tt = false;		/* only places, no pages */
	man = ttm_manager_type(&ttm, TTM_PL_VRAM);
	man->use_tt = false;
	region = dmem_cgroup_register_region(&(struct dmem_cgroup_init){ .size = CARD }, "testv/vram");
	if (IS_ERR(region))
		return PTR_ERR(region);
	man->cg = region;
	debugfs_create_file("ki82v", 0200, NULL, NULL, &fops);
	pr_info("ki82v: ready, a card of %u MiB\n", CARD >> 20);
	return 0;
}
late_initcall(ki82v_init);
