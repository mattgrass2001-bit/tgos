/* seal.c with a stand-in for KVM, for tests/test_kernel_layer.py: the guest is 16 MiB of ordinary memory, and this file answers what seal.c asks KVM. No virtualization is needed.
 *   fake_kvm RULES     says, one line each, what became of the guest's writes and of its wishes for a page. */
#define _GNU_SOURCE
#include <assert.h>
#include <linux/kvm.h>
#include <stdarg.h>
#include <stdint.h>
#include <unistd.h>
static long fake(long number, ...);
#define syscall fake
#include "seal.c"
#undef syscall
extern long syscall(long, ...);

#define TEXT 0x200000ULL                                                       /* the kernel's code in the guest's memory; the kernel sees it at TEXT_AT, and through a second address at OTHER */
#define TEXT_AT 0xffffffff81000000ULL
#define OTHER 0xffffc90000000000ULL
#define CONSTANT 0x500000ULL
static struct kvm_regs regs; static struct kvm_sregs sregs; static uint8_t *ram; static uint64_t other, apart; static int faults, told;

static long fake(long number, ...)
{
	va_list a; va_start(a, number);
	if (number != SYS_ioctl) { long x = va_arg(a, long), y = va_arg(a, long); va_end(a); return syscall(number, x, y); }
	(void)va_arg(a, int); unsigned long request = va_arg(a, unsigned long); void *p = va_arg(a, void *); va_end(a);
	switch (request) {
	case KVM_GET_REGS: *(struct kvm_regs *)p = regs; return 0;
	case KVM_SET_REGS: regs = *(struct kvm_regs *)p; return 0;
	case KVM_GET_SREGS: *(struct kvm_sregs *)p = sregs; return 0;
	case KVM_SET_USER_MEMORY_REGION: return 0;
	case KVM_RUN: if (faults-- > 0) { errno = EFAULT; return -1; } return 0;
	case KVM_TRANSLATE: {
		struct kvm_translation *t = p; uint64_t at = t->linear_address;
		t->valid = 1;
		if (at - TEXT_AT < 0x4000) t->physical_address = TEXT + at - TEXT_AT;
		else if (at - OTHER < 0x2000) t->physical_address = other + at - OTHER + (at - OTHER < PAGE ? 0 : apart);
		else if (at < 0x100000) t->physical_address = at;
		else t->valid = 0;
		return 0; }
	case KVM_SET_MEMORY_ATTRIBUTES: {
		struct kvm_memory_attributes *m = p;
		if (told) printf("  %llx %llx %s\n", m->address, m->size, m->attributes == KVM_MEMORY_ATTRIBUTE_NX ? "not run" : m->attributes == KVM_MEMORY_ATTRIBUTE_NW ? "not written" : "?");
		return 0; }
	}
	abort();
}

/* The guest writes the bytes HEXED at OFFSET of its code (or at the address PLACE), as the kernel does it. 1: it went on. */
static int writes(uint64_t place, const char *hexed, uint64_t more, uint64_t flags)
{
	size_t n = strlen(hexed) / 2; assert(!hex(hexed, ram + 0x8000, n));
	other = place & ~(PAGE - 1); regs.rip = TEXT_AT + 0x3000; regs.rdi = OTHER + place % PAGE; regs.rsi = 0x8000; regs.rcx = n + more; regs.rflags = flags; faults = 1;
	int on = !ioctl(9, KVM_RUN, NULL);
	assert(on ? regs.rip == TEXT_AT + 0x3002 && !regs.rcx && regs.rdi == OTHER + place % PAGE + n && regs.rsi == 0x8000 + n : regs.rip == TEXT_AT + 0x3000 && regs.rcx == n + more);
	return on;
}

int main(int argc, char **argv)
{
	static uint8_t was[0x4000]; uint64_t found = 0; int on[3], went = 0;
	assert(argc == 2 && !read_rules(argv[1]));
	ram = mmap(NULL, 0x1000000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0); uint8_t *code = ram + TEXT;
	memset(code, 0x90, 0x4000); memcpy(code + 0x3000, "\xf3\xa4", 2); memcpy(code + 0x100, "\x66\x90", 2); memcpy(code + 0xffe, "\x0f\x1f\x44\x00\x00", 5);
	struct kvm_userspace_memory_region m = { .memory_size = 0x1000000, .userspace_addr = (uint64_t)ram }; assert(!ioctl(3, KVM_SET_USER_MEMORY_REGION, &m));
	printf("check at another address: %d\n", check((uint64_t)code, 0x4000, TEXT + PAGE));
	printf("check: %d\n", check((uint64_t)code, 0x4000, TEXT));
	int zero = open("/dev/zero", O_RDONLY); printf("another way to the code: %s\n", read(zero, code + 0x200, 1) == 1 ? "open" : strerror(errno));
	assert(!mprotect(ram + CONSTANT, PAGE, PROT_READ)); sealed[sealed_n].host = (uint64_t)ram + CONSTANT; sealed[sealed_n++].length = PAGE;

	on[0] = writes(TEXT + 0x100, "cc", 0, 0), on[1] = writes(TEXT + 0x101, "05", 0, 0), on[2] = writes(TEXT + 0x100, "eb", 0, 0);
	printf("three steps: %d %d %d, %02x%02x%s\n", on[0], on[1], on[2], code[0x100], code[0x101], memmem(notes, notes_used, " let 100 cc short\n", 18) ? ", written down" : "");
	on[0] = writes(TEXT + 0xffe, "cc", 0, 0), on[1] = writes(TEXT + 0xfff, "fcf1ffff", 0, 0), on[2] = writes(TEXT + 0xffe, "e9", 0, 0);
	printf("across two pages: %d %d %d, %02x%02x%02x%02x%02x\n", on[0], on[1], on[2], code[0xffe], code[0xfff], code[0x1000], code[0x1001], code[0x1002]);
	on[0] = writes(TEXT + 0xffe, "cc", 0, 0); apart = 2 * PAGE; on[1] = writes(TEXT + 0xfff, "1f440000", 0, 0); apart = 0; on[2] = writes(TEXT + 0xfff, "fcf1ffff", 0, 0) && writes(TEXT + 0xffe, "e9", 0, 0);
	printf("the second page lies elsewhere: %d %d %d\n", on[0], on[1], on[2]);
	memcpy(was, code, sizeof was);
	printf("backwards: %d\n", writes(TEXT + 0x100, "cc", 0, 0x400));
	printf("eleven bytes: %d\n", writes(TEXT + 0x200, "f30f1efab892100000c3cc", 0, 0));
	printf("no place: %d\n", writes(TEXT + 0x300, "cc", 0, 0));
	printf("all at once: %d\n", writes(TEXT + 0x100, "6690", 0, 0));
	printf("a count over 32 bits: %d\n", writes(TEXT + 0x100, "cc", 1ULL << 32, 0));
	printf("a constant: %d", writes(CONSTANT, "cc", 0, 0)); printf("%s\n", memmem(notes, notes_used, "sealed; the address is QEMU's", 29) ? ", sealed" : "");
	regs.rip = TEXT_AT + 0x2000; regs.rdi = OTHER + 0x100; other = TEXT; regs.rsi = 0x8000; regs.rcx = 1; regs.rflags = 0; ram[0x8000] = 0xcc; faults = 1;
	printf("another instruction: %d\n", !ioctl(9, KVM_RUN, NULL));
	assert(!memcmp(was, code, sizeof was));

	srand(7);                                                               /* any bytes at and around the two places: each place holds a whole instruction, or a breakpoint before a right rest */
	for (int i = 0; i < 20000; i++) {
		static const char *some[] = { "cc", "66", "90", "eb", "05", "0f", "e9", "1f440000", "fcf1ffff", "6690", "eb05", "1f44ffff", "00", "ff" }; static const uint16_t near[] = { 0xff, 0x100, 0x101, 0x102, 0xffd, 0xffe, 0xfff, 0x1000 };
		const char *h = some[rand() % 14]; uint64_t at = near[rand() % 8]; uint8_t b[8]; size_t n = strlen(h) / 2;
		memcpy(was, code, sizeof was); hex(h, b, n);
		if (writes(TEXT + at, h, 0, 0)) { went++; memcpy(was + at, b, n); }
		assert(!memcmp(was, code, sizeof was));
		for (int k = 0; k < 2; k++) { const uint8_t *x = code + rules[k].at; assert(x[0] == 0xcc ? tail(&rules[k], x + 1) : whole(&rules[k], x)); }
	}
	printf("any bytes: %s\n", went > 500 && went < 19500 ? "some went on" : "too few or too many went on");

	/* The page tables: the kernel's half has a large page of code, one that must not run, and a table of small ones: code, a program's, one that must not run. The program's half has the same tables. */
	uint64_t *top = (uint64_t *)(ram + 0x10000), *third = (uint64_t *)(ram + 0x11000), *second = (uint64_t *)(ram + 0x12000), *first = (uint64_t *)(ram + 0x13000), no = 1ULL << 63;
	top[511] = 0x11003; third[510] = 0x12003; second[8] = TEXT | 0x1e1; second[9] = 0x400000 | 0x1e3 | no; second[10] = 0x13003; first[0] = 0x20001; first[1] = 0x21005; first[2] = 0x22001 | no;
	top[0] = 0x14007; ((uint64_t *)(ram + 0x14000))[0] = 0x600000 | 0x83; sregs.cr3 = 0x10000; told = 1; printf("guard:\n");
	on[0] = guard(&found); printf("guard: %d, %llu pages\n", on[0], (unsigned long long)found);
	const struct { const char *what; uint64_t at; int program, run; } wish[] = {
		{ "the kernel runs data", 0x700000, 0, 1 }, { "a program runs data", 0x700000, 1, 1 }, { "the same again", 0x700000, 1, 1 }, { "the kernel runs the program's page", 0x700000, 0, 1 }, { "somebody writes it", 0x700010, 1, 0 },
		{ "the same again", 0x700010, 0, 0 }, { "the kernel runs it now", 0x700000, 0, 1 }, { "the kernel runs its code", TEXT, 0, 1 }, { "the kernel writes its code", TEXT, 0, 0 }, { "the kernel writes a driver's code", 0x20000, 0, 0 }, { "the kernel writes a constant", CONSTANT, 0, 0 },
		{ "no memory", 0x9000000, 0, 1 } };
	for (size_t i = 0; i < sizeof wish / sizeof *wish; i++) {
		sregs.cs.dpl = wish[i].program ? 3 : 0;
		printf("%s:\n", wish[i].what); printf("  %d\n", may(9, wish[i].at, wish[i].run ? KVM_MEMORY_EXIT_FLAG_EXEC : KVM_MEMORY_EXIT_FLAG_WRITE));
	}
	return 0;
}
