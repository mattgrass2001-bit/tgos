/* LD_PRELOAD: report the tmpfs that stands in for /sys as sysfs, so that udevadm accepts the fake device tree. Nothing else changes. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/vfs.h>
#define TMPFS_MAGIC 0x01021994
#define SYSFS_MAGIC 0x62656572
static int under_sys_fd(int fd) { char p[64], t[4096]; snprintf(p, sizeof p, "/proc/self/fd/%d", fd); ssize_t n = readlink(p, t, sizeof t - 1); if (n < 0) return 0; t[n] = 0; return strncmp(t, "/sys", 4) == 0 && (t[4] == 0 || t[4] == '/'); }
int fstatfs(int fd, struct statfs *b) { static int (*real)(int, struct statfs *); if (!real) real = dlsym(RTLD_NEXT, "fstatfs"); int r = real(fd, b); if (r == 0 && b->f_type == TMPFS_MAGIC && under_sys_fd(fd)) b->f_type = SYSFS_MAGIC; return r; }
int fstatfs64(int fd, struct statfs64 *b) { static int (*real)(int, struct statfs64 *); if (!real) real = dlsym(RTLD_NEXT, "fstatfs64"); int r = real(fd, b); if (r == 0 && b->f_type == TMPFS_MAGIC && under_sys_fd(fd)) b->f_type = SYSFS_MAGIC; return r; }
int statfs(const char *path, struct statfs *b) { static int (*real)(const char *, struct statfs *); if (!real) real = dlsym(RTLD_NEXT, "statfs"); int r = real(path, b); if (r == 0 && b->f_type == TMPFS_MAGIC && strncmp(path, "/sys", 4) == 0) b->f_type = SYSFS_MAGIC; return r; }
