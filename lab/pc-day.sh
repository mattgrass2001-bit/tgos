#!/usr/bin/env bash
# One day's whole-PC tests in a second lab beside the first one, on a PC that nobody uses at that moment (this branch only, not for `dev`). VIRTUAL: everything happens in VMs.
#
#   sudo lab/pc-day.sh start DIR     the lab's container `tgos-lab-audit` with at most 12 GiB, no swap, and the watcher that stops it when a game starts or somebody comes back
#   sudo lab/pc-day.sh this-build    the image from this checkout, on tgos-dev, snapshot `installed`, then the cases for it
#   sudo lab/pc-day.sh old           the published 0.1.9 in the same way, snapshot `installed`, then the comparison
#   sudo lab/pc-day.sh cases ...     lab/edge-cases.py run ... in the lab
#   sudo lab/pc-day.sh stop          the container and the watcher away (DIR stays)
set -euo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export LAB_NAME=tgos-lab-audit LAB_MEMORY=12288m LAB_BUILD_MB=4096 LAB_ROOM_MB=12288 LAB_KEEP_FREE_MB=4096 LAB_MIN_FREE_GB=${LAB_MIN_FREE_GB:-90}
RUN=/run/tgos-lab-audit
step() { echo; echo "=== [$(date -u +%T)] $*"; }
lab() { "$REPO/lab/host-container.sh" run "$@"; }
. "$REPO/tools/pc-use.sh"

# What changes when somebody comes back to the PC: a session is unlocked, a session at the PC begins, a screen goes on. No key press or mouse move is read.
presence() {
  local s
  for s in $(loginctl list-sessions --no-legend 2>/dev/null | awk '{print $1}'); do
    loginctl show-session "$s" -p Id -p Class -p Seat -p LockedHint --value 2>/dev/null | paste -sd' ' | grep -E ' seat[0-9]' || true
  done
  cat /sys/class/drm/card*-*/dpms 2>/dev/null | sort | uniq -c
}
back() {  # back BEFORE NOW: yes when NOW shows somebody who was not there BEFORE
  local on_before on_now
  on_before=$(sed -nE 's/^ *([0-9]+) On$/\1/p' <<<"$1"); on_now=$(sed -nE 's/^ *([0-9]+) On$/\1/p' <<<"$2")
  (( ${on_now:-0} > ${on_before:-0} )) && { echo "a screen went on"; return 0; }
  grep -vxFf <(grep seat <<<"$1" || true) <(grep seat <<<"$2" || true) | grep -qE ' (no)$' && { echo "a session at the PC began or was unlocked"; return 0; }
  return 1
}
watch() {
  local before now why
  before=$(presence); echo "[$(date -u +%T)] at the beginning:"; echo "$before"
  while sleep 5; do
    podman container exists "$LAB_NAME" || { echo "[$(date -u +%T)] the lab is gone"; exit 0; }
    why=""; [[ -z $(pc_games) ]] || why="a game runs"
    now=$(presence); [[ -n $why ]] || why=$(back "$before" "$now") || why=""
    if [[ -n $why ]]; then
      echo "[$(date -u +%T)] $why: the lab stops"; echo "$now"
      podman kill "$LAB_NAME" >/dev/null 2>&1 || true; podman rm -f "$LAB_NAME" >/dev/null 2>&1 || true; echo "$why" >"$RUN/stopped"; exit 0
    fi
    # somebody who leaves again, or a screen that goes off, makes the next return visible
    before=$now
  done
}

start() {
  mkdir -p "$RUN"; rm -f "$RUN/stopped"
  [[ -z $(pc_games) ]] || { echo "a game runs: not now"; exit 1; }
  podman image exists localhost/tgos-lab:45 || LAB_ROOM_MB=8192 "$REPO/lab/host-container.sh" build
  "$REPO/lab/host-container.sh" start "$1"
  setsid -f bash "$REPO/lab/pc-day.sh" watch >>"$RUN/watch.log" 2>&1 </dev/null
  lab git config --system --add safe.directory /work/tgos
  lab bash -euc 'podman image exists docker.io/library/registry:2 || { podman pull -q mirror.gcr.io/library/registry:2; podman tag mirror.gcr.io/library/registry:2 docker.io/library/registry:2; }
    free -m | sed -n 2p; cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.swap.max; df -h /srv/tgos-lab | tail -1'
}

# localhost/tgos:dev on tgos-dev, installed anew; two good starts; the snapshot `installed`. As lab/github/release-run.sh does it.
install() {
  step "a disk with the image, and the VM"
  lab bash -euc 'EVID=/srv/tgos-lab/installed BIB_CPUS=0-$(($(nproc) - 1)) lab/image-iso.sh --qcow2 --replace --image localhost/tgos:dev; lab/image-validate.sh create'
  step "its first starts, until its files have fs-verity"
  lab bash -euc '
    lab/vm-start.sh tgos-dev --sb on --tpm on --iommu on --wait-ssh 600
    g() { lab/vm-ssh.sh tgos-dev "$@"; }
    within() { local n=$1 what=$2; shift 2; while ((n--)); do "$@" >/dev/null 2>&1 && return 0; sleep 10; done; echo "NOT READY: $what"; exit 1; }
    marked() { g "sudo sh -c '\''ls -l /ostree/deploy/default/deploy/*/.ostree.cfs'\''" | grep -qE "^[-rwx]{9}[tT]"; }
    good() { g "timeout 300 systemctl is-system-running --wait; systemctl is-active -q greenboot-success.target"; }
    within 60 "the first start did not pass its check" good
    within 120 "the files have no fs-verity" marked
    first=$(g "cat /proc/sys/kernel/random/boot_id"); g "sudo systemctl reboot" || true
    again() { [[ $(g "cat /proc/sys/kernel/random/boot_id") != "$first" ]] && good; }
    within 60 "the second start did not pass its check" again
    g "grep -E \"^(OSTREE_VERSION|BUILD_ID)=\" /etc/os-release; systemctl --failed --no-legend"
    rc=0; g "sudo tgos status" || rc=$?; echo "tgos status: exit $rc"
    lab/vm-stop.sh tgos-dev; lab/vm-snapshot.sh tgos-dev create installed; df -h /srv/tgos-lab | tail -1'
}
keep() {  # keep NAME: the cases' output under a name that says which build it was
  mkdir -p "$REPO/pc-day/$1"; cp -r "$REPO"/evidence/edge-cases-1.0/vm/. "$REPO/pc-day/$1/"
  git -C "$REPO" -c safe.directory="$REPO" checkout -q -- evidence; git -C "$REPO" -c safe.directory="$REPO" clean -fdq evidence
}
cases() { lab python3 lab/edge-cases.py run "$@" || echo "+++ at least one case failed"; }

this_build() {
  step "the image from this checkout"
  lab bash -euo pipefail -c 'lab/image-build.sh --tag localhost/tgos:dev --build-id pc-day --evidence /srv/tgos-lab/build/evidence 2>&1 | tail -15; podman image inspect localhost/tgos:dev --format "image id {{.Id}}"'
  install
  step "cases on the installed PC"
  cases --installed --from installed boot-windows-in-steam-may-only-choose-the-next-start the-networks-services-keep-only-what-they-use
  step "the case that loads versions"
  cases --image localhost/tgos:dev --from installed an-older-version-does-not-come-by-itself
  keep this-build
}
old() {
  local digest; digest=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["0.1.9"]["tgos"])' "$REPO/release/tested-images.json")
  step "the published 0.1.9 ($digest)"
  lab bash -euc 'for try in 1 2 3; do podman pull -q "$1" && break; sleep $((try * 20)); done; podman tag "$1" localhost/tgos:dev' x "ghcr.io/mattgrass2001-bit/tgos@$digest"
  install
  cases --installed --from installed boot-windows-in-steam-may-only-choose-the-next-start the-networks-services-keep-only-what-they-use
  keep 0.1.9
}

[[ $EUID -eq 0 ]] || { echo "run this with sudo"; exit 1; }
case "${1:-}" in
  start) start "${2:?DIR}" ;;
  watch) watch ;;
  this-build) this_build 2>&1 | tee "$RUN/this-build.log" ;;
  old) old 2>&1 | tee "$RUN/old.log" ;;
  cases) shift; cases "$@" ;;
  stop) "$REPO/lab/host-container.sh" stop; pkill -f "lab/pc-day.sh watch" || true ;;
  *) sed -n '2,9p' "$0"; exit 2 ;;
esac
