#!/bin/bash
# enter.sh CMD...: run in an overlay of the base, own mount and pid namespace
exec unshare -m -p -f --kill-child bash -c '
mount -t overlay overlay -o lowerdir=/srv/base,upperdir=/srv/pd/up,workdir=/srv/pd/work /srv/pd/m || exit 1
cd /srv/pd/m
mount -t proc proc proc; mount -t sysfs sysfs sys -o ro 2>/dev/null || mount --rbind /sys sys; mount --rbind /dev dev; mount -t tmpfs tmpfs run; mount -t tmpfs tmpfs tmp
mkdir -p run/dbus run/user/1000 && chown 1000:1000 run/user/1000 && chmod 700 run/user/1000; chmod 1777 tmp
exec chroot . "$@"' x "$@"
