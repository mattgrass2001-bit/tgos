// A stand-in for a game (or for the desktop) in a test of a memory shortage: it draws nothing, but it needs its memory for every frame.
//
//   frames NAME FPS SECONDS HOT_MIB WARM_MIB COLD_MIB FILE [MORE_MIB AT_SECOND]
//
// Each frame touches 1/30 of the HOT memory (so each hot page comes up twice a second at 60 fps), 1/1200 of the WARM memory (each page every 20 s, like the parts of a
// level that the player comes back to), nothing of the COLD memory, and 1/60 of FILE, which is mapped as program code is. After a late frame the next one starts at once.
// From AT_SECOND on, it takes MORE memory in five seconds, as a game does that loads the next level. That is WARM memory afterwards.
// With BUSY_MS in the environment each frame takes at least so long and keeps a processor busy, as a game does. Without it the stand-in is as idle as a paused one.
// The times of the frames lie in locked memory and are written at the end, so that the measurement itself waits for nothing.
//
// Output: one line "late AT_MS TOOK_MS" for each frame that took longer than 50 ms, and one line of JSON with the sums.
#define _GNU_SOURCE
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define PAGE 4096
#define MIB (1024 * 1024 / PAGE)
static volatile sig_atomic_t stop;
static void on_signal(int s) { (void)s; stop = 1; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_BOOTTIME, &t); return t.tv_sec + t.tv_nsec / 1e9; }

// A page that shrinks to about a quarter, as the PC's memory did (16.1 GB of swap in 4.0 GB of zram): three quarters zeros with a counter, one quarter noise.
static uint64_t noise = 88172645463325252ull;
static void fill(char *page) {
  uint64_t *w = (uint64_t *)page;
  for (int i = 0; i < PAGE / 8; i++) {
    noise ^= noise << 13; noise ^= noise >> 7; noise ^= noise << 17;
    w[i] = i % 4 ? 0 : noise;
  }
}
static char *memory(size_t pages) {
  if (!pages) return NULL;
  char *m = mmap(NULL, pages * PAGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (m == MAP_FAILED) { perror("mmap"); exit(1); }
  for (size_t i = 0; i < pages; i++) fill(m + i * PAGE);
  return m;
}
static uint64_t sum;
static size_t touch(char *m, size_t pages, size_t from, size_t count, int write) {
  for (size_t i = 0; i < count && pages; i++, from = (from + 1) % pages) {
    if (write) m[from * PAGE + 8]++; else sum += (unsigned char)m[from * PAGE];
  }
  return from;
}

int main(int argc, char **argv) {
  if (argc < 8) { fprintf(stderr, "usage: frames NAME FPS SECONDS HOT_MIB WARM_MIB COLD_MIB FILE\n"); return 2; }
  double fps = atof(argv[2]), seconds = atof(argv[3]), busy = getenv("BUSY_MS") ? atof(getenv("BUSY_MS")) / 1000 : 0;
  size_t hot = strtoul(argv[4], 0, 10) * MIB, warm = strtoul(argv[5], 0, 10) * MIB, code = 0;
  memory(strtoul(argv[6], 0, 10) * MIB);
  char *h = memory(hot), *w = memory(warm), *c = NULL;
  int fd = open(argv[7], O_RDONLY);
  off_t size = fd < 0 ? 0 : lseek(fd, 0, SEEK_END);      // a disk has no size in fstat()
  if (size >= PAGE) {
    code = size / PAGE; c = mmap(NULL, code * PAGE, PROT_READ, MAP_SHARED, fd, 0);
    if (c == MAP_FAILED) { perror("mmap file"); return 1; }
  }
  size_t more = argc > 9 ? strtoul(argv[8], 0, 10) * MIB : 0, taken = 0, im = 0;
  double at = argc > 9 ? atof(argv[9]) : 0;
  char *m = NULL;
  if (more && (m = mmap(NULL, more * PAGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0)) == MAP_FAILED) { perror("mmap more"); return 1; }
  size_t room = (size_t)(fps * seconds * 1.2) + 1000, frames = 0;
  struct frame { float at, took; } *log = mmap(NULL, room * sizeof *log, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (log == MAP_FAILED || mlock(log, room * sizeof *log)) { perror("log"); return 1; }
  signal(SIGTERM, on_signal); signal(SIGINT, on_signal);
  size_t ih = 0, iw = 0, ic = 0;
  for (int i = 0; i < 60; i++) ic = touch(c, code, ic, code / 60 + 1, 0);
  double t0 = now(), step = 1 / fps, next = t0;
  fprintf(stderr, "%s ready\n", argv[1]);
  while (!stop && frames < room) {
    double a = now();
    if (a - t0 > seconds) break;
    ih = touch(h, hot, ih, hot / 30 + (hot > 0), 1);
    iw = touch(w, warm, iw, warm / 1200 + (warm > 0), 1);
    ic = touch(c, code, ic, code / 60 + (code > 0), 0);
    if (more && a - t0 >= at) {
      for (size_t i = 0; i < more / (5 * fps) + 1 && taken < more; i++) fill(m + taken++ * PAGE);
      if (taken == more) im = touch(m, more, im, more / 1200 + 1, 1);
    }
    double b = now();
    while (b - a < busy) b = now();
    log[frames].at = a - t0; log[frames++].took = b - a;
    next += step; if (next < b) next = b;
    struct timespec s = { (time_t)(next - b), (long)((next - b - (time_t)(next - b)) * 1e9) };
    nanosleep(&s, NULL);
  }
  double total = now() - t0, longest = 0, longest_at = 0, lost = 0, late = 0;
  for (size_t i = 0; i < frames; i++) {
    double took = log[i].took;
    if (took > longest) { longest = took; longest_at = log[i].at; }
    if (took > step) lost += took - step;
    if (took > 0.05) { late++; printf("late %.0f %.0f\n", log[i].at * 1000, took * 1000); }
  }
  printf("{\"name\": \"%s\", \"start\": %.3f, \"seconds\": %.1f, \"frames\": %zu, \"over_50ms\": %.0f, \"longest_ms\": %.0f, \"longest_at_s\": %.1f, \"lost_s\": %.2f}\n",
         argv[1], t0, total, frames, late, longest * 1000, longest_at, lost);
  return sum == 42 ? 3 : 0;
}
