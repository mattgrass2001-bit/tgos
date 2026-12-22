/* LD_PRELOAD in front of Mesa's amdgpu drm-shim: from the FAIL_FROM-th DRM_AMDGPU_CS ioctl on, FAIL_COUNT of them
 * fail with FAIL_ERRNO (default ENOMEM), each after FAIL_SLEEP_MS (default 0). All other ioctls go to the shim. Prints how many were seen. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <unistd.h>
static atomic_int seen, failed;
static int env(const char *n, int d) { const char *s = getenv(n); return s ? atoi(s) : d; }
int ioctl(int fd, unsigned long req, ...)
{
   static int (*next)(int, unsigned long, ...);
   va_list ap; va_start(ap, req); void *arg = va_arg(ap, void *); va_end(ap);
   if (!next) next = dlsym(RTLD_NEXT, "ioctl");
   if (_IOC_TYPE(req) == 'd' && _IOC_NR(req) == 0x40 + 0x04) { /* DRM_COMMAND_BASE + DRM_AMDGPU_CS */
      int k = ++seen;
      if (k >= env("FAIL_FROM", 5) && failed < env("FAIL_COUNT", 0)) { failed++; usleep(env("FAIL_SLEEP_MS", 0) * 1000); errno = env("FAIL_ERRNO", ENOMEM); return -1; }
   }
   return next(fd, req, arg);
}
__attribute__((destructor)) static void end(void) { fprintf(stderr, "[fail.so] CS ioctls: %d, made to fail: %d\n", seen, failed); }
