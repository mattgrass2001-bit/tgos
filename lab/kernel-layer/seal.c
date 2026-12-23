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
 *
 * audit uses userfaultfd's write protection: the writer waits until the page is copied, then the page is opened, and closed again a moment later, when the change is read. Several writes
 * to a page inside that moment count as one.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/userfaultfd.h>
#include <poll.h>
#include <pthread.h>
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

static void *serve(void *path)
{
	struct sockaddr_un a = { .sun_family = AF_UNIX };
	int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	strncpy(a.sun_path, path, sizeof a.sun_path - 1);
	unlink(a.sun_path);
	if (s < 0 || bind(s, (struct sockaddr *)&a, sizeof a) || listen(s, 4)) { perror("seal: socket"); abort(); }
	for (;;) {
		char ask[200] = "", say[200]; unsigned long at, length; int rc = -1, c = accept(s, NULL, NULL);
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
		if (n > 0 && sscanf(ask, "seal %lx %lx", &at, &length) == 2 && !((at | length) % PAGE) && length)
			rc = mprotect((void *)at, length, PROT_READ);
		else if (n > 0 && sscanf(ask, "audit %lx %lx", &at, &length) == 2 && !((at | length) % PAGE) && length)
			rc = audit(at, length);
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
