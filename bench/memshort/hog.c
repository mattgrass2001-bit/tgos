// A program that takes memory without end, as the script did that starved War Thunder (E-560): it writes MIB_PER_SECOND of new memory until it has LIMIT_MIB or is killed.
//
//   hog MIB_PER_SECOND LIMIT_MIB REREAD
//
// REREAD 1: it also goes through a hundredth of what it has every tenth of a second, as a garbage collector does. At LIMIT_MIB it keeps the memory and goes on reading.
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#define PAGE 4096
static double now(void) { struct timespec t; clock_gettime(CLOCK_BOOTTIME, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static uint64_t noise = 362436069362436069ull;
static void fill(char *page) {
  uint64_t *w = (uint64_t *)page;
  for (int i = 0; i < PAGE / 8; i++) {
    noise ^= noise << 13; noise ^= noise >> 7; noise ^= noise << 17;
    w[i] = i % 4 ? 0 : noise;
  }
}
int main(int argc, char **argv) {
  if (argc < 4) { fprintf(stderr, "usage: hog MIB_PER_SECOND LIMIT_MIB REREAD\n"); return 2; }
  size_t rate = strtoul(argv[1], 0, 10) * (1 << 20) / PAGE, limit = strtoul(argv[2], 0, 10) * (1 << 20) / PAGE, have = 0, seen = 0;
  int reread = atoi(argv[3]); uint64_t sum = 0;
  char *m = mmap(NULL, limit * PAGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
  if (m == MAP_FAILED) { perror("mmap"); return 1; }
  double t0 = now(); int said = 0;
  fprintf(stderr, "hog starts at %.3f\n", t0);
  for (;;) {
    size_t want = (size_t)((now() - t0) * rate);
    if (want > limit) want = limit;
    for (size_t n = 0; have < want && n < rate / 10 + 1; n++) fill(m + have++ * PAGE);
    if (reread && have) for (size_t i = 0; i < have / 100; i++, seen = (seen + 1) % have) sum += m[seen * PAGE];
    if ((int)(have * PAGE >> 28) > said) { said = have * PAGE >> 28; fprintf(stderr, "hog has %zu MiB at %.3f\n", have * PAGE >> 20, now()); }
    if (have == limit && !reread) { pause(); }
    usleep(want > have ? 0 : 10000);
  }
  return (int)sum;
}
