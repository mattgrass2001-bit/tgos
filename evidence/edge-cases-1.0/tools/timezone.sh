#!/usr/bin/bash
# 1.0 edge case 5.14: the time zone changes while the daily update is scheduled. Run by evidence/fixes/real-systemd/boot.sh ROOT THIS_FILE
# in an unpacked image: the image's own systemd and its own uupd.timer; the service that the timer would start is replaced by `true`.
export LC_ALL=C
was=$(readlink /etc/localtime || echo /usr/share/zoneinfo/UTC)
printf '[Service]\nType=oneshot\nExecStart=/usr/bin/true\n' >/run/systemd/system/uupd.service
mkdir -p /run/systemd/system/uupd.timer.d
printf '[Unit]\nDefaultDependencies=no\nWants=\nAfter=\n[Timer]\nPersistent=false\nRandomizedDelaySec=0\n' >/run/systemd/system/uupd.timer.d/50-test.conf
systemctl daemon-reload; systemctl start uupd.timer; systemctl --version | head -1
grep OnCalendar /usr/lib/systemd/system/uupd.timer
for zone in UTC America/Chicago Asia/Tokyo Pacific/Kiritimati; do
  ln -sfn "/usr/share/zoneinfo/$zone" /etc/localtime      # what timedatectl set-timezone does; no restart, no reload of systemd
  sleep 2
  next=$(systemctl show -P NextElapseUSecRealtime uupd.timer)
  printf '%-20s now %s   the timer: %s (in that zone: %s)\n' "$zone" "$(TZ=$zone date '+%a %H:%M %Z')" "$next" "$(TZ=$zone date -d "$next" '+%a %H:%M' 2>/dev/null)"
done
ln -sfn "$was" /etc/localtime
systemctl stop uupd.timer
