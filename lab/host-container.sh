#!/usr/bin/env bash
# The TGOS lab on a PC that people use, for example one that runs TGOS itself: everything lab/*.sh needs, in one container with systemd. Nothing is installed on the PC.
#
#   sudo lab/host-container.sh build          build the container (lab/host-container/Containerfile)
#   sudo lab/host-container.sh start DIR      start it. DIR holds all lab data (VMs, images, the lab's own container storage): a folder on ext4, xfs or btrfs, 200 GB or more
#   sudo lab/host-container.sh run CMD ...    run a command in it, in the repository (/work/tgos): run lab/vm-start.sh tgos-dev; run bash gives a shell
#   sudo lab/host-container.sh stop|status    stop and remove the container (DIR stays) | what it does now
#   lab/host-container.sh memory              how much memory the lab and its VMs may have
#
# What the container may touch is limited, because a mistake in a test script must not reach the PC:
#   * devices: KVM, tun, fuse and loop devices only. Not the disks, not the TPM (the VMs have software TPMs), also not for programs that make their own device nodes.
#     Loop devices that the PC uses when the container starts are left out too.
#   * network: a private one behind podman's NAT; no port of the lab is open on the PC or its network.
#   * kernel: the one of the PC, shared. The services that would change its settings are masked in the Containerfile. /sys is read-only.
#   * memory: at most LAB_MEMORY MiB, no swap (default 8192, or 70 % of the PC's when that is less). VMs get that less LAB_BUILD_MB (default 1700), which stay for builds, registry and
#     verifier: LAB_MEM_RESERVE_MB is what lab/vm-start.sh takes off the PC's whole memory. When the PC itself has no memory left, the kernel ends the lab's programs
#     before those of the person at the PC (KI-326). `start` and `run` refuse while a game runs, unless LAB_DURING_GAME=1; `run bash`, vm-stop.sh and vm-ssh.sh always work.
# Root in this container is root on the PC all the same (it has every capability): this is protection against accidents, not against hostile software.
set -euo pipefail
NAME=tgos-lab; IMAGE=localhost/tgos-lab:45
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
die() { echo "error: $*" >&2; exit 1; }
[[ $EUID -eq 0 || "${1:-}" == memory ]] || die "run this with sudo"
total=$(awk '/^MemTotal:/ {print int($2 / 1024)}' /proc/meminfo)
most=$(( total * 7 / 10 )); (( most <= 8192 )) || most=8192
limit="${LAB_MEMORY:-$most}"
case "$limit" in *[gG]) limit=$(( ${limit%?} * 1024 )) ;; *[mM]) limit=${limit%?} ;; esac
[[ "$limit" =~ ^[0-9]+$ ]] && (( limit >= 2048 && limit < total )) || die "LAB_MEMORY is a number of MiB from 2048 to less than the PC's $total, not '${LAB_MEMORY:-$most}'"
have=$(podman inspect --format '{{.HostConfig.Memory}}' "$NAME" 2>/dev/null || true)
[[ ! "$have" =~ ^[1-9][0-9]*$ ]] || limit=$(( have / 1048576 ))      # the lab exists: its own limit counts, whatever LAB_MEMORY says now
reserve="${LAB_MEM_RESERVE_MB:-$(( total - limit + ${LAB_BUILD_MB:-1700} ))}"
no_game() {  # Steam gives every game a control group of its own; other launchers' games are found by Proton's or Wine's server
  [[ "${LAB_DURING_GAME:-0}" != 1 ]] || return 0
  local games; games=$({ find /sys/fs/cgroup/user.slice -type d -name 'app-steam-app*.scope' 2>/dev/null; pgrep -a -x wineserver; } | head -1 || true)
  [[ -z "$games" ]] || die "a game runs on this PC. The lab waits until it has ended (LAB_DURING_GAME=1 to start all the same)"
}
case "${1:-}" in
  build) podman build -t "$IMAGE" "$REPO/lab/host-container" ;;
  start)
    no_game
    DIR="$(realpath "${2:?DIR for the lab data}")"; [[ -d "$DIR" ]] || die "no folder $DIR"
    fs=$(findmnt -nro FSTYPE -T "$DIR"); case "$fs" in ext4|xfs|btrfs) ;; *) die "$DIR is on $fs; the lab needs ext4, xfs or btrfs" ;; esac
    free=$(df --output=avail -BG "$DIR" | tail -1 | tr -dc 0-9); (( free >= ${LAB_MIN_FREE_GB:-100} )) || die "only $free GB free at $DIR: is the lab's disk mounted? (LAB_MIN_FREE_GB=20 for a small try)"
    podman image exists "$IMAGE" || die "no $IMAGE: run '$0 build' first"
    ! podman container exists "$NAME" || die "$NAME exists already ('$0 stop' removes it)"
    mkdir -p "$DIR/containers"; install -d -m 1777 "$DIR/var-tmp"       # /var/tmp too: podman build puts an overlay there, which cannot lie on the container's own overlay
    rules=()                                        # major 7: loop devices; major 259: their partitions, but also NVMe disks, so only numbers that nothing uses now
    for major in 7 259; do
      used=" $(sed -n "s/^$major://p" /sys/class/block/*/dev | tr '\n' ' ') "
      for n in $(seq 0 255); do
        [[ "$used" != *" $n "* || ( $major == 7 && ! -e /sys/block/loop$n/loop/backing_file ) ]] && rules+=(--device-cgroup-rule "b $major:$n rmw")
      done
    done
    podman run -d --name "$NAME" --hostname "$NAME" --systemd=always --cap-add=ALL --security-opt label=disable --security-opt seccomp=unconfined --security-opt unmask=ALL \
      --device /dev/kvm --device /dev/net/tun --device /dev/fuse --device /dev/loop-control "${rules[@]}" \
      --memory "${limit}m" --memory-swap "${limit}m" --oom-score-adj=900 --pids-limit=-1 --shm-size=2g --stop-timeout=60 \
      -e LAB_MEM_RESERVE_MB="$reserve" \
      -v "$DIR:/srv/tgos-lab" -v "$DIR/containers:/var/lib/containers" -v "$DIR/var-tmp:/var/tmp" -v "$REPO:/work/tgos" "$IMAGE" >/dev/null
    state=""; for _ in $(seq 60); do state=$(podman exec "$NAME" systemctl is-system-running 2>/dev/null || true); [[ "$state" == running || "$state" == degraded ]] && break; sleep 1; done
    echo "$NAME: $state"; podman exec "$NAME" systemctl --failed --no-legend --plain || true ;;
  run) shift; (( $# )) || die "run needs a command"
    case "$1 ${2:-}" in "bash " | *vm-stop.sh\ * | *vm-ssh.sh\ *) ;; *) no_game ;; esac
    tty=-i; [[ ! -t 0 || ! -t 1 ]] || tty=-it
    exec podman exec "$tty" -w /work/tgos -e LAB_MEM_RESERVE_MB="$reserve" "$NAME" "$@" ;;
  stop) podman stop "$NAME" >/dev/null 2>&1 || true; podman rm -f "$NAME" >/dev/null 2>&1 || true; echo "$NAME stopped and removed" ;;
  memory) echo "the PC $total MiB, the lab $limit, its VMs together $(( total - reserve ))" ;;
  status) podman ps -a --filter "name=^$NAME\$" --format '{{.Names}} {{.Status}}'; podman exec "$NAME" bash -c 'pgrep -af "^qemu-system" | sed -E "s/.* -name (tgos-[^ ,]+).*/VM \1/"; df -h /srv/tgos-lab | tail -1; free -m | sed -n 2p' ;;
  *) sed -n '2,19p' "$0"; exit 2 ;;
esac
