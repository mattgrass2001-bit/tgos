#!/bin/busybox sh
# PID 1 of the user-mode kernel: builds the desktop's control groups as they are on the development PC, and runs the cases (E-443).
/bin/busybox --install -s /bin
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t cgroup2 cg /sys/fs/cgroup; mount -t debugfs dbg /sys/kernel/debug
echo 8 > /proc/sys/kernel/printk
C=/sys/fs/cgroup
FULL=67108864
say() { echo "init: $*" > /dev/kmsg; }
cmd() { echo "$*" > /sys/kernel/debug/ki82 || say "refused: $*"; }
in_group() { g=$1; shift; sh -c 'echo $$ > "$1/cgroup.procs"; shift; echo "$*" > /sys/kernel/debug/ki82' x "$C/user/$g" "$@" || say "refused in $g: $*"; }
low() { echo "test/vram $2" > "$C/user$1/dmem.low" || say "dmem.low of $1 not set"; }

for d in . user user/session.slice user/app.slice; do
	mkdir -p "$C/$d"; echo +dmem > "$C/$d/cgroup.subtree_control" || say "no dmem below $d"
done
mkdir -p $C/user/session.slice/kwin $C/user/app.slice/chat $C/user/app.slice/game
low "" $FULL; low /app.slice $FULL; low /app.slice/game $FULL
say "kernel $(uname -r); $(cat $C/dmem.capacity)"


for share in 0 $FULL; do
 say "== small card: the desktop holds all of it, then a game; session.slice low $share"
 cmd drop; low /session.slice $share
 in_group session.slice/kwin new kwin 16 4096
 in_group app.slice/game new game 20 1024
 cmd show "after the game asked for 20 MiB that may lie in both places"
 in_group app.slice/game pin game today 0
 cmd show "after the game asked for one 1 MiB buffer that must lie on the card"
 for i in 1 2 3; do in_group app.slice/game pin game today 0; done
done
say "== file semantics"
cat $C/dmem.capacity > /dev/kmsg
low /session.slice $FULL; say "read back: $(cat $C/user/session.slice/dmem.low)"
low /session.slice max; say "read back: $(cat $C/user/session.slice/dmem.low)"
low /session.slice 9223372036854775807; say "read back: $(cat $C/user/session.slice/dmem.low)"
printf 'test/vram 67108864\n' > $C/user/session.slice/dmem.low; say "with newline: $(cat $C/user/session.slice/dmem.low)"
printf 'test/vram 0\n' > $C/user/session.slice/dmem.low; say "zero: $(cat $C/user/session.slice/dmem.low)"
rmdir $C/user/session.slice/kwin; rmdir $C/user/session.slice && mkdir $C/user/session.slice; say "made again: $(cat $C/user/session.slice/dmem.low)"
echo 0 > $C/user/session.slice/dmem.low || say "bare 0 refused"
echo "test/other 5" > $C/user/session.slice/dmem.low || say "unknown card refused"
poweroff -f
