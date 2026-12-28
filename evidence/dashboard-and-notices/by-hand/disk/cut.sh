A=11111111-1111-4111-8111-111111111111; B=22222222-2222-4222-8222-222222222222
start $A; sleep 7; in_pc systemctl list-timers --no-pager | head -3; echo "journal lines of the watch before: $(in_pc journalctl -b --no-pager | grep -c 'disk-watch\|look every\|disk stopped')"; in_pc journalctl -b --no-pager | grep 'disk-watch\|look every\|disk stopped' | head -5
in_pc systemctl show -p ExecMainStartTimestamp -p ExecMainStatus -p Result tgos-disk-watch.service
break_var; sleep 5; in_pc journalctl -b --no-pager -o cat -u tgos-disk-watch.service | tail -5; in_pc ls -lA --time-style=+%T /boot/tgos
power_cut; repair_var; echo "after the cut:"; reports
start $B; said | tail -8; off; reports; for f in "${OUT:-$W/o}"/*.txt; do head -5 $f; done
