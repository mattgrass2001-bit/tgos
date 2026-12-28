#!/bin/bash
# plasma.sh REPO SCRIPT [ARGS]: the base's KWin with two virtual screens and plasmashell, then SCRIPT inside, as uid 1000. OUT: a folder for its files
set -eu
here=$(dirname "$(realpath "$0")"); src=$(realpath "$1"); script=$(realpath "$2"); shift 2
B=/srv/base/root; W=$(mktemp -d /srv/base/w.XXXX); R=$W/root; mkdir "$R" "$W/up" "$W/wk"; export OUT=${OUT:-$W/out}; mkdir -p "$OUT"
cleanup() { umount "$R" 2>/dev/null; rm -rf -- "$W"; }
trap cleanup EXIT
mount -t overlay overlay -o "lowerdir=$B,upperdir=$W/up,workdir=$W/wk" "$R"
mkdir -p "$R/repo" "$R/t" "$R/out"
cp "$script" "$R/t/script"; cp "$here"/session.sh "$here"/win*.py "$R/t/"; cp "$here/udmabuf.so" "$R/usr/lib64/udmabuf-standin.so"; echo /usr/lib64/udmabuf-standin.so > "$R/etc/ld.so.preload"
echo 'gamer:x:1000:1000::/tmp/h:/bin/bash' >> "$R/etc/passwd"; echo 'gamer:x:1000:' >> "$R/etc/group"
[ -z "${PREPARE:-}" ] || R=$R REPO=$src bash "$PREPARE"
unshare -m -p -n -i -u -f --propagation private bash -c '
  R=$1; src=$2; shift 2
  ip link set lo up 2>/dev/null
  mount -t proc proc "$R/proc"; mount -t sysfs -o ro sysfs "$R/sys" 2>/dev/null || true
  mount -t tmpfs tmpfs "$R/dev"; mkdir "$R/dev/shm" "$R/dev/pts" "$R/dev/dri"; chmod 1777 "$R/dev/shm"; ln -s /proc/self/fd "$R/dev/fd"
  for n in null:1:3 zero:1:5 full:1:7 random:1:8 urandom:1:9 tty:5:0 udmabuf-standin:1:3 udmabuf:1:3; do IFS=: read -r a b c <<<"$n"; mknod -m 666 "$R/dev/$a" c "$b" "$c"; done
  mount -t tmpfs tmpfs "$R/run"; mount -t tmpfs tmpfs "$R/tmp"; chmod 1777 "$R/tmp"
  mkdir -p "$R/run/user/1000" "$R/tmp/h" "$R/tmp/.X11-unix"; chmod 1777 "$R/tmp/.X11-unix"
  mount --bind "$src" "$R/repo"; mount --bind "$OUT" "$R/out"; chmod 1777 "$R/out"
  chown 1000:1000 "$R/run/user/1000" "$R/tmp/h"; chmod 700 "$R/run/user/1000"
  exec chroot "$R" setpriv --reuid 1000 --regid 1000 --clear-groups --no-new-privs env -i PATH=/usr/bin HOME=/tmp/h XDG_RUNTIME_DIR=/run/user/1000 LC_ALL=${LANGUE:-C.UTF-8} XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 XDG_SESSION_TYPE=wayland XDG_MENU_PREFIX=plasma- \
    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/repo/src LIBGL_ALWAYS_SOFTWARE=1 KWIN_DISABLE_VULKAN=1 QT_QUICK_BACKEND=software NOSHELL=${NOSHELL:-} KWINMORE=${KWINMORE:-} GAME_ON=${GAME_ON:-wayland} OUTPUTS=${OUTPUTS:-2} WIDTH=${WIDTH:-1280} HEIGHT=${HEIGHT:-720} dbus-run-session -- bash /t/session.sh "$@"
' bash "$R" "$src" "$@" < /dev/null
