# Shared by the scripts in tools/compare/ (TGOS 0.1.8 base move, plan step 3 "compare old and new base").
# They run in the lab (WSL2 distro tgos-lab) as root. They read the four bases with `podman image mount` (read-only image
# mounts) and with `podman run --rm --network=none`; they write only into $W and into ../../logs/compare.
set -euo pipefail
export LC_ALL=C TZ=UTC
# the bases of 0.1.7 (lab/bases.sh) and the bases planned for 0.1.8 (Bazzite stable 45.20261207)
OLD_DESKTOP=ghcr.io/ublue-os/bazzite@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d
OLD_NVIDIA=ghcr.io/ublue-os/bazzite-nvidia-open@sha256:98a6a6a31670cbfa005866c6d6de2e768409dd7cb9db25f324b20cc55294fb89
NEW_DESKTOP=ghcr.io/ublue-os/bazzite@sha256:c26449834016a830bd5531fdb96b100d709752b180012d941569bf778593a27f
NEW_NVIDIA=ghcr.io/ublue-os/bazzite-nvidia-open@sha256:42a5f8ab10f43f40998ee7ebaca9dc445e347a59439ec11b5f475bf1eb6e8d07
NAMES=(old-desktop new-desktop old-nvidia new-nvidia)
declare -A REF=([old-desktop]="$OLD_DESKTOP" [new-desktop]="$NEW_DESKTOP" [old-nvidia]="$OLD_NVIDIA" [new-nvidia]="$NEW_NVIDIA")
PAIRS=("old-desktop new-desktop" "old-nvidia new-nvidia")        # what is compared: old against new, per variant
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BASEDIR=$(cd "$HERE/../.." && pwd)                                  # evidence/M4/0.1.8/base
REPO=$(cd "$BASEDIR/../../../.." && pwd)
LOGS="$BASEDIR/logs/compare"
W="${W:-/srv/tgos-lab/base-compare-0.1.8}"                          # the lab folder of this step only (copies of kernels, scratch)
mkdir -p "$LOGS" "$W"
export PYTHONDONTWRITEBYTECODE=1                                     # the repo is the Windows tree: no __pycache__ may appear in it

declare -A MNT=()
mount_all() {   # podman image mount: a read-only view of each image's file system
  local n
  for n in "${NAMES[@]}"; do
    podman image exists "${REF[$n]}" || { echo "${REF[$n]} is not in the lab's storage" >&2; exit 1; }
    MNT[$n]=$(podman image mount "${REF[$n]}")
  done
}
umount_all() { local n; for n in "${!MNT[@]}"; do podman image unmount "${REF[$n]}" >/dev/null 2>&1 || true; done; }
# the mount paths are long and change from run to run: the logs show <name> instead (the legend at the top of every log says which)
tidy() { local args=() n; for n in "${NAMES[@]}"; do args+=(-e "s#${MNT[$n]}#<$n>#g"); done; sed "${args[@]}"; }
legend() {
  local n
  echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ), lab $(uname -n), $(podman --version)"
  for n in "${NAMES[@]}"; do echo "# <$n> = the root of: podman image mount ${REF[$n]}"; done
}
section() { echo; echo "=================== $*"; }
show() { printf '$'; printf ' %q' "$@"; printf '\n'; }               # the command, as it is run
run() { show "$@"; local rc=0; "$@" 2>&1 || rc=$?; echo "(exit status $rc)"; }
py() { python3 -B -I "$@"; }                                         # isolated: reads the images as data only
kver() { ls "${MNT[$1]}/usr/lib/modules"; }                          # the one kernel folder of an image
inbox() {  # inbox NAME SCRIPT [ARGS]: run a script of this folder in a container of the image, without network, read-only script mount
  local n="$1" s="$2"; shift 2
  podman run --rm --pull=never --network=none -v "$HERE/$s:/compare/$s:ro" --entrypoint /bin/bash "${REF[$n]}" "/compare/$s" "$@"
}
