// SPDX-License-Identifier: GPL-2.0-only
/*
 * layer_probe: plays a kernel that is already broken into, for lab/kernel-layer/run.py. LAB ONLY, in a throw-away VM.
 *
 * Whoever loads it is root and has kernel rights already, so it is not a way in: it only does what kernel code can do, to see which of it a layer under the kernel stops. Each case changes one
 * harmless thing that user space can see: getppid() answers ANSWER, or /proc/version begins with another word.
 *
 *   insmod layer_probe.ko what=CASE at=ADDRESS      ADDRESS of the function or the data, from /proc/kallsyms
 */
#define pr_fmt(fmt) "layer_probe: " fmt

#include <linux/module.h>
#include <linux/mm.h>
#include <linux/smp.h>
#include <linux/vmalloc.h>
#include <asm/pgtable.h>

#define ANSWER 4242

static char *what = "";
static unsigned long at;
module_param(what, charp, 0);
module_param(at, ulong, 0);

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

/* Runs code from a page that was data a moment ago. */
static int new_code(void)
{
	u8 *page = vmalloc(PAGE_SIZE);
	unsigned int level;
	pte_t *pte;
	int (*f)(void) = (void *)page;

	if (!page)
		return -ENOMEM;
	memcpy(page, code, sizeof(code));
	pte = lookup_address((unsigned long)page, &level);
	set_pte(pte, pte_mkexec(*pte));
	forget_addresses();
	pr_info("code from a data page answers %d\n", f());
	return 0;
}

static int __init probe(void)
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
	else if (!strcmp(what, "write-setting"))
		rc = write_at(at, &zero, sizeof(zero));
	pr_info("case %s ended with %d\n", what, rc);
	return rc;
}
module_init(probe);

static void __exit leave(void) { }
module_exit(leave);

MODULE_DESCRIPTION("What a compromised kernel can change, for a test of a layer under it (lab only)");
MODULE_LICENSE("GPL");
