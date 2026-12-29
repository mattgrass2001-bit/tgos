#define _GNU_SOURCE
#include <stdlib.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <linux/udmabuf.h>
#include <linux/dma-buf.h>
/* stands in for /dev/udmabuf (the sandbox's kernel has none): the "dma-buf" is the memfd itself */
int ioctl(int fd, unsigned long req, ...) {
  static int (*real)(int, unsigned long, ...); if (!real) real = dlsym(RTLD_NEXT, "ioctl");
  va_list ap; va_start(ap, req); void *arg = va_arg(ap, void *); va_end(ap);
  if ((unsigned)req == (unsigned)UDMABUF_CREATE) { struct udmabuf_create *c = arg; int n = fcntl(c->memfd, F_DUPFD_CLOEXEC, 3); if (getenv("SHIMLOG")) fprintf(stderr, "shim: create %d %llu -> %d\n", c->memfd, (unsigned long long)c->size, n); return n; }
  if ((unsigned)req == (unsigned)DMA_BUF_IOCTL_SYNC) return 0;
  return real(fd, req, arg);
}
