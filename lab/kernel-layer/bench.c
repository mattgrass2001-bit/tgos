/* What a program sees of a layer under the kernel: short kernel work, in nanoseconds for one time, the best and the middle of ROUNDS rounds. For lab/kernel-layer/run.py. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define WALK (64UL << 20)

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e9 + t.tv_nsec; }
static int one[2], two[2];
static char *memory; static size_t *next;

static void call(long n) { while (n--) syscall(SYS_getppid); }
static void files(long n) { char b[4096]; while (n--) { int f = open("/proc/self/stat", 0); if (read(f, b, sizeof b) < 0) exit(1); close(f); } }
static void pages(long n) { while (n--) { char *p = mmap(0, 1 << 20, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0); for (int i = 0; i < 1 << 20; i += 4096) p[i] = 1; munmap(p, 1 << 20); } }
static void programs(long n) { while (n--) { pid_t p = fork(); if (!p) { execl("/bin/busybox", "true", NULL); _exit(1); } waitpid(p, NULL, 0); } }
static void turns(long n)
{
	char b = 0; pid_t p = fork();
	if (!p) { for (long i = 0; i < n; i++) if (read(one[0], &b, 1) != 1 || write(two[1], &b, 1) != 1) _exit(1); _exit(0); }
	for (long i = 0; i < n; i++) if (write(one[1], &b, 1) != 1 || read(two[0], &b, 1) != 1) exit(1);
	waitpid(p, NULL, 0);
}
static void walk(long n) { size_t at = 0; while (n--) at = next[at]; if (at == 1) puts("never"); }

static int order(const void *a, const void *b) { double x = *(double *)a, y = *(double *)b; return x < y ? -1 : x > y; }

int main(int argc, char **argv)
{
	int rounds = argc > 1 ? atoi(argv[1]) : 5;
	struct { const char *name; void (*f)(long); long n; } work[] = {
		{ "system-call", call, 2000000 }, { "read-proc-file", files, 100000 }, { "256-new-pages", pages, 2000 },
		{ "start-program", programs, 500 }, { "two-programs-take-turns", turns, 100000 }, { "walk-64-mib", walk, 5000000 } };
	size_t count = WALK / 64; cpu_set_t first;
	CPU_ZERO(&first); CPU_SET(0, &first); sched_setaffinity(0, sizeof first, &first);
	if (pipe(one) || pipe(two)) return 1;
	memory = mmap(0, WALK, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
	/* a ring through every 64 bytes, in an order that no prefetcher follows */
	next = (size_t *)memory; { size_t *at = malloc(count * sizeof *at); srand(1);
		for (size_t i = 0; i < count; i++) at[i] = i;
		for (size_t i = count - 1; i; i--) { size_t j = (((size_t)rand() << 20) ^ rand()) % (i + 1), t = at[i]; at[i] = at[j]; at[j] = t; }
		for (size_t i = 0; i < count; i++) next[at[i] * 8] = at[(i + 1) % count] * 8;
		free(at); }
	for (size_t w = 0; w < sizeof work / sizeof *work; w++) {
		double t[100]; int r = rounds < 100 ? rounds : 100; long n = work[w].n / (argc > 2 ? atoi(argv[2]) : 1);
		for (int i = 0; i < r; i++) { double s = now(); work[w].f(n); t[i] = (now() - s) / n; }
		qsort(t, r, sizeof *t, order);
		printf("bench %s %.1f %.1f\n", work[w].name, t[0], t[r / 2]); fflush(stdout);
	}
	return 0;
}
