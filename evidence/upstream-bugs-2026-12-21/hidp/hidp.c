/* A Bluetooth HID gamepad over btvirt's two linked virtual controllers, handed to the kernel's HIDP.
 * hci0 is the "PC", hci1 the "controller". The descriptor declares 15 bytes for report 1, 16 with the report id. The
 * pad sends 20 reports each of 16, 15 and 14 bytes (with the id). The pads in kernel bug 221449 do the same with a
 * report that is one byte longer: they declare 16 bytes without the id and send 15. */
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>
#define BTPROTO_L2CAP 0
#define BTPROTO_HCI 1
#define BTPROTO_HIDP 6
#define HCIDEVUP _IOW('H', 201, int)
#define HCIGETDEVINFO _IOR('H', 211, int)
#define HCISETSCAN _IOW('H', 221, int)
typedef struct { uint8_t b[6]; } __attribute__((packed)) bdaddr;
struct sockaddr_l2 { sa_family_t fam; uint16_t psm; bdaddr a; uint16_t cid; uint8_t type; };
struct hidp_connadd_req { int ctrl_sock, intr_sock; uint16_t parser, rd_size; uint8_t *rd_data; uint8_t country, subclass; uint16_t vendor, product, version; uint32_t flags, idle_to; char name[128]; };
#define HIDPCONNADD _IOW('H', 200, int)
struct devreq { uint16_t id; uint32_t opt; };
static uint8_t rd[] = {
 0x05,0x01, 0x09,0x05, 0xa1,0x01, 0x85,0x01,           /* Game Pad, report 1 */
 0x09,0x30, 0x09,0x31, 0x09,0x32, 0x09,0x35,           /* X Y Z Rz, 16 bit each: 8 bytes */
 0x15,0x00, 0x27,0xff,0xff,0x00,0x00, 0x75,0x10, 0x95,0x04, 0x81,0x02,
 0x05,0x09, 0x19,0x01, 0x29,0x10, 0x25,0x01, 0x75,0x01, 0x95,0x10, 0x81,0x02, /* 16 buttons: 2 bytes */
 0x06,0x00,0xff, 0x09,0x01, 0x26,0xff,0x00, 0x75,0x08, 0x95,0x05, 0x81,0x02,  /* 5 more bytes */
 0xc0 };
#define DIE(m) do { printf("FAIL %s: %s\n", m, strerror(errno)); exit(1); } while (0)
static int l2(bdaddr *from, bdaddr *to, int psm, int listen_)
{
	int s = socket(AF_BLUETOOTH, SOCK_SEQPACKET, BTPROTO_L2CAP); if (s < 0) DIE("socket");
	struct sockaddr_l2 a = {.fam = AF_BLUETOOTH, .a = *from, .psm = listen_ ? psm : 0};
	if (bind(s, (void *)&a, sizeof a)) DIE("bind");
	if (listen_) { if (listen(s, 1)) DIE("listen"); return s; }
	struct sockaddr_l2 b = {.fam = AF_BLUETOOTH, .a = *to, .psm = psm};
	if (connect(s, (void *)&b, sizeof b)) DIE("connect");
	return s;
}
int main(int argc, char **argv)
{
	int h = socket(AF_BLUETOOTH, SOCK_RAW, BTPROTO_HCI); if (h < 0) DIE("hci socket");
	bdaddr ad[2];
	for (int i = 0; i < 2; i++) {
		if (ioctl(h, HCIDEVUP, i) && errno != EALREADY) DIE("HCIDEVUP");
		uint8_t di[256] = {0}; *(uint16_t *)di = i; if (ioctl(h, HCIGETDEVINFO, di)) DIE("devinfo"); memcpy(&ad[i], di + 10, 6);
		struct devreq r = {i, 2 | 1}; if (ioctl(h, HCISETSCAN, &r)) DIE("scan");
		printf("hci%d %02x:%02x:%02x:%02x:%02x:%02x\n", i, ad[i].b[5], ad[i].b[4], ad[i].b[3], ad[i].b[2], ad[i].b[1], ad[i].b[0]);
	}
	int lc = l2(&ad[0], NULL, 0x11, 1), li = l2(&ad[0], NULL, 0x13, 1);
	int pc = l2(&ad[1], &ad[0], 0x11, 0), hc = accept(lc, NULL, NULL); if (hc < 0) DIE("accept ctrl");
	int pi = l2(&ad[1], &ad[0], 0x13, 0), hi = accept(li, NULL, NULL); if (hi < 0) DIE("accept intr");
	struct hidp_connadd_req q = {.ctrl_sock = hc, .intr_sock = hi, .parser = 0x0111, .rd_size = sizeof rd, .rd_data = rd,
		.vendor = 0x045e, .product = argc > 1 ? strtol(argv[1], 0, 16) : 0x02fd, .version = 0x0903};
	strcpy(q.name, "Xbox Wireless Controller");
	int hs = socket(AF_BLUETOOTH, SOCK_RAW, BTPROTO_HIDP); if (hs < 0) DIE("hidp socket");
	if (ioctl(hs, HIDPCONNADD, &q)) DIE("HIDPCONNADD");
	int ev = -1; char n[64], name[128];
	for (int t = 0; t < 50 && ev < 0; t++) { usleep(100000);
		for (int i = 0; i < 16; i++) { snprintf(n, sizeof n, "/dev/input/event%d", i); int f = open(n, O_RDONLY | O_NONBLOCK); if (f < 0) continue;
			ioctl(f, EVIOCGNAME(sizeof name), name); if (strstr(name, "Xbox")) { ev = f; break; } close(f); } }
	if (ev < 0) DIE("no input device");
	printf("input device: %s\n", name);
	for (int len = 16; len >= 14; len--) {
		int got = 0;
		for (int k = 1; k <= 20; k++) {
			uint8_t m[18] = {0xa1, 0x01}; m[2] = k * 7 + len; m[3] = k; m[10] = k & 1; /* X, button 1 */
			if (write(pi, m, 1 + len) < 0) DIE("write"); usleep(20000);
		}
		struct input_event e; while (read(ev, &e, sizeof e) == sizeof e) if (e.type != EV_SYN) got++;
		printf("RESULT pad sends %d bytes, descriptor says 16: 20 reports, %d input events\n", len, got);
	}
	return 0;
}
