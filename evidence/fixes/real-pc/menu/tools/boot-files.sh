#!/usr/bin/env bash
# boot-files.sh [IMAGE]: the image's own boot files for small-disk.py (shim, MokManager, GRUB, bootupd's GRUB configuration, the kernel and its certificate), and an
# initramfs with one program that says on the console that the kernel runs. Run as root in the lab container; $M/bootfiles must not exist yet.
set -euo pipefail
B=${M:-/srv/tgos-lab/work/menu}/bootfiles; mkdir "$B"; mkdir -p "$B"/{modules,initrd.d/{dev,proc,lib64}}
id=$(podman create "${1:-localhost/tgos:0.1.7}" true); m=$(podman mount "$id")
cp -a "$m/usr/lib/efi" "$m/usr/lib/bootupd/grub2-static" "$m/etc/pki/akmods/certs/akmods-ublue.der" "$B/"
k=$(ls "$m/usr/lib/modules"); mkdir "$B/modules/$k"; cp "$m/usr/lib/modules/$k/vmlinuz" "$B/modules/$k/"
podman umount "$id" >/dev/null; podman container rm "$id" >/dev/null
cat >"$B/init.c" <<'C'
#include <stdio.h>
#include <unistd.h>
#include <sys/mount.h>
int main(void) {
  char line[4096] = "";
  mount("proc", "/proc", "proc", 0, 0);
  FILE *f = fopen("/proc/cmdline", "r");
  if (f) fgets(line, sizeof line, f);
  for (;;) { printf("\nMINI: THE TGOS KERNEL RUNS\nMINI: %s\n", line); fflush(stdout); sleep(5); }
}
C
gcc -Os -w -o "$B/initrd.d/init" "$B/init.c"; cp -L /lib64/ld-linux-x86-64.so.2 /lib64/libc.so.6 "$B/initrd.d/lib64/"
(cd "$B/initrd.d" && find . | cpio -o -H newc --quiet | gzip >../initrd.img)
(cd "$B" && sha256sum efi/shim/*/EFI/fedora/{shimx64,mmx64}.efi efi/grub2/*/EFI/fedora/grubx64.efi modules/*/vmlinuz akmods-ublue.der)
