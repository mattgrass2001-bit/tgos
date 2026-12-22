#!/bin/busybox sh
# PID 1 of the user-mode kernel, the reviewer's own cases for ttm_ki82v.c (KI-82). Level: UNIT. The control groups are those of init.sh and init-cs.sh.
/bin/busybox --install -s /bin
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t cgroup2 cg /sys/fs/cgroup; mount -t debugfs dbg /sys/kernel/debug
echo 8 > /proc/sys/kernel/printk
C=/sys/fs/cgroup
FULL=67108864
F=/sys/kernel/debug/ki82v
say() { echo "init: $*" > /dev/kmsg; }
cmd() { echo "$*" > $F || say "refused: $*"; }
in_group() { g=$1; shift; sh -c 'echo $$ > "$1/cgroup.procs"; shift; echo "$*" > /sys/kernel/debug/ki82v' x "$C/user/$g" "$@" || say "refused in $g: $*"; }
low() { echo "testv/vram $2" > "$C/user$1/dmem.low" || say "dmem.low of $1 not set"; }
K=session.slice/kwin; X=session.slice/xwl; G=app.slice/game

for d in . user user/session.slice user/app.slice; do
	mkdir -p "$C/$d"; echo +dmem > "$C/$d/cgroup.subtree_control" || say "no dmem below $d"
done
mkdir -p $C/user/session.slice/kwin $C/user/session.slice/xwl $C/user/app.slice/app $C/user/app.slice/game
low "" $FULL; low /app.slice $FULL; low /app.slice/game $FULL		# as on the PC: the game has the focus, session.slice has nothing
say "kernel $(uname -r); $(grep testv $C/dmem.capacity)"

mark() { FROM=$(dmesg | wc -l); }
tally() {	# LABEL OWNER: what OWNER's single submissions since the mark ended with, and what the refusals had in common
	line=$(dmesg | tail -n +$((FROM + 1)) | awk -v label="$1" -v who="$2" '
		$0 ~ "ki82v: " who " submitted" { n++; for (i = 1; i <= NF; i++) if (split($i, p, "=") == 2) v[p[1]] = p[2]
			ok += v["ok"]; ref += v["refused"]; oth += v["other"]; warn += v["lock_check_warnings"]; restarts += v["lock_restarts"]; if (v["most_tries"] > most) most = v["most_tries"] }
		$0 ~ "ki82v: " who " (refused|done):" { for (i = 1; i <= NF; i++) if (split($i, p, "=") == 2) w[p[1]] = p[2]
			what = ($0 ~ " refused:") ? "refused" : "done"
			sub(/.*holding=/, ""); sub(/after=.*/, ""); gsub(/ +$/, "")
			if (what == "refused") key = "refused: result=" w["result"] " stage=" w["stage"] " buffer=" w["buffer"] " where=" w["where"] " backoff=" w["backoff"] " holding=" $0 " pcfree=" w["pcfree"]
			else key = "done: holding=" $0
			kinds[key]++ }
		/DEBUG_LOCKS_WARN_ON/ { sub(/.*DEBUG_LOCKS_WARN_ON/, "DEBUG_LOCKS_WARN_ON"); dw[$0]++ }
		END { printf "tally: %-46s | commands %2d | ok %2d | refused (-ENOMEM) %2d | other errors %d | most tries of one %d | lock restarts %d | lock-check warnings %d |", label, n, ok, ref, oth, most, restarts, warn
			for (k in kinds) printf " [%dx %s]", kinds[k], k
			for (k in dw) printf " {%dx %s}", dw[k], k
			printf "\n" }')
	echo "$line" > /dev/kmsg
}

# ---- 1. The candidate from start to end, nothing placed by hand
desktop_then_game() {	# $1: dmem.low of session.slice. KWin has radeonsi's ring (card only, DISCARDABLE) and one ordinary buffer; then a game with the focus fills the card
	cmd drop; low /session.slice $1
	[ "$NO_RING" ] || in_group $K bo kwin ring 1024 v d
	in_group $K bo kwin tex 1024 v -
	in_group $G fill game 64 1024 vg l
}
say "== 1. KWin: a ring as radeonsi makes it (card only, DISCARDABLE) and an ordinary buffer. Then a game with the focus asks for 64 MiB, the whole card"
desktop_then_game 0;     cmd state "session.slice 0 (today), after the game has filled the card"
mark; in_group $K submit kwin 0 1 0 go; tally "1a. today, game idle" kwin
cmd state "after KWin's submission with the game idle"
try() {		# LABEL TRIES LOW HOLD COUNT GAP: per try a fresh start, the game submits COUNT times (HOLD ms each, GAP ms between), KWin submits once at a different moment each time
	mark; i=0; held=0; idle=0
	while [ $i -lt $2 ]; do
		desktop_then_game $3
		in_group $G submit game $4 $5 $6 go &
		usleep $((40000 + (i * 7919) % 50000))
		in_group $K submit kwin 0 1 0 go
		wait
		i=$((i + 1))
	done
	tally "$1" kwin
	set -- $(dmesg | tail -n +$((FROM + 1)) | awk '/ki82v: game submitted/ { for (i = 1; i <= NF; i++) if (split($i, p, "=") == 2) v[p[1]] = p[2]; h += v["held"]; n += v["not_held"]; r += v["refused"] } END { print h + 0, n + 0, r + 0 }')
	say "   the game held its lock $1 ms and did not hold it $2 ms of these runs ($((100 * $1 / ($1 + $2 + 1))) %); refused submissions of the game: $3"
}
try "1b. today, game busy (30 ms, no gap)" 20 0 30 12 0
cmd state "after the last try of 1b"
cmd budget 0
try "1c. as 1b, no budget for moves (both at once)" 20 0 30 12 0
cmd budget 1
NO_RING=1
try "1d. as 1b, KWin has only the ordinary buffer" 20 0 30 12 0
cmd state "after the last try of 1d"
NO_RING=
desktop_then_game $FULL; cmd state "session.slice the whole card (D-206), after the game has filled the card"
try "1e. session.slice protected, game busy" 20 $FULL 30 12 0

say "== 2. the same as 1b with other hold times and with gaps: 40 tries each"
try "2a. hold 100 ms, no gap" 40 0 100 4 0
try "2b. hold 10 ms, gap 10 ms" 40 0 10 12 10
try "2c. hold 10 ms, gap 30 ms" 40 0 10 8 30
try "2d. hold 30 ms, gap 10 ms" 40 0 30 8 10

say "== 3. no game at all: two programs of the desktop. KWin's buffers fill the card, Xwayland's ring was pushed out by the last of them"
two() {
	cmd drop; low /session.slice 0
	in_group $X bo xwl ring 1024 v d
	in_group $K fill kwin 64 1024 v -
}
two; cmd state "before"
mark; in_group $X submit xwl 0 1 0 go; tally "3a. KWin idle" xwl
mark; i=0
while [ $i -lt 20 ]; do
	two
	in_group $K submit kwin 100 2 0 go &
	usleep $((40000 + (i * 7919) % 50000))
	in_group $X submit xwl 0 1 0 go
	wait
	i=$((i + 1))
done
tally "3b. KWin submits (holds 100 ms), Xwayland then" xwl

say "== 4. a game with the focus (protected) whose ring is as RADV makes it (card and PC's memory, DISCARDABLE, listed). KWin's new ring pushed it out. KWin then submits and holds its locks 100 ms"
radv() {
	cmd drop; low /session.slice 0
	in_group $G bo game gring 1024 vg d
	in_group $G fill game 63 1024 vg l
	in_group $K bo kwin ring 1024 v d
}
radv; cmd state "before"
mark; in_group $G submit game 0 1 0 go; tally "4a. KWin idle" game
mark; i=0
while [ $i -lt 20 ]; do
	radv
	in_group $K submit kwin 100 1 0 go &
	usleep $((20000 + (i * 7919) % 30000))
	in_group $G submit game 0 1 0 go
	wait
	i=$((i + 1))
done
tally "4b. KWin holds its locks, the game submits once" game
mark; i=0
while [ $i -lt 20 ]; do
	radv
	in_group $K submit kwin 100 1 0 go &
	usleep $((20000 + (i * 7919) % 30000))
	in_group $G submit game 0 1 0 radv
	wait
	i=$((i + 1))
done
tally "4c. as 4b, tried again as RADV does (every tick)" game
cmd state "after the last try of 4c"
cmd drop
say "== end; lines with WARNING: $(dmesg | grep -c 'WARNING')"
poweroff -f
