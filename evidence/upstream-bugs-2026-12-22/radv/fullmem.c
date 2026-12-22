/* Between Mesa and its stand-in for the kernel driver: from memory_full_from_now_on() on, a new buffer in graphics memory is refused
 * with ENOMEM, as the kernel does when the memory is full. FULL_FOR=N: only the first N requests are refused. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <drm.h>
#include <amdgpu_drm.h>
static int full, refused; static long left = -1;
__attribute__((destructor)) static void end(void) { fprintf(stderr, "   (requests refused: %d)\n", refused); }
void memory_full_from_now_on(void) { const char *n = getenv("FULL_FOR"); full = 1; left = n ? atol(n) : -1; }
int ioctl(int fd, unsigned long req, ...) {
  static int (*real)(int, unsigned long, void *); va_list a; va_start(a, req); void *p = va_arg(a, void *); va_end(a);
  if (!real) real = dlsym(RTLD_NEXT, "ioctl");
  if (full && left && req == DRM_IOCTL_AMDGPU_GEM_CREATE && ((union drm_amdgpu_gem_create *)p)->in.domains & AMDGPU_GEM_DOMAIN_VRAM) {
    if (left > 0) left--;
    refused++; errno = ENOMEM; return -1; }
  return real(fd, req, p); }
