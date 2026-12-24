lines() { journalctl -b --no-hostname -o short-monotonic --no-pager _TRANSPORT=kernel + _SYSTEMD_UNIT=systemd-suspend.service + _SYSTEMD_UNIT=tgos-no-sleep.service | awk -v s="$1" 'f; index($0, s) {f = 1}' | grep -E 'PM: |reezing|suspend|sleep|tgos-crash-report|task:|test_lockup' | cut -c1-240; }
try() { echo; echo "=== $1"; echo "lab: $1" >/dev/kmsg; systemctl start systemd-suspend.service; echo "systemd-suspend.service: exit $?, $(systemctl show -P Result systemd-suspend.service)"
  for i in $(seq 60); do [ "$(systemctl show -P ActiveState tgos-no-sleep.service)" = inactive ] && break; sleep 1; done; echo "tgos-no-sleep.service: $(systemctl show -P Result tgos-no-sleep.service)"
  sleep 1; lines "lab: $1"; ls /var/lib/tgos/problems 2>/dev/null; echo "new: $(cat /run/tgos-no-sleep/new 2>/dev/null)"; grep -H . /sys/power/suspend_stats/{success,fail}; }
uname -r; echo "sleep states: $(cat /sys/power/state), mem_sleep: $(cat /sys/power/mem_sleep)"; mkdir -p /var/lib/tgos; date
systemd-run --quiet --property=DefaultDependencies=no --unit=lab-stuck insmod /usr/lib/modules/$(uname -r)/kernel/lib/test_lockup.ko state=D time_secs=130; sleep 2; ps -C insmod -o pid,stat,args
try "the kernel's test module holds a program for 130 s"
cat /var/lib/tgos/problems/no-sleep-*.json; echo
try "once more, while it still does"
while pgrep -x insmod; do sleep 2; done; systemctl status --no-pager lab-stuck.service | tail -4
try "the program has gone"
