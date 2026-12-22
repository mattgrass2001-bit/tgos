/* dropcap: drop CAP_SYS_RAWIO (17) from bounding/effective/permitted, stay uid 0, then write argv[2] to argv[1]. */
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <linux/capability.h>
int main(int argc, char **argv) {
	struct __user_cap_header_struct h = { _LINUX_CAPABILITY_VERSION_3, 0 };
	struct __user_cap_data_struct d[2];
	if (argc < 3) return 2;
	prctl(PR_CAPBSET_DROP, CAP_SYS_RAWIO, 0, 0, 0);
	syscall(SYS_capget, &h, d);
	d[0].effective &= ~(1u << CAP_SYS_RAWIO);
	d[0].permitted &= ~(1u << CAP_SYS_RAWIO);
	d[0].inheritable &= ~(1u << CAP_SYS_RAWIO);
	if (syscall(SYS_capset, &h, d)) { perror("capset"); return 2; }
	int fd = open(argv[1], O_WRONLY);
	if (fd < 0) { printf("open: %s\n", strerror(errno)); return 1; }
	ssize_t n = write(fd, argv[2], strlen(argv[2]));
	if (n < 0) printf("write %s without CAP_SYS_RAWIO: errno %d (%s)\n", argv[2], errno, strerror(errno));
	else printf("write %s without CAP_SYS_RAWIO: ok\n", argv[2]);
	return 0;
}
