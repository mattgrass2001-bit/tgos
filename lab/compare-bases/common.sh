# Shared by the scripts in lab/compare-bases/ (docs/build-and-test.md, "Changing the base").
# They read the four bases with `podman image mount` (read-only image mounts) and with `podman run --rm --network=none`; they write only into $W and $LOGS.
set -euo pipefail
export LC_ALL=C TZ=UTC
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
# the bases to compare: the old ones are those of the lab/bases.sh in $OLD_BASES (a copy of that file as it was in a version), the new ones those of this checkout
pins() { ( unset DESKTOP_BASE NVIDIA_BASE; source "$1"; echo "$DESKTOP_BASE $NVIDIA_BASE" ); }
read -r OLD_DESKTOP OLD_NVIDIA <<<"$(pins "${OLD_BASES:?the lab/bases.sh of the older version}")"
read -r NEW_DESKTOP NEW_NVIDIA <<<"$(pins "$REPO/lab/bases.sh")"
NAMES=(old-desktop new-desktop old-nvidia new-nvidia)
declare -A REF=([old-desktop]="$OLD_DESKTOP" [new-desktop]="$NEW_DESKTOP" [old-nvidia]="$OLD_NVIDIA" [new-nvidia]="$NEW_NVIDIA")
PAIRS=("old-desktop new-desktop" "old-nvidia new-nvidia")        # what is compared: old against new, per variant
LOGS=${LOGS:?the folder for the output}
W=${W:?a folder for copies of the kernels}
mkdir -p "$LOGS" "$W"
export PYTHONDONTWRITEBYTECODE=1                                     # no __pycache__ in the checkout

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
