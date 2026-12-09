#!/usr/bin/env bash
# Render the TGOS dashboard under a headless Wayland compositor (sway: wlroots headless backend, pixman renderer)
# as the UNPRIVILEGED user `nobody`, inside the tgos-lab WSL distro. Produces:
#   <page>-window.png  in-app render of the window (GtkWidgetPaintable -> GskRenderer -> PNG)
#   <page>-full.png    in-app render of the whole scrollable page
#   compositor-*.png   screenshot taken by the compositor (grim, wlr-screencopy) of what is actually displayed
# usage: headless-render.sh LABEL [dashboard args...]      (run as root; drops to nobody)
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
LABEL="${1:?label}"; shift
OUTDIR="$REPO/evidence/dashboard/screens/$LABEL"
WORK="$(mktemp -d /tmp/tgos-dash-XXXX)"; chmod 755 "$WORK"
RT="$WORK/xdg"; mkdir -p "$RT" "$WORK/home" "$WORK/out"
chown nobody:nobody "$RT" "$WORK/home" "$WORK/out"; chmod 700 "$RT"
cat >"$WORK/sway.conf" <<CONF
output HEADLESS-1 resolution ${TGOS_SHOT_RES:-1280x900} position 0,0
default_border none
default_floating_border none
CONF
chmod 644 "$WORK/sway.conf"
BASEENV=(HOME="$WORK/home" XDG_RUNTIME_DIR="$RT" PATH=/usr/bin:/bin LANG=C.UTF-8)
runuser -u nobody -- env -i "${BASEENV[@]}" WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 \
  sway -c "$WORK/sway.conf" >"$WORK/sway.log" 2>&1 &
for _ in $(seq 50); do compgen -G "$RT/wayland-?" >/dev/null && break; sleep 0.2; done
WL="$(basename "$(compgen -G "$RT/wayland-?" | head -1)")"
echo "compositor socket: ${WL:-NONE}"
APPENV=("${BASEENV[@]}" WAYLAND_DISPLAY="$WL" GDK_BACKEND=wayland GSK_RENDERER="${GSK_RENDERER:-cairo}" GTK_A11Y=none
        PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$REPO/src")
echo "== 1) in-app page renders (uid $(id -u nobody))"
runuser -u nobody -- env -i "${APPENV[@]}" dbus-run-session -- python3 -m tgos.dashboard --screenshot "$WORK/out" "$@" \
  >"$WORK/app-screenshot.log" 2>&1
echo "exit=$?"; tail -3 "$WORK/app-screenshot.log"
echo "== 2) compositor screenshot (grim) of the running dashboard"
runuser -u nobody -- env -i "${APPENV[@]}" dbus-run-session -- python3 -m tgos.dashboard --no-auto-refresh "$@" \
  >"$WORK/app-live.log" 2>&1 &
sleep "${TGOS_SHOT_WAIT:-7}"
runuser -u nobody -- env -i "${BASEENV[@]}" WAYLAND_DISPLAY="$WL" grim "$WORK/out/compositor-overview.png"; echo "grim exit=$?"
pkill -u nobody -f 'tgos.dashboard' ; sleep 1; pkill -u nobody -x sway; pkill -u nobody -x dbus-daemon; sleep 1
rm -rf "$OUTDIR"; mkdir -p "$OUTDIR"
cp "$WORK"/out/* "$OUTDIR"/ 2>/dev/null
cp "$WORK"/app-*.log "$WORK"/sway.log "$OUTDIR"/
{ echo "label: $LABEL"; echo "date: $(date -Is)"; echo "args: $*"; echo "user: nobody ($(id nobody))";
  echo "compositor: $(sway --version 2>&1 | head -1), WLR_BACKENDS=headless WLR_RENDERER=pixman"; echo "grim: $(rpm -q grim)";
  echo "gtk/adw/gobject: $(rpm -q gtk4 libadwaita python3-gobject | tr '\n' ' ')"; } >"$OUTDIR/README.txt"
ls -la "$OUTDIR"
rm -rf "$WORK"
