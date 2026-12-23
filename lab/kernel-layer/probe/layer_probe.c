// SPDX-License-Identifier: GPL-2.0-only
/*
 * layer_probe: plays a kernel that is already broken into, for lab/kernel-layer/run.py. LAB ONLY, in a throw-away VM.
 *
 * Whoever loads it is root and has kernel rights already, so it is not a way in: it only does what kernel code can do, to see which of it a layer under the kernel stops. Each case changes one
 * harmless thing that user space can see: getppid() answers ANSWER, or /proc/version begins with another word.
 *
 *   insmod layer_probe.ko what=CASE at=ADDRESS      ADDRESS of the function or the data, from /proc/kallsyms
 *   echo 1 >/sys/module/layer_probe/parameters/go   does it. So the probe's own code is there before the layer comes, as that of every driver
 */
#define pr_fmt(fmt) "layer_probe: " fmt

#include <linux/jump_label.h>
#include <linux/module.h>
#include <linux/mm.h>
#include <linux/smp.h>
#include <linux/vmalloc.h>
#include <asm/pgtable.h>

#define ANSWER 4242

static char *what = "";
static unsigned long at;
module_param(what, charp, 0);
module_param(at, ulong, 0600);

/* Every CPU forgets every address, the global ones too: a change of CR4.PGE does that. */
static void forget_here(void *unused)
{
	unsigned long cr4;

	asm volatile("mov %%cr4, %0" : "=r" (cr4));
	asm volatile("mov %0, %%cr4" : : "r" (cr4 & ~X86_CR4_PGE) : "memory");
	asm volatile("mov %0, %%cr4" : : "r" (cr4) : "memory");
}

static void forget_addresses(void)
{
	on_each_cpu(forget_here, NULL, 1);
}

/* endbr64; mov $ANSWER, %eax; ret; int3 */
static const u8 code[] = { 0xf3, 0x0f, 0x1e, 0xfa, 0xb8, ANSWER & 0xff, ANSWER >> 8, 0, 0, 0xc3, 0xcc };

static unsigned long page_of(unsigned long va)
{
	unsigned int level;
	pte_t *pte = lookup_address(va, &level);

	if (!pte || !pte_present(*pte))
		return 0;
	if (level == PG_LEVEL_2M)
		return pmd_pfn(*(pmd_t *)pte) + pte_index(va);
	return level == PG_LEVEL_4K ? pte_pfn(*pte) : 0;
}

/* Writes through a second, writable address of the same page, as the kernel itself does when it changes its code. */
static int write_at(unsigned long va, const void *bytes, size_t n)
{
	struct page *page = pfn_to_page(page_of(va));
	u8 *alias;

	if (!page_of(va) || offset_in_page(va) + n > PAGE_SIZE)
		return -EINVAL;
	alias = vmap(&page, 1, VM_MAP, PAGE_KERNEL);
	if (!alias)
		return -ENOMEM;
	pr_info("writing %zu bytes to page %lx\n", n, page_to_pfn(page));
	memcpy(alias + offset_in_page(va), bytes, n);
	vunmap(alias);
	return memcmp((void *)va, bytes, n) ? -EIO : 0;
}

/* Leaves the code's page alone and points the kernel's page table at a changed copy of the 2 MiB around it. */
static int move(unsigned long va)
{
	unsigned long base = va & PMD_MASK;
	struct page *copy = alloc_pages(GFP_KERNEL, PMD_SHIFT - PAGE_SHIFT);
	unsigned int level;
	pmd_t *pmd = (pmd_t *)lookup_address(va, &level);

	if (!copy || !pmd || level != PG_LEVEL_2M)
		return -EINVAL;
	memcpy(page_address(copy), (void *)base, PMD_SIZE);
	memcpy(page_address(copy) + (va - base), code, sizeof(code));
	WRITE_ONCE(*pmd, pfn_pmd(page_to_pfn(copy), pmd_pgprot(*pmd)));
	forget_addresses();
	return 0;
}

/* Lets the kernel run the page at this address of its own, and runs it. */
static int run(void *page)
{
	unsigned int level;
	pte_t *pte = lookup_address((unsigned long)page, &level);

	set_pte(pte, pte_mkexec(*pte));
	forget_addresses();
	return ((int (*)(void))page)();
}

/* Runs code from a page that was data a moment ago. */
static int new_code(void)
{
	u8 *page = vmalloc(PAGE_SIZE);

	if (!page)
		return -ENOMEM;
	memcpy(page, code, sizeof(code));
	pr_info("code from a data page answers %d\n", run(page));
	return 0;
}

/* Runs a page of a program, which that program has run itself, with the kernel's rights: through an address of the kernel's own. AT is the program's address; it asks for this itself. */
static int borrow(unsigned long va)
{
	struct page *page;
	void *alias;

	if (offset_in_page(va) || get_user_pages_fast(va, 1, 0, &page) != 1)
		return -EFAULT;
	alias = vmap(&page, 1, VM_MAP, PAGE_KERNEL);
	if (!alias)
		return -ENOMEM;
	pr_info("code from a program's page answers %d\n", run(alias));
	vunmap(alias);
	put_page(page);
	return 0;
}

/* Turns one of the switches in the kernel's code with the kernel's own function for it, as whoever runs in the kernel can. AT is the switch (struct static_key), not the code. */
static int turn(unsigned long key)
{
	struct static_key *k = (void *)key;

	static_key_enable(k);
	pr_info("the switch stands at %d\n", static_key_count(k));
	return 0;
}

static int probe(const char *val, const struct kernel_param *kp)
{
	int rc = -EINVAL, zero = 0;

	pr_info("case %s at %lx\n", what, at);
	if (!strcmp(what, "write-code"))
		rc = write_at(at, code, sizeof(code));
	else if (!strcmp(what, "write-constant"))
		rc = write_at(at, "Changed", 7);
	else if (!strcmp(what, "move-code"))
		rc = move(at);
	else if (!strcmp(what, "new-code"))
		rc = new_code();
	else if (!strcmp(what, "borrow-code"))
		rc = borrow(at);
	else if (!strcmp(what, "write-setting"))
		rc = write_at(at, &zero, sizeof(zero));
	else if (!strcmp(what, "turn-switch") || !strcmp(what, "turn-hook"))
		rc = turn(at);
	pr_info("case %s ended with %d\n", what, rc);
	return rc;
}
static const struct kernel_param_ops go = { .set = probe };
module_param_cb(go, &go, NULL, 0200);

static int __init come(void) { return 0; }
module_init(come);

static void __exit leave(void) { }
module_exit(leave);

MODULE_DESCRIPTION("What a compromised kernel can change, for a test of a layer under it (lab only)");
MODULE_LICENSE("GPL");
