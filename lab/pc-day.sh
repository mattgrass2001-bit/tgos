#!/usr/bin/env bash
# One day's whole-PC tests in a second lab beside the first one, on a PC that nobody uses at that moment (this branch only, not for `dev`). VIRTUAL: everything happens in VMs.
#
#   sudo lab/pc-day.sh start DIR     the lab's container `tgos-lab-audit` with at most 12 GiB, no swap, and the watcher that stops it when a game starts or somebody comes back
#   sudo lab/pc-day.sh this-build    the image from this checkout, on tgos-dev, snapshot `installed`, then the cases for it
#   sudo lab/pc-day.sh old           the published 0.1.9 in the same way, snapshot `installed`, then the comparison
#   sudo lab/pc-day.sh cases ...     lab/edge-cases.py run ... in the lab
#   sudo lab/pc-day.sh stop          the container and the watcher away (DIR stays)
# Everything acts on the lab LAB_NAME (default tgos-lab-audit), and only from the checkout that started it.
set -euo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# Another LAB_NAME, from a worktree of its own and with a DIR of its own, is one more lab at the same time: sudo env LAB_NAME=tgos-lab-audit-2 LAB_MEMORY=8192m LAB_BUILD_MB=2048 lab/pc-day.sh ...
export LAB_NAME=${LAB_NAME:-tgos-lab-audit} LAB_MEMORY=${LAB_MEMORY:-12288m} LAB_BUILD_MB=${LAB_BUILD_MB:-4096} LAB_ROOM_MB=12288 LAB_KEEP_FREE_MB=4096 LAB_MIN_FREE_GB=${LAB_MIN_FREE_GB:-90}
RUN=/run/$LAB_NAME
step() { echo; echo "=== [$(date -u +%T)] $*"; }
lab() { "$REPO/lab/host-container.sh" run "$@"; }
ours() { [[ $(cat "$RUN/repo" 2>/dev/null) == "$REPO" ]] || { echo "$LAB_NAME was not started from $REPO: is LAB_NAME right?"; exit 1; }; }
clean() { [[ -z $(git -C "$REPO" -c safe.directory="$REPO" status --porcelain evidence) ]] || { echo "evidence/ holds changes of an earlier run: look at them first"; exit 1; }; }
gone() { local rc=0; podman container exists "$LAB_NAME" || rc=$?; (( rc == 1 )); }      # 125 is an error of podman, not an answer
end_lab() {  # until podman says that it is not there
  local n=0
  until gone; do
    podman kill "$LAB_NAME" >/dev/null 2>&1 || true; podman rm -f "$LAB_NAME" >/dev/null 2>&1 || true
    (( ++n < 3 )) || echo 1 2>/dev/null >"/sys/fs/cgroup/machine.slice/libpod-$ID.scope/cgroup.kill" || true
    (( n < 60 )) || { echo "[$(date -u +%T)] podman does not remove $LAB_NAME"; return 1; }
    gone || sleep 1
  done
}
. "$REPO/tools/pc-use.sh"

# What changes when somebody comes back to the PC: a session is unlocked, a session at the PC begins, a screen goes on, or the desktop says that its input has begun again after
# a pause. The last one is needed on a PC whose screen never goes off and never locks: there the others show nothing. No key press or mouse move is read: KWin only says "idled" and "resumed".
presence() {
  local s all; all=$(loginctl list-sessions --no-legend 2>/dev/null) || return 1
  for s in $(awk '{print $1}' <<<"$all"); do
    loginctl show-session "$s" -p Id -p Class -p Seat -p LockedHint --value 2>/dev/null | paste -sd' ' | grep -E ' seat[0-9]' || true
  done
  { cat /sys/class/drm/card*-*/dpms 2>/dev/null || true; } | sort | uniq -c
}
back() {  # back BEFORE NOW: yes when NOW shows somebody who was not there BEFORE
  local on_before on_now
  on_before=$(sed -nE 's/^ *([0-9]+) On$/\1/p' <<<"$1"); on_now=$(sed -nE 's/^ *([0-9]+) On$/\1/p' <<<"$2")
  (( ${on_now:-0} > ${on_before:-0} )) && { echo "a screen went on"; return 0; }
  grep -vxFf <(grep seat <<<"$1" || true) <(grep seat <<<"$2" || true) | grep -qE ' (no)$' && { echo "a session at the PC began or was unlocked"; return 0; }
  return 1
}
# The desktop's own word, written to $RUN/idle.log: evidence/fixes/controller-activity/idle-watch.py as the user of the session at the PC. Fails when there is no such desktop.
idle_watch() {
  local s uid socket
  s=$(loginctl list-sessions --no-legend | awk '$4 ~ /^seat/ {print $1; exit}'); [[ -n $s ]] || return 1
  uid=$(loginctl show-session "$s" -p User --value); socket=$(cd "/run/user/$uid" && ls -d wayland-* 2>/dev/null | grep -v lock) || return 1
  [[ $socket != *$'\n'* ]] || { echo "more than one desktop: $socket" >"$RUN/idle.log"; return 1; }
  : >"$RUN/idle.log"
  setpriv --reuid="$uid" --regid="$(id -g "$uid")" --init-groups env XDG_RUNTIME_DIR="/run/user/$uid" WAYLAND_DISPLAY="$socket" \
    python3 -I - 5000 172800 <"$REPO/evidence/fixes/controller-activity/idle-watch.py" >>"$RUN/idle.log" 2>&1 &
  IDLE=$!
  for _ in $(seq 30); do ! grep -q ' idled$' "$RUN/idle.log" || return 0; sleep 1; done
  return 1
}
watch() {
  local before now why
  # However this watcher ends, the lab ends with it, unless another watcher has taken over (its pid stands in the file then).
  IDLE=""; ID=$(podman container inspect --format '{{.Id}}' "$LAB_NAME"); echo $$ >"$RUN/watch.pid"
  trap '[[ -z $IDLE ]] || kill "$IDLE" 2>/dev/null || true; [[ $(cat "$RUN/watch.pid") != $$ ]] || end_lab || true' EXIT; trap 'exit 1' TERM INT HUP
  if ! idle_watch; then echo "the desktop does not say that nobody is there"; cat "$RUN/idle.log" 2>/dev/null || true; echo "no idle desktop" >"$RUN/stopped"; exit 1; fi
  before=$(presence); echo "[$(date -u +%T)] at the beginning:"; echo "$before"; cat "$RUN/idle.log"
  echo ready >"$RUN/watching"
  while sleep 5; do
    ! gone || { echo "[$(date -u +%T)] the lab is gone"; exit 0; }
    why=""; [[ -z $(pc_games) ]] || why="a game runs"
    now=$(presence) || now=$before; [[ -n $why ]] || why=$(back "$before" "$now") || why=""
    if [[ -z $why ]]; then
      if grep -q ' resumed$' "$RUN/idle.log"; then why="somebody uses the PC"; elif ! kill -0 "$IDLE" 2>/dev/null; then why="the desktop does not say any more whether somebody is there"; fi
    fi
    if [[ -n $why ]]; then
      echo "[$(date -u +%T)] $why: the lab stops"; echo "$now"; cat "$RUN/idle.log"
      echo "$why" >"$RUN/stopped"; end_lab || true; exit 0
    fi
    # somebody who leaves again, or a screen that goes off, makes the next return visible
    before=$now
  done
}

start() {
  mkdir -p "$RUN"; rm -f "$RUN/stopped" "$RUN/watching"
  [[ -z $(pc_games) ]] || { echo "a game runs: not now"; exit 1; }
  podman image exists localhost/tgos-lab:45 || LAB_ROOM_MB=8192 "$REPO/lab/host-container.sh" build
  "$REPO/lab/host-container.sh" start "$1"; echo "$REPO" >"$RUN/repo"
  setsid -f bash "$REPO/lab/pc-day.sh" watch >>"$RUN/watch.log" 2>&1 </dev/null
  for _ in $(seq 40); do [[ ! -e $RUN/watching && ! -e $RUN/stopped ]] || break; sleep 1; done
  [[ -e $RUN/watching ]] || { echo "no watcher, so no lab:"; tail -5 "$RUN/watch.log"; "$REPO/lab/host-container.sh" stop; exit 1; }
  lab git config --system --add safe.directory /work/tgos
  lab bash -euc 'podman image exists docker.io/library/registry:2 || { podman pull -q mirror.gcr.io/library/registry:2; podman tag mirror.gcr.io/library/registry:2 docker.io/library/registry:2; }
    free -m | sed -n 2p; cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.swap.max; df -h /srv/tgos-lab | tail -1'
}

# localhost/tgos:dev on tgos-dev, installed anew; two good starts; the snapshot `installed`. As lab/github/release-run.sh does it.
install() {
  step "a disk with the image, and the VM"
  # On btrfs a VM's disk that is written in place stays in one piece: with copy on write the one of 2026-12-23 had 163,000 pieces, and an update in the VM took over 20 minutes.
  # A VM that is there already is moved aside, not deleted.
  lab bash -euc 'cd /srv/tgos-lab; mkdir -p vms images build/bib-store build/bib-out; [[ $(stat -f -c %T .) != btrfs ]] || chattr +C vms images build/bib-store build/bib-out var-tmp
    [[ ! -e vms/tgos-dev ]] || { mkdir -p vms-before; mv vms/tgos-dev "vms-before/tgos-dev-$(date -u +%H%M%S)"; }'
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
keep() {  # keep NAME: everything that the run wrote under evidence/, and its log so far, under a name that says which build it was
  local to="$REPO/pc-day/$1"; [[ ! -e $to ]] || to+="-$(date -u +%H%M%S)"; mkdir -p "$to"
  ( cd "$REPO" && git -c safe.directory="$REPO" ls-files -z --others --modified evidence | xargs -0 -r cp -t "$to" )
  cp "$RUN/$2.log" "$to/run.log"
  git -C "$REPO" -c safe.directory="$REPO" checkout -q -- evidence; git -C "$REPO" -c safe.directory="$REPO" clean -fdq evidence
}
cases() {  # a lab that was stopped is not a failed case: nothing more runs, and nothing is kept as a result
  lab python3 lab/edge-cases.py run "$@" && return 0
  [[ ! -e $RUN/stopped && $(podman container inspect --format '{{.State.Running}}' "$LAB_NAME" 2>/dev/null) == true ]] || { echo "+++ THE LAB WAS STOPPED: $(cat "$RUN/stopped" 2>/dev/null || echo "nobody says why"). No result"; exit 3; }
  echo "+++ at least one case failed"
}

this_build() {
  step "the image from this checkout"
  lab bash -euo pipefail -c 'lab/image-build.sh --tag localhost/tgos:dev --build-id pc-day --evidence /srv/tgos-lab/build/evidence 2>&1 | tail -15; podman image inspect localhost/tgos:dev --format "image id {{.Id}}"'
  install
  step "cases on the installed PC"
  cases --installed --from installed boot-windows-in-steam-may-only-choose-the-next-start the-networks-services-keep-only-what-they-use
  step "the case that loads versions"
  cases --image localhost/tgos:dev --from installed an-older-version-does-not-come-by-itself
  keep this-build this-build
}
old() {
  local digest; digest=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["0.1.9"]["tgos"])' "$REPO/release/tested-images.json")
  step "the published 0.1.9 ($digest)"
  lab bash -euc 'for try in 1 2 3; do podman pull -q "$1" && break; sleep $((try * 20)); done; podman tag "$1" localhost/tgos:dev' x "ghcr.io/mattgrass2001-bit/tgos@$digest"
  install
  cases --installed --from installed boot-windows-in-steam-may-only-choose-the-next-start the-networks-services-keep-only-what-they-use
  keep 0.1.9 old
}

[[ $EUID -eq 0 ]] || { echo "run this with sudo"; exit 1; }
case "${1:-}" in
  start) start "${2:?DIR}" ;;
  watch) watch ;;
  this-build) ours; clean; this_build 2>&1 | tee "$RUN/this-build.log" ;;
  old) ours; clean; old 2>&1 | tee "$RUN/old.log" ;;
  cases) ours; shift; cases "$@" ;;
  stop) ours; "$REPO/lab/host-container.sh" stop; [[ ! -s $RUN/watch.pid ]] || ! grep -qs pc-day.sh "/proc/$(<"$RUN/watch.pid")/cmdline" || kill "$(<"$RUN/watch.pid")" ;;
  *) sed -n '2,9p' "$0"; exit 2 ;;
esac
