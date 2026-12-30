#!/bin/bash
# inside.sh NAME CMD...: runs CMD with the overlay NAME over the unpacked base as its root, without a network and with /ctx and /compiled read-only
set -eu
K=${K:?the folder with base, fix, ctx and compiled}; n=$1; shift
mkdir -p $K/$n/up $K/$n/wk $K/$n/root $K/compiled
exec unshare -m -p -n -i -u -f --propagation private bash -c '
K=$1; n=$2; shift 2; R=$K/$n/root
mount -t overlay overlay -o "lowerdir=$K/fix:$K/base,upperdir=$K/$n/up,workdir=$K/$n/wk" "$R"
mkdir -p "$R/ctx" "$R/compiled" "$R/out"
mkdir -p "$R/var/cache"; mount -t proc proc "$R/proc"; mount --bind "$R/proc/sys" "$R/proc/sys"; mount -o remount,bind,ro "$R/proc/sys"
mount -t tmpfs tmpfs "$R/dev"; mkdir "$R/dev/shm" "$R/dev/pts"; ln -s /proc/self/fd "$R/dev/fd"
for d in null:1:3 zero:1:5 full:1:7 random:1:8 urandom:1:9 tty:5:0; do IFS=: read -r a b c <<<"$d"; mknod -m 666 "$R/dev/$a" c "$b" "$c"; done
for t in run tmp var/tmp var/cache; do mount -t tmpfs tmpfs "$R/$t"; done; chmod 1777 "$R/tmp" "$R/var/tmp"
mount --bind "$K/ctx" "$R/ctx"; mount -o remount,bind,ro "$R/ctx"; mount --bind "$K/compiled" "$R/compiled"
exec env -i PATH=/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin HOME=/root LC_ALL=C.UTF-8 SOURCE_DATE_EPOCH=1798505275 $ENVS chroot "$R" "$@"' bash "$K" "$n" "$@"
