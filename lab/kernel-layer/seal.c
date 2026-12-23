/* A one-way seal on parts of a virtual PC's memory, for an unchanged QEMU on an unchanged KVM (lab/kernel-layer/run.py). LAB ONLY.
 *
 *   gcc -shared -fPIC -O2 -Wall -Wextra -pthread -o seal.so seal.c      LD_PRELOAD=./seal.so SEAL_SOCKET=PATH qemu-system-x86_64 -accel kvm ...
 *
 * QEMU holds the guest's memory as its own. A page that QEMU's process may only read, KVM maps only readable into the guest (the second level of page tables, EPT or NPT), so a write from
 * inside the guest fails, whatever the guest's kernel wrote into its own page tables. That is the whole layer: this file makes pages read-only on request. It holds while this start of the guest
 * runs: a restarted guest's kernel lies elsewhere, unsealed. It is no protection against QEMU itself, nor with a second mapping of the memory (memory-backend-file,share=on) or a memory balloon,
 * which can throw a sealed page away; run.py and lab/vm-start.sh use neither. One line per connection:
 *
 *   seal ADDRESS LENGTH     the pages can only be read from now on. ADDRESS is QEMU's own (its monitor's "gpa2hva"). No command takes it back. After "failed" a part may be sealed.
 *   audit ADDRESS LENGTH    writes are let through, but each page is written down first. "log" returns them.
 *   log                     every write seen since the last "log", one line each: SECONDS ADDRESS OFFSET+OLD>NEW,... (hexadecimal; the bytes that changed)
 *   rules FILE              which changes of its own code this kernel may make (rules.py), for "check"
 *   check ADDRESS LENGTH GUEST    "seal", but a change that the rules allow is made. GUEST is where the pages lie in the guest. "log" also names each one: SECONDS let OFFSET BYTES RULE,
 *                           and what was refused, with "seal" too: SECONDS refused ADDRESS BYTES WHY
 *
 * check: when KVM comes back because the guest wrote to a sealed page, this file looks at the instruction and at the bytes that it wants to write, before they are written. The kernel changes its code
 * with one instruction (rep movsb, in text_poke_memcpy) and in three steps: a breakpoint over the first byte, then the other bytes, then the first byte. Each step has to fit the place's rule. If it
 * does, the bytes that were looked at are written from outside, through /proc/self/mem, so the page is never open to the guest, and the guest goes on behind the instruction. If it does not, QEMU
 * gets KVM's error as before, and the VM stops. A host whose kernel refuses such a write to a program's own read-only memory (proc_mem.force_override=ptrace or never; "ptrace" is Linux's own default since 7.1,
 * the distributions seen so far keep "always") stops the VM at the first right change: "right, but it could not be written".
 *
 *                           What "check" leaves open: the first step puts a breakpoint over the instruction, and nothing here asks when the other two come. At a breakpoint the kernel looks up where to go on in a list
 *                           in ordinary memory (text_poke_array), so whoever writes there decides it. A driver's code is not looked at either.
 *
 *   guard                   after "check": the kernel runs only the code that it can run at this moment. Memory that the VM gets later is not covered. Needs a KVM with the no-write and no-execute attributes for the guest's pages, which no released
 *                           kernel has (branch kvm-memprot-v4 of kvm.git), and a VM that is paused.
 *
 * guard: from outside, the kernel's own page tables are read once. The pages that they let the kernel run get "no write", every other page "no execute". A program's code then stops at its first
 * instruction in a page: it is let through, and the page takes no more writes until the next write, which takes the right to run away again. If the kernel itself comes to a page that it could not run
 * at the moment of "guard", QEMU gets the error, and the VM stops: new code, a moved page table, but also every driver that is loaded later and every program for BPF, because nothing here checks a
 * signature. A page that a program has run is open to the kernel too: KVM's attribute has one "no execute" for both.
 *
 * audit uses userfaultfd's write protection: the writer waits until the page is copied, then the page is opened, and closed again a moment later, when the change is read. Several writes
 * to a page inside that moment count as one.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/kvm.h>
#include <linux/userfaultfd.h>
#include <poll.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define PAGE 4096UL
#define PAUSE_MS 2

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static char *notes; static size_t notes_size, notes_used;
static int uffd = -1;

static double now(void) { struct timespec t; clock_gettime(CLOCK_REALTIME, &t); return t.tv_sec + t.tv_nsec / 1e9; }

static void note(const char *text)
{
	size_t n = strlen(text);
	pthread_mutex_lock(&lock);
	if (notes_used + n + 1 > notes_size) {
		char *bigger = realloc(notes, notes_size = (notes_used + n + 1) * 2);
		if (!bigger) abort();
		notes = bigger;
	}
	memcpy(notes + notes_used, text, n + 1);
	notes_used += n;
	pthread_mutex_unlock(&lock);
}

static int protect(uint64_t at, uint64_t length, int on)
{
	struct uffdio_writeprotect w = { .range = { at, length }, .mode = on ? UFFDIO_WRITEPROTECT_MODE_WP : 0 };
	return ioctl(uffd, UFFDIO_WRITEPROTECT, &w);
}

static void *watch(void *unused)
{
	static unsigned char before[PAGE];
	static char line[PAGE * 16];
	struct pollfd p = { .fd = uffd, .events = POLLIN };
	(void)unused;
	for (;;) {
		struct uffd_msg m;
		uint64_t page; int used; double when;
		if (poll(&p, 1, -1) < 0 || read(uffd, &m, sizeof m) != sizeof m || m.event != UFFD_EVENT_PAGEFAULT)
			continue;
		page = m.arg.pagefault.address & ~(PAGE - 1);
		when = now();
		memcpy(before, (void *)page, PAGE);
		protect(page, PAGE, 0);
		usleep(PAUSE_MS * 1000);
		protect(page, PAGE, 1);
		used = snprintf(line, sizeof line, "%.6f %lx ", when, (unsigned long)page);
		for (unsigned i = 0; i < PAGE; i++) {
			unsigned char after = ((volatile unsigned char *)page)[i];
			if (after != before[i])
				used += snprintf(line + used, sizeof line - used, "%x+%02x>%02x,", i, before[i], after);
		}
		snprintf(line + used, sizeof line - used, "\n");
		note(line);
	}
	return NULL;
}

static int audit(uint64_t at, uint64_t length)
{
	pthread_t t;
	if (uffd < 0) {
		struct uffdio_api api = { .api = UFFD_API, .features = UFFD_FEATURE_PAGEFAULT_FLAG_WP };
		uffd = syscall(SYS_userfaultfd, O_CLOEXEC);
		if (uffd < 0 || ioctl(uffd, UFFDIO_API, &api) || pthread_create(&t, NULL, watch, NULL))
			return -1;
	}
	struct uffdio_register r = { .range = { at, length }, .mode = UFFDIO_REGISTER_MODE_WP };
	return ioctl(uffd, UFFDIO_REGISTER, &r) ? -1 : protect(at, length, 1);
}

/* ---- check: the rules, and the guest's own writes ---- */

struct rule { uint32_t at; uint8_t kind, length, nothing[5], jump[5]; char name[64]; };
static struct rule *rules; static size_t rules_n;
static uint32_t *functions; static size_t functions_n;
static struct { uint64_t host, length, guest; } checked;
static struct { uint64_t host, length; } sealed[8]; static unsigned sealed_n;
static struct { uint32_t slot; uint64_t guest, size, host; } slots[128]; static unsigned slots_n;
static pthread_mutex_t door = PTHREAD_MUTEX_INITIALIZER;                  /* the slots, and one change of code at a time */

static int hex(const char *text, uint8_t *to, size_t n)
{
	for (size_t i = 0; i < n; i++)
		if (sscanf(text + 2 * i, "%2hhx", &to[i]) != 1) return -1;
	return text[2 * n] ? -1 : 0;
}

static int read_rules(const char *path)
{
	char line[400]; size_t room = 0, froom = 0; FILE *f = fopen(path, "re");
	if (!f) return -1;
	rules_n = functions_n = 0;
	while (fgets(line, sizeof line, f)) {
		struct rule r = { .length = 5 }; char nothing[12], jump[12]; unsigned at, length; int ok = 0;
		if (sscanf(line, "F %x", &at) == 1) {
			if (functions_n == froom && !(functions = realloc(functions, (froom = froom * 2 + 1024) * sizeof *functions))) abort();
			if (functions_n && at <= functions[functions_n - 1]) goto bad;
			functions[functions_n++] = at;
			continue;
		}
		if (sscanf(line, "J %x %u %11s %11s %63s", &at, &length, nothing, jump, r.name) == 5)
			ok = (length == 2 || length == 5) && !hex(nothing, r.nothing, length) && !hex(jump, r.jump, length);
		else if (sscanf(line, "N %x %u %63s", &at, &length, r.name) == 3)
			ok = length == 2 || length == 5;
		else if (sscanf(line, "C %x %63s", &at, r.name) == 2 || sscanf(line, "T %x %63s", &at, r.name) == 2)
			ok = length = 5;
		if (!ok || (rules_n && at < rules[rules_n - 1].at + rules[rules_n - 1].length)) goto bad;
		r.kind = line[0]; r.at = at; r.length = length;
		if (rules_n == room && !(rules = realloc(rules, (room = room * 2 + 1024) * sizeof *rules))) abort();
		rules[rules_n++] = r;
	}
	fclose(f);
	if (rules_n && functions_n) return 0;
	errno = ENODATA;
	return -1;
bad:
	fclose(f); rules_n = functions_n = 0; errno = EBADMSG;
	return -1;
}

static int is_function(int64_t at)
{
	size_t low = 0, high = functions_n;
	while (low < high) {
		size_t middle = (low + high) / 2;
		if (functions[middle] == at) return 1;
		if (functions[middle] < at) low = middle + 1; else high = middle;
	}
	return 0;
}

/* May these bytes stand at this place, as a whole instruction? */
static int whole(const struct rule *r, const uint8_t *b)
{
	static const uint8_t call[][5] = { { 0x0f, 0x1f, 0x44, 0, 0 }, { 0x2e, 0x2e, 0x2e, 0x31, 0xc0 }, { 0x67, 0x48, 0x0f, 0xb9, 0x3a }, { 0x3e, 0x3e, 0xc6, 0x07, 0 } }, ret[5] = { 0xc3, 0xcc, 0xcc, 0xcc, 0xcc };
	int32_t to;
	if (r->kind == 'J')
		return !memcmp(b, r->nothing, r->length) || !memcmp(b, r->jump, r->length);
	memcpy(&to, b + 1, 4);
	if (b[0] == (r->kind == 'C' ? 0xe8 : 0xe9))
		return is_function((int64_t)r->at + 5 + to);
	if (r->kind == 'T')
		return !memcmp(b, ret, 5);
	for (unsigned i = 0; i < sizeof call / sizeof *call; i++)
		if (!memcmp(b, call[i], 5)) return 1;
	return 0;
}

/* Is there an instruction for this place that ends in these bytes? */
static int tail(const struct rule *r, const uint8_t *b)
{
	static const uint8_t first[] = { 0xe8, 0xe9, 0xc3, 0x0f, 0x2e, 0x67, 0x3e, 0x66, 0xeb };
	uint8_t t[5];
	memcpy(t + 1, b, r->length - 1);
	for (unsigned i = 0; i < sizeof first; i++) {
		t[0] = first[i];
		if (whole(r, t)) return 1;
	}
	return 0;
}

/* NULL: the N bytes NEW may be written at the code's byte AT, where OLD (the instruction) stands now. Otherwise why not. *WHICH is the place's rule. */
static const char *judge(uint64_t at, size_t n, const uint8_t *new, const uint8_t *code, const struct rule **which)
{
	size_t low = 0, high = rules_n; const struct rule *r; uint8_t now[5]; size_t in;
	*which = NULL;
	while (low < high) {                                                /* the last rule that begins at AT or before */
		size_t middle = (low + high) / 2;
		if (rules[middle].at <= at) low = middle + 1; else high = middle;
	}
	if (!low || at >= rules[low - 1].at + rules[low - 1].length) return "no switch and no static call is here";
	r = *which = &rules[low - 1]; in = at - r->at;
	if (r->kind == 'N') return "this one never turns after the start";
	if (n > r->length - in) return "longer than the instruction";
	memcpy(now, code + r->at, r->length);
	if (in == 0 && n == 1 && new[0] == 0xcc)
		return whole(r, now) ? NULL : "a breakpoint over an instruction that is not right itself";
	if (now[0] != 0xcc) return "no breakpoint stands over the instruction";
	if (in == 1 && n == r->length - 1u)
		return tail(r, new) ? NULL : "no right instruction ends like this";
	if (in == 0 && n == 1) {
		now[0] = new[0];
		return whole(r, now) ? NULL : "the finished instruction is not right";
	}
	return "not one of the three steps";
}

static uint8_t *host_of(uint64_t guest)
{
	for (unsigned i = 0; i < slots_n; i++)
		if (guest >= slots[i].guest && guest - slots[i].guest < slots[i].size) return (uint8_t *)(slots[i].host + (guest - slots[i].guest));
	return NULL;
}

/* The host's address of what the guest calls VA, or NULL. */
static uint8_t *look(int vcpu, uint64_t va)
{
	struct kvm_translation t = { .linear_address = va };
	return syscall(SYS_ioctl, vcpu, KVM_TRANSLATE, &t) || !t.valid ? NULL : host_of(t.physical_address);
}

static void tell(const char *what, uint64_t at, const uint8_t *bytes, size_t n, const char *why)
{
	char line[400]; int used = snprintf(line, sizeof line, "%.6f %s %lx ", now(), what, (unsigned long)at);
	for (size_t i = 0; i < n; i++) used += snprintf(line + used, sizeof line - used, "%02x", bytes[i]);
	snprintf(line + used, sizeof line - used, "%s %s\n", n ? "" : "-", why);
	note(line);
	if (what[0] == 'r') fprintf(stderr, "seal: %s", line);
}

/* The guest wrote to a page that it may only read. 1: the change was right and is made. */
static int let_through(int vcpu)
{
	static int memory = -1;
	struct kvm_regs r; uint8_t *code, *from, *to, bytes[8]; const struct rule *rule; const char *why; uint64_t at; size_t n;
	if (syscall(SYS_ioctl, vcpu, KVM_GET_REGS, &r)) return 0;
	code = look(vcpu, r.rip); to = look(vcpu, r.rdi); from = look(vcpu, r.rsi);
	if (!code || (r.rip & (PAGE - 1)) == PAGE - 1 || code[0] != 0xf3 || code[1] != 0xa4 || (r.rflags & 0x400)) {
		tell("refused", r.rip, code ? code : (const uint8_t *)"", code ? 1 : 0, "not the instruction with which the kernel changes its code; the address is the instruction's, in the guest");
		return 0;
	}
	if (!to || !from) { tell("refused", r.rdi, NULL, 0, "an address of the guest that leads nowhere"); return 0; }
	n = r.rcx < sizeof bytes ? r.rcx : sizeof bytes;
	for (size_t i = 0; i < n; i++) {                                    /* byte by byte: an instruction may lie across two pages. Read once: what is judged is what is written */
		uint8_t *one = look(vcpu, r.rsi + i);
		if (!one || look(vcpu, r.rdi + i) != to + i) { tell("refused", r.rdi, NULL, 0, "an address of the guest that leads nowhere"); return 0; }
		bytes[i] = *one;
	}
	at = (uint64_t)to - checked.host;
	if (!checked.length || at >= checked.length) { tell("refused", (uint64_t)to, bytes, n, "sealed; the address is QEMU's"); return 0; }
	if (!n || r.rcx > 5) why = "not one of the three steps", rule = NULL;
	else why = judge(at, n, bytes, (uint8_t *)checked.host, &rule);
	if (why) {
		char text[200]; snprintf(text, sizeof text, "%s%s%s", why, rule ? ": " : "", rule ? rule->name : "");
		tell("refused", at, bytes, n, text);
		return 0;
	}
	if (memory < 0) memory = open("/proc/self/mem", O_RDWR | O_CLOEXEC);
	if (pwrite(memory, bytes, n, (off_t)(uintptr_t)to) != (ssize_t)n || memcmp(to, bytes, n)) { tell("refused", at, bytes, n, "right, but it could not be written"); return 0; }
	r.rip += 2; r.rdi += n; r.rsi += n; r.rcx = 0;
	if (syscall(SYS_ioctl, vcpu, KVM_SET_REGS, &r)) return 0;
	tell("let", at, bytes, n, rule->name);
	return 1;
}

/* ---- guard: what may run ---- */

#ifndef KVM_MEMORY_ATTRIBUTE_NX                                                /* kvm.git, branch kvm-memprot-v4, e71c4e83c039 */
#define KVM_MEMORY_ATTRIBUTE_NW (1ULL << 1)
#define KVM_MEMORY_ATTRIBUTE_NX (1ULL << 2)
#define KVM_MEMORY_EXIT_FLAG_WRITE (1ULL << 1)
#define KVM_MEMORY_EXIT_FLAG_EXEC (1ULL << 2)
#endif
enum { DATA, PROGRAM, KERNEL };                                                /* what a guest's page may be used for */
static uint8_t *use; static uint64_t use_n;
static int machine = -1, processor = -1;

static int allow(uint64_t guest, uint64_t length, int what)
{
	struct kvm_memory_attributes m = { .address = guest, .size = length, .attributes = what == DATA ? KVM_MEMORY_ATTRIBUTE_NX : KVM_MEMORY_ATTRIBUTE_NW };
	if (guest / PAGE + length / PAGE > use_n) { errno = ERANGE; return -1; }
	if (syscall(SYS_ioctl, machine, KVM_SET_MEMORY_ATTRIBUTES, &m)) { fprintf(stderr, "seal: KVM did not take %llx for %llx bytes at %llx: %m\n", m.attributes, m.size, m.address); return -1; }
	memset(use + guest / PAGE, what, length / PAGE);
	return 0;
}

/* Every page that the kernel's half of the page tables (from entry FIRST = 256 of the top one) lets the kernel run. */
static int walk(uint64_t table, int level, int first, uint64_t *found)
{
	uint64_t *entry = (uint64_t *)host_of(table & 0xffffffffff000ULL);
	if (!entry) return 0;
	for (int i = first; i < 512; i++) {
		uint64_t e = entry[i], size = PAGE << (9 * (level - 1));
		if (!(e & 1) || e >> 63) continue;                              /* not there, or never to be run */
		if (level > 1 && !(e & 0x80)) { if (walk(e, level - 1, 0, found)) return -1; continue; }
		if (e & 4 || !host_of(e & 0xffffffffff000ULL & ~(size - 1))) continue;       /* a program's page (vsyscall), or no memory */
		if (allow(e & 0xffffffffff000ULL & ~(size - 1), size, KERNEL)) return -1;
		*found += size / PAGE;
	}
	return 0;
}

static int guard(uint64_t *found)
{
	struct kvm_sregs s; uint64_t end = 0;
	if (!checked.length || use || machine < 0 || processor < 0 || syscall(SYS_ioctl, processor, KVM_GET_SREGS, &s)) { errno = EINVAL; return -1; }
	for (unsigned i = 0; i < slots_n; i++)
		if (slots[i].size && slots[i].guest + slots[i].size > end) end = slots[i].guest + slots[i].size;
	if (!(use = calloc(use_n = end / PAGE, 1))) return -1;
	for (unsigned i = 0; i < slots_n; i++)
		if (slots[i].size && allow(slots[i].guest, slots[i].size, DATA)) return -1;
	return walk(s.cr3, s.cr4 & 0x1000 ? 5 : 4, 256, found);               /* CR4.LA57: five levels */
}

static int is_sealed(const uint8_t *page)
{
	for (unsigned i = 0; i < sealed_n; i++)
		if ((uint64_t)page - sealed[i].host < sealed[i].length) return 1;
	return 0;
}

/* What follows when the guest wants to run (RUNS) or to write a page that is IS. AGAIN: it is allowed by now, because the other processor asked for the same page at the same moment and came first. */
enum { REFUSED, AGAIN, TO_PROGRAM, TO_DATA, ASK_THE_RULES };
static int answer(int is, int runs, int a_program, int locked)
{
	if (runs) return is != DATA ? AGAIN : a_program ? TO_PROGRAM : REFUSED;
	return is == PROGRAM ? TO_DATA : is == DATA && !locked ? AGAIN : ASK_THE_RULES;
}

/* KVM came back because the guest did with a page what "guard" does not allow. 1: it may, now. 0: no. -1: it is a change of the kernel's code, or of a constant. */
static int may(int vcpu, uint64_t guest, uint64_t flags)
{
	struct kvm_sregs s; struct kvm_regs r; char text[200];
	if (guest / PAGE >= use_n || syscall(SYS_ioctl, vcpu, KVM_GET_SREGS, &s) || syscall(SYS_ioctl, vcpu, KVM_GET_REGS, &r)) return 0;
	guest &= ~(PAGE - 1);
	if (!(flags & (KVM_MEMORY_EXIT_FLAG_EXEC | KVM_MEMORY_EXIT_FLAG_WRITE))) return -1;
	switch (answer(use[guest / PAGE], !!(flags & KVM_MEMORY_EXIT_FLAG_EXEC), s.cs.dpl == 3, is_sealed(host_of(guest)))) {
	case AGAIN: return 1;
	case TO_PROGRAM: return !allow(guest, PAGE, PROGRAM);
	case TO_DATA: return !allow(guest, PAGE, DATA);
	case ASK_THE_RULES: return -1;
	}
	snprintf(text, sizeof text, "the kernel would run a page that was no code when the guard came; the address is the guest's own, the instruction %llx", (unsigned long long)r.rip);
	tell("refused", guest, NULL, 0, text);
	return 0;
}

/* KVM's page about this processor: why it came back. */
static struct kvm_run *said_by(int vcpu)
{
	static struct { int fd; struct kvm_run *run; } known[64]; static unsigned n;
	for (unsigned i = 0; i < n; i++)
		if (known[i].fd == vcpu) return known[i].run;
	void *run = n < 64 ? mmap(NULL, PAGE, PROT_READ, MAP_SHARED, vcpu, 0) : MAP_FAILED;
	if (run == MAP_FAILED) return NULL;
	known[n].fd = vcpu; known[n].run = run;
	return known[n++].run;
}

int ioctl(int fd, unsigned long request, ...)
{
	va_list a; void *arg; long rc;
	va_start(a, request); arg = va_arg(a, void *); va_end(a);
	for (;;) {
		int right = -1; struct kvm_run *run;
		if (request == KVM_RUN && processor < 0) processor = fd;
		rc = syscall(SYS_ioctl, fd, request, arg);
		if (rc != -1 || errno != EFAULT || request != KVM_RUN) break;
		pthread_mutex_lock(&door);
		if (use && (run = said_by(fd)) && run->exit_reason == KVM_EXIT_MEMORY_FAULT) right = may(fd, run->memory_fault.gpa, run->memory_fault.flags);
		if (right < 0) right = let_through(fd);
		pthread_mutex_unlock(&door);
		if (!right) { errno = EFAULT; return -1; }
	}
	if (!rc && (request == KVM_SET_USER_MEMORY_REGION || request == KVM_SET_USER_MEMORY_REGION2)) {
		struct kvm_userspace_memory_region *m = arg; unsigned i;
		pthread_mutex_lock(&door); machine = fd;
		for (i = 0; i < slots_n && slots[i].slot != m->slot; i++);
		if (m->slot >> 16 == 0 && i < sizeof slots / sizeof *slots) {      /* the first address space only; the other one is the firmware's (SMM) */
			slots[i].slot = m->slot; slots[i].guest = m->guest_phys_addr; slots[i].size = m->memory_size; slots[i].host = m->userspace_addr;
			if (i == slots_n) slots_n++;
		}
		pthread_mutex_unlock(&door);
	}
	return rc;
}

static int check(uint64_t at, uint64_t length, uint64_t guest)
{
	int rc = -1;
	pthread_mutex_lock(&door);
	if (!rules_n || checked.length || host_of(guest) != (uint8_t *)at) errno = EINVAL;
	else if (!(rc = mprotect((void *)at, length, PROT_READ))) { checked.host = at; checked.length = length; checked.guest = guest; }
	pthread_mutex_unlock(&door);
	return rc;
}

static void *serve(void *path)
{
	struct sockaddr_un a = { .sun_family = AF_UNIX };
	int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	strncpy(a.sun_path, path, sizeof a.sun_path - 1);
	unlink(a.sun_path);
	if (s < 0 || bind(s, (struct sockaddr *)&a, sizeof a) || listen(s, 4)) { perror("seal: socket"); abort(); }
	for (;;) {
		char ask[400] = "", say[200], file[300]; unsigned long at, length, guest; int rc = -1, c = accept(s, NULL, NULL);
		if (c < 0) continue;
		ssize_t n = read(c, ask, sizeof ask - 1);
		if (n > 0 && !strncmp(ask, "log", 3)) {
			pthread_mutex_lock(&lock);
			for (size_t sent = 0; sent < notes_used; ) {
				ssize_t k = write(c, notes + sent, notes_used - sent);
				if (k <= 0) break;
				sent += k;
			}
			notes_used = 0;
			pthread_mutex_unlock(&lock);
			close(c);
			continue;
		}
		errno = EINVAL;
		if (n > 0 && sscanf(ask, "seal %lx %lx", &at, &length) == 2 && !((at | length) % PAGE) && length && sealed_n < sizeof sealed / sizeof *sealed) {
			pthread_mutex_lock(&door);
			if (!(rc = mprotect((void *)at, length, PROT_READ))) { sealed[sealed_n].host = at; sealed[sealed_n++].length = length; }
			pthread_mutex_unlock(&door);
		}
		else if (n > 0 && sscanf(ask, "audit %lx %lx", &at, &length) == 2 && !((at | length) % PAGE) && length)
			rc = audit(at, length);
		else if (n > 0 && sscanf(ask, "check %lx %lx %lx", &at, &length, &guest) == 3 && !((at | length | guest) % PAGE) && length)
			rc = check(at, length, guest);
		else if (n > 0 && sscanf(ask, "rules %299s", file) == 1)
			rc = read_rules(file);
		else if (n > 0 && !strncmp(ask, "guard", 5)) {
			uint64_t found = 0;
			pthread_mutex_lock(&door); rc = guard(&found); pthread_mutex_unlock(&door);
			if (!rc) { snprintf(say, sizeof say, "done: the kernel can run %llu pages\n", (unsigned long long)found); if (write(c, say, strlen(say)) < 0) perror("seal: answer"); close(c); continue; }
		}
		snprintf(say, sizeof say, rc ? "failed: %s\n" : "done\n", strerror(errno));
		if (write(c, say, strlen(say)) < 0) perror("seal: answer");
		close(c);
	}
	return NULL;
}

__attribute__((constructor)) static void start(void)
{
	pthread_t t; char *path = getenv("SEAL_SOCKET");
	if (path && pthread_create(&t, NULL, serve, strdup(path))) abort();
	unsetenv("LD_PRELOAD");
}
