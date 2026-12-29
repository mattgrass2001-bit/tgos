#!/usr/bin/bash
# Run the image's own systemd as PID 1, in namespaces of its own, from an unpacked image: boot.sh ROOT SCRIPT [WORD...]. As root, on a throwaway machine with cgroup2 in the kernel.
# Only an empty target is started; SCRIPT then runs next to it, inside the image. WORDs stand for words on the kernel's command line.
# Nothing of the machine outside is changed; /run and /tmp of the image are private. Each run is a start with an id of
# its own, as on a PC; /var of the image stays.
set -euo pipefail
R=$1 SCRIPT=$(<"$2")
setsid unshare -mpf --kill-child --cgroup bash -c '
  R=$1; shift; mount --make-rprivate /; mount --bind "$R" "$R"; mount -t proc proc "$R/proc"; mount -t tmpfs run "$R/run"; cat /proc/sys/kernel/random/uuid >"$R/run/boot-id"; mount --bind "$R/run/boot-id" "$R/proc/sys/kernel/random/boot_id"; mount -t tmpfs tmp "$R/tmp"; mount --rbind /dev "$R/dev"
  mount -t sysfs -o ro sys "$R/sys"; mount -t cgroup2 cgroup2 "$R/sys/fs/cgroup"
  mkdir -p "$R/run/systemd/system"; printf "[Unit]\nDefaultDependencies=no\n" >"$R/run/systemd/system/empty.target"
  exec chroot "$R" /usr/bin/env container=docker /usr/lib/systemd/systemd --system --unit=empty.target --show-status=no "$@"' _ "$R" "${@:3}" >/dev/null 2>&1 </dev/null &
outer=$!; disown
trap 'kill -9 "$outer" 2>/dev/null; pkill -9 -P "$outer" 2>/dev/null || true' EXIT
sleep 3
pid1=$(pgrep -P "$(pgrep -P "$outer" | head -1 || echo "$outer")" | head -1 || true); [[ -n $pid1 ]] || pid1=$(pgrep -P "$outer" | head -1)
nsenter -t "$pid1" -m -p chroot "$R" /usr/bin/bash -c "$SCRIPT"
