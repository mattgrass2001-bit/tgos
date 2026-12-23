/* A program whose function lies alone on a page. It runs it, and then the kernel's stand-in for an attacker runs the same page with the kernel's rights (layer_probe.c, the case borrow-code). LAB ONLY. */
#include <stdio.h>

__attribute__((aligned(4096), noinline)) int answer(void) { return 4242; }
__attribute__((aligned(4096))) int main(void)
{
	FILE *at, *go;
	printf("borrow: the program answers %d\n", answer()); fflush(stdout);
	at = fopen("/sys/module/layer_probe/parameters/at", "w"); go = fopen("/sys/module/layer_probe/parameters/go", "w");
	return !at || !go || fprintf(at, "%lu", (unsigned long)answer) < 0 || fclose(at) || fputs("1", go) < 0 || fclose(go);
}
