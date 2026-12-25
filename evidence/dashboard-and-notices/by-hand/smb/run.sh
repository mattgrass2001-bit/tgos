#!/bin/bash
# Starts inner.sh as root in the unpacked base (tools/unpack-base.py), without a network: sudo bash run.sh inner.sh [BASE]. E-984.
set -eu
base=${2:-/srv/base/root}; work=$(mktemp -d "$(dirname "$base")"/smb.XXXXXX); mkdir $work/{root,up,wk}
trap 'umount $work/root && rm -rf --one-file-system $work' EXIT
mount -t overlay overlay -o lowerdir=$base,upperdir=$work/up,workdir=$work/wk $work/root
echo 'anna:x:1000:1000::/home/anna:/bin/bash' >>$work/root/etc/passwd; echo 'anna:x:1000:' >>$work/root/etc/group
cp "$1" $work/root/inner.sh
unshare --mount --pid --net --ipc --uts --fork --propagation private bash -euc '
root=$1; mount -t proc proc $root/proc; mount -t tmpfs tmpfs $root/dev; mkdir $root/dev/shm $root/dev/pts; ln -s /proc/self/fd $root/dev/fd
for d in null:1:3 zero:1:5 full:1:7 random:1:8 urandom:1:9 tty:5:0; do IFS=: read -r a b c <<<$d; mknod -m 666 $root/dev/$a c $b $c; done
mount -t tmpfs tmpfs $root/run; mount -t tmpfs tmpfs $root/tmp; chmod 1777 $root/tmp
exec chroot $root env -i PATH=/usr/bin:/usr/sbin HOME=/root LC_ALL=C.UTF-8 bash /inner.sh' x $work/root
