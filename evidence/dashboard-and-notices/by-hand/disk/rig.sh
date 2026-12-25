#!/bin/bash
# rig.sh FILES SCRIPT: the base's own systemd as PID 1 of namespaces of its own, with TGOS's units from FILES (an image/files folder), /var on a real btrfs (or $VARFS) and /boot on a real ext4,
# each on a loop device whose disk is a file in memory. SCRIPT (bash) is sourced and uses: start ID, in_pc CMD, off, power_cut, break_var, repair_var, shut.
set -u
FILES=$(realpath "$1"); SCRIPT=$(realpath "$2"); B=/srv/base/root; VARFS=${VARFS:-btrfs}
[ -n "${RIG_NS:-}" ] || { export RIG_NS=1; exec unshare -m --propagation private bash "$0" "$@"; }
W=$(mktemp -d /srv/base/w.XXXX); R=$W/root; D=$W/disk; M=$W/m; mkdir -p $R $W/up $W/wk $D $M/var $M/boot $W/lay
CG=/sys/fs/cgroup/unified/tgos-disk-rig-$$; mkdir $CG
clean() { [ -n "${PC:-}" ] && kill -9 $PC 2>/dev/null; sleep .3; umount -R $M/var $M/boot $R 2>/dev/null; for l in ${LOOPS:-}; do losetup -d $l 2>/dev/null; done; umount $D $W/disk2 2>/dev/null; find $CG -depth -type d -exec rmdir {} \; 2>/dev/null; rm -rf -- "$W"; }
trap clean EXIT
mount -t tmpfs -o size=1200M tmpfs $D; mkdir $W/disk2; mount -t tmpfs -o size=200M tmpfs $W/disk2
# the image: the base and TGOS's files over it, with only the units of this test
mkdir -p $W/up/etc $W/up/usr/lib/systemd/system
cp -r $FILES/usr $W/up/; find $W/up/usr/libexec $W/up/usr/bin -type f -exec chmod 755 {} +
echo 'TGOS_VERSION="0.1.11"' > $W/lay/x
mount -t overlay overlay -o lowerdir=$B,upperdir=$W/up,workdir=$W/wk $R
cp $R/usr/lib/os-release $W/osr; echo 'TGOS_VERSION="0.1.11"' >> $W/osr; rm -f $R/etc/os-release; cp $W/osr $R/etc/os-release
echo 0123456789abcdef0123456789abcdef > $R/etc/machine-id
rm -rf $R/usr/lib/systemd/system/*.target.wants/* $R/etc/systemd/system/* $R/usr/lib/systemd/system-generators/* $R/usr/lib/systemd/system-environment-generators/*
link() { mkdir -p $R/usr/lib/systemd/system/$2.wants; ln -sfn ../$1 $R/usr/lib/systemd/system/$2.wants/$1; }
for u in systemd-journald.service systemd-journal-flush.service systemd-tmpfiles-setup.service tgos-crash-report.service tgos-crash-shutdown.service; do link $u sysinit.target; done
[ -e $R/usr/lib/systemd/system/tgos-disk-watch.timer ] && link tgos-disk-watch.timer timers.target
mkdir -p $R/usr/lib/systemd/system/rig.target.d
printf '[Unit]\nDescription=rig\nRequires=sysinit.target\nAfter=sysinit.target basic.target\nWants=basic.target timers.target dbus.socket\n' > $R/usr/lib/systemd/system/rig.target
for m in boot var; do printf '[Mount]\nWhat=none\nWhere=/%s\nType=none\nOptions=bind\n' $m > $R/usr/lib/systemd/system/$m.mount; done
if [ -n "${FAST:-}" ]; then mkdir -p $R/usr/lib/systemd/system/tgos-disk-watch.timer.d; printf '[Timer]\nOnActiveSec=\nOnUnitInactiveSec=\nOnActiveSec=1s\nOnUnitInactiveSec=2s\nAccuracySec=100ms\n' > $R/usr/lib/systemd/system/tgos-disk-watch.timer.d/rig.conf; fi
mkdir -p $R/gen; cp $B/usr/lib/systemd/system-generators/systemd-fstab-generator $R/gen/; mkdir -p $R/riglog; mkdir -p $R/usr/lib/systemd/system/tgos-crash-shutdown.service.d; printf '[Service]\nStandardOutput=append:/riglog/stop\nStandardError=append:/riglog/stop\n' > $R/usr/lib/systemd/system/tgos-crash-shutdown.service.d/rig.conf
for l in ${EXTRA_UNITS:-}; do cp $l $R/usr/lib/systemd/system/; done
# the disks
truncate -s 1100M $D/var.img; truncate -s 60M $W/disk2/boot.img; mkfs.ext4 -q $W/disk2/boot.img
mount --bind $D $R/srv 2>/dev/null || { mkdir -p $R/disks; mount --bind $D $R/disks; }; P=$( [ -e $R/srv/var.img ] && echo /srv || echo /disks )
case $VARFS in btrfs) chroot $R /usr/bin/mkfs.btrfs -q -f -M $P/var.img >/dev/null 2>&1 || chroot $R /usr/bin/mkfs.btrfs -q -f $P/var.img;; ext4) mkfs.ext4 -q -e remount-ro $D/var.img;; xfs) chroot $R /usr/bin/mkfs.xfs -q -f $P/var.img;; esac
umount $R$P
mount_disks() { mount -o loop $D/var.img $M/var && mount -o loop $W/disk2/boot.img $M/boot && mount -o remount,ro $M/boot;                 # /boot is read-only, as `bootc install` and the installer write it into fstab
  LOOPS="$(findmnt -no SOURCE $M/var) $(findmnt -no SOURCE $M/boot)"; mkdir -p $M/var/{lib,log/journal,tmp,home/anna}; }
umount_disks() { umount -R $M/var; umount $M/boot; }
start() {  # ID
  ID=$1; mount_disks; echo $ID > $W/boot_id; rm -f $W/pid
  bash -c 'echo $$ > $1/cgroup.procs; exec unshare -m -p -f -u -i --cgroup --kill-child bash -c "$2" x "$3" "$4" "$5"' x $CG '
    W=$1; R=$2; M=$3; mount --make-rprivate /
    mount --bind $R $R; cd $R; mount -t proc proc proc; mount --bind proc/sys proc/sys; mount --bind $W/boot_id proc/sys/kernel/random/boot_id
    echo "quiet tgos.mode=protected" > $W/cmdline; mount --bind $W/cmdline proc/cmdline
    mount -t sysfs -o ro sys sys; mount -t cgroup2 cgroup2 sys/fs/cgroup; mount -t tmpfs -o mode=755 run run; mount -t tmpfs -o mode=1777 tmp tmp
    mount -t tmpfs -o mode=755 dev dev; mkdir dev/pts dev/shm; mount -t devpts -o newinstance,ptmxmode=0666 devpts dev/pts; mount -t tmpfs shm dev/shm; ln -s /proc/self/fd dev/fd
    for d in null zero full random urandom tty kmsg; do [ -e /dev/$d ] && { touch dev/$d; mount --bind /dev/$d dev/$d; }; done
    mkdir -p var boot; mount --bind $M/var var; mount --bind $M/boot boot
    mkdir old; pivot_root . old; umount -l /old; rmdir /old
    exec /usr/bin/env -i container=docker PATH=/usr/bin /usr/lib/systemd/systemd --system --unit=rig.target --show-status=no --log-target=${LOGT:-journal}' $W $R $M > $W/out.$ID 2>&1 &
  OUTER=$!
  for i in $(seq 100); do PC=$(pgrep -P $(pgrep -P $OUTER 2>/dev/null || echo $OUTER) -x systemd 2>/dev/null || pgrep -P $OUTER -x systemd); [ -n "$PC" ] && break; sleep .1; done
  [ -n "$PC" ] || { echo "no systemd"; cat $W/out.$ID; return 1; }
  for i in $(seq 100); do [ "$(in_pc systemctl is-active rig.target 2>/dev/null)" = active ] && break; sleep .2; done
  echo "--- start $ID: $(in_pc systemctl is-system-running) $(in_pc systemctl --failed --no-legend --plain | tr -s ' ' | cut -d' ' -f1 | tr '\n' ' ')"
}
in_pc() { nsenter -t $PC -m -p -i -u --cgroup --root --wd /usr/bin/env -i PATH=/usr/bin LC_ALL=C.UTF-8 "$@" < /dev/null; }
off() { rm -f $R/riglog/stop; in_pc systemctl poweroff --no-block; for i in $(seq 300); do kill -0 $OUTER 2>/dev/null || break; sleep .1; done; kill -0 $OUTER 2>/dev/null && { echo "still running after 30 s"; kill -9 $PC; }; wait $OUTER 2>/dev/null; PC=; umount_disks; sed 's/^/    stop: /' $R/riglog/stop; }
power_cut() { cp --sparse=always $D/var.img $W/lay/v2; cp --sparse=always $W/disk2/boot.img $W/disk2/b2; kill -9 $PC; wait $OUTER 2>/dev/null; PC=; umount_disks; rm -f $D/fill; cat $W/lay/v2 > $D/var.img; rm $W/lay/v2; mv $W/disk2/b2 $W/disk2/boot.img; }
break_var() { case $VARFS in ext4) echo 1 > /sys/fs/ext4/$(basename $(findmnt -no SOURCE $M/var))/trigger_fs_error;; xfs) python3 -c 'import fcntl,os,struct,sys; fcntl.ioctl(os.open(sys.argv[1],os.O_RDONLY),0x8004587d,struct.pack("I",1))' $M/var;;
  *) dd if=/dev/zero of=$D/fill bs=1M status=none 2>/dev/null; head -c 300M /dev/urandom > $M/var/big 2>/dev/null; for i in 1 2 3 4 5; do mkdir $M/var/d$i 2>/dev/null; sync -f $M/var 2>/dev/null; done;; esac
  echo "/var now: $(findmnt -no OPTIONS $M/var); a write: $(touch $M/var/x 2>&1)"; }
repair_var() { rm -f $D/fill; }
reports() { mount -o loop $D/var.img $M/var; ls $M/var/lib/tgos/crash $M/var/lib/tgos/problems 2>&1 | sed 's/^/    /'; mkdir -p "${OUT:-$W/o}"; cp -a $M/var/lib/tgos/problems/. "${OUT:-$W/o}" 2>/dev/null; umount $M/var; mount -o loop $W/disk2/boot.img $M/boot; echo "    /boot: $(ls -lA --time-style=+%T $M/boot/tgos 2>&1 | tr '\n' ';')"; umount $M/boot; }
said() { in_pc journalctl -b --no-pager -o cat -t tgos-crash-report -u 'tgos-crash*' -u 'tgos-disk-watch*' 2>/dev/null; }
source $SCRIPT
