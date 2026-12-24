P=/usr/libexec/tgos/tgos-crash-report
journalctl --flush; mkdir -p /var/lib/tgos/crash /run/tgos; . /lab/which
echo "boot $(cat /proc/sys/kernel/random/boot_id)"
