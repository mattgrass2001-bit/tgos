# Independent check of the 0.1.8 base comparison (plan steps 1 and 2). Shared settings for the scripts in check-tools/.
# Runs in the lab (WSL2 distro tgos-lab) as root. Reads the four bases with `podman image mount` (read-only) and
# `podman run --rm --network=none`; writes only into $W (lab folder of this check) and ../check-logs.
set -euo pipefail
export LC_ALL=C TZ=UTC PYTHONDONTWRITEBYTECODE=1
OLD_DESKTOP=ghcr.io/ublue-os/bazzite@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d
OLD_NVIDIA=ghcr.io/ublue-os/bazzite-nvidia-open@sha256:98a6a6a31670cbfa005866c6d6de2e768409dd7cb9db25f324b20cc55294fb89
NEW_DESKTOP=ghcr.io/ublue-os/bazzite@sha256:c26449834016a830bd5531fdb96b100d709752b180012d941569bf778593a27f
NEW_NVIDIA=ghcr.io/ublue-os/bazzite-nvidia-open@sha256:42a5f8ab10f43f40998ee7ebaca9dc445e347a59439ec11b5f475bf1eb6e8d07
NAMES=(old-desktop new-desktop old-nvidia new-nvidia)
declare -A REF=([old-desktop]="$OLD_DESKTOP" [new-desktop]="$NEW_DESKTOP" [old-nvidia]="$OLD_NVIDIA" [new-nvidia]="$NEW_NVIDIA")
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BASEDIR=$(cd "$HERE/.." && pwd)                          # evidence/M4/0.1.8/base
REPO=$(cd "$BASEDIR/../../../.." && pwd)
LOGS="$BASEDIR/check-logs"
W="${W:-/srv/tgos-lab/base-check-0.1.8}"                  # this check's own lab folder (nobody else's)
mkdir -p "$LOGS" "$W"
declare -A MNT=()
mount_all() {
  local n
  for n in "${NAMES[@]}"; do
    podman image exists "${REF[$n]}" || { echo "${REF[$n]} is not in the lab's storage" >&2; exit 1; }
    MNT[$n]=$(podman image mount "${REF[$n]}")
  done
}
umount_all() { local n; for n in "${!MNT[@]}"; do podman image unmount "${REF[$n]}" >/dev/null 2>&1 || true; done; }
tidy() { local args=() n; for n in "${!MNT[@]}"; do args+=(-e "s#${MNT[$n]}#<$n>#g"); done; if ((${#args[@]})); then sed "${args[@]}"; else cat; fi; }
legend() {
  echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ), lab $(uname -n), $(podman --version), $(skopeo --version | cut -d' ' -f1-3), $(openssl version | cut -d' ' -f1-2)"
  local n; for n in "${NAMES[@]}"; do echo "# <$n> = ${REF[$n]}"; done
}
show() { printf '$'; printf ' %q' "$@"; printf '\n'; }
run() { show "$@"; local rc=0; "$@" 2>&1 || rc=$?; echo "(exit status $rc)"; return 0; }
kver() { ls "${MNT[$1]}/usr/lib/modules"; }
py() { python3 -B -I "$@"; }
