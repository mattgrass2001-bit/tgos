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

fill() {	# KWin 12 MiB in three pictures, a program in the background 8 MiB, then a game that asks for 60 MiB in pieces of 1 MiB: 16 MiB more than there are
	cmd drop
	low /session.slice "$1"
	in_group session.slice/kwin new kwin 3 4096
	in_group app.slice/chat new chat 2 4096
	in_group app.slice/game new game 60 1024
}

say "== 1. where are KWin's pictures after a game has filled the card?"
fill 0;     cmd show "session.slice has no share (today)"
fill $FULL; cmd show "session.slice has the whole card"
low /app.slice/game 0
fill 0;     cmd show "no share, and only app.slice is favoured, not the game itself"
low /app.slice 0; low "" 0
fill 0;     cmd show "the boost is off: no dmem.low anywhere"
low "" $FULL; low /app.slice $FULL; low /app.slice/game $FULL

say "== 2. KWin's picture is off the card, the card is full: can it be pinned?"
out() {		# the game comes first, so that KWin's pictures start in the PC's memory on every kernel
	cmd drop; low /session.slice 0
	in_group app.slice/game new game 64 1024
	in_group session.slice/kwin new kwin 3 4096
}
out; cmd show "before the pin"; say "the game does nothing at this moment"; in_group session.slice/kwin pin kwin today 0
for mode in today poll ticket fresh again; do
	for round in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
		out
		in_group app.slice/game busy 30 0 3000		# one submission after the other, each holds the game's lock for 30 ms
		in_group session.slice/kwin pin kwin $mode 500
	done
	[ $mode = today ] && set -- 1 || set -- 0		# the pin without a busy game above counts under "today" too
	say "$mode: $(($(dmesg | grep -c "pin $mode: 0*0 after") - $1)) of 20 pinned with a busy game, $(dmesg | grep -c "pin $mode: -ENOMEM") refused"
done
cmd show "after the last pin"
cmd drop
say "== end; warnings of the kernel's lock checks: $(dmesg | grep -c 'WARNING\|DEBUG_LOCKS')"
poweroff -f
