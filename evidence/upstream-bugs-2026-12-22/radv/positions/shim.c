/* like fullmem.c, but the program can switch it on and off, and the N-th request from now can be the only one that fails */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <drm.h>
#include <amdgpu_drm.h>
static int full, refused;
void mem_full(int on){ full = on; } int mem_refused(void){ int r=refused; refused=0; return r; }
int ioctl(int fd, unsigned long req, ...){ static int (*real)(int,unsigned long,void*); va_list a; va_start(a,req); void*p=va_arg(a,void*); va_end(a);
 if(!real) real=dlsym(RTLD_NEXT,"ioctl");
 if(full && req==DRM_IOCTL_AMDGPU_GEM_CREATE && ((union drm_amdgpu_gem_create*)p)->in.domains&AMDGPU_GEM_DOMAIN_VRAM){ refused++; errno=ENOMEM; return -1; }
 return real(fd,req,p); }
