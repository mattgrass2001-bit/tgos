# the disk stops while the last programs end: the note at the beginning of the shutdown was fine
A=11111111-1111-4111-8111-111111111111; B=22222222-2222-4222-8222-222222222222
echo "### during the shutdown"; start $A; in_pc systemd-run -q --unit=saves -p ExecStop="/usr/bin/sleep 5" /usr/bin/sleep 999
in_pc systemctl poweroff --no-block; sleep 2; echo "noted by then: $(ls $M/var/lib/tgos/crash | tr '\n' ' ')"; break_var; off; repair_var; reports
start $B; said | grep -v "^ *$" | tail -4; off; reports
