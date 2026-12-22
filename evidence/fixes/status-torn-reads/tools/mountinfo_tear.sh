#!/bin/bash
# E-370 evidence: read /proc/self/mountinfo line by line (as tgos-measure-deployment did) and in one go, while another
# process remounts a tmpfs listed before a fixed "sentinel" mount with options of another length, and mounts and
# unmounts others after it; count reads whose lines tear,
# repeat or miss the sentinel. Root only; runs in a mount namespace of its own (unshare -m), so the host's table is untouched.
set -u
work=$(mktemp -d)
mkdir -p "$work/sentinel" "$work"/m{1..8} "$work/early"
mount -t tmpfs -o size=1m early "$work/early"          # listed before the sentinel; its line changes length below
mount -t tmpfs sentinel "$work/sentinel"
( while :; do mount -o remount,size=123456789k "$work/early"; mount -o remount,size=1m "$work/early"
              for i in 1 2 3 4 5 6 7 8; do mount -t tmpfs churn "$work/m$i"; done
              for i in 1 2 3 4 5 6 7 8; do umount "$work/m$i"; done; done ) &
churn=$!
check() {   # stdin: a mount table; prints "torn", "repeated", "missed" or "ok"
    local id rest seen=" " sentinel=0 n
    while read -r id _ _ _ mnt rest; do
        case "$id" in ""|*[!0-9]*) echo torn; return ;; esac
        case " $rest " in *" - "*) ;; *) echo torn; return ;; esac
        case "$seen" in *" $id "*) echo repeated; return ;; esac
        seen="$seen$id "
        [ "$mnt" = "$work/sentinel" ] && sentinel=1
    done
    [ "$sentinel" = 1 ] && echo ok || echo missed
}
declare -A line_by_line one_go
end=$((SECONDS + ${1:-20}))
while (( SECONDS < end )); do
    r=$(check < /proc/self/mountinfo); line_by_line[$r]=$(( ${line_by_line[$r]:-0} + 1 ))
    t=$(< /proc/self/mountinfo); r=$(check <<< "$t"); one_go[$r]=$(( ${one_go[$r]:-0} + 1 ))
done
kill "$churn"; wait "$churn" 2>/dev/null
for i in 1 2 3 4 5 6 7 8; do umount "$work/m$i" 2>/dev/null; done
umount "$work/sentinel" "$work/early"; rm -rf "$work"
for k in "${!line_by_line[@]}"; do echo "line by line: $k ${line_by_line[$k]}"; done | sort
for k in "${!one_go[@]}"; do echo "in one go:    $k ${one_go[$k]}"; done | sort
