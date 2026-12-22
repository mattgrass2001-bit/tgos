/* E-481: do libuv and libev of the base work where io_uring is closed? Declarations written out, so no headers are needed. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
size_t uv_loop_size(void); size_t uv_req_size(int); int uv_loop_init(void*); int uv_run(void*, int); const char *uv_version_string(void); const char *uv_strerror(int);
int uv_fs_stat(void*, void*, const char*, void (*)(void*)); long uv_fs_get_result(const void*); unsigned long long *uv_fs_get_statbuf(void*);
void *ev_default_loop(unsigned); unsigned ev_backend(void*);
static void done(void *r) { printf("libuv %s: stat says %ld; ", uv_version_string(), uv_fs_get_result(r)); }
int main(int c, char **v) {
  void *loop = malloc(uv_loop_size()), *req = calloc(1, uv_req_size(6 /* UV_FS */));
  int e = uv_loop_init(loop); if (e) { printf("libuv: %s\n", uv_strerror(e)); return 1; }
  if ((e = uv_fs_stat(loop, req, v[1], done))) { printf("libuv: %s\n", uv_strerror(e)); return 1; }
  uv_run(loop, 0);
  char l[256]; int ring = 0; FILE *f = popen("ls -l /proc/$PPID/fd 2>/dev/null", "r"); while (fgets(l, sizeof l, f)) ring |= strstr(l, "io_uring") != NULL; pclose(f);
  printf("ring in use: %s; ", ring ? "yes" : "no");
  void *ev = ev_default_loop(0); printf("libev: backend %u (4 is epoll, 128 io_uring)\n", ev ? ev_backend(ev) : 0); return !ev; }
