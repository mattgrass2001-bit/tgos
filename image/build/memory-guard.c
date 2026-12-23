/* TGOS (KI-385, D-345): puts the memory guard into the kernel, in the initramfs of Protected Gaming Mode. What it is for stands in memory-guard.py, which writes memory-guard.h.
 *
 *     tgos-memory-guard          put it in, and try it.  exit 0: it is in and works
 *     tgos-memory-guard check    only try it
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/bpf.h>
#include <linux/mount.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <unistd.h>
#include "memory-guard.h"

#define COUNT (sizeof guards / sizeof *guards)
static char log_[1 << 16];

static int bpf(int command, union bpf_attr *attr)
{
	return syscall(SYS_bpf, command, attr, sizeof *attr);
}

static int load(__u32 type, __u32 attach, __u32 hook, const __u64 *code, __u32 count, int say)
{
	union bpf_attr attr = { .prog_type = type, .expected_attach_type = attach, .attach_btf_id = hook, .insns = (unsigned long)code, .insn_cnt = count, .license = (unsigned long)"Dual MIT/GPL" };

	strcpy(attr.prog_name, "tgos_memory");
	if (say) {
		attr.log_level = 1;
		attr.log_buf = (unsigned long)log_;
		attr.log_size = sizeof log_;
	}
	return bpf(BPF_PROG_LOAD, &attr);
}

/* The place of Yama's list of the programs that named another one, which differs at every start. */
static __u64 yamas_list(void)
{
	FILE *symbols = fopen("/proc/kallsyms", "re");
	unsigned long long place = 0;
	char line[1024];

	while (symbols && fgets(line, sizeof line, symbols))
		if (strstr(line, " ptracer_relations\n")) {
			place = strtoull(line, NULL, 16);
			break;
		}
	if (symbols)
		fclose(symbols);
	return place;
}

static int put_in(int everybody)
{
	__u64 list = yamas_list();

	if (!list)
		return fprintf(stderr, "tgos-memory-guard: the kernel does not say where Yama's list is\n"), 1;
	for (unsigned int i = 0; i < COUNT; i++) {
		union bpf_attr attr = { .target_fd = everybody, .attach_type = BPF_LSM_CGROUP, .attach_flags = BPF_F_ALLOW_MULTI };
		struct bpf_insn *code = (struct bpf_insn *)guards[i].code;

		for (unsigned int at = 0; at < guards[i].count; at++)
			if (code[at].code == (BPF_LD | BPF_IMM | BPF_DW) && code[at].imm == YAMAS_LIST) {
				code[at].imm = (__u32)list;
				code[at + 1].imm = list >> 32;
			}
		attr.attach_bpf_fd = load(BPF_PROG_TYPE_LSM, BPF_LSM_CGROUP, guards[i].hook, guards[i].code, guards[i].count, 0);
		if ((int)attr.attach_bpf_fd < 0) {
			int why = errno;

			load(BPF_PROG_TYPE_LSM, BPF_LSM_CGROUP, guards[i].hook, guards[i].code, guards[i].count, 1);
			return fprintf(stderr, "tgos-memory-guard: %s: the kernel does not take it: %s: %s\n", guards[i].name, strerror(why), log_), 1;
		}
		if (bpf(BPF_PROG_ATTACH, &attr))
			return fprintf(stderr, "tgos-memory-guard: %s: cannot put it in: %m\n", guards[i].name), 1;
		close(attr.attach_bpf_fd);
	}
	return 0;
}

static int reads(pid_t whose)
{
	static char here[8];
	struct iovec to = { here, sizeof here }, from = to;

	return process_vm_readv(whose, &to, 1, &from, 1, 0) == sizeof here;
}

/* Is debugfs mounted already (the guard sees only new mounts), or can it be? This asks for it without a place to mount it on. A kernel without it says ENODEV, which is as good. */
static int shows_debugfs(void)
{
	FILE *mounts = fopen("/proc/1/mountinfo", "re");
	int fs = syscall(SYS_fsopen, "debugfs", FSOPEN_CLOEXEC), no = errno == ENODEV, there = !mounts;
	char line[8192];

	while (mounts && fgets(line, sizeof line, mounts))
		there |= !!strstr(line, " - debugfs ");
	if (mounts)
		fclose(mounts);
	if (there || fs < 0)
		return there || !no;
	no = syscall(SYS_fsconfig, fs, FSCONFIG_CMD_CREATE, NULL, NULL, 0) && errno == EPERM;
	close(fs);
	return !no;
}

/* What the guard promises, tried out: root reads the memory of a program that it started, no other one's, mounts no debugfs, and the guard stays. */
static int check(int everybody)
{
	static const __u64 yes[] = { 0x1000000b7, 0x95 };	/* r0 = 1; exit */
	union bpf_attr out = { .target_fd = everybody, .attach_bpf_fd = -1, .attach_type = BPF_LSM_CGROUP };	/* (it names no program, so it takes none out) */
	pid_t other = fork(), stranger;
	int status = 1, wrong = 0;

	if (!other) {
		pause();
		_exit(0);
	}
	stranger = other < 0 ? -1 : fork();
	if (!stranger)
		_exit(reads(other) ? 1 : errno == EPERM ? 0 : 2);
	if (stranger < 0 || waitpid(stranger, &status, 0) != stranger || status)
		wrong = fprintf(stderr, "tgos-memory-guard: a program could read another one's memory\n");
	else if (!reads(other))
		wrong = fprintf(stderr, "tgos-memory-guard: a program cannot read what it started itself: %m\n");
	else if (shows_debugfs())
		wrong = fprintf(stderr, "tgos-memory-guard: debugfs is there or can be mounted\n");
	else if (load(BPF_PROG_TYPE_SOCKET_FILTER, 0, 0, yes, 2, 0) < 0)
		wrong = fprintf(stderr, "tgos-memory-guard: no program can be put in at all, so this shows nothing: %m\n");
	else if (!bpf(BPF_PROG_DETACH, &out) || errno != EPERM)
		wrong = fprintf(stderr, "tgos-memory-guard: it could be taken out: %m\n");
	else if (load(BPF_PROG_TYPE_TRACING, BPF_MODIFY_RETURN, SECURITY_BPF, yes, 2, 0) >= 0 || errno != EPERM)
		wrong = fprintf(stderr, "tgos-memory-guard: another program could answer for it: %m\n");
	for (unsigned int i = 0; i < COUNT && !wrong; i++)
		if (load(BPF_PROG_TYPE_LSM, BPF_LSM_CGROUP, guards[i].hook, yes, 2, 0) >= 0 || errno != EPERM)
			wrong = fprintf(stderr, "tgos-memory-guard: %s: a program could be put beside it: %m\n", guards[i].name);
	if (other > 0) {
		kill(other, SIGKILL);
		waitpid(other, NULL, 0);
	}
	return !!wrong;
}

int main(int argc, char **argv)
{
	int everybody = open("/sys/fs/cgroup", O_RDONLY | O_DIRECTORY | O_CLOEXEC);

	(void)argv;
	alarm(20);						/* whatever hangs: the start goes on, and the word says that the guard is missing */
	if (everybody < 0)
		return fprintf(stderr, "tgos-memory-guard: /sys/fs/cgroup: %m\n"), 1;
	if ((argc < 2 && put_in(everybody)) || check(everybody))
		return 1;
	puts("tgos-memory-guard: no program reaches the memory of another one that it did not start, root's neither, until the PC goes off");
	return 0;
}
