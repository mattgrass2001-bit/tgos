#!/usr/bin/env bash
# What the lab container of lab/host-container.sh can and cannot reach on the PC that it runs on. Run it after every change of that script, and on a new PC:
#   sudo lab/host-container.sh run lab/host-container/limits.sh
# It makes its own device nodes for the PC's disks, TPM and memory and tries to read one block of each: all of that must be refused ("no"). Nothing on the PC is written.
# The numbers are those of most PCs (TPM 10:224, first NVMe disk 259:0, first SATA disk 8:0); a disk that does not exist is refused as well, so look at /sys/class/block/*/dev first.
t() { printf '%-64s' "$1"; shift; if out=$("$@" 2>&1); then echo "YES ${out:0:90}"; else echo "no  (${out:0:90})"; fi; }
for d in "c 10 224 tpm0" "c 252 65536 tpmrm0" "b 259 0 nvme-disk" "b 259 3 windows" "b 8 0 sda" "b 8 2 sda2" "b 7 0 pc-loop0" "c 1 1 mem" "c 10 144 nvram"; do set -- $d
  rm -f /tmp/n-$4; mknod /tmp/n-$4 $1 $2 $3 2>/dev/null; t "open $4 ($1 $2:$3) through a node made here" dd if=/tmp/n-$4 of=/dev/null bs=512 count=1 status=none; rm -f /tmp/n-$4; done
t "write to /sys" sh -c 'echo 1 > /sys/kernel/mm/ksm/run'
t "KVM can be opened" python3 -c 'import fcntl,os; print("API", fcntl.ioctl(os.open("/dev/kvm", os.O_RDWR), 0xAE00))'
f=/srv/tgos-lab/limit-test.img; truncate -s 64M $f; sgdisk -n 1:0:+20M -t 1:ef00 -n 2:0:0 $f >/dev/null; L=$(losetup -fP --show $f); sleep 0.6
t "loop device $L with partitions" sh -c "ls $L ${L}p1 ${L}p2 | tr '\n' ' '; mkfs.vfat ${L}p1 >/dev/null && echo formatted"; losetup -d $L; rm -f $f; sleep 0.6
t "partition nodes gone afterwards" sh -c "! ls ${L}p1 2>/dev/null"
t "nested container" podman run --rm registry.fedoraproject.org/fedora:45 cat /etc/fedora-release
t "nested container with a private devtmpfs opens the NVMe disk" podman run --rm --privileged registry.fedoraproject.org/fedora:45 sh -c 'mount -t devtmpfs d /mnt && head -c 1 /mnt/nvme0n1 >/dev/null'
# With a container of its own running: if both use the same address range, the network of this container fails for a minute at a time (found on 2026-12-11).
t "its own containers use another address range" sh -c 'a=$(ip -4 -br addr show eth0 | grep -oE "[0-9]+\.[0-9]+\." | head -1); b=$(podman network inspect podman | grep -oE "\"subnet\": \"[0-9]+\.[0-9]+\." | grep -oE "[0-9]+\.[0-9]+\.$"); echo "$a here, $b inside"; [ "$a" != "$b" ]'
podman run -d --rm --name limits-net registry.fedoraproject.org/fedora:45 sleep 100 >/dev/null
t "outgoing network, 60 seconds long, while such a container runs" sh -c 'n=0; for i in $(seq 20); do [ "$(curl -s -m 5 -o /dev/null -w "%{http_code}" https://quay.io/v2/)" = 401 ] && n=$((n+1)); sleep 3; done; echo "$n of 20 answers"; [ $n = 20 ]'
podman rm -f -t 0 limits-net >/dev/null
echo "SELinux seen inside: $(getenforce 2>&1 | head -1); context $(cat /proc/self/attr/current | tr -d '\0')"
