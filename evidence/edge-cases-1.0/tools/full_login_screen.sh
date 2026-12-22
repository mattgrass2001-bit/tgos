#!/usr/bin/bash
# The disk has no free block: does KDE's login screen open (KI-229, case 5.8)? full_login_screen.sh ROOT
#
# As desktops.sh next to it (the image's own systemd, no screen, no VM), with the login screen's own account and program
# (startplasma-login-wayland), and its home folder /var/lib/plasmalogin on a full btrfs of 600 MB. First without TGOS's drop-in, then with it.
# plasmalogin, which starts this program on a PC, needs a seat and a screen and is not run. UNIT level.
set -euo pipefail
R=$1 HERE=$(cd "$(dirname "$0")" && pwd)
in=$(mktemp)
cat >"$in" <<'IN'
exec 2>&1; export PATH=/usr/bin:/usr/sbin
mount -t tmpfs none /etc/security/limits.d; : >/run/limits.conf; mount --bind /run/limits.conf /etc/security/limits.conf
unit=plasma-login-kwin_wayland.service; u=plasmalogin; id=$(id -u $u); H=/var/lib/plasmalogin; bad=0
mkdir -p $H /run/systemd/user/$unit.d
printf '[Service]\nExecStart=\nExecStart=/usr/bin/kwin_wayland --no-lockscreen --no-global-shortcuts --no-kactivities --locale1 --virtual --width 1280 --height 720\n' >/run/systemd/user/$unit.d/screen.conf
systemctl start dbus.socket dbus-broker.service systemd-journald.service systemd-logind.service systemd-user-sessions.service polkit.service
rm -f /var/greet.img; truncate -s 600M /var/greet.img; mkfs.btrfs -q /var/greet.img; mount -o loop,compress=zstd:1 /var/greet.img $H; chown $u: $H
fill() { dd if=/dev/urandom of=$H/big bs=1M status=none 2>/dev/null; sync; dd if=/dev/urandom of=$H/big2 bs=4k status=none 2>/dev/null; sync; echo "      $(($(stat -f -c %a $H) * 4)) KiB free"; }
close() { systemctl stop greet user@$id 2>/dev/null; sleep 2; }
login_screen() {  # $1: what is tried, $2: how many compositors and login screens there should be
  systemctl start user@$id; local since; since=$(date +%T)
  systemd-run --quiet --collect --uid=$u --unit=greet -p PAMName=login -p WorkingDirectory=$H \
    -p Environment="XDG_SESSION_TYPE=wayland XDG_SESSION_CLASS=greeter XDG_RUNTIME_DIR=/run/user/$id HOME=$H LIBGL_ALWAYS_SOFTWARE=1" /usr/bin/startplasma-login-wayland; sleep 14
  local n="$(pgrep -u $u -f '^/usr/bin/kwin_wayland' | wc -l) $(pgrep -u $u -f plasma-login-greeter | wc -l)"
  if [ "$n" = "$2" ]; then echo "PASS  $1: compositor and login screen: $n"; else echo "FAIL  $1: compositor and login screen: $n, not $2"; bad=1; fi
  journalctl -b --no-pager -q --since "$since" | grep -E "plasma-login[^ ]*service: Main process exited" | sed 's/.*]: /      /'; close; }
mv /usr/lib/systemd/user/$unit.d /run/kept; systemctl daemon-reload
login_screen "with room, without TGOS's drop-in" "1 1"; fill
login_screen "on the full disk, without the drop-in (the fault)" "0 0"
mv /run/kept /usr/lib/systemd/user/$unit.d; systemctl daemon-reload
login_screen "on the full disk, with the drop-in" "1 1"
login_screen "and once more" "1 1"
[ $bad = 0 ] && echo "RESULT: PASS" || echo "RESULT: FAIL"
umount -l $H; rm -f /var/greet.img
IN
env -i PATH="$PATH" bash "$HERE/../../fixes/real-systemd/boot.sh" "$R" "$in"; rm -f "$in"
