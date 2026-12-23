/* What a seccomp filter costs a program (D-270). filter-cost FILE CALLS ROUNDS: load the filter in FILE (struct sock_filter one after the other; "-" for none), then make two system calls
   CALLS times each. Printed: the filter's steps, the nanoseconds for one call in the fastest round, for both calls, and the microseconds that the kernel took to load the filter. getppid is a call that a filter allows by its number alone, so the kernel remembers the answer. ioctl is
   one where the filters here look at an argument, so the kernel runs the filter every time. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

static double now(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1e9 + t.tv_nsec;
}

int main(int argc, char **argv)
{
	static struct sock_filter filter[BPF_MAXINSNS];
	struct sock_fprog program = { .filter = filter };
	double best[2] = { 1e18, 1e18 }, load = 0;
	long calls, rounds, i, r;
	int null, on = 0;

	if (argc != 4)
		return 2;
	calls = atol(argv[2]);
	rounds = atol(argv[3]);
	null = open("/dev/null", O_RDWR);
	if (argv[1][0] != '-') {
		FILE *file = fopen(argv[1], "rb");

		if (!file)
			return 3;
		program.len = fread(filter, sizeof(filter[0]), BPF_MAXINSNS, file);
		prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
		load = now();
		if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &program)) {
			perror("filter");
			return 4;
		}
		load = now() - load;
	}
	for (r = 0; r < rounds; r++) {
		double start = now(), middle, end;

		for (i = 0; i < calls; i++)
			syscall(SYS_getppid);
		middle = now();
		for (i = 0; i < calls; i++)
			ioctl(null, FIONBIO, &on);
		end = now();
		if ((middle - start) / calls < best[0])
			best[0] = (middle - start) / calls;
		if ((end - middle) / calls < best[1])
			best[1] = (end - middle) / calls;
	}
	printf("%d %.1f %.1f %.1f\n", program.len, best[0], best[1], load / 1000);
	return 0;
}
