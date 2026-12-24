#!/usr/bin/env bash
# run.sh BASE TREE NAME PAGE [options of the dashboard]     as root, inside `unshare -m --pid --fork --kill-child`, with `Xvfb :$SCREEN -screen 0 2000x1800x24` running
#   BASE: Bazzite's image, unpacked (never written: an overlay lies above it). TREE: TGOS's files. The result: NAME.txt and NAME.png in the folder WORK.
#   A system bus, a session bus and the desktop's two portals run, as on a KDE desktop: without them KDE asks nothing, and the store ends at once. PAGE "-": the command in RUN instead of the dashboard.
#   BROWSER=1: a stand-in for Firefox is there. NET=1: with a network (CA: a file with the certificates to trust). LATER=n: a second picture, NAME-later.png, n seconds after the first program has ended.
set -u
BASE=$1 TREE=$2 NAME=$3; shift 3
HERE=$(cd "$(dirname "$0")" && pwd); WORK=${WORK:?}; SCREEN=${SCREEN:-99}; R=$WORK/ov/root; rm -rf "$WORK/ov"; mkdir -p "$WORK"/ov/{up,wk,root}
mount -t overlay overlay -o "lowerdir=$BASE,upperdir=$WORK/ov/up,workdir=$WORK/ov/wk" "$R" || exit 1
mount --bind /proc "$R/proc"; mount --bind /dev "$R/dev"; mount -t tmpfs tmpfs "$R/run"
mkdir -p "$R"/tmp/.X11-unix "$R/tmp/rt" "$R/tmp/h" "$R/run/dbus" "$R/var/tmp" "$R/var/lib/flatpak"; chmod 700 "$R/tmp/rt"; mount --bind /tmp/.X11-unix "$R/tmp/.X11-unix"
cp -r "$TREE/src" "$R/src"; cp -r "$TREE/data" "$R/data"; cp "$HERE/press.py" "$R/press.py"; cp "$WORK"/status*.json "$R/" 2>/dev/null
for f in "$R"/etc/fonts/conf.d/*; do head -c1 "$f" | grep -q '<' || rm -f "$f"; done          # in the unpacked base some links are files that hold the link's target
for f in "$R"/etc/crypto-policies/back-ends/*.config; do t=$(head -1 "$f"); [ ! -f "$R$t" ] || cp "$R$t" "$f"; done
[ -e "$R/var/run" ] || ln -s /run "$R/var/run"
grep -q ^dbus: "$R/etc/passwd" || { cat "$R/usr/lib/passwd" >> "$R/etc/passwd"; cat "$R/usr/lib/group" >> "$R/etc/group"; }
printf '%032d\n' 1 > "$R/etc/machine-id"
if [ -n "${NET:-}" ]; then
  rm -f "$R/etc/resolv.conf"; cp /etc/resolv.conf "$R/etc/resolv.conf"
  for f in etc/pki/tls/certs/ca-bundle.crt etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem etc/pki/tls/cert.pem; do mkdir -p "$R/$(dirname $f)"; rm -f "$R/$f"; cp "${CA:-/etc/ssl/certs/ca-certificates.crt}" "$R/$f"; done
fi
if [ -n "${BROWSER:-}" ]; then
  apps=/var/lib/flatpak/exports/share/applications; mkdir -p "$R$apps"
  printf '[Desktop Entry]\nType=Application\nName=Firefox\nExec=/usr/bin/stand-in %%u\nMimeType=x-scheme-handler/http;x-scheme-handler/https;\n' > "$R$apps/org.mozilla.firefox.desktop"
  printf '#!/bin/bash\necho "$@" >> /tmp/browser.txt\n' > "$R/usr/bin/stand-in"; chmod +x "$R/usr/bin/stand-in"; chroot "$R" update-desktop-database "$apps"
fi
cat > "$R/go.sh" <<'I'
dbus-daemon --system --fork --nopidfile; export DBUS_SYSTEM_BUS_ADDRESS=unix:path=/run/dbus/system_bus_socket
flatpak remote-add --if-not-exists --system flathub /etc/flatpak/remotes.d/flathub.flatpakrepo          # what bazzite-flatpak-manager does at the first start
exec dbus-run-session -- bash /in.sh "$@"
I
cat > "$R/in.sh" <<'I'
/usr/libexec/xdg-desktop-portal-kde & /usr/libexec/xdg-desktop-portal & sleep 4
if [ "$1" = - ]; then $RUN & sleep 12; touch /tmp/ready; sleep 1; else GDK_SCALE=${SCALE:-2} python3 /press.py /tmp/ready "$@"; fi
sleep "${LATER:-0}"; echo "windows at the end: $(xdotool search --onlyvisible --name . getwindowname %@ | sort -u | grep -vE '^(Qt Selection Owner|xdg-desktop-portal)' | paste -sd'|')"; touch /tmp/later; sleep 1
I
shot() { for _ in $(seq 900); do [ -e "$R/tmp/$1" ] && break; sleep 0.3; done; sleep 0.2; DISPLAY=:$SCREEN import -window root -trim "$WORK/$2.png"; }
(shot ready "$NAME"; [ -z "${LATER:-}" ] || shot later "$NAME-later") &
chroot "$R" env -i PATH=/usr/bin:/usr/sbin HOME=/tmp/h XDG_RUNTIME_DIR=/tmp/rt XDG_DATA_DIRS=/var/lib/flatpak/exports/share:/usr/local/share:/usr/share XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 \
  QT_QPA_PLATFORM=xcb LANG=C.UTF-8 DISPLAY=:$SCREEN GDK_BACKEND=x11 GSK_RENDERER=cairo LATER="${LATER:-}" STAY="${STAY:-}" SEEN="${SEEN:-}" ROW="${ROW:-}" SCALE="${SCALE:-}" RUN="${RUN:-}" ${NET:+HTTPS_PROXY="${HTTPS_PROXY:-}" https_proxy="${HTTPS_PROXY:-}"} \
  timeout 300 bash /go.sh "$@" > "$WORK/$NAME.txt" 2>&1
wait
