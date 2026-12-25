/* stand-in for /dev/udmabuf: the "dma-buf" is the memfd itself, which llvmpipe maps the same way */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
#include <errno.h>
#include <linux/udmabuf.h>
#include <linux/dma-buf.h>
static int is(const char *p) { return p && !strcmp(p, "/dev/udmabuf"); }
#define OPEN(name) int name(const char *p, int f, ...) { static int (*r)(const char *, int, ...); if (!r) r = dlsym(RTLD_NEXT, #name); \
  va_list a; va_start(a, f); int m = va_arg(a, int); va_end(a); return is(p) ? r("/dev/udmabuf-standin", O_RDWR | (f & O_CLOEXEC)) : r(p, f, m); }
OPEN(open)
OPEN(open64)
int ioctl(int fd, unsigned long req, ...) {
  static int (*r)(int, unsigned long, ...); if (!r) r = dlsym(RTLD_NEXT, "ioctl");
  va_list a; va_start(a, req); void *p = va_arg(a, void *); va_end(a);
  if (req == UDMABUF_CREATE) { struct udmabuf_create *c = p; if (c->offset) { errno = EINVAL; return -1; } return fcntl(c->memfd, F_DUPFD_CLOEXEC, 3); }
  if (req == DMA_BUF_IOCTL_SYNC) { return 0; }
  return r(fd, req, p);
}
