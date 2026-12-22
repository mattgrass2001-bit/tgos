#!/usr/bin/bash
# tgos-desktop-vram.service on the image's own systemd, without a graphics card (UNIT).
#
#   sudo evidence/fixes/vram-full/service/run.sh BASE        from the repository's root
#
# BASE: the unpacked base image (python3 -I tools/unpack-base.py BASE). It is not changed: everything is written to an overlay in a new folder.
# Run it once at a time: two runs share one tree of control groups and disturb each other.
# Starts the image's systemd in its own mount and process namespaces, with an empty target, and runs cases.sh in it.
set -euo pipefail
base=$(realpath "$1"); here=$(realpath "$(dirname "$0")"); image=$(realpath "$here/../../../../image")
work=$(mktemp -d); mkdir "$work"/{upper,work,root}
export base work image
unshare -mpf --kill-child --cgroup bash -c '
  R=$work/root; mount --make-rprivate /; mount -t overlay overlay -o "lowerdir=$base,upperdir=$work/upper,workdir=$work/work" "$R"
  install -m 755 "$image/files/usr/libexec/tgos/tgos-desktop-vram" -D "$R/usr/libexec/tgos/tgos-desktop-vram"
  install -m 644 "$image/files/usr/lib/systemd/user/tgos-desktop-vram.service" "$R/usr/lib/systemd/user/"
  mkdir -p "$R/usr/lib/systemd/user/graphical-session.target.wants"
  link=$(grep "^ln .*tgos-desktop-vram.service" "$image/build/build.sh"); chroot "$R" /usr/bin/bash -c "$link"          # the link as the build makes it
  mount -t proc proc "$R/proc"; mount -t tmpfs run "$R/run"; mount -t tmpfs tmp "$R/tmp"; mount --rbind /dev "$R/dev"
  mount -t sysfs -o ro sys "$R/sys"; mount -t cgroup2 cgroup2 "$R/sys/fs/cgroup"
  mkdir -p "$R/run/systemd/system"; printf "[Unit]\nDefaultDependencies=no\n" >"$R/run/systemd/system/empty.target"
  exec chroot "$R" /usr/bin/env container=docker /usr/lib/systemd/systemd --system --unit=empty.target --show-status=no' _ >/dev/null 2>"$work/boot.err" </dev/null &
outer=$!; disown
trap 'kill -9 "$outer" 2>/dev/null; sleep 0.5; rm -rf "$work"' EXIT
for _ in $(seq 50); do sleep 0.2; pid1=$(pgrep -P "$outer" -x systemd || true); [[ -n $pid1 ]] && break; done
sleep 2
nsenter -t "$pid1" -m -p chroot "$work/root" /usr/bin/bash -s <"$here/cases.sh"
