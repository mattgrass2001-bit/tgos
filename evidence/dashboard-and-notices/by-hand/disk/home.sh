# only the home folders' file system stops; then a full /boot; then a home that is made read-only by hand and writable again
A=11111111-1111-4111-8111-111111111111; B=22222222-2222-4222-8222-222222222222; C=33333333-3333-4333-8333-333333333333; X=44444444-4444-4444-8444-444444444444; Y=55555555-5555-4555-8555-555555555555
start $A; in_pc mount -t tmpfs h /var/home; in_pc mount -o remount,ro /var/home; in_pc touch /var/home/x; sleep 5
echo "journal: $(in_pc journalctl -b --no-pager -o cat -u tgos-disk-watch.service | grep -v pids.max)"; echo "/boot for everybody else: $(in_pc findmnt -no OPTIONS /boot)"; off; reports
echo "### a full /boot, on a PC that never needed a note before"; start $B; in_pc bash -c 'mount -o remount,rw /boot; rm -r /boot/tgos; mount -o remount,ro /boot'; sleep 5; echo "the folder: $(in_pc ls -d /boot/tgos), /boot: $(in_pc findmnt -no OPTIONS /boot)"
in_pc bash -c 'mount -o remount,rw /boot; dd if=/dev/zero of=/boot/f bs=64k; dd if=/dev/zero of=/boot/g bs=1k; echo x > /boot/h; df /boot; mount -o remount,ro /boot' 2>&1 | grep -v records; break_var; off; repair_var; reports
echo "### made read-only by hand, and writable again"; start $X; said | tail -4; in_pc mount -t tmpfs h /var/home; in_pc mount -o remount,ro /var/home; sleep 5; in_pc ls /boot/tgos; in_pc mount -o remount,rw /var/home; sleep 5; echo "left: $(in_pc ls /boot/tgos)"
off; reports; start $Y; said | tail -4; off; reports
for f in "${OUT:-$W/o}"/*.txt; do echo "== $(basename "$f")"; head -4 "$f"; done
