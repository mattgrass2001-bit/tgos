#!/usr/bin/bash
# Two KDE desktops of the image at once (case 5.5), and a compositor that ends behind full-screen programs (case 5.9): desktops.sh ROOT
#
# ROOT is an unpacked image that may be changed (for example an overlay on `podman image mount`). As root, on a throwaway machine: it runs the
# image's own systemd in namespaces (evidence/fixes/real-systemd/boot.sh), makes two accounts in it and starts Plasma for both, the way the login
# screen does. There is no screen and no graphics card: KWin draws in software on a virtual screen. No seat either, so polkit treats both
# desktops as not being the one in front of the screen. UNIT level: the image's programs, not a PC.
set -euo pipefail
R=$1 HERE=$(cd "$(dirname "$0")" && pwd)
in=$(mktemp)
cat >"$in" <<'IN'
exec 2>&1; export PATH=/usr/bin:/usr/sbin
# Only for this sandbox: the machine outside forbids higher limits, and KWin gets a screen that does not exist.
mount -t tmpfs none /etc/security/limits.d; : >/run/limits.conf; mount --bind /run/limits.conf /etc/security/limits.conf
mkdir -p /var/home /var/spool/mail /run/systemd/user/plasma-kwin_wayland.service.d
printf '[Service]\nExecStart=\nExecStart=/usr/bin/kwin_wayland_wrapper --xwayland --virtual --width 1280 --height 720\n' >/run/systemd/user/plasma-kwin_wayland.service.d/screen.conf
systemctl start dbus.socket dbus-broker.service systemd-journald.service systemd-logind.service systemd-user-sessions.service polkit.service
systemctl start tgos-status.service
for u in one two; do id $u >/dev/null 2>&1 || useradd -m -b /var/home $u; done
bad=0; check() { if eval "$2"; then echo "PASS  $1"; else echo "FAIL  $1"; bad=1; fi; }
desktop() {     # start Plasma for account $1
  systemctl start "user@$(id -u $1)"
  systemd-run --quiet --uid=$1 --unit=desk-$1 -p PAMName=login -p WorkingDirectory='~' \
    -p Environment="XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=KDE XDG_RUNTIME_DIR=/run/user/$(id -u $1) LIBGL_ALWAYS_SOFTWARE=1" /usr/bin/startplasma-wayland; }
there() { pgrep -u $1 -f -- "$2" | wc -l; }
until_there() { local i; for i in $(seq 90); do [ "$(there $1 "$2")" -ge 1 ] && return; sleep 1; done; return 1; }
in_desktop() {  # a program in the desktop of account $1, with the environment that the desktop's panel has
  local u=$1 p; shift; p=$(pgrep -u $u -x plasmashell | head -1)
  runuser -u $u -- env -C /tmp $(tr '\0' '\n' </proc/$p/environ | grep -E '^(DISPLAY|WAYLAND_DISPLAY|XAUTHORITY|XDG_|DBUS_|QT_|LIBGL|LANG)') "$@"; }
GAME='^glxgears'; PAGE='/usr/bin/tgos-dashboard$'; KWIN='^/usr/bin/kwin_wayland '
open() { in_desktop $1 glxgears -fullscreen >/tmp/game-$1 2>&1 & in_desktop $1 tgos-dashboard >/tmp/page-$1 2>&1 & }
tell() { local u; for u in one two; do echo "      $u: compositor $(there $u "$KWIN"), Xwayland $(there $u '^/usr/bin/Xwayland'), panel $(there $u '^/usr/bin/plasmashell'), full-screen program $(there $u "$GAME"), dashboard $(there $u "$PAGE"), tgos-controller-activity $(there $u tgos-controller-activity)"; done; }
units() { runuser -u $1 -- env XDG_RUNTIME_DIR=/run/user/$(id -u $1) systemctl --user "${@:2}" --no-pager --no-legend; }

echo "TGOS $(grep -oP '^IMAGE_VERSION=\K.*' /etc/os-release | tr -d '"' || true), KWin $(kwin_wayland --version | tail -1), systemd $(systemctl --version | head -1)"
echo "== 5.5: two desktops at once"
desktop one; desktop two
for u in one two; do until_there $u '^/usr/bin/plasmashell'; until_there $u tgos-controller-activity; done; sleep 20
open one; open two; sleep 15; tell
for u in one two; do
  check "$u: the desktop, a full-screen program and the dashboard run" '[ $(there $u "$KWIN") = 1 ] && [ $(there $u "^/usr/bin/plasmashell") = 1 ] && [ $(there $u "$GAME") = 1 ] && [ $(there $u "$PAGE") = 1 ]'
  check "$u: no unit of TGOS failed" '! units $u --failed | grep -i tgos'
  check "$u: nothing was started again and again" '! units $u show "*.service" -p Id -p NRestarts | grep -E "NRestarts=([3-9]|[1-9][0-9])"'
done
check "the full-screen programs draw in both" 'sleep 6; [ "$(grep -c FPS /tmp/game-one)" -ge 1 ] && [ "$(grep -c FPS /tmp/game-two)" -ge 1 ]'

echo "== 5.9: the compositor of the first desktop ends, three times"
for sig in SEGV KILL ABRT; do
  other=$(pgrep -u two -f "$KWIN"); panel=$(pgrep -u two -x plasmashell); mine=$(pgrep -u one -f "$KWIN")
  kill -$sig $mine; began=$(date +%s%N); sleep 0.2
  until [ -n "$(pgrep -u one -f "$KWIN")" ] && [ "$(pgrep -u one -f "$KWIN")" != "$mine" ]; do sleep 0.1; [ $(( ($(date +%s%N) - began) / 1000000000 )) -lt 60 ] || break; done
  echo "      $sig: another compositor after $(( ($(date +%s%N) - began) / 1000000 )) ms"; sleep 12; tell
  check "$sig: the first desktop is back, in the same session" '[ $(there one "$KWIN") = 1 ] && [ $(there one "^/usr/bin/plasmashell") = 1 ] && systemctl is-active --quiet desk-one'
  check "$sig: the second desktop noticed nothing" '[ "$(pgrep -u two -f "$KWIN")" = "$other" ] && [ "$(pgrep -u two -x plasmashell)" = "$panel" ] && [ $(there two "$GAME") = 1 ] && [ $(there two "$PAGE") = 1 ]'
  echo "      the first desktop's full-screen program (X11): $(tail -1 /tmp/game-one)"
  echo "      the first desktop's dashboard: $([ $(there one "$PAGE") = 1 ] && echo 'still open' || echo "ended: $(grep -a "Gdk-Message" /tmp/page-one | tail -1)")"
  pkill -u one -f "$GAME"; pkill -u one -f "$PAGE"; open one; sleep 14
  check "$sig: both can be opened again" '[ $(there one "$GAME") = 1 ] && [ $(there one "$PAGE") = 1 ] && grep -q FPS /tmp/game-one'
done

echo "== 5.5: the first account logs out"
systemctl stop desk-one; loginctl terminate-user one; sleep 8; tell
check "nothing of the first desktop is left" '[ $(pgrep -u one | wc -l) = 0 ]'
check "the second desktop goes on" '[ "$(pgrep -u two -f "$KWIN")" = "$other" ] && [ $(there two "$GAME") = 1 ] && [ $(there two "$PAGE") = 1 ]'
[ $bad = 0 ] && echo "RESULT: PASS" || echo "RESULT: FAIL"
IN
env -i PATH="$PATH" bash "$HERE/../../fixes/real-systemd/boot.sh" "$R" "$in"; rm -f "$in"
