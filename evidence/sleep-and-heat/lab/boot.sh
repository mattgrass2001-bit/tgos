set -e
B=$LAB/b
mount --make-rprivate /
mount -t overlay overlay -o lowerdir=$BASE,upperdir=$B/up,workdir=$B/work $B/m
cd $B/m
mount -t proc proc proc; mount -t sysfs sysfs sys -o ro
mount -t cgroup2 cgroup2 sys/fs/cgroup
mount -t tmpfs tmpfs run -o mode=755; mount -t tmpfs tmpfs tmp; mount -t tmpfs tmpfs dev -o mode=755
for d in null zero full random urandom tty; do touch dev/$d; mount --bind /dev/$d dev/$d; done
mkdir dev/shm dev/pts; mount -t tmpfs tmpfs dev/shm; ln -s /proc/self/fd dev/fd
mount --bind proc/sys proc/sys; mount -o remount,ro,bind proc/sys
[ -n "$BOOT" ] && { echo $BOOT > dev/boot_id; mount --bind dev/boot_id proc/sys/kernel/random/boot_id; }
rm -f lab/out.txt
chroot . /usr/bin/python3 -I /lab/relay.py >/dev/null 2>&1 &
sleep 0.5
exec env -i container=lab PATH=/usr/bin:/usr/sbin TERM=dumb chroot . /usr/lib/systemd/systemd --system --unit=lab.target --log-target=journal --show-status=no
