#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <stdint.h>
/* the few declarations of SDL3's SDL_asyncio.h that are used */
typedef struct SDL_AsyncIO SDL_AsyncIO; typedef struct SDL_AsyncIOQueue SDL_AsyncIOQueue;
typedef struct { SDL_AsyncIO *asyncio; int type; int result; void *buffer; uint64_t offset, bytes_requested, bytes_transferred; void *userdata; } Outcome;
SDL_AsyncIOQueue *SDL_CreateAsyncIOQueue(void); bool SDL_LoadFileAsync(const char*, SDL_AsyncIOQueue*, void*); bool SDL_WaitAsyncIOResult(SDL_AsyncIOQueue*, Outcome*, int32_t);
const char *SDL_GetError(void); void SDL_DestroyAsyncIOQueue(SDL_AsyncIOQueue*); int SDL_GetVersion(void);
int main(int c, char **v) {
  SDL_AsyncIOQueue *q = SDL_CreateAsyncIOQueue(); if (!q) { printf("no queue: %s\n", SDL_GetError()); return 1; }
  Outcome o; memset(&o, 0, sizeof o);
  if (!SDL_LoadFileAsync(v[1], q, NULL) || !SDL_WaitAsyncIOResult(q, &o, 5000)) { printf("no result: %s\n", SDL_GetError()); return 1; }
  char l[256]; int ring = 0; FILE *f = popen("ls -l /proc/$PPID/fd 2>/dev/null", "r"); while (fgets(l, sizeof l, f)) ring |= strstr(l, "io_uring") != NULL; pclose(f);
  printf("SDL %d: %llu bytes read, result %d, ring in use: %s\n", SDL_GetVersion(), (unsigned long long)o.bytes_transferred, o.result, ring ? "yes" : "no");
  SDL_DestroyAsyncIOQueue(q); return o.result != 0; }
