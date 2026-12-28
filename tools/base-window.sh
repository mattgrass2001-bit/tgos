#!/usr/bin/env bash
# Run a program with a window in the real base (its GTK, libadwaita, fonts and Python) on a virtual screen, without a PC, a lab or a graphics card:
#
#     python3 -I tools/unpack-base.py /srv/base                            once
#     sudo bash tools/base-window.sh /srv/base bench/dashboardperf.py      any Python program of this repository, with its arguments
#
# It needs root, Xvfb and openbox. The program runs as an ordinary user without a network, with this repository at /repo (read-only) and the folder $OUT, if that is
# set, at /out. The base is not changed: what the program writes goes to a folder that is deleted at the end. SCREEN is the size of the screen (1600x1000).
set -euo pipefail
[[ $# -ge 2 ]] || { sed -n '2,8s/^# \{0,1\}//p' "$0" >&2; exit 2; }
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd) base=$(realpath "$1") program=$2; shift 2
[[ -x "$base/usr/bin/python3" && -f "$repo/$program" ]] || { echo "base-window: no unpacked base in $base, or no $program here" >&2; exit 2; }
work=$(mktemp -d "$(dirname "$base")/base-window.XXXXXX") started=()
end() {
  kill "${started[@]}" 2>/dev/null || true
  if ! mountpoint -q "$work/root" || umount "$work/root"; then rm -rf --one-file-system -- "$work"; fi
}
trap end EXIT
mkdir "$work"/{root,up,wk,out}
Xvfb -displayfd 3 -screen 0 "${SCREEN:-1600x1000}x24" -nolisten tcp 3>"$work/screen" >/dev/null 2>&1 & started+=($!)          # it takes a number that is free, also beside another run
for _ in $(seq 100); do [[ -s "$work/screen" ]] && break; sleep 0.1; done
n=$(<"$work/screen")
[[ $n ]] || { echo "base-window: Xvfb gave no screen" >&2; exit 2; }
DISPLAY=":$n" openbox >/dev/null 2>&1 & started+=($!)
mount -t overlay overlay -o "lowerdir=$base,upperdir=$work/up,workdir=$work/wk" "$work/root"
echo 'player:x:1000:1000::/tmp/home:/bin/bash' >>"$work/root/etc/passwd"
echo 'player:x:1000:' >>"$work/root/etc/group"
mkdir -p "$work/root/repo" "$work/root/out"
# shellcheck disable=SC2016
unshare --mount --pid --net --ipc --uts --fork --propagation private bash -euc '
  root=$1 repo=$2 out=$3 screen=$4 program=$5; shift 5
  mount -t proc proc "$root/proc"
  mount -t tmpfs tmpfs "$root/dev"; mkdir "$root/dev/shm" "$root/dev/pts"; chmod 1777 "$root/dev/shm"; ln -s /proc/self/fd "$root/dev/fd"
  for d in null:1:3 zero:1:5 full:1:7 random:1:8 urandom:1:9 tty:5:0; do IFS=: read -r name major minor <<<"$d"; mknod -m 666 "$root/dev/$name" c "$major" "$minor"; done
  mount -t tmpfs tmpfs "$root/run"; mount -t tmpfs tmpfs "$root/tmp"; chmod 1777 "$root/tmp"
  mkdir -p "$root/tmp/.X11-unix" "$root/run/user/1000" "$root/tmp/home"
  mount --bind /tmp/.X11-unix "$root/tmp/.X11-unix"
  mount --bind "$repo" "$root/repo"; mount -o remount,bind,ro "$root/repo"
  mount --bind "$out" "$root/out"; chmod 1777 "$root/out"
  chown 1000:1000 "$root/run/user/1000" "$root/tmp/home"; chmod 700 "$root/run/user/1000"
  cd /
  exec chroot "$root" setpriv --reuid 1000 --regid 1000 --clear-groups env -i PATH=/usr/bin HOME=/tmp/home XDG_RUNTIME_DIR=/run/user/1000 LC_ALL=C.UTF-8 DISPLAY="$screen" \
    GDK_BACKEND=x11 GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1 PYTHONDONTWRITEBYTECODE=1 dbus-run-session -- python3 "/repo/$program" "$@"
' base-window "$work/root" "$repo" "$(realpath "${OUT:-$work/out}")" ":$n" "$program" "$@" </dev/null
