/* A game's stand-in for Linux and for Windows, LAB ONLY: standin-game HOW SECONDS. It says so, waits, and ends: "normal", "error" (exit code 3), "crash" (it writes where nothing is) or "abort". */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#define sleep(s) Sleep((s) * 1000)
#else
#include <unistd.h>
#endif

int main(int c, char **v) {
  const char *how = c > 1 ? v[1] : "normal";
  printf("stand-in game: %s\n", how);
  fflush(stdout);
  sleep(c > 2 ? atoi(v[2]) : 20);
  if (!strcmp(how, "crash")) *(volatile int *)0 = 1;
  if (!strcmp(how, "abort")) abort();
  puts("stand-in game: bye");
  return !strcmp(how, "error") ? 3 : 0;
}
