# only the home folders' file system stops; then a full /boot; then no /boot/tgos
A=11111111-1111-4111-8111-111111111111; B=22222222-2222-4222-8222-222222222222; C=33333333-3333-4333-8333-333333333333; X=44444444-4444-4444-8444-444444444444
start $A; in_pc mount -t tmpfs h /var/home; in_pc mount -o remount,ro /var/home; in_pc touch /var/home/x; sleep 5
echo "journal: $(in_pc journalctl -b --no-pager -o cat -u tgos-disk-watch.service | grep -v pids.max)"; off; reports
echo "### a full /boot"; start $B; in_pc bash -c 'dd if=/dev/zero of=/boot/f bs=64k; dd if=/dev/zero of=/boot/g bs=1k; echo x > /boot/h; df /boot' 2>&1 | grep -v records; break_var; off; repair_var; reports
start $C; said | tail -4; in_pc systemctl stop systemd-tmpfiles-setup.service; in_pc rm -r /boot/tgos; in_pc ls -la /boot | tail -4; in_pc rm /boot/f /boot/g; off; reports
