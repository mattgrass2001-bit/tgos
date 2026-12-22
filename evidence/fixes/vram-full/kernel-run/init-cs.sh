#!/bin/busybox sh
# PID 1 of the user-mode kernel: can a program's own command submission bring its buffers back while the game is busy? The control groups are those of init.sh.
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
mkdir -p $C/user/session.slice/xwl $C/user/app.slice/app $C/user/app.slice/game
low "" $FULL; low /app.slice $FULL; low /app.slice/game $FULL		# as on the PC: the game has the focus, session.slice has nothing
say "kernel $(uname -r); $(cat $C/dmem.capacity)"

one() {		# GROUP START KIND idle|now|older COUNT: a full card, the program's buffers at START, then one submission
	cmd drop
	in_group app.slice/game new game 64 1024		# the whole card
	in_group $1 prepare xwl $2 $5
	[ "$PINNED" ] && cmd pinall game
	cmd rearm
	[ $4 = idle ] || in_group app.slice/game busy 30 0 3000	# one submission after the other, each holds the game's lock for 30 ms
	if [ $4 = older ]; then in_group $1 cs xwl $3 older; else in_group $1 cs xwl $3 now; fi
}
row() {		# TRIES LABEL GROUP START KIND AGE COUNT
	n=$1; label=$2; shift 2
	from=$(dmesg | wc -l)
	i=0; while [ $i -lt $n ]; do one "$@"; i=$((i + 1)); done
	line=$(dmesg | tail -n +$((from + 1)) | awk -v label="$label" '
		/ki82: cs / {
			n++; for (i = 1; i <= NF; i++) if (split($i, p, "=") == 2) v[p[1]] = p[2]
			if (v["result"] == 0) ok++; else err[v["result"]]++
			ended[v["ended"]]++; game[v["game"]]++; if (v["backoff"] == "game") b++; if (v["room"] == "yes") room++; if (v["room"] == "no") noroom++
			re += v["restarts"]
			us = v["us"]; if (n == 1 || us < lo) lo = us; if (us > hi) hi = us
			if (v["checks"] == "off") off++
		}
		/DEBUG_LOCKS_WARN_ON/ { sub(/.*DEBUG_LOCKS_WARN_ON/, "DEBUG_LOCKS_WARN_ON"); w[$0]++ }
		END {
			printf "table: %-34s | %2d of %2d |", label, ok, n
			for (e in err) printf " %dx error %s", err[e], e
			printf " | ended:"; for (e in ended) printf " %dx %s", ended[e], e
			printf " | %.1f to %.1f ms | game:", lo / 1000, hi / 1000; for (e in game) printf " %dx %s", game[e], e
			printf " | back-off from the game lock %d | room in PC memory after the refusal %d, no room %d | restarts %d | warnings %d", b, room, noroom, re, off
			for (e in w) printf " [%dx %s]", w[e], e
			printf "\n"
		}')
	echo "$line" > /dev/kmsg		# in one write: each write is a line of its own there
}
S=session.slice/xwl

say "== 1. each start and each kind of places, unprotected program; game idle 1 try, busy 20 tries"
for kind in cardonly pref both; do
	for start in card pc temp system none; do
		row 1  "$start, $kind, idle" $S $start $kind idle 1
		row 20 "$start, $kind, busy" $S $start $kind now 1
	done
done
say "== 2. the same with a ticket OLDER than the game's"
for kind in cardonly pref both; do
	for start in pc temp system none; do
		row 20 "$start, $kind, busy, older" $S $start $kind older 1
	done
done
say "== 3. nothing to push out and no lock to run into: the game's buffers are pinned, the game idle and busy"
PINNED=1
for kind in cardonly both; do
	row 1  "system, $kind, pinned, idle" $S system $kind idle 1
	row 20 "system, $kind, pinned, busy" $S system $kind now 1
done
PINNED=
say "== 4. two buffers in one submission"
row 20 "system x2, both, busy" $S system both now 2
row 20 "system x2, both, busy, older" $S system both older 2
say "== 5. the program itself is protected (it has the focus), the game is not"
low /app.slice/game 0; low /app.slice/app $FULL
for start in system none; do
	row 1  "$start, both, protected, idle" app.slice/app $start both idle 1
	row 20 "$start, both, protected, busy" app.slice/app $start both now 1
done
row 20 "pc, both, protected, busy" app.slice/app pc both now 1
for start in system none; do row 20 "$start, both, protected, older" app.slice/app $start both older 1; done
cmd drop
say "== end"
poweroff -f
