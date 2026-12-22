#!/bin/bash
# xmatrix.sh: every mode list of the unpatched and the patched Xwayland (master), for monitors from 60 Hz to 1000 Hz.
one() { for v in old new; do XWAYLAND=/w/xs-$v/b/hw/xwayland/Xwayland /w/t/xw.sh $1 $2 $3 /w/t/modes >"$4-$v" 2>&1; done; }
t=$(mktemp -d); n=0
while read -r w h r; do one $w $h $r $t/$w-$h-$r & n=$((n+1)); [ $((n%4)) = 0 ] && wait; done <<'M'
1366 768 60000
1920 1080 60000
3840 2160 240000
2560 1440 540000
5120 2160 240084
3840 2160 360000
3840 2160 480000
5120 1440 360000
7680 2160 240000
7680 4320 120000
7680 4320 240000
2560 1440 1000000
M
wait; for f in $(ls $t/*-old | sort -V); do b=${f%-old}; echo "== ${b##*/} (mHz)"; echo "  old $(head -1 $f)"; echo "  new $(head -1 $b-new)"; if [ "$(tail -n +2 $f)" = "$(tail -n +2 $b-new)" ]; then echo "  the other $(tail -n +2 $f | wc -l) modes: the same"; else diff <(tail -n +2 $f) <(tail -n +2 $b-new); fi; done
