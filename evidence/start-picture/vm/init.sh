#!/usr/bin/bash
export PATH=/usr/bin:/usr/sbin
mount -t proc proc /proc; mount -t sysfs sysfs /sys; mount -t devtmpfs dev /dev; mkdir -p /dev/pts /run; mount -t devpts devpts /dev/pts; mount -t tmpfs run /run
mkdir -p /run/plymouth
exec 0</dev/ttyS0 1>/dev/ttyS0 2>&1
modprobe virtio-gpu 2>/dev/null; modprobe bochs 2>/dev/null
/usr/lib/systemd/systemd-udevd --daemon
udevadm trigger --action=add; udevadm settle --timeout=60
echo "@@READY"
while IFS= read -r line; do
  eval "$line"; echo "@@DONE $?"
done
