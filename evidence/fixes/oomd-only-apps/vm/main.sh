#!/bin/bash
export PATH=/usr/local/bin:/usr/bin
t() { cut -d' ' -f1 /proc/uptime; }
echo "=== $(t) $(uname -r) $(systemctl --version | head -1)"
insmod /var/lib/lz4hc_compress.ko 2>&1; insmod /var/lib/zram.ko 2>&1 || insmod /usr/lib/modules/$(uname -r)/kernel/drivers/block/zram/zram.ko
echo ${COMP:-zstd} >/sys/block/zram0/comp_algorithm; echo $(( $(awk '/^MemTotal/ {print $2}' /proc/meminfo) / 2 ))K >/sys/block/zram0/disksize; mknod /dev/zram0 b $(tr : ' ' </sys/block/zram0/dev) 2>/dev/null; mkswap /dev/zram0 >/dev/null; swapon -p 100 /dev/zram0; free -m
systemctl start user@1000.service; echo "user@1000: $(systemctl is-active user@1000.service)"
as() { setpriv --reuid=1000 --regid=1000 --init-groups env HOME=/home/tgos USER=tgos XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus PATH=/usr/local/bin:/usr/bin "$@"; }
export -f as t
sleep 20; as systemctl --user --failed --no-pager --plain | head; systemctl --failed --plain --no-pager | head
bash /lab/test.sh; echo "=== $(t) end"; sync; systemctl poweroff -ff
