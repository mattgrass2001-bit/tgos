# Shared by the scripts in this folder (TGOS 0.1.8 base move, plan step "fetch and authenticate the new bases").
# They run in the lab (WSL2 distro tgos-lab) as root, change nothing in the project, and write only into $W and into ../logs.
set -euo pipefail
export LC_ALL=C TZ=UTC
# the bases of 0.1.7 (lab/bases.sh) and the bases planned for 0.1.8 (Bazzite stable 45.20261207)
OLD_DESKTOP=ghcr.io/ublue-os/bazzite@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d
OLD_NVIDIA=ghcr.io/ublue-os/bazzite-nvidia-open@sha256:98a6a6a31670cbfa005866c6d6de2e768409dd7cb9db25f324b20cc55294fb89
NEW_DESKTOP=ghcr.io/ublue-os/bazzite@sha256:c26449834016a830bd5531fdb96b100d709752b180012d941569bf778593a27f
NEW_NVIDIA=ghcr.io/ublue-os/bazzite-nvidia-open@sha256:42a5f8ab10f43f40998ee7ebaca9dc445e347a59439ec11b5f475bf1eb6e8d07
ALL=("$NEW_DESKTOP" "$NEW_NVIDIA" "$OLD_DESKTOP" "$OLD_NVIDIA")
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
BASEDIR=$(dirname "$HERE")                          # evidence/M4/0.1.8/base
REPO=$(cd "$BASEDIR/../../../.." && pwd)
LOGS="$BASEDIR/logs"
W="${W:-/srv/tgos-lab/base-identity-0.1.8}"        # the lab folder of this step only: keys, policies, downloaded signatures
REKOR_KEY=/etc/pki/sigstore/REKOR-signing-key       # public key of the Rekor log, from the lab's containers-common package
K1="$W/old-keys/ublue-os.pub"; K2="$W/old-keys/ublue-os-backup.pub"   # copies from the OLD desktop base (tools/verify.sh section 1)
mkdir -p "$LOGS" "$W"
name() { case "$1" in "$OLD_DESKTOP") echo old-desktop ;; "$OLD_NVIDIA") echo old-nvidia ;; "$NEW_DESKTOP") echo new-desktop ;; "$NEW_NVIDIA") echo new-nvidia ;; *) echo other ;; esac; }
own_repo() { echo "${1%@*}"; }
other_repo() { if [[ "${1%@*}" == ghcr.io/ublue-os/bazzite ]]; then echo ghcr.io/ublue-os/bazzite-nvidia-open; else echo ghcr.io/ublue-os/bazzite; fi; }
section() { echo; echo "=================== $*"; }
show() { printf '$'; printf ' %q' "$@"; printf '\n'; }                # the command, as it is run
run() { show "$@"; local rc=0; "$@" 2>&1 || rc=$?; echo "(exit status $rc)"; }
