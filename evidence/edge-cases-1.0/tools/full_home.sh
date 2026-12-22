#!/usr/bin/bash
# The home folder is full (case 5.8): does the desktop still open, does TGOS say so, and is every setting still there afterwards? full_home.sh ROOT [without]
#
# As desktops.sh next to it (the image's own systemd and Plasma, no screen, no VM), with /var/home on a btrfs of its own of 1 GB. On a TGOS PC the
# home folder shares one btrfs with the system, so there the system's side is case 2.2 as well. UNIT level: the image's programs, not a PC.
# "without": TGOS's answer to KI-229 (tgos-desktop-cache) is hidden, to see what happened before.
set -euo pipefail
R=$1 HERE=$(cd "$(dirname "$0")" && pwd)
in=$(mktemp)
echo "WITHOUT=${2:-}" >"$in"; cat >>"$in" <<'IN'
exec 2>&1; export PATH=/usr/bin:/usr/sbin
mount -t tmpfs none /etc/security/limits.d; : >/run/limits.conf; mount --bind /run/limits.conf /etc/security/limits.conf
mkdir -p /var/home /var/spool/mail /run/systemd/user/plasma-kwin_wayland.service.d
printf '[Service]\nExecStart=\nExecStart=/usr/bin/kwin_wayland_wrapper --xwayland --virtual --width 1280 --height 720\n' >/run/systemd/user/plasma-kwin_wayland.service.d/screen.conf
[ "$WITHOUT" != without ] || for d in /usr/lib/systemd/user/plasma*-kwin_wayland.service.d; do mount -t tmpfs none $d; done
rm -f /var/home.img; truncate -s 1G /var/home.img; mkfs.btrfs -q /var/home.img; mount -o loop,compress=zstd:1 /var/home.img /var/home
systemctl start dbus.socket dbus-broker.service systemd-journald.service systemd-logind.service systemd-user-sessions.service polkit.service tgos-status.service
u=person; userdel $u 2>/dev/null; useradd -m -b /var/home $u; id=$(id -u $u); H=/var/home/$u
# Steam would fill the disk with its own download while this runs
runuser -u $u -- bash -c 'mkdir -p ~/.config/autostart; printf "[Desktop Entry]\nType=Application\nName=Steam\nExec=true\nHidden=true\n" >~/.config/autostart/steam.desktop'
bad=0; check() { if eval "$2"; then echo "PASS  $1"; else echo "FAIL  $1"; bad=1; fi; }
there() { pgrep -u $u -f -- "$1" | wc -l; }
log_in() { systemctl reset-failed desk 2>/dev/null; systemctl start "user@$id"
  systemd-run --quiet --uid=$u --unit=desk -p PAMName=login -p WorkingDirectory='~' \
    -p Environment="XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=KDE XDG_RUNTIME_DIR=/run/user/$id LIBGL_ALWAYS_SOFTWARE=1" /usr/bin/startplasma-wayland
  local i; for i in $(seq 60); do [ "$(there '^/usr/bin/plasmashell')" -ge 1 ] && break; sleep 1; done; sleep "${1:-20}"; }
log_out() { local i; in_desktop busctl --user call org.kde.Shutdown /Shutdown org.kde.Shutdown logout >/dev/null; for i in $(seq 60); do loginctl list-users --no-legend | grep -q " $u " || break; sleep 1; done
  loginctl list-users --no-legend | grep " $u " && { echo "      still there after 60 s: $(pgrep -u $u -a | head -5 | cut -c1-60)"; systemctl stop desk "user@$id"; sleep 12; }; }
in_desktop() { local p; p=$(pgrep -u $u -x plasmashell | head -1)
  runuser -u $u -- env -C /tmp HOME=$H $(tr '\0' '\n' </proc/$p/environ | grep -E '^(DISPLAY|WAYLAND_DISPLAY|XAUTHORITY|XDG_|DBUS_|QT_|LIBGL|LANG)') "$@"; }
free() { stat -f -c %a "$H" | awk '{printf "%d KiB free", $1 * 4}'; }
settings() { (cd $H && find . -xdev -type f \( -path './.config/*' -o -path './.local/share/k*' \) -size +0c ! -name '*-shm' ! -name '*-wal' ! -name '*.lock' -printf '%p\n' | sort); }
tweak() { in_desktop /usr/libexec/tgos/tgos-tweak "$@"; echo "      exit code $?"; }
name=sound-idle

echo "TGOS $(grep -oP '^IMAGE_VERSION=\K.*' /etc/os-release | tr -d '"' || true), kernel outside $(uname -r), btrfs-progs $(btrfs --version | head -1)"
echo "== a first session, so that settings exist"
log_in 20; in_desktop kwriteconfig6 --file kdeglobals --group TGOS --key test before
sync; settings >/run/before; echo "      $(wc -l </run/before) files with settings; $(free)"
echo "      KDE's mapped files (C: changed in place): $(cd $H/.cache && lsattr *.kcache | tr -s '\n' ' ')"
kwin=$(pgrep -u $u -f '^/usr/bin/kwin_wayland '); shell=$(pgrep -u $u -x plasmashell)
echo "== the home folder is filled to the last byte while the desktop runs"
fill() { dd if=/dev/urandom of=$H/big bs=1M status=none 2>/dev/null; sync; dd if=/dev/urandom of=$H/big2 bs=4k status=none 2>/dev/null; chown -f $u: $H/big $H/big2; sync; echo "      $(free)"; }
fill; in_desktop tgos-dashboard >/tmp/page 2>&1 & sleep 9; in_desktop kwriteconfig6 --file kdeglobals --group TGOS --key test full; in_desktop plasma-apply-colorscheme BreezeLight >/dev/null 2>&1; sleep 6
check "the desktop goes on: the same compositor and panel" '[ "$(pgrep -u $u -f "^/usr/bin/kwin_wayland ")" = "$kwin" ] && [ "$(pgrep -u $u -x plasmashell)" = "$shell" ]'
check "the dashboard opens" '[ $(there "/usr/bin/tgos-dashboard$") = 1 ]'
log_out; fill
echo "== the person logs in"
log_in 25
echo "      compositor $(there '^/usr/bin/kwin_wayland '), panel $(there '^/usr/bin/plasmashell'), tgos-controller-activity $(there tgos-controller-activity); $(free)"
check "the desktop opens" '[ $(there "^/usr/bin/kwin_wayland ") = 1 ] && [ $(there "^/usr/bin/plasmashell") = 1 ]'
in_desktop tgos-dashboard >/tmp/page 2>&1 & sleep 10
check "the dashboard opens" '[ $(there "/usr/bin/tgos-dashboard$") = 1 ]'
echo "      tgos-tweak on $name:"; tweak "$name" on | tail -3 | cut -c1-300
in_desktop kwriteconfig6 --file kdeglobals --group TGOS --key test during; echo "      a KDE setting written now reads: $(in_desktop kreadconfig6 --file kdeglobals --group TGOS --key test)"
journalctl -b --no-pager -q _UID=$id --since -60s | grep -iE "no space|ENOSPC|disk full" | sed 's/.*vm //' | cut -c1-160 | sort | uniq -c | sort -rn | head -6
echo "== the big file is removed, the way a person makes room, and the person logs in again"
rm $H/big $H/big2; check "a file can be deleted on the full disk" '[ ! -e $H/big ]'
log_out; settings >/run/after; echo "      $(free)"
comm -23 /run/before /run/after | sed 's/^/      empty now: /' | head -20
log_in 25; check "the desktop opens as before" '[ $(there "^/usr/bin/kwin_wayland ") = 1 ] && [ $(there "^/usr/bin/plasmashell") = 1 ]'
in_desktop kwriteconfig6 --file kdeglobals --group TGOS --key test after; settings >/run/last
check "every file with settings has content again" '[ -z "$(comm -23 /run/before /run/last | tee /run/lost)" ]'; sed 's/^/      LOST: /' /run/lost | head -20
check "settings can be changed again" '[ "$(in_desktop kreadconfig6 --file kdeglobals --group TGOS --key test)" = after ]'
echo "      tgos-tweak on $name:"; tweak "$name" on | tail -3 | cut -c1-300
[ $bad = 0 ] && echo "RESULT: PASS" || echo "RESULT: FAIL"
log_out; umount -l /var/home; rm -f /var/home.img
IN
env -i PATH="$PATH" bash "$HERE/../../fixes/real-systemd/boot.sh" "$R" "$in"; rm -f "$in"
